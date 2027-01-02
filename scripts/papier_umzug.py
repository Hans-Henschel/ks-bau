# -*- coding: utf-8 -*-
"""Kalter Stern - papier_umzug (SYS-SCHLANK-01 E3b, Ticket #1397).

Der Umzug-Baustein der Papier-Ordnung: ein Befehl zieht Papiere nach einer
Zuordnungs-Liste um (E4, Verweise ueber docmv) oder schiebt sie ins Archiv
(E5a/E7, Datei bytegleich, nur fremde Verweise umgebogen). Dieses Skript
bewegt nur, was die Liste nennt, loescht nie etwas und zieht nie einen Ordner
als Ganzes um. Mit --mit-archiv-verweisen werden zusaetzlich Archiv-Verweise
und die eigenen relativen Verweise des umgezogenen Papiers umgebogen;
die Zaehlung toter Links umfasst dann auch das Archiv (Standard unveraendert).

Unterbefehle (Detail: docs/tech/SCRIPTS.md, Abschnitt papier_umzug):
  liste-pruefen --liste <tsv>                        Liste gegen Bestand pruefen
  umziehen      --liste <tsv> [--docmv <python>] [--trocken] [--commit-je-schritt]
                [--low-confidence-ok]                Datei fuer Datei per docmv
  archivieren   --liste <tsv> [--trocken] [--mit-archiv-verweisen]
                git mv + Umbieger; Schalter: auch Archiv und eigene relative Verweise
  archiv-umzug  --liste <tsv> [--trocken]            Quelle IM Archiv -> Ziel im Vorhaben-Archiv
                (E5b: zweites Archiv zusammenfuehren; verschobene Dateien bytegleich, nur
                Verweise aus lebenden Dateien werden umgebogen)
  eigener-umzug --liste <tsv> [--trocken] [--ausser <datei>] [--mit-archiv-verweisen]
                [--eigene-verweise]
                (E5c/E5d: eigener Umzug ohne docmv - Nicht-Markdown, tiefe Ziele im
                Belege-Ordner, docmv-Absturz-Faelle; git mv je Datei mit Pruefsumme,
                Verweise aus lebenden Dateien umbiegen. Vorgabe: verschobene Dateien
                bytegleich; mit --eigene-verweise (E5d-L) werden zusaetzlich die eigenen
                relativen Verweise der umgezogenen .md nachgezogen)
  tote-links    [--mit-archiv]                       A5: tote Links zaehlen (Standard ohne Archiv)

Zuordnungs-Liste: je Zeile `quelle<TAB>ziel` (repo-relativ, POSIX), `#`-Kommentare
und Leerzeilen erlaubt.

Exit-Codes: 0 = ok | 2 = Befund oder Abbruch mit Klartext (Liste, Aufruf, docmv
fehlt/falsche Version, unsauberer Stand, Low-Confidence, neu tote Links nach dem Zug) | 1 = Werkzeug-
Fehler (git/docmv-Absturz, Pruefsumme nach git mv verschieden).
"""

import argparse
from collections import Counter
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)
import git_lesen  # noqa: E402  (Modul-Import: laeuft im bytecode-freien Import von `regeln_index._papier_umzug`, schreibt kein pyc ins Ziel-Repo)
import papier_pfade as pp  # noqa: E402
import wurzeln  # noqa: E402  (Papier-Namen; Basis bleibt --root, der Git-Arbeitsbaum)

# ---------------------------------------------------------------------------
# Konstanten (Wert, Quelle, Konsequenz)
# ---------------------------------------------------------------------------

# docmv-Pin. Wert: Version 0.1.0, sha256 des Wheels. Quelle: Praxistest
# plan/_runtime/1397/BEFUND_docmv.md (Wheel-Hash geprueft, Hans-Freigabe Download
# 2026-11-08). Folge: die Requirements-Dateien des Repos fuehren keine Hashes, darum steht
# der Pin hier; `umziehen` bricht mit Exit 2 ab, wenn die Wegwerf-venv eine andere Version
# meldet. Installiert wird NICHT durch dieses Skript.
DOCMV_VERSION = "0.1.0"
DOCMV_SHA256 = "470b1e7a814e87a92b6e3b879cfe133d38a9a6060612b757d23c1cb1c5c965f0"
DOCMV_PIN_ZEILE = f"docmv=={DOCMV_VERSION} --hash=sha256:{DOCMV_SHA256}"
# Hash der RECORD-Datei in docmv-0.1.0-py3-none-any.whl (einmal aus der geprueften Wheel gelesen).
DOCMV_RECORD_SHA256 = "fd15c3027a1b2296d0780015fa5492b9f41ade1262bdeceab12c22f93828eeec"
# sha256 ueber die sortierten Zeilen `pfad,sha256=...` aller gehashten RECORD-Eintraege der Wheel
# (16 Dateien: docmv/*.py, py.typed, METADATA, WHEEL, entry_points.txt, LICENSE). Die installierte
# RECORD-Datei ist NICHT bytegleich (pip ergaenzt INSTALLER/REQUESTED/Scripts), darum wird der
# Eintrags-Digest verglichen. Folge: eine Version 0.1.0 mit anderem Inhalt -> Exit 2.
DOCMV_RECORD_DIGEST = "8330e447e55527931206a99c60d2b9bf2365e1056301ba0f8907386732ca9b29"
DOCMV_ENV = "KS_DOCMV_PYTHON"

# Richtwert Laufzeit je docmv-Aufruf: 50-70 s (Quelle: BEFUND_docmv.md Probe A, fast alles
# Index-Aufbau). Folge: NUR Anzeige zur Orientierung, KEINE Stoppuhr; der Lauf endet ueber
# das Ende des Prozesses, nicht ueber ein Zeitlimit (AGENTS.md: Lebenszeichen vor Stoppuhr).
DOCMV_LAUFZEIT_RICHTWERT_S = (50, 70)

# Umbiege-Bereich: ALLE von git verfolgten Textdateien (Binaer/Nicht-UTF-8 wird uebersprungen),
# ausser jede Datei unter einem `_archive`-Segment (A5 zaehlt tote Links nur ausserhalb des
# Archivs; archivierte Papiere bleiben bytegleich). Quelle: Pruefung E3b (Hinweis: auch `agents/`,
# `config/`, `.opencode/`, `tests/` zeigen auf Papiere). Folge: ein Zug aendert ueberall dort,
# wo ein Verweis stehen kann; die Aenderungen sind Pfad-Text bzw. Link-Ziel (A5: Zaehlung toter Links vor/nach dem Zug).
AUSSCHLUSS_SEGMENT = wurzeln.ARCHIV_ORDNER
# Der Wegwerf-Ort liegt seit E5d-1 (#1399) direkt am Wurzel-Ordner (`_runtime/`).
# Er ist ignoriert und traegt keine Papier-Verweise; `lebende_dateien` laesst ihn
# darum aus.
# Folge: ein Umbieger-Lauf aendert dort nichts, auch wenn einmal eine getrackte
# Ausnahme-Datei darin liegt.
UMBIEGE_RUNTIME_WURZEL = wurzeln.RUNTIME_ORDNER

# Ziel-Orte des Plans (Quelle: BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung.md, Tabelle "Ort heute -> Ort
# danach"): neue Vorhaben-Tiefe `<pp.VORHABEN_ROOT>/<bereich>/<nr>-<name>/<datei>` (papier_pfade),
# `docs/referenz/<datei>`, `<wurzeln.REL_BELEGE>/<messreihe>/<datei>`, jeder Pfad mit `_archive`-Segment.
# Wert je Eintrag: (Praefix, Zahl der Segmente unterhalb des Praefixes inkl. Datei); `None` =
# beliebige Tiefe, mindestens ein Ordner unterhalb des Praefixes. Quelle E5c (Plan §E5c,
# "Werkzeug-Grenzen"): der Belege-Ordner nur mit Tiefe 2 passte auf 151 von 803 Beleg-Dateien, 642 liegen
# tiefer (Tiefe 3 bis 6, Stand 2026-11-17) - darum beliebige Tiefe unter `<messreihe>/`.
# Namens-Bann (`_`/`.` am Anfang) gilt fuer die Ordner unter dem Praefix, nicht fuer Datei-Inhalt
# (E5c: `__init__.py` in der Messreihe tempo_1169; E5d: `.gitattributes`).
# Folge: ein Ziel an anderer Stelle ist ein Befund in `liste-pruefen`/`umziehen`; `archivieren`
# verlangt `_archive`.
# E5d-4: Testdaten gehoeren zum Test - `tests/fixtures/bauplaene_testdaten/<datei>` (Tiefe 1).
ZIEL_ORTE = (("docs/referenz", 1), (wurzeln.REL_BELEGE, None),
             ("tests/fixtures/bauplaene_testdaten", 1))
ZIEL_ORTE_TEXT = (f"{pp.VORHABEN_ROOT}/<bereich>/<nr>-<name>/<datei>.md | docs/referenz/<datei> | "
                  f"{wurzeln.REL_BELEGE}/<messreihe>/<datei> | tests/fixtures/bauplaene_testdaten/<datei> | "
                  f"<...>/{AUSSCHLUSS_SEGMENT}/<datei>")

