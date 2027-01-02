"""Beispiel-Tests zu E12 (#2127, SYS-BEISPIEL-GRAPH-01): die Beispiel-Kette im Bau-Graphen.

Geschrieben vom Test-Schreiber VOR dem Bau (WFB-BEISPIELE-01); diese Datei darf
der Bauer nicht aendern. Sie ist bis zum Bau rot: `beispiel_node`,
`route_nach_beispiel`, `BEISPIEL_HALT_ANLASS` und `_beispiel_lauf_erkennen` gibt es
im Graphen noch nicht (Schnittstellen laut Bau-Auftrag D1-D11).

Kein echter Lauf: `build.py` (Test-Schreiber), `gegencheck.py` (Pruefer), der
pytest-Lauf der Form-Pruefung und `git` werden ueber `subprocess.run` ersetzt;
der Halte-Aufruf (`interrupt`) wird ersetzt; jede Schreibung geht nach `tmp_path`.
"""
import json
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest
from langgraph.types import Command

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ci_tests_vergessen  # noqa: E402
import gate_vorflug  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import testgate_klassen  # noqa: E402

PLAN_REL = "plan/bauplaene/BAUPLAN_BEISPIEL_DEMO.md"
TEST_REL = "tests/test_beispiel_demo.py"

# Beispiel-Zeilen der Fixture (Wortlaut der echten Beispiele steht in den Docstrings).
BEISPIELE = [
    "1. **Gegeben** ein Demo-Zustand A, **wenn** der Lauf startet, **dann** passiert X.",
    "2. **Gegeben** ein Demo-Zustand B, **wenn** der Lauf endet, **dann** passiert Y.",
]

GUTER_TEST = ("def test_demo():\n"
              "    assert 1 + 1 == 2\n")
TEST_OHNE_MARKE = ("import subprocess\n\n\n"
                   "def test_demo():\n"
                   "    subprocess.run([\"echo\", \"x\"])\n")
TEST_MIT_SKIP = ("import pytest\n\n\n"
                 "@pytest.mark.skip(reason=\"kein Grund\")\n"
                 "def test_demo():\n"
                 "    assert True\n")
TEST_MIT_BEWUSST_SKIP = ("import pytest\n\n\n"
                         "@pytest.mark.skip(reason=\"bewusst: nur unter Windows\")\n"
                         "def test_demo():\n"
                         "    assert True\n")

LANGER_WORTLAUT = ("Der Test prueft nichts, was der Beispiel-Satz sagt. " * 60
                   + "\nEnde der Begruendung, nichts gekuerzt.")


class _Fertig:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _finding(model, verdict="GO", *, ausgefallen=False, blockers=None, raw="ok"):
    return {"cli": "claude", "model": model,
            "adapter_exit": 1 if ausgefallen else 0,
            "returncode": 1 if ausgefallen else 0,
            "verdict": None if ausgefallen else verdict,
            "blockers": blockers or [], "note": None, "raw_output": raw}


GO_GO = {"rc": 0, "findings": [_finding("m1"), _finding("m2")]}
EIN_AUSFALL = {"rc": 1, "findings": [_finding("m1"), _finding("m2", ausgefallen=True)]}
BEIDE_AUS = {"rc": 1, "findings": [_finding("m1", ausgefallen=True),
                                   _finding("m2", ausgefallen=True)]}
NOGO_BLOCKER = {"rc": 1, "findings": [
    _finding("m1", "NO-GO", blockers=["Test prueft nichts"], raw=LANGER_WORTLAUT),
    _finding("m2")]}
NOGO_NUR_TEXT = {"rc": 1, "findings": [
    _finding("m1", "NO-GO", raw=LANGER_WORTLAUT + "\nNO-GO"),
    _finding("m2")]}


def _junit_xml(skips):
    """JUnit eines pytest-Laufs ueber die Demo-Testdatei; `skips` = {testname: grund}."""
    faelle = []
    for name in ("test_demo",):
        if name in skips:
            faelle.append('<testcase classname="tests.test_beispiel_demo" name="%s">'
                          '<skipped type="pytest.skip" message=%s>skip</skipped>'
                          '</testcase>' % (name, quoteattr(skips[name])))
        else:
            faelle.append('<testcase classname="tests.test_beispiel_demo" name="%s"/>' % name)
    return ('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" '
            'tests="%d">%s</testsuite></testsuites>' % (len(faelle), "".join(faelle)))


