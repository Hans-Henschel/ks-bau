# -*- coding: utf-8 -*-
"""Kalter Stern — hygiene_checks: die Plan-Doc-Konsistenz-Checks 2-26 (ohne 4, 7, 9, 14, 15, 16, 23) + JSON-Output.

Herkunft in zwei Schritten. SYS-05b-1 (Set-R 2026-06-10) holte die deterministischen
Check-Blöcke 6-21 aus einem Skill-Body hierher; die Checks 1-5 (Check 1 seit W-ABBAU-5b entfallen) blieben dort als Prosa
zurück und liefen "Router-orchestriert" — das Modell las die Beschreibung und tat es von
Hand. SYS-SKILL-SKRIPT-01 W2 (2026-08-16) hat das beendet: die fünf sind jetzt ebenfalls
Programm, der Skill ist entfernt (Volltext-Beleg:
Archiv:vorhaben/ARCHIV_ks-hygiene-watch_SKILL.md). Dieses Script ist damit die
einzige Fassung, nicht mehr die zweite.

Check-Herkunft im Einzelnen: 17-19 = Doc-Wächter SYS-DOCGUARD-01 (Set-R 2026-06-16) ·
20 = Choreo-Anti-Drift-Wächter SYS-NEUTRAL-CHOREO (Set-R 2026-07-19) · 21 = Vertrag↔
Skript-Binder SYS-NEUTRAL-SKILLS (Set-R 2026-07-22) · 1-5 = SYS-SKILL-SKRIPT-01 W2 ·
23 = entfallen mit dem alten Transport (W-ABBAU-4A). · 24 = Ziel-Abnahme (Kern steht)
SYS-BETRIEBSBELEG-01 W-BETRIEBSBELEG-E2-LEICHT (2026-09-24, Bau-Go Hans). ·
25 = Abnahme-Block (Form) SYS-GRAPH-PLANPHASE-01 E5a W-GRAPH-E5A-BAU-1 (
2026-10-08, Bau-Go Hans 2026-10-07; Leser in gate_vorflug.py, nur melden). ·
26 = Bauplan-Wächter-Übersicht SYS-DOCWACHT-01 BW5-5 W-DOCWACHT-BW5-BAU-1 (
2026-10-24; Daten aus docwacht_bauplan_waechter.uebersicht_halt_regeln, nur melden).

READ-ONLY: Dieses Script schreibt NICHTS (REFERENZ_Disziplin-Architektur §5 —
kein Auto-Editor; es meldet, Hans entscheidet, Router baut).

Verträge (NICHT ändern ohne Cross-Skill-Abgleich):
- Check-6-Schwellen 7d/3d + Befund-Typen Park-7d/Stille-3d
- Strenge-Hierarchie: alle Checks melden 🟡 (der einzige 🔴-fähige Check 15, SYS-11 GitHub-Divergenz, entfiel mit
  W-ABBAU-6: sein Marker-Schreiber fiel mit W-ABBAU-4C); 🔴 nur noch über --extra-befunde
- JSON schema_version "1.0" + Feld-Semantik + beschreibung-Formate
- Checks 1 und 16 sind mit W-ABBAU-5b entfallen (Nummern bleiben frei, wie Check 7).
- SELF_EXCLUDE_PATHS-Liste + 14-Tage-Schwellen (Check 10 mtime / Check 12 Stand)

CLI-Vertrag: docs/tech/SCRIPTS.md §5. Aufruf identisch in Git-Bash + PowerShell:
    python <Hauptordner>/scripts/hygiene_checks.py [--json] [--checks 6,8,11]
Exit-Codes: 0 = Lauf ok (auch mit Befunden — Reporter, kein Gate),
            1 = interner Fehler / Selftest rot (fail-closed: Crash ≠ 🟢).
"""

import argparse
import ast
import glob
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone

# UTF-8-Defense zentral (Codex-Auflage R2 SYS-05b: im Script, nicht per Caller-ENV)
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------------------
# Pfad-Konstanten (verbatim aus Skill-Body; via CLI-Args nur für Tests override-bar)
# ---------------------------------------------------------------------------
# MAIN_ROOT (Hauptordner-Worktree, Single-Source, Codex-Auflage 1 SYS-05b) steht
# unten direkt nach `import wurzeln` (W-BAUSYS-UMZUG-A).
# scripts/-Ordner dieser Datei (auf __file__ geankert, CWD-unabhängig) — für den
# lazy-Import der konsolidierten porcelain-dirty-Logik (check_8, W-PC-BoardHyg-1).
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")

# Skill-Ort aus ks_paths: Repo-`.claude/skills` (Override: KS_CLAUDE_SKILL_ROOT).
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import ks_paths  # noqa: E402
import wurzeln  # noqa: E402 (Ort des Hauptordners aus der einen Quelle)
MAIN_ROOT = wurzeln.systemorte().hauptordner  # Ort-Einstellung, sonst Lage des Hauptordners
import session_label  # noqa: E402 (Check 24 — die EINE Bauplan-Glob-Menge _BAUPLAN_GLOBS)
import papier_pfade  # noqa: E402
_CODE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CODE_ROOT not in sys.path:
    sys.path.insert(0, _CODE_ROOT)
from bauplan_lookup import BAUPLAN_STATUS_MARKER  # noqa: E402


SKILL_SOURCE_ROOT = ks_paths.claude_skill_root()

STAND_VERALTET_SCHWELLE_DAYS = 14   # Check 12 (Hans-Direktive 2026-06-03, NICHT verschieben)
MTIME_LAG_DAYS = 14                 # Check 10 Typ D (Smoke-Test-Lehre W-Disz-Skill-Drift-1)
PARK_SCHWELLE_DAYS = 7              # Check 6 (NICHT verschieben)
STILLE_SCHWELLE_DAYS = 3            # Check 6 (NICHT verschieben)
# Check 24: Bauplan-Glob-Menge geteilt (nicht kopiert) mit session_label — die EINE Menge
# `papier_pfade.bauplan_globs()` (Papiere:vorhaben/ flach, `referenz/`, dazu die Tiefe
# Papiere:vorhaben/<bereich>/<nr>-<name>/*.md); jeder Konsument filtert mit dem Klassifikator.
C24_BAUPLAN_GLOBS = tuple(session_label._BAUPLAN_GLOBS)

# W-DECISION-W2-1 B1: dieselben sieben Leck-Variablen wie
# dem früheren Transport-Skript (_GIT_LEAK_VARS). Je Aufruf kopieren,
# nicht die Umgebung des Hook-/Board-Prozesses verändern.
_GIT_LEAK_VARS = (
    "GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
)


def _git_umgebung():
    # Preserve the existing removal of foreign repository overrides.
    return {**{k: v for k, v in os.environ.items() if k not in _GIT_LEAK_VARS},
            "GIT_OPTIONAL_LOCKS": "0"}


# Check 21 liest die acht Phasen-Dateien N01-N08 der Bau-Choreografie (R1 #1978: frueher
# eine Datei im Ordner der alten Regeln); ihre Zustandstabellen tragen die Skript/Subcommand-Paare.
CHECK21_VERTRAGS_DATEIEN = (
    "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md",
    "regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/regel_lauf_protokoll_pruef_runden_2026-11-15_ticket-1978.md",
    "regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md",
    "regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_dreizehn_regeln_2026-11-15_ticket-1978.md",
    "regeln/bei-konzept-und-planungsarbeit/regel_fremdloesung_vor_eigenbau_2026-11-15_ticket-1978.md",
    "regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md",
    "regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md",
    "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_session_start_ende_rehydrate_2026-11-15_ticket-1978.md",
)


def _roots(main_root):
    # Papiere: KS_PAPIER_ROOT, sonst der gepruefte Baum (`--main-root` ist hier der
    # `workspace_root`-Parameter); Code bleibt unter main_root.
    papier = wurzeln.papier_basis(workspace_root=os.path.abspath(main_root))
    plan = papier + f"/{wurzeln.REL_VORHABEN}"
    rules = main_root + "/regeln"
    return {
        "MAIN_ROOT": main_root,  # check_21: Skript-Datei-Auflösung (scripts/ + Root)
        # check_21: die Phasen-Dateien N01-N08 (frueher eine Datei WORKFLOW_BUILD.md)
        "WORKFLOW_BUILD": [main_root + "/" + p for p in CHECK21_VERTRAGS_DATEIEN],
        # check_22 (Park-Register-Wächter, W-NEU-ADAPTER-ZUSTAND-1)
        "PARK_REGISTER": main_root + "/docs/referenz/REFERENZ_Park-Register.md",
        "ARCHIVE_DIR": main_root + f"/scripts/{wurzeln.ARCHIV_ORDNER}",
        "ARCHIVE_README": main_root + f"/scripts/{wurzeln.ARCHIV_ORDNER}/README.md",
        # check_24 (Ziel-Abnahme, SYS-BETRIEBSBELEG-01 E2-leicht): die Bauplan-
        # Menge = session_label._BAUPLAN_GLOBS unter dieser Wurzel (nicht rekursiv).
        "C24_BAUPLAN_GLOBS": [papier + "/" + g for g in C24_BAUPLAN_GLOBS],
        "PLAN_ROOT": plan,
        "RULES_ROOT": rules,
        # W-ABBAU-5b: Fahrplan, Erledigt-Archiv und Cleanup-Stapel werden nicht mehr gelesen.
        "AGENTS_MD": main_root + "/AGENTS.md",
        "SELF_EXCLUDE_PATHS": [
            rules + "/plan_doc_hausordnung.md",
            rules + "/MEMORY.md",
        ],
    }


def _repo_root_aus_plan_root(R):
    """Repo-Wurzel aus PLAN_ROOT (= `<root>/Papiere:vorhaben`, auch die Test-Naht)."""
    pr = os.path.normpath(R["PLAN_ROOT"])
    return os.path.dirname(os.path.dirname(pr))


def _rel_repo(R, pfad):
    """Tatsaechlicher repo-relativer Pfad (Forward-Slash) einer gefundenen Datei, nie aus dem Basisnamen rekonstruiert."""
    return os.path.relpath(pfad, _repo_root_aus_plan_root(R)).replace("\\", "/")


def _papier_docs(R, typ):
    """Gemeinsame Kandidaten und Klassifikation; PLAN_ROOT bleibt die Test-Naht."""
    root = _repo_root_aus_plan_root(R)
    return sorted({p for muster in papier_pfade.papier_globs()
                   for p in glob.glob(os.path.join(root, muster))
                   if os.path.isfile(p) and papier_pfade.doc_typ(os.path.relpath(p, root)) == typ})


def _papier_rel_absolut(pfad):
    """Repo-relativen Papierpfad aus absolutem Pfad gewinnen (kein fremder Root)."""
    teile = os.path.normpath(pfad).replace("\\", "/").split("/")
    for i in range(len(teile)):
        rel = "/".join(teile[i:])
        if papier_pfade.ist_aktive_papier_doc(rel):
            return rel
    return None


def make_is_excluded(self_exclude_paths):
    def _is_excluded(path):
        """True wenn path gleich einem SELF_EXCLUDE_PATHS-Eintrag ist ODER darunter liegt.
        Pfad-Normalisierung Forward-Slash + Lowercase (Windows-NTFS-tolerant)."""
        p = path.replace("\\", "/").rstrip("/").lower()
        for ex in self_exclude_paths:
            ex_norm = ex.replace("\\", "/").rstrip("/").lower()
            if p == ex_norm or p.startswith(ex_norm + "/"):
                return True
        return False
    return _is_excluded


def in_code_block(text, pos):
    """True wenn pos innerhalb ``` ... ``` liegt (Markdown-Code-Block-Filter,
    Pflicht für Checks 10/11/12/13 — Mid-Heilung W-PDD-3b Fix 5)."""
    fences_before = re.findall(r"^```", text[:pos], flags=re.MULTILINE)
    return len(fences_before) % 2 == 1


def _line_at(text, pos):
    line_start = text.rfind("\n", 0, pos) + 1
    line_end = text.find("\n", pos)
    if line_end == -1:
        line_end = len(text)
    return text[line_start:line_end]


def _line_no(text, pos):
    """1-basierte Zeilen-Nummer für Position pos (JSON zeile-Feld)."""
    return text[:pos].count("\n") + 1


TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")


# ---------------------------------------------------------------------------
# Check 6 — Welle-Park-Pattern (Schwellen 7d/3d)
# ---------------------------------------------------------------------------
def check_6(R):
    """W-ABBAU-3 (E6): entfaellt, keine Sperrtafel.

    Der Check las Start- und Heartbeat-Zeit der Claim-Eintraege aus der
    Sperrtafel. Der Ticket-Weg fuehrt keine Tafel; der Check meldet darum eine
    Zeile ohne Befund und liest nichts. Die Nummer bleibt in der Check-Liste,
    bis die Listen W-ABBAU-4A bis 4D den alten Weg abbauen.
    """
    return ["Check 6 — Welle-Park-Pattern                        "
            "🟢 entfällt, keine Sperrtafel (W-ABBAU-3)"], []


# ---------------------------------------------------------------------------
# Check 7 — Skill-Source-vs-Cache-Sync: entfernt (W-ABBAU-9, #941)
# ---------------------------------------------------------------------------
# Der Check verglich die md5 jeder Plugin-SKILL.md mit zwei Cache-Kopien unter
# ~/.claude/plugins/cache/…. Diesen Cache gibt es nicht: installed_plugins.json
# zeigt direkt auf die Plugin-Source, sie ist die einzige Kopie (gemessen
# 2026-11-03, der Check meldete nur noch „übersprungen — keine aktive
# Cache-Wurzel“). Funktion, Cache-Pfade (ks_paths.plugin_skill_cache_roots)
# und Tests sind entfernt; die Nummer 7 bleibt frei, nicht umnummeriert.


# ---------------------------------------------------------------------------
# Check 8 — Hauptordner-sauber-Melder (porcelain, ??-Suppression)
# ---------------------------------------------------------------------------
def check_8(R):
    out = subprocess.run(
        ["git", "-C", MAIN_ROOT, "status", "--porcelain"],
        capture_output=True, text=True, env=_git_umgebung(),
    )
    if out.returncode != 0:
        raise RuntimeError(f"git -C {MAIN_ROOT} status fehlgeschlagen: {out.stderr.strip()[:200]}")
    # W-PC-BoardHyg-1: die ??-Suppression + getrackt-dirty-Extraktion ist in
    # porcelain_dirty_paths konsolidiert (EINE Kopie); seit W-ABBAU-3 E3 wohnt
    # sie in wurzeln (Modulkopf-Import), nicht mehr in session_briefing.
    befunde = wurzeln.porcelain_dirty_paths(out.stdout)
    lines, jb = [], []
    if befunde:
        lines.append(f"Check 8 — Hauptordner-sauber-Melder                 🟡 {len(befunde)} Befunde (blockiert ff-push ALLER Sets):")
        lines.append("  | Hauptordner-Datei | Status | Befund-Typ |")
        for path, xy in befunde:
            lines.append(f"  | {path} | {xy} | tracked-dirty |")
            jb.append(_jb(8, "Hauptordner-sauber-Melder", "tracked-dirty", None, None,
                          f"{path}: Status {xy} im Hauptordner"))
        lines.append("  Heilung: Datei auf main committen oder verwerfen (feedback_hauptordner_nie_handedit.md).")
    else:
        lines.append("Check 8 — Hauptordner-sauber-Melder                 🟢 Hauptordner clean (keine getrackte Änderung)")
    return lines, jb


# Check 9 (Bauplan-Hans-Übersicht) entfiel mit W-ABBAU-6: Check D und R1 decken die
# Hans-Übersicht ab (Plan 2.7; regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md).


# ---------------------------------------------------------------------------
# Check 10 — Skill-Body-Drift-Detektor (Typen A/C/D; Typ B entfiel mit R6 #1980)
# + SYS-05b-Erweiterung (§8 Spec): scannt zusätzlich ausgelagerte scripts/*.py
# ---------------------------------------------------------------------------
def check_10(R, skill_source_root=SKILL_SOURCE_ROOT, scripts_scan_root=None):
    scripts_scan_root = scripts_scan_root or (MAIN_ROOT + "/scripts")
    AGENTS_MD = R["AGENTS_MD"]
    claude_text = open(AGENTS_MD, encoding="utf-8").read()
    ACTUAL_REGEL_COUNT = len(re.findall(r"^\d+\.\s\*\*", claude_text, flags=re.MULTILINE))
    claude_mtime = os.path.getmtime(AGENTS_MD)
    mtime_threshold_sec = MTIME_LAG_DAYS * 86400

    # Selbst-Ausschluss: dieses Script (enthaelt Drift-Muster als Material).
    # SELF_EXCLUDE trug den Skill-Namen `ks-hygiene-watch`; der Skill ist seit
    # SYS-SKILL-SKRIPT-01 W2 (2026-08-16) entfernt, es gibt keinen Skill-Body
    # mehr auszunehmen. Leere Menge statt geloeschter Konstante, damit die
    # Schleifen unveraendert bleiben; der Datei-Ausschluss traegt weiter.
    SELF_EXCLUDE = set()
    SELF_EXCLUDE_FILES = {"hygiene_checks.py"}

    def _scan_one(name, text, mtime, is_markdown):
        drifts = []
        # Typ A: Z.-Bereich + v23-v25-Anker + Plan-Doc-Begriff im 100-Zeichen-Fenster
        type_a_hits = []
        for zm in re.finditer(r"Z\.\d+(?:-\d+)?", text):
            window = text[max(0, zm.start() - 100):zm.end() + 100]
            has_plan_doc_begriff = bool(re.search(
                r"\b(Fahrplan|Plan-Doc|Zeile|MEMO|PROT|Schnellreferenz)\b", window))
            has_v23_v25_anker = bool(re.search(r"\bv2[3-5]\b", window))
            if has_v23_v25_anker and has_plan_doc_begriff:
                type_a_hits.append(zm.group())
        if type_a_hits:
            drifts.append(f"A({len(type_a_hits)})")
        # Typ C: REGEL-Anzahl-Aufzählung (Code-Block-Filter nur für Markdown sinnvoll)
        regel_phrase = re.search(
            r"(?:die|alle)\s+(\d+)\s+(?:ABSOLUTE FEEDBACK-REGELN|Pflicht-Regeln)", text)
        if regel_phrase and (not is_markdown or not in_code_block(text, regel_phrase.start())):
            skill_n = int(regel_phrase.group(1))
            if skill_n != ACTUAL_REGEL_COUNT:
                drifts.append(f"C({skill_n}!={ACTUAL_REGEL_COUNT})")
        # Typ D: mtime-Lag gegen AGENTS.md mit 14-Tage-Schwelle + Schlüsselwort-Match
        age_vs_claude = claude_mtime - mtime
        if age_vs_claude > mtime_threshold_sec:
            if re.search(r"\bREGEL\s+\d+\b|STRATEGIE\s+11|Stand\s+20\d\d-", text):
                drifts.append(f"D({int(age_vs_claude / 86400)}d)")
        return drifts

    befunde = []
    for skill_path in sorted(glob.glob(skill_source_root + "/*/SKILL.md")):
        skill_name = os.path.basename(os.path.dirname(skill_path))
        if skill_name in SELF_EXCLUDE:
            continue
        text = open(skill_path, encoding="utf-8").read()
        drifts = _scan_one(skill_name, text, os.path.getmtime(skill_path), is_markdown=True)
        if drifts:
            befunde.append((skill_name, ",".join(drifts)))
    # SYS-05b §8: ausgelagerte Script-Module mitscannen (Anker fallen sonst aus dem Detektor)
    if os.path.isdir(scripts_scan_root):
        for spath in sorted(glob.glob(scripts_scan_root + "/*.py")):
            bn = os.path.basename(spath)
            if bn in SELF_EXCLUDE_FILES:
                continue
            text = open(spath, encoding="utf-8").read()
            drifts = _scan_one(bn, text, os.path.getmtime(spath), is_markdown=False)
            if drifts:
                befunde.append((f"scripts/{bn}", ",".join(drifts)))

    lines, jb = [], []
    if befunde:
        lines.append(f"Check 10 — Skill-Body-Drift                         🟡 {len(befunde)} Befunde:")
        lines.append("  | Skill/Script | Drift-Typen | Vorschlag |")
        for name, typen in befunde:
            lines.append(f"  | {name} | {typen} | Refresh prüfen |")
            jb.append(_jb(10, "Skill-Body-Drift", typen, None, None,
                          f"{name}: Drift-Typen {typen}"))
        lines.append("  (Wurzel: keine Pflege-Kopplung AGENTS.md ↔ Skill-Bodies/Scripts.)")
    else:
        lines.append("Check 10 — Skill-Body-Drift                         🟢 keine hartcodierten Drift-Anker gefunden")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 11 — Doppelungs-Detektor (Regexes + Ebene-Spans verbatim aus Skill)
# ---------------------------------------------------------------------------
WELLE_HEADER_RE_KSSTANDARD = re.compile(
    r"^###\s+(W-[A-Za-z0-9][A-Za-z0-9._-]*)\b", flags=re.MULTILINE)
WELLE_HEADER_RE_KSSTANDARD_H2 = re.compile(
    r"^##\s+(W-[A-Za-z0-9][A-Za-z0-9._-]*)\b", flags=re.MULTILINE)
WELLE_HEADER_RE_KLARTEXT = re.compile(
    r"^##\s+Welle\s+(\d+(?:\.\d+)?[a-z]?)\b", flags=re.MULTILINE | re.IGNORECASE)
EBENE_MARKER_RE = re.compile(r"^##\s+EBENE\s+([AB])\b", flags=re.MULTILINE | re.IGNORECASE)
PARENT_WELLE_SECTION_RE = re.compile(
    r"^##\s+(Welle-Karten|Welle-Reihenfolge|Welle-Liste)\b", flags=re.MULTILINE | re.IGNORECASE)


def _ebene_block_at(text, pos, ebene_spans):
    for label, start, end in ebene_spans:
        if start <= pos < end:
            return label
    return None


def _compute_ebene_spans(text):
    """Hybrid-β (W-PDD-6): Pfad 1 EBENE-Marker / Pfad 2 Eltern-Sections / Pfad 3 leer.
    Pfad 2c (Hash-Level-Heuristik W-PDD-8) sitzt Caller-seitig."""
    ebene_marks = [(m.group(1).upper(), m.start())
                   for m in EBENE_MARKER_RE.finditer(text)
                   if not in_code_block(text, m.start())]
    if ebene_marks:
        return [(label, start, ebene_marks[i + 1][1] if i + 1 < len(ebene_marks) else len(text))
                for i, (label, start) in enumerate(ebene_marks)]
    parent_marks = [(m.group(1), m.start())
                    for m in PARENT_WELLE_SECTION_RE.finditer(text)
                    if not in_code_block(text, m.start())]
    if not parent_marks:
        return []
    marks = [("ROOT", 0)] + parent_marks
    return [(label, start, marks[i + 1][1] if i + 1 < len(marks) else len(text))
            for i, (label, start) in enumerate(marks)]


def _is_table_header_row(cells):
    if not cells:
        return False
    DATA_INDICATORS = re.compile(r"[\[\(]|[✅🟡🔴—]")
    CAPITAL_WORD_RE = re.compile(r"^[A-ZÄÖÜ][a-zäöüß-]+(?:\s+[A-ZÄÖÜ][a-zäöüß-]+)*$")
    for c in cells:
        if not c:
            return False
        if len(c) >= 25:
            return False
        if DATA_INDICATORS.search(c):
            return False
        if not CAPITAL_WORD_RE.match(c):
            return False
    return True


SEPARATOR_RE = re.compile(r"^\s*\|?[\s\-:|]+\|?\s*$")