# Ziel-Wurzel des Modus `archiv-umzug` (E5b: das zweite Archiv unter <pp.VORHABEN_ROOT> zieht ins
# eine Vorhaben-Archiv, ARCHIV_UMZUG_ZIEL). Quelle: BAUPLAN_SYS-SCHLANK-01_E5-Altbestand.md §E5b („462
# Dateien (Unterordner bleiben)"). Folge: nur Ziele unterhalb dieser
# Wurzel sind in diesem Modus erlaubt; ein anderes Archiv-Ziel bricht `liste-pruefen` mit Befund ab.
ARCHIV_UMZUG_ZIEL = AUSSCHLUSS_SEGMENT + "/" + posixpath.basename(pp.VORHABEN_ROOT)

# git core.longpaths fuer docmv-Aufrufe unter Windows (Quelle: BEFUND_docmv.md, ohne den
# Wert scheitert der Checkout langer Pfade). Gilt nur im docmv-Unterprozess.
_GIT_LONGPATHS_ENV = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.longpaths",
                      "GIT_CONFIG_VALUE_0": "true"}

EX_OK, EX_FEHLER, EX_BEFUND = 0, 1, 2


class Abbruch(Exception):
    """Klartext-Abbruch; Exit-Code im Attribut."""

    def __init__(self, text, code=EX_BEFUND):
        super().__init__(text)
        self.code = code


# ---------------------------------------------------------------------------
# git-Helfer
# ---------------------------------------------------------------------------

def _git(root, *args, check=True, env=None):
    cmd = ["git", "-c", "core.quotepath=false", *args]
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True, env=git_lesen.lese_umgebung(env), **verborgen_kwargs())
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise Abbruch(f"git {' '.join(args)} scheiterte (Exit {proc.returncode}): {err.strip()}", EX_FEHLER)
    return proc.returncode, out, err


def _tracked(root):
    _, out, _ = _git(root, "ls-files", "-z")
    return {p for p in out.split("\0") if p}


def _norm(rel):
    s = str(rel).replace("\\", "/").strip()
    while s.startswith("./"):
        s = s[2:]
    return s


# ---------------------------------------------------------------------------
# Zuordnungs-Liste
# ---------------------------------------------------------------------------

def liste_lesen(pfad):
    """-> (zeilen, befunde). zeilen = [(nr, quelle, ziel)]; Form-Befunde (Spaltenzahl, Pfad-Form)."""
    zeilen, befunde = [], []
    try:
        # A4 (W-HAERTE-A): '-' liest die Liste aus stdin, ohne temporaere Datei.
        text = sys.stdin.read() if pfad == "-" else Path(pfad).read_text(encoding="utf-8")
    except OSError as exc:
        raise Abbruch(f"Liste nicht lesbar: {pfad} ({exc.__class__.__name__})")
    for nr, roh in enumerate(text.splitlines(), 1):
        if not roh.strip() or roh.lstrip().startswith("#"):
            continue
        teile = roh.split("\t")
        if len(teile) != 2 or not teile[0].strip() or not teile[1].strip():
            befunde.append(f"Zeile {nr}: erwartet `quelle<TAB>ziel`, gefunden {len(teile)} Spalte(n): {roh!r}")
            continue
        q, z = _norm(teile[0]), _norm(teile[1])
        for label, wert in (("Quelle", q), ("Ziel", z)):
            if (wert.startswith("/") or re.match(r"^[A-Za-z]:", wert)
                    or any(t in ("", ".", "..") for t in wert.split("/"))):
                befunde.append(f"Zeile {nr}: {label} ist kein sauberer repo-relativer Pfad: {wert!r}")
                break
        else:
            zeilen.append((nr, q, z))
    return zeilen, befunde


def ziel_ort_ok(z):
    """True, wenn `z` an einem der Ziel-Orte des Plans liegt (ZIEL_ORTE). Tiefe `None` =
    beliebige Tiefe unter dem Praefix, mindestens ein Ordner (E5c: Belege-Ordner); sonst exakt.
    Der `_`/`.`-Namens-Bann gilt fuer die ORDNER unter dem Praefix (Messreihe und Tieferes):
    Struktur-Namen, kein Beleg-Inhalt — E5c-Daten wie `__init__.py` und (E5d) `.gitattributes`
    unter einer Messreihe sind Inhalt und erlaubt; bei Tiefe 1 (Datei am Ort) gilt er fuer die
    Datei selbst (wie bisher)."""
    teile = z.split("/")
    if pp.vorhaben_ordner(z) is not None or AUSSCHLUSS_SEGMENT in teile[:-1]:
        return True
    # E5d-4: eine Nicht-`.md`-Anlage (z. B. `.svg` der Karte) liegt im selben Ticket-Ordner wie ihr
    # Papier; `vorhaben_ordner` kennt nur `.md`, also den Ordner mit einem `.md`-Platzhalter pruefen.
    if (len(teile) == 5 and not z.endswith(".md")
            and pp.vorhaben_ordner("/".join(teile[:-1] + ["x.md"])) is not None):
        return True
    for prefix, tiefe in ZIEL_ORTE:
        if not z.startswith(prefix + "/"):
            continue
        rest = teile[len(prefix.split("/")):]
        passt = (len(rest) >= 2) if tiefe is None else (len(rest) == tiefe)
        struktur = rest[:-1] if tiefe is None else rest
        if passt and not any(t.startswith(("_", ".")) for t in struktur):
            return True
    return False


def liste_pruefen(root, zeilen, modus=None):
    """Prueft Zeilen gegen Bestand und papier_pfade.
    modus: None | "umziehen" | "archivieren" | "archiv-umzug" | "eigener".
    -> Liste Befund-Strings (leer = sauber). Alle Befunde auf einmal."""
    root = Path(root)
    tracked = _tracked(root)
    tracked_lower = {t.lower() for t in tracked}
    befunde = []
    quellen, ziele = {}, {}
    alle_quellen = {q for _, q, _ in zeilen}
    for nr, q, z in zeilen:
        if q == z:
            befunde.append(f"Zeile {nr}: Quelle und Ziel sind gleich: {q}")
        if q not in tracked:
            ort = "ist ein Ordner" if (root / q).is_dir() else "existiert nicht (nicht von git verfolgt)"
            befunde.append(f"Zeile {nr}: Quelle {ort}: {q}")
        elif not (root / q).is_file():
            befunde.append(f"Zeile {nr}: Quelle von git verfolgt, aber nicht auf der Platte: {q}")
        teile_z = z.split("/")
        for k in range(1, len(teile_z)):
            eltern = "/".join(teile_z[:k])
            if eltern in tracked or (root / eltern).is_file():
                befunde.append(f"Zeile {nr}: Ziel liegt unter einer Datei ({eltern}); dort kann kein Ordner entstehen: {z}")
                break
        if q.lower() in quellen:
            befunde.append(f"Zeile {nr}: Quelle doppelt (auch Zeile {quellen[q.lower()]}): {q}")
        quellen.setdefault(q.lower(), nr)
        if z.lower() in ziele:
            befunde.append(f"Zeile {nr}: Ziel doppelt (auch Zeile {ziele[z.lower()]}): {z}")
        ziele.setdefault(z.lower(), nr)
        if z in alle_quellen and z != q:
            befunde.append(f"Zeile {nr}: Ziel ist Quelle einer anderen Zeile (Kettenumzug, Reihenfolge-Falle): {z}")
        elif z.lower() in tracked_lower or (root / z).exists():
            befunde.append(f"Zeile {nr}: Ziel ist nicht frei: {z}")
        im_archiv = AUSSCHLUSS_SEGMENT in z.split("/")[:-1]
        ort_ok = ziel_ort_ok(z)
        if modus == "umziehen":
            if not ort_ok:
                befunde.append(f"Zeile {nr}: Ziel an keinem erlaubten Ziel-Ort ({ZIEL_ORTE_TEXT}): {z}")
            if not q.endswith(".md"):
                befunde.append(f"Zeile {nr}: umziehen verschiebt nur .md-Papiere (docmv): {q}")
        elif modus == "archivieren":
            if not im_archiv:
                befunde.append(f"Zeile {nr}: Ziel nicht unter `{AUSSCHLUSS_SEGMENT}/`: {z}")
            if AUSSCHLUSS_SEGMENT in q.split("/")[:-1]:
                befunde.append(f"Zeile {nr}: Quelle liegt schon im Archiv: {q}")
        elif modus == "archiv-umzug":
            # E5b: Quelle MUSS im Archiv liegen, Ziel MUSS unter der einen Archiv-Wurzel liegen.
            if AUSSCHLUSS_SEGMENT not in q.split("/")[:-1]:
                befunde.append(f"Zeile {nr}: Quelle liegt nicht im Archiv (`{AUSSCHLUSS_SEGMENT}`-Segment fehlt): {q}")
            if not z.startswith(ARCHIV_UMZUG_ZIEL + "/"):
                befunde.append(f"Zeile {nr}: Ziel nicht unter `{ARCHIV_UMZUG_ZIEL}/`: {z}")
        elif modus == "eigener":
            # E5c/E5d: Quelle ausserhalb des Archivs (dafür ist `archiv-umzug` da), Ziel an
            # einem Ziel-Ort des Plans (ZIEL_ORTE, Belege-Ordner in beliebiger Tiefe), jede
            # Endung erlaubt (docmv kann Nicht-Markdown nicht).
            if not ort_ok:
                befunde.append(f"Zeile {nr}: Ziel an keinem erlaubten Ziel-Ort ({ZIEL_ORTE_TEXT}): {z}")
            if AUSSCHLUSS_SEGMENT in q.split("/")[:-1]:
                befunde.append(f"Zeile {nr}: Quelle liegt im Archiv (dafür ist `archiv-umzug` da): {q}")
        elif not ort_ok:
            befunde.append(f"Zeile {nr}: Ziel an keinem erlaubten Ziel-Ort ({ZIEL_ORTE_TEXT}): {z}")
    return befunde


