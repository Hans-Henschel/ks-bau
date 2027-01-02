"""SYS-FENSTER-01 E1: nur die reine Auswerte-Logik von scripts/fenster_messen.py.

Kein Prozessstart, keine Hook-Installation (der Faenger `Faenger` wird nie gebaut).
"""
import queue
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fenster_messen as fm  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_FREMD, PROBE_HAUPT  # noqa: E402

REPO = Path(PROBE_DACH + "/2270")
MARKER = fm.repo_marker(REPO)
NULL = {"hook": 0, "repo": 0, "unzugeordnet": 0}


def HASH(datei):  # noqa: N802 - feste Attrappe: jede Datei hat den Hash "h"
    return "h"


def win(pfad):
    """Dieselbe Lage in Backslash-Schreibweise."""
    return pfad.replace("/", "\\")


def glied(name, *cmd):
    return {"pid": 1, "name": name, "cmdline": list(cmd)}


def test_marker_enthaelt_worktree_haupt_und_stichworte():
    assert (PROBE_DACH + "/2270").lower() in MARKER
    assert PROBE_DACH.lower() in MARKER
    assert PROBE_HAUPT.lower() in MARKER
    for stichwort in ("pytest", "graph_starter", "_runtime/"):
        assert stichwort in MARKER


def test_klasse_repo_ueber_pytest_in_kette():
    kette = [glied("conhost.exe"), glied("python.exe", "python", "-m", "pytest", "tests/x.py")]
    assert fm.ordne_zu(kette, MARKER) == "repo"


def test_klasse_repo_ueber_repo_pfad_mit_backslash():
    kette = [glied("cmd.exe", "cmd", "/c", win(PROBE_DACH + "/2270/x.bat"))]
    assert fm.ordne_zu(kette, MARKER) == "repo"


def test_repo_marker_pfadgrenze_fremdes_geschwisterprojekt_ist_nicht_repo():
    # Fehler: Teilstring-Treffer `bau_system` in `Bau_System.fremd` zaehlte als repo (Messung 2026-12-04, Unity.exe)
    kette = [glied("Unity.exe", win(PROBE_FREMD + "/RTS-BR/Unity.exe"))]
    assert fm.ordne_zu(kette, MARKER) == "unzugeordnet"
    kette = [glied("x.exe", PROBE_DACH + "X/1/a.py")]
    assert fm.ordne_zu(kette, MARKER) == "unzugeordnet"


def test_repo_marker_pfadgrenze_haupt_und_worktrees_bleiben_repo():
    for pfad in (PROBE_HAUPT + "/scripts/x.py",
                 win(PROBE_DACH + "/2818/x.py"),
                 PROBE_DACH + "/2270",
                 PROBE_HAUPT):
        assert fm.ordne_zu([glied("python.exe", "python", pfad)], MARKER) == "repo", pfad
    assert fm.ordne_zu([glied("python.exe", "python", PROBE_HAUPT, "--x")], MARKER) == "repo"


def test_repo_marker_pfadende_shell_operatoren_und_anfuehrung():
    # Fehler (Audit): `cd <Repo>&& ...` und Pfad vor `;|,):` oder Anfuehrung wurde nicht als repo erkannt
    haupt = PROBE_HAUPT
    for ende in ("&& x", ";x", "|x", ",x", ")", ":x", "\nx", '" x', "' x", "<x", ">x"):
        zeile = "cd " + haupt + ende
        assert fm.ordne_zu([glied("cmd.exe", zeile)], MARKER) == "repo", ende
    assert fm.ordne_zu([glied("cmd.exe", "cd " + haupt + "-alt&& x")], MARKER) == "unzugeordnet"


def test_klasse_hook_braucht_claude_und_hook_marker():
    kette = [glied("python.exe", "python", "scripts/hooks/einordnung_waechter.py"), glied("claude.exe", "claude")]
    assert fm.ordne_zu(kette, MARKER) == "hook"


def test_hook_marker_dot_claude():
    kette = [glied("powershell.exe", "powershell", r"C:\x\.claude\hook.ps1"), glied("claude.exe")]
    assert fm.ordne_zu(kette, MARKER) == "hook"


def test_claude_ohne_hook_marker_ist_nicht_hook():
    kette = [glied("python.exe", "python", "-m", "pytest"), glied("claude.exe", "claude")]
    assert fm.ordne_zu(kette, MARKER) == "repo"


def test_hook_marker_ohne_claude_ist_nicht_hook():
    kette = [glied("python.exe", "python", "scripts/hooks/x.py")]
    assert fm.ordne_zu(kette, MARKER) != "hook"


def test_abgerissene_oder_fremde_kette_ist_unzugeordnet():
    assert fm.ordne_zu([], MARKER) == "unzugeordnet"
    assert fm.ordne_zu([glied("svchost.exe", "svchost.exe", "-k", "x")], MARKER) == "unzugeordnet"


def _ev(hwnd, klasse="ConsoleWindowClass", sichtbar=True, zuordnung="repo"):
    return {"hwnd": hwnd, "klasse": klasse, "sichtbar": sichtbar, "zuordnung": zuordnung}


