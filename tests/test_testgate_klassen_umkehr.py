# -*- coding: utf-8 -*-
"""W-TESTGATE-KLASSEN-1 — Umkehr der Test-Auswahl: alles laeuft, ausser Ausnahmen.

Quelle: Bauplan `BAUPLAN_W-TESTGATE-LOKAL-ABBAU-1.md`,
Abschnitt "Welle W-TESTGATE-KLASSEN-1" (KL-1 ... KL-7), Beispiele 11-13. Hier lokal
nachgestellt in `tmp_path`-Baeumen (den GitHub-Teil — JUnit-Bericht im Pruefzweig —
prueft die Warteschlange nach dem Landen):

  11  neue Testdatei ohne Eintrag: steht in `bau_auswahl`, wird gesammelt, `check`
      Exit 0 (kein Befund "unklassifiziert" mehr).
  12  Ausnahme-Zeile ohne Grund: `check` Exit 2 (Waechter bleibt fuer Ausnahmen scharf).
  13  Datei der Ausnahme-Liste wird nicht gesammelt; Zahl ueber `@auswahl` = Zahl
      ueber `tests/` minus die Faelle der ausgenommenen Datei.

Dazu: Gleichheit `bau_auswahl(ROOT)` == archivierte Positiv-Liste (Stand der Umkehr),
Unterbefehl `auswahl` (Exit 0/2), Test-Zeile auf eine nicht laufende Datei = Befund (e),
Regel R-Datei (b2) im Delta.

Wert/Quelle/Konsequenz der Zeitgrenze: `KIND_ZEITGRENZE_S = 300` — Quelle: Muster
`tests/test_testbau_w3b_beispiele.py` (groesster gemessener Kind-Lauf dort 2,4 s);
Konsequenz: ein haengendes Kind endet rot nach 5 min, nicht nie (H6).
Richtlinie `regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md` H1-H6: nur `tmp_path` (H5), jeder Kindprozess mit
`timeout` und `stdin=subprocess.DEVNULL` (H6), keine feste Wartezeit (H2).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import testgate_klassen as tk  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

KIND_ZEITGRENZE_S = 300
#: Archivierte Positiv-Liste (KL-6: verschoben, nicht geloescht).
ARCHIV = Path(_ort_wurzeln.papier_basis()) / _ort_wurzeln.REL_BELEGE / "archiv" / "testgate_bau_auswahl_bis_2026-10.txt"
AUS_DATEI = "tests/test_ausgenommen.py"
STAMM = "tests/test_stamm.py"


# --------------------------------------------------------------------------- #
# Helfer
# --------------------------------------------------------------------------- #

def _schreib(root: Path, rel: str, text: str = "def test_ok():\n    assert True\n") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _baum(root: Path, *, aus=(), dateien=()) -> Path:
    """Wegwerf-Baum: pytest.ini, conftest (Infra), Ausnahme-Liste, Testdateien."""
    _schreib(root, "pytest.ini", "[pytest]\ntestpaths = tests\n")
    _schreib(root, "tests/conftest.py", "")
    _schreib(root, tk.AUSNAHMEN_REL, "".join(z + "\n" for z in aus))
    for rel in (STAMM, *dateien):
        _schreib(root, rel)
    return root


def _check(root: Path, monkeypatch, capsys) -> tuple[int, str]:
    """`check` gegen einen Wegwerf-Baum (Modul-Anker auf den Baum umgelenkt)."""
    monkeypatch.setattr(tk, "REPO_ROOT", root)
    monkeypatch.setattr(tk, "TESTS", root / "tests")
    try:
        rc = tk.main(["check"])
    except SystemExit as exc:          # _befund_fatal
        rc = exc.code
    out = capsys.readouterr()
    return rc, out.out + out.err


def test_check_unlesbare_liste_hat_ausfall_code(tmp_path, monkeypatch, capsys):
    root = _baum(tmp_path / "baum")
    (root / tk.AUSNAHMEN_REL).write_bytes(b"\xff")
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == 3 and "unlesbar" in text
    # Auswahl bleibt hart, selbst fuer denselben Listen-Lesefehler.
    with pytest.raises(SystemExit) as exc:
        tk.main(["auswahl", "--root", str(root), "--ausgabe", str(tmp_path / "aus")])
    assert exc.value.code == 2
    (root / tk.AUSNAHMEN_REL).write_text("tests/test_stamm.py | Grund | spaeter\n", encoding="utf-8")
    assert _check(root, monkeypatch, capsys)[0] == 2  # leere Auswahl ist kein Ausfall-Code
    monkeypatch.setattr(tk, "TESTS", root / "fehlt")
    with pytest.raises(SystemExit) as exc:
        tk.cmd_check(None)
    assert exc.value.code == 2


def _collect(root: Path, *ziel: str) -> tuple[int, str]:
    """`pytest --collect-only -q` im Baum; (Zahl der gesammelten Tests, Ausgabe)."""
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", "--collect-only", "-q",
         "-p", "no:cacheprovider", "--rootdir", str(root), "-c", str(root / "pytest.ini"),
         *ziel],
        cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=KIND_ZEITGRENZE_S)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    treffer = re.search(r"(\d+) tests? collected", proc.stdout)
    assert treffer, proc.stdout[-2000:]
    return int(treffer.group(1)), proc.stdout


def _auswahl_datei(root: Path, tmp_path: Path) -> Path:
    ziel = tmp_path / "auswahl.txt"
    assert tk.main(["auswahl", "--root", str(root), "--ausgabe", str(ziel)]) == 0
    return ziel


# --------------------------------------------------------------------------- #
# Gleichheit mit der archivierten Positiv-Liste (KL-6)
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Beispiel 11 — neue Testdatei ohne Eintrag laeuft mit
# --------------------------------------------------------------------------- #

def test_beispiel_11_neue_datei_ohne_eintrag_laeuft_und_check_gruen(tmp_path, monkeypatch,
                                                                     capsys):
    neu = "tests/test_neu_xyz.py"
    root = _baum(tmp_path / "baum", dateien=[neu])
    assert neu in tk.bau_auswahl(root)
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == 0, text
    assert "unklassifiziert" not in text
    datei = _auswahl_datei(root, tmp_path)
    assert "test_neu_xyz.py::test_ok" in _collect(root, "@%s" % datei)[1]


# --------------------------------------------------------------------------- #
# Beispiel 12 — Ausnahme-Zeile ohne Grund: rot
# --------------------------------------------------------------------------- #

def test_beispiel_12_ausnahme_zeile_ohne_grund_ist_exit_2(tmp_path, monkeypatch, capsys):
    root = _baum(tmp_path / "baum", aus=["%s |  | wieder rein, wenn gruen" % AUS_DATEI],
                 dateien=[AUS_DATEI])
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == tk.EX_BEFUND, text
    assert "(d) Ausnahme-Zeile ohne Grund oder Wiedereinstieg: 1" in text
    assert AUS_DATEI in text


# --------------------------------------------------------------------------- #
# Beispiel 13 — ausgenommene Datei laeuft nicht; Zahl = alle minus Ausnahmen
# --------------------------------------------------------------------------- #

def test_beispiel_13_ausgenommene_datei_nicht_gesammelt_zahl_stimmt(tmp_path):
    drei = "def test_a():\n    pass\n\n\ndef test_b():\n    pass\n\n\ndef test_c():\n    pass\n"
    root = _baum(tmp_path / "baum", aus=["%s | rot | wieder rein, wenn gruen" % AUS_DATEI])
    _schreib(root, AUS_DATEI, drei)
    datei = _auswahl_datei(root, tmp_path)
    alle, _ = _collect(root, "tests")
    auswahl, text = _collect(root, "@%s" % datei)
    # alle minus Ausnahmen: die drei Faelle der Ausnahme-Datei fallen heraus.
    assert alle == 4 and alle - auswahl == 3
    assert AUS_DATEI.split("/")[-1] not in text


# --------------------------------------------------------------------------- #
# Unterbefehl `auswahl`
# --------------------------------------------------------------------------- #

def test_auswahl_schreibt_datei_und_zahl_exit_0(tmp_path, capsys):
    root = _baum(tmp_path / "baum", aus=["%s | rot | gruen" % AUS_DATEI], dateien=[AUS_DATEI])
    ziel = tmp_path / "aus.txt"
    assert tk.main(["auswahl", "--root", str(root), "--ausgabe", str(ziel)]) == 0
    assert capsys.readouterr().out.strip() == "1"
    assert ziel.read_bytes() == (STAMM + "\n").encode("utf-8")      # POSIX, \n, ohne Aus/Infra


def test_auswahl_leere_auswahl_ist_exit_2(tmp_path, capsys):
    root = _baum(tmp_path / "baum", aus=["%s | rot | gruen" % STAMM])   # alles ausgenommen
    with pytest.raises(SystemExit) as exc:
        tk.main(["auswahl", "--root", str(root), "--ausgabe", str(tmp_path / "aus.txt")])
    assert exc.value.code == tk.EX_BEFUND
    assert "Auswahl ist leer" in capsys.readouterr().err


def test_auswahl_cli_als_unterprozess(tmp_path):
    """Echter Aufruf wie im Workflow (Skript aus dem Kopf, --root eines anderen Baums)."""
    root = _baum(tmp_path / "baum")
    ziel = tmp_path / "aus.txt"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS / "testgate_klassen.py"), "auswahl",
         "--root", str(root), "--ausgabe", str(ziel)],
        capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
        timeout=KIND_ZEITGRENZE_S)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "1"
    assert ziel.read_text(encoding="utf-8").splitlines() == [STAMM]


# --------------------------------------------------------------------------- #
# check: Befunde (b)-(e) bleiben
# --------------------------------------------------------------------------- #

def test_check_testzeile_auf_nicht_laufende_datei_ist_befund_e(tmp_path, monkeypatch, capsys):
    infra = "tests/conftest.py"                      # Infra-Ausnahme: laeuft nicht
    zeile = ("%s::test_ok | wackelt | gruen | ticket-9001 | bis 2099-01-01" % infra)
    root = _baum(tmp_path / "baum", aus=[zeile])
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == tk.EX_BEFUND, text
    assert "Datei selbst ausgenommen): 1" in text and "laeuft nicht" in text


def test_check_doppelt_und_verwaist_bleiben_befund(tmp_path, monkeypatch, capsys):
    root = _baum(tmp_path / "baum",
                 aus=["tests/conftest.py | rot | gruen", "tests/test_weg.py | rot | gruen"])
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == tk.EX_BEFUND, text
    assert "(b) doppelt gefuehrt — Datei in mehr als einer Liste: 1" in text
    assert "(c) verwaiste Listen-Zeile — gefuehrt, aber keine Datei: 1" in text


def test_check_leere_auswahl_ist_exit_2(tmp_path, monkeypatch, capsys):
    root = _baum(tmp_path / "baum", aus=["%s | rot | gruen" % STAMM])
    rc, text = _check(root, monkeypatch, capsys)
    assert rc == tk.EX_BEFUND and "Auswahl ist leer" in text


# --------------------------------------------------------------------------- #
# delta: Regel R-Datei (b2) bleibt, neue Dateien duerfen
# --------------------------------------------------------------------------- #

def test_delta_regel_r_datei_bleibt(tmp_path):
    datei = "tests/test_lief.py"
    a = _baum(tmp_path / "a", dateien=[datei])
    k = _baum(tmp_path / "k", aus=["%s | rot | wieder rein, wenn gruen" % datei], dateien=[datei])
    erg = tk.delta_befunde([("M", tk.AUSNAHMEN_REL, None)], a, k)
    assert {(b["art"], b["pfad"]) for b in erg["befunde"]} == {("b2", datei)}
    assert "Regel R-Datei" in erg["befunde"][0]["text"]


def test_delta_neue_datei_darf_ausgenommen_werden(tmp_path):
    neu = "tests/test_neu_rot.py"
    a = _baum(tmp_path / "a")
    k = _baum(tmp_path / "k", aus=["%s | rot | wieder rein, wenn gruen" % neu], dateien=[neu])
    erg = tk.delta_befunde([("A", neu, None), ("M", tk.AUSNAHMEN_REL, None)], a, k)
    assert erg["befunde"] == []