# ---------------------------------------------------------------------------
# Umbieger: Link-Ziele (nur archivieren) und Pfad-Nennungen (Backtick, datei:zeile)
# ---------------------------------------------------------------------------

_REF_DEF = re.compile(r"^(\s{0,3}\[[^\]\n]+\]:[ \t]*)(<[^>\n]+>|\S+)")
_SCHEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_INLINE_DEST = re.compile(r"\]\((<[^>\n]+>|[^)\s]+)")

# ---------------------------------------------------------------------------
# Zerlegung (markdown-it-py, CommonMark) - fuer Umbieger und Link-Zaehlung
# ---------------------------------------------------------------------------
# Was ein Zeichen im Markdown ist (Code-Zaun, Code-Block, Inline-Code, Link-Text, Link-Ziel,
# gewoehnlicher Text), entscheidet ausschliesslich der CommonMark-Parser `markdown-it-py`
# (Pin MARKDOWN_IT_VERSION), nie ein eigener Regex.
#
# Verfahren "Probe" (Rueckweg von Token auf Zeichen-Positionen; kein Raten): markdown-it liefert
# keine Spalten, nur Zeilenbereiche (`token.map`). Darum werden Kandidaten-Stellen im Rohtext
# durch Regex gesucht (`](ziel)`, Pfad-Nennung aus der Zuordnungs-Liste) und JEDE Kandidaten-
# Stelle wird einzeln durch einen eindeutigen Marker `ZQX<n>ZQX` ersetzt; alle Marker einer Runde
# stehen in EINEM Probe-Text, der EINMAL geparst wird. Wo der Marker in den Token landet, ist der
# Ort der Stelle:
#   zaun       fence / code_block (inkl. Info-Text)        -> gesperrt
#   code       code_inline ausserhalb von Link-Text         -> aenderbar (nur Pfad-Nennung)
#   text       text ausserhalb von Link-Text                -> aenderbar (nur Pfad-Nennung)
#   linktext   code/text innerhalb link_open..link_close    -> gesperrt (jede Link-Form, auch
#              Referenz/Shortcut/Autolink, auch Code mit `]` darin)
#   ziel       href eines link_open                         -> Link-Ziel (nur Ziel wird ersetzt)
#   geschuetzt html_block/html_inline, Bild, Link-Titel     -> gesperrt
# Referenz-Definitionen (`[r]: ziel`) liefert markdown-it ueber env["references"][..]["map"]
# (Zeilenbereich); ihr Ziel steht in der Zeile (Regex _REF_DEF) und gilt dort als `ziel`.
# Nicht eindeutig (Marker nirgends oder in zwei Orten gefunden) -> Abbruch mit Datei:Zeile,
# Exit 2; es wird nie still ersetzt. Grenze: der Probe-Text hat an den Stellen kein `_`/`*` der
# Pfade mehr; eine Betonung, die genau an einem solchen Pfad haengt, koennte anders geparst werden
# (dann Befund statt Ersetzung moeglich, nie eine falsche stille Ersetzung ausser Text<->Code).

MARKDOWN_IT_VERSION = "4.2.0"
_MD = None
_MARKER = re.compile(r"ZQX(\d+)ZQX")


def _markdown():
    """Der CommonMark-Parser (Lazy-Import: das Modul bleibt ohne markdown-it-py importierbar)."""
    global _MD
    if _MD is None:
        try:
            from markdown_it import MarkdownIt
        except ImportError:
            raise Abbruch(f"markdown-it-py fehlt. Pin: markdown-it-py=={MARKDOWN_IT_VERSION} "
                          f"(requirements-adapter.txt). Das Skript installiert nichts.")
        _MD = MarkdownIt("commonmark")
    return _MD


def normalizeReference(label):
    """Referenz-Label normalisiert wie markdown-it (Gross-/Kleinschreibung, Leerraum)."""
    from markdown_it.common.utils import normalizeReference as norm
    return norm(label)


def gesperrte_zeilen(text):
    """0-basierte Zeilen, die in Code-Zaun oder Code-Block liegen (markdown-it `fence`/`code_block`,
    auch in Zitaten und Listen)."""
    zeilen = set()
    for t in _markdown().parse(text, {}):
        if t.type in ("fence", "code_block") and t.map:
            zeilen.update(range(t.map[0], t.map[1]))
    return zeilen


def _orte(probe_text, bilder_ziel=False):
    """-> {marker_nr: {ort, ...}} fuer alle Marker im Probe-Text (Orte siehe oben).
    bilder_ziel=True: die Quelle eines Bildes (`![alt](quelle)`) gilt als Link-Ziel `ziel` statt
    `geschuetzt` (bei ausgehenden Verweisen umgezogener Dateien)."""
    orte = {}

    def sehen(inhalt, ort):
        for m in _MARKER.finditer(inhalt or ""):
            orte.setdefault(int(m.group(1)), set()).add(ort)

    for t in _markdown().parse(probe_text, {}):
        if t.type in ("fence", "code_block"):
            sehen(t.content, "zaun")
            sehen(t.info, "zaun")
        elif t.type == "html_block":
            sehen(t.content, "geschuetzt")
        elif t.type == "inline":
            tiefe = 0
            for c in t.children or []:
                if c.type == "link_open":
                    for name, wert in (c.attrs or {}).items():
                        sehen(wert, "ziel" if name == "href" else "geschuetzt")
                    tiefe += 1
                elif c.type == "link_close":
                    tiefe -= 1
                elif c.type == "image":
                    sehen(c.content, "geschuetzt")
                    for name, wert in (c.attrs or {}).items():
                        sehen(wert, "ziel" if bilder_ziel and name == "src" else "geschuetzt")
                elif c.type == "html_inline":
                    sehen(c.content, "geschuetzt")
                elif c.type == "code_inline":
                    sehen(c.content, "linktext" if tiefe else "code")
                else:
                    sehen(c.content, "linktext" if tiefe else "text")
    return orte


def _proben(rel, zeilen, stellen, bilder_ziel=False):
    """stellen = [(zeile_idx, start, ende)] (je Zeile ueberschneidungsfrei). -> Liste Orte (je Stelle)."""
    if any(_MARKER.search(z) for z in zeilen):
        raise Abbruch(f"{rel}: enthaelt selbst Text der Form ZQX<zahl>ZQX (Probe-Marker); Zerlegung nicht moeglich.")
    kopie = list(zeilen)
    je_zeile = {}
    for n, (i, s, e) in enumerate(stellen):
        je_zeile.setdefault(i, []).append((s, e, n))
    for i, liste in je_zeile.items():
        z = kopie[i]
        for s, e, n in sorted(liste, reverse=True):
            z = z[:s] + f"ZQX{n}ZQX" + z[e:]
        kopie[i] = z
    orte = _orte("\n".join(kopie), bilder_ziel)
    ergebnis = []
    for n, (i, s, e) in enumerate(stellen):
        o = orte.get(n, set())
        if len(o) != 1:
            raise Abbruch(f"{rel}:{i + 1}: Stelle `{zeilen[i][s:e]}` nicht eindeutig zuordenbar "
                          f"(Orte {sorted(o) or 'keiner'}); es wird nie still ersetzt.")
        ergebnis.append(next(iter(o)))
    return ergebnis


class _Datei:
    """Eine Datei mit ihrer Zerlegung; Zeilen bleiben bytegenau (Umbieger schreibt zurueck)."""

    def __init__(self, rel, text):
        self.rel = rel
        self.text = text
        self.zeilen = self.text.split("\n")
        self.md = rel.endswith(".md")
        self._ref = None

    def _referenzen(self):
        if self._ref is None:
            env = {}
            _markdown().parse(self.text, env)
            self._ref = env.get("references", {})
        return self._ref

    def refdef_zeilen(self):
        return {i for r in self._referenzen().values() if r.get("map") for i in range(r["map"][0], r["map"][1])}

    def _label_klammer(self, i, s, e):
        """True, wenn die Stelle (Zeile i, s:e) in einer `[...]`-Gruppe liegt, deren Text ein definiertes
        Referenz-Label ist (Shortcut-/Collapsed-Link oder Label-Teil eines Referenz-Links). Grund: die
        Probe ersetzt die Stelle durch einen Marker; dadurch passt das Label nicht mehr zur Definition,
        und der Link wuerde in der Probe zu Text. Solche Stellen gelten deshalb als Link-Text (gesperrt)."""
        refs = self._referenzen()
        if not refs:
            return False
        z, stapel = self.zeilen[i], []
        for k, c in enumerate(z):
            if c == "[" and (k == 0 or z[k - 1] != "\\"):
                stapel.append(k)
            elif c == "]" and stapel and z[k - 1] != "\\":
                a = stapel.pop()
                if a < s and e <= k and normalizeReference(z[a + 1:k]) in refs:
                    return True
        return False

    def stellen(self, idxs, mapping=None, dest_filter=None, mit_dests=True, bilder_ziel=False):
        """Klassifiziert die Kandidaten-Stellen der Zeilen `idxs`.
        -> (dests, nennungen): dests {idx: [(start, ende)]} = echte Link-Ziele (Inline und Referenz-
        Definition); nennungen {idx: [(start, ende, src)]} = Pfad-Nennungen der Liste in `text`/`code`.
        dest_filter(raw) -> bool wählt Link-Ziel-Kandidaten vor (None = alle). Nicht-Markdown-Dateien:
        nur Nennungen, ueberall aenderbar."""
        dests, nenn = {}, {}
        rx = _nennungs_regex(mapping) if mapping else None
        if not self.md:
            if rx:
                for i in sorted(idxs):
                    treffer = [(m.start(1), m.end(1), m.group(1)) for m in rx.finditer(self.zeilen[i])]
                    if treffer:
                        nenn[i] = treffer
            return dests, nenn
        refl = self.refdef_zeilen() if any(_REF_DEF.match(self.zeilen[i]) for i in idxs) else set()
        if mit_dests:
            proben = []
            for i in sorted(idxs):
                z = self.zeilen[i]
                if i in refl:
                    m = _REF_DEF.match(z)
                    if m and (dest_filter is None or dest_filter(m.group(2))):
                        dests.setdefault(i, []).append((m.start(2), m.end(2)))
                    continue
                for m in _INLINE_DEST.finditer(z):
                    if dest_filter is None or dest_filter(m.group(1)):
                        proben.append((i, m.start(1), m.end(1)))
            if proben:
                for (i, s, e), ort in zip(proben, _proben(self.rel, self.zeilen, proben, bilder_ziel)):
                    if ort == "ziel":
                        dests.setdefault(i, []).append((s, e))
        if rx:
            kandidaten = [(i, m.start(1), m.end(1), m.group(1)) for i in sorted(idxs) if i not in refl
                          for m in rx.finditer(self.zeilen[i])]
            if kandidaten:
                orte = _proben(self.rel, self.zeilen, [(i, s, e) for i, s, e, _ in kandidaten])
                for (i, s, e, src), ort in zip(kandidaten, orte):
                    if ort in ("text", "code") and not self._label_klammer(i, s, e):
                        nenn.setdefault(i, []).append((s, e, src))
        return dests, nenn


