# -*- coding: utf-8 -*-
"""Kalter Stern — papier_check (Papier-Prüfung der aktiven Vorhaben-Docs).

MELDER für die aktiven Vorhaben-Docs in `Papiere:vorhaben/`. Prüft objektive Dinge und
gibt einen lesbaren Gruppen-Report aus. Seit W-ABBAU-6 (SYS-SCHLANK-01, Schnitt-Liste
von Hans am 2026-11-04 abgenommen) prüft er nur noch, was die Plan-Form verlangt:
tote Links, Plan-Aufbau, Namen; dazu den Hinweis F6 und den eigenen Modus E.

EXIT-VERTRAG PRO MODUS:
  Default (kein Flag)  → 0 (reiner Melder), unlesbare Liste 1;
                         unerwartete Ausnahmen werden weitergereicht
  `--gate`             → 2 bei objektiven Funden (A+D+H) · 3 bei Ausfall
                         (Liste, 0-Doc-Alarm, Pruefer, Lesen) · sonst 0
  `--kernanker`        → 2 bei Funden · 3 bei Ausfall · sonst 0
  Echte Funde stehen sofort in der Sammlung von main(), vor Diagnose/Ausgabe.
  Sie gehen vor Ausfaellen; Ausfaelle werden trotzdem ausgegeben, auch als JSON.
  Fehlender/ueberschriftsloser Kern und nicht UTF-8 kodierte Pruefdateien sind
  Funde (2, Ausweg: als UTF-8 speichern); System-Lesefehler bleiben Ausfall (3).
  Teil A bleibt ohne Namen pruefbar; nicht dekodierbare Listen bleiben Ausfall.
  `--gate-main`        → 2 bei toten/gelöschten main-Links · 1 bei 0-Doc-Alarm
                         ODER Prüfer-Fehler/RuntimeError (fail-closed, NICHT
                         wegwinkbar) · sonst 0
  `--selftest`         → 1 bei fehlgeschlagenem Selbsttest · sonst 0
                         zusammen mit einem Tor-Modus: Aufruf-Fehler 1
  `--disziplin-drift`  → nonzero bei Titel-Drift/Parität-Bruch (Check E)
Der Hinweis F6 zählt NIE in eine Tor-Summe.

EXIT 1 = AUFRUF-FEHLER ODER WERKZEUG-FEHLER ANDERER MODI, NIE DOC-BEFUND:
  Exit `2` bezeichnet einen objektiven Doc-Verstoß, `3` den Ausfall bei
  --gate/--kernanker. vortest_hook laesst `2` hart durch und macht nur aus `3`
  eine Warnung mit Exit 0, auch mit --baum. Ausfall verdeckt keinen Fund.
  Deshalb darf NICHTS, was gar keine Doc-Prüfung war,
  mit `2` enden: `--help` bleibt 0; jeder Aufruf-Fehler (unbekannte Option,
  unvereinbare Flags, fehlende Pflicht-Argumente — alles über `argparse.error`)
  endet mit `1`. Unlesbare Listendateien enden mit `3` bei --gate/--kernanker,
  sonst mit `1`.
  Belegfall 2026-08-06: eine unbekannte Option beendete das Werkzeug mit
  argparse-Standard `2`; der Aufrufer meldete daraufhin „objektive Doc-Verstöße
  (s.o.)" — oberhalb stand nichts, weil gar nichts geprüft worden war.
  ⚠ FÜR KÜNFTIGE ERWEITERUNGEN: ein neuer `return 2` ist eine Aussage über die DOCS.
  Ausfaelle bei --gate/--kernanker gehoeren auf `3`, nicht auf den Fund-Code `2`.

Checks:
  A  tote Links     — jeder `](ziel.md)`/`](ziel.svg)`-Link muss auflösbar sein
                      (Code-Block- + http-/Platzhalter-Filter; Links nach
                      _archive sind gültig und werden normal aufgelöst).
                      `--gate-main` prüft dasselbe gegen den künftigen Hauptstand,
                      auch rückwärts bei Löschungen (Handwerkzeug für Verschiebe-PRs,
                      Regel „Dauerwissen retten").
  D  Plan-Aufbau    — Baupläne: Vision-Anker (Wellen-Datei der neuen Form ausgenommen);
                      neue Baupläne (nicht auf `main`): Ziel-Karte und Plan-Form
                      (`gate_vorflug.planform_tor_defekte`).
  H  Namens-Norm    — Typ-Ordner und Datei-Präfix müssen zusammenpassen
                      (`referenz/` → `REFERENZ_*`); typ-lose Docs nur für die
                      zwei flachen Übersichts-Anker erlaubt.
  F6 Hinweis        — aktives Papier, dessen Kopf-Feld `**Ticket:**` nur auf GitHub
                      geschlossene Tickets nennt (`gh issue list`). Advisory, blockt nie;
                      ohne `gh`/Netz/Anmeldung „übersprungen" mit Grund, nie grün.
  O6 Kern-Anker     — eigener Modus (`--kernanker`, Welle O6 #4090): kein Zeilen-Anker auf
                      die Kern-Datei in lebenden Dateien (Ausnahme: auf eine Fassung gepinnt,
                      `…:80 @ <sha>`); jeder Verweis mit Paragraphzeichen nennt einen
                      Abschnitt, den die Kern-Datei hat. Exit 2 bei Funden. Läuft nicht im
                      Default-Scan und nicht in `--gate`.
  E  Disziplin-Drift — eigener Modus (`--disziplin-drift`, SYS-06): Titel-Drift +
                      Parität-Canary (titel.txt == Backup == Plugin, Live-Hook-
                      Vergleich). Läuft NICHT im Default-Scan mit.

WIEDERVERWENDUNG (Ein-Werkzeug-Prinzip): Code-Block-Erkennung kommt aus
`hygiene_checks.py` (`in_code_block`), die Plan-Form aus `gate_vorflug.py`.

BEKANNTE GRENZE: `in_code_block` erkennt nur ```-Fences, NICHT inline
`single-backtick`-Code → ein Link-Literal in Inline-Backticks kann fälschlich als
toter Link gemeldet werden (solche Beispiele in Docs umformulieren).

Orte (Wurzel-Vertrag §7): Code aus `__file__`; Arbeitsbaum = `workspace_root` (Git-Baum um das
Arbeitsverzeichnis); Papiere = `papier_root` (KS_PAPIER_ROOT, sonst Arbeitsbaum). Netzwerk nur über `gh` (F6),
keine Schreibzugriffe. stdlib-only.

ALTBESTAND-LESEHILFEN (`_erste_pos`, `_hans_uebersicht_bereich`, `_sektion_tabellen`,
`_F3_REVIEW_RE`, `_AUSLOESER_RE`, `_ausloeser_fehlt`, `HANS_UEBERSICHT_RE`) bleiben:
`park_wiedervorlage.py` importiert sie (Importvertrag-Test) und die Docwacht nutzt
`_erste_pos`; beide lesen Altbestand.

Aufruf (identisch aus jedem Ordner):
    python3 scripts/papier_check.py [--json]
"""

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import glob

# UTF-8-Defense (Vorhaben-Docs tragen ⬆/§/Umlaute; analog hygiene_checks.py)
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------------------
# Pfade — Code auf __file__ geankert; Arbeitsbaum und Papiere aus den Wurzeln
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wurzeln  # noqa: E402  (Papier-Wurzel und Papier-Namen)

# Code-Baum dieses Prüfers (Plugins u. a.).
CODE_ROOT = os.path.normpath(os.path.join(HERE, ".."))
# Arbeitsbaum (`workspace_root`): `regeln/` und der Git-Checkout für `gh`.
WORKSPACE_ROOT = os.path.normpath(wurzeln.arbeitsbaum())
# Papier-Wurzel (`papier_root`): KS_PAPIER_ROOT, sonst der Arbeitsbaum. Alle gelesenen Docs
# + ihre aufgelösten Link-Ziele liegen unter DIESEM Root — nicht unter --main-root.
REPO_ROOT = os.path.normpath(wurzeln.papier_basis())
DOCS = os.path.join(REPO_ROOT, "docs", "vorhaben")

# Wiederverwendung aus hygiene_checks.py (gleicher Ordner, harte Anforderung 2)
from hygiene_checks import (  # noqa: E402
    in_code_block, visible_length, BAUPLAN_STATUS_MARKER,
)
import ks_paths  # noqa: E402  (SYS-NEUTRAL-01 W-NEU-1b — profil-neutrale Pfade)
from start_hilfe import verborgen_kwargs  # noqa: E402  (kein Konsolenfenster)
import pfadliste  # noqa: E402  (V1a — Massenlisten als Datei statt Argumentfolge)

# Pfad-Klassifikation — DIE eine Definition für „was ist eine aktive Vorhaben-Doc,
# welchen Typ hat sie" (SYS-DOCFORM-01 W1). Dieser Melder hält KEINE eigene
# Zweitdefinition.
import papier_pfade  # noqa: E402
from papier_pfade import (  # noqa: E402
    doc_typ, ist_aktive_papier_doc, ist_papier_bauplan,
)

# Check H: die einzigen zwei typ-losen Docs, die es geben DARF (die beiden flachen
# Übersichts-Anker). Alles andere Typ-lose ist ein Befund, kein Freifahrtschein —
# sonst wäre die Namens-Norm mit einer flachen Ablage (`Papiere:vorhaben/SETUP_X.md`)
# trivial umgehbar (Codex-Gegencheck W-DOCFIX-CLI, Fund 3b).
NAMENS_NORM_AUSNAHMEN = {f"{wurzeln.REL_VORHABEN}/RENOVATION_PLAN.md",
                         f"{wurzeln.REL_VORHABEN}/RENOVATION_ARCHIV.md"}

# Altbestand-Lesehilfe (Hans-Übersicht in beiden gültigen Alt-Formen) und Vision-Anker-
# Marker für Check D. Die Hans-Übersicht ist über Check D und `DOC_FORM_PFLICHT_MARKER` wieder Pflicht;
# das Muster dient zusätzlich als Lesehilfe (`_hans_uebersicht_bereich`, park_wiedervorlage).
HANS_UEBERSICHT_RE = re.compile(r"^##\s+(?:Schicht\s*1\s*[—–\-]\s*)?Hans-Übersicht",
                                re.MULTILINE)
VISION_ANKER_RE = re.compile(r"^##\s+Vision-Anker", re.MULTILINE)

# Check A: Vorlagen-/Beispiel-Platzhalter, die absichtlich nicht existieren.
LINK_PLATZHALTER = {
    "BAUPLAN_X.md", "anderes.md", "x.svg", "y.md", "pfad.svg", "DATEI", "datei",
}

# Markdown-Link auf ein .md/.svg-Ziel: ](ziel.md) bzw. ](ziel.svg).
# Erfasst den PFAD-Teil auch bei Anker (#…), Query (?…), Titel (" …") oder
# umschließenden <…>: ](Z.md#a) ](Z.md?x) ](Z.md "t") ](<Z.md>).
LINK_RE = re.compile(r"\]\(\s*<?([^)>#?\s\"]+\.(?:md|svg))(?=[)#?\s\">])")

def aktive_docs(files=None):
    """Alle aktiven Vorhaben-Docs: flach in `Papiere:vorhaben/`, in `referenz/` und in der
    Tiefe `<bereich>/<nr>-<name>/`. Was „aktiv" heißt,
    entscheidet ausschließlich `papier_pfade.ist_aktive_papier_doc`.

    UNION-DISCOVERY über eine Allowlist (`discovery_wurzeln()`), bewusst KEIN
    `os.walk`: ein Walk würde `_archive`, `_hook_backup/` und `bench_data/`
    einsammeln und wäre tiefen-unbegrenzt — ein neuer Ordner käme still in den
    Prüf-Scope. Was nicht in der Allowlist steht, wird nicht geprüft, und das
    ist eine Entscheidung, kein Zufall.

    files=None → alle aktiven Docs (Voll-Scan). files=[…] → nur die Schnittmenge
    mit diesen Pfaden (Manifest-Scope für das harte Tor)."""
    if not os.path.isdir(DOCS):
        return []
    out = []
    for muster in papier_pfade.papier_globs():
        for full in sorted(glob.glob(os.path.join(REPO_ROOT, muster))):
            rel = _abs_to_repo_rel(full)
            if os.path.isfile(full) and rel is not None and ist_aktive_papier_doc(rel):
                out.append(full)
    if files is not None:
        out = _select_requested(out, files)
    return out


def _select_requested(active, files):
    """Schnittmenge active ∩ files. Match nur, wenn ein Eintrag EINDEUTIG auf eine
    aktive Vorhaben-Doc zeigt: repo-relativer/absoluter Pfad (auf __file__-verankertem
    REPO_ROOT normalisiert) ODER — falls ohne Verzeichnis — ein eindeutiger Basename.
    Nicht-Vorhaben-/fehlende/`.py`-Einträge (z.B. geloeschte Root-Docs, `scripts/x.py`)
    fallen STILL raus — bewusst kein Doc-Tor-Fund (Codex-Auflage gegen loses
    Basename-Matching)."""
    # DIESELBE konfigurierbare Wurzel wie aktive_docs/_abs_to_repo_rel/
    # _null_doc_diagnose — nicht neu aus HERE rechnen. In Produktion identisch
    # (REPO_ROOT == normpath(join(HERE, ".."))), aber ein lokaler HERE-Nachbau
    # ignorierte eine umgesetzte REPO_ROOT: dann matchte ein VOLLER repo-rel.
    # Manifest-Pfad (die Form, die das frühere Abschluss-Skript via --files-from lieferte) nicht
    # mehr die Discovery-Treffer → 0-Doc-Alarm. Ein Ort, eine Wurzel.
    repo_root = REPO_ROOT
    by_abs = {os.path.normcase(os.path.normpath(p)): p for p in active}
    by_base = {}
    for p in active:
        by_base.setdefault(os.path.basename(p).lower(), []).append(p)
    sel, seen = [], set()

    def _add(p):
        if p not in seen:
            seen.add(p)
            sel.append(p)

    for req in files or []:
        req_s = str(req).replace("\\", "/").strip()
        if not req_s:
            continue
        base = os.path.basename(req_s).lower()
        if "/" in req_s.strip("/"):  # hat Verzeichnis → exakter Pfad-Match, kein Basename-Raten
            for cand in (os.path.join(repo_root, req_s), req_s):
                key = os.path.normcase(os.path.normpath(cand))
                if key in by_abs:
                    _add(by_abs[key])
                    break
        else:  # bare Basename → nur wenn eindeutig
            cands = by_base.get(base, [])
            if len(cands) == 1:
                _add(cands[0])
    return sel


def _null_doc_diagnose(files, docs):
    """„0 Docs geprüft" — Alarm oder legitim? → Grund-String (Alarm) oder None (ok).

    Drei Fälle, die der alte Prüfer nicht unterscheiden konnte und darum ALLE
    still als „grün, keine Befunde" meldete:

      (a) Vollscan (files=None) findet 0 aktive Docs → ALARM. Kann nur heißen:
          Discovery kaputt oder der Ordner ist weg.
      (b) Manifest nennt mindestens einen Pfad, der eine aktive Vorhaben-Doc IST
          UND als Datei EXISTIERT, die Auswahl findet aber 0 → ALARM. Die Doc
          ist da, der Prüfer sieht sie nicht: Discovery kaputt. Genau der
          Mechanismus, mit dem die Umzugs-Wellen W2–W5 ungeprüft auf main
          gelandet wären (Manifest nennt den neuen Unterordner-Pfad, die
          Discovery kennt ihn nicht, `_select_requested` wirft ihn still raus).
      (c) Manifest nennt keinen einzigen EXISTIERENDEN Vorhaben-Pfad (nur `.py`,
          Archiv oder gelöschte Docs) → legitimer Skip.

    Die Unterscheidung (b)/(c) ist NUR über den Klassifikator möglich:
    `_select_requested` wirft Nicht-Treffer still raus und kann „gemeinter
    Vorhaben-Pfad, nicht gefunden" nicht von „gar kein Vorhaben-Pfad" trennen.

    WARUM DIE EXISTENZ-PROBE (Codex-Fund am W1-Bau): ohne sie hätte JEDE
    Archivierungs-/Löschungs-Welle exit 1 kassiert — ein gelöschtes Doc hat eine
    völlig gültige Pfad-Form, wird aber (zu Recht) nicht mehr gefunden. Der
    Alarm hätte legitime Abschlüsse fail-closed geblockt. Mit der Probe ist er
    zugleich SCHÄRFER: er feuert nur noch, wenn eine vorhandene Datei
    übersehen wird — und das ist immer ein Prüfer-Defekt, nie Absicht.

    GRENZEN, bewusst:
    * Ein Manifest-Tippfehler (`Papiere:vorhaben/GIBTESNICHT.md`) fällt in (c),
      ist also still. Er ist von einer Löschung nicht unterscheidbar, ohne die
      Löschungs-Liste zu kennen — und `--gate` kennt sie nicht. Ein toter Pfad
      fällt ohnehin über Check A auf.
    * (b) erkennt nur Einträge MIT Verzeichnis. Ein bloßer Basename ist für den
      Klassifikator kein Vorhaben-Pfad und fällt in (c). Manifest-Erzeuger
      (früheres Abschluss-Skript) liefern repo-relative Pfade — bare Basenames sind
      Handbetrieb."""
    if docs:
        return None
    if files is None:
        return (f"Vollscan fand 0 aktive Docs unter {wurzeln.REL_VORHABEN}/ — "
                "Discovery kaputt oder Ordner verschwunden")
    gemeint = []
    for f in files:
        rel = str(f).replace("\\", "/").strip()
        while rel.startswith("./"):
            rel = rel[2:]
        if not ist_aktive_papier_doc(rel):
            continue
        if os.path.isfile(os.path.join(REPO_ROOT, rel)):
            gemeint.append(rel)
    if gemeint:
        mehr = f" (+{len(gemeint) - 3} weitere)" if len(gemeint) > 3 else ""
        return (f"Manifest nennt {len(gemeint)} EXISTIERENDE Vorhaben-Doc(s), die die "
                f"Auswahl nicht fand: {', '.join(gemeint[:3])}{mehr} — die Datei ist "
                f"da, der Prüfer sieht sie nicht: Discovery kaputt?")
    return None  # (c) legitim


from contextvars import ContextVar
from pruef_sammlung import PruefSammlung

_sammlung = ContextVar("papier_fund_sammlung", default=None)


def _befund(check, datei, zeile, detail):
    fund = {"check": check, "datei": datei, "zeile": zeile, "detail": detail}
    sammlung = _sammlung.get()
    if sammlung is not None:
        if check in ("A", "D", "H", "O6"):
            sammlung.fund(fund)
        elif check == "Ausfall":
            sammlung.ausfaelle.append(detail)
    return fund


