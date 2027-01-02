# -*- coding: utf-8 -*-
"""Gemeinsames Warte-Hilfsmittel der Tests: ``warte_bis``.

Zweck: auf ein Ereignis warten, indem die Bedingung in kurzem Takt NEU gelesen
wird, mit einem grosszuegigen Deckel; kein festes ``sleep`` (regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md
H2). Eine duenne Huelle um ``tenacity`` (Fremdloesung vor Eigenbau), keine eigene
Warteschleife.

Herkunft: Hans-Entscheid F1 2026-10-23 (``tenacity`` als Grundlage) und Park P9
(gemeinsamer Helfer bei zweitem Bedarf), umgesetzt in W-TESTBAU-SPERRE-1 (#1018).
Dies ist nur der gemeinsame Helfer; die 8 Bestands-Warte-Helfer bleiben unberuehrt.

Werte (Wert + Quelle + Konsequenz):
    - ``TAKT_SEKUNDEN = 0.05`` -- Quelle: derselbe Takt wie der bisherige
      Bestands-Helfer ``_warte_auf_ready`` und ``tor_metrik.SPERRE_POLL_SEKUNDEN``
      (20 Lesungen je Sekunde). Konsequenz: eine leichte Last auf einem ruhenden
      Wartevorgang; ein Ereignis wird hoechstens 0,05 s spaeter bemerkt.
    - Der Deckel (``deckel_s``) ist Pflichtparameter ohne Vorgabe: jeder Aufrufer
      nennt und begruendet seinen eigenen Wert, es gibt hier keinen stillen Limit.
"""
from __future__ import annotations

from tenacity import Retrying, retry_if_result, stop_after_delay, wait_fixed

TAKT_SEKUNDEN = 0.05


def warte_bis(bedingung, deckel_s: float, meldung: str):
    """Liest ``bedingung()`` im Takt ``TAKT_SEKUNDEN`` neu, bis sie einen wahren
    Wert liefert; gibt diesen letzten wahren Wert zurueck.

    Laeuft der Deckel ``deckel_s`` (Sekunden) ab, ohne dass ein wahrer Wert kam,
    wirft sie ``AssertionError`` mit ``meldung``, Takt, Deckel und dem letzten
    Wert. Eine Ausnahme aus ``bedingung`` wird nicht geschluckt, sie laeuft
    unveraendert durch.
    """
    def _deckel_abgelaufen(retry_state):
        # Nur der eigene Deckel-Ablauf kommt hier an; eine Ausnahme aus
        # ``bedingung`` wird von tenacity unveraendert weitergereicht (kein RetryError).
        raise AssertionError(
            f"{meldung} (Takt {TAKT_SEKUNDEN} s, Deckel {deckel_s} s, "
            f"letzter Wert: {retry_state.outcome.result()!r})")

    wiederholung = Retrying(
        retry=retry_if_result(lambda wert: not wert),
        stop=stop_after_delay(deckel_s),
        wait=wait_fixed(TAKT_SEKUNDEN),
        retry_error_callback=_deckel_abgelaufen,
    )
    return wiederholung(bedingung)
