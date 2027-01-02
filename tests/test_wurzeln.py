# -*- coding: utf-8 -*-
"""Tests fuer den Wurzel-Aufloeser (SYS-BAUSYSTEM-01 S0-2).

Geprueft wird, was der Wurzel-Vertrag zusagt: ein Fall je Wurzel, die
Vorrang-Kette Parameter > Umgebung > Vorgabe, und die BENANNTE Ausnahme —
`control_root` hat keinen Umgebungs-Weg.
"""
import ast
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Tests bauen echte Git-Repos im Wegwerf-Ordner und starten Python und git als Kindprozesse (frischer Prozess fuer die Wurzel-Bestimmung beim Laden); eine Attrappe belegte die Git-Grenze nicht",
    zustaendig="ticket-1301",
)

_HIER = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(os.path.dirname(_HIER), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import wurzeln as w  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

from _ort_hilfe import REPO, frisch, ohne_orte  # noqa: E402
from _ort_hilfe import PROBE_ORT  # noqa: E402

@pytest.fixture(scope="module")
def _neutraler_arbeitsbaum(tmp_path_factory):
    """Allgemeiner Wurzel-Vertrag an einem echten fremden Git-Baum."""
    haupt = _bestand(tmp_path_factory.mktemp("wurzel_vertrag") / "Werkstatt")
    (haupt / "tests").mkdir()
    return haupt


@pytest.fixture(autouse=True)
def _ohne_orts_einstellung(monkeypatch, _neutraler_arbeitsbaum):
    """Eine am Rechner gesetzte Ort-Einstellung darf keinen Test verschieben
    (auch nicht die Kindprozesse, die `os.environ` erben)."""
    for name in ("KS_SYSTEM_ORT", "KS_PAPIER_ROOT"):
        monkeypatch.delenv(name, raising=False)
    # V7: Keine Pruefung abschwaechen: Die allgemeinen Vorgabe-Tests brauchen
    # einen fremden Git-Baum, nicht den echten ks-bau-Ticketbaum mit Pflicht-
    # Papier. Git und Papier-Schutz bleiben echt; Erwartungen unveraendert.
    # _HIER ist hier nur der Test-CWD; _SCRIPTS und __file__ bleiben am Code.
    monkeypatch.chdir(_neutraler_arbeitsbaum)
    monkeypatch.setattr(sys.modules[__name__], "_HIER",
                        str(_neutraler_arbeitsbaum / "tests"))


# W9.12: _git_toplevel -> workspace_root; _finde_bau_system_standort ->
# systemorte -> herzschlag_runner; wurzeln bleibt stdlib + code_root.
# Beruehrt: wurzeln.py, diese Tests, herzschlag_runner.py, dessen Tests und
# docs/tech/scripts/16_herzschlag.md. Weitere Schreiber/Schema-Aenderungen: leer.
# Verify RED: bisher fehlt CREATE_NO_WINDOW an beiden Git-Starts.
def test_git_toplevel_startet_ohne_fenster(monkeypatch, tmp_path):
    # Windows-Start auch auf Nicht-Windows am subprocess-Rand pruefen.
    monkeypatch.setattr(w, "_GIT_FENSTERLOS", {"creationflags": 0x08000000})
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout=str(tmp_path), stderr="")

    monkeypatch.setattr(w.subprocess, "run", run)
    assert w._git_toplevel(str(tmp_path)) == w._norm(str(tmp_path))
    assert len(aufrufe) == 1
    assert aufrufe[0][1].get("creationflags", 0) == 0x08000000