def _anwenden(zeile, aenderungen):
    """aenderungen = [(start, ende, ersatz)] ueberschneidungsfrei -> neue Zeile."""
    for s, e, ersatz in sorted(aenderungen, reverse=True):
        zeile = zeile[:s] + ersatz + zeile[e:]
    return zeile


def _nennungs_regex(mapping):
    alt = "|".join(re.escape(s) for s in sorted(mapping, key=len, reverse=True))
    return re.compile(r"(?<![\w./-])(" + alt + r")(?![\w/-])(?!\.\w)")


def _link_ziel_umbiegen(ziel, datei_rel, mapping, neuer_rel=None):
    """ziel = Roh-Linkziel. -> neues Roh-Linkziel oder None (nicht betroffen)."""
    klammer = ziel.startswith("<") and ziel.endswith(">")
    inner = ziel[1:-1] if klammer else ziel
    m = re.match(r"^([^#?]*)(.*)$", inner)
    pfad, rest = m.group(1), m.group(2)
    if not pfad or _SCHEMA.match(pfad) or pfad.startswith("/"):
        return None
    aufgeloest = posixpath.normpath(posixpath.join(posixpath.dirname(datei_rel), unquote(pfad)))
    dst = mapping.get(aufgeloest)
    if dst is None and neuer_rel is not None:
        dst = aufgeloest
    if dst is None:
        return None
    neu = posixpath.relpath(dst, posixpath.dirname(neuer_rel if neuer_rel is not None else datei_rel) or ".")
    if pfad.startswith("./") and not neu.startswith("."):
        neu = "./" + neu
    if "%" in pfad:
        neu = quote(neu, safe="/.-_~")
    neu += rest
    return f"<{neu}>" if klammer else neu


def text_umbiegen(text, datei_rel, mapping, links, neuer_rel=None):
    """Biegt Verweise auf die Quellen von `mapping` um (src -> dst, repo-relativ).
    Stellenmenge (Zerlegung siehe `_Datei.stellen`):
    Link-Ziel `](ziel)` und Referenz-Definition (nur links=True, nur .md) sowie volle repo-relative
    Pfad-Nennung (auch `datei:zeile`) in Inline-Code und gewoehnlichem Text. NIE: Code-Zaeune und
    Code-Bloecke (auch in Zitaten/Listen), Link-Text jeder Form (auch mit Code darin), HTML.
    Bild-Ziele werden nur bei eigenen Verweisen einer umgezogenen Datei nachgezogen und (E5d-4) wenn
    eine Nicht-`.md`-Datei umzieht (dann zeigen die Bild-Ziele darauf).
    Aendert nur Ziel bzw. Pfad-Text. -> (neuer_text, anzahl_ersetzungen). Nicht eindeutig
    zuordenbare Stelle -> Abbruch (Exit 2)."""
    if not mapping:
        return text, 0
    # E5d-4: zieht eine Nicht-`.md`-Datei um (Bild, `.svg`), gehoeren die `![](...)`-Ziele darauf zu den
    # Verweisen, die mitwandern; sonst wuerde jedes Bild in einem anderen Papier tot (Folge: A5 rot).
    bild_ziele = any(not q.endswith(".md") for q in mapping)
    d = _Datei(datei_rel, text)
    rx = _nennungs_regex(mapping)
    mit_dests = bool(links and d.md)
    kandidaten = {i for i, z in enumerate(d.zeilen)
                  if rx.search(z) or (mit_dests and ("](" in z or _REF_DEF.match(z)))}
    if not kandidaten:
        return text, 0
    dests, nenn = d.stellen(kandidaten, mapping,
                            (lambda raw: _link_ziel_umbiegen(raw, datei_rel, mapping, neuer_rel) is not None),
                            mit_dests, bilder_ziel=(neuer_rel is not None or bild_ziele))
    zeilen, zaehler = list(d.zeilen), 0
    for i in set(dests) | set(nenn):
        aend = []
        for s, e in dests.get(i, []):
            neu = _link_ziel_umbiegen(zeilen[i][s:e], datei_rel, mapping, neuer_rel)
            if neu is not None:
                aend.append((s, e, neu))
        aend += [(s, e, mapping[src]) for s, e, src in nenn.get(i, [])]
        zaehler += len(aend)
        zeilen[i] = _anwenden(zeilen[i], aend)
    return "\n".join(zeilen), zaehler


def text_ausgehend_umbiegen(text, alt_rel, neu_rel, mapping):
    """Zieht die EIGENEN relativen Links einer verschobenen Datei nach (W-RK-5 E1, #1715).

    `text` ist der Inhalt der Datei, die von `alt_rel` nach `neu_rel` (repo-relativ, POSIX) zieht.
    Jedes relative Link-Ziel (Inline-Link, Bild, Referenz-Definition) wird gegen den ALTEN Ort
    aufgeloest; steht das aufgeloeste Ziel in `mapping` (Geschwister, das ebenfalls zieht), gilt
    dessen NEUER Ort; das Ergebnis ist der relative Pfad vom NEUEN Ort der Datei. Schreibweise
    (`./`, `%`-Kodierung, `#anker`/`?query`, `<...>`) wie `_link_ziel_umbiegen`; ist das neue Ziel
    gleich dem alten, bleibt die Stelle unberuehrt. NIE: Code-Zaeune/-Bloecke, Link-Text, HTML,
    Web-Links, reine Anker, absolute Pfade. Ein schon toter Link behaelt sein aufgeloestes Ziel
    (er bleibt tot, aber als bekannte Stelle fuer `neu_tote_links`). Nur .md-Dateien.
    -> (neuer_text, anzahl_ersetzungen). Nicht eindeutig zuordenbare Stelle -> Abbruch (Exit 2).
    Eingehende Verweise (andere Dateien auf die verschobene) sind NICHT Teil dieser Funktion: das
    macht `umbiegen_lauf`."""
    d = _Datei(alt_rel, text)
    if not d.md:
        return text, 0

    def aendert(raw):
        neu = _link_ziel_umbiegen(raw, alt_rel, mapping, neu_rel)
        return neu is not None and neu != raw

    kandidaten = {i for i, z in enumerate(d.zeilen) if "](" in z or _REF_DEF.match(z)}
    if not kandidaten:
        return text, 0
    dests, _ = d.stellen(kandidaten, None, aendert, True, bilder_ziel=True)
    zeilen, zaehler = list(d.zeilen), 0
    for i, stellen in dests.items():
        aend = [(s, e, _link_ziel_umbiegen(zeilen[i][s:e], alt_rel, mapping, neu_rel))
                for s, e in stellen]
        zaehler += len(aend)
        zeilen[i] = _anwenden(zeilen[i], aend)
    return "\n".join(zeilen), zaehler


def lebende_dateien(root, ausser=(), mit_archiv=False):
    """Alle tracked Dateien ausser `_archive`-Segment, dem Wegwerf-Ort `_runtime/` und
    `ausser`."""
    _, out, _ = _git(root, "ls-files", "-z")
    ausser = set(ausser)
    return sorted(p for p in out.split("\0")
                  if p and (mit_archiv or AUSSCHLUSS_SEGMENT not in p.split("/")) and p not in ausser
                  and not p.startswith(UMBIEGE_RUNTIME_WURZEL + "/"))


def zaehl_dateien(root, mit_archiv=False):
    """A5-Zaehlbereich: alle von git verfolgten `.md`-Dateien ausser `_archive`-Segment."""
    _, out, _ = _git(root, "ls-files", "-z")
    return sorted(p for p in out.split("\0")
                  if p.endswith(".md") and (mit_archiv or AUSSCHLUSS_SEGMENT not in p.split("/")))


