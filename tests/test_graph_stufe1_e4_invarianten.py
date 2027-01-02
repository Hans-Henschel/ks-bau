"""SYS-GRAPH-STUFE1 E4 — Tests fuer das Produktiv-Invarianten-Tor + die Lauf-Lease.

Bausteine (A, die Verben der frueheren Sperrtafel, entfiel mit W-ABBAU-4D, #1004):
  B) `graph_prototype_w_graph2`: die `TEST-`-Sperre ist kontrolliert geoeffnet —
     eine Nicht-`TEST-`-Welle laeuft nur, wenn ALLE NEUN Invarianten belegt greifen,
     bei JEDEM Start UND vor JEDER Schleifenrunde.

Beweise (Archiv, BAUPLAN_SYS-GRAPH-STUFE1_rueckgrat.md:137):
  - fehlende Invariante -> produktiver Start blockt   (je Invariante ein Test)
  - echte kleine Welle plan->bau->test->pruef sauber   (test_echte_kleine_welle_*)
  - schleifende Nicht-TEST--Welle -> Obergrenze-Abbruch(test_produktive_welle_landet_am_obergrenze_abbruch)
  - kein Merge ueber den Graphen                      (test_kein_merge_*)
  - abgeschaltet / TEST--Welle = heutiges Verhalten    (test_test_welle_*, test_ohne_produktiv_*)

W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: im Graphen entfallen Claim und Lease; acht
Sicherungen bleiben — (iv) ist der Ticket-Zweig des Arbeitsordners, (v) die
Bau-Freigabe gegen die Platte, eine (vi) gibt es nicht mehr.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Invarianten-Tests fahren eine echte kleine Welle bis main() mit git und Kindprozessen; geprueft wird der Abbruch im laufenden Prozess",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _plan_mit_karte():
    """Test-Welle: Plan-Dokument mit Stufe-klein-Karte (E4: keins ohne Karte bricht laut ab)."""
    import tempfile as _tf
    ordner = Path(_tf.mkdtemp(prefix="plan_karte_"))
    datei = ordner / "BAUPLAN_TEST.md"
    datei.write_text("# BAUPLAN\n\n## Ziel-Karte\n\nentfällt, Stufe klein, weil Test-Welle\n", encoding="utf-8")
    return str(datei)


_PLAN_MIT_KARTE = _plan_mit_karte()
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as g  # noqa: E402
import plan_fingerprint  # noqa: E402  (W-ABBAU-4D: frueher ueber die fruehere Sperrtafel)

# TEIL A (fruehere Sperrtafel: Claim-Fingerabdruck, run_id, Lauf-Lease, Reservierungs-
# Tor) entfiel mit W-ABBAU-4D (#1004): das Sperrtafel-Modul ist geloescht.


# ===========================================================================
# TEIL B — Graph: Produktiv-Invarianten-Tor
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: (iv) Ticket-Zweig, (v) Freigabe gegen die Platte.
# ===========================================================================

_HEAD = "deadbeef"
WELLE = "ticket-4711"
PLAN_DOC_SELBST = "tests/test_graph_stufe1_e4_invarianten.py"


class FakeCompletedProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _prod_state(welle_id=WELLE, task_file="task.md", **over):
    """Vollstaendiger produktiver State — alle Schalter-Sicherungen an.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: (iv) haengt am Arbeitsordner, (v) an einer
    gebundenen Fassung — die setzt der Lauf selbst im Plan-Gegencheck oder der
    Test ausdruecklich (`menschlich_bestaetigter_plan_fp`)."""
    st = {
        "welle_id": welle_id,
        "set_id": "ticket-9001",
        "build_cli": "opencode",
        "build_model": "some-model",
        "build_task_file": task_file,
        "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py",
        "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude",
        "prompt_file": "prompt.md",
        "pruefen_returncode": None,
        "pruefen_verdict": None,
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [],
        "effort_override": [],
        "bau_modell_override": None,
        "bau_cli_override": None,
        "pruefen_report": None,
        "eskalation_log": [],
        "abbruch_grund": None,
        "lauf_start_ts": None,
        "eskalation_aktiv": True,                    # (iii)
        "letzte_quelle": "",
        "naechstes_ziel": "",
        "test_gate_ok": None,
        "test_output_tail": [],
        "test_tor_scharf": True,                     # (ii)
        "plan_tor_scharf": True,                     # (i)
        "e2_rueckkanal_scharf": True,                # (vii)
        "e1_bau_ausgabe_scharf": True,               # (viii)
        "e3_laufzeit_melder": True,                  # (ix)
        "bau_go_tor_scharf": True,
        "steuer_profil_name": "test",  # Invarianten-Probe ohne statischen Halt.
        "konzept_doc": "keins",
        "hauptplan_doc": _PLAN_MIT_KARTE,
        "plan_docs": [PLAN_DOC_SELBST],              # (v) Pruefwert ueber diese Datei
        "plan_block_grund": None,
        "produktiv": True,
        "invarianten_block_grund": None,
    }
    st.update(over)
    return st


@pytest.fixture(autouse=True)
def _kein_pruef_kommentar(monkeypatch, tmp_path):
    """Ticket-Spur ist hier nicht Gegenstand (test_w5_pruef_kommentar_wege).
    Keine Vorgabe-DB: ein alter Antwort-Halt darf die Invarianten nicht verdecken.
    """
    monkeypatch.setattr(g, "_pruef_kommentar_pflicht", lambda state: False)
    monkeypatch.setattr(g, "_pruef_kommentar_senden", lambda *a, **kw: "test-kommentar")
    monkeypatch.setattr(g, "_checkpoint_db_pfad", lambda pfad=None: str(tmp_path / "checkpoints.sqlite"))


@pytest.fixture
def zweig_ok(monkeypatch):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: (iv) gezielt ersetzt — der Ticket-Zweig ist
    in diesen Tests NICHT Gegenstand (eigene Tests mit echtem Git-Ordner unten).
    Noetig, weil die Tests `subprocess.run` abfangen, auch den `git rev-parse`
    der Zweig-Probe. Zaehlt die Aufrufe mit (Pruefung je Runde)."""
    aufrufe = []

    def zweig(state):
        aufrufe.append(state.get("welle_id"))
        return True, ""

    monkeypatch.setattr(g, "pruefe_ticket_zweig", zweig)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Commit und Abschluss lesen die Nummer aus
    # demselben Zweig; auch deren `git rev-parse` ist abgefangen.
    monkeypatch.setattr(g, "ticket_nr_aus_ordner", lambda wurzel: ("4711", ""))
    return aufrufe


def _git(wurzel, *args):
    cp = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                        text=True, encoding="utf-8", errors="replace")
    assert cp.returncode == 0, cp.stdout + cp.stderr
    return cp