def test_git_toplevel_mit_umlaut_im_ordner(tmp_path):
    # V1: Die Zeichentabelle entsteht beim Prozessstart; -X utf8=0 ist noetig.
    # 60 s wie die vorhandenen Python-Proben; H6: Hänger wird roter Test.
    repo = tmp_path / "Ort für KS ö"
    repo.mkdir()
    init = subprocess.run(
        ["git", "-C", str(repo), "init"], env=w._git_umgebung(),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert init.returncode == 0, init.stderr
    probe = '''
import sys
sys.path.insert(0, sys.argv[1])
import wurzeln as w
erwartet = w._norm(sys.argv[2])
ist = w._git_toplevel(sys.argv[2])
assert ist == erwartet, (ascii(ist), ascii(erwartet))
'''
    out = subprocess.run(
        [sys.executable, "-B", "-X", "utf8=0", "-c", probe, _SCRIPTS, str(repo)],
        env=w._git_umgebung(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=60, **verborgen_kwargs())
    assert out.returncode == 0, out.stderr


def test_hauptordner_git_startet_ohne_fenster(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_GIT_FENSTERLOS", {"creationflags": 0x08000000})
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(w.code_root, "repo_root", lambda *a: str(tmp_path))
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        return subprocess.CompletedProcess(
            argv, 0, stdout=str(tmp_path / ".git") + "\n" + str(tmp_path) + "\n", stderr="")

    monkeypatch.setattr(w.subprocess, "run", run)
    assert w._finde_bau_system_standort()[0] == w._norm(str(tmp_path))
    assert len(aufrufe) == 1
    assert aufrufe[0][1].get("creationflags", 0) == 0x08000000


@pytest.mark.parametrize("modul,pfad", [
    ("wurzeln", _SCRIPTS),
    ("scripts.wurzeln", os.path.dirname(_SCRIPTS)),
    ("pfadgenau", os.path.join(_SCRIPTS, "wurzeln.py")),
], ids=["wurzeln", "scripts.wurzeln", "pfadgenau"])
def test_wurzeln_import_beide_wege(modul, pfad):
    # V1: frische isolierte Prozesse decken drei unabhaengige Ladewege ab.
    # Verhalten statt internem Helfer-Attribut; pfadgenau ohne scripts/ im Pfad.
    probe = '''
import importlib.util
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
pfad, name = sys.argv[1:]
if name == 'pfadgenau':
    assert not any(Path(p).resolve() == Path(pfad).parent.resolve() for p in sys.path)
    spec = importlib.util.spec_from_file_location('_ks_test_wurzeln', pfad)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
else:
    sys.path.insert(0, pfad)
    m = importlib.import_module(name)
assert m.DEFAULT_MAIN_ROOT
aufrufe = []
with TemporaryDirectory() as ort:
    Path(ort, '.git').mkdir()
    def run(argv, **kwargs):
        aufrufe.append(kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout=ort + '/.git\\n' + ort + '\\n', stderr='')
    m.subprocess.run = run
    m.code_root.repo_root = lambda *a: ort
    assert m._git_toplevel(ort)
    assert m._finde_bau_system_standort()[0] == m._norm(ort)
assert len(aufrufe) == 2
for kwargs in aufrufe:
    assert kwargs.get('creationflags', 0) == (0x08000000 if os.name == 'nt' else 0)
'''
    out = subprocess.run(
        [sys.executable, "-I", "-B", "-c", probe, pfad, modul],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
        **verborgen_kwargs())
    assert out.returncode == 0, out.stderr


def test_wurzeln_fenster_pruefung_gruen():
    # Naechster Test: test_git_toplevel_startet_ohne_fenster prueft Verhalten,
    # nicht den statischen Nachweis. RED: IfExp-Konstante ist nicht beweisbar.
    import fenster_pruefung as fp

    quelle = Path(_SCRIPTS, "wurzeln.py").read_text(encoding="utf-8")
    assert fp.pruefe_quelle(quelle, range(1, len(quelle.splitlines()) + 1)) == []


# --- Wegwerf-Ort `_runtime/` (SYS-SCHLANK-01 E5d-1, #1399) ------------------


def test_runtime_pfad_liegt_am_wurzel_ordner():
    """`_runtime` direkt am Wurzel-Ordner des Arbeitsbaums, nicht unter `plan/`."""
    p = w.runtime_pfad("X:/baum/ticket-1")
    assert p.as_posix() == "X:/baum/ticket-1/_runtime", p
    assert w.RUNTIME_ORDNER == "_runtime"


def test_runtime_pfad_haengt_teile_an_und_legt_nichts_an(tmp_path):
    """Teile werden angehaengt; der Ordner entsteht NICHT beim Adressbilden.

    Das Anlegen bleibt beim Aufrufer (mancher liest nur) — ein stilles `mkdir`
    waere ein Nebeneffekt beim blossen Adressbilden.
    """
    baum = tmp_path / "baum"
    baum.mkdir()
    p = w.runtime_pfad(baum, "bau_berichte", "W-X.jsonl")
    assert p == baum / "_runtime" / "bau_berichte" / "W-X.jsonl"
    assert not (baum / "_runtime").exists(), "runtime_pfad legt den Ordner an"


def test_runtime_pfad_nimmt_absoluten_und_relativen_wert():
    """Die Wurzel bleibt Sache des Aufrufers: Pfad oder Text, beides geht."""
    assert w.runtime_pfad("/tmp/baum", "x").as_posix() == "/tmp/baum/_runtime/x"
    assert str(w.runtime_pfad("/tmp/baum")) == str(w.Path("/tmp/baum/_runtime"))


@pytest.fixture
def baum(tmp_path):
    """Ein echtes Verzeichnis — der Aufloeser prueft ausdrueckliche Werte."""
    d = tmp_path / "baum"
    d.mkdir()
    return str(d).replace("\\", "/")


@pytest.fixture
def baum2(tmp_path):
    d = tmp_path / "baum2"
    d.mkdir()
    return str(d).replace("\\", "/")


# --- ein Fall je Wurzel ---------------------------------------------------

def test_control_root_vorgabe_ist_veroeffentlichte_fassung():
    r = w.aufloesen(__file__, env={})
    assert r.control_root == w.VEROEFFENTLICHTE_FASSUNG
    assert r.herkunft["control_root"] == w.QUELLE_VORGABE


def test_workspace_root_vorgabe_ist_der_git_baum_um_cwd():
    # Der Set-R-Worktree IST ein Git-Baum — die Vorgabe muss ihn treffen und
    # nicht bei irgendeinem Unterverzeichnis stehenbleiben.
    repo = os.path.dirname(_HIER).replace("\\", "/")
    r = w.aufloesen(__file__, env={}, cwd=_HIER)
    assert r.workspace_root == repo
    assert r.herkunft["workspace_root"] == w.QUELLE_VORGABE


def test_test_root_vorgabe_folgt_dem_workspace_root(baum):
    r = w.aufloesen(__file__, env={}, workspace_root=baum)
    assert r.test_root == baum
    assert r.herkunft["test_root"] == w.QUELLE_VORGABE


def test_state_root_vorgabe_ist_der_hauptordner():
    r = w.aufloesen(__file__, env={})
    assert r.state_root == w.STATE_ROOT_VORGABE
    assert r.herkunft["state_root"] == w.QUELLE_VORGABE


# --- Vorrang: Parameter > Umgebung > Vorgabe ------------------------------

@pytest.mark.parametrize("wurzel,env_name", [
    ("workspace_root", "REPO_ROOT"),
    ("test_root", "KS_TEST_ROOT"),
    ("state_root", "KS_MAIN_ROOT"),
])
def test_parameter_schlaegt_umgebung_schlaegt_vorgabe(wurzel, env_name,
                                                      baum, baum2):
    # 1. Vorgabe
    leer = w.aufloesen(__file__, env={})
    assert getattr(leer, wurzel) not in (baum, baum2)
    assert leer.herkunft[wurzel] == w.QUELLE_VORGABE
    # 2. Umgebung schlaegt Vorgabe
    aus_env = w.aufloesen(__file__, env={env_name: baum})
    assert getattr(aus_env, wurzel) == baum
    assert aus_env.herkunft[wurzel] == w.QUELLE_UMGEBUNG
    # 3. Parameter schlaegt Umgebung
    aus_par = w.aufloesen(__file__, env={env_name: baum}, **{wurzel: baum2})
    assert getattr(aus_par, wurzel) == baum2
    assert aus_par.herkunft[wurzel] == w.QUELLE_PARAMETER


# --- die benannte Ausnahme: control_root kennt keine Umgebung -------------

@pytest.mark.parametrize("name", list(w.ENV_CONTROL_ROOT_VERBOTEN))
def test_control_root_lehnt_den_umgebungs_weg_laut_ab(name, baum):
    with pytest.raises(w.WurzelFehler) as exc:
        w.aufloesen(__file__, env={name: baum})
    # Der Fehler muss den Namen UND den richtigen Weg nennen — sonst raet der
    # Aufrufer, warum sein Wert ignoriert wird.
    assert name in str(exc.value)
    assert "--control-root" in str(exc.value)


def test_control_root_umgebung_wird_nicht_still_geschluckt(baum):
    """Gegenprobe: ohne die Wache waere der Wert einfach verschwunden."""
    with pytest.raises(w.WurzelFehler):
        w.aufloesen(__file__, env={"KS_CONTROL_ROOT": baum})


def test_control_root_parameter_wird_genommen(baum):
    r = w.aufloesen(__file__, env={}, control_root=baum)
    assert r.control_root == baum
    assert r.herkunft["control_root"] == w.QUELLE_PARAMETER


def test_control_root_punkt_geht_ueber_code_root_nicht_ueber_cwd(tmp_path):
    """`--control-root .` heisst „dieser Baum" — bestimmt aus dem Ort der
    aufrufenden Datei, NICHT aus dem Arbeitsverzeichnis (Henne-Ei)."""
    import code_root
    fremd = tmp_path / "ganz_woanders"
    fremd.mkdir()
    r = w.aufloesen(__file__, env={}, control_root=".", cwd=str(fremd))
    assert r.control_root == code_root.repo_root(__file__)
    assert r.control_root != str(fremd).replace("\\", "/")


# --- die zwei Umgebungs-Namen von state_root ------------------------------

def test_state_root_liest_auch_den_zweiten_namen(baum):
    r = w.aufloesen(__file__, env={"MAIN_ROOT": baum})
    assert r.state_root == baum
    assert r.herkunft["state_root"] == w.QUELLE_UMGEBUNG


def test_state_root_widerspruch_wird_gemeldet_nicht_geschluckt(baum, baum2):
    r = w.aufloesen(__file__, env={"KS_MAIN_ROOT": baum, "MAIN_ROOT": baum2})
    assert r.state_root == baum          # erster Name der Liste gewinnt
    assert any("UNEINIG" in m for m in r.meldungen)
    assert any("MAIN_ROOT" in m for m in r.meldungen)


def test_state_root_gleiche_werte_melden_nichts(baum):
    r = w.aufloesen(__file__, env={"KS_MAIN_ROOT": baum, "MAIN_ROOT": baum})
    assert r.state_root == baum
    assert r.meldungen == ()


# --- laut scheitern statt raten -------------------------------------------

@pytest.mark.parametrize("wurzel", ["control_root", "workspace_root",
                                    "test_root", "state_root"])
def test_ausdruecklicher_parameter_ohne_verzeichnis_bricht_ab(wurzel, tmp_path):
    fehlt = str(tmp_path / "gibtsnicht").replace("\\", "/")
    with pytest.raises(w.WurzelFehler) as exc:
        w.aufloesen(__file__, env={}, **{wurzel: fehlt})
    assert wurzel in str(exc.value)


def test_umgebungs_wert_ohne_verzeichnis_bricht_ebenfalls_ab(tmp_path):
    fehlt = str(tmp_path / "gibtsnicht").replace("\\", "/")
    with pytest.raises(w.WurzelFehler) as exc:
        w.aufloesen(__file__, env={"REPO_ROOT": fehlt})
    assert "Umgebung REPO_ROOT" in str(exc.value)


def test_fehlende_vorgabe_meldet_statt_abzubrechen(monkeypatch):
    """Vorgabe ist der dokumentierte Rueckfall — sie darf fehlen, aber nicht
    still fehlen."""
    monkeypatch.setattr(w, "STATE_ROOT_VORGABE", "Z:/gibt/es/nicht")
    r = w.aufloesen(__file__, env={})
    assert r.state_root == "Z:/gibt/es/nicht"
    assert any("state_root" in m and "existiert nicht" in m
               for m in r.meldungen)


# --- Form der Rueckgabe ---------------------------------------------------

# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("roh,erwartet", [
    pytest.param("X:/", "X:/", id="laufwerkswurzel"),       # Laufwerks-Wurzel behaelt ihren Schraegstrich …
    pytest.param("X:\\", "X:/", id="laufwerkswurzel-backslash"),  # … auch in Windows-Schreibweise
    pytest.param("X:/ordner/", "X:/ordner", id="schluss-strich"),
    pytest.param("X:/ordner///", "X:/ordner", id="schluss-striche"),
    ("/", "/"),
    ("", ""),                # aus „nichts" wird KEINE Wurzel
    ("   ", ""),             # nur Leerzeichen ist auch „nichts" (S1-1)
    pytest.param("  X:/ordner  ", "X:/ordner", id="rand-leerzeichen"),
])
def test_norm_macht_aus_der_laufwerkswurzel_kein_laufwerk(roh, erwartet):
    """`X:/` heisst „Wurzel von X", `X:` heisst „aktuelles Verzeichnis auf X".
    Ein abgeschnittener Schraegstrich waere ein stiller Ortswechsel."""
    assert w._norm(roh) == erwartet


@pytest.mark.parametrize("wert", ["", "   ", "scripts", "./scripts", pytest.param("X:", id="laufwerk-relativ")])
def test_unbrauchbare_ausdrueckliche_werte_brechen_ab(wert):
    """Leer, relativ oder laufwerks-relativ ist keine Wurzel — laut ablehnen."""
    with pytest.raises(w.WurzelFehler):
        w.aufloesen(__file__, env={}, workspace_root=wert)


@pytest.mark.parametrize("name", list(w.ENV_CONTROL_ROOT_VERBOTEN))
@pytest.mark.parametrize("leer", ["", "   "])
def test_leer_gesetzte_control_variable_wirkt_nicht_und_sagt_es(name, leer):
    """Audit-Runde 2: der leere Fall war still. Dieselbe Zweiteilung wie bei
    den drei anderen Wurzeln — leer meldet, ein Wert bricht ab."""
    r = w.aufloesen(__file__, env={name: leer})
    assert r.control_root == w.VEROEFFENTLICHTE_FASSUNG
    assert r.herkunft["control_root"] == w.QUELLE_VORGABE
    assert any(name in m and "LEER" in m for m in r.meldungen)


def test_control_variable_mit_wert_bricht_weiterhin_ab(baum):
    with pytest.raises(w.WurzelFehler):
        w.aufloesen(__file__, env={"KS_CONTROL_ROOT": baum})


@pytest.mark.parametrize("roh,erwartet", [
    (None, None),            # nicht gesetzt
    ("", ""),                # gesetzt, leer
    ("   ", ""),             # gesetzt, nur Leerzeichen
    pytest.param(" X:/x ", "X:/x", id="pfad-mit-rand"),      # gesetzt, mit Rand-Leerzeichen
])
def test_env_text_ist_ein_rechenweg_fuer_alle_wachen(roh, erwartet):
    """Audit-Runde 3: zwei Wachen rechneten denselben Wert unterschiedlich aus,
    und dazwischen fiel `None` lautlos durch."""
    env = {} if roh is None and erwartet is None else {"X": roh}
    assert w._env_text(env, "X") == erwartet


@pytest.mark.parametrize("wert", [None, 0, False])
def test_falsy_nicht_text_faellt_nicht_lautlos_durch(wert):
    """Der Test-Naht `env=` kann jeden Typ tragen. Keiner darf still sein."""
    r_oder_fehler = None
    try:
        r_oder_fehler = w.aufloesen(__file__, env={"KS_CONTROL_ROOT": wert})
    except w.WurzelFehler:
        return                                   # laut abgebrochen: in Ordnung
    assert any("KS_CONTROL_ROOT" in m for m in r_oder_fehler.meldungen), (
        "still durchgefallen: %r" % (wert,))


def test_code_root_kaputt_bricht_an_verstaendlicher_stelle(tmp_path,
                                                           monkeypatch):
    """Fehlt oder bricht `code_root.py`, muss der Fehler die Datei NENNEN —
    ein Wurzel-Modul ohne Wurzel-Quelle darf nicht raten (Audit-Runde 2)."""
    leer = tmp_path / "ohne_code_root"
    leer.mkdir()
    monkeypatch.setattr(w, "_HIER", str(leer))
    with pytest.raises((FileNotFoundError, ImportError)) as exc:
        w._lade_code_root()
    assert "code_root.py" in str(exc.value)


def test_leere_umgebungsvariable_wirkt_nicht_und_sagt_es(baum):
    r = w.aufloesen(__file__, env={"REPO_ROOT": ""}, cwd=_HIER)
    assert r.herkunft["workspace_root"] == w.QUELLE_VORGABE
    assert any("REPO_ROOT" in m and "LEER" in m for m in r.meldungen)


def test_import_veraendert_den_suchpfad_des_aufrufers_nicht(monkeypatch):
    """Ein Modul, das beim blossen Import `sys.path` umstellt, waere ein
    globaler Nebeneffekt — und wuerde `code_root` ueber den Namen holen statt
    ueber den Pfad (die A5-Falle).

    Kein reload, weil es die von anderen Modulen gehaltenen Fehlerklassen austauscht.
    """
    import importlib.util
    vorher = list(sys.path)
    spec = importlib.util.spec_from_file_location("_ks_test_wurzeln_suchpfad", w.__file__)
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, modul)
    spec.loader.exec_module(modul)
    assert sys.path == vorher


