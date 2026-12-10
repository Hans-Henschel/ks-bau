# -*- coding: utf-8 -*-
"""SYS-TESTBAU-01 W-TESTBAU-SPERRE-1 (#1018) - abgenommenes Beispiel 3 als Test.

Beispiel 3 (Hans): Gegeben Windows verweigert das Anlegen der Sperr-Datei einmal
kurz, wenn ein Zaehler schreiben will, dann versucht er es innerhalb der Frist
erneut, und der Wert wird gezaehlt.

Geschrieben VOR dem Bau; der Bauer aendert diese Datei nicht. Erwartung vor dem
Bau: rot (``_sperre_erwerben`` gibt beim ersten ``PermissionError`` sofort
``None`` zurueck, der Wert fehlt). Richtlinie ``regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md``: nur
``tmp_path`` (H5), Umgebung per ``monkeypatch`` (H4), kein ``sleep`` (H2).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO, os.path.join(_REPO, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tor_metrik  # noqa: E402


def test_beispiel_3_anlegen_einmal_verweigert_wird_wiederholt_und_gezaehlt(
        tmp_path: Path, monkeypatch):
    """Beispiel 3: erster Anlege-Versuch -> PermissionError, danach geht es;
    der Zaehler wiederholt und der Wert steht in der Prom-Datei."""
    ordner = tmp_path / "textfile"
    ordner.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(ordner))

    original = tor_metrik._sperre_anlegen
    aufrufe: list = []

    def _einmal_verweigert(pfad):
        aufrufe.append(pfad)
        if len(aufrufe) == 1:
            raise PermissionError(13, "Permission denied", pfad)
        return original(pfad)

    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _einmal_verweigert)

    ergebnis = tor_metrik.schreibe_start_zaehler("set_b3", {"git": {"erfolg": 1}})

    assert len(aufrufe) == 2, (
        f"Beispiel 3: erwartet zwei Anlege-Versuche (einer verweigert, einer "
        f"erfolgreich), waren {len(aufrufe)} - kein Wiederholungs-Versuch")
    assert ergebnis is True, "Beispiel 3: Zaehler-Schreibung wurde uebersprungen"
    text = (ordner / "ks_last_set_b3.prom").read_text(encoding="ascii")
    assert ('ks_prozessstart_total{set="set_b3",art="git",ergebnis="erfolg"} 1'
            in text), "Beispiel 3: der Wert wurde nicht gezaehlt"
