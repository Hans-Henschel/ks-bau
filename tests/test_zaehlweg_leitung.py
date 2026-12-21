"""E0b: fängt fehlende automatische Wirkung, Doppelzählung und Textlos-Stops.

Betroffen: dieses Testmodul, scripts/zaehlweg_leitung.py, E0b-Memo und
abgeleitete e0b/CSV. Lese-Abhängigkeiten: externe JSONL, E0a-CSV/SHA256.
Bestandskonsumenten des Skript-/Memo-Namens: leer (rg vor Anlage).
"""
import csv
import hashlib

import pytest

from scripts import zaehlweg_leitung as z


def nachricht(text, **extra):
    return dict(ticket="10", uuid="a", ts_utc="2026-12-03T10:00:00Z",
                text=text, prompt_src="sdk", kanal="chat", **extra)


def test_dublette_zwei_kanaele_zaehlt_einmal():
    chat = nachricht("FERTIG: Die Welle ist gelandet.")
    kommentar = dict(chat, uuid="b", kanal="kommentar")
    behalten, doppelt = z.entdoppeln([kommentar, chat])
    assert behalten == [chat]
    assert doppelt == {"10": 1}


def test_arbeitszug_ohne_text_zaehlt_nicht():
    behalten, _ = z.entdoppeln([nachricht("  ")])
    assert behalten == []


def test_ausgabe_je_ticket_eine_zeile_mit_fundort(tmp_path):
    rows = [nachricht("ZWISCHENSTAND: Audit läuft."),
            dict(nachricht("FERTIG: Ergebnis liegt vor."), uuid="b")]
    z.schreibe_tickets(tmp_path / "zahlen.csv", rows, {"10": {"extern.jsonl"}}, {}, {})
    with (tmp_path / "zahlen.csv").open(encoding="utf-8") as stream:
        out = list(csv.DictReader(stream))
    assert len(out) == 1
    assert out[0]["ticket"] == "10"
    assert out[0]["nachrichten_gesamt"] == "2"
    assert out[0]["davon_aendert_nichts"] == "1"
    assert out[0]["rohdatei"] == "extern.jsonl"


def test_zwischenstand_mit_neuer_vorlage_aendert_etwas():
    assert not z.einordnen(nachricht("ZWISCHENSTAND: Soll ich den Plan so bauen?"))[0]


def test_interner_fortschritt_ist_keine_fertigmeldung():
    assert z.einordnen(nachricht(
        "ZWISCHENSTAND: U3 ist fertig und committet. Jetzt läuft die Nachbesserung."))[0]


def test_wiederholung_aendert_nichts():
    row = nachricht("FERTIG: Die Welle ist gelandet.")
    assert z.einordnen(row, wiederholung=True) == (True, "wiederholung_wortgleich")
    assert z.einordnen(nachricht("Meine Frage bleibt: Soll ich bauen?"))[0]


def test_handurteile_steuern_nicht_die_klassifikation():
    row = nachricht("ZWISCHENSTAND: Audit läuft.")
    assert z.einordnen(dict(row, urteil="aendert_etwas")) == z.einordnen(row)


def test_uuid_kopie_und_andere_sitzung():
    row = nachricht("FERTIG: Ergebnis.")
    out, _ = z.entdoppeln([row, dict(row), dict(row, uuid="b", an_hans=False)])
    assert out == [row]


def test_hashabweichung_stoppt_vor_ausgabe(tmp_path):
    raw = tmp_path / "roh.jsonl"
    raw.write_text("{}\n", encoding="utf-8")
    manifest = tmp_path / "SHA256SUMS.txt"
    manifest.write_text(f"{'0' * 64}  {raw.as_posix()}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256"):
        z.pruefe_hashes(manifest, tmp_path)
    manifest.write_text(f"{hashlib.sha256(raw.read_bytes()).hexdigest()}  {raw.as_posix()}\n",
                        encoding="utf-8")
    assert z.pruefe_hashes(manifest, tmp_path) == {"roh.jsonl"}


def test_fenster_und_ortsdatum_werden_geprueft():
    start, ende = z.zeit(z.START), z.zeit(z.ENDE)
    row = dict(nachricht("Text"), tag="2026-12-03", ts_utc=z.START)
    z.pruefe_einheit(row, start, ende)
    with pytest.raises(ValueError, match="Fenster"):
        z.pruefe_einheit(dict(row, ts_utc=z.ENDE), start, ende)
    with pytest.raises(ValueError, match="Ortsdatum"):
        z.pruefe_einheit(dict(row, tag="2026-12-02"), start, ende)


def test_unterschiedliche_chat_tickets_nicht_als_dublette_verwerfen():
    a = nachricht("OK")
    b = dict(a, uuid="b", ticket="11")
    out, _ = z.entdoppeln([a, b])
    assert len(out) == 2


def test_reine_weiterleitung_mit_volltext_zaehlt_am_ticket():
    original = nachricht("FERTIG: Das Ergebnis ist gelandet.")
    weiter = dict(original, uuid="b", ticket="1839",
                  text="#10 meldet: FERTIG: Das Ergebnis ist gelandet.", rolle="planer")
    out, doppelt = z.entdoppeln([weiter, original])
    assert out == [original]
    assert doppelt == {"1839": 1}