def test_code_root_kommt_pfadgenau_aus_dem_eigenen_ordner():
    erwartet = os.path.join(_SCRIPTS, "code_root.py").replace("\\", "/")
    assert w.code_root.__file__.replace("\\", "/") == erwartet
    assert w.code_root.__name__ == "_ks_lokal_code_root"


def test_vorgaben_sind_absolute_pfade():
    assert os.path.isabs(w.VEROEFFENTLICHTE_FASSUNG)
    assert os.path.isabs(w.STATE_ROOT_VORGABE)


def test_normalisierung_auf_vorwaerts_schraegstriche(tmp_path):
    d = tmp_path / "mit sub"
    d.mkdir()
    mit_backslash = str(d).replace("/", "\\")
    r = w.aufloesen(__file__, env={}, workspace_root=mit_backslash)
    assert "\\" not in r.workspace_root
    assert not r.workspace_root.endswith("/")


def test_jede_wurzel_hat_eine_herkunft():
    r = w.aufloesen(__file__, env={})
    assert set(r.herkunft) == set(w.WURZEL_NAMEN)
    assert all(v in (w.QUELLE_PARAMETER, w.QUELLE_UMGEBUNG, w.QUELLE_VORGABE)
               for v in r.herkunft.values())


def test_als_zeilen_zeigt_alle_vier_mit_herkunft():
    zeilen = w.aufloesen(__file__, env={}).als_zeilen()
    # 5 statt 4: der Vertrag hat seit W-KSBAU-2 die fuenfte Wurzel papier_root.
    assert len(zeilen) == 5
    for n in w.WURZEL_NAMEN:
        assert any(z.startswith(n) for z in zeilen)