class Stubs:
    """Ersatz fuer `subprocess.run`: erkennt den Aufruf an seiner Form und zeichnet ihn auf.

    - Test-Schreiber: `build.py ... --lauf-rolle test-schreiber` (schreibt die Testdatei
      unter `--out-dir`, liest den Auftrag unter `--task-file` zum Aufrufzeitpunkt)
    - Pruefer: `gegencheck.py ... --prompt-file P --pruef-art beispiel`
    - Form-Lauf: `python -m pytest ... --junitxml=<Datei>` (schreibt das JUnit)
    - git: wird nur aufgezeichnet
    Jeder andere Aufruf ist ein Fehler (kein echter Bauer, kein stiller Lauf)."""

    def __init__(self, arbeitsbaum, schreiber=None, reports=None, skips=None):
        self.arbeitsbaum = Path(arbeitsbaum)
        self.schreiber = list(schreiber or [GUTER_TEST])
        self.reports = list(reports or [GO_GO])
        self.skips = skips or {}
        self.calls = []
        self.auftraege = []
        self.pruef_texte = []

    @staticmethod
    def _wert(argv, flag):
        return argv[argv.index(flag) + 1]

    @property
    def arten(self):
        return [art for art, _ in self.calls]

    def __call__(self, cmd, *args, **kwargs):
        argv = [str(x) for x in cmd]
        if "--lauf-rolle" in argv and self._wert(argv, "--lauf-rolle") == "test-schreiber":
            self.calls.append(("schreiber", argv))
            self.auftraege.append(
                Path(self._wert(argv, "--task-file")).read_text(encoding="utf-8"))
            inhalt = self.schreiber.pop(0) if len(self.schreiber) > 1 else self.schreiber[0]
            ziel = Path(self._wert(argv, "--out-dir")) / TEST_REL
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(inhalt, encoding="utf-8")
            return _Fertig(0)
        if any(a.endswith("gegencheck.py") for a in argv):
            self.calls.append(("pruefer", argv))
            self.pruef_texte.append(
                Path(self._wert(argv, "--prompt-file")).read_text(encoding="utf-8"))
            report = self.reports.pop(0) if len(self.reports) > 1 else self.reports[0]
            return _Fertig(report["rc"], json.dumps({"findings": report["findings"]}))
        if "pytest" in argv:
            self.calls.append(("pytest", argv))
            # Form des Aufrufs laut Bau-Auftrag D7(b), sonst Fehler (kein stilles Gruen):
            # [python, -m, pytest, <genau die Beispiel-Test-Pfade>, -q, --junitxml=<Datei>], cwd = Arbeitsbaum
            assert argv[1:3] == ["-m", "pytest"], "pytest-Aufruf muss `-m pytest` tragen: %s" % argv
            arbeitsbaum = Path(str(kwargs.get("cwd"))).resolve() if kwargs.get("cwd") else None
            assert arbeitsbaum == self.arbeitsbaum.resolve(), (
                "cwd des pytest-Laufs muss der Arbeitsbaum sein: %r" % kwargs.get("cwd"))
            junit = [a for a in argv[3:] if a.startswith("--junitxml=")]
            assert len(junit) == 1 and "-q" in argv[3:], "-q und genau ein --junitxml=<Datei>: %s" % argv
            pfade = [a for a in argv[3:] if a != "-q" and not a.startswith("--junitxml=")]
            gemeint = [(arbeitsbaum / p).resolve() if not Path(p).is_absolute() else Path(p).resolve()
                       for p in pfade]
            assert gemeint == [(arbeitsbaum / TEST_REL).resolve()], (
                "pytest muss genau die Beispiel-Test-Datei laufen lassen: %s" % pfade)
            Path(junit[0].split("=", 1)[1]).write_text(_junit_xml(self.skips), encoding="utf-8")
            return _Fertig(1)  # Beispiel-Tests sind vor dem Bau rot: Rueckgabewert 1 ist erwartet
        if argv and argv[0] == "git":
            self.calls.append(("git", argv))
            return _Fertig(0)
        raise AssertionError("unerwarteter Unterprozess: %s" % argv)


@pytest.fixture
def lage(tmp_path, monkeypatch):
    """Wegwerf-Arbeitsbaum + Wegwerf-Steuerwurzel (Laufzeit-Dateien nach plan/_runtime)."""
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    return tmp_path


def _plan(wurzel, mit_testzeile=False):
    text = "# Plan\n\n### Beispiele zur Abnahme\n" + "\n".join(BEISPIELE) + "\n"
    if mit_testzeile:
        text += "**Test:** %s · Prüfziffer 000000000000\n" % TEST_REL
    pfad = wurzel / PLAN_REL
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")


