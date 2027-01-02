"""B5: Kappung der Vorschlags-Detailzeilen und Versand des Sammel-Kommentars ueber `--body-file`.

Fakes/Naehte und Aufbau stammen aus tests/test_orca_ticket_wegwerf_b3.py (gleiche Welt, eigener
Kommentar-Fang, weil der Versandweg `--body-file` statt `--body` sein soll). Kein echtes git/gh/orca.
"""

# Rückverfolgung: test_b5_kommentar_detail_gekappt | docs/vorhaben/bau-system/4125-sys-entruempeln-01/MEMO_SYS-ENTRUEMPELN-01_dauerweg-d-hauptplan.md §5.3 Schritt 5 | „Ein Sammel-Kommentar am Ticket #4125 … mit den im Lauf geräumten Ordnern und allen neuen Vorschlägen“
# Rückverfolgung: test_b5_kommentar_ueber_body_file | docs/vorhaben/bau-system/4125-sys-entruempeln-01/MEMO_SYS-ENTRUEMPELN-01_dauerweg-d-hauptplan.md §5.3 Schritt 6 | „die Räum-Meldung im Kommentar ist das Protokoll“

from pathlib import Path

import pytest

from scripts import orca_ticket as ot
import test_orca_ticket_wegwerf_b3 as b3

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nutzt Fake aus tests/test_orca_ticket.py (Fake-Naht), deren Modul Kindprozesse startet; "
                         "diese Datei selbst startet keine. Die Fixture auszulagern hiesse die fremde Testdatei umbauen.",
    zustaendig="ticket-4425 / B5",
)


class Welt(b3.Welt):
    """b3-Welt plus Fang der Kommentar-Aufrufe an #4125: Versandart (--body | --body-file) und Text."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.kommentar_aufrufe = []          # (art, text): art = "--body" | "--body-file"

    def gh(self, *args):
        if args[:3] == ("issue", "comment", str(ot.WEGWERF_KOMMENTAR_TICKET)):
            if "--body" in args:
                self.kommentar_aufrufe.append(("--body", args[args.index("--body") + 1]))
            elif "--body-file" in args:
                pfad = Path(str(args[args.index("--body-file") + 1]))
                self.kommentar_aufrufe.append(("--body-file", pfad.read_text(encoding="utf-8")))
        return super().gh(*args)


@pytest.fixture
def welt_b5(tmp_path, monkeypatch):
    w = Welt(tmp_path, monkeypatch)
    b3._liste(monkeypatch, w, tmp_path)
    b3._gate(monkeypatch, True)
    return w


def test_b5_kommentar_detail_gekappt(welt_b5, capsys):
    # Fehler: die Dateiliste eines ungesicherten Ordners landet vollstaendig in der Vorschlagszeile
    # des Sammel-Kommentars (Trockenlauf-Befund O1: 759.848 Zeichen; GitHub nimmt 65.536 je Kommentar).
    # Soll: erste Detail-Zeile (Urteil) + hoechstens 20 weitere Zeilen, dann Kapp-Zeile
    # `(+<k> weitere Zeilen)`; im JSON-Feld `uebersprungen[].detail` bleibt die volle Liste.
    zeilen = [" M datei%03d.py" % i for i in range(499)]
    p = welt_b5.ticket(3601, status="\n".join(zeilen) + "\n")
    rc, teil, _ = b3.lauf_json(welt_b5, capsys, "--ausfuehren")
    assert rc == 0 and p.is_dir()
    e = b3.eintraege(teil, "uebersprungen")["3601"]
    assert e["grund"] == "ungesichert"
    assert "datei498.py" in e["detail"]                 # JSON: volle Liste bleibt
    assert len(welt_b5.kommentar_aufrufe) == 1
    text = welt_b5.kommentar_aufrufe[0][1]
    assert "KS-RAEUMEN 3601 ungesichert" in text
    im_kommentar = sum(1 for z in zeilen if z in text)
    assert im_kommentar <= 20, "zu viele Detail-Zeilen im Kommentar: %d" % im_kommentar
    assert "datei498.py" not in text                    # letzte Zeile ist gekappt
    # 500 Detail-Zeilen gesamt (Urteil + 499 Dateizeilen), 21 gezeigt -> 479 uebrig
    assert "(+479 weitere Zeilen)" in text


def test_b5_kommentar_ueber_body_file(welt_b5):
    # Fehler: der Kommentar-Text geht als `--body <text>`-Kommandozeilen-Argument an gh
    # (Windows-Grenze 32767 Zeichen); der Versand scheitert laut und das Raeum-Protokoll fehlt.
    welt_b5.ticket(4401)
    assert b3.lauf(welt_b5, "--ausfuehren") == 0
    aufrufe = welt_b5.kommentar_aufrufe
    assert len(aufrufe) == 1
    art, text = aufrufe[0]
    assert art == "--body-file"                          # heute: "--body" (RED-Grund)
    # die Datei enthielt beim Aufruf den Text (im Fake beim Aufruf gelesen, nicht danach)
    assert "KS-RAEUMEN 4401" in text and "Ordner weg" in text


def test_b5_json_vollstaendig_trotz_kappung(welt_b5, capsys):
    # Absicherung: die Kappung aendert nichts am JSON-Vertrag (b3 Schlüssel, Typen, Werte).
    welt_b5.ticket(4501, status=" M x.py\n")
    rc, teil, _ = b3.lauf_json(welt_b5, capsys, "--ausfuehren")
    assert rc == 0
    assert set(teil) == b3.EIN_JSON_SCHLUESSEL
    assert b3.eintraege(teil, "uebersprungen")["4501"]["grund"] == "ungesichert"
    assert b3.eintraege(teil, "uebersprungen")["4501"]["detail"].strip()
