"""Beispiel-Tests zur Abnahme: Lauf-Zeit der Modell-Hinweise und taeglicher Workflow (Ticket #3483).

Die vier Beispiele stehen wortgleich im Abschnitt "Beispiele zur Abnahme" des Wellen-Plans. Diese
Datei schreibt nicht der Bauer der Welle und aendert er nicht; er macht sie nur gruen.
Netzfrei: der Bericht wird ersetzt, die Ablage liegt je Test im Test-Ordner (conftest).
"""
import ast
import json
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import ablage_zustand as az  # noqa: E402
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import langfuse_modell_bericht as mb  # noqa: E402
import modell_hinweise as mh  # noqa: E402

WORKFLOW = REPO / ".github" / "workflows" / "ks-modell-hinweise.yml"
BERICHT = "scripts/langfuse_modell_bericht.py"
BEFEHL = "python scripts/langfuse_modell_bericht.py --hinweise-schreiben --ohne-kosten"


def _zelle(modell, k, n, quote, von, bis, rolle="pruefer-audit", art="audit"):
    return {"modell": modell, "rolle": rolle, "aufgabenart": art,
            "trefferquote": {"k": k, "n": n, "quote": quote, "von": von, "bis": bis}}


def _bericht(zellen, heute, von, bis):
    return {"zellen": zellen, "fenster": {"heute": heute, "von": von, "bis": bis}}


def _bericht_ersetzen(monkeypatch, b):
    monkeypatch.setattr(mb, "bericht", lambda *_a, **_kw: b)


class _FesteUhr(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 4, 5, 30, 12, tzinfo=tz or timezone.utc)


def _lauf(argv=("--json", "--hinweise-schreiben", "--ohne-kosten")):
    return mb.main(list(argv))


def test_beispiel_1_lauf_um_stand_und_zwei_hinweise(monkeypatch, capsys):
    zellen = [_zelle("modell-a", 12, 40, 0.30, 0.18, 0.45),
              _zelle("modell-b", 30, 40, 0.75, 0.60, 0.86)]
    _bericht_ersetzen(monkeypatch, _bericht(zellen, "2026-12-04", "2026-11-07", "2026-12-04"))
    monkeypatch.setattr(mh, "datetime", _FesteUhr)
    assert _lauf(("--json", "--hinweise-schreiben", "--ohne-kosten",
                  "--von", "2026-11-07", "--bis", "2026-12-04")) == 0
    daten = az.lies(mh.DATEI)
    assert daten["lauf_um"] == "2026-12-04T05:30:12+00:00"
    assert daten["stand"] == "2026-12-04"
    assert (daten["von"], daten["bis"], daten["min_faelle"]) == ("2026-11-07", "2026-12-04", 30)
    assert [(h["modell"], h["art"], h["k"], h["n"]) for h in daten["hinweise"]] == [
        ("modell-a", "abfall", 12, 40), ("modell-b", "heraus", 30, 40)]
    a, b = daten["hinweise"]
    assert a["gegen"] == [{"modell": "modell-b", "quote": 0.75, "von": 0.60, "bis": 0.86, "n": 40}]
    assert [(g["modell"], g["quote"], g["n"]) for g in b["gegen"]] == [("modell-a", 0.30, 40)]
    roh = json.loads(Path(az.pfad(mh.DATEI)).read_text(encoding="utf-8"))
    assert roh["eintraege"]["lauf_um"] == "2026-12-04T05:30:12+00:00"      # Huelle: unter `eintraege`
    assert "lauf_um" not in {k for k in roh if k != "eintraege"}


