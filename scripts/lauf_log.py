#!/usr/bin/env python3
"""lauf_log — EINE duenne, wiederverwendbare Selbst-Ablage fuer Lauf-Urteile.

Warum: Prueflaeufe (gegencheck, spaeter andere) geben ihr menschenlesbares
Urteil bislang nur an den Bildschirm (stderr). Geht die Aufrufer-Umleitung
schief (`| head`/`| tail`/Pipe), ist das teure Fremd-Urteil verloren
(Belegfaelle PC-112/PC-120). Loesung: das Werkzeug legt sein Urteil ZUSAETZLICH
selbst an einem festen, wegwerfbaren Ort ab — `_runtime/` am Repo-Wurzelordner
(kanonischer Wegwerf-Ort, .gitignore, SYS-REPO-RUNTIME-01/A1; seit E5d-1 ueber
`wurzeln.runtime_pfad`). Der Bildschirm-Weg bleibt die
Primaerausgabe; diese Ablage ist die verlustfreie Zweitschrift.

Ein-Werkzeug-Prinzip: GENAU EINE Schreib-Funktion, von jedem Aufrufer nutzbar.
Reine stdlib (Hans-Entscheid FVE §4: keine neue Abhaengigkeit). Direkter
`open(..., encoding='utf-8')`-Write statt `logging.FileHandler`: wir schreiben
einen fertigen Text EINMAL vollstaendig weg (kein fortlaufender Log-Stream, kein
Format/Level/Rotation-Bedarf) — der direkte Write ist der einfachste robuste
Weg und braucht keinen Handler-Auf-/Abbau.
"""
import re
import sys
import time
from pathlib import Path

import wurzeln

# `_runtime/` liegt im Repo-Wurzelordner. Diese Datei liegt in scripts/, also
# ist die Wurzel der Eltern-Eltern-Ordner. CWD-unabhaengig an __file__
# verankert (Memory: Spike-/Hilfsskripte CWD-unabhaengig). Der Pfad kommt aus
# der EINEN Quelle (`wurzeln.runtime_pfad`); das Attribut bleibt, damit Tests es
# umlenken koennen — gelesen wird es zur Aufrufzeit.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_RUNTIME_DIR = wurzeln.runtime_pfad(_REPO_ROOT)

# Erlaubte Zeichen im Dateinamen — alles andere wird auf "-" normalisiert,
# damit eine Kennung mit Slash/Doppelpunkt/Leerzeichen keinen kaputten Pfad baut.
_SICHER = re.compile(r"[^A-Za-z0-9._-]+")


def _sicher(teil):
    """Ein Namens-Teil ohne pfad-gefaehrliche Zeichen (nie leer)."""
    s = _SICHER.sub("-", str(teil)).strip("-")
    return s or "x"


def leite_dateiname_ab(*, werkzeug, set_id, welle_id=None, pruefung_id=None):
    """Ableitung des Log-Dateinamens (explizit, ohne Rate-Anteil).

    set_id ist beim Aufruf immer gesetzt (gegencheck leitet es notfalls aus dem
    Worktree ab). IMMER kollisionssicher: an JEDEN Namen wird ein Lauf-Schluessel
    (`runkey`) angehaengt — `runkey = pruefung_id` (falls uebergeben, je Lauf
    eindeutig) sonst Zeitstempel. Mit welle_id lautet der Name
    `<welle_id>_<werkzeug>_<runkey>.log`: die welle-Kennung bleibt lesbares
    Praefix, aber zwei Prueflaeufe DERSELBEN Welle erzeugen zwei Dateien statt den
    ersten Befund zu ueberschreiben (kein verlorenes Urteil, PC-120). Ohne
    welle_id faellt es auf `<werkzeug>_<set_id>_<runkey>.log` zurueck. Beide
    Zweige sind damit nicht ueberschreibend.

    Grenze: fehlt pruefung_id, ist der runkey ein Sekunden-Zeitstempel — zwei
    welle-gleiche Laeufe in DERSELBEN Sekunde ohne pruefung_id kollidieren noch
    (im Betrieb reicht gegencheck stets eine pruefung_id durch; Test dokumentiert
    die Grenze).
    """
    werkzeug_s = _sicher(werkzeug)
    runkey = pruefung_id if pruefung_id else time.strftime("%Y%m%dT%H%M%S")
    if welle_id:
        return "%s_%s_%s.log" % (_sicher(welle_id), werkzeug_s, _sicher(runkey))
    return "%s_%s_%s.log" % (werkzeug_s, _sicher(set_id), _sicher(runkey))


def schreibe_lauf_log(text, *, werkzeug, set_id, welle_id=None, pruefung_id=None):
    """Schreibt `text` robust nach `_runtime/<name>.log` (UTF-8).

    Rueckgabe: der geschriebene Pfad als str, oder None bei Schreibfehler.

    Fail-Verhalten (bewusst): ein Schreibfehler darf den Pruef-Lauf NICHT
    abbrechen — die Bildschirm-Ausgabe bleibt die Primaerquelle. Fehler werden
    laut auf stderr gemeldet (`[lauf_log] …`), nie still geschluckt.
    """
    name = leite_dateiname_ab(
        werkzeug=werkzeug, set_id=set_id,
        welle_id=welle_id, pruefung_id=pruefung_id,
    )
    ziel = _RUNTIME_DIR / name
    try:
        _RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        with open(ziel, "w", encoding="utf-8") as fh:
            fh.write(text)
        return str(ziel)
    except Exception as exc:  # noqa: BLE001 — Schreibfehler nie fatal, aber laut
        sys.stderr.write(
            "[lauf_log] Urteil NICHT gesichert (%s): %s\n" % (type(exc).__name__, exc)
        )
        return None
