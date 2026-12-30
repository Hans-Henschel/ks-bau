"""Bau-Graph -> Langfuse (W-LANGFUSE-GRAPH-1, E3, Weg A = CallbackHandler).

Liefert fuer EINEN Graph-Lauf die Ergaenzung der LangGraph-`config`:
  * `callbacks`: der Langfuse-`CallbackHandler` — jeder Knoten wird eine
    eigene Beobachtung;
  * feste Spur-Kennung aus der `welle_id` (`Langfuse.create_trace_id(seed=)`):
    Erst-Prozess und `--fortsetzen`-Prozess haengen an DIESELBE Spur;
  * `metadata`: `welle_id`, `set_id` und die Lauf-Schalter (Ablese-Katalog K6).

fail-open (Systemgrenze Telemetrie, P0 "Fallbacks nur an Systemgrenzen"):
  Wert    = leere Ergaenzung `{}` -> der Graph laeuft unveraendert.
  Quelle  = fehlendes Paket / fehlende Schluessel-Variablen / Dienst nicht
            erreichbar (Health-Abfrage, Zeitgrenze `HEALTH_TIMEOUT_S`).
  Konsequenz = dieser Lauf hat KEINE Langfuse-Spur; genau EINE laute
            stderr-Zeile je Prozess nennt den Grund. Keine Schluesselwerte,
            keine URL in Log oder Metadaten — nur die NAMEN der Variablen.
"""
from __future__ import annotations

from contextlib import contextmanager

import json
import os
import sys
import urllib.request

# Wert 2.0 s (Quelle: Plan-Entscheid fail-open, Dienst lokal auf 127.0.0.1;
# Health antwortet in Millisekunden). Konsequenz: ein haengender Dienst kostet
# den Graph-Start hoechstens diese Zeit, danach laeuft der Graph ohne Spur.
HEALTH_TIMEOUT_S = 2.0

_SCHLUESSEL_VARIABLEN = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
_URL_VARIABLEN = ("LANGFUSE_BASE_URL", "LANGFUSE_HOST")  # Reihenfolge wie das Paket

_hat_gemeldet = False
_aktiv = False


def _melden(grund: str) -> None:
    """Genau eine laute Zeile je Prozess (nie still, nie wiederholt)."""
    global _hat_gemeldet
    if _hat_gemeldet:
        return
    _hat_gemeldet = True
    sys.stderr.write(
        "[LANGFUSE-TELEMETRIE] aus — %s. Der Graph laeuft unveraendert, "
        "dieser Lauf hat keine Langfuse-Spur.\n" % grund)


def _basis_url():
    for name in _URL_VARIABLEN:
        wert = os.environ.get(name, "").strip()
        if wert:
            return wert.rstrip("/")
    return None


def _dienst_erreichbar(basis: str):
    """(ok, Fehlerart). Nur die Fehlerart, nie URL oder Antworttext."""
    try:
        with urllib.request.urlopen(basis + "/api/public/health",  # noqa: S310 - Langfuse-Endpunkt aus eigener Umgebung
                                    timeout=HEALTH_TIMEOUT_S) as r:
            return (r.status == 200, "HTTP %s" % r.status)
    except Exception as exc:  # noqa: BLE001 — Systemgrenze, Grund wird gemeldet
        return (False, type(exc).__name__)


def schalter_aus_state(state: dict, stations_profil_aktiv: bool) -> dict:
    """K6: die Lauf-Schalter als reine Textwerte (Metadaten sind Strings).
    Teil 2 E4a: dazu `vorfeld_tor` (`scharf`/`aus`) und `plan_auftrag`
    (`ja`/`nein` — NIE der Pfad, Wert-Entscheid Router 2026-10-23)."""
    plan = state.get("plan_auftrag")
    return {
        "konflikt_tor": "scharf" if state.get("konflikt_tor_scharf") else "aus",
        "freigabe_quelle": "lock" if state.get("freigabe_lock_scharf") else "lauf",
        "uebernahme_tor": "scharf" if state.get("uebernahme_tor_scharf") else "aus",
        "stations_profil_aktiv": "ja" if stations_profil_aktiv else "nein",
        "vorfeld_tor": "scharf" if state.get("vorfeld_tor_scharf") else "aus",
        "plan_auftrag": "ja" if plan is not None and str(plan).strip() else "nein",
    }