def test_neue_fenster_filtert_klasse_sichtbarkeit_und_doppelte():
    ereignisse = [_ev(1), _ev(1), _ev(2, klasse="Notepad"), _ev(3, sichtbar=False),
                  _ev(4, klasse="CASCADIA_HOSTING_WINDOW_CLASS"), _ev(5, klasse="PseudoConsoleWindow")]
    assert [f["hwnd"] for f in fm.neue_fenster(ereignisse)] == [1, 4, 5]


def test_neue_fenster_ohne_bekannte():
    assert [f["hwnd"] for f in fm.neue_fenster([_ev(1), _ev(2)], bekannt={1})] == [2]


def test_zahlen_je_klasse_und_gegen_uns():
    fenster = [_ev(1, zuordnung="repo"), _ev(2, zuordnung="hook"), _ev(3, zuordnung="unzugeordnet"),
               _ev(4, zuordnung="hook")]
    z = fm.zaehle(fenster)
    assert z == {"hook": 2, "repo": 1, "unzugeordnet": 1}
    assert fm.gegen_uns(z) == 2


def test_hook_fenster_zaehlen_nicht_gegen_uns():
    assert fm.gegen_uns({"hook": 50, "repo": 0, "unzugeordnet": 0}) == 0


@pytest.mark.parametrize("repo,unz,erwartet", [(0, 0, False), (2, 0, False), (1, 1, False),
                                               (3, 0, True), (2, 1, True), (0, 3, True), (10, 0, True)])
def test_schwelle_ab_drei(repo, unz, erwartet):
    assert fm.schwelle_erreicht({"hook": 99, "repo": repo, "unzugeordnet": unz}) is erwartet


def test_ziel_art():
    assert fm.ziel_art(test=["tests/test_graph_stopp.py::test_a"]) == "knoten"
    assert fm.ziel_art(test=["tests/test_graph_stopp.py"]) == "datei"
    assert fm.ziel_art(test=["tests/a.py::t", "tests/b.py::t"]) == "datei"
    assert fm.ziel_art(probe="kind") == "probe"
    assert fm.ziel_art(synth=True) == "synth"
    with pytest.raises(ValueError):
        fm.ziel_art()
    with pytest.raises(ValueError):
        fm.ziel_art(probe="kind", synth=True)


def test_sperre_einzelner_node_ist_frei():
    assert fm.sperre_pruefen(["tests/test_graph_stopp.py::test_a"], {}, HASH) == (True, "")


def test_sperre_ganze_datei_ohne_freigabe_nennt_die_datei():
    ok, meldung = fm.sperre_pruefen(["tests/test_graph_stopp.py"], {}, HASH)
    assert not ok
    assert meldung == "Freigabe für tests/test_graph_stopp.py fehlt: erst ein Einzeltest aus dieser Datei"


def test_sperre_freigabe_gilt_nur_fuer_genau_diese_datei():
    freigabe = {"tests/test_graph_stopp.py": {"repo": 0, "unzugeordnet": 0, "sha256": "h"}}
    assert fm.sperre_pruefen(["tests/test_graph_stopp.py"], freigabe, HASH)[0]
    ok, meldung = fm.sperre_pruefen(["tests/test_graph_starter.py"], freigabe, HASH)
    assert not ok and "test_graph_starter.py" in meldung
    # mehrere Dateien: jede braucht ihre eigene Freigabe
    assert not fm.sperre_pruefen(["tests/test_graph_stopp.py", "tests/test_graph_starter.py"], freigabe, HASH)[0]


def test_sperre_freigabe_mit_fenstern_gilt_nicht():
    freigabe = {"tests/test_graph_stopp.py": {"repo": 1, "unzugeordnet": 0, "sha256": "h"}}
    assert not fm.sperre_pruefen(["tests/test_graph_stopp.py"], freigabe, HASH)[0]


def test_einzel_ok_vermerken_nur_bei_null(tmp_path):
    pfad = tmp_path / "einzel_ok.json"
    ziel = "tests\\test_graph_stopp.py::test_a"
    assert not fm.einzel_ok_vermerken(ziel, {"hook": 0, "repo": 1, "unzugeordnet": 0}, 0, 0, "h", pfad)
    assert not fm.einzel_ok_vermerken(ziel, {"hook": 0, "repo": 0, "unzugeordnet": 0}, 1, 0, "h", pfad)   # Test rot
    assert not pfad.exists()
    assert fm.einzel_ok_vermerken(ziel, {"hook": 4, "repo": 0, "unzugeordnet": 0}, 0, 0, "h", pfad)
    daten = fm.einzel_ok_lesen(pfad)
    assert list(daten) == ["tests/test_graph_stopp.py"]
    assert fm.sperre_pruefen(["tests/test_graph_stopp.py"], daten, HASH)[0]


def test_einzel_ok_lesen_ohne_datei_ist_leer(tmp_path):
    assert fm.einzel_ok_lesen(tmp_path / "gibt_es_nicht.json") == {}




