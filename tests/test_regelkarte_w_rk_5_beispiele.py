#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests zu "Regeln umschichten" (Welle W-RK-5, Etappe E1 #1715, Initiative SYS-REGELKARTE-01).

Quelle: Bauplan `<Vorhaben>/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-REGELKARTE-01_W-RK-5.md`, Abschnitte "Etappen" (E1),
"Pruefweg" (Namens-Aufloesung, Ort aus dem Kopf, Verweise mit Pfad, `erzeugen`-Sperre, Alt-Ort-Pruefung,
Link-Nachzug, Ausgehende Links, Test-Faelle fuer ausgehende Links) und "Beispiele zur Abnahme". Die drei
Beispiele sind nicht zu aendern; sie stehen hier woertlich:

1. Gegeben eine Lage ist umgeschichtet, wenn man alle Verweise in der lebenden Zone (Kern, Regeln, Rollen,
   Skripte, Tabellen, Tests; nicht Geschichts-Papiere, Archive und Test-Fixtures) prueft, dann zeigt kein
   Verweis mehr auf den alten Ort und keine Regel ist geloescht (nur verschoben).
2. Gegeben Claude, Codex, OpenCode oder Pi (Pi ueber den Start-Weg der Helfer-Laeufe) startet in diesem Repo,
   wenn eine Aufgabe zur umgeschichteten Lage kommt, dann findet das Werkzeug die Regel ueber Kern-Zeiger und
   Lage-Wegweiser, ohne werkzeug-eigene Kopie.
3. Gegeben eine Regel aus einem Helfer-Brief-Baustein ist in einen Lage-Ordner umgezogen, wenn ein Helfer-Brief
   die passende Datei beruehrt, dann liefert das Brief-Nachschlagen dieselbe Merk-Zeile wie vor dem Umzug, und
   der Tabellen-Eintrag ist unveraendert.

Beispiel 2: Probe RK5-2, manuell, kein pytest (vier Werkzeuge, kein Test dafuer).

Vor dem Bau rot, nach dem Bau gruen. Rot-Grund vor dem Bau: `regeln_index.py` kennt kein Verb `ordnen`, keine
Konstanten `FLACH_ERLAUBT` / `WERKZEUG_PAPIER_ORT_GEPRUEFT`, sucht nur flach in `regeln/` (keine Lage-Ordner),
hat keine `erzeugen`-Sperre; `papier_umzug.text_ausgehend_umbiegen` fehlt; die Pilot-Regel liegt noch flach.
Schon vor dem Bau gruen (halten die Voraussetzung fest): Beispiel 3 am Ist-Bestand (Merk-Zeile und
Tabellen-Eintrag), die Regel-Zahl von Beispiel 1, die Flach-Faelle der `check`-Tests.

Namens-Stellen, die der Bauplan offen laesst, werden ueber die Kommandozeile und die Ausgabe getestet statt
ueber erfundene Funktionsnamen: Wortlaut der Befund-Meldungen (Teilstrings "Heimat", "doppel", "im Ordner",
"flach", "Werkzeug-Papier"), Rueckgabeform von `text_ausgehend_umbiegen` (wie `text_umbiegen`:
(neuer_text, anzahl); ein reiner Text wird ebenfalls angenommen).

Wegwerf-Repos unter tmp_path, das echte Repo bleibt unveraendert. Die Skripte werden in das Wegwerf-Repo kopiert,
weil sie ihre Wurzel an `__file__` verankern.

