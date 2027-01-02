#!/usr/bin/env python3
"""
Kalter Stern - brief_preflight (Brief-Tore und mechanische Brief-Hilfen)

W-GH-2a (SYS-GATE-HARD-01 Phase 2) zog die Inline-Python-Tore aus dem
ks-brief-build-Skill-Body in ein dediziertes Programm. SYS-SPERRABRISS-01/E5
schnitt Anmelde-Tore und Pflicht-Checks aus der Brief-Pruefung; Hans hat am
2026-10-23 (E5b) entschieden: Punkt 18 (IDEEN-Quittung) und Punkt 19
(abgenommene Beispiele im Auftrag) kommen als harte Haekchen zurueck — Wortlaut
vor e6d5ec1eb; seit W-ABBAU-3 meldet #18 ohne Sperrtafel nur „entfaellt" und
blockt nie, das Verb `check-ideen-quittung` fiel mit W-ABBAU-9. Bleiben
geloescht: #4, #8, #10, #11, #16, #17 (Leitfaden-Block 0f) und die
Unterbefehle `check-guides` / `codex-pfad`.

Vertrag (Reihenfolge + Exit-Codes, kanonisch): regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md
Phase PREFLIGHT `WFB-PRE-07a..07e`. Bei Widerspruch gilt das Doc, NICHT dieses
Skript.

W-ABBAU-9 (#941): die Verben `snapshot-lock`, `lock-refresh` und
`check-ideen-quittung` sind entfernt — ihr letzter Aufrufer war der Plugin-Skill
ks-brief-build, dessen neue Fassung die Sperrtafel nicht mehr kennt. Der
Self-Check verlangt keinen Abschnitt `## LOCKED-FILES` mehr (#3 entfaellt), das
Geruest hat ihn nicht mehr. Die IDEEN-Quittung #18 bleibt als Haekchen im
Self-Check (Hans-Entscheid E5b).

Struktur wie die Phase-1-Auslagerung welle_claim_preflight.py: REINE Funktionen
`(ok: bool, meldung: str)` ohne sys.exit + duenne CLI-Wrapper, die die Exit-Codes
setzen. So sind die Tore aus den Golden-Tests heraus aufrufbar, ohne Subprocess.

Subcommands (CLI-Vertrag: docs/tech/SCRIPTS.md):
  memory-lookup         Schritt 3 — Touch-Eingabe -> Memory-Bullets.
                        Exit: 0 ok / 1 Dead-Green / 2 kaputte Tabelle / 3 IO.
  brief-skelett         Schritt 4 — die 7 Auftrags-Sektionen auf stdout
                        (kein Datei-Write). Exit 0.
  bericht-check         Bericht-Datei: Pflichtfelder und je neuem Test der
                        vorhandene Nachbar + unterscheidender Fehler. Exit 0/2/3.
  self-check            Schritt 5 — harte Haekchen: #9 Pflicht-Sektionen,
                        #19 abgenommene Beispiele; #18 IDEEN-Quittung meldet
                        nur „entfaellt" (blockt nie), #3 LOCKED-FILES
                        entfaellt (W-ABBAU-9); Urteils-Punkte als
                        '∫ ROUTER-URTEIL'-Hinweis. Exit: 0 ok / 2 Block / 3 IO.
                        W-ABBAU-3 (E6): liest keine Sperrtafel mehr — es gibt
                        keinen Claim-Eintrag; #19 arbeitet auf dem Ticket-Weg
                        ohne Claim (`_p19_weg_schlank`).
  cross-grep            Schritt 0 — 4 Pre-Welle-Greps -> Aufrufer-Inventar.
                        Exit: 0 ok / 2 kein Repo-Root / 3 arg/IO.
  mockup-check          Schritt 0e — mockups/-Existenz in den Ticket-Ordnern, MELDEND.
                        Exit: 0 / 2 kein Repo-Root / 3 IO.
  selftest              Golden-Roundtrips (Fixture-Root, NIE die echte
                        Sperrtafel). Exit 0/1.

Pfad-Trennung (Netto-Null zum Skill):
  - PROT-Suche: ueber das Set-Worktree-Toplevel (git rev-parse --show-toplevel),
    --repo-root / REPO_ROOT als Test-Seam/Override.
  - main_root: Zustands-Ort fuer die Weg-Lesung (W-ABBAU-3: keine
    Sperrtafel mehr; W-RG-9: keine Schalter-Datei mehr); --main-root / MAIN_ROOT als Test-Seam.

ENV+Flag-Fallback (Netto-Null): jeder Eingabe-Parameter ist sowohl als Flag als
auch als ENV lesbar (Flag hat Vorrang):
  --welle-id / WELLE_ID · --set-id / SET_ID · --brief-file / BRIEF_FILE ·
  --repo-root / REPO_ROOT · --main-root (Default: Hauptordner aus wurzeln.systemorte()).
UTF-8 ueberall (encoding='utf-8', kein cp1252-Default).

Exit-Codes (pro Subcommand — KEINE Vereinheitlichung):
  memory-lookup:              0 ok · 1 Dead-Green · 2 kaputte Tabelle · 3 IO.
  brief-skelett:              0.
  self-check:                 0 ok · 2 Block · 3 IO.
  cross-grep:                 0 ok · 2 kein Repo-Root · 3 arg/IO.
  mockup-check:               0 meldend · 2 kein Repo-Root · 3 IO.
  selftest:                   0 gruen · 1 rot.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# PL-1a (SYS-SUITE-PFADLECK): zentrale Code-Wurzel-Aufloesung. Diese Datei wohnt
# in scripts/ — der eigene Ordner traegt code_root.py (kein Suchpfad-Trick noetig).
_KS_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _KS_SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _KS_SCRIPTS_DIR)
import code_root  # noqa: E402
import wurzeln  # noqa: E402
from cli_adapter import PI_HELFER_STARTSATZ  # noqa: E402

# W-ABBAU-3 (E6): dieselbe Quelle, aus der `sperrlisten_abzug.py` den Namen
# liest — ohne den Umweg ueber das Alt-Modul.

def _default_main_root() -> str:
    """Hauptordner aus der Ort-Einstellung, sonst aus seiner Lage (je Aufruf)."""
    return wurzeln.systemorte().hauptordner


# W-ABBAU-3 (E6): Wortlaut fuer Pruefpunkte, die von der Sperrtafel lebten
# (#13 Klasse, #14 Set-Modus, #18 IDEEN-Quittung).
_ENTFAELLT = "entfällt, keine Sperrtafel"


# A3 (SYS-BAUSYSTEM-01, 2026-08-15): Hier standen `_code_root()` und die
# Konstante `_REPO_ROOT_OF_FILE`. Beide waren seit PL-1a (2026-08-05) ohne
# Aufrufer — die Umstellung auf `code_root.repo_root(__file__)` hat sie
# ersetzt, aber nicht entfernt. Gemessen vor der Streichung: null Aufrufe in
# dieser Datei, im Hauptordner und in den Tests.
def _import_utils():
    """Laedt `utils` aus dem eigenen Arbeitsordner (PL-1a).

    Ohne Parameter (A3): das fruehere `main_root` wurde angenommen und im
    Rumpf NIE benutzt — die Wurzel kommt seit PL-1a ausschliesslich aus dem
    eigenen Ort der Datei. Ein Parameter, der nichts tut, liest sich wie eine
    Zusicherung, die es nicht gibt.
    """
    sys.path.insert(0, code_root.repo_root(__file__))
    import utils  # noqa: E402
    return utils


def _import_gate_vorflug():
    """gate_vorflug.py wohnt im selben scripts/-Ordner wie diese Datei."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gate_vorflug  # noqa: E402
    return gate_vorflug


def _git_toplevel() -> str | None:
    """Set-Worktree-Toplevel (fuer die PROT-Suche). None wenn kein Repo."""
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return out.stdout.strip().replace("\\", "/")


def _repo_root(override: str | None) -> str | None:
    """PROT-/Snapshot-Repo-Root: Override (Flag/ENV) oder git toplevel des CWD."""
    if override:
        return override.replace("\\", "/").rstrip("/")
    return _git_toplevel()


# ===========================================================================
# Schritt 0c — Lock-Snapshot + Lock-Refresh: entfernt (W-ABBAU-9, #941)
# ===========================================================================
# W-ABBAU-3 (E6) liess `snapshot-lock`/`lock-refresh` als Ein-Zeilen-Verben
# stehen, weil der Plugin-Skill ks-brief-build sie rief. Dessen neue Fassung
# ruft sie nicht mehr; Verben, Funktionen und Selbsttest-Faelle sind entfernt.


# ===========================================================================
# Schritt 0e-IQ — IDEEN-Quittungs-Schranke
# ===========================================================================

def _lies_weg_sicher(set_id, main_root, cwd=None):
    """Ein Lese-Weg; Kontextfehler und echte IO-Fehler laufen zum Aufrufer.

    Kein Rueckfall auf alt: nur `set_schalter.lies_weg` entscheidet anhand
    desselben Arbeitsorts, bei fehlendem cwd anhand des Prozess-Arbeitsorts."""
    import set_schalter          # derselbe Baum: scripts/ steht in sys.path
    return set_schalter.lies_weg(set_id, root=main_root, cwd=cwd)


def check_ideen_quittung(welle_id: str, set_id: str, repo_root: str | None,
                         main_root: str, utils_mod, sperr_mod,
                         override: str | None) -> tuple[int, str]:
    """Schritt 0e-IQ — Rueckgabe (exit_code, meldung), immer exit 0.

    Nur noch Haekchen #18 des Self-Checks ruft diese Funktion (das eigene
    CLI-Verb `check-ideen-quittung` ist mit W-ABBAU-9 entfernt).

    W-ABBAU-3 (E6): Die Schranke lebte vom Feld `pending_idee_quittung` im
    Claim-Eintrag der Sperrtafel; diese Datei liest die Tafel nicht mehr.
    Darum immer „entfaellt, keine Sperrtafel", ohne erneute Weglesung.
    Alle Parameter sind ohne Wirkung; sie bleiben
    in der Signatur, weil Self-Check und Tests sie so aufrufen.
    """
    return 0, f"[Schritt 0e] IDEEN-Quittung {_ENTFAELLT}."


# ===========================================================================
# Schritt 3 — Memory-Lookup (Touch -> Memory-Bullets, W5b-1a Bauteil 1)
# ===========================================================================
# Der ks-brief-build-Skill bildet erwartete Datei-Touches auf Memory-Bullets ab
# (Schritt 3, SKILL.md-Tabelle). Die Zuordnungs-DATEN liegen in
# `scripts/regeln_lookup.json` unter dem eigenen Schluessel
# `brief_memory_situationen`; die Lade-/Match-Logik wird aus `regeln_index.py`
# WIEDERVERWENDET (kein zweiter Abgleich — Ein-Werkzeug-Prinzip, wie schon der
# `lookup`-Verb dort wohnt). Dead-Green-Riegel: ein genanntes Ziel, das es in
# `regeln/` nicht (mehr) gibt, ist exit 1 — der Brief zeigte sonst ins Leere.


def _veroeffentlichte_regeln() -> str:
    """Standard-Quellwurzel: VEROEFFENTLICHTE_FASSUNG/regeln (B.3, bewusste
    Plan-Aenderung — CWD/Set-ID waehlen keine zweite Wahrheit). Lazy Import."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import wurzeln  # noqa: E402  (leicht, stdlib-rein)
    return wurzeln.VEROEFFENTLICHTE_FASSUNG + "/regeln"


def _import_regeln_index():
    """regeln_index.py wohnt im selben scripts/-Ordner wie diese Datei."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import regeln_index  # noqa: E402
    return regeln_index


def memory_lookup(touches: str, regeln_index_mod, tabelle: str | None = None,
                  regeln_root: str | None = None) -> tuple[int, str]:
    """Schritt 3 — Touch -> Memory-Bullets. Rueckgabe (exit_code, text).

    exit 0 = Bullets ausgegeben (situative Treffer + die 3 Immer-Memories).
    exit 1 = Dead-Green: ein genanntes Ziel existiert nicht in regeln/.
    exit 2 = kaputte/leere Tabelle (BriefMemoryFehler kategorie 'tabelle').
    exit 3 = IO (Lookup-Tabelle nicht lesbar; kategorie 'io').

    Default-regeln_root ist bewusst die VEROEFFENTLICHTE Quelle (B.3);
    explizite Seams (tabelle/regeln_root) bleiben unverändert benennbar."""
    # Standardwurzel auf veroeffentlichte Quelle (B.3) — EIN Ort entschieden.
    wurzel = regeln_root if regeln_root else _veroeffentlichte_regeln()
    try:
        eintraege = regeln_index_mod.lade_brief_memory(tabelle)
    except regeln_index_mod.BriefMemoryFehler as exc:
        rc = 3 if exc.kategorie == "io" else 2
        return rc, f"[memory-lookup] 🔴 {exc}"
    ausgewaehlt = regeln_index_mod.match_brief_memory(eintraege, touches)
    out = [f"[memory-lookup] Touch-Eingabe: {touches!r}"]
    tot: list[str] = []
    weich: list[tuple] = []
    seen: set = set()
    for e in ausgewaehlt:
        bullet = e.get("bullet") or ", ".join(e.get("ziele", []))
        tag = " (Immer)" if e.get("immer") else ""
        if bullet not in seen:
            seen.add(bullet)
            out.append(f"- {bullet}{tag}")
        for z in e.get("ziele", []):
            status, grund = regeln_index_mod.brief_memory_ziel_status(z, wurzel)
            if status == "fehlt" and z not in tot:
                tot.append(z)
            elif status == "ueberholt":
                weich.append((z, grund))
    n_sit = sum(1 for e in ausgewaehlt if not e.get("immer"))
    n_immer = sum(1 for e in ausgewaehlt if e.get("immer"))
    out.append(f"  → {n_sit} situative Treffer + {n_immer} Immer-Memory(s).")
    for z, grund in weich:
        out.append(f"  🟡 {z} erklaert sich selbst fuer ueberholt "
                   f"(\"{grund[0]}\", Kopfzeile {grund[1]}) — Ziel pruefen.")

    if tot:
        out.append(f"[memory-lookup] 🔴 DEAD-GREEN: {len(tot)} genanntes Ziel "
                   f"existiert nicht in regeln/: {', '.join(tot)}")
        out.append("  → Tabelle korrigieren (umbenannt/geloescht?) — der Brief "
                   "zeigte sonst ins Leere.")
        return 1, "\n".join(out)
    return 0, "\n".join(out)


