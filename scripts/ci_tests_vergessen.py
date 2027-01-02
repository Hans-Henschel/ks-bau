"""Skip-Vergleich fuer den GitHub-Testlauf (Karte E3b.4d, Bestandteil 2).

In einfach: Ein Test, der im Pull-Request still uebersprungen wird, aber im Stand
des letzten gruenen Laufs NICHT uebersprungen war, macht `ks-tests` rot. Die schon
vorhandenen Skips (Altbestand) bleiben gruen und stehen sichtbar im Bericht.

Eingaben (der Workflow erzeugt sie):
  --junit <xml>             `junit.xml` des Testlaufs; mehrfach angebbar (Sharding, Karte E3b.4c-2):
                            alle Dateien bilden EINE Menge (Vereinigung der Haelften). Eine Test-ID
                            in zwei Dateien (Teilung ueberlappt), eine fehlende, unlesbare oder leere
                            Datei ist Exit 2. Vergleich, --auswahl und --schreibe-stand arbeiten auf
                            der Vereinigung; mit einer Datei verhaelt sich alles wie vorher
  --stand <txt>             Skip-Stand des letzten gruenen Voll-Laufs (eine ID je Zeile);
                            Pflicht ausser mit --bootstrap
  --bootstrap               Handlauf: kein Vergleich, nur Stand schreiben, jeden Skip
                            mit Grund auflisten. NUR auf `main`: mit `--zweig <name>`
                            verweigert das Skript (Exit 2), wenn der Name nicht `main` ist
  --zweig <name>            Zweig des Laufs (der Workflow gibt github.ref_name mit); dient
                            nur der Bootstrap-Sperre
  --modus melden|scharf     Vorgabe `scharf` (fail-closed). `melden` (Uebergang vor der ersten
                            Landung, Repo-Variable KS_SKIPVERGLEICH): fehlender Stand und
                            neue Skips werden als `::warning::` gemeldet, Exit 0, es wird
                            dann KEIN Stand geschrieben; kaputtes JUnit u. a. bleibt Exit 2
  --schreibe-stand <txt>    schreibt die Skip-IDs dieses Laufs (nur nach Vergleich ohne Rot)
  --auswahl <txt>           Auswahl-Datei dieses Laufs (Stufe leicht): nur Stand-IDs aus
                            diesen Testdateien zaehlen in der Stand-Zahl des Berichts
  --teile <N>               erwartete Zahl der --junit-Dateien (2 lokal, 5 github oder kombi 2+3);
                            eine andere Zahl ist Exit 2 (ein fehlender Teil wird nie gruen)
  --abdeckung               braucht --auswahl: jede Test-ID muss zu einer Datei der Auswahl
                            gehoeren und jede Datei der Auswahl, die pytest als Testmodul
                            sammelt (Muster `python_files` aus pytest.ini, sonst pytest-Vorgabe
                            `test_*.py`/`*_test.py`), mindestens einen Testfall in der
                            Vereinigung haben; sonst Exit 2 (kein stiller Teilausfall).
                            Reine Helfer-Dateien (`tests/_x.py` ohne Testfall) verlangen
                            keinen Testfall; sonst waere der Lauf dauerhaft rot (Audit A1)
  --zusammenfassung <txt>   Bericht (Markdown) wird hier angehaengt (GITHUB_STEP_SUMMARY)

Regel: rot = Skips(PR) - Skips(Stand) ohne `bewusst:`-Grund. Weniger Skips sind nie
rot. Gezaehlt wird jedes `<skipped>` ausser `type="pytest.xfail"` (Quarantaene laeuft und
zaehlt nicht), auch ohne `type`: Sammel-Skips (`pytest.skip(..., allow_module_level=True)`,
`importorskip`) tragen `<skipped message="collection skipped">` ohne `type` und die ID
`<modul>::<Sammel-Skip>` (Modulpfad aus classname und name, eindeutig je Datei). Ausweg fuer einen absichtlichen Skip: Grund beginnt mit
`bewusst:`; solche Skips werden im Bericht einzeln aufgelistet.

Fail-closed: JUnit unlesbar oder ohne Testfaelle, doppelte ID, Stand fehlt oder
unlesbar -> Exit 2 (rot), nie still gruen. Exit 0 = kein neuer Skip, Exit 1 = neuer Skip.
"""
from __future__ import annotations