# ---------------------------------------------------------------------------
# Check A — tote Links
# ---------------------------------------------------------------------------
def check_a(path, text, *, exists_fn=os.path.exists):
    """Tote-Link-Check. `exists_fn` ist das Existenz-Prädikat (keyword-only): Default
    `os.path.exists` = Prüfung gegen den Arbeitsordner (unverändert, bit-gleich für alle
    Alt-Aufrufer). Der --gate-main-Modus injiziert stattdessen ein Prädikat, das gegen
    den künftigen main-Baum prüft. `#fragment`/`?query` sind schon durch LINK_RE aus
    group(1) ausgeschlossen — hier keine zusätzliche Abtrennung nötig."""
    befunde = []
    base_dir = os.path.dirname(path)
    for m in LINK_RE.finditer(text):
        if in_code_block(text, m.start()):
            continue  # Beispiel-/Vorlagen-Links in ```-Blöcken nicht prüfen
        ziel = m.group(1).strip()
        if ziel.startswith("http") or "<" in ziel:
            continue
        if os.path.basename(ziel) in LINK_PLATZHALTER:
            continue
        aufgeloest = os.path.normpath(os.path.join(base_dir, ziel))
        if not exists_fn(aufgeloest):
            zeile = text[:m.start()].count("\n") + 1
            befunde.append(_befund("A", os.path.basename(path), zeile,
                                   f"-> {ziel}"))
    return befunde

# ---------------------------------------------------------------------------
# Check D — Bauplan-Struktur (Hans-Übersicht + Vision-Anker), NUR *_bauplan.md
# ---------------------------------------------------------------------------
def _has_marker(regex, text):
    """True, wenn der Marker MINDESTENS einmal AUSSERHALB eines ```-Codeblocks steht.
    (Ein Marker nur in einem Beispiel-Fence zählt nicht — analog Check A/C, sonst
    Tor-Bypass; Codex-Fund.)"""
    return any(not in_code_block(text, m.start()) for m in regex.finditer(text))


def check_d(path, text, *, repo_root=None, melde_ausfall=None):
    """Für Baupläne (Reha SYS-SCHLANK-01 E2b, Weg A strikt):

    * Hans-Übersicht-Marker und Vision-Anker-Marker an JEDEM Bauplan
      (grep-objektiv, Codeblock-gefiltert; wie vor #1328).
    * neue Baupläne (nicht auf `main`): Ziel-Karte (`_check_d_zielfaden`) und
      Kopf-Feld `**Ticket:** #<n>` (`_check_d_planform`).
    Andere Doc-Typen sind ausgenommen.

    TYP-basiert statt namensform-basiert (`papier_pfade.ist_papier_bauplan`).
    (Die alte Bedingung ist hier bewusst NICHT ausgeschrieben: Check G greppt
    reinen Text und kann Prosa nicht von Code unterscheiden. Historie steht im Bauplan.)"""
    rel = _abs_to_repo_rel(path, repo_root=repo_root)
    if rel is None or not ist_papier_bauplan(rel):
        return []
    name = os.path.basename(path)
    befunde = []
    def marker(regex, titel):
        return ([] if _has_marker(regex, text) else
                [_befund("D", name, None, f"kein `## {titel}`-Marker")])
    for pruefung in (
        lambda: marker(HANS_UEBERSICHT_RE, "Hans-Übersicht"),
        lambda: marker(VISION_ANKER_RE, "Vision-Anker"),
        lambda: _check_d_zielfaden(path, name, text),
        lambda: _check_d_planform(path, name, text),
    ):
        try:
            befunde.extend(pruefung())
        except Exception as exc:  # D-Teilgrenze nur fuer den Gate-Sammelauftrag
            if melde_ausfall is None:
                raise
            melde_ausfall(exc)
    return befunde


def _check_d_zielfaden(path, name, text):
    """SYS-ZIELFADEN-01 W1 — ein Bauplan, den es auf main noch nicht gibt, trägt
    Ziel-Karte (+ Versuchsobjekt-Zeile). KEINE eigene Regex-Kopie: dieselbe Funktion
    wie der Graph-Doku-Knoten — `gate_vorflug.zielfaden_tor_defekte`, inkl.
    Altbestand-Ausnahme H1. Ist das Prüf-Modul nicht ladbar oder main nicht
    befragbar, meldet der Melder einen Ausfall (kein bewiesener D-Fund)."""
    try:
        import gate_vorflug  # HERE liegt bereits in sys.path (siehe Kopf)
        fehlend, warnung = gate_vorflug.zielfaden_tor_defekte("bauplan", text, path)
    except (ImportError, AttributeError) as exc:
        return [_befund("Ausfall", name, None,
                        f"Ziel-Karten-Prüfung nicht ladbar ({type(exc).__name__}: {exc})")]
    befunde = []
    if warnung:
        return [_befund("Ausfall", name, None,
                        f"{warnung}; unbewiesen: {', '.join(fehlend)}")]
    for teil in fehlend:
        befunde.append(_befund("D", name, None,
                               f"neuer Bauplan ohne {teil} (SYS-ZIELFADEN-01 W1)"))
    return befunde


def _check_d_planform(path, name, text):
    """Reha SYS-SCHLANK-01 E2b — Pflicht neuer Baupläne über `gate_vorflug.
    planform_tor_defekte`: ein neues Papier (nicht auf `main`) ohne das
    Kopf-Feld `**Ticket:** #<n>` ist ein Mangel (die Plan-Form-Weiche ist
    entfallen, Weg R; D6 — `check_k` bleibt draußen). Nicht ladbar oder
    main nicht befragbar: laut als Ausfall, nicht als bewiesener D-Fund."""
    try:
        import gate_vorflug  # HERE liegt bereits in sys.path (siehe Kopf)
        fehlend, warnung = gate_vorflug.planform_tor_defekte(text, path)
    except (ImportError, AttributeError) as exc:
        return [_befund("Ausfall", name, None,
                        f"Plan-Form-Prüfung nicht ladbar ({type(exc).__name__}: {exc})")]
    befunde = []
    if warnung:
        return [_befund("Ausfall", name, None,
                        f"{warnung}; unbewiesen: {', '.join(fehlend)}")]
    for teil in fehlend:
        befunde.append(_befund("D", name, None, teil))
    return befunde

# ---------------------------------------------------------------------------
# Altbestand-Lesehilfen (bleiben: park_wiedervorlage-Importvertrag, Docwacht)
# ---------------------------------------------------------------------------
_H2_RE = re.compile(r"^##\s+", re.MULTILINE)


def _erste_pos(regex, text):
    """Start-Offset des ersten Marker-Treffers AUSSERHALB eines ```-Blocks (wie
    `_has_marker`, nur mit Position statt bool), sonst None."""
    for m in regex.finditer(text):
        if not in_code_block(text, m.start()):
            return m.start()
    return None


def _hans_uebersicht_bereich(text):
    """(start_offset, end_offset) der Hans-Übersicht-Sektion (Überschrift bis zur
    nächsten `## `-Überschrift oder EOF), Codeblock-gefiltert; None wenn kein
    Hans-Übersicht-Marker da ist (das meldet bereits `check_d`)."""
    start = _erste_pos(HANS_UEBERSICHT_RE, text)
    if start is None:
        return None
    for m in _H2_RE.finditer(text, start + 1):
        if not in_code_block(text, m.start()):
            return (start, m.start())
    return (start, len(text))


def _sektion_tabellen(zeilen, von_idx, bis_idx):
    """Tabellen-Blöcke im Zeilen-Bereich [von_idx, bis_idx) → Liste von Dicts
    `{"kopf": [zellen], "daten": [(zeilen_no_1basiert, [zellen]), ...]}`.
    Erste `|`-Zeile eines Blocks = Kopf, zweite = Trennzeile (`|---|`, übersprungen),
    Rest = Datenzeilen. Ein-Werkzeug-Zellzerlegung (Split auf `|`) — dieselbe
    Grenze-Idee wie `_tabellenblock_zeilen`, aber pro Zelle statt pro Zeile."""
    bloecke, akt = [], None
    for idx in range(von_idx, min(bis_idx, len(zeilen))):
        if zeilen[idx].lstrip().startswith("|"):
            cells = [c.strip() for c in zeilen[idx].strip().strip("|").split("|")]
            if akt is None:
                akt = {"kopf": cells, "daten": [], "_trenn": False}
            elif not akt["_trenn"]:
                akt["_trenn"] = True                     # Trennzeile |---|
            else:
                akt["daten"].append((idx + 1, cells))
        elif akt is not None:
            bloecke.append(akt)
            akt = None
    if akt is not None:
        bloecke.append(akt)
    return bloecke

def etappen_zeichen(text):
    """W3: Status-Zeichen aus denselben Tabellen wie offene_etappen, nie aus Prosa."""
    bereich = _hans_uebersicht_bereich(text)
    if bereich is None:
        return []
    zeichen = []
    for blk in _sektion_tabellen(text.split("\n"), text[:bereich[0]].count("\n"),
                                text[:bereich[1]].count("\n") + 1):
        spalte = next((ci for ci, h in enumerate(blk["kopf"])
                       if re.sub(r"[*_`\s]", "", h).lower() in ("status", "zustand")), None)
        if spalte is not None:
            for _, cells in blk["daten"]:
                if spalte < len(cells):
                    zeichen.extend(m for m in _STATUS_MARKER if m in cells[spalte])
    return zeichen


def offene_etappen(text):
    """E7.11l: Namen aller Etappen der Hans-Übersicht, deren `Status`-Zelle (Spalte wie in `check_k`)
    📋, 🔜 oder 🔶 trägt; Name = erste andere Zelle der Zeile. Jede Tabelle mit Status-Spalte zählt.
    Ohne Hans-Übersicht oder Status-Spalte: leer."""
    bereich = _hans_uebersicht_bereich(text)
    if bereich is None:
        return []
    zeilen = text.split("\n")
    offen = []
    for blk in _sektion_tabellen(zeilen, text[:bereich[0]].count("\n"), text[:bereich[1]].count("\n") + 1):
        spalte = next((ci for ci, h in enumerate(blk["kopf"])
                       if re.sub(r"[*_`\s]", "", h).lower() in ("status", "zustand")), None)
        if spalte is None:
            continue
        for zno, cells in blk["daten"]:
            if spalte < len(cells) and any(mk in cells[spalte] for mk in _OFFEN_MARKER):
                name = next((c for ci, c in enumerate(cells) if ci != spalte and c), "")
                offen.append(re.sub(r"[*`]", "", name) or f"Zeile {zno}")
    return offen


def check_h(path, *, repo_root=None):
    """Namens-Norm: trägt die Datei das Typ-Präfix, das ihr Ordner verlangt?

    Wurzel (W-DOCFIX-CLI 2026-07-20): `kanon_name_ok` existierte längst in
    `papier_pfade`, wurde aber von KEINEM Wächter aufgerufen — nur in den
    Selbsttests der Pfad-Module. Folge, real eingetreten: ein Referenz-Doc lag
    als `SETUP_W-NEU-5_Codex-Trust.md` im `referenz/`-Ordner. `SETUP_` ist kein
    zulässiger Typ; das Dauerwissen darin (Codex schreibt · Codex-Hook wird bei
    `codex exec` nicht durchgesetzt) war damit unter einem Namen abgelegt, unter
    dem niemand sucht — während die beiden norm-benannten CLI-Referenzen die
    dadurch widerlegten Alt-Aussagen behielten und als Fakt zitiert wurden.

    Objektiv + erreichbar-grün: bei Einführung 0 Verstöße über 56 aktive Docs
    (54 typisiert + 2 Anker-Ausnahmen; von Codex unabhängig nachgemessen und
    bestätigt) — der grüne Zustand ist real erreichbar, der Check ist also kein
    toter Dauer-Alarm (`feedback_pruefer_gruen_muss_erreichbar_sein`).

    Typ-lose Docs sind NICHT pauschal frei: erlaubt sind nur die zwei flachen
    Übersichts-Anker (`NAMENS_NORM_AUSNAHMEN`). Jedes andere typ-lose Doc ist ein
    Befund — sonst wäre die Norm durch flache Ablage umgehbar (Codex-Fund 3b)."""
    rel = _abs_to_repo_rel(path, repo_root=repo_root)
    if rel is None:
        return []
    if rel in NAMENS_NORM_AUSNAHMEN:
        return []
    name = os.path.basename(path)
    typ = doc_typ(rel)
    if typ is None:
        return [_befund("H", name, None,
                        "kein erkennbarer Doc-Typ (weder Typ-Präfix noch Typ-Ordner) — "
                        "gehört in einen Typ-Ordner mit passendem Präfix "
                        "(regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Namenskonvention)")]
    if papier_pfade.kanon_name_ok(typ, name):
        return []
    erwartet = typ.upper() + "_"
    return [_befund("H", name, None,
                    f"Namens-Norm verletzt: Typ `{typ}` verlangt Präfix "
                    f"`{erwartet}` (regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Namenskonvention)")]

# Park-Form im Stand-/Status-Text (Altbestand-Lesehilfe, park_wiedervorlage)
# `Review JJJJ-MM-TT` irgendwo im Stand-Feld. Case-insensitiv: ein klein geschriebenes
# `review 2026-09-01` trägt dieselbe Information — ein Melder, der an der Groß-
# schreibung anschlägt, erzeugt nur Rauschen.
_F3_REVIEW_RE = re.compile(r"review\s+\d{4}-\d{2}-\d{2}", re.IGNORECASE)

# STRIKTE Form eines Review-SEGMENTS (§2d, W-DOCWACHT-F2-WAECHTER Fund B): das
# ganze Segment darf — nach Entfernen der Markdown-Auszeichnung — NUR aus
# `Review JJJJ-MM-TT` bestehen (Anker `^…$`). `_F3_REVIEW_RE` (search) prüft
# bloß, DASS ein Review-Datum vorkommt, und ließ Zusatztext hinter dem Datum im
# selben Segment (`Review 2026-12-01 Zusatztext`) durchrutschen.
_F3_REVIEW_STRIKT_RE = re.compile(r"^\s*Review\s+\d{4}-\d{2}-\d{2}\s*$", re.IGNORECASE)


# Auslöser-/Trigger-Beleg im Stand-Feld (SYS-PLANORDNUNG-01 W3). Wie `_F3_REVIEW_RE`
# BEWUSST NUR FORMAL: „steht ein Auslöser da, mit einem echten Wort dahinter?" — ob
# der Grund taugt, beurteilt kein Skript. Zwei Härtungen aus dem Plan-Gegencheck:
#   (R1) ein ECHTES Wort als Wert verlangen (Buchstabe/Ziffer), nicht bloß `\S`:
#        `Auslöser: —` / `Auslöser: .` sind KEIN Auslöser.
#   (R2) Markdown-Auszeichnung um Label UND Wert tolerieren: der Bestand schreibt
#        `**Trigger:**` (fett) / `*Auslöser:*` (kursiv) — ein naiver Ansatz bräche an
#        den `*`/`_` direkt nach dem Doppelpunkt und blockte eine gültige Zeile.
#   (R3) Backtick-/Anführungs-umschlossene Werte tolerieren: der Bestand schreibt
#        `**Trigger:** `agy`-Version` (Wert in Backticks) / auch gerade und
#        typografische Anführungszeichen — das geforderte Wort-Zeichen darf hinter
#        einem solchen Umschließer stehen. Rein verhaltens-erweiternd: blockt nichts,
#        was vorher durchging (der Wort-Anker bleibt).
_AUSLOESER_RE = re.compile(
    r"""[*_]{0,2}(?:Auslöser|Ausloeser|Trigger)[*_]{0,2}:\s*[*_ `'"„""‚''«»]*[0-9A-Za-zÄÖÜäöüß]""",
    re.IGNORECASE)


def _ausloeser_fehlt(stand) -> bool:
    """True, wenn im `Stand`-Text KEIN belegter Auslöser/Trigger steht (Wort dahinter).
    Reine Formprüfung, kein Zustands-/main-Wissen — unit-testbar, crasht nie."""
    return not _AUSLOESER_RE.search(str(stand or ""))

# ---------------------------------------------------------------------------
# Check F6 — Hinweis: Papier eines GESCHLOSSENEN Tickets liegt aktiv (W-ABBAU-6)
#
# Zuordnung Papier → Ticket: das Kopf-Feld `**Ticket:** #<n>[, #<m>]` vor der ersten
# `## ` (`gate_vorflug.ticket_nummern`, dieselbe Quelle wie die Pflicht der neuen Form).
# Zustand: GitHub über `gh issue list` (Muster `park_wiedervorlage.gh_abruf_standard`),
# nicht mehr die eingefrorene Ticket-Tabelle. ADVISORY: zählt nie in die Gate-Summe.
#
# Werte (keine stillen Limits, Plan W-ABBAU-6 „Werte und Grenzen“):
#   * F6_GH_LIMIT = 1000 — Quelle: gemessen 216 Issues am 2026-11-03; ein F6-Lauf mit
#     Limit 1000 am 2026-11-28 endete ohne `skip` (also unter 1000 Issues). Konsequenz:
#     liefert die Antwort so viele Einträge wie das Limit, meldet F6 `skip`
#     („womöglich abgeschnitten“), nie ein Teil-`ok`.
#   * keine Zeitgrenze (Kern „Lebenszeichen vor Stoppuhr“, Vorbild park_wiedervorlage):
#     hängt `gh`, hängt der Lauf, bis der Aufrufer abbricht.
#   * `gh` fehlt, kein Netz, keine Anmeldung, Exit ≠ 0, kein JSON → `skip` mit Grund.
# ---------------------------------------------------------------------------
F6_GH_LIMIT = 1000
F6_ARCHIV_SEGMENT = "_archive"