def _ticket_ordner(tmp_path, nr="4711", zweig=None, ordner=None):
    """Echter Git-Testordner `<tmp>/<nr>` auf `ticket/<nr>-probe` mit einem
    Commit (Brief Regel 3); `zweig`/`ordner` erlauben gezielt falsche Faelle."""
    wurzel = tmp_path / (ordner or nr)
    wurzel.mkdir()
    _git(wurzel, "init", "-q", "-b", zweig or "ticket/%s-probe" % nr)
    _git(wurzel, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
         "--allow-empty", "-m", "start")
    return str(wurzel)


def _plan_in(wurzel, text="# Plan\n"):
    """Plan-Dokument im Arbeitsordner; liefert (plan_docs, Pruefwert)."""
    p = Path(wurzel, "docs", "plan.md")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="")
    fp = plan_fingerprint.plan_fingerprint(str(wurzel), ["docs/plan.md"])[0]
    assert fp
    return ["docs/plan.md"], fp


def _nur_git_wache(gesehen):
    """subprocess.run-Ersatz: `git` laeuft echt, jeder andere Unterprozess ist
    ein Testfehler (das Tor muss VOR ihm greifen)."""
    echt = subprocess.run

    def wache(cmd, *a, **k):
        gesehen.append(cmd)
        if list(cmd[:1]) == ["git"]:
            return echt(cmd, *a, **k)
        raise AssertionError("Unterprozess vor dem Tor: %r" % (cmd,))

    return wache


@pytest.fixture
def bauplatz_sauber(monkeypatch, tmp_path):
    """plan_node gruen: sauber + echtes Skelett (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2:
    die Inbox-Diagnose ist aus dem plan_node entfallen)."""
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    tf = tmp_path / "task.md"
    tf.write_text("bau das", encoding="utf-8")
    return str(tf)


def _fake_runner(pruefen_rc=0, pruefen_stdout=""):
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **kw):
        calls.append(cmd)
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: der Bau hat etwas geaendert. Der Ordner ist
        # hier der echte Arbeitsordner: `git add`/`commit` und `landen` enden in
        # dieser Attrappe, `gh` ebenso (leere Antwort = `Halt-Spur fehlt`).
        if list(cmd[:2]) == ["git", "status"]:
            return FakeCompletedProcess(returncode=0, stdout=" M a.txt\n")
        if str(g.KONTRA_SCRIPT) in cmd:
            if "treue" in cmd:
                report = {"verb": "treue", "geprueft_von": "2 von 2",
                          "pruefer": [{"platz": i, "model": m, "auswertbar": True,
                                       "abbruch_grund": None, "pruefung_id": "treue-%s" % i,
                                       "raw_output": "alles gedeckt"}
                                      for i, m in enumerate(("claude-sonnet-5-5", "openai/gpt-6.1-sol"))]}
            else:
                report = {"auswertbar": 2, "gegencheck": {"findings": [
                    {"cli": "claude", "model": "kontra", "pruefung_id": "kontra-test"}]}}
            return FakeCompletedProcess(returncode=0, stdout=json.dumps(report))
        if str(g.GEGENCHECK_SCRIPT) in cmd:
            if "--pruef-art" in cmd and cmd[cmd.index("--pruef-art") + 1] == "plan":
                return FakeCompletedProcess(returncode=0, stdout=json.dumps({
                    "findings": [{"cli": c, "model": m, "adapter_exit": 0,
                                  "returncode": 0, "verdict": "GO", "pruefung_id": "gc-" + c}
                                 for c, m in (("claude", "claude-sonnet-5-5"),
                                              ("opencode", "openai/gpt-6.1-sol"))]}))
            return FakeCompletedProcess(returncode=pruefen_rc, stdout=pruefen_stdout)
        # W-KONT-GRAPH-S2-BAU-1 (Test-Migration): der Wechsel-Bau laeuft ueber
        # `--modellwahl bauer` + `--wahl-bericht`; die Attrappe schreibt den
        # Bericht wie build.py im Normalbetrieb (nach der Wahl, vor dem
        # Modell-Lauf). Ohne die Angabe (fester Bau) bleibt der Aufruf unangetastet.
        if "--wahl-bericht" in cmd:
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            with open(pfad, "w", encoding="utf-8") as datei:
                json.dump({"wahl": g.WAHL_GEZOGEN,
                           g.WAHL_BERICHT_FELD_CLI: "opencode",
                           g.WAHL_BERICHT_FELD_MODEL: "rotation-modell"},
                          datei)
        return FakeCompletedProcess(returncode=0, stdout="")

    return calls, fake_run