def _auftrag(wurzel):
    pfad = wurzel / "beispiel_auftrag.md"
    pfad.write_text("## Auftrag\nSchreibe die Tests.\n\n### Beispiele (schreibgeschützt)\n"
                    + "\n".join(BEISPIELE)
                    + "\nDiese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden.\n",
                    encoding="utf-8")
    return pfad


def _state(wurzel, **over):
    st = {
        "welle_id": "TEST-beispiel", "set_id": "ticket-9010", "native": "claude",
        "build_cli": "opencode", "build_model": "bau-modell",
        "produktiv": False, "workspace_root": str(wurzel),
        "plan_docs": [PLAN_REL],
        "beispiel_lauf": True, "beispiel_auftrag": str(_auftrag(wurzel)),
        "beispiel_tests": [TEST_REL],
        "beispiel_cli": "claude", "beispiel_model": "schreiber-modell",
        "beispiel_runde": 0, "beispiel_rueckweg": False,
        "beispiel_block_grund": None, "beispiel_abnahme_offen": False,
    }
    st.update(over)
    return st


def _lauf(monkeypatch, wurzel, stubs, **over):
    """Ein Besuch von `beispiel_node`: (Zustand nach dem Besuch, Rueckgabe des Knotens)."""
    monkeypatch.setattr(gp.subprocess, "run", stubs)
    _plan(wurzel)
    st = _state(wurzel, **over)
    ergebnis = gp.beispiel_node(st)
    st.update(ergebnis)
    return st, ergebnis


def _erwartet(wurzel):
    """(Test-Zeile, Abnahme-Ziffer) nur ueber die oeffentliche `beispiel_bloecke`."""
    kopf = "### Beispiele zur Abnahme\n" + "\n".join(BEISPIELE) + "\n"
    erst = kopf + "**Test:** %s · Prüfziffer 000000000000\n" % TEST_REL
    gerechnet = gate_vorflug.beispiel_bloecke(erst, str(wurzel))[0]["test_zeilen"][0]["gerechnet"]
    zeile = "**Test:** %s · Prüfziffer %s" % (TEST_REL, gerechnet)
    ziffer = gate_vorflug.beispiel_bloecke(kopf + zeile + "\n", str(wurzel))[0]["abnahme_ziffer"]
    return zeile, ziffer


def _frage_ohne_beispiel_halt(st):
    frage = gp._halt_frage_je_anlass(st)
    return frage is None or frage.get("anlass") != gp.BEISPIEL_HALT_ANLASS


# --------------------------------------------------------------------------- #
# Beispiel 1 — Machbarkeits-Prüfung nicht gelaufen: der Lauf hält vor dem Bau.
# --------------------------------------------------------------------------- #
def test_beispiel1_entwurf_mit_testzeile_ohne_auftrag_haelt_vor_dem_bau(lage, monkeypatch):
    """Gegeben ein Lauf mit Beispiel-Test, dessen Machbarkeits-Prüfung nicht gelaufen ist,
    wenn der Graph vor dem Bau ankommt, dann hält der Lauf vor dem Bau an und nennt das
    (Fall: Entwurf mit Test-Zeile im Plan, aber kein --beispiel-auftrag)."""
    stubs = Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stubs)
    _plan(lage, mit_testzeile=True)
    st = _state(lage, beispiel_auftrag=None, beispiel_tests=[])
    ergebnis = gp.beispiel_node(st)
    st.update(ergebnis)
    grund = ergebnis["beispiel_block_grund"]
    assert PLAN_REL in grund and TEST_REL in grund
    assert "Machbarkeits-Prüfung nicht gelaufen" in grund
    assert gp.route_nach_beispiel(st) == gp.END
    assert stubs.calls == []  # kein Unterprozess, kein Bau


def test_beispiel1_beide_pruefer_ausgefallen_haelt_vor_dem_bau(lage, monkeypatch):
    """Gegeben ein Lauf mit Beispiel-Test, wenn beide Prüfer ausfallen (geprüft von 0 von 2),
    dann hält der Lauf vor dem Bau an und nennt, dass die Machbarkeits-Prüfung nicht gelaufen
    ist; Ausfall wird einmal unverändert wiederholt, danach kein Abnahme-Halt."""
    stubs = Stubs(lage, reports=[BEIDE_AUS])
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    assert "Machbarkeits-Prüfung nicht gelaufen" in ergebnis["beispiel_block_grund"]
    assert gp.route_nach_beispiel(st) == gp.END
    assert stubs.arten.count("pruefer") == 2  # ein Lauf + eine Wiederholung
    assert _frage_ohne_beispiel_halt(st)


