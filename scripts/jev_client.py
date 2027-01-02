"""jev_client.py -- duenner Aufruf-Baustein fuer Jev (TypeSafe AI "System One").

Zweck: EINE Funktion `frage()`, die eine Lage (state) + typisierte Fragen
(noul/choice/score) an Jev sendet und typisierte Antworten (Wert +
Wahrscheinlichkeit) zurueckgibt. Jev ist kein Gespraechs-Modell -- es wird
nicht ueber den ueblichen Kommandozeilen-Weg (opencode run) erreicht, sondern
ueber den eigenen Zen-systemone-Endpoint.

Konsument: SYS-DECISION-LAYER-01 W2 -- dort ist noch nichts gebaut,
nur die Schnittstelle benannt (state + questions -> typisierte Antworten mit
Wahrscheinlichkeiten). Dieses Modul hat aktuell KEINEN Aufrufer im Repo.

Quelle: BAUPLAN_SYS-MODELLEINSATZ-01.md §1b (Welle W-MODELLEINSATZ-0).
Pfad-Entscheidung: der E1-Probeaufruf (2026-09-26, `jev-1.13-free`) hat belegt,
dass der Zen-Endpoint die Paket-Anfragen von `langchain-typesafe` annimmt und
der Lauf in LangSmith sichtbar wird -- also Pfad A (`TypeSafeClassifier`).
Pfad B (dünner HTTP-Eigenbau als Rueckfall) ist NICHT gebaut, weil E1
erfolgreich war (Bauplan §1b Entscheidung 1).

Secret-Regel (P0 "Keine Secrets lesen/kopieren"): der Schluessel kommt
ausschliesslich aus der Umgebungsvariable ZEN_API_KEY (von Hans gesetzt,
ausserhalb des Repos) und wird NIE geloggt, in eine Datei geschrieben oder in
os.environ zurueckgeschrieben -- er geht direkt als `api_key`-Parameter an
`TypeSafeClassifier`. KS liest den Schluessel nie aus OpenCodes Anmeldedatei
(auth.json).
"""

from __future__ import annotations

import os
from typing import Any, Dict, Union

from langchain_typesafe import ChoiceAnswer, NoulAnswer, ScoreAnswer, TypeSafeClassifier
from langchain_typesafe.types import Question

# Basis-URL des Zen-Endpoints. Quelle: BAUPLAN_SYS-MODELLEINSATZ-01.md §1b, E1-Messung
# 2026-09-25/26 -- das Paket haengt selbst "/v1/systemone" an (installiertes Paket:
# langchain_typesafe/classifier.py:426, TypeSafeClassifier._endpoint), hier steht nur die von
# E1 bestaetigte Basis, nicht der volle Pfad.
ZEN_BASE_URL = "https://opencode.ai/zen"

# Default-Modell: Hans-Gratis-Variante -- der E1-Probeaufruf lief gegen genau dieses
# Modell (Bauplan §1b E1-Abnahme). Der Paket-eigene Default waere "jev-latest"
# (installiertes Paket: TypeSafeClassifier.model-Feld) -- bewusst NICHT uebernommen,
# Hans hat sich auf die Gratis-Variante festgelegt (Router-Beleg, Probeaufruf 2026-09-26).
DEFAULT_MODEL = "jev-1.13-free"

# Timeout-Default: identisch mit dem Paket-eigenen Default (installiertes Paket:
# TypeSafeClassifier.timeout-Feld, default=30.0) -- hier nur explizit gemacht, keine
# eigene Fristsetzung.
DEFAULT_TIMEOUT = 30.0

# Antwort-Typen, die das Paket je Frage-Typ liefert (noul/choice/score).
JevAntwort = Union[NoulAnswer, ChoiceAnswer, ScoreAnswer]


class JevSchluesselFehlt(RuntimeError):
    """ZEN_API_KEY ist nicht gesetzt -- ohne Schluessel kein Jev-Aufruf.

    Fail-closed nach dem Muster `scripts/langstack_bau.py` (`netz_voraussetzung_pruefen`,
    dort `VoraussetzungFehlt` fuer `LANGSMITH_API_KEY`): lauter Fehler statt stillem
    Ausbleiben, nie einen Wert in der Meldung.
    """


def frage(
    state: str,
    fragen: Dict[str, Question],
    *,
    model: str = DEFAULT_MODEL,
    timeout: float = DEFAULT_TIMEOUT,
) -> Dict[str, JevAntwort]:
    """Stellt Jev eine Lage + typisierte Fragen, gibt typisierte Antworten zurueck.

    Args:
        state: die Lage als Freitext (oder strukturierte Form, die das Paket akzeptiert).
        fragen: Frage-ID -> Frage-Objekt (`Noul`/`Choice`/`Score` aus `langchain_typesafe`).
        model: Jev-Modell-ID (Default: Hans-Gratis-Variante `jev-1.13-free`).
        timeout: Sekunden bis zum Abbruch (Default: Paket-Default 30.0).

    Returns:
        Dict Frage-ID -> Antwort-Objekt (`NoulAnswer`/`ChoiceAnswer`/`ScoreAnswer`).
        Jede Antwort traegt ihren Typ, ihren Wert und eine Wahrscheinlichkeit bzw.
        Konfidenz -- die Zusicherung aus dem Konzept ("Werte + wie sicher sich Jev ist").

    Raises:
        JevSchluesselFehlt: `ZEN_API_KEY` ist nicht gesetzt.
        Exception: jeder Netzwerk-/HTTP-/Validierungs-Fehler des Pakets wird
            durchgereicht, nicht verschluckt -- kein stilles Absenken, kein Retry,
            keine Queue (Bauplan §1b Punkt NEU `scripts/jev_client.py`).
    """
    schluessel = os.environ.get("ZEN_API_KEY")
    if not schluessel:
        raise JevSchluesselFehlt(
            "ZEN_API_KEY ist nicht gesetzt -- ohne Schluessel wird kein Jev-Aufruf "
            "ausgefuehrt."
        )

    classifier = TypeSafeClassifier(
        model=model,
        api_key=schluessel,
        base_url=ZEN_BASE_URL,
        timeout=timeout,
    )

    request: Dict[str, Any] = {"state": state, "questions": fragen}
    response = classifier.invoke(request)
    return dict(response.answers)
