"""W-KERNUMBAU-1 (SYS-KERNUMBAU-01): Test-Zeilen zu den Abnahme-Beispielen 1-6.

Quelle: `BAUPLAN_SYS-KERNUMBAU-01.md`, Abschnitt
"### Beispiele zur Abnahme" (von Hans abgenommen 2026-10-19, "1 - ja").
Die Tests pruefen den Kern NACH dem Umbau; vor dem Einspielen sind sie rot.
"""
import re
import subprocess
import warnings
from scripts.ci_meldung import ausfall_warnung
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 3 und der Form-Test fahren pytest bzw. ein Skript als Kindprozess, so wie Hans' abgenommenes Beispiel es vorschreibt",
    zustaendig="SYS-KERNUMBAU-01",
)

ROOT = Path(__file__).resolve().parents[1]
KERN = ROOT / "AGENTS.md"
ALT_STAND = "880b3de50"


def _kern_text():
    return KERN.read_text(encoding="utf-8")


def _alter_kern():
    try:
        lauf = subprocess.run(
            ["git", "show", f"{ALT_STAND}:agents/_kernel.md"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
    except FileNotFoundError:
        pytest.skip("git nicht verfuegbar — alter Kern nicht lesbar")
    if lauf.returncode != 0:
        pytest.skip(f"Commit {ALT_STAND} nicht lesbar: {lauf.stderr.strip()}")
    return lauf.stdout


def _treffer(pfad, muster):
    text = pfad.read_text(encoding="utf-8", errors="ignore")
    return [
        (pfad, nr, zeile)
        for nr, zeile in enumerate(text.splitlines(), start=1)
        for _ in muster.finditer(zeile)
    ]


def _dateien(basis, ausgenommen=()):
    for pfad in sorted(basis.rglob("*")):
        if not pfad.is_file() or "__pycache__" in pfad.parts:
            continue
        if any(pfad.is_relative_to(a) for a in ausgenommen):
            continue
        yield pfad


# --- Beispiel 1 -------------------------------------------------------------

def test_beispiel_1_weiche_grenzen_melden_obergrenze_haelt(tmp_path, monkeypatch):
    import sys
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    kern = tmp_path / "AGENTS.md"
    kern.write_text(("z" * 501 + "\n") * 4, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "KERN", kern)
    with pytest.warns(UserWarning) as meldungen:
        test_beispiel_1_groesse_und_zeilen()
    assert meldungen
    assert all(any(zeile.startswith("::warning::") for zeile in str(m.message).splitlines())
               for m in meldungen)
    assert "500" in summary.read_text(encoding="utf-8")
    kern.write_text(("z" * 399 + "\n") * 101, encoding="utf-8")
    with pytest.raises(AssertionError, match="40 000"):
        test_beispiel_1_groesse_und_zeilen()


def test_beispiel_1_groesse_und_zeilen():
    """Beispiel 1: "keine Zeile ueber 500 Zeichen, hoechstens 3 Zeilen ueber
    400 (heute 20), Datei <= 40 000 Byte (heute 37 970)." — gemessen mit
    `len(zeile)` je Zeile von `AGENTS.md` (vor W4: `agents/_kernel.md`)."""
    zeilen = _kern_text().splitlines()
    ueber_500 = [(nr, len(z)) for nr, z in enumerate(zeilen, 1) if len(z) > 500]
    ueber_400 = [(nr, len(z)) for nr, z in enumerate(zeilen, 1) if len(z) > 400]
    groesse = KERN.stat().st_size
    # W13-C1c E3, C5, Hans 2026-12-29: Zeilenlaenge meldet; Groessengrenze bleibt hart.
    if ueber_500:
        text = f"Zeilen ueber 500 Zeichen: {ueber_500}; haelt nicht an"
        meldung = ausfall_warnung(text, annotation=False)
        warnings.warn(text + "\n" + meldung, stacklevel=1)
    if len(ueber_400) > 3:
        text = f"{len(ueber_400)} Zeilen ueber 400: {ueber_400}; haelt nicht an"
        meldung = ausfall_warnung(text, annotation=False)
        warnings.warn(text + "\n" + meldung, stacklevel=1)
    assert groesse <= 40_000, f"Datei {groesse} Byte > 40 000"


# --- Beispiel 2 -------------------------------------------------------------

KOSTEN = re.compile(r"[Kk]osten")


def test_beispiel_2_kern_kein_kosten_treffer():
    """Beispiel 2: "Suche `[Kk]osten` ... Dann: Kern 0 Treffer"."""
    treffer = _treffer(KERN, KOSTEN)
    assert treffer == [], [(nr, z[:80]) for _, nr, z in treffer]


def test_beispiel_2_docs_rules_kein_rest():
    """Beispiel 2 (alt): "`docs/rules/` genau 1 Rest (`WORKFLOW_BUILD.md:18`
    "Kostenreader" — ein Werkzeug-Name, andere Bedeutung)".

    Geändert 2026-11-05 (Hans, #1006, W-ABBAU-7): die eine Fundstelle `WORKFLOW_BUILD.md:18` („Kostenreader“) fiel mit dem toten Kandidatenvertrag weg; seither null Fundstellen.
    """
    # seit R1 (#1978): die Regel-Dateien liegen als `regel_*_2026-11-15_ticket-1978.md` unter `regeln/<lage>/`
    basis = ROOT / "regeln"
    dateien = [p for p in _dateien(basis) if p.name.endswith("_2026-11-15_ticket-1978.md")]
    treffer = [t for p in dateien for t in _treffer(p, KOSTEN)]
    orte = [(p.relative_to(basis).as_posix(), nr) for p, nr, _ in treffer]
    assert orte == [], orte


# --- Beispiel 3 -------------------------------------------------------------

LITERAL_T2 = "liest vor dem ersten Subagent-Dispatch `regeln/_wegweiser/gilt-immer.md`"


def test_beispiel_3_literal_auf_einer_zeile():
    """Beispiel 3: "`test_t2` findet das Literal "liest vor dem ersten
    Subagent-Dispatch `regeln/_wegweiser/gilt-immer.md`" auf einer Zeile"."""
    zeilen = [z for z in _kern_text().splitlines() if LITERAL_T2 in z]
    assert len(zeilen) >= 1, "Literal nicht auf einer Zeile im Kern"


# --- Beispiel 4 -------------------------------------------------------------

def test_beispiel_4_elf_titel_stabil():
    """Beispiel 4: "Ueberschriften-Suche `^## `. Dann: die elf Titel von heute
    stehen woertlich da" (Stand `880b3de50`)."""
    alt = [z for z in _alter_kern().splitlines() if z.startswith("## ")]
    assert len(alt) == 11, f"alter Kern hat {len(alt)} Titel, Beispiel nennt elf"
    neu = {z for z in _kern_text().splitlines() if z.startswith("## ")}
    # W-ABBAU-7 (2026-11-04, #817/#1006): Weg "alt" abgebaut; der Abschnitt "## Set-System" heisst jetzt
    # "## Ticket-Sitzung" (einziger Weg). Die uebrigen zehn Titel muessen unveraendert woertlich stehen.
    alt = ["## Ticket-Sitzung" if t == "## Set-System" else t for t in alt]
    # K1 (#1981, 2026-11-15, Hans-Ja auf den Kern-Entwurf, Halt 4): Herkunfts-Kuerzel aus dem Titel gestrichen (L36).
    alt = ["## Gedächtnis" if t.startswith("## Gedächtnis (neutral") else t for t in alt]
    # SYS-HALTE-TAFEL-01 W-HT-4 (#1868): Abschnitt "Standard-Scripts / Checks" entfaellt, der Zeiger steht unter "On-demand Pointer", Hans-Go (Halt 4)
    alt = [t for t in alt if not t.startswith("## Standard-Scripts")]
    fehlt = [t for t in alt if t not in neu]
    assert fehlt == [], f"fehlende Titel: {fehlt}"


def test_beispiel_4_go_linie_und_halt_nummern():
    """Beispiel 4: ""Go nur am echten Halt" und die Halt-Nummern
    (2),(4),(5),(7) kommen je vor"; (6) ist mit W-RG-9 (Schalter „Selbstlauf“ abgebaut, #1415)
    entfallen und bleibt als Nummer frei, wie (1) und (3)."""
    kern = _kern_text()
    fehlt = [s for s in ("Go nur am echten Halt", "(2)", "(4)", "(5)", "(7)")
             if s not in kern]
    assert fehlt == [], f"fehlt im Kern: {fehlt}"
    assert "(6)" not in kern, "Halt (6) ist entfallen, die Nummer bleibt frei"


def test_beispiel_4_marker_je_einmal():
    """Beispiel 4: "`KS-KERNEL:BEGIN` und `END` je einmal"."""
    kern = _kern_text()
    assert kern.count("KS-KERNEL:BEGIN") == 1
    assert kern.count("KS-KERNEL:END") == 1


# --- Beispiel 5 -------------------------------------------------------------

def test_beispiel_5_inhaltstreue():
    """Beispiel 5: "jeder Satz des alten Kerns steht im neuen oder in der von
    Hans abgenommenen Streichliste — sonst ⭕." Die Streichliste entsteht erst
    in E2; das Plan-Papier nennt dafuer keine Datei."""
    pytest.skip("Messweg E6: difflib-Abgleich gegen Streichliste, Prüfung von Hand")


# --- Beispiel 6 -------------------------------------------------------------

ZEILENZITAT = re.compile(r"_kernel\.md:\d|Kern Z\.\d")


def test_beispiel_6_keine_zeilen_zitate_in_lebenden_traegern():
    """Beispiel 6: "Suche `_kernel\\.md:\\d|Kern Z\\.\\d` in `scripts/`, `tests/`
    ohne `tests/fixtures/`, `docs/rules/`, `regeln/` [ohne dessen Archiv-Ordner],
    `.opencode/`, `AGENTS.md` (CLAUDE.md seit W4 gelöscht). Dann: 0 Treffer."."""
    orte = [
        *_dateien(ROOT / "scripts"),
        *_dateien(ROOT / "tests", ausgenommen=(ROOT / "tests" / "fixtures",)),
        *_dateien(ROOT / "regeln", ausgenommen=(ROOT / "regeln" / "_archive",)),
        *_dateien(ROOT / ".opencode"),
        ROOT / "AGENTS.md",
    ]
    treffer = [t for p in orte for t in _treffer(p, ZEILENZITAT)]
    gefunden = sorted({f"{p.relative_to(ROOT).as_posix()}:{nr}" for p, nr, _ in treffer})
    assert gefunden == [], gefunden
