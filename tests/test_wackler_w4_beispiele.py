# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W4 (SYS-WACKLER-01, #2670): Meldeweg der Routine "wackler" an #2670.

Bauplan: BAUPLAN_SYS-WACKLER-01.md (Archiv),
Ebene A, W4, "Beispiele zur Abnahme" (Beispiele 1 bis 6). Geschrieben VOR dem Bau.

Seam laut Plan (Ebene B W4): neue Methode `Aussen.ticket_kommentieren(nr, text)`, Ziel aus dem neuen
optionalen Kopf-Feld `meldeziel: 2670` des Auftrags. Die Tests ersetzen die Methode durch eine Attrappe
(kein gh, kein Netz) und nutzen die echte lokale Ablage (isoliert durch tests/conftest.py).
Der Auftrag der Attrappe heisst "aufraeumen" (Fake aus tests/test_worker_start.py), nicht "wackler":
der Meldeweg haengt am Kopf-Feld, nicht am Routine-Namen. Weil Beispiel 1 damit das `meldeziel` selbst
setzt, prueft ein eigener Test das Feld am echten Auftrag `docs/worker/wackler.md` (Luecke aus der
Pruefung Runde 1: sonst koennten alle Beispiele gruen sein, waehrend die Routine nie an #2670 schreibt).

Heute rot: Beispiele 1, 4, 5 (der Starter ruft `ticket_kommentieren` nie auf), 6 (Beschreibung
nennt A9 noch an #1963 und A10) und der Bindungstest am echten Auftragskopf (`meldeziel` fehlt heute).
Heute gruen (Bestandsverhalten, muss nach dem Bau gruen bleiben): Beispiele 2 und 3.

Pruefung Runde 2 (beide Pruefer: Beispiel 2 zu schwach, einer zusaetzlich Beispiel 1): Beispiel 1
erfasst jetzt ALLE HTML-Kommentare (`<!--.*?-->`, nicht nur Wort-Anfaenge) und laesst ausschliesslich
das vollstaendige Fall-Merkmal zu; Beispiel 2 faehrt zwei Laeufe mit demselben Befund, damit ein
Starter, der bei jedem nichtleeren `melden` kommentiert, rot wird.
"""
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import worker_start as ws  # noqa: E402
import worker_ablage as wa  # noqa: E402
from test_worker_start import (AUFTRAG, FALL_9009, SKRIPT_AUS, Fake, lauf, ort)  # noqa: E402,F401

AUFTRAG_MELDEZIEL = AUFTRAG.replace("worker_ticket: 1963\n", "worker_ticket: 1963\nmeldeziel: 2670\n")
assert "meldeziel: 2670" in AUFTRAG_MELDEZIEL
MIT_FALL = dict(SKRIPT_AUS, melden=[FALL_9009])


class MeldeFake(Fake):
    """`Fake` mit Meldeziel im Auftrag und der Attrappe fuer den Ticket-Kommentar."""

    def __init__(self, root, *, kommentar_fehler=None, **kw):
        super().__init__(root, **kw)
        self.kommentar_fehler = kommentar_fehler
        self.kommentiert = []     # (nr, text)
        self.ereignisse = []      # Reihenfolge: "kommentar" / "ablage"

    def git(self, *args):
        if args[:1] == ("show",):
            return AUFTRAG_MELDEZIEL.format(modell=self.modell)
        return super().git(*args)

    def ticket_kommentieren(self, nr, text):
        self.ereignisse.append("kommentar")
        if self.kommentar_fehler is not None:
            raise self.kommentar_fehler
        self.kommentiert.append((str(nr), text))

    def bericht_ablegen(self, *args, **kwargs):
        self.ereignisse.append("ablage")
        return super().bericht_ablegen(*args, **kwargs)


@pytest.fixture
def ort_meldeziel(ort):
    """Wie `ort`, aber der Auftrag im Arbeitsbaum (fuer `--trocken`) traegt `meldeziel: 2670`."""
    (ort / "docs" / "worker" / "aufraeumen.md").write_text(
        AUFTRAG_MELDEZIEL.format(modell="ja"), encoding="utf-8")
    return ort


def test_w4_b1_lauf_mit_neuem_fall_schreibt_genau_einen_kommentar_an_2670(ort_meldeziel):
    """Beispiel 1: ein neuer Fall -> genau ein Kommentar an #2670 mit dem Berichtstext, ohne versteckte
    HTML-Merkmale ausser dem Fall-Merkmal; der Chat zeigt dieselbe Ansicht wie bisher."""
    f = MeldeFake(ort_meldeziel, skript=MIT_FALL)
    rc, chat = lauf(ort_meldeziel, f)
    assert rc == 0
    assert len(f.kommentiert) == 1, f.kommentiert
    nr, text = f.kommentiert[0]
    assert nr == "2670"
    assert "Alles ruhig." in text                                  # Berichtstext des Modells
    assert text.splitlines()[0].startswith("aufraeumen · Lauf")    # Kopfzeile des Berichts
    merkmale = re.findall(r"<!--.*?-->", text, flags=re.S)         # ALLE HTML-Kommentare, nicht nur Wort-Anfaenge
    assert len(merkmale) == 1, merkmale                            # genau das Fall-Merkmal, nichts Verstecktes daneben
    assert re.fullmatch(r"<!--\s*worker-faelle:\s*aufraeumen\s+.*-->", merkmale[0], re.S), merkmale
    assert "9009" in merkmale[0], merkmale                          # das Merkmal traegt den gemeldeten Fall
    # Chat wie bisher: Handlungsbedarf-Kopf, Bericht ohne HTML-Merkmale.
    assert chat.startswith("HANDLUNGSBEDARF: 1 neue Fälle"), chat
    assert "<!--" not in chat
    assert "Alles ruhig." in chat
    # Reihenfolge: erst zustellen, dann ablegen (sonst gaelte der Fall bei Fehlschlag als bekannt).
    assert f.ereignisse == ["kommentar", "ablage"], f.ereignisse
    assert [l["art"] for l in f.laeufe] == ["bericht"]


def test_w4_b2_lauf_ohne_neue_faelle_schreibt_keinen_kommentar(ort_meldeziel):
    """Beispiel 2: kein neuer Fall -> kein Kommentar (der Lauf wird weiter abgelegt).
    Der erste Lauf legt FALL_9009 als bekannt ab; der zweite Lauf mit demselben Befund hat keinen neuen
    Fall. Sonst bliebe ein Starter gruen, der bei jedem nichtleeren `melden` sendet und damit jeden
    bekannten Fall bei jedem Lauf erneut ans Ticket haengt. Heute gruen (Bestandsverhalten)."""
    f1 = MeldeFake(ort_meldeziel, skript=MIT_FALL)                 # legt den Fall in der Ablage bekannt ab
    rc1, _chat1 = lauf(ort_meldeziel, f1)
    assert rc1 == 0
    assert any("9009" in f["schluessel"] for f in wa.lage_lesen()["faelle"]), "Vorbedingung: Fall bekannt"
    f2 = MeldeFake(ort_meldeziel, skript=MIT_FALL)                 # derselbe Befund = keine neuen Faelle
    rc2, chat2 = lauf(ort_meldeziel, f2)
    assert rc2 == 0
    assert f2.kommentiert == [] and "kommentar" not in f2.ereignisse
    assert "HANDLUNGSBEDARF" not in chat2, chat2
    assert [l["art"] for l in f2.laeufe] == ["bericht"]


def test_w4_b3_trockenlauf_schreibt_weder_kommentar_noch_ablage(ort_meldeziel):
    """Beispiel 3: `--trocken` mit neuem Fall -> kein Kommentar, keine Ablage. Heute gruen (Bestandsverhalten)."""
    f = MeldeFake(ort_meldeziel, skript=MIT_FALL)
    rc, chat = lauf(ort_meldeziel, f, trocken=True)
    assert rc == 0
    assert f.kommentiert == [] and "kommentar" not in f.ereignisse
    assert f.laeufe == [] and f.ereignisse == []
    assert wa.lage_lesen()["laeufe"] == []
    assert "[trocken] keine Ablage" in chat


def test_w4_b4_fehlgeschlagener_kommentar_laute_fehlerzeile_exit_ungleich_0_fall_nicht_bekannt(ort_meldeziel):
    """Beispiel 4: gh liefert Fehler -> laute Fehlerzeile samt Bericht im Chat, Exit ungleich 0, die neuen
    Faelle stehen in der Ablage NICHT als bekannt; dort steht nur ein Fehlerlauf."""
    fehler = ws.WorkerFehler("gh issue comment fehlgeschlagen: HTTP 502")
    f = MeldeFake(ort_meldeziel, skript=MIT_FALL, kommentar_fehler=fehler)
    rc, chat = lauf(ort_meldeziel, f)
    assert rc != 0
    assert "FEHLER" in chat and "gh issue comment fehlgeschlagen: HTTP 502" in chat
    assert "Alles ruhig." in chat                                  # der Bericht steht trotzdem im Chat
    assert [l["art"] for l in f.laeufe] == ["fehler"], f.laeufe    # nur ein Fehlerlauf
    assert wa.lage_lesen()["faelle"] == []                         # kein Fall als bekannt abgelegt
    assert f.kommentiert == []


def test_w4_b5_nach_gescheitertem_versand_meldet_der_naechste_lauf_denselben_fall_erneut(ort_meldeziel):
    """Beispiel 5: Versand im ersten Lauf gescheitert; der naechste Lauf mit demselben Befund und
    funktionierendem gh meldet denselben Fall erneut als neu, der Kommentar steht an #2670."""
    f1 = MeldeFake(ort_meldeziel, skript=MIT_FALL,
                   kommentar_fehler=ws.WorkerFehler("gh issue comment fehlgeschlagen: HTTP 502"))
    rc1, _ = lauf(ort_meldeziel, f1)
    assert rc1 != 0
    f2 = MeldeFake(ort_meldeziel, skript=MIT_FALL)
    rc2, chat2 = lauf(ort_meldeziel, f2)
    assert rc2 == 0
    assert chat2.startswith("HANDLUNGSBEDARF: 1 neue Fälle"), chat2    # derselbe Fall wieder "neu"
    assert len(f2.kommentiert) == 1 and f2.kommentiert[0][0] == "2670"
    assert "9009" in f2.kommentiert[0][1]


