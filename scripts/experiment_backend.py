"""Langfuse-Datensaetze fuer Experimente (W-LANGFUSE-EXPERIMENTE-1, E1 Grundlage).

Gemeinsame Anbindung fuer Urteils-Ernte, Bau-Datensatz und Lern-Vergleich
(Umstellung dort erst in E2 bis E4):
  * `hole_client()`: Langfuse-Client aus den drei Umgebungs-Variablen;
  * `datensatz_sichern` / `beispiel_ablegen` / `beispiele_lesen`: Datensatz
    anlegen, Item mit fester ID schreiben (Upsert), Items lesen;
  * `lauf_pruefen`: ein Experiment-Lauf gilt erst als vollstaendig, wenn
    JEDES Eingabe-Item ein Ergebnis hat.

Nur SDK-Wege: dieses Modul ruft `create_dataset`, `create_dataset_item` und
`get_dataset(...).items` auf. Laeufe und Scores lesen die spaeteren Etappen
(E2 bis E4) selbst ueber `lf.api.experiments.*` und `lf.api.scores.get_many`;
hier steht dafuer nur die Pruefung `lauf_pruefen`. Die alten REST-Pfade der
Datensatz-Laeufe, Scores, Lauf-Items und Traces liefern auf dem Server
(v4, Modus `events_only`) 404 und werden nirgends aufgerufen — Beleg:
`plan/_runtime/W-LANGFUSE-ABBAU-PLAN-1_praxistest.md` Punkt g.

Kein Rueckfall (keine Systemgrenze Telemetrie wie `graph_telemetrie.py`):
fehlt eine Variable, bricht der Aufruf laut ab. Keine Schluesselwerte, keine
URL in Meldungen — nur die NAMEN der Variablen.
"""
from __future__ import annotations

import os

# Wert 1 (Quelle: bisher "nacheinander" in tools/lern_vergleich/anbindung.py
# und scripts/langstack_bau.py; Praxistest Punkt e: `max_concurrency=0`
# haengt). Konsequenz: Experiment-Laeufe arbeiten die Items nacheinander ab.
MAX_NEBENLAEUFIGKEIT = 1

# Wert 300 s · Quelle: Messung 2026-12-01 (Reparatur #3028, Ablage
# _runtime/messung_dataset_lesen.json): ein `get_dataset`-Lesen an der lokalen
# Instanz (127.0.0.1) brauchte 3,5 s (kontra, 798 Items ≈ 48 MB JSON), 13,5 s
# (plan, 2563 ≈ 195 MB) und 50,8 s (audit, 4401 ≈ 551 MB) · Quelle des
# bisher wirksamen Werts: langfuse 5.0.2, `_client/client.py` —
# `timeout or int(os.environ.get(LANGFUSE_TIMEOUT, 5))` = 5 s, also UNTER der
# langsamsten gemessenen normalen Lesung; T7-Probe #1846 endete deshalb
# dreimal mit `httpx.ReadTimeout` im Datensatz-Lesen · Konsequenz: ein
# haengender Aufruf kostet hoechstens 300 s je Aufruf und endet dann lauter
# (httpx.ReadTimeout statt stiller Wiederholung); ~6-fache Reserve ueber der
# langsamsten gemessenen Lesung, auch bei paralleler Last nicht knapp.
LESE_TIMEOUT_S = 300

_VARIABLEN = ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")


class VoraussetzungFehlt(RuntimeError):
    """Umgebungs-Variable fehlt — Meldung nennt nur Namen, nie Werte."""


class LaufUnvollstaendig(RuntimeError):
    """Experiment-Lauf hat nicht fuer jedes Eingabe-Item ein Ergebnis."""


def hole_client():
    """Langfuse-Client aus den drei Variablen; fehlt eine: laut abbrechen."""
    werte = {n: os.environ.get(n, "").strip() for n in _VARIABLEN}
    fehlt = [n for n, w in werte.items() if not w]
    if fehlt:
        raise VoraussetzungFehlt(
            "Langfuse-Anbindung nicht moeglich: Umgebungs-Variable(n) fehlt/"
            "fehlen: %s. Kein Rueckfall, kein Standardwert." % ", ".join(fehlt))
    from langfuse import Langfuse  # erst hier: Modul bleibt ohne Paket importierbar
    return Langfuse(base_url=werte["LANGFUSE_BASE_URL"],
                    public_key=werte["LANGFUSE_PUBLIC_KEY"],
                    secret_key=werte["LANGFUSE_SECRET_KEY"],
                    timeout=LESE_TIMEOUT_S)


def datensatz_sichern(name: str, beschreibung: str, client=None):
    """Datensatz anlegen, falls er fehlt. `create_dataset` ist auf dem Server
    ein Upsert (Praxistest a: zweimal = kein Fehler, 1 Datensatz)."""
    lf = client or hole_client()
    return lf.create_dataset(name=name, description=beschreibung)


def beispiel_ablegen(name: str, id: str, input, expected, metadata,  # noqa: A002
                     client=None):
    """Item mit FESTER ID schreiben; gleiche ID erneut = Ueberschreiben
    (Praxistest b: Upsert)."""
    lf = client or hole_client()
    return lf.create_dataset_item(dataset_name=name, id=id, input=input,
                                  expected_output=expected, metadata=metadata)


def beispiele_lesen(name: str, client=None) -> list:
    """Items eines Datensatzes als Liste von Woerterbuechern
    (`id`, `input`, `expected`, `metadata`, `created_at`); ersetzt
    `list_examples`. `created_at` ist die Ablagezeit des Items auf dem Server
    (`datetime`), fehlt das Attribut: `None`."""
    lf = client or hole_client()
    return [{"id": it.id, "input": it.input,
             "expected": it.expected_output, "metadata": it.metadata,
             "created_at": getattr(it, "created_at", None)}
            for it in lf.get_dataset(name).items]


def _item_id(eintrag):
    """ID eines Eingabe-Items bzw. des Items eines `item_results`-Eintrags."""
    item = getattr(eintrag, "item", eintrag)
    if isinstance(item, dict):
        return item.get("id")
    return getattr(item, "id", None)


def lauf_pruefen(ergebnis, erwartete_ids) -> None:
    """Vollstaendig erst, wenn `len(item_results)` = Item-Zahl der Eingabe.
    Der Lauf-Score allein ist kein Erfolgsmass (Praxistest d: ein werfender
    Task faellt aus `item_results` heraus, der Score bleibt 1,0)."""
    erwartet = list(erwartete_ids)
    ergebnisse = list(ergebnis.item_results)
    if len(ergebnisse) == len(erwartet):
        return
    da = {_item_id(r) for r in ergebnisse}
    fehlend = [i for i in erwartet if i not in da]
    raise LaufUnvollstaendig(
        "Experiment-Lauf unvollstaendig: %d von %d Items mit Ergebnis; "
        "fehlende Item-IDs: %s" % (len(ergebnisse), len(erwartet),
                                   ", ".join(map(str, fehlend)) or "unbekannt"))
