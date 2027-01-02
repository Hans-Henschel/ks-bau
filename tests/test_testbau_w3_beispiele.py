"""SYS-TESTBAU-01 Welle 3 (W-TESTBAU-PERF-1) - die abgenommenen Beispiele als Tests.

Quelle: Bauplan `BAUPLAN_SYS-TESTBAU-01.md`, Block
"Beispiele zur Abnahme" Welle 3 (Hans 2026-10-24, "1"): Beispiele 1-3 und 7-10.
Die Beispiele 4-6 (E1, bedingt) sind noch Entwurf und haben hier keinen Test.
Geschrieben VOR dem Bau; der Bauer aendert diese Datei nicht (Hans' neue
Abnahme waere sonst noetig, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`).

Erwartung vor dem Bau (Stand dieser Datei):
  rot   Beispiel 1  (Anlass-Test startet noch fuenfmal `cli_adapter.py run --cli claude`)
  rot   Beispiel 2  (die Gegenprobe beisst erst, wenn der Test im Prozess prueft)
  gruen Beispiel 3  (die zwei Exit-2-Huellen-Tests laufen heute schon echt)
  rot   Beispiel 7  (jeder Test baut seine Welt neu: `git init --bare` und `push` im setup)
  rot   Beispiel 8  (es gibt noch keine Vorlage, die geprueft werden koennte)
  rot   Beispiel 9  (E4a-Bericht liegt noch nicht vor)
  gruen Beispiel 10 (Ventil-Dateien unveraendert; muss auch nach dem Bau gruen bleiben)

Aufbau: Die Beispiele 1, 2, 3, 7, 8 fahren ein Kind-pytest (eigener Prozess, `-p no:xdist`,
Zeitgrenze, keine Eingabe) mit einem kleinen Zaehl-Plugin. Das Plugin zeichnet jeden
Prozessstart (`subprocess.Popen`) samt Phase (setup/call/teardown) des laufenden Tests auf
(Muster Prozess-Zaehler, QB 4.6). Zwei Test-Doubles nur an der Systemgrenze (V4):
  * `KS_W3_KEIN_CLAUDE=1`: ein Start von `cli_adapter.py run ... --anlass <erlaubter Wert>` wird
    NACH dem Aufzeichnen durch einen sofort endenden Platzhalter ersetzt - kein Netz, kein
    echter Claude-Anruf (der heutige Anlass-Test wuerde fuenfmal echt anrufen).
  * `KS_W3_ABWEISEN=<wert>`: die Eingabe-Pruefung (`argparse.parse_args`) im Kind-Prozess weist
    genau diesen Wert ab (Beispiel 2); das Produkt bleibt unveraendert.

Annahmen fuer den Bauer (siehe Bericht): Beispiel 8 nutzt die Fixture `welt` aus
`tests/test_schlank_w2b.py` (also was immer der Bau dort als Weg zur Vorlage-Welt einrichtet);
Beispiel 9 sucht den E4a-Bericht unter `_runtime/` mit "TESTBAU-PERF" und "e4a" im Namen.

Richtlinie `regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md`: kein Netz, jeder Kindprozess mit `timeout`, `stdin` nie das
Terminal, Wegwerf-Orte nur ueber `tmp_path`/`tmp_path_factory` (H5/H6); gewartet wird nie per
`sleep` (H2).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TESTS = Path(__file__).resolve().parent
WELLE_ID = "W-TESTBAU-PERF-1"
KIND_ZEITGRENZE_S = 900   # Wert: grosszuegiger Deckel je Kind-Lauf; Quelle: Welt-Familie
#                           braucht heute bis ~47 s je Test (QB 4.6), sieben Tests < 6 min;
#                           Folge: ein haengendes Kind endet nach 15 min rot, nicht nie.

ANLASS_TEST = ("tests/test_s1c_anlass.py::TestGeschlosseneMenge::"
               "test_jeder_erlaubte_wert_kommt_durch_den_parser")
HUELLEN_TESTS = (
    "tests/test_s1c_anlass.py::TestGeschlosseneMenge::test_fremdwert_endet_mit_exit_2",
    "tests/test_s1c_anlass.py::TestGeschlosseneMenge::test_die_meldung_nennt_den_wert",
)
# Zwei Tests aus jeder der vier `welt_aufbauen`-Dateien (jeweils die billigsten mit Fixture
# `welt`); die Schalter-Datei mit einem Test. Reihenfolge = Ausfuehrungsreihenfolge im Kind.
# Zwei Eintraege entfernt (W-ABBAU-4B #1003, Hans-Abnahme 2026-11-04): sie testen
# den lokalen Schreibweg von welle_merge (Liste C); die erwartete Zahl gruener Tests sinkt damit von 6 auf 4.
# Beispiel 7: drei Test-IDs ersetzt (geloescht mit W-ABBAU-4C, #898), Hans 2026-11-04.
WELT_TESTS = (
    "tests/test_schlank_w2_landung.py::test_beispiel_11_nachzug_nach_fremdem_merge_bricht_bei_dirty_ab",
    "tests/test_schlank_w2b.py::test_doppelpr_fall5_verschiedene_zweige_warten_nicht_aufeinander",
    "tests/test_schlank_w2b.py::test_doppelpr_fall6_zweig_mit_schraegstrich_gueltige_datei_im_common_dir",
    # W-ABBAU-4D (#1004): der fruehere Claim-Fall der Datei ist geloescht; ein Welt-Test derselben Datei.
    "tests/test_schlank_w2c.py::test_g_nicht_erhaeltlich_nach_gruenem_gate_blockt_ohne_merge",
)
VENTIL_DATEIEN = (
    ".github/workflows/ks-tests-pc.yml",
    "scripts/testgate.py",
    "pytest.ini",
    "scripts/testgate_ausnahmen.txt",
    "regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md",
)

# --------------------------------------------------------------------------- #
# Zaehl-Plugin fuer das Kind-pytest
# --------------------------------------------------------------------------- #

_PLUGIN = r'''
import json
import os
import subprocess
import sys

import pytest

_LOG = os.environ["KS_W3_ZAEHLER_LOG"]
_KEIN_CLAUDE = os.environ.get("KS_W3_KEIN_CLAUDE") == "1"
_ABWEISEN = os.environ.get("KS_W3_ABWEISEN", "")
_ERLAUBT = ("bau", "pruefung", "panel", "abnahme", "smoke")
_zustand = {"nodeid": None, "phase": None}


def _schreibe(satz):
    with open(_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(satz) + "\n")


def _paar(argv, schalter):
    for i, teil in enumerate(argv):
        if teil == schalter and i + 1 < len(argv):
            return argv[i + 1]
    return None


_orig_init = subprocess.Popen.__init__


def _init(self, args, *a, **k):
    if isinstance(args, (list, tuple)):
        argv = [str(x) for x in args]
    else:
        argv = [str(args)]
    _schreibe({"art": "start", "nodeid": _zustand["nodeid"],
               "phase": _zustand["phase"], "argv": argv})
    if (_KEIN_CLAUDE and any(x.replace("\\", "/").endswith("cli_adapter.py") for x in argv)
            and "run" in argv and _paar(argv, "--anlass") in _ERLAUBT):
        args = [sys.executable, "-c", "import sys; sys.exit(1)"]
    _orig_init(self, args, *a, **k)


subprocess.Popen.__init__ = _init

if _ABWEISEN:
    import argparse
    _orig_parse = argparse.ArgumentParser.parse_args

    def _parse(self, args=None, namespace=None):
        ns = _orig_parse(self, args, namespace)
        if getattr(ns, "anlass", None) == _ABWEISEN:
            self.error("argument --anlass: invalid choice: %r" % _ABWEISEN)
        return ns

    argparse.ArgumentParser.parse_args = _parse


def _phase(name):
    @pytest.hookimpl(hookwrapper=True)
    def hook(item):
        _zustand["nodeid"] = item.nodeid
        _zustand["phase"] = name
        yield
        _zustand["phase"] = None
    return hook


pytest_runtest_setup = _phase("setup")
pytest_runtest_call = _phase("call")
pytest_runtest_teardown = _phase("teardown")


def pytest_runtest_logreport(report):
    _schreibe({"art": "bericht", "nodeid": report.nodeid, "when": report.when,
               "outcome": report.outcome, "dauer": report.duration})
'''


@pytest.fixture(scope="module")
def plugin_ordner(tmp_path_factory):
    ordner = tmp_path_factory.mktemp("w3_plugin")
    (ordner / "w3_zaehler.py").write_text(_PLUGIN, encoding="utf-8")
    return ordner


def _wegraeumen(pfad: Path) -> None:
    def _schreibbar(funk, ziel, _info):
        os.chmod(ziel, stat.S_IWRITE)    # Git legt Objekte schreibgeschuetzt an
        funk(ziel)
    shutil.rmtree(pfad, onerror=_schreibbar)


def _kind_pytest(plugin_ordner: Path, tmp_path: Path, ziele, *, name, extra_env=None,
                 basetemp=None, plugins=("w3_zaehler",), extra_pfade=(), ini=None):
    """Fahre ein Kind-pytest; liefere (returncode, ausgabe_text, log_saetze)."""
    log = tmp_path / f"{name}.jsonl"
    ausgabe = tmp_path / f"{name}.out"
    env = dict(os.environ)
    env["KS_W3_ZAEHLER_LOG"] = str(log)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(plugin_ordner), *map(str, extra_pfade), env.get("PYTHONPATH", "")])
    env.update(extra_env or {})
    befehl = [sys.executable, "-m", "pytest", *map(str, ziele),
              "-p", "no:cacheprovider", "-p", "no:timeout", "-p", "no:xdist", "-q"]
    for p in plugins:
        befehl += ["-p", p]
    if ini is not None:    # eigene Wurzel: sonst durchsucht pytest das ganze Temp-Verzeichnis
        befehl += ["--rootdir", str(ini.parent), "-c", str(ini)]
    if basetemp is not None:
        befehl += ["--basetemp", str(basetemp)]
    with open(ausgabe, "wb") as fh:    # Datei statt Rohr: ein Enkel haelt kein Rohr fest
        proc = subprocess.run(befehl, cwd=str(ROOT if ini is None else ini.parent), env=env, stdin=subprocess.DEVNULL,
                              stdout=fh, stderr=subprocess.STDOUT,
                              timeout=KIND_ZEITGRENZE_S)
    text = ausgabe.read_text(encoding="utf-8", errors="replace")
    saetze = []
    if log.exists():
        for zeile in log.read_text(encoding="utf-8").splitlines():
            if zeile.strip():
                saetze.append(json.loads(zeile))
    return proc.returncode, text, saetze


def _ist_claude_start(argv) -> bool:
    if not any(a.replace("\\", "/").endswith("cli_adapter.py") for a in argv):
        return False
    if "run" not in argv or "--cli" not in argv:
        return False
    i = argv.index("--cli")
    return i + 1 < len(argv) and argv[i + 1] == "claude"


def _ist_git(argv) -> bool:
    return bool(argv) and Path(argv[0]).name.lower() in ("git", "git.exe")


def _ende(text: str, n: int = 2500) -> str:
    return text[-n:]


# --------------------------------------------------------------------------- #
# Git-Hilfen fuer Beispiel 3 und 10 (Vergleich mit dem Claim-Stand)
# --------------------------------------------------------------------------- #

def _git_out(*args) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                       timeout=120)
    if r.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def _claim_basis_sha(nur_waehrend_welle: bool = False) -> str:
    """Claim-Basis der Welle: der Abzweigpunkt von `main` (W-ABBAU-11: die Sperrtafel mit dem
    gespeicherten `claim_base_sha` gibt es nicht mehr). Kein Stand findbar -> Skip mit Grund (laut).
    `nur_waehrend_welle=True` (Vergleiche "unveraendert gegen Claim-Stand"): Skip, weil spaetere
    fremde Aenderungen sonst dauerhaft rot machen."""
    if nur_waehrend_welle:
        pytest.skip("Welle-3-Vergleich nur waehrend der Welle %s (nach der Landung "
                    "sind fremde Aenderungen kein Fehler dieses Pakets)" % WELLE_ID)
    for ref in ("origin/main", "main"):
        try:
            return _git_out("merge-base", "HEAD", ref).strip()
        except RuntimeError:
            continue
    pytest.skip("kein Claim-Basis-Stand findbar (weder gespeicherter Stand noch main)")


def _geaenderte_dateien(basis: str) -> set:
    """Tracked-Aenderungen (Arbeitsbaum gegen Basis) plus neue, nicht ignorierte Dateien."""
    geaendert = set(_git_out("diff", "--name-only", basis).splitlines())
    geaendert |= set(_git_out("ls-files", "--others", "--exclude-standard").splitlines())
    return {g.replace("\\", "/") for g in geaendert if g.strip()}


# --------------------------------------------------------------------------- #
# E2 - Beispiele 1-3
# --------------------------------------------------------------------------- #

def test_beispiel_1_anlass_test_startet_keinen_claude_prozess(plugin_ordner, tmp_path):
    """Beispiel 1: der Test allein ist gruen und startet keinen `cli_adapter.py run --cli claude`."""
    rc, text, saetze = _kind_pytest(
        plugin_ordner, tmp_path, [ANLASS_TEST], name="b1",
        extra_env={"KS_W3_KEIN_CLAUDE": "1"})
    starts = [s["argv"] for s in saetze if s["art"] == "start" and _ist_claude_start(s["argv"])]
    dauer = sum(s["dauer"] for s in saetze
                if s["art"] == "bericht" and s["when"] == "call")
    print("Beispiel 1: Claude-Starts=%d, Dauer call=%.2f s (vorher allein 35,8 s, QB 4.7)"
          % (len(starts), dauer))
    assert rc == 0 and " passed" in text, "der Anlass-Test ist nicht gruen:\n" + _ende(text)
    assert not starts, ("der Anlass-Test startet noch %d Mal `cli_adapter.py run --cli claude`: %r"
                        % (len(starts), starts[:2]))


def test_beispiel_2_gegenprobe_beisst_und_nennt_den_wert(plugin_ordner, tmp_path):
    """Beispiel 2: weist die Eingabe-Pruefung einen der fuenf Werte ab, ist der Test rot und
    nennt den abgewiesenen Wert (nur bei Pruefung im Prozess moeglich - die Attrappe wirkt
    nicht in einem Kindprozess)."""
    abgewiesen = "smoke"
    rc, text, _saetze = _kind_pytest(
        plugin_ordner, tmp_path, [ANLASS_TEST], name="b2",
        extra_env={"KS_W3_KEIN_CLAUDE": "1", "KS_W3_ABWEISEN": abgewiesen})
    assert rc == 1 and " failed" in text, (
        "der Test haette rot werden muessen (Exit 1, 'failed'), war aber Exit %s:\n%s"
        % (rc, _ende(text)))
    assert abgewiesen in text, ("die Meldung nennt den abgewiesenen Wert %r nicht:\n%s"
                                % (abgewiesen, _ende(text)))


def test_beispiel_3_die_huelle_bleibt_echt(plugin_ordner, tmp_path):
    """Beispiel 3: die zwei Exit-2-Tests starten den echten Programmstart, sind gruen, nennen den
    Wert; `scripts/cli_adapter.py` ist gegen den Claim-Stand unveraendert."""
    rc, text, saetze = _kind_pytest(
        plugin_ordner, tmp_path, list(HUELLEN_TESTS), name="b3")
    assert rc == 0 and "2 passed" in text, "die Huellen-Tests sind nicht gruen:\n" + _ende(text)
    for nodeid in HUELLEN_TESTS:
        echte = [s["argv"] for s in saetze
                 if s["art"] == "start" and s["nodeid"] == nodeid
                 and any(a.replace("\\", "/").endswith("cli_adapter.py") for a in s["argv"])
                 and "quatsch" in s["argv"]]
        assert echte, ("%s startet keinen echten `cli_adapter.py`-Prozess mehr" % nodeid)
    basis = _claim_basis_sha(nur_waehrend_welle=True)
    assert "scripts/cli_adapter.py" not in _geaenderte_dateien(basis), (
        "scripts/cli_adapter.py wurde geaendert (Claim-Basis %s)" % basis[:9])


# --------------------------------------------------------------------------- #
# E3 - Beispiele 7-8
# --------------------------------------------------------------------------- #

def _genehmigter_temp(tmp_path) -> Path:
    """Die Testwelt braucht nur den pytest-Wegwerf-Ort, kein Profil."""
    return tmp_path


def test_beispiel_7_welt_wird_nicht_je_test_neu_gebaut(plugin_ordner, tmp_path):
    """Beispiel 7: Vorlage-Welt hoechstens einmal je Test-Prozess; im setup jedes weiteren Tests
    hoechstens 2 `git`-Starts, kein `push`, kein `init --bare`; gleiche Zahl gruener Tests."""
    basis = Path(tempfile.mkdtemp(prefix="w3_b7_", dir=str(_genehmigter_temp(tmp_path))))
    try:
        rc, text, saetze = _kind_pytest(
            plugin_ordner, tmp_path, list(WELT_TESTS), name="b7", basetemp=basis / "bt",
            extra_pfade=(TESTS, SCRIPTS))
    finally:
        _wegraeumen(basis)
    gruen = [s for s in saetze if s["art"] == "bericht" and s["when"] == "call"
             and s["outcome"] == "passed"]
    assert rc == 0 and len(gruen) == len(WELT_TESTS), (
        "erwartet %d gruene Tests, Exit %s, gruen %d:\n%s"
        % (len(WELT_TESTS), rc, len(gruen), _ende(text)))
    reihenfolge = []
    for s in saetze:
        if s["art"] == "bericht" and s["when"] == "setup" and s["nodeid"] not in reihenfolge:
            reihenfolge.append(s["nodeid"])
    setup_git = {n: [s["argv"] for s in saetze if s["art"] == "start" and s["phase"] == "setup"
                     and s["nodeid"] == n and _ist_git(s["argv"])] for n in reihenfolge}
    setup_dauer = {s["nodeid"]: s["dauer"] for s in saetze
                   if s["art"] == "bericht" and s["when"] == "setup"}
    for n in reihenfolge:
        print("Beispiel 7: %-95s setup-git-Starts=%3d setup=%.2f s"
              % (n.split("::", 1)[0][-30:] + "::" + n.split("::")[-1][:60],
                 len(setup_git[n]), setup_dauer.get(n, 0.0)))

    def _bare(argv):
        return "init" in argv and "--bare" in argv

    vorlagen = sum(1 for n in reihenfolge for a in setup_git[n] if _bare(a))
    assert vorlagen <= 1, ("die Vorlage-Welt wurde %d Mal gebaut (`git init --bare` im setup), "
                           "erlaubt ist hoechstens einmal je Prozess" % vorlagen)
    for n in reihenfolge[1:]:
        git = setup_git[n]
        assert len(git) <= 2, ("%s: %d git-Starts im setup (erlaubt: 2: Kopierschritt): %r"
                               % (n, len(git), [a[1:4] for a in git][:6]))
        assert not any("push" in a for a in git), "%s: `git push` im setup" % n
        assert not any(_bare(a) for a in git), "%s: `git init --bare` im setup" % n


_PROBE = r'''
"""Wegwerf-Probe fuer Beispiel 8 (vom Test geschrieben, laeuft nur im Kind-Prozess)."""
import hashlib
import os

import pytest

from test_schlank_w2_landung import _git
from test_schlank_w2b import welt  # noqa: F401  (die echte Familien-Fixture)

_STAND = {}


def _pruefsumme(ordner):
    h = hashlib.sha256()
    for wurzel, unter, dateien in os.walk(ordner):
        unter.sort()
        for datei in sorted(dateien):
            voll = os.path.join(wurzel, datei)
            h.update(os.path.relpath(voll, ordner).replace("\\", "/").encode("utf-8"))
            with open(voll, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


def _vorlage_ordner(basetemp, eigener):
    return sorted(p for p in basetemp.iterdir() if p.is_dir() and not p.is_symlink() and p != eigener)


def test_a_aendert_seine_welt(welt, tmp_path, tmp_path_factory):
    basetemp = tmp_path_factory.getbasetemp()
    vorlagen = _vorlage_ordner(basetemp, tmp_path)
    assert vorlagen, "keine Vorlage neben den Test-Ordnern gefunden (Basis %s)" % basetemp
    _STAND["namen"] = [p.name for p in vorlagen]
    _STAND["vorher"] = {p.name: _pruefsumme(p) for p in vorlagen}
    _STAND["a_ordner"] = tmp_path.name
    _git(welt.haupt, "checkout", "-b", "probe-zweig")
    (welt.haupt / "probe.txt").write_text("nur in A\n", encoding="utf-8")
    _git(welt.haupt, "add", "probe.txt")
    _git(welt.haupt, "commit", "-m", "probe-aenderung")


def test_b_sieht_nichts_davon(welt, tmp_path, tmp_path_factory):
    haupt = welt.haupt
    assert not (haupt / "probe.txt").exists(), "B sieht probe.txt aus Test A"
    assert "probe-zweig" not in _git(haupt, "branch", "--list", "probe-zweig")
    assert "probe-aenderung" not in _git(haupt, "log", "--all", "--format=%s")
    basetemp = tmp_path_factory.getbasetemp()
    assert "namen" in _STAND, "Test A hat keine Vorlage festgehalten (siehe dessen Fehler)"
    nachher = {n: _pruefsumme(basetemp / n) for n in _STAND["namen"]}
    assert nachher == _STAND["vorher"], "die Vorlage hat jetzt eine andere Pruefsumme"
'''


def test_beispiel_8_tests_bleiben_getrennt(plugin_ordner, tmp_path):
    """Beispiel 8: zwei Tests der Familie in einem Prozess, der erste aendert seine Welt (Commit,
    Zweig); der zweite sieht nichts davon, und die Vorlage hat nach dem Lauf dieselbe Pruefsumme."""
    probe_ordner = tmp_path / "probe"
    probe_ordner.mkdir()
    probe = probe_ordner / "test_w3_probe_trennung.py"
    probe.write_text(_PROBE, encoding="utf-8")
    ini = probe_ordner / "pytest.ini"
    ini.write_text("[pytest]" + chr(10), encoding="utf-8")
    basis = Path(tempfile.mkdtemp(prefix="w3_b8_", dir=str(_genehmigter_temp(tmp_path))))
    try:
        rc, text, _s = _kind_pytest(
            plugin_ordner, tmp_path, [probe], name="b8", basetemp=basis / "bt",
            plugins=("w3_zaehler", "conftest"), extra_pfade=(TESTS, SCRIPTS), ini=ini)
    finally:
        _wegraeumen(basis)
    assert rc == 0 and "2 passed" in text, ("Trennungs-Probe nicht gruen (Exit %s):\n%s"
                                            % (rc, _ende(text, 3500)))


# --------------------------------------------------------------------------- #
# E4a - Beispiel 9
# --------------------------------------------------------------------------- #

def test_beispiel_9_messbericht_liegt_vor(tmp_path):
    """Beispiel 9: Bericht mit (a) Vorher-Werten der sechs Ziel-Dateien aus `--durations=0` und
    (b) Kleinst-Messungen Programmstart, `git init`, Vorlage kopieren je Kandidaten-Weg
    (100 Wiederholungen, Median) samt gewaehltem Kopierweg."""
    _claim_basis_sha(nur_waehrend_welle=True)    # Bericht liegt in _runtime/ (gitignoriert)
    kandidaten = [p for p in (ROOT / "_runtime").glob("*.md")
                  if "testbau-perf" in p.name.lower() and "e4a" in p.name.lower()]
    assert kandidaten, ("kein E4a-Bericht unter _runtime/ (Name mit 'TESTBAU-PERF' und "
                        "'e4a', z. B. W-TESTBAU-PERF-1_e4a_bericht.md)")
    bericht = max(kandidaten, key=lambda p: p.stat().st_mtime)
    text = bericht.read_text(encoding="utf-8", errors="replace")
    flach = text.lower()
    ziel_dateien = ("test_graph_lauf_ueberlebt_beispiele.py", "test_s1c_anlass.py",
                    "test_schlank_w2_landung.py", "test_schlank_w2b.py",
                    "test_schlank_w2c.py", "test_testgate_schalter_stufen.py")
    fehlt = [d for d in ziel_dateien if d not in text]
    assert not fehlt, "Vorher-Werte fehlen fuer: %s (%s)" % (fehlt, bericht.name)
    assert "--durations=0" in text, "Bericht nennt die Messung `--durations=0` nicht"
    for muss in ("programmstart", "git init", "median", "100"):
        assert muss in flach, "Kleinst-Messung unvollstaendig: '%s' fehlt (%s)" % (muss, bericht.name)
    for weg, stichworte in (("Ordner-Kopie", ("ordner-kopie", "ordnerkopie", "kopie samt")),
                            ("git clone --local", ("clone --local", "clone")),
                            ("git init --template", ("--template", "template"))):
        assert any(s in flach for s in stichworte), "Kandidaten-Weg '%s' fehlt im Bericht" % weg
    assert re.search(r"gew(ä|ae)hlt\w*\s+kopierweg|kopierweg\s*[:=(]|gew(ä|ae)hlter\s+(kopier)?weg",
                     flach), "der gewaehlte Kopierweg ist nicht benannt"
    # Zahlen: mindestens sechs Sekundenwerte (je Ziel-Datei einer) im Bericht
    assert len(re.findall(r"\d+(?:[.,]\d+)?\s*s\b", flach)) >= 6, (
        "Bericht traegt keine Sekundenwerte (Vorher-Werte je Datei)")


# --------------------------------------------------------------------------- #
# Paket - Beispiel 10
# --------------------------------------------------------------------------- #

def test_beispiel_10_kein_ventil(tmp_path):
    """Beispiel 10: gegen den Claim-Stand sind die fuenf Ventil-Dateien unveraendert, und das
    Paket fuehrt kein `--reruns`, keinen `flaky`-Marker, keine Quarantaene-Liste ein."""
    basis = _claim_basis_sha(nur_waehrend_welle=True)
    geaendert = _geaenderte_dateien(basis)
    beruehrt = sorted(set(VENTIL_DATEIEN) & geaendert)
    assert not beruehrt, "Ventil-Dateien gegen Claim-Basis %s geaendert: %s" % (basis[:9], beruehrt)
    quarantaene = sorted(g for g in geaendert if "quarant" in g.lower())
    assert not quarantaene, "neue Quarantaene-Datei(en): %s" % quarantaene
    eigene = "tests/test_testbau_w3_beispiele.py"
    code = sorted(g for g in geaendert
                  if g != eigene and not g.startswith(("docs/", "plan/", "regeln/"))
                  and g.endswith((".py", ".ini", ".cfg", ".toml", ".yml", ".yaml", ".txt")))
    muster = re.compile(r"--reruns|rerunfailures|mark\.flaky|\bflaky_test\b", re.IGNORECASE)
    treffer = []
    for datei in code:
        pfad = ROOT / datei
        if not pfad.is_file():
            continue    # geloescht: kein hinzugefuegter Text
        try:
            inhalt = pfad.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        alt = ""
        try:
            alt = _git_out("show", "%s:%s" % (basis, datei))
        except RuntimeError:
            pass        # neue Datei
        alte_zeilen = set(alt.splitlines())
        for zeile in inhalt.splitlines():
            if zeile not in alte_zeilen and muster.search(zeile):
                treffer.append("%s: %s" % (datei, zeile.strip()[:120]))
    assert not treffer, "Ventil-Muster im Paket: %s" % treffer


# =========================================================================== #
# T3 (W-TESTBAU-T3-BAU-1) - Beispiele 11-14, Hans 2026-10-25
# Quelle: Bauplan, Karte T3. Geschrieben VOR dem Bau; der Bauer aendert diese Datei nicht.
# Erwartung vor T3-1: rot 11 (3 Dateien), 12, 13 (Zeile), 14 (Vorrichtung);
# gruen 13 (Zahl gruener Tests, gettempdir), 14 (Ventil-Dateien).
# =========================================================================== #

T3_WELLE_ID = "W-TESTBAU-T3-BAU-1"
T3_PRAEFIXE = ("docpush_", "brief_pf_", "beispiele_", "build_", "mw_", "ba1",
               "wahl_bericht_", "hygC", "hc", "ks_c22_", "reno_" "claim_anker_")
# (Datei, ein billiger Test der Datei, der ein Wegwerf-Verzeichnis anlegt, gruene Tests im
#  Messlauf 25.10. laut Bauplan Karte T3 "Ist-Grounding": Quelle der Zahl; Folge: weicht die
#  Zahl nach T3 ab, wurde ein Test verloren oder rot -> Beispiel 13 rot)
T3_DATEIEN = (
    ("tests/test_brief_preflight.py", "test_0e_pending_zero_noop", 86),
    ("tests/test_build.py", "test_x_modellwahl_rotiert_ueber_mehrere_modelle_inkl_claude", 90),
    ("tests/test_reno_" "claim_anker.py", "test_erst_claim_setzt_beide_felder_frisch", 18),
    pytest.param("tests/test_docpush.py", "test_p1_ungetracktes_doc_erscheint", 64,
                 id="tests/test_docpush.py"),
    pytest.param("tests/test_hygiene_checks.py",
                 "test_c2_harter_abbruch_ist_rot_kein_stilles_gruen", 178,
                 id="tests/test_hygiene_checks.py"),
)
T3_VENTIL = (
    "regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md",
    "pytest.ini",
    "scripts/testgate.py",
    ".github/workflows/ks-tests-pc.yml",
)
_T3_TEMP_BEIM_LADEN = tempfile.gettempdir()


def _t3_basis_sha(nur_waehrend_welle: bool = False) -> str:
    """Basis der Welle T3-BAU-1: der Abzweigpunkt von `main` (W-ABBAU-11: die Sperrtafel mit dem
    gespeicherten Claim-Stand gibt es nicht mehr).

    `nur_waehrend_welle=True` fuer Tests, die eine POSITIVE Differenz gegen die Basis erwarten:
    nach der Landung ist der Abzweigpunkt der neue Stand und die Differenz leer -> Test wird
    uebersprungen statt dauerhaft rot."""
    if nur_waehrend_welle:
        pytest.skip("T3-Vergleich nur waehrend der Welle W-TESTBAU-T3-BAU-1 "
                    "(nach der Landung ist der Unterschied leer)")
    for ref in ("origin/main", "main"):
        try:
            return _git_out("merge-base", "HEAD", ref).strip()
        except RuntimeError:
            continue
    pytest.skip("kein Claim-Basis-Stand findbar (weder gespeicherter Stand noch main)")


def _t3_kind(wurzel: Path, argumente, *, xdist=False, cwd=ROOT, pfade=(), extra_env=None):
    """Kind-pytest mit eigenem Temp-Wurzelordner (TMP/TEMP/TMPDIR); liefert (rc, text)."""
    wurzel.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("GIT_") and k not in ("PYTEST_DEBUG_TEMPROOT", "PYTEST_ADDOPTS")}
    for name in ("TMP", "TEMP", "TMPDIR"):
        env[name] = str(wurzel)
    if pfade:
        env["PYTHONPATH"] = os.pathsep.join([*map(str, pfade), env.get("PYTHONPATH", "")])
    env.update(extra_env or {})
    befehl = [sys.executable, "-m", "pytest", *map(str, argumente), "-q", "-p", "no:cacheprovider"]
    befehl += ["-n", "2"] if xdist else ["-p", "no:xdist"]
    ausgabe = wurzel.parent / (wurzel.name + ".out")
    with open(ausgabe, "wb") as fh:    # Datei statt Rohr: ein Enkel haelt kein Rohr fest
        proc = subprocess.run(befehl, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                              stdout=fh, stderr=subprocess.STDOUT, timeout=KIND_ZEITGRENZE_S)
    return proc.returncode, ausgabe.read_text(encoding="utf-8", errors="replace")


# ---- Beispiel 11 ----------------------------------------------------------- #

@pytest.mark.parametrize("modus", ["ohne_xdist", "n2"])
@pytest.mark.parametrize("datei,test,_gruen", T3_DATEIEN)
def test_beispiel_11_nichts_bleibt_im_temp_wurzelordner(datei, test, _gruen, modus, tmp_path):
    """Beispiel 11: ein Test der Datei laeuft in leerem eigenem Temp-Wurzelordner (einmal ohne
    xdist, einmal mit `-n 2`); direkt im Wurzelordner liegt danach kein Ordner mit den
    Praefixen der fuenf Dateien. Vorher: 0 Eintraege (leer); nachher: die Differenz im Text."""
    _t3_basis_sha(nur_waehrend_welle=True)    # feste Testnamen/Dateien: nur waehrend der Welle
    wurzel = tmp_path / ("wurzel_" + modus)
    rc, text = _t3_kind(wurzel, ["%s::%s" % (datei, test)], xdist=(modus == "n2"))
    assert rc == 0, "Kind-Lauf rot (rc=%s):\n%s" % (rc, _ende(text))
    nachher = sorted(p.name for p in wurzel.iterdir())
    reste = [n for n in nachher if n.startswith(T3_PRAEFIXE)]
    assert not reste, "%s: vorher 0, nachher %d Reste mit Praefix im Wurzelordner: %s (alle: %d)" % (
        datei, len(reste), reste[:8], len(nachher))


# ---- Beispiel 12 ----------------------------------------------------------- #

_T3_KIND_TEST = r'''
import os
import subprocess
import tempfile

import pytest

pytestmark = pytest.mark.usefixtures("temp_aufgeraeumt")


def test_git_repo_mit_commit():
    d = tempfile.mkdtemp(prefix="t3git_")
    with open(os.environ["KS_T3_LOG"], "a", encoding="utf-8") as fh:
        fh.write(d + "\n")

    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *a], cwd=d, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60)
    git("init", "-q")
    with open(os.path.join(d, "a.txt"), "w", encoding="utf-8") as fh:
        fh.write("x\n")
    git("add", "a.txt")
    git("commit", "-q", "-m", "x")
    assert os.path.isdir(os.path.join(d, ".git", "objects"))
'''


def test_beispiel_12_aufbewahrung_begrenzt_git_schreibschutz_stoert_nicht(tmp_path):
    """Beispiel 12: sechs Laeufe nacheinander im eigenen Wurzelordner, Test nutzt die Vorrichtung
    `temp_aufgeraeumt` (aus tests/conftest.py als Plugin geladen) und legt ein Git-Repo mit
    Commit an. Danach: hoechstens drei `pytest-N`-Sitzungsordner, die Git-Ordner der aeltesten
    drei Laeufe sind samt Objektdateien weg. Sechs Laeufe: Wert aus dem Beispieltext."""
    arbeit = tmp_path / "kind"
    arbeit.mkdir()
    (arbeit / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")   # Standard-Aufbewahrung
    (arbeit / "test_t3_git.py").write_text(_T3_KIND_TEST, encoding="utf-8")
    log = tmp_path / "pfade.log"
    wurzel = tmp_path / "wurzel"
    for lauf in range(6):
        rc, text = _t3_kind(wurzel, ["test_t3_git.py", "-p", "conftest", "-c", "pytest.ini",
                                     "--rootdir", "."],
                            cwd=arbeit, pfade=[TESTS], extra_env={"KS_T3_LOG": str(log)})
        assert rc == 0, "Lauf %d rot (rc=%s):\n%s" % (lauf + 1, rc, _ende(text))
    pfade = [Path(z) for z in log.read_text(encoding="utf-8").splitlines() if z.strip()]
    assert len(pfade) == 6, "sechs Git-Repos erwartet, gefunden: %s" % pfade
    wurzel_r = wurzel.resolve()
    ausserhalb = [str(p) for p in pfade if wurzel_r not in Path(os.path.realpath(p)).parents]
    assert not ausserhalb, "Git-Ordner ausserhalb des Wurzelordners (nicht umgelenkt): %s" % ausserhalb
    nutzer = sorted(wurzel.glob("pytest-of-*"))
    assert len(nutzer) == 1, "ein pytest-of-<Nutzer>-Ordner erwartet: %s" % nutzer
    sitzungen = [p.name for p in nutzer[0].iterdir()
                 if p.is_dir() and re.fullmatch(r"pytest-\d+", p.name)]
    assert 1 <= len(sitzungen) <= 3, "hoechstens drei Sitzungsordner erwartet: %s" % sorted(sitzungen)
    noch_da = [str(p) for p in pfade[:3] if os.path.exists(p)]
    assert not noch_da, "Git-Ordner der aelteren Laeufe noch vorhanden: %s" % noch_da


# ---- Beispiel 13 ----------------------------------------------------------- #

@pytest.mark.parametrize("datei,_test,_gruen", T3_DATEIEN)
def test_beispiel_13_genau_eine_neue_zeile_pytestmark(datei, _test, _gruen):
    """Beispiel 13 (Teil 1): `git diff` gegen den Claim-Stand zeigt in der Datei genau eine neue
    Zeile (`pytestmark ...temp_aufgeraeumt`) und keine entfernte."""
    basis = _t3_basis_sha(nur_waehrend_welle=True)
    diff = _git_out("diff", "-U0", basis, "--", datei).splitlines()
    neu = [z for z in diff if z.startswith("+") and not z.startswith("+++")]
    weg = [z for z in diff if z.startswith("-") and not z.startswith("---")]
    assert len(neu) == 1 and not weg, "%s: %d neue, %d entfernte Zeilen gegen %s: %s" % (
        datei, len(neu), len(weg), basis[:9], neu[:3] + weg[:3])
    assert "pytestmark" in neu[0] and "temp_aufgeraeumt" in neu[0], "neue Zeile ist kein pytestmark: %r" % neu[0]


@pytest.mark.parametrize("datei,_test,gruen", T3_DATEIEN)
def test_beispiel_13_zahl_gruener_tests_unveraendert(datei, _test, gruen, tmp_path):
    """Beispiel 13 (Teil 2): die ganze Datei laeuft ohne xdist; gruene Tests = Zahl des Messlaufs
    vom 25.10. (Bauplan Karte T3), nichts rot, nichts uebersprungen."""
    _t3_basis_sha(nur_waehrend_welle=True)    # feste Zahlen brechen bei spaeteren Tests anderer Sets
    rc, text = _t3_kind(tmp_path / "wurzel", [datei])
    assert rc == 0, "%s rot (rc=%s):\n%s" % (datei, rc, _ende(text))
    treffer = re.search(r"(\d+) passed", text)
    assert treffer, "keine Zahl gruener Tests gefunden:\n%s" % _ende(text)
    assert not re.search(r"\d+ (failed|error|skipped)", text), _ende(text)
    assert int(treffer.group(1)) == gruen, "%s: %s gruen statt %d" % (datei, treffer.group(1), gruen)


def test_beispiel_13_fremder_test_sieht_gettempdir_unveraendert(tmp_path_factory):
    """Beispiel 13 (Teil 3): ein Test ausserhalb der fuenf Dateien sieht `tempfile.gettempdir()`
    wie beim Laden des Moduls und nicht unterhalb des pytest-Testordners."""
    assert tempfile.gettempdir() == _T3_TEMP_BEIM_LADEN
    basis = tmp_path_factory.getbasetemp().resolve()
    assert basis not in Path(tempfile.gettempdir()).resolve().parents
    assert Path(tempfile.gettempdir()).resolve() != basis


# ---- Beispiel 14 ----------------------------------------------------------- #

def test_beispiel_14_regel_ini_tor_job_unveraendert():
    """Beispiel 14 (Teil 1): Richtlinie, pytest.ini, Tor-Skript und Job-Datei gegen den
    Claim-Stand (= main bei Claim) unveraendert."""
    basis = _t3_basis_sha(nur_waehrend_welle=True)
    beruehrt = sorted(set(T3_VENTIL) & _geaenderte_dateien(basis))
    assert not beruehrt, "gegen Claim-Basis %s geaendert: %s" % (basis[:9], beruehrt)


def _fixtures_und_hooks(quelle: str):
    import ast
    baum = ast.parse(quelle)
    fixtures, hooks = {}, set()
    for knoten in baum.body:
        if not isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if knoten.name.startswith("pytest_"):
            hooks.add(knoten.name)
        for dekor in knoten.decorator_list:
            ziel = dekor.func if isinstance(dekor, ast.Call) else dekor
            name = ziel.attr if isinstance(ziel, ast.Attribute) else getattr(ziel, "id", "")
            if name == "fixture":
                auto = isinstance(dekor, ast.Call) and any(
                    k.arg == "autouse" and not (isinstance(k.value, ast.Constant) and k.value.value is False)
                    for k in dekor.keywords)
                fixtures[knoten.name] = auto
    return fixtures, hooks


def test_beispiel_14_conftest_genau_eine_neue_vorrichtung_nicht_autouse():
    """Beispiel 14 (Teil 2): `tests/conftest.py` traegt gegen den Claim-Stand genau eine neue
    Vorrichtung (`temp_aufgeraeumt`), keine entfernte, keinen neuen Hook; sie ist nicht autouse."""
    basis = _t3_basis_sha(nur_waehrend_welle=True)
    alt_fix, alt_hooks = _fixtures_und_hooks(_git_out("show", "%s:tests/conftest.py" % basis))
    neu_fix, neu_hooks = _fixtures_und_hooks((ROOT / "tests" / "conftest.py").read_text(encoding="utf-8"))
    neue = sorted(set(neu_fix) - set(alt_fix))
    assert neue == ["temp_aufgeraeumt"], "neue Vorrichtungen: %s (erwartet genau temp_aufgeraeumt)" % neue
    assert not (set(alt_fix) - set(neu_fix)), "entfernte Vorrichtungen: %s" % sorted(set(alt_fix) - set(neu_fix))
    assert not neu_fix["temp_aufgeraeumt"], "temp_aufgeraeumt ist autouse"
    assert not (neu_hooks - alt_hooks), "neue Hooks in conftest: %s" % sorted(neu_hooks - alt_hooks)