def _no_go_stdout():
    return json.dumps({
        "native": "claude", "native_key": "claude",
        "findings": [{"cli": "opencode", "model": "openai/gpt-5.6-sol",
                      "adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                      "blockers": ["1. immer derselbe Blocker"]}],
        "exit_verdict": "NO-GO",
    })


# --- B1: je fehlende Invariante ein Test -> produktiver Start blockt --------
@pytest.mark.parametrize("feld,marke", [
    ("plan_tor_scharf", "(i)"),
    ("test_tor_scharf", "(ii)"),
    ("eskalation_aktiv", "(iii)"),
])
def test_fehlende_tor_invariante_blockt_start(feld, marke, zweig_ok, monkeypatch):
    state = _prod_state(**{feld: False})
    with patch.object(subprocess, "run") as fake:
        final = g.run(state)
    assert marke in final["invarianten_block_grund"]
    assert fake.call_count == 0                  # KEIN Subprozess gelaufen


def test_fehlende_bau_freigabe_blockt_den_bau(zweig_ok):
    """(v) W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Freigabe entsteht erst im Plan-
    Gegencheck und greift ab build_node — ohne gebundene Fassung bricht der
    Bau-Knoten VOR seinem Unterprozess ab."""
    with patch.object(subprocess, "run") as fake:
        with pytest.raises(RuntimeError, match=r"\(v\) keine Bau-Freigabe gebunden"):
            g.build_node(_prod_state())
    assert fake.call_count == 0


@pytest.mark.parametrize("fall,text", [
    ("gezeigt_anders", "weicht vom gezeigten"),
    ("platte_geaendert", "Plan seit der Prüfung geändert"),
    ("doc_fehlt", "nicht berechenbar"),
    ("nichts_gebunden", "keine Bau-Freigabe gebunden"),
])
def test_bau_freigabe_an_gepruefte_fassung_gebunden(fall, text, tmp_path, zweig_ok):
    """(v) an die GEPRUEFTE Fassung gebunden — W-GRAPH-ABSCHLUSS-KNOTEN-1 E2:
    frueher Welle+Planfassung im Token, jetzt der Pruefwert gegen die Platte.
    Eine abweichende, veraenderte oder nicht berechenbare Fassung ist wertlos;
    Abbruch vor dem Bau-Unterprozess."""
    wurzel = str(tmp_path)
    docs, fp = _plan_in(wurzel)
    over = {"workspace_root": wurzel, "plan_docs": docs,
            "menschlich_bestaetigter_plan_fp": fp}
    if fall == "gezeigt_anders":
        over["erwarteter_plan_fp"] = "f" * 64
    elif fall == "platte_geaendert":
        _plan_in(wurzel, "# Plan\nnach der Pruefung geaendert\n")
    elif fall == "doc_fehlt":
        over["plan_docs"] = ["docs/gibts_nicht.md"]
    else:
        over["menschlich_bestaetigter_plan_fp"] = None
    with patch.object(subprocess, "run") as fake:
        with pytest.raises(RuntimeError) as exc:
            g.build_node(_prod_state(**over))
    assert "(v) " in str(exc.value) and text in str(exc.value)
    assert fake.call_count == 0


@pytest.mark.parametrize("feld", ["menschlich_bestaetigter_plan_fp",
                                  "freigegebener_plan_fp"])
def test_bau_freigabe_passende_fassung_laesst_durch(feld, tmp_path, zweig_ok):
    """Gegenrichtung: beide Bindungs-Wege tragen, wenn die Platte passt."""
    wurzel = str(tmp_path)
    docs, fp = _plan_in(wurzel)
    st = _prod_state(workspace_root=wurzel, plan_docs=docs, **{feld: fp})
    assert g.pruefe_lauf_invarianten(st) == (True, "")


# --- (iv) Ticket-Zweig — echter Git-Testordner (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2,
# Traegerin statt Datei-Claim/Lease) ----------------------------------------
def test_ticket_zweig_passend_ist_ok(tmp_path):
    wurzel = _ticket_ordner(tmp_path)
    assert g.pruefe_ticket_zweig(_prod_state(workspace_root=wurzel)) == (True, "")


@pytest.mark.parametrize("fall,text", [
    ("kein_ticket_zweig", "kein Ticket-Zweig"),
    ("andere_welle", "Zweig gehoert zu ticket-4711"),
    pytest.param("ordnername", "Ordnername", marks=pytest.mark.skipif(
        os.name != "nt", reason="B1 lockert den Ordnernamen unter POSIX bewusst: der Zweig genuegt")),
    ("kein_git", "nicht lesbar"),
])
def test_falscher_ticket_zweig_blockt_start(fall, text, tmp_path):
    """(iv) Der Start blockt, wenn der Arbeitsordner nicht der Ticket-Ordner
    DIESES Laufs ist — vor jedem Unterprozess ausser der Zweig-Probe selbst."""
    welle = WELLE
    if fall == "kein_ticket_zweig":
        wurzel = _ticket_ordner(tmp_path, zweig="welle/set-x/fremd")
    elif fall == "andere_welle":
        wurzel = _ticket_ordner(tmp_path)
        welle = "ticket-9999"
    elif fall == "ordnername":
        wurzel = _ticket_ordner(tmp_path, ordner="anders")
    else:
        wurzel = str(tmp_path / "4711")
        Path(wurzel).mkdir()
    gesehen = []
    wache = _nur_git_wache(gesehen)
    with patch.object(subprocess, "run", side_effect=wache):
        final = g.run(_prod_state(welle_id=welle, workspace_root=wurzel))
    grund = final["invarianten_block_grund"]
    assert "(iv) " in grund and text in grund, grund
    assert all(list(c[:1]) == ["git"] for c in gesehen)


def test_zweigwechsel_mitten_im_lauf_bricht_vor_dem_unterprozess_ab(tmp_path):
    """(iv) wird vor JEDEM Knoten neu gelesen (frueher: Claim seit Lauf-Start
    veraendert). Wechselt der Ordner den Zweig, bricht der naechste Knoten
    hart ab, bevor build.py laeuft."""
    wurzel = _ticket_ordner(tmp_path)
    docs, fp = _plan_in(wurzel)
    state = _prod_state(workspace_root=wurzel, plan_docs=docs,
                        menschlich_bestaetigter_plan_fp=fp)
    assert g.pruefe_invarianten(state) == (True, "")     # vorher: alles belegt
    _git(wurzel, "checkout", "-q", "-b", "welle/set-x/fremd")
    gesehen = []
    wache = _nur_git_wache(gesehen)
    with patch.object(subprocess, "run", side_effect=wache):
        with pytest.raises(RuntimeError) as exc:
            g.build_node(state)
    assert "(iv) falscher Zweig" in str(exc.value)
    assert "(v) " not in str(exc.value)                  # nur der Zweig fehlt
    assert all(list(c[:1]) == ["git"] for c in gesehen)


# --- B2: das Tor greift auch VOR JEDER SCHLEIFENRUNDE -----------------------
def _pytest_ruf(cmd) -> bool:
    """`python -m pytest` in einer argv-Erkennung: als Paar ("-m", "pytest").
    Bewusst kein Teilstring-Fund: ein Wegwerf-Pfad (pytest-of-hansh) enthielte
    sonst 'pytest' ohne echten Aufruf."""
    teile = [str(c) for c in cmd]
    return any(teile[i] == "-m" and teile[i + 1] == "pytest"
               for i in range(len(teile) - 1))


def test_invariante_faellt_mitten_im_lauf_weg_harter_abbruch(monkeypatch, zweig_ok,
                                                             bauplatz_sauber):
    """Nicht nur am Start: aendert sich der Plan mitten im Lauf (W-GRAPH-
    ABSCHLUSS-KNOTEN-1 E2: frueher Lease verloren), bricht der naechste Knoten
    nach dem Bau mit Grund ab — kein Test, keine Pruefung mehr.

    Ticket #1863 (Hans: „Weg 2 + 3“): die Form des Endes aendert sich — statt
    eines `RuntimeError` ein benannter Halt `uebernahme_block_grund`, der Bau
    liegt vorher als Sicherungs-Commit; die Kern-Absicht (Ende vor dem
    naechsten Knoten, kein pytest) bleibt."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner()

    def pruefwert(wurzel, plan_docs):
        # E8 N2 liest zusaetzlich bei der Kontra-Ernte. Die Aenderung folgt
        # dem getesteten Ereignis (Bau-Ende), nicht der Anzahl der Leser.
        gebaut = any(str(g.BUILD_SCRIPT) in cmd for cmd in calls)
        return ("FP-B" if gebaut else "FP-A"), "", list(plan_docs)

    monkeypatch.setattr(g, "_plan_pruefwert", pruefwert)

    with patch.object(subprocess, "run", side_effect=fake_run):
        final = g.run(_prod_state(task_file=bauplatz_sauber))
    assert "Plan seit der Prüfung geändert" in final["uebernahme_block_grund"]
    assert sum(str(g.BUILD_SCRIPT) in c for c in calls) == 1   # gebaut wurde
    assert not any(_pytest_ruf(c) for c in calls)
    commits = [c for c in calls if list(c[:2]) == ["git", "commit"]]
    assert len(commits) == 1 and "--no-verify" not in commits[0]   # Sicherung
    assert not final.get("commit_block_grund") and not final.get("test_returncode")


def test_tor_prueft_jede_runde_nicht_nur_den_start(monkeypatch, zweig_ok, bauplatz_sauber):
    """Belegt: die Pruefung laeuft pro Knoten/Runde, nicht einmalig am Start —
    (iv) und (v) je Knoten, (v) immer gegen dieselbe Fassung."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    echt = g._plan_pruefwert
    werte = []

    def zaehl(wurzel, plan_docs):
        erg = echt(wurzel, plan_docs)
        # E8 N2 liest dieselben Papiere ueber relpath (unter Windows '\\').
        # Verglichen werden weiterhin ALLE Leser, aber nach Pfad-Identitaet.
        werte.append((os.path.normpath(wurzel),
                      tuple(os.path.normpath(p) for p in plan_docs), erg[0]))
        return erg

    monkeypatch.setattr(g, "_plan_pruefwert", zaehl)
    calls, fake_run = _fake_runner()
    with patch.object(subprocess, "run", side_effect=fake_run):
        g.run(_prod_state(task_file=bauplatz_sauber))
    # Start-Pruefung + je Knoten (build/uebernahme/test/eskalation/pruefen) einer.
    assert len(zweig_ok) >= 5
    assert set(zweig_ok) == {WELLE}
    assert len(werte) >= 5                       # Bindung + je Knoten
    assert len(set(werte)) == 1 and werte[0][2]  # unveraenderlich, berechenbar


# --- B3: echte kleine Welle plan->bau->test->pruef laeuft sauber durch ------
def test_echte_kleine_welle_laeuft_sauber_durch(monkeypatch, zweig_ok, bauplatz_sauber):
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout=json.dumps(
        {"native": "claude", "findings": [], "exit_verdict": "GO"}))
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = g.run(_prod_state(task_file=bauplatz_sauber))

    assert final["welle_id"] == WELLE                 # keine TEST--Welle
    # (v) der Lauf hat die gepruefte Fassung selbst gebunden.
    assert final["freigegebener_plan_fp"] == plan_fingerprint.plan_fingerprint(
        str(REPO_ROOT), [PLAN_DOC_SELBST])[0]
    assert not final.get("invarianten_block_grund")
    assert not final.get("plan_block_grund")          # plan_node gruen durch
    assert not final.get("abbruch_grund")
    assert final["build_returncode"] == 0
    assert final["test_returncode"] == 0
    assert final["pruefen_returncode"] == 0 and final["pruefen_verdict"] == "GO"
    # Die Stationen liefen wirklich: bauen -> testen -> pruefen.
    assert any(str(g.BUILD_SCRIPT) in c for c in calls)
    assert any(_pytest_ruf(c) for c in calls)
    assert any(str(g.GEGENCHECK_SCRIPT) in c for c in calls)


def test_echte_kleine_welle_main_exit_0(monkeypatch, zweig_ok, bauplatz_sauber):
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout="{}")
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne --planfassung/--bau-freigabe/--main-root.
    argv = [
        "--welle-id", WELLE, "--set-id", WELLE,
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", bauplatz_sauber, "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        "--produktiv",
        "--test-tor", "scharf", "--plan-tor", "scharf",
        "--e2-rueckkanal", "scharf",
        "--e1-bau-ausgabe", "scharf",
        "--e3-laufzeit-melder", "scharf",
        "--konzept-doc", "keins", "--hauptplan-doc", _PLAN_MIT_KARTE,
        "--plan-docs", PLAN_DOC_SELBST,
        "--steuer-profil", "test",
    ]
    with patch.object(subprocess, "run", side_effect=fake_run):
        assert g.main(argv) == 0