def test_beispiel1_route_betritt_beispiel_node_nur_mit_beispiel_lauf():
    """Der Weg zum Bau führt bei einem Beispiel-Lauf über `beispiel_node`; ohne Beispiel-Lauf
    bleibt er `build_node` (Routen unverändert)."""
    mit = {"beispiel_lauf": True, "vorfeld_tor_scharf": False}
    ohne = {"beispiel_lauf": False, "vorfeld_tor_scharf": False}
    assert gp.route_nach_plan(mit) == "beispiel_node"
    assert gp.route_nach_plan(ohne) == "build_node"
    assert gp.route_nach_gegencheck({"beispiel_lauf": True}) == "beispiel_node"
    assert gp.route_nach_gegencheck({"beispiel_lauf": False}) == "build_node"
    assert gp.route_nach_gegencheck({}) == "build_node"


def test_beispiel1_erkennung_entwurf_mit_testzeile(lage):
    """Ein Entwurf-Block mit Test-Zeile (oder ein gesetzter --beispiel-auftrag) macht den Lauf
    zum Beispiel-Lauf; ein Block ohne Test-Zeile allein nicht."""
    _plan(lage, mit_testzeile=True)
    assert gp._beispiel_lauf_erkennen(str(lage), [PLAN_REL], None) is True
    _plan(lage, mit_testzeile=False)
    assert gp._beispiel_lauf_erkennen(str(lage), [PLAN_REL], None) is False
    assert gp._beispiel_lauf_erkennen(str(lage), [PLAN_REL], "auftrag.md") is True


# --------------------------------------------------------------------------- #
# Beispiel 2 — „geprüft von 2 von 2“ ohne NO-GO: Abnahme-Halt mit Prüfziffer.
# --------------------------------------------------------------------------- #
def test_beispiel2_zwei_von_zwei_legt_beispiele_mit_pruefziffer_vor(lage, monkeypatch):
    """Gegeben ein Lauf, bei dem die Machbarkeits-Prüfung „geprüft von 2 von 2“ ohne NO-GO
    meldet, wenn die Prüfung endet, dann legt der Graph Hans die Beispiele mit Prüfziffer am
    Antwort-Halt zur Abnahme vor."""
    stubs = Stubs(lage, reports=[GO_GO])
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    assert not ergebnis.get("beispiel_block_grund")
    assert stubs.arten == ["schreiber", "pytest", "pruefer"]  # Form vor Machbarkeit (D6)
    pruefer_argv = stubs.calls[-1][1]
    assert pruefer_argv[pruefer_argv.index("--pruef-art") + 1] == "beispiel"
    assert GUTER_TEST in stubs.pruef_texte[0]            # Prüftext trägt den Test ...
    assert all(b.split(". ", 1)[1] in stubs.pruef_texte[0] for b in BEISPIELE)  # ... und die Beispiele
    assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN
    frage = gp._halt_frage_je_anlass(st)
    assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
    assert "Beispiel-Abnahme" in gp.BEISPIEL_HALT_ANLASS and "WFB-BEISPIELE-01" in gp.BEISPIEL_HALT_ANLASS
    zeile, ziffer = _erwartet(lage)
    assert frage["beispiel_zeilen"] == BEISPIELE
    assert frage["test_zeilen"] == [zeile]
    assert frage["abnahme_ziffer"] == ziffer
    assert ziffer in frage["abnahme_zeile_vorlage"]
    assert frage["geprueft_von"] == 2 and not frage["ausfall_vermerk"]
    assert "go" in frage["frage"] and "zurueck" in frage["frage"]


def test_beispiel2_ein_pruefer_ausgefallen_nennt_geprueft_von_eins(lage, monkeypatch):
    """Fällt ein Prüfer aus, bleibt es bei der Vorlage mit dem Vermerk „geprüft von 1 von 2“
    (Prüfer-Ausfall ist kein Einwand)."""
    stubs = Stubs(lage, reports=[EIN_AUSFALL, EIN_AUSFALL])
    st, _ = _lauf(monkeypatch, lage, stubs)
    frage = gp._halt_frage_je_anlass(st)
    assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
    assert frage["geprueft_von"] == 1 and frage["ausfall_vermerk"]
    assert stubs.arten.count("pruefer") == 2  # eine Wiederholung bei Ausfall (D8)