Lauffaehig via:  python -m pytest tests/test_regelkarte_w_rk_5_beispiele.py -q
"""
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path


_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from scripts import papier_umzug as pu  # noqa: E402
import pytest  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_BELEGE = _ort_wurzeln.REL_BELEGE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt Wegwerf-Git-Repos und die echten Skripte per subprocess (git init/mv, regeln_index.py-CLI); ohne Kindprozess waere ordnen/erzeugen/check nicht am echten Aufrufweg pruefbar",
    zustaendig="SYS-REGELKARTE-01 W-RK-5 (#1344)",
)

SKRIPTE = ("regeln_index.py", "papier_umzug.py", "papier_pfade.py", "wurzeln.py", "code_root.py",
           "start_hilfe.py", "git_lesen.py")  # GL-26: papier_umzug importiert start_hilfe (Fenster-Verbot) und git_lesen (Lese-Umgebung)

PILOT_NAME = "feedback_skill_edit_braucht_explizite_anweisung.md"
PILOT_ALT = "regeln/" + PILOT_NAME
PILOT_NEU = "regeln/bei-skill-edits/" + PILOT_NAME
# Boden (Untergrenze): gemessen 2026-11-11 (`git ls-files regeln | wc -l`, Ticket-Ordner #1715), zuletzt
# nachgezogen mit der Liste unten. Seit #2304 W5 wird er NICHT mehr je neuer Regel nachgezogen: "nichts
# geloescht" prueft `_fehlende_regelnamen` gegen den Abzweig-Bestand (Zuwachs stoert nicht); der Boden faengt
# nur Massenverlust ab. Wird eine Regel bewusst entfernt, kommt ihr Dateiname in `REGELN_BEWUSST_ENTFERNT`
# (senkt die Untergrenze um eins). Historie der Nachzuege:
# Nachgezogen 2026-11-13 (#1095): +2 (neue Regel Uebergabe-Nachricht + ihr Wegweiser).
# Nachgezogen 2026-11-15 (#1978 R1): +29 (neue Regel-Dateien N01-N29 aus docs/rules/; keine geloescht).
# Nachgezogen 2026-11-15 (#1980, R6 Stufe 2): +5 neue Regeln, -1 aufgeloeste Chronik (STRATEGIE_HINWEISE.md).
# Nachgezogen 2026-11-18 (#904): +1 (neue Regel brainstorm_gang_ruhe_ausnahmen; keine geloescht).
# Nachgezogen 2026-11-19 (#2304 W2-E2): -1, weil `regeln/MEMORY.md` kein Regel-Text mehr ist, sondern ein
# nicht eingechecktes Erzeugnis; gezaehlt werden nur noch eingecheckte Regel-Dateien (keine Regel geloescht).
# Nachgezogen 2026-11-19 (#2595 W2): +1 (neue Regel regel_pruef_stufe; keine geloescht).
# Nachgezogen 2026-11-19 (#2620): +1 (neue Regel regel_ideen_tickets_sammelstelle; keine geloescht).
REGELN_DATEIEN_VOR_PILOT = 285
# Dateinamen (ohne Ordner) bewusst entfernter Regeln; heute leer.
REGELN_BEWUSST_ENTFERNT = frozenset()

# Beispiel 3: heutige Merk-Zeile (gemessen 2026-11-11 mit
# `python scripts/brief_preflight.py memory-lookup --touches .claude/skills/ks-brief-build/SKILL.md
#  --regeln-root regeln`), und der Tabellen-Eintrag aus `scripts/regeln_lookup.json` (Situation "Skill anfasst").
TOUCH_SKILL = ".claude/skills/ks-brief-build/SKILL.md"
MERK_ZEILE = ("- feedback_skill_edit_braucht_explizite_anweisung.md — Skill-/Agent-Edit folgt h4: "
              "bei `an` ein ausdrücklicher Hans-Satz, der die Aktion benennt (Menü-Wahl reicht NICHT), "
              "bei `semi`/`aus` entscheidet das Set; nie via Bash "
              "(Out-File/sed/cp) umgehen; es gibt genau EINEN Skill-Ort, keinen Cache-Zwilling")
TABELLEN_EINTRAG = {
    "touch": "Skill anfasst",
    "match": ["skill"],
    "ziele": [PILOT_NAME],
    "bullet": MERK_ZEILE[2:],
}
IMMER = ("feedback_bugfixes_immer_delegieren.md", "feedback_keine_pflaster_niemals_still.md",
         "feedback_fallback_philosophie.md")

KOPF = ('---\nname: {name}\ndescription: Eine Regel.\nmaschinell geprüft: ""\n'
        'lagen: [{lage}]\nbindung: P2\n---\n{rumpf}\n')
KOPF_ART = ('---\nname: {name}\ndescription: Ein Papier.\nmaschinell geprüft: ""\nart: {art}\n---\n{rumpf}\n')


# --------------------------------------------------------------------------- Hilfen

def _git(root, *args):
    return subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True, text=True,
                          encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs()).stdout


def _schreibe(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


def _env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _lauf(root, skript, *args):
    res = subprocess.run([sys.executable, str(Path(root) / "scripts" / skript), *args], cwd=str(root),
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         stdin=subprocess.DEVNULL, env=_env(), timeout=300)
    return res.returncode, res.stdout + res.stderr


def _regel(name, lage, rumpf="Regel."):
    return KOPF.format(name=name, lage=lage, rumpf=rumpf)


def _papier(name, art, rumpf="Papier."):
    return KOPF_ART.format(name=name, art=art, rumpf=rumpf)


def _index(*zeilen):
    return "".join("- [%s](%s) — d\n" % (z.rsplit("/", 1)[-1][:-3], z) for z in zeilen)


def _wegwerf(tmp_path, dateien, mit_tabelle=False):
    """Wegwerf-Git-Repo mit kopierten Skripten und den Dateien {rel: text}; ein Commit."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.org")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "core.autocrlf", "false")
    (root / "scripts").mkdir()
    _schreibe(root, "agents/_overview.md", "Wurzel-Marke (`code_root`).\n")
    for s in SKRIPTE:
        shutil.copy(_REPO / "scripts" / s, root / "scripts" / s)
    shutil.copytree(_REPO / "scripts" / "regeln_quellen", root / "scripts" / "regeln_quellen")
    if mit_tabelle:
        shutil.copy(_REPO / "scripts" / "regeln_lookup.json", root / "scripts" / "regeln_lookup.json")
    for rel, text in dateien.items():
        _schreibe(root, rel, text)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "stand")
    return root


