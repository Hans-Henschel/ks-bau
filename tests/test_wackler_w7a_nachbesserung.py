"""Nachbesserung Audit zu SYS-WACKLER-01 W7 Schritt A: A4/A6 (Runde 1) und A8/A9 (Runde 2).

Nur Testbau. Lese-Abhaengigkeit: `scripts/quarantaene_eintrag.py`. Kein Netz, kein echter Klon, kein Schreiben
in die echte Liste. Die Tests pruefen die kleinen Nahtstellen direkt; die vollen Beispiele stehen in
`tests/test_wackler_w7a_beispiele.py`. A8 faehrt ein echtes Kind, das Punkte ohne Zeilenumbruch schreibt;
A9 prueft den Abbruch ohne Rueckgabewert und das Aufraeumen.
"""
from __future__ import annotations

import importlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from _lebenszeichen_uhr import LebenszeichenUhr
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
JUNIT = "<testsuite><testcase name=\"test_x\"/></testsuite>"
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="A4 baut einen nachgestellten Wegwerf-Klon, A6 prueft die pytest-Auswertung",
    zustaendig="Ticket-Sitzung #2670",
)


@pytest.fixture
def q(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module("quarantaene_eintrag")


# --- A6: parametrisierte Kennung --------------------------------------------------------------------------
def test_a6_parametrisierte_kennung_exakt_gruen(q):
    kennung = "tests/test_a.py::test_x[1]"
    assert q._urteil(kennung, 0, "PASSED %s\n" % kennung, JUNIT) == ("gruen", "bestanden")


def test_a6_basis_kennung_mit_einem_parameter_gruen(q):
    # pytest haengt den Parameter ohne Leerzeichen an: `kennung[param]`.
    text = "PASSED tests/test_a.py::test_x[1]\n"
    assert q._urteil("tests/test_a.py::test_x", 0, text, JUNIT) == ("gruen", "bestanden")


def test_a6_fremde_kennung_bleibt_fail_closed(q):
    text = "PASSED tests/test_a.py::test_x_anderer\n"
    assert q._urteil("tests/test_a.py::test_x", 0, text, JUNIT)[0] != "gruen"


def test_a6_zwei_parameter_bleibt_fail_closed(q):
    # Mehr als eine PASSED-Zeile zur selben Basis ist nicht eindeutig -> nicht gruen.
    text = "PASSED tests/test_a.py::test_x[1]\nPASSED tests/test_a.py::test_x[2]\n"
    assert q._urteil("tests/test_a.py::test_x", 0, text, JUNIT)[0] != "gruen"


def test_a6_xpass_bleibt_nicht_gruen(q):
    text = "PASSED tests/test_a.py::test_x[1]\nXPASS tests/test_a.py::test_x[1]\n"
    assert q._urteil("tests/test_a.py::test_x", 0, text, JUNIT)[0] == "nicht gruen"


# --- A4: Aufraeumen muss wirklich entfernen ---------------------------------------------------------------
def test_a4_entfernen_raeumt_wirklich(q, tmp_path):
    ziel = tmp_path / "klon"
    (ziel / "unter").mkdir(parents=True)
    (ziel / "unter" / "datei.txt").write_text("x", encoding="utf-8")
    assert q._entfernen(ziel) == ""
    assert not ziel.exists()


def test_a4_entfernen_meldet_liegen_gebliebenen_ordner(q, tmp_path, monkeypatch):
    ziel = tmp_path / "klon"
    ziel.mkdir()
    (ziel / "bleibt.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(shutil, "rmtree", lambda pfad, onerror=None: None)
    text = q._entfernen(ziel)
    assert text and str(ziel) in text


def test_a4_entfernen_meldet_fehler_mit_pfad(q, tmp_path, monkeypatch):
    ziel = tmp_path / "klon"
    ziel.mkdir()

    def kaputt(pfad, onerror=None):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(shutil, "rmtree", kaputt)
    text = q._entfernen(ziel)
    assert text and str(ziel) in text


def test_a4_main_lauf_ist_ohne_entfernten_klon_kein_erfolg(q, tmp_path, monkeypatch):
    ordner = tmp_path / "repo"
    ordner.mkdir()

    def fake_git(ordner, *args):
        if args and args[0] == "clone":
            Path(args[-1]).mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 0, "abc", "")

    monkeypatch.setattr(q, "_git", fake_git)
    monkeypatch.setattr(q, "_pytest_im_klon",
                        lambda klon, kennung: (0, "PASSED tests/test_a.py::test_x[1]\n", JUNIT))
    monkeypatch.setattr(shutil, "rmtree", lambda pfad, onerror=None: None)
    urteil, text = q.main_lauf(ordner, "tests/test_a.py::test_x")
    assert urteil == "nicht moeglich"
    assert "klon" in text.casefold() and str(ordner) in text


# --- A8: Lebenszeichen an tatsaechlich eintreffender Ausgabe messen ---------------------------------------
def test_a8_punkte_ohne_zeilenumbruch_halten_den_lauf_am_leben(q, monkeypatch, tmp_path):
    # #5577: Die Uhr steht ohne Ausgabe und rueckt je gelesenem Punktstueck vor.
    # Erst wenn die Ueberwachung > 3 G gemessen hat, darf das Kind enden;
    # eine echte 0,1-s-Uhr wuerde schon den Prozessstart statt der Punkte messen.
    # Das Kind schreibt Punkte ohne "\n", bis die Freigabe-Datei existiert (Deckel 60 s,
    # dann Exit ungleich 0), und legt ihre Zahl in einer Datei ab.
    freigabe = tmp_path / "freigabe.txt"
    zahl_datei = tmp_path / "punkte_zaehler.txt"
    uhr = LebenszeichenUhr(q, monkeypatch, freigabe=freigabe)
    skript = tmp_path / "punkte.py"
    skript.write_text(
        "import sys, time\n"
        "from pathlib import Path\n"
        "freigabe = Path(sys.argv[1])\n"
        "zahl_datei = Path(sys.argv[2])\n"
        "ende = time.monotonic() + 60.0\n"
        "zahl = 0\n"
        "while not freigabe.exists():\n"
        "    if time.monotonic() >= ende:\n"
        "        zahl_datei.write_text(str(zahl), encoding='utf-8')\n"
        "        sys.exit(3)\n"
        "    sys.stdout.write('.')\n"
        "    sys.stdout.flush()\n"
        "    zahl += 1\n"
        "    time.sleep(0.05)\n"
        "zahl_datei.write_text(str(zahl), encoding='utf-8')\n",
        encoding="utf-8",
    )
    prozess = subprocess.Popen(
        [sys.executable, str(skript), str(freigabe), str(zahl_datei)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        **verborgen_kwargs(),
    )
    aus, fehler, vollstaendig = q._mit_lebenszeichen(prozess)
    assert vollstaendig
    assert "abgebrochen" not in fehler, fehler
    assert prozess.returncode == 0
    assert uhr.stand > uhr.grenze, uhr.stand
    assert freigabe.exists(), "Ueberwachung hat > 3 G gemessen"
    zahl = int(zahl_datei.read_text(encoding="utf-8"))
    assert aus.count(".") == zahl, (aus.count("."), zahl, aus)


# --- A9: Abbruch ohne Rueckgabewert ----------------------------------------------------------------
def test_a9_urteil_ohne_rueckgabewert_ist_nicht_moeglich(q):
    urteil, text = q._urteil("tests/test_a.py::test_x", None,
                             "PASSED tests/test_a.py::test_x\n", JUNIT)
    assert urteil == "nicht moeglich"
    assert "Rückgabewert" in text


def test_a9_main_lauf_ohne_rueckgabewert_raeumt_klon_und_verweigert(q, tmp_path, monkeypatch):
    ordner = tmp_path / "repo"
    ordner.mkdir()

    def fake_git(o, *args):
        if args and args[0] == "clone":
            Path(args[-1]).mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 0, "abc", "")

    monkeypatch.setattr(q, "_git", fake_git)
    monkeypatch.setattr(q, "_pytest_im_klon",
                        lambda klon, kennung: (None, "PASSED tests/test_a.py::test_x\n", JUNIT))
    urteil, text = q.main_lauf(ordner, "tests/test_a.py::test_x")
    assert urteil == "nicht moeglich"
    assert "Rückgabewert" in text
    basis = ordner / q.MAIN_LAUF_BASIS
    assert not basis.exists() or not any(basis.iterdir())
    # Der Befehl weigert sich mit Exit 2 (kein Erfolg, keine Zeile).
    assert q.tk.EX_BEFUND == 2