def test_beispiel2_vorrang_vor_offenen_kontra_angriffen(lage, monkeypatch):
    """Der Beispiel-Anlass geht bei der Frage am Antwort-Halt vor, auch wenn noch alte
    Plan-Gegencheck-Urteile im Faden stehen."""
    st, _ = _lauf(monkeypatch, lage, Stubs(lage), plan_gc_router_urteil=["claude/m1 — Text"])
    assert gp._halt_frage_je_anlass(st)["anlass"] == gp.BEISPIEL_HALT_ANLASS


def test_beispiel2_nur_nacktes_go_fuehrt_zum_bau(lage, monkeypatch):
    """Nur die nackte Antwort `go` führt zum Bau; jede andere Antwort beendet den Lauf benannt
    vor dem Bau."""
    st, _ = _lauf(monkeypatch, lage, Stubs(lage))
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    erg = gp.antwort_halt_node(dict(st))
    assert not erg.get("antwort_halt_grund")
    assert gp.route_nach_antwort_halt({**st, **erg}) == "build_node"
    for antwort in ("go:abc123abc123", "ja", "nein", "go bitte", ""):
        monkeypatch.setattr(gp, "interrupt", lambda frage, a=antwort: a)
        erg = gp.antwort_halt_node(dict(st))
        assert erg["antwort_halt_grund"], antwort
        assert gp.BEISPIEL_HALT_ANLASS in erg["antwort_halt_grund"]
        assert gp.route_nach_antwort_halt({**st, **erg}) == gp.END


# --------------------------------------------------------------------------- #
# Beispiel 3 — konkret begründetes NO-GO: Halt mit Wortlaut; zurueck / go; keine Rundengrenze.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("report", [NOGO_BLOCKER, NOGO_NUR_TEXT], ids=["blocker", "nur-text"])
def test_beispiel3_nogo_haelt_am_antwort_halt_mit_wortlaut(lage, monkeypatch, report):
    """Gegeben ein konkret begründetes NO-GO der Prüfer, wenn die Prüfung endet, dann hält der
    Lauf am Antwort-Halt mit dem ungekürzten Prüfer-Wortlaut (soweit gegencheck ihn liefert);
    er baut nicht und endet nicht."""
    stubs = Stubs(lage, reports=[report])
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    assert not ergebnis.get("beispiel_block_grund")
    assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN
    frage = gp._halt_frage_je_anlass(st)
    assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
    assert any(LANGER_WORTLAUT in zeile for zeile in frage["pruefer_wortlaut"])  # ungekürzt
    assert stubs.arten == ["schreiber", "pytest", "pruefer"]  # kein Bauer, kein zweiter Schreiber


def test_beispiel3_zurueck_schickt_den_test_an_den_test_schreiber(lage, monkeypatch):
    """Die Antwort `zurueck` schickt den Test an den Test-Schreiber zurück: neuer Lauf des
    Test-Schreibers mit dem Original-Auftrag plus dem Einwand wörtlich."""
    stubs = Stubs(lage, reports=[NOGO_BLOCKER, GO_GO])
    st, _ = _lauf(monkeypatch, lage, stubs)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "zurueck")
    erg = gp.antwort_halt_node(dict(st))
    assert not erg.get("antwort_halt_grund")
    st.update(erg)
    assert gp.route_nach_antwort_halt(st) == "beispiel_node"
    st.update(gp.beispiel_node(st))
    assert stubs.arten.count("schreiber") == 2
    original = Path(st["beispiel_auftrag"]).read_text(encoding="utf-8")
    runde = stubs.auftraege[1]
    assert runde.startswith(original.rstrip())
    assert "## Einwand der Prüfung (Runde 1, wörtlich)" in runde
    assert LANGER_WORTLAUT in runde
    assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN  # nach grüner Prüfung wieder Abnahme


def test_beispiel3_nacktes_go_setzt_fort(lage, monkeypatch):
    """Nacktes `go` setzt trotz NO-GO fort (belegte Gegenposition des Sets); der Weg führt zum Bau."""
    st, _ = _lauf(monkeypatch, lage, Stubs(lage, reports=[NOGO_NUR_TEXT]))
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    erg = gp.antwort_halt_node(dict(st))
    assert not erg.get("antwort_halt_grund")
    assert gp.route_nach_antwort_halt({**st, **erg}) == "build_node"