def _abbild(root):
    """{rel: sha256} aller Dateien ausser .git."""
    erg = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            erg[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return erg


def _zaehler_zeile(ausgabe):
    zeilen = [z for z in ausgabe.splitlines() if "im Ordner" in z and "flach" in z and "Werkzeug-Papier" in z]
    assert zeilen, "Ausgabe nennt keine Zaehler-Zeile 'im Ordner · flach · Werkzeug-Papier':\n" + ausgabe
    return zeilen[0]


def _ausgehend(text, alt_rel, neu_rel, mapping):
    ergebnis = pu.text_ausgehend_umbiegen(text, alt_rel, neu_rel, mapping)
    return ergebnis[0] if isinstance(ergebnis, tuple) else ergebnis


# ------------------------------------------------- (a) rekursive Suche, doppelte Namen

def _baum_mit_ordner(**extra):
    d = {
        "regeln/bei-skill-edits/pilot.md": _regel("Pilot", "Bei Skill-Edits"),
        "regeln/flach.md": _regel("Flach", "Andere Lage"),
        "regeln/MEMORY.md": _index("bei-skill-edits/pilot.md", "flach.md"),
    }
    d.update(extra)
    return d


def _flach_erlauben(root):
    """Seit E3 steht FLACH_ERLAUBT auf False. Ein Wegwerf-Baum mit einer flachen Regel ist nur dann
    sauber, wenn das kopierte Skript die Konstante auf True mutiert (echte Mutation, kein Monkeypatch)."""
    skript = root / "scripts" / "regeln_index.py"
    quelle = skript.read_text(encoding="utf-8")
    mutiert, n = re.subn(r"^FLACH_ERLAUBT\s*=\s*False\b", "FLACH_ERLAUBT = True", quelle, flags=re.M)
    assert n == 1, "Konstante FLACH_ERLAUBT = False fehlt als eigene Zeile in scripts/regeln_index.py"
    skript.write_text(mutiert, encoding="utf-8")


def test_suche_findet_regel_im_lage_ordner(tmp_path):
    """E1: `check` findet Regeln auch in Lage-Ordnern; Index mit Pfad-Zeile ist sauber (Exit 0)."""
    root = _wegwerf(tmp_path, _baum_mit_ordner())
    _flach_erlauben(root)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 0, out
    assert "2 Regel-Dateien" in out, "check zaehlt Regeln im Lage-Ordner nicht mit:\n" + out


def test_regel_im_lage_ordner_ohne_indexzeile_wird_gemeldet(tmp_path):
    """E1: eine Regel mit Kopf im Lage-Ordner, die nicht im Verzeichnis steht, ist Befund (Exit 1)."""
    d = _baum_mit_ordner()
    d["regeln/MEMORY.md"] = _index("flach.md")
    root = _wegwerf(tmp_path, d)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 1, out
    assert "pilot.md" in out, out


def test_doppelter_dateiname_ist_befund(tmp_path):
    """E1: derselbe Dateiname in zwei Ordnern -> Befund, Exit 1, nie stilles 'erster gewinnt'."""
    d = {
        "regeln/a-lage/x.md": _regel("X", "A Lage"),
        "regeln/b-lage/x.md": _regel("X", "B Lage"),
        "regeln/MEMORY.md": _index("a-lage/x.md", "b-lage/x.md"),
    }
    root = _wegwerf(tmp_path, d)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 1, out
    assert "doppel" in out.lower() and "x.md" in out, out


# --------------------------------------------------------------- (b) Ort-Pruefung in check

def test_regel_im_falschen_ordner_ist_befund(tmp_path):
    """E1: Regel im Unterordner, dessen Name nicht der Slug der ersten Lage ist -> Befund
    'liegt nicht im Heimat-Ordner' (Datei, soll, ist)."""
    d = {
        "regeln/falsch/pilot.md": _regel("Pilot", "Bei Skill-Edits"),
        "regeln/MEMORY.md": _index("falsch/pilot.md"),
    }
    root = _wegwerf(tmp_path, d)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 1, out
    assert "Heimat" in out and "pilot.md" in out, out
    assert "bei-skill-edits" in out, "Befund nennt den Soll-Ordner nicht:\n" + out


def test_erste_lage_bestimmt_den_ordner(tmp_path):
    """E1: Ordner = Slug der ERSTEN Lage; eine Mehr-Lagen-Regel im Ordner ihrer zweiten Lage ist Befund."""
    text = _regel("Zwei", "Bei Skill-Edits").replace("lagen: [Bei Skill-Edits]",
                                                       "lagen: [Bei Skill-Edits, Andere Lage]")
    d = {"regeln/andere-lage/zwei.md": text, "regeln/MEMORY.md": _index("andere-lage/zwei.md")}
    root = _wegwerf(tmp_path, d)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 1, out
    assert "Heimat" in out, out


def test_flach_erlaubt_und_zaehler_im_ordner_flach_werkzeug_papier(tmp_path):
    """E1 (nach E3): ist FLACH_ERLAUBT wahr, ist eine flache Regel erlaubt; die Ausgabe nennt die drei
    Zaehler 'im Ordner · flach · Werkzeug-Papier' (hier 1 · 1 · 1); Papiere mit `art` sind ausgenommen.
    Seit E3 steht die Konstante auf False; das Erlaubt-Verhalten zeigt die Mutation False -> True des
    kopierten Skripts im Wegwerf-Repo (kein Monkeypatch des Ergebnisses)."""
    d = _baum_mit_ordner()
    d["regeln/vorlage_probe.md"] = _papier("Probe", "vorlage")
    root = _wegwerf(tmp_path, d)
    _flach_erlauben(root)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 0, out
    assert "Heimat" not in out, out
    assert re.findall(r"\d+", _zaehler_zeile(out)) == ["1", "1", "1"], _zaehler_zeile(out)


def test_werkzeug_papier_im_beliebigen_ordner_wird_nicht_auf_den_ort_geprueft(tmp_path):
    """E1: ein Papier mit `art` in einem Ordner, der nicht Art-Wert ist, ist kein Befund,
    solange WERKZEUG_PAPIER_ORT_GEPRUEFT falsch ist; die Zaehler-Zeile steht trotzdem in der Ausgabe."""
    d = _baum_mit_ordner()
    d["regeln/irgendwo/papier.md"] = _papier("Papier", "vorlage")
    root = _wegwerf(tmp_path, d)
    _flach_erlauben(root)
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 0, out
    assert "Heimat" not in out, out
    _zaehler_zeile(out)


def test_schalter_stehen_auf_dem_stand_von_e3():
    """Stand E3: FLACH_ERLAUBT aus, WERKZEUG_PAPIER_ORT_GEPRUEFT noch aus. Dieser Test wird mit E4
    (Werkzeug-Papier-Ort an) bewusst nachgezogen (Bauplan 'Werte und Grenzen')."""
    assert ri.FLACH_ERLAUBT is False
    assert ri.WERKZEUG_PAPIER_ORT_GEPRUEFT is False


def test_flach_ist_befund_wenn_der_schalter_aus_ist(tmp_path):
    """Seit E3 ist FLACH_ERLAUBT aus: jede flache Regel ist ein Befund. Das kopierte Skript im
    Wegwerf-Repo traegt die echte Konstante; es wird nichts mutiert oder gepatcht."""
    root = _wegwerf(tmp_path, _baum_mit_ordner())
    rc, out = _lauf(root, "regeln_index.py", "check")
    assert rc == 1, out
    assert "flach.md" in out, out


# ------------------------------------------------------------------ (c) erzeugen-Sperre

def _erzeugen_args(root, regeln_root):
    return ["erzeugen", "--regeln-root", str(regeln_root),
            "--verzeichnis", str(root / "regeln" / "MEMORY.md"),
            "--tabelle", str(root / "scripts" / "regeln_lookup.json"),
            "--wegweiser-ordner", str(root / "wegweiser"),
            "--uebersicht", str(root / "uebersicht.md")]


def _erzeugen_baum(tmp_path, regeln_dateien):
    d = {"regeln/MEMORY.md": (_REPO / "regeln" / "MEMORY.md").read_text(encoding="utf-8")}
    for p in (_REPO / "regeln" / "_wegweiser").glob("*.md"):
        d["wegweiser/" + p.name] = p.read_text(encoding="utf-8")
    d.update(regeln_dateien)
    return _wegwerf(tmp_path, d, mit_tabelle=True)


def test_erzeugen_bei_null_regeln_bricht_ab_und_schreibt_nichts(tmp_path):
    """E1: `erzeugen` mit 0 gefundenen Regeln (Archiv und Wegweiser zaehlen nicht) -> Fehler,
    Exit nicht 0, alle Dateien zeichengleich."""
    root = _erzeugen_baum(tmp_path, {
        f"leer/{_ARCHIV}/alt.md": _regel("Alt", "Alte Lage"),
        "leer/_wegweiser/w.md": "# w\n",
    })
    vorher = _abbild(root)
    rc, out = _lauf(root, "regeln_index.py", *_erzeugen_args(root, root / "leer"))
    assert rc != 0, "erzeugen mit 0 Regeln darf nicht Exit 0 liefern:\n" + out
    assert _abbild(root) == vorher, "erzeugen hat bei 0 Regeln Dateien veraendert"


def test_erzeugen_schreibt_verzeichnis_und_wegweiser_mit_pfad(tmp_path):
    """E1: Regeln in Lage-Ordnern werden gefunden; Verzeichnis-Zeile und Wegweiser fuehren den Pfad
    `<ordner>/<datei>.md`."""
    root = _erzeugen_baum(tmp_path, {
        "reg/bei-skill-edits/pilot.md": _regel("Pilot", "Bei Skill-Edits"),
    })
    rc, out = _lauf(root, "regeln_index.py", *_erzeugen_args(root, root / "reg"))
    assert rc == 0, out
    verz = (root / "regeln" / "MEMORY.md").read_text(encoding="utf-8")
    assert "bei-skill-edits/pilot.md" in verz, "Verzeichnis-Zeile ohne Pfad"
    wege = list((root / "wegweiser").glob("bei-skill-edits.md"))
    assert wege, "kein Wegweiser fuer die Lage erzeugt: " + out
    assert "bei-skill-edits/pilot.md" in wege[0].read_text(encoding="utf-8"), "Wegweiser-Zeile ohne Pfad"


# ----------------------------------------------------------------------- (d) Verb ordnen

ORDNEN_DATEIEN = {
    "AGENTS.md": "# Kern\nSiehe `regeln/pilot.md` und [Pilot](regeln/pilot.md).\n",
    "regeln/pilot.md": _regel(
        "Pilot", "Bei Skill-Edits",
        "Kern: [Kern, P0](../AGENTS.md); Geschwister [Andere](andere.md); tot [Weg](weg.md).\n"
        "```\n[Zaun](andere.md)\n```"),
    "regeln/andere.md": _regel("Andere", "Andere Lage", "Zurueck: [Pilot](pilot.md#abschnitt), `regeln/pilot.md:3`."),
    "regeln/MEMORY.md": _index("pilot.md", "andere.md"),
    "scripts/regeln_lookup.json": json.dumps({"situationen": [{"touch": "x", "match": ["x"], "ziele": ["pilot.md"],
                                                                "bullet": "pilot.md — b"}]}, indent=2) + "\n",
}


def _ordnen_repo(tmp_path, extra=None):
    d = dict(ORDNEN_DATEIEN)
    d.update(extra or {})
    return _wegwerf(tmp_path, d)


def test_ordnen_vorschau_aendert_nichts(tmp_path):
    """E1: `ordnen --lage <slug>` ohne `--ausfuehren` ist Vorschau: Exit 0, kein Byte geaendert,
    keine Datei bewegt, der Arbeitsbaum bleibt sauber."""
    root = _ordnen_repo(tmp_path)
    vorher = _abbild(root)
    rc, out = _lauf(root, "regeln_index.py", "ordnen", "--lage", "bei-skill-edits")
    assert rc == 0, out
    assert _abbild(root) == vorher
    assert _git(root, "status", "--porcelain").strip() == ""
    assert "pilot.md" in out, "Vorschau nennt die Datei nicht:\n" + out


def test_ordnen_ausfuehren_verschiebt_per_git_mv_und_zieht_verweise_nach(tmp_path):
    """E1: `--ausfuehren` verschiebt nach `regeln/<slug>/`, als Umbenennung in git (git mv),
    biegt eingehende Verweise um (Kern, Regel-Link, Index-Link, Pfad-Nennung), zieht die ausgehenden
    Links der verschobenen Datei nach; reine Namen der Tabelle bleiben zeichengleich; Code-Zaun unberuehrt."""
    root = _ordnen_repo(tmp_path)
    tabelle = (root / "scripts" / "regeln_lookup.json").read_bytes()
    rc, out = _lauf(root, "regeln_index.py", "ordnen", "--lage", "bei-skill-edits", "--ausfuehren")
    assert rc == 0, out
    assert not (root / "regeln" / "pilot.md").exists()
    neu = root / "regeln" / "bei-skill-edits" / "pilot.md"
    assert neu.is_file()
    status = _git(root, "status", "--porcelain")
    assert re.search(r"^R .*pilot\.md -> .*bei-skill-edits/pilot\.md", status, re.M), "kein git mv:\n" + status
    # eingehend
    kern = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert "regeln/bei-skill-edits/pilot.md" in kern and "regeln/pilot.md" not in kern
    andere = (root / "regeln" / "andere.md").read_text(encoding="utf-8")
    assert "](bei-skill-edits/pilot.md#abschnitt)" in andere
    assert "`regeln/bei-skill-edits/pilot.md:3`" in andere
    assert "(bei-skill-edits/pilot.md)" in (root / "regeln" / "MEMORY.md").read_text(encoding="utf-8")
    # ausgehend
    text = neu.read_text(encoding="utf-8")
    assert "[Kern, P0](../../AGENTS.md)" in text
    assert "[Andere](../andere.md)" in text
    assert "[Weg](../weg.md)" in text, "schon toter Link muss dasselbe Ziel behalten"
    assert "```\n[Zaun](andere.md)\n```" in text, "Code-Zaun darf nicht angefasst werden"
    # Tabelle
    assert (root / "scripts" / "regeln_lookup.json").read_bytes() == tabelle


def test_ordnen_ohne_lage_raeumt_alle_regeln_ein_aber_keine_papiere_ohne_schalter(tmp_path):
    """E1: ohne `--lage` alle Regeln; ohne `--werkzeug-papiere` bleibt eine Datei mit `art` unberuehrt,
    mit dem Schalter geht sie in den Ordner ihrer Art."""
    extra = {"regeln/vorlage_probe.md": _papier("Probe", "vorlage"),
             "regeln/MEMORY.md": _index("pilot.md", "andere.md", "vorlage_probe.md")}
    root = _ordnen_repo(tmp_path, extra)
    rc, out = _lauf(root, "regeln_index.py", "ordnen", "--ausfuehren")
    assert rc == 0, out
    assert (root / "regeln" / "bei-skill-edits" / "pilot.md").is_file()
    assert (root / "regeln" / "andere-lage" / "andere.md").is_file()
    assert (root / "regeln" / "vorlage_probe.md").is_file(), "Papier ohne --werkzeug-papiere angefasst"
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "regeln eingeraeumt")
    rc, out = _lauf(root, "regeln_index.py", "ordnen", "--werkzeug-papiere", "--ausfuehren")
    assert rc == 0, out
    assert (root / "regeln" / "vorlage" / "vorlage_probe.md").is_file()