def _canonical_bullet(line):
    """Strippt führendes -/*, ISO-Datum, Owner-Marker, Set-Suffix."""
    s = line.strip()
    s = re.sub(r"^[-*]\s+", "", s)
    s = re.sub(r"\b20\d\d-\d\d-\d\d\b", "", s)
    s = re.sub(r"\bOwner(?:-Vorschlag)?:\s*Set-[A-Fa-f]\b", "", s)
    s = re.sub(r"\(Set-[A-Fa-f]\)", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def check_11(R, _is_excluded):
    bauplan_befunde, memo_befunde = [], []
    n_bauplaene = n_memos = 0

    # Sub-Check 1+2: Bauplan-Welle-Doppel + Reihenfolge-Bruch (Check 11 hat 3 Sub-Checks: 1+2, 5)
    for bauplan in _papier_docs(R, "bauplan"):
        if _is_excluded(bauplan):
            continue
        n_bauplaene += 1
        text = open(bauplan, encoding="utf-8").read()
        ebene_spans = _compute_ebene_spans(text)
        welle_hits = []
        regex_hash_hints = [
            (WELLE_HEADER_RE_KSSTANDARD_H2, "H2-virt"),
            (WELLE_HEADER_RE_KSSTANDARD, "H3-virt"),
            (WELLE_HEADER_RE_KLARTEXT, None),
        ]
        for regex, hash_hint in regex_hash_hints:
            for m in regex.finditer(text):
                if in_code_block(text, m.start()):
                    continue
                line = _line_at(text, m.start())
                if TABLE_LINE_RE.match(line):
                    continue
                ebene_label = _ebene_block_at(text, m.start(), ebene_spans)
                if ebene_label is None and not ebene_spans and hash_hint:
                    ebene_label = hash_hint  # Pfad 2c (W-PDD-8)
                welle_hits.append((m.group(1), m.start(), ebene_label))
        seen = {}
        for wid, pos, ebene_label in welle_hits:
            seen.setdefault((wid, ebene_label), []).append(pos)
        for (wid, ebene_label), positions in seen.items():
            if len(positions) >= 2:
                ebene_tag = f" (Ebene {ebene_label})" if ebene_label else ""
                bauplan_befunde.append((_rel_repo(R, bauplan), wid + ebene_tag,
                                        f"{len(positions)}×", "Welle-Doppel"))
        def _sort_key(wid):
            parts = wid.split("-")
            tail = parts[-1]
            m_num = re.match(r"^(\d+)([A-Za-z]*)$", tail)
            if m_num:
                return (parts[:-1], int(m_num.group(1)), m_num.group(2).lower())
            return (parts[:-1], 0, tail)

        # W-Gate-Ebene-Fix-1: Reihenfolge pro (Stamm, Ebene) — wie der Doppel-
        # Check oben. Standard-Baupläne tragen W-X-1..N in Ebene A UND Ebene B;
        # übers ganze Doc gelesen wäre das [1..N,1..N] = falscher Bruch.
        # welle_hits ist nach Regex-Art gesammelt (H2→H3→Klartext), NICHT nach
        # Dokument-Position → pro Gruppe nach pos sortieren (Codex-Auflage 1).
        by_stem = {}
        for wid, pos, ebene_label in welle_hits:
            key = _sort_key(wid)
            by_stem.setdefault((tuple(key[0]), ebene_label), []).append(
                (pos, wid, key[1], key[2]))
        for (stem, ebene_label), items in by_stem.items():
            items.sort()
            nums = [n for _, _, n, _ in items]
            if nums and nums != sorted(nums):
                ebene_tag = f" (Ebene {ebene_label})" if ebene_label else ""
                bauplan_befunde.append((_rel_repo(R, bauplan), "-".join(stem) + ebene_tag,
                                        f"{nums}→sorted({sorted(nums)})", "Reihenfolge-Bruch"))

    # Sub-Check 5: Memo-Doppel
    for memo in _papier_docs(R, "memo"):
        if _is_excluded(memo):
            continue
        n_memos += 1
        mtext = open(memo, encoding="utf-8").read()
        heads = re.findall(r"^(##+\s+.+)$", mtext, flags=re.MULTILINE)
        seen_h = {}
        for h in heads:
            h_norm = h.strip()
            seen_h[h_norm] = seen_h.get(h_norm, 0) + 1
        for h_norm, count in seen_h.items():
            if count >= 2:
                memo_befunde.append((_rel_repo(R, memo), h_norm[:60], f"{count}×", "Heading-Doppel"))
        bullets = [l.strip() for l in mtext.splitlines() if re.match(r"^[-*]\s+\S", l)]
        seen_b = {}
        for b in bullets:
            canon = re.sub(r"\s+", " ", re.sub(r"^[-*]\s+", "", b)).strip()
            if len(canon) < 10:
                continue
            seen_b[canon] = seen_b.get(canon, 0) + 1
        for canon, count in seen_b.items():
            if count >= 2:
                memo_befunde.append((_rel_repo(R, memo), canon[:60], f"{count}×", "Bullet-Doppel"))

    total = len(bauplan_befunde) + len(memo_befunde)
    lines, jb = [], []
    if total:
        lines.append(f"Check 11 — Doppelungs-Detektor                       🟡 {total} Befunde:")
        if bauplan_befunde:
            lines.append("  Bauplan:")
            lines.append("  | Datei | Welle/Stamm | Anzahl/Sequenz | Befund-Typ |")
            for datei, ws, anz, typ in bauplan_befunde:
                lines.append(f"  | {datei} | {ws} | {anz} | {typ} |")
                jb.append(_jb(11, "Doppelungs-Detektor", typ,
                              datei,
                              None, f"{ws}: {anz}"))
        else:
            lines.append("  Bauplan: (keine Treffer)")
        if memo_befunde:
            lines.append("  Memo:")
            for datei, hb, anz, typ in memo_befunde:
                lines.append(f"  | {datei} | {hb} | {anz} | {typ} |")
                jb.append(_jb(11, "Doppelungs-Detektor", typ,
                              datei,
                              None, f"{hb}: {anz}"))
        else:
            lines.append("  Memo: (keine Treffer)")
    else:
        lines.append(f"Check 11 — Doppelungs-Detektor                       🟢 keine Doppelung gefunden ({n_bauplaene} Bauplaene, {n_memos} Memos geprueft)")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 12 — Stand-Aktualität (Datums-Parser, 14-Tage-Schwelle, 250-Zeichen)
# ---------------------------------------------------------------------------
# W-FR-2: tolerant gegen die §5-Übersichts-Form `**Stand (ein Satz):**`. Die alte `**Stand:**`-Form (Baupläne) matcht weiter.
STAND_RE = re.compile(r"^\*\*Stand(?: \(ein Satz\))?:\*\*", flags=re.MULTILINE)
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BACKTICK_RE = re.compile(r"`([^`]+)`")
MONTHS_DE = {"Januar": 1, "Februar": 2, "März": 3, "Maerz": 3, "April": 4,
             "Mai": 5, "Juni": 6, "Juli": 7, "August": 8, "September": 9,
             "Oktober": 10, "November": 11, "Dezember": 12}
DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})\.\s*(Januar|Februar|März|Maerz|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(\d{4})\b"),
     "DE_LONG"),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "ISO"),
]


def parse_stand_date(stand_line):
    for pat, kind in DATE_PATTERNS:
        m = pat.search(stand_line)
        if m:
            try:
                if kind == "DE_LONG":
                    return datetime(int(m.group(3)), MONTHS_DE[m.group(2)], int(m.group(1)),
                                    tzinfo=timezone.utc)
                elif kind == "ISO":
                    return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                                    tzinfo=timezone.utc)
            except (ValueError, KeyError):
                continue
    return None


def visible_length(line):
    s = LINK_RE.sub(r"\1", line)
    s = BACKTICK_RE.sub(r"\1", s)
    return len(s.strip())


def check_stand_1line(text, max_visible=None, pfad=None):
    befunde = []
    m = None
    for cand in STAND_RE.finditer(text):
        if not in_code_block(text, cand.start()):
            m = cand
            break
    if not m:
        befunde.append(("Format-unprüfbar", "kein **Stand:**-Marker am Datei-Anfang"))
        return befunde
    line_end = text.find("\n", m.start())
    if line_end == -1:
        line_end = len(text)
    stand_line = text[m.start():line_end]
    next_start = line_end + 1
    if next_start < len(text):
        next_line_end = text.find("\n", next_start)
        if next_line_end == -1:
            next_line_end = len(text)
        next_line = text[next_start:next_line_end]
        if next_line.strip() and not next_line.lstrip().startswith(("#", "---", "**")):
            befunde.append(("Mehrzeilig", f"Folgezeile nicht leer: {next_line.strip()[:60]}"))
    if max_visible is not None:
        vlen = visible_length(stand_line)
        if vlen > max_visible:
            befunde.append(("Zu-lang", f"sichtbar {vlen} > {max_visible} Zeichen"))
    stand_date = parse_stand_date(stand_line)
    # W3: Pläne sind eingefrorene Momentaufnahmen, kein Pflege-Datum.
    ist_plan = pfad is not None and papier_pfade.doc_typ(str(pfad)) == "bauplan"
    if stand_date is not None and not ist_plan:
        age_days = (datetime.now(timezone.utc) - stand_date).days
        if age_days > STAND_VERALTET_SCHWELLE_DAYS:
            befunde.append(("Stand-veraltet", f"{age_days} Tage alt (Schwelle {STAND_VERALTET_SCHWELLE_DAYS})"))
    return befunde


def _is_memo_empty(text):
    bullets = [l for l in text.splitlines() if re.match(r"^[-*]\s+\S", l)]
    if len(bullets) <= 3:
        return True
    if re.search(r"alle\s+Punkte\s+gekl|Memo\s+synchron|Memo\s+leer", text, flags=re.IGNORECASE):
        return True
    return False


def check_12(R, _is_excluded):
    # W-ABBAU-6: der Bauplan-Stand-Teil entfiel (den Stand-Kopf der Baupläne decken R2/R13
    # des Bauplan-Wächters ab, Plan 2.7). W-ABBAU-5b: der Fahrplan-Stand-Teil entfiel (kein Fahrplan mehr).
    # Bleibt: Memo-Sync.
    memo_sync_befunde = []
    n_memos = 0
    for memo_path in _papier_docs(R, "memo"):
        if _is_excluded(memo_path):
            continue
        n_memos += 1
        mtext = open(memo_path, encoding="utf-8").read()
        if _is_memo_empty(mtext):
            continue
        bn = os.path.basename(memo_path)
        base_m = re.match(r"^MEMO_(.+)\.md$", bn)
        if not base_m:
            continue
        base = base_m.group(1)
        rel = os.path.relpath(memo_path, _repo_root_aus_plan_root(R))
        ordner = papier_pfade.geschwister_ordner(rel)
        if ordner is None:
            continue
        konzept_candidate = os.path.join(_repo_root_aus_plan_root(R), ordner, "KONZEPT_" + base + ".md")
        if not os.path.isfile(konzept_candidate):
            continue
        if _is_excluded(konzept_candidate):
            continue
        memo_mtime = os.path.getmtime(memo_path)
        konzept_mtime = os.path.getmtime(konzept_candidate)
        if konzept_mtime > memo_mtime:
            age_h = int((konzept_mtime - memo_mtime) / 3600)
            memo_sync_befunde.append((rel.replace("\\", "/"), base, f"+{age_h}h", "Memo-Sync-Verdacht"))

    total = len(memo_sync_befunde)
    lines, jb = [], []
    if total:
        lines.append(f"Check 12 — Stand-Aktualität                          🟡 {total} Befunde:")
        if memo_sync_befunde:
            lines.append("  Memo-Sync-Verdacht: (evtl. Memo veraltet, manuell prüfen)")
            lines.append("  | Memo | Konzept-Base | Konzept-mtime-Lag |")
            for bn, base, lag, typ in memo_sync_befunde:
                lines.append(f"  | {bn} | {base} | {lag} |")
                jb.append(_jb(12, "Stand-Aktualität", typ, bn, None,
                              f"Konzept-Base {base}, Lag {lag}"))
        else:
            lines.append("  Memo-Sync-Verdacht: (keine Treffer)")
    else:
        lines.append(f"Check 12 — Stand-Aktualität                          🟢 alle Stand-Zeilen gültig ({n_memos} Memos geprueft)")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 13 — Leichen-Detektor (2 Sub-Checks; IDEE-Abgleich entfiel mit W-ABBAU-5b)
# ---------------------------------------------------------------------------
HANS_UEBERSICHT_RE = re.compile(r"^##\s+Hans-Übersicht", flags=re.MULTILINE)
OPEN_MARKERS = re.compile(r"(offen|Park|nächste|🔜|📋|geparkt|wartet)", flags=re.IGNORECASE)
VERSION_RE = re.compile(r"^KONZEPT_(.+)_v(\d+)\.md$")


def check_13(R, _is_excluded):
    bauplan_leichen, konzept_snapshots = [], []
    n_bauplaene = n_konzepte = 0

    # Sub-Check 1: Bauplan-fertig-aber-aktiv (nur wenn Hans-Übersicht da)
    for bauplan in _papier_docs(R, "bauplan"):
        if _is_excluded(bauplan):
            continue
        n_bauplaene += 1
        text = open(bauplan, encoding="utf-8").read()
        hu_match = None
        for cand in HANS_UEBERSICHT_RE.finditer(text):
            if not in_code_block(text, cand.start()):
                hu_match = cand
                break
        if not hu_match:
            continue  # Check 9 deckt das ab; Check 13 rät nicht
        after = text[hu_match.end():]
        next_section = re.search(r"^##\s+", after, flags=re.MULTILINE)
        block = after[:next_section.start()] if next_section else after
        cells = []
        for line in block.splitlines():
            if not TABLE_LINE_RE.match(line):
                continue
            if re.match(r"^\s*\|[\s\-:|]+\|\s*$", line):
                continue
            cells.extend(c.strip() for c in line.strip().strip("|").split("|"))
        has_check = any("✅" in c for c in cells)
        has_open = any(OPEN_MARKERS.search(c) for c in cells)
        if has_check and not has_open:
            bauplan_leichen.append((_rel_repo(R, bauplan), "alle ✅, keine offenen",
                                    "Initiative-fertig-aber-aktiv"))

    # Sub-Check 2: Konzept-Snapshot (≥2 Versionen derselben Base)
    konzept_groups = {}
    for konzept in _papier_docs(R, "konzept"):
        if _is_excluded(konzept):
            continue
        n_konzepte += 1
        bn = os.path.basename(konzept)
        m = VERSION_RE.match(bn)
        if not m:
            continue
        base, ver = m.group(1), int(m.group(2))
        konzept_groups.setdefault(base, []).append((ver, bn, _rel_repo(R, konzept)))
    for base, versions in konzept_groups.items():
        if len(versions) >= 2:
            versions_sorted = sorted(versions)
            keep = versions_sorted[-1][1]
            archive_candidates = [v[1] for v in versions_sorted[:-1]]
            konzept_snapshots.append((base, ", ".join(archive_candidates), keep, "Snapshot", versions_sorted[-1][2]))

    total = len(bauplan_leichen) + len(konzept_snapshots)
    lines, jb = [], []
    if total:
        lines.append(f"Check 13 — Leichen-Detektor                          🟡 {total} Befunde:")
        if bauplan_leichen:
            lines.append("  Bauplan-fertig-aber-aktiv:")
            lines.append("  | Datei | Detail | Befund-Typ |")
            for datei, detail, typ in bauplan_leichen:
                lines.append(f"  | {datei} | {detail} | {typ} |")
                jb.append(_jb(13, "Leichen-Detektor", typ,
                              datei,
                              None, detail))
        if konzept_snapshots:
            lines.append("  Konzept-Snapshot:")
            lines.append("  | Base | Archiv-Kandidaten | Bleibt aktiv | Befund-Typ |")
            for base, ak, keep, typ, keep_rel in konzept_snapshots:
                lines.append(f"  | {base} | {ak} | {keep} | {typ} |")
                jb.append(_jb(13, "Leichen-Detektor", typ, keep_rel, None,
                              f"Base {base}, Archiv-Kandidaten: {ak}, bleibt aktiv: {keep}"))
    else:
        lines.append(f"Check 13 — Leichen-Detektor                          🟢 keine Leichen gefunden ({n_bauplaene} Bauplaene, {n_konzepte} Konzepte geprueft)")
    return lines, jb


# ---------------------------------------------------------------------------
# JSON-Builder (schema_version 1.0 — Feld-Semantik laut Skill-Body W-PDD-4)
# ---------------------------------------------------------------------------
def _jb(check_id, check_name, befund_typ, datei, zeile, beschreibung, context="", severity="🟡"):
    return {
        "check_id": check_id,
        "check_name": check_name,
        "befund_typ": befund_typ,
        "severity": severity,
        "datei": datei,
        "zeile": zeile,
        "beschreibung": beschreibung,
        "context": context,
    }


# ---------------------------------------------------------------------------
# Checks 17-19 — Doc-Wächter (SYS-DOCGUARD-01): Durchsetzung der 3 Lesbarkeits-
# Gesetze aus regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md (§Schicht-Eigentum + §Vision-Anker).
# read-only 🟡. Scope: aktive Konzepte und Baupläne unter Papiere:vorhaben/<bereich>/<nr>-<name>/ (SELF_EXCLUDE
# filtert Archive; .prev.md zusätzlich raus). Codex Plan-Check 2026-06-16 GO-mit-Auflagen.
# ---------------------------------------------------------------------------
# Hans-Ebene-Marker (Codex-Auflage B: h2 UND h3 tolerant; Auflage C: Vision-Anker zählt mit).
HANS_OWNED_HEAD_RE = re.compile(
    r"^(#{1,3})\s+(Hans-Übersicht|Vision-Anker|Ebene\s+A)\b",
    flags=re.MULTILINE | re.IGNORECASE)