import argparse
import configparser
import re
import sys
import xml.etree.ElementTree as ET
from fnmatch import fnmatch
from pathlib import Path

BEWUSST = "bewusst:"
SAMMEL = "<Sammel-Skip>"
# python_files-Muster | Wert pytest-Vorgabe `test_*.py`, `*_test.py` |
# Quelle `_pytest/python.py` (`python_files`-Default), gelesen aus pytest.ini,
# hier nur der Rueckfall | Folge: nur so gesammelte Dateien der Auswahl muessen
# einen Testfall im JUnit haben; reine Helfer (tests/_x.py) haben keine und
# wuerden den Lauf sonst dauerhaft rot machen (Audit A1).
PYTEST_PYTHON_FILES_DEFAULT = ("test_*.py", "*_test.py")
PYTEST_INI = Path(__file__).resolve().parents[1] / "pytest.ini"
# Sammel-Skips tragen den Grund im Text als Tupel `(datei, zeile, 'Skipped: grund')`.
_SAMMEL_GRUND = re.compile(r"^\(.*?,\s*\d+,\s*(['\"])(?:Skipped: )?(.*)\1\)$", re.DOTALL)


class VergleichsFehler(RuntimeError):
    """Eingabe nicht lesbar oder nicht plausibel -> Exit 2 (rot)."""


def _log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _lies_einzeln(pfad: Path) -> tuple[set[str], dict[str, str]]:
    """({alle Test-IDs}, {ID: Grund} der echten Skips) einer JUnit-Datei. ID = `classname::name`
    (JUnit-Form wie im Belegbuch, z. B. `tests.test_x.TestK::test_y[p]`)."""
    try:
        wurzel = ET.parse(pfad).getroot()  # noqa: S314 - JUnit-Bericht aus eigenem pytest-Lauf
    except (OSError, ET.ParseError) as exc:
        raise VergleichsFehler(f"JUnit unlesbar ({pfad}): {exc}") from exc
    gesehen: set[str] = set()
    skips: dict[str, str] = {}
    for fall in wurzel.iter("testcase"):
        klasse, name = fall.get("classname") or "", fall.get("name") or ""
        tid = f"{klasse}::{name}" if klasse else name
        if tid in gesehen:
            raise VergleichsFehler(f"doppelte Test-ID im JUnit: {tid}")
        gesehen.add(tid)
        for skip in fall.findall("skipped"):
            art = skip.get("type")
            if art == "pytest.xfail":
                continue
            if art is None or art != "pytest.skip":
                # Sammel-Skip: Modul-ID aus classname + name, damit sie je Datei eindeutig ist.
                modul = f"{klasse}.{name}" if klasse else name
                sid = f"{modul}::{SAMMEL}"
                grund = (skip.get("message") or "").strip()
                treffer = _SAMMEL_GRUND.match((skip.text or "").strip())
                if treffer:
                    grund = treffer.group(2).strip()
                skips[sid] = grund
            else:
                skips[tid] = (skip.get("message") or "").strip()
            break
    if not gesehen:
        raise VergleichsFehler(f"JUnit ohne Testfaelle ({pfad}) — Testlauf gescheitert?")
    return gesehen, skips