def test_gesamt_exit_fehlgeschlagener_test_mit_null_fenstern_ist_nicht_gruen():
    assert fm.gesamt_exit(NULL, False, 0, 0) == 0
    assert fm.gesamt_exit(NULL, False, 1, 0) == 1
    assert fm.gesamt_exit(NULL, True, 0, 0) == 1
    assert fm.gesamt_exit({"hook": 0, "repo": 1, "unzugeordnet": 0}, False, 0, 0) == 1


def test_gesammelte_items_zaehlt_nur_testzeilen():
    eins = "tests/a.py::test_x\n\n1 test collected in 0.01s\n"
    klasse = "tests/a.py::T::test_1\ntests/a.py::T::test_2\n\n2 tests collected in 0.01s\n"
    param = "tests/a.py::test_p[1]\ntests/a.py::test_p[2]\n"
    assert fm.gesammelte_items(eins) == 1
    assert fm.gesammelte_items(klasse) == 2
    assert fm.gesammelte_items(param) == 2
    assert fm.gesammelte_items("no tests collected in 0.01s\n") == 0


def test_nur_create_und_show_zaehlen_nicht_destroy():
    assert fm.zaehlt_ereignis(0x8000) and fm.zaehlt_ereignis(0x8002)
    assert not fm.zaehlt_ereignis(0x8001)       # EVENT_OBJECT_DESTROY zaehlt nie selbst
    assert fm.beachtet_ereignis(0x8001)         # wird aber beachtet (Handle vergessen)
    assert not fm.zaehlt_ereignis(0x800B)


def test_einzeltest_pruefen_mit_attrappen_starter():
    eins = lambda argv: (0, "tests/a.py::test_x\n\n1 test collected in 0.01s\n")  # noqa: E731
    klasse = lambda argv: (0, "tests/a.py::T::t1\ntests/a.py::T::t2\n")  # noqa: E731
    leer = lambda argv: (5, "no tests collected\n")  # noqa: E731
    assert fm.einzeltest_pruefen("tests/a.py::test_x", eins) == (True, "")
    ok, meldung = fm.einzeltest_pruefen("tests/a.py::T", klasse)
    assert not ok and "2 Testfaelle" in meldung
    assert not fm.einzeltest_pruefen("tests/a.py::nix", leer)[0]


def test_filter_create_unsichtbar_dann_show_wird_berichtet():
    f = fm.Ereignisfilter()
    assert f.verarbeite(7, "ConsoleWindowClass", False, sichtbar=False, pid=5, ereignis=fm.EVENT_OBJECT_CREATE, job_start_kuerzlich=True) == (0, False)   # CREATE, noch unsichtbar: zaehlt nicht
    assert f.verarbeite(7, "ConsoleWindowClass", False, sichtbar=True, pid=5, ereignis=fm.EVENT_OBJECT_SHOW, job_start_kuerzlich=True) == (1, True)      # erstes sichtbares SHOW: zaehlt und wird berichtet
    assert f.verarbeite(7, "ConsoleWindowClass", False, sichtbar=True, pid=5, ereignis=fm.EVENT_OBJECT_SHOW, job_start_kuerzlich=True) == (1, False)     # weiteres Ereignis: nicht nochmal


def test_filter_sofort_sichtbar_bei_create_wird_einmal_berichtet():
    f = fm.Ereignisfilter()
    assert f.verarbeite(1, "PseudoConsoleWindow", False, True, 5, fm.EVENT_OBJECT_CREATE, True) == (1, True)
    assert f.verarbeite(1, "PseudoConsoleWindow", False, True, 5, fm.EVENT_OBJECT_SHOW, True) == (1, False)


def test_filter_fremde_klasse_zaehlt_nicht():
    f = fm.Ereignisfilter()
    assert f.verarbeite(1, "Notepad", False, True, 5, fm.EVENT_OBJECT_SHOW, True) == (0, False)


def test_filter_klasse_nicht_lesbar_nur_im_job_fail_closed():
    f = fm.Ereignisfilter()
    assert f.verarbeite(1, None, False, False, 5, fm.EVENT_OBJECT_CREATE, True) == (0, False)    # Besitzer nicht in unserem Job: kein Treffer
    assert f.verarbeite(2, None, True, False, 5, fm.EVENT_OBJECT_CREATE, True) == (1, True)      # in unserem Job: zaehlt, Bericht als unzugeordnet
    assert f.verarbeite(2, None, True, False, 5, fm.EVENT_OBJECT_SHOW, True) == (1, False)     # nicht doppelt


def test_filter_schwellenzahl_waechst_je_sichtbarem_fenster_nicht_je_unsichtbarem():
    f = fm.Ereignisfilter()
    for h in (1, 2, 3):
        n, _ = f.verarbeite(h, "ConsoleWindowClass", False, sichtbar=False, pid=5, ereignis=fm.EVENT_OBJECT_CREATE, job_start_kuerzlich=True)
    assert n == 0                                                       # unsichtbar gebliebene Fenster zaehlen nicht (Plan Z. 125/201)
    for h in (4, 5, 6):
        n, _ = f.verarbeite(h, "ConsoleWindowClass", False, sichtbar=True, pid=5, ereignis=fm.EVENT_OBJECT_CREATE, job_start_kuerzlich=True)
    assert n == 3 and n >= fm.SCHWELLE