# Teil 2 E4b: Block-Felder des GraphState -> Kurzwort, in der Pruef-Reihenfolge
# des Plans (BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01, Teil 2, Zeile E4b). Ein neues
# `*_block_grund`-Feld im GraphState ohne Eintrag hier faengt der Test
# `test_jedes_block_feld_hat_ein_kurzwort` ab (sonst hiesse es still
# `durchgelaufen`).
AUSGANG_BLOCK_FELDER = (
    ("invarianten_block_grund", "invarianten_block"),
    # SYS-GRAPH-PFLEGE-01: der Teil (--von/--bis) war vor dem Lauf nicht fahrbar.
    ("teil_block_grund", "teil_block"),
    ("plan_block_grund", "plan_block"),
    ("plandoc_block_grund", "plandoc_block"),
    ("vorfeld_block_grund", "vorfeld_block"),
    ("beispiel_block_grund", "beispiel_block"),
    ("freigabe_block_grund", "freigabe_block"),
    ("bau_go_block_grund", "bau_go_block"),
    ("uebernahme_block_grund", "uebernahme_block"),
    ("commit_block_grund", "commit_block"),
    ("abschluss_block_grund", "abschluss_block"),
)


def ausgang(final_state) -> str:
    """E4b: wie endete der Lauf? Reine Ableitung aus `final_state`, keine
    Graph-Logik; erstes zutreffendes gewinnt:
    offener Halt (`__interrupt__`, wie `bau_go_wartet`) -> `halt` ·
    `abbruch_grund` -> `abbruch` · je gesetztes Block-Feld sein Kurzwort ·
    `build_returncode`/`pruefen_returncode` nicht beide 0 -> `fehlgeschlagen`
    (wie `main`: `== 0`-Pruefung, fehlend zaehlt als nicht 0; #1528: Bau-Exit 3
    oder Exit 1 mit Abbruch still und Commit dieser Runde zaehlt als Bau ok) ·
    sonst `durchgelaufen`.
    Offen benannt (Plan E4b): Test-Beleg/Test-Tor rechnet nur `main` aus —
    ein solcher Exit 1 traegt hier `durchgelaufen` (geparkter E4c)."""
    st = final_state if isinstance(final_state, dict) else {}
    if st.get("__interrupt__"):
        return "halt"
    if st.get("abbruch_grund"):
        return "abbruch"
    for feld, wort in AUSGANG_BLOCK_FELDER:
        if st.get(feld):
            return wort
    import eskalation  # lokal: Telemetrie bleibt ohne Import-Kopplung beim Laden
    bau_ok = (st.get("build_returncode") == 0
              or eskalation.bau_ergebnis_vorhanden(st))
    if not (bau_ok and st.get("pruefen_returncode") == 0):
        return "fehlgeschlagen"
    return "durchgelaufen"


@contextmanager
def _import_mit_einem_openblas_thread():
    if "OPENBLAS_NUM_THREADS" in os.environ or "OMP_NUM_THREADS" in os.environ:
        yield
        return
    # 1 Thread; Messung #6140: 814 auf 74 MB. numpy rechnet in diesem
    # Prozess einfaedig; Kinder erben nach dem Import keine Einstellung.
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        yield
    finally:
        del os.environ["OPENBLAS_NUM_THREADS"]


def config_ergaenzung(welle_id: str, set_id: str, schalter=None) -> dict:
    """Ergaenzung fuer die LangGraph-`config` — oder `{}` (fail-open, laut)."""
    global _aktiv
    fehlend = [n for n in _SCHLUESSEL_VARIABLEN if not os.environ.get(n)]
    if fehlend:
        _melden("Variable(n) nicht gesetzt: %s" % ", ".join(fehlend))
        return {}
    basis = _basis_url()
    if not basis:
        _melden("weder LANGFUSE_BASE_URL noch LANGFUSE_HOST gesetzt")
        return {}
    try:
        with _import_mit_einem_openblas_thread():
            from langfuse import Langfuse
            from langfuse.langchain import CallbackHandler
    except Exception as exc:  # noqa: BLE001
        _melden("Paket langfuse nicht ladbar (%s)" % type(exc).__name__)
        return {}
    ok, art = _dienst_erreichbar(basis)
    if not ok:
        _melden("Dienst nicht erreichbar (%s)" % art)
        return {}
    try:
        trace_id = Langfuse.create_trace_id(seed=str(welle_id))
        handler = CallbackHandler(trace_context={"trace_id": trace_id})
    except Exception as exc:  # noqa: BLE001
        _melden("Handler nicht erzeugbar (%s)" % type(exc).__name__)
        return {}
    metadata = {
        "welle_id": str(welle_id),
        "langfuse_tags": ["ks-bau-graph", "welle:%s" % welle_id],
    }
    if set_id is not None and str(set_id).strip():  # fehlend -> weglassen, nie "None"
        metadata["set_id"] = str(set_id)
    metadata.update({k: str(v) for k, v in (schalter or {}).items() if v is not None})
    _aktiv = True
    return {"callbacks": [handler], "metadata": metadata}


