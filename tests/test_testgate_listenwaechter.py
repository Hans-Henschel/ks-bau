# -*- coding: utf-8 -*-
"""W-TESTGATE-LISTENWAECHTER-1 E4 — Tests des Listen-Waechters (Stand nach der Umkehr).

Gegenstand: `scripts/testgate_klassen.delta_befunde` (eigener Diff A -> K),
und der Unterbefehl `delta`. Der lokale Aufruf `testgate._listenwaechter` ist mit
W-TESTGATE-LOKAL-ABBAU-1 entfallen; den Schutz traegt `testgate_klassen.py check` in CI.

Beispiele 1-6 = Bauplan `BAUPLAN_W-TESTGATE-
LISTENWAECHTER-1.md` (Hans-Abnahme 2026-10-22). Seit W-TESTGATE-KLASSEN-1
(2026-10-29, Bauplan `BAUPLAN_W-TESTGATE-LOKAL-ABBAU-1.md`, Beispiele 11-13) gibt
es keine Positiv-Liste mehr: jede Testdatei laeuft, ausser Datei-Zeile
der Ausnahme-Liste oder Infra. Beispiel 1 ("neue Datei vergessen = Befund") ist
damit umgedreht (neue Datei laeuft, kein Befund); die Faelle mit Bau-Auswahl-
Zeilen sind auf die Ausnahme-Listen umgestellt. Bewusst NICHT in
tests/test_testgate.py: die Datei steht in LEICHT_AUSSCHLUSS und liefe unter der
Stellung "leicht" nicht mit.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import testgate_klassen as tk  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Unterbefehl delta gegen ein echtes Git-Repo (git als Kindprozess); eine Attrappe pruefte die Diff-Lesung nicht",
    zustaendig="SYS-SCHLANK-01",
)

AUS = tk.AUSNAHMEN_REL


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #

def _schreib(root: Path, rel: str, text: str = "def test_ok():\n    assert True\n") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _baum(root: Path, *, aus=None, dateien=()) -> Path:
    """Baum mit Ausnahme-Liste (None = Datei fehlt) und Testdateien anlegen."""
    root.mkdir(parents=True, exist_ok=True)
    if aus is not None:
        _schreib(root, AUS, "".join(z + "\n" for z in aus))
    for rel in dateien:
        _schreib(root, rel)
    return root


def _paar(tmp_path: Path, a: dict, k: dict) -> tuple[Path, Path]:
    return _baum(tmp_path / "a", **a), _baum(tmp_path / "k", **k)


def _arten(erg: dict) -> set[tuple[str, str]]:
    return {(b["art"], b["pfad"]) for b in erg["befunde"]}


STAMM = ["tests/test_stamm.py"]
# Infra-Datei liegt im Baum, sonst zaehlte ihre Code-Konstante als verwaiste Zeile.
INFRA = sorted(tk.INFRA_AUSNAHME)
BASIS = STAMM + INFRA


def _grund(**extra):
    basis = {"aus": [], "dateien": BASIS}
    basis.update(extra)
    return basis


def _ausnahme(datei: str) -> str:
    return datei + " | rot seit X | wieder rein, wenn Y gruen"


# --------------------------------------------------------------------------- #
# Beispiele 1-6 (abgenommen; 1 und 5 umgedreht durch W-TESTGATE-KLASSEN-1)
# --------------------------------------------------------------------------- #

def test_beispiel_3_testdatei_geloescht_zeile_bleibt(tmp_path):
    alt = "tests/test_alt.py"
    a, k = _paar(tmp_path, _grund(aus=[_ausnahme(alt)], dateien=BASIS + [alt]),
                 _grund(aus=[_ausnahme(alt)]))
    erg = tk.delta_befunde([("D", alt, None)], a, k)
    assert _arten(erg) == {("b", alt)}
    assert "Zeile entfernen" in erg["befunde"][0]["text"]


def test_beispiel_4a_ausnahme_zeile_entfernt_datei_laeuft_wieder(tmp_path):
    datei = "tests/test_bleibt.py"
    a, k = _paar(tmp_path, _grund(aus=[_ausnahme(datei)], dateien=BASIS + [datei]),
                 _grund(dateien=BASIS + [datei]))
    erg = tk.delta_befunde([("M", AUS, None)], a, k)
    assert erg["befunde"] == []
    assert datei in tk.bau_auswahl(k) and datei not in tk.bau_auswahl(a)


def test_beispiel_4c_in_ausnahme_liste_ohne_grund(tmp_path):
    """Defekte Datei-Zeile nimmt die Datei NICHT aus der Auswahl (fail-closed: sie
    laeuft weiter) — Befund d, kein b2."""
    datei = "tests/test_bleibt.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [datei]),
                 _grund(aus=[datei + " |  | wenn gruen"], dateien=BASIS + [datei]))
    erg = tk.delta_befunde([("A", AUS, None)], a, k)
    assert _arten(erg) == {("d", datei)}
    assert datei in tk.bau_auswahl(k)


def test_beispiel_4d_laufende_datei_in_ausnahme_liste_mit_grund_ist_befund(tmp_path):
    """Beispiel 4d in der Fassung von W-SCHLANK-W3B-E3b5b-1 (2026-10-26): Regel
    R-Datei — eine Datei, die lief, wird NIE als ganze Datei ausgenommen, auch nicht
    mit Grund; ein Wackler gehoert als Test-Zeile mit Zustaendigem und Frist in die
    Liste. "Lief" heisst seit W-TESTGATE-KLASSEN-1: stand in `bau_auswahl` von A."""
    datei = "tests/test_bleibt.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [datei]),
                 _grund(aus=[_ausnahme(datei)], dateien=BASIS + [datei]))
    erg = tk.delta_befunde([("A", AUS, None)], a, k)
    assert _arten(erg) == {("b2", datei)}
    assert "Regel R-Datei" in erg["befunde"][0]["text"]
    assert "Test-Zeile" in erg["befunde"][0]["text"]


def test_beispiel_5_neue_datei_darf_als_datei_zeile_ausgenommen_werden(tmp_path):
    neu = "tests/test_neu_rot.py"
    a, k = _paar(tmp_path, _grund(), _grund(aus=[_ausnahme(neu)], dateien=BASIS + [neu]))
    entries = [("A", neu, None), ("A", AUS, None)]
    assert tk.delta_befunde(entries, a, k)["befunde"] == []
    assert neu not in tk.bau_auswahl(k)


# --------------------------------------------------------------------------- #
# Weitere Faelle (Plan E4)
# --------------------------------------------------------------------------- #

def test_ausnahme_zeile_ohne_grund_ist_immer_befund(tmp_path):
    datei = "tests/test_ausgenommen.py"
    kw = _grund(aus=[datei + " | | "], dateien=BASIS + [datei])
    a, k = _paar(tmp_path, kw, kw)
    erg = tk.delta_befunde([], a, k)       # kein Diff dieser Zeile
    assert _arten(erg) == {("d", datei)}


def test_ausnahme_zeile_mit_falscher_spaltenzahl_ist_befund(tmp_path):
    datei = "tests/test_ausgenommen.py"
    kw = _grund(aus=[datei + " | nur Grund"], dateien=BASIS + [datei])
    a, k = _paar(tmp_path, kw, kw)
    assert ("d", datei) in _arten(tk.delta_befunde([], a, k))


def test_umbenennung_laufender_datei_ist_sauber(tmp_path):
    alt, neu = "tests/test_alt_name.py", "tests/test_neu_name.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [alt]), _grund(dateien=BASIS + [neu]))
    assert tk.delta_befunde([("R100", alt, neu)], a, k)["befunde"] == []


def test_umbenennung_ausgenommener_datei_ohne_listen_nachzug(tmp_path):
    alt, neu = "tests/test_alt_name.py", "tests/test_neu_name.py"
    a, k = _paar(tmp_path, _grund(aus=[_ausnahme(alt)], dateien=BASIS + [alt]),
                 _grund(aus=[_ausnahme(alt)], dateien=BASIS + [neu]))
    erg = tk.delta_befunde([("R100", alt, neu)], a, k)
    assert _arten(erg) == {("b", alt)}


def test_umbenennung_ausgenommener_datei_mit_listen_nachzug_ist_sauber(tmp_path):
    alt, neu = "tests/test_alt_name.py", "tests/test_neu_name.py"
    a, k = _paar(tmp_path, _grund(aus=[_ausnahme(alt)], dateien=BASIS + [alt]),
                 _grund(aus=[_ausnahme(neu)], dateien=BASIS + [neu]))
    erg = tk.delta_befunde([("R100", alt, neu), ("M", AUS, None)], a, k)
    assert erg["befunde"] == []


def test_audit_r1_laufende_datei_per_norecursedirs_versteckt(tmp_path):
    """gpt-6.1-sol (Audit R1): den Ordner per pytest.ini aus dem Muster genommen ->
    die Datei lief in A und laeuft in K nicht -> Befund b2 (Regel R-Datei)."""
    datei = "tests/sub/test_bleibt.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [datei]), _grund(dateien=BASIS + [datei]))
    _schreib(k, "pytest.ini", "[pytest]\nnorecursedirs = sub\n")
    erg = tk.delta_befunde([("A", "pytest.ini", None)], a, k)
    assert ("b2", datei) in _arten(erg)


def test_audit_r1_laufende_datei_aus_tests_heraus_verschoben(tmp_path):
    """Verschiebung einer laufenden Datei nach ausserhalb tests/: der neue Pfad laeuft
    nicht -> b2; innerhalb tests/ verschoben -> sauber."""
    alt, neu = "tests/test_wandert.py", "scripts/test_wandert.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [alt]), _grund(dateien=BASIS + [neu]))
    erg = tk.delta_befunde([("R100", alt, neu)], a, k)
    assert _arten(erg) == {("b2", neu)}
    neu2 = "tests/sub/test_wandert.py"
    k2 = _baum(tmp_path / "k2", **_grund(dateien=BASIS + [neu2]))
    assert tk.delta_befunde([("R100", alt, neu2)], a, k2)["befunde"] == []


def test_umbenannt_und_neuer_pfad_ausgenommen_ist_befund(tmp_path):
    alt, neu = "tests/test_alt_name.py", "tests/test_neu_name.py"
    a, k = _paar(tmp_path, _grund(dateien=BASIS + [alt]),
                 _grund(aus=[_ausnahme(neu)], dateien=BASIS + [neu]))
    erg = tk.delta_befunde([("R100", alt, neu), ("A", AUS, None)], a, k)
    assert _arten(erg) == {("b2", neu)}
    assert "Regel R-Datei" in erg["befunde"][0]["text"]


def test_neue_zeile_ohne_datei_ist_befund(tmp_path):
    a, k = _paar(tmp_path, _grund(), _grund(aus=[_ausnahme("tests/test_tippfehler.py")]))
    erg = tk.delta_befunde([("M", AUS, None)], a, k)
    assert _arten(erg) == {("b", "tests/test_tippfehler.py")}


def test_unterordner_suffix_muster_und_fixture_helfer(tmp_path):
    neu_test = "tests/sub/foo_test.py"
    helfer = "tests/fixtures/helfer.py"
    a, k = _paar(tmp_path, _grund(), _grund(dateien=BASIS + [neu_test, helfer]))
    erg = tk.delta_befunde([("A", neu_test, None), ("A", helfer, None)], a, k)
    assert erg["befunde"] == []
    auswahl = tk.bau_auswahl(k)
    assert neu_test in auswahl and helfer not in auswahl


def test_norecursedirs_aus_pytest_ini_wird_beachtet(tmp_path):
    neu = "tests/tmp_spiel/test_x.py"
    a, k = _paar(tmp_path, _grund(), _grund(dateien=BASIS + [neu]))
    _schreib(k, "pytest.ini", "[pytest]\nnorecursedirs = tmp_*\n")
    assert tk.delta_befunde([("A", neu, None)], a, k)["befunde"] == []
    assert neu not in tk.bau_auswahl(k)


def test_doppelt_im_eigenen_diff(tmp_path):
    infra = INFRA[0]                                  # Infra-Datei zusaetzlich in der Ausnahme-Liste
    a, k = _paar(tmp_path, _grund(), _grund(aus=[_ausnahme(infra)]))
    erg = tk.delta_befunde([("M", AUS, None)], a, k)
    assert _arten(erg) == {("c", infra)}


def test_leere_oder_fehlende_ausnahme_liste_ist_erlaubt(tmp_path):
    for aus in (None, [], ["# nur Kommentar"]):
        a, k = _paar(tmp_path / str(aus is None), _grund(aus=aus), _grund(aus=aus))
        assert tk.delta_befunde([], a, k)["befunde"] == []


def test_unlesbare_liste_ist_fail_closed(tmp_path):
    a, k = _paar(tmp_path, _grund(), _grund())
    (k / AUS).write_bytes(b"\xff\xfe\x00kaputt")
    with pytest.raises(tk.ListenFehler):
        tk.delta_befunde([], a, k)


def test_a_dateien_von_aussen_bestimmen_lief_in_a(tmp_path):
    """`a_dateien` ersetzt den Scan von A (cmd_delta holt ihn aus git ls-tree): eine
    Datei, die laut A-Bestand lief, faellt unter Regel R-Datei, auch wenn der A-Baum
    selbst nur die Listen traegt."""
    datei = "tests/test_bleibt.py"
    a = _baum(tmp_path / "a", aus=[])                        # nur Liste, keine Dateien
    k = _baum(tmp_path / "k", **_grund(aus=[_ausnahme(datei)], dateien=BASIS + [datei]))
    ohne = tk.delta_befunde([("A", AUS, None)], a, k)
    assert ohne["befunde"] == []                              # A-Scan leer: Datei galt als neu
    mit = tk.delta_befunde([("A", AUS, None)], a, k, a_dateien=BASIS + [datei])
    assert _arten(mit) == {("b2", datei)}


# --------------------------------------------------------------------------- #
# Echtes Git: Unterbefehl `delta` (frueherer Tor-Eingang des Publish-Kerns, W-ABBAU-4C entfernt)
# --------------------------------------------------------------------------- #

def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Listenwaechter Fixture",
         "-c", "user.email=lw@example.invalid", "-c", "core.autocrlf=false", *args],
        capture_output=True, text=True, check=True, timeout=60)
    return res.stdout.strip()


@pytest.fixture
def echt_repo(tmp_path):
    """main mit Listen, Welle-Zweig ausgecheckt."""
    repo = _baum(tmp_path / "repo", **_grund())
    _git(repo, "init", "--initial-branch=main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "main")
    m0 = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-b", "ticket/9001-W-LW-PROBE")
    return repo, m0


def test_cli_delta_unversionierte_neue_testdatei_exit_0(echt_repo, capsys):
    repo, _m0 = echt_repo
    _schreib(repo, "tests/test_probe_unregistriert.py")
    rc = tk.main(["delta", "--gegen", "main", "--repo", str(repo)])
    assert rc == tk.EX_SAUBER
    assert "Befunde im Delta: 0" in capsys.readouterr().out


def test_cli_delta_basis_datei_ausgenommen_exit_2(echt_repo, capsys):
    """A-Seite real aus git ls-tree: test_stamm.py lief in der Merge-Basis, die Welle
    nimmt sie als ganze Datei aus -> Regel R-Datei."""
    repo, _m0 = echt_repo
    _schreib(repo, AUS, _ausnahme(STAMM[0]) + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "welle")
    rc = tk.main(["delta", "--gegen", "main", "--repo", str(repo)])
    out = capsys.readouterr().out
    assert rc == tk.EX_BEFUND
    assert "(b2) tests/test_stamm.py" in out and "Regel R-Datei" in out