def test_produktiver_block_gibt_exit_1(monkeypatch, zweig_ok):
    """main(): gerissenes Tor -> Exit 1 mit Klartext, kein Subprozess."""
    argv = [
        "--welle-id", WELLE, "--set-id", WELLE,
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        "--produktiv",                    # aber KEIN scharfes Tor
        "--konzept-doc", "keins", "--hauptplan-doc", _PLAN_MIT_KARTE,
    ]
    with patch.object(subprocess, "run") as fake:
        assert g.main(argv) == 1
    assert fake.call_count == 0


# --- B4: schleifende Nicht-TEST--Welle landet am Obergrenze-Abbruch ---------
def test_produktive_welle_landet_am_obergrenze_abbruch(monkeypatch, zweig_ok,
                                                       bauplatz_sauber, capsys):
    """Bauplan Punkt 2: der Abbruch-/Obergrenze-Weg greift BELEGT auch fuer
    Nicht-`TEST-`-Wellen (max Versuche/Stufen/Modellwechsel -> Abbruch).
    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: kein Board-Vorschlag mehr — genau EINE
    laute Abbruch-Meldung auf stderr, keine Pause."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=2, pruefen_stdout=_no_go_stdout())
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = g.run(_prod_state(task_file=bauplatz_sauber))
        # E2 #2221: jedes belegte Audit-NO-GO haelt; `bindet` = zurueck an den Bauer.
        for _ in range(6):
            if not final.get("__interrupt__"):
                break
            final = g.run(_prod_state(task_file=bauplatz_sauber),
                          fortsetzen="bindet")

    # SYS-GRAPH-PFLEGE-01: die Audit-Runden-Grenze (max_audit_runden=2) greift
    # beim dritten belegten NO-GO VOR max_stufen — gleicher NO-GO-Strom, die
    # Stufe wird im dritten Eintrag nicht mehr hochgezaehlt.
    assert final["abbruch_grund"] and "max_audit_runden=2" in final["abbruch_grund"]
    stufen = [e["stufe"] for e in final["eskalation_log"]
              if e["situation"] == "PRUEF_NO_GO"]
    assert stufen == [1, 2, 2]                   # es kreiste wirklich
    fehler = capsys.readouterr().err
    assert fehler.count("[ESKALATION-ABBRUCH]") == 1
    assert "max_audit_runden=2" in fehler.split("[ESKALATION-ABBRUCH]", 1)[1]


def test_obergrenze_abbruch_erzwingt_exit_1(monkeypatch, zweig_ok, bauplatz_sauber):
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=2, pruefen_stdout=_no_go_stdout())
    argv = [
        "--welle-id", WELLE, "--set-id", WELLE,
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", bauplatz_sauber, "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        "--produktiv",
        "--test-tor", "scharf", "--plan-tor", "scharf",
        "--e2-rueckkanal", "scharf",
        "--e1-bau-ausgabe", "scharf",
        "--e3-laufzeit-melder", "scharf",
        "--konzept-doc", "keins", "--hauptplan-doc", _PLAN_MIT_KARTE,
        "--plan-docs", "tests/test_graph_stufe1_e4_invarianten.py",
        "--steuer-profil", "test",
    ]
    with patch.object(subprocess, "run", side_effect=fake_run):
        # E2 #2221: Audit-Halt (Exit 2), `bindet` setzt den Zyklus fort,
        # am Rundendeckel endet der Lauf mit Exit 1.
        rc = g.main(argv)
        for _ in range(6):
            if rc != 2:
                break
            rc = g.main(argv + ["--fortsetzen", "bindet"])
        assert rc == 1


# --- B5: kein Merge ueber den Graphen ---------------------------------------
def test_kein_merge_knoten_auch_produktiv():
    """Der Graph endet belegt VOR dem externen Merge-Weg (W-GRAPH-6).

    W-GRAPH-WB3 (notwendige Testmigration desselben Verhaltens, Praezedenz
    W-b2/62a756e16): die Knotenmenge wuchs um das Vorfeld (kontra_node,
    gegencheck_node) — die Invariante dieses Tests (KEIN Merge-Knoten) bleibt
    unveraendert streng.

    W-GRAPH-B7: die Knotenmenge wuchs um den Plan-Schreib-Knoten
    (`plandoc_node`) — die Invariante (KEIN Merge-Knoten) bleibt unveraendert
    streng.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `claim_node` entfaellt (gegencheck_node ->
    build_node); die Invariante bleibt unveraendert streng.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: `commit_node` und `abschluss_node` kommen dazu.
    Der Abschluss ruft `ticket_sitzung.py landen`, ein eigener Merge-Knoten
    entsteht nicht; die Zusicherung bleibt."""
    compiled = g.build_graph()
    graph = compiled.get_graph()
    namen = set(graph.nodes.keys()) - {"__start__", "__end__"}
    # SYS-GRAPH-STUFE2 E4 haengt `uebernahme_node` zwischen build und test.
    # Die Zusicherung dieses Tests bleibt unveraendert: kein Merge-Knoten.
    assert namen == {"plan_node", "plandoc_node", "kontra_node", "treue_node",
                     "beispiel_node",
                     "gegencheck_node", "antwort_halt_node",
                     "build_node", "uebernahme_node", "commit_node", "test_node",
                     "pruefen_node", "eskalation_node", "abbruch_node",
                     "abschluss_node"}
    for name in namen:
        assert "merge" not in name.lower()
    for e in graph.edges:
        assert "merge" not in str(e.source).lower()
        assert "merge" not in str(e.target).lower()


def test_kein_merge_aufruf_im_produktiven_lauf(monkeypatch, zweig_ok, bauplatz_sauber):
    """Empirisch: ein voller produktiver Lauf ruft KEIN Merge-/Publish-Skript."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout="{}")
    with patch.object(subprocess, "run", side_effect=fake_run):
        g.run(_prod_state(task_file=bauplatz_sauber))
    flach = " ".join(str(x) for c in calls for x in c).lower()
    # merge-base liest nur die Abzweig-Basis; alle anderen merge-Aufrufe bleiben verboten.
    flach = flach.replace("git merge-base ", "git abzweigbasis ")
    for verboten in ("welle_merge", "reno" + "_abschluss", "welle_abschluss", "git merge",
                     "git push"):
        assert verboten not in flach