def test_ergebnis_ist_unveraenderlich():
    r = w.aufloesen(__file__, env={})
    with pytest.raises(Exception):
        r.control_root = "X:/woanders"


# --- Anzeige-Lauf ---------------------------------------------------------

def test_main_zeigt_die_vier_wurzeln(capsys):
    rc = w.main([])
    assert rc == 0
    aus = capsys.readouterr().out
    for n in w.WURZEL_NAMEN:
        assert n in aus


def test_main_meldet_den_verbotenen_umgebungs_weg(monkeypatch, baum, capsys):
    monkeypatch.setenv("KS_CONTROL_ROOT", baum)
    rc = w.main([])
    assert rc == 2
    assert "control_root" in capsys.readouterr().err


# --- Bau-System-Ort: ueber Git gefunden (W-ZIELBILD-ORT-1) ----------------
# Gebaut wird je Test ein eigener kleiner Bestand „Werkstatt" mit dem
# Arbeitsordner „Werkstatt_set-r-7" daneben — die Tests haengen damit an
# KEINEM festen Ort und laufen im Hauptordner, im Arbeitsordner und in der
# Pruef-Kopie gleich.

def _git(cwd, *args, env=None):
    """git im Test-Bestand; ohne `env` mit ausgeblendeten Git-Variablen (die
    Tests laufen auch aus Hooks, die GIT_DIR setzen)."""
    out = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True,
                         text=True, encoding="utf-8",
                         env=w._git_umgebung() if env is None else env)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def _ks_baum(ordner):
    """Die zwei Marker, an denen `code_root` einen KS-Baum erkennt."""
    for name in ("scripts", "agents"):
        (ordner / name).mkdir(parents=True)
        (ordner / name / "marker.txt").write_text("x\n", encoding="utf-8")
    return ordner


def _bestand(ordner):
    _ks_baum(ordner)
    _git(ordner, "init", "-b", "main")
    _git(ordner, "config", "user.name", "fixture")
    _git(ordner, "config", "user.email", "fixture@local")
    _git(ordner, "add", ".")
    _git(ordner, "commit", "-m", "M0")
    return ordner


def _ort(pfad):
    return os.path.normcase(os.path.realpath(str(pfad)))


def _start(baum):
    """Ort der Datei `wurzeln.py` in einem Baum (die Datei muss nicht da sein)."""
    return str(baum / "scripts" / "wurzeln.py")


@pytest.fixture
def werkstatt(tmp_path):
    haupt = _bestand(tmp_path / "Werkstatt")
    arbeit = tmp_path / "Werkstatt_set-r-7"
    _git(haupt, "worktree", "add", "--detach", str(arbeit))
    return haupt, arbeit


def test_ort_wird_aus_hauptordner_und_arbeitsordner_gleich_gefunden(werkstatt):
    haupt, arbeit = werkstatt
    aus_haupt = w._finde_bau_system_standort(_start(haupt))
    aus_arbeit = w._finde_bau_system_standort(_start(arbeit))
    assert aus_haupt == aus_arbeit
    main_root, dach, laufwerk = aus_arbeit
    assert _ort(main_root) == _ort(haupt)
    assert "\\" not in main_root and not main_root.endswith("/")
    # Dach und Laufwerk folgen fest aus dem gefundenen Ort (keine Zeichenklasse).
    erwartet = ("", main_root[1:].lower()) if main_root.startswith("/") else (
        main_root[:2].lower(), main_root[3:].lower())
    assert (laufwerk, dach) == erwartet


def test_fremdes_arbeitsverzeichnis_verschiebt_den_ort_nicht(werkstatt, tmp_path,
                                                             monkeypatch):
    haupt, arbeit = werkstatt
    fremd = _bestand(tmp_path / "Fremd")          # cwd IST ein anderer Bestand
    monkeypatch.chdir(fremd)
    assert _ort(w._finde_bau_system_standort(_start(arbeit))[0]) == _ort(haupt)


@pytest.mark.parametrize("variable", ["GIT_DIR", "GIT_COMMON_DIR"])
def test_git_umgebung_auf_fremden_bestand_verschiebt_den_ort_nicht(
        werkstatt, tmp_path, monkeypatch, variable):
    """O10: ohne das Ausblenden nennt derselbe Git-Aufruf den FREMDEN Bestand —
    die Gegenprobe steht im Test, damit er nicht leer gruen ist."""
    haupt, arbeit = werkstatt
    fremd = _bestand(tmp_path / "Fremd")
    monkeypatch.setenv(variable, str(fremd / ".git"))
    roh = _git(arbeit, "rev-parse", "--path-format=absolute",
               "--git-common-dir", env=dict(os.environ))
    assert _ort(roh) == _ort(fremd / ".git")                  # Gegenprobe
    assert _ort(w._finde_bau_system_standort(_start(arbeit))[0]) == _ort(haupt)
    assert os.environ[variable] == str(fremd / ".git")  # Prozess unveraendert