def test_beispiel3_rundenzahl_loest_keinen_halt_aus(lage, monkeypatch):
    """Die Rundenzahl löst keinen Halt aus: auch nach vier Rückwegen bleibt es beim selben
    Abnahme-Halt (kein „Halt (5)“, kein Ende wegen Rundengrenze)."""
    stubs = Stubs(lage, reports=[NOGO_BLOCKER])
    st, _ = _lauf(monkeypatch, lage, stubs)
    for runde in range(1, 5):
        monkeypatch.setattr(gp, "interrupt", lambda frage: "zurueck")
        st.update(gp.antwort_halt_node(dict(st)))
        assert gp.route_nach_antwort_halt(st) == "beispiel_node"
        st.update(gp.beispiel_node(st))
        assert not st.get("beispiel_block_grund"), "Runde %d endete: %s" % (
            runde, st.get("beispiel_block_grund"))
        assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN
        assert gp._halt_frage_je_anlass(st)["anlass"] == gp.BEISPIEL_HALT_ANLASS
        assert "## Einwand der Prüfung (Runde %d, wörtlich)" % runde in stubs.auftraege[-1]
    assert stubs.arten.count("schreiber") == 5


# --------------------------------------------------------------------------- #
# Beispiel 4 — Form-Prüfung vor der Abnahme, dieselbe wie beim Landen.
# --------------------------------------------------------------------------- #
def test_beispiel4_ohne_marke_schwer_wird_vor_der_abnahme_gemeldet(lage, monkeypatch):
    """Gegeben ein Beispiel-Test ohne die geforderte Marke `schwer`, wenn der Lauf die Form
    prüft, dann wird das vor dem Abnahme-Halt gemeldet und der Test nicht zur Abnahme
    vorgelegt (Nachstellung 81-t1341)."""
    stubs = Stubs(lage, schreiber=[TEST_OHNE_MARKE])
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    direkt = testgate_klassen.schwer_befunde(lage, [TEST_REL], None, "kein Messstand")["befunde"]
    assert direkt, "Vorbedingung: die Landung findet die fehlende Marke"
    grund = ergebnis["beispiel_block_grund"]
    assert TEST_REL in grund
    for befund in direkt:
        assert befund["text"] in grund  # derselbe Befund-Text wie beim Landen
    assert gp.route_nach_beispiel(st) == gp.END
    assert "pruefer" not in stubs.arten            # Form vor Machbarkeit: kein Prüfer-Lauf
    assert _frage_ohne_beispiel_halt(st)           # nicht zur Abnahme vorgelegt


def test_beispiel4_skip_ohne_bewusst_grund_wird_gemeldet(lage, monkeypatch):
    """Gegeben ein Beispiel-Test mit Skip ohne `bewusst:`-Grund, wenn der Lauf die Form prüft,
    dann wird das vor dem Abnahme-Halt gemeldet und der Test nicht zur Abnahme vorgelegt."""
    stubs = Stubs(lage, schreiber=[TEST_MIT_SKIP], skips={"test_demo": "kein Grund"})
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    grund = ergebnis["beispiel_block_grund"]
    assert "test_demo" in grund and "bewusst:" in grund and "kein Grund" in grund
    assert gp.route_nach_beispiel(st) == gp.END
    assert "pruefer" not in stubs.arten
    assert _frage_ohne_beispiel_halt(st)
    # derselbe Skip ist beim Landen (CI-Skip-Vergleich, leerer Stand) rot:
    junit = lage / "junit.xml"
    junit.write_text(_junit_xml({"test_demo": "kein Grund"}), encoding="utf-8")
    _, skips = ci_tests_vergessen.lies_junit(junit)
    assert [i for i, g in skips.items() if not g.startswith(ci_tests_vergessen.BEWUSST)]


def test_beispiel4_skip_mit_bewusst_grund_besteht(lage, monkeypatch):
    """Ein Skip mit `bewusst:`-Grund besteht die Form-Prüfung — wie beim Landen — und der Test
    geht zur Abnahme."""
    stubs = Stubs(lage, schreiber=[TEST_MIT_BEWUSST_SKIP],
                  skips={"test_demo": "bewusst: nur unter Windows"})
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    assert not ergebnis.get("beispiel_block_grund")
    assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN
    junit = lage / "junit.xml"
    junit.write_text(_junit_xml({"test_demo": "bewusst: nur unter Windows"}), encoding="utf-8")
    _, skips = ci_tests_vergessen.lies_junit(junit)
    assert all(g.startswith(ci_tests_vergessen.BEWUSST) for g in skips.values())