def gebundene_testdateien(root):
    """Repo-relative, existierende Testdateien aller verfolgten BAUPLAN-Papiere.

    Auch Archiv-Plaene binden. Projekt-Form und repo-fremde absolute Pfade
    schuetzen hier nichts; es wird kein fremdes Projekt aufgeloest oder gelesen.
    Code-Zaun/HTML und Test-Zeilen-Syntax stammen aus dem Beispiel-Pruefer.
    Ohne verfolgte BAUPLAN-Papiere gibt es keine Bindungen und keinen Parser-Bedarf
    (auch eigenstaendige Kopien der Umzugs-Skripte bleiben so nutzbar).
    """
    root = Path(root).resolve()
    root_norm = os.path.normcase(str(root))
    verfolgt = _tracked(root)
    plaene = sorted(rel for rel in verfolgt
                    if posixpath.basename(rel).startswith("BAUPLAN_") and rel.endswith(".md"))
    if not plaene:
        return set()
    # Der Nachbar-Suchpfad ist oben auf __file__ verankert. Den Parser erst bei
    # Bedarf laden, auch ausserhalb von regeln_index ohne pyc-Schreibwirkung.
    # Ein fehlender Parser bei vorhandenen Plaenen bleibt ein lauter ImportError.
    alt = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        import gate_vorflug
    finally:
        sys.dont_write_bytecode = alt
    orte = {os.path.normcase(str(root / rel)): rel for rel in verfolgt}
    siegel = set()
    for rel in plaene:
        papier = root / rel
        if not papier.is_file():
            continue  # verfolgter, im Arbeitsstand bereits entfernter Plan
        try:
            text = papier.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise Abbruch(f"Siegel: Plan {rel} nicht lesbar: {exc}") from exc
        sauber = gate_vorflug._HTML_KOMMENTAR_RE.sub("", gate_vorflug._text_ohne_code_fences(text))
        for zeile in sauber.splitlines():
            treffer = gate_vorflug._BEISPIEL_TEST_ZEILE_RE.match(zeile)
            if treffer is None:
                continue
            pfad = treffer.group("pfad").replace("\\", "/")
            if not os.path.isabs(pfad) and gate_vorflug._BEISPIEL_PROJEKT_FORM_RE.match(pfad):
                continue
            ort = Path(pfad) if os.path.isabs(pfad) else root / pfad
            ort = ort.resolve()
            norm = os.path.normcase(str(ort))
            if (Path(norm).is_relative_to(root_norm)
                    and norm in orte and ort.is_file()):
                siegel.add(orte[norm])
    return siegel


def _siegel_melden(uebersprungen):
    pfade = sorted(set(uebersprungen))
    if pfade:
        print(f"Siegel: {len(pfade)} versiegelte Testdatei(en) unberührt (Prüfziffer-gebunden): "
              + ", ".join(pfade))


def umbiegen_lauf(root, mapping, links, ausser=(), schreiben=True, mit_archiv=False, eigene=False,
                  siegel=None, uebersprungen=None):
    """Biegt in allen lebenden Dateien um. -> {rel: anzahl}.
    Es wird ZUERST alles gelesen und berechnet, erst dann geschrieben. Eine nicht lesbare
    versionierte Datei (OSError) oder eine Nicht-UTF-8-Datei, die den Namen eines umzuziehenden
    Papiers enthaelt, bricht mit Exit 2 ab, bevor irgendetwas geschrieben wird. Echte Binaerdateien
    ohne diese Namen werden uebersprungen (keine Verweise darin). `eigene=True` (E5c/E5d, Modus
    "eigener Umzug") zieht zusaetzlich die EIGENEN relativen Verweise der umgezogenen .md-Dateien
    nach, ohne den Archiv-Bereich anzufassen (mit_archiv=False bleibt).
    `siegel=None` sammelt die Bindungen selbst; eine vorberechnete Menge vermeidet
    Mehrfach-Scans. `uebersprungen` erhaelt nur versiegelte Dateien mit Aenderungsbedarf."""
    root = Path(root)
    if siegel is None:
        siegel = gebundene_testdateien(root)
    marken = {m for q in mapping for m in (q.encode("utf-8"), posixpath.basename(q).encode("utf-8"))}
    geaendert, schreibplan, unlesbar = {}, {}, []
    # WG-2: W-HAERTE-A A2: nur mit Schalter auch Archiv und eigene relative Ziele;
    # alle verfolgten Textdateien bleiben im bisherigen Umbiege-Bereich.
    eigene_nachziehen = mit_archiv or eigene
    rueck = {z: q for q, z in mapping.items()} if eigene_nachziehen else {}
    for rel in lebende_dateien(root, ausser, mit_archiv):
        try:
            roh = (root / rel).read_bytes()
        except OSError as exc:
            unlesbar.append(f"{rel}: nicht lesbar ({exc.__class__.__name__})")
            continue
        try:
            text = roh.decode("utf-8")
        except UnicodeDecodeError:
            if any(m in roh for m in marken):
                unlesbar.append(f"{rel}: kein UTF-8-Text, enthaelt aber den Namen eines umzuziehenden Papiers")
            continue
        alt_rel = rueck.get(rel, rel)
        neuer_rel = mapping.get(alt_rel) if eigene_nachziehen else None
        neu, n = text_umbiegen(text, alt_rel, mapping, links, neuer_rel)
        if n and neu != text:
            if rel in siegel:
                if uebersprungen is not None:
                    uebersprungen.append(rel)
                continue
            geaendert[rel] = n
            schreibplan[rel] = neu
    if unlesbar:
        raise Abbruch("Nicht pruefbare Dateien, es wurde nichts geaendert:\n  - " + "\n  - ".join(unlesbar))
    if schreiben:
        for rel, neu in schreibplan.items():
            (root / rel).write_bytes(neu.encode("utf-8"))
    return geaendert


# ---------------------------------------------------------------------------
# A5: tote Links zaehlen
# ---------------------------------------------------------------------------
# Wert/Quelle/Konsequenz: Vor und nach jedem Zug werden die toten Links aller von git verfolgten
# Markdown-Dateien ausser dem Archiv (`_archive`) gezaehlt (Bereich `zaehl_dateien`, bewusst weiter als der
# Umbieger-Bereich `lebende_dateien`: auch `_runtime/`; Audit L12, ein Link dort
# kann durch Archivieren seines Ziels tot werden, ohne dass der Umbieger ihn anfasst). Quelle: Plan-Abnahme A5
# (Hans-Entscheid 2026-11-08, Option 1; ersetzt die zeichengenaue A6b-Pruefung). Als tot zaehlt ein
# relatives Link-Ziel (Inline, Bild, Referenz-Definition), das nach `unquote` und Aufloesung relativ
# zur Datei auf keinen existierenden Pfad zeigt; Web-Links (`schema:`), reine Anker und absolute
# Pfade zaehlen nicht, Anker/Query hinter dem Pfad werden abgeschnitten. Folge: steigt die Menge,
# endet der Befehl mit Exit 2 und nennt jede neu tote Stelle (`datei:zeile -> ziel`); der Zug selbst
# ist dann schon geschehen (Rueckweg: Revert), das Werkzeug macht nichts still rueckgaengig.

def _ziel_pfad(roh):
    """Roh-Linkziel -> Pfad ohne Anker/Query, oder None (Web, Anker, absolut, leer)."""
    inner = roh.strip()
    if inner.startswith("<") and inner.endswith(">"):
        inner = inner[1:-1]
    pfad = re.match(r"^([^#?]*)", inner).group(1)
    if not pfad or _SCHEMA.match(pfad) or pfad.startswith("/") or re.match(r"^[A-Za-z]:", pfad):
        return None
    return unquote(pfad)


def _link_ziele(rel, text):
    """-> [(zeile_1basiert, roh_ziel)] aller Link-, Bild- und Referenz-Definitions-Ziele (markdown-it)."""
    zeilen = text.split("\n")
    env = {}
    tokens = _markdown().parse(text, env)
    erg = []
    for t in tokens:
        if t.type != "inline" or not t.map:
            continue
        for c in t.children or []:
            if c.type == "link_open":
                roh = (c.attrs or {}).get("href")
            elif c.type == "image":
                roh = (c.attrs or {}).get("src")
            else:
                continue
            if not roh:
                continue
            z = next((i for i in range(t.map[0], min(t.map[1], len(zeilen)))
                      if roh in zeilen[i] or unquote(roh) in zeilen[i]), t.map[0])
            erg.append((z + 1, roh))
    for r in env.get("references", {}).values():
        if r.get("href") and r.get("map"):
            erg.append((r["map"][0] + 1, r["href"]))
    return erg


def tote_links(root, mit_archiv=False):
    """Zaehlt tote Links (A5) in allen verfolgten .md-Dateien ausser `_archive` (`zaehl_dateien`). -> sortierte Liste
    (datei, zeile, ziel, aufgeloest); `ziel` = Roh-Ziel, `aufgeloest` = repo-relativer Pfad.
    Eine nicht lesbare oder nicht UTF-8-lesbare .md-Datei bricht laut ab (Exit 2)."""
    root = Path(root)
    tot, unlesbar = [], []
    for rel in zaehl_dateien(root, mit_archiv):
        try:
            text = (root / rel).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            unlesbar.append(f"{rel}: nicht lesbar ({exc.__class__.__name__})")
            continue
        for zeile, roh in _link_ziele(rel, text):
            pfad = _ziel_pfad(roh)
            if pfad is None:
                continue
            aufgeloest = posixpath.normpath(posixpath.join(posixpath.dirname(rel), pfad))
            if not (root / aufgeloest).exists():
                tot.append((rel, zeile, unquote(roh), aufgeloest))
    if unlesbar:
        raise Abbruch("Tote Links nicht zaehlbar (Datei nicht lesbar):\n  - " + "\n  - ".join(unlesbar))
    return sorted(tot)


