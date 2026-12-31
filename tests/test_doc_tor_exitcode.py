"""Abnahmetests SYS-TOR-EXITCODE-01 — „ich bin kaputt" ist kein Doc-Befund.

**Was geschützt wird:** der Aufrufer liest den Exit-Code von
`papier_check.py` als Urteil. `2` heißt „objektiver Doc-Verstoß" und ist per
`--override '<grund>'` bewusst übergehbar; **jeder andere** nonzero-Code heißt
„Prüfer-Fehler" und ist fail-closed, also **nicht** übergehbar.

**Der Defekt:** `argparse` beendete jeden Aufruf-Fehler mit `2` — demselben Code wie
ein echter Fund. Damit war ein Werkzeug, das gar nichts geprüft hatte, per
`--override` durchwinkbar, und es entstand ein Protokoll-Eintrag über eine
Doc-Entscheidung, die niemand getroffen hat. Zusätzlich endete eine unlesbare
`--files-from`-Datei mit `2`.

**Belegfall 2026-08-06:** ein Werkzeug kannte seine eigene Option nicht;
gemeldet wurde *„objektive Doc-Verstöße in den Welle-Docs (s.o.)"* — und oberhalb
stand nichts, weil die Fehlermeldung des Prüfers gar nicht ausgegeben wurde.

Die **Aufrufer**-Seite des alten Abschlusses (Exit 1 → STOP, stderr-Weitergabe an
beiden Toren) fiel mit ihm (W-ABBAU-4A). Diese Datei prüft die **Prüfer**-Seite
(welcher Aufruf endet mit welchem Code).
"""
import argparse
import importlib
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird der Exit-Code, den ein Aufrufer vom echten Prozess sieht (argparse-Fehler enden im Prozess); das geht nur ueber den Kindprozess",
    zustaendig="SYS-TOR-EXITCODE-01",
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

PAPIER_DOC_CHECK = os.path.join(_SCRIPTS, "papier_check.py")
papier_check = importlib.import_module("papier_check")