def test_unsichtbares_create_zaehlt_nicht_aber_eintrag_mit_gezaehlt_false():
    f = fm.Ereignisfilter()
    assert f.verarbeite(1, "ConsoleWindowClass", False, False, 5, fm.EVENT_OBJECT_CREATE, True)[0] == 0
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [False]


def test_unsichtbares_create_dann_sichtbares_show_zaehlt_genau_einmal():
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    f.verarbeite(1, K, False, False, 5, fm.EVENT_OBJECT_CREATE, True)
    assert f.verarbeite(1, K, False, True, 5, fm.EVENT_OBJECT_SHOW, True)[0] == 1
    assert f.verarbeite(1, K, False, True, 5, fm.EVENT_OBJECT_SHOW, True)[0] == 1
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [False, True]


def test_sichtbares_create_und_show_zaehlt_einmal():
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    assert f.verarbeite(1, K, False, True, 5, fm.EVENT_OBJECT_CREATE, True)[0] == 1
    assert f.verarbeite(1, K, False, True, 5, fm.EVENT_OBJECT_SHOW, True)[0] == 1
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [True]


def test_unlesbares_create_ohne_show_zaehlt_nicht_sondern_nie_gezeigt():
    f = fm.Ereignisfilter()
    assert f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_CREATE, True) == (0, False)
    assert f.unklassifizierbar == 0 and f.unlesbar_nie_gezeigt == 1
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [False]


def test_unlesbares_create_dann_show_zaehlt_einmal_als_unklassifizierbar():
    f = fm.Ereignisfilter()
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_CREATE, True)
    assert f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True) == (1, False)
    assert f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True) == (1, False)     # hoechstens einmal je Handle
    assert f.unklassifizierbar == 1 and f.unlesbar_nie_gezeigt == 0
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [False, True]


def test_unlesbares_show_ohne_vorheriges_create_zaehlt_eins():
    f = fm.Ereignisfilter()
    assert f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True) == (1, False)
    assert f.unklassifizierbar == 1 and f.unlesbar_nie_gezeigt == 0


def test_unlesbares_create_destroy_ohne_show_bleibt_nie_gezeigt():
    f = fm.Ereignisfilter()
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_CREATE, True)
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_DESTROY, True)
    assert f.unklassifizierbar == 0 and f.unlesbar_nie_gezeigt == 1


def test_unklassifizierbar_macht_den_lauf_nicht_entscheidbar():
    assert fm.gesamt_exit(NULL, False, 0, 1) == 1                  # 0 Fenster, aber nicht entscheidbar
    assert fm.gesamt_exit(NULL, False, 0, 0) == 0


def test_unklassifizierbar_gibt_keine_einzel_freigabe(tmp_path):
    pfad = tmp_path / "einzel_ok.json"
    assert not fm.einzel_ok_vermerken("tests/a.py::t", NULL, 0, 2, "h", pfad)
    assert not pfad.exists()


def test_freigabe_entfernen_und_nur_gruener_lauf_schreibt_neu(tmp_path):
    pfad = tmp_path / "einzel_ok.json"
    ziel = "tests/test_graph_stopp.py::test_a"
    assert fm.einzel_ok_vermerken(ziel, NULL, 0, 0, "h", pfad)
    assert fm.sperre_pruefen(["tests/test_graph_stopp.py"], fm.einzel_ok_lesen(pfad), HASH)[0]
    fm.freigabe_entfernen(ziel, pfad)                              # Beginn eines neuen Einzeltest-Laufs
    assert not fm.sperre_pruefen(["tests/test_graph_stopp.py"], fm.einzel_ok_lesen(pfad), HASH)[0]
    assert not fm.einzel_ok_vermerken(ziel, NULL, 1, 0, "h", pfad)  # roter Lauf schreibt nichts
    assert not fm.sperre_pruefen(["tests/test_graph_stopp.py"], fm.einzel_ok_lesen(pfad), HASH)[0]


def test_freigabe_an_datei_hash_gebunden(tmp_path):
    pfad = tmp_path / "einzel_ok.json"
    fm.einzel_ok_vermerken("tests/x.py::t", NULL, 0, 0, "alt", pfad)
    daten = fm.einzel_ok_lesen(pfad)
    assert fm.sperre_pruefen(["tests/x.py"], daten, lambda d: "alt")[0]
    ok, meldung = fm.sperre_pruefen(["tests/x.py"], daten, lambda d: "neu")
    assert not ok and "veraltet" in meldung


def test_datei_hash_ist_sha256_des_inhalts(tmp_path):
    (tmp_path / "t.py").write_bytes(b"abc")
    assert fm.datei_hash("t.py", tmp_path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_ketten_stufe_ergaenzt_kette_leitet_weiter_und_endet_bei_none():
    a, b = queue.Queue(), queue.Queue()
    a.put({"pid": 5, "hwnd": 1})
    a.put({"pid": 0, "hwnd": 2})
    a.put(None)
    fm.ketten_stufe(a, b, lambda pid: [{"pid": pid, "name": "x", "cmdline": []}])
    e1, e2, ende = b.get_nowait(), b.get_nowait(), b.get_nowait()
    assert e1["kette"][0]["pid"] == 5
    assert e2["kette"] == []                 # PID 0: nichts zu lesen
    assert ende is None


def test_hwnd_wiederverwendung_create_destroy_create_zaehlt_zweimal():
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    assert f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_CREATE, True) == (1, True)
    assert f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_DESTROY, True) == (1, False)   # Zahl sinkt nicht
    assert f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_CREATE, True) == (2, True)     # neues Fenster, neu berichtet