ANY_EBENE_HEAD_RE = re.compile(r"^#{1,3}\s+Ebene\s+[AB]\b", flags=re.MULTILINE | re.IGNORECASE)
NEXT_H2_RE = re.compile(r"^##\s+\S", flags=re.MULTILINE)
VISION_ANKER_HEAD_RE = re.compile(r"^#{1,3}\s+Vision-Anker\b", flags=re.MULTILINE)
NUM_STEP_RE = re.compile(r"^\d+\.\s+\S", flags=re.MULTILINE)
MAP_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]+\.(?:svg|png)\)")
MAP_DIAGRAM_HINT_RE = re.compile(r"[→▶│┌└├─►]")
MD_IMG_LINK_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
# Stufe-1 harte Marker (Codex #13: erst hochkonfident, dann kalibrieren). KEIN .md
# (Doc-Pointer sind in Schicht 1 laut Regel erlaubt). Tech-Klein-Klein = Code/SHA/Klasse/etc.
TECH_MARKERS = [
    ("Code-Datei", re.compile(r"\b[\w-]+\.(?:py|jsx?|tsx?|css|json|ya?ml|sh)\b")),
    ("Zeilen-Ref", re.compile(r"\b[\w/-]+\.[A-Za-z]\w*:\d+\b")),
    ("Commit-SHA", re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b")),
    ("Klasse", re.compile(r"\bKlasse\s*[0-4]\b")),
    ("Reissleine", re.compile(r"Rei(?:ss|ß)leine[n]?", flags=re.IGNORECASE)),
    ("Codex-Prozess", re.compile(r"Codex[\s-]*(?:Runde|Doppel-Gate|Review|Gegencheck|Plan-Check)",
                                 flags=re.IGNORECASE)),
]


def _docguard_docs(R):
    return sorted(_papier_docs(R, "konzept") + _papier_docs(R, "bauplan"))


# ---------------------------------------------------------------------------
# W-BH-2 (Beleg-Heimat) — Ein-Werkzeug-Resolver: hat KONZEPT_<slug> ein
# gueltiges Geschwister BAUPLAN_<slug>? Fuenf-Zustands-Enum, fail-closed. Beide
# Tore (Check 17 UND Claim-Tor 5h via hans_ebene_befunde) teilen DENSELBEN
# Resolver -> identischer Duldungs-/Streng-Entscheid (Cluster C, Zwei-Tor-
# Kongruenz). Regel Z.26-28 (Konzept ohne Bauplan geduldet) als Enum kodiert.
# ---------------------------------------------------------------------------
BP_ABSENT_CONFIRMED = "ABSENT_CONFIRMED"   # unzweifelhaft kein Bauplan -> Duldung
BP_PRESENT_VALID = "PRESENT_VALID"         # genau ein gueltiger Bauplan -> streng
BP_PRESENT_INVALID = "PRESENT_INVALID"     # Skelett/kaputt/Spur/archiviert -> streng
BP_AMBIGUOUS = "AMBIGUOUS"                 # mehrere Live-Kandidaten -> streng
BP_ERROR = "ERROR"                         # Parse-/Aufloesungs-Fehler -> streng
# NUR der bewiesene Duldungs-Modus lockert; alles andere ist streng (fail-closed).
_BP_DULDUNG = frozenset({BP_ABSENT_CONFIRMED})

# Hans-Uebersicht-Geruest-Kopf (h1-h3 tolerant) fuer das Gueltigkeits-Schema E.
HANS_UEBERSICHT_HEAD_RE = re.compile(r"^#{1,3}\s+Hans-Übersicht\b", flags=re.MULTILINE)


def _bauplan_modus_streng(modus):
    """True = Hans-Ebene streng scannen. NUR der bewiesene Duldungs-Modus
    (ABSENT_CONFIRMED) lockert; jeder andere ODER unbekannte/Enum-fremde Wert
    -> streng (Anti-Pflaster, fail-closed; Enum-Rippel-Auflage W-BH-2)."""
    return modus not in _BP_DULDUNG


def _norm_slug(raw):
    """Kanonische Slug-Normalisierung (W-BH-2 Cluster D): casefold, Umlaut-/
    Unicode-Fold (ae/oe/ue/ss + Kombinationszeichen weg), '-'<->'_' vereinheit-
    licht, Fremd-Zeichen raus. Dieselbe Normalisierung fuer KONZEPT- + BAUPLAN-
    Slug -> robuster Namens-Abgleich, Case/Umlaut/Separator-tolerant."""
    s = raw.strip().casefold()
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[-_]+", "_", s)
    s = re.sub(r"[^a-z0-9_]", "", s)
    return s


def _konzept_slug(basename):
    """Roh-Slug aus 'KONZEPT_<slug>.md' (kein '.prev.md'); sonst None."""
    if not basename.endswith(".md") or basename.endswith(".prev.md"):
        return None
    if not basename.startswith("KONZEPT_"):
        return None
    stem = basename[len("KONZEPT_"):-3]
    return stem


def _bauplan_slug_norm(basename):
    """Normalisierter BAUPLAN-Slug, '.prev.md'/'.md' tolerant; None wenn kein
    BAUPLAN_-Praefix. '.prev.md' ist eine Versions-Sicherung -> zaehlt als Spur,
    nie als live (der Aufrufer trennt live vs. Spur ueber die Endung)."""
    if not basename.startswith("BAUPLAN_"):
        return None
    stem = basename
    for suf in (".prev.md", ".md"):
        if stem.endswith(suf):
            stem = stem[:-len(suf)]
            break
    return _norm_slug(stem[len("BAUPLAN_"):])


def _bauplan_gueltig(bauplan_path: str) -> bool:
    """Gueltigkeits-Schema 'Hans-Uebersicht-Geruest' (W-BH-2 Cluster E): eine
    nicht-code-geblockte Hans-Uebersicht-Ueberschrift MIT Mindestinhalt (echte
    Tabellenzeile ODER >=30 Zeichen echter Prosa, nicht nur Platzhalter). Lese-/
    Parse-Fehler oder leeres Geruest -> False (-> PRESENT_INVALID, streng)."""
    try:
        text = open(bauplan_path, encoding="utf-8").read()
    except (OSError, UnicodeError):
        return False
    m = None
    for cand in HANS_UEBERSICHT_HEAD_RE.finditer(text):
        if not in_code_block(text, cand.start()):
            m = cand
            break
    if not m:
        return False
    after = text[m.end():]
    nxt = NEXT_H2_RE.search(after)
    sec = after[:nxt.start()] if nxt else after
    meaningful = 0
    for ln in sec.splitlines():
        st = ln.strip()
        if st.startswith("|") and st.endswith("|") and st.count("|") >= 2:
            cells = [c.strip() for c in st.strip("|").split("|")]
            if any(c and not set(c) <= set("-: ") for c in cells):
                return True
        else:
            meaningful += len(re.sub(r"[\s\W_]", "", st))
    return meaningful >= 30


def bauplan_praesenz(konzept_path) -> str:
    """Ein-Werkzeug-Resolver (W-BH-2): hat KONZEPT_<slug> ein gueltiges
    Geschwister BAUPLAN_<slug> im selben Ticket-Ordner Papiere:vorhaben/<bereich>/<nr>-<name>/? Liefert den Fuenf-Zustands-
    Modus. Fail-closed: jede Unsicherheit/Spur -> NICHT ABSENT_CONFIRMED.

    Kontext kommt ausschliesslich aus dem uebergebenen (bereits aufgeloesten)
    Konzept-Pfad -> beide Tore reichen DENSELBEN Pfad, damit Dateisystem-View,
    Repo-Root und Slug identisch sind (Cluster C, Zwei-Tor-Kongruenz).
    - Symlink/Junction -> realer Pfad (os.path.realpath).
    - Ticket-Ordner strukturell (`papier_pfade.geschwister_ordner`), NICHT per String-Praefix
      (echte Verzeichnis-Ableitung).
    - _archive + '_alt'/'_v2'/'.prev'-Varianten zaehlen als Spur ->
      PRESENT_INVALID (Anti-Umgehung: nach Claim verschoben/umbenannt != absent).
    """
    if not konzept_path:
        return BP_ERROR
    try:
        real = os.path.realpath(konzept_path).replace("\\", "/")
        raw_slug = _konzept_slug(os.path.basename(real))
        if raw_slug is None:
            return BP_ERROR
        nslug = _norm_slug(raw_slug)
        if not nslug:
            return BP_ERROR
        rel = _papier_rel_absolut(real)
        if rel is None:
            return BP_ERROR
        ordner = papier_pfade.geschwister_ordner(rel)
        if ordner is None:
            return BP_ERROR
        root = real[:-len(rel)]
        bauplaene_dir = os.path.join(root, ordner)
        archive_dir = os.path.join(bauplaene_dir, "_archive")
        live_exact = []
        spur = False
        for cand in glob.glob(os.path.join(bauplaene_dir, "BAUPLAN_*")):
            bn = os.path.basename(cand)
            ncs = _bauplan_slug_norm(bn)
            if ncs is None:
                continue
            is_live = bn.endswith(".md") and not bn.endswith(".prev.md")
            if ncs == nslug:
                if is_live:
                    live_exact.append(cand)
                else:
                    spur = True
            elif ncs.startswith(nslug + "_"):
                spur = True
        for cand in glob.glob(os.path.join(archive_dir, "BAUPLAN_*")):
            ncs = _bauplan_slug_norm(os.path.basename(cand))
            if ncs is None:
                continue
            if ncs == nslug or ncs.startswith(nslug + "_"):
                spur = True
        if len(live_exact) > 1:
            return BP_AMBIGUOUS
        if len(live_exact) == 1:
            return BP_PRESENT_VALID if _bauplan_gueltig(live_exact[0]) else BP_PRESENT_INVALID
        if spur:
            return BP_PRESENT_INVALID
        return BP_ABSENT_CONFIRMED
    except (OSError, UnicodeError):
        return BP_ERROR


def _vision_map_codeblock_spans(text):
    """Absolute (start, end)-Spans NUR der Vision-Anker-ASCII-Karten-Codebloecke
    (W-BH-2 #9). Das ist die EINZIGE vom Tech-Scan ausgenommene Codeblock-Zone -
    jeder andere Fence-Block wird regulaer gescannt (kein 1-Zeilen-Bypass).
    Erkennung spiegelt vision_anker_status: Vision-Anker-Sektion -> nach
    'Visuelle Karte'-Label -> Code-Fences mit Diagramm-Zeichen."""
    m = None
    for cand in VISION_ANKER_HEAD_RE.finditer(text):
        if not in_code_block(text, cand.start()):
            m = cand
            break
    if not m:
        return []
    astart = m.end()
    nxt = re.search(r"^#{1,3}\s+\S", text[astart:], flags=re.MULTILINE)
    sec_end = astart + nxt.start() if nxt else len(text)
    sec = text[astart:sec_end]
    vk = sec.find("Visuelle Karte")
    if vk == -1:
        return []
    base = astart + vk
    spans = []
    for cm in re.finditer(r"```.*?```", sec[vk:], flags=re.DOTALL):
        if MAP_DIAGRAM_HINT_RE.search(cm.group(0)):
            spans.append((base + cm.start(), base + cm.end()))
    return spans


def _hans_ebene_spans(text, is_konzept, konzept_path=None):
    """Hans-Ebene-Spans. KONZEPT = ganzes Doc Hans-Ebene (Regel: keine File-
    Pfade/Zeilen/Reissleinen) - ABER bauplan-abhaengig (W-BH-2): existiert
    unzweifelhaft KEIN BAUPLAN_<slug> (ABSENT_CONFIRMED), gibt es KEINE Spans
    (Weg-2-Duldung). Jeder andere Modus (gueltig/kaputt/mehrere/archiviert/
    Fehler) -> streng, ganzes Doc. BAUPLAN = nur Schicht 1 + Vision-Anker +
    Ebene A (Ebene B ist Tech-erlaubt)."""
    if is_konzept:
        modus = bauplan_praesenz(konzept_path)
        if not _bauplan_modus_streng(modus):
            return []
        return [("Konzept", 0, len(text))]
    spans = []
    for m in HANS_OWNED_HEAD_RE.finditer(text):
        if in_code_block(text, m.start()):
            continue
        body_start = m.end()
        ends = []
        nh = NEXT_H2_RE.search(text, body_start)
        if nh:
            ends.append(nh.start())
        for em in ANY_EBENE_HEAD_RE.finditer(text):
            if em.start() > body_start and not in_code_block(text, em.start()):
                ends.append(em.start())
                break
        end = min(ends) if ends else len(text)
        spans.append((m.group(2).strip(), m.start(), end))
    return spans


def hans_ebene_befunde(text, is_konzept, konzept_path=None):
    """W1-Kern: Tech-Marker-Befunde in den Hans-Ebene-Spans EINES Doc-Texts.

    Geteilter Helfer für check_17 UND welle_claim_preflight check-hans-ebene
    (SYS-ENF-01 W-ENF-5b Bestands-Gate) — Muster vision_anker_status: reine
    Text→Liste-Detektion, Doc-Iteration/.prev.md-Skip/Formatierung bleiben
    beim Aufrufer. Rückgabe label-erhaltend `(zeile, kat, label, snip)`,
    damit check_17 sein "{kat} in {label}"-Format byte-identisch weiterbaut.

    W-BH-2: `konzept_path` (aufgelöster Doc-Pfad) steuert für KONZEPTe die
    bauplan-abhängige Duldung (kein BAUPLAN_<slug> → leere Liste). Fehlt der
    Pfad (None), gilt fail-closed streng. Codeblock-Ausnahme ist ENG (#9): nur
    der Vision-Anker-Karten-Block (Visuelle Karte + Diagramm) ist vom Tech-Scan
    befreit — jeder andere Fence-Block wird gescannt (kein Bypass).
    Keine Hans-Ebene-Spans → leere Liste (Duldung, oder die Hans-Ebene fehlt)."""
    befunde = []
    exempt = _vision_map_codeblock_spans(text)
    for label, s, e in _hans_ebene_spans(text, is_konzept, konzept_path):
        seg = text[s:e]
        raw = []
        for kat, rx in TECH_MARKERS:
            for mm in rx.finditer(seg):
                if any(a <= s + mm.start() < b for a, b in exempt):
                    continue
                raw.append((mm.start(), mm.end(), kat, mm.group(0)[:50]))
        # Überlappende Treffer entdoppeln (z.B. Zeilen-Ref enthält Code-Datei):
        # längster Treffer am selben Start gewinnt, eingeschlossene werden übersprungen.
        raw.sort(key=lambda r: (r[0], -r[1]))
        claimed_end = -1
        for st, en, kat, snip in raw:
            if st < claimed_end:
                continue
            claimed_end = en
            befunde.append((_line_no(text, s + st), kat, label, snip))
    return befunde


def check_17(R, _is_excluded):
    """W1 — Tech-Klein-Klein in der Hans-Ebene (Reinheit). Die Existenz der Hans-Ebene prüft seit W-ABBAU-6 nichts mehr (Check 9 entfiel):
    fehlt die Hans-Ebene ganz → schweigt (Codex-Auflage E)."""
    lines, jb = [], []
    befunde = []
    n = 0
    for doc in _docguard_docs(R):
        if _is_excluded(doc) or doc.endswith(".prev.md"):
            continue
        n += 1
        bn = os.path.basename(doc)
        text = open(doc, encoding="utf-8").read()
        # W-BH-2: aufgelösten Doc-Pfad durchreichen — der geteilte Resolver
        # entscheidet bauplan-abhängig streng/Duldung aus DERSELBEN Dateisystem-
        # View wie das Claim-Tor 5h (Zwei-Tor-Kongruenz).
        for zeile, kat, label, snip in hans_ebene_befunde(text, bn.startswith("KONZEPT_"), doc):
            befunde.append((bn, zeile, f"{kat} in {label}", snip))
    if befunde:
        lines.append(f"Check 17 — Hans-Ebenen-Vermüllung (DOCGUARD W1)     🟡 {len(befunde)} Befunde:")
        lines.append("  | Datei | Zeile | Kategorie | Treffer |")
        for datei, zeile, kat, snip in befunde:
            lines.append(f"  | {datei} | {zeile} | {kat} | `{snip}` |")
            jb.append(_jb(17, "Hans-Ebenen-Vermüllung", "tech-in-hans-ebene", datei, zeile,
                          f"{datei}: {kat} '{snip}' steht in der Hans-Ebene — gehört in Ebene B",
                          context=snip))
    else:
        lines.append(f"Check 17 — Hans-Ebenen-Vermüllung (DOCGUARD W1)     🟢 Hans-Ebene clean ({n} aktive Docs)")
    return lines, jb


def vision_anker_status(text: str, pfad=None) -> list:
    """Reine Text→Liste-Detektion des Vision-Ankers (geteilter Helfer für
    check_18 UND welle_claim_preflight check-vision-anker, SYS-DOCGUARD-02 W1).

    Gibt die „fehlt"-Gründe als Liste zurück (leer = Anker ok). Macht NUR die
    Anker-Detektion eines Textes — Doc-Iteration, .prev.md-Skip, _is_excluded,
    Befund-Formatierung bleiben beim Aufrufer (Codex-Auflage: check_18-Verhalten
    byte-identisch). Nutzt die bestehenden Modul-Globals (keine Duplikate)."""
    m = None
    for cand in VISION_ANKER_HEAD_RE.finditer(text):
        if not in_code_block(text, cand.start()):
            m = cand
            break
    if not m:
        return ["Vision-Anker-Sektion fehlt"]
    reasons = []
    after = text[m.end():]
    nxt = re.search(r"^#{1,3}\s+\S", after, flags=re.MULTILINE)
    sec = after[:nxt.start()] if nxt else after
    # Gueltige lokale Schritte/Karte bleiben auch mit Hauptplan zulaessig.
    # Dieselbe strenge Pruefung wie fuer bisherige pfad=None-Aufrufer.
    if not NUM_STEP_RE.search(sec):
        reasons.append("Vision-Anker ohne nummerierte Schritte")
    has_img = bool(MAP_IMG_RE.search(sec))
    has_code_map = False
    vk = sec.find("Visuelle Karte")
    if vk != -1:  # Code-Karte-Fallback nur NACH dem Label (Codex-Auflage F)
        for cm in re.finditer(r"```.*?```", sec[vk:], flags=re.DOTALL):
            if MAP_DIAGRAM_HINT_RE.search(cm.group(0)):
                has_code_map = True
                break
    if not (has_img or has_code_map):
        reasons.append("Vision-Anker ohne visuelle Karte")
    if not reasons:
        return []
    # Nur die reine Verweisform darf die BF3-Erlaubnis nutzen. Teilweise
    # lokale Schritte/Karte werden durch einen beigelegten Link nicht gruen.
    if pfad is not None and not (NUM_STEP_RE.search(sec) or has_img or vk != -1 or "```" in sec):
        from gate_vorflug import wellen_hauptplan, hauptplan_verweis_im_block
        haupt = wellen_hauptplan(text, pfad)
        if haupt is not None:
            referenz = re.sub(r"<!--.*?-->", "", sec, flags=re.DOTALL)
            if not hauptplan_verweis_im_block(referenz, haupt[0], pfad):
                return ["Vision-Anker-Verweis auf Hauptplan fehlt"]
            aenderung = re.sub(r"\[[^\]]+\]\([^)]+\)", "", referenz)
            aenderung = re.sub(r"\*\*Verweis:\*\*", "", aenderung).strip(" \n·")
            # Punkte gaengiger deutscher Abkuerzungen sind keine Satzenden.
            # Nur fuer die Zaehlung entfernen, den Dokumenttext nicht veraendern.
            zaehltext = re.sub(r"\b(?:z\.\s*B\.|d\.\s*h\.|u\.\s*a\.|u\.\s*Ä\.|bzw\.|ca\.|ggf\.|Nr\.)",
                               lambda m: m.group(0).replace(".", ""), aenderung,
                               flags=re.IGNORECASE)
            saetze = [s for s in re.split(r"[.!?](?:\s|$)", zaehltext) if s.strip()]
            if not 1 <= len(saetze) <= 3 or "<" in aenderung or not re.search(r"\w", aenderung):
                return ["Vision-Anker ohne 1-3 Saetze zur Aenderung"]
            return []
    return reasons


def check_18(R, _is_excluded):
    """W2 — Vision-Anker-Pflicht in KONZEPT/BAUPLAN (Sektion + Schritte + Karte). 🟡."""
    lines, jb = [], []
    befunde = []
    n = 0
    for doc in _docguard_docs(R):
        if _is_excluded(doc) or doc.endswith(".prev.md"):
            continue
        n += 1
        bn = os.path.basename(doc)
        text = open(doc, encoding="utf-8").read()
        for was in vision_anker_status(text, pfad=doc):
            befunde.append((bn, was))
    if befunde:
        lines.append(f"Check 18 — Vision-Anker fehlt (DOCGUARD W2)          🟡 {len(befunde)} Befunde:")
        lines.append("  | Datei | Befund |")
        for datei, was in befunde:
            lines.append(f"  | {datei} | {was} |")
            jb.append(_jb(18, "Vision-Anker fehlt", "vision-anker-luecke", datei, None,
                          f"{datei}: {was}"))
    else:
        lines.append(f"Check 18 — Vision-Anker (DOCGUARD W2)                🟢 alle {n} aktiven Docs haben Vision-Anker + Karte")
    return lines, jb


def check_19(R, _is_excluded):
    """W3 — toter Karten-Link (Bild-Datei fehlt). Pfad relativ zur Doc-Datei,
    externe URLs/Anker/Query ignoriert, nur lokale .svg/.png (Codex-Auflage G)."""
    lines, jb = [], []
    befunde = []
    n = 0
    for doc in _docguard_docs(R):
        if _is_excluded(doc) or doc.endswith(".prev.md"):
            continue
        n += 1
        bn = os.path.basename(doc)
        text = open(doc, encoding="utf-8").read()
        base = os.path.dirname(doc)
        for mm in MD_IMG_LINK_RE.finditer(text):
            if in_code_block(text, mm.start()):
                continue
            raw = mm.group(1).strip()
            link = raw.split()[0] if raw else ""
            low = link.lower()
            if not link or low.startswith(("http://", "https://", "//", "#", "data:", "mailto:")):
                continue
            link = link.split("#")[0].split("?")[0]
            if not link.lower().endswith((".svg", ".png")):
                continue
            target = os.path.normpath(os.path.join(base, link))
            if not os.path.isfile(target):
                befunde.append((bn, _line_no(text, mm.start()), link))
    if befunde:
        lines.append(f"Check 19 — toter Karten-Link (DOCGUARD W3)           🟡 {len(befunde)} Befunde:")
        lines.append("  | Datei | Zeile | totes Bild |")
        for datei, zeile, link in befunde:
            lines.append(f"  | {datei} | {zeile} | {link} |")
            jb.append(_jb(19, "toter Karten-Link", "totes-karten-bild", datei, zeile,
                          f"{datei}: Karten-Bild '{link}' fehlt (relativ zur Doc-Datei nicht gefunden)"))
    else:
        lines.append(f"Check 19 — toter Karten-Link (DOCGUARD W3)           🟢 keine toten Karten-Bilder ({n} Docs)")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 20 — Choreo-Anti-Drift-Wächter (SYS-NEUTRAL-CHOREO, W-CHOREO-3, Panel-
# Ziel-Design Punkt 7): erkennt, wenn ein Treiber die claim/bau/publish-
# Reihenfolge erneut als eigene Schritt-Prosa kodiert, statt auf die kanonische
# Choreografie-Dateien (Phasen-Dateien N01-N08 unter `regeln/`, `CHECK21_VERTRAGS_DATEIEN`) zu zeigen.
#
# W-ABBAU-9 (#941): die Skill-Hälfte ist entfernt. Sie prüfte die Plugin-Skills
# ks-welle-claim/ks-welle-abschluss (CHOREO_SKILLS) und die Session-Skills
# ks-session-start/ks-session-end/ks-bauphase-rehydrate (SESSION_CHOREO_SKILLS)
# auf einen "## Ablauf"-Abschnitt. Alle fünf sind aus dem Plugin genommen; ein
# Wächter über Skills, die es nicht geben soll, hätte nach der Löschung nur
# noch SKILL-FEHLT gemeldet. Geprüft wird jetzt allein die Docstring-Hälfte.
# ---------------------------------------------------------------------------
# SYS-SKILL-SKRIPT-01 W4b-4 (2026-08-27, Bau-Go Hans): ZWEITE QUELLENART.
# W4b-1/-2/-3 haben drei Skills auf Zeiger getrimmt; ihre Ablauf-Substanz lebt
# jetzt in Python-Treibern. Ein Waechter, der nur noch in Markdown schaut,
# schuetzt die Stelle, an der die Prosa FRUEHER stand — nichts hindert daran,
# die Reihenfolge kuenftig in einem Modul-Docstring nachzuerzaehlen.
# Geprueft wird ausschliesslich der MODUL-Docstring (ast.get_docstring auf dem
# Modul): Funktions-/Klassen-Docstrings und Inline-Kommentare beschreiben
# regelmaessig Teilablaeufe und wuerden den Waechter mit Falsch-Positiven
# abschalten — das waere der schlimmste Ausgang (Plan §5 Risiko 2).
# `scripts/welle_claim.py` (W4b-2) entfiel mit W-ABBAU-4D (#1004).
CHOREO_DOCSTRING_FILES = (
    "scripts/gate_vorflug.py",            # WFB-PRE-01..-04a (W4b-1)
    "scripts/brief_preflight.py",         # WFB-PRE-07a..07e (W5b)
)
# Vertragsquellen, deren Nennung als ZEIGER zaehlt. Die Phasen-Dateien N01-N08 sind die
# kanonische Choreografie; `SCRIPTS.md` traegt den CLI-Vertrag je Subcommand.
# Beide sind belegte Vertragstraeger — ein Docstring, der auf einen davon zeigt,
# erzaehlt nicht nach, sondern verweist.
CHOREO_VERTRAGS_QUELLEN = tuple(os.path.basename(p) for p in CHECK21_VERTRAGS_DATEIEN) + ("SCRIPTS.md", "docs/tech/scripts/")
# Zeilen der Form "  irgendwas   Schritt 4c-2 — ..." bzw. "Schritte 0, 0s, 1-10":
# Schritt-NENNUNGEN. Sie sind erlaubt, solange eine Vertragsquelle dabeisteht.
CHOREO_DOC_SCHRITT_RE = re.compile(r"\bSchritt(?:e)?\s+[0-9]", re.IGNORECASE)
# Schwelle fuer Zeile 1 der Regel-Tabelle (Plan §3 T1): bis hierhin gilt ein
# Docstring MIT Vertragsquelle als Verweis. GEMESSEN am 2026-08-27 auf dem
# IST-Bestand: welle_claim.py 4 Nennungen, welle_abschluss_engine.py 6,
# gate_vorflug.py 0, brief_preflight.py 3 — das Maximum ist 6, die Schwelle
# liegt bewusst darueber. Wert + Herkunft + Konsequenz benannt (keine stillen
# Limits): wer mehr als 15 Schritt-Nennungen in einen Modul-Docstring schreibt,
# erzaehlt nach, auch mit Zeiger.
CHOREO_DOC_SCHRITT_MAX = 15


def _modul_docstring(pfad):
    """Modul-Docstring einer Python-Datei, oder None wenn nicht lesbar/keiner.

    Bewusst ueber `ast`, nicht ueber Regex: nur so ist sicher, dass wirklich der
    MODUL-Docstring gelesen wird und nicht irgendein String im Programmtext.
    """
    try:
        with open(pfad, encoding="utf-8") as fh:
            baum = ast.parse(fh.read())
    except (OSError, SyntaxError):
        return None
    return ast.get_docstring(baum)


def _choreo_docstring_befunde(repo_root, dateien=None):
    """W4b-4 — der Docstring-Zweig von Check 20. Liefert (befunde, geprueft).

    Vier Faelle (Plan §3 T1):
      1 Vertragsquelle genannt + <= CHOREO_DOC_SCHRITT_MAX Schritt-Nennungen -> gruen
      2 keine Vertragsquelle + >= 2 nummerierte Schritt-Nennungen -> Re-Kodierung
      3 GESTRICHEN fuer Docstrings (Hans 2026-08-27) — Exit-Zweig-Prosa braucht
        eine Textgrenze, die ein Modul-Docstring nicht hat; Begruendung +
        Messung im Modul-Kopf. (Die Skill-Haelfte, fuer die sie galt, ist mit W-ABBAU-9 entfallen.)
      4 Datei fehlt / kein Modul-Docstring -> eigener Befund, KEIN stilles continue
    """
    befunde, geprueft = [], []
    for rel in (CHOREO_DOCSTRING_FILES if dateien is None else dateien):
        pfad = os.path.join(repo_root, rel)
        if not os.path.isfile(pfad):
            befunde.append((rel, "Datei fehlt am erwarteten Pfad — Choreo-Traeger "
                             "unauffindbar", "TRAEGER-FEHLT"))
            continue
        doc = _modul_docstring(pfad)
        if not doc:
            befunde.append((rel, "kein Modul-Docstring — der Vertragsbezug des "
                             "Treibers ist nirgends festgehalten", "DOCSTRING-FEHLT"))
            continue
        geprueft.append(rel)
        hat_quelle = any(q in doc for q in CHOREO_VERTRAGS_QUELLEN)
        n_schritte = len(CHOREO_DOC_SCHRITT_RE.findall(doc))
        if not hat_quelle and n_schritte >= 2:
            befunde.append((rel, f"{n_schritte} Schritt-Nennungen im Modul-Docstring, "
                             f"aber kein Zeiger auf "
                             f"{' / '.join(CHOREO_VERTRAGS_QUELLEN)}",
                             "Re-Kodierung-Docstring"))
        elif hat_quelle and n_schritte > CHOREO_DOC_SCHRITT_MAX:
            befunde.append((rel, f"{n_schritte} Schritt-Nennungen im Modul-Docstring "
                             f"(Schwelle {CHOREO_DOC_SCHRITT_MAX}) — trotz Zeiger eine "
                             f"Nacherzaehlung statt eines Verweises",
                             "Re-Kodierung-Docstring"))
        # Fall 3 (Exit-Zweig-Nacherzaehlung) ist fuer Docstrings GESTRICHEN —
        # Hans-Entscheid 2026-08-27, Begruendung im Modul-Kopf und im
        # Bau-Record W4b-4: die Regel setzt eine Textgrenze voraus, die ein
        # Modul-Docstring nicht hat; alle drei Abgrenzungsversuche schlugen
        # gemessen fehl. (Fuer Skills galt sie bis W-ABBAU-9; die Skill-Haelfte ist entfallen.)
        # Bewusst benannte Luecke: eine Exit-Nacherzaehlung ohne das Wort
        # "Schritt" wird hier nicht gemeldet.
    return befunde, geprueft


def check_20(R, repo_root=None, docstring_files=None):
    """Check 20 — Modul-Docstrings der Treiber (W4b-4). Die frühere Skill-Hälfte
    ist mit W-ABBAU-9 (#941) entfallen (Begründung im Abschnittskopf)."""
    lines, jb = [], []
    befunde = []

    # --- W4b-4: Modul-Docstrings der Treiber ---
    # Audit-Auflage Runde 2: den Baum aus `R["MAIN_ROOT"]` nehmen — dieselbe
    # Quelle, die der Nachbar-Check 21 fuer die Skript-Datei-Aufloesung nutzt
    # (Registry-Aufbau :88). Vorher kam er aus dem Standort DIESER Datei; mit
    # `--main-root` oder aus einem anderen Worktree heraus haetten die beiden
    # Nachbar-Waechter verschiedene Bestaende geprueft und Drift im Zielbaum
    # waere unentdeckt geblieben. Reihenfolge: expliziter Parameter (Tests) >
    # Registry > Standort-Ableitung (Notnagel, wenn R leer ist).
    doc_wurzel = (repo_root or (R or {}).get("MAIN_ROOT")
                  or os.path.dirname(_SCRIPTS_DIR))
    doc_befunde, doc_geprueft = _choreo_docstring_befunde(
        doc_wurzel, docstring_files)
    befunde.extend(doc_befunde)

    if befunde:
        lines.append(f"Check 20 — Choreo-Anti-Drift (WORKFLOW_BUILD-Zeiger)   🟡 {len(befunde)} Befund(e):")
        lines.append("  | Träger | Befund | Typ |")
        for name, befund, typ in befunde:
            lines.append(f"  | {name} | {befund} | {typ} |")
            jb.append(_jb(20, "Choreo-Anti-Drift", typ, None, None, f"{name}: {befund}"))
        lines.append("  (W-CHOREO-3: Ablauf-Nacherzählung durch einen Zeiger auf "
                      "WORKFLOW_BUILD.md / SCRIPTS.md ersetzen.)")
    else:
        # W4b-4 T2: die Gruen-Zeile nennt WAS geprueft wurde, nicht nur wieviele.
        # Ein Waechter, der ueber eine leere Menge gruen meldet, ist derselbe
        # Fehler wie ein grundlos roter — deshalb stehen die Namen hier.
        lines.append(f"Check 20 — Choreo-Anti-Drift (WORKFLOW_BUILD-Zeiger)   🟢 keine Re-Kodierung "
                      f"in {len(doc_geprueft)} Modul-Docstring(s)")
        lines.append(f"  geprüft: "
                      f"{', '.join(os.path.basename(p) for p in doc_geprueft) or '—'}")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 21 — Vertrag↔Skript-Binder (SYS-NEUTRAL-SKILLS, W-SKILLS-6, KLBLATT §7):
# der eigentliche Anti-Drift zwischen den ZWEI neutralen Quellen — Vertrag
# (die Phasen-Dateien N01-N08 nennen `<skript>.py <subcommand>`) ↔ Skript (deklariert den
# Subcommand). STATISCHER Deklarations-Check (Codex-Nachschärfung 1): die fünf
# Kern-Skripte bauen ihren argparse-Parser lokal in main(), von außen gibt es
# KEINE subparsers.choices-Seam — also KEINE Laufzeit-Introspektion. Stattdessen:
# jedes `<skript>.py <sub>`-Paar aus den Skript-Zellen der Zustandstabellen
# extrahieren und per AST/Text prüfen, dass die Skript-Datei `add_parser("<sub>")`
# deklariert. Deckt Teil A (claim→publish) UND Teil B (Session-Kette) ab. READ-ONLY.
# Grün-erreichbar: nennt der Vertrag einen existierenden Subcommand + das Skript
# deklariert ihn, ist die Zelle 🟢 (kein toter Grün-Zustand).
#
# F1(c) — `session_briefing selftest`-Nachweis (Plan §5 (ii)) BEWUSST NICHT hier:
# ein Full-Selftest-Aufruf (subprocess) aus einem read-only Lint-Check heraus wäre
# ein Design-Smell — er bringt Laufzeit + Seiteneffekt-Risiko (Fixture-Roots, git)
# in einen Check, der laut Vertrag reiner Read auf Textdateien ist. Der Deklarations-
# Abgleich unten belegt statisch, dass jeder im Vertrag genannte Subcommand real
# per `add_parser` existiert — das ist der tragfähige, seiteneffektfreie Teil des
# Nachweises. Die Laufzeit-Grün-Prüfung von `session_briefing selftest` bleibt beim
# session_briefing-Selftest selbst (dort gehört sie hin), nicht in diesem Check.
# ---------------------------------------------------------------------------
# Skript-Datei-Zelle in inline-Backticks: `<name>.py <subcommand> …`. `.py:` (Zeilen-
# ref) + `.py`s (Genitiv) matchen NICHT (Word-Boundary/Whitespace nach .py Pflicht).
CHECK21_PAIR_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*\.py)\s+([a-z][a-z0-9-]*)")
CHECK21_INLINE_SPAN_RE = re.compile(r"`[^`\n]+`")

# F1(a) — Dead-Green-Riegel (Codex-Post): ein Vertrag ohne (genug) autoritative
# Paare ist KAPUTT, nicht „grün". Untergrenze 17 = lebender Bestand nach
# W-ABBAU-5c (#1339); jede weitere gestrichene Vertragszeile meldet wieder rot
# und braucht eine neue Messung im selben Commit. Die Pflicht-Anker-Paare
# entfielen mit dem Abbau des Wegs „alt": die vier Paare des alten Sitzungs-
# Programms mit W-ABBAU-4B (#1003), das letzte (Anmelden an der Sperrtafel) mit
# W-ABBAU-4D (#1004) — beide Skripte sind gelöscht.
CHECK21_MIN_PAIRS = 17


def _check21_extract_pairs(text):
    """`<skript>.py <sub>`-Paare NUR aus der Skript-Spalte (2. Spalte
    „Kettenglied/Skript") der WFB-Zustandstabellen (Teil A + Teil B). F1(b):
    eine Tabellenzeile gilt als autoritativ, wenn ihre Zustand-ID-Zelle (1. Spalte)
    ein `WFB-`-Token trägt — so werden Inline-Backticks aus Prosa/Beispielen oder
    aus anderen Spalten (Exit-Code-Zelle nennt teils weitere Skripte) NICHT als
    Paar gewertet. Header-/Trenn-Zeilen fallen mangels `WFB-` automatisch raus."""
    pairs = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")]
        # cells[0]="" (vor erstem |); cells[1]=Zustand-ID; cells[2]=Kettenglied/Skript
        if len(cells) < 4 or "WFB-" not in cells[1]:
            continue
        for span in CHECK21_INLINE_SPAN_RE.finditer(cells[2]):
            m = CHECK21_PAIR_RE.match(span.group(0))
            if m:
                pairs.append((m.group(1), m.group(2)))
    return sorted(set(pairs))


def _check21_schleifen_namen(tree):
    """Parser-Namen aus for-Schleifen über wörtliche Tupel/Listen lesen."""
    names = set()
    for loop in ast.walk(tree):
        if not isinstance(loop, ast.For) or not isinstance(loop.iter, (ast.Tuple, ast.List)):
            continue
        if isinstance(loop.target, ast.Name):
            targets = [(loop.target.id, None)]
        elif isinstance(loop.target, (ast.Tuple, ast.List)):
            targets = [(target.id, index) for index, target in enumerate(loop.target.elts)
                       if isinstance(target, ast.Name)]
        else:
            continue
        for variable, index in targets:
            # Nur unveränderte Schleifenbindungen sind statisch belegt. Auch
            # bedingtes Überschreiben, Löschen oder eine innere Schleife macht
            # den Literalwert als Beleg für add_parser(name) unbrauchbar.
            body_nodes = [node for statement in loop.body for node in ast.walk(statement)]
            # Ein Kontrollsprung kann die Registrierung für einzelne Werte
            # überspringen. Unbekannter Kontrollfluss ist kein Literal-Beleg.
            if any(isinstance(node, (ast.Break, ast.Continue, ast.Return,
                                     ast.Raise, ast.Yield, ast.YieldFrom))
                   for node in body_nodes):
                continue
            if any((isinstance(node, ast.Name) and node.id == variable
                    and isinstance(node.ctx, (ast.Store, ast.Del)))
                   or (isinstance(node, ast.arg) and node.arg == variable)
                   or (isinstance(node, (ast.MatchAs, ast.MatchStar))
                       and node.name == variable)
                   or (isinstance(node, ast.MatchMapping) and node.rest == variable)
                   or (isinstance(node, ast.alias)
                       and (node.asname == variable
                            or (node.asname is None
                                and node.name.split(".")[0] == variable)))
                   or (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                         ast.ClassDef, ast.ExceptHandler))
                       and node.name == variable)
                   for node in body_nodes):
                continue
            values = set()
            for item in loop.iter.elts:
                if index is not None:
                    if not isinstance(item, (ast.Tuple, ast.List)) or index >= len(item.elts):
                        continue
                    item = item.elts[index]
                if isinstance(item, ast.Constant) and isinstance(item.value, str):
                    values.add(item.value)
            for statement in loop.body:
                # Nicht in if/match/try, Funktionen oder Ausdrücke hinabsteigen:
                # dort kann add_parser nur für einen Teil der Werte laufen.
                if not isinstance(statement, (ast.Expr, ast.Assign, ast.AnnAssign)):
                    continue
                node = statement.value
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "add_parser"
                        and node.args and isinstance(node.args[0], ast.Name)
                        and node.args[0].id == variable):
                    names.update(values)
    return names