def test_quelltext_hat_keinen_merge_knoten():
    quelle = Path(g.__file__).read_text(encoding="utf-8").lower()
    assert "merge_node" not in quelle          # auch kein Stub, kein toter Pfad
    assert "add_node(\"merge" not in quelle
    assert "import welle_merge" not in quelle  # der Merge-Weg bleibt extern


# --- B6: abgeschaltet / TEST--Welle = heutiges Verhalten unveraendert -------
def test_test_welle_fasst_die_lauf_sicherungen_nicht_an(monkeypatch, bauplatz_sauber):
    """`TEST-`-Wellen laufen wie bisher — keine Zweig-/Freigabe-Pruefung
    (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher Lease), keine Invarianten-
    Pruefung, Einzel-Tor-Abschaltung weiterhin erlaubt."""
    def verboten(*a, **k):
        raise AssertionError("(iv)/(v) duerfen bei TEST--Wellen NICHT laufen")

    monkeypatch.setattr(g, "pruefe_ticket_zweig", verboten)
    monkeypatch.setattr(g, "pruefe_bau_freigabe", verboten)
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout="{}")
    state = _prod_state(welle_id="TEST-e4", task_file=bauplatz_sauber,
                        produktiv=False,
                        test_tor_scharf=False, plan_tor_scharf=False,
                        bau_go_tor_scharf=False)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = g.run(state)
    assert final["build_returncode"] == 0 and final["pruefen_returncode"] == 0
    assert not final.get("invarianten_block_grund")


def test_ohne_produktiv_bleibt_die_alte_reissleine(monkeypatch):
    """Rueckfall-Schalter: ohne `produktiv` wirft eine Nicht-TEST--Welle
    unveraendert den RuntimeError VOR jedem subprocess-Aufruf."""
    def verboten(*a, **k):
        raise AssertionError("keine Zweig-Pruefung ohne --produktiv")

    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher Lease-Erwerb, jetzt die Zweig-Probe.
    monkeypatch.setattr(g, "pruefe_ticket_zweig", verboten)
    state = _prod_state(produktiv=False)
    with patch.object(subprocess, "run") as fake:
        with pytest.raises(RuntimeError, match="Reissleine"):
            g.run(state)
        assert fake.call_count == 0


def test_require_test_welle_ein_argument_bleibt_test_only():
    """Alt-Aufrufer (Ein-Argument-Signatur) sehen exakt das alte Verhalten."""
    g._require_test_welle("TEST-alt")                       # kein Wurf
    with pytest.raises(RuntimeError, match="Reissleine"):
        g._require_test_welle("W-ECHT-1")


def test_knoten_ohne_produktiv_flag_werfen_weiter():
    """Die Sperre sitzt weiterhin IN den Knoten, nicht nur am CLI-Einstieg."""
    state = _prod_state(produktiv=False)
    for knoten in (g.build_node, g.test_node, g.pruefen_node,
                   g.eskalation_node, g.abbruch_node):
        with patch.object(subprocess, "run") as fake:
            with pytest.raises(RuntimeError):
                knoten(state)
            assert fake.call_count == 0


# ===========================================================================
# W1 (SYS-GRAPH-INBETRIEBNAHME-01) — die drei Faehigkeiten werden Invarianten
# (vii)/(viii)/(ix). Feldnamen-Asymmetrie: e1_bau_ausgabe_scharf /
# e2_rueckkanal_scharf tragen `_scharf`, e3_laufzeit_melder NICHT. Jeder Test
# wird bei falschem Feldnamen rot — Wert `False` UND Feld ganz abwesend.
# ===========================================================================

