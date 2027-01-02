"""E11b: sichtbare Audit-Pruefvorgaenge je Welle — Pruefstand (PLAN_E11b.md S9).

Alle Tests arbeiten mit GEFAKTEN Anbieter-Antworten — kein Abnahme-Punkt
braucht einen echten Schluessel, weil clean_child_env.py Kindprozessen die
Schluessel absichtlich entzieht (scripts/clean_child_env.py:20). Der Fake-
Client haelt die vom Modul gelesene Abfrage (Projekt/Filter/Limit) fest, damit
auch §9/A10 (genau EINE Metadaten-Bedingung) maschinell geprueft ist.
"""
import contextlib
import inspect
import io
import json
import itertools
import os
import sys
import threading
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ein Test (Bau-Bericht repo-relativ) legt per Kindprozess ein echtes git-Repo an (git init); der repo-relative Pfad ist ohne echtes Repo nicht pruefbar, die uebrigen Tests laufen mit Fakes",
    zustaendig="SYS-AUDIT-PRUEFVORGANG-E11b",
)

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import pruefvorgang_zaehler as pz               # noqa: E402
import bilanz_belege as bb                       # noqa: E402  (SYS-BILANZ-MODELLE-01)


@pytest.fixture(autouse=True)
def _laeufe_fake(monkeypatch):
    """Haengt `sb.laeufe_der_welle` an den zuletzt gebauten FakeClient.

    Ohne FakeClient laeuft die echte Funktion (die Langfuse-Faelle unten
    ersetzen `_anfrage` selbst); `KS_SPUREN_BACKEND` bleibt ungesetzt."""
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)
    FakeClient.aktuell = None
    echt = sb.laeufe_der_welle

    def fake(welle_id, limit=None):
        client = FakeClient.aktuell
        if client is None:
            return echt(welle_id, limit=limit)
        client.gesehen = {"limit": limit}
        if client.fehler is not None:
            raise client.fehler
        if limit is None:
            limit = sb.LANGFUSE_MAX_LAUFE
        laeufe = client.runs[:limit]
        return laeufe, len(laeufe) >= limit

    monkeypatch.setattr(sb, "laeufe_der_welle", fake)


def _stdout(capsys):
    """Hilfsgriff: gesamtes stdout eines capsys-Laufs als Text."""
    return capsys.readouterr().out


_LAUF_NR = itertools.count()


def lauf(anlass="pruefung", pruef_art="audit", pruefung_id="4399aea530c3",
         start="2026-08-17T18:41:51+00:00", urteile=("GO",), model=None,
         cli=None):
    """Ein Anbieter-Lauf als dict. None laesst den Schluessel WEG (so schreibt
    der Adapter pruef_art/pruefung_id nur bei vorhandenem Wert,
    cli_adapter.py:516-522); "" setzt ihn mit leerem Wert. Fuer model/cli
    gilt dasselbe (S4a): None (Default) laesst die Schluessel weg — die
    Modell-Zeilen zeigen dann "unbekannt"; nur die S4a-Tests setzen echte
    Werte, alle frueheren Tests bleiben unveraendert."""
    meta = {"anlass": anlass, "set_id": "ticket-9003", "welle_id": "W-TEST-E11B"}
    if pruef_art is not None:
        meta["pruef_art"] = pruef_art
    if pruefung_id is not None:
        meta["pruefung_id"] = pruefung_id
    if model is not None:
        meta["model"] = model
    if cli is not None:
        meta["cli"] = cli
    feedback = None
    if urteile is not None:
        feedback = {pz.PRUEF_URTEIL_KEY: {
            "n": len(urteile), "values": {u: 1 for u in urteile}}}
    return {"id": "lauf-%d" % next(_LAUF_NR), "start_time": start,
            "extra": {"metadata": meta}, "feedback_stats": feedback}


class FakeClient:
    """Reiner Daten-Halter: Laeufe, Fehler, gesehenes Limit.

    Kein Anbieter-Aufruf mehr; die autouse-Fixture `_laeufe_fake` liest den
    zuletzt gebauten Halter und liefert seine Laeufe an `zaehle_...`."""

    aktuell = None

    def __init__(self, runs=None, fehler=None):
        self.runs = list(runs or [])
        self.fehler = fehler
        self.gesehen = None
        FakeClient.aktuell = self


# ---------------------------------------------------------------------------
# A1 — der Audit-Topf trennt (gemessene Lage W-REGISTRY-KATALOG-1, um
# pruef_art="audit" ERGAENZT; die 3 Bau-Laeufe tragen keine Kennung).
# ---------------------------------------------------------------------------
def test_bau_huellen_zaehlt_nur_anlass_bau():
    ohne_anlass = lauf(anlass=None)
    del ohne_anlass["extra"]["metadata"]["anlass"]
    FakeClient([lauf(anlass="bau"), lauf(), ohne_anlass, lauf(anlass="bau")])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.runs_gesamt == 4
    assert z.bau_huellen == 2