# ===========================================================================
# Schritt 4 — Auftrags-Skelett rendern (7 Sektionen, W5b-1a Bauteil 2)
# ===========================================================================
# Die Auftrags-Sektionen aus SKILL.md Schritt 4; W-ABBAU-9 (#941) strich die
# fruehere achte Sektion `LOCKED-FILES` (keine Sperrtafel mehr). Nur
# stdout, KEIN Datei-Write (Abgrenzung zu `gate_vorflug.py skelett`, das
# Plan-Doc-DATEIEN schreibt — darum der eigene Verb-Name `brief-skelett`). Der
# Router fuellt die [Platzhalter]; die Sektions-Struktur ist der Vertrag, den
# `self-check` #9 gegen den fertigen Brief prueft.

BRIEF_SKELETT_SEKTIONEN = """## Auftrag
[Eine Zeile.]
Rechnerlast/Zeit: [Wert + Quelle + Konsequenz, nur aus Vorhandenem; oder entfällt, weil <Grund>.]
Testliste: [Neue Test-IDs; oder entfällt, weil <Grund>.]
Testgrenzen: [Je Grenze: fängt / fängt nicht; oder entfällt, weil <Grund>.]
Rückverfolgung: [Je neuem Test eine Zeile: Test-ID | Fundstelle (Datei und Abschnitt oder Beispiel-Nr.) | „Satz wörtlich“; oder entfällt, weil <Grund>.]

## CWD-Konvention (Stab10 — heilt #39 D28, KONZEPT §3.3.1; verschärft 2026-06-04 W-Disz-BriefWT-1)
CWD = Welle-Worktree-Pfad — ableitbar via `$(git rev-parse --show-toplevel)`, konkret der Ticket-Ordner `<Arbeitsordner-Dach>/<nr>`. NIEMALS den Hauptordner `<Hauptordner>` als CWD wenn Set-Modus aktiv (KONZEPT §3.3.1 Disziplin, Stab9 live-bewährt). Sub muss CWD im Bericht bestätigen.

## Kontext
[Warum das gebaut wird, was vorher passiert ist, welche Datei-Stellen betroffen sind. Konkret mit Pfaden und Zeilennummern, nicht abstrakt.]

## Was du tun sollst
[Schritt-für-Schritt-Anleitung. Maximal 5-7 Schritte. Bei jedem Schritt: was lesen, was ändern, wie verifizieren.]

## Harte Regeln
[Welle-spezifische Constraints. Konkret, nicht generisch. Anti-Fallback, Persona-Schutz, Audit-Pflicht etc.]
H8: Tests nicht ueberspringen (skip/xfail) oder loeschen, damit etwas gruen wird.
V7/V8: Keine Pruefung abschwaechen oder Wartezeit/Timeout erhoehen, damit
etwas gruen wird; Abweichung nur mit Begruendungszeile im Test.
Verify RED: mindestens ein neuer Test auf dem alten Stand rot; gruene
Absicherungs-Tests bleiben erlaubt. Vorab den gefangenen Fehler nennen.

### Beispiele (schreibgeschützt)
[Die nummerierten Beispiel-Zeilen wörtlich aus dem Block „Beispiele zur Abnahme" des Plan-Papiers der Welle — nichts kürzen, nichts umformulieren. Ordnet das Plan-Papier die Beispiele mehreren Bau-Schritten zu: dazu ein Satz, welche dieser Schritt erfüllen muss.]
Diese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden.
[Hat die Welle keine Beispiel-Pflicht (Einzel-Welle ohne Konzept, reine Papier-Welle): statt dieses Blocks genau eine Zeile, die mit „Beispiele: entfällt, weil" beginnt und den Grund nennt.]

## Verifikation während des Baus
[Per Tool: grep-Checks, JSON-Validity, Syntax-Checks die du selbst durchführst BEVOR du fertig meldest. Pyflakes echte Ausgabe + Runtime-Smoke pro neue Funktion. Tests: nur die der geänderten Dateien lokal (kein Lauf über ganz `tests/`; `-n` nur für die V5-Probe); die volle Reihe ist Sache der CI.]

## Bericht-Format
Nicht belegt: [Offene Belege oder keine.]
Testliste: [Ausschliesslich neue Test-IDs, eine je Zeile; oder entfällt, weil <Grund>.]
Testgrenzen: [Je Grenze: fängt / fängt nicht; oder entfällt, weil <Grund>.]
Nächstliegender vorhandener Test: [Je neuem Test: neue Test-ID | vorhandener Test oder keiner mit Suchbeleg | Fehler, den nur der neue fängt: konkreter Fehler. Ohne neuen Test: entfällt, weil <Grund>.]
Rückverfolgung: [Je neuem Test eine Zeile: Test-ID | Fundstelle (Datei und Abschnitt oder Beispiel-Nr.) | „Satz wörtlich“. Ohne neuen Test: entfällt, weil <Grund>.]
Bei 🟢 kompakt (siehe Hygiene-Block unten). Bei 🟡/🔴 ausführlich pro Auffälligkeit."""

# Die 7 Sektions-Ueberschriften des gerenderten Skeletts (W-ABBAU-9: ohne
# LOCKED-FILES).
BRIEF_SKELETT_HEADERS = (
    "Auftrag", "CWD-Konvention", "Kontext",
    "Was du tun sollst", "Harte Regeln", "Verifikation während des Baus",
    "Bericht-Format",
)

# Pflicht-Teilmenge, die `self-check` #9 hart prueft (SYS-SPERRABRISS-01/E5;
# E5b 2026-10-23: auch mit zurueckgeholtem #18/#19 bleibt diese Teilmenge):
# Arbeitsordner, Schreibrechte, Bericht zuerst in Datei.
BRIEF_PFLICHT_SEKTIONEN = ("CWD-Konvention", "Harte Regeln", "Bericht-Format")


def fehlende_pflicht_sektionen(text):
    """Punkt 9: nur Ueberschriften-Praesenz, kein Urteil zur Inhaltsguete."""
    return [h for h in BRIEF_PFLICHT_SEKTIONEN
            if re.search(r"^#{2,}\s+" + re.escape(h), text, re.M) is None]


TEST_PFLICHT_FELDER = (
    "Testliste", "Testgrenzen", "Nicht belegt",
    "Nächstliegender vorhandener Test",
    "Rechnerlast/Zeit",  # GL-37 #4261: Pflichtzeile nur im Auftrag, nicht im Bericht
)


def _test_felder(text: str) -> dict[str, list[str]]:
    """Gemeinsamer Parser fuer Brief und Bericht (#3389).

    Kanonisch: Feldname am Zeilenanfang mit Doppelpunkt, danach Inhalt;
    direkt folgende Markdown-Listenzeilen gehoeren zum Feld. Wiederholungen
    sind erlaubt (Brief: Auftrag/Bericht; Bericht: je neuem Test ein Nachbar).
    Fliesstext und Codebloecke gelten nicht als Feld.
    """
    fields = {name: [] for name in TEST_PFLICHT_FELDER}
    pattern = re.compile(r"^(" + "|".join(map(re.escape, fields)) + r"):[ \t]*(.*)$")
    current = None
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            current = None
            continue
        if fence is not None:
            continue
        if re.match(r"^\s*[-*]\s+" + RUECKVERFOLGUNG + r":", line):
            current = None  # eigene Pflichtzeile mit Listenstrich, keine Fortsetzung des Felds
            continue
        match = pattern.match(line)
        if match:
            current = match[1]
            fields[current].append(match[2].strip())
        elif current and re.match(r"^\s*[-*]\s+", line):
            fields[current][-1] += "\n" + line.strip()[2:].strip()
        elif line.strip():
            current = None
    return fields


def _nur_platzhalter(value: str) -> bool:
    """Unausgefuellte Geruestwerte sind kein Nachweis (Brief und Bericht)."""
    value = value.strip(". ,;:!?()\t\r\n")
    return (not value or value.casefold() in {"grund", "platzhalter", "…"}
            or bool(re.fullmatch(r"\[.*\]|<.*>", value, re.DOTALL)))


def _entfaellt_mit_grund(value: str) -> bool:
    match = re.fullmatch(r"entfällt, weil\s+(.+)", value.strip())
    if not match:
        return False
    return not _nur_platzhalter(match[1])


def _test_feld_fehler(fields: dict[str, list[str]]) -> list[str]:
    """Dieselbe Inhaltspruefung fuer Brief #22 und Bericht, auch bei Wiederholung."""
    errors = []
    for name, values in fields.items():
        if not values or any(not value.strip() for value in values):
            errors.append(f"Pflichtzeile fehlt oder leer: {name}:")
        if any(value.strip() and _nur_platzhalter(value) for value in values):
            errors.append(f"Pflichtzeile fehlt (nur Platzhalter): {name}:")
        if any(value.strip().startswith("entfällt, weil")
               and not _entfaellt_mit_grund(value) for value in values):
            errors.append(f"{name}: entfaellt braucht einen echten Grund, keinen Platzhalter")
    return errors


RUECKVERFOLGUNG = "Rückverfolgung"
#: E23 T5: Ueberschrift des Blocks, den `graph_prototype_w_graph2.py` an den Audit-Pruefstoff haengt
#: (nur ein Schreiber, kein Leser: `gegencheck.py` erkennt sie nicht, der Schalter entscheidet).
RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT = "## Rückverfolgung der neuen Tests (Satz der Anforderung je Test)"


def rueckverfolgung_zeilen(text: str) -> list[str]:
    """Werte aller Zeilen `Rückverfolgung: <Wert>` ausserhalb von Codebloecken (#3646 E23 T1).

    Eine Zeile je neuem Test: `Test-ID | Fundstelle | „Satz“`. Ein fuehrender Listenstrich
    ist erlaubt. Auch von `scripts/gegenprobe_test.py` benutzt (Saetze in der Meldung).
    """
    werte, fence = [], None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            fence = marker if fence is None else (None if marker == fence else fence)
            continue
        if fence is not None:
            continue
        match = re.match(r"^\s*(?:[-*]\s+)?" + RUECKVERFOLGUNG + r":[ \t]*(.*)$", line)
        if match:
            werte.append(match[1].strip())
    return werte


# Ein Erkenner fuer Test-IDs an allen Stellen (Auftrag, Bericht, `gegenprobe_test.py`; #3646 R6):
# optional `datei(::Klasse)::`, Name `test_…`, optional `[Parameter]` (Leerraum und `[`/`]` im
# Parameter erlaubt, auch `|`: das Feldtrenner-`|` steht ausserhalb von Klammern, siehe
# `felder_teilen`; ein `|` ausserhalb der Klammer macht den Token zu keiner Test-ID).
_TEST_ID_RE = re.compile(r"(?:[^\s|\[\]:]+::)?(?:[A-Za-z_]\w*::)*test_\w+(?:\[.+\])?")


def felder_teilen(wert: str, max_teile: int) -> list[str]:
    """Wie `wert.split("|", max_teile - 1)`, aber ein `|` innerhalb `[...]` trennt nicht.

    Eine gemeinsame Trennung fuer Rueckverfolgungs- und Nachbarzeile (Bericht, Auftrag,
    `gegenprobe_test.py`). Grenze: eine nicht geschlossene `[` schluckt den Rest der Zeile.
    """
    teile, aktuell, tiefe = [], [], 0
    for zeichen in wert:
        if zeichen == "[":
            tiefe += 1
        elif zeichen == "]" and tiefe:
            tiefe -= 1
        if zeichen == "|" and tiefe == 0 and len(teile) < max_teile - 1:
            teile.append("".join(aktuell))
            aktuell = []
        else:
            aktuell.append(zeichen)
    teile.append("".join(aktuell))
    return teile


def ist_test_id(token: str) -> bool:
    """Ist `token` eine ganze Test-ID (`datei::[Klasse::]test_name[param]` oder nackt `test_name`)?"""
    return _TEST_ID_RE.fullmatch(token) is not None


def _kurzname(token: str) -> str:
    """Letzter Namensteil einer Test-ID; `::` innerhalb `[...]` (Parameter) trennt nicht."""
    kopf, klammer, rest = token.partition("[")
    return kopf.rsplit("::", 1)[-1] + klammer + rest


def _test_namen_aus_liste(werte: list[str]) -> list[str]:
    """Test-IDs (`datei::name`, sonst nackter Name) aus der Testliste; Nicht-Test-Tokens entfallen.

    Kommas/Semikolons innerhalb `[...]` (Parametrisierungs-ID, auch verschachtelt) trennen nicht.
    """
    namen = []
    for wert in werte:
        for token in _klammer_token(wert):
            token = token.strip("`-*").replace("\\", "/")
            # Parameter-IDs duerfen Leerraum enthalten (`test_x[a b]`); `_klammer_token` hielt sie schon.
            if ist_test_id(token):
                namen.append(token)
    return namen


def _unlesbare_eintraege(werte: list[str]) -> list[str]:
    """Testlisten-Eintraege, die einen Testpfad oder `::` nennen, aber keine gueltige Test-ID sind.

    Beispiele: `tests/test_x.py` (Datei statt Test), `tests/a.py::test_x.` (Satzzeichen). Freitext
    ohne Pfad zaehlt nicht (Grenze: er wird nicht erkannt).
    """
    rest = []
    for wert in werte:
        for token in _klammer_token(wert):
            token = token.strip("`-*").replace("\\", "/")
            if token and not ist_test_id(token) and re.search(r"\.py\b|::|^test_", token):
                rest.append(token)
    return rest