def test_ordnen_bricht_bei_neu_totem_link_ab(tmp_path):
    """E1: bleibt nach dem Umzug ein neu toter Link (hier: ein Link aus einem Geschichts-Papier ausserhalb
    der lebenden Zone, der absichtlich nicht umgebogen wird), endet `ordnen --ausfuehren` mit Exit nicht 0
    und nennt die Stelle. Auslegung des Bauplans 'neu_tote_links ... nicht leer': jede neu tote Stelle,
    deren Ziel die verschobene Datei war."""
    extra = {f"{_REL_VORHABEN}/alt.md": "Siehe [Pilot](../../regeln/pilot.md).\n"}
    root = _ordnen_repo(tmp_path, extra)
    rc, out = _lauf(root, "regeln_index.py", "ordnen", "--lage", "bei-skill-edits", "--ausfuehren")
    assert rc != 0, "neu toter Link blieb ohne Abbruch:\n" + out
    assert "alt.md" in out, out


# --------------------------------------- (e) papier_umzug.text_ausgehend_umbiegen (Test-Faelle)

ALT = "regeln/p.md"
NEU = "regeln/lage/p.md"


def test_ausgehend_aufwaerts_link_eine_ebene_tiefer():
    """`../x.md` aus einem Ordner tiefer: die Datei zieht von docs/rules/ nach docs/rules/sub/."""
    neu = _ausgehend("[x](../x.md)\n", "docs/rules/p.md", "docs/rules/sub/p.md", {"docs/rules/p.md": "docs/rules/sub/p.md"})
    assert neu == "[x](../../x.md)\n"


