#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""testgate_klassen — Test-Auswahl fuer GitHub und Waechter der Ausnahme-Listen.

SYS-TESTGATE-01 Neuschnitt (2026-09-07), umgedreht in W-TESTGATE-KLASSEN-1
(2026-10-29). Das Problem, das dieses Skript loest:

    Keine Testdatei unter `tests/` darf still nie laufen. Bis 2026-10 stand dafuer
    eine Positiv-Liste (`scripts/testgate_bau_auswahl.txt`, jetzt archiviert unter
    `testgate_bau_auswahl_bis_2026-10.txt` im Beleg-Archiv), und der Waechter
    verlangte fuer jede neue Datei eine Zeile — vergessen hiess rote Pruefung.

    Seit der Umkehr laeuft JEDE pytest-sammelbare Testdatei unter `tests/` mit,
    ausser sie steht als Datei-Zeile in der Ausnahme-Liste oder in INFRA_AUSNAHME. Die laufende Menge bildet EINE Funktion, `bau_auswahl(root)`
    (Unterbefehl `auswahl`); eine neue Datei laeuft damit von selbst, ohne Eintrag.
    Der Waechter bleibt fuer die Ausnahmen scharf (doppelt, verwaist, ohne Grund,
    Test-Zeile ohne Wirkung, Regel R-Datei). Muster: `scripts/regeln_index.py
    check` (Datenlisten + Werkzeug, das MELDET statt zu raten).

Was nicht laeuft (Zahlen je Stand in `check` gezaehlt, nicht hier gefuehrt):
    * Ausnahme-Liste  scripts/testgate_ausnahmen.txt — die eine Quarantaene-Liste
                      mit ZWEI Zeilenarten (W-SCHLANK-W3B-E3b5b-1):
                        Datei-Zeile  `pfad | Grund | wieder rein, wenn` — die Datei
                                     laeuft NICHT im Tor; beide Text-Spalten sind
                                     Pflicht (leere Spalte = Befund, auch ohne
                                     eigenen Diff).
                        Test-Zeile   `pfad::testname | Grund | wieder rein, wenn |
                                     zustaendig | bis JJJJ-MM-TT` — der EINZELNE
                                     Test laeuft MIT (`xfail(strict=False)` per
                                     tests/conftest.py) und blockiert bis
                                     einschliesslich `bis` nicht; alle fuenf
                                     Spalten sind Pflicht, eine nicht lesbare
                                     Datumszelle ist ein Befund (kein Absturz).
                                     Seine Datei MUSS in `bau_auswahl` stehen
                                     (also laufen).
                      Nur Datei-Zeilen nehmen eine Datei aus der Auswahl; Test-
                      Zeilen nicht (der Test laeuft mit).
                      Die Liste darf leer sein oder fehlen (keine Ausnahme).
                      Regel R-Datei: eine Datei, die vorher lief, darf nicht als
                      Datei-Zeile ausgenommen werden (Wackler = Test-Zeile); eine
                      neue Datei darf.
    * Infra-Ausnahme  `tests/conftest.py` (Code-Konstante INFRA_AUSNAHME; 0 Test-
                      faelle, laedt pytest ohnehin aus der Pfad-Hierarchie; steht
                      bewusst NICHT in der Auswahl).

Vier Unterbefehle:
    auswahl  `bau_auswahl(root)` in eine Datei schreiben (eine Zeile je Datei,
             POSIX, UTF-8, `\\n`) und die Zahl ausgeben — Eingabe fuer
             `pytest @<datei>` (scripts/ci_teststufe.py, Testlisten-Vergleich in
             .github/workflows/ks-tests-pc.yml).
    check    ganzer Bestand: Ausnahme-Listen sauber? (CI-Schritt
             "Testlisten-Waechter" und Hand-Werkzeug)
    delta    nur der eigene Diff (`--gegen <ref>`, Merge-Basis zu HEAD plus
             Arbeitsbaum inkl. unversionierter Dateien): geloeschte Datei noch
             gelistet, Datei der Basis-Auswahl im eigenen Diff ausgenommen (Regel
             R-Datei), doppelt, Ausnahme-/Test-Zeile defekt. Dieselbe Pruefung
             ruft das (abgeschaltete) lokale Tor ueber `delta_befunde`
             (scripts/testgate.py, P3-Zweig).
    schwer   Begruendungspflicht schwerer Tests (W-TESTBAU-KRITERIUM-1), Eingabe wie
             `delta` (`--gegen <ref>`) oder `--geaendert <pfad>`: neue/geaenderte
             Testdatei, die Kindprozesse startet, oder Test in zwei Messfenstern
             ueber der Grenze (`--stand`, scripts/schwer_messung.py) ohne Marke
             `pytest.mark.schwer(warum_nicht_leichter=…, zustaendig=…)` = Befund;
             alles andere Hinweis. Rein lesend per `ast`, kein Testlauf.

Rekursiver Scan (Haertung, `soll` — SYS-TRIAGE-01, Plan-Gegencheck R2):
    Gesammelt wird NICHT nur die flache `tests/*.py`-Ebene, sondern zusaetzlich
    jedes pytest-Testmodul in Unterordnern. `pytest.ini` `testpaths = tests`
    sammelt rekursiv; ein kuenftiger `tests/bausystem/test_neu.py` fiele bei
    flachem Scan STILL aus der Auswahl (nie gemessen).

    Was als Testmodul im Unterordner zaehlt, kommt aus `pytest.ini` statt aus
    Hardcode (Fix 1+2, Audit-Blocker Neuschnitt):
      * `python_files` = BEIDE pytest-Default-Muster `test_*.py` UND `*_test.py`
        (KS-pytest.ini setzt keinen eigenen Wert; Quelle _pytest/python.py:91).
      * `norecursedirs` wird aus `pytest.ini:14` gespiegelt (Glob-Segmente wie
        `tmp_*`/`tmp_codex*` als fnmatch-Muster) — so ignoriert der Waechter genau
        die Baeume, die pytest auch ignoriert (keine falsch-roten `tmp_x/`-Funde).
    Nicht-Test-Helfer (`tests/fixtures/*.py`) matchen kein python_files-Muster und
    bleiben darum draussen — sie sind keine pytest-Testmodule.

Exit-Codes:
    0  Auswahl geschrieben (auswahl), saubere Listen (check) bzw. kein Befund im
       eigenen Diff (delta).
    2  Befund — doppelt gefuehrte Datei, verwaiste Listen-Zeile, Ausnahme-Zeile
       ohne Grund/Wiedereinstieg, Test-Zeile ohne Zustaendigen/Frist oder mit
       unlesbarer Datumszelle, Test-Zeile einer Datei, die nicht laeuft, Regel
       R-Datei verletzt oder die Auswahl waere leer (waere sonst falsch-gruen).
       auswahl, diff-auswahl, delta und benutzerpfad behalten Exit 2 bei Fehlern.
    3  Ausfall nur bei check (Listen-Datei unlesbar) und schwer (Merge-Basis,
       Diff, Basis-Dateiliste oder Verschiebungs-Merkmal nicht lesbar).