def _klammer_token(wert: str) -> list[str]:
    """Zerlegt an Leerraum, `·`, `,`, `;` ausserhalb von `[...]`; Klammern duerfen verschachtelt sein.

    Grenze: eine nicht geschlossene `[` schluckt den Rest der Zeile (siehe `_klammern_unbalanciert`).
    """
    token, aktuell, tiefe = [], [], 0
    for zeichen in wert:
        if zeichen == "[":
            tiefe += 1
        elif zeichen == "]" and tiefe:
            tiefe -= 1
        if tiefe == 0 and (zeichen.isspace() or zeichen in "·,;"):
            if aktuell:
                token.append("".join(aktuell))
                aktuell = []
        else:
            aktuell.append(zeichen)
    if aktuell:
        token.append("".join(aktuell))
    return token


def _klammern_unbalanciert(wert: str) -> bool:
    tiefe = 0
    for zeichen in wert:
        if zeichen == "[":
            tiefe += 1
        elif zeichen == "]" and tiefe:
            tiefe -= 1
    return tiefe != 0


def _satz_ohne_anfuehrung(satz: str) -> str:
    return satz.strip().strip("„“”\"'»«").strip()


def _satz_in_anfuehrung(satz: str) -> bool:
    """Pflichtform `„<Satz>“` (auch `„…”`, Mischform `„…"` oder gerade `"…"`): beide Zeichen muessen stehen."""
    satz = satz.strip()
    return len(satz) >= 2 and ((satz[0] == "„" and satz[-1] in '“”"')
                               or (satz[0] == '"' and satz[-1] == '"'))


def _rueckverfolgung_fehler(text: str, test_namen: list[str]) -> list[str]:
    """Pflichtzeile je neuem Test (#3646 E23 T1); dieselbe Funktion fuer Brief #22 und Bericht.

    Fuer jeden Namen aus `test_namen` muss eine Zeile `Rückverfolgung: <ID> | <Fundstelle> |
    „<Satz>“` stehen; fehlende, leere oder Platzhalter-Teile blocken. Ohne neue Tests
    (Testliste entfaellt) wird nichts verlangt; eine ausgeleerte Platzhalter-Zeile blockt
    trotzdem. Prueft Form, nicht ob der Satz den Test traegt (T5, geparkt).
    """
    werte = rueckverfolgung_zeilen(text)
    errors = []
    for wert in werte:
        if _nur_platzhalter(wert):
            errors.append(f"{RUECKVERFOLGUNG}: nur Platzhalter oder leer: {wert or '(leer)'}")
        elif wert.startswith("entfällt, weil") and not _entfaellt_mit_grund(wert):
            errors.append(f"{RUECKVERFOLGUNG}: entfaellt braucht einen echten Grund")
    ids = list(dict.fromkeys(test_namen))
    for name in ids:
        gueltig = False
        kurz = _kurzname(name)
        # Nackter Name in der Zeile nur zulaessig, wenn kein zweiter neuer Test ihn teilt.
        eindeutig = sum(1 for i in ids if _kurzname(i) == kurz) == 1
        # Nackter Name in der Testliste: eine volle ID aus der Rueckverfolgung erfuellt ihn nur, wenn
        # genau eine volle ID mit diesem Namen dort steht (sonst ist die Datei nicht bestimmbar).
        volle = {felder_teilen(w, 3)[0].strip().strip("`").replace("\\", "/") for w in werte
                 if len(felder_teilen(w, 3)) == 3
                 and "::" in felder_teilen(w, 3)[0].partition("[")[0]
                 and _kurzname(felder_teilen(w, 3)[0].strip().strip("`")) == kurz}
        mehrdeutig = "::" not in name.partition("[")[0] and len(volle) > 1
        if mehrdeutig:
            errors.append(f"{RUECKVERFOLGUNG}: {name} steht in der Testliste ohne Datei, aber "
                          f"{len(volle)} Zeilen tragen diesen Namen ({', '.join(sorted(volle))}); "
                          "die volle ID `datei::name` in die Testliste schreiben")
            continue
        for wert in werte:
            teile = felder_teilen(wert, 3)
            kennung = teile[0].strip().strip("`").replace("\\", "/")
            if (len(teile) == 3
                    and (kennung == name
                         or (_kurzname(kennung) == kurz
                             and ("::" not in name.partition("[")[0]
                              or ("::" not in kennung.partition("[")[0] and eindeutig))))
                    and teile[1].strip() and not _nur_platzhalter(teile[1])
                    and _satz_in_anfuehrung(teile[2])
                    and _satz_ohne_anfuehrung(teile[2])
                    and not _nur_platzhalter(_satz_ohne_anfuehrung(teile[2]))):
                gueltig = True
        if not gueltig:
            errors.append(f"{RUECKVERFOLGUNG}: {name} | <Fundstelle> | „<Satz>“ fehlt, "
                          "ist leer, nur Platzhalter oder steht ohne Anführungszeichen „…“")
    return errors


def _brief_test_feld_fehler(text: str) -> list[str]:
    """#22: Auftrag vor Bericht-Format; Bericht endet an der naechsten Sektion.

    Feldsyntax und Inhaltspruefung bleiben dieselben wie beim Bericht-Check.
    Ueberschriften in Codebloecken eroeffnen keinen echten Abschnitt.
    """
    sections = {"Auftrag": [], "Bericht-Format": [], "danach": []}
    section = "Auftrag"
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
        elif fence is None and re.match(r"^##[ \t]+", line):
            if line.strip() == "## Bericht-Format":
                section = "Bericht-Format"
            elif section == "Bericht-Format":
                section = "danach"
        sections[section].append(line)
    errors = _test_feld_fehler(_test_felder(text))
    for section, names in (("Auftrag", TEST_PFLICHT_FELDER[:2] + ("Rechnerlast/Zeit",)),
                           ("Bericht-Format", TEST_PFLICHT_FELDER[2:-1])):
        fields = _test_felder("\n".join(sections[section]))
        errors.extend(f"{section}: {error}" for error in _test_feld_fehler(
            {name: fields[name] for name in names}))
    # T1 (#3646 E23): Rueckverfolgung je neuem Test des Auftrags; Bericht-Format-Zeile ist nur Vorlage.
    auftrag = "\n".join(sections["Auftrag"])
    liste = _test_felder(auftrag)["Testliste"]
    # Eine `entfällt`-Liste nimmt nur sich selbst aus; weitere Testlisten mit Namen zaehlen weiter.
    echte = [w for w in liste if not _entfaellt_mit_grund(w)]
    errors.extend(f"Auftrag: Testliste: unbalancierte eckige Klammer in: {w}"
                  for w in echte if _klammern_unbalanciert(w))
    errors.extend(f"Auftrag: Testliste: volle Test-ID nötig (`datei::test_name`), kein Test erkannt "
                  f"in: {t}" for t in _unlesbare_eintraege(echte))
    errors.extend(f"Auftrag: {e}"
                  for e in _rueckverfolgung_fehler(auftrag, _test_namen_aus_liste(echte)))
    return errors


def bericht_check(text: str) -> tuple[int, list[str]]:
    """Formpruefung, kein Urteil ueber semantische Test-Doppelungen.

    Testliste nennt ausschliesslich neue Test-IDs (eine pro Zeile, optional
    Markdown-Liste). Nachbarzeile: neue ID | vorhandener Test/Suchbeleg |
    Fehler, den nur der neue fängt: <Fehler>. Kein neuer Test: begruendete
    Entfaellt-Zeile in Testliste und Nachbarfeld. Exit 0/2; IO im CLI-Wrapper.
    """
    fields = _test_felder(text)
    # GL-37 #4261: ein Bericht traegt die Auftrags-Pflichtzeile Rechnerlast/Zeit nicht.
    errors = _test_feld_fehler({k: v for k, v in fields.items() if k != "Rechnerlast/Zeit"})
    lists = fields["Testliste"]
    if len(lists) != 1:
        errors.append("Testliste: genau eine Liste neuer Test-IDs erforderlich")
    elif _entfaellt_mit_grund(lists[0]):
        if not any(_entfaellt_mit_grund(v)
                   for v in fields["Nächstliegender vorhandener Test"]):
            errors.append("Nächstliegender vorhandener Test: entfällt, weil <Grund> erforderlich")
    else:
        tests = [v.strip().strip("`") for v in "\n".join(lists).splitlines() if v.strip()]
        if not tests or any(not ist_test_id(t) for t in tests):
            errors.append("Testliste: neue Test-IDs oder entfällt, weil <Grund> erforderlich")
        for test in tests:
            matches = [felder_teilen(v, 3) for v in fields["Nächstliegender vorhandener Test"]
                       if felder_teilen(v, 2)[0].strip().strip("`") == test]
            valid = [parts for parts in matches if len(parts) == 3
                     and parts[1].strip()
                     and re.fullmatch(r"\s*Fehler, den nur der neue fängt:\s*\S.*",
                                      parts[2])]
            if not valid:
                errors.append(f"Nächstliegender vorhandener Test: {test} | vorhandener Test "
                              "| Fehler, den nur der neue fängt: <Fehler> fehlt oder leer")
    # T1 (#3646 E23): je neuem Test eine Rueckverfolgungs-Zeile (Testliste entfaellt: nichts verlangt)
    neue = ([] if len(lists) != 1 or _entfaellt_mit_grund(lists[0])
            else _test_namen_aus_liste(lists))
    errors.extend(_rueckverfolgung_fehler(text, neue))
    return (2 if errors else 0), errors


def brief_skelett(klasse, domain: str | None = None,
                  welle_id: str | None = None, touches: str = "") -> tuple[int, str]:
    """Schritt 4 — die 7 Auftrags-Sektionen rendern. Rueckgabe (0, text).

    Eine markdown-Kommentar-Kopfzeile traegt Klasse/Domain/Welle (keine eigene
    Sektion — die 7 Sektionen bleiben WOERTLICH die Quelle)."""
    kopf = f"<!-- ks-brief-build Auftrags-Skelett · Klasse {klasse}"
    if domain:
        kopf += f" · Domain {domain}"
    if welle_id:
        kopf += f" · Welle {welle_id}"
    kopf += " · 7 Sektionen (SKILL.md Schritt 4) — Router fuellt die [Platzhalter] -->"
    # Freitext wie memory-lookup: Komma, Leerraum oder eine Zeile je Pfad.
    pfade = [p.strip("`;") for p in re.split(r"[,\s]+", touches) if p.strip("`; ")]
    # Ein Modul ohne Punkt/Slash braucht die Verzeichnis-Schreibweise, damit
    # der gemeinsame Leser block_pfade() es nicht als Prosa verwirft.
    pfade = [p + "/" if "/" not in p and "." not in p else p for p in pfade]
    liste = "\n".join("- " + p for p in pfade) if pfade else "[Pfade, eine je Zeile]"
    block = "\n\n### Berührte Dateien\n<!-- reno:dateien -->\n" + liste + "\n<!-- /reno:dateien -->"
    sektionen = BRIEF_SKELETT_SEKTIONEN.replace(
        "\n\n## Was du tun sollst", block + "\n\n## Was du tun sollst", 1)
    orte = wurzeln.systemorte()
    dach = orte.arbeitsordner_dach
    # Laeuft das Skript aus einem Ticket-Ordner am neuen Ort, gilt dessen Dach.
    baum = code_root.repo_root(__file__)
    nr = os.path.basename(baum)
    neu = wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, nr, dach)[1] if nr.isdigit() else None
    if neu and os.path.normcase(os.path.realpath(neu)) == os.path.normcase(os.path.realpath(baum)):
        dach = os.path.dirname(neu).replace("\\", "/")
    sektionen = (sektionen.replace("<Arbeitsordner-Dach>", dach)
                 .replace("<Hauptordner>", orte.hauptordner))
    return 0, PI_HELFER_STARTSATZ + "\n\n" + kopf + "\n\n" + sektionen


# ===========================================================================
# Schritt 5 — Self-Check gegen die harten Haekchen #9/#18/#19 und die
# Urteils-Punkte (W5b-1a Bauteil 3)
# ===========================================================================
# Hart (🔴 Block = Exit 2): #9 die drei
# Pflicht-Sektionen (CWD-Konvention / Harte Regeln / Bericht-Format), #18 die
# IDEEN-Quittung (0e-IQ) und #19 die abgenommenen Beispiele (WFB-BEISPIELE-01);
# #3 (Abschnitt LOCKED-FILES) entfaellt mit W-ABBAU-9 (#941);
# #18/#19 reichen an die BESTEHENDEN check_ideen_quittung bzw.
# gate_vorflug.beispiel_bloecke durch (kein Nachbau). Die Urteils-Haekchen
# stehen als `⟳ ROUTER-URTEIL` (weder grün noch rot, blocken nicht,
# verschwinden nicht), die bedingten (#2/#13/#14) als `⟳ BEDINGT` — nie still
# falsch-grün. Kernregel (SCRIPTS.md „nicht-messbar nie still grün, aber
# Grün muss erreichbar sein").

_SC_GREEN = "🟢"
_SC_URTEIL = "⟳ ROUTER-URTEIL"
_SC_BEDINGT = "⟳ BEDINGT"
_SC_BLOCK = "🔴 BLOCK"
_SC_IO = "🔴 IO"

# Punkt 19 (SYS-ZIELFADEN-01 W3-2, WFB-BEISPIELE-01): die abgenommenen Beispiele
# der Welle stehen wörtlich im Auftrag. Gelesen wird über
# gate_vorflug.beispiel_bloecke — hier kein Nachbau der Block-Erkennung.
_P19_BLOCK_RE = re.compile(r"### Beispiele \(schreibgeschützt\)[ \t]*$")
_P19_AUSNAHME_RE = re.compile(r"Beispiele: entfällt, weil[ \t]+(?P<grund>\S.*?)[ \t]*$")
_P19_PLATZHALTER_GRUND = "<Grund>"
_P19_SATZ = "nicht ändern; nicht erfüllbar → abbrechen und melden"


