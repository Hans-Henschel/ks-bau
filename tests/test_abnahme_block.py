#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für den Abnahme-Block-Leser in scripts/gate_vorflug.py
(W-GRAPH-E5A-BAU-1, Form-Vertrag Abschnitt 1-3).

Der Leser prüft nur die FORM: Zaun-Erkennung auf oberster Ebene, Datensätze,
vier Mangel-Typen. Reine Funktionen, keine Dateien außer dem Temp-Test.

Lauffähig:  python -m pytest tests/test_abnahme_block.py -q
"""
from __future__ import annotations

import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "scripts"))

import gate_vorflug as gv  # noqa: E402


def _satz(**felder):
    return "\n".join(f"{k}: {v}" for k, v in felder.items())


GUELTIG_A = _satz(id="A1", sagt="Der Test ist grün", art="befehl",
                  nachweis="pytest -q", zustand="offen")
GUELTIG_B = _satz(id="A2", sagt="Zahl stimmt", art="messung",
                  nachweis="wc -l", zustand="erfuellt")


def _block(*saetze, zaun="```"):
    return f"{zaun}abnahme\n" + "\n\n".join(saetze) + f"\n{zaun}\n"


def _einzel(**ueberschreibe):
    felder = dict(id="X1", sagt="Aussage", art="befehl", nachweis="cmd",
                  zustand="offen")
    felder.update(ueberschreibe)
    felder = {k: v for k, v in felder.items() if v is not None}
    return "Text\n\n" + _block(_satz(**felder))


def test_gueltiger_block_zwei_datensaetze():
    text = "# Titel\n\n" + _block(GUELTIG_A, GUELTIG_B)
    bloecke = gv.abnahme_bloecke(text)
    assert len(bloecke) == 1
    assert bloecke[0]["zeile"] == 3
    assert [d["felder"]["id"] for d in bloecke[0]["datensaetze"]] == ["A1", "A2"]
    assert [d["zeile"] for d in bloecke[0]["datensaetze"]] == [4, 10]
    assert gv.abnahme_maengel(text) == []


def test_fehlendes_pflichtfeld():
    maengel = gv.abnahme_maengel(_einzel(nachweis=None))
    assert len(maengel) == 1
    m = maengel[0]
    assert m["typ"] == "pflichtfeld-fehlt"
    assert m["id"] == "X1"
    assert m["zeile"] == 4
    assert "nachweis" in m["text"]


def test_leeres_pflichtfeld_zaehlt_als_fehlend():
    maengel = gv.abnahme_maengel(_einzel(sagt=""))
    assert [m["typ"] for m in maengel] == ["pflichtfeld-fehlt"]
    assert "sagt" in maengel[0]["text"]


def test_text_nennt_alle_fehlenden_felder():
    maengel = gv.abnahme_maengel(_einzel(sagt=None, nachweis=None))
    assert len(maengel) == 1
    assert "sagt" in maengel[0]["text"] and "nachweis" in maengel[0]["text"]


def test_block_ohne_datensatz():
    text = "Vorspann\n```abnahme\n\nnur Prosa ohne Feld\n```\n"
    maengel = gv.abnahme_maengel(text)
    assert len(maengel) == 1
    assert maengel[0]["typ"] == "pflichtfeld-fehlt"
    assert maengel[0]["id"] is None
    assert maengel[0]["zeile"] == 2
    assert "ohne Datensatz" in maengel[0]["text"]


def test_art_unbekannt():
    maengel = gv.abnahme_maengel(_einzel(art="raten"))
    assert len(maengel) == 1
    assert maengel[0]["typ"] == "art-unbekannt"
    assert maengel[0]["id"] == "X1"
    assert maengel[0]["zeile"] == 4


def test_zustand_unbekannt():
    maengel = gv.abnahme_maengel(_einzel(zustand="fertig"))
    assert len(maengel) == 1
    assert maengel[0]["typ"] == "zustand-unbekannt"
    assert maengel[0]["id"] == "X1"
    assert maengel[0]["zeile"] == 4


def test_grund_fehlt_bei_art_nicht_herstellbar():
    maengel = gv.abnahme_maengel(_einzel(art="nicht-herstellbar"))
    assert len(maengel) == 1
    assert maengel[0]["typ"] == "grund-fehlt"
    assert maengel[0]["id"] == "X1"
    assert maengel[0]["zeile"] == 4


def test_grund_fehlt_bei_zustand_entfallen():
    maengel = gv.abnahme_maengel(_einzel(zustand="entfallen"))
    assert len(maengel) == 1
    assert maengel[0]["typ"] == "grund-fehlt"
    assert maengel[0]["id"] == "X1"


def test_grund_leer_zaehlt_als_fehlend():
    maengel = gv.abnahme_maengel(_einzel(zustand="entfallen", grund=""))
    assert [m["typ"] for m in maengel] == ["grund-fehlt"]


def test_nicht_herstellbar_mit_grund_ist_sauber():
    text = _einzel(art="nicht-herstellbar", zustand="nicht-herstellbar",
                   grund="Die Maschine existiert nicht")
    assert gv.abnahme_maengel(text) == []


def test_abnahme_im_vier_backtick_zaun_zaehlt_nicht():
    text = "````markdown\n" + _block(GUELTIG_A) + "````\n"
    assert gv.abnahme_bloecke(text) == []
    assert gv.abnahme_maengel(text) == []


def test_abnahme_beispiel_zaehlt_nicht():
    text = "```abnahme-beispiel\n" + GUELTIG_A + "\n```\n"
    assert gv.abnahme_bloecke(text) == []


def test_abnahme_nach_geschlossenem_fremden_zaun_zaehlt():
    text = "```python\nx = 1\n```\n\n" + _block(GUELTIG_A)
    bloecke = gv.abnahme_bloecke(text)
    assert len(bloecke) == 1
    assert bloecke[0]["zeile"] == 5


def test_tilde_zaun_wird_nicht_von_backticks_geschlossen():
    text = "~~~text\n```\n" + _block(GUELTIG_A) + "~~~\n"
    assert gv.abnahme_bloecke(text) == []
    # erst die Tilde-Zeile schliesst; danach zaehlt ein neuer Block wieder
    assert len(gv.abnahme_bloecke(text + _block(GUELTIG_B))) == 1


def test_kuerzerer_zaun_schliesst_laengeren_nicht():
    text = "````text\n```\n" + _block(GUELTIG_A) + "````\n" + _block(GUELTIG_B)
    bloecke = gv.abnahme_bloecke(text)
    assert len(bloecke) == 1
    assert bloecke[0]["datensaetze"][0]["felder"]["id"] == "A2"


def test_zwei_bloecke_zaehlen_beide():
    text = _block(GUELTIG_A) + "\nZwischentext\n\n" + _block(GUELTIG_B)
    bloecke = gv.abnahme_bloecke(text)
    assert len(bloecke) == 2
    assert gv.abnahme_maengel(text) == []


def test_unbekannte_felder_und_prosazeilen_sind_kein_mangel():
    text = _block(GUELTIG_A + "\nirgendwas: egal\nreine Prosa-Zeile")
    bloecke = gv.abnahme_bloecke(text)
    assert bloecke[0]["datensaetze"][0]["felder"]["irgendwas"] == "egal"
    assert gv.abnahme_maengel(text) == []


def test_erstes_feld_gewinnt():
    text = _block(GUELTIG_A + "\nid: ZWEI")
    assert gv.abnahme_bloecke(text)[0]["datensaetze"][0]["felder"]["id"] == "A1"


def test_nie_geschlossener_abnahme_zaun_laeuft_bis_dateiende():
    text = "```abnahme\n" + GUELTIG_A + "\n"
    assert len(gv.abnahme_bloecke(text)) == 1


def test_dokument_ohne_block_hat_keinen_mangel():
    assert gv.abnahme_bloecke("# Nur Prosa\n\nabnahme: nichts\n") == []
    assert gv.abnahme_maengel("# Nur Prosa\n") == []


def test_form_maengel_liest_utf8_datei(tmp_path):
    text = ("# Plan für Größe\n\n"
            + _block(_satz(id="Ü1", sagt="Prüfung läuft", art="raten",
                           nachweis="äöü", zustand="offen")))
    datei = tmp_path / "plan.md"
    datei.write_text(text, encoding="utf-8")
    ergebnis = gv.abnahme_form_maengel(str(datei))
    assert ergebnis == gv.abnahme_maengel(text)
    assert [m["typ"] for m in ergebnis] == ["art-unbekannt"]
    assert ergebnis[0]["id"] == "Ü1"


def test_form_maengel_fehlende_datei_wirft(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        gv.abnahme_form_maengel(str(tmp_path / "gibt_es_nicht.md"))


def test_muster_der_karte_zaehlt_null_bloecke():
    drei = "\n".join(
        f"#### Beispiel {i}\n\n````markdown\n```abnahme\n{GUELTIG_A}\n```\n````\n"
        for i in range(3))
    beispiel = f"```abnahme-beispiel\n{GUELTIG_B}\n```\n"
    text = "# Bauplan\n\n" + drei + "\n" + beispiel
    assert gv.abnahme_bloecke(text) == []
    assert gv.abnahme_maengel(text) == []
