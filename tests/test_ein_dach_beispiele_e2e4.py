"""Beispiel-Tests E2/E4 "Ein Dach" (Beispiele 2, 3, 5 der Abnahme), geschrieben VOR dem Bau.

Schnittstelle, die diese Tests festlegen (Modul ``scripts/routinen_karte.py``, gibt es noch nicht):

    termine_bewerten(routine, termine, laeufe, app_fenster, jetzt) -> list[dict]

Reine Funktion, kein Orca-Aufruf, keine Uhr. Eingaben:
- ``routine``: dict mit ``name`` (z. B. ``"langfuse-sicherung"``).
- ``termine``: Liste aufsteigender, zeitzonen-bewusster ``datetime`` (Soll-Termine T).
- ``laeufe``: Liste von dict in Orcas Form (``automations runs --json``): ``scheduledFor`` (ms seit
  Epoche), ``status`` (``completed``/``skipped_precheck``/``dispatch_failed``), ``trigger``,
  ``precheckResult`` (``durationMs``, ``stdout``, ``error``), ``outputSnapshot.content``/``truncated``,
  ``startedAt`` (ms, Start des Laufs; fehlt es, gilt ``precheckResult.startedAt``).
- ``app_fenster``: Liste von (von, bis) mit zeitzonen-bewussten ``datetime``; ``bis=None`` heisst
  "App noch offen" (arbeitsfaehig seit ``von``, E4 Lebenszeichen U).
- ``jetzt``: zeitzonen-bewusste ``datetime``.
Rueckgabe: je Termin ein dict mit den Schluesseln ``termin``, ``zustand``, ``grund`` (Klartext oder
None), ``dauer_ms`` (oder None), ``start`` (oder None), ``ergebnis`` (``gelungen``/``gescheitert``/
``unbekannt``/None). ``zustand`` ist einer von: ``puenktlich``, ``nachgeholt``, ``uebersprungen``,
``fehlgeschlagen``, ``laeuft``, ``wartet_auf_orca``, ``ausgeblieben``, ``nicht_messbar``,
``ausstehend``.

Testgrenzen: fangen Zustaende "wartet auf Orca"/"nachgeholt"/"uebersprungen" mit Grund und Dauer aus
nachgebildeten Orca-Laeufen (Felder wie in docs/belege/ein_dach_e0/L0_orca_runs.json); fangen nicht
die Cockpit-Darstellung (E6) und nicht echtes Orca-Verhalten.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))



def _karte():
    """Import im Test: fehlt das Modul vor dem Bau, wird jeder Test rot (ModuleNotFoundError)."""
    return importlib.import_module("routinen_karte")


def _ms(dt):
    return int(dt.timestamp() * 1000)


def _lauf(termin, status, start, dauer_ms, *, stdout="", error=None, ergebnis_zeile=None):
    lauf = {
        "scheduledFor": _ms(termin),
        "status": status,
        "trigger": "scheduled",
        "startedAt": _ms(start),
        "precheckResult": {
            "exitCode": 0 if status == "completed" else 1,
            "durationMs": dauer_ms,
            "stdout": stdout,
            "error": error,
        },
        "outputSnapshot": None,
    }
    if ergebnis_zeile is not None:
        lauf["outputSnapshot"] = {"format": "plain_text", "content": ergebnis_zeile, "truncated": False}
    return lauf


def test_beispiel_2_orca_ueber_nacht_zu():
    """Plan Z.349: vor dem Oeffnen "wartet auf Orca" (kein roter Alarm), danach "nachgeholt"."""
    routine = {"name": "pr-tag"}
    termin = datetime(2026, 12, 9, 2, 30, tzinfo=UTC)
    abend_zu = datetime(2026, 12, 8, 22, 0, tzinfo=UTC)
    # Vorher: Orca ist seit gestern Abend zu, es ist 06:00, kein Lauf zum Termin.
    vorher = _karte().termine_bewerten(
        routine, [termin], [], [(datetime(2026, 12, 8, 8, 0, tzinfo=UTC), abend_zu)],
        datetime(2026, 12, 9, 6, 0, tzinfo=UTC))
    assert len(vorher) == 1
    assert vorher[0]["termin"] == termin
    assert vorher[0]["zustand"] == "wartet_auf_orca"
    assert vorher[0]["zustand"] not in ("ausgeblieben", "fehlgeschlagen")
    # Nachher: Orca wurde um 07:00 geoeffnet und holt den Termin um 07:01 nach.
    auf = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
    start = datetime(2026, 12, 9, 7, 1, tzinfo=UTC)
    lauf = _lauf(termin, "completed", start, 1500, stdout="precheck - ok abc123",
                 ergebnis_zeile="ERGEBNIS \u00b7 pr-tag \u00b7 Exit 0 \u00b7 OK")
    nachher = _karte().termine_bewerten(
        routine, [termin], [lauf], [(datetime(2026, 12, 8, 8, 0, tzinfo=UTC), abend_zu), (auf, None)],
        datetime(2026, 12, 9, 7, 30, tzinfo=UTC))
    assert nachher[0]["zustand"] == "nachgeholt"
    assert nachher[0]["start"] == start
    assert nachher[0]["ergebnis"] == "gelungen"


def test_beispiel_3_vorpruefung_abgebrochen_mit_grund():
    """Plan Z.350: Vorpruefung bricht ab -> "uebersprungen" mit Grund und gemessener Dauer
    (heute nur "ausgeblieben" ohne Grund, 5 verpasste Termine am 2026-12-06 14:00)."""
    routine = {"name": "pr-tag"}
    # Die fuenf echten Termine (UTC) und Nachhol-Schub um 13:00 UTC (= 14:00 Ortszeit);
    # Werte aus docs/belege/ein_dach_e0/L0_orca_runs.json (Vorpruefung nach 60 s abgebrochen).
    sollzeiten = [1796520600000, 1796529600000, 1796533200000, 1796538600000, 1796561100000]
    termine = [datetime.fromtimestamp(ms / 1000, UTC) for ms in sollzeiten]
    start = datetime(2026, 12, 6, 13, 0, 16, tzinfo=UTC)
    dauern = [60531, 60472, 60521, 60462, 60200]
    laeufe = [
        {
            "scheduledFor": ms,
            "status": "skipped_precheck",
            "trigger": "scheduled",
            "startedAt": _ms(start),
            "precheckResult": {"exitCode": None, "timedOut": True, "durationMs": d,
                               "stdout": "", "error": "Precheck timed out after 60s."},
        }
        for ms, d in zip(sollzeiten, dauern)
    ]
    ergebnis = _karte().termine_bewerten(
        routine, termine, laeufe, [(datetime(2026, 12, 6, 12, 59, tzinfo=UTC), None)],
        datetime(2026, 12, 6, 14, 0, tzinfo=UTC))
    assert len(ergebnis) == 5
    for eintrag, d in zip(ergebnis, dauern):
        assert eintrag["zustand"] == "uebersprungen"
        assert eintrag["zustand"] != "ausgeblieben"
        grund = eintrag["grund"]
        assert isinstance(grund, str)
        # Kennwoerter aus den echten Feldern: error "Precheck timed out after 60s.", timedOut=True
        assert any(k in grund.lower() for k in ("zeitüberschreitung", "timeout", "timed out", "zeitlimit")), grund
        assert eintrag["dauer_ms"] == d  # gemessene Dauer, nicht geschaetzt


def test_beispiel_5_hauptordner_grund_klartext():
    """Plan Z.352: Lauf 2026-12-06 21:00 uebersprungen -> Grund im Klartext in der Zeile."""
    routine = {"name": "langfuse-sicherung"}
    termin = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)  # 21:00 Ortszeit
    lauf = _lauf(
        termin, "skipped_precheck", termin + timedelta(seconds=101), 7660,
        stdout="precheck \ufffd Hauptordner d146b01e7 steht nicht auf origin/main 8b902ef18\r\n")
    ergebnis = _karte().termine_bewerten(
        routine, [termin], [lauf], [(datetime(2026, 12, 6, 8, 0, tzinfo=UTC), None)],
        datetime(2026, 12, 6, 20, 30, tzinfo=UTC))
    assert len(ergebnis) == 1
    assert ergebnis[0]["zustand"] == "uebersprungen"
    assert ergebnis[0]["grund"] == "übersprungen: Hauptordner steht nicht auf origin/main"
    assert ergebnis[0]["dauer_ms"] == 7660