def test_a1_audit_topf_trennt():
    runs = [
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, start="2026-08-17T16:02:52+00:00", urteile=None),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, start="2026-08-17T16:03:53+00:00", urteile=None),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, start="2026-08-17T18:36:41+00:00", urteile=None),
        lauf(pruefung_id="4399aea530c3", start="2026-08-17T18:41:51+00:00"),
        lauf(pruefung_id="4399aea530c3", start="2026-08-17T18:41:51+00:00"),
        lauf(pruefung_id="3e0340f1e35d", start="2026-08-17T18:48:08+00:00"),
        lauf(pruefung_id="3e0340f1e35d", start="2026-08-17T18:48:08+00:00"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 2                      # 2 verschiedene pruefung_id
    assert z.prueflaeufe == 4                   # die 3 Bau-Laeufe zaehlen nicht
    # Befund 1 (Audit-Runde 1): §7.6 zaehlt `ohne pruefung_id` ueber ALLE
    # Toepfe — die 3 ID-losen Bau-Laeufe (Topf C) stehen mit in der Nebenzahl.
    assert z.ohne_pruefung_id == 3
    assert z.gruende == []
    zeilen = z.textzeilen()
    assert zeilen[0] == "sichtbare Audit-Pruefvorgaenge je Welle: 2 (4 Pruef-Laeufe)"
    # Nebenzahl IMMER — hier 3 (Topf C); neutral beschriftet (Befund 2,
    # letzte Runde): sagt die Tatsache, verspricht keinen Nicht-Fehler
    assert "Läufe ohne pruefung_id (alle Arten): 3" in zeilen
    assert "ohne pruef_art: 0" in zeilen


# ---------------------------------------------------------------------------
# Befund 1 (Audit-Runde 1) — die Nebenzahl zaehlt ueber ALLE fuenf Toepfe:
# ID-lose Bau-Laeufe (Topf C) und ID-lose panel/abnahme/smoke-Laeufe stehen
# MIT in `ohne pruefung_id`. Der alte Test erwartete hier 0 und zementierte
# damit die falsche Eng-Zahl — genau der Audit-Befund.
# ---------------------------------------------------------------------------
def test_b1_ohne_pruefung_id_ueber_alle_toepfe():
    runs = [
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(anlass="panel", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(anlass="abnahme", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(anlass="smoke", pruef_art=None, pruefung_id=None, urteile=None),
        lauf(pruefung_id="einzige1"),          # Topf A — MIT ID
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 1                      # der Kernwert bleibt sauber
    assert z.ohne_pruefung_id == 6              # rot bei 0 (alte Eng-Zahl)
    assert "Läufe ohne pruefung_id (alle Arten): 6" in z.textzeilen()


# ---------------------------------------------------------------------------
# A2 — fremde Prüfarten werden ausgelassen UND gemeldet (kein spurloses
# Verschwinden, kein Auftauchen im Kernwert).
# ---------------------------------------------------------------------------
def test_a2_fremde_pruefarten_ausgelassen_und_gemeldet():
    runs = [
        lauf(pruef_art="plan", pruefung_id="p1"),
        lauf(pruef_art="kontra", pruefung_id="k1"),
        lauf(pruef_art="smoke", pruefung_id="s1"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 0
    assert z.prueflaeufe == 0
    assert z.ausgelassen == {"plan": 1, "kontra": 1, "smoke": 1}
    assert "ausgelassen: 3 (kontra: 1, plan: 1, smoke: 1)" in z.textzeilen()
    assert z.zusatzwert_status == pz.STATUS_KEINER


def test_beispiel_lauf_in_topf_b_und_rolle_geprueft():
    beispiel = lauf(anlass="pruefung", pruef_art="beispiel")
    FakeClient([beispiel])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.ausgelassen == {"beispiel": 1}
    assert z.ohne_pruef_art == 0
    assert z.kernwert == 0
    assert z.gruende == []
    assert z.prueflaeufe == 0
    assert pz._rolle_des_laufs(beispiel["extra"]["metadata"]) == pz.ROLLE_GEPRUEFT


# ---------------------------------------------------------------------------
# A3 — Läufe ohne pruef_art erzeugen kein falsches Grün: (a) Schlüssel fehlt
# ganz (Altbestand vor E11b-0), (b) Rückfallwert "unbekannt".
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("pruef_art_wert", [None, "unbekannt"],
                         ids=["schluessel-fehlt", "unbekannt"])
def test_a3_ohne_pruef_art_nicht_bestimmbar(pruef_art_wert):
    runs = [lauf(pruef_art=pruef_art_wert, pruefung_id="id%d" % i)
            for i in range(3)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None                   # rot bei 0, rot bei still
    assert z.gruende == ["3 von 3 Prueflaeufen ohne pruef_art"]
    zeile = z.textzeilen()[0]
    assert zeile.startswith("sichtbare Audit-Pruefvorgaenge je Welle: nicht bestimmbar")


# ---------------------------------------------------------------------------
# A4 — der Selbstbeleg (MESS_E11B_SELBSTBELEG.md) wird nicht mehr falsch
# gezaehlt: 10 Laeufe, 3 x bau, 7 x pruefung OHNE pruef_art, davon 4 mit
# pruefung_id (2 Werte je 2x), 3 ohne den Schluessel. Fassung 4 meldete hier
# falsch "2 Audit-Pruefvorgaenge" — genau das ist rot.
# ---------------------------------------------------------------------------
def test_a4_selbstbeleg_nicht_falsch_gezaehlt():
    runs = [lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None)
            for _ in range(3)]
    runs += [lauf(pruef_art=None, pruefung_id="667130a1c029") for _ in range(2)]
    runs += [lauf(pruef_art=None, pruefung_id="b101870f5125") for _ in range(2)]
    runs += [lauf(pruef_art=None, pruefung_id=None) for _ in range(3)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None                   # rot bei "2"
    assert z.gruende == ["7 von 7 Prueflaeufen ohne pruef_art"]   # Topf D
    # Befund 1: ueber ALLE Toepfe — 3 ID-lose Prueflaeufe PLUS 3 ID-lose
    # Bau-Laeufe (Topf C) => 6, nicht 3. Plan §9/A4 nennt hier 3 (nur die
    # Prueflaeufe) — §7.1/§7.6 ("ueber alle Toepfe") sind der Vertrag, die
    # Abweichung ist dem Menschen vorzulegen (Auftrag E11b-Nachbesserung).
    assert z.ohne_pruefung_id == 6
    assert "Läufe ohne pruefung_id (alle Arten): 6" in z.textzeilen()
    assert z.zusatzwert_status == pz.STATUS_UNBESTIMMBAR


# ---------------------------------------------------------------------------
# A5 — Zusatzwert bewertet den gemessenen Fall richtig: Anlauf 18:41:51 mit
# GO + UNPARSBAR ist nicht vollstaendig gruen, Anlauf 18:48:08 mit GO + GO
# ist es (MESS_E11B_FEEDBACK.md).
# ---------------------------------------------------------------------------
def test_a5_zusatzwert_bewertet_gemessenen_fall():
    runs = [
        lauf(pruefung_id="4399aea530c3", urteile=("GO",),
             start="2026-08-17T18:41:51+00:00"),
        lauf(pruefung_id="4399aea530c3", urteile=("UNPARSBAR",),
             start="2026-08-17T18:41:51+00:00"),
        lauf(pruefung_id="3e0340f1e35d", urteile=("GO",),
             start="2026-08-17T18:48:08+00:00"),
        lauf(pruefung_id="3e0340f1e35d", urteile=("GO",),
             start="2026-08-17T18:48:08+00:00"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 2
    assert z.zusatzwert_status == pz.STATUS_ZAHL
    assert z.zusatzwert == 2
    assert z.zusatzwert_id == "3e0340f1e35d"
    assert "erster vollstaendig gruener Audit-Anlauf: 2 (3e0340f1e35d)" \
        in z.textzeilen()


# ---------------------------------------------------------------------------
# A7 — Anbieter-Fehler erscheinen nie als "0 Vorgaenge" (MESS_E11B_BERICHT.md
# M6: falscher Schluessel / toter Endpunkt liefern Ausnahmen).
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("fehler", [
    RuntimeError("401 Invalid token"),
    ConnectionError("toter Endpunkt"),
])
def test_a7_anbieter_fehler_nie_null(fehler):
    FakeClient(fehler=fehler)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert z.gruende == ["Anbieter-Fehler: %s" % type(fehler).__name__]
    assert z.textzeilen()[0].startswith(
        "sichtbare Audit-Pruefvorgaenge je Welle: nicht bestimmbar")
    assert z.zusatzwert_status == pz.STATUS_UNBESTIMMBAR


# ---------------------------------------------------------------------------
# A8 — die 100er-Grenze ist getestet: Limit erreicht OHNE vollstaendige
# Paginierung -> nicht bestimmbar; unterhalb des Limits -> Zahl. Stilles
# Abschneiden (100 Laufe, Kernzahl aus dem Schnitt) waere rot.
# ---------------------------------------------------------------------------
def test_a8_limit_erreicht_nicht_bestimmbar():
    runs = [lauf(pruefung_id="id%03d" % i) for i in range(pz.ANBIETER_LIMIT)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B",
                                       limit=pz.ANBIETER_LIMIT)
    assert z.kernwert is None
    assert "nicht vollstaendig paginiert" in z.textzeilen()[0]


def test_a8b_unterhalb_limit_zaehlt():
    runs = [lauf(pruefung_id="id%03d" % i)
            for i in range(pz.ANBIETER_LIMIT - 1)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == pz.ANBIETER_LIMIT - 1
    assert z.gruende == []


def test_a8c_limit_wird_gemessen_weitergegeben():
    client = FakeClient(runs=[])
    pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B", limit=50)
    assert client.gesehen["limit"] == 50


def test_a8d_limit_arg_ungueltig():
    for wert in (0, -1, sb.LANGFUSE_MAX_LAUFE + 1):
        with pytest.raises(ValueError):
            pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B", limit=wert)


def test_a9a_keine_erfundene_vollstaendigkeit():
    # W-LANGSTACK-E12-Lage: Abfrage komplett, aber null Laeufe sichtbar —
    # eine ehrliche 0, kein Vollstaendigkeits-Versprechen ueber unsichtbare
    # Laeufe (PLAN_E11b.md §8).
    FakeClient(runs=[])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 0
    assert z.textzeilen()[0] == \
        "sichtbare Audit-Pruefvorgaenge je Welle: 0 (0 Pruef-Laeufe)"


# ---------------------------------------------------------------------------
# A11 — Audit-Lauf ohne pruefung_id: Blocker-Fall (a), Leerstring (b),
# Gegenprobe (c) — Gruen muss erreichbar sein.
# ---------------------------------------------------------------------------
def _a11_runs(fuenfter):
    runs = [
        lauf(pruefung_id="aaa111bbb222", start="2026-08-17T18:00:01+00:00"),
        lauf(pruefung_id="aaa111bbb222", start="2026-08-17T18:00:01+00:00"),
        lauf(pruefung_id="ccc333ddd444", start="2026-08-17T18:10:01+00:00"),
        lauf(pruefung_id="ccc333ddd444", start="2026-08-17T18:10:01+00:00"),
        fuenfter,
    ]
    return runs


def test_a11a_audit_ohne_id_blocker():
    FakeClient(_a11_runs(lauf(pruefung_id=None,
                              start="2026-08-17T18:20:01+00:00")))
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None                   # rot bei 2, rot bei 3, rot bei 0
    assert z.gruende == ["1 von 5 Audit-Prueflaeufen mit fehlender pruefung_id"]
    assert z.ohne_pruefung_id == 1              # rot, wenn die Nebenzahl fehlt
    assert "Läufe ohne pruefung_id (alle Arten): 1" in z.textzeilen()


def test_a11b_leere_id_wie_fehlende():
    FakeClient(_a11_runs(lauf(pruefung_id="",
                              start="2026-08-17T18:20:01+00:00")))
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert z.gruende == ["1 von 5 Audit-Prueflaeufen mit fehlender pruefung_id"]
    assert z.ohne_pruefung_id == 1


def test_a11c_gegenprobe_id_loser_kontra_lauf():
    FakeClient(_a11_runs(lauf(pruef_art="kontra", pruefung_id=None,
                              start="2026-08-17T18:20:01+00:00")))
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 2                      # rot bei nicht bestimmbar
    assert z.prueflaeufe == 4
    assert z.ausgelassen == {"kontra": 1}
    assert z.ohne_pruefung_id == 1
    assert "Läufe ohne pruefung_id (alle Arten): 1" in z.textzeilen()


# ---------------------------------------------------------------------------
# A12 — ein Audit-Lauf ohne Urteil gilt nicht als gruen; der Kernwert bleibt
# urteilsfrei unberuehrt. Drei Fixtures inkl. Gegenprobe.
# ---------------------------------------------------------------------------
def _a12_vorgang(pid, start, urteile_platz0=("GO",), urteile_platz1=("GO",)):
    return [
        lauf(pruefung_id=pid, start=start, urteile=urteile_platz0),
        lauf(pruefung_id=pid, start=start, urteile=urteile_platz1),
    ]


def test_a12_loch_im_ersten_vorgang():
    runs = (_a12_vorgang("v1", "2026-08-17T18:00:00+00:00", None, None)
            + _a12_vorgang("v2", "2026-08-17T18:10:00+00:00")
            + _a12_vorgang("v3", "2026-08-17T18:20:00+00:00"))
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 3                      # fehlendes Urteil trifft den
    # urteilsfreien Kernwert nie
    assert z.zusatzwert_status == pz.STATUS_UNBESTIMMBAR
    assert z.zusatzwert_gruende == [
        "Anlauf 1 (v1) ohne Urteil vor oder im ersten vollstaendig gruenen Anlauf"]
    assert "nicht bestimmbar" in z.textzeilen()[1]


def test_a12b_loch_nach_dem_ersten_gruen():
    # "derselbe Aufbau, aber der dritte Vorgang ist der urteilslose": v1 ist
    # hier lesbar-nicht-gruen (GO + UNPARSBAR, wie A5), v2 GO + GO, v3 ohne
    # Urteil — das Loch liegt NACH dem ersten Gruen und macht nichts kaputt.
    runs = (_a12_vorgang("v1", "2026-08-17T18:00:00+00:00",
                         ("GO",), ("UNPARSBAR",))
            + _a12_vorgang("v2", "2026-08-17T18:10:00+00:00")
            + _a12_vorgang("v3", "2026-08-17T18:20:00+00:00", None, None))
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 3
    assert z.zusatzwert_status == pz.STATUS_ZAHL    # rot bei nicht bestimmbar
    assert z.zusatzwert == 2


def test_a12b2_gruen_im_ersten_vorgang_mit_spaeterem_loch():
    # Rand derselben Regel: ist schon Anlauf 1 vollstaendig gruen, bleibt er
    # es — ein urteilsloser Anlauf dahinter aendert die Antwort nicht.
    runs = (_a12_vorgang("v1", "2026-08-17T18:00:00+00:00")
            + _a12_vorgang("v2", "2026-08-17T18:10:00+00:00")
            + _a12_vorgang("v3", "2026-08-17T18:20:00+00:00", None, None))
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.zusatzwert_status == pz.STATUS_ZAHL
    assert z.zusatzwert == 1


def test_a12c_unklares_urteil_ist_nicht_gruen_aber_lesbar():
    runs = (_a12_vorgang("v1", "2026-08-17T18:00:00+00:00",
                         ("GO",), ("UNPARSBAR",))
            + _a12_vorgang("v2", "2026-08-17T18:10:00+00:00"))
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 2
    assert z.zusatzwert_status == pz.STATUS_ZAHL    # kein nicht bestimmbar:
    # das Urteil ist da und lesbar
    assert z.zusatzwert == 2


def test_a12d_kein_gruen_aber_loch():
    # Fortfuehrung der §7.6-Logik (im Modul dokumentiert): „keiner“ waere
    # Wissen, das niemand hat, wenn ein frueherer Anlauf ohne Urteil blieb.
    runs = (_a12_vorgang("v1", "2026-08-17T18:00:00+00:00", ("NO-GO",), ("GO",))
            + _a12_vorgang("v2", "2026-08-17T18:10:00+00:00", None, None))
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 2
    assert z.zusatzwert_status == pz.STATUS_UNBESTIMMBAR


# ---------------------------------------------------------------------------
# Randraeume: mehrere Gruende zusammen, fremder pruef_art-Wert, Objekt-Laeufe
# (langsmith-Run), leere welle_id.
# ---------------------------------------------------------------------------
def test_mehrere_gruende_werden_alle_genannt():
    runs = [
        lauf(pruef_art=None, pruefung_id="x1"),            # Topf D
        lauf(pruef_art="audit", pruefung_id=None),         # Topf E
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert z.gruende == ["1 von 2 Prueflaeufen ohne pruef_art",
                         "1 von 1 Audit-Prueflaeufen mit fehlender pruefung_id"]
    zeile = z.textzeilen()[0]
    assert "ohne pruef_art" in zeile \
        and "mit fehlender pruefung_id" in zeile


def test_fremder_pruef_art_wert_wie_unbekannt():
    # Die Werteliste ist geschlossen (cli_adapter.py:488); ein Wert ausserhalb
    # ist nicht einordenbar — raten ist ausgeschlossen, also Topf D.
    FakeClient([lauf(pruef_art="aduit")])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert z.gruende == ["1 von 1 Prueflaeufen ohne pruef_art"]


def test_objekt_laeufe_werden_gelesen():
    run = types.SimpleNamespace(
        start_time="2026-08-17T18:41:51+00:00",
        extra={"metadata": {"anlass": "pruefung", "pruef_art": "audit",
                            "pruefung_id": "obj1"}},
        feedback_stats={pz.PRUEF_URTEIL_KEY: {"n": 1, "values": {"GO": 1}}},
    )
    FakeClient([run])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert == 1
    assert z.zusatzwert_status == pz.STATUS_ZAHL


def test_leere_welle_id():
    z = pz.zaehle_audit_pruefvorgaenge("")
    assert z.kernwert is None
    assert z.gruende == ["keine welle_id uebergeben"]


# ---------------------------------------------------------------------------
# Gemeinsamer Baustein (drucke_abschluss_baustein) — fail-soft, nie Absturz.
# ---------------------------------------------------------------------------
def test_baustein_druckt_und_gibt_zurueck(capsys):
    FakeClient([lauf(pruefung_id="g1"), lauf(pruefung_id="g1")])
    z = pz.drucke_abschluss_baustein("W-TEST-E11B")
    assert isinstance(z, pz.PruefvorgangZaehlung)
    assert z.kernwert == 1
    assert "sichtbare Audit-Pruefvorgaenge je Welle: 1 (2 Pruef-Laeufe)" \
        in _stdout(capsys)


def test_baustein_faengt_programmfehler(capsys):
    def _boom(*a, **kw):
        raise ValueError("limit 500 ungueltig")

    orig = pz.zaehle_audit_pruefvorgaenge
    pz.zaehle_audit_pruefvorgaenge = _boom
    try:
        z = pz.drucke_abschluss_baustein("W-TEST-E11B")
    finally:
        pz.zaehle_audit_pruefvorgaenge = orig
    assert z.kernwert is None
    assert z.gruende == ["Programmfehler: ValueError"]
    assert "nicht bestimmbar" in _stdout(capsys)


def test_limit_validierer_gemeinsam():
    assert pz.pruefvorgang_limit_type("50") == 50
    assert pz.pruefvorgang_limit_type(str(pz.ANBIETER_LIMIT)) == pz.ANBIETER_LIMIT
    for wert in ("0", "1001", "5000", "abc"):
        with pytest.raises(Exception):
            pz.pruefvorgang_limit_type(wert)


def test_langfuse_limit_meldung_nennt_die_eigene_grenze():
    with pytest.raises(ValueError) as fehler:
        pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B", limit=0)
    assert "erlaubt ist 1..1000" in str(fehler.value), str(fehler.value)
    assert "E0 F1" in str(fehler.value)


def test_langfuse_limit_validierer_nennt_die_eigene_grenze():
    assert pz.pruefvorgang_limit_type("1000") == 1000
    assert pz.pruefvorgang_limit_type("500") == 500
    with pytest.raises(Exception) as fehler:
        pz.pruefvorgang_limit_type("1001")
    assert "zwischen 1 und 1000" in str(fehler.value), str(fehler.value)


# ---------------------------------------------------------------------------
# S4a — der zweite Auswertungs-Block „Modelle je Rolle" ist zugesichert: er
# erscheint, gruppiert nach Modell UND Werkzeug mit echten Werten (nicht
# "unbekannt"), und die Rollen werden richtig vergeben.
# ---------------------------------------------------------------------------
def test_s4a_modelle_je_rolle_gruppiert_nach_modell_und_werkzeug():
    runs = [
        lauf(pruef_art="plan", pruefung_id=None, urteile=None,
             model="glm-5.2", cli="opencode"),
        lauf(pruefung_id="id1", model="glm-5.2", cli="opencode"),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None,
             model="glm-5.2", cli="opencode"),
        lauf(pruefung_id="id2", model="glm-5.2", cli="claude"),
        lauf(pruefung_id="id3", model="gpt-5.6-sol", cli="opencode"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    # Echte Werte, getrennt nach BEIDEN Merkmalen: gleiches Modell mit anderem
    # Werkzeug bleibt getrennt (glm-5.2/claude), anderes Modell ebenso.
    assert z.modelle_je_rolle == {
        ("glm-5.2", "opencode"): {"geplant": 1, "geprueft": 1},
        ("glm-5.2", "claude"): {"geprueft": 1},
        ("gpt-5.6-sol", "opencode"): {"geprueft": 1},
    }
    zeilen = z.textzeilen()
    assert "Modelle je Rolle (geplant, geprueft, gebaut):" in zeilen
    assert "  glm-5.2 (opencode): geplant 1, geprueft 1, gebaut 0" in zeilen
    assert "  glm-5.2 (claude): geplant 0, geprueft 1, gebaut 0" in zeilen
    assert "  gpt-5.6-sol (opencode): geplant 0, geprueft 1, gebaut 0" in zeilen
    assert not any("unbekannt" in zeile for zeile in zeilen)


def test_s4a_rollen_audit_kontra_smoke_im_topf_geprueft():
    runs = [
        lauf(pruef_art="audit", pruefung_id="a1", model="m1", cli="c1"),
        lauf(pruef_art="kontra", pruefung_id=None, model="m1", cli="c1"),
        lauf(pruef_art="smoke", pruefung_id=None, model="m1", cli="c1"),
        lauf(pruef_art="plan", pruefung_id=None, model="m2", cli="c1"),
        lauf(anlass="bau", pruef_art=None, pruefung_id=None, urteile=None,
             model="m3", cli="c1"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.modelle_je_rolle[("m1", "c1")] == {"geprueft": 3}
    assert z.modelle_je_rolle[("m2", "c1")] == {"geplant": 1}
    assert ("m3", "c1") not in z.modelle_je_rolle
    zeilen = z.textzeilen()
    assert "  m1 (c1): geplant 0, geprueft 3, gebaut 0" in zeilen
    assert "  m2 (c1): geplant 1, geprueft 0, gebaut 0" in zeilen
    assert not any("m3 (c1):" in line for line in zeilen)


# ---------------------------------------------------------------------------
# Pruef-Tor-Heilung — ein Pruef-Lauf OHNE lesbare pruef_art (Schluessel
# fehlt oder Rueckfallwert "unbekannt") gehoert NICHT in den Topf "geprueft"
# der Modell-Rollen: er erscheint getrennt unter dem eigenen Namen
# "pruefung ohne pruef_art" (_rolle_des_laufs). Der Modul-Docstring
# behauptete lange das Gegenteil — ohne diesen Test konnte der Widerspruch
# zum Code unbemerkt entstehen.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("pruef_art_wert", [None, "unbekannt"],
                         ids=["schluessel-fehlt", "unbekannt"])
def test_s4a_pruefung_ohne_pruef_art_eigene_rolle(pruef_art_wert):
    runs = [
        lauf(pruef_art=pruef_art_wert, pruefung_id="x1",
             model="m1", cli="c1"),
        lauf(pruef_art="audit", pruefung_id="a1", model="m1", cli="c1"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    # Rot, wenn der artlose Lauf (wie der alte Docstring behauptete) in
    # "geprueft" landet: dann stunde hier {"geprueft": 2} und die eigene
    # Rolle fehlte.
    assert z.modelle_je_rolle[("m1", "c1")] == {
        "geprueft": 1,
        "pruefung ohne pruef_art": 1,
    }
    zeilen = z.textzeilen()
    assert "  m1 (c1): geplant 0, geprueft 1, gebaut 0, " \
           "pruefung ohne pruef_art: 1" in zeilen


# ---------------------------------------------------------------------------
# SYS-ZIELFADEN-01 W5 (Bau-Auflage Plan-Gegencheck Fassung 11): ein Treue-Lauf
# (anlass=pruefung, pruef_art=treue) bekommt die Rolle "geprueft" — NICHT
# "pruefung ohne pruef_art" — und zaehlt wie Plan/Kontra NICHT in den Kernwert,
# sondern sichtbar unter "ausgelassen".
# ---------------------------------------------------------------------------
def test_w5_treue_lauf_rolle_geprueft_und_nicht_im_kernwert():
    runs = [
        lauf(pruef_art="treue", pruefung_id="t1", urteile=None, model="m1", cli="c1"),
        lauf(pruef_art="treue", pruefung_id="t1", urteile=None, model="m2", cli="c2"),
    ]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.modelle_je_rolle[("m1", "c1")] == {"geprueft": 1}
    assert z.modelle_je_rolle[("m2", "c2")] == {"geprueft": 1}
    assert z.kernwert == 0 and z.prueflaeufe == 0
    assert z.ausgelassen == {"treue": 2}
    assert z.gruende == []
    assert not any("pruefung ohne pruef_art" in zeile for zeile in z.textzeilen())


# ---------------------------------------------------------------------------
# S4c — der Limit-Hinweis erscheint nur bei erreichtem Limit und benennt das
# Limit, das WIRKLICH gegriffen hat (Mangel 1): ANBIETER_LIMIT heisst
# Anbieter-Limit, ein kleineres Aufrufer-Limit heisst angefordertes Limit.
# ---------------------------------------------------------------------------
def test_s4c_limit_hinweis_am_anbieter_limit():
    runs = [lauf(pruefung_id="id%03d" % i, model="m1", cli="c1")
            for i in range(pz.ANBIETER_LIMIT)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B",
                                       limit=pz.ANBIETER_LIMIT)
    assert z.abfrage_limit == pz.ANBIETER_LIMIT
    erwartet = ">= %d — am Anbieter-Limit abgeschnitten" % pz.ANBIETER_LIMIT
    zeilen = z.textzeilen()
    assert erwartet in zeilen                       # erster Block
    assert ("  " + erwartet) in zeilen              # zweiter Block


def test_s4c_limit_etikett_unveraendert_bei_limit_100_und_standard():
    """P4 (Entscheid 2): ANBIETER_LIMIT bleibt 100 — das Etikett der
    abgeschnittenen Abfrage ist vor und nach E6c dasselbe. Aufrufer-Limit 100
    heisst „am Anbieter-Limit“, die Standard-Abfrage (1000) „am angeforderten
    Limit“."""
    runs = [lauf(pruefung_id="id%03d" % i, model="m1", cli="c1")
            for i in range(pz.ANBIETER_LIMIT)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B",
                                       limit=pz.ANBIETER_LIMIT)
    assert z.abfrage_limit == pz.ANBIETER_LIMIT == 100
    zeilen = z.textzeilen()
    assert ">= 100 — am Anbieter-Limit abgeschnitten" in zeilen
    assert "  >= 100 — am Anbieter-Limit abgeschnitten" in zeilen

    runs = [lauf(pruefung_id="id%04d" % i, model="m1", cli="c1")
            for i in range(sb.LANGFUSE_MAX_LAUFE)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.abfrage_limit == sb.LANGFUSE_MAX_LAUFE
    zeilen = z.textzeilen()
    assert ">= 1000 — am angeforderten Limit abgeschnitten" in zeilen
    assert "  >= 1000 — am angeforderten Limit abgeschnitten" in zeilen
    assert not any("Anbieter-Limit" in zeile for zeile in zeilen)


def test_s4c_limit_hinweis_am_angeforderten_limit():
    runs = [lauf(pruefung_id="id%03d" % i, model="m1", cli="c1")
            for i in range(5)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B", limit=5)
    zeilen = z.textzeilen()
    assert ">= 5 — am angeforderten Limit abgeschnitten" in zeilen
    assert "  >= 5 — am angeforderten Limit abgeschnitten" in zeilen
    # Mangel 1: 5 ist NICHT das Anbieter-Limit — das Etikett darf nicht so tun.
    assert not any("Anbieter-Limit" in zeile for zeile in zeilen)


def test_s4c_limit_hinweis_unterhalb_entfaellt():
    runs = [lauf(pruefung_id="id%03d" % i, model="m1", cli="c1")
            for i in range(4)]
    FakeClient(runs)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B", limit=5)
    assert z.limit_erreicht is False
    assert not any("abgeschnitten" in zeile for zeile in z.textzeilen())


# ---------------------------------------------------------------------------
# W-DIRIGENT-D2C (a) — modelle_zeilen() direkt: der Modelle-Teilblock als
# eigene Liste (Render-Quelle der Buchhaltungs-Fuesse in BEIDEN
# Abschluss-Adaptern). textzeilen() haengt exakt diese Liste ein — der Output
# bleibt identisch, es gibt keine zweite Formatierung.
# ---------------------------------------------------------------------------
def test_d2c_modelle_zeilen_mit_daten_und_kopf():
    z = pz.PruefvorgangZaehlung(
        welle_id="W-TEST-E11B", kernwert=1, prueflaeufe=2,
        modelle_je_rolle={("glm-5.2", "opencode"): {"geplant": 1, "geprueft": 2}})
    mz = z.modelle_zeilen()
    assert mz[0] == "Modelle je Rolle (geplant, geprueft, gebaut):"
    assert "  glm-5.2 (opencode): geplant 1, geprueft 2, gebaut 0" in mz
    # textzeilen() haengt DIESELBE Liste ein (identischer Output)
    voll = z.textzeilen()
    idx = voll.index("Modelle je Rolle (geplant, geprueft, gebaut):")
    assert voll[idx:idx + len(mz)] == mz


def test_d2c_modelle_zeilen_leer_ehrlich():
    z = pz.PruefvorgangZaehlung(welle_id="W-TEST-E11B", kernwert=0)
    mz = z.modelle_zeilen()
    assert mz[0] == "Modelle je Rolle (geplant, geprueft, gebaut):"
    assert "  keine Läufe in der Abfrage" in mz


def test_d2c_modelle_zeilen_unbestimmbar_mit_grund():
    z = pz.PruefvorgangZaehlung(welle_id="W-TEST-E11B", kernwert=None)
    z.gruende.append("Anbieter-Fehler: RuntimeError")
    assert "  nicht bestimmbar (Anbieter-Fehler: RuntimeError)" \
        in z.modelle_zeilen()


def test_d2c_modelle_zeilen_traegt_s4c_limit_hinweis():
    z = pz.PruefvorgangZaehlung(
        welle_id="W-TEST-E11B", limit_erreicht=True, abfrage_limit=5,
        modelle_je_rolle={("m1", "c1"): {"gebaut": 1}})
    assert "  >= 5 — am angeforderten Limit abgeschnitten" in z.modelle_zeilen()


def test_baustein_nimmt_kein_projekt_und_kein_client():
    assert list(inspect.signature(
        pz.drucke_abschluss_baustein).parameters) == [
            "welle_id", "limit", "bau_modelle", "bewertete_huellen"]


# ---------------------------------------------------------------------------
# SYS-BILANZ-MODELLE-01 — nativer Claude-Bau wird als `gebaut` in den
# Modelle-je-Rolle-Fuss gefaltet (Emitter _ergaenze_nativen_bau) und aus dem
# Commit-Trailer abgeleitet (bilanz_belege.bau_modelle). B6.5.
# ---------------------------------------------------------------------------
def test_bm_emit_aus_trailer():
    # Leeres/`gebaut`-loses modelle_je_rolle + eine Modell-ID -> genau ein
    # gebaut-Eintrag unter (model, "claude"); modelle_zeilen() zeigt die Zeile.
    z = pz.PruefvorgangZaehlung(welle_id="W-BM", kernwert=0)
    pz._ergaenze_nativen_bau(z, ["claude-opus-4-8"])
    assert z.modelle_je_rolle[("claude-opus-4-8", "claude")]["gebaut"] == 1
    assert "  claude-opus-4-8 (claude): geplant 0, geprueft 0, gebaut 1" \
        in z.modelle_zeilen()


def test_bm_idempotent_kein_doppel_bei_adapter_und_nativ():
    # Adapter-Bau hat den Lauf schon gezaehlt (gebaut 1). Der native Emit fuer
    # dasselbe Modell haelt STILL — kein Doppel.
    z = pz.PruefvorgangZaehlung(
        welle_id="W-BM",
        modelle_je_rolle={("claude-opus-4-8", "claude"): {"gebaut": 1}})
    pz._ergaenze_nativen_bau(z, ["claude-opus-4-8"])
    assert z.modelle_je_rolle[("claude-opus-4-8", "claude")]["gebaut"] == 1


def test_bm_kein_trailer_fail_soft_nichts_ergaenzt():
    # bau_modelle leer/None -> modelle_je_rolle unveraendert, kein erfundener
    # Eintrag (nie claude-unbekannt).
    z = pz.PruefvorgangZaehlung(
        welle_id="W-BM", modelle_je_rolle={("m1", "c1"): {"geprueft": 1}})
    vorher = {k: dict(v) for k, v in z.modelle_je_rolle.items()}
    pz._ergaenze_nativen_bau(z, [])
    pz._ergaenze_nativen_bau(z, None)
    assert z.modelle_je_rolle == vorher


def test_bm_baustein_faltet_nativen_bau_ein(capsys):
    # Verdrahtung: drucke_abschluss_baustein reicht bau_modelle an den Emitter
    # (Anbieter liefert keine Laeufe) — der Fuss traegt trotzdem gebaut 1.
    FakeClient([])
    z = pz.drucke_abschluss_baustein("W-BM",
                                     bau_modelle=["claude-opus-4-8"])
    assert z.modelle_je_rolle[("claude-opus-4-8", "claude")]["gebaut"] == 1
    assert "gebaut 1" in _stdout(capsys)


def test_bm_modell_id_normalisierung():
    # Trailer-Name -> Modell-ID: trim/lowercase/Whitespace+Punkte zu '-',
    # Praefix claude-. Leerer Name -> "" (fail-soft, kein Eintrag).
    assert bb._modell_id("Opus 4.8") == "claude-opus-4-8"
    assert bb._modell_id("  Sonnet 4.5 ") == "claude-sonnet-4-5"
    assert bb._modell_id("") == ""


def _fake_git_log(commits):
    """git-log-Ausgabe im Format der bau_modelle-Abfrage nachbauen
    (%x01<sha>%x02<body>%x03 + --name-only). commits: [(sha, body, [dateien])]."""
    stdout = "".join(
        "\x01" + sha + "\x02" + body + "\x03\n" + "\n".join(dateien) + "\n"
        for sha, body, dateien in commits)
    return types.SimpleNamespace(returncode=0, stdout=stdout)


def test_bm_bau_modelle_aus_trailer(monkeypatch):
    commits = [("sha1", "W-BM: fix\n\nCo-Authored-By: Claude Opus 4.8 <n@a>",
                ["scripts/foo.py"])]
    monkeypatch.setattr(bb, "_git", lambda *a, **k: _fake_git_log(commits))
    assert bb.bau_modelle("BASE", "HEAD", "/repo") == ["claude-opus-4-8"]


def test_bm_reine_doku_kein_bau(monkeypatch):
    # Commit mit Claude-Trailer, der NUR Doku beruehrt -> kein Bau ([]).
    commits = [("sha1", "Doku\n\nCo-Authored-By: Claude Opus 4.8 <n@a>",
                ["docs/rules/antwort_disziplin.md", "AGENTS.md"])]
    monkeypatch.setattr(bb, "_git", lambda *a, **k: _fake_git_log(commits))
    assert bb.bau_modelle("BASE", "HEAD", "/repo") == []


def test_bm_code_touch_ohne_trailer_fail_soft(monkeypatch):
    # Nicht-Doku-Touch, aber KEIN Trailer (skript-/message-getrieben) -> [].
    commits = [("sha1", "W-BM: build ohne Trailer", ["scripts/foo.py"])]
    monkeypatch.setattr(bb, "_git", lambda *a, **k: _fake_git_log(commits))
    assert bb.bau_modelle("BASE", "HEAD", "/repo") == []


def test_bm_git_fehler_fail_soft(monkeypatch):
    monkeypatch.setattr(
        bb, "_git",
        lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=""))
    assert bb.bau_modelle("BASE", "HEAD", "/repo") == []


def test_bm_fehlendes_base_head_fail_soft():
    assert bb.bau_modelle(None, "HEAD", "/repo") == []
    assert bb.bau_modelle("BASE", None, "/repo") == []


def test_bauer_f3_failed_receipt_and_langsmith_no_build(tmp_path):
    import json
    receipts = tmp_path / "_runtime" / "bau_berichte"
    receipts.mkdir(parents=True)
    (receipts / "W-BM.jsonl").write_text(json.dumps({
        "welle_id": "W-BM", "quittung": False, "erfolg": False,
        "model": "openai/gpt-6.1-sol", "cli": "opencode", "gemeldet": []}) + "\n",
        encoding="utf-8")
    assert bb.bau_berichte("W-BM", str(tmp_path)) == ([], set())
    FakeClient([lauf(anlass="bau", pruef_art=None, pruefung_id=None,
                     urteile=None)])
    z = pz.zaehle_audit_pruefvorgaenge("W-BM")
    assert not z.modelle_je_rolle


def test_bauer_build_bericht_repo_relative(tmp_path, monkeypatch):
    import argparse
    import json
    import subprocess
    import build
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    out = tmp_path / "scripts" / "generated"
    out.mkdir(parents=True)
    args = argparse.Namespace(out_dir=str(out), welle_id="W-BM", set_id="ticket-9009",
                              cli="opencode", model="openai/gpt-6.1-sol")
    def fake_impl(ns):
        ns._bericht_quittung = True
        ns._bericht_pfade = ["result.py"]
        return 0
    monkeypatch.setattr(build, "_cmd_build_impl", fake_impl)
    assert build.cmd_build(args) == 0
    report = tmp_path / "_runtime" / "bau_berichte" / "W-BM.jsonl"
    lines = report.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["gemeldet"] == ["scripts/generated/result.py"]
    assert record["model"] == "openai/gpt-6.1-sol"
    assert record["erfolg"] is True and record["exit"] == 0


def test_bauer_bericht_fehlende_laufwerkswurzel_endet_laut(monkeypatch):
    import argparse
    import build

    if os.name != "nt":
        pytest.skip("Laufwerkswurzeln sind nur unter Windows pruefbar")
    drive = next((Path(letter + ":/") for letter in "QZYXWV"
                  if not Path(letter + ":/").exists()), None)
    if drive is None:
        pytest.skip("Kein freier, nicht existierender Laufwerksbuchstabe")
    assert not drive.exists()
    out = drive / "nope" / "x"
    args = argparse.Namespace(out_dir=str(out), welle_id="W-BM",
                              set_id="ticket-9009", _bericht_pfade=[],
                              _bericht_quittung=False)
    git_aufrufe = []

    def _kein_start(*a, **k):
        # W-TESTGATE-LASTSICHT-1 R1: git startet ueber die Popen-Startnaht
        # (lastsicht.run); jeder Startversuch wird hier nur notiert.
        git_aufrufe.append(a)
        raise FileNotFoundError("Attrappe: kein git-Start erwartet")

    monkeypatch.setattr(build.subprocess, "Popen", _kein_start)
    stderr = io.StringIO()
    fehler = []

    def lauf_bericht():
        try:
            with contextlib.redirect_stderr(stderr):
                build._schreibe_bau_bericht(args, 1)
        except Exception as exc:
            fehler.append(exc)

    worker = threading.Thread(target=lauf_bericht, daemon=True)
    worker.start()
    worker.join(timeout=5)
    assert not worker.is_alive(), "Bau-Bericht haengt an fehlender Laufwerkswurzel"
    assert not fehler
    assert not git_aufrufe
    assert not out.exists()
    assert "WARNUNG: Bau-Bericht nicht geschrieben" in stderr.getvalue()


# ---------------------------------------------------------------------------
# W-LANGFUSE-LESER-1 E2/E4 — Zaehlung ueber Langfuse (Standard-Modus), HTTP
# gemockt. Feste Fixture: 3 Huellen einer Welle, 2 davon ein Audit-Vorgang.
# ---------------------------------------------------------------------------
import spuren_backend as sb  # noqa: E402

def _huelle(nr, pruefung_id, pruef_art="audit", anlass="pruefung"):
    meta = {"welle_id": "W-TEST-E11B", "anlass": anlass}
    if pruefung_id:
        meta["pruefung_id"] = pruefung_id
    if pruef_art:
        meta["pruef_art"] = pruef_art
    return {"id": "obs-%d" % nr, "traceId": "tr-%d" % nr,
            "name": sb.HUELLE_NAME, "startTime": "2026-10-22T10:0%d:00Z" % nr,
            "metadata": meta}


def _langfuse(monkeypatch, huellen, urteile=None, metrics_fehler=None):
    """Mockt sb._anfrage: observations -> huellen, metrics -> urteile."""
    monkeypatch.setattr(sb, "_zugang", lambda: ("http://x", "pk", "sk"), raising=False)
    gesehen = []

    def anfrage(methode, pfad, params=None, body=None):
        gesehen.append((methode, pfad, params))
        if pfad.endswith("/metrics"):
            if metrics_fehler:
                raise metrics_fehler
            # echte Anfrage-Form (Live-Beleg 2026-10-22): row_limit <= 1000, sonst HTTP 400
            abfrage = json.loads(params["query"])
            assert set(params) == {"query"}
            assert 0 < abfrage["config"]["row_limit"] <= 1000 and abfrage["orderBy"]
            return {"data": [{"name": sb.URTEIL_NAME, "stringValue": v,
                              "observationId": oid, "traceId": "tr", "count_count": 1} for oid, v in (urteile or [])]}
        return {"data": huellen, "meta": {}}

    monkeypatch.setattr(sb, "_anfrage", anfrage)
    return gesehen


def test_langfuse_zaehlt_vorgaenge_gegen_feste_fixture(monkeypatch):
    gesehen = _langfuse(
        monkeypatch,
        [_huelle(1, "p1"), _huelle(2, "p1"), _huelle(3, None, None, "bau")],
        urteile=[("obs-1", "GO"), ("obs-2", "GO")])
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.gruende == []
    assert z.runs_gesamt == 3
    assert z.kernwert == 1                      # eine pruefung_id
    assert z.prueflaeufe == 2                   # der Bau-Lauf zaehlt nicht
    assert z.ohne_pruefung_id == 1
    assert any(g[0] == "GET" and "observations" in g[1] for g in gesehen)


def test_langfuse_backend_fehler_ist_nicht_bestimmbar_mit_grund(monkeypatch):
    def kaputt(*a, **k):
        raise sb.SpurenBackendFehler("Langfuse GET -> HTTP 503")
    monkeypatch.setattr(sb, "_anfrage", kaputt)
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert len(z.gruende) == 1
    assert "Spuren-Backend" in z.gruende[0] and "503" in z.gruende[0]


def test_langfuse_unbekannter_modus_nicht_bestimmbar(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_BACKEND", "beide")
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert "KS_SPUREN_BACKEND" in z.gruende[0]


def test_langfuse_modus_langsmith_entfernt_nicht_bestimmbar(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_BACKEND", "langsmith")
    z = pz.zaehle_audit_pruefvorgaenge("W-TEST-E11B")
    assert z.kernwert is None
    assert "KS_SPUREN_BACKEND" in z.gruende[0]
    assert "Modus entfernt" in z.gruende[0]


def test_trace_pruef_arten_alle_im_zaehler():
    """#3392 S51: Jede Art in `TRACE_PRUEF_ARTEN` (cli_adapter) steht in der
    Zaehler-Menge (Topf B ausser `audit`); sonst landet ein getraceter Lauf der
    neuen Art in Topf D und macht den Kernwert grundlos „nicht bestimmbar“."""
    import cli_adapter as ca
    bekannt = set(pz._GESCHLOSSENE_PRUEF_ARTEN)
    fehlend = [a for a in ca.TRACE_PRUEF_ARTEN if a not in bekannt]
    assert fehlend == [], fehlend
    ohne_kern = set(pz.AUSGELASSENE_PRUEF_ARTEN)
    ungeordnet = [a for a in ca.TRACE_PRUEF_ARTEN
                  if a != "audit" and a not in ohne_kern]
    assert ungeordnet == [], ungeordnet