def neu_tote_links(vorher, nachher, mapping=None):
    """Ueberzaehlige Stellen aus `nachher` gegenueber `vorher`, nach Vorkommen gezaehlt (nie als Menge).
    Datei je Stelle nach `mapping` (quelle -> ziel) auf den neuen Pfad abgebildet. Zwei Durchgaenge:
    (1) gleiche Datei + gleiches Roh-Ziel, (2) fuer die Reste gleiche Datei + gleiches aufgeloestes
    Ziel (Audit L13: docmv biegt auch ein schon totes Ziel um, `../weg.md` -> `../../weg.md`; das
    aufgeloeste Ziel bleibt gleich, die Stelle gilt als wiedererkannt). Je Durchgang verbraucht eine
    Vorher-Stelle genau eine Nachher-Stelle; was uebrig bleibt, ist neu."""
    mapping = mapping or {}
    rest_vorher = [(mapping.get(d, d), ziel, auf) for d, _, ziel, auf in vorher]
    uebrig = list(nachher)
    for idx in (1, 2):                       # 1 = Roh-Ziel, 2 = aufgeloestes Ziel
        frei = Counter((v[0], v[idx]) for v in rest_vorher)
        weiter, verbraucht = [], Counter()
        for e in uebrig:
            schluessel = (e[0], e[2] if idx == 1 else e[3])
            if frei[schluessel] > 0:
                frei[schluessel] -= 1
                verbraucht[schluessel] += 1
            else:
                weiter.append(e)
        # Verbrauchte Vorher-Stellen aus dem Rest nehmen
        neu_rest = []
        for v in rest_vorher:
            schluessel = (v[0], v[idx])
            if verbraucht[schluessel] > 0:
                verbraucht[schluessel] -= 1
            else:
                neu_rest.append(v)
        rest_vorher, uebrig = neu_rest, weiter
    return uebrig


def _a5_text(vorher, nachher):
    """Meldetext A5 rot: bei gleicher oder kleinerer Zahl nicht 'nehmen zu' (Audit L13)."""
    if nachher > vorher:
        return f"tote Links nehmen zu ({vorher} -> {nachher})"
    return f"neue tote Stelle bei gleicher Zahl ({vorher} -> {nachher})"


def _tote_pruefen(root, vorher, mapping, mit_archiv=False):
    """-> (befunde, nachher). Gleiche Basis: `vorher` zaehlt nur Stellen in Dateien, die nach dem Zug
    noch im Zaehlbereich liegen (Dateien, die ins Archiv wandern, fallen heraus; umgezogene Dateien
    werden nach `mapping` abgebildet). Rot, sobald die Vorkommens-Zaehlung irgendeine neu tote Stelle
    findet, unabhaengig von der Summe; zusaetzlich rot, wenn die Gesamtzahl steigt, ohne dass eine
    Stelle zuordenbar ist."""
    nachher = tote_links(root, mit_archiv)
    basis = [e for e in vorher
             if mit_archiv or AUSSCHLUSS_SEGMENT not in mapping.get(e[0], e[0]).split("/")]
    neu = neu_tote_links(basis, nachher, mapping)
    befunde = [f"neu toter Link: {d}:{z} -> {ziel}" for d, z, ziel, _ in neu]
    if not befunde and len(nachher) > len(basis):
        befunde = [f"tote Links nehmen um {len(nachher) - len(basis)} zu "
                   f"({len(basis)} -> {len(nachher)}), Stelle nicht zuordenbar"]
    return befunde, nachher


# ---------------------------------------------------------------------------
# Unterbefehle
# ---------------------------------------------------------------------------

def _sha(pfad):
    return hashlib.sha256(Path(pfad).read_bytes()).hexdigest()


def _liste_laden(root, liste, modus):
    zeilen, befunde = liste_lesen(liste)
    befunde += liste_pruefen(root, zeilen, modus)
    return zeilen, befunde


def _befunde_ausgeben(befunde):
    print(f"papier_umzug: {len(befunde)} Befund(e):")
    for b in befunde:
        print(f"  - {b}")


def cmd_liste_pruefen(args):
    root = Path(args.root)
    zeilen, befunde = _liste_laden(root, args.liste, None)
    if befunde:
        _befunde_ausgeben(befunde)
        return EX_BEFUND
    print(f"papier_umzug liste-pruefen: {len(zeilen)} Zeile(n) sauber (Quelle da, Ziel frei, Tiefe/Archiv ok, keine Doppel).")
    return EX_OK


_DOCMV_PRUEFSKRIPT = """
import base64, hashlib, json
import importlib.metadata as m
d = m.distribution('docmv')
abweichung, eintraege = [], []
for f in d.files or []:
    p = str(f).replace(chr(92), '/')
    if f.hash is None or p.startswith('..') or p.rsplit('/', 1)[-1] in ('INSTALLER', 'REQUESTED', 'direct_url.json'):
        continue
    h = base64.urlsafe_b64encode(hashlib.sha256(f.locate().read_bytes()).digest()).rstrip(b'=').decode()
    if f.hash.mode != 'sha256' or f.hash.value != h:
        abweichung.append(p)
    eintraege.append(p + ',' + f.hash.mode + '=' + f.hash.value)
digest = hashlib.sha256(chr(10).join(sorted(eintraege)).encode()).hexdigest()
print(json.dumps({'version': d.version, 'digest': digest, 'abweichung': abweichung}))
"""


def _docmv_pruefen(exe):
    """Prueft die installierte docmv-Verteilung: (1) Version == Pin, (2) jede installierte Datei
    hat den sha256 ihres RECORD-Eintrags (nichts nachtraeglich veraendert), (3) die RECORD-
    Eintraege (ohne pip-eigene INSTALLER/REQUESTED/direct_url.json) sind die der geprueften Wheel
    (DOCMV_RECORD_DIGEST). Nicht geprueft: Ueberzaehlige Dateien neben docmv, Python-Umgebung."""
    if not exe:
        raise Abbruch(f"docmv fehlt: weder --docmv noch ${DOCMV_ENV} gesetzt. docmv ist nicht installiert und wird "
                      f"von diesem Skript nicht installiert; Pin: {DOCMV_PIN_ZEILE} (Wegwerf-venv, "
                      f"`--docmv <python-exe der venv>`).")
    if not Path(exe).exists():
        raise Abbruch(f"docmv-Python existiert nicht: {exe}")
    proc = subprocess.run([exe, "-I", "-c", _DOCMV_PRUEFSKRIPT], capture_output=True)
    if proc.returncode != 0:
        raise Abbruch(f"docmv nicht pruefbar mit {exe} (nicht installiert?). Pin: {DOCMV_PIN_ZEILE}")
    try:
        ist = json.loads(proc.stdout.decode("utf-8", errors="replace"))
    except ValueError:
        raise Abbruch(f"docmv-Pruefung lieferte keine lesbare Antwort mit {exe}")
    if ist["version"] != DOCMV_VERSION:
        raise Abbruch(f"docmv {ist['version']} gefunden, gepinnt ist {DOCMV_VERSION} ({DOCMV_PIN_ZEILE}).")
    if ist["abweichung"]:
        raise Abbruch("docmv-Installation weicht von ihrem RECORD ab (veraenderte Datei): "
                      + ", ".join(ist["abweichung"]))
    if ist["digest"] != DOCMV_RECORD_DIGEST:
        raise Abbruch(f"docmv-RECORD-Eintraege stimmen nicht mit der geprueften Wheel ueberein "
                      f"(ist {ist['digest']}, soll {DOCMV_RECORD_DIGEST}). Pin: {DOCMV_PIN_ZEILE}")


def _status_pfade(root, untracked_vorher=frozenset()):
    _, out, _ = _git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
    pfade = []
    for eintrag in out.split("\0"):
        if len(eintrag) > 3:
            p = eintrag[3:]
            if eintrag[:2] == "??" and p in untracked_vorher:
                continue
            pfade.append(p)
    return pfade


