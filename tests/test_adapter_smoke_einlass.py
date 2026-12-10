"""#3839 (Fehler 2): D6 von `adapter_smoke --dry` betritt den Start-Einlass nie.

Gefangener Fehler (`_runtime/recon_bericht.md`): `_step_bau_verweis()` ruft
`build.main()` im selben Prozess; `cmd_build()` geht in
`startkoordination.einlass("build", …)`, der ab 80 % CPU ohne Frist wartet.
D6 leitet stdout/stderr in `StringIO` um — keine Lebenszeichen — und
`praxis_lauf.fuehre_schritt()` bricht nach `STILLE_MAX = 900 s` ab.

Kein echter Modellstart: die Prozessgrenze (`adapter_puls.warte_beobachtet`) ist
wie im Produktivpfad gemockt. Die Messung meldet 95 % Last, und `time.sleep` der
Einlass-Warteschleife wirft sofort — wartet D6 im Einlass, endet der Test in
unter einer Sekunde rot statt in einem haengenden Waechter-Thread (H1/H4).
"""
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_smoke  # noqa: E402
import startkoordination  # noqa: E402


class _KeinWarten(RuntimeError):
    """Alter Stand: D6 wartet im Einlass — genau der Zustand, den der Test faengt."""


def test_d6_ohne_einlass_bei_last(monkeypatch, tmp_path, capsys):
    # conftest setzt KS_START_KOORDINATION=aus suite-weit; hier die echte Lage.
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    start_dir = tmp_path / "start"
    monkeypatch.setenv("KS_START_DIR", str(start_dir))
    monkeypatch.setattr(startkoordination, "SCHWELLE", 80.0)
    monkeypatch.setattr(startkoordination, "messen", lambda: 95.0)
    # Nur die Uhr/Schlaf-Naht DIESES Moduls; kein prozessweites time.sleep.
    monkeypatch.setattr(
        startkoordination, "time",
        type("Uhr", (), {"time": staticmethod(__import__("time").time),
                         "sleep": staticmethod(_werfen)})())
    r = adapter_smoke._step_bau_verweis()
    ausgabe = capsys.readouterr()
    assert r.status == "PASS", (r.status, r.detail, ausgabe.err[-2000:])
    assert "Einlass" not in r.detail
    # Der Einlass wurde nie betreten: kein Zaehler, keine Nummern-Datei, kein
    # Einlass-Ordner mit Inhalt.
    assert not start_dir.exists() or not any(start_dir.iterdir()), list(start_dir.iterdir())


def _werfen(sekunden):
    raise _KeinWarten("D6 wartet im Start-Einlass (#3839): keine Lebenszeichen, "
                      "praxis_lauf bricht nach STILLE_MAX ab")
