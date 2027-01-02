"""Abnahme-Tests Welle O8 (Ticket #4222): Abweichungs-Prüfung der Späher-Marken.

Geschrieben vor dem Bau von ``scripts/recon_abweichung.py``. Alle Tests arbeiten
auf Wegwerf-Kopien in ``tmp_path``; die echten Repo-Dateien bleiben unberührt.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import shutil
from pathlib import Path
from typing import NamedTuple

REPO = Path(__file__).resolve().parent.parent
SKRIPT = REPO / "scripts" / "recon_abweichung.py"
SPEC_DIR = REPO / ".opencode" / "agent"
ADAPTER_DIR = REPO / ".claude" / "agents"
PAPIER = REPO / "regeln" / "router_fuetter_fleet_spaeher.md"

KLAMMER_ALT = "[belegt | vermutet | nicht prüfbar]"
KLAMMER_NEU = "[belegt | vermutet | ungeprüft]"


def _lies(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def _schreibe(pfad: Path, text: str) -> None:
    pfad.write_bytes(text.encode("utf-8"))


def _kopien(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Kopiert alle Späher-Specs, Adapter und das Papier in Wegwerf-Ordner."""
    specs = sorted(SPEC_DIR.glob("ks-recon-*.md"))
    adapter = sorted(ADAPTER_DIR.glob("ks-recon-*.md"))
    assert specs, "keine Späher-Specs im Repo gefunden"
    assert adapter, "keine Späher-Adapter im Repo gefunden"
    spec_dir = tmp_path / "spec"
    adapter_dir = tmp_path / "adapter"
    spec_dir.mkdir()
    adapter_dir.mkdir()
    for datei in specs:
        shutil.copyfile(datei, spec_dir / datei.name)
    for datei in adapter:
        shutil.copyfile(datei, adapter_dir / datei.name)
    papier = tmp_path / "router_fuetter_fleet_spaeher.md"
    shutil.copyfile(PAPIER, papier)
    return spec_dir, adapter_dir, papier


class Ergebnis(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


def _lauf(*argumente: str) -> Ergebnis:
    # Im selben Prozess (kein Kindprozess, kein Fenster); main() liefert den Exit-Code.
    spec = importlib.util.spec_from_file_location("recon_abweichung", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    ausgabe = io.StringIO()
    fehler = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
        try:
            code = modul.main(list(argumente))
        except SystemExit as ende:  # argparse beendet bei Aufruffehlern selbst
            code = ende.code
    return Ergebnis(code, ausgabe.getvalue(), fehler.getvalue())


def _pruefe(spec_dir: Path, adapter_dir: Path, papier: Path) -> Ergebnis:
    return _lauf(
        "--spec-dir",
        str(spec_dir),
        "--adapter-dir",
        str(adapter_dir),
        "--papier",
        str(papier),
    )


def _befund_zeilen(ergebnis: Ergebnis) -> list[str]:
    return [z for z in ergebnis.stdout.splitlines() if z.startswith("ABWEICHUNG")]


def _reparatur_text(zeile: str) -> str:
    assert "Reparatur:" in zeile, f"Befund ohne Reparaturzeile: {zeile!r}"
    return zeile.split("Reparatur:", 1)[1].strip()


def test_beispiel1_papier_marke_weicht_ab_befund_mit_reparatur(tmp_path: Path) -> None:
    spec_dir, adapter_dir, papier = _kopien(tmp_path)
    text = _lies(papier)
    assert KLAMMER_ALT in text, "Beleg-Klammer im Papier nicht gefunden (Testannahme)"
    _schreibe(papier, text.replace(KLAMMER_ALT, KLAMMER_NEU))

    ergebnis = _pruefe(spec_dir, adapter_dir, papier)

    assert ergebnis.returncode == 1, (ergebnis.stdout, ergebnis.stderr)
    zeilen = _befund_zeilen(ergebnis)
    assert zeilen, f"keine ABWEICHUNG-Zeile: {ergebnis.stdout!r}"
    treffer = [z for z in zeilen if "ks-recon-api.md" in z]
    assert treffer, f"kein Befund nennt ks-recon-api.md: {zeilen!r}"
    assert _reparatur_text(treffer[0]), "Reparatur-Anweisung ist leer"
    # Jede Befundzeile trägt eine nicht leere Reparatur.
    for zeile in zeilen:
        assert _reparatur_text(zeile), zeile


def test_beispiel2_alles_gleich_still(tmp_path: Path) -> None:
    spec_dir, adapter_dir, papier = _kopien(tmp_path)

    ergebnis = _pruefe(spec_dir, adapter_dir, papier)

    assert ergebnis.returncode == 0, (ergebnis.stdout, ergebnis.stderr)
    assert ergebnis.stdout == ""
    assert ergebnis.stderr == ""


def test_adapter_handaenderung_befund_mit_reparatur(tmp_path: Path) -> None:
    spec_dir, adapter_dir, papier = _kopien(tmp_path)
    adapter = adapter_dir / "ks-recon-api.md"
    text = _lies(adapter)
    # Die Titelzeile entfällt; eine Handänderung wird weiter mit Reparatur gemeldet.
    alt = "Lies sie ZUERST"
    assert alt in text, "Spec-Leseanweisung im Adapter nicht gefunden (Testannahme)"
    _schreibe(adapter, text.replace(alt, alt + " von Hand geändert", 1))

    ergebnis = _pruefe(spec_dir, adapter_dir, papier)

    assert ergebnis.returncode == 1, (ergebnis.stdout, ergebnis.stderr)
    zeilen = _befund_zeilen(ergebnis)
    treffer = [z for z in zeilen if "ks-recon-api.md" in z]
    assert treffer, f"kein ABWEICHUNG-Befund zu ks-recon-api.md: {ergebnis.stdout!r}"
    assert _reparatur_text(treffer[0]), "Reparatur-Anweisung ist leer"


def test_paragraph_verweis_ohne_abschnitt_befund(tmp_path: Path) -> None:
    spec_dir, adapter_dir, papier = _kopien(tmp_path)
    spec = spec_dir / "ks-recon-api.md"
    text = _lies(spec)
    assert "§3.1" in text, "§3.1-Verweis in der Spec nicht gefunden (Testannahme)"
    assert "§9.9" not in _lies(papier)
    _schreibe(spec, text.replace("§3.1", "§9.9", 1))

    ergebnis = _pruefe(spec_dir, adapter_dir, papier)

    assert ergebnis.returncode == 1, (ergebnis.stdout, ergebnis.stderr)
    zeilen = _befund_zeilen(ergebnis)
    treffer = [z for z in zeilen if "§9.9" in z]
    assert treffer, f"keine Befundzeile nennt §9.9: {ergebnis.stdout!r}"
    assert "ks-recon-api.md" in treffer[0]
    assert _reparatur_text(treffer[0]), "Reparatur-Anweisung ist leer"


def test_repo_synchron_still() -> None:
    ergebnis = _lauf()

    assert ergebnis.returncode == 0, (ergebnis.stdout, ergebnis.stderr)
    assert ergebnis.stdout == ""
    assert ergebnis.stderr == ""
