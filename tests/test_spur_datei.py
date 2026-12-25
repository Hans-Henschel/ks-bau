"""#5423 Nachbesserung 3: Prozess-sicheres Protokoll-Anhaengen (`tests/_spur_datei.py`).

V1: Echte Kindprozesse sind hier das Gepruefte (OS-Dateisperre ueber Prozessgrenzen hinweg).
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(TESTS_DIR))

from start_hilfe import verborgen_kwargs  # noqa: E402
from tests._warten import warte_bis  # noqa: E402
import _spur_datei  # noqa: E402

pytestmark = pytest.mark.schwer(warum_nicht_leichter="braucht echte gleichzeitige Prozesse: geprueft wird die Dateisperre ueber Prozessgrenzen; eine Attrappe beweist sie nicht", zustaendig="ticket-5423")

# Werte fuer Lastprobe: 6 Prozesse x 80 Zeilen x 600 Zeichen Nutzlast (~320 KB gesamt).
# Quelle: lokal gemessen gegen ungesperrtes open(..., "a") unter Windows (zeigt zuverlaessig
# zerrissene/verlorene Zeilen bei < 5 s Laufzeit). Konsequenz: hohe echte Parallelitaet
# ueber alle Prozesse hinweg bei kurzer Laufzeit.
PROZESSE = 6
ZEILEN_JE_PROZESS = 80
NUTZLAST_LAENGE = 600
# Wert: 30 s | Quelle: H6-Haengeschutz analog tests/test_nachzug_fuellstand.py |
# Konsequenz: ein haengender Kindprozess endet als roter Test statt die Maschine zu blockieren.
PROZESS_ZEITGRENZE_S = 30

SCHREIBER_SKRIPT = r"""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, sys.argv[1])
from _spur_datei import zeile_anhaengen

ziel = sys.argv[2]
nr = int(sys.argv[3])
anzahl = int(sys.argv[4])
nutzlast = "x" * int(sys.argv[5])
bereit_pfad = Path(sys.argv[6])
los_pfad = Path(sys.argv[7])

bereit_pfad.write_text(str(os.getpid()), encoding="utf-8")
ende = time.monotonic() + 20.0
while not los_pfad.exists():
    if time.monotonic() >= ende:
        raise SystemExit("Startbarriere nicht geoeffnet")
    time.sleep(0.005)

for i in range(anzahl):
    zeile = json.dumps({"p": nr, "i": i, "payload": nutzlast})
    zeile_anhaengen(ziel, zeile)
"""


def test_gleichzeitige_schreiber_verlieren_keine_zeile(tmp_path):
    """Mehrere echte Prozesse schreiben gleichzeitig viele lange Zeilen; alle bleiben intakt."""
    skript = tmp_path / "schreiber.py"
    skript.write_text(SCHREIBER_SKRIPT, encoding="utf-8")
    ziel = tmp_path / "spur.jsonl"
    los = tmp_path / "los"
    bereit = [tmp_path / f"bereit_{nr}" for nr in range(PROZESSE)]
    kinder = []
    try:
        for nr in range(PROZESSE):
            kinder.append(subprocess.Popen(
                [sys.executable, str(skript), str(TESTS_DIR), str(ziel),
                 str(nr), str(ZEILEN_JE_PROZESS), str(NUTZLAST_LAENGE),
                 str(bereit[nr]), str(los)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                **verborgen_kwargs(),
            ))
        warte_bis(
            lambda: all(p.exists() for p in bereit),
            PROZESS_ZEITGRENZE_S,
            "nicht alle Schreiber-Prozesse meldeten sich bereit",
        )
        los.write_text("los", encoding="utf-8")
        for kind in kinder:
            out, err = kind.communicate(timeout=PROZESS_ZEITGRENZE_S)
            assert kind.returncode == 0, f"Kind-Exit {kind.returncode}: {out}{err}"
    finally:
        los.write_text("los", encoding="utf-8")
        for kind in kinder:
            if kind.poll() is None:
                kind.kill()
                kind.communicate(timeout=PROZESS_ZEITGRENZE_S)

    zeilen = ziel.read_text(encoding="utf-8").splitlines()
    erwartet_anzahl = PROZESSE * ZEILEN_JE_PROZESS
    assert len(zeilen) == erwartet_anzahl, f"erwartet {erwartet_anzahl} Zeilen, erhalten {len(zeilen)}"
    gesehen = set()
    erwartete_nutzlast = "x" * NUTZLAST_LAENGE
    for idx, roh in enumerate(zeilen):
        daten = json.loads(roh)
        assert daten["payload"] == erwartete_nutzlast, f"Zeile {idx} beschaedigt"
        schluessel = (daten["p"], daten["i"])
        assert schluessel not in gesehen, f"doppelter Eintrag {schluessel}"
        gesehen.add(schluessel)
    erwartet = {(p, i) for p in range(PROZESSE) for i in range(ZEILEN_JE_PROZESS)}
    assert gesehen == erwartet


def test_sperre_belegt_scheitert_laut_ohne_zu_schreiben(tmp_path):
    """Bleibt die Sperre belegt, scheitert zeile_anhaengen laut und schreibt nie ungesperrt."""
    ziel = tmp_path / "spur.jsonl"
    sperr_pfad = Path(str(ziel) + ".lock")
    with open(sperr_pfad, "a+b") as halter:
        _spur_datei._sperre_einmal(halter)
        try:
            with pytest.raises(TimeoutError, match="Dateisperre"):
                _spur_datei.zeile_anhaengen(ziel, json.dumps({"ok": False}), frist_s=0.05)
        finally:
            _spur_datei._sperre_freigeben(halter)
    assert not ziel.exists()


def test_ohne_os_sperrmodul_scheitert_laut_ohne_zu_schreiben(tmp_path, monkeypatch):
    """Ohne verfuegbares OS-Sperrmodul wird laut abgebrochen statt still ohne Sperre zu schreiben."""
    ziel = tmp_path / "spur.jsonl"
    monkeypatch.setattr(_spur_datei, "msvcrt", None)
    monkeypatch.setattr(_spur_datei, "fcntl", None)
    with pytest.raises(RuntimeError, match="Keine Betriebssystem-Dateisperre"):
        _spur_datei.zeile_anhaengen(ziel, json.dumps({"ok": False}))
    assert not ziel.exists()