def test_git_dir_auf_den_eigenen_bestand_bleibt_richtig(werkstatt, monkeypatch):
    """Hook-Fall: Git setzt GIT_DIR auf den eigenen Verwaltungs-Ordner."""
    haupt, arbeit = werkstatt
    monkeypatch.setenv("GIT_DIR", _git(arbeit, "rev-parse", "--absolute-git-dir"))
    assert _ort(w._finde_bau_system_standort(_start(arbeit))[0]) == _ort(haupt)


def test_git_umgebung_blendet_alle_leck_variablen_aus(monkeypatch):
    for name in w._GIT_LEAK_VARS:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("KS_NICHT_GIT", "bleibt")
    env = w._git_umgebung()
    assert not set(w._GIT_LEAK_VARS) & set(env)
    assert env["KS_NICHT_GIT"] == "bleibt"
    assert {"GIT_DIR", "GIT_COMMON_DIR"} <= set(w._GIT_LEAK_VARS)


def test_vermerk_im_git_ordner_gilt_statt_des_gefundenen_orts(werkstatt, tmp_path):
    """O9, die benannte Ausnahme: traegt der Git-Ordner einen Vermerk, gilt
    dessen Inhalt — fuer den Hauptordner wie fuer jeden Arbeitsbaum daran."""
    haupt, arbeit = werkstatt
    echt = tmp_path / "Echter_Hauptordner"
    echt.mkdir()
    genannt = str(echt).replace("\\", "/")
    (haupt / ".git" / w.HAUPTORDNER_VERMERK).write_text(genannt + "\n",
                                                        encoding="utf-8")
    for baum in (haupt, arbeit):
        main_root, dach, laufwerk = w._finde_bau_system_standort(_start(baum))
        assert main_root == genannt
        erwartet = ("", genannt[1:].lower()) if genannt.startswith("/") else (
            genannt[:2].lower(), genannt[3:].lower())
        assert (laufwerk, dach) == erwartet


@pytest.mark.parametrize("inhalt", ["", "   \n", "relativ/ordner",
                                    "{tmp}/gibt_es_nicht", "{tmp}/datei.txt"])
def test_leerer_oder_kaputter_vermerk_bricht_laut_ab(werkstatt, tmp_path, inhalt):
    """Vorhanden-aber-unbrauchbar ist KEIN „dann eben der gefundene Ort"."""
    haupt, arbeit = werkstatt
    (tmp_path / "datei.txt").write_text("x", encoding="utf-8")
    inhalt = inhalt.replace("{tmp}", str(tmp_path).replace("\\", "/"))
    (haupt / ".git" / w.HAUPTORDNER_VERMERK).write_text(inhalt, encoding="utf-8")
    with pytest.raises(w.StandortRegisterFehler) as exc:
        w._finde_bau_system_standort(_start(arbeit))
    assert w.HAUPTORDNER_VERMERK in str(exc.value)


def test_ohne_git_bestand_bricht_das_finden_laut_ab(tmp_path, monkeypatch):
    # Die Suche darf nicht in einen Bestand UM den Temp-Ordner hineinlaufen.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    kopie = _ks_baum(tmp_path / "nur_dateien")
    with pytest.raises(w.StandortRegisterFehler) as exc:
        w._finde_bau_system_standort(_start(kopie))
    text = str(exc.value)
    assert "Hauptordner nicht bestimmbar" in text and "2.31.0" in text
    assert "01_Agent" not in text and "Bau_System" not in text


def test_ks_baum_ohne_git_in_fremdem_bestand_bricht_laut_ab(tmp_path):
    """Audit R1: eine KS-Baum-Kopie OHNE eigenes Git als Unterordner eines
    fremden Bestands darf nicht still dessen Ordner als Hauptordner nennen."""
    aussen = tmp_path / "Aussen_Repo"
    aussen.mkdir()
    _git(aussen, "init", "-b", "main")
    innen = _ks_baum(aussen / "unterordner" / "ks_kopie")
    # Gegenprobe: Git selbst findet von innen den Aussen-Bestand.
    assert _ort(_git(innen, "rev-parse", "--show-toplevel")) == _ort(aussen)
    with pytest.raises(w.StandortRegisterFehler) as exc:
        w._finde_bau_system_standort(_start(innen))
    text = str(exc.value)
    assert "Hauptordner nicht bestimmbar" in text
    # beide Pfade stehen im Text: der eigene Baum und der Kopf laut Git
    assert "unterordner/ks_kopie" in text and "Aussen_Repo" in text


def _erkenner_im_frischen_prozess(scripts, ausdruck):
    out = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import wurzeln as w; "
         "print(repr((%s)))" % ausdruck, str(scripts)],
        capture_output=True, text=True, encoding="utf-8", env=w._git_umgebung())
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_ordnername_mit_regex_zeichen_wird_woertlich_erkannt(tmp_path):
    """Audit R1: der gefundene Pfad geht in ein Regex. Klammern, Leerzeichen
    und Punkt im Hauptordner-Namen duerfen keinen aehnlich benannten fremden
    Ordner mit-treffen (die Set-Ordner sind mit W-ABBAU-11 entfallen; der
    Prefix-Erkenner kennt nur den Hauptordner)."""
    haupt = tmp_path / "01_Agent (Kopie).v2"
    (haupt / "scripts").mkdir(parents=True)
    (haupt / "agents").mkdir()
    (haupt / "agents" / "marker.txt").write_text("x\n", encoding="utf-8")
    for rel in ("wurzeln.py", "code_root.py"):
        shutil.copyfile(os.path.join(_SCRIPTS, rel), haupt / "scripts" / rel)
    _git(haupt, "init", "-b", "main")
    aus = _erkenner_im_frischen_prozess(
        haupt / "scripts",
        "w.DEFAULT_MAIN_ROOT, "
        "[bool(w.worktree_prefix_re().match(p)) for p in ("
        " w.DEFAULT_MAIN_ROOT + '/x', w.DEFAULT_MAIN_ROOT + '/scripts/y')], "
        "[bool(w.worktree_prefix_re().match(p)) for p in ("
        " w.DEFAULT_MAIN_ROOT.replace('.v2', 'Xv2') + '/x', "
        " w.DEFAULT_MAIN_ROOT.replace(' (Kopie)', ' Kopie') + '/x', "
        " w.DEFAULT_MAIN_ROOT.replace(' (Kopie).v2', '') + '/x')]")
    main_root, eigen, fremd = ast.literal_eval(aus)
    assert _ort(main_root) == _ort(haupt)
    assert eigen == [True, True]
    assert fremd == [False, False, False]