def lies_junits(pfade: list[Path]) -> tuple[int, dict[str, str]]:
    """Vereinigung mehrerer JUnit-Dateien (Haelften eines geteilten Laufs): (Zahl der Testfaelle,
    {ID: Grund} der echten Skips). Eine Test-ID in zwei Dateien = Teilung ueberlappt -> Fehler (Exit 2);
    jede Datei muss lesbar sein und Testfaelle enthalten (leere Haelfte = Fehler)."""
    if not pfade:
        raise VergleichsFehler("keine JUnit-Datei angegeben")
    alle: dict[str, Path] = {}
    skips: dict[str, str] = {}
    for pfad in pfade:
        ids, teil_skips = _lies_einzeln(pfad)
        doppelt = sorted(i for i in ids if i in alle)
        if doppelt:
            erste = alle[doppelt[0]]
            raise VergleichsFehler(
                f"{len(doppelt)} Test-ID(s) in zwei JUnit-Dateien ({erste} und {pfad}), die Teilung "
                f"ueberlappt; erste: {doppelt[0]}")
        alle.update({i: pfad for i in ids})
        skips.update(teil_skips)
    return len(alle), skips


def lies_junit(pfad: Path) -> tuple[int, dict[str, str]]:
    """(Zahl der Testfaelle, {ID: Grund} der echten Skips) einer einzelnen JUnit-Datei."""
    return lies_junits([pfad])


def lies_stand(pfad: Path) -> set[str]:
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise VergleichsFehler(f"Skip-Stand unlesbar ({pfad}): {exc}") from exc
    return {z.strip() for z in text.splitlines() if z.strip()}


def lies_auswahl(pfad: Path) -> set[str]:
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise VergleichsFehler(f"Auswahl-Datei unlesbar ({pfad}): {exc}") from exc
    return {z.strip().replace("\\", "/") for z in text.splitlines() if z.strip()}


def lies_python_files(ini: Path = PYTEST_INI) -> list[str]:
    """`python_files` aus `pytest.ini` (Muster, welche Dateien pytest sammelt).

    Gelesen, nicht fest kodiert; fehlt die Datei oder der Schluessel, gilt die
    pytest-Vorgabe `test_*.py`/`*_test.py`. Eine unlesbare Datei faellt ebenfalls
    auf die Vorgabe zurueck (dann gilt wieder die strengere Sammlung, nie ein
    stiller Freibrief).
    """
    muster = list(PYTEST_PYTHON_FILES_DEFAULT)
    if not ini.is_file():
        return muster
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(ini, encoding="utf-8")
    except (OSError, UnicodeError, configparser.Error):
        return muster
    if cp.has_section("pytest") and cp.has_option("pytest", "python_files"):
        werte = cp.get("pytest", "python_files").split()
        if werte:
            muster = werte
    return muster


def _pytest_sammelt(datei: str, muster: list[str]) -> bool:
    """True, wenn pytest die repo-relative Testdatei als Testmodul sammelt (nur Dateiname)."""
    name = datei.rsplit("/", 1)[-1]
    return any(fnmatch(name, m) for m in muster)


def _datei_zu(tid: str, dateien: set[str]) -> str | None:
    """Die Auswahl-Datei, zu der eine JUnit-ID gehoert (laengster Modul-Praefix als `<pfad>.py`)."""
    modul = tid.partition("::")[0].split(".")
    for n in range(len(modul), 0, -1):
        kandidat = "/".join(modul[:n]) + ".py"
        if kandidat in dateien:
            return kandidat
    return None


def _in_auswahl(tid: str, dateien: set[str]) -> bool:
    """Laengster Modul-Praefix der JUnit-ID, der als `<pfad>.py` in der Auswahl steht."""
    return _datei_zu(tid, dateien) is not None


def lies_junit_ids(pfade: list[Path]) -> set[str]:
    """Vereinigung aller Test-IDs ueber die JUnit-Dateien (fuer --abdeckung).

    Dieselbe Fail-closed-Regel wie `lies_junits`: leere Datei/ohne Testfaelle und
    eine Test-ID in zwei Dateien sind Exit 2.
    """
    if not pfade:
        raise VergleichsFehler("keine JUnit-Datei angegeben")
    alle: set[str] = set()
    for pfad in pfade:
        ids, _skips = _lies_einzeln(pfad)
        doppelt = sorted(i for i in ids if i in alle)
        if doppelt:
            raise VergleichsFehler(
                f"{len(doppelt)} Test-ID(s) in zwei JUnit-Dateien, die Teilung ueberlappt; "
                f"erste: {doppelt[0]}")
        alle |= ids
    return alle