# --- W1-1..3: Fehlt eine der drei (Wert False) -> produktiver Start blockt ---
@pytest.mark.parametrize("feld,marke", [
    ("e2_rueckkanal_scharf", "(vii)"),
    ("e1_bau_ausgabe_scharf", "(viii)"),
    ("e3_laufzeit_melder", "(ix)"),
])
def test_fehlende_e_faehigkeit_blockt_start(feld, marke, zweig_ok):
    state = _prod_state(**{feld: False})
    with patch.object(subprocess, "run") as fake:
        final = g.run(state)
    assert marke in final["invarianten_block_grund"]
    assert feld in final["invarianten_block_grund"]   # rot bei falschem Feldnamen
    assert fake.call_count == 0                        # KEIN Subprozess


# --- W1-4..6: Feld ganz abwesend (Alt-Aufrufer) -> derselbe Block -----------
@pytest.mark.parametrize("feld,marke", [
    ("e2_rueckkanal_scharf", "(vii)"),
    ("e1_bau_ausgabe_scharf", "(viii)"),
    ("e3_laufzeit_melder", "(ix)"),
])
def test_abwesende_e_faehigkeit_blockt_start(feld, marke, zweig_ok):
    state = _prod_state()
    del state[feld]                                    # Feld fehlt komplett
    with patch.object(subprocess, "run") as fake:
        final = g.run(state)
    assert marke in final["invarianten_block_grund"]
    assert fake.call_count == 0


# --- W1-7: alle drei fehlen -> alle drei Marken im Grund (kein Ruecksprung) --
def test_alle_drei_e_fehlen_ergeben_drei_marken(zweig_ok):
    state = _prod_state(e2_rueckkanal_scharf=False,
                        e1_bau_ausgabe_scharf=False,
                        e3_laufzeit_melder=False)
    with patch.object(subprocess, "run") as fake:
        final = g.run(state)
    grund = final["invarianten_block_grund"]
    assert "(vii)" in grund and "(viii)" in grund and "(ix)" in grund
    assert " | " in grund                              # verbunden, nicht erste-und-Stop
    assert fake.call_count == 0


# --- W1-8: der Block liegt VOR dem ersten Unterprozess ----------------------
def test_e_block_liegt_vor_jedem_unterprozess(zweig_ok):
    """Bauteil 2: fehlt eine der drei, blockt der Start, BEVOR irgendein
    Unterprozess laeuft (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Lease-Erwerb als
    Messpunkt entfaellt; Vorfeld und Bau starten nicht)."""
    state = _prod_state(e2_rueckkanal_scharf=False)
    with patch.object(subprocess, "run") as fake:
        final = g.run(state)
    assert "(vii)" in final["invarianten_block_grund"]
    assert fake.call_count == 0                        # subprocess.run nie gerufen


# --- W1-9: TEST--Welle laeuft ohne die drei durch ---------------------------
def test_test_welle_laeuft_ohne_die_drei(monkeypatch, bauplatz_sauber):
    """`TEST-`-Wellen kommen am Invarianten-Tor vorbei — auch ohne die drei
    neuen Faehigkeiten laufen sie sauber durch (Reissleine unveraendert)."""
    def verboten(*a, **k):
        raise AssertionError("(iv)/(v) duerfen bei TEST--Wellen NICHT laufen")

    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher die Lease-Seams.
    monkeypatch.setattr(g, "pruefe_ticket_zweig", verboten)
    monkeypatch.setattr(g, "pruefe_bau_freigabe", verboten)
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout="{}")
    state = _prod_state(welle_id="TEST-e4", task_file=bauplatz_sauber,
                        produktiv=False,
                        test_tor_scharf=False, plan_tor_scharf=False,
                        bau_go_tor_scharf=False,
                        e2_rueckkanal_scharf=False, e1_bau_ausgabe_scharf=False,
                        e3_laufzeit_melder=False)
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = g.run(state)
    assert final["build_returncode"] == 0 and final["pruefen_returncode"] == 0
    assert not final.get("invarianten_block_grund")