def test_ausgehend_punkt_slash_und_blosser_name():
    """`./x.md` und `x.md` auf eine nicht verschobene Nachbardatei gehen eine Ebene hoeher."""
    neu = _ausgehend("[a](./z.md) [b](z.md)\n", ALT, NEU, {ALT: NEU})
    assert neu == "[a](../z.md) [b](../z.md)\n"


def test_ausgehend_punkt_slash_bleibt_wenn_beide_gemeinsam_umziehen():
    """`./b.md`, Geschwister zieht in denselben Ordner mit: Ziel bleibt `./b.md`, Bytes unveraendert."""
    text = "[b](./b.md)\n"
    mapping = {"regeln/a.md": "regeln/la/a.md", "regeln/b.md": "regeln/la/b.md"}
    assert _ausgehend(text, "regeln/a.md", "regeln/la/a.md", mapping) == text


def test_ausgehend_geschwister_in_verschiedene_ordner():
    """Beide Dateien werden verschoben (in verschiedene Ordner): Link folgt dem NEUEN Ort des Geschwisters."""
    mapping = {"regeln/a.md": "regeln/la/a.md", "regeln/b.md": "regeln/lb/b.md"}
    assert _ausgehend("[b](b.md)\n", "regeln/a.md", "regeln/la/a.md", mapping) == "[b](../lb/b.md)\n"