def test_create_dann_show_gleicher_hwnd_zaehlt_einmal():
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    assert f.verarbeite(5, K, False, False, 1, fm.EVENT_OBJECT_CREATE, True) == (0, False)
    assert f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_SHOW, True) == (1, True)


def test_create_ohne_destroy_zaehlt_neu_sichere_richtung():
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_CREATE, True)
    assert f.verarbeite(5, K, False, True, 1, fm.EVENT_OBJECT_CREATE, True)[0] == 2


def test_unklassifizierbar_zaehlt_wiederverwendetes_handle_erneut_nach_destroy():
    f = fm.Ereignisfilter()
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True)
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_DESTROY, True)
    f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True)
    assert f.unklassifizierbar == 2


def test_nur_fensterereignisse_selbst_werden_gewertet():
    assert fm.ist_fensterereignis(0x1234, 0, 0)
    assert not fm.ist_fensterereignis(0, 0, 0)            # kein Handle
    assert not fm.ist_fensterereignis(0x1234, -8, 0)      # OBJID_CARET
    assert not fm.ist_fensterereignis(0x1234, -9, 0)      # OBJID_CURSOR
    assert not fm.ist_fensterereignis(0x1234, 0, 3)       # Kind-Element


def test_unlesbares_show_zaehlt_immer_auch_ohne_job_start_und_macht_nicht_entscheidbar():
    """Audit 13 (a): Job-Start bei 100, unlesbares SHOW bei 103 (ausserhalb des Zuordnungsfensters) zaehlt trotzdem."""
    b = fm.Startbuch()
    b.erfassen(1, "conhost.exe", 100.0)
    assert not b.start_vor(103.0)                                   # ausserhalb ZUORDNUNG_FENSTER_S
    f = fm.Ereignisfilter()
    assert f.verarbeite(9, None, False, False, 0, fm.EVENT_OBJECT_SHOW, b.start_vor(103.0), zeit=103.0) == (1, False)
    assert f.unklassifizierbar == 1
    assert fm.gesamt_exit(NULL, False, 0, f.unklassifizierbar) != 0


def test_show_gilt_als_sichtbar_auch_wenn_beim_rueckruf_unsichtbar_und_erscheint_im_bericht():
    """Audit 13 (b): unsichtbares CREATE, dann SHOW mit sichtbar=False beim Rueckruf -> zaehlt 1 und wird berichtet."""
    f = fm.Ereignisfilter()
    K = "ConsoleWindowClass"
    assert f.verarbeite(1, K, False, False, 5, fm.EVENT_OBJECT_CREATE, None) == (0, False)
    assert f.verarbeite(1, K, False, False, 5, fm.EVENT_OBJECT_SHOW, None) == (1, True)
    assert f.verarbeite(1, K, False, False, 5, fm.EVENT_OBJECT_SHOW, None) == (1, False)


def test_lesbares_create_dann_unlesbares_show_desselben_hwnd_zaehlt_einmal():
    """Audit 13 (c): eine gemeinsame Menge gezaehlter Handles."""
    f = fm.Ereignisfilter()
    assert f.verarbeite(1, "ConsoleWindowClass", False, True, 5, fm.EVENT_OBJECT_CREATE, None)[0] == 1
    assert f.verarbeite(1, None, False, False, 0, fm.EVENT_OBJECT_SHOW, None)[0] == 1
    assert f.unklassifizierbar == 0


def test_unlesbares_create_dann_lesbares_show_schliesst_nie_gezeigt():
    f = fm.Ereignisfilter()
    f.verarbeite(1, None, False, False, 0, fm.EVENT_OBJECT_CREATE, None)
    assert f.unlesbar_nie_gezeigt == 1
    assert f.verarbeite(1, "ConsoleWindowClass", False, False, 5, fm.EVENT_OBJECT_SHOW, None)[0] == 1
    assert f.unlesbar_nie_gezeigt == 0


def test_neues_unlesbares_create_setzt_gezaehlt_zurueck():
    f = fm.Ereignisfilter()
    f.verarbeite(1, None, False, False, 0, fm.EVENT_OBJECT_SHOW, None)
    f.verarbeite(1, None, False, False, 0, fm.EVENT_OBJECT_CREATE, None)               # DESTROY verpasst, Handle wiederverwendet
    assert f.verarbeite(1, None, False, False, 0, fm.EVENT_OBJECT_SHOW, None)[0] == 2


