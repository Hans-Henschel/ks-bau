"""Beispiele zur Abnahme, Ticket #2304 (Welle W2: Sammeldateien entschaerfen, SYS-MERGE-RUND-01).

Quelle: `BAUPLAN_SYS-MERGE-RUND-01_W2-Sammeldateien.md`,
Abschnitt "Beispiele zur Abnahme" (1, 2, 2b, 3, 4, 5, 5a-5e; Beispiel 7 ist mit W2-E4
verworfen und hat hier keinen Test). Geschrieben vor dem Bau gegen die geplante Schnittstelle;
Tests fuer neues Verhalten duerfen heute rot sein.

Wie geprueft wird (Verhalten, nicht Form):
  - Git-Beispiele 1, 2, 2b: Wegwerf-Repo unter tmp mit echten Zweigen, echtem Merge und echtem
    `git rebase`; das Erzeugen in 2/2b faehrt den echten `scripts/regeln_index.py erzeugen`.
  - Erzeuger-Beispiele 3, 5, 5a-5e: eine Kopie der noetigen Dateien im tmp (scripts/, regeln/,
    Quellen, Tabelle); das echte Skript laeuft als Kindprozess mit `verborgen_kwargs()`.
  - Beispiel 4: gegen den Ticket-Ordner (nur lesend): der eingefrorene Index und die Einzeldateien
    werden zu einer geordneten Zeilenfolge zusammengesetzt und mit dem vollen Katalog verglichen
    (Gleichheit ist strenger als die Plan-Probe "Zeilenanzahl und Hash": sie faengt auch
    vertauschte Zeilen, verlorene Wiederholungen und verschluckte Leerzeilen). R2/N1: der
    Ueberschriften-TEXT wird mitverglichen, und Einleitungszeilen werden mit ihrer Anzahl
    verglichen (blosses Vorkommen belegt keine Wiederholung). R4/Q4: die AGENTS-Zeiger werden
    ueber ihren §-Zeiger und den Pfad GESUCHT, nicht ueber feste Zeilennummern - eine harmlose
    Verschiebung darf den Test nicht rot machen, ein verlorener Zeiger muss rot werden.
  - Beispiel 6: faehrt den produktiven Index-Einfrier-Pruefer der W2-E3 (Schnittstelle unten) im
    Kindprozess gegen eine Kopie der Welt; der Test ist bis zu dessen Bau rot (so gewollt).
    R2/N2: die rote Probe biegt den VORHANDENEN Zeiger der Ueberschrift um, statt einen
    zweiten toten Zeiger danebenzulegen.
  - Beispiel 5 gruen/rot: der Pruef-Check (`hygiene_checks.check_2`) laeuft in einem eigenen
    Python-Prozess gegen die Wegwerf-Welt (kein `sys.path`-Leck im Test-Prozess). R2/N3: ein
    Absturz zaehlt nicht als Befund; verlangt wird die echte Rueckgabe `(lines, jb)`. R3/P1:
    verlangt wird die ROTE Einstufung (`hygiene_checks.py:756` setzt Gelb als Standard).
    R4/Q1: der ROTE Befund SELBST muss die fehlende Quelle nennen; ein anderer roter Befund
    plus der Quellname in einer Textzeile (auch stderr) genuegt nicht.
  - Fehlerprobe "schreibt nichts" (5b, 5d): R3/P2 vergleicht den GANZEN Dateibestand samt
    Bytes (`_baustand`) nach dem Entfernen der Quelle und vor dem Aufruf; Einzelpruefungen
    liessen einen zuerst geschriebenen Lagen-Teil oder eine geaenderte eingecheckte Datei
    durchgehen. R4/Q2: die Mengen-Differenz geht in BEIDE Richtungen - auch eine ENTFERNTE
    Datei ist ein Schreibvorgang und muss die Probe rot machen.
  - Frontmatter (5b): R4/Q3 geprueft wird nicht nur die Wegwerf-Welt, sondern auch der echte
    `regeln/`-Bestand des Ticket-Ordners, mit derselben Suche wie `regeln_index._regel_pfade`
    (rekursiv, ohne `_archive`/`_wegweiser`, ohne das Verzeichnis `MEMORY.md` in der Wurzel).

Annahmen ueber die geplante Schnittstelle (im Bericht offen genannt, W2-E2 Entscheidung 5):
  - `stelle_erzeugnisse_bereit()` laeuft vor dem Lesen (`regeln_index.py lookup`,
    `brief_preflight.py memory-lookup`, `hygiene_checks.check_2`) und erzeugt fehlende oder
    veraltete Erzeugnisse selbst, im eingeschraenkten Weg (`nur_nicht_eingecheckt`: nie die
    eingecheckten Wegweiser, nie die eingecheckte Tabelle).
  - Quellen des Kopf- und Archiv-Teils: `scripts/regeln_quellen/MEMORY_kopf.md` und
    `scripts/regeln_quellen/MEMORY_archiv.md`.
  - Der dritte Erzeugnisteil (der erzeugte Lagen-Teil `situationen`) liegt in einer eigenen,
    nicht eingecheckten JSON-Datei. Ihr Name steht im Plan nicht; die Tests erkennen sie am
    Schluessel `situationen` und verlangen keinen Namen.
  - Eingabe-Stempel ueber alle Erzeuger-Eingaben (Regel-Dateien mit Pfad, Archiv-Zahl,
    `scripts/regeln_quellen/*`, `regeln_index.py`), nicht ueber die handgepflegten Teile von
    `scripts/regeln_lookup.json` (Plan R8-Korrektur D1).
  - Der eingefrorene Index in `docs/tech/SCRIPTS.md` traegt je `## <nr>.`-Ueberschrift einen
    Zeiger auf `docs/tech/scripts/<...>.md`; ein neues Skript braucht keine Index-Zeile.
  - **Produktiver Index-Einfrier-Pruefer (Beispiel 6):** der Plan nennt die Aufgabe (W2-E1
    "Ueberschriften werden eingefroren, ein Test/eine Pruefung: jede Ueberschrift zeigt auf eine
    vorhandene Einzeldatei"), aber keinen Funktionsnamen. Der Test nimmt deshalb die Pruef-Check-
    Heimat des Plans (`scripts/hygiene_checks.py`) und die Funktion `pruefe_scripts_index(root)`
    (Ersatzname `check_scripts_index(root)`) an: Rueckgabe = Liste der toten Zeiger als
    `(Ueberschrift, Datei)` (leer = gruen), Aufruf im Kindprozess gegen eine Welt-Kopie. Fehlt
    die Funktion, schlaegt der Test mit genau dieser Meldung fehl (kein stilles Skip).

Zeitgrenzen (H6): je Kindprozess 120 s (git) bzw. 180 s (Python/Pruef-Check). Quelle: gemessen
bei der Abfassung auf diesem PC - git-Aufrufe < 1 s, `regeln_index.py erzeugen` auf der
Wegwerf-Welt 1,5 s, `lookup` 0,5-0,7 s, `check_2` 1,5-2 s. Folge: ein Haenger endet als
roter Test statt den Lauf zu blockieren; der Deckel ist > 70-facher Kopf.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Proben kopieren die echten scripts/ (11 MB) und lassen Git, "
                         "regeln_index.py und den Pruef-Check als echte Kindprozesse gegen "
                         "Wegwerf-Welten laufen; eine Attrappe belegte diese Grenzen nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from start_hilfe import verborgen_kwargs  # noqa: E402

MEMORY = "regeln/MEMORY.md"
UEBERSICHT = "docs/referenz/REFERENZ_Regelkarte-Uebersicht.md"
KATALOG = "docs/tech/SCRIPTS.md"
TEILE_ORDNER = "docs/tech/scripts"
QUELLEN = "scripts/regeln_quellen"
TABELLE = "scripts/regeln_lookup.json"

# Zeitgrenzen (H6); Werte und Folge siehe Modul-Docstring.
GIT_S = 120
PY_S = 180

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


# ===========================================================================
# Werkzeuge
# ===========================================================================

def _git(repo, *args) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true", GIT_SEQUENCE_EDITOR="true")
    return subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "commit.gpgSign=false",
         "-c", "rerere.enabled=false", "-c", "core.autocrlf=false",
         "-c", "core.quotepath=false", "-c", "user.email=t@example.invalid",
         "-c", "user.name=t", *args],
        check=False, cwd=str(repo), env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=GIT_S, **verborgen_kwargs())


def _ok(repo, *args) -> str:
    p = _git(repo, *args)
    assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p.stdout.strip()


def _git_lines(repo, *args) -> list:
    return [z for z in _ok(repo, *args).splitlines() if z.strip()]


def _schreibe(pfad: Path, inhalt: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")


def _neue_dateien(repo, dateien: dict, nachricht: str = "PR-Arbeit") -> None:
    """Dateien schreiben, stagen, committen (der PR-Commit im Wegwerf-Repo)."""
    for rel, inhalt in dateien.items():
        _schreibe(Path(repo) / rel, inhalt)
    _ok(repo, "add", "-A")
    _ok(repo, "commit", "-q", "-m", nachricht)


def _baustand(wurzel) -> dict:
    """{rel: Bytes} aller Dateien der Welt ohne `.git/` und Bytecode."""
    stand = {}
    for p in Path(wurzel).rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(wurzel).as_posix()
        if rel.startswith(".git/") or "__pycache__/" in rel or rel.endswith(".pyc"):
            continue
        stand[rel] = p.read_bytes()
    return stand


def _stand_diff(vorher: dict, nachher: dict) -> dict:
    """Was ein Lauf am Dateibestand geaendert hat - in BEIDE Richtungen.

    R4/Q2: neue und geaenderte Dateien allein genuegen nicht; ein Erzeuger, der vor dem
    Abbruch eine Datei LOESCHT (oder verschiebt), bliebe sonst unentdeckt. Rueckgabe:
    {"neu", "entfernt", "geaendert"} als sortierte Listen relativer Pfade.
    """
    return {
        "neu": sorted(set(nachher) - set(vorher)),
        "entfernt": sorted(set(vorher) - set(nachher)),
        "geaendert": sorted(rel for rel in set(vorher) & set(nachher)
                            if vorher[rel] != nachher[rel]),
    }


def _md_ohne_frontmatter(wurzel) -> list:
    """`.md`-Dateien ohne Frontmatter unter `wurzel` - gesucht wie `regeln_index._regel_pfade`.

    Dieselbe Suche wie das Werkzeug (`scripts/regeln_index.py:342-361`): rekursiv, ohne
    `_archive`/`_wegweiser` (auf jeder Ebene), ohne das Verzeichnis `MEMORY.md` direkt in der
    Wurzel. R4/Q3: die Frontmatter-Probe prueft damit auch den echten Bestand; eine falsch
    abgelegte Quelldatei in `regeln/` bliebe in der Wegwerf-Welt unentdeckt.
    """
    wurzel = Path(wurzel)
    aus = []
    for ordner, unterordner, dateien in os.walk(str(wurzel)):
        unterordner[:] = sorted(d for d in unterordner if d not in ("_archive", "_wegweiser"))
        for name in sorted(dateien):
            if not name.endswith(".md"):
                continue
            pfad = Path(ordner) / name
            if pfad.parent == wurzel and name == "MEMORY.md":
                continue
            if not pfad.read_text(encoding="utf-8", errors="replace").startswith("---"):
                aus.append(pfad.relative_to(wurzel).as_posix())
    return aus


def _lauf_skript(welt, name: str, *args, timeout: int = PY_S) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(Path(welt) / "scripts" / name), *[str(a) for a in args]],
        cwd=str(welt), check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())


def _erzeugen(welt, *args) -> subprocess.CompletedProcess:
    return _lauf_skript(welt, "regeln_index.py", "erzeugen", *args)


def _lookup(welt, *args) -> subprocess.CompletedProcess:
    return _lauf_skript(welt, "regeln_index.py", "lookup", *args)


# Der Pruef-Check 2 in einem eigenen Prozess: `sys.path` und `sys.modules` des Test-Prozesses
# bleiben unberuehrt (H4), und `hygiene_checks` laedt `regeln_index` aus der Wegwerf-Welt.
# Die Rueckgabe `(lines, jb)` geht als JSON heraus; ein Absturz ist ausdruecklich KEIN Befund
# (R2/N3: ein Traceback, der den Dateinamen nennt, darf nicht als "meldet rot" durchgehen).
_PRUEFCHECK_CODE = (
    "import json, sys, traceback\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "try:\n"
    "    import hygiene_checks\n"
    "    lines, jb = hygiene_checks.check_2({'RULES_ROOT': sys.argv[2]})\n"
    "except BaseException:\n"
    "    print('CRASH')\n"
    "    traceback.print_exc()\n"
    "    raise SystemExit(5)\n"
    "print('ERGEBNIS=' + json.dumps({'lines': lines, 'befunde': jb}, ensure_ascii=False))\n"
)


def _pruefcheck(welt) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", _PRUEFCHECK_CODE, str(Path(welt) / "scripts"),
         str(Path(welt) / "regeln")],
        cwd=str(welt), check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=PY_S,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())


def _pruefcheck_ergebnis(pruef) -> dict:
    """Die echte Rueckgabe von `check_2` aus dem Kindprozess; ein Absturz zaehlt nicht."""
    assert pruef.returncode == 0 and "CRASH" not in pruef.stdout, (
        "der Pruef-Check ist abgestuerzt, statt einen Befund zurueckzugeben (Exit %d): %s%s"
        % (pruef.returncode, pruef.stdout, pruef.stderr))
    zeilen = [z for z in pruef.stdout.splitlines() if z.startswith("ERGEBNIS=")]
    assert zeilen, ("der Pruef-Check lieferte keine Rueckgabe: %s%s"
                    % (pruef.stdout, pruef.stderr))
    return json.loads(zeilen[-1][len("ERGEBNIS="):])


# Schweregrade aus `hygiene_checks._jb` (`severity`): GELB ist der Standard (`:756`), ROT
# traegt der Befund-Grund. Fuer "meldet rot" genuegt darum keine nichtleere Befundliste.
ROT = "\U0001f534"
GELB = "\U0001f7e1"


def _befund_text(befund) -> str:
    """Alle Textfelder eines Befunds, in denen eine Quelldatei genannt sein kann."""
    if not isinstance(befund, dict):
        return str(befund)
    return " ".join(str(befund.get(feld) or "") for feld in
                    ("check_name", "befund_typ", "datei", "beschreibung", "context"))


# Der produktive Index-Einfrier-Pruefer der W2-E3, ebenfalls im Kindprozess: die Welt bringt
# ihre eigene `scripts/hygiene_checks.py` mit, der Test-Prozess importiert nichts davon.
# Vertrag (Modul-Docstring): Liste der toten Zeiger (leer = gruen); fehlt die Funktion, endet
# der Prozess mit Exit 3 und der Test nennt die fehlende Schnittstelle beim Namen.
_PRUEFER_CODE = (
    "import json, sys\n"
    "root = sys.argv[1]\n"
    "sys.path.insert(0, root + '/scripts')\n"
    "import hygiene_checks as hc\n"
    "fn = getattr(hc, 'pruefe_scripts_index', None) or "
    "getattr(hc, 'check_scripts_index', None)\n"
    "if fn is None:\n"
    "    print('FEHLT')\n"
    "    raise SystemExit(3)\n"
    "erg = fn(root)\n"
    "if isinstance(erg, tuple) and len(erg) == 2 and isinstance(erg[1], list):\n"
    "    erg = erg[1]\n"
    "raus = []\n"
    "for b in (erg or []):\n"
    "    raus.append(json.dumps(b, ensure_ascii=False, sort_keys=True)\n"
    "                if isinstance(b, dict) else repr(b))\n"
    "print(json.dumps({'befunde': raus}, ensure_ascii=False))\n"
)


def _index_pruefer(welt) -> list:
    """Den produktiven Index-Einfrier-Pruefer auf `welt` fahren; Rueckgabe der Befunde."""
    p = subprocess.run(
        [sys.executable, "-c", _PRUEFER_CODE, str(welt)],
        cwd=str(welt), check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=PY_S,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())
    if p.returncode == 3 and "FEHLT" in p.stdout:
        pytest.fail("W2-E3 nicht gebaut: der produktive Index-Einfrier-Pruefer fehlt "
                    "(scripts/hygiene_checks.py::pruefe_scripts_index(main_root), "
                    "Ersatzname check_scripts_index)")
    assert p.returncode == 0, (
        "der Index-Einfrier-Pruefer lief nicht sauber (Exit %d): %s%s"
        % (p.returncode, p.stdout, p.stderr))
    zeile = [z for z in p.stdout.splitlines() if z.startswith("{")]
    assert zeile, "der Index-Einfrier-Pruefer lieferte kein Ergebnis: %s%s" % (p.stdout, p.stderr)
    return json.loads(zeile[-1])["befunde"]


# ===========================================================================
# Die Wegwerf-Welten
# ===========================================================================

def _bauen_voll(wurzel: Path) -> None:
    """Die ganze noetige Welt: scripts/, regeln/, Katalog, Regelkarte, Wurzel-Helfer, Git."""
    shutil.copytree(ROOT / "scripts", wurzel / "scripts", ignore=IGNORE)
    shutil.copytree(ROOT / "regeln", wurzel / "regeln", ignore=IGNORE)
    (wurzel / "agents").mkdir()          # Marke von code_root.repo_root (neben scripts/)
    # RV-3: memory_lookup -> lastsicht -> runner_namen braucht die echte Datenquelle.
    for rel in (KATALOG, UEBERSICHT, ".gitignore", "bauplan_lookup.py", "config/rechner.json"):
        ziel = wurzel / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, ziel)
    if (ROOT / TEILE_ORDNER).is_dir():
        shutil.copytree(ROOT / TEILE_ORDNER, wurzel / TEILE_ORDNER, ignore=IGNORE)
    _ok(wurzel, "init", "-q", "-b", "main")
    _ok(wurzel, "add", "-A")
    _ok(wurzel, "commit", "-q", "-m", "Welt-Basis")


# Die Welt wird einmal je Test-Prozess gebaut und je Test kopiert (V2). Bewusst NICHT ueber
# `_im_prozess.Vorlage`: die teilt unter xdist ueber Sitzungen hinweg, und diese Welt muss den
# AKTUELLEN Arbeitsbaum spiegeln (`.gitignore`, `scripts/`, `regeln/`) - eine geteilte Vorlage
# von vor dem Bau machte die Tests still falsch.
@pytest.fixture(scope="session")
def _vorlage(tmp_path_factory):
    wurzel = tmp_path_factory.mktemp("t2304_w2_welt")
    _bauen_voll(wurzel)
    return wurzel


@pytest.fixture
def welt(tmp_path, _vorlage):
    """Frische Kopie der vollen Wegwerf-Welt je Test."""
    ziel = tmp_path / "welt"
    shutil.copytree(_vorlage, ziel)
    return ziel


def _regel_text(name: str, lage: str, text: str = "") -> str:
    """Regel-Datei mit gueltigem Kopf (Feldname `maschinell geprueft` als Escape, Quelle ASCII)."""
    return ("---\n"
            'name: "%s"\n'
            'description: "Probe-Regel %s"\n'
            "lagen:\n"
            '  - "%s"\n'
            "bindung: P2\n"
            'maschinell gepr\u00fcft: ""\n'
            "---\n"
            "# %s\n\n%s\n") % (name, name, lage, name, text)


KLEIN_TABELLE = {
    "stand": "probe",
    "herkunft": "Wegwerf-Welt",
    "situationen": [{"situation": "Probe", "ziele": ["regel_a.md"]}],
    "brief_memory_situationen": [{"touch": "Probe", "match": ["probe"],
                                  "ziele": ["regel_a.md"], "bullet": "regel_a.md - Probe"}],
    "cluster": [],
}


def _bauen_klein(wurzel: Path, mit_memory: bool = False) -> None:
    """Kleine Welt: nur `regeln_index.py` samt Orts-Quelle, die Quellen, zwei Regeln, Tabelle und Git.

    Kein `brief_preflight.py`, kein Pruef-Check - die brauchen die volle Welt.
    """
    (wurzel / "scripts" / "regeln_quellen").mkdir(parents=True)
    for name in ("regeln_index.py", "wurzeln.py", "code_root.py"):
        shutil.copy2(ROOT / "scripts" / name, wurzel / "scripts" / name)
    _schreibe(wurzel / "agents" / "_overview.md", "Wurzel-Marke (`code_root`).\n")
    _schreibe(wurzel / QUELLEN / "MEMORY_kopf.md",
              "# Gedaechtnis\n\nPROBE-KOPF-Prosa.\n")
    _schreibe(wurzel / QUELLEN / "MEMORY_archiv.md",
              "---\n\n## Archiv\n\nPROBE-ARCHIV-Block.\n")
    _schreibe(wurzel / TABELLE,
              json.dumps(KLEIN_TABELLE, indent=2, ensure_ascii=False) + "\n")
    _schreibe(wurzel / "regeln" / "probe-lage" / "regel_a.md",
              _regel_text("regel_a.md", "Probe-Lage", "Text A."))
    _schreibe(wurzel / "regeln" / "zweite-probe-lage" / "regel_b.md",
              _regel_text("regel_b.md", "Zweite Probe-Lage", "Text B."))
    if mit_memory:
        _schreibe(wurzel / MEMORY,
                  "# Gedaechtnis\n\nALTE-PROSA.\n\n"
                  "- [Alt](regel_alt.md) - ALT-LISTE\n\n---\n\nALTES-ARCHIV.\n")
    shutil.copy2(ROOT / ".gitignore", wurzel / ".gitignore")
    _ok(wurzel, "init", "-q", "-b", "main")
    _ok(wurzel, "add", "-A")
    _ok(wurzel, "commit", "-q", "-m", "Kleine Welt")


def _situationen_rel(welt) -> list:
    """Alle JSON-Dateien der Welt mit oberstem Schluessel `situationen` (der Lagen-Teil).

    Der Ort der Datei steht nicht im Plan (nur: eigene, nicht eingecheckte Datei neben der
    Tabelle); gesucht wird in der ganzen Welt, erkannt am Schluessel.
    """
    aus = []
    for p in sorted(Path(welt).rglob("*.json")):
        rel = p.relative_to(welt).as_posix()
        if rel.startswith(".git/") or rel.startswith("_runtime/"):
            continue
        try:
            daten = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(daten, dict) and "situationen" in daten:
            aus.append(rel)
    return aus


def _produkte(welt) -> list:
    """Die drei Erzeugnisse: Verzeichnis, Regelkarte und der nicht eingecheckte Lagen-Teil.

    Der Lagen-Teil wird am Schluessel erkannt (sein Name steht nicht im Plan); ein noch
    eingecheckter Traeger wird nicht geloescht - dann bleibt der Test rot, weil das
    Erzeugnis weiter im Git-Index steht.
    """
    getrackt = set(_git_lines(welt, "ls-files"))
    return [MEMORY, UEBERSICHT] + [rel for rel in _situationen_rel(welt) if rel not in getrackt]


def _lagen_produkte(welt) -> list:
    """Nur der Lagen-Teil der drei Erzeugnisse (eigene, nicht eingecheckte JSON-Datei)."""
    return [rel for rel in _produkte(welt) if rel not in (MEMORY, UEBERSICHT)]


def _lagen_ausgefuellt(pfad: Path) -> bool:
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    return bool(daten.get("situationen"))


def _produkt_fehler_im_diff(welt, basis: str, zweig: str) -> list:
    """Pfade aus `basis..zweig`, die eines der drei Erzeugnisse sind (leer = Beispiel erfuellt)."""
    fehler = []
    for rel in _git_lines(welt, "diff", "--name-only", "%s..%s" % (basis, zweig)):
        if rel in (MEMORY, UEBERSICHT):
            fehler.append(rel)
        elif rel.endswith(".json"):
            text = _ok(welt, "show", "%s:%s" % (zweig, rel))
            if '"situationen"' in text:
                fehler.append(rel)
    return fehler


def _wegweiser_im_diff(welt, basis: str, zweig: str) -> set:
    return {rel for rel in _git_lines(welt, "diff", "--name-only", "%s..%s" % (basis, zweig))
            if rel.startswith("regeln/_wegweiser/")}


def _branch_mit_regel(welt, zweig: str, datei: str, lage: str, ordner: str) -> None:
    """Zweig von main: eine neue Regel, dann der echte Erzeuger, dann committen."""
    _ok(welt, "switch", "-q", "-c", zweig, "main")
    _schreibe(Path(welt) / "regeln" / ordner / datei, _regel_text(datei, lage, "Text %s." % zweig))
    p = _erzeugen(welt)
    assert p.returncode == 0, "erzeugen im Zweig %s scheiterte: %s%s" % (
        zweig, p.stdout, p.stderr)
    _ok(welt, "add", "-A")
    _ok(welt, "commit", "-q", "-m", "Regel %s" % datei)


# ===========================================================================
# Beispiel 1 - neues Skript = neue Datei, keine Katalogzeile
# ===========================================================================

def test_beispiel_1_neues_skript_ohne_katalogzeile_geht_ohne_konflikt(welt):
    """Beispiel 1: A und B legen je ein Skript samt Einzeldatei an; B rebaset konfliktfrei."""
    basis = _ok(welt, "rev-parse", "HEAD")
    _ok(welt, "switch", "-q", "-c", "A", "main")
    _neue_dateien(welt, {"scripts/skript_a.py": "A = 1\n",
                         TEILE_ORDNER + "/skript_a.md": "# Skript A\n\nProbe A.\n"})
    _ok(welt, "switch", "-q", "-c", "B", "main")
    _neue_dateien(welt, {"scripts/skript_b.py": "B = 1\n",
                         TEILE_ORDNER + "/skript_b.md": "# Skript B\n\nProbe B.\n"})
    _ok(welt, "switch", "-q", "main")
    _ok(welt, "merge", "-q", "--ff-only", "A")
    _ok(welt, "switch", "-q", "B")

    p = _git(welt, "rebase", "main")
    assert p.returncode == 0, ("der zweite PR muss gegen den neuen main konfliktfrei sein: "
                               "%s%s" % (p.stdout, p.stderr))
    assert (welt / "docs/tech/scripts/skript_a.md").is_file()
    assert (welt / "docs/tech/scripts/skript_b.md").is_file()
    for zweig in ("A", "B"):
        geaendert = _git_lines(welt, "diff", "--name-only", "%s..%s" % (basis, zweig))
        assert KATALOG not in geaendert, (
            "%s darf den Katalog nicht anfassen (neues Skript = neue Datei): %r"
            % (zweig, geaendert))


def test_beispiel_1_gegenprobe_gleiche_katalogstelle_konfliktet(welt):
    """Gegenprobe zu Beispiel 1: schreiben beide PRs dieselbe Katalog-Stelle, konfliktet es."""
    _ok(welt, "switch", "-q", "-c", "A", "main")
    _neue_dateien(welt, {KATALOG: (welt / KATALOG).read_text(encoding="utf-8")
                         + "\n## 99. Skript A\n\n- Probe A\n"})
    _ok(welt, "switch", "-q", "-c", "B", "main")
    _neue_dateien(welt, {KATALOG: (welt / KATALOG).read_text(encoding="utf-8")
                         + "\n## 99. Skript B\n\n- Probe B\n"})
    _ok(welt, "switch", "-q", "main")
    _ok(welt, "merge", "-q", "--ff-only", "A")
    _ok(welt, "switch", "-q", "B")

    p = _git(welt, "rebase", "main")
    assert p.returncode != 0, "zwei Aenderungen an derselben Katalog-Stelle muessen konfliktieren"
    konflikt = set(_git_lines(welt, "diff", "--name-only", "--diff-filter=U"))
    assert konflikt == {KATALOG}, "Konflikt nur am Katalog erwartet, war: %r" % (konflikt,)
    _git(welt, "rebase", "--abort")


# ===========================================================================
# Beispiel 2 und 2b - zwei Regeln, verschiedene bzw. dieselbe Lage
# ===========================================================================

def test_beispiel_2_zwei_lagen_ohne_erzeugnis_im_diff_und_ohne_konflikt(welt):
    """Beispiel 2: verschiedene Lagen; die drei Erzeugnisse stehen in keinem Diff."""
    basis = _ok(welt, "rev-parse", "HEAD")
    _branch_mit_regel(welt, "A", "regel_probe_eins.md", "Probe-Lage Eins", "probe-lage-eins")
    _branch_mit_regel(welt, "B", "regel_probe_zwei.md", "Probe-Lage Zwei", "probe-lage-zwei")
    _ok(welt, "switch", "-q", "main")
    _ok(welt, "merge", "-q", "--ff-only", "A")
    _ok(welt, "switch", "-q", "B")
    for zweig in ("A", "B"):
        fehler = _produkt_fehler_im_diff(welt, basis, zweig)
        assert fehler == [], ("%s darf keines der drei Erzeugnisse im Diff tragen: %r"
                              % (zweig, fehler))

    p = _git(welt, "rebase", "main")
    assert p.returncode == 0, ("verschiedene Lagen duerfen nicht konfliktieren: %s%s"
                               % (p.stdout, p.stderr))

    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    liste = _lookup(welt, "--list")
    assert liste.returncode == 0, (liste.stdout, liste.stderr)
    assert "Probe-Lage Eins" in liste.stdout and "Probe-Lage Zwei" in liste.stdout, (
        "beide neuen Regeln muessen im erzeugten Stand stehen: %s" % liste.stdout)
    assert (welt / MEMORY).is_file()
    assert (welt / UEBERSICHT).is_file()


def test_beispiel_2b_gleiche_lage_restursache_ist_die_wegweiser_datei(welt):
    """Beispiel 2b: gemeinsame Lage - die Erzeugnisse fehlen im Diff, der Wegweiser kollidiert."""
    basis = _ok(welt, "rev-parse", "HEAD")
    _branch_mit_regel(welt, "A", "regel_probe_drei.md", "Gemeinsame Probe-Lage", "gemeinsame-lage")
    _branch_mit_regel(welt, "B", "regel_probe_vier.md", "Gemeinsame Probe-Lage", "gemeinsame-lage")
    _ok(welt, "switch", "-q", "main")
    _ok(welt, "merge", "-q", "--ff-only", "A")
    _ok(welt, "switch", "-q", "B")

    for zweig in ("A", "B"):
        fehler = _produkt_fehler_im_diff(welt, basis, zweig)
        assert fehler == [], ("%s darf keines der drei Erzeugnisse im Diff tragen: %r"
                              % (zweig, fehler))
    a_wege, b_wege = _wegweiser_im_diff(welt, basis, "A"), _wegweiser_im_diff(welt, basis, "B")
    assert a_wege and a_wege == b_wege, (
        "beide Diffs tragen denselben eingecheckten Wegweiser (Restursache, W2-E5): %r / %r"
        % (a_wege, b_wege))

    p = _git(welt, "rebase", "main")
    if p.returncode != 0:
        konflikt = set(_git_lines(welt, "diff", "--name-only", "--diff-filter=U"))
        assert konflikt == a_wege, ("der Rest-Konflikt darf nur der Wegweiser sein: %r"
                                    % (konflikt,))
        _git(welt, "rebase", "--abort")


# ===========================================================================
# Beispiel 3 - Lesen erzeugt fehlende Erzeugnisse, ohne Git-Spur
# ===========================================================================

def test_beispiel_3_lookup_erzeugt_geloeschte_erzeugnisse_ohne_git_spur(welt):
    """Beispiel 3: geloeschte Erzeugnisse, dann `lookup` - erzeugt, richtiges Ergebnis, kein Git."""
    produkte = _produkte(welt)
    for rel in produkte:
        (welt / rel).unlink(missing_ok=True)

    p = _lookup(welt, "--situation", "Auditor-Lauf")
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md" in p.stdout, (
        "der Aufruf muss das richtige Ergebnis liefern: %s" % p.stdout)

    assert (welt / MEMORY).is_file(), "regeln/MEMORY.md wurde nicht selbst erzeugt"
    assert (welt / UEBERSICHT).is_file(), "die Regelkarte wurde nicht selbst erzeugt"
    getrackt = set(_git_lines(welt, "ls-files"))
    lagen = [rel for rel in _situationen_rel(welt) if rel not in getrackt]
    assert lagen, ("der Lagen-Teil muss als nicht eingecheckte Datei entstehen; "
                   "situationen-Traeger: %r" % (_situationen_rel(welt),))
    for rel in produkte + lagen:
        assert rel not in getrackt, "Erzeugnis ist eingecheckt: %s" % rel
    assert _ok(welt, "status", "--porcelain") == "", (
        "Erzeugnisse duerfen keine Git-Spur hinterlassen")


def test_beispiel_3_memory_lookup_erzeugt_ebenfalls_ohne_git_spur(welt):
    """Beispiel 3: derselbe Weg ueber `brief_preflight.py memory-lookup` (ohne `auf`, Hauptordner)."""
    produkte = _produkte(welt)
    for rel in produkte:
        (welt / rel).unlink(missing_ok=True)

    p = _lauf_skript(welt, "brief_preflight.py", "memory-lookup",
                     "--touches", "regeln/", "--regeln-root", str(welt / "regeln"))
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "Immer" in p.stdout, "der Memory-Lookup muss seine Bullets liefern: %s" % p.stdout

    assert (welt / MEMORY).is_file(), "regeln/MEMORY.md wurde nicht selbst erzeugt"
    assert (welt / UEBERSICHT).is_file(), "die Regelkarte wurde nicht selbst erzeugt"
    getrackt = set(_git_lines(welt, "ls-files"))
    lagen = [rel for rel in _situationen_rel(welt) if rel not in getrackt]
    assert lagen, "der Lagen-Teil muss auch hier entstehen: %r" % (_situationen_rel(welt),)
    for rel in produkte + lagen:
        assert rel not in getrackt, "Erzeugnis ist eingecheckt: %s" % rel
    assert _ok(welt, "status", "--porcelain") == ""


# ===========================================================================
# Beispiel 4 - der eingefrorene Katalog, verlustfrei und in Reihenfolge
# ===========================================================================

_UEBERSCHRIFT = re.compile(r"^## ([0-9]+[0-9a-z\-]*)")
_ZEIGER = re.compile(r"(?:docs/tech/scripts/|scripts/)([A-Za-z0-9_.\-]+\.md)")
_JEDER_MD = re.compile(r"`?([A-Za-z0-9_.\-]+\.md)")


def _katalog_zerlegt(text: str):
    """(Einleitung, [(Nummer, Ueberschriftszeile, Koerper)]).

    Der Koerper liegt ohne die `## `-Zeile vor, rechts getrimmt. Die Einleitung ist alles
    vor der ersten `## `-Ueberschrift; die Ueberschriftszeile wird mitgegeben, damit der
    Verlust-Vergleich auch ihren TEXT pruefen kann (R2/N1: Nummern allein genuegen nicht).
    Der Koerper behaelt Leerzeilen, Wiederholungen und die Reihenfolge; nur Zeilenenden
    und Leerzeilen am Abschnittsende werden normalisiert.
    """
    zeilen = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    einleitung, bloecke = [], []
    for zeile in zeilen:
        treffer = _UEBERSCHRIFT.match(zeile)
        if treffer:
            bloecke.append((treffer.group(1), [zeile]))
        elif bloecke:
            bloecke[-1][1].append(zeile)
        else:
            einleitung.append(zeile)
    abschnitte = []
    for nr, block in bloecke:
        koerper = block[1:]
        while koerper and not koerper[-1].strip():
            koerper.pop()
        abschnitte.append((nr, block[0], koerper))
    return einleitung, abschnitte


def _teil_koerper(text: str) -> list:
    """Zeilen einer Einzeldatei; eine fuehrende ATX-Ueberschrift und Rand-Leerzeilen fallen weg."""
    zeilen = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if zeilen and re.match(r"^#{1,6} ", zeilen[0]):
        zeilen = zeilen[1:]
    while zeilen and not zeilen[-1].strip():
        zeilen.pop()
    return zeilen


def _zeiger_namen(nr: str, block: str) -> list:
    """Dateinamen, auf die der Abschnitt zeigt, in der Reihenfolge des Textes (ohne Doppel)."""
    namen = []
    for m in _ZEIGER.finditer(block):
        if m.group(1) not in namen:
            namen.append(m.group(1))
    for name in _JEDER_MD.findall(block):
        if name == nr + ".md" or name.startswith(nr + ".") or name.startswith(nr + "-"):
            if name not in namen:
                namen.append(name)
    return namen


def _kopf_norm(zeile: str) -> str:
    """Eine Kopfzeile vergleichbar machen: Zitat-Marke `>` und Rand-Leerraum fallen weg."""
    return zeile.strip().lstrip(">").strip()


def _umzug_und_baseline() -> tuple:
    """(Umzug-Commit, voller Katalog davor).

    Der Umzug-Commit: der AELTESTE Commit, der eine Datei unter `TEILE_ORDNER` anlegt
    (`git log --diff-filter=A`, `git log` laeuft neu -> alt, also die letzte Zeile).
    Baseline: der Katalog im Eltern-Commit dieses Commits - dort ist er noch der volle
    Stand (872 Zeilen, Quelle `git show <umzug>^:docs/tech/SCRIPTS.md | wc -l`, 2026-12-14);
    danach wird er zum eingefrorenen Index.
    Keine Zeilenzahl-Schwelle mehr: die alte Suche (neuester Stand mit >= 500 nicht-leeren
    Zeilen) brach zusammen, sobald der Index ueber die Schwelle waechst (der Index auf
    origin/main hatte 498 Zeilen, unser Eintrag hob ihn auf 500; Merge-Warteschlange
    PR #4337, Lauf 49121458014).
    Findet sich der Commit nicht, schlaegt der Test laut fehl (kein stilles Skip).
    """
    shas = _git_lines(ROOT, "log", "--diff-filter=A", "--format=%H", "--", TEILE_ORDNER)
    if not shas:
        raise AssertionError("der Umzug ist nicht gebaut: kein Commit legt eine Datei "
                             "unter %s an" % TEILE_ORDNER)
    umzug = shas[-1]
    p = _git(ROOT, "show", "%s^:%s" % (umzug, KATALOG))
    if p.returncode != 0:
        raise AssertionError("der Umzug-Commit %s hat keinen Katalog %s im Eltern-Commit "
                             "(der Umzug ist nicht gebaut)" % (umzug, KATALOG))
    return umzug, p.stdout


def _baseline_katalog() -> str:
    """Der volle Katalog vor dem Umzug."""
    return _umzug_und_baseline()[1]


def _teil_text_im_umzug(umzug: str, name: str):
    """Text der Einzeldatei IM Umzug-Commit (None: Datei kam erst spaeter dazu)."""
    p = _git(ROOT, "show", "%s:%s/%s" % (umzug, TEILE_ORDNER, name))
    return p.stdout if p.returncode == 0 else None


# ===========================================================================
# Beispiel 6 - der produktive Index-Einfrier-Pruefer
# ===========================================================================

def test_beispiel_6_index_einfrieren_gruen_und_rot(welt):
    """Beispiel 6: neues Skript ohne Index-Zeile ist gruen; ein toter Zeiger ist rot mit Namen."""
    teile = welt / TEILE_ORDNER
    teile.mkdir(parents=True, exist_ok=True)
    _schreibe(welt / "scripts" / "x.py", "X = 1\n")
    _schreibe(teile / "x.md", "# Skript x\n\nProbe.\n")

    befunde = _index_pruefer(welt)
    assert befunde == [], (
        "ein neues Skript ohne Index-Zeile darf den Einfrier-Pruefer nicht rot machen "
        "(der neue Eintrag ist die Datei selbst): %r" % (befunde,))

    index = (welt / KATALOG).read_text(encoding="utf-8")
    zeilen = index.splitlines()
    kopf_pos = next((i for i, z in enumerate(zeilen) if re.match(r"^## 12\.", z)), None)
    assert kopf_pos is not None, (
        "die Probe braucht eine Ueberschrift 12 im Index: %r"
        % [z for z in zeilen if z.startswith("## ")][-5:])
    ende = next((i for i in range(kopf_pos + 1, len(zeilen))
                 if zeilen[i].startswith("## ")), len(zeilen))

    # R2/N2: den VORHANDENEN Zeiger der Ueberschrift auf eine fehlende Datei umbiegen,
    # statt einen zweiten, toten Zeiger danebenzulegen. Ein Pruefer, der nur "mindestens
    # ein Zeiger trifft" verlangt, muss so ebenfalls anschlagen.
    ersetzt = 0
    for i in range(kopf_pos + 1, ende):
        neu, zahl = _ZEIGER.subn(
            lambda m: m.group(0).replace(m.group(1), "gibtsnicht.md"), zeilen[i])
        zeilen[i] = neu
        ersetzt += zahl
    assert ersetzt, (
        "die Probe braucht einen vorhandenen Zeiger unter der Ueberschrift 12; "
        "Abschnitt 12: %r" % (zeilen[kopf_pos:ende],))
    _schreibe(welt / KATALOG, "\n".join(zeilen) + "\n")

    befunde = _index_pruefer(welt)
    text = "\n".join(befunde)
    assert befunde, "ein Zeiger auf eine fehlende Datei muss rot melden"
    assert "gibtsnicht.md" in text, "der Befund muss die fehlende Datei nennen: %r" % (befunde,)
    assert re.search(r"\b12\b", text), "der Befund muss die Ueberschrift nennen: %r" % (befunde,)


# ===========================================================================
# Beispiel 5a - Hauptordner: Erzeugnisse fehlen, eingecheckte Dateien bleiben
# ===========================================================================

def test_beispiel_5a_lookup_laesst_gecheckte_dateien_unberuehrt_und_ff_push_geht(welt, tmp_path):
    """Beispiel 5a: neue Regel, alter Wegweiser, fehlende Erzeugnisse - nichts Gechecktes aendert sich."""
    origin = tmp_path / "origin.git"
    _ok(welt, "init", "--bare", "-q", str(origin))
    _ok(welt, "remote", "add", "origin", str(origin))
    _ok(welt, "push", "-q", "origin", "main")

    wegweiser_vorher = {p.relative_to(welt).as_posix(): p.read_bytes()
                        for p in sorted((welt / "regeln" / "_wegweiser").glob("*.md"))}
    tabelle_vorher = (welt / TABELLE).read_bytes()

    for rel in _produkte(welt):
        (welt / rel).unlink(missing_ok=True)
    # Eine neue Regel in einer BESTEHENDEN Lage: der eingecheckte Wegweiser ist damit alt.
    _neue_dateien(welt, {"regeln/bei-auditor-lauf-pruefung/regel_neu_probe.md":
                         _regel_text("regel_neu_probe.md", "Bei Auditor-Lauf-Pr\u00fcfung")},
                  nachricht="Neue Regel")

    p = _lookup(welt, "--list")
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert (welt / MEMORY).is_file(), "regeln/MEMORY.md wurde nicht selbst erzeugt"
    assert (welt / UEBERSICHT).is_file(), "die Regelkarte wurde nicht selbst erzeugt"

    # Das dritte Erzeugnis ausdruecklich: der Lagen-Teil als eigene, nicht eingecheckte Datei.
    lagen = _lagen_produkte(welt)
    assert lagen, ("der Lagen-Teil fehlt; situationen-Traeger: %r"
                   % (_situationen_rel(welt),))
    for rel in lagen:
        assert (welt / rel).is_file(), "der Lagen-Teil wurde nicht erzeugt: %s" % rel
        assert _lagen_ausgefuellt(welt / rel), "der Lagen-Teil ist leer: %s" % rel
    assert "regel_neu_probe.md" in (welt / MEMORY).read_text(encoding="utf-8"), (
        "die neue Regel fehlt im erzeugten Verzeichnis")

    wegweiser_nachher = {p2.relative_to(welt).as_posix(): p2.read_bytes()
                         for p2 in sorted((welt / "regeln" / "_wegweiser").glob("*.md"))}
    assert wegweiser_nachher == wegweiser_vorher, (
        "der eingeschraenkte Weg darf eingecheckte Wegweiser nie anfassen")
    assert (welt / TABELLE).read_bytes() == tabelle_vorher, (
        "die eingecheckte Tabelle darf unveraendert bleiben")
    assert _ok(welt, "status", "--porcelain") == "", "keine Git-Spur erwartet"
    assert _ok(welt, "diff", "--stat") == "", "keine Aenderung an eingecheckten Dateien"

    p = _git(welt, "push", "-q", "origin", "main")
    assert p.returncode == 0, ("der Push muss als ff durchgehen: %s%s" % (p.stdout, p.stderr))
    assert _ok(welt, "rev-parse", "HEAD") == _ok(welt, "rev-parse", "origin/main")


# ===========================================================================
# Beispiel 5 - Idempotenz und Pruef-Check
# ===========================================================================

def test_beispiel_5_zweiter_lauf_bytegleich_und_pruefcheck_gruen(welt):
    """Beispiel 5: zweiter Lauf ohne Regelaenderung ist bytegleich; Pruef-Check meldet gruen."""
    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    stand = _baustand(welt)
    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    nachher = _baustand(welt)
    geaendert = sorted(rel for rel in set(stand) | set(nachher)
                       if stand.get(rel) != nachher.get(rel))
    assert not geaendert, "zweiter Lauf aenderte Dateien: %r" % (geaendert[:10],)

    pruef = _pruefcheck(welt)
    erg = _pruefcheck_ergebnis(pruef)
    assert erg["befunde"] == [], (
        "Pruef-Check meldet Befunde: %r" % (erg["befunde"],))
    assert "\U0001f7e2" in "\n".join(erg["lines"]), (
        "Pruef-Check ist nicht gruen: %r" % (erg["lines"],))


@pytest.mark.parametrize("quelle", ["MEMORY_kopf.md", "MEMORY_archiv.md"])
def test_beispiel_5_fehlende_quelle_pruefcheck_rot_und_nennt_sie(welt, quelle):
    """Beispiel 5: fehlt eine Quelldatei, meldet der Pruef-Check rot und nennt sie.

    R4/Q1: Gemeint ist DIESER Befund. Genau der ROTE Befund muss die fehlende Quelle nennen;
    ein beliebiger anderer roter Befund plus der Name irgendwo in stdout/stderr (etwa aus
    einem fail-closed-Absturz) genuegt nicht. Beide Quellen, weil die Regel "fehlt eine
    Quelldatei" fuer jede Quelle gilt.
    """
    pfad = welt / QUELLEN / quelle
    if not pfad.is_file():
        pytest.fail("W2-E2 nicht gebaut: %s fehlt" % pfad.relative_to(welt).as_posix())
    pfad.unlink()

    pruef = _pruefcheck(welt)
    # R2/N3: ein Absturz, der den Dateinamen in der Fehlermeldung nennt, ist kein "roter
    # Befund". Verlangt wird eine echte Rueckgabe von `check_2` und der Name der Quelle.
    erg = _pruefcheck_ergebnis(pruef)
    assert erg["befunde"], (
        "eine fehlende Quelle muss als Befund aus check_2 kommen, nicht als Absturz: "
        "%s%s" % (pruef.stdout, pruef.stderr))
    # R4/Q1: Rot und Quellname muessen im SELBEN Befund stehen. GELB ist der Standard-
    # Schweregrad (`hygiene_checks.py:756`); stderr und eine blosse Textzeile zaehlen nicht.
    rote_mit_namen = [b for b in erg["befunde"]
                      if isinstance(b, dict) and b.get("severity") == ROT
                      and quelle in _befund_text(b)]
    assert rote_mit_namen, (
        "kein ROT (%s) eingestufter Befund nennt die fehlende Quelle %s; der ROTE Befund "
        "selbst muss sie nennen (stdout/stderr zaehlen nicht): Befunde %r, Ausgabe %s%s"
        % (ROT, quelle, erg["befunde"], pruef.stdout, pruef.stderr))
    nicht_rot_mit_namen = [b for b in erg["befunde"]
                           if quelle in _befund_text(b)
                           and not (isinstance(b, dict) and b.get("severity") == ROT)]
    assert not nicht_rot_mit_namen, (
        "der Befund zur fehlenden Quelle darf nicht gelb (oder ohne Severity) sein, "
        "Gelb %s ist der Standard: %r" % (GELB, nicht_rot_mit_namen))


# ===========================================================================
# Beispiel 5b-5e - Erzeugen aus den Quellen, Eingabe-Stempel
# ===========================================================================

def test_beispiel_5b_erzeugen_setzt_kopf_liste_und_archiv_zusammen(tmp_path):
    """Beispiel 5b: Quellen setzen Kopf, Liste, Archiv zusammen; keine .md ohne Frontmatter."""
    welt = tmp_path / "welt"
    _bauen_klein(welt, mit_memory=True)

    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    text = (welt / MEMORY).read_text(encoding="utf-8")
    assert "PROBE-KOPF" in text and "PROBE-ARCHIV" in text, text
    assert "ALTE-PROSA" not in text and "ALTES-ARCHIV" not in text, (
        "Kopf und Archiv kommen aus den Quellen, nicht aus der alten Datei: %s" % text)
    i_kopf, i_liste, i_archiv = (text.index("PROBE-KOPF"),
                                 text.index("regel_a.md"), text.index("PROBE-ARCHIV"))
    assert i_kopf < i_liste < i_archiv, "Reihenfolge Kopf, Liste, Archiv verletzt"
    assert "regel_b.md" in text, "die Liste nennt nicht alle Regeln"

    ohne_kopf = _md_ohne_frontmatter(welt / "regeln")
    assert not ohne_kopf, "Datei(en) ohne Frontmatter unter regeln/: %r" % (ohne_kopf,)
    # R4/Q3: nicht nur die Wegwerf-Welt - auch der echte Bestand des Ticket-Ordners muss
    # sauber sein (dieselbe Suche wie `_regel_pfade`). Eine falsch in `regeln/` abgelegte
    # Quelldatei ohne Kopf wuerde sonst erst beim spaeteren Bau auffallen.
    echt_ohne_kopf = _md_ohne_frontmatter(ROOT / "regeln")
    assert not echt_ohne_kopf, (
        "im echten regeln/ liegt eine .md ohne Frontmatter: %r" % (echt_ohne_kopf,))

    # Fehlt eine Quelle, endet er mit deren Dateinamen und schreibt nichts.
    ohne = tmp_path / "ohne_quelle"
    _bauen_klein(ohne)
    (ohne / QUELLEN / "MEMORY_kopf.md").unlink()
    # R3/P2: "schreibt nichts" heisst der GANZE Dateibestand samt Bytes bleibt gleich. Ein
    # Erzeuger koennte sonst zuerst den Lagen-Teil schreiben oder die eingecheckte Tabelle
    # aendern und erst danach an der fehlenden Quelle abbrechen; die Einzelpruefungen unten
    # saehen das nicht. R4/Q2: auch ENTFERNTES zaehlt (Mengen-Differenz beider Richtungen).
    vorher = _baustand(ohne)
    p = _erzeugen(ohne)
    assert p.returncode != 0, "fehlende Quelle muss den Erzeuger anhalten"
    assert "MEMORY_kopf.md" in (p.stdout + p.stderr), (p.stdout, p.stderr)
    diff = _stand_diff(vorher, _baustand(ohne))
    assert not (diff["neu"] or diff["entfernt"] or diff["geaendert"]), (
        "bei fehlender Quelle darf der Erzeuger nichts schreiben oder loeschen: %r" % (diff,))


def test_beispiel_5c_lookup_erzeugt_drei_teile_ohne_memory(tmp_path):
    """Beispiel 5c: ohne regeln/MEMORY.md erzeugt `lookup` alle drei Teile aus den Quellen."""
    welt = tmp_path / "welt"
    _bauen_klein(welt)
    vorher = _baustand(welt)
    tabelle_vorher = (welt / TABELLE).read_bytes()

    p = _lookup(welt, "--situation", "Probe")
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "MEMORY.md fehlt" not in (p.stdout + p.stderr), (p.stdout, p.stderr)
    assert "regel_a.md" in p.stdout, "das Ergebnis fehlt: %s" % p.stdout

    text = (welt / MEMORY).read_text(encoding="utf-8")
    i_kopf, i_liste, i_archiv = (text.index("PROBE-KOPF"),
                                 text.index("regel_a.md"), text.index("PROBE-ARCHIV"))
    assert i_kopf < i_liste < i_archiv, "Reihenfolge Kopf, Liste, Archiv verletzt"
    assert (welt / UEBERSICHT).is_file(), "die Regelkarte wurde nicht erzeugt"
    nachher = _baustand(welt)
    neu = sorted(set(nachher) - set(vorher))
    lagen = [rel for rel in neu if rel.endswith(".json")
             and "situationen" in nachher[rel].decode("utf-8", errors="replace")]
    assert lagen, "keine neue Lagen-Datei entstanden: neu=%r" % (neu,)
    assert not any(rel.startswith("regeln/_wegweiser/") for rel in neu), (
        "der Lese-Weg schreibt keine eingecheckten Wegweiser")
    assert (welt / TABELLE).read_bytes() == tabelle_vorher, (
        "die eingecheckte Tabelle bleibt unveraendert")
    assert _ok(welt, "status", "--porcelain") == "", "keine Git-Spur erwartet"


def test_beispiel_5d_voller_erzeuge_ohne_memory_schreibt_alles(tmp_path):
    """Beispiel 5d: der volle `erzeugen` braucht keine vorhandene MEMORY.md."""
    welt = tmp_path / "welt"
    _bauen_klein(welt)

    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "MEMORY.md fehlt" not in (p.stdout + p.stderr), (p.stdout, p.stderr)
    text = (welt / MEMORY).read_text(encoding="utf-8")
    i_kopf, i_liste, i_archiv = (text.index("PROBE-KOPF"),
                                 text.index("regel_a.md"), text.index("PROBE-ARCHIV"))
    assert i_kopf < i_liste < i_archiv, "Reihenfolge Kopf, Liste, Archiv verletzt"
    wege = sorted((welt / "regeln" / "_wegweiser").glob("*.md"))
    assert len(wege) == 2, "je Lage ein Wegweiser erwartet, waren %d" % len(wege)
    wege_text = "\n".join(p2.read_text(encoding="utf-8") for p2 in wege)
    assert "regel_a.md" in wege_text and "regel_b.md" in wege_text
    assert (welt / UEBERSICHT).is_file()


def test_beispiel_5d_fehlende_quelle_nennt_ihren_namen(tmp_path):
    """Beispiel 5d: fehlt eine Quelle, bricht der volle Erzeuger mit dem Namen ab und schreibt nichts."""
    welt = tmp_path / "welt"
    _bauen_klein(welt)
    (welt / QUELLEN / "MEMORY_archiv.md").unlink()

    # R3/P2: "schreibt nichts" heisst der GANZE Dateibestand samt Bytes bleibt gleich; sonst
    # bliebe ein zuerst geschriebener Lagen-Teil oder eine geaenderte eingecheckte Datei
    # unentdeckt. R4/Q2: auch ENTFERNTES zaehlt (Mengen-Differenz beider Richtungen).
    vorher = _baustand(welt)
    p = _erzeugen(welt)
    assert p.returncode != 0, "fehlende Quelle muss den Erzeuger anhalten"
    assert "MEMORY_archiv.md" in (p.stdout + p.stderr), (p.stdout, p.stderr)
    diff = _stand_diff(vorher, _baustand(welt))
    assert not (diff["neu"] or diff["entfernt"] or diff["geaendert"]), (
        "bei fehlender Quelle darf der Erzeuger nichts schreiben oder loeschen: %r" % (diff,))


def _kante(uebersicht: str, von: str, nach: str):
    return re.search(r"^[^\n]*%s[^\n]*(?:\u2192|->)[^\n]*%s"
                     % (re.escape(von), re.escape(nach)), uebersicht, re.M)


def test_beispiel_5e_stempel_erkennt_verweis_aenderung(tmp_path):
    """Beispiel 5e: eine geaenderte Verweiszeile im Regeltext erzeugt die Uebersicht neu."""
    welt = tmp_path / "welt"
    _bauen_klein(welt, mit_memory=True)
    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert not _kante((welt / UEBERSICHT).read_text(encoding="utf-8"),
                      "regel_a.md", "regel_b.md"), "die Kante gibt es im Text noch nicht"

    _schreibe(welt / "regeln" / "probe-lage" / "regel_a.md",
              _regel_text("regel_a.md", "Probe-Lage", "Siehe `regel_b.md`."))
    p = _lookup(welt, "--list")
    assert p.returncode == 0, (p.stdout, p.stderr)
    uebersicht = (welt / UEBERSICHT).read_text(encoding="utf-8")
    assert _kante(uebersicht, "regel_a.md", "regel_b.md"), (
        "der Eingabe-Stempel hat die Textaenderung nicht erkannt:\n%s" % uebersicht)


def test_beispiel_5e_stempel_ignoriert_handgepflegten_schluessel(tmp_path):
    """Beispiel 5e: nur ein handgepflegter Tabellenschluessel aendert - das Erzeugnis bleibt byte-gleich."""
    welt = tmp_path / "welt"
    _bauen_klein(welt, mit_memory=True)
    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert (welt / MEMORY).is_file() and (welt / UEBERSICHT).is_file()

    # Ausgangslage: frisch erzeugt, nichts am Erzeugnis veraendert. Nur der handgepflegte
    # Schluessel wird geaendert; geprueft werden alle drei Erzeugnisse, soweit sie existieren
    # (der Lagen-Teil erst, wenn W2-E2 ihn als eigene Datei fuehrt).
    produkte = _produkte(welt)
    vorher = {rel: (welt / rel).read_bytes() for rel in produkte}
    tabelle_vorher = (welt / TABELLE).read_bytes()
    tabelle = json.loads((welt / TABELLE).read_text(encoding="utf-8"))
    tabelle["stand"] = "probe-2"
    _schreibe(welt / TABELLE, json.dumps(tabelle, indent=2, ensure_ascii=False) + "\n")
    assert (welt / TABELLE).read_bytes() != tabelle_vorher, "die Probe muss den Schluessel aendern"

    p = _lookup(welt, "--list")
    assert p.returncode == 0, (p.stdout, p.stderr)
    nachher = {rel: (welt / rel).read_bytes() for rel in produkte}
    assert nachher == vorher, (
        "ein handgepflegter Schluessel darf das Erzeugnis nicht neu erzeugen; geaendert: %r"
        % sorted(rel for rel in vorher if vorher[rel] != nachher.get(rel)))