"""
from __future__ import annotations

import argparse
import ast
import configparser
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterable, Sequence

_SKRIPTE_DIR = str(Path(__file__).resolve().parent)
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)

REPO_ROOT = Path(__file__).resolve().parent.parent      # CWD-unabhaengig verankert
TESTS = REPO_ROOT / "tests"
PYTEST_INI = REPO_ROOT / "pytest.ini"
AUSNAHMEN_REL = "scripts/testgate_ausnahmen.txt"
AUSNAHMEN_DATEI = REPO_ROOT / AUSNAHMEN_REL
LISTEN_REL = (AUSNAHMEN_REL,)

# pytest-Default fuer `python_files`, wenn pytest.ini keinen eigenen Wert setzt.
# Quelle: _pytest/python.py python_files-Default = ["test_*.py", "*_test.py"]
# (verifiziert 2026-09-07). Konsequenz, wenn hier nur test_*.py stuende (alter
# Stand, Audit-Blocker): eine kuenftige tests/<sub>/foo_test.py wuerde von pytest
# gesammelt, vom Waechter aber NICHT — sie bliebe unklassifiziert und der Waechter
# liefe still gruen (fail-OPEN in einem fail-CLOSED-Tor). Darum beide Muster.
PYTEST_PYTHON_FILES_DEFAULT = ["test_*.py", "*_test.py"]

# pytest-Default fuer `norecursedirs`, falls pytest.ini keinen Wert setzt
# (_pytest/main.py). Real setzt KS-pytest.ini eine eigene, laengere Liste (:14) —
# die wird bevorzugt gelesen; dieser Default ist nur der fail-safe Rueckfall.
PYTEST_NORECURSEDIRS_DEFAULT = [
    "*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules", "venv", "{arch}",
]

# Benannte Infrastruktur-Ausnahme (repo-relative POSIX-Pfade). Bewusst als
# Konstante im Code, nicht als weitere Datei: es ist eine kurze, harte Liste, die
# sich nur mit einer Code-Aenderung + Begruendung erweitern darf (kein stiller
# Zuwachs). Jede Datei hier traegt 0 Testfaelle und gehoert nicht zur Auswahl.
# Neuzugang NUR mit belegtem Grund (0 Faelle + Doppel-Schicht wie conftest).
# Bewusst ausgenommene Testdateien MIT Faellen gehoeren NICHT hierher, sondern in
# die Ausnahme-Liste (Grund + Wiedereinstieg).
INFRA_AUSNAHME = {
    "tests/conftest.py",
}

# Kern-Test, der bei geaendertem AGENTS.md laufen muss; er prueft die echte AGENTS.md dieses Repos
# (tests/test_gl5_diff_auswahl.py haelt Wert, Datei und Auswahl fest).
KERNTEST = "tests/test_kernumbau_beispiele.py"

EX_SAUBER = 0
EX_BEFUND = 2
EX_AUSFALL = 3

LOESUNGSWEG = (
    "eine neue Testdatei braucht nichts — sie laeuft automatisch mit. Nicht laufen "
    "soll sie nur mit Datei-Zeile `pfad | Grund | wieder rein, wenn` in "
    "scripts/testgate_ausnahmen.txt (beide Spalten Pflicht), und nur, wenn sie vorher "
    "nicht lief (Regel R-Datei); ein einzelner Wackel-Test als Test-Zeile "
    "`pfad::testname | Grund | wieder rein, wenn | zustaendig | bis JJJJ-MM-TT` "
    "(alle fuenf Spalten Pflicht, Datei laeuft). "
    "Infra: Code-Konstante INFRA_AUSNAHME in "
    "scripts/testgate_klassen.py (nur 0-Faelle-Dateien mit belegtem Grund). Jede "
    "Datei hoechstens in EINER dieser Listen")

#: Praefix der Frist-Spalte einer Test-Zeile. Quelle: Formatvorgabe des Baus
#: (W-SCHLANK-W3B-E3b5b-1, `pfad::testname | ... | bis JJJJ-MM-TT`); Konsequenz,
#: wenn das Praefix nicht entfernt wird: `date.fromisoformat("bis 2026-11-01")`
#: wirft ValueError — im Prototyp (E3b.5b-0) ein INTERNALERROR des ganzen Laufs.
QUARANTAENE_DATUM_PRAEFIX = "bis"


class ListenFehler(RuntimeError):
    """Auswahl nicht bildbar; harte Auswahl-Aufrufer behalten Exit 2."""


class ListenLeseFehler(ListenFehler):
    """Nur eine unlesbare Listen-Datei: check meldet Ausfall mit Exit 3."""


# --------------------------------------------------------------------------- #
# Lesen
# --------------------------------------------------------------------------- #

def _pytest_muster(root: Path = REPO_ROOT) -> tuple[list[str], list[str]]:
    """(python_files, norecursedirs) aus `<root>/pytest.ini` lesen — kein Hardcode.

    Der Waechter muss GENAU die Datei-Menge sehen, die pytest sammelt. Beide
    Groessen kommen darum aus derselben Quelle wie pytest selbst:
      * `python_files` bestimmt, WELCHE Dateinamen Testmodule sind (Fix 1). KS-
        pytest.ini setzt keinen eigenen Wert -> pytest-Default beide Muster.
      * `norecursedirs` bestimmt, welche Verzeichnis-Baeume pytest NICHT betritt
        (Fix 2). KS-pytest.ini setzt eine eigene, laengere Liste (:14); Glob-
        Segmente wie `tmp_*`/`tmp_codex*` werden als fnmatch-Muster behandelt.
    Fehlt pytest.ini oder ein Schluessel, greift der jeweilige pytest-Default —
    nie ein stiller Sonderwert.
    """
    python_files = list(PYTEST_PYTHON_FILES_DEFAULT)
    norecurse = list(PYTEST_NORECURSEDIRS_DEFAULT)
    ini = Path(root) / "pytest.ini"
    if ini.is_file():
        # Inline-Kommentare (`#`) treten in KS-pytest.ini nur als ganze Zeilen auf;
        # ConfigParser ignoriert die. Interpolation aus, damit `%`/`{}` roh bleiben.
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(ini, encoding="utf-8")
        if cp.has_section("pytest"):
            if cp.has_option("pytest", "python_files"):
                werte = cp.get("pytest", "python_files").split()
                if werte:
                    python_files = werte
            if cp.has_option("pytest", "norecursedirs"):
                werte = cp.get("pytest", "norecursedirs").split()
                if werte:
                    norecurse = werte
    return python_files, norecurse


def _zeilen(text: str) -> list[str]:
    """Nutz-Zeilen einer Listen-Datei: getrimmt, `\\` -> `/`, ohne Leer/`#`."""
    aus = []
    for roh in text.splitlines():
        s = roh.strip().replace("\\", "/")
        if not s or s.startswith("#"):
            continue
        aus.append(s)
    return aus


def _lies_text(pfad: Path) -> str | None:
    """Datei-Text oder None, wenn die Datei fehlt. Unlesbar -> ListenLeseFehler."""
    if not pfad.is_file():
        return None
    try:
        return pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ListenLeseFehler("Listen-Datei unlesbar: %s (%s)" % (pfad, exc)) from exc


@dataclass(frozen=True)
class TestZeile:
    """Eine gueltige Test-Zeile der Quarantaene-Liste (`pfad::testname`, fuenf Spalten)."""
    kennung: str          # "tests/test_x.py::test_y" (POSIX-Schraegstriche)
    datei: str            # "tests/test_x.py"
    grund: str
    wieder: str
    zustaendig: str
    bis: date


@dataclass
class Ausnahmen:
    """Gelesene Ausnahme-Liste: Datei-Zeilen, Test-Zeilen + defekte Zeilen (Befund (d))."""
    gueltig: dict[str, tuple[str, str]] = field(default_factory=dict)   # Datei-Zeilen
    tests: dict[str, TestZeile] = field(default_factory=dict)           # Test-Zeilen
    defekt: list[tuple[str, str]] = field(default_factory=list)   # (pfad/Kennung, Grund)

    @property
    def alle(self) -> set[str]:
        """NUR Datei-Pfade (gueltige und defekte Datei-Zeilen) — die Menge, die als
        Kategorie "Ausnahme-Liste" zaehlt. Test-Zeilen gehoeren NICHT hinein: sonst
        meldete der Waechter jede Test-Zeile als verwaiste Zeile (es gibt keine
        Datei `tests/x.py::test_y`). Aus der Auswahl nimmt eine Datei nur eine
        GUELTIGE Datei-Zeile (`gueltig`); eine defekte laeuft weiter mit (Befund d).
        """
        return set(self.gueltig) | {p for p, _ in self.defekt if p and "::" not in p}

    @property
    def alle_kennungen(self) -> set[str]:
        """Alle gefuehrten Kennungen (Datei-Pfade UND Test-Kennungen) — fuer den Listen-Diff."""
        return self.alle | set(self.tests) | {p for p, _ in self.defekt if p}


def _lies_frist(zelle: str) -> date | None:
    """`bis JJJJ-MM-TT` -> date; None, wenn die Zelle nicht lesbar ist (Befund, kein Absturz).

    Quelle des Praefix: Formatvorgabe der Test-Zeile (Bau E3b.5b-1). Der
    Prototyp E3b.5b-0 brach hier mit INTERNALERROR ab, weil `date.fromisoformat`
    das Wort "bis" nicht kennt; Konsequenz: hier wird geprueft, nie geworfen.
    """
    roh = zelle.strip()
    if roh.lower().startswith(QUARANTAENE_DATUM_PRAEFIX):
        roh = roh[len(QUARANTAENE_DATUM_PRAEFIX):].strip()
    try:
        return date.fromisoformat(roh)
    except ValueError:
        return None


def _parse_ausnahmen(text: str | None) -> Ausnahmen:
    """Die zwei Zeilenarten lesen; leer/fehlend = keine Ausnahme.

    Datei-Zeile (Datei laeuft nicht): `pfad | Grund | wieder rein, wenn`.
    Test-Zeile  (Test laeuft mit):     `pfad::testname | Grund | wieder rein, wenn |
                                        zustaendig | bis JJJJ-MM-TT`.

    Die Zeilenart entscheidet die Kennung (`::` = Test-Zeile), NICHT die
    Spaltenzahl — sonst waere eine Test-Zeile mit fehlender Spalte still eine
    "Datei-Zeile". Jede andere Spaltenzahl, jede leere Spalte und jede nicht
    lesbare Datumszelle ist KEINE gueltige Ausnahme, sondern Befund (d):
    ohne Grund/Wiedereinstieg bzw. ohne Zustaendigen/Frist waere die Liste ein
    stiller Ausweg aus dem Tor.
    """
    erg = Ausnahmen()
    if text is None:
        return erg
    for s in _zeilen(text):
        teile = [t.strip() for t in s.split("|")]
        kennung = teile[0] if teile else ""
        if "::" in kennung:
            if len(teile) != 5:
                erg.defekt.append((kennung, "Test-Zeile braucht genau fuenf Spalten "
                                           "`pfad::testname | Grund | wieder rein, wenn | "
                                           "zustaendig | bis JJJJ-MM-TT` (hat %s): %s"
                                           % (len(teile), s)))
                continue
            _k, grund, wieder, zustaendig, frist = teile
            leer = [n for n, w in (("Grund", grund), ("wieder rein, wenn", wieder),
                                   ("zustaendig", zustaendig), ("bis", frist)) if not w]
            if leer:
                erg.defekt.append((kennung, "leere Spalte %s: %s"
                                   % (", ".join(leer), s)))
                continue
            datei, _, testname = kennung.partition("::")
            if not datei or not testname:
                erg.defekt.append((kennung, "Test-Zeile ohne Datei oder Testnamen: "
                                   "%s" % s))
                continue
            bis = _lies_frist(frist)
            if bis is None:
                erg.defekt.append((kennung, "Datumszelle nicht lesbar (%r) — erwartet "
                                   "`bis JJJJ-MM-TT`: %s" % (frist, s)))
                continue
            if kennung in erg.tests:
                erg.defekt.append((kennung, "doppelte Test-Zeile: %s" % s))
                continue
            erg.tests[kennung] = TestZeile(kennung=kennung, datei=datei, grund=grund,
                                           wieder=wieder, zustaendig=zustaendig, bis=bis)
            continue
        pfad = kennung
        if len(teile) != 3:
            erg.defekt.append((pfad, "Datei-Zeile braucht genau drei Spalten `pfad | "
                                     "Grund | wieder rein, wenn` (hat %s): %s"
                                     % (len(teile), s)))
            continue
        _p, grund, wieder = teile
        if not pfad or not grund or not wieder:
            leer = [n for n, w in (("pfad", pfad), ("Grund", grund),
                                   ("wieder rein, wenn", wieder)) if not w]
            erg.defekt.append((pfad, "leere Spalte %s: %s" % (", ".join(leer), s)))
            continue
        if pfad in erg.gueltig:
            erg.defekt.append((pfad, "doppelte Ausnahme-Zeile: %s" % s))
            continue
        erg.gueltig[pfad] = (grund, wieder)
    return erg


@dataclass
class Listen:
    """Die Listen-Datei eines Baums (A oder K), roh gelesen."""
    ausnahmen: Ausnahmen
    ausnahmen_da: bool = False    # False = Ausnahme-Liste fehlt im Baum

    def kategorien(self, pfad: str) -> list[str]:
        """In welchen Listen steht `pfad`? Leer = die Datei laeuft (keine Ausnahme)."""
        kat = []
        if pfad in self.ausnahmen.alle:
            kat.append("Ausnahme-Liste")
        if pfad in INFRA_AUSNAHME:
            kat.append("Infra")
        return kat

    def alle_zeilen(self) -> set[str]:
        return self.ausnahmen.alle_kennungen | set(INFRA_AUSNAHME)


def lies_listen(root: Path) -> Listen:
    """Die Ausnahme-Liste aus `<root>` lesen — fehlend wird VERMERKT, nicht entschieden.

    Das Urteil faellt beim Aufrufer: `bau_auswahl`/`check` halten den
    Dead-Green-Riegel (leere Auswahl), `delta_befunde` wertet A und K zusammen.
    """
    root = Path(root)
    aus_t = _lies_text(root / AUSNAHMEN_REL)
    return Listen(ausnahmen=_parse_ausnahmen(aus_t), ausnahmen_da=aus_t is not None)


def _lauf_menge(dateien: Iterable[str], listen: Listen) -> set[str]:
    """Testdateien, die laufen: alle minus GUELTIGE Datei-Zeilen der
    Ausnahme-Liste minus INFRA_AUSNAHME. Reine Mengen-Rechnung, ohne Urteil ueber
    fehlende Listen (das trifft `bau_auswahl` bzw. der Aufrufer)."""
    return set(dateien) - set(listen.ausnahmen.gueltig) - set(INFRA_AUSNAHME)


def bau_auswahl(root: Path) -> list[str]:
    """Die EINE Quelle der Test-Auswahl: sortierte repo-relative POSIX-Pfade unter
    `<root>/tests/`, die laufen (`_test_dateien` minus gueltige
    Datei-Zeilen der Ausnahme-Liste minus INFRA_AUSNAHME).

    Fail-closed (ListenFehler, nie still leer):
      * eine Liste ist unlesbar,
      * das Ergebnis ist leer — ein Lauf darueber waere falsch-gruen.
    Die Ausnahme-Liste darf fehlen oder leer sein (keine Ausnahme).
    """
    root = Path(root)
    listen = lies_listen(root)
    lauf = sorted(_lauf_menge(_test_dateien(root), listen))
    if not lauf:
        raise ListenFehler("Auswahl ist leer (keine laufende Testdatei unter %s) — ein "
                           "Lauf darueber waere falsch-gruen." % (root / "tests"))
    return lauf


def diff_auswahl(root: Path, basis: str) -> list[str]:
    """Wie landen: Drei-Punkte-Diff gegen HEAD, plus Kern-Test bei AGENTS.md.

    Nur Standardbibliothek: auf hosted ohne ticket_sitzung-Abhaengigkeiten.
    Leerer Diff ist erlaubt; eine unlesbare Gesamtliste oder Git-Fehler nicht.
    """
    root = Path(root)
    auswahl = set(bau_auswahl(root))
    try:
        res = _git(root, ["-c", "core.quotePath=false", "diff", "--name-only",
                          f"{basis}...HEAD"])
    except OSError as exc:
        raise ListenFehler(f"Diff nicht lesbar: {exc}") from exc
    if res.returncode:
        raise ListenFehler(f"Diff gegen {basis} nicht lesbar: {res.stderr.strip()}")
    geaendert = res.stdout.splitlines()
    treffer = set()
    for pfad in geaendert:
        if pfad in auswahl:
            treffer.add(pfad)
        elif pfad.startswith("scripts/") and pfad.endswith(".py"):
            stamm = Path(pfad).stem
            treffer.update(t for t in auswahl
                           if t.startswith(f"tests/test_{stamm}") and t.endswith(".py"))
    if "AGENTS.md" in geaendert:
        if KERNTEST not in auswahl or not (root / KERNTEST).is_file():
            raise ListenFehler(
                f"AGENTS.md ist geaendert, aber der Kern-Test {KERNTEST} fehlt oder "
                "ist von der Auswahl ausgenommen — ein Lauf ohne ihn waere falsch-gruen.")
        treffer.add(KERNTEST)
    return sorted(t for t in treffer if t in auswahl and (root / t).is_file())


def cmd_diff_auswahl(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    try:
        auswahl = diff_auswahl(root, args.basis)
        with open(args.ausgabe, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("".join(p + "\n" for p in auswahl))
    except (ListenFehler, OSError, UnicodeError) as exc:
        _befund_fatal(str(exc))
    print(len(auswahl))
    return EX_SAUBER


def _befund_fatal(text: str) -> None:
    sys.stderr.write("ABBRUCH: " + text.rstrip() + "\n")
    raise SystemExit(EX_BEFUND)


def _ausfall_fatal(text: str) -> None:
    text = text.encode("ascii", "backslashreplace").decode("ascii")
    sys.stderr.write("AUSFALL: " + text.rstrip() + "\n")
    raise SystemExit(EX_AUSFALL)


def quarantaene_aktiv(ausnahmen: Ausnahmen, heute: date) -> dict[str, TestZeile]:
    """Test-Zeilen, deren Frist am `heute` noch laeuft (Randtag zaehlt mit).

    Quelle der Randtag-Regel: Hans 2026-10-25 "Frist 7 Tage, danach zaehlt nur
    dieser Test wieder blockierend" (C2) — das Datum IST der letzte Quarantaene-
    Tag, nicht der erste freie. Konsequenz bei `>` statt `>=`: ein Eintrag mit
    heute als Frist waere am Aufnahmetag selbst schon wieder blockierend.
    """
    return {k: z for k, z in ausnahmen.tests.items() if z.bis >= heute}


def quarantaene_abgelaufen(ausnahmen: Ausnahmen, heute: date) -> list[TestZeile]:
    """Test-Zeilen, deren Frist vorbei ist — sie zaehlen wieder voll (C2)."""
    return [z for _k, z in sorted(ausnahmen.tests.items()) if z.bis < heute]


def lies_quarantaene(pfad: Path, heute: date) -> tuple[
        dict[str, TestZeile], list[TestZeile], list[tuple[str, str]]]:
    """Quarantaene-Zeilen einer Liste lesen: (aktiv, abgelaufen, defekt).

    EIN Ort fuer Waechter UND `tests/conftest.py` (Ein-Werkzeug-Prinzip): der
    Hook baut keinen zweiten Parser. Datei fehlt = keine Quarantaene (leer);
    unlesbar = ListenFehler (der Hook warnt laut, der Waechter bricht fail-closed ab).
    """
    ausnahmen = _parse_ausnahmen(_lies_text(Path(pfad)))
    return (quarantaene_aktiv(ausnahmen, heute),
            quarantaene_abgelaufen(ausnahmen, heute),
            list(ausnahmen.defekt))


def testzeilen_befunde(root: Path, listen: "Listen") -> list[tuple[str, str]]:
    """Befunde zu Test-Zeilen, die IMMER gelten (auch ohne eigenen Diff).

    Gemeldet wird, was eine Test-Zeile wirkungslos oder widerspruechlich macht:
      * die Datei der Test-Zeile laeuft NICHT (nicht in `bau_auswahl`, z. B. Infra oder kein Testmodul) — dann laeuft der Test nie; eine ganze
        Datei gehoert nur als Datei-Zeile her, wenn sie vorher nicht lief (Regel
        R-Datei),
      * die Datei existiert nicht mehr (umbenannt/geloescht -> Zeile nachziehen),
      * die Datei steht selbst als ganze Datei auf der Liste (sie laeuft dann
        gar nicht — die Test-Zeile ist widerspruechlich).
    """
    root = Path(root)
    aus = listen.ausnahmen
    befund: list[tuple[str, str]] = []
    lauf = _lauf_menge(_test_dateien(root), listen) if aus.tests else set()
    for kennung, zeile in sorted(aus.tests.items()):
        if not (root / zeile.datei).is_file():
            befund.append((kennung, "Datei %s fehlt — umbenannt/geloescht? Zeile "
                                    "nachziehen oder entfernen" % zeile.datei))
        elif zeile.datei in aus.gueltig:
            befund.append((kennung, "die Datei %s steht selbst als ganze Datei auf der "
                                    "Liste (sie laeuft nicht) — Test-Zeile entfernen "
                                    "oder Datei-Zeile pruefen" % zeile.datei))
        elif zeile.datei not in lauf:
            befund.append((kennung, "die Datei %s laeuft nicht (nicht in der Auswahl: "
                                    "Infra oder kein Testmodul) — eine "
                                    "Test-Zeile gilt nur fuer Tests, die laufen"
                                    % zeile.datei))
    return befund


def ist_testdatei(rel: str, python_files: Sequence[str], norecurse: Sequence[str]) -> bool:
    """Gehoert der repo-relative POSIX-Pfad zur Partitionsbasis (= `_test_dateien`)?

    Flach `tests/*.py` immer (inkl. conftest.py/Fixture-Module, wie die Partition);
    in Unterordnern nur pytest-Testmodule (python_files) ausserhalb norecursedirs.
    Dieselbe Regel wie `_test_dateien`, nur fuer einen einzelnen Pfad — Delta und
    Bestand sehen damit genau dieselbe Menge (kein zweiter Massstab).
    """
    teile = rel.split("/")
    if len(teile) < 2 or teile[0] != "tests" or not rel.endswith(".py"):
        return False
    innen = teile[1:]
    if len(innen) == 1:
        return True
    if any(fnmatch(seg, m) for seg in innen[:-1] for m in norecurse):
        return False
    return any(fnmatch(innen[-1], m) for m in python_files)


def _test_dateien(root: Path = REPO_ROOT) -> set[str]:
    """Alle pytest-sammelbaren Testdateien unter `<root>/tests/` als repo-relative POSIX.

    = flache `tests/*.py` (die Partitionsbasis, inkl. conftest.py und
    _sperrtafel_fixture.py) UNION rekursive Testmodule in Unterordnern (Haertung).
    Nicht-Test-Helfer in Unterordnern (z.B. tests/fixtures/*.py) bleiben draussen.
    """
    root = Path(root)
    tests = root / "tests"
    python_files, norecurse = _pytest_muster(root)
    gefunden: set[str] = set()
    if not tests.is_dir():
        return gefunden
    for p in sorted(tests.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        if ist_testdatei(rel, python_files, norecurse):
            gefunden.add(rel)
    return gefunden


# --------------------------------------------------------------------------- #
# Bestand (check)
# --------------------------------------------------------------------------- #

def bestand_befunde(root: Path, listen: Listen) -> dict[str, list]:
    """Ausnahme-Listen des ganzen Bestands von `<root>` — Grundlage von check UND der
    Zaehlzeile "Befunde ausserhalb des Diffs" im Tor. Eine Datei in keiner Liste ist
    KEIN Befund mehr: sie laeuft (Schluessel `laufen`)."""
    root = Path(root)
    dateien = _test_dateien(root)
    aus, infra = listen.ausnahmen.alle, set(INFRA_AUSNAHME)

    def anzahl(d: str) -> int:
        return (d in aus) + (d in infra)

    doppelt = sorted(d for d in dateien if anzahl(d) > 1)
    mengen = (aus, infra)
    overlap: set[str] = set()
    for i, x in enumerate(mengen):
        for y in mengen[i + 1:]:
            overlap |= x & y
    listen_overlap = sorted(overlap - set(doppelt))
    verwaist = sorted(e for e in (aus | infra) if not (root / e).is_file())
    return {"doppelt": doppelt,
            "listen_overlap": listen_overlap, "verwaist": verwaist,
            "ausnahme_defekt": list(listen.ausnahmen.defekt),
            "testzeilen": testzeilen_befunde(root, listen),
            "dateien": sorted(dateien),
            "laufen": sorted(_lauf_menge(dateien, listen))}


def cmd_auswahl(args: argparse.Namespace) -> int:
    """`bau_auswahl(<root>)` nach `--ausgabe` schreiben, Zahl auf stdout (Exit 0 / 2)."""
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    ziel = Path(args.ausgabe)
    try:
        auswahl = bau_auswahl(root)
    except ListenFehler as exc:
        _befund_fatal(str(exc))
    try:
        # newline="\n": dieselbe Datei auf jedem Laeufer (pytest liest @argfile zeilenweise).
        with open(ziel, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(p + "\n" for p in auswahl))
    except OSError as exc:
        _befund_fatal("Auswahl-Datei %s nicht schreibbar: %s" % (ziel, exc))
    print(len(auswahl))
    return EX_SAUBER


def cmd_check(_args: argparse.Namespace) -> int:
    if not TESTS.is_dir():
        _befund_fatal("tests/-Ordner fehlt: %s" % TESTS)

    # Dead-Green-Riegel: leere Auswahl = fatal (bau_auswahl).
    try:
        bau_auswahl(REPO_ROOT)
        listen = lies_listen(REPO_ROOT)
    except ListenLeseFehler as exc:
        _ausfall_fatal(str(exc))
    except ListenFehler as exc:
        _befund_fatal(str(exc))
    b = bestand_befunde(REPO_ROOT, listen)

    print("testgate_klassen check — %s Testdatei(en) unter %s"
          % (len(b["dateien"]), TESTS))
    print("Laufen: %s · nicht laufend: Ausnahme-Liste %s · "
          "Infra-Ausnahme %s"
          % (len(b["laufen"]), len(listen.ausnahmen.alle),
             len(INFRA_AUSNAHME)))
    print("Quarantaene-Test-Zeilen (laufen mit, blockieren bis zur Frist nicht): %s"
          % len(listen.ausnahmen.tests))

    print("\n(b) doppelt gefuehrt — Datei in mehr als einer Liste: %s" % len(b["doppelt"]))
    for d in b["doppelt"]:
        print("    !! %s" % d)
    if b["listen_overlap"]:
        print("    Listen-Ueberschneidung (auch ohne Datei): %s"
              % ", ".join(b["listen_overlap"]))
    print("\n(c) verwaiste Listen-Zeile — gefuehrt, aber keine Datei: %s" % len(b["verwaist"]))
    for e in b["verwaist"]:
        print("    ? %s  -> Datei umbenannt/geloescht? Zeile nachziehen" % e)
    print("\n(d) Ausnahme-Zeile ohne Grund oder Wiedereinstieg: %s" % len(b["ausnahme_defekt"]))
    for pfad, grund in b["ausnahme_defekt"]:
        print("    # %s  -> %s" % (pfad or "(ohne Pfad)", grund))
    print("\n(e) Test-Zeile, die nicht wirken kann (Datei fehlt / laeuft nicht / "
          "Datei selbst ausgenommen): %s" % len(b["testzeilen"]))
    for kennung, grund in b["testzeilen"]:
        print("    # %s  -> %s" % (kennung, grund))

    befunde = (len(b["doppelt"]) + len(b["listen_overlap"])
               + len(b["verwaist"]) + len(b["ausnahme_defekt"])
               + len(b["testzeilen"]))
    print("\nSumme Befunde: %s" % befunde)
    if befunde:
        print("Ausnahme-Listen NICHT sauber — fail-closed rot (Exit %s)." % EX_BEFUND)
        return EX_BEFUND
    print("Ausnahme-Listen sauber — jede andere Testdatei laeuft automatisch mit. Exit 0.")
    return EX_SAUBER


# --------------------------------------------------------------------------- #
# Delta (eigener Diff) — der Listen-Waechter des Tors
# --------------------------------------------------------------------------- #

Entry = tuple[str, str, "str | None"]


def delta_befunde(entries: Iterable[Entry], a_root: Path, k_root: Path,
                  a_dateien: Iterable[str] | None = None) -> dict:
    """Listen-Waechter ueber den EIGENEN Diff A (Basis/M0) -> K (Kandidat).

    `entries` = Rueckgabe von `testgate._git_diff_entries` (Status, Pfad, Zielpfad
    bei R/C). Gelesen werden die zwei Listen aus BEIDEN Baeumen (so ist "Zeile im
    eigenen Diff gesetzt" feststellbar), der Testdatei-Bestand aus K und der aus A:
    `a_dateien` (repo-relative POSIX-Testdateien der Basis, von `cmd_delta` real aus
    `git ls-tree` geholt); fehlt der Wert, wird `<a_root>/tests` gescannt (A ist dann
    ein voller Baum, z. B. der Worktree von M0 im Tor).

    Seit der Umkehr (W-TESTGATE-KLASSEN-1) laeuft jede nicht ausgenommene Datei mit;
    "lief in A" heisst "stand in der Auswahl von A" (`_lauf_menge` ueber A).

    Blockierende Befunde (`befunde`, jede mit `art`, `pfad`, `text`):
      b   geloeschte Testdatei (D, Quelle von R) steht in K noch in einer Liste,
          oder eine Listen-Zeile des eigenen Diffs zeigt auf keine Datei
      b2  Regel R-Datei: eine Datei, die in A lief, laeuft in K nicht mehr, obwohl
          sie noch existiert — als ganze Datei in die Ausnahme-Liste gesetzt, in die
          per pytest.ini aus dem Muster genommen; ebenso
          eine in A laufende Datei, die git als umbenannt meldet und deren neuer
          Pfad nicht laeuft. Neue Dateien (in A nicht vorhanden) duerfen als
          Datei-Zeile ausgenommen werden.
      c   Datei/Zeile des eigenen Diffs in mehr als einer Liste
      d   Ausnahme-Zeile ohne Grund/Wiedereinstieg bzw. Test-Zeile ohne
          Zustaendigen/Frist oder mit unlesbarer Datumszelle — IMMER, auch ohne
          Diff der Zeile
      e   Test-Zeile, die nicht wirken kann (Datei fehlt, laeuft nicht oder ist
          selbst als ganze Datei ausgenommen) — IMMER, auch ohne Diff
    `ausserhalb` = Zahl der Bestands-Befunde von K ausserhalb des eigenen Diffs
    (fremde Altlasten; blockiert nie).

    Nicht anwendbar (`anwendbar` False, laute Zeile beim Aufrufer) nur, wenn
    WEDER A NOCH K die Ausnahme-Liste tragen: dann ist der Baum kein Testgate-
    Listen-Baum (Bau-System-main traegt sie immer).
    Unlesbare Listen -> ListenFehler (Aufrufer: fail-closed).
    """
    a_root, k_root = Path(a_root), Path(k_root)
    entries = list(entries)
    a = lies_listen(a_root)
    k = lies_listen(k_root)
    erg: dict = {"anwendbar": True, "hinweis": None, "befunde": [], "ausserhalb": 0,
                 "ausserhalb_pfade": []}
    if not a.ausnahmen_da and not k.ausnahmen_da:
        erg["anwendbar"] = False
        erg["hinweis"] = ("Baum ohne %s (A und K) — Listen-Waechter nicht anwendbar, "
                          "kein Testgate-Listen-Baum." % AUSNAHMEN_REL)
        return erg

    befunde: list[dict] = []
    gesehen: set[tuple[str, str]] = set()

    def befund(art: str, pfad: str, text: str) -> None:
        if (art, pfad) in gesehen:
            return
        gesehen.add((art, pfad))
        befunde.append({"art": art, "pfad": pfad, "text": text})

    a_bestand = set(_test_dateien(a_root) if a_dateien is None else a_dateien)
    a_lauf = _lauf_menge(a_bestand, a)
    k_lauf = _lauf_menge(_test_dateien(k_root), k)

    # Pfade des eigenen Diffs: Dateien aus entries + jede Listen-Zeile, die sich
    # zwischen A und K geaendert hat (hinzu, weg oder Liste gewechselt).
    diff_pfade: set[str] = set()
    geloescht: list[str] = []
    umbenannt: list[tuple[str, str]] = []   # (alt, neu) aus Status R
    for status, pfad, ziel in entries:
        art = (status or "?")[0]
        if art in ("R", "C"):
            if ziel:
                diff_pfade.add(ziel)
            if art == "R":
                geloescht.append(pfad)
                if ziel:
                    umbenannt.append((pfad, ziel))
            diff_pfade.add(pfad)
        elif art == "D":
            geloescht.append(pfad)
            diff_pfade.add(pfad)
        else:  # A, M, T, U, X ... -> Pfad liegt in K vor
            diff_pfade.add(pfad)
    for p in a.alle_zeilen() | k.alle_zeilen():
        if a.kategorien(p) != k.kategorien(p):
            diff_pfade.add(p)

    # (b) geloeschte Datei noch gelistet — und jede im eigenen Diff neu gesetzte
    # Listen-Zeile ohne Datei (Tippfehler); der Rest zaehlt ausserhalb.
    for p in geloescht:
        if not (k_root / p).is_file() and k.kategorien(p):
            befund("b", p, "Datei geloescht, Zeile steht noch in %s — Zeile entfernen"
                   % ", ".join(k.kategorien(p)))
    for p in sorted(diff_pfade):
        if k.kategorien(p) and not (k_root / p).is_file():
            befund("b", p, "Zeile in %s, aber keine Datei — Pfad pruefen oder Zeile "
                   "entfernen" % ", ".join(k.kategorien(p)))
    # (b2) Regel R-Datei — eine Datei, die in A lief, laeuft in K nicht mehr.
    # Geprueft wird OHNE den Testdatei-Filter des Kandidaten (Audit-R1, gpt-6.1-sol):
    # die Welle koennte die Datei per pytest.ini (norecursedirs/python_files) aus dem
    # Muster nehmen — sie fiele still aus der Auswahl. Massgeblich ist allein: Datei
    # lief in A, existiert in K noch, laeuft in K nicht.
    #
    # Was dieser Abschnitt erkennt (W-SCHLANK-W3B-E3b5b-1, Audit-R2):
    #   * denselben Pfad: als ganze Datei in die Ausnahme-Liste
    #     gesetzt, oder aus dem Testmuster genommen (Schleife unten),
    #   * Umbenennung/Verschiebung: NUR wenn git sie als Rename meldet (Status R,
    #     z. B. `git mv`) — alter Pfad lief in A, neuer Pfad laeuft in K nicht
    #     (zweite Schleife).
    # Bewusst NICHT erkannt: Loeschen und Neuanlegen unter neuem Namen mit
    # geaendertem Inhalt — git sieht dann D + A ohne Rename-Erkennung. Das ist
    # inhaltlich nicht von "fremde Datei geloescht, andere neu ausgenommen" zu
    # unterscheiden; ein Raten ueber den Dateinamen wuerde falsche Befunde fuer
    # fremde Sets erzeugen. Die Grenze bleibt benannt statt still (kein stilles
    # Limit): ein solcher Fall kann die Regel umgehen, er faellt hier nicht auf.
    for p in sorted(a_lauf - k_lauf):
        if not (k_root / p).is_file():
            continue
        if p in k.ausnahmen.gueltig:
            # Regel R-Datei: eine Datei, die lief, wird NIE als ganze Datei
            # ausgenommen — auch nicht mit Grund. Ein Wackler gehoert als Test-Zeile
            # mit Zustaendigem und Frist in die Liste; ein dauerhaft roter Test wird
            # repariert.
            text = ("lief bisher und wurde als ganze Datei in die Ausnahme-Liste "
                    "gesetzt — eine Datei, die lief, wird nie als ganze Datei "
                    "ausgenommen (Regel R-Datei). Ein Wackel-Test gehoert als "
                    "Test-Zeile `%s::<testname>` mit Zustaendigem und Frist in die "
                    "Liste; ein dauerhaft roter Test wird repariert" % p)
        else:
            text = ("lief bisher und laeuft nicht mehr, obwohl die Datei existiert "
                    "(Testmuster/pytest.ini oder Infra geaendert?) — faellt unbemerkt "
                    "aus der Auswahl; ein Wackel-Test gehoert als Test-Zeile in die "
                    "Ausnahme-Liste (Regel R-Datei)")
        befund("b2", p, text)
    for alt, neu in umbenannt:
        if alt not in a_lauf or not (k_root / neu).is_file() or neu in k_lauf:
            continue
        if neu in k.ausnahmen.gueltig:
            # Regel R-Datei: alt lief in A, der neue Pfad steht als ganze Datei in der
            # Ausnahme-Liste — gleiche Wirkung wie am gleichen Pfad (oben). Ein Eintrag,
            # der schon in A fuer alt in der Ausnahme-Liste stand, hat alt nicht in der
            # Auswahl von A und kommt hier nie an.
            befund("b2", neu, "umbenannt/verschoben aus der laufenden Datei %s und der "
                   "neue Pfad als ganze Datei in die Ausnahme-Liste gesetzt — eine Datei, "
                   "die lief, wird nie als ganze Datei ausgenommen (Regel R-Datei). "
                   "Ein Wackel-Test gehoert als Test-Zeile `%s::<testname>` mit "
                   "Zustaendigem und Frist in die Liste; ein dauerhaft roter Test wird "
                   "repariert" % (alt, neu))
            continue
        befund("b2", neu, "umbenannt/verschoben aus der laufenden Datei %s, der neue Pfad "
               "laeuft nicht (Infra oder ausserhalb des Testmusters unter "
               "tests/) — eine ganze Datei aus der Auswahl nehmen ist nie erlaubt, "
               "Regel R-Datei" % alt)
    # (c) doppelt — nur Pfade des eigenen Diffs (der Rest zaehlt ausserhalb)
    for p in sorted(diff_pfade):
        if len(k.kategorien(p)) > 1:
            befund("c", p, "in mehr als einer Liste: %s — hoechstens eine waehlen"
                   % ", ".join(k.kategorien(p)))
    # (d) Ausnahme-Zeile ohne Grund/Wiedereinstieg — immer
    for p, grund in k.ausnahmen.defekt:
        befund("d", p or "(ohne Pfad)", "Ausnahme-Zeile ungueltig: " + grund)
    # (e) Test-Zeile, die nicht wirken kann — immer (Beispiel 6: eine fehlerhafte
    # Zeile ist ein Befund des Waechters, nie ein stiller Durchlass)
    for kennung, text in testzeilen_befunde(k_root, k):
        befund("e", kennung, "Test-Zeile wirkt nicht: " + text)

    # Zaehlzeile: Bestands-Befunde von K ausserhalb des eigenen Diffs.
    blockiert = {p for _art, p in gesehen}
    bestand = bestand_befunde(k_root, k)
    aussen = set()
    for schluessel in ("doppelt", "listen_overlap", "verwaist"):
        for p in bestand[schluessel]:
            if p not in blockiert and p not in diff_pfade:
                aussen.add((schluessel, p))
    erg["befunde"] = befunde
    erg["ausserhalb"] = len(aussen)
    erg["ausserhalb_pfade"] = sorted(p for _s, p in aussen)
    return erg


def _git(repo: Path, args: Sequence[str], env=None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="surrogateescape", check=False, env=env, **verborgen_kwargs())


def _diff_entries_arbeitsbaum(repo: Path, basis: str) -> list[Entry]:
    """Eigener Diff fuer die Hand: Merge-Basis -> Arbeitsbaum (versionierte
    Aenderungen) plus unversionierte, nicht ignorierte Dateien als Status A.
    Dasselbe Format wie `testgate._git_diff_entries`."""
    import git_lesen
    try:
        with git_lesen.mit_index_kopie(repo) as env:
            res = _git(repo, ["diff", "--name-status", "-z", "--find-renames", basis], env=env)
    except git_lesen.IndexKopieFehler as exc:
        raise ListenFehler("Diff nicht lesbar: %s" % exc) from exc
    if res.returncode != 0:
        raise ListenFehler("Diff gegen %s nicht lesbar: %s" % (basis, res.stderr.strip()))
    tokens = res.stdout.split("\0")
    entries: list[Entry] = []
    i = 0
    while i < len(tokens) and tokens[i]:
        status = tokens[i]
        if status.startswith(("R", "C")):
            if i + 2 >= len(tokens):
                raise ListenFehler("Rename-Eintrag im Diff unvollstaendig")
            entries.append((status, tokens[i + 1], tokens[i + 2]))
            i += 3
        else:
            if i + 1 >= len(tokens):
                raise ListenFehler("Diff-Eintrag unvollstaendig")
            entries.append((status, tokens[i + 1], None))
            i += 2
    neu = _git(repo, ["ls-files", "--others", "--exclude-standard", "-z"])
    if neu.returncode != 0:
        raise ListenFehler("unversionierte Dateien nicht lesbar: %s" % neu.stderr.strip())
    for p in neu.stdout.split("\0"):
        if p:
            entries.append(("A", p.replace("\\", "/"), None))
    return entries


def _basis_test_dateien(repo: Path, basis: str, a_root: Path) -> set[str]:
    """Testdateien der Merge-Basis real aus `git ls-tree` (nicht aus K geraten): die
    Pfade unter `tests/`, gefiltert mit dem Testmuster aus `<a_root>/pytest.ini` (dort
    liegt die pytest.ini der Basis). Grundlage fuer "lief in A" (Regel R-Datei)."""
    res = _git(repo, ["ls-tree", "-r", "-z", "--name-only", basis, "--", "tests"])
    if res.returncode != 0:
        raise ListenFehler("Testdateien der Merge-Basis %s nicht lesbar: %s"
                           % (basis[:12], res.stderr.strip()))
    python_files, norecurse = _pytest_muster(a_root)
    return {p for p in res.stdout.split("\0")
            if p and ist_testdatei(p, python_files, norecurse)}


def cmd_delta(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve() if args.repo else REPO_ROOT
    mb = _git(repo, ["merge-base", args.gegen, "HEAD"])
    if mb.returncode != 0 or not mb.stdout.strip():
        _befund_fatal("Merge-Basis von %s und HEAD nicht bestimmbar: %s"
                      % (args.gegen, mb.stderr.strip()))
    basis = mb.stdout.strip()
    try:
        entries = _diff_entries_arbeitsbaum(repo, basis)
        with tempfile.TemporaryDirectory(prefix="testgate-klassen-a-") as td:
            a_root = Path(td)
            # A-Seite: die zwei Listen und pytest.ini der Merge-Basis (mehr liest
            # delta_befunde aus A nicht). Fehlt eine dort, fehlt sie auch hier.
            for rel in LISTEN_REL + ("pytest.ini",):
                res = _git(repo, ["show", "%s:%s" % (basis, rel)])
                if res.returncode == 0:
                    ziel = a_root / rel
                    ziel.parent.mkdir(parents=True, exist_ok=True)
                    ziel.write_text(res.stdout, encoding="utf-8")
            erg = delta_befunde(entries, a_root, repo,
                                a_dateien=_basis_test_dateien(repo, basis, a_root))
    except ListenFehler as exc:
        _befund_fatal(str(exc))
    print("testgate_klassen delta — gegen %s (Merge-Basis %s), %s Delta-Eintrag(e)"
          % (args.gegen, basis[:12], len(entries)))
    if not erg["anwendbar"]:
        print("HINWEIS: " + erg["hinweis"])
        return EX_SAUBER
    for b in erg["befunde"]:
        print("    ! (%s) %s  -> %s" % (b["art"], b["pfad"], b["text"]))
    print("Befunde im Delta: %s · ausserhalb des Diffs: %s (blockiert nie)"
          % (len(erg["befunde"]), erg["ausserhalb"]))
    if erg["befunde"]:
        print("Listen-Waechter rot (Exit %s)." % EX_BEFUND)
        return EX_BEFUND
    print("Listen-Waechter gruen — kein Befund im eigenen Diff. Exit 0.")
    return EX_SAUBER


# --------------------------------------------------------------------------- #
# Schwer (W-TESTBAU-KRITERIUM-1) — Begruendungspflicht schwerer Tests, rein lesend
# --------------------------------------------------------------------------- #
#
# Kriterium (regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md (d), Plan BAUPLAN_SYS-TESTBAU-01_wackeln-und-last.md):
#   * eine NEUE oder GEAENDERTE Testdatei, die Kindprozesse startet (direkt oder ueber den
#     Import einer anderen Datei unter tests/, die das tut), traegt die Marke
#     `pytest.mark.schwer(warum_nicht_leichter="…", zustaendig="…")` — je Datei
#     (`pytestmark`) oder an jedem ihrer Tests;
#   * ein Test, der laut Messstand (scripts/schwer_messung.py) in BEIDEN Fenstern ueber der
#     Grenze liegt, traegt sie, wenn seine Datei geaendert ist (am Test, an der Klasse oder
#     je Datei). Nur ein Fenster: Hinweis.
# Rot NUR fuer geaenderte Dateien; nicht geaenderte, die das Zeit-Kriterium reissen: Hinweis
# mit Dateiname. Kein Testlauf, kein Import der Testdatei: alles per `ast`, darum wackelt die
# Pruefung nicht. Kein Test wird wegen seiner Dauer rot, nur die fehlende Begruendung.
# Grenzen (benannt, kein stilles Limit): Kindprozesse, die nur ein Produkt-Skript startet,
# sieht die Erkennung nicht (dafuer gibt es den Zeit-Ausloeser); Marken in `pytest.param(...,
# marks=...)` zaehlen nicht; der H7-Hinweis zaehlt nur Aufrufe namens `_pid_alive`.

SCHWER_PFLICHT = ("warum_nicht_leichter", "zustaendig")
SCHWER_FORM = ('pytestmark = pytest.mark.schwer(warum_nicht_leichter="…", zustaendig="…") '
               "(je Datei) oder @pytest.mark.schwer(...) am Test")

#: Aufrufe, die einen Kindprozess starten (Modul -> Namen). Quelle: Python-Doku subprocess,
#: os ("Process Management"), asyncio-subprocess, multiprocessing, concurrent.futures, pty.
PROZESS_AUFRUFE = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput",
                   "getstatusoutput"},
    "os": {"system", "popen", "startfile", "fork", "forkpty", "posix_spawn", "posix_spawnp",
           "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
           "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp",
           "spawnvpe"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
    "multiprocessing": {"Process", "Pool"},
    "concurrent.futures": {"ProcessPoolExecutor"},
    "pty": {"spawn"},
}


def _lies_quelle(pfad: Path) -> str:
    """Quelltext einer Testdatei; `utf-8-sig`, weil tests/test_pruefer_rotation.py mit BOM beginnt."""
    return Path(pfad).read_text(encoding="utf-8-sig")


def _dotted(knoten: ast.AST) -> str | None:
    teile = []
    while isinstance(knoten, ast.Attribute):
        teile.append(knoten.attr)
        knoten = knoten.value
    if isinstance(knoten, ast.Name):
        teile.append(knoten.id)
        return ".".join(reversed(teile))
    return None


def _ist_schwer_ausdruck(knoten: ast.AST) -> bool:
    """`pytest.mark.schwer` bzw. `mark.schwer` (ohne Aufruf)."""
    name = _dotted(knoten)
    return bool(name) and (name == "mark.schwer" or name.endswith(".mark.schwer"))


def _schwer_marken(knoten: ast.AST) -> list[list[str]]:
    """Alle schwer-Marken in einem Ausdruck (auch in einer Liste/einem Tupel), je Marke die Liste
    ihrer Maengel (leer = gueltig). Mangel-Text nennt Feld und Art: fehlt / leer / kein Text."""
    if isinstance(knoten, (ast.List, ast.Tuple)):
        aus: list[list[str]] = []
        for el in knoten.elts:
            aus.extend(_schwer_marken(el))
        return aus
    if isinstance(knoten, ast.Call) and _ist_schwer_ausdruck(knoten.func):
        kw = {k.arg: k.value for k in knoten.keywords if k.arg}
        maengel = []
        for feld in SCHWER_PFLICHT:
            wert = kw.get(feld)
            if wert is None:
                maengel.append("%s fehlt" % feld)
            elif not (isinstance(wert, ast.Constant) and isinstance(wert.value, str)):
                maengel.append("%s ist kein Text (Variable oder Ausdruck)" % feld)
            elif not wert.value.strip():
                maengel.append("%s ist leer" % feld)
        return [maengel]
    if _ist_schwer_ausdruck(knoten):
        return [["%s fehlt" % f for f in SCHWER_PFLICHT]]
    return []


@dataclass
class SchwerDatei:
    """Was `ast` aus einer Testdatei liest: Marken (je Datei/Klasse/Test), Prozess-Aufrufe,
    importierte Module und `_pid_alive`-Aufrufe."""
    datei_marken: list[list[str]] = field(default_factory=list)
    klassen_marken: dict[str, list[list[str]]] = field(default_factory=dict)
    test_marken: dict[str, list[list[str]]] = field(default_factory=dict)  # "f" / "Klasse::f"
    prozess: list[str] = field(default_factory=list)          # "subprocess.run (Z. 12)"
    importe: list[tuple[int, str, tuple[str, ...]]] = field(default_factory=list)
    pid_alive: int = 0


def lies_schwer_datei(quelle: str) -> SchwerDatei:
    """Liest eine Testdatei per `ast` (SyntaxError geht an den Aufrufer)."""
    baum = ast.parse(quelle)
    erg = SchwerDatei()
    modul_alias: dict[str, str] = {}      # sp -> subprocess
    name_alias: dict[str, str] = {}       # r -> subprocess.run
    for k in ast.walk(baum):
        if isinstance(k, ast.Import):
            for a in k.names:
                if a.asname:
                    modul_alias[a.asname] = a.name
                else:
                    kopf = a.name.split(".")[0]
                    modul_alias.setdefault(kopf, kopf)
                erg.importe.append((0, a.name, ()))
        elif isinstance(k, ast.ImportFrom):
            for a in k.names:
                if k.module and k.level == 0:
                    name_alias[a.asname or a.name] = "%s.%s" % (k.module, a.name)
            erg.importe.append((k.level, k.module or "", tuple(a.name for a in k.names)))
    for k in ast.walk(baum):
        if not isinstance(k, ast.Call):
            continue
        if (isinstance(k.func, ast.Attribute) and k.func.attr == "_pid_alive") \
                or (isinstance(k.func, ast.Name) and k.func.id == "_pid_alive"):
            erg.pid_alive += 1      # auch `gs._wl()._pid_alive(pid)` (Basis ist ein Aufruf)
        roh = _dotted(k.func)
        if roh is None:
            continue
        kopf, _, rest = roh.partition(".")
        if kopf in name_alias:
            voll = name_alias[kopf] + ("." + rest if rest else "")
        elif kopf in modul_alias:
            voll = modul_alias[kopf] + ("." + rest if rest else "")
        else:
            continue
        modul, _, attr = voll.rpartition(".")
        if attr in PROZESS_AUFRUFE.get(modul, ()):
            erg.prozess.append("%s (Z. %s)" % (voll, k.lineno))
    for k in baum.body:
        if isinstance(k, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            ziele = k.targets if isinstance(k, ast.Assign) else [k.target]
            if any(isinstance(z, ast.Name) and z.id == "pytestmark" for z in ziele) and k.value:
                erg.datei_marken.extend(_schwer_marken(k.value))
        elif isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name.startswith("test"):
            erg.test_marken[k.name] = [m for d in k.decorator_list for m in _schwer_marken(d)]
        elif isinstance(k, ast.ClassDef) and k.name.startswith("Test"):
            erg.klassen_marken[k.name] = [m for d in k.decorator_list for m in _schwer_marken(d)]
            for f in k.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and f.name.startswith("test"):
                    erg.test_marken["%s::%s" % (k.name, f.name)] = [
                        m for d in f.decorator_list for m in _schwer_marken(d)]
    return erg


def finde_benutzerpfade(wurzel, dateien=None):
    """Direkte Benutzerpfade in Repo-Testquellen; keine Umgebung und kein Import.

    Die Suche verfolgt lokale Funktionsaufrufe bis zum Fixpunkt, nicht Importe.
    Laufzeit 16,235 s: eigener perf_counter-Einzelaufruf im Bestand am
    2026-11-30 (#3127, python -c); meldet Funde, kein eigenes Zeitlimit.
    """
    import io
    import re
    import tokenize

    funde = []
    funktionen = (ast.FunctionDef, ast.AsyncFunctionDef)
    umgebung = {"LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME", "HOMEPATH", "HOMEDRIVE"}

    def importname(knoten):
        name = _dotted(knoten)
        if not name:
            return name
        kopf, punkt, rest = name.partition(".")
        return importnamen.get(kopf, kopf) + punkt + rest

    def markiert(knoten):
        # Nur die Marke selbst gilt fuer den Scope, nicht eine Marke an einem
        # einzelnen pytest.param innerhalb von parametrize oder fremden Aufrufen.
        if isinstance(knoten, (ast.List, ast.Tuple)):
            return any(markiert(k) for k in knoten.elts)
        if isinstance(knoten, ast.Call):
            knoten = knoten.func
        return importname(knoten) == "pytest.mark.nur_lokal"

    def scope_marke(knoten):
        if any(markiert(d) for d in getattr(knoten, "decorator_list", [])):
            return True
        for zeile in knoten.body:
            if isinstance(zeile, (ast.Assign, ast.AnnAssign)):
                ziele = zeile.targets if isinstance(zeile, ast.Assign) else [zeile.target]
                if any(isinstance(z, ast.Name) and z.id == "pytestmark" for z in ziele):
                    if zeile.value is not None and markiert(zeile.value):
                        return True
        return False

    def zugriff(k):
        if isinstance(k, ast.Call):
            if isinstance(k.func, ast.Attribute):
                if k.func.attr == "expanduser":
                    return True
                if k.func.attr == "home" and (_dotted(k.func.value) or "").endswith("Path"):
                    return True
            name = importname(k.func)
            if name == "os.path.expanduser":
                return True
            if name in ("os.getenv", "os.environ.get") and k.args:
                return isinstance(k.args[0], ast.Constant) and k.args[0].value in umgebung
        if isinstance(k, ast.Subscript) and importname(k.value) == "os.environ":
            return isinstance(k.slice, ast.Constant) and k.slice.value in umgebung
        return False

    def pfad_literal(k):
        if not isinstance(k, ast.Constant) or not isinstance(k.value, str):
            return False
        text = k.value.replace("\\", "/")
        if text.startswith(("~/", "AppData/")):
            return True
        treffer = re.match(r"^[A-Za-z]:/Users/([^/]+)(?:/|$)", text, re.I)
        return bool(treffer and treffer[1].casefold() not in {"public", "default"}
                    and not any(c in treffer[1] for c in "<>*{}%$"))

    wurzel = Path(wurzel)
    kandidaten = ((wurzel / "tests").glob("test_*.py") if dateien is None
                  else {wurzel / p for p in dateien})
    for datei in sorted(kandidaten):
        if datei.parent != wurzel / "tests" or not datei.match("test_*.py"):
            continue
        rel = "tests/" + datei.name
        try:
            quelle = datei.read_text(encoding="utf-8-sig")
            baum = ast.parse(quelle)
        except (OSError, UnicodeError, SyntaxError, ValueError) as exc:
            funde.append(f"{rel}:{getattr(exc, 'lineno', 1)}: nicht lesbar/parsbar: {exc}")
            continue
        knoten = list(ast.walk(baum))
        # AST statt Rohtext: Escape-Schreibweisen und vom Parser zusammengesetzte
        # Literale sowie Import-Aliase duerfen nicht am Vorfilter verloren gehen.
        # Jeder direkte Zugriff braucht home/expanduser oder eine Umgebungs-Konstante;
        # jeder Literal-Zugriff braucht ein pfad_literal. Lesen/Parsen bleibt davor.
        if not any(pfad_literal(k)
                   or (isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value in umgebung)
                   or (isinstance(k, ast.Attribute) and k.attr in {"home", "expanduser"})
                   or (isinstance(k, ast.alias) and k.name == "expanduser")
                   for k in knoten):
            continue
        kommentare = {token.start[0]: token.string for token in
                      tokenize.generate_tokens(io.StringIO(quelle).readline)
                      if token.type == tokenize.COMMENT}
        importnamen = {}
        for k in knoten:
            if isinstance(k, ast.Import):
                for alias in k.names:
                    if alias.name in {"os", "os.path", "pytest"}:
                        importnamen[alias.asname or alias.name.split(".")[0]] = (
                            alias.name if alias.asname else alias.name.split(".")[0])
            elif isinstance(k, ast.ImportFrom) and k.module in {"os", "os.path", "pytest"}:
                for alias in k.names:
                    importnamen[alias.asname or alias.name] = f"{k.module}.{alias.name}"
        eltern = {kind: elter for elter in knoten for kind in ast.iter_child_nodes(elter)}
        docs = {k.body[0].value for k in knoten
                if isinstance(k, (ast.Module, ast.ClassDef, *funktionen))
                and ast.get_docstring(k, clean=False) is not None}

        def kommentar(k, importzeit=False):
            for nr in (k.lineno - 1, k.lineno):
                text = kommentare.get(nr, "")
                if "# benutzerpfad-ok:" in text:
                    if not importzeit or "importzeit, OSError gefangen" in text:
                        return True
            return False

        kontexte = {}

        def kontext(k):
            """Enclosing bodies only: decorators/defaults execute in the outer scope."""
            if k in kontexte:
                return kontexte[k]
            scopes = []
            kind = k
            while kind in eltern:
                elter = eltern[kind]
                if isinstance(elter, (ast.Module, ast.ClassDef, *funktionen)) and kind in elter.body:
                    scopes.append(elter)
                kind = elter
            kontexte[k] = scopes
            return scopes

        # Ein Literal ist allein nur Text/Pfadbau. Erst ein Datei-Aufruf liest
        # das Konto; auch ueber lokale Pfadvariablen und eigene Helfer verfolgt.
        pfadnamen = set()
        pfadliterale = {k for k in knoten if pfad_literal(k)}
        teilbaeume = {}

        def enthaelt_pfad(k):
            # Nur baumfeste Fakten merken: pfadnamen waechst noch im Fixpunkt.
            if k not in teilbaeume:
                teile = tuple(ast.walk(k))
                teilbaeume[k] = (
                    any(teil in pfadliterale for teil in teile),
                    {(s, teil.id) for teil in teile if isinstance(teil, ast.Name)
                     for s in kontext(teil)},
                )
            literal, namen = teilbaeume[k]
            return literal or not pfadnamen.isdisjoint(namen)

        # Ohne Pfad-Literal gibt es keinen Startpunkt fuer die Namensverfolgung.
        if pfadliterale:
            while True:
                erweitert = pfadnamen | {
                    (kontext(k)[0], ziel.id) for k in knoten
                    if isinstance(k, (ast.Assign, ast.AnnAssign))
                    and k.value is not None and enthaelt_pfad(k.value)
                    for ziel in (k.targets if isinstance(k, ast.Assign) else [k.target])
                    if isinstance(ziel, ast.Name)
                }
                if erweitert == pfadnamen:
                    break
                pfadnamen = erweitert

        def literal_zugriff(k):
            if not pfadliterale or not isinstance(k, ast.Call):
                return False
            name = _dotted(k.func)
            if name in {"open", "io.open", "os.open", "os.stat", "os.lstat",
                        "os.listdir", "os.scandir", "os.access", "os.path.exists",
                        "os.path.isfile", "os.path.isdir", "os.path.getsize",
                        "subprocess.run", "subprocess.Popen", "subprocess.check_output",
                        "subprocess.check_call", "subprocess.call"}:
                return enthaelt_pfad(k)
            return (isinstance(k.func, ast.Attribute)
                    and k.func.attr in {"open", "read_text", "read_bytes", "write_text",
                                        "write_bytes", "exists", "is_file", "is_dir",
                                        "stat", "lstat", "iterdir", "glob", "rglob",
                                        "mkdir", "unlink", "resolve"}
                    and enthaelt_pfad(k.func.value))

        direkte = [k for k in knoten if zugriff(k) or literal_zugriff(k)]
        lokale = {k.name: k for k in baum.body if isinstance(k, funktionen)}
        gefaehrlich = {name for name, f in lokale.items()
                      if any(f in kontext(k) for k in direkte)}
        while True:
            erweitert = gefaehrlich | {name for name, f in lokale.items()
                if any(isinstance(k, ast.Call) and isinstance(k.func, ast.Name)
                       and k.func.id in gefaehrlich for k in ast.walk(f))}
            if erweitert == gefaehrlich:
                break
            gefaehrlich = erweitert
        for k in knoten:
            if k in docs:
                continue
            direkt = zugriff(k) or literal_zugriff(k)
            indirekt = (isinstance(k, ast.Call) and isinstance(k.func, ast.Name)
                        and k.func.id in gefaehrlich)
            literal = pfad_literal(k)
            if not (direkt or indirekt or literal):
                continue
            scopes = kontext(k)
            importzeit = (direkt or indirekt) and not any(isinstance(s, funktionen) for s in scopes)
            if importzeit:
                if kommentar(k, importzeit=True):
                    continue
                funde.append(f"{rel}:{k.lineno}: Zugriff zur Importzeit; in Fixture/Test verlagern "
                             "(nur_lokal greift erst danach); benutzerpfad-ok: importzeit nur mit OSError-Schutz")
            elif (direkt or literal) and not kommentar(k) and not any(scope_marke(s) for s in scopes):
                funde.append(f"{rel}:{k.lineno}: Benutzerpfad; Marke nur_lokal oder # benutzerpfad-ok: Grund")
    return funde


def _marken_urteil(marken: Sequence[list[str]]) -> str | None:
    """None = eine gueltige Marke da; sonst die fehlende Angabe als Text."""
    if any(not m for m in marken):
        return None
    if not marken:
        return "Marke fehlt (fehlende Angabe: %s)" % ", ".join(SCHWER_PFLICHT)
    return "fehlende Angabe: " + "; ".join(sorted({x for m in marken for x in m}))


def _test_marken(info: SchwerDatei, test: str) -> list[list[str]] | None:
    """Wirksame Marken eines Tests (`f`, `f[param]`, `Klasse::f[param]`): Test + Klasse + Datei.
    None, wenn der Test in der Datei nicht steht."""
    basis = test.split("[", 1)[0]
    if basis not in info.test_marken:
        return None
    marken = list(info.test_marken[basis]) + list(info.datei_marken)
    if "::" in basis:
        marken += info.klassen_marken.get(basis.split("::", 1)[0], [])
    return marken


def _import_ziele(rel: str, imp: tuple[int, str, tuple[str, ...]], root: Path,
                  existiert=None) -> set[str]:
    """Dateien unter tests/, die ein Import meint (`import test_x`, `from tests.test_x import …`,
    `from tests import test_x`, `from . import x`). Nur existierende; `conftest.py` zaehlt mit
    (ihr Import kann einen Kindprozess bringen; Marken-Pflicht hat sie selbst nicht).
    `existiert(pfad)` ersetzt die Plattenpruefung (Ticket #4260: Basis-Stand aus `git ls-tree`)."""
    if existiert is None:
        def existiert(k: str) -> bool:
            return (root / k).is_file()
    level, modul, namen = imp
    if level:
        basis = Path(rel).parent
        for _ in range(level - 1):
            basis = basis.parent
        teil = basis.as_posix() + ("/" + modul.replace(".", "/") if modul else "")
        kandidaten = [teil + ".py"] + ["%s/%s.py" % (teil, n) for n in namen]
        return {k for k in kandidaten
                if k != rel and k.startswith("tests/") and existiert(k)}
    # `import a.b` / `from a.b import c`: Modul a/b.py, bei `from` auch das Untermodul a/b/c.py
    # (allgemein). Gesucht wie pytest mit rootdir/prepend: zuerst im Ordner des Testmoduls selbst
    # (pytest haengt ihn an sys.path), dann tests/ (sys.path-Einhaengung der Testdateien), dann
    # die Repo-Wurzel; je Modul gilt der erste Treffer, wie beim echten Import.
    ordner = Path(rel).parent.as_posix()
    punkte = modul.replace(".", "/")
    aus: set[str] = set()
    for teil in [punkte] + ["%s/%s" % (punkte, n) for n in namen if n != "*"]:
        for k in ("%s/%s.py" % (ordner, teil), "tests/%s.py" % teil, "%s.py" % teil):
            if existiert(k):
                if k != rel and k.startswith("tests/"):
                    aus.add(k)
                break
    return aus


def _import_knoten(rel: str, root: Path, cache: dict) -> tuple[str | None, list[str]]:
    """(direkter Grund oder None, importierte Testdateien) EINER Datei — gecacht wird nur das, was
    die Datei selbst enthaelt, nie ein Ergebnis ueber andere Dateien (sonst landet ein vorlaeufiges
    Ergebnis aus einem unterbrochenen Import-Zyklus als endgueltig im Cache). Unlesbare Dateien:
    (None, []) — ihr eigener Befund entsteht, wenn sie selbst geaendert sind."""
    if rel not in cache:
        try:
            info = lies_schwer_datei(_lies_quelle(root / rel))
        except (OSError, UnicodeError, SyntaxError, ValueError):
            cache[rel] = (None, [])
            return cache[rel]
        direkt = None
        if info.prozess:
            direkt = "startet Kindprozesse: " + ", ".join(info.prozess[:3]) + (
                " und %s weitere" % (len(info.prozess) - 3) if len(info.prozess) > 3 else "")
        ziele: list[str] = []
        for imp in info.importe:
            for ziel in sorted(_import_ziele(rel, imp, root)):
                if ziel not in ziele:
                    ziele.append(ziel)
        cache[rel] = (direkt, ziele)
    return cache[rel]


def _prozess_grund(rel: str, root: Path, cache: dict) -> str | None:
    """Warum `rel` Kindprozesse startet — direkt oder ueber irgendeine im Import-Graphen erreichbare
    Testdatei (Breitensuche, zyklenfest, jede Datei einmal) — oder None."""
    direkt, ziele = _import_knoten(rel, root, cache)
    if direkt:
        return direkt
    weg = {z: [z] for z in ziele}
    schlange = list(ziele)
    gesehen = {rel, *ziele}
    while schlange:
        knoten = schlange.pop(0)
        k_direkt, k_ziele = _import_knoten(knoten, root, cache)
        if k_direkt:
            pfad = weg[knoten]
            if len(pfad) == 1:
                return "importiert %s, die Kindprozesse startet" % knoten
            return ("importiert %s, ueber %s erreicht %s, die Kindprozesse startet"
                    % (pfad[0], " -> ".join(pfad), knoten))
        for z in k_ziele:
            if z not in gesehen:
                gesehen.add(z)
                weg[z] = weg[knoten] + [z]
                schlange.append(z)
    return None


def _umzug_unveraendert(rel: str, info: SchwerDatei, root: Path, verschiebung: dict, cache: dict,
                        basis_text) -> bool:
    """Ticket #4260 (E25.4): True, wenn JEDE Testfunktion der Kopf-Datei `rel` ein echter, unveraenderter
    Umzug ist (der Ursprung fehlt im Kopf; eine Kopie zaehlt nicht) UND (a) die wirksamen Marken je Test
    gleich denen am Ursprung sind (strenger als "nicht schlechter": Gleichheit), (b) die aufgeloesten Importziele der Kopf-Datei eine
    Teilmenge derer der Ursprungs-Datei(en) im Basis-Stand sind (ohne Basis-Dateiliste: keine Teilmenge),
    (c) keine der erreichbaren Importziel-Dateien im selben PR geaendert ist (Hilfsdatei-Regel) und (d) jede
    Anweisung der Kopf-Datei ausserhalb der umgezogenen Testfunktionen (Modulebene, Hilfsfunktionen, Fixtures,
    Klassenrumpf ohne die umgezogenen Methoden; als Syntaxbaum ohne Positionen, Imports eingeschlossen) auch
    in der Ursprungs-Datei steht (Code-Teilmengen-Regel). Gemischte Dateien bleiben ganz pruefpflichtig.
    Grenze: verglichen wird der Syntaxbaum, nicht die Wirkung; Aenderungen am Verhalten von Programmcode
    ausserhalb von tests/, den ein unveraenderter Test aufruft, sieht die Regel nicht. Im Zweifel: False."""
    import verschiebung_erkennen as ve
    if not info.test_marken or not basis_text:
        return False
    ursprung: dict[str, str] = {}
    for test in info.test_marken:
        o = verschiebung["umzuege"].get("%s::%s" % (rel, test))
        if o is None:
            return False
        ursprung[test] = o
    basis_infos: dict[str, SchwerDatei] = {}
    basis_baeume: dict[str, ast.Module] = {}
    for od in sorted({o.partition("::")[0] for o in ursprung.values()}):
        text = basis_text(od)
        if text is None:
            return False
        try:
            basis_infos[od] = lies_schwer_datei(text)
            basis_baeume[od] = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return False
    for test, o in ursprung.items():                                   # (a) Marken
        od, _, ot = o.partition("::")
        alt, neu = _test_marken(basis_infos[od], ot), _test_marken(info, test)
        if alt is None or neu is None or sorted(map(tuple, alt)) != sorted(map(tuple, neu)):
            return False
    ziele = set()                                                      # (b) Importziele
    for imp in info.importe:
        ziele |= _import_ziele(rel, imp, root)
    if ziele:
        dateien = verschiebung.get("basis_dateien")
        if dateien is None:
            return False
        ur_ziele: set[str] = set()
        for od, oinfo in basis_infos.items():
            for imp in oinfo.importe:
                ur_ziele |= _import_ziele(od, imp, root, existiert=dateien.__contains__)
        if not ziele <= ur_ziele:
            return False
    erreichbar: set[str] = set()                                       # (c) Hilfsdateien im PR geaendert
    schlange = list(_import_knoten(rel, root, cache)[1])
    while schlange:
        knoten = schlange.pop()
        if knoten in erreichbar or knoten == rel:
            continue
        erreichbar.add(knoten)
        schlange.extend(_import_knoten(knoten, root, cache)[1])
    if erreichbar & verschiebung["aenderungen"]:
        return False
    try:                                                               # (d) Code-Teilmenge
        kopf_baum = ast.parse(_lies_quelle(root / rel))
    except (OSError, UnicodeError, SyntaxError, ValueError, RecursionError):
        return False
    kopf_code = ve.code_ausser(kopf_baum, rel, {"%s::%s" % (rel, t) for t in info.test_marken})
    ur_code: set[str] = set()
    for od, baum in basis_baeume.items():
        code = ve.code_ausser(baum, od)
        if code is None:
            return False
        ur_code |= code
    return kopf_code is not None and kopf_code <= ur_code


def schwer_befunde(root: Path, geaendert: Iterable[str], stand: dict | None,
                   stand_text: str = "", basis_text=None, verschiebung: dict | None = None) -> dict:
    """Begruendungspflicht schwerer Tests ueber die geaenderten Testdateien.

    `root` = Kandidaten-Baum (K); `geaendert` = repo-relative POSIX-Pfade der neuen oder
    geaenderten Testdateien in K; `stand` = gelesener Messstand (schwer_messung.lies_stand)
    oder None (dann `stand_text` = Grund "kein Messstand"); `basis_text(pfad) -> str | None` =
    Inhalt der Datei in der Basis (fuer den H7-Hinweis; None = neue Datei).

    Rueckgabe: {"befunde": [{"pfad", "text"}], "hinweise": [str], "messstand": str}.
    Befunde blockieren (Exit 2), Hinweise nie.
    """
    import schwer_messung

    root = Path(root)
    geaendert = sorted(set(geaendert))
    befunde: list[dict] = []
    hinweise: list[str] = []
    cache: dict = {}
    infos: dict[str, SchwerDatei] = {}
    umgezogen: list[tuple[str, int]] = []
    for rel in geaendert:
        try:
            info = lies_schwer_datei(_lies_quelle(root / rel))
        except (OSError, UnicodeError, SyntaxError, ValueError) as exc:
            befunde.append({"pfad": rel, "text": "Testdatei nicht lesbar (%s: %s) — die Pruefung "
                            "kann die Marke nicht lesen" % (type(exc).__name__, exc)})
            continue
        infos[rel] = info
        grund = _prozess_grund(rel, root, cache)
        if grund:
            urteil = _marken_urteil(info.datei_marken)
            if urteil is not None and info.test_marken and all(
                    _marken_urteil(_test_marken(info, t) or []) is None for t in info.test_marken):
                urteil = None            # Ersatz der Datei-Marke: jeder Test traegt eine gueltige
            if urteil is not None and verschiebung and _umzug_unveraendert(
                    rel, info, root, verschiebung, cache, basis_text):
                umgezogen.append((rel, len(info.test_marken)))    # Ticket #4260: nicht neu, kein Befund
            elif urteil is not None:
                befunde.append({"pfad": rel, "text": "%s — %s; Form: %s"
                                % (grund, urteil, SCHWER_FORM)})
        alt = basis_text(rel) if basis_text else None
        alt_zahl = 0
        if alt is not None:
            try:
                alt_zahl = lies_schwer_datei(alt).pid_alive
            except (SyntaxError, ValueError):
                alt_zahl = 0
        if info.pid_alive > alt_zahl:
            hinweise.append("%s: %s neue(r) Aufruf(e) von _pid_alive — H7: Prozess-Identitaet ueber "
                            "einen gehaltenen Griff pruefen (tests/_prozess.py); Hinweis, kein Tor"
                            % (rel, info.pid_alive - alt_zahl))
    if umgezogen:
        hinweise.append("%s verschobene unveraenderte(r) Test(s) nicht als neu geprueft (%s)"
                        % (sum(n for _d, n in umgezogen), ", ".join(d for d, _n in umgezogen)))
    if stand is None:
        messstand = "Zeit-Pruefung: %s — blockiert nichts" % (stand_text or "kein Messstand")
    else:
        messstand = "Zeit-Pruefung: %s" % (stand_text or "Messstand geladen")
        grenze = schwer_messung.GRENZE_S
        aussen: dict[str, list[str]] = {}
        for kennung, (f1, f2) in sorted(stand["tests"].items()):
            datei, _, test = kennung.partition("::")
            zwei = all(w is not None and w > grenze for w in (f1, f2))
            if datei in infos:
                marken = _test_marken(infos[datei], test)
                if marken is None:
                    hinweise.append("%s: im Messstand, in der Datei nicht gefunden (umbenannt "
                                    "oder entfernt?)" % kennung)
                    continue
                urteil = _marken_urteil(marken)
                if urteil is None:
                    continue
                if zwei:
                    befunde.append({"pfad": datei, "text": "%s liegt in zwei Messfenstern in Folge "
                                    "ueber %s s (Median %s s / %s s) — %s; Form: %s"
                                    % (test, grenze, f1, f2, urteil, SCHWER_FORM)})
                else:
                    hinweise.append("%s: nur in einem Messfenster ueber %s s (Median %s s / %s s) "
                                    "ohne gueltige Marke — erst nach zwei Fenstern in Folge rot"
                                    % (kennung, grenze, f1, f2))
            elif zwei and datei not in geaendert and (root / datei).is_file():
                try:
                    info = lies_schwer_datei(_lies_quelle(root / datei))
                except (OSError, UnicodeError, SyntaxError, ValueError):
                    continue
                marken = _test_marken(info, test)
                if marken is not None and _marken_urteil(marken) is not None:
                    aussen.setdefault(datei, []).append(test)
        # Bestand ausserhalb des eigenen Diffs: Hinweis mit Dateiname, blockiert nie (Beispiel 7).
        for datei, tests in sorted(aussen.items()):
            hinweise.append("%s: %s Test(s) in zwei Messfenstern ueber %s s ohne gueltige Marke "
                            "(%s) — Datei nicht im eigenen Diff, blockiert nicht"
                            % (datei, len(tests), grenze, ", ".join(tests[:3])
                               + (" …" if len(tests) > 3 else "")))
    return {"befunde": befunde, "hinweise": hinweise, "messstand": messstand}


def _schwer_geaenderte(entries: Iterable[Entry], root: Path) -> list[str]:
    """Neue/geaenderte Testmodule in K aus dem Diff: Pfad unter tests/, Dateiname nach
    `python_files` (keine conftest.py, keine Helfer), Datei liegt in K vor."""
    python_files, norecurse = _pytest_muster(root)
    aus = set()
    for status, pfad, ziel in entries:
        art = (status or "?")[0]
        if art == "D":
            continue
        rel = ziel if art in ("R", "C") and ziel else pfad
        name = rel.rsplit("/", 1)[-1]
        if (ist_testdatei(rel, python_files, norecurse)
                and any(fnmatch(name, m) for m in python_files) and (root / rel).is_file()):
            aus.add(rel)
    return sorted(aus)


def _schwer_verschiebung(repo: Path, basis: str, entries: Iterable[Entry]) -> dict | None:
    """Ticket #4260 (E25.4): Sicht `umzuege` (Basis -> Arbeitsbaum, nur die `.py` unter tests/ im Diff beider
    Seiten), alle geaenderten Pfade (Hilfsdatei-Regel) und die Dateiliste der Basis (Import-Teilmengen-Regel).
    None ohne geaenderte `.py` unter tests/ (kein Hash-Lauf). Ausfall: laut (Exit 3)."""
    import verschiebung_erkennen as ve
    aenderungen = {p.replace("\\", "/") for _s, pfad, ziel in entries for p in (pfad, ziel) if p}
    py = sorted(p for p in aenderungen if p.startswith("tests/") and p.endswith(".py"))
    if not py:
        return None
    try:
        umzuege = ve.verschoben_stand(repo, ve.Ref(basis), ve.ARBEITSBAUM, pfade=py).umzuege
    except ve.VerschiebungsFehler as exc:
        _ausfall_fatal("Verschiebungs-Merkmal nicht lesbar: %s" % exc)
    try:
        res = _git(repo, ["ls-tree", "-r", "-z", "--name-only", basis])
    except OSError as exc:
        _ausfall_fatal("Dateiliste der Merge-Basis nicht lesbar: %s" % exc)
    if res.returncode != 0:
        _ausfall_fatal("Dateiliste der Merge-Basis %s nicht lesbar: %s" % (basis[:12], res.stderr.strip()))
    return {"umzuege": umzuege, "aenderungen": aenderungen,
            "basis_dateien": {p for p in res.stdout.split("\0") if p}}


def cmd_schwer(args: argparse.Namespace) -> int:
    import schwer_messung

    repo = Path(args.repo).resolve() if args.repo else REPO_ROOT
    stand, stand_text = schwer_messung.lies_stand(Path(args.stand) if args.stand else None)
    basis_text = None
    verschiebung = None
    if args.gegen:
        try:
            mb = _git(repo, ["merge-base", args.gegen, "HEAD"])
        except OSError as exc:
            _ausfall_fatal("Merge-Basis nicht bestimmbar: %s" % exc)
        if mb.returncode != 0 or not mb.stdout.strip():
            _ausfall_fatal("Merge-Basis von %s und HEAD nicht bestimmbar: %s"
                          % (args.gegen, mb.stderr.strip()))
        basis = mb.stdout.strip()
        try:
            entries = _diff_entries_arbeitsbaum(repo, basis)
        except (ListenFehler, OSError) as exc:
            _ausfall_fatal(str(exc))
        geaendert = _schwer_geaenderte(entries, repo)
        kopf = "gegen %s (Merge-Basis %s)" % (args.gegen, basis[:12])

        def _basis_inhalt(rel: str) -> str | None:
            res = _git(repo, ["show", "%s:%s" % (basis, rel)])
            return res.stdout.lstrip("﻿") if res.returncode == 0 else None
        basis_text = _basis_inhalt
        verschiebung = _schwer_verschiebung(repo, basis, entries)
    else:
        geaendert = _schwer_geaenderte([("M", p.replace("\\", "/"), None) for p in args.geaendert],
                                       repo)
        kopf = "ueber --geaendert (ohne Basis: jeder _pid_alive-Aufruf zaehlt als neu)"
    erg = schwer_befunde(repo, geaendert, stand, stand_text, basis_text, verschiebung)
    print("testgate_klassen schwer — %s, %s geaenderte Testdatei(en)" % (kopf, len(geaendert)))
    print(erg["messstand"])
    for b in erg["befunde"]:
        print("    ! %s  -> %s" % (b["pfad"], b["text"]))
    for h in erg["hinweise"]:
        print("    HINWEIS: %s" % h)
    print("Befunde: %s · Hinweise: %s (blockieren nie)" % (len(erg["befunde"]), len(erg["hinweise"])))
    if erg["befunde"]:
        print("Schwer-Pruefung rot (Exit %s): Marke `schwer` mit Begruendung nachtragen oder den Test leichter machen; Regel: regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md (d)." % EX_BEFUND)
        return EX_BEFUND
    print("Schwer-Pruefung gruen. Exit 0.")
    return EX_SAUBER


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        # Nur im CLI-Lauf: beim Import ins Tor bleibt dessen stdout unberuehrt.
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Test-Auswahl (alles ausser Ausnahmen) und fail-closed Waechter der "
                    "Ausnahme-Listen (SYS-TESTGATE-01, W-TESTGATE-KLASSEN-1).")
    sub = parser.add_subparsers(dest="cmd")
    p_aus = sub.add_parser("auswahl", help="Laufende Testdateien in --ausgabe schreiben, "
                           "Zahl auf stdout (Exit 0 / 2).")
    p_aus.add_argument("--root", default=None, help="Baum, dessen Auswahl gebildet wird "
                       "(Vorgabe: dieses Repo).")
    p_aus.add_argument("--ausgabe", required=True, help="Zieldatei (eine Zeile je Datei).")
    p_diff = sub.add_parser("diff-auswahl", help="Diff-Auswahl fuer den PR-Vortest (Exit 0 / 2).")
    p_diff.add_argument("--root", default=None, help="Baum (Vorgabe: dieses Repo).")
    p_diff.add_argument("--basis", required=True, help="Ref oder SHA, Drei-Punkte-Diff zu HEAD.")
    p_diff.add_argument("--ausgabe", required=True, help="Zieldatei fuer pytest @datei.")
    sub.add_parser("check", help="Ganzer Bestand (Exit 0 sauber / 2 Befund / 3 Listen-Lesefehler).")
    p_benutzer = sub.add_parser("benutzerpfad", help="Benutzerpfade in Testquellen anzeigen (Exit 0 / 2).")
    p_benutzer.add_argument("--root", default=None)
    p_delta = sub.add_parser("delta", help="Nur der eigene Diff gegen --gegen (Exit 0 / 2).")
    p_delta.add_argument("--gegen", required=True, help="Ref, gegen den der eigene Diff "
                         "gebildet wird (Merge-Basis zu HEAD), z. B. main.")
    p_delta.add_argument("--repo", default=None, help="Arbeitsordner (Vorgabe: dieses Repo).")
    p_schwer = sub.add_parser("schwer", help="Marke `schwer` an neuen/geaenderten schweren "
                              "Testdateien, rein lesend per ast (Exit 0 / 2 Befund / 3 Ausfall).")
    eingabe = p_schwer.add_mutually_exclusive_group(required=True)
    eingabe.add_argument("--gegen", help="Ref wie bei delta (Merge-Basis zu HEAD plus Arbeitsbaum).")
    eingabe.add_argument("--geaendert", action="append", help="geaenderte Testdatei (repo-relativ, "
                         "wiederholbar) statt eines Diffs; ohne Basis.")
    p_schwer.add_argument("--repo", default=None, help="Arbeitsordner (Vorgabe: dieses Repo).")
    p_schwer.add_argument("--stand", default=None, help="Messstand von scripts/schwer_messung.py; "
                          "fehlt er: Zeit-Pruefung meldet \"kein Messstand\" und blockiert nichts.")
    args = parser.parse_args(argv)
    if args.cmd == "benutzerpfad":
        funde = finde_benutzerpfade(Path(args.root) if args.root else REPO_ROOT)
        for fund in funde:
            print(fund)
        print(f"Benutzerpfad-Funde: {len(funde)}")
        return EX_BEFUND if funde else EX_SAUBER
    if args.cmd == "auswahl":
        return cmd_auswahl(args)
    if args.cmd == "diff-auswahl":
        return cmd_diff_auswahl(args)
    if args.cmd == "check":
        return cmd_check(args)
    if args.cmd == "delta":
        return cmd_delta(args)
    if args.cmd == "schwer":
        return cmd_schwer(args)
    parser.print_help()
    return EX_BEFUND


if __name__ == "__main__":
    sys.exit(main())