def cmd_umziehen(args):
    root = Path(args.root)
    zeilen, befunde = _liste_laden(root, args.liste, "umziehen")
    if befunde:
        _befunde_ausgeben(befunde)
        return EX_BEFUND
    if len(zeilen) > 1 and not args.commit_je_schritt:
        raise Abbruch(
            f"{len(zeilen)} Zeilen, aber ohne --commit-je-schritt: docmv verlangt vor jedem Aufruf einen sauberen "
            f"Git-Stand (Blocker dirty_tree), also muss jeder Schritt committet werden. Abbruch vor dem ersten "
            f"Schritt, es wurde nichts geaendert. Mit --commit-je-schritt erneut aufrufen (oder die Liste auf "
            f"eine Zeile kuerzen).")
    exe = args.docmv or os.environ.get(DOCMV_ENV)
    _docmv_pruefen(exe)
    _, dirty, _ = _git(root, "status", "--porcelain", "--untracked-files=no")
    if dirty.strip():
        raise Abbruch("Git-Stand nicht sauber (docmv verlangt das); erst committen:\n" + dirty.rstrip())
    siegel = gebundene_testdateien(root)
    uebersprungen = []
    umbiegen_lauf(root, {q: z for _, q, z in zeilen}, links=True, schreiben=False,
                  siegel=siegel, uebersprungen=uebersprungen)  # vorab lesen, Exit 2
    _siegel_melden(uebersprungen)
    tot_vorher = tote_links(root)
    lo, hi = DOCMV_LAUFZEIT_RICHTWERT_S
    if args.trocken:
        print(f"papier_umzug umziehen --trocken: {len(zeilen)} Schritt(e), docmv {DOCMV_VERSION} ok, Stand sauber.")
        for nr, q, z in zeilen:
            n = sum(umbiegen_lauf(root, {q: z}, links=False, ausser=(q,), schreiben=False,
                                  siegel=siegel).values())
            print(f"  Zeile {nr}: docmv apply {q} {z}  (+ {n} Pfad-Nennung(en) umbiegen; je Schritt ca. {lo}-{hi} s)")
        return EX_OK
    untracked_vorher = frozenset(
        p for p in _git(root, "ls-files", "-z", "--others", "--exclude-standard")[1].split("\0") if p)
    fertig = []  # (quelle, ziel, commit) der schon abgeschlossenen Schritte
    try:
        return _umziehen_schritte(root, zeilen, exe, args, tot_vorher, untracked_vorher, fertig, siegel)
    except Abbruch as exc:
        if fertig:
            liste = "\n".join(f"  - {q} -> {z}" + (f" (Commit {c})" if c else " (nicht committet)")
                              for q, z, c in fertig)
            raise Abbruch(f"{exc}\nBEREITS AUSGEFUEHRT vor dem Abbruch ({len(fertig)} von {len(zeilen)} Schritten):"
                          f"\n{liste}\nRueckweg: diese Commits per Revert zuruecknehmen, oder die Liste ohne diese "
                          f"Zeilen erneut aufrufen.", exc.code)
        raise


def _siegel_index(root, pfade):
    """Blob-IDs der Siegel-Dateien; Arbeitsbaum-Zeilenenden sind kein Index-Massstab."""
    if not pfade:
        return {}
    _, eintraege, _ = _git(root, "ls-files", "-s", "-z", "--", *sorted(pfade))
    blobs = {}
    for eintrag in eintraege.split("\0"):
        if not eintrag:
            continue
        kopf, rel = eintrag.split("\t", 1)
        _, blob, stufe = kopf.split()
        if stufe != "0":
            raise Abbruch(f"Siegel: {rel} hat unaufgeloeste Index-Konflikte", EX_FEHLER)
        blobs[rel] = blob
    return blobs


def _umziehen_schritte(root, zeilen, exe, args, tot_vorher, untracked_vorher, fertig, siegel):
    lo, hi = DOCMV_LAUFZEIT_RICHTWERT_S
    for schritt, (nr, q, z) in enumerate(zeilen, 1):
        print(f"[{schritt}/{len(zeilen)}] docmv apply {q} -> {z}  (ca. {lo}-{hi} s)", flush=True)
        (root / z).parent.mkdir(parents=True, exist_ok=True)
        cmd = [exe, "-m", "docmv", "apply", "--root", str(root), "--stage"]
        if args.low_confidence_ok:
            cmd.append("--allow-low-confidence")
        cmd += [q, z]
        index_vorher = _siegel_index(root, siegel)
        sicherung = {rel: ((root / rel).read_bytes(), index_vorher[rel]) for rel in sorted(siegel)}
        try:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True,
                                  env={**os.environ, **_GIT_LONGPATHS_ENV}, **verborgen_kwargs())
        finally:
            # Auch ein fehlgeschlagener Fremdaufruf darf kein Siegel brechen.
            # Auch bei einem gescheiterten Aufruf dem tatsaechlich ausgefuehrten Umzug folgen.
            if q in siegel and not (root / q).exists() and (root / z).is_file():
                siegel.remove(q)
                siegel.add(z)
                sicherung[z] = sicherung.pop(q)
            index_nachher = _siegel_index(root, siegel)
            for rel, (roh, blob_vorher) in sicherung.items():
                datei = root / rel
                index_gleich = index_nachher.get(rel) == blob_vorher
                datei_gleich = datei.exists() and datei.read_bytes() == roh
                if not datei_gleich or not index_gleich:
                    datei.parent.mkdir(parents=True, exist_ok=True)
                    datei.write_bytes(roh)
                    _git(root, "add", "--", rel)
                    print(f"Siegel: {rel} von docmv verändert, zurückgesetzt")
        out = (proc.stdout + proc.stderr).decode("utf-8", errors="replace")
        if proc.returncode == 2:
            raise Abbruch(
                f"docmv meldet unsichere Verweise (Low-Confidence, Exit 2) bei Zeile {nr} ({q}). Dieser Schritt hat nichts "
                f"geaendert; Review-Zeilen von docmv:\n{out.rstrip()}\nPruefen und nur bewusst mit --low-confidence-ok "
                f"wiederholen (das aendert auch Link-Text).")
        if proc.returncode != 0:
            raise Abbruch(f"docmv scheiterte bei Zeile {nr} ({q}), Exit {proc.returncode}. Stand pruefen "
                          f"(git status):\n{out.rstrip()}", EX_FEHLER)
        n = sum(umbiegen_lauf(root, {q: z}, links=False, siegel=siegel).values())
        betroffen = _status_pfade(root, untracked_vorher)
        im_index = _tracked(root)
        # Schon gestagete Loeschung (docmv --stage = git mv): Pfad weder auf Platte noch im Index.
        zu_stagen = [b for b in betroffen if (root / b).exists() or b in im_index]
        if zu_stagen:
            _git(root, "add", "-A", "--", *zu_stagen)
        print(f"        docmv ok, {n} Pfad-Nennung(en) umgebogen, {len(betroffen)} Datei(en) betroffen.")
        commit_id = None
        if args.commit_je_schritt:
            _git(root, "commit", "-q", "-m", f"Papier-Umzug: {q} -> {z}")
            commit_id = _git(root, "rev-parse", "--short", "HEAD")[1].strip()
            print(f"        committet ({commit_id}).")
        fertig.append((q, z, commit_id))
    rot, tot_nachher = _tote_pruefen(root, tot_vorher, {q: z for _, q, z in zeilen})
    if rot:
        _befunde_ausgeben(rot)
        print(f"papier_umzug: Umzug ist durch, aber {_a5_text(len(tot_vorher), len(tot_nachher))} "
              f"(A5 rot; siehe oben). Rueckweg: Revert des Zug-PR.")
        return EX_BEFUND
    print(f"papier_umzug umziehen: {len(zeilen)} Papier(e) umgezogen, tote Links {len(tot_vorher)} -> "
          f"{len(tot_nachher)} (A5 gruen). Rueckweg: Revert des Zug-PR.")
    return EX_OK


def cmd_archivieren(args):
    root = Path(args.root)
    zeilen, befunde = _liste_laden(root, args.liste, "archivieren")
    if befunde:
        _befunde_ausgeben(befunde)
        return EX_BEFUND
    mit_archiv = args.mit_archiv_verweisen
    return _archiv_zug(root, zeilen, trocken=args.trocken, mit_archiv=mit_archiv,
                       befehl="archivieren")


def cmd_archiv_umzug(args):
    """E5b: Dateien aus dem zweiten Archiv (unter <pp.VORHABEN_ROOT>) ins eine Vorhaben-Archiv.

    Wie `archivieren`, mit zwei Unterschieden (Quelle: Plan §E5b):
    (1) die Queue MUSS im Archiv liegen, das Ziel MUSS unter ARCHIV_UMZUG_ZIEL liegen;
    (2) die verschobenen Dateien bleiben bytegleich — der Umbieger fasst nur lebende Dateien an
        (`lebende_dateien` schliesst jedes `_archive`-Segment aus), eigene relative Verweise der
        Archiv-Papiere werden NICHT nachgezogen (das Archiv wird nicht repariert)."""
    root = Path(args.root)
    zeilen, befunde = _liste_laden(root, args.liste, "archiv-umzug")
    if befunde:
        _befunde_ausgeben(befunde)
        return EX_BEFUND
    return _archiv_zug(root, zeilen, trocken=args.trocken, mit_archiv=False,
                       befehl="archiv-umzug", ausser=tuple(args.ausser or ()))