def _p19_plan_papiere(entry: dict, repo_root: str | None):
    """BAUPLAN_*.md des Manifests unter repo_root lesen: ([(pfad, text)], fehler|None)."""
    pfade: list = []
    for pfad in entry["claimed_files"] + entry["claimed_plan_docs"]:
        name = os.path.basename(pfad.replace("\\", "/"))
        if name.startswith("BAUPLAN_") and name.endswith(".md") and pfad not in pfade:
            pfade.append(pfad)
    papiere = []
    for pfad in pfade:
        if repo_root is None:
            return [], f"Plan-Papier {pfad} nicht lesbar: kein Repo-Root"
        try:
            with open(os.path.join(repo_root, pfad), "rb") as fh:
                papiere.append((pfad, fh.read().decode("utf-8")))
        except (OSError, UnicodeDecodeError) as exc:
            return [], f"Plan-Papier {pfad} nicht lesbar: {exc}"
    return papiere, None


def _p19_nenne(b: dict) -> str:
    return f"{b['papier']}: {len(b['beispiele'])} Beispiele, Ziffer {b['abnahme_ziffer']}"


def _p19_stand(papiere, gueltig, abweichung, entwuerfe) -> str:
    """Die Blöcke der angemeldeten Papiere, die der Auftrag nicht trägt."""
    if not papiere:
        return "kein Plan-Papier (BAUPLAN_*.md) im Manifest der Welle angemeldet"
    teile = []
    if gueltig:
        teile.append("gültig abgenommen: " + "; ".join(
            f"{b['papier']} (Ziffer {b['abnahme_ziffer']})" for b in gueltig))
    for b in abweichung:
        e = b["abnahme"]["eingetragen"]
        grund = b["abnahme"]["abweichung"]
        if grund is None:
            grund = next(t["abweichung"] for t in b["test_zeilen"] if t["abweichung"])
        teile.append(f"Abnahme mit Abweichung in {b['papier']}: eingetragene Ziffer "
                     f"{'nicht lesbar' if e is None else e}, gerechnete {b['abnahme_ziffer']} ({grund})")
    if entwuerfe:
        teile.append(f"{len(entwuerfe)} Entwurf/Entwürfe ohne Abnahme-Zeile: " + "; ".join(
            f"{b['papier']} (Ziffer {b['abnahme_ziffer']})" for b in entwuerfe))
    if not teile:
        return "kein Beispiel-Block in den angemeldeten Plan-Papieren"
    return " · ".join(teile)


def _p19_papier_wurzel(repo_root: str | None) -> str | None:
    """Papier-Ordner des Ticket-Ordners ueber `ticket_sitzung.papier_ordner_von`
    (L6, B'4.2); None ohne Repo-Root. Ein `SystemExit` der Aufloesung geht an
    den Aufrufer, der ihn als Block ausweist."""
    if repo_root is None:
        return None
    import ticket_sitzung        # derselbe Baum: scripts/ steht in sys.path
    return str(ticket_sitzung.papier_ordner_von(repo_root))


def _p19_beispiele(brief_text: str, entry: dict | None, welle_id: str,
                   set_id: str, repo_root: str | None) -> tuple[str, str]:
    """Punkt 19 — Rueckgabe (marker, text). Liest nur; schreibt nichts.

    L6/L7 (B'4.2/B'4.3): die Plan-Papiere kommen aus dem Papier-Ordner
    (`papier_ordner_von`), die Test-Dateien der `**Test:**`-Zeilen aus dem
    Ticket-Ordner `repo_root`; die Aufloesung liest nur (git)."""
    if entry is None:
        return _SC_BLOCK, (f"BLOCK: kein Lock-Entry fuer welle_id={welle_id} "
                           f"chat_id={set_id} (ks-welle-claim ueberpruefen) — "
                           f"Plan-Papiere der Welle nicht bestimmbar")
    try:
        papier = _p19_papier_wurzel(repo_root)
    except (Exception, SystemExit) as exc:
        return _SC_BLOCK, f"Papier-Ordner nicht bestimmbar: {exc}"
    papiere, fehler = _p19_plan_papiere(entry, papier)
    if fehler is not None:
        return _SC_IO, fehler
    gv = _import_gate_vorflug()
    gueltig, abweichung, entwuerfe = [], [], []
    for pfad, text in papiere:
        for block in gv.beispiel_bloecke(text, repo_root):
            b = dict(block, papier=pfad)
            klasse = gv.beispiel_block_klassifizieren(b)
            if klasse == "entwurf":
                entwuerfe.append(b)
            elif klasse == "gueltig":
                gueltig.append(b)
            else:
                abweichung.append(b)
    zeilen = gv._BEISPIEL_ZEILENENDE_RE.sub("\n", brief_text).split("\n")

    for z in zeilen:
        m = _P19_AUSNAHME_RE.match(z)
        if m is not None and m.group("grund") != _P19_PLATZHALTER_GRUND:
            if gueltig:
                nennung = ("gültig abgenommene Blöcke der angemeldeten Plan-Papiere: "
                           + "; ".join(_p19_nenne(b) for b in gueltig))
            elif papiere:
                nennung = "kein abgenommener Block in den angemeldeten Plan-Papieren"
            else:
                nennung = "kein abgenommener Block (kein Plan-Papier im Manifest)"
            return _SC_BEDINGT, (f"Ausnahme-Zeile 'Beispiele: entfällt, weil {m.group('grund')}' "
                                 f"— Router bestätigt den Grund; {nennung}.")

    bloecke: list = []
    aktuell = None
    for z in zeilen:
        if _P19_BLOCK_RE.match(z):
            aktuell = []
            bloecke.append(aktuell)
        elif gv._BEISPIEL_UEBERSCHRIFT_ANFANG_RE.match(z):
            aktuell = None
        elif aktuell is not None:
            aktuell.append(z.rstrip())
    if not bloecke:
        return _SC_BLOCK, ("Beispiel-Block fehlt — entweder den Block '### Beispiele "
                           "(schreibgeschützt)' mit den Zeilen des abgenommenen Blocks aus "
                           "dem Plan-Papier einfügen, oder (keine Beispiel-Pflicht) die Zeile "
                           "'Beispiele: entfällt, weil <Grund>' mit einem Grund setzen "
                           "(Router bestätigt).")

    nummeriert = [[z for z in blk if gv._BEISPIEL_NUMMER_RE.match(z)] for blk in bloecke]
    abgedeckt = [set() for _ in nummeriert]
    massgeblich = []
    for b in gueltig:
        soll = b["beispiele"]
        getragen = False
        for k, ist in enumerate(nummeriert):
            for s in range(len(ist) - len(soll) + 1):
                if ist[s:s + len(soll)] == soll:
                    getragen = True
                    abgedeckt[k].update(range(s, s + len(soll)))
        if getragen:
            massgeblich.append(b)
    if not massgeblich:
        return _SC_BLOCK, ("kein maßgeblicher Block: keine abgenommene Beispiel-Liste des "
                           "Plan-Papiers steht vollständig und wortgleich im Auftrags-Block. "
                           + _p19_stand(papiere, gueltig, abweichung, entwuerfe))
    fremd = [z for k, ist in enumerate(nummeriert) for i, z in enumerate(ist)
             if i not in abgedeckt[k]]
    if fremd:
        kurz = fremd[0] if len(fremd[0]) <= 80 else fremd[0][:80] + "…"
        return _SC_BLOCK, (f"{len(fremd)} nummerierte Zeile(n) im Auftrags-Block gehören zu "
                           f"keinem maßgeblichen Block (veränderte oder fremde Zeile), erste: "
                           f"'{kurz}'. " + _p19_stand(papiere, gueltig, abweichung, entwuerfe))
    if any(not any(_P19_SATZ in z for z in blk
                   if not gv._BEISPIEL_NUMMER_RE.match(z)) for blk in bloecke):
        return _SC_BLOCK, (f"im Auftrags-Block fehlt der Satz '{_P19_SATZ}'.")
    zu_wenig = [b for b in massgeblich if len(b["beispiele"]) < 2]
    if zu_wenig:
        return _SC_BLOCK, ("maßgeblicher Block mit weniger als zwei Beispielen: "
                           + "; ".join(_p19_nenne(b) for b in zu_wenig))
    uebrige = [b for b in gueltig if all(b is not m for m in massgeblich)]
    hinweis = (" · Hinweis (blockt nicht), übrige Blöcke der angemeldeten Papiere: "
               + _p19_stand(papiere, uebrige, abweichung, entwuerfe)
               if uebrige or abweichung or entwuerfe else "")
    vorl = [b for b in massgeblich if b["abnahme"].get("vorlaeufig")]
    if vorl:
        hinweis += (" · Hinweis (blockt nicht): vorläufig abgenommen, Abhaken offen ("
                    + "; ".join(b["papier"] for b in vorl) + ")")
    return _SC_GREEN, ("Auftrag trägt " + "; ".join(_p19_nenne(b) for b in massgeblich)
                       + hinweis + ".")


def _p19_weg_schlank(main_root: str, repo_root: str | None) -> tuple[bool, str]:
    """Punkt 19, Weg-Weiche (SYS-SCHLANK-01 L6 E1) — (schlank?, Quelle).

    Ein Lese-Weg: `_lies_weg_sicher` am Arbeitsordner. Nur die Quelle
    "Ticket-Ordner" zaehlt; unbekannte Arbeitsorte werfen ValueError."""
    lesung = _lies_weg_sicher(None, main_root, cwd=repo_root)
    if (lesung is not None and lesung.get("stellung") == "schlank"
            and lesung.get("quelle") == "Ticket-Ordner"):
        return True, "Ticket-Ordner"
    return False, ""


def _p19_plan_papier_pruefen(repo_root: str | None, plan_papiere) -> tuple[list, str | None]:
    """Die mit --plan-papier genannten Pfade pruefen: ([relative Pfade], fehler|None).

    BAUPLAN_*.md (Dateiname), relativ zum Papier-Ordner (L6, B'4.2) oder zum
    Ticket-Ordner, oder absolut innerhalb eines der beiden; Datei vorhanden;
    nie still verworfen. Ein Pfad aus dem Ticket-Ordner kommt absolut zurueck,
    damit `_p19_plan_papiere` ihn gegen den Papier-Ordner lesen kann."""
    ergebnis: list = []
    if not plan_papiere:
        return ergebnis, None
    for pfad in plan_papiere:
        name = os.path.basename(pfad.replace("\\", "/"))
        if not (name.startswith("BAUPLAN_") and name.endswith(".md")):
            return [], f"--plan-papier {pfad}: kein BAUPLAN_*.md"
    if repo_root is None:
        return [], f"--plan-papier {plan_papiere[0]}: kein Repo-Root"
    try:
        papier = _p19_papier_wurzel(repo_root)
    except (Exception, SystemExit) as exc:
        return [], f"--plan-papier {plan_papiere[0]}: Papier-Ordner nicht bestimmbar: {exc}"
    for pfad in plan_papiere:
        fund = None
        drinnen = False
        for wurzel in (papier, repo_root):
            wurzel_real = os.path.realpath(wurzel)
            voll = os.path.realpath(pfad if os.path.isabs(pfad) else os.path.join(wurzel, pfad))
            try:
                innerhalb = (os.path.commonpath([os.path.normcase(wurzel_real),
                                                  os.path.normcase(voll)])
                             == os.path.normcase(wurzel_real))
            except ValueError:
                innerhalb = False
            if not innerhalb:
                continue
            drinnen = True
            if os.path.isfile(voll):
                fund = (voll, wurzel_real == os.path.realpath(papier))
                break
        if fund is None:
            if not drinnen:
                return [], (f"--plan-papier {pfad}: liegt außerhalb der Repo-Ordner "
                             f"{papier} und {repo_root}")
            return [], f"--plan-papier {pfad}: Datei existiert nicht"
        voll, im_papier = fund
        rel = (os.path.relpath(voll, os.path.realpath(papier)).replace("\\", "/")
               if im_papier else voll)
        if rel not in ergebnis:
            ergebnis.append(rel)
    return ergebnis, None


def _p19_plan_papiere_ticket(repo_root: str | None, genannte) -> tuple[list, str, str | None]:
    """Plan-Papiere des Tickets (L6 E2) — (pfade, quelle_text, fehler|None).

    Regel der Ticket-Landung: `ticket_sitzung._beispiele_manifest` ab der
    Abzweig-Basis `git merge-base origin/main HEAD`; danach die genannten.
    Fehlervertrag: ein `sys.exit` (auch beim Import) endet als Block mit Grund,
    nie als Absturz mit fremdem Exit-Code (Prüftext §3.4)."""
    if repo_root is None:
        return [], "", "kein Repo-Root"
    try:
        import ticket_sitzung        # derselbe Baum: scripts/ steht in sys.path
        papier = str(ticket_sitzung.papier_ordner_von(repo_root))
        b = ticket_sitzung.git("merge-base", "origin/main", "HEAD", cwd=papier, check=False)
        if b.returncode != 0 or not b.stdout.strip():
            return [], "", ("Abzweig-Basis gegen origin/main nicht bestimmbar: "
                            + ((b.stderr or b.stdout).strip() or "leere Ausgabe"))
        basis = b.stdout.strip()
        # Z10: fehlende alte Zweig-Pfade namentlich uebergehen, nicht als Umzug aufloesen.
        pfade = list(ticket_sitzung._beispiele_manifest(papier, basis, zweig_umzuege=False))
    except (ValueError, OSError, ImportError, SystemExit) as exc:
        return [], "", str(exc) if str(exc) else type(exc).__name__
    # Das Manifest fuehrt alle Status (auch geloescht/verschoben): ein Plan, den
    # es im Arbeitsordner nicht mehr gibt, kann keinen Block tragen und wird
    # namentlich uebergangen (nicht als IO gelesen); der Zielpfad einer
    # Verschiebung steht selbst im Manifest.
    fehlt = [p for p in pfade if not os.path.isfile(os.path.join(papier, p))]
    pfade = [p for p in pfade if p not in fehlt]
    n = len(pfade)
    neu = [p for p in genannte if p not in pfade]
    pfade.extend(neu)
    uebergangen = (f" (nicht mehr vorhanden, übergangen: {', '.join(fehlt)})" if fehlt else "")
    if not pfade:
        quelle = (f"Plan-Papiere: kein Bauplan in den Commits des Tickets seit {basis[:12]} "
                  f"und keiner mit --plan-papier genannt{uebergangen}")
    else:
        quelle = (f"Plan-Papiere: {n} aus Commits des Tickets seit {basis[:12]}, "
                  f"{len(neu)} aus --plan-papier{uebergangen}")
    return pfade, quelle, None