def _check21_add_parser_names(path):
    """Set aller add_parser("<sub>")-Deklarationen einer Skript-Datei. Primär AST
    (robust gegen mehrzeilige add_parser-Aufrufe), Text-Regex als Fallback bei
    Syntax-Fehler."""
    try:
        src = open(path, encoding="utf-8").read()
    except OSError:
        return None
    names = set()
    try:
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add_parser"
                    and node.args):
                a0 = node.args[0]
                if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                    names.add(a0.value)
        names.update(_check21_schleifen_namen(tree))
        return names
    except SyntaxError:
        for m in re.finditer(r"add_parser\(\s*['\"]([a-z][a-z0-9-]*)['\"]", src):
            names.add(m.group(1))
        return names


def _check21_resolve_script(main_root, script_name):
    """Skript-Datei auflösen: erst <main_root>/scripts/<name>, dann Repo-Root
    <main_root>/<name> (Root-Skripte). None wenn nirgends gefunden."""
    for cand in (f"{main_root}/scripts/{script_name}", f"{main_root}/{script_name}"):
        if os.path.isfile(cand):
            return cand
    return None


def check_21(R, _is_excluded):
    lines, jb = [], []
    wfb = R.get("WORKFLOW_BUILD")
    main_root = R.get("MAIN_ROOT")
    if isinstance(wfb, str):
        wfb = [wfb]
    wfb = [w for w in (wfb or []) if os.path.isfile(w)]
    if not wfb:
        lines.append("Check 21 — Vertrag↔Skript-Binder (WORKFLOW_BUILD)   ⚠ übersprungen — "
                     "Phasen-Dateien N01-N08 nicht gefunden")
        return lines, jb
    text = chr(10).join(open(w, encoding="utf-8").read() for w in wfb)
    wfb = "; ".join(wfb)  # datei-Feld der Befunde bleibt ein String
    # F1(b): Paare NUR aus der Skript-Spalte der WFB-Zustandstabellen (nicht aus
    # beliebigen Inline-Backticks irgendwo im Doc — Prosa/Beispiele/andere Spalten).
    pairs = _check21_extract_pairs(text)
    # F1(a) — Dead-Green-Riegel: leerer/formgebrochener Vertrag ist ein
    # STRUKTUR-Fehler (🔴), kein grünes „0 Paare deklariert".
    hard = []
    if len(pairs) < CHECK21_MIN_PAIRS:
        hard.append(
            f"nur {len(pairs)} Skript/Subcommand-Paar(e) aus den WFB-"
            f"Zustandstabellen geparst (erwartet ≥ {CHECK21_MIN_PAIRS}) — Vertrag "
            f"leer/entkernt oder Tabellen-Form gebrochen (nicht mehr an der "
            f"Skript-Spalte greifbar)")
    befunde = []
    parser_cache = {}
    geprueft = 0
    for script_name, sub in pairs:
        path = _check21_resolve_script(main_root, script_name)
        if not path:
            befunde.append((script_name, sub, "Skript-Datei nicht auffindbar (scripts/ + Root)",
                            "SKRIPT-FEHLT"))
            continue
        if path not in parser_cache:
            parser_cache[path] = _check21_add_parser_names(path)
        names = parser_cache[path]
        if names is None:
            befunde.append((script_name, sub, "Skript-Datei nicht lesbar", "IO-FEHLER"))
            continue
        geprueft += 1
        if sub not in names:
            befunde.append((script_name, sub,
                            f"Vertrag nennt Subcommand '{sub}', Skript deklariert ihn NICHT "
                            f"(kein add_parser)", "Vertrag↔Skript-Drift"))
    if hard:
        # 🔴: der Vertrag selbst ist kaputt (leer/entkernt) — härter als Drift.
        lines.append(f"Check 21 — Vertrag↔Skript-Binder (WORKFLOW_BUILD)   🔴 Vertrag "
                     f"strukturell defekt ({len(pairs)} Paar(e) geparst):")
        for h in hard:
            lines.append(f"  - {h}")
            jb.append(_jb(21, "Vertrag↔Skript-Binder", "Vertrag-Struktur-Defekt",
                          wfb, None, h, severity="🔴"))
        # Drift-Befunde (falls trotzdem Paare da) mit ausweisen, aber 🔴 dominiert.
        for scr, sub, befund, typ in befunde:
            lines.append(f"  | {scr} | {sub} | {befund} | {typ} |")
            jb.append(_jb(21, "Vertrag↔Skript-Binder", typ, wfb, None,
                          f"{scr} {sub}: {befund}"))
    elif befunde:
        lines.append(f"Check 21 — Vertrag↔Skript-Binder (WORKFLOW_BUILD)   🟡 {len(befunde)} Befund(e) "
                     f"von {len(pairs)} Skript/Subcommand-Paar(en):")
        lines.append("  | Skript | Subcommand | Befund | Typ |")
        for scr, sub, befund, typ in befunde:
            lines.append(f"  | {scr} | {sub} | {befund} | {typ} |")
            jb.append(_jb(21, "Vertrag↔Skript-Binder", typ, wfb, None, f"{scr} {sub}: {befund}"))
    else:
        lines.append(f"Check 21 — Vertrag↔Skript-Binder (WORKFLOW_BUILD)   🟢 alle {geprueft} "
                     f"Skript/Subcommand-Paar(e) deklariert (Teil A + Teil B; "
                     f"{len(pairs)} ≥ {CHECK21_MIN_PAIRS} Mindest-Paare)")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 22 — Park-Register-Wächter (W-NEU-ADAPTER-ZUSTAND-1, Maßstab §6.5).
#
# Wogegen er steht (der belegte Vorfall): Die Fähigkeit "einem laufenden
# Fremd-Lauf zusehen" war als "Ballast — bleibt im Legacy" eingestuft. Als das
# Legacy (`backend_adapter.py`) mit W-NEU-ARCHIV-1 archiviert wurde, war die
# Fähigkeit faktisch weg — und stand in KEINER Park-Tabelle, also fiel es
# niemandem auf. Eine Doc-Zeile allein hat das schon einmal nicht verhindert;
# darum liest das hier eine Maschine.
#
# Drei ERREICHBARE Zustände (Prüfer-Regel: ein Wächter, der nie grün werden
# kann, ist genauso falsch wie einer, der nie rot wird):
#   🔴  ein Eintrag mit Status `geparkt`, dessen Fundort nicht mehr existiert
#       (+ Dead-Green-Riegel: Register fehlt/entkernt/Form gebrochen)
#   🟡  eine im Archiv:README gelistete Archiv-Datei ohne Register-Eintrag
#   🟢  alle Einträge auflösbar
#
# Read-only. Keine Baupflicht: das Register ist eine Liste, kein Auftrag
# (P0 Scope-Control "Geparkt ≠ Baupflicht") — der Check prüft AUFFINDBARKEIT,
# nicht ob jemand den Punkt inzwischen gebaut hat.
# ---------------------------------------------------------------------------
PARK_STATUS_ERLAUBT = ("geparkt", "wiederaufgegriffen", "verworfen")
PARK_ID_RE = re.compile(r"^PARK-\d+$")
# Ein Backtick-Inhalt gilt nur dann als Fundort-PFAD, wenn er wie einer aussieht:
# mindestens ein "/", eine Datei-Endung, keine Leerzeichen. Damit zählen Prosa-
# Backticks (Feldnamen, Befehle, `start→status→collect`) NICHT als Pfad mit.
PARK_PFAD_RE = re.compile(r"^[A-Za-z0-9._\-/]+/[A-Za-z0-9._\-]+\.[A-Za-z0-9]+$")
CHECK22_MIN_EINTRAEGE = 3
"""Mindestzahl parsbarer Register-Zeilen, bevor der Check überhaupt urteilen darf.

Wert: 3 · Quelle: ⚠ BAUCH — bewusst weit unter dem Erstbestand (8 Zeilen).
Konsequenz zu klein: ein fast leergeräumtes Register gilt noch als Form-OK und
der Check meldet 🟢 auf nichts (Falsch-Grün). Zu groß: eine legitime Bereinigung
des Registers löst 🔴 aus, obwohl die Form intakt ist.
"""


def _check22_parse_register(text):
    """Die Register-Tabelle → Liste von dicts. Reine Funktion, kein IO."""
    eintraege = []
    for nr, roh in enumerate(text.splitlines(), 1):
        s = roh.strip()
        if not s.startswith("|"):
            continue
        zellen = [c.strip() for c in s.strip("|").split("|")]
        if len(zellen) < 6:
            continue
        pid = zellen[0].strip("* ")
        if not PARK_ID_RE.match(pid):
            continue
        status = zellen[4].strip("`* ").lower()
        pfade = [p for p in re.findall(r"`([^`]+)`", zellen[3])
                 if PARK_PFAD_RE.match(p)]
        eintraege.append({
            "id": pid, "zeile": nr, "faehigkeit": zellen[1][:120],
            "status": status, "pfade": pfade, "fundort_roh": zellen[3][:200],
        })
    return eintraege


def _check22_archiv_gelistet(readme_text, archiv_dir):
    """Dateinamen, die (a) real unter scripts-Archiv: liegen UND (b) im
    README dieses Ordners vorkommen. README selbst zählt nicht mit."""
    try:
        real = sorted(n for n in os.listdir(archiv_dir)
                      if os.path.isfile(os.path.join(archiv_dir, n))
                      and n.lower() != "readme.md")
    except OSError:
        return []
    return [n for n in real if n in readme_text]


def check_22(R, _is_excluded):
    lines, jb = [], []
    reg_pfad = R.get("PARK_REGISTER")
    main_root = (R.get("MAIN_ROOT") or "").replace("\\", "/").rstrip("/")
    kopf = "Check 22 — Park-Register-Wächter (geparkte Fähigkeiten auffindbar)"

    # --- Dead-Green-Riegel 1: das Register selbst muss es geben -------------
    if not reg_pfad or not os.path.isfile(reg_pfad):
        lines.append(f"{kopf}   🔴 Register nicht gefunden: {reg_pfad}")
        lines.append("  - Ohne Register ist jede geparkte Fähigkeit wieder unbeobachtet "
                     "(genau der Vorfall aus W-NEU-ADAPTER-ZUSTAND-1).")
        jb.append(_jb(22, "Park-Register-Wächter", "Register fehlt", reg_pfad, None,
                      "docs/referenz/REFERENZ_Park-Register.md existiert nicht — der Wächter "
                      "hat nichts zu prüfen", severity="🔴"))
        return lines, jb
    try:
        text = open(reg_pfad, encoding="utf-8").read()
    except OSError as exc:
        lines.append(f"{kopf}   🔴 Register nicht lesbar: {exc}")
        jb.append(_jb(22, "Park-Register-Wächter", "Register nicht lesbar", reg_pfad,
                      None, str(exc)[:200], severity="🔴"))
        return lines, jb

    eintraege = _check22_parse_register(text)
    hart = []
    if len(eintraege) < CHECK22_MIN_EINTRAEGE:
        hart.append(f"nur {len(eintraege)} Register-Zeile(n) geparst (erwartet ≥ "
                    f"{CHECK22_MIN_EINTRAEGE}) — Register entkernt oder Tabellen-Form "
                    f"gebrochen (ID-Spalte nicht mehr als PARK-NN greifbar)")
    for e in eintraege:
        if e["status"] not in PARK_STATUS_ERLAUBT:
            hart.append(f"{e['id']} (Zeile {e['zeile']}): Status {e['status']!r} ist "
                        f"keiner von {'/'.join(PARK_STATUS_ERLAUBT)}")
        if not e["pfade"]:
            hart.append(f"{e['id']} (Zeile {e['zeile']}): kein Fundort-Pfad in "
                        f"Backticks — nicht maschinell nachprüfbar "
                        f"(Spalte: {e['fundort_roh']!r})")

    # --- 🔴: geparkter Eintrag, dessen Fundort weg ist ----------------------
    tot = []
    for e in eintraege:
        if e["status"] != "geparkt":
            continue
        for p in e["pfade"]:
            if not os.path.exists(os.path.join(main_root, p)):
                tot.append((e, p))

    # --- 🟡: archivierte Datei ohne Register-Eintrag ------------------------
    gelb = []
    readme = R.get("ARCHIVE_README")
    archiv_dir = R.get("ARCHIVE_DIR")
    if readme and os.path.isfile(readme) and archiv_dir and os.path.isdir(archiv_dir):
        try:
            readme_text = open(readme, encoding="utf-8").read()
        except OSError:
            readme_text = ""
        alle_pfade = {p for e in eintraege for p in e["pfade"]}
        for name in _check22_archiv_gelistet(readme_text, archiv_dir):
            rel = f"scripts/{wurzeln.ARCHIV_ORDNER}/" + name
            if not any(p.endswith(rel) or p == rel for p in alle_pfade):
                gelb.append(name)

    if hart or tot:
        lines.append(f"{kopf}   🔴 {len(hart) + len(tot)} Blocker "
                     f"({len(eintraege)} Register-Zeile(n) geparst):")
        for h in hart:
            lines.append(f"  - Struktur: {h}")
            jb.append(_jb(22, "Park-Register-Wächter", "Register-Struktur-Defekt",
                          reg_pfad, None, h, severity="🔴"))
        for e, p in tot:
            beschreibung = (f"{e['id']} ist als 'geparkt' geführt, aber der Fundort "
                            f"'{p}' existiert nicht mehr — die Fähigkeit ist faktisch "
                            f"weg statt geparkt (Vorfall W-NEU-ADAPTER-ZUSTAND-1)")
            lines.append(f"  - Fundort weg: {e['id']} → {p}  ({e['faehigkeit']})")
            jb.append(_jb(22, "Park-Register-Wächter", "Fundort verschwunden",
                          reg_pfad, e["zeile"], beschreibung, severity="🔴"))
        for name in gelb:
            lines.append(f"  - (zusätzlich 🟡) archiviert ohne Register-Eintrag: {name}")
            jb.append(_jb(22, "Park-Register-Wächter", "Archiv-Datei ohne Register-Eintrag",
                          readme, None,
                          f"scripts/{wurzeln.ARCHIV_ORDNER}/{name} ist im {wurzeln.ARCHIV_ORDNER}/README gelistet, "
                          f"kommt aber in keinem Register-Eintrag als Fundort vor"))
    elif gelb:
        lines.append(f"{kopf}   🟡 {len(gelb)} archivierte Datei(en) ohne "
                     f"Register-Eintrag ({len(eintraege)} Register-Zeile(n) geparst):")
        for name in gelb:
            lines.append(f"  - scripts/{wurzeln.ARCHIV_ORDNER}/{name} — im {wurzeln.ARCHIV_ORDNER}/README gelistet, "
                         f"in keinem PARK-Eintrag als Fundort genannt")
            jb.append(_jb(22, "Park-Register-Wächter", "Archiv-Datei ohne Register-Eintrag",
                          readme, None,
                          f"scripts/{wurzeln.ARCHIV_ORDNER}/{name} ist im {wurzeln.ARCHIV_ORDNER}/README gelistet, "
                          f"kommt aber in keinem Register-Eintrag als Fundort vor"))
    else:
        geparkt = sum(1 for e in eintraege if e["status"] == "geparkt")
        pfade = sum(len(e["pfade"]) for e in eintraege)
        lines.append(f"{kopf}   🟢 {len(eintraege)} Eintrag/Einträge auflösbar "
                     f"({geparkt} geparkt, {pfade} Fundort-Pfade geprüft, "
                     f"Archiv-Ordner vollständig verbucht)")
    return lines, jb