def test_ausgehend_geschwister_nur_eine_verschoben():
    """Nur die Datei mit dem Link wird verschoben, das Geschwister bleibt: Link geht eine Ebene hoeher."""
    assert _ausgehend("[b](b.md)\n", "regeln/a.md", "regeln/la/a.md",
                      {"regeln/a.md": "regeln/la/a.md"}) == "[b](../b.md)\n"


def test_ausgehend_anker_prozent_und_spitze_klammern():
    """`#anker`, `%20` und die `<...>`-Form bleiben in ihrer Schreibweise."""
    text = "[a](z.md#abschnitt) [b](mit%20leer.md) [c](<mit leer.md>)\n"
    erwartet = "[a](../z.md#abschnitt) [b](../mit%20leer.md) [c](<../mit leer.md>)\n"
    assert _ausgehend(text, ALT, NEU, {ALT: NEU}) == erwartet


def test_ausgehend_referenz_definition_und_bild():
    """Referenz-Definition und Bild-Link werden nachgezogen."""
    text = "[ref][r] ![bild](bild.png)\n\n[r]: z.md\n"
    erwartet = "[ref][r] ![bild](../bild.png)\n\n[r]: ../z.md\n"
    assert _ausgehend(text, ALT, NEU, {ALT: NEU}) == erwartet


def test_ausgehend_code_zaun_web_link_und_absoluter_pfad_bleiben():
    """Derselbe Text in einem Code-Zaun, Web-Links und absolute Pfade bleiben zeichengleich."""
    text = ("```\n[x](z.md)\n```\n\n[w](https://example.org/a.md) [m](mailto:a@example.org) "
            "[abs](/etc/x.md)\n")
    assert _ausgehend(text, ALT, NEU, {ALT: NEU}) == text


def test_ausgehend_schon_toter_link_behaelt_sein_aufgeloestes_ziel():
    """Ein Link, der schon vor dem Umzug tot war, zeigt danach auf dasselbe (weiter tote) Ziel, damit
    `neu_tote_links` (Durchgang 2, gleiches aufgeloestes Ziel) ihn als bekannt wiedererkennt."""
    neu = _ausgehend("[t](weg.md)\n", ALT, NEU, {ALT: NEU})
    ziel = re.search(r"\]\(([^)]+)\)", neu).group(1)
    assert posixpath.normpath(posixpath.join(posixpath.dirname(NEU), ziel)) == "regeln/weg.md"