@pytest.mark.parametrize("weg", ["gegencheck", "eskalation"])
def test_beispiel_1_hinweis_zeile_wortgleich_im_auswahl_lauf(monkeypatch, tmp_path, weg):
    # Die Auswahl-Laeufe filtern Modelle ohne belegten Hersteller aus; deshalb stehen hier zwei echte
    # Kennungen an der Stelle von modell-a und modell-b (gleiche Zahlen wie in Beispiel 1).
    a, b = "openai/gpt-6.1-sol", "openai/gpt-6.1-terra"
    zellen = [_zelle(a, 12, 40, 0.30, 0.18, 0.45), _zelle(b, 30, 40, 0.75, 0.60, 0.86)]
    assert mh.schreibe(mh.berechne(zellen, 30), "2026-12-04", "2026-11-07", "2026-12-04", 30,
                       lauf_um="2026-12-04T05:30:12+00:00")
    roh = [{"cli": "opencode", "model": m} for m in (a, b)]
    karte = {(k["cli"], k["model"]): {"freigabe": ("pruefung", "bau"), "basismodell": k["model"]} for k in roh}
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: {k: v["freigabe"] for k, v in karte.items()})
    meldungen = []
    if weg == "gegencheck":
        gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: deepcopy(roh), karte_fn=lambda: karte,
                              rotation_pfad=str(tmp_path / "rotation.json"), melder=meldungen.append)
        praefix = "[gegencheck]"
    else:
        es.kandidaten("pruefer", kandidaten_fn=lambda: deepcopy(roh), melder=meldungen.append,
                      rotation_pfad=str(tmp_path / "rotation.json"), zen_reserve=False, reserve_fn=list)
        praefix = "[eskalation]"
    ende = ("(je Vergleichsmodell, Bereiche überlappen nicht); Bericht-Stand 2026-12-04, "
            "Fenster 2026-11-07 bis 2026-12-04; Fassungen und Aufgaben nicht herausgerechnet. "
            "Auswahl-Verzerrung: nur beanstandete Fälle, verschiedene Aufgaben; "
            "Vorschlag zum Hinsehen, kein Urteil.")
    kopf = praefix + " HINWEIS (Modell-Bericht, nur Anzeige, Reihenfolge unverändert): "
    erwartet = [
        kopf + a + " fällt in pruefer-audit / audit ab — Treffer 30 % [18–45] n=40 gegen "
        + b + " 75 % [60–86] n=40 " + ende,
        kopf + b + " ragt in pruefer-audit / audit heraus — Treffer 75 % [60–86] n=40 gegen "
        + a + " 30 % [18–45] n=40 " + ende,
    ]
    assert [m for m in meldungen if "Modell-Bericht" in m] == erwartet


@pytest.mark.parametrize("zellen", [
    [_zelle("modell-a", 15, 40, 0.38, 0.24, 0.54), _zelle("modell-b", 20, 40, 0.50, 0.35, 0.65)],
    [_zelle("modell-a", 3, 29, 0.10, 0.04, 0.26), _zelle("modell-b", 27, 29, 0.93, 0.78, 0.98)],
])
def test_beispiel_2_kein_paar_getrennt_leere_liste_mit_frischem_lauf_um(monkeypatch, zellen):
    _bericht_ersetzen(monkeypatch, _bericht(zellen, "2026-12-04", "2026-11-07", "2026-12-04"))
    # Prueft den Quellen-Teil: Datei existiert, Liste leer, `lauf_um` frisch. Dass das Cockpit das als
    # "keine Hinweise" und nicht als "Quelle fehlt" liest, ist hier nicht ausfuehrbar (Cockpit nicht auf
    # main); das prueft der Konsumenten-Pfad von Hand nach dem Bau.
    vor = datetime.now(timezone.utc).replace(microsecond=0)
    assert _lauf() == 0
    assert Path(az.pfad(mh.DATEI)).exists()
    daten = az.lies(mh.DATEI)
    assert daten["hinweise"] == []
    lauf = datetime.fromisoformat(daten["lauf_um"])
    assert lauf.tzinfo is not None
    assert 0 <= (lauf - vor).total_seconds() < 121


def test_beispiel_3_bericht_scheitert_exit_1_ablage_unveraendert(monkeypatch):
    assert mh.schreibe([], "2026-12-03", "2026-11-06", "2026-12-03", 30,
                       lauf_um="2026-12-03T05:30:00+00:00")
    pfad = Path(az.pfad(mh.DATEI))
    vorher = pfad.read_bytes()

    def nicht_erreichbar(*_a, **_kw):
        raise mb.BerichtFehler("Langfuse nicht erreichbar")

    monkeypatch.setattr(mb, "bericht", nicht_erreichbar)
    assert _lauf() == 1
    assert pfad.read_bytes() == vorher
    assert json.loads(vorher.decode("utf-8"))["eintraege"]["lauf_um"] == "2026-12-03T05:30:00+00:00"


# --- Beispiel 4: Workflow-Datei des taeglichen Laufs -------------------------------------------------

def _workflow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _lokale_importe(start):
    """Alle Dateien unter scripts/, die `start` ueber Imports auf jeder Ebene erreicht (rekursiv)."""
    module = {p.stem for p in (REPO / "scripts").glob("*.py")}
    gesehen, offen = set(), [start]
    while offen:
        datei = offen.pop()
        if datei in gesehen:
            continue
        gesehen.add(datei)
        baum = ast.parse((REPO / datei).read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            namen = []
            if isinstance(knoten, ast.Import):
                namen = [a.name.split(".")[0] for a in knoten.names]
            elif isinstance(knoten, ast.ImportFrom) and knoten.level == 0 and knoten.module:
                namen = [knoten.module.split(".")[0]]
            offen += ["scripts/%s.py" % n for n in namen if n in module]
    gesehen.discard(start)
    return gesehen


def _checkout_liste(daten):
    [schritt] = [s for s in daten["jobs"]["hinweise"]["steps"]
                 if str(s.get("uses", "")).startswith("actions/checkout")]
    return [z.strip() for z in schritt["with"]["sparse-checkout"].splitlines() if z.strip()]


