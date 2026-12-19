#!/usr/bin/env python3
"""oc_sitzung_art — EINE Quelle fuer die OpenCode-Sitzungs-Marke (W-OC-TITEL-SOFORT-1, E6).

`KS_OC_SITZUNG_ART=sub` kennzeichnet einen von KS gestarteten OpenCode-Lauf als
Sub-Sitzung; das Plugin `.opencode/plugins/ks_session_title/index.js` liest sie und
fasst solche Sitzungen NICHT an (Hans-Entscheid H2, Bauplan §B3/E6). Diese
Datei ist der einzige Ort, der Name+Wert definiert; jede KS-Startstelle
(S-A cli_adapter `_spawn` · S-B/S-C/S-D Benches · S-E canary-Shell) bezieht
sie von hier bzw. nennt diesen Verweis.

Stdlib-only, keine Seiteneffekte beim Import. Die Marke traegt kein
Secret-Muster und geht nicht durch `_KIND_TELEMETRIE` (sonst wuerde jeder
OpenCode-Lauf den Mitschrift-Collector starten — Bauplan §B3/E6).
"""
import os

# Wert/Quelle/Konsequenz (Bauplan §B6): Wert "sub" · Quelle diese Datei ·
# Konsequenz: jeder von KS gestartete OpenCode-Lauf wird vom Titel-Plugin
# nicht umbenannt (Sub-Art 2 "Werkzeug-Lauf").
OC_SUB_ENV = {"KS_OC_SITZUNG_ART": "sub"}


def mit_sub_marke(env=None):
    """Kopie von `env` (Vorgabe: `os.environ`) plus der Sub-Marke.

    Bewusst KOPIE statt Mutation: die Benches (S-B/S-C/S-D) geben das Ergebnis
    direkt an `Popen(env=...)` — ihr eigener Prozess-Env bleibt unangetastet.
    """
    basis = dict(env) if env is not None else dict(os.environ)
    basis.update(OC_SUB_ENV)
    return basis