def _p19_ticket(brief_text: str, welle_id: str, set_id: str, repo_root: str | None,
                weg_quelle: str, plan_papiere) -> tuple[str, str]:
    """Punkt 19 auf Weg schlank ohne Claim-Eintrag — (marker, text)."""
    genannte, fehler = _p19_plan_papier_pruefen(repo_root, plan_papiere or [])
    if fehler is not None:
        return _SC_BLOCK, fehler
    pfade, quelle, fehler = _p19_plan_papiere_ticket(repo_root, genannte)
    if fehler is not None:
        return _SC_BLOCK, f"Plan-Papiere der Ticket-Sitzung nicht bestimmbar: {fehler}"
    marker, text = _p19_beispiele(brief_text, {"claimed_files": pfade, "claimed_plan_docs": []},
                                  welle_id, set_id, repo_root)
    text = f"Weg schlank (Quelle: {weg_quelle}); {quelle} · {text}"
    if marker == _SC_BLOCK and not genannte:
        text += (" · Hinweis: baut das Ticket einen Plan, den kein Commit des Tickets "
                 "berührt hat, mit --plan-papier <Pfad> nennen.")
    return marker, text


def _p20_plan_pfade(entry: dict) -> list:
    """Dieselbe Plan-Menge wie #19, nur Pfade (BAUPLAN_*.md aus dem Manifest)."""
    pfade: list = []
    for pfad in entry["claimed_files"] + entry["claimed_plan_docs"]:
        name = os.path.basename(pfad.replace("\\", "/"))
        if name.startswith("BAUPLAN_") and name.endswith(".md") and pfad not in pfade:
            pfade.append(pfad)
    return pfade


_DOCWACHT_KERN_DATEI = os.path.join(_KS_SCRIPTS_DIR, "docwacht_bauplan_waechter.py")
_DOCWACHT_KERN_LOKAL = None   # je Prozess einmal geladen, im eigenen Namen


def _docwacht_kern_lokal():
    """Laedt den Waechter-Kern AUSDRUECKLICH aus der Datei im eigenen
    `scripts`-Ordner (`importlib.util.spec_from_file_location`, Modulname
    `_docwacht_kern_lokal`) — nie ueber `sys.modules["docwacht_bauplan_waechter"]`,
    das ein fremder Code-Ort (z. B. der Hauptordner) belegt haben kann. Der
    Ordner steht nur waehrend der Modul-Ausfuehrung vorn im Suchpfad, damit die
    Kern-Abhaengigkeiten (`import wurzeln` ...) aus derselben Fassung kommen,
    sofern sie nicht schon in `sys.modules` liegen. Je Prozess einmal, im
    eigenen Namen zwischengespeichert. Fehlende Datei -> FileNotFoundError,
    kein Lader -> ImportError; jede andere Ausnahme der Modul-Ausfuehrung
    laeuft unveraendert zum Aufrufer."""
    global _DOCWACHT_KERN_LOKAL
    if _DOCWACHT_KERN_LOKAL is not None:
        return _DOCWACHT_KERN_LOKAL
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_docwacht_kern_lokal", _DOCWACHT_KERN_DATEI)
    if spec is None or spec.loader is None:
        raise ImportError("kein Lader fuer %s" % _DOCWACHT_KERN_DATEI)
    mod = importlib.util.module_from_spec(spec)
    _dir = os.path.dirname(_DOCWACHT_KERN_DATEI)
    sys.path.insert(0, _dir)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(_dir)          # entfernt genau den Eintrag vorn
    _DOCWACHT_KERN_LOKAL = mod
    return mod


def _docwacht_tor_sicher(*args, **kwargs):
    """Ruft `docwacht_tor` des Waechter-Kerns, geladen aus der Datei im eigenen
    `scripts`-Ordner (`_docwacht_kern_lokal`, unabhaengig von `sys.modules`).
    JEDER Fehler beim LADEN (Kern-Datei fehlt/nicht lesbar, SyntaxError, jede
    Ausnahme der Modul-Ausfuehrung - auch z. B. ein AttributeError aus einer
    Abhaengigkeit wie `gate_vorflug` - sowie ein Kern ohne `docwacht_tor`)
    ergibt (E6) `nicht_geprueft` mit einer lauten `[DOCWACHT] ⚠`-Zeile — kein
    Halt, kein Absturz; ein fehlgeschlagenes Laden wird nicht zwischen-
    gespeichert. Der Aufruf selbst bleibt eng: ValueError (Aufruf-Fehler) und
    echte Logikfehler AUS `docwacht_tor` laufen unveraendert zum Aufrufer."""
    try:
        _wd = _docwacht_kern_lokal()
        _tor = getattr(_wd, "docwacht_tor", None)
    except Exception as exc:  # noqa: BLE001 - Lade-Fehler laut, nie still, nie Halt
        _grund = f"{type(exc).__name__}: {exc}"
    else:
        if _tor is not None:
            return _tor(*args, **kwargs)
        _grund = "Kern ohne docwacht_tor (aeltere Fassung)"
    return "nicht_geprueft", [
        "[DOCWACHT] ⚠ Wächter nicht geprüft — Kern nicht ladbar "
        f"({_grund}) — kein Halt"]


def _p20_docwacht(entry: dict | None, repo_root: str | None, main_root: str,
                  welle_id: str, set_id: str, notausgang: str | None) -> tuple[str, str]:
    """Punkt 20 — Bauplan-Wächter (Form-Halt) vor dem Bau-Auftrag (BW5-3).
    Rueckgabe (marker, text). Die Plan-Menge des Claims gilt je Papier als
    angefasst (E3); wie #19 im Lese-Lauf: kein Claim-Eintrag → bedingt."""
    if entry is None:
        return _SC_BEDINGT, "Plan-Papiere nicht bestimmbar (kein Claim-Eintrag)"
    pfade = _p20_plan_pfade(entry)
    if not pfade:
        return _SC_GREEN, "kein Plan-Papier (BAUPLAN_*.md) im Manifest — nichts zu prüfen"
    try:
        ergebnis, zeilen = _docwacht_tor_sicher(
            pfade, "bau_auftrag", notausgang=notausgang, set_id=set_id,
            welle_id=welle_id, main_root=main_root, root=repo_root)
    except ValueError as exc:
        return _SC_BLOCK, f"Aufruf-Fehler: {exc}"
    if ergebnis == "halt":
        return _SC_BLOCK, " | ".join(zeilen)
    if ergebnis == "notausgang":
        grund = (notausgang or "").strip()
        return _SC_BEDINGT, " | ".join(zeilen + [f"Notausgang: {grund} · Notiz auf dem Board"])
    if ergebnis == "notiz_fehlt":
        return _SC_IO, " | ".join(zeilen + [
            "Notausgang-Notiz nicht geschrieben — Halt bleibt (override nie still)"])
    if ergebnis == "nicht_geprueft":
        return _SC_BEDINGT, (" | ".join(zeilen) if zeilen
                             else "Wächter nicht geprüft — kein Halt")
    if zeilen and zeilen[-1].startswith(_docwacht_kern_lokal().MELDE_PRAEFIX):
        return _SC_BEDINGT, " | ".join(zeilen)
    return _SC_GREEN, " | ".join([z for z in zeilen[:-1] if " R17 " in z] + [zeilen[-1]])


def _p24_plan_bindung(brief_text, wurzel, plan_docs):
    """Punkt 24 (#4379): fuehrt der Brief ein mit `--plan-doc` gebundenes
    Plan-Papier als Schreib-Ziel? Urteil aus `plan_bindung.urteil()`, wie der
    Starter. Ohne Papiere: nicht pruefbar (BEDINGT), nie still gruen."""
    name = "Plan-Bindung"
    if not plan_docs:
        return _SC_BEDINGT, name, (
            "Plan-Bindung nicht übergeben: nicht prüfbar, der Starter urteilt "
            "beim Start (`--plan-doc <Pfad>` übergeben, wenn der Graph mit "
            "Plan-Bindung startet)")
    import plan_bindung
    import plan_fingerprint
    for roh in plan_docs:
        schluessel, _voll, grund = plan_fingerprint._plan_doc_kanonisch(wurzel, roh)
        if schluessel is None:
            return _SC_BEDINGT, name, f"Plan-Doc ungültig (Form): {grund}"
    treffer = plan_bindung.urteil(wurzel, brief_text, list(plan_docs))
    if treffer:
        return _SC_BLOCK, name, plan_bindung.meldung(treffer, "Brief")
    return _SC_GREEN, name, ("Brief führt kein gebundenes Plan-Papier als "
                             "Schreib-Ziel (lesende Nennung ist frei).")


def _p25_plan_lesbar(brief_text, root, genannte):
    """Pfade mit Leerzeichen im Brief-Text bleiben eine bekannte Grenze."""
    from contextlib import suppress
    from pathlib import Path
    hinweise = []
    texte = [p for p in (p.strip("*[]") for p in re.findall(
        r"[^\s`\"'„“<>|()]*?(?:BAUPLAN_|KONZEPT_|MEMO_)[^\s`\"'„“<>|()]*\.md", brief_text))
        if "://" not in p and "/" in p.replace("\\", "/") and not any(c in p for c in "*?[]")]
    try:
        papier = _p19_papier_wurzel(root)
        for roh in dict.fromkeys(list(genannte) + texte):
            pfad = Path(roh)
            lesbar = []
            for basis in (root, papier):
                with suppress(OSError):
                    ziel = Path(basis or root) / pfad
                    ziel.read_bytes()
                    lesbar.append(ziel.resolve())
            if not lesbar:
                hinweise.append(f"nicht lesbar: {roh}")
            elif roh in texte and not pfad.is_absolute() and not (Path(root) / pfad).exists():
                hinweise.append(f"relativ nur im Papier-Ordner: {lesbar[0]}")
    except (Exception, SystemExit) as exc:
        hinweise.append(f"Papier-Ordner nicht bestimmbar: {exc}")
    return (_SC_BEDINGT if hinweise else _SC_GREEN, "Plan-Papier lesbar",
            "Hinweis: " + "; ".join(hinweise) if hinweise else "Alle genannten Plan-Papiere lesbar.")