def test_beispiel4_bestandene_form_pruefung_besteht_auch_beim_landen(lage, monkeypatch):
    """Ein Test, der die Prüfung vor der Abnahme besteht, besteht dieselbe Prüfung beim Landen
    (`testgate_klassen.schwer_befunde`) unverändert."""
    stubs = Stubs(lage, schreiber=[GUTER_TEST])
    st, ergebnis = _lauf(monkeypatch, lage, stubs)
    assert not ergebnis.get("beispiel_block_grund")
    assert gp.route_nach_beispiel(st) == gp.ANTWORT_HALT_KNOTEN
    assert testgate_klassen.schwer_befunde(
        lage, [TEST_REL], None, "kein Messstand")["befunde"] == []


# --------------------------------------------------------------------------- #
# Graph-Integration: der echt zusammengesetzte Graph (`build_graph`), Einstieg hinter dem
# Plan-Gegencheck (`update_state(..., as_node="gegencheck_node")` bzw. `"plan_node"`, danach `invoke(None, ...)`),
# echter Halte-Aufruf mit Checkpointer (Sqlite in tmp_path). Nur `build_node` ist durch einen
# Wächter ersetzt, der eine Ausnahme wirft: der Bau wird nie wirklich gestartet. Rot bleibt
# jeder Test, wenn `beispiel_node`, seine Kanten (von `gegencheck_node`, von `plan_node` und zum
# `antwort_halt_node`) oder die Routen im Graphen fehlen.
# --------------------------------------------------------------------------- #
class BauErreicht(Exception):
    """`build_node` wurde betreten."""


def _graph(lage, monkeypatch, stubs, *, mit_testzeile=False, einstieg="gegencheck_node", **over):
    monkeypatch.setattr(gp.subprocess, "run", stubs)

    def bau(state):
        stubs.calls.append(("bau", []))
        raise BauErreicht()

    monkeypatch.setattr(gp, "build_node", bau)
    _plan(lage, mit_testzeile=mit_testzeile)
    graph = gp.build_graph(str(lage / "plan" / "_runtime" / "cp.sqlite"))
    cfg = {"configurable": {"thread_id": "beispiel-kette"}}
    graph.update_state(cfg, _state(lage, **over), as_node=einstieg)
    return graph, cfg


def _halt_frage(graph, cfg):
    """Die Frage, an der der Graph wartet (None, wenn er nicht wartet)."""
    zustand = graph.get_state(cfg)
    fragen = [i.value for t in zustand.tasks for i in t.interrupts]
    return fragen[0] if fragen else None


def test_graph_beispiel1_lauf_endet_vor_dem_bau_und_nennt_es(lage, monkeypatch):
    """Beispiel 1 im echten Graphen: der Lauf erreicht die Beispiel-Station, endet vor
    `build_node` und nennt, dass die Machbarkeits-Prüfung nicht gelaufen ist."""
    stubs = Stubs(lage)
    graph, cfg = _graph(lage, monkeypatch, stubs, mit_testzeile=True,
                        beispiel_auftrag=None, beispiel_tests=[])
    graph.invoke(None, cfg)
    zustand = graph.get_state(cfg)
    assert zustand.next == ()
    assert "bau" not in stubs.arten
    assert "Machbarkeits-Prüfung nicht gelaufen" in zustand.values["beispiel_block_grund"]


def test_graph_beispiel1_einstieg_ueber_plan_node(lage, monkeypatch):
    """Beispiel 1 im echten Graphen, Weg ohne Plan-Gegencheck (Einstieg nach `plan_node`, Vorfeld
    aus): die Kante `plan_node` -> `beispiel_node` besteht; der Lauf endet vor dem Bau."""
    stubs = Stubs(lage)
    graph, cfg = _graph(lage, monkeypatch, stubs, mit_testzeile=True, einstieg="plan_node",
                        beispiel_auftrag=None, beispiel_tests=[])
    graph.invoke(None, cfg)
    assert "bau" not in stubs.arten
    assert "Machbarkeits-Prüfung nicht gelaufen" in graph.get_state(cfg).values["beispiel_block_grund"]