def _archiv_zug(root, zeilen, *, trocken, mit_archiv, befehl, ausser=(), eigene=False):
    """Gemeinsamer Zug von `archivieren`, `archiv-umzug` und `eigener-umzug`: git mv je Zeile
    (Pruefsumme), Verweise aus lebenden Dateien umbiegen, A5 vor/nach. Es wird nichts geloescht.

    `ausser` = Dateien, deren Text NICHT umgebogen wird (bewusst, nie still): Pruefziffer-Traeger
    (eine Pfad-Aenderung macht ihren Beispiel-Vergleich rot), Plaene, die einen vorbestehenden
    DOCWACHT-Form-Halt tragen, und eingefrorene Datensaetze (Fixtures). Die neu toten Verweise
    darin meldet die A5-Pruefung am Ende namentlich.
    `eigene=True` (Modus "eigener Umzug", E5c/E5d): eigene relative Verweise der umgezogenen
    .md-Dateien werden nachgezogen (ohne docmv); ohne `mit_archiv` bleibt das Archiv unangetastet
    und bytegleich, A5 laeuft ohne Archiv."""
    root = Path(root)
    mapping = {q: z for _, q, z in zeilen}
    siegel = gebundene_testdateien(root)
    uebersprungen = []
    if mit_archiv or eigene:
        ausser = tuple(ausser)
    else:
        # Bytegleich (E5c): die verschobenen Dateien werden nirgends im Text gebogen -
        # vor dem Zug an der Quelle, nach dem Zug am Ziel ausgeschlossen (Eigene-Modus
        # laesst sie im Scope, damit `rueck` ihre eigenen Verweise nachziehen kann).
        ausser = tuple(mapping) + tuple(mapping.values()) + tuple(ausser)
    if trocken:
        print(f"papier_umzug {befehl} --trocken: {len(zeilen)} Datei(en) per git mv:")
        for _, q, z in zeilen:
            print(f"  {q} -> {z}")
        geaendert = umbiegen_lauf(root, mapping, links=True, ausser=ausser, schreiben=False,
                                 mit_archiv=mit_archiv, eigene=eigene,
                                 siegel=siegel, uebersprungen=uebersprungen)
        _siegel_melden(uebersprungen)
        print(f"  eingehende Verweise: {sum(geaendert.values())} in {len(geaendert)} Datei(en):")
        for rel, n in sorted(geaendert.items()):
            print(f"    {rel}: {n}")
        return EX_OK
    _, dirty, _ = _git(root, "status", "--porcelain", "--untracked-files=no")
    if dirty.strip():
        raise Abbruch("Git-Stand nicht sauber; erst committen (sonst gerieten fremde Aenderungen "
                      "in dieselben Dateien in den Index):\n" + dirty.rstrip())
    umbiegen_lauf(root, mapping, links=True, ausser=ausser, schreiben=False,
                  mit_archiv=mit_archiv, eigene=eigene, siegel=siegel,
                  uebersprungen=uebersprungen)  # vorab lesen, Exit 2
    tot_vorher = tote_links(root, mit_archiv)
    summen = {q: _sha(root / q) for q in mapping}
    for _, q, z in zeilen:
        (root / z).parent.mkdir(parents=True, exist_ok=True)
        _git(root, "mv", q, z)
        if _sha(root / z) != summen[q]:
            raise Abbruch(f"Pruefsumme nach git mv verschieden: {q} -> {z}", EX_FEHLER)
    # Das Siegel folgt mitgezogenen Dateien, bevor der Umbieger am neuen Ort liest.
    siegel.update(mapping[q] for q in siegel.copy() if q in mapping)
    # WG-6: docmv-Pin unveraendert; archivieren benutzt nur git mv und den Eigenbestand.
    geaendert = umbiegen_lauf(root, mapping, links=True, ausser=ausser, mit_archiv=mit_archiv,
                              eigene=eigene, siegel=siegel, uebersprungen=uebersprungen)
    _siegel_melden(uebersprungen)
    if geaendert:
        _git(root, "add", "-A", "--", *sorted(geaendert))
    rot, tot_nachher = _tote_pruefen(root, tot_vorher, mapping, mit_archiv)
    art = "verschoben (sha256 vor Umbiegen geprueft; eigene relative Verweise angepasst)" if (
        mit_archiv or eigene) else "bytegleich verschoben (sha256 geprueft)"
    print(f"papier_umzug {befehl}: {len(zeilen)} Datei(en) {art}, "
          f"{sum(geaendert.values())} Verweis(e) in {len(geaendert)} Datei(en) umgebogen. Nichts committet. "
          f"Tote Links {len(tot_vorher)} -> {len(tot_nachher)}. Rueckweg: Revert des Zug-PR.")
    if rot:
        _befunde_ausgeben(rot)
        print(f"papier_umzug: {_a5_text(len(tot_vorher), len(tot_nachher))} (A5 rot; siehe oben).")
        return EX_BEFUND
    return EX_OK


def cmd_eigener_umzug(args):
    """E5c/E5d: eigener Umzug ohne docmv (Nicht-Markdown, tiefe Ziele, docmv-Absturz-Faelle).

    Wie `archivieren`: `git mv` je Zeile mit sha256-Pruefung, Verweise aus lebenden Dateien
    umbiegen, A5 vor/nach (Quelle: Plan §E5c, "es braucht den Modus 'eigener Umzug'";
    docmv-Absturz `docmv/commands.py:158`, einzige Version 0.1.0, kein Upstream-Fix).
    Vorgabe: die verschobenen Dateien bleiben bytegleich (E5c-Zug), ihre eigenen relativen
    Verweise werden NICHT nachgezogen. Mit --eigene-verweise (E5d-L, Papiere) werden die
    eigenen relativen Verweise der umgezogenen .md nachgezogen (Aufloesung am alten Ort,
    Ausdruck vom neuen Ort). Die Quelle liegt ueberall ausserhalb des Archivs; das Ziel muss
    an einem Ziel-Ort des Plans liegen (`ziel_ort_ok`, Belege-Ordner in beliebiger Tiefe
    unter `<messreihe>/`). Mit --mit-archiv-verweisen (E5d-L) werden zusaetzlich
    Archiv-Verweise umgebogen und A5 mit Archiv geprueft."""
    root = Path(args.root)
    zeilen, befunde = _liste_laden(root, args.liste, "eigener")
    if befunde:
        _befunde_ausgeben(befunde)
        return EX_BEFUND
    return _archiv_zug(root, zeilen, trocken=args.trocken, mit_archiv=args.mit_archiv_verweisen,
                       eigene=args.eigene_verweise, befehl="eigener-umzug",
                       ausser=tuple(args.ausser or ()))


def cmd_tote_links(args):
    tot = tote_links(Path(args.root), args.mit_archiv)
    bereich = "einschliesslich Archiv" if args.mit_archiv else f"ausserhalb von `{AUSSCHLUSS_SEGMENT}/`"
    print(f"papier_umzug tote-links: {len(tot)} tote(r) Link(s) {bereich}.")
    for d, z, ziel, _ in tot:
        print(f"  {d}:{z} -> {ziel}")
    return EX_OK


def _parser():
    p = argparse.ArgumentParser(description="Papier-Umzug-Baustein (SYS-SCHLANK-01 E3b).")
    sub = p.add_subparsers(dest="cmd", required=True)
    root_default = str(Path(__file__).resolve().parents[1])

    def gemeinsam(sp, liste=True):
        sp.add_argument("--root", default=root_default, help="Repo-Wurzel (Vorgabe: dieses Repo)")
        if liste:
            sp.add_argument("--liste", required=True, help="Zuordnungs-Liste (quelle<TAB>ziel), - fuer stdin")

    sp = sub.add_parser("liste-pruefen", help="Liste gegen Bestand pruefen")
    gemeinsam(sp)
    sp.set_defaults(fn=cmd_liste_pruefen)

    sp = sub.add_parser("umziehen", help="Papiere per docmv umziehen (Datei fuer Datei)")
    gemeinsam(sp)
    sp.add_argument("--docmv", help=f"Python der docmv-Wegwerf-venv (Vorgabe: ${DOCMV_ENV})")
    sp.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts aendern")
    sp.add_argument("--commit-je-schritt", action="store_true",
                    help="nach jedem Papier committen (Pflicht ab zwei Zeilen: docmv braucht sauberen Stand)")
    sp.add_argument("--low-confidence-ok", action="store_true",
                    help="docmv --allow-low-confidence (aendert auch Link-Text; nur bewusst)")
    sp.set_defaults(fn=cmd_umziehen)

    sp = sub.add_parser("archivieren", help="Papiere per git mv archivieren, Verweise umbiegen")
    gemeinsam(sp)
    sp.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts aendern")
    sp.add_argument("--mit-archiv-verweisen", action="store_true",
                    help="auch Archiv-Verweise und eigene relative Verweise umbiegen, mit Archiv pruefen")
    sp.set_defaults(fn=cmd_archivieren)

    sp = sub.add_parser("archiv-umzug",
                        help="E5b: Dateien aus einem Archiv ins eine Archiv ziehen (bytegleich)")
    gemeinsam(sp)
    sp.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts aendern")
    sp.add_argument("--ausser", action="append", default=[],
                    help="Datei, deren Text NICHT umgebogen wird (Pruefziffer-Traeger, "
                         "Form-Halt-Plaene); mehrfach angebbar")
    sp.set_defaults(fn=cmd_archiv_umzug)

    sp = sub.add_parser("eigener-umzug",
                        help="E5c/E5d: eigener Umzug ohne docmv (Nicht-Markdown, tiefe Ziele)")
    gemeinsam(sp)
    sp.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts aendern")
    sp.add_argument("--ausser", action="append", default=[],
                    help="Datei, deren Text NICHT umgebogen wird (Pruefziffer-Traeger, "
                         "Form-Halt-Plaene, eingefrorene Fixtures); mehrfach angebbar")
    sp.add_argument("--mit-archiv-verweisen", action="store_true",
                    help="auch Archiv-Verweise umbiegen und A5 mit Archiv pruefen (E5d-L)")
    sp.add_argument("--eigene-verweise", action="store_true",
                    help="eigene relative Verweise der umgezogenen .md nachziehen "
                         "(E5d-L; Vorgabe fuer E5c: bytegleich ohne Nachziehen)")
    sp.set_defaults(fn=cmd_eigener_umzug)

    sp = sub.add_parser("tote-links", help="A5: tote Links ausserhalb des Archivs zaehlen und nennen")
    gemeinsam(sp, liste=False)
    sp.add_argument("--mit-archiv", action="store_true", help="auch Links im Archiv zaehlen")
    sp.set_defaults(fn=cmd_tote_links)
    return p


def main(argv=None):
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = _parser().parse_args(argv)
    try:
        return args.fn(args)
    except Abbruch as exc:
        print(f"papier_umzug: ABBRUCH - {exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