# --- W1-10: main()-Ebene, genau EIN --e* fehlt -> Exit 1 + Marke im Klartext -
def test_main_genau_ein_e_fehlt_exit_1(monkeypatch, zweig_ok, bauplatz_sauber, capsys):
    """CLI-Gegenrichtung zu test_echte_kleine_welle_main_exit_0: vollstaendige
    produktive argv, aber `--e1-bau-ausgabe` fehlt -> Exit 1 und (viii) im
    Klartext-Ausgang. Diese Richtung prueft auf main()-Ebene bisher niemand."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    calls, fake_run = _fake_runner(pruefen_rc=0, pruefen_stdout="{}")
    argv = [
        "--welle-id", WELLE, "--set-id", WELLE,
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", bauplatz_sauber, "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        "--produktiv",
        "--test-tor", "scharf", "--plan-tor", "scharf",
        "--e2-rueckkanal", "scharf",
        "--e3-laufzeit-melder", "scharf",              # --e1-bau-ausgabe FEHLT
        "--konzept-doc", "keins", "--hauptplan-doc", _PLAN_MIT_KARTE,
    ]
    with patch.object(subprocess, "run", side_effect=fake_run):
        assert g.main(argv) == 1
    ausgabe = capsys.readouterr().out
    assert "[INVARIANTEN-TOR]" in ausgabe and "(viii)" in ausgabe


# === W-b1: pruefe_schalter_invarianten / pruefe_lauf_invarianten Trennung ====
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `pruefe_claim_invarianten` heisst jetzt
# `pruefe_lauf_invarianten` und prueft (iv) Zweig + (v) Freigabe.

def test_schalter_ohne_freigabe_ist_ok():
    """Schalter-Check (i-iii, vii-ix) ist FREI von (iv)/(v) — selbst ohne
    gebundene Fassung und ohne Ticket-Ordner liefert er (True, '')."""
    st = _prod_state()
    ok, grund = g.pruefe_schalter_invarianten(st)
    assert ok is True
    assert grund == ""


def test_lauf_erkennt_fehlende_freigabe(zweig_ok):
    """Lauf-Check (iv, v) erkennt eine fehlende Bau-Freigabe."""
    ok, grund = g.pruefe_lauf_invarianten(_prod_state())
    assert ok is False
    assert "(v) keine Bau-Freigabe gebunden" in grund


def test_lauf_erkennt_falschen_zweig(tmp_path):
    """Lauf-Check (iv, v) erkennt einen Arbeitsordner, der nicht auf dem
    Ticket-Zweig steht (frueher: fehlender Claim-Eintrag) — fail-closed."""
    wurzel = _ticket_ordner(tmp_path, zweig="welle/set-x/fremd")
    docs, fp = _plan_in(wurzel)
    st = _prod_state(workspace_root=wurzel, plan_docs=docs,
                     menschlich_bestaetigter_plan_fp=fp)
    ok, grund = g.pruefe_lauf_invarianten(st)
    assert ok is False
    assert grund.startswith("(iv) ") and "(v) " not in grund


def test_komposition_bewahrt_reihenfolge():
    """Komposition: Schalter-Gründe kommen VOR Lauf-Gründen."""
    st = _prod_state(
        plan_tor_scharf=False,      # (i)
        e2_rueckkanal_scharf=False, # (vii)
    )                               # (v): keine Fassung gebunden
    ok, grund = g.pruefe_invarianten(st)
    assert ok is False
    assert "Produktiv-Invarianten-Tor:" in grund
    pos_schalter_i = grund.find("(i)")
    pos_lauf_v = grund.find("(v) ")
    assert pos_schalter_i < pos_lauf_v, (
        "Schalter (i) muss vor Lauf (v) stehen: %s" % grund)


def test_komposition_nennt_alle_acht_sicherungen(tmp_path):
    """Komposition mit ALLEN acht fehlenden Sicherungen nennt jede Marke —
    und keine (vi) mehr (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2)."""
    nicht_ticket = tmp_path / "kein_ticket"
    nicht_ticket.mkdir()
    st = _prod_state(
        plan_tor_scharf=False,
        test_tor_scharf=False,
        eskalation_aktiv=False,
        e2_rueckkanal_scharf=False,
        e1_bau_ausgabe_scharf=False,
        e3_laufzeit_melder=False,
        workspace_root=str(nicht_ticket),
    )
    ok, grund = g.pruefe_invarianten(st)
    assert ok is False
    for token in ["(i)", "(ii)", "(iii)", "(iv)", "(v)", "(vii)", "(viii)", "(ix)"]:
        assert token in grund, "Token %s fehlt im Kompositions-Grund" % token
    assert "(vi)" not in grund


def test_require_test_welle_phase_schalter_ignoriert_lauf_sicherungen():
    """phase='schalter' ueberspringt (iv)/(v) — nur Schalter zaehlen."""
    st = _prod_state()
    # Ohne phase oder phase=None -> (iv)/(v) pruefen -> Abbruch
    with pytest.raises(RuntimeError, match="Produktiv-Invarianten-Tor"):
        g._require_test_welle(WELLE, st)
    # phase='schalter' -> nur Schalter -> alles ok, kein Abbruch
    g._require_test_welle(WELLE, st, phase="schalter")


def test_require_test_welle_phase_schalter_bricht_bei_schalterfehler():
    """phase='schalter' bricht trotzdem ab, wenn ein Schalter fehlt."""
    st = _prod_state(plan_tor_scharf=False)
    with pytest.raises(RuntimeError, match="Produktiv-Invarianten-Tor"):
        g._require_test_welle(WELLE, st, phase="schalter")


def test_alt_signatur_bleibt_test_only_voll():
    """Ein-Argument-Aufruf (Alt-Signatur, ohne state) ist IMMER test-only,
    egal ob produktiv gesetzt ist oder nicht."""
    with pytest.raises(RuntimeError, match="Reissleine"):
        g._require_test_welle("W-ECHT-E4")  # kein state -> test-only


# --- W-GRAPH-RECLAIM-NACH-TOD-1, Nachbesserung Runde 2b (Punkt 1) -----------
# Das Reservierungs-Tor urteilt über das Bestehen der Tafel, nicht über die
# Wurzel-Härte: nicht auflösbarer oder fehlender Ort = keine Sperrtafel, also
# keine tote Reservierung — kein Tor. Nur eine EXISTIERENDE, unlesbare Tafel
# weist laut ab.


# ===========================================================================
# TEIL C — W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Randfaelle von Commit, Abschluss und
# Halt-Spur, die die Abnahme-Beispiele (test_graph_abschluss_beispiele.py) nicht
# tragen. Kein echtes `gh`, kein echtes `landen`.
# ===========================================================================
@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    """Ticket-Ordner mit Commit-Absender; Sicherungen sind nicht Gegenstand."""
    for name, wert in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, wert)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    wurzel = _ticket_ordner(tmp_path)
    Path(wurzel, "a.txt").write_text("alt\n", encoding="utf-8")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Anfang")
    return wurzel


def _kopf(wurzel):
    return _git(wurzel, "rev-parse", "HEAD").stdout.strip()


def test_commit_nur_uebergabe_ist_leerer_bau(ticket_ordner):
    """`Uebergabe.md` fuellt die Sitzung; sie allein ist kein Bau und kein
    gescheitertes `git commit`."""
    vorher = _kopf(ticket_ordner)
    Path(ticket_ordner, "Uebergabe.md").write_text("Papier\n", encoding="utf-8")
    erg = g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0))
    assert "Bau hat nichts geändert" in erg["commit_block_grund"]
    assert _kopf(ticket_ordner) == vorher


def test_commit_laesst_uebergabe_und_auftrag_draussen(ticket_ordner):
    for name in ("Uebergabe.md", "Auftrag.md"):
        Path(ticket_ordner, name).write_text("Papier\n", encoding="utf-8")
    Path(ticket_ordner, "a.txt").write_text("neu\n", encoding="utf-8")
    erg = g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0,
                                    bau_commits=2))
    assert erg == {"bau_commits": 3}
    assert _git(ticket_ordner, "show", "--name-only", "--pretty=format:",
                "HEAD").stdout.split() == ["a.txt"]
    assert _git(ticket_ordner, "log", "-1", "--pretty=%s").stdout.strip() == \
        "Ticket #4711: Bau Runde 3"


def test_commit_mit_ignorierten_papierdateien_im_info_exclude(ticket_ordner):
    """Befund 58-t992: Git lehnt `:(exclude)` fuer eine ignorierte Datei ab."""
    Path(ticket_ordner, ".git", "info", "exclude").write_text(
        "/Auftrag.md\n/Uebergabe.md\n", encoding="utf-8")
    for name in ("Uebergabe.md", "Auftrag.md"):
        Path(ticket_ordner, name).write_text("Papier\n", encoding="utf-8")
    Path(ticket_ordner, "a.txt").write_text("neu\n", encoding="utf-8")
    erg = g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0,
                                    bau_commits=2))
    assert erg == {"bau_commits": 3}
    assert _git(ticket_ordner, "show", "--name-only", "--pretty=format:",
                "HEAD").stdout.split() == ["a.txt"]
    assert g.route_nach_commit(erg) == "test_node"


def test_commit_vorgemerkte_papierdatei_bleibt_draussen(ticket_ordner):
    """`git add -f Auftrag.md` vor dem Commit: Datei darf nicht in den Commit."""
    Path(ticket_ordner, ".git", "info", "exclude").write_text(
        "/Auftrag.md\n/Uebergabe.md\n", encoding="utf-8")
    Path(ticket_ordner, "Auftrag.md").write_text("Papier\n", encoding="utf-8")
    _git(ticket_ordner, "add", "-f", "Auftrag.md")
    Path(ticket_ordner, "a.txt").write_text("neu\n", encoding="utf-8")
    erg = g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0))
    assert erg == {"bau_commits": 1}
    assert _git(ticket_ordner, "show", "--name-only", "--pretty=format:",
                "HEAD").stdout.split() == ["a.txt"]
    assert "Auftrag.md" not in _git(ticket_ordner, "ls-files").stdout.split()


def test_commit_gescheiterter_bau_ohne_aenderung_bleibt_bei_der_eskalation(ticket_ordner):
    """Ein Bau mit Fehler-Exit (etwa leeres Konto) aendert oft nichts. Der Lauf
    darf nicht als leerer Bau enden, sonst greift kein Modell-Wechsel mehr."""
    assert g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=7)) == {}


def test_commit_spaetere_runde_ohne_aenderung_laeuft_durch(ticket_ordner):
    assert g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0,
                                     bau_commits=1)) == {}


def test_commit_hook_lehnt_ab_ist_block_mit_git_text(ticket_ordner):
    hook = Path(ticket_ordner, ".git", "hooks", "pre-commit")
    hook.write_text("#!/bin/sh\necho HOOK-SAGT-NEIN >&2\nexit 1\n", encoding="utf-8")
    os.chmod(hook, 0o755)                         # POSIX fuehrt nur ausfuehrbare Hooks aus
    Path(ticket_ordner, "a.txt").write_text("neu\n", encoding="utf-8")
    erg = g.commit_node(_prod_state(workspace_root=ticket_ordner, build_returncode=0))
    assert "HOOK-SAGT-NEIN" in erg["commit_block_grund"]
    assert g.route_nach_commit(erg) == g.END


def _sauber(wurzel, **over):
    st = _prod_state(workspace_root=wurzel, build_returncode=0, test_returncode=0,
                     pruefen_returncode=0, pruefen_verdict="GO", test_gate_ok=True)
    st.update(over)
    return st


@pytest.mark.parametrize("feld,wert", [
    ("build_returncode", 1), ("test_returncode", 1), ("pruefen_returncode", 2),
    ("pruefen_verdict", "NO-GO"), ("test_gate_ok", None), ("test_gate_ok", False),
    ("abbruch_grund", "x"), ("commit_block_grund", "x"), ("welle_id", "TEST-X"),
])
def test_abschluss_bereit_faellt_bei_jeder_einzelbedingung(feld, wert):
    assert g._abschluss_bereit(_sauber("x"))
    assert not g._abschluss_bereit(_sauber("x", **{feld: wert}))


def test_abschluss_nicht_bereit_ruft_kein_landen(ticket_ordner):
    with patch.object(subprocess, "run") as fake:
        erg = g.abschluss_node(_sauber(ticket_ordner, pruefen_returncode=1))
    assert erg["abschluss_block_grund"]
    assert fake.call_count == 0


def _landen_endet_mit(monkeypatch, code):
    """`git` echt, `landen` als Attrappe; alles andere ist ein Testfehler."""
    echt = subprocess.run
    aufrufe = []

    def lauf(cmd, *a, **k):
        if list(cmd[:1]) == ["git"]:
            return echt(cmd, *a, **k)
        assert "landen" in cmd, cmd
        aufrufe.append(cmd)
        return FakeCompletedProcess(returncode=code)

    monkeypatch.setattr(subprocess, "run", lauf)
    return aufrufe


def test_abschluss_exit_4_ist_gelandet_mit_offenem_nachzug(ticket_ordner, monkeypatch, capsys):
    aufrufe = _landen_endet_mit(monkeypatch, 4)
    erg = g.abschluss_node(_sauber(ticket_ordner))
    assert erg == {"abschluss_ergebnis": "nachzug_offen", "abschluss_exit": 4}
    assert len(aufrufe) == 1
    assert "Nachzug" in capsys.readouterr().err


@pytest.mark.parametrize("code", [1, 2, 3])
def test_abschluss_jeder_andere_exit_ist_block_ohne_durchreichen(
        code, ticket_ordner, monkeypatch):
    _landen_endet_mit(monkeypatch, code)
    erg = g.abschluss_node(_sauber(ticket_ordner))
    assert erg["abschluss_exit"] == code
    assert "abschluss_ergebnis" not in erg
    assert "Exit %d" % code in erg["abschluss_block_grund"]
    assert "python scripts/ticket_sitzung.py landen 4711" in erg["abschluss_block_grund"]


def test_lauf_log_griff_faellt_ohne_dateigriff_auf_erben_zurueck(monkeypatch):
    import io
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    assert g._lauf_log_griff() is None


def test_lauf_log_griff_gibt_die_meldungsdatei_weiter(tmp_path, monkeypatch):
    """Der Wrapper biegt nur `sys.stdout` um; ohne Griff schriebe `landen` ins Leere."""
    with open(tmp_path / "lauf.log", "a", encoding="utf-8") as log:
        monkeypatch.setattr(sys, "stdout", log)
        assert g._lauf_log_griff() is log


def test_abbruch_gh_scheitert_meldet_halt_spur_fehlt(ticket_ordner, monkeypatch, capsys):
    import ticket_sitzung as ts

    def gh(*args):
        raise SystemExit("ABBRUCH: gh weg")

    monkeypatch.setattr(ts, "_gh", gh)
    st = _sauber(ticket_ordner, abbruch_grund="Grund-X")
    assert g.abbruch_node(st) == {"abbruch_grund": "Grund-X"}
    assert "Halt-Spur fehlt" in capsys.readouterr().err


@pytest.mark.parametrize("gelesen", [[], [{"body": "Wartet auf Hans: [alt] Alter offener Halt"}]])
def test_abbruch_nachpruefung_faellt_wenn_die_zeile_nicht_ankam(
        ticket_ordner, monkeypatch, capsys, gelesen):
    """`gh issue comment` meldet Erfolg, der Kommentar kommt aber nicht an."""
    import ticket_sitzung as ts
    kommentare = []

    def gh(*args):
        if args[:2] == ("issue", "view"):
            return json.dumps({"comments": gelesen})
        if args[:2] == ("issue", "comment"):
            kommentare.append(args)
        return ""

    monkeypatch.setattr(ts, "_gh", gh)
    g.abbruch_node(_sauber(ticket_ordner, abbruch_grund="Grund-X"))
    assert "Halt-Spur fehlt" in capsys.readouterr().err
    assert len(kommentare) == 1


def test_abbruch_testwelle_fasst_das_ticket_nicht_an(monkeypatch):
    import ticket_sitzung as ts

    def gh(*args):
        raise AssertionError("TEST-Welle darf gh nicht rufen: %r" % (args,))

    monkeypatch.setattr(ts, "_gh", gh)
    st = {"welle_id": "TEST-X", "abbruch_grund": "Grund"}
    assert g.abbruch_node(st) == {"abbruch_grund": "Grund"}

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.

# W2 #3189: entfernte bzw. umbenannte Test-IDs sind im Commit per Test-entfernt abgemeldet (E3 Leser, E4 Halt-Spur, E2 dauerhafter Beleg).