# ---------------------------------------------------------------------------
# Check K — Sauberkeit der Bauplan-Hans-Übersicht + Kopfzeile
#   (F2-Wächter, W-DOCWACHT-F2-WAECHTER; entparkt + geschärft aus dem früheren
#    DOCWACHT-W4). Reha E2b (D6): die Kennung "K" zählt NICHT in die --gate-
#    objektiv-Summe; der Docwacht-Kern ruft check_k, --gate nicht.
#
# NUR für Baupläne (`ist_papier_bauplan`); Konzepte/Referenzen/Memos sind
# ausgenommen — ein Konzept trägt kein Wellen-Konstrukt, also keinen Tabellen-/
# Legende-/Zell-/Status-Check (MEMO_DOCWACHT-Formstandard §F2 Punkt 5,
# `BAUPLAN_SYS-DOCWACHT-01.md:139`). Rein MECHANISCH: KEINE semantische
# Notiz-Erkennung (Kontext-Punkt 5 des Auftrags).
#
# Fünf Regeln (MEMO_DOCWACHT-Formstandard §2 wörtlich + §F2):
#   1 Kopfzeile ist EINE physische Zeile (kein `<br>`, keine Fortsetzung).
#     Kopfblock vor der ersten H2: echte **Label:**-Metadaten, verankert an
#     Stand, sonst Owner/Bearbeiter (zitierte Owner-Altform bleibt lesbar).
#     Navigation ist kein Kopf. Bei getrenntem Stand/Bearbeiter beginnt der
#     Block an der ersten benachbarten Metadatenzeile; die zweite wird als
#     Fortsetzung gemeldet. Quelle: regeln/vorlage_bauplan_header.md:17
#     ("STRIKT 1 Zeile"). Kein Kopf = keine Präsenz-Meldung.
#   2 Kein Datum in einer Kopf-Zelle außer hinter `Stand:`.
#     Datumsbestandteile in Markdown-Linktext/-ziel sind Verweise, keine
#     Kopf-Datumsangaben; sie werden vor Zellzerlegung und Datumssuche entfernt.
#   3 Kein Zeilenumbruch/keine Aufzählung in einer Zelle der Hans-Übersicht.
#   4 `Status`-Zelle nur aus dem Marker-Satz ✅/🔜/📋/⏸; bei ⏸ der Pflicht-
#     Zusatz `Auslöser: <Wort> · Review JJJJ-MM-TT`. Die Park-FORM prüft
#     `_ausloeser_fehlt` + `_F3_REVIEW_RE` (weiter unten definiert) — DIESELBE
#     Vokabel-Quelle wie F3, NICHT das ticket-tabellen-gebundene Publish-Tor
#     die absorbed Neu-Geparkt-Prüfung (reine Formprüfung auf dem
#     Zellen-String, kein Zustands-/main-Wissen).
#   5 Vision-Karte vorhanden (Präsenz deckt bereits `check_d` ab — hier NICHT
#     doppelt gemeldet), Reihenfolge Hans-Übersicht → Vision, 6-Marker-Legende.
#
# Datums-Ausnahme (Hans-Entscheid 2026-09-10, Kontra-R1): das `Review
# JJJJ-MM-TT` im Park-Marker ist die EINZIGE erlaubte Datums-Angabe in einer
# `Status`-Zelle — jedes andere Datum bleibt ein Fund.
# ---------------------------------------------------------------------------
_STATUS_MARKER = BAUPLAN_STATUS_MARKER
_OFFEN_MARKER = tuple(m for m in _STATUS_MARKER if m not in ("✅", "⏸", "⭕"))   # 🔜 📋 🔶
_ISO_DATUM_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# Zeilenumbruch/Aufzählung IN einer Tabellenzelle: eine Markdown-Tabellenzeile
# IST eine physische Zeile — ein echter Umbruch/eine Liste in der Zelle geht nur
# über HTML (`<br>`, `<ul>/<ol>/<li>`). Genau diese Signale greift Regel 3.
_ZELL_UMBRUCH_RE = re.compile(r"<\s*br\b|<\s*/?\s*[uo]l\b|<\s*li\b", re.IGNORECASE)
_KOPF_LABEL_RE = re.compile(r"[*_`\s]*([^:*`\n]+?)\s*:")


def _kopfzeile_zellen(zeile):
    """Die `·`-getrennten Zellen einer Kopfzeile → Liste `(label, roh)`.
    `label` = Text vor dem ersten `:` (Markdown-Auszeichnung `*`/`` ` `` entfernt),
    leer wenn die Zelle kein `Label:` trägt. Reine Formzerlegung, crasht nie."""
    zellen = []
    roh = zeile.lstrip()
    if roh.startswith(">"):
        roh = roh[1:]
    for teil in roh.split("·"):
        t = teil.strip()
        if not t:
            continue
        m = _KOPF_LABEL_RE.match(t)
        zellen.append((m.group(1).strip() if m else "", t))
    return zellen


def _status_marker_maengel(zelle):
    """Mängel EINER `Status`-Zelle als Klartext-Liste (leer = sauber). Rein formal:
    ✅/🔜/📋/🔶/⭕ = nur der Marker; ⏸ = Marker + Park-Form (`Auslöser`/`Review`), und
    das `Review`-Datum ist das EINZIGE erlaubte Datum in der Zelle."""
    kern = re.sub(r"[*_`\s]", "", zelle)
    if "⏸" in zelle:
        m = []
        # Segment-Zerlegung EINMAL (Split auf `·`) — Anwesenheits-Prüfung UND
        # Rest-Check teilen dieselbe Logik, keine widersprüchliche Doppel-Definition.
        segmente = zelle.split("·")
        # Anwesenheit STRIKT: das Review-Datum zählt nur, wenn ein EIGENES
        # `·`-Segment (nach Markup-Bereinigung) NUR aus `Review JJJJ-MM-TT` besteht
        # (W-DOCWACHT-F2-WAECHTER Fund B). `_F3_REVIEW_RE.search(zelle)` über die
        # ganze Zelle ließ ein Review-Datum IM Auslöser-Segment (`Auslöser: Review
        # 2026-12-01`) fälschlich als vorhanden durchgehen.
        hat_review_segment = any(
            _F3_REVIEW_STRIKT_RE.match(re.sub(r"[*_`]", "", seg)) for seg in segmente
        )
        if _ausloeser_fehlt(zelle):
            m.append("ohne `Auslöser: <Wort>`")
        if not hat_review_segment:
            m.append("ohne `Review JJJJ-MM-TT`")
        if _ISO_DATUM_RE.search(_F3_REVIEW_RE.sub("", zelle)):
            m.append("unerlaubtes Datum (in einer Status-Zelle nur `Review JJJJ-MM-TT`)")
        maengel = [f"Park-Status `⏸` {', '.join(m)} (§2d)"] if m else []
        # Rest-Check (§2d/§2c): geprüft wird STRIKT die Marke (⏸/`Park`), die
        # Review-FORM und das Fehlen zusätzlicher `·`-Segmente. Das Auslöser-Segment
        # erlaubt BEWUSST mehrere Wörter (freier Trigger-Text wie `gate_vorflug frei`),
        # daher wird Zusatztext IM Auslöser-Segment hier nicht unterschieden —
        # anders als beim Review-Segment.
        # Segment-weise (Split auf `·`): jedes `·`-Segment ist entweder die
        # ⏸/`Park`-Marke, das (mehrwörtige) Auslöser-Segment oder das Review-Segment.
        # Das Review-Segment wird STRIKT geprüft (`_F3_REVIEW_STRIKT_RE` auf dem
        # markup-bereinigten Segment): Zusatztext hinter dem Datum im selben Segment
        # (`Review 2026-12-01 Zusatztext`, ohne `·`) zählt als Rest — `_F3_REVIEW_RE`
        # (search) ließ ihn früher durch. Bleibt ein anderes Segment mit echtem
        # Wort-Zeichen übrig (z.B. `· Historie: …`), trägt die Zelle mehr als die
        # Pflichtform.
        for seg in segmente:
            if _AUSLOESER_RE.search(seg):
                continue                                   # Auslöser-Segment: freier Trigger-Text
            if _F3_REVIEW_RE.search(seg):
                if not _F3_REVIEW_STRIKT_RE.match(re.sub(r"[*_`]", "", seg)):
                    maengel.append(f"Park-Status trägt mehr als die Pflichtform: `{zelle}` (§2d)")
                    break
                continue                                   # Review-Segment: strikt `Review JJJJ-MM-TT`
            rest = re.sub(r"[*_`\s]", "", seg).replace("⏸", "")
            rest = re.sub(r"park", "", rest, flags=re.IGNORECASE)   # das Wort `Park` ist erlaubt
            if re.search(r"[0-9A-Za-zÄÖÜäöüß]", rest):
                maengel.append(f"Park-Status trägt mehr als die Pflichtform: `{zelle}` (§2d)")
                break
        return maengel
    if kern.replace("\ufe0f", "") in _STATUS_MARKER:
        return []
    if any(mk in zelle for mk in _STATUS_MARKER):
        return [f"Status-Zelle trägt mehr als den Marker: `{zelle}` — "
                "erlaubt nur ✅/🔜/📋/⏸/🔶/⭕ (§2c)"]
    return [f"Status-Zelle ohne erlaubten Marker (✅/🔜/📋/⏸/🔶/⭕): `{zelle}` (§2c)"]


_KOPF_LABEL_ZIEL_RE = re.compile(r"\b(?:Owner|Bearbeiter)\s*:")
_KOPF_LABEL_ZIEL = ("owner", "bearbeiter")
_KOPF_ZELLE_RE = re.compile(r"^\*\*([^*:\n]+?)\s*:\*\*")
# Altform: ganzer Status-Wert fett, Owner als unformatierte Zelle dahinter.
# Nur als Kopf-Anker, niemals als allgemeine Fortsetzungs-Erkennung verwenden.
_KOPF_OWNER_ALTFORM_RE = re.compile(
    r"^>\s*\*\*[^*:\n]+:.*\*\*\s*(?:Owner|Bearbeiter)\s*:"
)
_KOPF_LINK_START_RE = re.compile(r"!?\[(?:\\.|[^\]\\])*\]\(")


def _kopf_ohne_links(zeile):
    """Inline-Markdown-Verweise ausblenden, auch Ziele mit Klammern/Titel.
    Unvollständige Links bleiben Text. Keine Änderung am allgemeinen Link-Check.
    """
    teile, pos = [], 0
    for m in _KOPF_LINK_START_RE.finditer(zeile):
        if m.start() < pos:
            continue
        ende, tiefe = m.end(), 1
        while ende < len(zeile) and tiefe:
            if zeile[ende] == "\\":
                ende += 2
                continue
            if zeile[ende] == "(":
                tiefe += 1
            elif zeile[ende] == ")":
                tiefe -= 1
            ende += 1
        if tiefe:
            continue
        teile.extend((zeile[pos:m.start()], " "))
        pos = ende
    teile.append(zeile[pos:])
    return "".join(teile)


_KOPF_CODE_TOKEN_RE = re.compile(r"`([^`\n]+)`")
_KOPF_PFAD_ENDUNGEN = (".md", ".py", ".json", ".txt", ".log", ".out")


def _kopf_ohne_pfad_code(zeile):
    """Inline-Code-Token, die ein Pfad oder Dateiname sind (enthalten `/` oder
    `\\` oder enden auf eine Datei-Endung), durch Leerzeichen ersetzen: ein Datum
    DARIN ist Dateinamen-Bestandteil, keine Datums-Aussage (Audit Runde 1,
    BAUPLAN_W-ORIENT-ANZEIGE-1.md:5 — Fehlalarm „Datum in Nicht-Stand-Zelle").
    Ein Code-Token, das selbst nur ein Datum ist (z. B. `2026-09-23`), bleibt
    stehen. Reine Formsuche auf einer Zeile; Regel 1a/1b und die Kopf-Auswahl
    werden nicht berührt."""
    teile, pos = [], 0
    for m in _KOPF_CODE_TOKEN_RE.finditer(zeile):
        token = m.group(1)
        if ("/" not in token and "\\" not in token
                and not token.lower().endswith(_KOPF_PFAD_ENDUNGEN)):
            continue
        teile.extend((zeile[pos:m.start()], " "))
        pos = m.end()
    teile.append(zeile[pos:])
    return "".join(teile)


def _kopf_metadaten(zeile):
    """Echte erste **Label:**-Zelle; Navigation niemals Metadaten."""
    roh = _kopf_ohne_links(zeile).lstrip()
    if roh.startswith(">"):
        roh = roh[1:].lstrip()
    if roh.startswith(("🧭", "⬆")):
        return None
    return _KOPF_ZELLE_RE.match(roh)


def _kopfzeile_index(text):
    """Zeilen-Index (0-basiert, wie `text.splitlines()`) der Kopfzeile oder None.
    Stand-Zelle hat Vorrang vor Owner/Bearbeiter. Der Anfang unmittelbar
    benachbarter Metadaten gehört dazu, auch wenn Stand erst danach steht.
    Navigation, Prosa und Codebeispiele zählen nicht. Reine Formsuche.
    """
    h2_pos = _erste_pos(_H2_RE, text)
    grenze = len(text) if h2_pos is None else h2_pos
    pos = 0
    kandidaten, stand, owner = {}, None, None
    for i, z in enumerate(text.splitlines(keepends=True)):
        if pos >= grenze:
            break
        roh = z.rstrip("\r\n")
        sichtbar = _kopf_ohne_links(roh)
        altform = _KOPF_OWNER_ALTFORM_RE.match(sichtbar.lstrip())
        if (_kopf_metadaten(roh) or altform) and not in_code_block(text, pos):
            kandidaten[i] = roh
            labels = [label.lower() for label, _ in
                      _kopfzeile_zellen(_kopf_ohne_links(roh))]
            if "stand" in labels and stand is None:
                stand = i
            if owner is None and (any(label in _KOPF_LABEL_ZIEL for label in labels)
                                  or (roh.lstrip().startswith(">")
                                      and _KOPF_LABEL_ZIEL_RE.search(
                                          _kopf_ohne_links(roh)))):
                owner = i
        pos += len(z)
    idx = stand if stand is not None else owner
    if idx is None:
        return None
    while stand is not None and idx - 1 in kandidaten:
        idx -= 1
    return idx


def check_k(path, text, *, repo_root=None):
    """Sauberkeits-Wächter der Bauplan-Hans-Übersicht + Kopfzeile (Kennung "K").
    Siehe Block-Kommentar oben. Nur Baupläne; rein mechanisch. Reha E2b (D6):
    blockierend war er im alten Landen-Tor (`papier_check --gate`, Vor-#1328); er wird
    heute NICHT in `run`/`--gate` gehängt (D6) — das Landen prüft die Docwacht
    und `papier_check --gate` bereits; der Docwacht-Kern ruft ihn nur. Der
    Claim-Vergleich `base=` entfiel mit `--base` (#1328)."""
    rel = _abs_to_repo_rel(path, repo_root=repo_root)
    if rel is None or not ist_papier_bauplan(rel):
        return []
    name = os.path.basename(path)
    befunde = []
    zeilen = text.splitlines()

    # --- Kopfblock: echte Metadaten vor H2, an Stand/Owner/Bearbeiter verankert.
    #     Fehlt sie, prüft Regel 1/2 nichts (Kopfzeilen-PRÄSENZ ist nicht Auftrag
    #     dieses Wächters). ---
    kopf_idx = _kopfzeile_index(text)
    if kopf_idx is not None:
        kopf_indices = [kopf_idx]
        j = kopf_idx + 1                                                  # Regel 1b
        while j < len(zeilen):
            if not zeilen[j].strip():
                j += 1
                continue
            nz = _kopf_ohne_links(zeilen[j])
            if not _kopf_metadaten(nz) or "·" not in nz:
                break
            kopf_indices.append(j)
            befunde.append(_befund("K", name, j + 1,
                                   "Kopfzeile auf einer "
                                   + ("zweiten " if len(kopf_indices) == 2 else "weiteren ")
                                   + ("`>`-Zeile " if zeilen[j].lstrip().startswith(">")
                                      else "Zeile ")
                                   + "fortgesetzt — STRIKT eine Zeile (§2a)"))
            j += 1
        for idx in kopf_indices:
            kopf, kopf_no = _kopf_ohne_links(zeilen[idx]), idx + 1
            if re.search(r"<\s*br\b", kopf, re.IGNORECASE):               # Regel 1a
                befunde.append(_befund("K", name, kopf_no,
                                   "Kopfzeile: erzwungener Zeilenumbruch (`<br>`) — "
                                   "die Kopfzeile ist STRIKT eine Zeile (§2a)"))
            zellen = [(label, _kopf_ohne_pfad_code(roh))                  # Regel 2: Inline-Code-Pfade maskieren
                      for label, roh in _kopfzeile_zellen(kopf)]
            schlechte = [f"{label or '(ohne Label)'} ({', '.join(_ISO_DATUM_RE.findall(roh))})"
                     for label, roh in zellen
                     if _ISO_DATUM_RE.search(roh) and label.lower() != "stand"]
            if schlechte:
                befunde.append(_befund("K", name, kopf_no,
                                   "Kopfzeile: Datum in Nicht-`Stand:`-Zelle(n): "
                                   + "; ".join(schlechte)
                                   + " — Datum gehört allein hinter `Stand:` (§2a)"))

    # --- Hans-Übersicht-Sektion (Regel 3/4 + Legende) ---
    bereich = _hans_uebersicht_bereich(text)
    if bereich is not None:
        b_start, b_end = bereich
        von = text[:b_start].count("\n")
        bis = text[:b_end].count("\n") + 1
        bloecke = _sektion_tabellen(zeilen, von, bis)

        for blk in bloecke:                                               # Regel 3
            for zno, cells in blk["daten"]:
                if any(_ZELL_UMBRUCH_RE.search(c) for c in cells):
                    befunde.append(_befund("K", name, zno,
                                           "Tabellenzelle mit Zeilenumbruch/Aufzählung "
                                           "(`<br>`/`<li>`) — eine Zelle = ein Label (§2c)"))

        status_blk = status_col = None                                    # Regel 4
        for blk in bloecke:
            for ci, h in enumerate(blk["kopf"]):
                if re.sub(r"[*_`\s]", "", h).lower() in ("status", "zustand"):
                    status_blk, status_col = blk, ci
                    break
            if status_blk is not None:
                break
        if status_blk is not None:
            for zno, cells in status_blk["daten"]:
                if status_col < len(cells):
                    for msg in _status_marker_maengel(cells[status_col]):
                        befunde.append(_befund("K", name, zno, msg))

        sektion = text[b_start:b_end]                                     # Regel 5b
        if not any(re.search(r"Legende", ln, re.IGNORECASE)
                   and all(mk in ln for mk in _STATUS_MARKER)
                   for ln in sektion.splitlines()):
            befunde.append(_befund("K", name, von + 1,
                                    "keine 6-Marker-Legende (✅ 🔜 📋 ⏸ 🔶 ⭕) in der "
                                   "Hans-Übersicht (§2c)"))

    hu = _erste_pos(HANS_UEBERSICHT_RE, text)                             # Regel 5a
    vi = _erste_pos(VISION_ANKER_RE, text)
    if hu is not None and vi is not None and vi < hu:
        befunde.append(_befund("K", name, text[:vi].count("\n") + 1,
                               "Reihenfolge: `## Vision-Anker` steht VOR "
                               "`## Hans-Übersicht` (§2c)"))
    # 250 sichtbare Zeichen: derselbe bestehende Laengen-Zweig wie Bau-Hygiene.
    if kopf_idx is not None:
        laenge = visible_length(zeilen[kopf_idx])
        if laenge > 250:
            befunde.append(_befund("K-hinweis", name, kopf_idx + 1,
                                   f"Kopfzeile zu lang: sichtbar {laenge} > 250 Zeichen (Hinweis, kein Tor)"))
    return befunde


