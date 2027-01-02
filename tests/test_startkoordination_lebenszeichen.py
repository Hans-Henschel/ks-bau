"""#3839 (Fehler 3): wer im Start-Einlass wartet, sendet regelmaessig ein Lebenszeichen.

Gefangener Fehler (`_runtime/recon_bericht.md`, Lauf #3483): die Warteschleife in
`startkoordination.anfragen()` schrieb nur beim Eintritt und beim Platzwechsel.
Wartet ein Schritt bei gleichbleibendem Platz laenger als die Stille-Grenze,
sendet er keine Bytes und `praxis_lauf.fuehre_schritt()` bricht ihn nach
`STILLE_MAX = 900 s` ab — obwohl der Einlass selbst gar keine Frist hat.

Kein echtes Warten: Uhr und Schlaf sind gefaelscht, der Platz bleibt gleich, und
der Test bricht nach einer endlichen Zahl Zyklen ueber die gefaelschte Uhr ab
(H1/H4: kein Waechter-Thread).
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import startkoordination as sk  # noqa: E402


class _Abbruch(Exception):
    """Endlicher Abbruch des Testlaufs ueber die gefaelschte Uhr."""


def test_warten_sendet_lebenszeichen(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    monkeypatch.setattr(sk, "EINSCHWING_SEKUNDEN", 75.0)
    # Dauerhaft 95 % Last: der Platz aendert sich nie.
    monkeypatch.setattr(sk, "messen", lambda: 95.0)

    zyklen = []
    # Ein Uhr-Objekt fuer die Modul-Uhr `sk.time`: dieselbe Naht, ueber die der
    # ganze Warteweg seine Wartezeit misst. Sie laeuft je gefaelschtem Schlaf um
    # einen Zyklus weiter — kein echter `time.sleep`, kein Warten.
    uhr = SimpleNamespace(time=lambda: 1_000.0 + 15.0 * len(zyklen))

    def schlafen(sekunden):
        zyklen.append(sekunden)
        if len(zyklen) > 30:              # endliche Zykluszahl, kein Warten
            raise _Abbruch("Testlauf beendet")

    uhr.sleep = schlafen
    monkeypatch.setattr(sk, "time", uhr)

    with pytest.raises(_Abbruch):
        sk.anfragen("build", "lebenszeichen", zyklus=sk.ZYKLUS_SEKUNDEN)

    # 30 Zyklen a 15 s = 450 s bei gleichbleibendem Platz: ohne Lebenszeichen
    # gaebe es genau EINE Zeile (den Eintritt). Mit Lebenszeichen kommt nach
    # LEBENSZEICHEN_S = 300 s eine zweite hinzu.
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if "wartet" in z]
    assert len(zeilen) >= 2, err
    assert "wartet weiter auf Einlass: Platz 1" in zeilen[-1], zeilen
    assert any("seit 300 s" in z or "seit 315 s" in z for z in zeilen[1:]), zeilen


def test_lebenszeichen_abstand_ist_ein_drittel_der_stille_grenze():
    """Absicherung: Wert 300 s, Quelle STILLE_MAX/3 (P0 „keine stillen Limits")."""
    import adapter_puls
    assert sk.LEBENSZEICHEN_S == 300.0
    assert adapter_puls.STILLE_MAX / sk.LEBENSZEICHEN_S >= 3.0