def self_check(brief_text: str, welle_id: str, set_id: str,
               repo_root: str | None, main_root: str, utils_mod,
               sperr_mod, override: str | None,
               lese_lauf: bool = False,
               docwacht_notausgang: str | None = None,
               plan_papiere: list | None = None,
               plan_docs: list | None = None) -> tuple[int, list]:
    """Prueft den Brief gegen die harten Haekchen #9/#18/#19, Punkt 20
    (Bauplan-Wächter) und die
    Urteils-Punkte. Rueckgabe (exit_code, rows).

    rows = Liste (nr:int, marker:str, name:str, text:str) in Reihenfolge #1..#25
    (die Nummern der entfallenen Punkte #3/#4/#8/#10/#11/#16/#17 bleiben frei;
    #3 LOCKED-FILES entfiel mit W-ABBAU-9).
    exit 0 = alle harten Haekchen belegt (grün/bedingt), Urteil als ⟳.
    exit 2 = ein hartes Haekchen fehlt (Block).
    exit 3 = IO (Plan-Papier nicht lesbar bei #19).

    lese_lauf=True (nur reine Lese-Auftraege): #19 wird `⟳ BEDINGT` mit dem
    Hinweis „Lese-Lauf ohne Anmeldung" statt Block (#17 bleibt entfallen).
    Die uebrigen Punkte und der Exit-Vertrag bleiben unveraendert.

    W-ABBAU-3 (E6): keine Sperrtafel mehr — es gibt keinen Claim-Eintrag
    (#13 ohne Klasse, #14 entfaellt, #19 mit Ticket-Kontext oder Kontextfehler,
    #20 ohne Plan-Menge). `utils_mod` und `sperr_mod` sind ohne Wirkung;
    sie bleiben in der Signatur, weil Tests und CLI sie so aufrufen."""
    rows: list = []

    def add(nr, marker, name, text):
        rows.append((nr, marker, name, text))

    def has(pattern):
        return re.search(pattern, brief_text, re.M) is not None

    entry = None

    # Lese-Lauf-Freigabe (E3). E5b: nur noch #19 (der Leitfaden-Block #17
    # bleibt entfallen).
    lese_lauf_frei = lese_lauf
    _lese_lauf_hinweis = (
        f"Lese-Lauf ohne Anmeldung — kein Claim-Eintrag fuer welle_id={welle_id} "
        f"chat_id={set_id}; der Anmelde-Stopp entfaellt (der Router setzt "
        f"--lese-lauf nur an reine Lese-Auftraege).")

    # #1 — Cross-Grep durchgeführt? (Urteil)
    add(1, _SC_URTEIL, "Pre-Welle-Cross-Grep durchgeführt",
        "war der Cross-Grep (Schritt 0) tatsächlich nötig+gelaufen? "
        "Aufrufer-Inventar-Tabelle im Brief prüfen.")

    # #2 — Konzept-Zitate-Sektion (bedingt mechanisch)
    if has(r"^#{2,}\s+Konzept-Zitate"):
        add(2, _SC_GREEN, "Konzept-Zitate-Sektion",
            "Sektion '## Konzept-Zitate' vorhanden.")
    else:
        add(2, _SC_BEDINGT, "Konzept-Zitate-Sektion",
            "keine '## Konzept-Zitate'-Sektion — grün nur wenn 0b-Trigger AUS "
            "(Klasse 0-1 Mini / kein KONZEPT-Anker, SKILL.md:76). Router bestätigt.")

    # #3 — LOCKED-FILES-Sektion: entfaellt (W-ABBAU-9, #941). Ohne Sperrtafel
    # gibt es keine gesperrten Dateien fremder Sets; die Nummer bleibt frei.

    # #5/#6/#7 — Manifest/Reminder/Memory-Qualität (Urteil)
    add(5, _SC_URTEIL, "Domain-Manifest Pointer + Kern-Auszug",
        "Pointer + 5-10 Zeilen Kern statt Volltext? Router bewertet.")
    add(6, _SC_URTEIL, "Pflicht-Reminder Pointer + Kern-Auszug",
        "Pointer + 10-15 Zeilen Kern statt Volltext? Router bewertet.")
    add(7, _SC_URTEIL, "Memory-Bullets pro relevanter Memory",
        "je 1 Bullet + Pointer, welle-relevant? (memory-lookup liefert die Kandidaten).")

    # #9 — Auftrag-Block hat die drei Pflicht-Sektionen (mechanisch; E5-Teilmenge,
    # mit E5b 2026-10-23 unverändert — auch mit zurueckgeholtem #18/#19)
    fehlend = fehlende_pflicht_sektionen(brief_text)
    if not fehlend:
        add(9, _SC_GREEN, "Auftrag-Block Pflicht-Sektionen",
            "Pflicht-Sektion(en) vorhanden: "
            + ", ".join(BRIEF_PFLICHT_SEKTIONEN) + ".")
    else:
        add(9, _SC_BLOCK, "Auftrag-Block Pflicht-Sektionen",
            "fehlende Pflicht-Sektion(en): " + ", ".join(fehlend))

    # #12 — Knowledge-Diff-Pflicht wenn Knowledge-Welle (Urteil)
    add(12, _SC_URTEIL, "Knowledge-Diff-Pflicht",
        "wenn Knowledge-Welle: wörtlich ALT/NEU im Bericht-Format markiert? Router bewertet.")

    # #13 — Brief-Länge im Mess-Stab-Bereich (bedingt). W-ABBAU-3 (E6): die
    # Klasse stand im Claim-Eintrag; ohne Sperrtafel nennt sie der Router.
    tokens = round(len(brief_text) / 4)
    add(13, _SC_BEDINGT, "Brief-Länge im Mess-Stab",
        f"~{tokens} Tokens; Klasse nicht bestimmbar ({_ENTFAELLT}) — Spanne "
        f"nicht prüfbar (Router nennt Klasse).")

    # #14 — I-PC-Drift-Block bei Set-Modus. W-ABBAU-3 (E6): der Set-Modus kam
    # aus `active_wellen` der Sperrtafel; ohne sie entfaellt der Punkt.
    add(14, _SC_GREEN, "I-PC-Drift-Block (Set-Modus)",
        f"Set-Modus {_ENTFAELLT} — I-PC-Mechanik-Berührung bleibt Router-Urteil.")

    # #15 — Mockup-Pflicht-Check bei Frontend-Welle (Urteil)
    add(15, _SC_URTEIL, "Mockup-Pflicht-Check (Frontend)",
        "wenn Frontend-Welle: Mockup-Pointer im Brief ODER 🟡-Eskalation? Router bewertet.")

    # #18 — IDEEN-Quittungs-Schranke (DURCHREICHEN an check_ideen_quittung;
    # W-ABBAU-3: dort immer Exit 0, „entfällt", ohne Weglesung).
    rc18, msg18 = check_ideen_quittung(welle_id, set_id, repo_root, main_root,
                                       utils_mod, sperr_mod, override)
    if rc18 == 0:
        add(18, _SC_GREEN, "IDEEN-Quittungs-Schranke (0e-IQ)", msg18)
    elif rc18 == 3:
        add(18, _SC_IO, "IDEEN-Quittungs-Schranke (0e-IQ)", msg18)
    else:
        add(18, _SC_BLOCK, "IDEEN-Quittungs-Schranke (0e-IQ)", msg18)

    # #19 — Abgenommene Beispiele (WFB-BEISPIELE-01, mechanisch, liest nur)
    # L6: ohne Claim-Eintrag den Weg lesen (W-ABBAU-3: es gibt keinen mehr).
    ticket_weg, weg_quelle = False, ""
    weg_fehler = None
    weg_marker = _SC_BLOCK
    if entry is None and not lese_lauf_frei:
        try:
            ticket_weg, weg_quelle = _p19_weg_schlank(main_root, repo_root)
        except ValueError as exc:
            weg_fehler = str(exc)
        except OSError as exc:
            weg_fehler, weg_marker = str(exc), _SC_IO
    if weg_fehler is not None:
        add(19, weg_marker, "Abgenommene Beispiele (WFB-BEISPIELE-01)", weg_fehler)
    elif plan_papiere and not ticket_weg:
        add(19, _SC_BLOCK, "Abgenommene Beispiele (WFB-BEISPIELE-01)",
            "--plan-papier gilt nur auf Weg schlank ohne Claim-Eintrag "
            "(und nicht im Lese-Lauf)")
    elif lese_lauf_frei:
        add(19, _SC_BEDINGT, "Abgenommene Beispiele (WFB-BEISPIELE-01)",
            _lese_lauf_hinweis)
    elif ticket_weg:
        marker19, text19 = _p19_ticket(brief_text, welle_id, set_id, repo_root,
                                       weg_quelle, plan_papiere)
        add(19, marker19, "Abgenommene Beispiele (WFB-BEISPIELE-01)", text19)
    else:
        add(19, _SC_BLOCK, "Abgenommene Beispiele (WFB-BEISPIELE-01)",
            "Weg schlank (Quelle: Ticket-Ordner) nicht belegt")

    # #20 — Bauplan-Wächter (Form-Halt) vor dem Bau-Auftrag (BW5-3, mechanisch)
    marker20, text20 = _p20_docwacht(entry, repo_root, main_root, welle_id,
                                     set_id, docwacht_notausgang)
    add(20, marker20, "Bauplan-Wächter (Form-Halt)", text20)

    # #21 — das Geruest setzt den Satz; Hand-Briefe melden ihn laut (#2093).
    add(21, _SC_GREEN if PI_HELFER_STARTSATZ in brief_text else _SC_BEDINGT,
        "Helfer-Startsatz",
        "Pflichtsatz aus cli_adapter.PI_HELFER_STARTSATZ woertlich vorhanden."
        if PI_HELFER_STARTSATZ in brief_text else
        "Wegweiser-Satz fehlt im Brief (Quelle cli_adapter.PI_HELFER_STARTSATZ); "
        "brief-skelett setzt ihn selbst")

    field_errors = _brief_test_feld_fehler(brief_text)
    add(22, _SC_BLOCK if field_errors else _SC_GREEN, "Test-/Bericht-Pflichtzeilen",
        "; ".join(field_errors)
        if field_errors else "Testliste, Testgrenzen, Nicht belegt und Nachbar-Test vorhanden.")
    from pruef_stufe import block_pfade
    pfade22 = block_pfade(brief_text)
    add(23, _SC_GREEN if pfade22 else _SC_BEDINGT, "Berührte Dateien",
        "Berührte Dateien im Block vorhanden." if pfade22 else
        "Brief ohne Berührte Dateien: Messung E1 wird Leerfall")

    # #24 — Plan-Bindung (#4379): dieselbe Funktion wie der Starter-Vorflug.
    add(24, *_p24_plan_bindung(brief_text, repo_root or main_root, plan_docs))
    add(25, *_p25_plan_lesbar(brief_text, repo_root or main_root, (plan_docs or []) + (plan_papiere or [])))

    marker_set = {m for _n, m, _na, _t in rows}
    if _SC_IO in marker_set:
        rc = 3
    elif _SC_BLOCK in marker_set:
        rc = 2
    else:
        rc = 0
    return rc, rows


# ===========================================================================
# Schritt 0 — Pre-Welle Multi-Domain-Cross-Grep (W5b-1b Bauteil 4)
# ===========================================================================
# Die 4 Pre-Welle-Greps (SKILL.md:52-57) mechanisch als Python-Scan
# (os.walk + re) — Windows-portabel, KEIN Shell-`grep`-Binary. Ausgabe als
# Aufrufer-Inventar-Tabelle (SKILL.md:61-63); die Spalte `Pflichtfeld
# vorhanden?` bleibt `⟳ ROUTER-URTEIL` — Trigger-Relevanz ist Urteil, nicht
# Mechanik (Spec Bauteil 4). 0 Treffer ist ein VALIDER Befund („keine
# Aufrufer"), kein Block. Set-zahl-agnostisch (keine Set-ID hartkodiert).
# Grosse Baeume: `.git`/`node_modules`/Cache-Ordner + `_runtime` +
# `.out`-Dumps werden ausgeschlossen, damit der Scan nicht in Muell laeuft.

CROSS_GREP_EXCLUDE_DIRS = (".git", "node_modules", "__pycache__",
                           ".pytest_cache", ".mypy_cache")
CROSS_GREP_EXCLUDE_REL = (wurzeln.RUNTIME_ORDNER,)  # Wegwerf-Ort (E5d-1/E5d-3 #1399)
CROSS_GREP_EXCLUDE_SUFFIX = (".out",)

# Die 4 Grep-Lanes (SKILL.md:52-57): (Label, Unterordner rel. repo_root, nur .py).
# prompts/knowledge liegt unter prompts/ — Doppel-Treffer werden pro Tool
# ueber (Datei, Zeile) dedupliziert.
CROSS_GREP_LANES = (
    ("Code-Aufrufer (*.py)", "", True),
    ("Persona-Predigten (prompts/)", "prompts", False),
    ("Knowledge-Predigten (prompts/knowledge/)", "prompts/knowledge", False),
    ("Frontend (ks-frontend/src/)", "ks-frontend/src", False),
)


def _cross_grep_lane(repo_root: str, subdir: str, py_only: bool,
                     name_re: "re.Pattern", skipped: list) -> list:
    """Eine Grep-Lane: os.walk ueber <repo_root>/<subdir>, Zeilen-Match gegen
    name_re. Liefert [(rel_pfad, zeile, aufruf-form)]. Fehlender Unterordner =
    leere Lane (valide). Nicht-UTF-8/unlesbare Einzeldateien wandern nach
    `skipped` (gemeldet, kein stiller Verlust) statt den Scan zu sprengen."""
    base = os.path.join(repo_root, subdir) if subdir else repo_root
    hits: list = []
    if not os.path.isdir(base):
        return hits
    for dirpath, dirnames, filenames in os.walk(base):
        # Ausschluss-Ordner: feste Namen (.git/node_modules/…) UND `.out`-Dumps
        # als VERZEICHNIS (nicht nur als Dateinamen-Suffix) — sonst laeuft der
        # Scan in `cache.out/`-Baeume hinein (Gegencheck R2 Defekt B).
        dirnames[:] = [d for d in dirnames
                       if d not in CROSS_GREP_EXCLUDE_DIRS
                       and not d.endswith(CROSS_GREP_EXCLUDE_SUFFIX)]
        rel_dir = os.path.relpath(dirpath, repo_root).replace("\\", "/")
        if any(rel_dir == ex or rel_dir.startswith(ex + "/")
               for ex in CROSS_GREP_EXCLUDE_REL):
            dirnames[:] = []
            continue
        for fn in filenames:
            if py_only and not fn.endswith(".py"):
                continue
            if fn.endswith(CROSS_GREP_EXCLUDE_SUFFIX):
                continue
            fp = os.path.join(dirpath, fn)
            rel = os.path.relpath(fp, repo_root).replace("\\", "/")
            try:
                with open(fp, encoding="utf-8") as f:
                    for i, line in enumerate(f, 1):
                        if name_re.search(line):
                            hits.append((rel, i, line.rstrip("\n").strip()))
            except (UnicodeDecodeError, OSError):
                skipped.append(rel)
                continue
    return hits


def cross_grep(repo_root: str, tool_names: list) -> tuple[int, str]:
    """Schritt 0 — 4 Pre-Welle-Greps -> Aufrufer-Inventar-Tabelle. (rc, text).

    exit 0 = Scan lief (auch bei 0 Treffern — „keine Aufrufer" ist valide).
    exit 2 = kein Repo-Root (angegebene Wurzel existiert nicht — WFB-PRE
             „2 = kein Repo-Root", konsistent mit mockup-check; Gegencheck R2
             Defekt A). exit 3 bleibt echten IO-Fehlern beim Lesen eines
             EXISTIERENDEN Baums vorbehalten."""
    if not os.path.isdir(repo_root):
        return 2, (f"[cross-grep] 🔴 kein Repo-Root (Verzeichnis existiert "
                   f"nicht): {repo_root}")
    skipped: list = []
    out = [f"[cross-grep] Aufrufer-Inventar (Pre-Welle) fuer: {', '.join(tool_names)}",
           f"  Repo-Root: {repo_root}",
           "  Lanes: Code(*.py) / prompts/ / prompts/knowledge/ / ks-frontend/src/",
           f"  ausgeschlossen: {', '.join(CROSS_GREP_EXCLUDE_DIRS)}, "
           f"{', '.join(CROSS_GREP_EXCLUDE_REL)}, "
           f"{', '.join('*' + s for s in CROSS_GREP_EXCLUDE_SUFFIX)}",
           ""]
    total = 0
    for name in tool_names:
        name_re = re.compile(re.escape(name))
        out.append(f"### Tool: {name}")
        out.append("| Datei | Stelle (Zeile) | Aufruf-Form | Pflichtfeld vorhanden? |")
        out.append("|---|---|---|---|")
        rows: list = []
        for _label, subdir, py_only in CROSS_GREP_LANES:
            rows.extend(_cross_grep_lane(repo_root, subdir, py_only, name_re, skipped))
        # Deduplizieren (prompts/knowledge unter prompts) ueber (Datei, Zeile).
        seen: set = set()
        uniq: list = []
        for rel, lineno, line in rows:
            key = (rel, lineno)
            if key in seen:
                continue
            seen.add(key)
            uniq.append((rel, lineno, line))
        for rel, lineno, line in sorted(uniq):
            cell = line.replace("|", "\\|")
            if len(cell) > 120:
                cell = cell[:117] + "..."
            out.append(f"| {rel} | Z.{lineno} | `{cell}` | ⟳ ROUTER-URTEIL |")
        if not uniq:
            out.append("| — | — | (keine Aufrufer gefunden) | ⟳ ROUTER-URTEIL |")
        out.append("")
        total += len(uniq)
    out.append(f"  → {total} Treffer ueber {len(tool_names)} Tool(s). "
               "0 Treffer ist valide (keine Aufrufer — kein Block).")
    if skipped:
        rest = " …" if len(skipped) > 5 else ""
        out.append(f"  🟡 {len(skipped)} Datei(en) beim Scan uebersprungen "
                   f"(nicht UTF-8 / nicht lesbar): {', '.join(skipped[:5])}{rest}")
    return 0, "\n".join(out)