def mit_telemetrie(config: dict, welle_id: str, set_id: str, schalter=None) -> dict:
    """Wie `config_ergaenzung`, aber gleich in eine Kopie der `config` gemischt."""
    neu = dict(config)
    erg = config_ergaenzung(welle_id, set_id, schalter)
    for schluessel, wert in erg.items():
        neu[schluessel] = wert
    return neu


def nachbesserungs_runden(final_state) -> int:
    """K8: Zahl der bisher angefallenen E2-Nachbesserungs-Runden = Laenge von
    `e2_maengel` (graph_prototype_w_graph2.py:1668-1676: jede Runde haengt
    genau einen Maengel-Block an; der Block der naechsten Runde bekommt die
    Nummer len+1). Nur Lesen, keine Graph-Logik."""
    maengel = (final_state or {}).get("e2_maengel") if isinstance(final_state, dict) else None
    return len(maengel) if isinstance(maengel, list) else 0


def lauf_ende(welle_id: str, final_state) -> None:
    """K8-Zaehler auf Spur-Ebene. Langfuse (Server v4, Paket 5.0.2) kennt kein
    eigenes Spur-Objekt (GET /api/public/traces/<id> und /v2/traces = 404;
    Metrik-Sicht nur `observations`): Spur-Metadaten sind das SDK-Attribut
    `langfuse.trace.metadata.<key>` (_client/attributes.py:35), das
    `propagate_attributes(metadata=...)` schreibt (propagation.py:785-795).
    Es hängt hier an der Beobachtung `lauf_ende` in DERSELBEN Spur (gleiche
    trace_id). Teil 2 E4b: dazu das Kurzwort `ausgang` (Beobachtung und
    Spur-Merkmal). Vor `flush()` aufrufen. No-op ohne aktive
    Telemetrie; Fehler -> laute Zeile, nie Absturz."""
    if not _aktiv:
        return
    try:
        from langfuse import Langfuse, get_client
        from langfuse import propagate_attributes
        n = nachbesserungs_runden(final_state)
        wort = ausgang(final_state)
        tid = Langfuse.create_trace_id(seed=str(welle_id))
        with propagate_attributes(metadata={"nachbesserungs_runden": str(n),
                                            "ausgang": wort}):
            with get_client().start_as_current_observation(
                    trace_context={"trace_id": tid}, name="lauf_ende",
                    as_type="span",
                    output={"nachbesserungs_runden": n, "ausgang": wort}):
                pass
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("[LANGFUSE-TELEMETRIE] lauf_ende fehlgeschlagen (%s) — "
                         "K8-Zaehler und Ausgang fehlen in dieser Spur.\n" % type(exc).__name__)


def flush() -> None:
    """Sendet alles Gepufferte. Pflicht vor dem Halt und vor Prozess-Ende
    (Vor-Plan-Versuch: harter Abbruch ohne Senden = 0 Beobachtungen).
    No-op ohne aktive Telemetrie; Fehler -> laute Zeile, nie Absturz."""
    if not _aktiv:
        return
    try:
        from langfuse import get_client
        get_client().flush()
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("[LANGFUSE-TELEMETRIE] flush fehlgeschlagen (%s) — "
                         "Spur dieses Laufs kann unvollstaendig sein.\n"
                         % type(exc).__name__)


if __name__ == "__main__":  # Selbstanzeige ohne Werte
    print(json.dumps({"schluessel_gesetzt": all(os.environ.get(n) for n in _SCHLUESSEL_VARIABLEN),
                      "url_gesetzt": bool(_basis_url())}))