def _anhaengen(pfad: str | None, zeilen: list[str]) -> None:
    if not pfad:
        return
    with open(pfad, "a", encoding="utf-8") as handle:
        handle.write("\n".join(zeilen) + "\n")


def vergleiche(args: argparse.Namespace) -> int:
    if args.bootstrap and args.zweig is not None and args.zweig != "main":
        raise VergleichsFehler(f"--bootstrap nur auf main (Zweig: {args.zweig!r}); "
                               "ein anderer Zweig vergleicht gegen den geholten Stand")
    if args.teile is not None:
        try:
            soll = int(args.teile)
        except ValueError:
            raise VergleichsFehler(f"--teile {args.teile!r} ist keine ganze Zahl") from None
        if soll < 1:
            raise VergleichsFehler(f"--teile {args.teile!r} ist kleiner als 1")
        if len(args.junit) != soll:
            raise VergleichsFehler(
                f"--teile {soll}: {len(args.junit)} --junit-Datei(en) angegeben; ein fehlender "
                "Teil wird nie gruen (fail-closed)")
    if args.abdeckung and not args.auswahl:
        raise VergleichsFehler("--abdeckung braucht --auswahl")
    anzahl, skips = lies_junits([Path(j) for j in args.junit])
    bericht: list[str] = ["### Skip-Vergleich (E3b.4d)"]
    if args.abdeckung:
        dateien = lies_auswahl(Path(args.auswahl))
        ids = lies_junit_ids([Path(j) for j in args.junit])
        zuordnung = {tid: _datei_zu(tid, dateien) for tid in ids}
        fremd = sorted(tid for tid, datei in zuordnung.items() if datei is None)
        if fremd:
            raise VergleichsFehler(
                f"{len(fremd)} Test-ID(s) ausserhalb der Auswahl (erste: "
                + ", ".join(fremd[:5]) + ") - Testlauf und Auswahl passen nicht zusammen")
        bedeckt = {datei for datei in zuordnung.values() if datei}
        # Nur Dateien, die pytest als Testmodul sammelt, muessen einen Testfall liefern.
        # Reine Helfer der Auswahl (tests/_x.py) haben keine Testfaelle und wuerden den
        # Lauf sonst dauerhaft rot machen (Audit A1). Wert | Quelle | Folge: siehe
        # PYTEST_PYTHON_FILES_DEFAULT oben; das Muster kommt aus pytest.ini.
        muster = lies_python_files()
        sammelbar = {datei for datei in dateien if _pytest_sammelt(datei, muster)}
        fehlend = sorted(sammelbar - bedeckt)
        if fehlend:
            raise VergleichsFehler(
                f"{len(fehlend)} Datei(en) der Auswahl ohne Testfall im JUnit (erste: "
                + ", ".join(fehlend[:5]) + ") - ein Teil hat nichts geliefert (fail-closed)")
        helfer = sorted(dateien - sammelbar)
        zusatz = f" ({len(helfer)} Helfer-Datei(en) ohne Testfall erwartet)" if helfer else ""
        bericht.append(f"Abdeckung: {len(zuordnung)} Testfaelle ueber alle {len(sammelbar)} "
                       f"Testdateien der Auswahl{zusatz}, keine Luecke, keine Ueberschneidung.")
    if len(args.junit) > 1:
        bericht.append(f"Vereinigung aus {len(args.junit)} JUnit-Dateien (Haelften des geteilten Laufs, Schnitt leer).")
    code = 0
    schreiben = True
    melden = args.modus == "melden"
    if args.bootstrap:
        print(f"Skip-Stand (Bootstrap, kein Vergleich): {len(skips)} Skip(s) bei {anzahl} Testfaellen")
        bericht.append(f"Bootstrap: {len(skips)} Skip(s) bei {anzahl} Testfaellen werden als Stand uebernommen:")
        for tid in sorted(skips):
            print(f"uebernommen: {tid} | {skips[tid]}")
            bericht.append(f"- `{tid}` — {skips[tid]}")
    elif melden and args.stand and not Path(args.stand).exists():
        meldung = ("Kein Skip-Stand vorhanden (Modus melden, Uebergang vor der ersten Landung): "
                   "kein Vergleich, kein Stand geschrieben")
        print(f"::warning::{meldung}")
        bericht.append(f"**Warnung:** {meldung}. {len(skips)} Skip(s) bei {anzahl} Testfaellen.")
        schreiben = False
    else:
        if not args.stand:
            raise VergleichsFehler("--stand fehlt (ohne --bootstrap verlangt)")
        stand = lies_stand(Path(args.stand))
        if args.auswahl:
            dateien = lies_auswahl(Path(args.auswahl))
            stand = {tid for tid in stand if _in_auswahl(tid, dateien)}
        neu = sorted(set(skips) - stand)
        bewusst = [t for t in neu if skips[t].lower().startswith(BEWUSST)]
        rot = [t for t in neu if t not in bewusst]
        print(f"Skip-Vergleich: {anzahl} Testfaelle, Skips {len(skips)}, Stand {len(stand)}, "
              f"neu {len(neu)}, davon bewusst {len(bewusst)}")
        bericht.append(f"{anzahl} Testfaelle, Skips {len(skips)} (Stand {len(stand)}), "
                       f"neu uebersprungen {len(rot)}, bewusst {len(bewusst)}; "
                       f"Altbestand {len(set(skips) & stand)} blockiert nicht.")
        for tid in bewusst:
            print(f"bewusst uebersprungen: {tid} | {skips[tid]}")
            bericht.append(f"- bewusst: `{tid}` — {skips[tid]}")
        for tid in rot:
            stufe = "warning" if melden else "error"
            print(f"::{stufe}::Neu uebersprungen (im Stand nicht uebersprungen): {tid} | {skips[tid]}")
            bericht.append(f"- **{'WARNUNG (melden)' if melden else 'ROT'} neu uebersprungen:** `{tid}` — {skips[tid]}")
        if rot:
            print(f"{len(rot)} Test(s) neu uebersprungen. Gewollt? Grund-Text mit "
                  f"'{BEWUSST}' beginnen; sonst Umgebung/Test reparieren.")
            if melden:
                print("Modus melden: nur gemeldet, Exit 0, kein Stand geschrieben")
                schreiben = False
            else:
                code = 1
        else:
            print("Skip-Vergleich gruen: kein Test neu uebersprungen")
    _anhaengen(args.zusammenfassung, bericht)
    if code == 0 and schreiben and args.schreibe_stand:
        try:
            Path(args.schreibe_stand).write_text("".join(t + "\n" for t in sorted(skips)),
                                                 encoding="utf-8", newline="\n")
        except OSError as exc:
            raise VergleichsFehler(f"Skip-Stand nicht schreibbar ({args.schreibe_stand}): {exc}") from exc
    return code


def main(argv: list[str] | None = None) -> int:
    # Gleiche Ausgabeform wie ci_testweg.py: unter Windows ist die Konsole sonst cp1252 und
    # ein Skip-Grund mit Sonderzeichen (z. B. ">=") bricht den Bootstrap-Lauf ab. Der
    # Workflow ruft ohnehin mit `-X utf8`; das hier macht den lokalen Weg gleich.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--junit", required=True, action="append",
                   help="junit.xml; mehrfach angebbar (Haelften eines geteilten Laufs)")
    p.add_argument("--stand")
    p.add_argument("--bootstrap", action="store_true")
    p.add_argument("--schreibe-stand")
    p.add_argument("--auswahl")
    p.add_argument("--teile")
    p.add_argument("--abdeckung", action="store_true")
    p.add_argument("--zweig")
    p.add_argument("--modus", choices=("melden", "scharf"), default="scharf")
    p.add_argument("--zusammenfassung")
    args = p.parse_args(argv)
    try:
        return vergleiche(args)
    except VergleichsFehler as exc:
        _log(f"::error::Skip-Vergleich nicht moeglich: {exc} (rot, fail-closed)")
        return 2


if __name__ == "__main__":
    sys.exit(main())