@pytest.mark.parametrize("fehler", [
    FileNotFoundError("git"),
    subprocess.TimeoutExpired(cmd="git", timeout=w.GIT_FINDE_TIMEOUT),
])
def test_git_fehlt_oder_haengt_bricht_laut_ab(werkstatt, monkeypatch, fehler):
    def _kaputt(*_a, **_k):
        raise fehler
    monkeypatch.setattr(w.subprocess, "run", _kaputt)
    with pytest.raises(w.StandortRegisterFehler) as exc:
        w._finde_bau_system_standort(_start(werkstatt[1]))
    assert "git nicht ausfuehrbar" in str(exc.value)


def test_die_vorgaben_sind_der_gefundene_ort(monkeypatch):
    """Am Ort DIESES Baums: eine Quelle, drei Namen — und der gefundene Ort
    fuehrt die Erkenner an."""
    import importlib.util
    import wurzeln as w

    # Die Fixture neutralisiert die Orts-Umgebung erst nach dem Erstimport;
    # eine eigene Kopie berechnet auch die Lade-Konstanten ohne diese Vorgaben.
    spec = importlib.util.spec_from_file_location("_ks_test_wurzeln_vorgaben", w.__file__)
    w = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, w)
    spec.loader.exec_module(w)
    main_root, dach, laufwerk = w._finde_bau_system_standort()
    assert w.DEFAULT_MAIN_ROOT == main_root
    assert w.VEROEFFENTLICHTE_FASSUNG == main_root
    assert w.STATE_ROOT_VORGABE == main_root
    assert w.BAU_SYSTEM_DACH == dach
    assert w._PRODUKTIONS_MAIN_ROOTS[0] == main_root
    # woertlich geschuetzt: das Dach ist Teil eines Regex (worktree_prefix_re)
    assert w._WORKTREE_DAECHER[0] == (re.escape(laufwerk), re.escape(dach))
    assert w.ist_produktions_main_root(main_root) == main_root


@pytest.mark.parametrize("main,dach,drive", [
    ("/home/user/repo", "home/user/repo", ""),
    pytest.param("X:/Ablage/Repo", "ablage/repo", "x:", id="laufwerksform"),
])
def test_standort_posix_und_windows_als_zeichenketten(monkeypatch, main, dach, drive):
    from types import SimpleNamespace
    monkeypatch.setattr(w, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(w.code_root, "repo_root", lambda _: main)
    monkeypatch.setattr(w.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=main + "/.git\n" + main + "\n", stderr=""))
    monkeypatch.setattr(w.os.path, "isdir", lambda _: True)
    monkeypatch.setattr(w, "_lese_hauptordner_vermerk", lambda _: None)
    assert w._finde_bau_system_standort("probe") == (main, dach, drive)
    monkeypatch.setattr(w, "_WORKTREE_DAECHER", ((re.escape(drive), re.escape(dach)),))
    monkeypatch.setattr(w, "_WORKTREE_SYSTEM_ORT",
                        tuple(os.environ.get(n) for n in w.ENV_SYSTEM_ORT))
    muster = w.worktree_prefix_re()
    assert muster.match(main + "/scripts/x.py")
    assert not muster.match(main + "-fremd/scripts/x.py")


@pytest.mark.parametrize("pfad", ["home/user/repo", "./repo", "G:repo", "//host/repo"])
def test_standort_absolute_formen_bleiben_scharf(pfad):
    assert not w._STANDORT_ABSOLUT_RE.match(pfad)