def test_mitlaufen_nennt_alle_zahlen_in_zeile_und_json(monkeypatch, capsys):
    """Audit 13 (d): Ausgabezeile und JSON des Modus mitlaufen."""
    class Fake:
        fenster = []

        def __init__(self, *a):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def zahlen(self):
            return {"hook": 3, "repo": 0, "unzugeordnet": 0}

        def unklassifizierbar(self):
            return 2

        def unlesbar_nie_gezeigt(self):
            return 5

        def schwelle_ereignisse(self):
            return []
    geschrieben = {}
    monkeypatch.setattr(fm, "Faenger", Fake)
    monkeypatch.setattr(fm, "fenster_prozesse", lambda: ("", None))
    monkeypatch.setattr(fm, "bericht_schreiben", lambda daten, name: geschrieben.update(daten) or "x.json")
    args = type("A", (), {"dauer_min": 0})()
    rc = fm.modus_mitlaufen(args)
    ausgabe = capsys.readouterr().out
    assert "repo=0 unzugeordnet=0 hook=3 unklassifizierbar=2 unlesbar_nie_gezeigt=5" in ausgabe
    assert geschrieben["unklassifizierbar"] == 2 and geschrieben["unlesbar_nie_gezeigt"] == 5
    assert rc == 1                                                  # unklassifizierbar > 0: nicht entscheidbar


def test_startbuch_zeitfenster_vor_dem_ereignis():
    b = fm.Startbuch()
    b.erfassen(10, "conhost.exe", 100.0)
    assert b.start_vor(101.5)                     # 1,5 s davor
    assert b.start_vor(102.0)                     # genau 2 s
    assert not b.start_vor(102.1)                 # zu lange her
    assert not b.start_vor(99.9)                  # Start NACH dem Ereignis zaehlt nicht


def test_startbuch_nur_konsolen_programme():
    b = fm.Startbuch()
    b.erfassen(11, "python.exe", 100.0)
    assert b.start_vor(101.0) and not b.start_vor(101.0, nur_konsolen=True)
    b.erfassen(12, "OpenConsole.exe", 100.5)
    assert b.start_vor(101.0, nur_konsolen=True)


def test_job_zuordnung_windows_terminal_wird_repo_nur_mit_konsolenstart():
    b = fm.Startbuch()
    assert fm.job_zuordnung("unzugeordnet", "CASCADIA_HOSTING_WINDOW_CLASS", 101.0, b) == "unzugeordnet"
    b.erfassen(12, "conhost.exe", 100.0)
    assert fm.job_zuordnung("unzugeordnet", "CASCADIA_HOSTING_WINDOW_CLASS", 101.0, b) == "repo"
    assert fm.job_zuordnung("unzugeordnet", "Notepad", 101.0, b) == "unzugeordnet"       # keine Fang-Klasse
    assert fm.job_zuordnung("hook", "ConsoleWindowClass", 101.0, b) == "hook"            # nie ueberschrieben
    assert fm.job_zuordnung("repo", "ConsoleWindowClass", 101.0, b) == "repo"
    assert fm.job_zuordnung("unzugeordnet", "ConsoleWindowClass", 200.0, b) == "unzugeordnet"
    assert fm.job_zuordnung("unzugeordnet", "ConsoleWindowClass", 101.0, None) == "unzugeordnet"


class _Win32Attrappe:
    """Attrappen fuer ctypes/wintypes/win32gui des Faengers (kein Hook, kein Prozess)."""

    class DWORD:
        def __init__(self, v=0):
            self.value = v

    def __init__(self, klassen, pids, sichtbar):
        self.klassen, self.pids, self.sichtbar_set = klassen, pids, sichtbar
        outer = self

        class User32:
            def GetWindowThreadProcessId(self, hwnd, ref):  # noqa: N802
                ref.value = outer.pids.get(hwnd, 0)

            def IsWindowVisible(self, hwnd):  # noqa: N802
                return hwnd in outer.sichtbar_set

        class Windll:
            user32 = User32()

        self.windll = Windll()
        self.error = type("Fehler", (Exception,), {})

    def byref(self, x):
        return x

    def GetClassName(self, hwnd):  # noqa: N802
        if hwnd not in self.klassen:
            raise self.error("weg")
        return self.klassen[hwnd]


def _faenger_attrappe(win, startbuch=None, im_job=None, bei_schwelle=None):
    import threading
    f = object.__new__(fm.Faenger)
    f._ct = f._wt = f._wg = win
    f._fenster_fehler = win.error
    f._im_job = im_job
    f._startbuch = startbuch
    f._filter = fm.Ereignisfilter()
    f._queue_a = queue.Queue()
    f._lock = threading.Lock()
    f._bei_schwelle = bei_schwelle
    f._schwelle_gemeldet = False
    return f


def test_ereignis_pfad_create_show_destroy_und_schwelle_mit_attrappen():
    win = _Win32Attrappe({1: "ConsoleWindowClass", 2: "CASCADIA_HOSTING_WINDOW_CLASS", 3: "ConsoleWindowClass"},
                         {1: 11, 2: 12, 3: 13}, {1, 2, 3})
    ausgeloest = []
    f = _faenger_attrappe(win, bei_schwelle=lambda: ausgeloest.append(True))
    for h in (1, 2):
        f._ereignis(h, fm.EVENT_OBJECT_CREATE)
    assert not ausgeloest and f._queue_a.qsize() == 2
    f._ereignis(1, fm.EVENT_OBJECT_DESTROY)                     # kein TypeError, zaehlt nicht
    f._ereignis(3, fm.EVENT_OBJECT_CREATE)                      # dritte Zaehlung -> Schwelle
    assert ausgeloest == [True]
    assert f._queue_a.get_nowait()["klasse"] == "ConsoleWindowClass"