def f6_gh_abruf():
    """Echter Abruf: `gh issue list --state all --limit F6_GH_LIMIT --json number,state`
    im Arbeitsbaum (Git-Checkout, nie die Papierablage). Rückgabe: geparste JSON-Liste. Jeder Fehler (gh fehlt,
    Exit ≠ 0, kein JSON) endet als RuntimeError mit Grund — `check_f6` macht daraus
    `skip`. Kein Netzwerk-Code im Prüfer selbst."""
    befehl = ["gh", "issue", "list", "--state", "all", "--limit", str(F6_GH_LIMIT),
              "--json", "number,state"]
    try:
        r = subprocess.run(befehl, cwd=WORKSPACE_ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                           **verborgen_kwargs())
    except OSError as exc:
        raise RuntimeError(f"`gh` nicht ausführbar ({type(exc).__name__}: {exc})") from exc
    if r.returncode != 0:
        grund = (r.stderr or r.stdout or "").strip().splitlines()
        raise RuntimeError(f"`gh issue list` Exit {r.returncode}: "
                           f"{grund[-1] if grund else 'ohne Meldung'}")
    try:
        return json.loads(r.stdout)
    except ValueError as exc:
        raise RuntimeError(f"`gh issue list` lieferte kein JSON: {exc}") from exc