# ===========================================================================
# Schritt 0e — Mockup-Pflicht-Check (W5b-1b Bauteil 5, MELDEND)
# ===========================================================================
# Mockups liegen im Ticket-Ordner: `Papiere:vorhaben/<bereich>/<nr>-<name>/mockups/` (E5e-1b; der frühere
# Wurzel-Ordner für Mockups ist abgeschafft). Alle Ticket-Ordner der Tiefe werden gelesen
# (`papier_pfade.VORHABEN_NEU_WURZEL`, kein eigenes Muster), Dateinamen case-insensitiv nach
# welle-id ODER initiative-slug gefiltert. MELDEND — der 🟡-Eskalations-
# /Frontend-Klasse-2+-Trigger ist Router-Urteil, das Tor blockt NIE. FOUND
# (Datei-Liste) / NONE. Kein `mockups/`-Ordner ist der normale
# „kein Mockup"-Fall (NONE, exit 0), KEIN IO-Fehler.

def _mockup_ordner(repo_root: str) -> list[str]:
    """Alle vorhandenen `mockups/`-Ordner der Ticket-Ordner, repo-relativ, sortiert."""
    import glob
    import papier_pfade
    muster = "/".join((papier_pfade.VORHABEN_ROOT, papier_pfade.VORHABEN_NEU_WURZEL, "mockups"))
    return sorted(os.path.relpath(p, repo_root).replace(os.sep, "/")
                  for p in glob.glob(os.path.join(repo_root, muster)) if os.path.isdir(p))


def mockup_check(repo_root: str, welle_id: str,
                 initiative_slug: str | None) -> tuple[int, str]:
    """Schritt 0e — welle-spezifische Mockup-Existenz. (rc, text).

    exit 0 = meldend (FOUND/NONE, blockt nie).
    exit 2 = kein Repo-Root (angegebene Wurzel existiert nicht — KEIN stilles
             NONE; sonst schluckt ein Tippfehler in --repo-root den Check).
    exit 3 = IO (ein `mockups/`-Ordner existiert, ist aber nicht lesbar)."""
    if not os.path.isdir(repo_root):
        return 2, (f"[mockup-check] 🔴 kein Repo-Root (Verzeichnis existiert "
                   f"nicht): {repo_root}")
    needles = [n.lower() for n in (welle_id, initiative_slug) if n]
    papier = wurzeln.papier_basis(workspace_root=os.path.abspath(repo_root))
    ordner = _mockup_ordner(papier)
    if not ordner:
        return 0, ("[mockup-check] NONE — kein mockups/-Ordner unter "
                   f"{wurzeln.REL_VORHABEN}/<bereich>/<nr>-<name>/. "
                   "Kein Mockup vorhanden (Router: 🟡 bei Klasse-2+-Frontend-Welle, "
                   "SKILL.md:194).")
    eintraege = []
    for rel in ordner:
        try:
            eintraege += [f"{rel}/{e}" for e in sorted(os.listdir(os.path.join(papier, rel)))]
        except OSError as exc:
            return 3, f"[mockup-check] 🔴 {rel}/ nicht lesbar: {exc}"
    treffer = [e for e in eintraege
               if any(n in e.rsplit("/", 1)[-1].lower() for n in needles)] if needles else []
    if treffer:
        lines = [f"[mockup-check] FOUND — {len(treffer)} welle-spezifische(s) Mockup "
                 f"(Filter: {', '.join(needles)}):"]
        lines += [f"  - {t}" for t in treffer]
        lines.append("  → Pointer-Bullet in den Brief: 'Mockup-Anker: "
                     "<pfad> - vor Bau lesen' (SKILL.md:193).")
        return 0, "\n".join(lines)
    filt = ", ".join(needles) if needles else "(kein welle-id/slug)"
    return 0, (f"[mockup-check] NONE — {len(eintraege)} Datei(en) in mockups/, "
               f"keine trifft Filter [{filt}]. Router: 🟡-Eskalation bei "
               "Klasse-2+-Frontend-Welle (SKILL.md:194), sonst kein Block.")


# ===========================================================================
# CLI-Wrapper (duenn — setzen Exit-Codes; ENV+Flag-Fallback)
# ===========================================================================

def _env_or_flag(flag_val, env_key: str, required: bool = True,
                 default: str | None = None) -> str | None:
    if flag_val:
        return flag_val
    env_val = os.environ.get(env_key)
    if env_val:
        return env_val
    if default is not None:
        return default
    if required:
        print(f"[ERROR] {env_key} fehlt (weder Flag noch ENV gesetzt).",
              file=sys.stderr)
        sys.exit(3)
    return None


def cmd_memory_lookup(args) -> int:
    # Leere Touch-Eingabe ist erlaubt: die 3 Immer-Memories greifen unabhaengig
    # vom Touch, darum required=False + Default "".
    touches = _env_or_flag(args.touches, "TOUCHES", required=False, default="")
    regeln_index_mod = _import_regeln_index()
    rc, text = memory_lookup(touches, regeln_index_mod, tabelle=args.tabelle,
                             regeln_root=args.regeln_root)
    print(text)
    return rc


def cmd_brief_skelett(args) -> int:
    touches = _env_or_flag(args.touches, "TOUCHES", required=False, default="")
    rc, text = brief_skelett(args.klasse, domain=args.domain, welle_id=args.welle_id,
                            touches=touches)
    print(text)
    return rc


def _plan_docs_aus_args(args):
    """(liste, fehler): `--plan-doc` (wiederholbar) oder `--plan-docs-from`."""
    if args.plan_doc:
        return list(args.plan_doc), None
    if args.plan_docs_from:
        try:
            with open(args.plan_docs_from) as f:
                return [z.strip() for z in f.readlines() if z.strip()], None
        except (OSError, UnicodeDecodeError) as exc:
            return None, (f"--plan-docs-from {args.plan_docs_from!r} nicht lesbar "
                          f"({exc})")
    return [], None


def cmd_self_check(args) -> int:
    main_root = _env_or_flag(args.main_root, "MAIN_ROOT", required=False,
                             default=_default_main_root())
    welle_id = _env_or_flag(args.welle_id, "WELLE_ID")
    set_id = _env_or_flag(args.set_id, "SET_ID")
    brief_file = _env_or_flag(args.brief_file, "BRIEF_FILE")
    repo_root = _repo_root(_env_or_flag(args.repo_root, "REPO_ROOT", required=False))
    override = args.override if args.override is not None else os.environ.get(
        "KS_IDEEN_QUITTUNG_OVERRIDE", "")
    try:
        brief_text = open(brief_file, encoding="utf-8").read()
    except OSError as exc:
        print(f"[self-check] 🔴 BRIEF_FILE nicht lesbar ({brief_file}): {exc}",
              file=sys.stderr)
        return 3
    plan_docs, docs_fehler = _plan_docs_aus_args(args)
    if docs_fehler:
        print(f"[self-check] 🔴 {docs_fehler}", file=sys.stderr)
        return 3
    rc, rows = self_check(brief_text, welle_id, set_id, repo_root, main_root,
                          None, None, override,
                          lese_lauf=args.lese_lauf,
                          docwacht_notausgang=args.docwacht_notausgang,
                          plan_papiere=args.plan_papier,
                          plan_docs=plan_docs)
    print(f"[self-check] Brief {brief_file} — harte Haekchen #9, #18 und "
          f"Punkt 19, hinzukommt Punkt 20 (welle={welle_id}, set={set_id}):")
    for nr, marker, name, text in rows:
        print(f"  #{nr:<2} [{marker}] {name}: {text}")
    n_block = sum(1 for _n, m, _na, _t in rows if m == _SC_BLOCK)
    n_io = sum(1 for _n, m, _na, _t in rows if m == _SC_IO)
    n_urteil = sum(1 for _n, m, _na, _t in rows if m in (_SC_URTEIL, _SC_BEDINGT))
    n_green = sum(1 for _n, m, _na, _t in rows if m == _SC_GREEN)
    print(f"  → {n_green} grün · {n_urteil} ⟳ (Urteil/bedingt) · "
          f"{n_block} Block · {n_io} IO  ⇒ exit {rc}")
    return rc


def cmd_bericht_check(args) -> int:
    try:
        with open(args.bericht_file, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeError) as exc:
        print(f"[bericht-check] IO: Bericht nicht lesbar ({args.bericht_file}): {exc}",
              file=sys.stderr)
        return 3
    rc, errors = bericht_check(text)
    for error in errors:
        print(f"[bericht-check] BLOCK: {error}")
    if not errors:
        print("[bericht-check] OK: Pflichtfelder je neuem Test vorhanden; "
              "inhaltlicher Unterschied bleibt Pruefer-Urteil.")
    return rc


def cmd_cross_grep(args) -> int:
    repo_root = _repo_root(_env_or_flag(args.repo_root, "REPO_ROOT", required=False))
    if not repo_root:
        print("[cross-grep] 🔴 kein Repo-Root (git rev-parse fehlgeschlagen, "
              "kein --repo-root/REPO_ROOT).", file=sys.stderr)
        return 2
    tool_names = list(args.tool_name or [])
    if not tool_names:
        env_tn = os.environ.get("TOOL_NAME")
        if env_tn:
            tool_names = [env_tn]
    if not tool_names:
        print("[cross-grep] 🔴 kein --tool-name angegeben (mind. 1 Pflicht; "
              "mehrfach erlaubt, oder ENV TOOL_NAME).", file=sys.stderr)
        return 3
    rc, text = cross_grep(repo_root, tool_names)
    print(text)
    return rc


def cmd_mockup_check(args) -> int:
    repo_root = _repo_root(_env_or_flag(args.repo_root, "REPO_ROOT", required=False))
    if not repo_root:
        print("[mockup-check] 🔴 kein Repo-Root (git rev-parse fehlgeschlagen, "
              "kein --repo-root/REPO_ROOT).", file=sys.stderr)
        return 2
    welle_id = _env_or_flag(args.welle_id, "WELLE_ID")
    slug = (args.initiative_slug if args.initiative_slug is not None
            else os.environ.get("INITIATIVE_SLUG"))
    rc, text = mockup_check(repo_root, welle_id, slug)
    print(text)
    return rc


# ===========================================================================
# selftest — Golden-Roundtrips (Fixture-Root, NIE die echte Sperrtafel)
# ===========================================================================