def test_posix_hauptordner_vermerk(monkeypatch):
    from io import StringIO
    from types import SimpleNamespace
    from unittest.mock import patch
    monkeypatch.setattr(w, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(w.os.path, "isdir", lambda _: True)
    with patch("builtins.open", return_value=StringIO("/home/user/repo\n")):
        assert w._lese_hauptordner_vermerk("/home/user/probe/.git") == "/home/user/repo"


@pytest.mark.parametrize("plattform", ["nt", "posix"])
def test_standort_posix_eingaben_nur_unter_posix(monkeypatch, plattform):
    from types import SimpleNamespace
    from io import StringIO
    from unittest.mock import patch
    monkeypatch.setattr(w, "os", SimpleNamespace(**{**vars(os), "name": plattform}))
    monkeypatch.setattr(w.os.path, "isdir", lambda _: True)
    assert w._standort_absolut("/home/user/repo") is (plattform == "posix")
    assert not w._standort_absolut("/")
    with patch("builtins.open", return_value=StringIO("/home/user/repo\n")):
        if plattform == "nt":
            with pytest.raises(w.StandortRegisterFehler, match="kein laufwerks-absolutes"):
                w._lese_hauptordner_vermerk(PROBE_ORT + "/.git")
        else:
            assert w._lese_hauptordner_vermerk("/probe/.git") == "/home/user/repo"


# --- fuenfte Wurzel `papier_root` + Ort-Einstellung (W-KSBAU-2, #3544) ------

def _ordner(pfad):
    pfad.mkdir(parents=True, exist_ok=True)
    return str(pfad).replace("\\", "/")


@pytest.fixture
def ohne_git(tmp_path, monkeypatch):
    """Ein Arbeitsverzeichnis, um das herum Git keinen Baum findet."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return _ordner(tmp_path / "ohne_git")


def test_papier_root_vorrang(tmp_path):
    arbeit, aus_env, aus_par = (_ordner(tmp_path / n) for n in ("a", "b", "c"))
    r = w.aufloesen(__file__, env={}, workspace_root=arbeit)
    assert (r.papier_root, r.herkunft["papier_root"]) == (arbeit, w.QUELLE_VORGABE)
    env = {"KS_PAPIER_ROOT": aus_env}
    r = w.aufloesen(__file__, env=env, workspace_root=arbeit)
    assert (r.papier_root, r.herkunft["papier_root"]) == (aus_env, w.QUELLE_UMGEBUNG)
    r = w.aufloesen(__file__, env=env, workspace_root=arbeit, papier_root=aus_par)
    assert (r.papier_root, r.herkunft["papier_root"]) == (aus_par, w.QUELLE_PARAMETER)
    assert r.workspace_root == arbeit            # Papier-Ort verschiebt nur sich


def test_papier_root_aus_einstellung_findet_papiere(tmp_path, ohne_git):
    """Beispiel 2: Ort der Werkstatt in der Einstellung aendern."""
    for name in ("ort1", "ort2"):
        vorhaben = tmp_path / name / "Bau_System" / "docs" / "vorhaben"
        vorhaben.mkdir(parents=True)
        (vorhaben / "PLAN.md").write_text(name, encoding="utf-8")
    for name in ("ort1", "ort2"):
        r = w.aufloesen(__file__, env={"KS_SYSTEM_ORT": str(tmp_path / name)},
                        cwd=ohne_git)
        papier = w.Path(r.papier_root, "docs", "vorhaben", "PLAN.md")
        assert papier.read_text(encoding="utf-8") == name
        assert r.herkunft["papier_root"] == w.QUELLE_SYSTEM_ORT
        assert r.herkunft["workspace_root"] == w.QUELLE_SYSTEM_ORT


def test_papier_root_aus_einstellung_im_git_baum(tmp_path):
    """Beispiel 2 im Normalfall Ticket-Ordner: cwd liegt in einem Git-Baum."""
    papier = _ordner(tmp_path / "papier")
    r = w.aufloesen(__file__, env={"KS_PAPIER_ROOT": papier}, cwd=_HIER)
    assert (r.papier_root, r.herkunft["papier_root"]) == (papier, w.QUELLE_UMGEBUNG)
    assert r.workspace_root == os.path.dirname(_HIER).replace("\\", "/")


def test_system_ort_leitet_orte_ab(tmp_path, ohne_git):
    """Beispiel 3, erster Teil."""
    ausgaben = []
    for name in ("ort1", "ort2"):
        ort = _ordner(tmp_path / name)
        _ordner(tmp_path / name / "Bau_System")
        env = {"KS_SYSTEM_ORT": ort}
        o = w.systemorte(env=env)
        assert o.system_ort == ort
        assert o.hauptordner == ort + "/Bau_System"
        assert o.arbeitsordner_dach == ort + "/Bau_System.worktrees"
        assert o.fremd_ordner == ort + "/Bau_System.fremd"
        assert o.installierte_kopie == ort + "/ks-bau-installiert"
        r = w.aufloesen(__file__, env=env, cwd=ohne_git)
        assert r.state_root == r.workspace_root == r.papier_root == o.hauptordner
        # der Code-Ort (control_root) kommt aus __file__, nie aus der Einstellung
        assert r.control_root == w.VEROEFFENTLICHTE_FASSUNG
        assert r.meldungen == o.meldungen == ()
        zeilen = o.als_zeilen() + [z for z in r.als_zeilen()
                                   if not z.startswith("control_root")]
        ausgaben.append([z.replace(ort, "<ORT>") for z in zeilen])
    assert ausgaben[0] == ausgaben[1]


def test_ohne_system_ort_wie_bisher():
    """Beispiel 3, zweiter Teil: ohne Einstellung gilt die Lage des Hauptordners."""
    main = w.DEFAULT_MAIN_ROOT
    eltern = os.path.dirname(main).replace("\\", "/")
    o = w.systemorte(env={})
    assert o.system_ort == eltern
    assert o.hauptordner == main
    assert o.arbeitsordner_dach == main + ".worktrees"
    assert o.fremd_ordner == main + ".fremd"
    assert o.installierte_kopie == eltern.rstrip("/") + "/ks-bau-installiert"
    assert set(o.herkunft.values()) == {w.QUELLE_VORGABE}
    r = w.aufloesen(__file__, env={}, cwd=_HIER)
    repo = os.path.dirname(_HIER).replace("\\", "/")
    assert (r.workspace_root, r.papier_root, r.test_root) == (repo, repo, repo)
    assert r.state_root == main
    assert set(r.herkunft.values()) == {w.QUELLE_VORGABE}


def test_spezifische_variable_vor_system_ort_meldet_widerspruch(tmp_path):
    ort = _ordner(tmp_path / "ort")
    faelle = {"KS_MAIN_ROOT": "hauptordner",
              "KS_WORKTREES_ROOT": "arbeitsordner_dach",
              "KS_FREMD_ABLAGE": "fremd_ordner"}
    for variable, feld in faelle.items():
        anders = _ordner(tmp_path / variable)
        env = {"KS_SYSTEM_ORT": ort, variable: anders}
        o = w.systemorte(env=env)
        assert (getattr(o, feld), o.herkunft[feld]) == (anders, w.QUELLE_UMGEBUNG)
        assert any(variable in m and "KS_SYSTEM_ORT" in m for m in o.meldungen)
        par = _ordner(tmp_path / ("par_" + feld))
        o = w.systemorte(env=env, **{feld: par})
        assert (getattr(o, feld), o.herkunft[feld]) == (par, w.QUELLE_PARAMETER)
    for variable, feld in (("MAIN_ROOT", "state_root"),
                           ("REPO_ROOT", "workspace_root"),
                           ("KS_PAPIER_ROOT", "papier_root")):
        anders = _ordner(tmp_path / ("w_" + variable))
        r = w.aufloesen(__file__, env={"KS_SYSTEM_ORT": ort, variable: anders})
        assert (getattr(r, feld), r.herkunft[feld]) == (anders, w.QUELLE_UMGEBUNG)
        assert any(variable in m and "KS_SYSTEM_ORT" in m for m in r.meldungen)


def test_passende_spezifische_variable_meldet_nichts(tmp_path):
    ort = _ordner(tmp_path / "ort")
    main = _ordner(tmp_path / "ort" / "Bau_System")
    baum = _ordner(tmp_path / "ort" / "Bau_System.worktrees" / "7")
    env = {"KS_SYSTEM_ORT": ort, "KS_MAIN_ROOT": main, "REPO_ROOT": baum}
    assert w.aufloesen(__file__, env=env).meldungen == ()
    assert w.systemorte(env=env).meldungen == ()


def test_git_baum_um_cwd_bleibt_arbeitsbaum_trotz_system_ort(tmp_path):
    """Die Einstellung lenkt keinen Arbeitsbaum still auf den Hauptordner um."""
    r = w.aufloesen(__file__, env={"KS_SYSTEM_ORT": _ordner(tmp_path / "ort")},
                    cwd=_HIER)
    repo = os.path.dirname(_HIER).replace("\\", "/")
    assert (r.workspace_root, r.papier_root) == (repo, repo)
    assert any("workspace_root" in m and "KS_SYSTEM_ORT" in m for m in r.meldungen)


@pytest.mark.parametrize("wert", ["relativ/ort", "{tmp}/gibt_es_nicht"])
def test_ungueltiger_system_ort_bricht_laut_ab(tmp_path, wert):
    env = {"KS_SYSTEM_ORT": wert.replace("{tmp}", str(tmp_path))}
    with pytest.raises(w.WurzelFehler, match="system_ort"):
        w.systemorte(env=env)
    with pytest.raises(w.WurzelFehler, match="system_ort"):
        w.aufloesen(__file__, env=env)


def test_leerer_system_ort_wirkt_nicht_und_sagt_es():
    o = w.systemorte(env={"KS_SYSTEM_ORT": "  "})
    assert o.hauptordner == w.DEFAULT_MAIN_ROOT
    assert any("KS_SYSTEM_ORT" in m and "LEER" in m for m in o.meldungen)


def test_anzeige_lauf_mit_ungueltigem_system_ort_endet_mit_exit_2(tmp_path):
    """Ein Tippfehler im Ort bricht beim Gebrauch benannt ab, nicht als
    Absturz beim blossen Laden des Moduls."""
    # V1-Abweichung: eigener Prozess, weil das Verhalten beim LADEN geprueft wird.
    env = {**w._git_umgebung(), "KS_SYSTEM_ORT": str(tmp_path / "fehlt"),
           "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run(
        [sys.executable, "-B", os.path.join(_SCRIPTS, "wurzeln.py")],
        capture_output=True, text=True, encoding="utf-8", env=env,
        stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert out.returncode == 2, out.stderr
    assert "system_ort" in out.stderr and "Traceback" not in out.stderr


def test_worktree_praefix_mit_ungueltigem_ort_bricht_beim_gebrauch_ab(monkeypatch,
                                                                      tmp_path):
    monkeypatch.setattr(w, "_WORKTREE_DAECHER", None)
    monkeypatch.setattr(w, "_WORKTREE_SYSTEM_ORT", w._WORKTREE_SYSTEM_ORT)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path / "fehlt"))
    with pytest.raises(w.WurzelFehler, match="system_ort"):
        w.worktree_prefix_re()


def test_worktree_praefix_meldet_leeren_system_ort():
    """Leer wirkt nicht, wird aber gemeldet (Vertrag 7.2) - auch auf diesem Weg."""
    # V1-Abweichung: eigener Prozess, weil der Wert schon beim LADEN gelesen wird.
    env = {**w._git_umgebung(), "KS_SYSTEM_ORT": "  ", "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import wurzeln as w; "
         "print(bool(w.worktree_prefix_re().match(w.DEFAULT_MAIN_ROOT + '/x')))",
         _SCRIPTS],
        capture_output=True, text=True, encoding="utf-8", env=env,
        stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert (out.returncode, out.stdout.strip()) == (0, "True"), out.stderr
    assert "KS_SYSTEM_ORT" in out.stderr and "LEER" in out.stderr


def test_worktree_prefix_folgt_spaeter_gesetztem_ort(tmp_path, monkeypatch):
    """Faengt ein beim Laden eingefrorenes Muster nach spaeterem Ortswechsel."""
    ort = _ordner(tmp_path / "spaeter")
    vorher = w.worktree_prefix_re()
    monkeypatch.setenv("KS_SYSTEM_ORT", ort)
    # Cache-Aenderungen des echten Aufrufs am Testende ebenfalls zurueckbauen.
    monkeypatch.setattr(w, "_WORKTREE_DAECHER", w._WORKTREE_DAECHER)
    monkeypatch.setattr(w, "_WORKTREE_SYSTEM_ORT", w._WORKTREE_SYSTEM_ORT)
    ziel = ort + "/Bau_System/x"
    assert not vorher.match(ziel)
    assert w.systemorte().hauptordner == ort + "/Bau_System"
    assert w.worktree_prefix_re().match(ziel)
    # V7: Keine erneute Berechnung zu verlangen pruefte ein Cache-Detail;
    # der Ortswechsel bleibt durch das echte Muster und sein Ziel abgesichert.


def test_worktree_praefix_folgt_system_ort(tmp_path):
    """`_WORKTREE_DAECHER` entsteht beim Laden aus der Einstellung."""
    # V1-Abweichung: eigener Prozess, weil das Verhalten beim LADEN geprueft wird.
    ort = _ordner(tmp_path / "ort")
    env = {**w._git_umgebung(), "KS_SYSTEM_ORT": ort}
    out = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import wurzeln as w; "
         "r = w.worktree_prefix_re(); "
         "print([bool(r.match(sys.argv[2] + '/Bau_System/x')), "
         "bool(r.match(w.DEFAULT_MAIN_ROOT + '/x'))])", _SCRIPTS, ort],
        capture_output=True, text=True, encoding="utf-8", env=env,
        stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert out.returncode == 0, out.stderr
    assert ast.literal_eval(out.stdout.strip()) == [True, False]


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_papier_basis_vorrang_und_laut(tmp_path, capsys):
    """Faengt: KS_PAPIER_ROOT wirkt nicht, ein kaputter Wert wird still zum Arbeitsbaum."""
    ziel = str(tmp_path).replace("\\", "/")
    baum = _ordner(tmp_path / "baum")
    assert w.papier_basis(workspace_root=baum, env={}) == baum
    assert w.papier_basis(workspace_root=baum, env={"KS_PAPIER_ROOT": ziel}) == ziel
    assert w.papier_basis(workspace_root=baum, env={"KS_PAPIER_ROOT": " "}) == baum
    assert "LEER" in capsys.readouterr().err
    with pytest.raises(w.WurzelFehler):
        w.papier_basis(workspace_root=baum, env={"KS_PAPIER_ROOT": ziel + "/gibt_es_nicht"})


def test_papier_basis_ohne_variable_ist_workspace_root(tmp_path, monkeypatch):
    """Faengt: ohne KS_PAPIER_ROOT gilt eine eigene Basis statt der `workspace_root`-Aufloesung."""
    ohne_orte(monkeypatch)
    baum = _ordner(tmp_path / "baum")
    monkeypatch.setenv("REPO_ROOT", baum)
    modul = frisch(monkeypatch, "scripts/pruefer_messung.py")
    assert modul.PAPIER == Path(baum)
    assert modul.ROOT == REPO


def test_hauptordner_ort_prueft_keine_anderen_orte(tmp_path, capsys):
    """Faengt: die Hauptordner-Aufloesung bricht an einem fehlenden oder ungueltigen Dach/Fremd-Ordner."""
    ort = _ordner(tmp_path / "ort")
    kaputt = {"KS_TICKET_WORKTREES": str(tmp_path / "fehlt"), "KS_WORKTREES_ROOT": "relativ",
              "KS_FREMD_ABLAGE": str(tmp_path / "fehlt_auch")}
    assert w.hauptordner_ort(env={"KS_SYSTEM_ORT": ort, **kaputt}) == ort + "/Bau_System"
    assert w.hauptordner_ort(env=kaputt) == w.DEFAULT_MAIN_ROOT
    assert capsys.readouterr().err == ""


def test_hauptordner_ort_vorrang_widerspruch_und_laut(tmp_path, capsys):
    """Faengt: die schmale Aufloesung hat eine andere Vorrang-Kette als `systemorte()` oder schweigt."""
    ort, anders, par = (_ordner(tmp_path / n) for n in ("ort", "anders", "par"))
    env = {"KS_SYSTEM_ORT": ort, "KS_MAIN_ROOT": anders}
    assert w.hauptordner_ort(env=env) == anders == w.systemorte(env=env).hauptordner
    err = capsys.readouterr().err
    assert "KS_MAIN_ROOT" in err and "KS_SYSTEM_ORT" in err
    assert w.hauptordner_ort(env=env, hauptordner=par) == par
    with pytest.raises(w.WurzelFehler, match="hauptordner"):
        w.hauptordner_ort(env={"KS_MAIN_ROOT": str(tmp_path / "fehlt")})
    with pytest.raises(w.WurzelFehler, match="system_ort"):
        w.hauptordner_ort(env={"KS_SYSTEM_ORT": "relativ/ort"})