def _f6_papiere(docs):
    """(papiere, unlesbar): `papiere` = [(pfad, repo_rel, [nummern])] je lesbarem aktivem
    Papier außerhalb `_archive` (ohne Kopf-Feld: leere Liste); `unlesbar` = Hinweis-Befunde
    `F6-hinweis` je Papier, das nicht als UTF-8 lesbar ist — laut benannt wie in `run()`,
    nie ein Werkzeug-Abbruch des Melders."""
    import gate_vorflug  # HERE liegt in sys.path (siehe Kopf)
    out, unlesbar = [], []
    for pfad in docs:
        if F6_ARCHIV_SEGMENT in os.path.abspath(pfad).replace("\\", "/").split("/"):
            continue
        rel = _abs_to_repo_rel(pfad) or os.path.basename(pfad)
        try:
            with open(pfad, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as e:
            unlesbar.append(_befund("F6-hinweis", rel, None,
                                    f"nicht lesbar, Ticket-Feld nicht geprüft: {e}"))
            continue
        out.append((pfad, rel, gate_vorflug.ticket_nummern(text)))
    return out, unlesbar


def check_f6(*, gh_fn=None, docs=None):
    """F6 — Hinweis auf aktive Papiere geschlossener Tickets.

    Rückgabe (status, msg, befunde), status ∈ {"ok", "skip", "warn"}; Befunde advisory
    (`check` = "F6" je Papier, "F6-hinweis" je Nummer, die kein Issue ist). Ein Papier mit
    mehreren Nummern wird nur genannt, wenn alle geschlossen sind.

    `gh_fn()` (Test-Naht) liefert die Antwort wie `gh issue list --json number,state`;
    `None` fragt das echte `gh` (`f6_gh_abruf`). Systemgrenze: JEDE Ausnahme aus dem Abruf
    ergibt `skip` mit Grund, nie `ok`. `docs` (Test-Naht) ersetzt die Discovery.
    Unlesbare Papiere stehen als `F6-hinweis` in den Befunden; ein sonst grünes F6 wird
    dann `warn`."""
    papiere, unlesbar = _f6_papiere(aktive_docs() if docs is None else docs)
    status, msg, befunde = _check_f6_kern(papiere, gh_fn)
    if unlesbar:
        if status == "ok":
            status = "warn"
        msg = f"{msg}; {len(unlesbar)} Papier(e) nicht lesbar"
    return status, msg, unlesbar + befunde


def _check_f6_kern(papiere, gh_fn):
    """F6 über die lesbaren Papiere (Vertrag siehe `check_f6`)."""
    mit = [p for p in papiere if p[2]]
    ohne = len(papiere) - len(mit)
    zahl = f"{len(mit)} Papiere mit Ticket-Feld, {ohne} ohne"
    if not mit:
        return ("ok", f"{zahl} — nichts abzufragen", [])
    fn = gh_fn or f6_gh_abruf
    try:
        antwort = fn()
    except Exception as exc:  # noqa: BLE001 — Systemgrenze GitHub: laut als skip, nie ok
        return ("skip", f"übersprungen — GitHub nicht abfragbar über gh: {exc} ({zahl})", [])
    if (not isinstance(antwort, list)
            or not all(isinstance(e, dict) and isinstance(e.get("number"), int)
                       and isinstance(e.get("state"), str) for e in antwort)):
        return ("skip", f"übersprungen — gh-Antwort hat unerwartete Form ({zahl})", [])
    if len(antwort) >= F6_GH_LIMIT:
        return ("skip", f"übersprungen — Liste womöglich abgeschnitten "
                        f"(Limit {F6_GH_LIMIT}, gh issue list) ({zahl})", [])
    zustand = {e["number"]: e["state"].upper() for e in antwort}
    befunde = []
    for _pfad, rel, nummern in mit:
        for n in nummern:
            if n not in zustand:
                befunde.append(_befund("F6-hinweis", rel, None, f"#{n} ist kein Issue"))
        bekannt = [n for n in nummern if n in zustand]
        if bekannt and len(bekannt) == len(nummern) and all(
                zustand[n] == "CLOSED" for n in nummern):
            liste = ", ".join(f"#{n}" for n in nummern)
            befunde.append(_befund(
                "F6", rel, None,
                f"{liste} geschlossen — {rel} liegt aktiv (verschieben nach {wurzeln.ARCHIV_ORDNER}/, "
                f"Regel „Dauerwissen retten“)"))
    n_f6 = sum(b["check"] == "F6" for b in befunde)
    if befunde:
        return ("warn", f"{n_f6} aktive(s) Papier(e) geschlossener Tickets, "
                        f"{len(befunde) - n_f6} Hinweis(e) ({zahl})", befunde)
    return ("ok", f"kein aktives Papier eines geschlossenen Tickets ({zahl})", [])

# ---------------------------------------------------------------------------
# Check E — Disziplin-Titel-Drift + Parität-Canary (W-NEU-OC-REMINDER, SYS-06)
#
# Die Reaktivierungs-Titel liegen in mehreren Trägern (getrackte Einzelquelle
# `regeln/disziplin_kern_titel.txt`, Repo-Backup des Live-Hooks, OpenCode-Plugin) plus
# dem user-globalen Live-Hook (untracked). Dieser Check bindet sie aneinander:
#   (a) PORTABEL (immer, CI-tauglich): titel.txt == Backup == Plugin, per Text-Extraktion
#       (NICHT durch Ausführen). Divergenz → Befund.
#   (b) UMGEBUNG (Live-Hook, untracked): vorhanden → gegen titel.txt vergleichen; fehlt →
#       sichtbarer Skip (kein stiller Vergleich, kein Fehler).
#   (c) CANARY: `opencode --version` gegen den Pin `.opencode/plugins/PIN`; Version-Drift
#       oder opencode fehlt → sichtbare Warn-Meldung (kein Hard-Fail).
# ---------------------------------------------------------------------------
TITEL_QUELLE = os.path.normpath(os.path.join(WORKSPACE_ROOT, "regeln",
                                             "disziplin_kern_titel.txt"))
HOOK_BACKUP = os.path.join(DOCS, "_hook_backup", "disziplin_hook_ks.sh")
OC_PLUGIN = os.path.normpath(os.path.join(CODE_ROOT, ".opencode", "plugins",
                                          "ks_disziplin_reminder", "index.js"))
OC_PIN = os.path.normpath(os.path.join(CODE_ROOT, ".opencode", "plugins", "PIN"))
# War expanduser("~") (folgt dem User) — jetzt via ks_paths, damit EINE Quelle + der
# KS_DISZIPLIN_HOOK-Override greift (SYS-NEUTRAL-01 W-NEU-1b, Tor-5 „bewusst konfigurieren").
LIVE_HOOK = ks_paths.disziplin_live_hook()

# Sucht „N. <Titeltext>" IRGENDWO auf der Zeile (nicht zeilen-anker): der Titel kann
# in einen `.js`-Template-Literal-Wrapper (`const KS_TITEL = \`1. …`) oder einen `.sh`/
# `.js`-String eingebettet sein. `(?<![0-9])` verhindert Treffer mitten in Zahlen; `\.\s+`
# (Punkt + Whitespace) trennt Binnen-Zahlen wie „2-3 Saetzen"/„1-Satz" sauber ab.
_TITEL_SEARCH_RE = re.compile(r"(?<![0-9])([1-9][0-9]*)\.\s+(.+)$")


def _strip_titel_trailing(s):
    """Trailing-Delimiter abstreifen: Template-Backtick, Quote, `;`, `,`, `+`, Whitespace
    und literales Backslash-n (`.sh`/`.js`-Strings). Schleife bis stabil."""
    prev = None
    while prev != s:
        prev = s
        s = s.rstrip(" \t`\"';,+")
        if s.endswith("\\n"):
            s = s[:-2]
    return s


# Kommentar-/Kopfzeilen-Präfixe (nach lstrip): Shell/txt-`#`, JS-Zeilen-`//`, JS-Block-
# `/*`/`*`. Solche Zeilen tragen NIE einen echten Titel (die Titel stehen als reiner
# Text bzw. in String-/Template-Wrappern `"…"`/`` `…` ``), können aber eine nummerierte
# Doku-/Kommentarzeile enthalten (`# 3. Beispiel`) → würde sonst als Extra-Titel zählen.
_KOMMENTAR_PREFIXE = ("#", "//", "/*", "*")


def _ist_kommentar_zeile(raw):
    """True für Kommentar-/Kopfzeilen (Shell/txt/JS), die vom Titel-Block abzugrenzen sind.
    Grenzt die Extraktion auf den echten Titel-Block je Träger ab (Fix 5, Codex-Post
    W-NEU-OC-REMINDER): eine nummerierte Kommentarzeile darf kein Extra-Titel werden."""
    s = raw.lstrip()
    return s.startswith(_KOMMENTAR_PREFIXE)


def extract_disziplin_titel(text, is_shell=False):
    """Portabel: extrahiert die nummerierten Disziplin-Titel aus JEDEM Träger (titel.txt,
    Backup-`.sh`, Plugin-`.js`) rein per Text-Normalisierung — NIE durch Ausführen. Jeder
    Titel steht auf genau EINER physischen Zeile (evtl. in String-/Template-Wrapper).
    Kommentar-/Kopfzeilen (`#`/`//`/`/*`/`*`) werden übersprungen, damit eine nummerierte
    Kommentar-/Doku-Zeile nicht fälschlich als Extra-Titel zählt (Fix 5). Zusätzlich wird
    ein MEHRZEILIGER `/* … */`-Block als Ganzes übersprungen: eine nummerierte Zeile INNEN,
    die selbst kein `*`-Präfix trägt (`2. y */`), würde sonst als Extra-Titel zählen. Ein
    single-line `/* … */` bleibt wie gehabt eine (übersprungene) Kommentarzeile.
    W-POPUP-OC-1: `is_shell=True` NUR fuer .sh-Traeger — dort stehen Titel in Python-Double-
    Quote-Strings INNERHALB eines Bash-Single-Quote-Wrappers, innere `"` sind als `\"`
    maskiert. Das Unescape ist bewusst CARRIER-SPEZIFISCH (nicht uniform), damit ein
    versehentlicher Backslash in titel.txt/plugin nicht falsch-gruen gegen einen .sh-Traeger
    matcht (Gegencheck-Fund gpt-5.6-sol).
    Rückgabe: Liste `"N. <text>"` mit normalisiertem Whitespace (Vergleichs-robust)."""
    out = []
    im_block = False
    for raw in text.splitlines():
        if im_block:
            # innerhalb eines mehrzeiligen /* … */-Blocks: ALLES überspringen (auch
            # nummerierte Zeilen ohne `*`-Präfix) bis zur Zeile mit `*/`.
            if "*/" in raw:
                im_block = False
            continue
        # Öffnet diese Zeile einen mehrzeiligen Block (`/*` ohne schließendes `*/` auf
        # derselben Zeile)? Dann Block-Zustand setzen und die Öffnerzeile überspringen —
        # egal ob sie mit `/*` beginnt oder das `/*` erst später auf der Zeile steht.
        if "/*" in raw and "*/" not in raw:
            im_block = True
            continue
        if _ist_kommentar_zeile(raw):
            continue
        m = _TITEL_SEARCH_RE.search(raw)
        if not m:
            continue
        rest = _strip_titel_trailing(m.group(2))
        if is_shell:
            rest = rest.replace('\\"', '"')
        titel = re.sub(r"\s+", " ", rest).strip()
        if titel:
            out.append(f"{m.group(1)}. {titel}")
    return out


# Fix 3 (Codex-Post W-NEU-OC-REMINDER): das produktive Tor darf sich nicht mit „nicht leer
# + Träger gleich" begnügen — driften alle Träger gemeinsam auf 7 oder falsche Nummerierung,
# wäre das grün. Jeder Träger muss GENAU 6 Titel tragen, lückenlos 1..6 nummeriert.
# Dieselbe Zahl: TITEL_ZAHL (scripts/hooks/agy_lifecycle_adapter.py), ksDisziplin()
# (.pi/extensions/ks_disziplin.js).
DISZIPLIN_TITEL_ERWARTET = 6


def pruefe_titel_struktur(label, titel):
    """Assertion für Fix 3: `titel` (aus extract_disziplin_titel) muss genau
    DISZIPLIN_TITEL_ERWARTET Einträge haben, lückenlos 1..N nummeriert. Rückgabe: Liste
    Befunde (leer = ok). Blockierend (fließt in die portable Befund-Menge → exit 2)."""
    befunde = []
    nummern = []
    for t in titel:
        m = re.match(r"^([1-9][0-9]*)\.", t)
        if m:
            nummern.append(int(m.group(1)))
    if len(titel) != DISZIPLIN_TITEL_ERWARTET:
        befunde.append(_befund("E", label, None,
                               f"erwartet {DISZIPLIN_TITEL_ERWARTET} Titel, "
                               f"gefunden {len(titel)}"))
    erwartete_folge = list(range(1, DISZIPLIN_TITEL_ERWARTET + 1))
    if nummern != erwartete_folge:
        befunde.append(_befund("E", label, None,
                               f"Titel nicht lückenlos 1..{DISZIPLIN_TITEL_ERWARTET} "
                               f"nummeriert: {nummern}"))
    return befunde


def _read_pin(path=OC_PIN):
    """Erste nicht-Kommentar-Zeile aus der PIN-Datei (die gepinnte OpenCode-Version)."""
    try:
        for line in open(path, encoding="utf-8").read().splitlines():
            ls = line.strip()
            if ls and not ls.startswith("#"):
                return ls
    except (OSError, UnicodeDecodeError):
        return None
    return None


def check_disziplin_drift(*, live_hook=LIVE_HOOK, run_opencode=True):
    """Drei-Ebenen-Drift-/Canary-Check. Rückgabe:
        {"portable": [Befund…], "env_hook": (status, msg), "canary": (status, msg),
         "titel_n": {label: n}}
    status ∈ {"ok", "skip", "warn", "fail"}."""
    result = {"portable": [], "env_hook": None, "canary": None, "titel_n": {}}
    quellen = {}
    for label, path in (("titel.txt", TITEL_QUELLE),
                        ("backup.sh", HOOK_BACKUP),
                        ("plugin.js", OC_PLUGIN)):
        try:
            text = open(path, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError) as e:
            result["portable"].append(_befund("E", label, None, f"nicht lesbar: {e}"))
            continue
        titel = extract_disziplin_titel(text, is_shell=label.endswith(".sh"))
        quellen[label] = titel
        result["titel_n"][label] = len(titel)
        if not titel:
            result["portable"].append(_befund("E", label, None,
                                               "keine Disziplin-Titel extrahiert"))
        else:
            # Fix 3: jeder Träger muss GENAU DISZIPLIN_TITEL_ERWARTET Titel lückenlos tragen —
            # sonst driftet die Single-Source unbemerkt (z.B. gemeinsam auf einen weniger).
            result["portable"].extend(pruefe_titel_struktur(label, titel))

    # (a) portabler Gleichheits-Check — jede Quelle gegen titel.txt (bzw. erste vorhandene).
    present = {k: v for k, v in quellen.items() if v}
    ref_label = "titel.txt" if "titel.txt" in present else (
        next(iter(present), None))
    if ref_label is not None:
        ref = present[ref_label]
        for label, titel in present.items():
            if label != ref_label and titel != ref:
                result["portable"].append(_befund(
                    "E", label, None,
                    f"Titel weichen von {ref_label} ab (n={len(titel)} vs {len(ref)})"))

    # (b) Umgebungs-Check Live-Hook (untracked): vorhanden → vergleichen; fehlt → Skip.
    live_text = None
    if os.path.exists(live_hook):
        try:
            live_text = open(live_hook, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError) as e:
            result["env_hook"] = ("fail", f"Live-Hook nicht lesbar: {e}")
        else:
            live = extract_disziplin_titel(live_text, is_shell=True)
            ref = present.get("titel.txt")
            if ref is not None and live != ref:
                result["env_hook"] = (
                    "fail",
                    f"Live-Hook weicht von titel.txt ab (n={len(live)} vs {len(ref)})")
            elif ref is None:
                result["env_hook"] = ("skip",
                                      "titel.txt fehlt — kein Live-Hook-Vergleich möglich")
            else:
                result["env_hook"] = ("ok",
                                      f"Live-Hook stimmt mit titel.txt überein "
                                      f"({len(live)} Titel)")
    else:
        result["env_hook"] = ("skip",
                              f"Live-Hook fehlt ({live_hook}) — Umgebungs-Check "
                              "übersprungen (kein Fehler)")

    # (c) Parität-Canary: opencode --version gegen PIN. Nie Hard-Fail.
    pin = _read_pin()
    if not run_opencode:
        result["canary"] = ("skip", "Parität-Canary deaktiviert (Flag/Test)")
    else:
        exe = shutil.which("opencode")
        if exe is None:
            result["canary"] = ("skip",
                                 "Parität-Canary: opencode fehlt — übersprungen "
                                 "(kein Hard-Fail)")
        else:
            ver = None
            try:
                r = subprocess.run([exe, "--version"], capture_output=True,
                                   text=True, timeout=30)
            except Exception as e:  # noqa: BLE001 — Canary darf nie werfen
                r = None
                result["canary"] = ("warn",
                                    f"Parität-Canary: opencode --version fehlgeschlagen: {e}")
            # Fix 6 (Codex-Post W-NEU-OC-REMINDER): returncode auswerten. opencode kann
            # trotz Fehler-Exit eine Version nach stdout schreiben — ohne rc-Check wäre der
            # Canary fälschlich „ok". rc != 0 → Warn (weiterhin nie Hard-Fail).
            if result["canary"] is None and r is not None and r.returncode != 0:
                result["canary"] = (
                    "warn",
                    f"Parität-Canary: opencode --version exit {r.returncode} "
                    f"(stderr: {(r.stderr or '').strip()[:120]!r})")
            if result["canary"] is None and r is not None:
                lines = [ln.strip() for ln in (r.stdout or "").splitlines()
                         if ln.strip()]
                ver = lines[0] if lines else ""
                # 2.4.4 prints `opencode v2.4.4`; PIN stores only the version.
                ver = re.sub(r"^opencode v", "", ver)
            if result["canary"] is None:
                if pin is None:
                    result["canary"] = ("warn", "Parität-Canary: PIN nicht lesbar")
                elif ver != pin:
                    result["canary"] = (
                        "warn",
                        f"Parität-Canary: Version-Drift/opencode fehlt "
                        f"(live={ver!r} vs PIN={pin!r})")
                else:
                    result["canary"] = ("ok", f"Parität-Canary: opencode {ver} == PIN")
    return result


_STATUS_MARK = {"ok": "🟢", "skip": "⏭", "warn": "⚠", "fail": "🔴"}


def render_disziplin_drift(res):
    lines = []
    lines.append("Set-R Disziplin-Titel-Drift + Parität-Canary (SYS-06)")
    lines.append("=" * 64)
    lines.append("")
    ns = ", ".join(f"{k}={v}" for k, v in sorted(res["titel_n"].items()))
    lines.append(f"Check E (a) — portabel: titel.txt == Backup == Plugin   "
                 f"{len(res['portable'])} Befund(e)")
    if ns:
        lines.append(f"  extrahierte Titel-Anzahl: {ns}")
    for f in res["portable"]:
        lines.append(f"  {f['datei']}  —  {f['detail']}")
    if not res["portable"]:
        lines.append("  🟢 alle drei getrackten Träger identisch.")
    lines.append("")
    st, msg = res["env_hook"]
    lines.append(f"Check E (b) — Umgebung Live-Hook            {_STATUS_MARK.get(st, '?')} {st}")
    lines.append(f"  {msg}")
    lines.append("")
    st, msg = res["canary"]
    lines.append(f"Check E (c) — Parität-Canary                {_STATUS_MARK.get(st, '?')} {st}")
    lines.append(f"  {msg}")
    lines.append("")
    lines.append("-" * 64)
    blocking = len(res["portable"]) + (1 if res["env_hook"][0] == "fail" else 0)
    if blocking == 0:
        lines.append("OK — Titel-Single-Source konsistent (blockierende Ebenen grün).")
    else:
        lines.append(f"{blocking} blockierende(r) Drift-Befund(e) — Single-Source "
                     "auseinandergedriftet.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# --gate-main — Prüfung gegen den Datei-Stand, der NACH dem Transport auf main liegt
# (SYS-DOCGATE-01). Nicht gegen den Worktree (`os.path.exists`), sondern gegen
# future = (main-Baum − Löschungen) ∪ Ergänzungen. So werden Links, die AUF MAIN
# tot wären (Branch-only-Ziel wird nicht mitgeliefert), VOR dem Transport gefunden.
# ---------------------------------------------------------------------------

def _posix_relset(paths):
    """Repo-relative posix-Pfade als Menge (Separatoren normalisiert, Groß/Klein
    ERHALTEN — case-falscher Link ist auf case-sensitiven Zielen kaputt)."""
    out = set()
    for p in (paths or []):
        s = str(p).replace("\\", "/").strip().strip("/")
        if s:
            out.add(s)
    return out


def _dir_prefixes(paths):
    """Alle Verzeichnis-Präfixe der Dateien: `a/b/c.md` → {`a`, `a/b`}. Grund: Links
    können auf Verzeichnisse zeigen (`os.path.exists` akzeptiert die), `ls-tree -r`
    listet aber nur Dateien — ohne Präfixe wäre ein gültiger Verzeichnis-Link tot."""
    dirs = set()
    for p in paths:
        parts = p.split("/")
        for i in range(1, len(parts)):
            dirs.add("/".join(parts[:i]))
    return dirs


def _abs_to_repo_rel(abspath, *, repo_root=None):
    """abspath (unter REPO_ROOT) → repo-relativer posix-Pfad, oder None wenn außerhalb
    des Repos (relpath beginnt mit `..`) bzw. fremdes Laufwerk (ValueError)."""
    try:
        rel = os.path.relpath(abspath, REPO_ROOT if repo_root is None else repo_root)
    except ValueError:
        return None
    rel = rel.replace(os.sep, "/")
    if rel == ".." or rel.startswith("../"):
        return None
    return rel


def _main_tree_set(main_root, pinned):
    """Datei-Menge des gepinnten main-Baums (repo-rel posix). NUL-getrennt geparst
    (`-z`) → Umlaut-/Sonderzeichen-sicher, nicht zeilenweise."""
    r = subprocess.run(
        ["git", "-C", main_root, "ls-tree", "-r", "-z", "--name-only", pinned],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"git ls-tree {pinned} @ {main_root} fehlgeschlagen: "
                           f"{r.stderr.strip()}")
    return {p for p in r.stdout.split("\0") if p}


def _main_show(main_root, pinned, rel, *, strict=False):
    """Inhalt von `rel` im gepinnten main-Baum (utf-8, default errors=replace).
    BF7 nutzt strict=True: echte Decodefehler werden als UnicodeDecodeError laut,
    ein gueltiges literales U+FFFD bleibt normaler Text. Git-Fehler →
    RuntimeError (fail-loud, konsistent mit _main_tree_set — ein Prüfer-Fehler darf
    NICHT still zu einem Falsch-Negativ werden)."""
    r = subprocess.run(
        ["git", "-C", main_root, "show", f"{pinned}:{rel}"],
        capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git show {pinned}:{rel} @ {main_root} fehlgeschlagen: "
                           f"{r.stderr.decode('utf-8', errors='replace').strip()}")
    # Decode hier statt im Windows-subprocess-Lesethread: dessen Decodefehler
    # wird nicht an den Aufrufer gereicht. Universal-newline-Verhalten bewahren.
    return r.stdout.decode("utf-8", errors="strict" if strict else "replace").replace(
        "\r\n", "\n").replace("\r", "\n")

def _is_active_papier_doc_path(rel):
    """True, wenn der repo-rel posix-Pfad `rel` eine AKTIVE Vorhaben-Doc benennt.

    Reiner Durchreicher auf `papier_pfade.ist_aktive_papier_doc` — bewusst OHNE
    eigenen Body: das hier war eine handgepflegte Zweitdefinition derselben Regel
    wie `aktive_docs()`, also der Drift-Ort schlechthin. Zwei Orte, eine Regel,
    garantierte Divergenz."""
    return ist_aktive_papier_doc(rel)


def _make_gate_main_exists_fn(future, future_dirs):
    """Existenz-Prädikat für check_a: True, wenn der repo-relative Pfad eines aufgelösten
    Links im future-Datei-Stand ODER als Verzeichnis-Präfix darin liegt. Außerhalb des
    Repos → False (= tot)."""
    def exists_fn(abspath):
        rel = _abs_to_repo_rel(abspath)
        if rel is None:
            return False
        return rel in future or rel in future_dirs
    return exists_fn


def _resolved_links(path, text):
    """Yield (repo_rel_posix, ziel, zeile) je echtem .md/.svg-Link (Code-Block-/http-/
    Platzhalter-gefiltert wie check_a), repo-relativ gegen REPO_ROOT. Fragmentfrei."""
    base_dir = os.path.dirname(path)
    for m in LINK_RE.finditer(text):
        if in_code_block(text, m.start()):
            continue
        ziel = m.group(1).strip()
        if ziel.startswith("http") or "<" in ziel:
            continue
        if os.path.basename(ziel) in LINK_PLATZHALTER:
            continue
        aufgeloest = os.path.normpath(os.path.join(base_dir, ziel))
        rel = _abs_to_repo_rel(aufgeloest)
        if rel is None:
            continue
        yield rel, ziel, text[:m.start()].count("\n") + 1


def check_a_deletions(path, text, deletions_set):
    """Rückwärts-Fund: verlinkt diese Doc auf einen von der Welle GELÖSCHTEN Pfad?
    NUR gelöschte Pfade (kein Vollscan auf alle toten Links → die Welle erbt keine
    fremde Altlast, W4-Manifest-Scope-Prinzip)."""
    befunde = []
    for rel, ziel, zeile in _resolved_links(path, text):
        if rel in deletions_set:
            befunde.append(_befund("A-del", os.path.basename(path), zeile,
                                   f"-> {ziel} (Ziel wird von dieser Welle gelöscht)"))
    return befunde


def run_gate_main(main_root, pinned, deletions, additions, files, *, _tree=None,
                  _contents=None):
    """Prüft die Welle-Docs gegen den künftigen main-Stand. `_tree` (nur Test) umgeht
    den git-ls-tree-Aufruf; `_contents` (nur Test) injiziert Rückwärts-Scan-Inhalte
    {repo_rel: text}. Rückgabe: Liste Befunde (leer = grün)."""
    dels = _posix_relset(deletions)
    adds = _posix_relset(additions)
    main_tree = _tree if _tree is not None else _main_tree_set(main_root, pinned)
    future = (set(main_tree) - dels) | adds
    future_dirs = _dir_prefixes(future)
    exists_fn = _make_gate_main_exists_fn(future, future_dirs)

    befunde = []
    # VORWÄRTS: jede Manifest-aktive Doc gegen future prüfen.
    for path in aktive_docs(files=files):
        try:
            text = open(path, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError) as e:
            befunde.append(_befund("A", os.path.basename(path), None, f"nicht lesbar: {e}"))
            continue
        befunde.extend(check_a(path, text, exists_fn=exists_fn))

    # RÜCKWÄRTS (nur wenn gelöscht wird): FIX 2 — prüft die Menge der aktiven Docs, die
    # KÜNFTIG auf main liegen, mit ihrem KÜNFTIGEN Inhalt (nicht den Worktree-Stand).
    # Sonst Falsch-Negativ: eine aktive Doc, die NUR auf main liegt (oder in Set-R noch
    # veraltet ist) und auf einen gelöschten Pfad verlinkt, würde verpasst → main bekäme
    # einen toten Link. Inhalt: additions-Doc → Set-R-Worktree; unverändert → gepinnter
    # main-Baum (git show, fail-loud).
    if dels:
        for rel in sorted(future):
            if not _is_active_papier_doc_path(rel):
                continue
            # ABSPATH unter REPO_ROOT — auch für main-Inhalt: der Pfad ist identisch,
            # nur der Inhalt stammt aus main; _resolved_links braucht diese base_dir für
            # korrekte relative Link-Auflösung.
            abspath = os.path.normpath(os.path.join(REPO_ROOT, rel))
            if _contents is not None and rel in _contents:
                text = _contents[rel]                       # Test-Injektion
            elif rel in adds:
                # Set-R-Version dieser Doc → aus dem Set-R-Worktree lesen.
                try:
                    text = open(abspath, encoding="utf-8").read()
                except (OSError, UnicodeDecodeError) as e:
                    raise RuntimeError(f"Set-R-Doc {rel} nicht lesbar: {e}")
            elif _tree is not None:
                # Test-Pfad ohne git + ohne Injektion: unveränderte main-Docs NICHT per
                # git lesen — überspringen (dieser Zweig deckt live nur der git-Pfad ab,
                # im Test via _contents). Doku-Grenze, bewusst.
                continue
            else:
                # unverändert auf main → Inhalt aus dem gepinnten main-Baum lesen.
                text = _main_show(main_root, pinned, rel)
            befunde.extend(check_a_deletions(abspath, text, dels))
    return befunde

# ---------------------------------------------------------------------------
# Check O6 — Kern-Anker (BAUPLAN SYS-REGELORDNER-01, Welle O6, Ticket #4090)
#
# Ein Verweis mit Zeilennummer (Dateiname, Doppelpunkt, Zahl) zeigt nach jeder Änderung am Kern auf die falsche
# Zeile (4 von 5 Stichproben waren verrutscht) und wird trotzdem befolgt. Verweisform ist
# deshalb Klartext: Dateiname, dann das Paragraphzeichen und der Name in deutschen
# Anführungszeichen; der Name ist eine Überschrift von `AGENTS.md` ODER der fett gesetzte
# Anfang eines Spiegelstrichs (ohne abschließendes `.`/`:`). Platzhalter in spitzen
# Klammern (`<Name>`) sind Vorlagen und werden nicht geprüft.
#   Teil A: Zeilen-Anker (Dateiname, Doppelpunkt, Zahl) in lebenden Dateien → Befund +
#           Reparaturzeile. Ausgenommen ist die auf eine Fassung gepinnte Form
#           (Zeilen-Anker, dann `@` und eine kurze sha): sie ist wahr.
#   Teil B: Verweis mit einem Namen, den die aktuelle `AGENTS.md` nicht kennt
#           → Befund mit den ähnlichsten gültigen Namen.
# GRENZE: geprüft werden Form und Existenz des Abschnitts, NICHT ob der Abschnitt inhaltlich
# noch zum Verweis passt. Eigener Modus `--kernanker`, läuft NICHT im Default-Scan/`--gate`.
# Namen werden bei jedem Lauf aus `AGENTS.md` gelesen, nichts ist fest einprogrammiert.
# ---------------------------------------------------------------------------
KERNANKER_LEBEND = ("regeln", "docs/referenz", "docs/tech", "agents", "scripts",
                    ".opencode/agent", ".claude")          # Ordner (rekursiv)
KERNANKER_EINZELDATEIEN = ("AGENTS.md", "CLAUDE.md")        # zusätzlich, falls vorhanden
KERNANKER_AUSGENOMMEN = ("_veraltet", "archiv", "_archiv", "_archive", "veraltet")  # Ordnernamen
KERNANKER_SUFFIXE = (".md", ".py", ".txt", ".json", ".yml", ".yaml")
_KERNANKER_ZEILE_RE = re.compile(r"(?<![\w-])AGENTS\.md:(\d+(?:[-–,]\d+)*)")
_KERNANKER_PIN_RE = re.compile(r"\s*@\s*[0-9a-f]{7,40}\b", re.IGNORECASE)
_KERNANKER_ABSCHNITT_RE = re.compile(
    r"AGENTS\.md`?\s*§\s*„(.+?)“(?=$|[\s.,;:)\]`*])")


def _kern_norm(name):
    return str(name).strip().rstrip(".:").strip()


def kernanker_namen(agents_text):
    """Namensmenge der Verweise auf `AGENTS.md`: Überschriften (`#`–`######`) und der
    erste fett gesetzte Text eines Spiegelstrichs (`- **…**`), jeweils ohne abschließendes
    `.`/`:`. Wird bei jedem Lauf aus dem Text gelesen."""
    namen = set()
    for z in agents_text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*?)\s*$", z)
        if m:
            namen.add(_kern_norm(m.group(1)))
            continue
        m = re.match(r"^\s*-\s+\*\*(.+?)\*\*", z)    # nur der Anfang des Spiegelstrichs
        if m:
            namen.add(_kern_norm(m.group(1)))
    namen.discard("")
    return namen


def check_kernanker(path, text, namen):
    """Teil A + B auf EINEN Dateitext (siehe Block-Kommentar). `namen` = `kernanker_namen`."""
    befunde = []
    name = os.path.basename(path)
    for zno, z in enumerate(text.splitlines(), 1):
        for m in _KERNANKER_ZEILE_RE.finditer(z):
            if _KERNANKER_PIN_RE.match(z[m.end():]):
                continue                      # auf eine Fassung gepinnt → wahr, ausgenommen
            befunde.append(_befund(
                "O6", name, zno,
                f"Zeilen-Anker `AGENTS.md:{m.group(1)}` verrutscht bei jeder Kern-Änderung — "
                "Reparatur: ersetze durch `AGENTS.md` §„<Name>“ (Name = Überschrift oder fetter "
                "Regel-Anfang in AGENTS.md); ist es ein historischer Bezug: "
                f"`AGENTS.md:{m.group(1)} @ <kurz-sha>`"))
        for m in _KERNANKER_ABSCHNITT_RE.finditer(z) if namen is not None else ():
            if _kern_norm(m.group(1)) in namen or m.group(1).lstrip().startswith("<"):
                continue
            nah = difflib.get_close_matches(_kern_norm(m.group(1)), sorted(namen), n=3, cutoff=0.0)
            befunde.append(_befund(
                "O6", name, zno,
                f"Abschnitt „{m.group(1)}“ gibt es in AGENTS.md nicht — Reparatur: gültigen "
                "Namen einsetzen; ähnlichste: " + " · ".join(f"„{n}“" for n in nah)))
    return befunde


def kernanker_dateien(root=None):
    """Alle Dateien des lebenden Bereichs (ohne Archiv-/Veraltet-Ordner) unter `root`
    (Vorgabe: Arbeitsbaum)."""
    root = root or WORKSPACE_ROOT
    out = []
    for b in KERNANKER_LEBEND:
        for d, ds, fs in os.walk(os.path.join(root, *b.split("/"))):
            ds[:] = sorted(x for x in ds if x not in KERNANKER_AUSGENOMMEN)
            out.extend(os.path.join(d, f) for f in sorted(fs) if f.endswith(KERNANKER_SUFFIXE))
    out.extend(os.path.join(root, f) for f in KERNANKER_EINZELDATEIEN
               if os.path.isfile(os.path.join(root, f)))
    return out


def run_kernanker(root=None):
    """Lebender Bereich → (anzahl_dateien, befunde). Fehlender/ueberschriftsloser
    Kern oder eine nicht UTF-8 kodierte Datei ist Fund; System-Lesefehler ist
    Ausfall. Teil A bleibt ohne Namen
    pruefbar; Teil B braucht einen lesbaren Kern mit Abschnittsnamen."""
    root = root or WORKSPACE_ROOT
    agents = os.path.join(root, "AGENTS.md")
    befunde, unlesbar = [], []
    namen = None
    if not os.path.isfile(agents):
        befunde.append(_befund("O6", "AGENTS.md", None, "AGENTS.md nicht gefunden"))
    else:
        try:
            with open(agents, encoding="utf-8") as f:
                namen = kernanker_namen(f.read())
        except UnicodeDecodeError:
            befunde.append(_befund("O6", "AGENTS.md", None,
                                   "AGENTS.md nicht UTF-8: als UTF-8 speichern"))
        except Exception as exc:  # Dateigrenze: Teil A braucht die Kern-Datei nicht
            import traceback
            traceback.print_exc(file=sys.stderr)
            befunde.append(_befund("Ausfall", "AGENTS.md", None,
                                   f"AGENTS.md nicht lesbar: {type(exc).__name__}: {exc}"))
        else:
            if not namen:
                befunde.append(_befund("O6", "AGENTS.md", None,
                                       "AGENTS.md liefert keine Abschnittsnamen"))
                namen = None
    dateien = kernanker_dateien(root)
    for p in dateien:
        rel = os.path.relpath(p, root).replace("\\", "/")
        try:
            with open(p, encoding="utf-8") as f:
                text = f.read()
        except UnicodeDecodeError:
            befunde.append(_befund("O6", rel, None,
                                   f"{rel} nicht UTF-8: als UTF-8 speichern"))
            continue
        except Exception as e:  # Dateigrenze: auch unerwarteter Lesefehler darf keine Funde verlieren
            import traceback
            traceback.print_exc(file=sys.stderr)
            unlesbar.append(f"{rel} ({type(e).__name__})")
            continue
        try:
            for b in check_kernanker(p, text, namen):
                b["datei"] = rel
                befunde.append(b)
        except Exception as exc:  # Dateigrenze: andere Kernanker bleiben pruefbar
            import traceback
            traceback.print_exc(file=sys.stderr)
            unlesbar.append(f"{rel} ({type(exc).__name__}: {exc})")
    if unlesbar:
        befunde.append(_befund("Ausfall", "kernanker", None,
                               "Datei(en) nicht lesbar: " + "; ".join(unlesbar)))
    return len(dateien) - len(unlesbar), befunde


# ---------------------------------------------------------------------------
# Lauf
# ---------------------------------------------------------------------------
def run(files=None, *, gate=False):
    """Vier Rueckgabewerte; Gate sammelt Ausfaelle je Vorfilter/Check/Lesen.
    D sammelt zusaetzlich je Teil; ohne gate bleiben Ausnahmen unveraendert."""
    docs = aktive_docs(files)
    a, d, h = [], [], []
    # Vollscan darf unbekannte Tiefen nicht als Nicht-Papier verschlucken.
    kandidaten = [os.path.join(w, n) for w, _, namen in os.walk(DOCS) for n in namen]
    if files is not None:
        kandidaten = _select_requested(kandidaten, files)
    for path in kandidaten:
        rel = _abs_to_repo_rel(path)
        if rel is not None and papier_pfade.unbekannte_vorhaben_tiefe(rel):
            h.append(_befund("H", rel, None, "Papier an unbekannter Vorhaben-Tiefe"))
    for path in docs:
        if gate:
            def melde_ausfall(exc):
                import traceback
                traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
                a.append(_befund("Ausfall", os.path.basename(path), None,
                                 f"Prüfer-Fehler: {type(exc).__name__}: {exc}"))

            def schritt(pruefung):
                try:
                    return pruefung()
                except Exception as exc:  # Eine Pruefeinheit, nicht das ganze Papier
                    melde_ausfall(exc)
                    return None

            def ersatz():
                from docwacht_bauplan_waechter import nur_ersatz_hinweis
                return files is not None and nur_ersatz_hinweis(path, root=REPO_ROOT)

            if schritt(ersatz):
                continue
            schritt(lambda: h.extend(check_h(path)))

            def lesen():
                try:
                    with open(path, encoding="utf-8") as fh:
                        return fh.read()
                except UnicodeDecodeError:
                    a.append(_befund("A", os.path.basename(path), None,
                                     f"{path} nicht UTF-8: als UTF-8 speichern"))
                    return None
            text = schritt(lesen)
            if text is not None:
                schritt(lambda: a.extend(check_a(path, text)))
                schritt(lambda: d.extend(check_d(path, text, melde_ausfall=melde_ausfall)))
            continue
        # W3 E6: derselbe strenge Bytevertrag wie docwacht_tor.
        if files is not None:
            from docwacht_bauplan_waechter import nur_ersatz_hinweis
            if nur_ersatz_hinweis(path, root=REPO_ROOT):
                continue
        # H braucht keinen Datei-Inhalt und bleibt bei Lese-Fehlern erhalten.
        h.extend(check_h(path))
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as e:
            a.append(_befund("Ausfall", os.path.basename(path), None, f"nicht lesbar: {e}"))
            continue
        a.extend(check_a(path, text))
        d.extend(check_d(path, text))
    return docs, a, d, h


def render_text(docs, a, d=None, h=None, f6=None):
    d = d or []
    h = h or []
    ausfaelle = [b for b in a + d + h if b["check"] == "Ausfall"]
    a, d, h = ([b for b in gruppe if b["check"] != "Ausfall"] for gruppe in (a, d, h))
    n = len(docs)
    lines = []
    lines.append(f"Vorhaben-Doc-Check — {n} aktive Docs in {wurzeln.REL_VORHABEN}/")
    lines.append("=" * 64)

    lines.append("")
    lines.append(f"Check A — tote Links                        {len(a)} Befund(e)")
    for bef in a:
        lines.append(f"  {bef['datei']}:{bef['zeile']}  {bef['detail']}")
    if not a:
        lines.append("  (keine)")

    lines.append("")
    lines.append(f"Check D — Plan-Aufbau (Vision, Ziel-Karte, Plan-Form)  {len(d)} Befund(e)")
    for bef in d:
        lines.append(f"  {bef['datei']}  —  {bef['detail']}")
    if not d:
        lines.append("  (keine)")

    lines.append("")
    lines.append(f"Check H — Namens-Norm (Typ-Präfix)          {len(h)} Befund(e)")
    for bef in h:
        lines.append(f"  {bef['datei']}  —  {bef['detail']}")
    if not h:
        lines.append("  (keine)")

    if ausfaelle:
        lines.append("")
        lines.append(f"Ausfall — {len(ausfaelle)} nicht abgeschlossene Prüfung(en)")
        for bef in ausfaelle:
            lines.append(f"  {bef['datei']}  —  {bef['detail']}")

    # Check F6 — Hinweis (advisory, zählt NICHT in die Gate-Summe).
    if f6 is not None:
        st, msg, bef_x = f6
        lines.append("")
        lines.append(f"Check F6 — aktive Papiere geschlossener Tickets (GitHub)     "
                     f"{_STATUS_MARK.get(st, '?')} {st} (advisory)")
        lines.append(f"  {msg}")
        for bef in bef_x:
            lines.append(f"    {bef['datei']}  {bef['detail']}")

    lines.append("")
    lines.append("-" * 64)
    total = len(a) + len(d) + len(h)
    if total == 0 and not ausfaelle:
        # Maschinenlesbarer Kern bleibt stabil.
        lines.append(f"OK — {n} aktive Docs geprüft, keine Befunde.")
    elif total == 0:
        lines.append("Prüfung unvollständig — Ausfall, kein Erfolgsurteil.")
    else:
        lines.append(f"{total} objektive(r) Befund(e) gesamt (A={len(a)}, D={len(d)}, "
                     f"H={len(h)}).")
    return "\n".join(lines)

_LISTEN_PAARE = (("files", "files_from"),
                 ("deletions", "deletions_from"),
                 ("additions", "additions_from"))


def _aufloesen_listen_dateien(args):
    """V1a (SYS-REPO-RUNTIME-01): `--<name>-from DATEI` → args.<name> als Liste.

    Rückgabe: None = in Ordnung, sonst die Fehlermeldung (Aufrufer stoppt).

    Zwei Feinheiten, die hier bewusst so entschieden sind:
      * Beide Formen gleichzeitig = Abbruch, kein Vorrang. Wären die Listen
        verschieden, entschiede eine unsichtbare Regel darüber, welche Docs das
        Tor überhaupt prüft — ein Tor, das die falsche Menge prüft, ist grün
        ohne Aussage.
      * Eine leere Datei bedeutet dasselbe wie `--files` ohne Argumente
        (= keine Vorwärts-Docs), NICHT "nicht angegeben". Deshalb
        `erlaube_leer=True` — sonst kippte eine leere Liste in den
        Alles-prüfen-Modus.
    """
    for name, datei_attr in _LISTEN_PAARE:
        datei = getattr(args, datei_attr, None)
        if not datei:
            continue
        if getattr(args, name, None) is not None:
            return (f"--{name} und --{name}-from gleichzeitig — welche Liste gilt, "
                    f"wird NICHT geraten. Genau eine angeben.")
        try:
            setattr(args, name, pfadliste.lade(datei, erlaube_leer=True))
        except pfadliste.PfadlistenFehler as e:
            return f"--{name}-from: {e}"
    return None

def _selftest():
    """Logik-Selbsttest der Tor-relevanten reinen Helfer (kein Datei-IO nötig)."""
    fails = []

    def ck(name, ok):
        print(f"  {'🟢' if ok else '🔴'} {name}")
        if not ok:
            fails.append(name)

    active = [os.path.join(DOCS, "a_bauplan.md"), os.path.join(DOCS, "b.md")]
    ck("select: repo-rel Pfad matcht aktive Doc",
       _select_requested(active, [f"{wurzeln.REL_VORHABEN}/a_bauplan.md"]) == [active[0]])
    ck("select: Fremd-Ordner matcht NICHT über Basename",
       _select_requested(active, ["other/a_bauplan.md"]) == [])
    ck("select: eindeutiger Basename matcht",
       _select_requested(active, ["b.md"]) == [active[1]])
    ck("select: Nicht-Vorhaben (.py / repo-root) fällt still raus",
       _select_requested(active, ["scripts/x.py", "RENOVATION.md"]) == [])

    bp = os.path.join(DOCS, "bau-system", "1374-papier-ordnung", "BAUPLAN_X.md")
    # Die Fixture-Pfade gibt es auf main nicht → neue Docs. Reha E2b (Weg A
    # strikt): an jedem Bauplan Hans-Übersicht + Vision-Anker; neue Papiere
    # zusätzlich Ziel-Karte und Kopf-Feld `**Ticket:**`.
    zk = "\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n"
    voller_plan = ("# BAUPLAN — X\n\n**Ticket:** #1\n## Hans-Übersicht\n" + zk
                   + "\n## Vision-Anker\n")
    ck("check_d: volles neues Papier → kein Fund (Reha E2b)", check_d(bp, voller_plan) == [])
    ck("check_d: Hans-Übersicht fehlt → Fund (Reha E2b)",
       any("Hans-Übersicht" in b["detail"] for b in check_d(bp, voller_plan.replace("## Hans-Übersicht\n", "\n"))))
    ck("check_d: neues Papier ohne Ticket-Feld → 1 Fund",
       len(check_d(bp, voller_plan.replace("**Ticket:** #1\n", ""))) == 1)
    ck("check_d: Vision-Anker fehlt → Fund",
       any("Vision-Anker" in b["detail"]
           for b in check_d(bp, voller_plan.replace("\n## Vision-Anker\n", "\n"))))
    ck("check_d: Marker NUR im Codeblock zählt nicht",
       any("Vision-Anker" in b["detail"]
           for b in check_d(bp, "```\n## Vision-Anker\n```\n" + voller_plan.replace(
               "\n## Vision-Anker\n", "\n"))))
    ck("check_d: Nicht-Bauplan ausgenommen",
       check_d(os.path.join(DOCS, "KONZEPT_X.md"), "") == [])
    ck("check_d: Stufe-klein-Zeile genügt für die Ziel-Karte (H3)",
       not any("Ziel-Karte" in b["detail"] for b in check_d(
           bp, voller_plan.replace(zk, "\n## Ziel-Karte\nentfällt, Stufe klein, weil Test.\n"))))
    # E4 (#1398): ein Bestands-Bauplan, der den Umzug übersteht. Der DOCWACHT-Plan liegt nach E4 an einem
    # neuen Ort, der auf main erst nach der Landung existiert (die Abfrage geht gegen `main:<pfad>`);
    # dieser Plan bleibt vor und nach der Landung am selben Ort. E5e-4b (#1399): der Hauptplan
    # SYS-SCHLANK-01 zieht selbst in den Ordner 817; der Test nimmt den dort schon liegenden Plan `_Abbau`.
    bestand = os.path.join(DOCS, "bau-system", "817-sys-schlank-01", "BAUPLAN_SYS-SCHLANK-01_Abbau.md")
    ck("check_d: Bestands-Bauplan auf main ohne Ticket-Feld → kein Fund (Altbestand)",
       check_d(bestand, "## Hans-Übersicht\n## Vision-Anker\n") == [])
    ck("check_d: Archiv-Bauplan bleibt ausgenommen",
       check_d(os.path.join(DOCS, "_archive", "alt_bauplan.md"), "") == [])

    # --- gate-main (SYS-DOCGATE-01) ---
    doc = os.path.join(DOCS, "src_bauplan.md")   # aufgelöst zu Papiere:vorhaben/…
    future = {f"{wurzeln.REL_VORHABEN}/added.md"}
    future_dirs = _dir_prefixes(future)          # {docs, Papiere:vorhaben}
    ef = _make_gate_main_exists_fn(future, future_dirs)
    # (a) Link auf nur-in-additions-Datei → grün
    ck("gate-main (a): Link auf additions-Ziel → kein Fund",
       check_a(doc, "[x](added.md)\n", exists_fn=ef) == [])
    # (b) Link auf Datei weder in main_tree noch additions → Fund (→ exit 2)
    ck("gate-main (b): Link auf nicht-gelieferte Branch-Datei → Fund",
       len(check_a(doc, "[x](nur_branch.md)\n", exists_fn=ef)) == 1)
    # (c) Verzeichnis-Link → grün (Präfix im future_dirs, `ls-tree -r` listet nur Dateien)
    fut_c = {f"{wurzeln.REL_VORHABEN}/bundle.svg/inner.md"}
    ef_c = _make_gate_main_exists_fn(fut_c, _dir_prefixes(fut_c))
    ck("gate-main (c): Verzeichnis-Link (.svg-Ordner) → kein Fund",
       check_a(doc, "[d](bundle.svg)\n", exists_fn=ef_c) == [])
    # (d) `#anchor`-Link → Fragment abgetrennt (LINK_RE), Datei-Teil in future → kein Fund
    ck("gate-main (d): `#anchor`-Link → nicht als toter Datei-Link",
       check_a(doc, "[a](added.md#abschnitt)\n", exists_fn=ef) == [])
    # (e) Löschungs-Rückrichtung: Doc verlinkt auf gelöschten Pfad → Fund
    dels = {f"{wurzeln.REL_VORHABEN}/alt.md"}
    ck("gate-main (e): Rückrichtung — Link auf gelöschten Pfad → Fund",
       len(check_a_deletions(doc, "[o](alt.md)\n", dels)) == 1)
    ck("gate-main (e'): Rückrichtung — Link auf nicht-gelöschten Pfad → kein Fund",
       check_a_deletions(doc, "[o](added.md)\n", dels) == [])
    # (f) nur-Nicht-md --files → keine Vorwärts-Docs, keine Löschungen. Das ist
    #     0-Doc-FALL (c) (legitimer Skip) — siehe _null_doc_diagnose-Tests unten:
    #     „keine Funde" ist hier richtig, aber NICHT weil 0 Docs pauschal grün wären.
    ck("gate-main (f): nur-.py-Manifest → 0-Doc-Fall (c), keine Funde",
       run_gate_main("x", "x", [], [], ["scripts/x.py"],
                     _tree={f"{wurzeln.REL_VORHABEN}/added.md"}) == [])
    # Integration über _tree-Injection: Vorwärts-Fund gegen echten aktive_docs-Filter.
    # Ebenfalls Fall (c) — leeres Manifest nennt keinen Vorhaben-Pfad.
    ck("gate-main: _tree-Injection ohne git, leeres Manifest → Fall (c), keine Funde",
       run_gate_main("x", "x", [], [], [], _tree=set()) == [])

    # --- A5: 0-Doc-Semantik, DREI Fälle getrennt (SYS-DOCFORM-01 W1) ---
    # „0 aktive Docs geprüft, keine Befunde" war vorher pauschal grün und damit
    # NICHT von „alles sauber" zu unterscheiden. Genau so wären die Umzugs-Wellen
    # W2–W5 ungeprüft auf main gelandet: Manifest zeigt auf den neuen Pfad, der
    # Prüfer kennt ihn nicht, wirft ihn still raus und meldet Erfolg.
    ck("0-Doc (a): Vollscan findet 0 Docs → ALARM (Discovery kaputt)",
       _null_doc_diagnose(None, []) is not None)
    # (b) verlangt eine EXISTIERENDE Datei: „da, aber nicht gefunden" = Prüfer
    #     defekt. Ohne die Existenz-Probe hätte jede Löschungs-/Archivierungs-
    #     Welle exit 1 kassiert (Codex-Fund am W1-Bau) — ein gelöschtes Doc hat
    #     eine gültige Pfad-Form und wird zu Recht nicht gefunden.
    _echt = os.path.isfile
    try:
        os.path.isfile = lambda p: True  # Datei existiert → Discovery-Defekt
        ck("0-Doc (b): existierende Vorhaben-Doc nicht gefunden → ALARM",
           _null_doc_diagnose([f"{wurzeln.REL_VORHABEN}/KONZEPT_Da.md"], []) is not None)
        ck("0-Doc (b): Alarm-Text benennt die übersehene Doc",
           "KONZEPT_Da.md" in (_null_doc_diagnose(
               [f"{wurzeln.REL_VORHABEN}/KONZEPT_Da.md"], []) or ""))
        ck("0-Doc (b): Pfad der neuen Tiefe zählt (der W2–W5-Fall)",
           _null_doc_diagnose([f"{wurzeln.REL_VORHABEN}/bau-system/1500-t/KONZEPT_X.md"], []) is not None)
        ck("0-Doc (c): Nicht-Vorhaben-Pfad bleibt legitim, auch wenn er existiert",
           _null_doc_diagnose(["scripts/x.py", "RENOVATION.md"], []) is None)
        ck("0-Doc (c): Archiv-Pfad ist keine aktive Doc → legitim",
           _null_doc_diagnose([f"{wurzeln.REL_VORHABEN}/{wurzeln.ARCHIV_ORDNER}/alt.md"], []) is None)
    finally:
        os.path.isfile = _echt
    ck("0-Doc (c): GELÖSCHTE Vorhaben-Doc im Manifest → legitim, KEIN Alarm",
       _null_doc_diagnose([f"{wurzeln.REL_VORHABEN}/KONZEPT_Geloescht_XYZ.md"], []) is None)
    ck("0-Doc (c): leeres Manifest → legitim, kein Alarm",
       _null_doc_diagnose([], []) is None)
    ck("0-Doc: Docs gefunden → nie Alarm",
       _null_doc_diagnose(None, ["egal"]) is None)

    # --- FIX 2: Rückwärts-Scan gegen KÜNFTIGEN Inhalt (nicht Worktree) ---
    ck("fix2: _is_active_papier_doc_path — aktive Vorhaben-Doc",
       _is_active_papier_doc_path(f"{wurzeln.REL_VORHABEN}/x_bauplan.md") is True)
    ck(f"fix2: _is_active_papier_doc_path — {wurzeln.ARCHIV_ORDNER}/-Unterordner NICHT aktiv",
       _is_active_papier_doc_path(f"{wurzeln.REL_VORHABEN}/{wurzeln.ARCHIV_ORDNER}/alt.md") is False)
    ck("fix2: _is_active_papier_doc_path — `_`-Präfix NICHT aktiv",
       _is_active_papier_doc_path(f"{wurzeln.REL_VORHABEN}/_backup.md") is False)
    ck("fix2: _is_active_papier_doc_path — Fremd-Ordner NICHT aktiv",
       _is_active_papier_doc_path("docs/other/x.md") is False)
    # Kern-Fall: eine UNVERÄNDERTE main-Doc (nicht in additions, nur in future via _tree)
    # verlinkt auf einen von der Welle gelöschten Pfad → MUSS gefunden werden. Inhalt
    # per _contents injiziert (steht für den main-Baum-Stand; im Live-Lauf via git show).
    fut = {f"{wurzeln.REL_VORHABEN}/unchanged.md"}
    dels2 = [f"{wurzeln.REL_VORHABEN}/alt.md"]
    cont = {f"{wurzeln.REL_VORHABEN}/unchanged.md": "siehe [alt](alt.md)\n"}
    fb = run_gate_main("x", "x", dels2, [], [], _tree=fut, _contents=cont)
    ck("fix2: unveränderte main-Doc verlinkt auf gelöschten Pfad → Fund",
       len(fb) == 1 and fb[0]["check"] == "A-del")
    # Gegenprobe: verlinkt sie NICHT auf einen gelöschten Pfad → kein Fund.
    cont_ok = {f"{wurzeln.REL_VORHABEN}/unchanged.md": "siehe [x](unchanged.md)\n"}
    ck("fix2: unveränderte main-Doc ohne Link auf gelöschten Pfad → kein Fund",
       run_gate_main("x", "x", dels2, [], [], _tree=fut, _contents=cont_ok) == [])
    # _archive-Doc im future wird NICHT rückwärts-gescannt (nicht aktiv).
    fut_arch = {f"{wurzeln.REL_VORHABEN}/{wurzeln.ARCHIV_ORDNER}/old.md"}
    cont_arch = {f"{wurzeln.REL_VORHABEN}/{wurzeln.ARCHIV_ORDNER}/old.md": "siehe [alt](../alt.md)\n"}
    ck(f"fix2: {wurzeln.ARCHIV_ORDNER}/-Doc im future → nicht gescannt (kein Fund)",
       run_gate_main("x", "x", dels2, [], [], _tree=fut_arch, _contents=cont_arch) == [])

    # --- Check E: Disziplin-Titel-Extraktion (portabel über alle Träger-Formate) ---
    txt_form = "1. ALPHA — eins.\n2. BETA — zwei."
    sh_form = ('    "1. ALPHA — eins.\\n"\n    "2. BETA — zwei."')
    js_form = "`1. ALPHA — eins.\n2. BETA — zwei.`"
    exp = ["1. ALPHA — eins.", "2. BETA — zwei."]
    ck("extract: titel.txt-Form", extract_disziplin_titel(txt_form) == exp)
    ck("extract: .sh-String-Form (Quote + literales \\n)",
       extract_disziplin_titel(sh_form) == exp)
    ck("extract: .js-Template-Literal-Form", extract_disziplin_titel(js_form) == exp)
    ck("extract: alle drei Formen identisch",
       extract_disziplin_titel(txt_form) == extract_disziplin_titel(sh_form)
       == extract_disziplin_titel(js_form))
    ck("extract: Nicht-Titel-/Kommentarzeilen ignoriert",
       extract_disziplin_titel("# Kopf\nDISZIPLIN-KERN (x):\n1. A — y.") == ["1. A — y."])
    # Fix 5: nummerierte Kommentarzeile (#/ //) darf NICHT als Extra-Titel zählen.
    ck("extract Fix5: nummerierte `#`-Kommentarzeile → kein Extra-Titel",
       extract_disziplin_titel("# 3. NUR EIN KOMMENTAR — ignorieren.\n1. A — y.")
       == ["1. A — y."])
    ck("extract Fix5: nummerierte `//`-Kommentarzeile → kein Extra-Titel",
       extract_disziplin_titel("//  9. FAKE — nicht zaehlen.\n1. A — y.\n2. B — z.")
       == ["1. A — y.", "2. B — z."])
    # Fix 5 (Erweiterung): mehrzeiliger /* … */-Block — auch die INNEN-Zeile ohne
    # `*`-Präfix (`2. y */`) darf kein Extra-Titel werden.
    ck("extract Fix5-block: mehrzeiliger /* … */-Block → alle Innen-Zeilen übersprungen",
       extract_disziplin_titel("/* 1. X — im block.\n2. Y — noch im block. */\n"
                               "1. A — echt.\n2. B — echt.")
       == ["1. A — echt.", "2. B — echt."])
    ck("extract Fix5-block: single-line /* … */ bleibt Kommentar",
       extract_disziplin_titel("/* 1. X — kommentar. */\n1. A — echt.") == ["1. A — echt."])

    # Fix 3: Struktur-Assertion — genau DISZIPLIN_TITEL_ERWARTET Titel, lückenlos 1..N.
    # Die Fixture folgt der Konstante (Zahl der Titel in regeln/disziplin_kern_titel.txt),
    # statt eine Zahl zu wiederholen.
    n = DISZIPLIN_TITEL_ERWARTET
    voll = [f"{i}. T{i} — x." for i in range(1, n + 1)]
    ck(f"struktur Fix3: exakt {n}, 1..{n} → kein Befund",
       pruefe_titel_struktur("x", voll) == [])
    ck(f"struktur Fix3: nur {n - 1} Titel → Befund",
       len(pruefe_titel_struktur("x", voll[:n - 1])) >= 1)
    ck(f"struktur Fix3: {n} Titel aber Lücke (1..{n - 1},{n + 1}) → Befund",
       len(pruefe_titel_struktur("x", voll[:n - 1] + [f"{n + 1}. T{n + 1} — x."])) >= 1)
    ck("struktur Fix3: Konstante = Titel in der Einzelquelle titel.txt",
       len(extract_disziplin_titel(open(TITEL_QUELLE, encoding="utf-8").read())) == n)

    # --- W3-a: Auslöser-/Trigger-Beleg im Stand (_ausloeser_fehlt) --------------
    ck("_ausloeser_fehlt: `Auslöser: —` → fehlt (Gedankenstrich ist kein Wort)",
       _ausloeser_fehlt("Auslöser: —") is True)
    ck("_ausloeser_fehlt: `Auslöser: .` → fehlt (Satzzeichen ist kein Wort)",
       _ausloeser_fehlt("Auslöser: .") is True)
    ck("_ausloeser_fehlt: leer → fehlt",
       _ausloeser_fehlt("") is True and _ausloeser_fehlt(None) is True)
    ck("_ausloeser_fehlt: `Trigger: y` → vorhanden",
       _ausloeser_fehlt("Trigger: y") is False)
    ck("_ausloeser_fehlt: `**Trigger:** ein Grund` (fett) → vorhanden (R2 Markdown)",
       _ausloeser_fehlt("**Trigger:** ein Grund") is False)
    ck("_ausloeser_fehlt: `*Auslöser:* x` (kursiv) → vorhanden (R2 Markdown)",
       _ausloeser_fehlt("*Auslöser:* x") is False)
    ck("_ausloeser_fehlt: `**Trigger:** `agy`-Version` (Backtick-Wert) → vorhanden (R3)",
       _ausloeser_fehlt("**Trigger:** `agy`-Version") is False)
    ck("_ausloeser_fehlt: `Trigger: `SYS-LOOP-01`-Aufgriff` (Backtick-Wert) → vorhanden (R3)",
       _ausloeser_fehlt("Trigger: `SYS-LOOP-01`-Aufgriff") is False)

    # --- Check F6: GitHub-Naht (W-ABBAU-6), an erfundenen Papieren ---
    import tempfile
    with tempfile.TemporaryDirectory() as _tmp:
        def _p(name, kopf):
            pfad = os.path.join(_tmp, name)
            with open(pfad, "w", encoding="utf-8") as fh:
                fh.write("# BAUPLAN — T\n\n" + kopf + "\n\n## Ziel\n\nx\n")
            return pfad
        _docs = [_p("BAUPLAN_ZU.md", "**Ticket:** #7"),
                 _p("BAUPLAN_OFFEN.md", "**Ticket:** #8"),
                 _p("BAUPLAN_OHNE.md", "")]
        _antwort = [{"number": 7, "state": "CLOSED"}, {"number": 8, "state": "OPEN"}]
        st, _msg, bef = check_f6(gh_fn=lambda: _antwort, docs=_docs)
        ck("check_f6: geschlossenes Ticket + aktives Papier → warn, Befund F6 mit Pfad",
           st == "warn" and len(bef) == 1 and bef[0]["check"] == "F6"
           and "BAUPLAN_ZU.md" in bef[0]["datei"])

        def _gh_kaputt():
            raise RuntimeError("Probe: gh nicht angemeldet")
        st, msg, bef = check_f6(gh_fn=_gh_kaputt, docs=_docs)
        ck("check_f6: gh-Fehler → skip mit Grund, nie ok",
           st == "skip" and "Probe" in msg and bef == [])
        st, msg, _bef = check_f6(gh_fn=lambda: [{"number": i, "state": "OPEN"}
                                                for i in range(F6_GH_LIMIT)], docs=_docs)
        ck("check_f6: Antwort am Limit → skip (womöglich abgeschnitten)",
           st == "skip" and str(F6_GH_LIMIT) in msg)
        st, _msg, _bef = check_f6(gh_fn=lambda: [], docs=[_docs[2]])
        ck("check_f6: kein Papier mit Ticket-Feld → ok ohne Abruf", st == "ok")

    # --- check_h (Namens-Norm) — Codex-Gegencheck W-DOCFIX-CLI, Fund 5:
    # der Check ging ohne jeden Positiv-/Negativfall live. Reine Namens-/Pfad-
    # Logik → kein Datei-IO nötig, die Pfade müssen nicht existieren.
    #
    # Wurzel aus REPO_ROOT ableiten, NICHT hartkodieren (Codex-Runde-2-Fund):
    # ein fester Set-Ordner-Pfad hätte den Selbsttest nach dem
    # Transport nach main / in einen anderen Set-Worktree brechen lassen —
    # genau die Sorte stiller Regression, die der Test verhindern soll.
    _R = REPO_ROOT.replace("\\", "/").rstrip("/") + "/" + papier_pfade.VORHABEN_ROOT + "/"
    ck("check_h: norm-konformer Referenz-Name → kein Befund",
       check_h(_R + "referenz/REFERENZ_X.md") == [])
    ck("check_h: falsches Präfix im Typ-Ordner → 1 Befund (der reale SETUP_-Vorfall)",
       len(check_h(_R + "referenz/SETUP_X.md")) == 1)
    ck("check_h: Befund trägt Kennung H (zählt hart, nicht als A/B/C/D-Fremdkennung)",
       all(x["check"] == "H" for x in check_h(_R + "referenz/SETUP_X.md")))
    ck("check_h: Datei im abgeschafften bauplaene-Ordner → kein Typ → 1 Befund",
       len(check_h(_R + "bauplaene/KONZEPT_X.md")) == 1)
    ck("check_h: flache typ-lose Fremd-Ablage → 1 Befund (Umgehungs-Loch zu)",
       len(check_h(_R + "SETUP_X.md")) == 1)
    ck("check_h: Anker RENOVATION_PLAN.md → Ausnahme, kein Befund",
       check_h(_R + "RENOVATION_PLAN.md") == [])
    ck("check_h: Anker RENOVATION_ARCHIV.md → Ausnahme, kein Befund",
       check_h(_R + "RENOVATION_ARCHIV.md") == [])
    ck("check_h: Pfad ausserhalb des Repos → kein Befund (kein Crash)",
       check_h("C:/woanders/REFERENZ_X.md") == [])

    # --- V1a (SYS-REPO-RUNTIME-01): Listen als Datei ---
    import argparse as _ap
    import tempfile as _tf

    _ordner = _tf.mkdtemp(prefix="ks_docgate_v1a_")
    try:
        def _ns(**kw):
            n = _ap.Namespace(files=None, deletions=None, additions=None,
                              files_from=None, deletions_from=None, additions_from=None)
            n.__dict__.update(kw)
            return n

        _voll = os.path.join(_ordner, "voll.txt")
        _viele = sorted(f"{wurzeln.REL_VORHABEN}/bericht_{i:05d}.md" for i in range(1800))
        pfadliste.schreibe(_viele, _voll)
        _a = _ns(files_from=_voll)
        ck("V1a: --files-from füllt args.files vollständig",
           _aufloesen_listen_dateien(_a) is None and _a.files == _viele)
        ck("V1a: Testfall ist der echte Blocker (Argumentfolge zu lang)",
           sum(len(p) + 1 for p in _viele) > 32767)

        _leer = os.path.join(_ordner, "leer.txt")
        with open(_leer, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n\n")           # nur Leerzeilen (das Format kennt keine Kommentare)
        _b = _ns(files_from=_leer)
        # Der gefährliche Fall: würde die leere Datei als "nicht angegeben"
        # gelesen, prüfte das Tor plötzlich ALLE Docs statt keiner — und ein
        # Manifest-Scope-Tor ohne Scope ist ein anderes Tor.
        ck("V1a: leere Datei = leere Liste, NICHT 'nicht angegeben'",
           _aufloesen_listen_dateien(_b) is None and _b.files == [])

        _c = _ns(files=["a.md"], files_from=_voll)
        ck("V1a: --files + --files-from gleichzeitig → Fehlermeldung",
           "NICHT geraten" in (_aufloesen_listen_dateien(_c) or ""))

        _kaputt = os.path.join(_ordner, "kaputt.txt")
        with open(_kaputt, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("docs/a.md\nX:/absolut/b.md\n")
        _d = _ns(deletions_from=_kaputt)
        ck("V1a: fehlerhafte Listendatei → Fehlermeldung (nie Teil-Liste)",
           "absoluter Pfad" in (_aufloesen_listen_dateien(_d) or ""))
        ck("V1a: nach Fehler bleibt die Liste unberührt", _d.deletions is None)

        _e = _ns(additions_from=os.path.join(_ordner, "gibtsnicht.txt"))
        ck("V1a: fehlende Listendatei → Fehlermeldung",
           "nicht gefunden" in (_aufloesen_listen_dateien(_e) or ""))

        _f = _ns()
        ck("V1a: ohne -from-Argumente unverändert (kein Bruch des Alt-Wegs)",
           _aufloesen_listen_dateien(_f) is None and _f.files is None
           and _f.deletions is None and _f.additions is None)
    finally:
        for _n in os.listdir(_ordner):
            try:
                os.remove(os.path.join(_ordner, _n))
            except OSError:
                pass
        try:
            os.rmdir(_ordner)
        except OSError:
            pass

    # --- O6 Kern-Anker (Fixtures zur Laufzeit gebaut: die Datei trägt selbst keinen Anker) ---
    kern = "AGENTS" + ".md"
    k_namen = kernanker_namen("# Titel\n## Halte-Liste\n- **Go nur am echten Halt.** Text\n")
    kp = os.path.join(DOCS, "regel_x.md")
    ck("O6: Namen = Überschriften + fette Regel-Anfänge (ohne Schluss-Punkt)",
       k_namen == {"Titel", "Halte-Liste", "Go nur am echten Halt"})
    ck("O6: Zeilen-Anker wird gemeldet, mit Reparaturzeile (Positiv)",
       any(b["check"] == "O6" and b["zeile"] == 1 and "Reparatur" in b["detail"]
           for b in check_kernanker(kp, f"siehe `{kern}:83` dort", k_namen)))
    ck("O6: Anker mit Commit-Pin ist ausgenommen (Negativ)",
       check_kernanker(kp, f"alt (`{kern}:83 @ b57825692b`)", k_namen) == [])
    ck("O6: unbekannter Abschnitt wird gemeldet (Positiv)",
       any("Gibt es nicht" in b["detail"]
           for b in check_kernanker(kp, f"siehe `{kern}` §„Gibt es nicht“.", k_namen)))
    ck("O6: gültiger Abschnitt (Überschrift, fetter Anfang, auch mit Punkt) bleibt still (Negativ)",
       check_kernanker(kp, f"{kern} §„Halte-Liste“ und `{kern}` §„Go nur am echten Halt.“",
                       k_namen) == [])
    ck("O6: Vorlage mit spitzen Klammern wird nicht geprüft",
       check_kernanker(kp, f"`{kern}` §„<Name>“", k_namen) == [])

    print(f"[selftest] {'🟢 alle gruen' if not fails else '🔴 FEHLER: ' + ', '.join(fails)}")
    return 0 if not fails else 1

class _WerkzeugFehlerParser(argparse.ArgumentParser):
    """argparse-Parser, dessen Aufruf-Fehler mit Exit 1 enden statt mit 2.

    SYS-TOR-EXITCODE-01: `2` ist in diesem Werkzeug reserviert für „objektiver
    Doc-Befund" — der Aufrufer lässt genau diesen Code per `--override` durchwinken.
    Ein Aufruf-Fehler ist aber gar keine Doc-Aussage: es wurde nichts geprüft.
    argparse endet dafür standardmäßig mit `2` (`ArgumentParser.error` →
    `self.exit(2, ...)`), also mit demselben Code wie ein echter Fund — genau die
    Verwechslung, die am 2026-08-06 einen nie gelaufenen Prüfer durchwinkbar machte.

    Überschrieben wird NUR `error()`. `exit()` bleibt unberührt, damit `--help`
    weiterhin mit 0 endet.
    """

    def error(self, message):                      # noqa: D102 (argparse-Vertrag)
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def offene_tickets_vollstaendig():
    """Ohne stille Default-Kappung: Limit verdoppeln bis die Antwort kürzer ist."""
    # 30 = dokumentierter gh-Default (https://cli.github.com/manual/gh_issue_list,
    # Abruf 2026-11-07). Nur Startgröße, KEIN Deckel; voller Batch erzwingt Neuabruf.
    limit = 30
    while True:
        argv = ["gh", "issue", "list", "--state", "open", "--json", "number,title",
                "--limit", str(limit)]
        print("[messung-vorhaben] " + " ".join(argv), file=sys.stderr)
        r = subprocess.run(argv, cwd=WORKSPACE_ROOT, capture_output=True, text=True,
                           encoding="utf-8", stdin=subprocess.DEVNULL,
                           **verborgen_kwargs())
        if r.returncode:
            raise RuntimeError(f"gh Exit {r.returncode}: {r.stderr}")
        antwort = json.loads(r.stdout)
        if not isinstance(antwort, list):
            raise ValueError("Ticket-Antwort ist keine Liste")
        if len(antwort) < limit:
            return antwort
        limit *= 2


# Kennung einer Initiative im Dateinamen, z. B. `SYS-SCHLANK-01` in `BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung.md`.
# Wert: Großbuchstaben-Segmente, Bindestrich, endet auf Ziffern. Quelle: Bauplan SYS-SCHLANK-01 (Zuordnung
# über Kennung gegen Ticket-Titel). Folge: nur ein EINDEUTIGER Treffer in genau einem offenen Ticket-Titel
# ordnet zu; kein oder mehrere Treffer = „nicht zuordenbar“ (nie geraten).
_KENNUNG_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-\d+")


def _ticket_ueber_kennung(rel, titel_je_nr):
    """Ticketnummer, wenn die Kennung im Dateinamen in genau einem offenen Ticket-Titel steht, sonst None."""
    kennungen = set(_KENNUNG_RE.findall(os.path.basename(rel)))
    treffer = {nr for nr, titel in titel_je_nr.items() for k in kennungen
               if re.search(r"(?<![A-Za-z0-9-])" + re.escape(k) + r"(?![A-Za-z0-9-])", titel)}
    return next(iter(treffer)) if len(treffer) == 1 else None


def messung_vorhaben(tickets):
    """Offene Tickets MIT Planpapier; alle lebenden Papiere in genau einem Ordner.

    Papiere ohne Kopf-Feld `**Ticket:**` werden über die Kennung im Dateinamen gegen die Ticket-Titel
    zugeordnet (nur eindeutig); der Rest zählt als `nicht_zuordenbar` und steht NICHT im Nenner —
    das Ergebnis sagt das laut (`hinweis`)."""
    if not isinstance(tickets, list):
        raise ValueError("Tickets-JSON muss eine vollständige Liste sein")
    offen = set()
    titel_je_nr = {}
    for ticket in tickets:
        nr = ticket["number"]
        if not isinstance(nr, int) or isinstance(nr, bool) or nr <= 0:
            raise ValueError(f"Ungültige Ticketnummer: {nr!r}")
        if "state" in ticket:
            if ticket["state"].upper() == "CLOSED":
                continue
            if ticket["state"].upper() != "OPEN":
                raise ValueError(f"Unbekannter Ticketzustand: {ticket['state']!r}")
        if nr in offen:
            raise ValueError(f"Doppelte Ticketnummer: {nr}")
        offen.add(nr)
        if isinstance(ticket.get("title"), str):
            titel_je_nr[nr] = ticket["title"]
    papiere = set()
    for muster in papier_pfade.papier_globs():
        for pfad in glob.glob(os.path.join(REPO_ROOT, muster)):
            rel = _abs_to_repo_rel(pfad)
            if os.path.isfile(pfad) and papier_pfade.doc_typ(rel) in ("bauplan", "konzept", "memo"):
                papiere.add(pfad)
    for w, _, namen in os.walk(DOCS):
        for name in namen:
            pfad = os.path.join(w, name)
            if papier_pfade.unbekannte_vorhaben_tiefe(_abs_to_repo_rel(pfad)):
                papiere.add(pfad)
    zuordnung, fehler = _f6_papiere(sorted(papiere))
    if fehler:
        raise RuntimeError("Unlesbare Papiere: " + json.dumps(fehler, ensure_ascii=False))
    je_ticket = {}
    ohne_ticket = []
    ueber_kennung = {}
    for _, rel, nummern in zuordnung:
        if not nummern:
            nr_k = _ticket_ueber_kennung(rel, titel_je_nr)
            if nr_k is None:
                ohne_ticket.append(rel)
                continue
            ueber_kennung[rel] = nr_k
            nummern = [nr_k]
        for nr in set(nummern) & offen:
            je_ticket.setdefault(nr, []).append(rel)
    erfuellt = []
    for nr, pfade in sorted(je_ticket.items()):
        ordner = {papier_pfade.vorhaben_ordner(p) for p in pfade}
        if None not in ordner and len(ordner) == 1:
            erfuellt.append(nr)
    nenner, zaehler = len(je_ticket), len(erfuellt)
    return {"offene_tickets": len(offen), "nenner": nenner, "zaehler": zaehler,
            "prozent": 100 * zaehler / nenner if nenner else None,
            "erfuellte_tickets": erfuellt,
            "papiere_je_ticket": {str(n): p for n, p in sorted(je_ticket.items())},
            "papiere_ohne_ticket": ohne_ticket,
            "nicht_zuordenbar": len(ohne_ticket),
            "zugeordnet_ueber_kennung": ueber_kennung,
            "hinweis": (f"Der Anteil gilt nur über zuordenbare Papiere; {len(ohne_ticket)} Papier(e) "
                        "ohne Ticket-Feld und ohne eindeutige Kennung sind nicht zuordenbar und stehen nicht im Nenner.")}


def messung_main(argv):
    parser = _WerkzeugFehlerParser(description="Anteil offener Tickets mit Planpapier im Vorhaben-Ordner")
    parser.add_argument("--tickets-json", help="Vollständige Liste [{number, state?}]; ohne state = offen")
    args = parser.parse_args(argv)
    try:
        if args.tickets_json is not None:
            with open(args.tickets_json, encoding="utf-8-sig") as fh:
                tickets = json.load(fh)
        else:
            tickets = offene_tickets_vollstaendig()
        ergebnis = messung_vorhaben(tickets)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"[messung-vorhaben] FEHLER: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    print(f"[messung-vorhaben] nicht zuordenbar: {ergebnis['nicht_zuordenbar']} — {ergebnis['hinweis']}",
          file=sys.stderr)
    if ergebnis["nenner"] == 0:
        print("Keine offenen Tickets mit zugeordnetem Planpapier: Anteil nicht bestimmbar.", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "messung-vorhaben":
        return messung_main(argv[1:])
    parser, args = _parse(argv)
    if args.selftest and (args.gate or args.kernanker or args.gate_main):
        print("[papier-check] STOP: --selftest und Tor-Modi schliessen sich aus",
              file=sys.stderr)
        return 1
    if not (args.gate or args.kernanker):
        try:
            return _main((parser, args))
        except Exception:
            if not args.gate_main:
                raise
            import traceback
            traceback.print_exc(file=sys.stderr)
            return 1
    sammlung = PruefSammlung()  # Besitzer vor jeder Pruefung, Diagnose und Ausgabe
    token = _sammlung.set(sammlung)
    try:
        code = _main((parser, args))
        if code == 1:  # Aufruf-Fehler sind keine ausgefallene Pruefung
            return 1
        if code == 3 and not sammlung.ausfaelle:
            sammlung.ausfaelle.append("Papier-Pruefung nicht abgeschlossen")
    except Exception as exc:
        sammlung.ausfall("Papier-Pruefung/Diagnose/Ausgabe", exc)
        sammlung.notzeilen(["%s:%s %s" % (b["datei"], b["zeile"], b["detail"])
                           for b in sammlung.funde])
    finally:
        _sammlung.reset(token)
    return sammlung.code()


def _parse(argv):
    parser = _WerkzeugFehlerParser(
        allow_abbrev=False,
        description="Melder für die aktiven Vorhaben-Docs (tote Links, Plan-Aufbau, "
                    "Namens-Norm; Hinweis F6 über GitHub; Disziplin-Drift als eigener "
                    "Modus). Exit je Modus: Default 0 · --gate 2/3 · --gate-main 2/1 · "
                    "--selftest 1 · --disziplin-drift nonzero bei Drift. "
                    "Exit 2 = objektiver DOC-Befund; Ausfall bei --gate/--kernanker = 3, "
                    "Aufruf-Fehler und Werkzeug-Fehler bei --gate-main = 1. "
                    "Voller Exit-Vertrag: Modul-Docstring.")
    parser.add_argument("--json", action="store_true",
                        help="Maschinenlesbar: Liste von {check, datei, zeile, detail}.")
    parser.add_argument("--selftest", action="store_true",
                        help="Logik-Selbsttest (_select_requested, check_d, check_h, F6-Naht, "
                             "gate-main, Check E) und Exit.")
    modi = parser.add_mutually_exclusive_group()
    modi.add_argument("--gate", action="store_true",
                        help="Tor-Modus: exit 2 bei objektiven Funden (A+D+H). "
                             "Ohne --gate: exit 0 (reiner Melder).")
    parser.add_argument("--disziplin-drift", action="store_true",
                        help="Disziplin-Titel-Drift + Parität-Canary (Check E, SYS-06): "
                             "titel.txt == Backup == Plugin (portabel), Live-Hook-Vergleich "
                             "(oder Skip), opencode-Version gegen PIN. exit 2 nur bei "
                             "portabler/Live-Hook-Drift; Canary/Skip = exit 0.")
    modi.add_argument("--kernanker", action="store_true",
                        help="Kern-Anker (O6): kein Zeilen-Anker auf AGENTS.md in lebenden "
                             "Dateien (regeln, docs/referenz, docs/tech, agents, scripts, "
                             ".opencode/agent, .claude), und jeder Verweis mit Paragraphzeichen "
                             "nennt einen Abschnitt, den AGENTS.md hat. Befund mit Reparaturzeile; "
                             "exit 2 bei Funden, 3 bei Werkzeug-Fehler.")
    parser.add_argument("--no-opencode", action="store_true",
                        help="Mit --disziplin-drift: den opencode-Canary auslassen "
                             "(reiner Text-Drift-Check, kein Subprozess).")
    modi.add_argument("--gate-main", action="store_true",
                        help="Tor gegen main: prüft tote Links gegen den Datei-Stand, der "
                             "NACH dem Transport auf main liegt (future = main-Baum − "
                             "--deletions ∪ --additions). exit 2 bei Funden. Braucht "
                             "--main-root + --pinned-main. Handwerkzeug für Verschiebe-PRs "
                             "(Regel „Dauerwissen retten“).")
    parser.add_argument("--main-root", default=None,
                        help="main-Worktree (für --gate-main: Quelle des ls-tree-Baums).")
    parser.add_argument("--pinned-main", default=None,
                        help="Gepinnter main-SHA, gegen den geprüft wird (--gate-main).")
    parser.add_argument("--deletions", nargs="*", default=None,
                        help="repo-rel. Pfade, die die Welle von main LÖSCHT (--gate-main).")
    parser.add_argument("--additions", nargs="*", default=None,
                        help="repo-rel. Pfade, die die Welle main HINZUFÜGT (--gate-main).")
    parser.add_argument("--files", nargs="*", default=None,
                        help="Manifest-Scope: nur diese Docs prüfen (repo-rel. Pfad "
                             "oder eindeutiger Basename). Nicht-Vorhaben-Docs still ignoriert. "
                             "Leere Liste (`--files` ohne Argumente) = keine Vorwärts-Docs.")
    # V1a (SYS-REPO-RUNTIME-01): dieselben drei Listen als DATEI (Windows-Argumentgrenze
    # 32.767 Zeichen). Leere Datei ist erlaubt und bedeutet dasselbe wie die leere
    # Argumentliste (= keine Vorwärts-Docs), NICHT "nicht angegeben".
    parser.add_argument("--files-from", dest="files_from", default=None, metavar="DATEI",
                        help="Wie --files, aber aus einer Datei (ein Pfad je Zeile, "
                             "UTF-8, keine Kommentare).")
    parser.add_argument("--deletions-from", dest="deletions_from", default=None,
                        metavar="DATEI", help="Wie --deletions, aber aus einer Datei.")
    parser.add_argument("--additions-from", dest="additions_from", default=None,
                        metavar="DATEI", help="Wie --additions, aber aus einer Datei.")
    return parser, parser.parse_args(argv)


def _main(parsed):
    parser, args = parsed
    if any(getattr(args, inline) is not None and getattr(args, datei) is not None
           for inline, datei in _LISTEN_PAARE):
        print("[papier-check] STOP: Listen-Schalter (z.B. --files und --files-from) "
              "schliessen sich aus", file=sys.stderr)
        return 1
    fehler = _aufloesen_listen_dateien(args)
    if fehler:
        print(f"[papier-check] 🔴 STOP: {fehler}", file=sys.stderr)
        # Unlesbare Liste: Ausfall 3 bei --gate/--kernanker, sonst wie zuvor 1;
        # nie Fund 2, denn es wurde kein einziges Doc geprueft.
        return 3 if (args.gate or args.kernanker) and not args.gate_main else 1

    # --disziplin-drift ist nicht mit --gate/--gate-main kombinierbar: klarer Fehler
    # statt stillem Bypass des Doc-Tors (Codex-Post W-NEU-OC-REMINDER, Fix 2).
    if args.disziplin_drift and (args.gate or args.gate_main):
        parser.error("--disziplin-drift ist nicht mit --gate/--gate-main kombinierbar "
                     "(das Doc-Tor würde still übersprungen). Getrennt aufrufen.")

    if args.selftest:
        return _selftest()

    if args.kernanker:
        try:
            anzahl, befunde = run_kernanker()
        except RuntimeError as e:
            print(f"[kernanker] 🔴 Prüfer-Fehler: {e}", file=sys.stderr)
            return 3
        sammlung = _sammlung.get()
        if sammlung is not None:
            for b in sammlung.funde:
                if b not in befunde:
                    befunde.append(b)
        funde = [b for b in befunde if b["check"] != "Ausfall"]
        ausfaelle = [b for b in befunde if b["check"] == "Ausfall"]
        if args.json:
            print(json.dumps(befunde, ensure_ascii=False, indent=2))
        else:
            print(f"Kern-Anker (O6) — {anzahl} Datei(en) geprüft, {len(funde)} Befund(e)")
            for f in funde:
                print(f"  {f['datei']}:{f['zeile']}  {f['detail']}")
            for f in ausfaelle:
                print(f"  Ausfall: {f['detail']}")
            if not befunde:
                print("  🟢 keine Zeilen-Anker, keine unbekannten Abschnitte.")
        return sammlung.code()  # Urteil aus derselben aeusseren Sammlung wie main().

    if args.disziplin_drift:
        res = check_disziplin_drift(run_opencode=not args.no_opencode)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(render_disziplin_drift(res))
        blocking = len(res["portable"]) + (1 if res["env_hook"][0] == "fail" else 0)
        return 2 if blocking > 0 else 0

    if args.gate_main:
        if not args.main_root or not args.pinned_main:
            parser.error("--gate-main braucht --main-root und --pinned-main.")
        lage = _null_doc_diagnose(args.files, aktive_docs(args.files))
        if lage:
            print(f"[gate-main] 🔴 0-Doc-Alarm: {lage}", file=sys.stderr)
            return 1  # NICHT 2 — siehe --gate unten
        try:
            befunde = run_gate_main(args.main_root, args.pinned_main,
                                    args.deletions or [], args.additions or [],
                                    args.files)
        except RuntimeError as e:
            print(f"[gate-main] 🔴 Prüfer-Fehler: {e}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(befunde, ensure_ascii=False, indent=2))
        else:
            print(f"Doc-Tor gegen main — {len(befunde)} Befund(e) "
                  f"(pinned {str(args.pinned_main)[:12]})")
            for f in befunde:
                print(f"  {f['datei']}:{f['zeile']}  {f['detail']}")
            if not befunde:
                print("  🟢 keine toten/gelöschten main-Links.")
        return 2 if befunde else 0

    docs, a, d, h = run(files=args.files, gate=True) if args.gate else run(files=args.files)
    if args.gate:
        # Auch eine Regel ohne Rueckgabe hat ihre bewiesenen Funde schon gemeldet.
        sammlung = _sammlung.get()
        for b in a + d + h:
            if b["check"] == "Ausfall":
                if b["detail"] not in sammlung.ausfaelle:
                    sammlung.ausfaelle.append(b["detail"])
            elif b not in sammlung.funde:
                sammlung.fund(b)
        for b in sammlung.funde:
            gruppe = {"A": a, "D": d, "H": h}[b["check"]]
            if b not in gruppe:
                gruppe.append(b)
    # F6 ist papier-global; seine Hinweise zaehlen nie in die Gate-Summe.
    try:
        f6 = check_f6()
    except Exception as exc:  # Pruefergrenze: bereits bewiesene Funde bleiben sichtbar
        if not args.gate:
            raise
        import traceback
        traceback.print_exc(file=sys.stderr)
        detail = f"F6 Prüfer-Fehler: {type(exc).__name__}: {exc}"
        a.append(_befund("Ausfall", "F6", None, detail))
        f6 = ("skip", detail, [])

    if args.json:
        # F6-Status und -Grund reisen als eigener Eintrag mit (`check` = "F6-status"),
        # damit ein `skip` nicht wie ein sauberer Lauf aussieht. Advisory: zählt nie ins Tor.
        f6_status = {"check": "F6-status", "datei": None, "zeile": None,
                     "detail": f6[1], "status": f6[0]}
        print(json.dumps(a + d + h + f6[2] + [f6_status], ensure_ascii=False, indent=2))
    else:
        print(render_text(docs, a, d, h, f6=f6))

    if args.gate:
        # 0-Doc-Alarm ZUERST: „0 Docs geprüft, keine Befunde" ist sonst nicht von
        # „alles sauber" zu unterscheiden. Ausfall 3, NICHT Fund 2;
        # ein daneben bewiesener Fund hat weiterhin Vorrang.
        lage = _null_doc_diagnose(args.files, docs)
        if lage:
            _befund("Ausfall", "gate", None, "0-Doc-Alarm: " + lage)
            print(f"[gate] 🔴 0-Doc-Alarm: {lage}", file=sys.stderr)
        # Das Urteil steht vor Diagnose/Ausgabe bereits in main().sammlung.
        return sammlung.code()
    return 0  # Melder-Default: IMMER 0


if __name__ == "__main__":
    sys.exit(main())