def test_ausgehend_auswaerts_link_auf_agents_in_echter_form():
    """Auswaerts-Link auf `../AGENTS.md` in der echten Form aus
    `regeln/feedback_hans_vorlage_einschaetzung_statt_diff_2026-10-08.md:29` (der Pilot hat keinen
    eigenen Link, M11)."""
    name = "feedback_hans_vorlage_einschaetzung_statt_diff_2026-10-08.md"
    # W-RK-5 E2: die Regel liegt im Ordner ihrer Lage; gesucht wird ueber den Namen.
    quelle = next(p for p in sorted((_REPO / "regeln").rglob(name)) if "_archive" not in p.parts)
    # Nach dem Umzug steht die Zeile schon in der Ordner-Form (`../../AGENTS.md`); ihre Form vor dem Umzug
    # (`../AGENTS.md`) ist die Eingabe dieses Beispiels.
    zeile = next(z for z in quelle.read_text(encoding="utf-8").splitlines()
                 if "](../AGENTS.md)" in z or "](../../AGENTS.md)" in z).replace("](../../AGENTS.md)", "](../AGENTS.md)")
    alt, neu_rel = "regeln/" + name, "regeln/vorlage-einschaetzung/" + name
    neu = _ausgehend(zeile + "\n", alt, neu_rel, {alt: neu_rel})
    assert neu == zeile.replace("](../AGENTS.md)", "](../../AGENTS.md)") + "\n"


# ------------------------------------------------------- Beispiel 1: lebende Zone nach dem Umzug

_ZONE_OHNE = (f"{_REL_VORHABEN}/", f"{_REL_BEFUNDE}/", f"{_REL_BELEGE}/1348_zaehlung/", "plan/", "tests/fixtures/",
              "tests/test_regelkarte_w_rk_5_beispiele.py")
_TOMBSTONE = re.compile(r"^- \*\(archiviert")


def _lebende_zone():
    """Versionierte Dateien der lebenden Zone nach Beispiel 1 (Kern, Regeln, Rollen, Skripte, Tabellen,
    Tests; ohne Geschichts-Papiere, Archive, Test-Fixtures). Eine Funktion 'lebende Zone' des Bauplans ist
    noch nicht gebaut; diese Liste ist die Test-Auslegung des Beispiel-Wortlauts."""
    dateien = _git(_REPO, "ls-files", "-z").split("\0")
    return [p for p in dateien
            if p and not p.startswith(_ZONE_OHNE) and f"{_ARCHIV}/" not in p
            and p.endswith((".md", ".py", ".json", ".yaml", ".yml", ".txt", ".toml", ".ini"))]