def _lauf(*flags):
    """Echter Subprozess — genau das, was ein Aufrufer als Exit-Code sieht."""
    return subprocess.run([sys.executable, PAPIER_DOC_CHECK, *flags],
                          capture_output=True, text=True, timeout=180,
                          encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Aufruf-/Werkzeug-Fehler → Exit 1 (nicht 2)
# ---------------------------------------------------------------------------

def test_unbekannte_option_endet_mit_1():
    """Der Belegfall in seiner reinsten Form. Mit Exit 2 wäre der Lauf per
    `--override` durchwinkbar gewesen, obwohl kein Doc angesehen wurde."""
    r = _lauf("--gate", "--diese-option-gibt-es-nicht")
    assert r.returncode == 1, f"rc={r.returncode} — 2 wäre ein Doc-Befund, 1 ist der Fehler"


def test_fehlendes_pflichtargument_endet_mit_1():
    """`--gate-main` ohne `--main-root`/`--pinned-main` geht über denselben
    `parser.error`-Pfad."""
    assert _lauf("--gate-main").returncode == 1


def test_unvereinbare_flags_enden_mit_1_und_sagen_warum():
    """`--gate --disziplin-drift` ist verboten (das Doc-Tor würde still übersprungen).
    Der Abbruch bleibt, nur der Code wandert von 2 auf 1."""
    r = _lauf("--gate", "--disziplin-drift", "--no-opencode")
    assert r.returncode == 1
    assert "kombinierbar" in (r.stderr + r.stdout).lower()


def test_kaputte_listendatei_endet_mit_3(tmp_path):
    """Zweite Vertragsverletzung: eine unlesbare `--files-from`-Datei ist ein
    Aufruf-Fehler, kein Doc-Verstoß — es wurde nichts geprüft.
    Plan W13-C2 E4; frueher test_kaputte_listendatei_endet_mit_1.
    """
    fehlt = tmp_path / "gibtsnicht.txt"
    # W13-C2 E4: Listen-Ausfall ist 3, Argparse-Aufruffehler bleiben 1.
    assert _lauf("--gate", "--files-from", str(fehlt)).returncode == 3


# ---------------------------------------------------------------------------
# Was NICHT kippen darf
# ---------------------------------------------------------------------------

def test_help_bleibt_0():
    """Überschrieben wurde nur `error()`, nicht `exit()` — sonst hätte `--help`
    mitgelitten."""
    assert _lauf("--help").returncode == 0


def test_melder_ohne_flags_bleibt_0():
    """Der Default-Melder ist advisory und muss 0 bleiben."""
    assert _lauf().returncode == 0


def test_echter_doc_verstoss_bleibt_2(monkeypatch):
    """Der Kern der Unterscheidung: ein objektiver Fund ist weiterhin `2` — nur so
    bleibt er per `--override` bewusst übergehbar. Gepatcht statt gegen die echten
    Docs gefahren, damit der Test nicht davon abhängt, ob das Repo gerade Befunde hat."""
    befund = [{"check": "A", "datei": "x.md", "zeile": 1, "detail": "toter Link"}]
    # W13-C2 Runde 4: Gate sammelt Ausfaelle je Papier; die Attrappe bildet
    # den keyword-only Gate-Vertrag ab, ohne die Exit-Zusicherung zu aendern.
    def run(files=None, *, gate=False):
        assert gate is True
        return ["x.md"], befund, [], []

    monkeypatch.setattr(papier_check, "run", run)
    monkeypatch.setattr(papier_check, "check_f6", lambda **k: ("ok", "", []))
    monkeypatch.setattr(papier_check, "render_text", lambda *a, **k: "")
    assert papier_check.main(["--gate"]) == 2


def test_sauberer_lauf_bleibt_0(monkeypatch):
    """Gegenprobe zum Test darüber: ohne Funde bleibt das Tor grün."""
    def run(files=None, *, gate=False):
        assert gate is True
        return ["x.md"], [], [], []

    monkeypatch.setattr(papier_check, "run", run)
    # F6 zählt nie in die Gate-Summe, auch mit Befund nicht.
    monkeypatch.setattr(papier_check, "check_f6",
                        lambda **k: ("warn", "", [{"check": "F6", "datei": "x.md",
                                                   "zeile": None, "detail": "#1 geschlossen"}]))
    monkeypatch.setattr(papier_check, "render_text", lambda *a, **k: "")
    assert papier_check.main(["--gate"]) == 0


def test_null_doc_alarm_endet_mit_3(monkeypatch, capsys):
    """W13-C2 E4: blinde Pruefung ist Ausfall 3, nie Doc-Fund 2.
    Plan W13-C2 E4; frueher test_null_doc_alarm_bleibt_1.
    """
    def run(files=None, *, gate=False):
        assert gate is True
        return [], [], [], []

    monkeypatch.setattr(papier_check, "run", run)
    monkeypatch.setattr(papier_check, "check_f6", lambda **k: ("ok", "", []))
    monkeypatch.setattr(papier_check, "render_text", lambda *a, **k: "")
    monkeypatch.setattr(papier_check, "_null_doc_diagnose",
                        lambda files, docs: "0 Docs im Scope")
    assert papier_check.main(["--gate"]) == 3
    stderr = capsys.readouterr().err
    assert "0-Doc-Alarm" in stderr
    assert "Traceback" not in stderr


# ---------------------------------------------------------------------------
# Die Parser-Unterklasse selbst
# ---------------------------------------------------------------------------

def test_parser_unterklasse_beendet_error_mit_1():
    """Direkt an der Quelle, unabhängig davon, welche Flags `main()` gerade kennt."""
    p = papier_check._WerkzeugFehlerParser(prog="t")
    with pytest.raises(SystemExit) as exc:
        p.error("kaputt")
    assert exc.value.code == 1


def test_parser_unterklasse_laesst_exit_unberuehrt():
    """`exit()` wurde bewusst NICHT überschrieben — sonst wäre `--help` mit betroffen."""
    assert papier_check._WerkzeugFehlerParser.exit is argparse.ArgumentParser.exit


# ---------------------------------------------------------------------------
# SYS-PLANORDNUNG-01 W7 — B1 (Fortschritts-Rechnung) · B2 (Schreib-Verb) · B6
# ---------------------------------------------------------------------------
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
bauplan_lookup = importlib.import_module("bauplan_lookup")

#: Sorte A (T5-E6): eingefrorene Kopien statt Live-Docs der Papier-Ablage
#: (vorhaben, Bauplan-Ordner) — die Suite haengt sonst an ever-wachsenden Baupläenen, die per
#: PDOC am Testgate vorbeirutschen koennten. Herkunft je Kopie in
#: tests/fixtures/t5e6_doc_kopien/HERKUNFT.md. "gibt-es-nicht.md" bleibt
#: absichtlich unkopiert (testet den Nicht-vorhanden-Pfad).
_BP = os.path.join(_ROOT, "tests", "fixtures", "t5e6_doc_kopien")


def _bp(name):
    return os.path.join(_BP, name)


def _assert_zaehl_invariante(r, label):
    """Drift-feste Prüfung des Rückgabewerts (x, y, laufend) von
    zaehle_welle_fortschritt: statt einer Konstante, die mit dem wachsenden
    Bauplan rot wird, wird die Struktur geprüft — x/y ints, 0 < x <= y,
    laufend is None. Ein echter Regressionsfall (x>y oder laufend gesetzt)
    meldet damit klar."""
    assert r is not None, f"{label}: nicht rechenbar (None)"
    x, y, laufend = r
    assert isinstance(x, int) and isinstance(y, int), f"{label}: x/y keine ints: {r}"
    assert 0 < x <= y, f"{label}: erwarte 0 < x <= y, ist {r}"
    assert laufend is None, f"{label}: laufend erwartet None, ist {laufend!r}"


def test_b1_zaehlt_reale_bauplaene():
    """X = ✅-Wellen, Y = alle mit kanonischem Marker; `❌` fällt aus Y, `➡️` bleibt drin."""
    z = bauplan_lookup.zaehle_welle_fortschritt
    # Bewusst Invariante statt driftender Konstante: X wächst mit dem realen Plan.
    # Gezielte Zell-vs-Zeile-Verhaltensabdeckung: test_b1_tilde_synthetisch_zelle_vs_zeile.
    r = z(_bp("BAUPLAN_SYS-PLANORDNUNG-01.md"))
    _assert_zaehl_invariante(r, "BAUPLAN_SYS-PLANORDNUNG-01.md")
    assert z(_bp("BAUPLAN_SYS-ABTRETUNG-01.md")) == (3, 4, None)        # H2 ❌ raus
    # ➡️ (abgetreten) zählt in Y: 2 von 3, nicht 2 von 2 — Kern der c-Korrektur.
    assert z(_bp("BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md")) == (2, 3, None)


def test_b1_heading_first_vortabelle_verliert():
    """BENCH-LEDGER hat eine technische Vortabelle VOR der Hans-Übersicht.
    Heading-first nimmt die Hans-Übersicht (1 von 2), nicht die Vortabelle (1 von 1)."""
    assert bauplan_lookup.zaehle_welle_fortschritt(
        _bp("BAUPLAN_W-BENCH-LEDGER-BRUCH-2.md")) == (1, 2, None)


def test_b1_heading_first_wellen_sektion():
    """BEFUNDAKTEN trägt die Tabelle unter `## Wellen`; die separate `## Hans-Übersicht`
    hat keine. Der Finder muss die `## Wellen`-Tabelle (Kopf Inhalt/Zustand) lokalisieren."""
    t = open(_bp("BAUPLAN_SYS-BEFUNDAKTEN-01.md"), encoding="utf-8").read()
    tbl = bauplan_lookup._find_hans_uebersicht_table(t)
    assert tbl is not None
    assert "Zustand" in tbl["header_cols"] and "Inhalt" in tbl["header_cols"]
    assert bauplan_lookup.zaehle_welle_fortschritt(
        _bp("BAUPLAN_SYS-BEFUNDAKTEN-01.md")) is not None            # rechenbar


def test_b1_rechenbarkeit_ohne_mindestzahl(tmp_path):
    """B1d: schon 1 markierte Welle genügt — keine ≥3-Hürde."""
    z = bauplan_lookup.zaehle_welle_fortschritt
    plan = tmp_path / "eine_welle.md"
    kopf = ("# BAUPLAN\n\n## Hans-Übersicht\n\n"
            "| Welle | Status | Was |\n|---|---|---|\n")
    plan.write_text(kopf + "| W-A-1 | 📋 | eine Welle |\n", encoding="utf-8")
    assert z(str(plan)) == (0, 1, None)
    plan.write_text(kopf + "| W-A-1 | ✅ | eine Welle |\n", encoding="utf-8")
    assert z(str(plan)) == (1, 1, None)
    assert z(_bp("BAUPLAN_SYS-KONTINGENT-ROUTE-01.md")) == (2, 2, None)


def test_b1_nicht_rechenbar_liefert_none():
    z = bauplan_lookup.zaehle_welle_fortschritt
    # Vorgänger-Bauplan ohne signatur-passende Wellen-Tabelle → None (Zustandswort).
    assert z(_bp("BAUPLAN_SYS-ENF-01_enforcement-haertung.md")) is None
    assert z(_bp("gibt-es-nicht.md")) is None                          # kein Crash


@pytest.mark.parametrize("layout", [
    "## Hans-Übersicht\n\n| Phase | Welle | Status | Was |\n|---|---|---|---|\n"
    "| 1 | W-A-1 | 📋 | y |\n",                                          # AN
    "## Hans-Übersicht\n\n| Welle | Was | Status | Aenderung |\n|---|---|---|---|\n"
    "| W-A-1 | y | 📋 | z |\n",                                          # Hausmeister
    "## Hans-Übersicht\n\n| Welle | Status | Was |\n|---|---|---|\n"
    "| W-A-1 | 📋 | y |\n",                                              # Shoot-UI
    "## Schicht 1 — Hans-Übersicht\n\n| Welle | Was | Status |\n|---|---|---|\n"
    "| **W-A-1** | y | 📋 |\n",                                          # Schicht-1-Präfix
])
def test_b1_regression_set_welle_marker(tmp_path, layout):
    """Regressions-Pflicht: die Finder-Erweiterung darf `set_welle_marker_to_done`
    nicht brechen — alle drei dokumentierten Layouts + Schicht-1 finden W-A-1."""
    p = tmp_path / "b.md"
    p.write_text("# BAUPLAN\n\n" + layout, encoding="utf-8")
    r = bauplan_lookup.set_welle_marker_to_done(str(p), "W-A-1", "2026-09-03",
                                                dry_run=True)
    assert r["status"] == "would_set", r


_TK_KOPF_W7 = ("<!-- reno:tickets -->\n"
               "| Initiative | Was | Detail | D | Zustand | Stand | Blockiert |\n"
               "|---|---|---|---|---|---|---|\n")


# ---------------------------------------------------------------------------
# W7-Audit-Fixes — B1 `~~`-Zellen-Scope · multi-🔜 · Fremd-Owner-Riegel
# ---------------------------------------------------------------------------

def test_b1_tilde_nur_in_welle_zelle_verwirft():
    """Audit-Fix 1: die `~~`-Durchstreichung darf NUR die Welle-ID-Zelle verwerfen.
    LANGSTACK-Belegfall: eine lebende Welle (`✅ …`) mit Historien-`~~…~~` in der
    Status-/Beschreibungs-Zelle blieb fälschlich draußen — jetzt zählt sie."""
    z = bauplan_lookup.zaehle_welle_fortschritt
    # Realer Belegfall: eine lebende Welle (`✅ …`) mit Historien-`~~…~~` in der
    # Status-/Beschreibungs-Zelle (E1d, W-LANGSTACK-ZUORDNUNG-1) zählt, `~~E11c~~`
    # (Streichung in der Welle-ID-Zelle) fällt raus. Ist-Wert am gewachsenen Plan
    # gemessen: 14 von 25 (der `~~`-Fix hob die Zählung seinerzeit von 10 auf 11).
    # Bewusst Invariante statt driftender Konstante: X/Y wachsen mit dem realen Plan.
    # Gezielte Zell-vs-Zeile-Verhaltensabdeckung: test_b1_tilde_synthetisch_zelle_vs_zeile.
    _assert_zaehl_invariante(z(_bp("BAUPLAN_SYS-LANGSTACK-01.md")),
                             "BAUPLAN_SYS-LANGSTACK-01.md")


def test_b1_tilde_synthetisch_zelle_vs_zeile(tmp_path):
    """Präzise Trennung: `~~` in der Status-Zelle darf NICHT verwerfen, `~~` in der
    Welle-ID-Zelle MUSS verwerfen."""
    z = bauplan_lookup.zaehle_welle_fortschritt
    kopf = ("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n")
    # Status-Zelle trägt Historien-Streichung neben lebendem ✅ → zählt (1 von 1).
    p1 = tmp_path / "a.md"
    p1.write_text("# BAUPLAN\n\n" + kopf +
                  "| W-A-1 | ✅ gebaut · ~~🔨 Bau-Go~~ |\n", encoding="utf-8")
    assert z(str(p1)) == (1, 1, None)
    # Welle-ID-Zelle selbst gestrichen → fällt raus (0 markierte → None).
    p2 = tmp_path / "b.md"
    p2.write_text("# BAUPLAN\n\n" + kopf +
                  "| ~~W-A-1~~ | ✅ verworfen |\n", encoding="utf-8")
    assert z(str(p2)) is None


def test_b1_mehrere_laufende_kein_eindeutiges(tmp_path):
    """Audit-Fix 4: bei mehreren 🔜-Wellen gibt es kein eindeutig Laufendes →
    `laufend=None`, damit kein `· läuft:`-Segment geschrieben wird (Vertrag:
    „läuft genau eine Welle")."""
    z = bauplan_lookup.zaehle_welle_fortschritt
    kopf = ("## Hans-Übersicht\n\n| Welle | Status |\n|---|---|\n")
    vier = tmp_path / "vier.md"
    vier.write_text("# BAUPLAN\n\n" + kopf +
                    "| W-A-1 | 🔜 |\n| W-A-2 | 🔜 |\n"
                    "| W-A-3 | 🔜 |\n| W-A-4 | 🔜 |\n", encoding="utf-8")
    x, y, laufend = z(str(vier))
    assert (x, y) == (0, 4) and laufend is None
    # Gegenprobe: genau eine 🔜 → sie wird als laufend gemeldet.
    eine = tmp_path / "eine.md"
    eine.write_text("# BAUPLAN\n\n" + kopf +
                    "| W-A-1 | ✅ |\n| W-A-2 | 🔜 |\n", encoding="utf-8")
    assert z(str(eine)) == (1, 2, "W-A-2")