def test_ereignis_pfad_unlesbares_fenster_create_nie_gezeigt_show_zaehlt():
    win = _Win32Attrappe({}, {}, set())                           # GetClassName schlaegt fehl, PID 0
    b = fm.Startbuch()
    f = _faenger_attrappe(win, startbuch=b)
    f._ereignis(9, fm.EVENT_OBJECT_CREATE)
    assert f._filter.unlesbar_nie_gezeigt == 1 and f._filter.unklassifizierbar == 0
    f._ereignis(9, fm.EVENT_OBJECT_SHOW)                          # ohne Job-Start: zaehlt trotzdem (Audit 13)
    assert f._filter.unklassifizierbar == 1 and f._filter.unlesbar_nie_gezeigt == 0


def test_schwelle_ereignisse_haelt_gezaehlte_und_unsichtbare_eintraege():
    """Jeder Eintrag traegt `gezaehlt`; genau die gezaehlten erhoehen die Schwellenzahl. DESTROY, fremde Klassen und
    unlesbares CREATE ohne SHOW steht mit gezaehlt=False drin."""
    K = "ConsoleWindowClass"
    f = fm.Ereignisfilter()
    f.verarbeite(1, K, False, False, 11, fm.EVENT_OBJECT_CREATE, True, zeit=10.0)            # unsichtbar: Eintrag, zaehlt nicht
    assert f.letzter_eintrag["pid"] == 11 and f.letzter_eintrag["gezaehlt"] is False
    f.verarbeite(1, K, False, True, 11, fm.EVENT_OBJECT_SHOW, True, zeit=11.0)               # sichtbar geworden: zaehlt
    f.verarbeite(2, "Notepad", False, True, 12, fm.EVENT_OBJECT_SHOW, True, zeit=12.0)       # fremde Klasse
    f.verarbeite(3, None, False, False, 0, fm.EVENT_OBJECT_CREATE, False, zeit=13.0)         # unlesbar ohne SHOW: Eintrag, zaehlt nicht
    f.verarbeite(1, K, False, True, 11, fm.EVENT_OBJECT_DESTROY, True, zeit=14.0)            # DESTROY
    f.verarbeite(4, None, False, False, 0, fm.EVENT_OBJECT_SHOW, True, zeit=15.0)            # unlesbar + SHOW: zaehlt
    n, _ = f.verarbeite(5, K, False, True, 13, fm.EVENT_OBJECT_CREATE, True, zeit=16.0)
    assert n == 3
    liste = f.schwelle_ereignisse
    assert sum(e["gezaehlt"] for e in liste) == n
    assert [(e["zeit"], e["ereignis"], e["hwnd"], e["fensterklasse"], e["pid"], e["art"], e["gezaehlt"]) for e in liste] == [
        (10.0, "CREATE", 1, K, 11, "fenster", False),
        (11.0, "SHOW", 1, K, 11, "fenster", True),
        (13.0, "CREATE", 3, "unlesbar", 0, "unklassifizierbar", False),
        (15.0, "SHOW", 4, "unlesbar", 0, "unklassifizierbar", True),
        (16.0, "CREATE", 5, K, 13, "fenster", True)]


def test_unsichtbares_gezaehltes_fenster_kommt_mit_kette_und_klasse_in_den_bericht():
    """Wurzel des E1-Befunds: ein nie sichtbares Fenster (zaehlt nicht, `gezaehlt: false`) erschien nirgends im
    Bericht; jetzt steht es in `schwelle_ereignisse` (Kette, Prozessname, Klasse, lebte_beim_rueckruf), `fenster`
    bleibt unberuehrt."""
    win = _Win32Attrappe({1: "ConsoleWindowClass"}, {1: 11}, set())     # unsichtbar
    f = _faenger_attrappe(win)
    f.marker = ("pytest",)
    f.fenster = []
    f._fehler = None
    f._queue_b = queue.Queue()
    f._ereignis(1, fm.EVENT_OBJECT_CREATE)
    e = f._queue_a.get_nowait()
    assert e["schwelle_eintrag"] is not None and e["berichten"] is False
    f._queue_a.put(e)
    f._queue_a.put(None)
    fm.ketten_stufe(f._queue_a, f._queue_b, lambda pid: [{"pid": pid, "name": "python.exe", "cmdline": ["python", "-m", "pytest"]}])
    f._arbeiter()
    assert f.fenster == []
    [s] = f.schwelle_ereignisse()
    assert (s["ereignis"], s["fensterklasse"], s["pid"], s["prozessname"], s["klasse"], s["lebte_beim_rueckruf"]) == (
        "CREATE", "ConsoleWindowClass", 11, "python.exe", "repo", True)