# ---------------------------------------------------------------------------
# Check 23 (Doc-Transport-Vertrag ↔ Austritte) ist mit dem alten Transport
# entfallen (W-ABBAU-4A). Die Zaun-Maske bleibt hier stehen: Check 24 teilt sie.
# ---------------------------------------------------------------------------

# Eingezäunter Code-Block: ``` oder ~~~ (mindestens drei gleiche Zeichen), bis
# zu drei Leerzeichen eingerückt, optional mit Info-String (```python).
CHECK23_ZAUN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _check23_zaun_maske(text):
    """Je Zeile: liegt sie in einem eingezäunten Code-Block? → ``list[bool]``.

    Wozu: Markdown-Kontext. Eine Tabelle oder Überschrift IN einem Code-Zaun ist
    ein BEISPIEL, keine Aussage des Vertrags. Ohne diese Maske zählte eine
    Muster-Tabelle neben der echten mit, und wer die echte Belegtabelle in ein
    Beispiel umwandelt, verfälschte den Abgleich lautlos. Beide Zaun-Zeichen
    (``` und ~~~) und Zäune mit Info-String werden erkannt; die Zaun-Zeile selbst
    gilt als „drin" (sie ist ohnehin nie Tabellenzeile oder Überschrift).

    UNBEENDETER ZAUN — entschieden: er läuft bis zum DATEIENDE, alle folgenden
    Zeilen gelten als drin. Zwei Gründe. (1) So liest CommonMark: ein nicht
    geschlossener Zaun endet am Ende des umschließenden Blocks, hier also am
    Doc-Ende — der Check soll denselben Text sehen wie der Mensch im Renderer.
    (2) Fail-closed: verschluckt ein kaputter Zaun die echte Belegtabelle, fallen
    deren Zeilen aus der Zählung und der Check meldet LAUT 🔴 „Belegtabelle
    entkernt". Die Gegenentscheidung (unbeendeter Zaun = kein Zaun) wäre die
    stille: ein ``` vor der echten Tabelle machte sie im Renderer zum Beispiel,
    der Check zählte sie aber weiter als Zusage und bliebe grün.

    Schließen darf nur ein Zaun aus DEMSELBEN Zeichen, mindestens so lang wie
    der öffnende und ohne Info-String (CommonMark) — sonst ließe sich ein
    ```-Block mit einem ~~~ oder einem ```python beenden. Ein Backtick-Zaun mit
    Backticks im Info-String ist kein Zaun (CommonMark), sondern Inline-Code.
    """
    maske, offen = [], None
    for roh in text.splitlines():
        m = CHECK23_ZAUN_RE.match(roh)
        zaun = None
        if m:
            zeichen, laenge, info = m.group(1)[0], len(m.group(1)), m.group(2)
            if not (zeichen == "`" and "`" in info):
                zaun = (zeichen, laenge, info.strip())
        if offen is None:
            if zaun is None:
                maske.append(False)
            else:
                offen = (zaun[0], zaun[1])
                maske.append(True)
            continue
        maske.append(True)
        if (zaun is not None and zaun[0] == offen[0] and zaun[1] >= offen[1]
                and not zaun[2]):
            offen = None
    return maske


# ===========================================================================
# Checks 1-5 — aus dem inzwischen entfernten Skill-Body hierher gezogen
# (SYS-SKILL-SKRIPT-01 W2, Hans-Bau-Go 2026-08-16).
#
# Vorher standen diese fuenf als Prosa im SKILL.md und liefen "Router-
# orchestriert": das Modell las die Beschreibung und tat es von Hand. Damit
# waren sie weder testbar noch reproduzierbar, und die Skill-Prosa war eine
# zweite Fassung neben diesem Script. Jetzt faehrt --checks 1..23 aus einer Hand.
#
# EINE belegte Abweichung von der Skill-Prosa, bewusst und begruendet (Check 4 entfiel mit R6 #1980,
# als die Chronik regeln/STRATEGIE_HINWEISE.md aufgeloest wurde):
#
#  Check 3 stand im Skill als "CLAUDE.md Sektion ABSOLUTE FEEDBACK-REGELN
#      vs. regeln/". Diese Sektion existiert NICHT mehr (gemessen 2026-08-16:
#      CLAUDE.md enthaelt NULL regeln/-Verweise; die Substanz liegt seit
#      SYS-KERNEL-SCHLANK-01 im Kern, seit W-KERNUMBAU-4 AGENTS.md). Woertlich
#      gebaut praefte der Check eine leere Menge und meldete dauerhaft gruen —
#      genau der tote Gruen-Zustand, den feedback_pruefer_gruen_muss_erreichbar
#      _sein.md verbietet. Deshalb prueft Check 3 den Kern (AGENTS.md).
# ===========================================================================


_SCRIPTS_INDEX_UEBERSCHRIFT = re.compile(r"^## ([0-9]+[0-9a-z\-]*)")
_SCRIPTS_INDEX_ZEIGER = re.compile(r"(?:docs/tech/scripts/|scripts/)([A-Za-z0-9_.\-]+\.md)")


def pruefe_scripts_index(root):
    """Eingefrorener Skript-Katalog (W2-E1, #2304): jede `## `-Ueberschrift von
    `docs/tech/SCRIPTS.md` zeigt auf mindestens eine vorhandene Datei in `docs/tech/scripts/`.

    Rueckgabe: Liste der toten Zeiger als `(Ueberschrift-Nr, Datei)`; leer = gruen. Eine
    Ueberschrift ohne jeden Zeiger meldet `(Nr, "<kein Zeiger>")`. Ein neues Skript braucht keine
    Index-Zeile, nur seine Datei - Dateien ohne Ueberschrift werden nicht verlangt."""
    katalog = os.path.join(root, "docs", "tech", "SCRIPTS.md")
    teile = os.path.join(root, "docs", "tech", "scripts")
    with open(katalog, encoding="utf-8") as fh:
        zeilen = fh.read().splitlines()
    befunde, nr, zeiger = [], None, []

    def abschluss():
        if nr is None:
            return
        if not zeiger:
            befunde.append((nr, "<kein Zeiger>"))
        for name in zeiger:
            if not os.path.isfile(os.path.join(teile, name)):
                befunde.append((nr, name))

    for zeile in zeilen:
        treffer = _SCRIPTS_INDEX_UEBERSCHRIFT.match(zeile)
        if treffer:
            abschluss()
            nr, zeiger = treffer.group(1), []
        elif nr is not None:
            for m in _SCRIPTS_INDEX_ZEIGER.finditer(zeile):
                if m.group(1) not in zeiger:
                    zeiger.append(m.group(1))
    abschluss()
    return befunde


def check_2(R, _is_excluded=None):
    """MEMORY-Index vs. Dateien in regeln/ — Waisen und tote Index-Zeilen.

    KEIN Eigenbau: `scripts/regeln_index.py` faehrt diesen Abgleich bereits und
    kennt dabei die Frontmatter-Konvention aus dem MEMORY.md-Kopf (Dateien ohne
    Kopf behalten ihre Hand-Zeile, Vorlagen und Regelwerke gehoeren gar nicht in
    den Index). Eine zweite Implementierung war der erste Entwurf dieser Welle
    und produzierte prompt 9 Fehlalarme, weil sie die Konvention nicht kannte —
    Ein-Werkzeug-Prinzip, also wird gerufen statt nachgebaut.

    Root-Bindung (Audit-Auflage, angenommen): `regeln_index` verankert REGELN und
    INDEX beim Import fest an seine eigene Repo-Wurzel. Ein Lauf mit abweichendem
    `--main-root` (Tests, Fremd-Baum) haette sonst still den falschen Baum
    geprueft. Die zwei Modul-Konstanten werden deshalb fuer die Dauer des Checks
    auf `R["MAIN_ROOT"]` gesetzt und danach zurueckgestellt.

    Fail-closed (Audit-Auflage, angenommen): bricht `regeln_index` hart ab
    (`_fatal` -> SystemExit), ist das ein 🔴-BEFUND mit JSON-Eintrag, kein stilles
    "uebersprungen" — sonst bliebe der Gesamtlauf gruen, obwohl nichts geprueft
    wurde."""
    lines, jb = [], []
    kopf = "Check 2 — MEMORY-Index-vs-Files"
    try:
        if _SCRIPTS_DIR not in sys.path:
            sys.path.insert(0, _SCRIPTS_DIR)
        import regeln_index
    except Exception as e:
        lines.append(f"{kopf}                     🔴 regeln_index nicht ladbar: "
                     f"{type(e).__name__}: {e}")
        jb.append(_jb(2, "MEMORY-Index-vs-Files", "Pruefer-Ausfall", "scripts/regeln_index.py",
                      None, f"Modul nicht ladbar ({type(e).__name__}) — Check 2 hat NICHTS "
                            f"geprueft", severity="🔴"))
        return lines, jb

    from pathlib import Path
    alt_regeln, alt_index = regeln_index.REGELN, regeln_index.INDEX
    alt_tabelle, alt_wurzel = regeln_index.LOOKUP_TABELLE, regeln_index.REPO_ROOT
    regeln_index.REGELN = Path(R["RULES_ROOT"])
    regeln_index.INDEX = Path(R["RULES_ROOT"]) / "MEMORY.md"
    # Quellen, Lagen-Teil und Regelkarte gehoeren zum geprueften Baum, nie zum Repo des Prueflaufs.
    wurzel = Path(R["RULES_ROOT"]).parent
    regeln_index.LOOKUP_TABELLE = wurzel / "scripts" / "regeln_lookup.json"
    regeln_index.REPO_ROOT = wurzel
    try:
        regeln_index.stelle_erzeugnisse_bereit()
        _idx, fehlt_im_index, ohne_kopf, tote_zeile = regeln_index._sammeln()
        # W-RK-5 E1: dieselbe Suche (rekursiv unter regeln/) meldet auch doppelte Dateinamen.
        doppelte_namen = regeln_index._regel_dateien()[1]
    except regeln_index.ErzeugnisFehler as e:
        lines.append(f"{kopf}                     🔴 Erzeugnisse nicht herstellbar: {e}")
        jb.append(_jb(2, "MEMORY-Index-vs-Files", "Quelle-fehlt", "scripts/regeln_quellen/", None,
                      f"{e} — Check 2 hat NICHTS geprueft (fail-closed, kein stilles Gruen)",
                      severity="🔴"))
        return lines, jb
    except SystemExit as e:
        lines.append(f"{kopf}                     🔴 regeln_index bricht ab (Exit {e.code}) — "
                     f"nichts geprüft")
        jb.append(_jb(2, "MEMORY-Index-vs-Files", "Pruefer-Ausfall", "regeln/MEMORY.md", None,
                      f"regeln_index._sammeln() endete mit Exit {e.code} — Check 2 hat NICHTS "
                      f"geprueft (fail-closed, kein stilles Gruen)", severity="🔴"))
        return lines, jb
    except Exception as e:
        lines.append(f"{kopf}                     🔴 regeln_index-Fehler: {type(e).__name__}: {e}")
        jb.append(_jb(2, "MEMORY-Index-vs-Files", "Pruefer-Ausfall", "regeln/MEMORY.md", None,
                      f"{type(e).__name__}: {e} — Check 2 hat NICHTS geprueft", severity="🔴"))
        return lines, jb
    finally:
        regeln_index.REGELN, regeln_index.INDEX = alt_regeln, alt_index
        regeln_index.LOOKUP_TABELLE, regeln_index.REPO_ROOT = alt_tabelle, alt_wurzel

    n =len(fehlt_im_index) + len(tote_zeile) + len(doppelte_namen)
    if n:
        lines.append(f"{kopf}                     🟡 {n} Befund(e): "
                     f"{len(fehlt_im_index)} Datei(en) ohne Index-Zeile · "
                     f"{len(tote_zeile)} tote Index-Zeile(n) · "
                     f"{len(doppelte_namen)} doppelte(r) Dateiname(n)")
        for name in sorted(doppelte_namen):
            orte = ", ".join(p.as_posix() for p in doppelte_namen[name])
            lines.append(f"  | doppelter Dateiname | {name} | liegt in mehreren Ordnern: {orte} |")
            jb.append(_jb(2, "MEMORY-Index-vs-Files", "Doppelter-Dateiname", "regeln/" + name, None,
                          f"{name} kommt unter regeln/ mehrfach vor ({orte}); der reine Name "
                          f"ist mehrdeutig"))
        for eintrag in fehlt_im_index:
            name = eintrag[0] if isinstance(eintrag, (tuple, list)) else str(eintrag)
            lines.append(f"  | ohne Index-Zeile | {name} | Datei existiert, steht nicht im Index |")
            jb.append(_jb(2, "MEMORY-Index-vs-Files", "Fehlt-im-Index", "regeln/" + name, None,
                          f"{name} existiert, hat aber keine Zeile in MEMORY.md "
                          f"(Heilung: python scripts/regeln_index.py sync)"))
        for ziel in tote_zeile:
            lines.append(f"  | tote Index-Zeile | {ziel} | im Index gelistet, Datei fehlt |")
            jb.append(_jb(2, "MEMORY-Index-vs-Files", "Tote-Index-Zeile", "regeln/MEMORY.md", None,
                          f"Index nennt {ziel}, die Datei existiert nicht"))
    else:
        lines.append(f"{kopf}                     🟢 Index und Dateien deckungsgleich "
                     f"({len(ohne_kopf)} Datei(en) ohne Frontmatter-Kopf — "
                     f"Hand-Zeile, nicht ableitbar, kein Befund)")
    return lines, jb


# Verweis `regeln/<name>.md` oder `regeln/<ordner>/<name>.md` (W-RK-5: Regeln liegen in Lage-Ordnern).
_REGELN_REF_RE = re.compile(r"regeln/((?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.md)")
# Nennung eines Dateinamens ohne Pfad im Kern: `name.md` (Namensform, W-RK-5 Entwurf (b)).
_KERN_NAMENSFORM_RE = re.compile(r"`([A-Za-z0-9_.-]+\.md)`")
# Dateiendungen, in denen die Alt-Ort-Pruefung nach Verweisen sucht. Quelle: dieselbe Liste wie die
# Beispiel-Tests von W-RK-5 (Kern, Regeln, Rollen, Skripte, Tabellen, Tests), plus .js fuer das
# OpenCode-Plugin. Folge: andere Endungen (Bilder, Binaerdateien) werden nicht gelesen.
_ALT_ORT_ENDUNGEN = (".md", ".py", ".json", ".yaml", ".yml", ".txt", ".toml", ".ini", ".js")
_MD_LINK_RE = re.compile(r"\]\(\s*<?([^)\s>#]+)")


def _git_dateien_still(root):
    """Versionierte Dateien unter `root` oder None, wenn dort kein Git-Stand lesbar ist."""
    try:
        res = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "-z"], cwd=root,
                             capture_output=True, env=_git_umgebung())
    except OSError:
        return None
    if res.returncode != 0:
        return None
    return [p for p in res.stdout.decode("utf-8", errors="replace").split("\0") if p]