def test_graph_beispiel1_beide_pruefer_aus_endet_vor_dem_bau(lage, monkeypatch):
    """Beispiel 1 im echten Graphen, Fall beide Prüfer ausgefallen: Ende vor dem Bau, kein Halt."""
    stubs = Stubs(lage, reports=[BEIDE_AUS])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    zustand = graph.get_state(cfg)
    assert zustand.next == () and _halt_frage(graph, cfg) is None
    assert "bau" not in stubs.arten
    assert "Machbarkeits-Prüfung nicht gelaufen" in zustand.values["beispiel_block_grund"]


def test_graph_beispiel2_halt_mit_pruefziffer_und_nur_go_baut(lage, monkeypatch):
    """Beispiel 2 im echten Graphen: der Graph wartet am `antwort_halt_node` mit den Beispielen
    und der Prüfziffer; `go` führt zu `build_node`."""
    stubs = Stubs(lage, reports=[GO_GO])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    assert graph.get_state(cfg).next == ("antwort_halt_node",)
    assert "bau" not in stubs.arten
    frage = _halt_frage(graph, cfg)
    zeile, ziffer = _erwartet(lage)
    assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
    assert frage["abnahme_ziffer"] == ziffer and frage["test_zeilen"] == [zeile]
    assert frage["beispiel_zeilen"] == BEISPIELE and frage["geprueft_von"] == 2
    with pytest.raises(BauErreicht):
        graph.invoke(Command(resume="go"), cfg)
    assert stubs.arten[-1] == "bau"


def test_graph_beispiel2_andere_antwort_beendet_vor_dem_bau(lage, monkeypatch):
    """Beispiel 2 im echten Graphen: jede andere Antwort als `go` beendet den Lauf vor dem Bau."""
    stubs = Stubs(lage, reports=[GO_GO])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    graph.invoke(Command(resume="nein"), cfg)
    assert graph.get_state(cfg).next == ()
    assert "bau" not in stubs.arten
    assert gp.BEISPIEL_HALT_ANLASS in graph.get_state(cfg).values["antwort_halt_grund"]


def test_graph_beispiel3_nogo_haelt_zurueck_fuehrt_zur_station_go_baut(lage, monkeypatch):
    """Beispiel 3 im echten Graphen: NO-GO hält am Antwort-Halt mit dem ungekürzten Wortlaut;
    `zurueck` führt zurück zum Test-Schreiber (zweiter Lauf, Einwand wörtlich im Auftrag) und
    wieder an den Halt; `go` führt zu `build_node`."""
    stubs = Stubs(lage, reports=[NOGO_BLOCKER, GO_GO])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    assert graph.get_state(cfg).next == ("antwort_halt_node",)
    frage = _halt_frage(graph, cfg)
    assert any(LANGER_WORTLAUT in z for z in frage["pruefer_wortlaut"])
    assert stubs.arten.count("schreiber") == 1 and "bau" not in stubs.arten
    graph.invoke(Command(resume="zurueck"), cfg)
    assert stubs.arten.count("schreiber") == 2
    assert LANGER_WORTLAUT in stubs.auftraege[1]
    assert graph.get_state(cfg).next == ("antwort_halt_node",)
    assert _halt_frage(graph, cfg)["anlass"] == gp.BEISPIEL_HALT_ANLASS
    with pytest.raises(BauErreicht):
        graph.invoke(Command(resume="go"), cfg)


def test_graph_beispiel3_nacktes_go_setzt_trotz_nogo_fort(lage, monkeypatch):
    """Beispiel 3 im echten Graphen: nacktes `go` setzt trotz NO-GO fort (zum Bau)."""
    stubs = Stubs(lage, reports=[NOGO_NUR_TEXT])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    assert graph.get_state(cfg).next == ("antwort_halt_node",)
    with pytest.raises(BauErreicht):
        graph.invoke(Command(resume="go"), cfg)


def test_graph_beispiel4_formbefund_endet_vor_dem_halt(lage, monkeypatch):
    """Beispiel 4 im echten Graphen: ein Test ohne Marke `schwer` erreicht nie den Abnahme-Halt
    und nie den Bau."""
    stubs = Stubs(lage, schreiber=[TEST_OHNE_MARKE])
    graph, cfg = _graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    assert graph.get_state(cfg).next == () and _halt_frage(graph, cfg) is None
    assert "bau" not in stubs.arten and "pruefer" not in stubs.arten


def test_test_schreiber_hat_ein_eigenes_rollen_etikett():
    """Der Test-Schreiber läuft unter dem Etikett `test-schreiber` (D3)."""
    import cli_adapter
    assert "test-schreiber" in cli_adapter.TRACE_LAUF_ROLLEN