def test_startbuch_kuerzlich_juengste_vor_dem_ereignis_mit_befehlszeile():
    b = fm.Startbuch()
    for i in range(7):
        b.erfassen(i, "Python.exe", 100.0 + i, f"python skript{i}.py")
    b.erfassen(99, "cmd.exe", 120.0, "cmd /c nach_dem_ereignis")
    liste = b.kuerzlich(106.5)
    assert [e["pid"] for e in liste] == [6, 5, 4, 3, 2]            # nur Start <= Ereigniszeit, juengste 5
    assert liste[0]["cmdline"] == "python skript6.py" and liste[0]["name"] == "python.exe"
    assert b.start_vor(106.5)                                        # bestehende Abfrage unveraendert


def test_nachfahren_erfasst_befehlszeile_beim_ersten_sehen():
    import os
    b = fm.Startbuch()
    nf = fm.Nachfahren(os.getpid(), b)
    nf.erfassen()
    e = nf.bekannt[os.getpid()]
    assert "python" in e["name"].lower() and e["cmdline"] and e["cmdline"] != "?"
    assert any(x["pid"] == os.getpid() and x["cmdline"] == e["cmdline"] for x in b.kuerzlich(e["create_time"] + 1))


def test_kuerzlich_wird_im_rueckruf_gebildet_und_geht_in_den_schwellen_eintrag():
    import time
    win = _Win32Attrappe({1: "ConsoleWindowClass"}, {1: 11}, {1})
    b = fm.Startbuch()
    b.erfassen(5, "pwsh.exe", time.time() - 1.0, "pwsh -c tokens")
    b.erfassen(6, "spaeter.exe", time.time() + 100.0, "kommt nach dem Ereignis")
    f = _faenger_attrappe(win, startbuch=b)
    f.marker = ("pytest",)
    f.fenster = []
    f._fehler = None
    f._queue_b = queue.Queue()
    f._ereignis(1, fm.EVENT_OBJECT_CREATE)
    e = f._queue_a.get_nowait()
    assert [x["pid"] for x in e["kuerzlich"]] == [5]                # zum Ereigniszeitpunkt, ohne spaeteren Start
    f._queue_a.put(e)
    f._queue_a.put(None)
    fm.ketten_stufe(f._queue_a, f._queue_b, lambda pid: [])
    f._arbeiter()
    assert f.fenster[0]["kuerzlich"][0]["cmdline"] == "pwsh -c tokens"
    assert f.schwelle_ereignisse()[0]["kuerzlich"][0]["cmdline"] == "pwsh -c tokens"


def test_kuerzlich_quelle_ereignis_mit_startbuch_und_arbeiter_ohne():
    """Audit 14: im Modus mitlaufen (ohne Startbuch) wird `kuerzlich` erst im Arbeiter gebildet und so gekennzeichnet."""
    import time
    b = fm.Startbuch()
    b.erfassen(5, "pwsh.exe", time.time() - 1.0, "pwsh -c tokens")
    win = _Win32Attrappe({1: "ConsoleWindowClass"}, {1: 11}, {1})
    f = _faenger_attrappe(win, startbuch=b)
    f._ereignis(1, fm.EVENT_OBJECT_CREATE)
    assert f._queue_a.get_nowait()["kuerzlich_quelle"] == "ereignis"

    win2 = _Win32Attrappe({1: "ConsoleWindowClass"}, {1: 11}, {1})
    g = _faenger_attrappe(win2, startbuch=None)
    g.marker = ("pytest",)
    g.fenster = []
    g._fehler = None
    g._queue_b = queue.Queue()
    g._kuerzlich = lambda: [{"pid": 7, "name": "x", "cmdline": [], "start": 1.0}]
    g._ereignis(1, fm.EVENT_OBJECT_CREATE)
    e = g._queue_a.get_nowait()
    assert e["kuerzlich_quelle"] is None
    g._queue_a.put(e)
    g._queue_a.put(None)
    fm.ketten_stufe(g._queue_a, g._queue_b, lambda pid: [])
    g._arbeiter()
    assert g.fenster[0]["kuerzlich_quelle"] == "arbeiter"
    assert g.schwelle_ereignisse()[0]["kuerzlich_quelle"] == "arbeiter"


def test_unlesbares_fenster_fremder_pid_ohne_show_nie_gezeigt_mit_show_unklassifizierbar():
    """Audit 14: bekannte PID ausserhalb des Jobs verhaelt sich wie PID 0."""
    f = fm.Ereignisfilter()
    assert f.verarbeite(9, None, False, False, 4711, fm.EVENT_OBJECT_CREATE, None) == (0, False)
    assert f.unlesbar_nie_gezeigt == 1 and f.unklassifizierbar == 0
    assert [e["gezaehlt"] for e in f.schwelle_ereignisse] == [False]
    assert f.verarbeite(9, None, False, False, 4711, fm.EVENT_OBJECT_SHOW, None) == (1, False)
    assert f.unlesbar_nie_gezeigt == 0 and f.unklassifizierbar == 1
    assert f.schwelle_ereignisse[-1]["gezaehlt"] is True