def _alt_ort_nennungen():
    """Stellen, die den Pilot am alten (flachen) Ort nennen."""
    treffer = []
    for rel in _lebende_zone():
        try:
            text = (_REPO / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if PILOT_NAME not in text:
            continue
        verzeichnis_oder_wegweiser = rel == "regeln/MEMORY.md" or rel.startswith("regeln/_wegweiser/")
        for nr, zeile in enumerate(text.splitlines(), 1):
            if PILOT_NAME not in zeile:
                continue
            if PILOT_ALT in zeile:
                treffer.append("%s:%d volle Pfad-Nennung" % (rel, nr))
                continue
            for ziel in re.findall(r"\]\(\s*<?([^)\s>#]+)", zeile):
                if rel.endswith(".md") and ziel.endswith(PILOT_NAME) and \
                        posixpath.normpath(posixpath.join(posixpath.dirname(rel), ziel)) == PILOT_ALT:
                    treffer.append("%s:%d Markdown-Link %s" % (rel, nr, ziel))
            if verzeichnis_oder_wegweiser and not _TOMBSTONE.match(zeile):
                for m in re.finditer(r"(?<![\w/-])" + re.escape(PILOT_NAME), zeile):
                    treffer.append("%s:%d Verzeichnis-/Wegweiser-Zeile ohne Pfad" % (rel, nr))
    return sorted(set(treffer))


def test_beispiel_1_kein_verweis_mehr_auf_den_alten_ort():
    """Beispiel 1 (Pilot-Lage 'Bei Skill-Edits'): in der lebenden Zone zeigt kein Verweis mehr auf
    `regeln/feedback_skill_edit_braucht_explizite_anweisung.md` (volle Pfad-Nennung, Markdown-Link auf den
    flachen Ort, Verzeichnis-/Wegweiser-Zeile ohne Ordner). Reine Namen in Tabellen, Code und Tests sind
    gewollt unveraendert und zaehlen nicht (Namens-Aufloesung ueber die Ordner)."""
    nennungen = _alt_ort_nennungen()
    assert nennungen == [], "Verweise auf den alten Ort:\n  " + "\n  ".join(nennungen)


def test_beispiel_1_datei_liegt_im_lage_ordner_und_ist_nicht_geloescht():
    """Beispiel 1: die Regel ist verschoben (nicht geloescht): sie liegt versioniert unter
    `regeln/bei-skill-edits/` und nicht mehr flach in `regeln/`."""
    versioniert = set(_git(_REPO, "ls-files", "regeln").split("\n"))
    assert PILOT_NEU in versioniert, "Pilot-Regel fehlt am Ziel-Ort " + PILOT_NEU
    assert PILOT_ALT not in versioniert, "Pilot-Regel liegt noch am alten Ort"
    assert (_REPO / PILOT_NEU).is_file()


def _fehlende_regelnamen(root, basis_ref):
    """Dateinamen (ohne Ordner) aller Dateien unter `regeln/` beim Abzweig-Commit, die im Arbeitsstand auf der
    Platte fehlen (abzueglich `REGELN_BEWUSST_ENTFERNT`, ohne `MEMORY.md`), sortiert. Wirft `RuntimeError`
    mit dem Ref-Namen, wenn der Basis-Ref nicht lesbar ist."""
    root = Path(root)
    try:
        basis = _git(root, "merge-base", "HEAD", basis_ref).strip()
        baum = _git(root, "ls-tree", "-r", "--name-only", basis, "regeln")
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("Basis-Ref %r nicht lesbar: %s" % (basis_ref, (exc.stderr or "").strip())) from exc
    vorher = {posixpath.basename(p) for p in baum.split("\n") if p}
    jetzt = {p.name for p in (root / "regeln").rglob("*") if p.is_file()}
    return sorted((vorher - jetzt - REGELN_BEWUSST_ENTFERNT) - {"MEMORY.md"})


def _regel_boden(root):
    """(Ist-Zahl Regel-Dateien unter `regeln/` auf der Platte ohne `MEMORY.md`, Untergrenze aus der Konstante).
    Gezaehlt werden alle Dateien: der Boden 285 stammt aus `git ls-files regeln` und enthaelt die zwei
    getrackten `.txt` (`regeln/disziplin_kern_titel.txt`, die Archiv-Zusatzdatei `<Archiv>/...zusatz_2026-11-05.txt`); gemessen
    2026-11-21 auf der Platte ohne `MEMORY.md`: 283 `.md`, 285 gesamt."""
    ist = len([p for p in (Path(root) / "regeln").rglob("*") if p.is_file() and p.name != "MEMORY.md"])
    return ist, REGELN_DATEIEN_VOR_PILOT - len(REGELN_BEWUSST_ENTFERNT)


# ------------------------------------------------------------------- Beispiel 3: Brief-Nachschlagen

def _memory_lookup(regeln_root, tabelle=None):
    args = ["memory-lookup", "--touches", TOUCH_SKILL, "--regeln-root", str(regeln_root)]
    if tabelle:
        args += ["--tabelle", str(tabelle)]
    return _lauf(_REPO, "brief_preflight.py", *args)


def test_beispiel_3_merk_zeile_am_ist_bestand():
    """Beispiel 3, am Bestand der Pilot-Regel (vor wie nach dem Umzug): das Brief-Nachschlagen fuer
    die Touch-Datei `.claude/skills/ks-brief-build/SKILL.md` liefert Exit 0 und genau die heutige Merk-Zeile
    (gemessen 2026-11-11)."""
    rc, out = _memory_lookup(_REPO / "regeln")
    assert rc == 0, out
    assert MERK_ZEILE in out.splitlines(), out


def test_beispiel_3_tabellen_eintrag_ist_unveraendert():
    """Beispiel 3: der Tabellen-Eintrag 'Skill anfasst' in `scripts/regeln_lookup.json` bleibt reiner
    Dateiname ohne Ordner und zeichengleich (Wortlaut gemessen 2026-11-11)."""
    daten = json.loads((_REPO / "scripts" / "regeln_lookup.json").read_text(encoding="utf-8"))
    eintraege = [e for e in daten["brief_memory_situationen"] if e.get("touch") == "Skill anfasst"]
    assert eintraege == [TABELLEN_EINTRAG]


def test_beispiel_3_merk_zeile_gleich_wenn_regel_im_lage_ordner_liegt(tmp_path):
    """Beispiel 3 nach dem Umzug (Wegwerf-Regeln-Ordner mit der Pilot-Regel im Lage-Ordner, die echte
    Tabelle unveraendert): das Nachschlagen findet die Regel ueber die Ordner und liefert dieselbe
    Merk-Zeile mit Exit 0 (nicht 'Dead-Green')."""
    wurzel = tmp_path / "regeln"
    ziel = wurzel / "bei-skill-edits"
    ziel.mkdir(parents=True)
    quelle = _REPO / "regeln"

    def finde(name):
        # flach (Ist-Bestand) oder im Ordner (nach Umzug); _archive zaehlt nicht
        return next(p for p in sorted(quelle.rglob(name)) if "_archive" not in p.parts)

    shutil.copy(finde(PILOT_NAME), ziel / PILOT_NAME)
    for name in IMMER:
        shutil.copy(finde(name), wurzel / name)
    rc, out = _memory_lookup(wurzel)
    assert rc == 0, out
    assert MERK_ZEILE in out.splitlines(), out


# Beispiel 2: Probe RK5-2, manuell, kein pytest.