def _check3_alt_ort(R, regeln_index, dateien):
    """Alt-Ort-Pruefung (W-RK-5 E1): Befunde (datei, zeile, text) in der lebenden Zone.

    Befund, wenn dort `regeln/<name>.md` (flach) steht oder ein Markdown-Link auf diesen flachen
    Pfad zeigt und `<name>.md` nur in einem Unterordner existiert; ebenso eine Zeile im Verzeichnis
    oder in einem Wegweiser, die den Dateinamen ohne Ordner nennt (Archiv-Grabsteine ausgenommen).
    Tote Verweise ohne Zielort sind kein Befund (sonst nie gruen: 27 synthetische Beispiele)."""
    from pathlib import Path
    wurzel_regeln = Path(R["RULES_ROOT"])
    gefunden, _doppelt = regeln_index._regel_dateien(wurzel_regeln)
    im_ordner = {n: p.relative_to(wurzel_regeln).as_posix() for n, p in gefunden.items()
                 if p.parent != wurzel_regeln}
    befunde = []
    if not im_ordner:
        return befunde
    wurzel = R["MAIN_ROOT"]
    rules_rel = os.path.relpath(R["RULES_ROOT"], wurzel).replace("\\", "/")
    for rel in dateien:
        if not rel.endswith(_ALT_ORT_ENDUNGEN) or not regeln_index.in_lebender_zone(rel):
            continue
        try:
            with open(os.path.join(wurzel, rel), encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        if not any(n in text for n in im_ordner):
            continue
        ohne_pfad = rel == rules_rel + "/MEMORY.md" or rel.startswith(rules_rel + "/_wegweiser/")
        for nr, zeile in enumerate(text.splitlines(), 1):
            if not any(n in zeile for n in im_ordner):
                continue
            for m in _REGELN_REF_RE.finditer(zeile):
                if "/" not in m.group(1) and m.group(1) in im_ordner:
                    befunde.append((rel, nr, "nennt `regeln/%s`, die Datei liegt in `regeln/%s`"
                                    % (m.group(1), im_ordner[m.group(1)])))
            if rel.endswith(".md"):
                for m in _MD_LINK_RE.finditer(zeile):
                    ziel = m.group(1)
                    name = ziel.rsplit("/", 1)[-1]
                    if name in im_ordner and not ziel.startswith(("http:", "https:", "/")):
                        voll = os.path.normpath(os.path.join(os.path.dirname(rel), ziel)).replace("\\", "/")
                        if voll == rules_rel + "/" + name:
                            befunde.append((rel, nr, "Link auf den alten Ort `%s`, die Datei liegt in "
                                            "`regeln/%s`" % (ziel, im_ordner[name])))
            if ohne_pfad and not zeile.startswith("- *(archiviert"):
                for n in im_ordner:
                    if re.search(r"(?<![\w/-])" + re.escape(n), zeile):
                        befunde.append((rel, nr, "Zeile nennt `%s` ohne Ordner, die Datei liegt in "
                                        "`regeln/%s`" % (n, im_ordner[n])))
    return sorted(set(befunde))


def check_3(R, _is_excluded=None):
    """Regel-Verweise im Kern (AGENTS.md) vs. Dateien in regeln/ — plus Alt-Ort, Namensform, Links.

    Abweichung (1) im Kopf: prueft AGENTS.md (der Kern). W-RK-5 E1 ergaenzt drei Teile, die der
    Karten-Nachweis RK5-1 (`--checks 2,3`) mitliest:
    (a) Namensform: jede Nennung `name.md` ohne Schraegstrich in AGENTS.md muss als Dateiname im
        Repo vorkommen (der Kern nennt drei Regeln mit reinem Namen).
    (b) Alt-Ort: in der lebenden Zone zeigt nichts mehr auf `regeln/<name>.md` flach, wenn die Datei
        in einem Lage-Ordner liegt.
    (c) Dauer-Absicherung: kein toter relativer Markdown-Link in einer Datei unter `regeln/` (ohne
        `_archive`, `_wegweiser/`, `MEMORY.md`), ueber den Link-Leser aus `papier_umzug`; fehlt
        `markdown-it-py`, ist das ein Befund (nie still gruen)."""
    lines, jb = [], []
    kopf = "Check 3 — Regelverweise-vs-regeln/"
    quellen = [("AGENTS.md", R["AGENTS_MD"])]
    refs, namen, gelesen = {}, {}, []
    for label, path in quellen:
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            continue
        gelesen.append(label)
        for m in _REGELN_REF_RE.finditer(text):
            refs.setdefault(m.group(1), []).append(f"{label}:{_line_no(text, m.start())}")
        for m in _KERN_NAMENSFORM_RE.finditer(text):
            namen.setdefault(m.group(1), []).append(f"{label}:{_line_no(text, m.start())}")

    if not gelesen:
        lines.append(f"{kopf}                 ⚠ übersprungen — AGENTS.md nicht lesbar")
        return lines, jb

    tote = sorted(t for t in refs if not os.path.isfile(R["RULES_ROOT"] + "/" + t))
    if tote:
        lines.append(f"{kopf}                 🟡 {len(tote)} toter Verweis(e):")
        for t in tote:
            lines.append(f"  | {t} | genannt in {', '.join(refs[t])} | Datei fehlt in regeln/ |")
            jb.append(_jb(3, "Regelverweise-vs-regeln", "Toter-Verweis",
                          refs[t][0].split(":")[0], None,
                          f"{t} wird genannt ({', '.join(refs[t])}), existiert aber nicht in regeln/"))
    else:
        lines.append(f"{kopf}                 🟢 {len(refs)} Verweis(e) aus "
                     f"{' + '.join(gelesen)} zeigen auf vorhandene Dateien")

    # (a) bis (c) brauchen den Git-Stand (Dateiliste) und die eine Suche aus regeln_index.
    try:
        if _SCRIPTS_DIR not in sys.path:
            sys.path.insert(0, _SCRIPTS_DIR)
        import regeln_index
    except Exception as e:
        lines.append(f"  | Alt-Ort/Namensform/Links | ⚠ nicht geprüft: regeln_index nicht ladbar "
                     f"({type(e).__name__})")
        return lines, jb
    dateien = _git_dateien_still(R["MAIN_ROOT"])
    if dateien is None:
        lines.append("  | Alt-Ort/Namensform/Links | ⚠ nicht geprüft: kein Git-Stand unter "
                     f"{R['MAIN_ROOT']}")
        return lines, jb

    vorhanden = {p.rsplit("/", 1)[-1] for p in dateien}
    fehlende_namen = sorted(n for n in namen if n not in vorhanden)
    if fehlende_namen:
        lines.append(f"  | Namensform | 🟡 {len(fehlende_namen)} Nennung(en) `name.md` im Kern ohne "
                     f"Datei dieses Namens:")
        for n in fehlende_namen:
            lines.append(f"  | {n} | genannt in {', '.join(namen[n])} | kein versionierter Dateiname |")
            jb.append(_jb(3, "Regelverweise-vs-regeln", "Toter-Name", "AGENTS.md", None,
                          f"{n} wird im Kern genannt ({', '.join(namen[n])}), kein Dateiname im Repo"))
    else:
        lines.append(f"  | Namensform | 🟢 {len(namen)} Nennung(en) `name.md` im Kern zeigen auf "
                     f"vorhandene Dateinamen")

    try:
        alt_ort = _check3_alt_ort(R, regeln_index, dateien)
    except SystemExit as e:
        lines.append(f"  | Alt-Ort | 🔴 regeln_index bricht ab (Exit {e.code}) — nichts geprüft")
        jb.append(_jb(3, "Regelverweise-vs-regeln", "Pruefer-Ausfall", "regeln/", None,
                      f"Alt-Ort-Prüfung endete mit Exit {e.code} (fail-closed)", severity="🔴"))
        alt_ort = []
    if alt_ort:
        lines.append(f"  | Alt-Ort | 🟡 {len(alt_ort)} Stelle(n) in der lebenden Zone zeigen auf den "
                     f"alten Ort:")
        for datei, zeile, was in alt_ort:
            lines.append(f"  | {datei}:{zeile} | {was} |")
            jb.append(_jb(3, "Regelverweise-vs-regeln", "Alt-Ort", datei, zeile, was))
    else:
        lines.append("  | Alt-Ort | 🟢 0 Stelle(n) in der lebenden Zone zeigen auf den alten Ort")

    # (c) Dauer-Absicherung: tote relative Links in Dateien unter regeln/.
    try:
        import papier_umzug
        rules_rel = os.path.relpath(R["RULES_ROOT"], R["MAIN_ROOT"]).replace("\\", "/")
        eigene = [p for p in dateien if p.startswith(rules_rel + "/") and p.endswith(".md")
                  and f"/{wurzeln.ARCHIV_ORDNER}/" not in p and "/_wegweiser/" not in p
                  and p != rules_rel + "/MEMORY.md"]
        tote_links = []
        for rel in eigene:
            with open(os.path.join(R["MAIN_ROOT"], rel), encoding="utf-8") as f:
                text = f.read()
            for zeile, roh in papier_umzug._link_ziele(rel, text):
                pfad = papier_umzug._ziel_pfad(roh)
                if pfad is None:
                    continue
                ziel = os.path.normpath(os.path.join(os.path.dirname(rel), pfad)).replace("\\", "/")
                if not os.path.exists(os.path.join(R["MAIN_ROOT"], ziel)):
                    tote_links.append((rel, zeile, roh))
    except ImportError as e:
        lines.append(f"  | tote Links unter regeln/ | 🔴 Parser fehlt: papier_umzug nicht ladbar ({e})")
        jb.append(_jb(3, "Regelverweise-vs-regeln", "Pruefer-Ausfall", "regeln/", None,
                      f"Parser fehlt: {e} (fail-closed)", severity="🔴"))
        return lines, jb
    except Exception as e:
        # `papier_umzug.Abbruch` (markdown-it-py fehlt) und Lesefehler: nie still gruen.
        lines.append(f"  | tote Links unter regeln/ | 🔴 Parser fehlt oder Datei nicht lesbar: {e}")
        jb.append(_jb(3, "Regelverweise-vs-regeln", "Pruefer-Ausfall", "regeln/", None,
                      f"Parser fehlt: {e} — Dauer-Prüfung 'kein toter Link unter regeln/' hat NICHTS "
                      f"geprüft (fail-closed)", severity="🔴"))
        return lines, jb
    if tote_links:
        lines.append(f"  | tote Links unter regeln/ | 🟡 {len(tote_links)} toter relativer Link(s):")
        for datei, zeile, roh in tote_links:
            lines.append(f"  | {datei}:{zeile} | {roh} | Ziel existiert nicht |")
            jb.append(_jb(3, "Regelverweise-vs-regeln", "Toter-Link", datei, zeile,
                          f"relativer Link {roh} zeigt auf keinen vorhandenen Pfad"))
    else:
        lines.append(f"  | tote Links unter regeln/ | 🟢 0 tote relative Link(s) in {len(eigene)} Datei(en)")
    return lines, jb


CHECK5_LOADER_STELLEN = (
    ("regie_agent.py", re.compile(r"^\s*PERSONA_FILE\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE)),
    ("regie_sidebar_stream.py",
     re.compile(r"^\s*_REGIE_PERSONA_FILE\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE)),
    ("crew_persona_loader.py",
     re.compile(r"['\"][a-z_]+['\"]\s*:\s*['\"]([A-Za-z0-9_./-]+\.md)['\"]")),
    ("cutter.py", re.compile(r"^\s*[A-Z_]*PERSONA[A-Z_]*\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE)),
    ("config/pipelines.yaml", re.compile(r"(prompts/[A-Za-z0-9_./-]+\.md)")),
)
_AKTIV_MD_FILE_RE = re.compile(r"`(?:prompts/)?([A-Za-z0-9_./-]+\.md)`")
_MOD_SOURCE_RE = re.compile(r"^source_persona_file:\s*(\S+)", flags=re.MULTILINE)


def _check5_baukasten_quellen(main_root):
    """Basenames, die als Routing-Schluessel in den Baukasten aufloesen.

    `utils.load_persona` sucht die Mod-Konfig, deren `source_persona_file` dem
    Basename entspricht, und setzt die Persona aus Bloecken zusammen; die
    Monolith-Datei muss dafuer NICHT existieren. Ohne diese Aufloesung meldete
    Check 5 den Regie-Lader dauerhaft 🔴, obwohl `prompts/AKTIV.md` den Wert
    selbst als "Routing-Schluessel" fuehrt (gemessen 2026-08-16) — ein toter
    Rot-Zustand, der nie gruen werden kann."""
    out = set()
    for cfg in glob.glob(main_root + "/prompts/blocks/*/_mod_config*.yaml"):
        try:
            text = open(cfg, encoding="utf-8").read()
        except OSError:
            continue
        m = _MOD_SOURCE_RE.search(text)
        if m:
            out.add(os.path.basename(m.group(1).strip()))
    return out


def check_5(R, _is_excluded=None):
    """Drei-Wege-Abgleich prompts/AKTIV.md: Lader-Konstanten ↔ Index ↔ Dateisystem.

    Gemeldet wird nur der harte Fall: ein Lader zeigt auf eine Datei, die es
    nicht gibt (🔴 Absturz-Risiko), bzw. AKTIV.md nennt eine Datei als aktiv, die
    in prompts-Archiv: liegt (🟡). Der weiche Fall "Lader und Index nennen
    verschiedene Versionen" bleibt aussen vor — AKTIV.md fuehrt Baukasten-Pfade
    als Prosa, ein strenger Textvergleich waere hier Cry-Wolf."""
    lines, jb = [], []
    kopf = "Check 5 — prompts/AKTIV.md-Drei-Wege"
    prompts_dir = R["MAIN_ROOT"] + "/prompts"
    aktiv_md = prompts_dir + "/AKTIV.md"
    if not os.path.isfile(aktiv_md):
        lines.append(f"{kopf}             ⚠ übersprungen — {aktiv_md} fehlt")
        return lines, jb

    baukasten = _check5_baukasten_quellen(R["MAIN_ROOT"])
    befunde = []
    for rel, pattern in CHECK5_LOADER_STELLEN:
        path = R["MAIN_ROOT"] + "/" + rel
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            continue
        for m in pattern.finditer(text):
            ziel = m.group(1).strip()
            if not ziel.endswith(".md"):
                continue
            kandidat = ziel if ziel.startswith("prompts/") else "prompts/" + ziel
            if os.path.isfile(R["MAIN_ROOT"] + "/" + kandidat):
                continue
            if os.path.basename(ziel) in baukasten:
                continue  # Routing-Schluessel, loest ueber die Mod-Konfig auf
            befunde.append(("🔴", "Loader-Filesystem-Drift", rel,
                            f"Lader zeigt auf {kandidat} — weder Datei noch Baukasten-Konfig"))

    # NUR die Index-Tabelle zaehlt als "aktiv gelistet" — AKTIV.md fuehrt daneben
    # reichlich Chronik-Prosa ("Produzent_v9.md liegt in _archive"). Der erste
    # Entwurf las jede Backtick-Nennung und meldete 34 Fehlalarme (gemessen
    # 2026-08-16); die Datei sagt selbst: "diese Index-Tabelle unten ist die
    # Wahrheit der aktiven Files".
    aktiv_text = open(aktiv_md, encoding="utf-8").read()
    genannt = set()
    for raw in aktiv_text.splitlines():
        s = raw.strip()
        if not TABLE_LINE_RE.match(s):
            continue
        zellen = [c.strip() for c in s.strip("|").split("|")]
        if len(zellen) < 2 or _is_table_header_row(zellen) or SEPARATOR_RE.match(s):
            continue
        for m in _AKTIV_MD_FILE_RE.finditer(zellen[1]):   # Spalte "Datei"
            genannt.add(m.group(1))
    for name in sorted(genannt):
        rel = name if name.startswith("prompts/") else "prompts/" + name
        if os.path.isfile(R["MAIN_ROOT"] + "/" + rel):
            continue
        if os.path.isfile(prompts_dir + f"/{wurzeln.ARCHIV_ORDNER}/" + os.path.basename(name)):
            befunde.append(("🟡", "AKTIV-Filesystem-Drift", "prompts/AKTIV.md",
                            f"{name} als aktiv gelistet, liegt aber in prompts/{wurzeln.ARCHIV_ORDNER}/"))

    if befunde:
        rot = sum(1 for b in befunde if b[0] == "🔴")
        amp = "🔴" if rot else "🟡"
        lines.append(f"{kopf}             {amp} {len(befunde)} Befund(e) ({rot} × 🔴):")
        for sev, typ, ort, txt in befunde:
            lines.append(f"  | {sev} | {typ} | {ort} | {txt} |")
            jb.append(_jb(5, "prompts-AKTIV-Drei-Wege", typ, ort, None, txt, severity=sev))
    else:
        lines.append(f"{kopf}             🟢 Lader, Index und Dateisystem deckungsgleich "
                     f"({len(genannt)} Index-Zeile(n) + {len(baukasten)} Baukasten-Schlüssel geprüft)")
    return lines, jb


# ===========================================================================
# Check 24 — Ziel-Abnahme (Kern steht) — SYS-BETRIEBSBELEG-01
# W-BETRIEBSBELEG-E2-LEICHT (Bau-Go Hans 2026-09-24).
#
# Sind in einem Bauplan alle `muss`-Etappen ✅ („Kern steht"), ist die
# Ziel-Abnahme fällig: genau eine Zeile `**Ziel-Abnahme:** <wert> · nach ✅ <n>
# · Beleg: …`. Der Check MELDET nur (immer 🟡, Strenge-Vertrag) und prüft den
# Beleg NICHT inhaltlich. Jeden Plan wertet er aus (seit E2b ohne Überspring-Satz). Ein Plan, dessen Zustand nicht
# bestimmbar ist, wird ausdrücklich „nicht auswertbar" gemeldet — nie still grün.
#
# Tabellen-Regel (Router-Entscheid 2026-09-24, falsch-grün schlimmer als
# unlesbar; Referenz-Zählung plan/_runtime/W-BELEG-E2-LEICHT-1_zaehlung.py):
#  Wellen-Tabelle = Tabelle außerhalb Code-Block, deren Kopf die Zellen exakt
#  `notwendigkeit` UND `status` trägt (Markup * und ` entfernt, klein), gefolgt
#  von einer Trennzeile. (1) Die ERSTE Wellen-Tabelle entscheidet die
#  Auswertbarkeit (Klassen a/b/c). (2) „Kern steht" verlangt, dass jede gültige
#  `muss`-Zeile in ALLEN Wellen-Tabellen ✅ ist; ungültige Zeilen späterer
#  Tabellen werden dafür ignoriert und als Zahl gemeldet (nie still).
# Klassen „nicht auswertbar": a keine Wellen-Tabelle · b Zeile außerhalb
#  Vokabular/Marker · c keine `muss`-Zeile · d entfällt (ein offenes `muss`
#  irgendwo hält den Kern offen) · e mehr als eine / unlesbare Ziel-Abnahme-Zeile.
#
# W4-E1/E2 (SYS-ZIELFADEN-01, W-ZIELFADEN-W4-BAU-1): Zwei Mahnungen laufen für
#  JEDEN Plan AUSSERHALB des Kern-steht-Gates — sie brauchen nur die Ziel-Karte
#  und die Ziel-Abnahme-Zeile, keine lesbare Wellen-Tabelle:
#   E1 `Prüftermin-überschritten` — Prüftermin der Ziel-Karte (spätestes
#      ISO-Datum der Zelle) ist vorbei und nichts ist abgelesen (keine Zeile,
#      `offen`, mehrere/unlesbare Zeilen, `nicht erhoben` ohne `Grund:`).
#      Prüftermin-Zeile ohne ISO-Datum → EIN Sammelbefund `Prüftermin-ohne-Datum`.
#   E2 `verfehlt-ohne-Hans-Entscheid` — genau eine lesbare Ziel-Abnahme-Zeile
#      `nein`/`teilweise` ohne `Hans-Entscheid: nachbessern|zurückbauen` in
#      derselben Zeile (nur VOR einem `←`: die Vorlagen-Erläuterung dahinter wird
#      in Pläne mitkopiert und ist kein Entscheid).
#  Beide bleiben 🟡 (Strenge-Vertrag, Exit unverändert).
# ===========================================================================

C24_NAME = "Ziel-Abnahme"
C24_KOPF = "Check 24 — Ziel-Abnahme (Kern steht)"
# Code-Zäune: derselbe Helfer wie Check 23 (_check23_zaun_maske — ``` UND ~~~,
# schließt nur gleiche Zaunart mit Länge ≥ öffnende, unbeendet = bis Dateiende).
# Notwendigkeit-Vokabular (Vorlage regeln/vorlage_bauplan_header.md + AGENTS.md);
# `—` (em-dash) ist gültig, zählt aber nie zum Kern.
C24_NOTW_OK = frozenset({"muss", "soll", "kann", "—"})
# Status-Marker (Quelle bauplan_lookup.BAUPLAN_STATUS_MARKER): ✅ 🔜 📋 ⏸ 🔶 ⭕
C24_STATUS_MARKER = BAUPLAN_STATUS_MARKER
C24_ZIEL_ZEILE_RE = re.compile(r"^\s*\*\*Ziel-Abnahme:\*\*", re.IGNORECASE)
# Werte der Ablage-Zeile (Bauplan Ebene B „Ablage-Zeile"). Der Wert ist das
# erste Segment bis zum Trenner ` · ` (Vorlage) bzw. ` — ` (Vorlagen-Erläuterung
# nach `offen`) oder Zeilenende und muss EXAKT einer dieser sein (Audit R1 #2).
C24_WERTE = frozenset({"ja", "teilweise", "nein", "offen", "nicht erhoben"})
C24_WERT_TRENNER_RE = re.compile(r"\s+[·—]\s+")
C24_NACH_RE = re.compile(r"nach\s*✅️?\s*(\d+)", re.IGNORECASE)
C24_BELEG_RE = re.compile(r"Beleg:\s*(.*)$", re.IGNORECASE)
C24_GRUND_RE = re.compile(r"Grund:\s*(.*)$", re.IGNORECASE)
C24_KLASSEN = {
    "a": "keine Tabelle mit notwendigkeit+Status",
    "b": "Zeile außerhalb Vokabular/Marker",
    "c": "keine muss-Zeile",
    "d": "entfällt (Widerspruch zwischen Tabellen kann nicht grün machen)",
    "e": "mehr als eine / unlesbare Ziel-Abnahme-Zeile",
}
# W4-E1/E2: Prüftermin-Zeile der Ziel-Karte + Hans-Entscheid in derselben Zeile.
C24_PRUEFTERMIN_ZEILE_RE = re.compile(
    r"^\|\s*\*\*Prüftermin\*\*\s*\|([^|]*)\|", re.MULTILINE)
C24_ISO_DATUM_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
C24_HANS_ENTSCHEID_RE = re.compile(
    r"Hans-Entscheid:\s*(?:nachbessern|zur(?:ü|ue)ckbauen)", re.IGNORECASE)
# Die Vorlagen-Erläuterung hinter `←` wird in Pläne mitkopiert (Router-Entscheid):
# was dahinter steht, zählt bei E2 nicht als Entscheid.
C24_PFEIL = "←"


def _c24_zellen(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _c24_markup_weg(cell):
    return cell.replace("*", "").replace("`", "").strip().lower()


def _c24_marker(cell):
    """Das Marker-Symbol, mit dem die Status-Zelle beginnt (VS16 toleriert), sonst
    None. GENAU ein Marker (Audit R1 #3): steht irgendwo in der Zelle ein zweiter
    (`✅ 🔜`, `✅✅`), ist der Zustand nicht eindeutig → None (Zeile ungültig)."""
    c = _c24_markup_weg(cell).replace("️", "")
    for m in C24_STATUS_MARKER:
        if c.startswith(m):
            rest = c[len(m):]
            if any(k in rest for k in C24_STATUS_MARKER):
                return None
            return m
    return None


def _c24_tabellen(text):
    """Alle Wellen-Tabellen in Dateireihenfolge: Liste von Zeilen-Listen,
    Zeile = (zeilennr, notw_zelle, status_zelle). Nur außerhalb Code-Zaun."""
    lines = text.splitlines()
    im_zaun = _check23_zaun_maske(text)
    tabellen = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if im_zaun[i] or not TABLE_LINE_RE.match(line):
            i += 1
            continue
        kopf = [_c24_markup_weg(c) for c in _c24_zellen(line)]
        notw_idx = next((k for k, c in enumerate(kopf) if c == "notwendigkeit"), None)
        stat_idx = next((k for k, c in enumerate(kopf) if c == "status"), None)
        welle_idx = next((k for k, c in enumerate(kopf) if c == "welle"), None)
        if notw_idx is None or stat_idx is None or i + 1 >= n:
            i += 1
            continue
        trenn = lines[i + 1]
        if im_zaun[i + 1] or not (SEPARATOR_RE.match(trenn) and "-" in trenn):
            i += 1
            continue
        zeilen = []
        j = i + 2
        while j < n:
            r = lines[j]
            if im_zaun[j] or not TABLE_LINE_RE.match(r):
                break
            if SEPARATOR_RE.match(r) and "-" in r:
                j += 1
                continue
            rc = _c24_zellen(r)
            if welle_idx is not None and welle_idx < len(rc) and rc[welle_idx].lstrip("* `").startswith("↳"):
                j += 1
                continue
            if len(rc) > max(notw_idx, stat_idx):
                zeilen.append((j + 1, rc[notw_idx], rc[stat_idx]))
            else:
                # Zu kurze Zeile (Audit R1 #1): nie still verwerfen — notw=None
                # markiert sie ungültig (erste Tabelle → b, später → ignoriert).
                zeilen.append((j + 1, None,
                               f"zu wenig Zellen ({len(rc)}, Kopf verlangt "
                               f"≥ {max(notw_idx, stat_idx) + 1})"))
            j += 1
        tabellen.append(zeilen)
        i = j
    return tabellen


def _c24_ziel_zeilen(text):
    """Alle `**Ziel-Abnahme:**`-Zeilen außerhalb Code-Zaun: [(zeilennr, rest)]."""
    im_zaun = _check23_zaun_maske(text)
    treffer = []
    for nr, z in enumerate(text.splitlines(), start=1):
        if im_zaun[nr - 1]:
            continue
        m = C24_ZIEL_ZEILE_RE.match(z)
        if m:
            treffer.append((nr, z[m.end():]))
    return treffer


def _c24_ziel_parse(rest):
    """Ablage-Zeile → dict(wert, nach, beleg, grund) oder None (unlesbar)."""
    sauber = rest.replace("*", "").replace("`", "").strip()
    wert = C24_WERT_TRENNER_RE.split(sauber, maxsplit=1)[0].strip().lower()
    if wert not in C24_WERTE:
        return None
    nach = C24_NACH_RE.search(sauber)
    beleg = C24_BELEG_RE.search(sauber)
    grund = C24_GRUND_RE.search(sauber)

    def _inhalt(mt):
        if not mt:
            return ""
        return mt.group(1).strip().strip("—–-…·").strip()

    return {"wert": wert,
            "nach": int(nach.group(1)) if nach else None,
            "beleg": _inhalt(beleg),
            "grund": _inhalt(grund)}


def c24_bewerte(text):
    """Einstufung EINES Bauplans (rein, ohne Datei-I/O).

    Rückgabe-dict: zustand ∈ {kern-steht, kern-offen, nicht-auswertbar};
    klasse (a–e, nur bei nicht-auswertbar) + detail; muss_gesamt/muss_gruen;
    haken (✅-Zeilen über alle gültigen Wellen-Zeilen); ignoriert (ungültige
    Zeilen späterer Tabellen); ziel (geparste Ablage-Zeile oder None) + ziel_zeile.
    """
    out = {"zustand": "nicht-auswertbar", "klasse": None, "detail": "",
           "muss_gesamt": 0, "muss_gruen": 0, "haken": 0, "ignoriert": 0,
           "ziel": None, "ziel_zeile": None}
    tabellen = _c24_tabellen(text)
    if not tabellen or not tabellen[0]:
        out["klasse"] = "a"
        return out
    muss_gesamt = muss_gruen = haken = 0
    # (1) Erste Wellen-Tabelle entscheidet die Auswertbarkeit (a/b/c).
    for nr, notw_zelle, stat_zelle in tabellen[0]:
        if notw_zelle is None:
            out["klasse"] = "b"
            out["detail"] = stat_zelle
            out["erste_zeile"] = nr
            return out
        notw = _c24_markup_weg(notw_zelle)
        marker = _c24_marker(stat_zelle)
        if notw not in C24_NOTW_OK or marker is None:
            out["klasse"] = "b"
            out["detail"] = f"notwendigkeit „{notw_zelle}“ · Status „{stat_zelle}“"
            out["erste_zeile"] = nr
            return out
        if marker == "✅":
            haken += 1
        if notw == "muss":
            muss_gesamt += 1
            if marker == "✅":
                muss_gruen += 1
    if muss_gesamt == 0:
        out["klasse"] = "c"
        return out
    ziel_zeilen = _c24_ziel_zeilen(text)
    if len(ziel_zeilen) > 1:
        out["klasse"] = "e"
        out["detail"] = ("mehrere Ziel-Abnahme-Zeilen (Zeilen "
                         + ", ".join(str(nr) for nr, _ in ziel_zeilen) + ")")
        return out
    ziel = None
    if ziel_zeilen:
        nr, rest = ziel_zeilen[0]
        ziel = _c24_ziel_parse(rest)
        if ziel is None:
            out["klasse"] = "e"
            out["detail"] = (f"Zeile {nr}: Ziel-Abnahme-Wert unlesbar „{rest.strip()[:80]}“ "
                             f"(erlaubt: ja · teilweise · nein · offen · nicht erhoben)")
            return out
        out["ziel_zeile"] = nr
    # (2) Spätere Wellen-Tabellen: jede gültige muss-Zeile zählt für den Kern.
    ignoriert = 0
    for zeilen in tabellen[1:]:
        for _nr, notw_zelle, stat_zelle in zeilen:
            if notw_zelle is None:
                ignoriert += 1
                continue
            notw = _c24_markup_weg(notw_zelle)
            marker = _c24_marker(stat_zelle)
            if notw not in C24_NOTW_OK or marker is None:
                ignoriert += 1
                continue
            if marker == "✅":
                haken += 1
            if notw == "muss":
                muss_gesamt += 1
                if marker == "✅":
                    muss_gruen += 1
    out.update({"muss_gesamt": muss_gesamt, "muss_gruen": muss_gruen,
                "haken": haken, "ignoriert": ignoriert, "ziel": ziel,
                "zustand": "kern-steht" if muss_gruen == muss_gesamt else "kern-offen"})
    return out


def c24_plan_befunde(bewertung):
    """Befund-Typen für einen Plan mit stehendem Kern: [(befund_typ, text)].
    Leer bei kern-offen / nicht-auswertbar / gültiger Abnahme / F1-Quittung."""
    if bewertung["zustand"] != "kern-steht":
        return []
    ziel = bewertung["ziel"]
    haken = bewertung["haken"]
    if ziel is None:
        return [("Ziel-Abnahme-fehlt",
                 f"Kern steht ({bewertung['muss_gruen']}/{bewertung['muss_gesamt']} muss ✅), "
                 f"keine `**Ziel-Abnahme:**`-Zeile")]
    wert = ziel["wert"]
    if wert == "offen":
        return [("Ziel-Abnahme-fehlt",
                 f"Kern steht ({bewertung['muss_gruen']}/{bewertung['muss_gesamt']} muss ✅), "
                 f"Ziel-Abnahme noch `offen`")]
    if wert == "nicht erhoben":
        if ziel["grund"]:
            return []   # F1-Quittung: ehrlicher Zustand, kein Mahn-Befund
        return [("Ziel-Abnahme-ohne-Beleg", "Wert `nicht erhoben` ohne `Grund:`")]
    befunde = []
    if not ziel["beleg"]:
        befunde.append(("Ziel-Abnahme-ohne-Beleg", f"Wert `{wert}`, `Beleg:` fehlt oder leer"))
    if ziel["nach"] is None:
        befunde.append(("Ziel-Abnahme-veraltet",
                        f"Wert `{wert}` ohne `nach ✅ <n>` — heute {haken} ✅"))
    elif ziel["nach"] != haken:
        befunde.append(("Ziel-Abnahme-veraltet",
                        f"abgenommen nach ✅ {ziel['nach']}, heute {haken} ✅ — neu abnehmen"))
    return befunde


def _c24_ohne_zaun(text):
    """Text mit geleerten Code-Zaun-Zeilen (``` UND ~~~, Check-23-Maske).
    Der Ziel-Karten-Leser in gate_vorflug kennt nur ```; dieselbe Zaun-Lesart
    wie `_c24_ziel_zeilen` gilt aber für den ganzen Check (nie zweite Erkennung)."""
    roh = text or ""
    im_zaun = _check23_zaun_maske(roh)
    return "\n".join("" if drin else z
                     for z, drin in zip(roh.splitlines(), im_zaun))


def _c24_iso_datum(roh):
    """Ein ISO-Datum `JJJJ-MM-TT` oder None (kein gültiger Kalendertag)."""
    try:
        return datetime.strptime(roh, "%Y-%m-%d").date()
    except ValueError:
        return None


def _c24_heute(heute):
    """`heute` als date: date/datetime/null (heute) oder ISO-Text."""
    if heute is None:
        return date.today()
    if isinstance(heute, datetime):
        return heute.date()
    if isinstance(heute, date):
        return heute
    return datetime.strptime(str(heute).strip(), "%Y-%m-%d").date()


def c24_prueftermin(text):
    """Prüftermin der Ziel-Karte (W4-E1), rein — ohne Datei-I/O.

    None = kein Prüftermin zu prüfen: keine Ziel-Karte, Stufe-klein-Zeile oder
    keine `| **Prüftermin** |`-Zeile (kein Befund, Spec E1).
    dict(roh=Zellentext, datum=date|None): datum=None = Zeile da, aber kein
    gültiges ISO-Datum → Sammelbefund `Prüftermin-ohne-Datum`.
    Maßgeblich ist das SPÄTESTE Datum der Zelle (frühere sind z. B. Entscheid-
    Daten — Praxisbeleg P1, Plan-Entscheidung 7).
    """
    import gate_vorflug
    sauber = gate_vorflug._text_ohne_code_fences(_c24_ohne_zaun(text))
    block = gate_vorflug._ziel_karte_block(sauber)
    if block is None:
        return None
    # Schreib-Hinweise im HTML-Kommentar sind keine Stufe-klein-Zeile
    # (gleiche Lesart wie gate_vorflug.zielfaden_defekte).
    block = gate_vorflug._HTML_KOMMENTAR_RE.sub("", block)
    if gate_vorflug._STUFE_KLEIN_RE.search(block):
        return None
    m = C24_PRUEFTERMIN_ZEILE_RE.search(block)
    if m is None:
        return None
    roh = m.group(1).strip()
    daten = [d for d in (_c24_iso_datum(x.group(0))
                         for x in C24_ISO_DATUM_RE.finditer(roh)) if d]
    return {"roh": roh, "datum": max(daten) if daten else None}


def c24_termin_befund(text, heute=None):
    """W4-E1: `Prüftermin-überschritten` oder None.

    Befund genau dann, wenn der Prüftermin vorbei ist (am Termin selbst noch
    nicht) UND nichts abgelesen ist: keine Ziel-Abnahme-Zeile, Wert `offen`,
    mehrere oder unlesbare Zeilen, `nicht erhoben` ohne `Grund:`. Kein Befund
    bei `ja`/`teilweise`/`nein` und bei `nicht erhoben` mit Grund.
    """
    pt = c24_prueftermin(text)
    if pt is None or pt["datum"] is None:
        return None
    if _c24_heute(heute) <= pt["datum"]:
        return None
    termin = pt["datum"].isoformat()
    ziel_zeilen = _c24_ziel_zeilen(text)
    if not ziel_zeilen:
        return ("Prüftermin-überschritten",
                f"Prüftermin {termin} überschritten, keine `**Ziel-Abnahme:**`-Zeile "
                f"(nicht abgelesen)")
    if len(ziel_zeilen) > 1:
        return ("Prüftermin-überschritten",
                f"Prüftermin {termin} überschritten, mehrere Ziel-Abnahme-Zeilen "
                f"(Zeilen {', '.join(str(nr) for nr, _ in ziel_zeilen)}), nicht abgelesen")
    nr, rest = ziel_zeilen[0]
    ziel = _c24_ziel_parse(rest)
    if ziel is None:
        return ("Prüftermin-überschritten",
                f"Prüftermin {termin} überschritten, Ziel-Abnahme-Wert unlesbar "
                f"(Zeile {nr}), nicht abgelesen")
    if ziel["wert"] == "offen":
        return ("Prüftermin-überschritten",
                f"Prüftermin {termin} überschritten, Ziel-Abnahme noch `offen` "
                f"(Zeile {nr}), nicht abgelesen")
    if ziel["wert"] == "nicht erhoben" and not ziel["grund"]:
        return ("Prüftermin-überschritten",
                f"Prüftermin {termin} überschritten, `nicht erhoben` ohne `Grund:` "
                f"(Zeile {nr}), nicht abgelesen")
    return None


def c24_entscheid_befund(text):
    """W4-E2: `verfehlt-ohne-Hans-Entscheid` oder None.

    Genau eine lesbare Ziel-Abnahme-Zeile mit `nein`/`teilweise`, in der
    derselben Zeile kein `Hans-Entscheid: nachbessern` / `… zurückbauen`
    (Groß-/Kleinschreibung egal, `zurueckbauen` gleich). Gesucht wird nur VOR
    einem `←` — die Erläuterung dahinter ist Vorlagen-Text, kein Entscheid.
    Unabhängig von Ziel-Karte, Prüftermin, Tabelle und Kern-Zustand.
    """
    ziel_zeilen = _c24_ziel_zeilen(text)
    if len(ziel_zeilen) != 1:
        return None
    nr, rest = ziel_zeilen[0]
    ziel = _c24_ziel_parse(rest)
    if ziel is None or ziel["wert"] not in ("nein", "teilweise"):
        return None
    if C24_HANS_ENTSCHEID_RE.search(rest.split(C24_PFEIL, 1)[0]):
        return None
    return ("verfehlt-ohne-Hans-Entscheid",
            f"Ziel-Abnahme `{ziel['wert']}` (Zeile {nr}) ohne "
            f"`Hans-Entscheid: nachbessern|zurückbauen` in derselben Zeile")


def _c24_plaene(R, _is_excluded):
    dateien, gesehen = [], set()
    for muster in R["C24_BAUPLAN_GLOBS"]:
        for p in sorted(glob.glob(muster)):
            if p.endswith(".prev.md") or _is_excluded(p):
                continue
            rel = _papier_rel_absolut(p)
            if rel is None or not papier_pfade.ist_papier_bauplan(rel):
                continue
            rp = os.path.normpath(p)
            if rp in gesehen:
                continue
            gesehen.add(rp)
            dateien.append(rp)
    return dateien


def check_24(R, _is_excluded):
    lines, jb = [], []
    root = R["MAIN_ROOT"]
    plaene = _c24_plaene(R, _is_excluded)
    kern_steht, kern_offen = [], []
    nicht = {k: [] for k in C24_KLASSEN}
    ignoriert = []
    plan_befunde = []          # (rel, zeile, typ, text)
    ohne_datum = []            # Pläne mit Prüftermin-Zeile ohne ISO-Datum
    heute = date.today()
    abgenommen = quittiert = 0
    for p in plaene:
        rel = os.path.relpath(p, root).replace("\\", "/")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        bw = c24_bewerte(text)
        # W4-E1/E2: für JEDEN Plan, außerhalb des Kern-steht-Gates — die
        # Mahnungen brauchen keine lesbare Wellen-Tabelle.
        pt = c24_prueftermin(text)
        if pt is not None and pt["datum"] is None:
            ohne_datum.append(rel)
        for bef in (c24_termin_befund(text, heute), c24_entscheid_befund(text)):
            if bef is not None:
                plan_befunde.append((rel, None, bef[0], bef[1]))
        if bw["ignoriert"]:
            ignoriert.append((rel, bw["ignoriert"]))
        if bw["zustand"] == "kern-steht":
            kern_steht.append(rel)
            bef = c24_plan_befunde(bw)
            for typ, txt in bef:
                plan_befunde.append((rel, bw["ziel_zeile"], typ, txt))
            if not bef and bw["ziel"] is not None:
                if bw["ziel"]["wert"] == "nicht erhoben":
                    quittiert += 1
                else:
                    abgenommen += 1
        elif bw["zustand"] == "kern-offen":
            kern_offen.append(rel)
        else:
            nicht[bw["klasse"]].append((rel, bw.get("erste_zeile"), bw["detail"]))

    gesamt = len(plaene)
    n_nicht = sum(len(v) for v in nicht.values())
    zahlen = (f"{gesamt} Baupläne gelesen: {len(kern_steht) + len(kern_offen)} auswertbar "
              f"({len(kern_steht)} Kern steht · {len(kern_offen)} Kern offen) · "
              f"{n_nicht} nicht auswertbar")
    klassen_txt = " · ".join(f"{k}={len(nicht[k])}" for k in C24_KLASSEN)
    ign_txt = (f"{sum(n for _, n in ignoriert)} in {len(ignoriert)} Plan/Plänen"
               + (": " + ", ".join(f"{r} ({n})" for r, n in ignoriert) if ignoriert else ""))

    for rel, zeile, typ, txt in plan_befunde:
        jb.append(_jb(24, C24_NAME, typ, rel, zeile, f"{rel}: {txt}"))
    if n_nicht:
        ctx_zeilen = []
        for k in C24_KLASSEN:
            for rel, zeile, detail in nicht[k]:
                ort = f"{rel}:{zeile}" if zeile else rel
                ctx_zeilen.append(f"{k}  {ort}" + (f"  {detail}" if detail else ""))
        ctx_zeilen.append(f"ignorierte Zeilen späterer Wellen-Tabellen: {ign_txt}")
        jb.append(_jb(24, C24_NAME, "Bauplan-nicht-auswertbar", None, None,
                      f"{n_nicht} von {gesamt} Bauplänen nicht auswertbar ({klassen_txt})",
                      context="\n".join(ctx_zeilen)))
    if ohne_datum:
        # Sammelbefund nach dem Vorbild `Bauplan-nicht-auswertbar`: Termine ohne
        # Datum sind bewusste Hans-Setzungen („zwei Wochen nach dem Rollout"),
        # aber nie still — ein Einzelbefund je Plan wäre Mahn-Rauschen.
        jb.append(_jb(24, C24_NAME, "Prüftermin-ohne-Datum", None, None,
                      f"{len(ohne_datum)} Bauplan/Pläne mit Prüftermin-Zeile ohne "
                      f"ISO-Datum (JJJJ-MM-TT)",
                      context="\n".join(ohne_datum)))
    if gesamt == 0:
        # Dead-Green-Riegel: ohne gelesene Pläne gibt es kein Grün zu verdienen.
        jb.append(_jb(24, C24_NAME, "Bauplan-Menge-leer", None, None,
                      "0 Baupläne unter den Glob-Mustern gefunden: "
                      + " · ".join(R["C24_BAUPLAN_GLOBS"])))

    if jb:
        lines.append(f"{C24_KOPF}   🟡 {len(jb)} Befund(e) · {zahlen}")
    else:
        lines.append(f"{C24_KOPF}   🟢 0 Befunde · {zahlen}")
    lines.append(f"  Kern steht {len(kern_steht)}: {abgenommen} abgenommen · "
                 f"{quittiert} quittiert (nicht erhoben) · "
                 f"{len(kern_steht) - abgenommen - quittiert} mit Befund")
    if gesamt == 0:
        lines.append("  ⚠ 0 Baupläne gefunden — Glob-Muster: " + " · ".join(R["C24_BAUPLAN_GLOBS"]))
    if plan_befunde:
        lines.append("  | Datei | Befund | Beschreibung |")
        for rel, _zeile, typ, txt in plan_befunde:
            lines.append(f"  | {rel} | {typ} | {txt} |")
    if ohne_datum:
        lines.append(f"  Prüftermin-ohne-Datum ({len(ohne_datum)}): "
                     + " · ".join(ohne_datum))
    if n_nicht:
        lines.append(f"  Nicht auswertbar ({n_nicht}; {klassen_txt}):")
        for k in C24_KLASSEN:
            if not nicht[k]:
                continue
            lines.append(f"    Klasse {k} ({len(nicht[k])}) — {C24_KLASSEN[k]}:")
            for rel, zeile, detail in nicht[k]:
                ort = f"{rel}:{zeile}" if zeile else rel
                lines.append(f"      - {ort}" + (f" — {detail}" if detail else ""))
    lines.append(f"  Ignorierte Zeilen späterer Wellen-Tabellen: {ign_txt}")
    return lines, jb


# ===========================================================================
# Check 25 — Abnahme-Block (Form) — SYS-GRAPH-PLANPHASE-01 E5a
# W-GRAPH-E5A-BAU-1 (Bau-Go Hans 2026-10-07). Melde-Prüfung, immer 🟡
# (Strenge-Vertrag), Exit bleibt 0. Der Leser wohnt in gate_vorflug.py
# (abnahme_bloecke/abnahme_maengel) — hier nur gerufen. Datei-Menge = Check 24.
# (i) je Form-Mangel eines vorhandenen Blocks: `Abnahme-Block-kaputt`.
# (ii) je Bauplan OHNE Block, den ein Commit nach dem Stichtag berührt hat:
#  `Abnahme-Block-fehlt` — erkannt mit EINEM git-Sammelaufruf je Lauf. Ist die
#  Wurzel kein Git-Stand / git nicht startbar: ein Befund
#  `Abnahme-Block-Stichtag-nicht-pruefbar`, (ii) entfällt, nie still.
# Stichtag = die einzige Quelle (kein Feld im Plan, kein Register); Grenze =
# 00:00:00 des Folgetags (--since schließt die Sekunde ein) in der Zeitzone des
# Rechners (git-Lesart von --since).
# ===========================================================================

C25_NAME = "Abnahme-Block"
C25_KOPF = "Check 25 — Abnahme-Block (Form)"
C25_STICHTAG = "2026-10-08"


def _c25_beruehrte(root):
    """Ein git-Aufruf: (Menge relativer Pfade seit dem Stichtag berührter Dateien, None)
    oder (None, Grund „nicht prüfbar“). Die Pfad-Muster treffen auch Unterordner —
    der Aufrufer schneidet mit der Bauplan-Menge."""
    folgetag = (datetime.strptime(C25_STICHTAG, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        out = subprocess.run(
            ["git", "-C", root, "-c", "core.quotepath=false", "log",
             f"--since={folgetag}T00:00:00", "--name-only", "--pretty=format:",
             "--", *C24_BAUPLAN_GLOBS],
            capture_output=True, text=True, encoding="utf-8", env=_git_umgebung(),
        )
    except OSError as e:
        return None, f"git nicht startbar ({type(e).__name__}: {str(e)[:120]})"
    if out.returncode != 0:
        return None, (f"git log Rückgabewert {out.returncode} — Wurzel ist kein "
                      f"Git-Stand? ({out.stderr.strip()[:120]})")
    return {z.strip().replace("\\", "/") for z in out.stdout.splitlines() if z.strip()}, None


def check_25(R, _is_excluded):
    import gate_vorflug
    root = R["MAIN_ROOT"]
    plaene = _c24_plaene(R, _is_excluded)
    beruehrte, grund = _c25_beruehrte(root)
    jb = []
    mit_block = n_bloecke = n_saetze = n_nach_stichtag = 0
    for p in plaene:
        rel = os.path.relpath(p, root).replace("\\", "/")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        bloecke = gate_vorflug.abnahme_bloecke(text)
        if bloecke:
            mit_block += 1
            n_bloecke += len(bloecke)
            n_saetze += sum(len(b["datensaetze"]) for b in bloecke)
        for m in gate_vorflug.abnahme_maengel(text):
            kennung = f"id {m['id']}" if m["id"] else "ohne id"
            jb.append(_jb(25, C25_NAME, "Abnahme-Block-kaputt", rel, m["zeile"],
                          f"{rel}:{m['zeile']}: {m['typ']} ({kennung}): {m['text']}"))
        if beruehrte is not None and rel in beruehrte:
            n_nach_stichtag += 1
            if not bloecke:
                jb.append(_jb(25, C25_NAME, "Abnahme-Block-fehlt", rel, None,
                              f"{rel}: Bauplan ohne Abnahme-Block, nach dem Stichtag "
                              f"{C25_STICHTAG} von einem Commit berührt."))
    if beruehrte is None:
        jb.append(_jb(25, C25_NAME, "Abnahme-Block-Stichtag-nicht-pruefbar", None, None,
                      f"Stichtag-Prüfung nicht prüfbar (Meldung „Block fehlt“ entfällt "
                      f"in diesem Lauf): {grund}"))
    stich_txt = "nicht prüfbar" if beruehrte is None else str(n_nach_stichtag)
    zahlen = (f"{len(plaene)} Baupläne gelesen · {mit_block} mit Block · {n_bloecke} Blöcke · "
              f"{n_saetze} Datensätze · nach Stichtag {C25_STICHTAG} berührt: {stich_txt}")
    lines = [f"{C25_KOPF}   🟡 {len(jb)} Befund(e) · {zahlen}" if jb
             else f"{C25_KOPF}   🟢 0 Befunde · {zahlen}"]
    for b in jb:
        lines.append(f"  - {b['befund_typ']}: {b['beschreibung']}")
    return lines, jb


# ===========================================================================
# Check 26 — Bauplan-Wächter-Übersicht — SYS-DOCWACHT-01 BW5-5
# W-DOCWACHT-BW5-BAU-1. Melde-Prüfung, immer 🟡, nie 🔴, Exit bleibt 0:
# je aktivem Plan die Befunde der freigegebenen Regeln (`HALT_FREIGABE` im
# Prüf-Kern), die beim Anfassen DIESES Plans anhalten würden. Ohne Set-Zuteilung,
# ohne Auftrag (BW-5-Auftrag, Wächter-Wellenplan :273). Daten aus EINER Quelle:
# `docwacht_bauplan_waechter.uebersicht_halt_regeln` (dieselbe wie im früheren Orient-Skript, Punkt 4c).
# Datei-Menge = Check 24. Der Kern importiert dieses Modul → Lazy-Import.
# Ist der Kern nicht ladbar: ein 🟡-Befund `Übersicht-nicht-verfügbar`, nie still.
# ===========================================================================

C26_NAME = "Bauplan-Wächter-Übersicht"
C26_KOPF = "Check 26 — Bauplan-Wächter (würde beim Anfassen anhalten)"


def check_26(R, _is_excluded):
    root = R["MAIN_ROOT"]
    try:
        import docwacht_bauplan_waechter as dw
        ue = dw.uebersicht_halt_regeln(root, plaene=_c24_plaene(R, _is_excluded))
    except Exception as e:  # noqa: BLE001 — Monitoring hält nie an, meldet laut
        grund = f"{type(e).__name__}: {str(e)[:200]}"
        return ([f"{C26_KOPF}   🟡 1 Befund(e) · Übersicht nicht verfügbar ({grund})"],
                [_jb(26, C26_NAME, "Übersicht-nicht-verfügbar", None, None,
                     f"Bauplan-Wächter-Übersicht nicht verfügbar ({grund}) — kein Halt")])
    jb = []
    for rel, befunde in ue["haltende_plaene"].items():
        for b in befunde:
            jb.append(_jb(26, C26_NAME, f"Würde-anhalten-{b['regel']}", rel, b["zeile"],
                          f"{rel}:{b['zeile']}: {b['regel']} ({b['art']}) — {b['detail']}"))
    for rel, grund in ue["fehler"]:
        jb.append(_jb(26, C26_NAME, "Wächter-nicht-geprüft", rel, None,
                      f"{rel}: Wächter nicht geprüft ({grund}) — kein Halt"))
    zahlen = dw.uebersicht_zeile(ue)
    lines = [f"{C26_KOPF}   🟡 {len(jb)} Befund(e) · {zahlen}" if jb
             else f"{C26_KOPF}   🟢 0 Befunde · {zahlen}"]
    lines.append("  Nur Anzeige: kein Halt, keine Set-Zuteilung. Halt erst, wenn eine Welle "
                 "den Plan anfasst (Prüfung, Bau-Auftrag, Abschluss).")
    if ue["voll_geprueft"]:
        lines.append("  Regeln ohne Schnell-Prüfung, voll gerechnet: "
                     + ", ".join(ue["voll_geprueft"]))
    for rel, befunde in ue["haltende_plaene"].items():
        for b in befunde:
            lines.append(f"  - {rel}:{b['zeile']} {b['regel']} — {b['detail']}")
    for rel, grund in ue["fehler"]:
        lines.append(f"  - ⚠ {rel}: nicht geprüft ({grund})")
    return lines, jb


def check_27(R, _is_excluded):
    """#3299: Pruef-Freigaben einschliesslich Bestands-Entscheidungen pruefen."""
    from pathlib import Path
    from pruef_freigabe import KARTE, waechter
    root = Path(R["MAIN_ROOT"])
    befunde = waechter(wurzel=root)
    kopf = "Check 27 — Prüf-Freigabe-Belege"
    status = "🔴" if any(b["severity"] == "🔴" for b in befunde) else "🟡"
    lines = [kopf + ("   " + status if befunde else "   🟢 keine Befunde")]
    jb = []
    for befund in befunde:
        lines.append("  - " + befund["severity"] + " " + befund["text"])
        jb.append(_jb(27, "Prüf-Freigabe-Belege", "Freigabe-Verweis", str(KARTE),
                      None, befund["text"], severity=befund["severity"]))
    return lines, jb


CHECKS = {2: check_2, 3: check_3, 5: check_5,   # 1 frei (W-ABBAU-5b); 4 frei (R6 #1980)
          6: check_6, 8: check_8,   # 7 frei (W-ABBAU-9); 9 und 15 frei (W-ABBAU-6)
          10: check_10, 11: check_11, 12: check_12, 13: check_13,   # 14 frei (R6 #1980)
          17: check_17, 18: check_18, 19: check_19,   # 16 frei (W-ABBAU-5b)
          20: check_20, 21: check_21, 22: check_22, 24: check_24,
          25: check_25, 26: check_26, 27: check_27}
DEFAULT_CHECKS = [2, 3, 5, 6, 8, 10, 11, 12, 13, 17, 18, 19, 20, 21, 22,
                  24, 25, 26, 27]


def run_selftest():
    """Selftest (Codex-Auflagen 2+5): Pfade + Lock-Read + git im Hauptordner."""
    ok = True
    def _t(label, cond, detail=""):
        nonlocal ok
        mark = "🟢" if cond else "🔴"
        print(f"  {mark} {label}" + (f" — {detail}" if detail else ""))
        if not cond:
            ok = False
    print("hygiene_checks --selftest:")
    R = _roots(MAIN_ROOT)
    _t("MAIN_ROOT existiert", os.path.isdir(MAIN_ROOT), MAIN_ROOT)
    _t(f"{wurzeln.REL_VORHABEN}/ existiert", os.path.isdir(R["PLAN_ROOT"]))
    _t("regeln/ existiert", os.path.isdir(R["RULES_ROOT"]))
    # W-ABBAU-3 (E6): die Pruefungen „Sperrtafel lesbar" und
    # „utils.read_lock_file" entfallen — dieses Skript liest keine Sperrtafel.
    git = subprocess.run(["git", "-C", MAIN_ROOT, "status", "--porcelain"],
                         capture_output=True, text=True, env=_git_umgebung())
    _t("git -C MAIN_ROOT status läuft", git.returncode == 0,
       git.stderr.strip()[:120] if git.returncode != 0 else "")

    # W-Gate-Ebene-Fix-1: check_11 Reihenfolge pro (Stamm, Ebene) + pos-Sort.
    # Fixture-Runner: TempDir-plan mit EINEM Bauplan, liefert die Reihenfolge-
    # Bruch-Befunde (JSON-Vertrag: befund_typ/datei bleiben stabil).
    import tempfile

    def _c11_ordnung(bauplan_text):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "docs", "vorhaben", "bau-system", "1500-t"))
            with open(os.path.join(td, "docs", "vorhaben", "bau-system", "1500-t", "BAUPLAN_C11Fix.md"),
                      "w", encoding="utf-8") as f:
                f.write(bauplan_text)
            r2 = {"PLAN_ROOT": os.path.join(td, "docs", "vorhaben").replace("\\", "/")}
            _lines, jb = check_11(r2, lambda p: False)
            return [b for b in jb if b["befund_typ"] == "Reihenfolge-Bruch"]

    # (a) Zwei-Ebenen-Standard: W-T-1..2 in Ebene A UND Ebene B → KEIN Fehlalarm
    zwei_ebenen = ("# BAUPLAN\n\n## EBENE A\n\n### W-T-1 x\n\n### W-T-2 x\n\n"
                   "## EBENE B\n\n### W-T-1 x\n\n### W-T-2 x\n")
    _t("C11fix Zwei-Ebenen kein Fehlalarm", _c11_ordnung(zwei_ebenen) == [])
    # (b) Echter Bruch innerhalb EINER Ebene → weiter gemeldet
    echter_bruch = ("# BAUPLAN\n\n## EBENE A\n\n### W-T-2 x\n\n### W-T-1 x\n\n"
                    "## EBENE B\n\n### W-T-1 x\n")
    _bef = _c11_ordnung(echter_bruch)
    _t("C11fix echter Bruch in Ebene A gemeldet",
       len(_bef) == 1 and "(Ebene A)" in _bef[0]["beschreibung"])
    _t("C11fix JSON-Vertrag (befund_typ/datei stabil)",
       _bef and _bef[0]["befund_typ"] == "Reihenfolge-Bruch"
       and _bef[0]["datei"] == f"{wurzeln.REL_VORHABEN}/bau-system/1500-t/BAUPLAN_C11Fix.md")
    # (c) ebene_label=None (Doc ohne Ebenen-Spans, Klartext-Header): Verhalten
    # unverändert — ein Bruch übers ganze Doc wird weiter gefunden
    ohne_ebenen = "# BAUPLAN\n\n## Welle 2\nx\n\n## Welle 1\nx\n"
    _t("C11fix ohne Ebenen: Bruch weiter gemeldet", len(_c11_ordnung(ohne_ebenen)) == 1)
    _t("C11fix ohne Ebenen: sortiert = clean",
       _c11_ordnung("# B\n\n## Welle 1\nx\n\n## Welle 2\nx\n") == [])
    # (d) H2-virt/H3-virt (Pfad 2c W-PDD-8, Doc ohne Spans mit W-Headern):
    # H2- und H3-Treffer bilden getrennte virtuelle Ebenen — H2 [1,2] + H3 [1,2]
    # ist clean, ein Bruch INNERHALB der H2-Gruppe wird gemeldet
    virt_clean = "# B\n\n## W-T-1 x\n\n### W-T-1 y\n\n## W-T-2 x\n\n### W-T-2 y\n"
    _t("C11fix H2/H3-virt getrennt = clean", _c11_ordnung(virt_clean) == [])
    virt_bruch = "# B\n\n## W-T-2 x\n\n## W-T-1 x\n"
    _t("C11fix Bruch in H2-virt gemeldet", len(_c11_ordnung(virt_bruch)) == 1)
    # (e) Gemischte H2+H3 in ECHTER Ebene: eine Gruppe, nach Dokument-Position
    # sortiert (pos-Sort!) — H2 W-T-1 vor H3 W-T-2 ist clean, obwohl die
    # Regex-Sammelreihenfolge (H2 zuerst) hier zufällig gleich läuft…
    misch_clean = "# B\n\n## EBENE A\n\n## W-T-1 x\n\n### W-T-2 y\n"
    _t("C11fix gemischt H2+H3 in Ebene clean", _c11_ordnung(misch_clean) == [])
    # …und H3 W-T-1 VOR H2 W-T-2 im Dokument ist ebenfalls clean — OHNE
    # pos-Sort läge H2-W-T-2 (Regex-Art zuerst) fälschlich vorn = Fehlalarm
    misch_pos = "# B\n\n## EBENE A\n\n### W-T-1 y\n\n## W-T-2 x\n"
    _t("C11fix pos-Sort schlägt Regex-Sammelreihenfolge", _c11_ordnung(misch_pos) == [])

    # ---- W-BH-2 (Beleg-Heimat) — Fünf-Zustands-Resolver + Duldung + #9 + A1 ----
    # Vollmatrix (nicht 2 Happy-Paths): jeder Fail-closed-Zweig -> streng.
    _BP_VALID = ("# BAUPLAN\n\n## Hans-Übersicht\n"
                 "**Was:** ein echter Absatz mit deutlich mehr als dreissig Zeichen Inhalt.\n\n"
                 "| Phase | Status |\n|---|---|\n| 1 | ok |\n")
    _BP_SKELETT = "# BAUPLAN\n\n## Hans-Übersicht\n(TODO)\n"

    def _praesenz(konzept_basename, bauplan_specs):
        """Fixture-Runner: legt <konzept_basename> + <specs> im Ticket-Ordner Papiere:vorhaben/bau-system/1500-t an und liefert
        bauplan_praesenz(konzept_path). bauplan_specs:
        Liste (relpfad-unter-ticket-ordner, str|bytes) — bytes = kaputte UTF-8."""
        with tempfile.TemporaryDirectory() as td:
            td = td.replace("\\", "/")
            os.makedirs(td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/_archive", exist_ok=True)
            kp = td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/" + konzept_basename
            with open(kp, "w", encoding="utf-8") as f:
                f.write("# KONZEPT\n\n## Vision-Anker\nsauber.\n")
            for rel, content in bauplan_specs:
                full = td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/" + rel
                os.makedirs(os.path.dirname(full), exist_ok=True)
                mode, enc = ("wb", None) if isinstance(content, bytes) else ("w", "utf-8")
                with open(full, mode, encoding=enc) as f:
                    f.write(content)
            return bauplan_praesenz(kp)

    # (1) Fünf-Zustands-Matrix
    _t("BH2 ABSENT_CONFIRMED (kein Bauplan → Duldung)",
       _praesenz("KONZEPT_Alpha.md", []) == BP_ABSENT_CONFIRMED)
    _t("BH2 PRESENT_VALID (ein gültiger Bauplan)",
       _praesenz("KONZEPT_Alpha.md", [("BAUPLAN_Alpha.md", _BP_VALID)]) == BP_PRESENT_VALID)
    _t("BH2 PRESENT_INVALID (Skelett/leeres Gerüst)",
       _praesenz("KONZEPT_Alpha.md", [("BAUPLAN_Alpha.md", _BP_SKELETT)]) == BP_PRESENT_INVALID)
    _t("BH2 AMBIGUOUS (zwei Live-Kandidaten, Umlaut-Fold)",
       _praesenz("KONZEPT_Ähre.md",
                 [("BAUPLAN_Ähre.md", _BP_VALID), ("BAUPLAN_Aehre.md", _BP_VALID)])
       == BP_AMBIGUOUS)
    _t("BH2 ERROR (leerer Pfad)", bauplan_praesenz("") == BP_ERROR)
    _t("BH2 ERROR (kein KONZEPT_-Slug)", _praesenz("NICHTKONZEPT.md", []) == BP_ERROR)

    # (2) Anti-Umgehung: nach Claim verschoben/umbenannt = Spur -> PRESENT_INVALID
    _t(f"BH2 Spur archiviert ({wurzeln.ARCHIV_ORDNER}/) → PRESENT_INVALID",
       _praesenz("KONZEPT_Beta.md", [(f"{wurzeln.ARCHIV_ORDNER}/BAUPLAN_Beta.md", _BP_VALID)])
       == BP_PRESENT_INVALID)
    _t("BH2 Spur .prev.md → PRESENT_INVALID",
       _praesenz("KONZEPT_Gamma.md", [("BAUPLAN_Gamma.prev.md", _BP_VALID)])
       == BP_PRESENT_INVALID)
    _t("BH2 Spur _alt-Umbenennung → PRESENT_INVALID",
       _praesenz("KONZEPT_Delta.md", [("BAUPLAN_Delta_alt.md", _BP_VALID)])
       == BP_PRESENT_INVALID)

    # (3) Slug Case-/Umlaut-Toleranz + fremd → ABSENT + realpath('..')
    _t("BH2 Slug case-insensitiv (ECHO==Echo) → PRESENT_VALID",
       _praesenz("KONZEPT_Echo.md", [("BAUPLAN_ECHO.md", _BP_VALID)]) == BP_PRESENT_VALID)
    _t("BH2 fremdes/nicht-gelistetes Bauplan → ABSENT (kein Slug-Match)",
       _praesenz("KONZEPT_Foxtrot.md", [("BAUPLAN_Golf.md", _BP_VALID)]) == BP_ABSENT_CONFIRMED)
    with tempfile.TemporaryDirectory() as _rd:
        _rd = _rd.replace("\\", "/")
        os.makedirs(_rd + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t", exist_ok=True)
        with open(_rd + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/KONZEPT_Hotel.md", "w", encoding="utf-8") as f:
            f.write("# K\n")
        with open(_rd + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/BAUPLAN_Hotel.md", "w", encoding="utf-8") as f:
            f.write(_BP_VALID)
        _dotdot = _rd + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/../1500-t/KONZEPT_Hotel.md"
        _t("BH2 realpath löst '..' auf (echte Pfad-Enthaltung) → PRESENT_VALID",
           bauplan_praesenz(_dotdot) == BP_PRESENT_VALID)

    # (4) Streng-Mapper inkl. unbekanntem/Enum-fremdem Wert (fail-closed)
    _t("BH2 Streng: ABSENT → Duldung (nicht streng)",
       _bauplan_modus_streng(BP_ABSENT_CONFIRMED) is False)
    _t("BH2 Streng: PRESENT_VALID → streng", _bauplan_modus_streng(BP_PRESENT_VALID) is True)
    _t("BH2 Streng: PRESENT_INVALID → streng", _bauplan_modus_streng(BP_PRESENT_INVALID) is True)
    _t("BH2 Streng: AMBIGUOUS → streng", _bauplan_modus_streng(BP_AMBIGUOUS) is True)
    _t("BH2 Streng: ERROR → streng", _bauplan_modus_streng(BP_ERROR) is True)
    _t("BH2 Streng: unbekannter Enum-Wert → streng (Enum-Rippel, fail-closed)",
       _bauplan_modus_streng("VOELLIG_UNBEKANNT") is True)

    # (5) A1: BAUPLAN-Geschwister mit ungültigen UTF-8-Bytes → streng-Modus, KEIN Crash
    _bad = b"# BAUPLAN\n\n## Hans-\xff\xfe bersicht\ncorrupt bytes\n"
    _t("BH2 A1: kaputte UTF-8-Bytes im Bauplan → PRESENT_INVALID (kein Crash)",
       _praesenz("KONZEPT_India.md", [("BAUPLAN_India.md", _bad)]) == BP_PRESENT_INVALID)

    # (6) #9 Geltungsbereich: generischer Fence GESCANNT, NUR Vision-Karte EXEMPT
    _f9 = ("# KONZEPT\n\n## Hans-Übersicht\n"
           "```\nfoo.py:1 im generischen Fence\n```\n\n"
           "## Vision-Anker\nsatz.\n\n**Visuelle Karte:**\n```\nbar.py:2 → karte\n```\n")
    _snips9 = [b[3] for b in hans_ebene_befunde(_f9, True, None)]
    _t("BH2 #9 generischer Fence GESCANNT (foo.py:1 gemeldet)", "foo.py:1" in _snips9)
    _t("BH2 #9 Vision-Karte EXEMPT (bar.py:2 nicht gemeldet)", "bar.py:2" not in _snips9)

    # (7) check_17-Zweige: KONZEPT+Marker mit Bauplan=streng(Befund), ohne=Duldung(still)
    def _c17_flag(with_bauplan):
        with tempfile.TemporaryDirectory() as td:
            td = td.replace("\\", "/")
            os.makedirs(td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t", exist_ok=True)
            with open(td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/KONZEPT_Juliet.md", "w", encoding="utf-8") as f:
                f.write("# KONZEPT\n\n## Vision-Anker\nsauber.\n\nFix in foo.py:12.\n")
            if with_bauplan:
                with open(td + f"/{wurzeln.REL_VORHABEN}/bau-system/1500-t/BAUPLAN_Juliet.md", "w", encoding="utf-8") as f:
                    f.write(_BP_VALID)
            _l, _jb = check_17({"PLAN_ROOT": td + f"/{wurzeln.REL_VORHABEN}"}, lambda p: False)
            return any(b["datei"] == "KONZEPT_Juliet.md" for b in _jb)
    _t("BH2 check_17: Bauplan da → streng (Befund gemeldet)", _c17_flag(True) is True)
    _t("BH2 check_17: kein Bauplan → Duldung (still, kein Befund)", _c17_flag(False) is False)

    # (8) Dogfood: das echte KONZEPT_Beleg_Heimat bleibt tech-frei (streng, hat Bauplan).
    # Anker am Worktree-Root (Script-Standort), NICHT an R["PLAN_ROOT"]=MAIN_ROOT/Papiere:vorhaben:
    # das Konzept lebt branch-only bis zum Initiative-Merge; ein PLAN_ROOT-Anker
    # (Hauptordner) überspringt den Dogfood prä-Merge still (W-BH-2 Auditor-W2).
    _bh = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "tests", "fixtures", "bauplaene_testdaten", "KONZEPT_Beleg_Heimat.md")
    # E5a #1399: stiller Skip verdeckte fehlenden Anker (Audit R1).
    # E5e-R: Anker ist Testdatei (kein Papier); konzept_path=None = streng (fail-closed),
    # unabhängig von der Papier-Auflösung (bauplan_praesenz).
    _t("BH2 Dogfood-Anker vorhanden: tests/fixtures/bauplaene_testdaten/KONZEPT_Beleg_Heimat.md", os.path.isfile(_bh))
    if os.path.isfile(_bh):
        _t("BH2 Dogfood: KONZEPT_Beleg_Heimat 0 W1-Befunde (streng, .md-Verweis erlaubt)",
           hans_ebene_befunde(open(_bh, encoding="utf-8").read(), True, None) == [])

    # ---- F1(a) check_21 Dead-Green-Riegel: Negativ-Nachweis (Codex-Post) ----
    # Ein WORKFLOW_BUILD.md mit NULL autoritativen Skript/Subcommand-Paaren MUSS
    # 🔴 (Vertrag-Struktur-Defekt) liefern — kein grünes „0 Paare deklariert".
    # Fixture-WFB in TempDir, damit der echte Vertrag nicht berührt wird.
    def _check21_on_text(wfb_text):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "regeln"))
            wfb_p = os.path.join(td, "regeln", "WORKFLOW_BUILD.md")
            with open(wfb_p, "w", encoding="utf-8") as f:
                f.write(wfb_text)
            R2 = {"WORKFLOW_BUILD": wfb_p.replace("\\", "/"),
                  "MAIN_ROOT": td.replace("\\", "/")}
            return check_21(R2, lambda p: False)
    # (a) 0 Paare (nur Prosa, keine WFB-Tabellenzeile) → 🔴
    _l0, _jb0 = _check21_on_text("# WORKFLOW_BUILD\n\nNur Prosa, keine Tabelle.\n")
    _t("C21 F1a: 0 Paare → 🔴 Struktur-Defekt",
       any("🔴" in l for l in _l0)
       and any(b.get("severity") == "🔴" for b in _jb0))
    # (b) Backtick-Paar in PROSA (nicht in einer WFB-Tabellenzeile) zählt NICHT
    #     → weiter 🔴 (F1b: nur autoritative Skript-Spalte der WFB-Tabellen).
    _l1, _jb1 = _check21_on_text(
        "# WFB\n\nBeispiel-Prosa mit `ticket_sitzung.py landen` inline — kein Tabellen-"
        "Kontext.\n")
    _t("C21 F1b: Prosa-Backtick zählt nicht → weiter 🔴",
       any("🔴" in l for l in _l1))

    print(f"  → Selftest {'🟢 bestanden' if ok else '🔴 FEHLGESCHLAGEN'}")
    return 0 if ok else 1


def _run_hygiene(main_root, check_ids=None, skill_source_root=None, scripts_scan_root=None):
    """Interner Lauf-Kern (SYS-GOV-01 W3b): führt die gewählten Checks gegen
    ``main_root`` aus und liefert ``(lines, befunde, had_error)``.

    - ``lines``     = die Human-Output-Zeilen (Reihenfolge wie früher in ``main``).
    - ``befunde``   = die JSON-``befunde[]``-Liste (schema 1.0, je Befund ein _jb-dict).
    - ``had_error`` = True wenn mind. ein Check crashte (fail-closed).

    KEIN print, KEIN sys.exit, KEINE extra-befunde/JSON-Block-Logik — das bleibt in
    ``main`` (CLI/JSON-Vertrag) bzw. ``collect_hygiene`` (programmatischer Konsum).
    Vertrag: die Befund-/Zeilen-Reihenfolge ist identisch zur früheren ``main``-Schleife.
    """
    if check_ids is None:
        check_ids = list(DEFAULT_CHECKS)
    if skill_source_root is None:
        skill_source_root = SKILL_SOURCE_ROOT
    R = _roots(main_root)
    _is_excluded = make_is_excluded(R["SELF_EXCLUDE_PATHS"])
    lines = []
    all_json = []
    had_error = False

    for cid in check_ids:
        try:
            if cid == 6:
                clines, jb = check_6(R)
            elif cid == 8:
                clines, jb = check_8(R)
            elif cid == 10:
                clines, jb = check_10(R, skill_source_root, scripts_scan_root)
            elif cid == 20:
                clines, jb = check_20(R)
            elif cid in (2, 3, 5, 9, 11, 12, 13, 15, 17, 18, 19, 21, 22,
                         24, 25, 26, 27):
                clines, jb = CHECKS[cid](R, _is_excluded)
            else:
                # Dispatch-Falle (W-BELEG-E2-LEICHT-1): ohne diesen Zweig übernahm
                # die Schleife für einen registrierten, aber hier nicht verdrahteten
                # Check still clines/jb des VORIGEN Checks. Jetzt laut: der except-
                # Zweig unten macht daraus eine CHECK-FEHLER-Zeile + had_error.
                raise LookupError(f"Check {cid} ist in CHECKS registriert, aber in "
                                  f"_run_hygiene nicht verdrahtet (Dispatch-Tupel)")
            lines.extend(clines)
            all_json.extend(jb)
        except Exception as e:
            # fail-closed: Check-Crash wird sichtbar gemeldet, Lauf endet mit exit 1
            had_error = True
            lines.append(f"Check {cid} — ⚠ CHECK-FEHLER: {type(e).__name__}: {str(e)[:200]}")

    return lines, all_json, had_error


def collect_hygiene(main_root=None):
    """Programmatischer Sammel-Punkt (SYS-GOV-01 W3b): NUR die ``befunde[]``-Liste.

    Spiegelt ``owner_drift_check.collect_owner_drift`` — importierbar, KEIN print,
    KEIN sys.exit. Default ``main_root`` = Modul-Konstante MAIN_ROOT (Hauptordner).
    Nutzt denselben ``_run_hygiene``-Kern wie ``main`` → identische Befunde.
    """
    if main_root is None:
        main_root = MAIN_ROOT
    _lines, befunde, _had_error = _run_hygiene(main_root)
    return befunde


def main():
    global MAIN_ROOT
    ap = argparse.ArgumentParser(description="Hygiene-Checks 2-26 ohne 7, 9, 15, 16, 23 (read-only Reporter)")
    ap.add_argument("--checks", default=",".join(map(str, DEFAULT_CHECKS)),
                    help="Komma-Liste der Check-Nummern (Default: "
                         + ",".join(map(str, DEFAULT_CHECKS)) + ")")
    ap.add_argument("--json", action="store_true",
                    help="JSON-Block anhängen (auch via ENV KS_HYGIENE_JSON_OUTPUT=1)")
    ap.add_argument("--extra-befunde", default=None,
                    help="JSON-Datei mit befunde[]-Array fremder Befund-Quellen (wird in den JSON-Block gemerged)")
    ap.add_argument("--main-root", default=MAIN_ROOT, help="nur für Tests (Default: Hauptordner)")
    ap.add_argument("--skill-source-root", default=SKILL_SOURCE_ROOT, help="nur für Tests")
    ap.add_argument("--scripts-scan-root", default=None,
                    help="Check-10-Script-Scan-Ziel (Default: <main-root>/scripts; nur für Tests)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    MAIN_ROOT = args.main_root.replace("\\", "/").rstrip("/")
    if args.selftest:
        sys.exit(run_selftest())

    # Sentinel-Reissleine (verbatim-Semantik aus Skill-Body)
    sentinel = MAIN_ROOT + "/.ks_hygiene_watch.disabled"
    if os.path.isfile(sentinel) or os.environ.get("KS_HYGIENE_WATCH_DISABLED") == "1":
        print(f"[INFO] Hygiene-Checks deaktiviert via {sentinel} oder KS_HYGIENE_WATCH_DISABLED=1")
        print(f"       Reissleine entfernen mit: rm {sentinel}  oder  unset KS_HYGIENE_WATCH_DISABLED")
        sys.exit(0)

    json_mode = args.json or os.environ.get("KS_HYGIENE_JSON_OUTPUT", "") == "1"
    check_ids = [int(c) for c in args.checks.split(",") if c.strip()]
    unknown = [c for c in check_ids if c not in CHECKS]
    if unknown:
        print(f"FEHLER: unbekannte Check-Nummern {unknown} — Script deckt {sorted(CHECKS)} ab "
              f"— Check 1 entfiel mit W-ABBAU-5b, 2-5 laufen seit SYS-SKILL-SKRIPT-01 W2 im Skript.")
        sys.exit(1)

    # Lauf-Kern (W3b) — identische Schleife/Reihenfolge, jetzt geteilt mit
    # collect_hygiene. Human-Zeilen erst sammeln, dann drucken (gleiche Ausgabe).
    lines, all_json, had_error = _run_hygiene(
        MAIN_ROOT, check_ids,
        skill_source_root=args.skill_source_root,
        scripts_scan_root=args.scripts_scan_root,
    )
    for ln in lines:
        print(ln)
    any_befund = bool(all_json)

    # Extra-Befunde (Router-Checks 1-5) in denselben JSON-Block mergen
    gesamt = "🟡" if any_befund else "🟢"
    # SYS-11: ein 🔴-Befund (seit W-ABBAU-6 nur noch über --extra-befunde) hebt den Gesamt-Status
    # auch fuer JSON-Konsumenten auf 🔴 (vorher nur ueber extra-befunde moeglich, Codex-Blocker).
    if any(b.get("severity") == "🔴" for b in all_json):
        gesamt = "🔴"
    if args.extra_befunde:
        try:
            with open(args.extra_befunde, encoding="utf-8") as f:
                extra = json.load(f)
            if not isinstance(extra, list):
                raise ValueError("extra-befunde muss ein JSON-Array von befund-Objekten sein")
            all_json.extend(extra)
            if extra:
                gesamt = "🟡" if gesamt != "🔴" else gesamt
            if any(b.get("severity") == "🔴" for b in extra):
                gesamt = "🔴"
        except Exception as e:
            had_error = True
            print(f"⚠ extra-befunde nicht lesbar: {type(e).__name__}: {str(e)[:200]}")

    if had_error:
        gesamt = gesamt + " (⚠ mind. ein Check crashte — Ergebnis unvollständig)"

    if json_mode:
        payload = {
            "schema_version": "1.0",
            "run_timestamp": datetime.now(timezone.utc).isoformat(),
            "gesamt_status": gesamt.split(" ")[0],
            "befunde": all_json,
        }
        print("```json")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("```")

    sys.exit(1 if had_error else 0)


if __name__ == "__main__":
    main()