def run_selftest() -> int:
    import tempfile

    fails = []

    def check(name, cond, detail=""):
        mark = "🟢" if cond else "🔴"
        print(f"  {mark} {name}" + (f" — {detail}" if detail and not cond else ""))
        if not cond:
            fails.append(name)

    print("[selftest] brief_preflight — Golden-Roundtrips (Fixture-Root)")

    with tempfile.TemporaryDirectory() as td:
        root = td.replace("\\", "/")
        os.makedirs(f"{root}/plan/protokolle", exist_ok=True)
        os.makedirs(f"{root}/{wurzeln.RUNTIME_ORDNER}", exist_ok=True)

        # --- 0e: entfaellt (W-ABBAU-3, E6), #18 antwortet mit Exit 0 ---
        # (0c snapshot-lock/lock-refresh sind mit W-ABBAU-9 entfernt.)
        rc, msg = check_ideen_quittung("W-T-1", "ticket-9001", root, root, None, None, "")
        check("0e entfaellt → exit 0",
              rc == 0 and (_ENTFAELLT in msg or "[schlank]" in msg), msg)

        # 0f-Faelle entfallen seit E5 (Leitfaden-Block #17 geloescht, bleibt
        # geloescht; Hans-Entsch 2026-10-23 — siehe Kopf-Dokumentation).

        # --- Bauteil 1: memory-lookup ---
        ri = _import_regeln_index()
        rc, text = memory_lookup("skill", ri)
        check("ml normal (echte Tabelle) → exit 0 + skill-Bullet",
              rc == 0 and "feedback_skill_edit_braucht_explizite_anweisung.md" in text, text)

        ml_dead = f"{root}/ml_dead.json"
        with open(ml_dead, "w", encoding="utf-8") as f:
            json.dump({"brief_memory_situationen": [
                {"touch": "x", "immer": True,
                 "ziele": ["nicht_existent_xyz.md"], "bullet": "b"}]}, f)
        empty_regeln = f"{root}/leer_regeln"
        os.makedirs(empty_regeln, exist_ok=True)
        rc, text = memory_lookup("", ri, tabelle=ml_dead, regeln_root=empty_regeln)
        check("ml Dead-Green (totes Ziel) → exit 1", rc == 1 and "DEAD-GREEN" in text, text)

        ml_bad = f"{root}/ml_bad.json"
        with open(ml_bad, "w", encoding="utf-8") as f:
            json.dump({"brief_memory_situationen": []}, f)
        rc, text = memory_lookup("", ri, tabelle=ml_bad)
        check("ml kaputte/leere Tabelle → exit 2", rc == 2, text)

        # --- Bauteil 2: brief-skelett ---
        rc, text = brief_skelett("3", domain="ks-dna-system", welle_id="W-SC-1")
        check("skelett 7 Sektionen → exit 0",
              rc == 0 and all(h in text for h in BRIEF_SKELETT_HEADERS), text)
        check("skelett ohne LOCKED-FILES (W-ABBAU-9)",
              "LOCKED-FILES" not in text, text)

        # --- Bauteil 3: self-check ---
        good_brief = (
            PI_HELFER_STARTSATZ + "\n\n" + BRIEF_SKELETT_SEKTIONEN + "\n\n"
            "Manifest gelesen ✓\nPflicht-Reminder gelesen ✓\n"
            "Befunds-Klassifikation: ✅ Konzept-konform / ⚠ Konzept-Drift / "
            "❓ Konzept-Lücke / 🚫 Code-Fach\n"
            "Bericht-Hygiene: Auditor max 50 Z. / Persona max 200 Z. / Code max 150 Z.\n"
            "## Disziplin-Punkt-Anwendung (Punkt 3+5+8+9)\n"
            "## I-PC-Drift-Eskalation (Pflicht — auch 🟢)\n"
            "feedback_keine_pflaster_niemals_still.md\nfeedback_fallback_philosophie.md\n"
            "- Leitfaden gelesen: beispiel-leitfaden ✓ (Z. 1: Beispielpunkt)\n"
            "Beispiele: entfällt, weil Selbsttest-Fixture ohne Plan-Papier\n")
        # Golden-Fixture ist ein ausgefuellter Brief, nicht das rohe Geruest.
        fixture_values = {
            "Testliste": "entfällt, weil reiner Leseauftrag",
            "Testgrenzen": "entfällt, weil kein Verhalten gebaut wird",
            "Nicht belegt": "keine offenen Belege",
            "Nächstliegender vorhandener Test": "entfällt, weil kein neuer Test entsteht",
            "Rückverfolgung": "entfällt, weil kein neuer Test entsteht",
            "Rechnerlast/Zeit": "entfällt, weil reiner Leseauftrag",
        }
        good_brief = "\n".join(
            line.partition(":")[0] + ": " + fixture_values[line.partition(":")[0]]
            if line.partition(":")[0] in fixture_values else line
            for line in good_brief.splitlines())
        # W-ABBAU-3 (E6): ohne Sperrtafel gibt es keinen Claim-Eintrag; der
        # Fixture-Ordner ist kein Ticket-Ordner, darum als Lese-Lauf (#19
        # bedingt) — geprueft werden hier die Form-Haekchen.
        rc, rows = self_check(good_brief, "W-SC-1", "ticket-9001", root, root,
                              None, None, "", lese_lauf=True)
        markers = {m for _n, m, _na, _t in rows}
        check("self-check guter Brief → exit 0 + Urteils-Haekchen vorhanden",
              rc == 0 and _SC_URTEIL in markers, f"rc={rc} markers={markers}")
        check("self-check verlangt kein LOCKED-FILES (#3 entfaellt)",
              "LOCKED-FILES" not in good_brief
              and all(n != 3 for n, _m, _na, _t in rows), str(rows))

        rc, rows = self_check("nur text, keine sektionen\n", "W-SC-1", "ticket-9001",
                              root, root, None, None, "")
        check("self-check fehlende Sektionen → Block exit 2", rc == 2, f"rc={rc}")

        for field in TEST_PFLICHT_FELDER:
            without = "\n".join(line for line in good_brief.splitlines()
                                if not line.startswith(field + ":"))
            rc, rows = self_check(without, "W-SC-1", "ticket-9001", root, root,
                                  None, None, "", lese_lauf=True)
            check(f"self-check ohne {field} -> Block exit 2", rc == 2, str(rows))

        report = ("Testliste: test_neu\n"
                  "Testgrenzen: fängt Pflichtfelder / fängt nicht Doppelungen\n"
                  "Nicht belegt: inhaltlicher Unterschied\n")
        rc, errors = bericht_check(report)
        check("bericht-check ohne Nachbar -> Block exit 2", rc == 2, str(errors))
        report += ("Nächstliegender vorhandener Test: test_neu | test_alt | "
                   "Fehler, den nur der neue fängt: fehlendes Pflichtfeld\n")
        rc, errors = bericht_check(report)
        check("bericht-check ohne Rückverfolgung -> exit 2 (E23 T1)",
              rc == 2 and any("Rückverfolgung: test_neu" in e for e in errors), str(errors))
        report += "Rückverfolgung: test_neu | Beispiel 7 | „Der Bericht nennt die Fundstelle.“\n"
        rc, errors = bericht_check(report)
        check("bericht-check mit Nachbar, Fehler und Rückverfolgung -> exit 0", rc == 0, str(errors))

        # --- Bauteil 4: cross-grep ---
        os.makedirs(f"{root}/prompts", exist_ok=True)
        with open(f"{root}/aufrufer.py", "w", encoding="utf-8") as f:
            f.write("x = save_to_slot(1)\n# save_to_slot Kommentar\n")
        with open(f"{root}/prompts/persona.md", "w", encoding="utf-8") as f:
            f.write("Nutze save_to_slot im Ablauf.\n")
        os.makedirs(f"{root}/{wurzeln.RUNTIME_ORDNER}", exist_ok=True)
        with open(f"{root}/{wurzeln.RUNTIME_ORDNER}/dump.py", "w", encoding="utf-8") as f:
            f.write("save_to_slot()  # sollte NICHT gefunden werden\n")
        rc, text = cross_grep(root, ["save_to_slot"])
        check("cross-grep Treffer in .py + prompts → exit 0 + Tabelle",
              rc == 0 and "aufrufer.py" in text and "prompts/persona.md" in text
              and "⟳ ROUTER-URTEIL" in text, text)
        check("cross-grep schliesst _runtime aus",
              f"{wurzeln.RUNTIME_ORDNER}/dump.py" not in text, text)
        rc, text = cross_grep(root, ["gibt_es_definitiv_nicht_xyz"])
        check("cross-grep 0 Treffer → exit 0 (valide, kein Block)",
              rc == 0 and "keine Aufrufer gefunden" in text, text)
        rc, text = cross_grep(f"{root}/nicht_da", ["x"])
        check("cross-grep nicht-existenter Root → kein Repo-Root exit 2",
              rc == 2, text)
        os.makedirs(f"{root}/cache.out", exist_ok=True)
        with open(f"{root}/cache.out/caller.py", "w", encoding="utf-8") as f:
            f.write("save_to_slot()  # in .out-Dir, DARF NICHT gefunden werden\n")
        rc, text = cross_grep(root, ["save_to_slot"])
        check("cross-grep schliesst .out-Verzeichnis aus",
              rc == 0 and "cache.out/caller.py" not in text, text)

        # --- Bauteil 5: mockup-check ---
        os.makedirs(f"{root}/{wurzeln.REL_VORHABEN}/bau-system/1500-t/mockups", exist_ok=True)
        with open(f"{root}/{wurzeln.REL_VORHABEN}/bau-system/1500-t/mockups/W-SC-1_shoot.md", "w",
                  encoding="utf-8") as f:
            f.write("mockup\n")
        rc, text = mockup_check(root, "W-SC-1", None)
        check("mockup-check FOUND → exit 0 meldend",
              rc == 0 and "FOUND" in text and "W-SC-1_shoot.md" in text, text)
        rc, text = mockup_check(root, "W-GIBTSNICHT", None)
        check("mockup-check NONE (kein Treffer) → exit 0 meldend, blockt nie",
              rc == 0 and "NONE" in text, text)
        os.makedirs(f"{root}/leer_root", exist_ok=True)
        rc, text = mockup_check(f"{root}/leer_root", "W-SC-1", None)
        check("mockup-check Root ohne mockups/ → NONE exit 0",
              rc == 0 and "NONE" in text, text)
        rc, text = mockup_check(f"{root}/existiert_nicht", "W-SC-1", None)
        check("mockup-check nicht-existenter Root → exit 2 (kein stilles NONE)",
              rc == 2, text)

    print(f"[selftest] {'🟢 alle Tests gruen' if not fails else '🔴 FEHLER: ' + ', '.join(fails)}")
    return 0 if not fails else 1


# ===========================================================================
# main
# ===========================================================================

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="brief_preflight",
        description="Brief-Tore und mechanische Brief-Hilfen des ks-brief-build "
                    "(harte Haekchen #9, #18, #19).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def _add_common(p, *, set_id=False, brief=False):
        p.add_argument("--welle-id", default=None, help="oder ENV WELLE_ID.")
        if set_id:
            p.add_argument("--set-id", default=None, help="oder ENV SET_ID.")
        if brief:
            p.add_argument("--brief-file", default=None, help="oder ENV BRIEF_FILE.")
        p.add_argument("--repo-root", default=None,
                       help="PROT-/Snapshot-Repo-Root (oder ENV REPO_ROOT; "
                            "Default git rev-parse --show-toplevel).")
        p.add_argument("--main-root", default=None,
                       help="Zustands-Ort fuer die Weg-Lesung (oder "
                            "ENV MAIN_ROOT; Default Hauptordner aus wurzeln.systemorte()). "
                            "Test-Seam; eine Sperrtafel liest das Skript nicht mehr.")

    p_ml = sub.add_parser("memory-lookup",
                          help="Schritt 3: Touch -> Memory-Bullets (exit 0/1/2/3).")
    p_ml.add_argument("--touches", default=None,
                      help="erwartete Datei-Touches als Freitext (oder ENV TOUCHES).")
    p_ml.add_argument("--tabelle", default=None,
                      help="andere Lookup-Tabelle (Default scripts/regeln_lookup.json; Test-Seam).")
    p_ml.add_argument("--regeln-root", default=None,
                      help="anderer Regel-Ordner (Default regeln/; Test-Seam).")

    p_sk = sub.add_parser("brief-skelett",
                          help="Schritt 4: die 7 Auftrags-Sektionen auf stdout (exit 0/2).")
    p_sk.add_argument("--klasse", required=True,
                      help="Welle-Klasse 0-4 (Pflicht; fehlt -> argparse exit 2).")
    p_sk.add_argument("--domain", default=None, help="Ziel-Domain (optional).")
    p_sk.add_argument("--welle-id", default=None, help="Welle-ID (optional).")
    p_sk.add_argument("--touches", default=None,
                      help="erwartete Datei-Touches als Freitext (oder ENV TOUCHES).")

    p_sc = sub.add_parser("self-check",
                          help="Schritt 5: harte Haekchen #9, #18, Punkt 19 "
                               "und Punkt 20 (exit 0/2/3).")
    _add_common(p_sc, set_id=True, brief=True)
    p_sc.add_argument("--override", default=None,
                      help="0e-IQ-Override-Grund (oder ENV KS_IDEEN_QUITTUNG_OVERRIDE).")
    p_sc.add_argument("--lese-lauf", action="store_true",
                      help="Reiner Lese-Auftrag ohne Welle-Anmeldung: #19 wird "
                           "⟳ BEDINGT mit Hinweis statt Block (Router-Disziplin).")
    p_sc.add_argument("--plan-papier", action="append", default=None,
                      help="Nennt ein Plan-Papier BAUPLAN_*.md, das kein Commit des "
                           "Tickets berührt hat (wiederholbar); gilt nur auf Weg "
                           "schlank ohne Claim-Eintrag.")
    p_sc.add_argument("--plan-doc", action="append", default=[],
                      help="Mit dem Graph-Start gebundenes Plan-Papier (wiederholbar, "
                           "wie im Starter) fuer Punkt 24: fuehrt der Brief es als "
                           "Schreib-Ziel im Block 'Beruehrte Dateien', ist Punkt 24 "
                           "Block. Nicht dasselbe wie --plan-papier (Punkt 19).")
    p_sc.add_argument("--plan-docs-from", dest="plan_docs_from", default=None,
                      help="Datei mit einem Plan-Doc-Pfad je Zeile (Alternative zu "
                           "--plan-doc), wie im Starter.")
    # SYS-DOCWACHT-01 BW5-3: begründeter Notausgang am Wächter-Halt #20. Das
    # vorhandene --override gehört #18 (IDEEN-Quittung) und bleibt getrennt.
    p_sc.add_argument("--docwacht-notausgang", default=None,
                      help="DOCWACHT-Halt (#20) bewusst übergehen; Grund PFLICHT "
                           "(leer = Aufruf-Fehler, exit 2), schreibt "
                           "quittier-pflichtige Notiz am Zustandsort. Ohne "
                           "Schalter: Block, und der Plan wird repariert.")

    p_bc = sub.add_parser("bericht-check", help="Bericht-Pflichtfelder pruefen (exit 0/2/3).")
    p_bc.add_argument("--bericht-file", required=True, help="UTF-8-Bericht-Datei.")

    p_cg = sub.add_parser("cross-grep",
                          help="Schritt 0: 4 Pre-Welle-Greps -> Aufrufer-Inventar "
                               "(exit 0/2/3).")
    p_cg.add_argument("--tool-name", action="append", default=None,
                      help="Tool-Name fuer den Cross-Grep (mehrfach erlaubt; "
                           "oder ENV TOOL_NAME fuer einen).")
    p_cg.add_argument("--repo-root", default=None,
                      help="Scan-Wurzel (oder ENV REPO_ROOT; Default "
                           "git rev-parse --show-toplevel).")

    p_mc = sub.add_parser("mockup-check",
                          help="Schritt 0e: mockups/-Existenz in den Ticket-Ordnern, meldend "
                               "(exit 0/2/3).")
    p_mc.add_argument("--welle-id", default=None, help="oder ENV WELLE_ID.")
    p_mc.add_argument("--initiative-slug", default=None,
                      help="zusaetzlicher Filter (oder ENV INITIATIVE_SLUG).")
    p_mc.add_argument("--repo-root", default=None,
                      help="Repo-Root (oder ENV REPO_ROOT; Default "
                           "git rev-parse --show-toplevel).")

    sub.add_parser("selftest", help="Golden-Roundtrips (Fixture-Root).")

    args = parser.parse_args(argv)
    if args.cmd == "memory-lookup":
        return cmd_memory_lookup(args)
    if args.cmd == "brief-skelett":
        return cmd_brief_skelett(args)
    if args.cmd == "self-check":
        return cmd_self_check(args)
    if args.cmd == "bericht-check":
        return cmd_bericht_check(args)
    if args.cmd == "cross-grep":
        return cmd_cross_grep(args)
    if args.cmd == "mockup-check":
        return cmd_mockup_check(args)
    if args.cmd == "selftest":
        return run_selftest()
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
