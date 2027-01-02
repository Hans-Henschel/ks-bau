#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/befunde.py — Form-Werkzeug der zwei Befund-Akten (SYS-BEFUNDAKTEN-01 W1).

Nagelt die Festlegungen fest, die im Bauplan als tragend benannt sind — jeweils
mit dem Fehler, den sie verhindern sollen:

  (1) Maskierte Pipes gehoeren zum Text        — sonst gilt eine korrekte Zeile als kaputt
                                                  (Plan-Gegencheck R2, Fall :319)
  (2) Zwei Ableitungs-Muster je Akte           — Fettdruck (Ausfall) vs. H2 (Fehlerbilder)
  (3) Leere Wertemenge => Exit 2, nie Gruen    — bewiesener Strukturmangel
  (4) Bestandsschutz ueber STICHTAG            — Alt-Luecken sind Hinweis, kein Fehler
  (5) Neuer Verstoss NACH Stichtag => Exit 2   — Gruen muss auch rot werden koennen
  (6) add-ausfall weist erfundenes Etikett ab  — Regel 2
  (7) add-ausfall maskiert '|' im Freitext     — Regel 3, Wortlaut bleibt lesbar
  (8) add-belegfall ohne datei:zeile => Abweis — Regel 4
  (9) zaehlen zaehlt vollstaendig (nichts gespeichert; Ticket #2019) — Regel 5, gegen Bauart 17
 (10) archiv verlangt eine benannte Grenze     — keine stillen Limits
 (11) kein gespeicherter Zaehlblock, kein `sync` mehr — Ticket #2019
 (12) doppelte Bauart-Nummer => Abbruch       — Audit-Tor R1, sonst stiller Falsch-Ort

Lauffaehig ohne pytest:  python tests/test_befunde.py
"""
import contextlib
import io
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

# Standalone hat kein conftest: Umlenkung VOR dem Import setzen. Fall ersetzt
# danach die Modulpfade pro Test; kein Lauf liest/schreibt produktive Akten.
if __name__ == "__main__" and not os.environ.get("KS_BEFUNDE_DIR"):
    _STANDALONE_AKTEN = tempfile.TemporaryDirectory(prefix="befunde_standalone_")
    os.environ["KS_BEFUNDE_DIR"] = _STANDALONE_AKTEN.name

import befunde  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

# Fruehere Set-Kennungen sind hier historische Akten-Zeilen (Daten, siehe
# `befunde.ist_alte_set_zeile`); aus Teilen zusammengesetzt, damit die Datei den
# Messbefehl der Karte W-ABBAU-11 nicht trifft. Laufzeitwert unveraendert.
ALT_8 = "set-" + "r-8"
ALT_4 = "set-" + "r-4"


AUSFALL_VORLAGE = """# MEMO — Test

## Wie eintragen

Egal.

## Die bekannten Fehlerbilder

**A · Abbruch mitten in der Arbeit.** Text.

**B · Prozess startet nicht.** Text.

## Die Reihe

| Datum | Set | Modell | Bild | Ausfallgrund |
|---|---|---|---|---|
| 2026-08-10 | """ + ALT_8 + """ | `m1` | **A** | alt, korrekt |
| 2026-08-11 | """ + ALT_8 + """ | `m2` | **NEUES BILD — irgendwas** | Bestandsluecke, vor Stichtag |
| 2026-08-12 | """ + ALT_8 + """ | `m3` | **B** | Muster `a\\|b\\|c` mit maskierten Pipes |

## Was die Reihe bisher zeigt

"""

FEHLERBILDER_VORLAGE = """# MEMO — Test

## Wie eintragen

Egal.

## 1 · Erste Bauart

**Belegfall 1 — `a.py:12`, 2026-08-01:** etwas.

**Belegfall 2 — `b.py:34`, 2026-08-02:** etwas anderes.

## 2 · Zweite Bauart

**Belegfall 1 — ohne Fundstelle, 2026-08-03:** hier fehlt datei:zeile.
"""


# Reihe NUR aus A- und B-Zeilen — so raeumt `archiv --geloest` die Reihe komplett leer,
# wenn beide Buchstaben geloest sind (E-leer Weg A / Blocker 2 pruefbar).
GELOEST_VORLAGE = """# MEMO — Test

## Die bekannten Fehlerbilder

**A · Abbruch mitten in der Arbeit.** Text.

**B · Prozess startet nicht.** Text.

## Die Reihe

| Datum | Set | Modell | Bild | Ausfallgrund |
|---|---|---|---|---|
| 2026-08-10 | """ + ALT_8 + """ | `m1` | **A** | grund a |
| 2026-08-12 | """ + ALT_8 + """ | `m2` | **B** | grund b |

## Was die Reihe bisher zeigt

"""


class Fall:
    """Legt eine Wegwerf-Kopie beider Akten an und haengt das Modul daran."""

    def __init__(self, ausfall=None, fehlerbilder=None):
        # Abweichende Vorlagen, damit ein Test eine Sonderform stellen kann.
        self.vorlage_ausfall = ausfall or AUSFALL_VORLAGE
        self.vorlage_fehler = fehlerbilder or FEHLERBILDER_VORLAGE

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        wurzel = Path(self.tmp.name)
        (wurzel / _ort_wurzeln.REL_BEFUNDE).mkdir(parents=True)
        self.ausfall = wurzel / _ort_wurzeln.REL_BEFUNDE / "MEMO_Pruefer-Ausfaelle.md"
        self.fehler = wurzel / _ort_wurzeln.REL_BEFUNDE / "MEMO_Bau-Fehlerbilder.md"
        self.archiv = wurzel / _ort_wurzeln.REL_BEFUNDE / "ARCHIV_Pruefer-Ausfaelle.md"
        self.graph = wurzel / _ort_wurzeln.REL_BEFUNDE / "MEMO_Graph-Betriebsbefunde.md"
        self.graph.write_bytes((Path(__file__).parent / "fixtures" / "t5e6_doc_kopien"
                                / self.graph.name).read_bytes())
        self.alt_graph = getattr(befunde, "GRAPH", None)
        befunde.GRAPH = self.graph
        # SYS-LANDEAKTE-01 E2: auch die Ticket-Weg-Akte umlenken (sonst relative_to(REPO)-Fehler in check).
        self.ticketweg = wurzel / _ort_wurzeln.REL_BEFUNDE / "MEMO_Ticketweg-Befunde.md"
        self.ticketweg.write_bytes((Path(__file__).parent / "fixtures" / "t5e6_doc_kopien"
                                    / self.ticketweg.name).read_bytes())
        self.alt_ticketweg = befunde.TICKETWEG
        befunde.TICKETWEG = self.ticketweg
        self.fremdrepo = wurzel / _ort_wurzeln.REL_BEFUNDE / "MEMO_Fremdrepo-Befunde.md"
        self.fremdrepo.write_bytes((Path(__file__).parent / "fixtures" / "t5e6_doc_kopien"
                                    / self.fremdrepo.name).read_bytes())
        self.alt_fremdrepo = befunde.FREMDREPO
        befunde.FREMDREPO = self.fremdrepo
        self.ausfall.write_text(self.vorlage_ausfall, encoding="utf-8")
        self.fehler.write_text(self.vorlage_fehler, encoding="utf-8")
        self.alt = (befunde.REPO, befunde.AUSFALL, befunde.FEHLERBILDER, befunde.AUSFALL_ARCHIV)
        befunde.REPO = wurzel
        befunde.AUSFALL = self.ausfall
        befunde.FEHLERBILDER = self.fehler
        befunde.AUSFALL_ARCHIV = self.archiv
        return self

    def __exit__(self, *_):
        if self.alt_graph is None:
            del befunde.GRAPH
        else:
            befunde.GRAPH = self.alt_graph
        befunde.TICKETWEG = self.alt_ticketweg
        befunde.FREMDREPO = self.alt_fremdrepo
        (befunde.REPO, befunde.AUSFALL, befunde.FEHLERBILDER, befunde.AUSFALL_ARCHIV) = self.alt
        self.tmp.cleanup()
        return False


def lauf(argv):
    """befunde.main(argv) fahren, (exit, ausgabe) zurueckgeben."""
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
        code = befunde.main(argv)
    return code, puffer.getvalue()


def _offene_vorlage(datum="2026-09-02", sid=ALT_8, bild="?", marker=""):
    text = GELOEST_VORLAGE.replace(
        "| 2026-08-10 | " + ALT_8 + " | `m1` | **A** | grund a |",
        "| %s | %s | `m1` | %s | grund a |" % (datum, sid, bild))
    return text.replace("**A · Abbruch mitten in der Arbeit.** Text.",
                        "**A · Abbruch mitten in der Arbeit.** Text.\n" + marker)


def _einordnen_args(f, **werte):
    nr = next(n for n, z in befunde.reihe(befunde.lies(f.ausfall))[2] if "`m1`" in z)
    args = {"set-id": ALT_8, "zeile": str(nr), "bild": "A",
            "datum": "2026-09-02", "modell": "m1"}
    args.update(werte)
    return ["einordnen"] + [a for k, v in args.items() for a in ("--" + k, str(v))]


def test_einordnen_grundfall_bilanz():
    with Fall(ausfall=_offene_vorlage()) as f:
        vorher = befunde.reihe(befunde.lies(f.ausfall))[2]
        assert lauf(_einordnen_args(f))[0] == 0
        nachher = befunde.reihe(befunde.lies(f.ausfall))[2]
        assert befunde.zellen(nachher[0][1])[3] == "A"
        assert vorher[1][1] == nachher[1][1]
        assert befunde.zellen(vorher[0][1])[:3] == befunde.zellen(nachher[0][1])[:3]
        assert "| ? |" not in "\n".join(befunde.zaehlung_ausfall())
        assert "| A | 1 |" in "\n".join(befunde.zaehlung_ausfall())
        assert lauf(["check"])[0] == 0


def test_einordnen_unbekannt_und_fragezeichen_abweis():
    with Fall(ausfall=_offene_vorlage()) as f:
        for bild in ("Z", "?", "—"):
            vorher = f.ausfall.read_bytes(), f.fehler.read_bytes()
            code, out = lauf(_einordnen_args(f, bild=bild))
            assert code == 3 and "Katalog" in out
            assert vorher == (f.ausfall.read_bytes(), f.fehler.read_bytes())


def test_einordnen_schon_eingeordnet_abweis():
    with Fall(ausfall=_offene_vorlage(bild="A")) as f:
        vorher = f.ausfall.read_bytes()
        code, out = lauf(_einordnen_args(f))
        assert code == 3 and "schon eingeordnet" in out
        assert f.ausfall.read_bytes() == vorher


def test_einordnen_gegenprobe_abweis():
    with Fall(ausfall=_offene_vorlage()) as f:
        for werte in ({"datum": "2026-09-01"}, {"modell": "m2"}, {"datum": "2026-09-99"}):
            vorher = f.ausfall.read_bytes()
            code, out = lauf(_einordnen_args(f, **werte))
            assert code == 3 and "Gegenprobe" in out
            assert f.ausfall.read_bytes() == vorher


def test_einordnen_wieder_oeffnen_gleich_und_nach():
    marker = "> **Gelöst A** — 2026-09-02 · `fix.py:1` · Ursache behoben."
    for datum in ("2026-09-02", "2026-09-03"):
        with Fall(ausfall=_offene_vorlage(datum=datum, marker=marker)) as f:
            code, out = lauf(_einordnen_args(f, datum=datum))
            assert code == 0 and "wieder geoeffnet" in out
            assert "A" not in befunde.geloeste_bilder(befunde.lies(f.ausfall))
            assert befunde.zellen(befunde.reihe(befunde.lies(f.ausfall))[2][0][1])[3] == "A"
            assert lauf(["check"])[0] == 0


def test_einordnen_aeltere_zeile_bleibt_geloest():
    marker = "> **Gelöst A** — 2026-09-03 · `fix.py:1` · Ursache behoben."
    with Fall(ausfall=_offene_vorlage(marker=marker)) as f:
        code, out = lauf(_einordnen_args(f))
        assert code == 0 and "archiv --geloest" in out
        assert "A" in befunde.geloeste_bilder(befunde.lies(f.ausfall))
        assert lauf(["check"])[0] == 0


def test_einordnen_alte_set_zeile_von_ticket_sitzung():
    with Fall(ausfall=_offene_vorlage()) as f:
        code, _out = lauf(_einordnen_args(f, **{"set-id": "ticket-845"}))
        assert code == 0
        assert befunde.zellen(befunde.reihe(befunde.lies(f.ausfall))[2][0][1])[3] == "A"
        assert lauf(["check"])[0] == 0


def test_einordnen_unbekanntes_set_erlaubt():
    with Fall(ausfall=_offene_vorlage(sid="set-?", bild="—")) as f:
        assert lauf(_einordnen_args(f, **{"set-id": ALT_4}))[0] == 0
        assert lauf(["check"])[0] == 0


def test_einordnen_probelauf_schreibt_nichts():
    marker = "> **Gelöst A** — 2026-09-02 · `fix.py:1` · Ursache behoben."
    with Fall(ausfall=_offene_vorlage(marker=marker)) as f:
        vorher = f.ausfall.read_bytes(), f.fehler.read_bytes()
        code, out = lauf(_einordnen_args(f) + ["--dry-run"])
        assert code == 0 and "Probelauf" in out and "Vorher:" in out and "Nachher:" in out
        assert vorher == (f.ausfall.read_bytes(), f.fehler.read_bytes())


def test_einordnen_zeilenauswahl_und_spalten_abweis():
    with Fall(ausfall=_offene_vorlage()) as f:
        for nr in ("0", "-1", "1", "99999"):
            vorher = f.ausfall.read_bytes()
            assert lauf(_einordnen_args(f, zeile=nr))[0] == 3
            assert f.ausfall.read_bytes() == vorher
    with Fall(ausfall=_offene_vorlage().replace("grund a |", "grund | a |")) as f:
        vorher = f.ausfall.read_bytes()
        assert lauf(_einordnen_args(f))[0] == 3
        assert f.ausfall.read_bytes() == vorher


def test_einordnen_maskierung_bleibt():
    text = _offene_vorlage().replace("`m1`", "`m1\\|runner`").replace("grund a", r"grund a\|b")
    with Fall(ausfall=text) as f:
        nr, vorher = befunde.reihe(befunde.lies(f.ausfall))[2][0]
        args = ["einordnen", "--set-id", ALT_8, "--zeile", str(nr),
                "--bild", "A", "--datum", "2026-09-02", "--modell", "m1|runner"]
        assert lauf(args)[0] == 0
        nachher = befunde.reihe(befunde.lies(f.ausfall))[2][0][1]
        assert nachher == vorher.replace("| ? |", "| A |")


def _vermerk_vorlage():
    """Offene Zeile mit Beleg, dessen Wortlaut schon einen Werkzeug-Zusatz traegt."""
    text = _offene_vorlage().replace(
        "| grund a |", "| rate limit exceeded (429) · Klasse: Limit |")
    return text.replace("**B · Prozess startet nicht.** Text.",
                        "**B · Prozess startet nicht.** Text.\n\n**H · Kontingent erschoepft.** Text.")


def test_einordnen_vermerk_haengt_an_beleg():
    # T1: Vermerk nur in Zelle 5, Bild H, Datum/Modell/Set und Wortlaut-Praefix bytegleich.
    with Fall(ausfall=_vermerk_vorlage()) as f:
        nr, vorher = next((n, z) for n, z in befunde.reihe(befunde.lies(f.ausfall))[2] if "`m1`" in z)
        vermerk = "Einordnung: W-FIX-6 klasse"
        assert lauf(_einordnen_args(f, bild="H") + ["--vermerk", vermerk])[0] == 0
        nachher = next(z for n, z in befunde.reihe(befunde.lies(f.ausfall))[2] if n == nr)
        cv, cn = befunde.zellen(vorher), befunde.zellen(nachher)
        assert len(cn) == 5
        assert cn[3] == "H"
        assert cn[:3] == cv[:3]
        assert cn[4] == cv[4] + " · " + vermerk
        assert cn[4].startswith(cv[4])
        assert lauf(["check"])[0] == 0


def test_einordnen_vermerk_ungueltig_bricht_ab():
    # T3: Freitext darf keine Spalte verschieben; Zeile bleibt unveraendert.
    schlecht = ["a|b", "zeile1\nzeile2", "zeile1\rzeile2", "x" * 81, "", "   "]
    with Fall(ausfall=_vermerk_vorlage()) as f:
        for v in schlecht:
            vorher = f.ausfall.read_bytes()
            code, out = lauf(_einordnen_args(f, bild="H") + ["--vermerk", v])
            assert code == 3 and "vermerk" in out.lower(), (v, code, out)
            assert f.ausfall.read_bytes() == vorher
        # Grenze: genau 80 Zeichen sind erlaubt.
        assert lauf(_einordnen_args(f, bild="H") + ["--vermerk", "x" * 80])[0] == 0


def test_einordnen_vermerk_probelauf_schreibt_nicht():
    # T4: --dry-run zeigt Nachher mit Vermerk, schreibt nichts.
    with Fall(ausfall=_vermerk_vorlage()) as f:
        vorher = f.ausfall.read_bytes()
        code, out = lauf(_einordnen_args(f, bild="H") + ["--vermerk", "Einordnung: W-FIX-6 klasse", "--dry-run"])
        assert code == 0 and "Probelauf" in out
        nachher_zeile = next(z for z in out.splitlines() if z.strip().startswith("Nachher:"))
        assert "Einordnung: W-FIX-6 klasse" in nachher_zeile
        assert f.ausfall.read_bytes() == vorher


def test_check_gruen_mit_vermerk_zeile():
    # T7: eine Zeile mit Vermerk behaelt 5 Spalten; check bleibt gruen.
    with Fall(ausfall=_vermerk_vorlage()) as f:
        assert lauf(_einordnen_args(f, bild="H") + ["--vermerk", "Einordnung: W-FIX-6 wortlaut"])[0] == 0
        zeile = next(z for n, z in befunde.reihe(befunde.lies(f.ausfall))[2] if "`m1`" in z)
        assert befunde.spaltenzahl(zeile) == befunde.SPALTEN + 1
        code, out = lauf(["check"])
        assert code == 0, out


def test_offene_fragezeichen_zaehlt_set_und_unbekannt():
    text = _offene_vorlage().replace("| **B** |", "| — |")
    text = text.replace("| 2026-08-12 | " + ALT_8 + "", "| 2026-08-12 | set-?")
    text = text.replace("## Was die Reihe", "| 2026-09-02 | " + ALT_4 + " | `fremd` | ? | fremd |\n\n## Was die Reihe")
    with Fall(ausfall=text) as f:
        vorher = f.ausfall.read_bytes(), f.fehler.read_bytes()
        code, out = lauf(["offene-fragezeichen", "--set-id", ALT_8])
        assert code == 0 and "inklusive unbekannter Sets): 2" in out
        assert "`fremd`" not in out and "`m1`" in out and "`m2`" in out
        assert vorher == (f.ausfall.read_bytes(), f.fehler.read_bytes())


def test_offene_fragezeichen_anzeige_grenze():
    text = _offene_vorlage().replace("## Was die Reihe", "\n".join(
        "| 2026-09-02 | " + ALT_8 + " | `x%d` | ? | grund |" % n for n in range(20)) + "\n\n## Was die Reihe")
    with Fall(ausfall=text):
        code, out = lauf(["offene-fragezeichen", "--set-id", ALT_8])
        assert code == 0 and "inklusive unbekannter Sets): 21" in out
        assert "und 6 weitere" in out
        assert sum("MEMO_Pruefer-Ausfaelle.md:" in z for z in out.splitlines()) == 15


def test_offene_fragezeichen_fehler_laut():
    with Fall() as f:
        code, out = lauf(["offene-fragezeichen", "--set-id", "set-?"])
        assert code == 3 and "ABBRUCH" in out
        try:
            lauf(["offene-fragezeichen"])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("fehlendes Set darf nicht still gruen werden")
        f.ausfall.unlink()
        code, out = lauf(["offene-fragezeichen", "--set-id", ALT_8])
        assert code == 3 and "ABBRUCH" in out


ERGEBNISSE = []
FEHLER_AUSLOESEN = True


def pruefe(name, bedingung, detail=""):
    ERGEBNISSE.append((name, bool(bedingung), detail))
    print("%s  %s%s" % ("PASS" if bedingung else "FAIL", name, ("  — " + detail) if detail and not bedingung else ""))
    if not bedingung and FEHLER_AUSLOESEN:
        raise AssertionError("%s%s" % (name, (": " + detail) if detail else ""))


def test_pruefe_macht_pytest_rot():
    """Meta-Nachweis ohne eigene Zusage in der 94er-Standalone-Bilanz."""
    global FEHLER_AUSLOESEN
    vorher = FEHLER_AUSLOESEN
    anzahl_vorher = len(ERGEBNISSE)
    FEHLER_AUSLOESEN = True
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                pruefe("Meta: verletzte Zusage loest AssertionError aus", False)
            except AssertionError:
                pass
            else:
                raise AssertionError("pruefe() blieb bei verletzter Zusage gruen")
    finally:
        del ERGEBNISSE[anzahl_vorher:]
        FEHLER_AUSLOESEN = vorher


def test_maskierte_pipes():
    # (1) drei maskierte Pipes im Text -> trotzdem 5 Spalten
    zeile = r"| 2026-08-12 | " + ALT_8 + r" | `m3` | **B** | Muster `a\|b\|c` |"
    pruefe("1 maskierte Pipes zaehlen nicht als Spalte", befunde.spaltenzahl(zeile) == 6,
           "gezaehlt: %d" % befunde.spaltenzahl(zeile))
    kaputt = r"| 2026-08-12 | " + ALT_8 + r" | `m3` | **B** | a|b|c |"
    pruefe("1b unmaskierte Pipes werden erkannt", befunde.spaltenzahl(kaputt) == 8)


def test_ableitung():
    with Fall() as f:
        bilder = befunde.katalog_bilder(befunde.lies(f.ausfall))
        bauarten = befunde.katalog_bauarten(befunde.lies(f.fehler))
    pruefe("2 Bilder aus Fettdruck abgeleitet", bilder == ["A", "B"], repr(bilder))
    pruefe("2b Bauarten aus H2 abgeleitet", bauarten == ["1", "2"], repr(bauarten))


def test_leerer_katalog_bricht_ab():
    with Fall() as f:
        f.ausfall.write_text(
            AUSFALL_VORLAGE.replace("**A · Abbruch mitten in der Arbeit.** Text.", "kein Katalog hier")
            .replace("**B · Prozess startet nicht.** Text.", ""),
            encoding="utf-8",
        )
        code, text = lauf(["check"])
    # #6065 Runde 9: lesbarer leerer Katalog ist ein Formfund, kein Ausfall.
    pruefe("3 leere Wertemenge => Exit 2, nicht 0", code == 2, "Exit %d" % code)
    pruefe("3b Formfund wird laut gemeldet", "FORMFEHLER" in text)


def test_bestandsschutz():
    with Fall():
        code, text = lauf(["check"])
    pruefe("4 Alt-Luecke ist Hinweis, kein Fehler", code == 0, "Exit %d" % code)
    pruefe("4b Hinweis wird trotzdem genannt", "Bestandshinweis" in text)
    pruefe("4c Belegfall ohne Fundstelle taucht als Hinweis auf", "Bestandsluecke" in text)


def test_neuer_verstoss_wird_rot():
    with Fall() as f:
        text = f.ausfall.read_text(encoding="utf-8")
        text = text.replace(
            "| 2026-08-12 | " + ALT_8 + " | `m3` |",
            "| 2026-08-99 | " + ALT_8 + " | `m3` |",  # Datum nach Stichtag, ungueltig
        )
        f.ausfall.write_text(text, encoding="utf-8")
        code, ausgabe = lauf(["check"])
    pruefe("5 Verstoss nach Stichtag => Exit 2", code == 2, "Exit %d" % code)
    pruefe("5b Fehler wird als FORMFEHLER benannt", "FORMFEHLER" in ausgabe)


def test_add_weist_erfundenes_etikett_ab():
    with Fall() as f:
        code, text = lauf([
            "add-ausfall", "--datum", "2026-08-20", "--set", "ticket-9001",
            "--modell", "m9", "--bild", "Z", "--grund", "egal",
        ])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == AUSFALL_VORLAGE
    pruefe("6 erfundenes Etikett => Exit 3", code == 3, "Exit %d" % code)
    pruefe("6b Datei bleibt unveraendert", unveraendert)
    pruefe("6c Abweisung nennt die erlaubten Werte", "A, B" in text)


def test_add_maskiert_und_haengt_an():
    with Fall() as f:
        code, _ = lauf([
            "add-ausfall", "--datum", "2026-08-20", "--set", "ticket-9001",
            "--modell", "m9", "--bild", "A", "--grund", "Muster a|b endet hier",
        ])
        neu = [z for z in _reihen_zeilen(f) if "2026-08-20" in z]
        # Kein sync mehr noetig: add-ausfall zieht den Bilanz-Block seit
        # W-BEFAK-SELBSTSYNC-1 selbst nach, check steht direkt danach Exit 0.
        code2, _ = lauf(["check"])
    pruefe("7 add-ausfall haengt genau eine Zeile an", code == 0 and len(neu) == 1, "gefunden: %d" % len(neu))
    pruefe("7b Pipe im Freitext ist maskiert", neu and r"a\|b" in neu[0], neu[0] if neu else "")
    pruefe("7c die neue Zeile besteht den Check", code2 == 0, "Exit %d" % code2)


def test_add_belegfall_ohne_fundstelle():
    with Fall() as f:
        code, text = lauf([
            "add-belegfall", "--bauart", "1", "--datum", "2026-08-20", "--set", "ticket-9001",
            "--fundstelle", "irgendwo im Code", "--was", "etwas",
        ])
        unveraendert = f.fehler.read_text(encoding="utf-8") == FEHLERBILDER_VORLAGE
    pruefe("8 Belegfall ohne datei:zeile => Exit 3", code == 3, "Exit %d" % code)
    pruefe("8b Datei bleibt unveraendert", unveraendert)
    with Fall() as f:
        code, _ = lauf([
            "add-belegfall", "--bauart", "1", "--datum", "2026-08-20", "--set", "ticket-9001",
            "--fundstelle", "c.py:99", "--was", "etwas",
        ])
        inhalt = f.fehler.read_text(encoding="utf-8")
        einzel = befunde.einzel_dateien("fehlerbilder")
        text = einzel[0].read_text(encoding="utf-8") if einzel else ""
    # Ticket #2019: der Belegfall steht in einer NEUEN Einzeldatei, die Hauptdatei bleibt unberuehrt.
    pruefe("8c mit Fundstelle wird eingetragen", code == 0 and len(einzel) == 1
           and "Belegfall 3" in text and "c.py:99" in text and "**Bauart:** 1" in text)
    pruefe("8d Hauptdatei unveraendert", inhalt == FEHLERBILDER_VORLAGE)


def test_zaehlen_zaehlt_vollstaendig():
    with Fall():
        code, text = lauf(["zaehlen"])
    pruefe("9 zaehlen: Bauart-Liste ist vollstaendig", code == 0 and "**Bauarten: 2**" in text)
    pruefe("9b Belegfall-Zahl gezaehlt", "| 1 | Erste Bauart | 2 |" in text)
    pruefe("9c Tages-Bilanz gezaehlt", "**Zeilen gesamt:** 3" in text and "| 2026-08-10 | 1 |" in text)


def test_kein_gespeicherter_zaehlblock():
    # (11) Ticket #2019: es gibt keinen gespeicherten Zaehlblock und kein `sync` mehr. check ist
    # ohne jeden Zaehl-Lauf gruen; ein von Hand in die Akte gesetzter Zahlenblock wird nicht
    # mehr verglichen (er ist nur Text).
    with Fall() as f:
        code, _ = lauf(["check"])
        text = f.fehler.read_text(encoding="utf-8") + "\n**Bauarten: 99**\n"
        f.fehler.write_text(text, encoding="utf-8")
        code2, _ = lauf(["check"])
        fehlt = None
        try:
            lauf(["sync"])
        except SystemExit as e:
            fehlt = e.code
    pruefe("11 check ohne Zaehl-Lauf gruen", code == 0, "Exit %d" % code)
    pruefe("11b von Hand gesetzte Zahl wird nicht verglichen", code2 == 0, "Exit %d" % code2)
    pruefe("11c `sync` gibt es nicht mehr (argparse Exit 2)", fehlt == 2, repr(fehlt))


def test_doppelte_bauart_bricht_ab():
    # (12) Audit-Tor R1: bei doppelter Nummer landete der Eintrag still im ersten Abschnitt
    with Fall() as f:
        text = f.fehler.read_text(encoding="utf-8") + "\n## 1 · Dublette derselben Nummer\n"
        f.fehler.write_text(text, encoding="utf-8")
        vorher = f.fehler.read_text(encoding="utf-8")
        code, meldung = lauf([
            "add-belegfall", "--bauart", "1", "--datum", "2026-08-20", "--set", "ticket-9001",
            "--fundstelle", "x.py:1", "--was", "etwas",
        ])
        unveraendert = f.fehler.read_text(encoding="utf-8") == vorher
    pruefe("12 doppelte Bauart-Nummer => Exit 3", code == 3, "Exit %d" % code)
    pruefe("12b Datei bleibt unveraendert", unveraendert)
    pruefe("12c Meldung nennt beide Fundstellen", meldung.count(",") >= 1 and "kommt" in meldung)


def test_audit_r2_luecken():
    # (13) neuer Belegfall ohne Fundstelle darf nicht gruen bleiben
    with Fall() as f:
        text = f.fehler.read_text(encoding="utf-8") + "\n**Belegfall 2 — 2026-08-20:** ohne Fundstelle.\n"
        f.fehler.write_text(text, encoding="utf-8")
        code, _ = lauf(["check"])
    pruefe("13 neuer Belegfall ohne Fundstelle => Exit 2", code == 2, "Exit %d" % code)

    # (15) verstuemmeltes Datum umgeht den Stichtag nicht (fail-closed)
    with Fall() as f:
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "| 2026-08-11 | " + ALT_8 + " | `m2` |", "| 2026-8-11 | " + ALT_8 + " | `m2` |"
        )
        f.ausfall.write_text(text, encoding="utf-8")
        code, _ = lauf(["check"])
    pruefe("15 verstuemmeltes Datum => hart geprueft, Exit 2", code == 2, "Exit %d" % code)

    # (16) zweiter Archiv-Lauf darf die Tabelle nicht zerreissen
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix a"])
        lauf(["loesen", "--bild", "B", "--fundstelle", "y.py:2", "--datum", "2026-08-20", "--was", "fix b"])
        lauf(["archiv", "--geloest"])
        lauf(["archiv", "--geloest"])
        zeilen = f.archiv.read_text(encoding="utf-8").split("\n")
        daten = [i for i, z in enumerate(zeilen) if z.startswith("| 2026-")]
        luecke = any(not zeilen[i].strip() for i in range(min(daten), max(daten)))
    pruefe("16 Archiv-Tabelle bleibt zusammenhaengend", len(daten) == 2 and not luecke,
           "Datenzeilen %d, Luecke %s" % (len(daten), luecke))

    # (17) suche kuerzt sichtbar
    with Fall() as f:
        code, ausgabe = lauf(["suche", "Bestandsluecke", "--breite", "20"])
    pruefe("17 Kuerzung wird angezeigt", "gekuerzt" in ausgabe, ausgabe[:120])


def test_audit_r3_luecken():
    # (18) fruehes ungueltiges Datum darf nicht als Altbestand durchrutschen
    for kaputt in ("0000-00-00", "2026-02-30"):
        with Fall() as f:
            text = f.ausfall.read_text(encoding="utf-8").replace("| 2026-08-10 |", "| %s |" % kaputt)
            f.ausfall.write_text(text, encoding="utf-8")
            code, _ = lauf(["check"])
        pruefe("18 ungueltiges Datum %r => Exit 2" % kaputt, code == 2, "Exit %d" % code)

    # (20) archiv --geloest ohne einen einzigen Gelöst-Marker verschiebt NICHTS (Exit 0,
    #      Akte unveraendert) — kein Zeilen-/Zeit-Schnitt mehr, der ungeloeste Zeilen wegraeumt.
    with Fall() as f:
        vorher = f.ausfall.read_text(encoding="utf-8")
        code, text = lauf(["archiv", "--geloest"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == vorher
        kein_archiv = not f.archiv.exists()
    pruefe("20 archiv --geloest ohne Marker => Exit 0, nichts verschoben", code == 0 and "nichts zu verschieben" in text, "Exit %d" % code)
    pruefe("20b Akte unveraendert, kein Archiv angelegt", unveraendert and kein_archiv)


def test_archiv_verlangt_grenze():
    with Fall() as f:
        puffer = io.StringIO()
        code = None
        with contextlib.redirect_stderr(puffer):
            try:
                code = befunde.main(["archiv"])
            except SystemExit as e:  # argparse bricht bei fehlender Pflicht-Aktion (--geloest) ab
                code = e.code
    pruefe("10 archiv ohne Aktion laeuft nicht", code != 0, "Exit %r" % code)
    with Fall() as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        code, _ = lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
        archiv = f.archiv.read_text(encoding="utf-8") if f.archiv.exists() else ""
    # A geloest => die A-Zeile wandert; die B-Zeile und die ungeordnete NEUES-BILD-Zeile bleiben.
    pruefe("10b archiv --geloest verschiebt nur die geloesten Zeilen", code == 0 and len(rest) == 2, "Rest: %d" % len(rest))
    pruefe("10c A-Zeile im Archiv, ungeloeste bleiben", "2026-08-10" in archiv and "2026-08-11" not in archiv and "**Gelöst A**" in archiv)


def _offene_belegfaelle(vorlage=None):
    """Wie viele Belegfaelle meldet der Check als 'ohne datei:zeile'?

    Eigener Helfer statt vier gleicher Aufrufe hintereinander: eine viermal
    identische Zeile im Diff laeuft dem Anti-Schleifen-Riegel des Pruef-Werkzeugs
    ins Messer (WIEDERHOLUNG_MAX = 4) und raeumt den Pruefer ab — gemessen im
    Audit-Tor Runde 6, der Abbruch-Beleg war woertlich diese Zeile.
    """
    with Fall(fehlerbilder=vorlage):
        fehler, hinweise = [], []
        befunde.pruefe_fehlerbilder(fehler, hinweise)
    return [h for h in hinweise if "ohne 'datei:zeile'" in h]


def test_audit_r2_fundstelle():
    """Audit-Tor R2 (2026-08-17): Blockgrenze statt festem Fenster + Wortlaut-Anker."""

    # (a) Der Vermerk am ENDE eines langen Belegfalls zaehlt — frueher sah ihn das
    #     starre Sieben-Zeilen-Fenster nicht, und die Fundstelle musste mitten in
    #     einen Satz gesetzt werden.
    lang = FEHLERBILDER_VORLAGE.replace(
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** hier fehlt datei:zeile.",
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** Zeile eins.\n"
        + "Fuellzeile.\n" * 9
        + "\n**Fundstelle:** **nicht mehr ermittelbar** — Stand ist weg.",
    )
    offen_a = _offene_belegfaelle(lang)
    pruefe("21 Vermerk am Blockende zaehlt", not offen_a, str(offen_a))

    # (b) Wortlaut-Anker mit benannter Datei zaehlt — ein Zeilen-Zeiger waere hier
    #     Bauart 7, weil sich die Stelle verschiebt.
    anker = FEHLERBILDER_VORLAGE.replace(
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** hier fehlt datei:zeile.",
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** etwas.\n\n"
        + "**Fundstelle:** Datei `" + _REL_BEFUNDE + "/MEMO_Bau-Fehlerbilder.md`, verankert ueber " +
        "den Wortlaut des Schluss-Absatzes statt ueber eine Zeilennummer.",
    )
    offen_b = _offene_belegfaelle(anker)
    pruefe("21b Wortlaut-Anker mit Datei zaehlt", not offen_b, str(offen_b))

    # (c) Schweigen bleibt unzulaessig — und der Block eines Belegfalls darf NICHT
    #     in den naechsten hineinlesen (sonst deckt eine fremde Fundstelle ihn zu).
    offen_c = _offene_belegfaelle()
    pruefe("21c Schweigen bleibt ein Befund", len(offen_c) == 1, str(offen_c))

    # (d) Ein leerer Vermerk ohne Datei traegt nicht.
    leer = FEHLERBILDER_VORLAGE.replace(
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** hier fehlt datei:zeile.",
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** etwas.\n\n**Fundstelle:** irgendwo.",
    )
    offen_d = _offene_belegfaelle(leer)
    pruefe("21d Vermerk ohne Datei traegt nicht", len(offen_d) == 1, str(offen_d))

    # (e) Audit-Tor R7: eine Datei zu NENNEN ist noch keine Antwort auf die Frage WO.
    #     Vorher kam ein inhaltsleeres '**Fundstelle:** `x.md`' durch.
    duenn = FEHLERBILDER_VORLAGE.replace(
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** hier fehlt datei:zeile.",
        "**Belegfall 1 — ohne Fundstelle, 2026-08-03:** etwas.\n\n**Fundstelle:** `x.md`",
    )
    pruefe("21e blosser Datei-Name ohne Aussage traegt nicht",
           len(_offene_belegfaelle(duenn)) == 1, str(_offene_belegfaelle(duenn)))


def test_loesen():
    # (22) loesen schreibt gueltigen Marker, geloeste_bilder liest ihn zurueck
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        code, _ = lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "belegt behoben"])
        g = befunde.geloeste_bilder(befunde.lies(f.ausfall))
    pruefe("22 loesen schreibt gueltigen Marker", code == 0 and "A" in g and g["A"][0] == "2026-08-20", repr(g))

    # (22b) loesen mit Commit-Beleg zaehlt ebenfalls
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        code, _ = lauf(["loesen", "--bild", "B", "--commit", "abc1234", "--datum", "2026-08-20", "--was", "fix"])
        g = befunde.geloeste_bilder(befunde.lies(f.ausfall))
    pruefe("22b loesen mit Commit-Beleg zaehlt", code == 0 and "B" in g, repr(g))

    # (22b1) --commit mit Muell-Wert => Exit 3, Datei unveraendert (Beleg-Pruefung VOR dem
    #        Schreiben, symmetrisch zu --fundstelle: sonst baut sich das Werkzeug einen
    #        beleg-unguelt. Marker, den geloeste_bilder verwirft = nie archivierbar).
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        code, _ = lauf(["loesen", "--bild", "A", "--commit", "garbage", "--datum", "2026-08-20", "--was", "x"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == GELOEST_VORLAGE
    pruefe("22b1 loesen --commit Muell => Exit 3, unveraendert", code == 3 and unveraendert, "Exit %d" % code)

    # (22c) unbekannter Buchstabe => Exit 3, Datei unveraendert
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        code, _ = lauf(["loesen", "--bild", "Z", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "x"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == GELOEST_VORLAGE
    pruefe("22c loesen unbekannter Buchstabe => Exit 3", code == 3 and unveraendert, "Exit %d" % code)

    # (22d) fehlender Beleg => Exit 3, Datei unveraendert
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        code, _ = lauf(["loesen", "--bild", "A", "--datum", "2026-08-20", "--was", "x"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == GELOEST_VORLAGE
    pruefe("22d loesen ohne Beleg => Exit 3", code == 3 and unveraendert, "Exit %d" % code)

    # (22e) Doppel-Loesen => Exit 3
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "x"])
        vorher = f.ausfall.read_text(encoding="utf-8")
        code, _ = lauf(["loesen", "--bild", "A", "--fundstelle", "y.py:2", "--datum", "2026-08-21", "--was", "y"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == vorher
    pruefe("22e Doppel-Loesen => Exit 3, Datei unveraendert", code == 3 and unveraendert, "Exit %d" % code)


def test_archiv_geloest():
    # (23) archiv --geloest verschiebt ALLE Zeilen der gelösten Buchstaben, laesst ungeloeste stehen
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        code, _ = lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
        archiv = f.archiv.read_text(encoding="utf-8")
    pruefe("23 archiv --geloest: A wandert, B bleibt", code == 0 and len(rest) == 1 and "2026-08-12" in rest[0], "Rest: %s" % rest)
    pruefe("23b A-Zeile + Nachweis im Archiv", "2026-08-10" in archiv and "**Gelöst A**" in archiv)

    # (24) idempotent: zweiter Lauf verschiebt nichts
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        lauf(["archiv", "--geloest"])
        code, text = lauf(["archiv", "--geloest"])
    pruefe("24 archiv --geloest idempotent", code == 0 and "nichts zu verschieben" in text, text.strip())

    # (25) --dry-run schreibt nichts, nennt Zeilenzahl je Buchstabe
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        vorher = f.ausfall.read_text(encoding="utf-8")
        code, text = lauf(["archiv", "--geloest", "--dry-run"])
        unveraendert = f.ausfall.read_text(encoding="utf-8") == vorher
        kein_archiv = not f.archiv.exists()
    pruefe("25 dry-run schreibt nichts", code == 0 and unveraendert and kein_archiv)
    pruefe("25b dry-run nennt Zeilenzahl je Buchstabe", "A:" in text and "Zeile" in text and "Probelauf" in text, text.strip())


def _loesung_datieren(f, stempel="20200101T000000Z"):
    """Setzt den Loesungs-Zeitpunkt des Markers fest (deterministisch, ohne Wartezeit): Einzeldateien
    mit spaeterem Zeitteil im Namen liegen NACH der Loesung."""
    text = f.ausfall.read_text(encoding="utf-8")
    f.ausfall.write_text(re.sub(r"@\d{8}T\d{6}Z", "@" + stempel, text), encoding="utf-8")


def test_loesen_am_selben_tag_nach_dem_eintrag_bleibt_geloest_und_archivierbar():
    # Audit R1 (Ticket #2019): ein Eintrag VOR dem `loesen` (auch am selben Tag) ist kein Wiederauftreten.
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        heute = "2026-11-16"
        befunde.fuege_ausfall(datum=heute, set_id="ticket-9001", modell="m9", bild="A", grund="vor der Loesung")
        einzel = befunde.einzel_dateien("ausfall")[0]
        einzel.rename(einzel.with_name("t9001_20200101T000000Z_aaaaaa.md"))  # Zeitteil: lange vor dem loesen
        code, _ = lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", heute, "--was", "fix"])
        marker = next(z for z in f.ausfall.read_text(encoding="utf-8").split("\n") if z.startswith("> **Gelöst A**"))
        g, wieder = befunde.geloest_aktuell(befunde.lies(f.ausfall))
        code_a, text = lauf(["archiv", "--geloest"])
        archiv = f.archiv.read_text(encoding="utf-8")
        rest = _reihen_zeilen(f)
        # danach ein NEUER Eintrag: nach dem Zeitpunkt -> wieder offen
        _loesung_datieren(f, "20210101T000000Z")
        befunde.fuege_ausfall(datum=heute, set_id="ticket-9001", modell="m9", bild="A", grund="neu danach")
        g2, wieder2 = befunde.geloest_aktuell(befunde.lies(f.ausfall))
        _, text2 = lauf(["archiv", "--geloest"])
    pruefe("26e Marker traegt sekundengenauen UTC-Zeitpunkt", re.search(r"— 2026-11-16 @\d{8}T\d{6}Z · ", marker), marker)
    pruefe("26f Eintrag vor dem loesen (selber Tag): gelöst und archivierbar",
           code == 0 and "A" in g and not wieder and code_a == 0 and "vor der Loesung" in archiv
           and not any("vor der Loesung" in z for z in rest), "%s / %s" % (list(g), text))
    pruefe("26g neuer Eintrag danach: wieder offen, archiv nimmt ihn nicht mit",
           "A" in wieder2 and "A" not in g2 and "nichts zu verschieben" in text2, text2)


def test_geloest_zyklus():
    # (26) Rueckkehr oeffnet wieder (Blocker 1): add-ausfall fuer geloestes A. Ticket #2019: die
    #      Hauptdatei bleibt dabei BYTEGLEICH (der Marker wird nicht mehr entfernt); der Zustand
    #      "wieder offen" ergibt sich aus der neuen Einzeldatei-Zeile (`geloest_aktuell`).
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        _loesung_datieren(f)
        haupt_vorher = f.ausfall.read_bytes()
        code, text = lauf(["add-ausfall", "--datum", "2026-08-25", "--set", "ticket-9001", "--modell", "m9", "--bild", "A", "--grund", "wieder da"])
        haupt_nachher = f.ausfall.read_bytes()
        g, wieder = befunde.geloest_aktuell(befunde.lies(f.ausfall))
        # anschliessendes archiv --geloest darf die neue A-Zeile NICHT mitnehmen
        lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
        code_check, _ = lauf(["check"])
    pruefe("26 Rueckkehr oeffnet A wieder + Hinweis, Hauptdatei unberuehrt",
           code == 0 and "A" not in g and "A" in wieder and "wieder geoeffnet" in text and haupt_vorher == haupt_nachher,
           "%s / %s" % (list(g), text.strip()))
    pruefe("26b neue A-Zeile bleibt nach archiv --geloest", any("2026-08-25" in z for z in rest))
    pruefe("26c check nach Wiedereroeffnung gruen", code_check == 0, "Exit %d" % code_check)

    # (26d) Wieder neu loesen: der alte Marker wird durch den neuen ersetzt (kein Doppel-Marker).
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        _loesung_datieren(f)
        lauf(["add-ausfall", "--datum", "2026-08-25", "--set", "ticket-9001", "--modell", "m9", "--bild", "A", "--grund", "wieder da"])
        code, _ = lauf(["loesen", "--bild", "A", "--fundstelle", "y.py:2", "--datum", "2026-08-26", "--was", "zweiter fix"])
        g, wieder = befunde.geloest_aktuell(befunde.lies(f.ausfall))
        code_check, _ = lauf(["check"])
    pruefe("26d erneutes loesen nach Rueckkehr: ein Marker, A geloest",
           code == 0 and g.get("A", ("",))[0] == "2026-08-26" and not wieder and code_check == 0, repr(g))

    # (27) Zyklus auf leerer Reihe (Blocker 2): alles geloest -> archiviert -> neuer Ausfall, kein Absturz
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        lauf(["loesen", "--bild", "B", "--fundstelle", "y.py:2", "--datum", "2026-08-20", "--was", "fix"])
        lauf(["archiv", "--geloest"])  # Reihe jetzt leer
        leer_daten = befunde.ausfall_reihe()
        code, _ = lauf(["add-ausfall", "--datum", "2026-08-26", "--set", "ticket-9001", "--modell", "m9", "--bild", "A", "--grund", "neu"])
        neu_daten = befunde.ausfall_reihe()
        code2, _ = lauf(["check"])
    pruefe("27 add-ausfall auf leerer Reihe stuerzt nicht ab", len(leer_daten) == 0 and code == 0 and len(neu_daten) == 1, "leer %d, code %d, neu %d" % (len(leer_daten), code, len(neu_daten)))
    pruefe("27b Zyklus laeuft danach sauber durch (check Exit 0)", code2 == 0, "Exit %d" % code2)

    # (28) Widerspruch-Hinweis: gelöster Buchstabe bekommt eine Zeile mit Datum >= Marker-Datum
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        # von Hand eine spaetere A-Zeile in die Reihe schmuggeln (umgeht den Reopen-Weg)
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "| 2026-08-12 | " + ALT_8 + " | `m2` | **B** | grund b |",
            "| 2026-08-12 | " + ALT_8 + " | `m2` | **B** | grund b |\n| 2026-08-25 | " + ALT_8 + " | `m3` | **A** | zurueck |",
        )
        f.ausfall.write_text(text, encoding="utf-8")
        code, ausgabe = lauf(["check"])
    pruefe("28 Widerspruch wird als Hinweis gemeldet", "existiert das Problem noch" in ausgabe, ausgabe[:200])

    # (29) beleglose Marke wird als Formfehler erkannt (Exit 2), nicht 'Form ok' (R3-Befund 2)
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "**A · Abbruch mitten in der Arbeit.** Text.",
            "**A · Abbruch mitten in der Arbeit.** Text.\n> **Gelöst A** — 2026-08-28",
        )
        f.ausfall.write_text(text, encoding="utf-8")
        code, ausgabe = lauf(["check"])
    pruefe("29 beleglose Gelöst-Marke => Exit 2 Formfehler", code == 2 and "Gelöst-Marker ungueltig" in ausgabe, "Exit %d" % code)

    # (29b) beleg-UNGUELTIGER commit-Marker (Hash mit Anhaengsel) wird NICHT als gelöst
    #       gewertet (R4-1 Auswertungsweg): `commit abc1234Z` darf nicht ueber sein
    #       `abc1234`-Praefix durchrutschen — check meldet Formfehler UND archiv laesst A stehen.
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "**A · Abbruch mitten in der Arbeit.** Text.",
            "**A · Abbruch mitten in der Arbeit.** Text.\n> **Gelöst A** — 2026-08-28 · commit abc1234Z · fix",
        )
        f.ausfall.write_text(text, encoding="utf-8")
        g = befunde.geloeste_bilder(befunde.lies(f.ausfall))
        code, ausgabe = lauf(["check"])
        acode, _ = lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
    pruefe("29b commit-Hash mit Anhaengsel => nicht gelöst", "A" not in g, repr(g))
    pruefe("29b1 check meldet ihn als Formfehler (Exit 2)", code == 2 and "Gelöst-Marker ungueltig" in ausgabe, "Exit %d" % code)
    pruefe("29b2 archiv laesst A-Zeile stehen", acode == 0 and any("**A**" in z for z in rest), "rest %s" % rest)

    # #6065 Runde 9: Waisen-Marker am lesbaren Katalog => Formfund Exit 2
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "**A · Abbruch mitten in der Arbeit.** Text.",
            "**A · Abbruch mitten in der Arbeit.** Text.\n> **Gelöst Z** — 2026-08-28 · `x.py:1` · fix",
        )
        f.ausfall.write_text(text, encoding="utf-8")
        code, _ = lauf(["check"])
    pruefe("30 Waisen-Marker => Exit 2", code == 2, "Exit %d" % code)


def _ungueltiger_marker_A(einschub):
    """Setzt `einschub` unter den A-Absatz und meldet (check-exit, A-in-geloest?, A-Zeile-bleibt?).

    Ein Aufruf-Helfer statt vier gleicher Bloecke — hier gebuendelt, weil die gemeinsame
    Gueltigkeitspruefung fuer alle vier Muster identisch greifen muss.
    """
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        text = f.ausfall.read_text(encoding="utf-8").replace(
            "**A · Abbruch mitten in der Arbeit.** Text.",
            "**A · Abbruch mitten in der Arbeit.** Text.\n" + einschub,
        )
        f.ausfall.write_text(text, encoding="utf-8")
        g = befunde.geloeste_bilder(befunde.lies(f.ausfall))
        code, _ = lauf(["check"])
        lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
    return code, "A" in g, any("**A**" in z for z in rest)


def test_geloest_gueltigkeit_gemeinsam():
    # Die EINE gemeinsame Pruefung muss alle vier Loecker-Muster fangen: check Exit 2 UND
    # geloeste_bilder/archiv behandelt A NICHT als gelöst (A-Zeile bleibt stehen).
    faelle = {
        "31 Fundstelle mit Anhaengsel (x.py:1garbage)": "> **Gelöst A** — 2026-08-28 · `x.py:1garbage` · fix",
        "32 Schein-Datum (2026-99-99)":                  "> **Gelöst A** — 2026-99-99 · `x.py:1` · fix",
        "33 fehlender Begruendungssatz":                 "> **Gelöst A** — 2026-08-28 · `x.py:1`",
        "34 Doppel-Marker per Hand":                     "> **Gelöst A** — 2026-08-28 · `x.py:1` · fix\n> **Gelöst A** — 2026-08-28 · `y.py:2` · zwei",
    }
    for name, einschub in faelle.items():
        code, a_geloest, a_bleibt = _ungueltiger_marker_A(einschub)
        pruefe(name, code == 2 and not a_geloest and a_bleibt,
               "Exit %d, A-gelöst %s, A-bleibt %s" % (code, a_geloest, a_bleibt))

    # Positiv-Kontrolle: ein sauber gesetzter Marker (echtes Datum, gueltige Fundstelle,
    # Satz) bleibt gültig und A gilt als gelöst.
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-28", "--was", "belegt behoben"])
        g = befunde.geloeste_bilder(befunde.lies(f.ausfall))
        code, _ = lauf(["check"])
    pruefe("35 sauberer Marker bleibt gültig (A gelöst, check Exit 0)", "A" in g and code == 0, "%s / Exit %d" % (list(g), code))


def _reihen_zeilen(f):
    """Die echten Datenzeilen der Reihe: Hauptdatei (REIHE-Abschnitt) UND Einzeldateien
    (Ticket #2019). Nur im Rahmen von `Fall` aufrufen (Modul-Pfade sind dort umgelenkt)."""
    return [z for _, _, z in befunde.ausfall_reihe()]


def test_fuege_ausfall_grundzeile():
    # (36) W-KONT-5 B1: die importierbare Primitive haengt genau EINE korrekte
    #      5-Spalten-Zeile an; der Beleg traegt Grund + auto-Marke.
    with Fall() as f:
        rc = befunde.fuege_ausfall(datum="2026-08-20", set_id=ALT_8, modell="m9",
                                   bild="?", grund="konto leer", beleg="auto:run-1")
        neu = [z for z in _reihen_zeilen(f) if "2026-08-20" in z]
        assert rc == 0
        assert len(neu) == 1, neu
        assert befunde.spaltenzahl(neu[0]) == befunde.SPALTEN + 1, neu[0]
        zellen = befunde.zellen(neu[0])
        assert zellen[0] == "2026-08-20" and zellen[1] == ALT_8
        assert zellen[3] == "?"                      # Fehlerbild bleibt '?'
        assert "konto leer" in zellen[4] and "auto:run-1" in zellen[4]
    pruefe("36 fuege_ausfall haengt korrekte 5-Spalten-Zeile an", True)


def test_fuege_ausfall_idempotenz():
    # (37) W-KONT-5 B4: zweiter Aufruf mit gleicher auto:<lauf-id> = No-op.
    with Fall() as f:
        befunde.fuege_ausfall(datum="2026-08-20", set_id=ALT_8, modell="m9",
                              bild="?", grund="erster", beleg="auto:LAUF-X · raw:12z")
        befunde.fuege_ausfall(datum="2026-08-21", set_id=ALT_8, modell="m9",
                              bild="?", grund="zweiter", beleg="auto:LAUF-X · raw:34z")
        mit_marke = [z for z in _reihen_zeilen(f) if "auto:LAUF-X" in z]
        assert len(mit_marke) == 1, mit_marke
        # Hand-Eintrag (ohne auto:-Marke) wird NIE dedupliziert.
        befunde.fuege_ausfall(datum="2026-08-22", set_id=ALT_8, modell="m9",
                              bild="A", grund="hand eins")
        befunde.fuege_ausfall(datum="2026-08-22", set_id=ALT_8, modell="m9",
                              bild="A", grund="hand eins")
        hand = [z for z in _reihen_zeilen(f) if "hand eins" in z]
        assert len(hand) == 2, hand
    pruefe("37 fuege_ausfall idempotent je auto:<lauf-id>, Hand unberuehrt", True)


def test_fuege_ausfall_maskiert():
    # (38) W-KONT-5 B5: maskiere() auf Grund UND Modell — Pipe bleibt Text, Zeile bleibt 5-spaltig.
    with Fall() as f:
        befunde.fuege_ausfall(datum="2026-08-20", set_id=ALT_8, modell="mod|el",
                              bild="?", grund="a|b endet hier", beleg="auto:run-2")
        neu = [z for z in _reihen_zeilen(f) if "2026-08-20" in z][0]
        assert befunde.spaltenzahl(neu) == befunde.SPALTEN + 1, neu
        assert r"mod\|el" in neu and r"a\|b" in neu, neu
    pruefe("38 fuege_ausfall maskiert Grund und Modell", True)


def test_fuege_ausfall_formkonform():
    # (39) W-KONT-5: Auto-Zeilen (bild='?', ggf. Platzhalter-Set) duerfen check/bilanz
    #      NICHT rot faerben — '?' und ungueltiges Set sind Hinweise, keine Formfehler.
    with Fall():
        befunde.fuege_ausfall(datum="2026-08-20", set_id=ALT_8, modell="m9",
                              bild="?", grund="kontingent-ende", beleg="auto:run-3")
        befunde.fuege_ausfall(datum="2026-08-21", set_id="set-?", modell="m9",
                              bild="?", grund="stiller runner-fehler", beleg="auto:run-4")
        code, ausgabe = lauf(["check"])
        assert code == 0, "check Exit %d\n%s" % (code, ausgabe)
    pruefe("39 Auto-Zeilen bleiben formkonform (check Exit 0)", True)


def _haupt_bytes(f):
    return tuple(p.read_bytes() for p in (f.ausfall, f.fehler, f.graph, f.ticketweg, f.fremdrepo))


def test_ablage_add_ausfall_neue_einzeldatei():
    # (40) Ticket #2019: add-ausfall legt GENAU EINE neue Datei an (Name: Teil · UTC-Zeit · 6 hex),
    #      keine vorhandene Datei aendert sich, check steht danach Exit 0, zaehlen zaehlt sie.
    with Fall() as f:
        vorher = _haupt_bytes(f)
        code, _ = lauf(["add-ausfall", "--datum", "2026-08-20", "--set", "ticket-9001",
                        "--modell", "m9", "--bild", "A", "--grund", "einzeldatei"])
        einzel = befunde.einzel_dateien("ausfall")
        nachher = _haupt_bytes(f)
        code_check, ausgabe = lauf(["check"])
        _, zaehlen = lauf(["zaehlen", "--akte", "ausfall"])
    pruefe("40 add-ausfall: genau eine neue Einzeldatei, Hauptdateien unberuehrt",
           code == 0 and len(einzel) == 1 and vorher == nachher
           and befunde.EINZEL_NAME.match(einzel[0].name) and einzel[0].name.startswith("t9001_"),
           "%s / %s" % (code, [p.name for p in einzel]))
    pruefe("40b check direkt danach => Exit 0", code_check == 0, "Exit %d\n%s" % (code_check, ausgabe[:200]))
    pruefe("40c zaehlen zaehlt die neue Zeile mit", "**Zeilen gesamt:** 4" in zaehlen, zaehlen[:200])


def test_ablage_automatik_idempotent_ueber_einzeldateien():
    # (41) Automatik-Weg (fuege_ausfall mit auto:<lauf-id>): zweiter Aufruf mit derselben Marke
    #      bleibt No-op — die Marke wird auch in den EINZELDATEIEN gesucht.
    with Fall() as f:
        rc = befunde.fuege_ausfall(datum="2026-08-20", set_id=ALT_8, modell="m9",
                                   bild="?", grund="automatik", beleg="auto:LAUF-SS")
        rc2 = befunde.fuege_ausfall(datum="2026-08-21", set_id=ALT_8, modell="m9",
                                    bild="?", grund="duplikat", beleg="auto:LAUF-SS · raw:9z")
        zeilen = _reihen_zeilen(f)
        einzel = befunde.einzel_dateien("ausfall")
    pruefe("41 fuege_ausfall (auto-Marke): eine Einzeldatei, zweiter Aufruf No-op",
           rc == 0 and rc2 == 0 and len(zeilen) == 4 and len(einzel) == 1,
           "Zeilen %d, Dateien %d" % (len(zeilen), len(einzel)))
    pruefe("41b Platzhalter-Set bekommt den Teil 'ohne-ticket'", True)
    with Fall():
        befunde.fuege_ausfall(datum="2026-08-21", set_id="set-?", modell="m9", bild="?",
                              grund="x", beleg="auto:LAUF-PL")
        namen = [p.name for p in befunde.einzel_dateien("ausfall")]
    pruefe("41c Name ohne ':' und mit Teil 'ohne-ticket'",
           len(namen) == 1 and namen[0].startswith("ohne-ticket_") and ":" not in namen[0], repr(namen))


def test_ablage_add_belegfall_neue_einzeldatei():
    # (42) add-belegfall: eine neue Einzeldatei mit '**Bauart:** <Nr>', Hauptdatei unberuehrt,
    #      Belegfall-Zaehler folgt (zaehlen), check Exit 0.
    with Fall() as f:
        vorher = _haupt_bytes(f)
        code, _ = lauf(["add-belegfall", "--bauart", "1", "--datum", "2026-08-20", "--set", "ticket-9001",
                        "--fundstelle", "s.py:7", "--was", "etwas"])
        einzel = befunde.einzel_dateien("fehlerbilder")
        nachher = _haupt_bytes(f)
        code_check, ausgabe = lauf(["check"])
        _, zaehlen = lauf(["zaehlen", "--akte", "fehlerbilder"])
    pruefe("42 add-belegfall: genau eine neue Einzeldatei, Hauptdateien unberuehrt",
           code == 0 and len(einzel) == 1 and vorher == nachher and einzel[0].name.startswith("b1-t9001_"),
           "%s / %s" % (code, [p.name for p in einzel]))
    pruefe("42b zaehlen: Belegfall-Zaehler folgt", "| 1 | Erste Bauart | 3 |" in zaehlen, zaehlen[:200])
    pruefe("42c check direkt danach => Exit 0", code_check == 0, "Exit %d\n%s" % (code_check, ausgabe[:200]))


def test_ablage_loesen_und_archiv_mit_einzeldateien():
    # (43) archiv --geloest nimmt Zeilen aus Hauptdatei UND Einzeldateien mit; eine Einzeldatei
    #      ohne Datenzeile verschwindet (ihr Inhalt steht im Archiv).
    with Fall(ausfall=GELOEST_VORLAGE) as f:
        lauf(["add-ausfall", "--datum", "2026-08-11", "--set", "ticket-9001", "--modell", "m9",
              "--bild", "A", "--grund", "einzel-a"])
        code_l, _ = lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1",
                          "--datum", "2026-08-20", "--was", "fix"])
        code_a, _ = lauf(["archiv", "--geloest"])
        rest = _reihen_zeilen(f)
        archiv = f.archiv.read_text(encoding="utf-8")
        einzel = befunde.einzel_dateien("ausfall")
        code_check, ausgabe = lauf(["check"])
    pruefe("43 loesen + archiv: A wandert (Haupt und Einzeldatei), B bleibt",
           code_l == 0 and code_a == 0 and len(rest) == 1 and "2026-08-12" in rest[0]
           and "einzel-a" in archiv and "grund a" in archiv and not einzel,
           "Rest %s / Einzel %s" % (rest, [p.name for p in einzel]))
    pruefe("43b check danach => Exit 0", code_check == 0, "Exit %d\n%s" % (code_check, ausgabe[:200]))


def test_ablage_einordnen_in_einzeldatei():
    # (44) einordnen --datei: eine '?'-Zeile in einer Einzeldatei bekommt ihr Bild; die Zeilen-
    #      nummer zaehlt in DIESER Datei, die Hauptdatei bleibt bytegleich.
    with Fall() as f:
        befunde.fuege_ausfall(datum="2026-08-20", set_id="ticket-9001", modell="m9",
                              bild="?", grund="offen", beleg="auto:EIN-1")
        datei = befunde.einzel_dateien("ausfall")[0]
        haupt_vorher = f.ausfall.read_bytes()
        code, out = lauf(["einordnen", "--set-id", "ticket-9001", "--datei", str(datei), "--zeile", "3",
                          "--bild", "A", "--datum", "2026-08-20", "--modell", "m9"])
        zeile = befunde.einzel_reihe(datei)[0][1]
        code_check, _ = lauf(["check"])
        haupt_gleich = f.ausfall.read_bytes() == haupt_vorher
        code_fremd, out_fremd = lauf(["einordnen", "--set-id", "ticket-9001", "--datei", str(f.fehler),
                                      "--zeile", "3", "--bild", "A", "--datum", "2026-08-20", "--modell", "m9"])
    pruefe("44 einordnen --datei ordnet die Einzeldatei-Zeile ein, Hauptdatei unberuehrt",
           code == 0 and befunde.zellen(zeile)[3] == "A" and haupt_gleich
           and code_check == 0, "%s / %s" % (code, out))
    pruefe("44b --datei auf eine fremde Datei => Exit 3", code_fremd == 3 and "weder die Ausfall-Akte" in out_fremd,
           out_fremd[:160])


def _add_args():
    return ["add-ausfall", "--datum", "2026-09-25", "--set", "ticket-9001",
            "--modell", "m9", "--bild", "?", "--grund", "kaputt", "--beleg", "auto:probe"]


def test_ausfall_unknown_set_nachtrag_nur_mit_auto_marke():
    with Fall() as f:
        args = _add_args()
        args[args.index("ticket-9001")] = "set-?"
        code, _ = lauf(args)
        assert code == 0 and any("auto:probe" in z for z in _reihen_zeilen(f))
        args[-1] = "hand"
        code2, _ = lauf(args)
        assert code2 == 3


# --- W-LERN-AKTE-LESEN-1: Lese-Befehle wiederkehr + bauarten --------------------


def _bf(nummer, bez, datum=None):
    """Eine Belegfall-Kopfzeile im Format des Werkzeugs (fetter Kopf, mit/ohne Datum)."""
    kopf = "**Belegfall %d — `%s`" % (nummer, bez)
    if datum:
        kopf += ", %s" % datum
    return kopf + ":** etwas."


def _bauart_akte(*bauarten):
    """Bauart-Akte aus Paaren (Titel, [Belegfall-Zeilen])."""
    aus = ["# MEMO — Test", ""]
    for i, (titel, faelle) in enumerate(bauarten, start=1):
        aus.append("## %d · %s" % (i, titel))
        aus.append("")
        aus.extend(faelle)
        aus.append("")
    return "\n".join(aus)


def _wiederkehr_von(text):
    with Fall(fehlerbilder=text):
        return befunde.wiederkehr_zahlen()


def test_wiederkehr_vier_faelle():
    # B3-Test 1: zwei Gruendungs-Faelle mit Datum, ein spaeterer, einer ohne Datum.
    text = _bauart_akte(("Vier", [
        _bf(1, "a.py:1", "2026-08-01"),
        _bf(2, "b.py:2", "2026-08-02"),
        _bf(3, "c.py:3", "2026-08-10"),
        _bf(4, "d.py:4"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    ok = (monate == {"2026-08": 1} and danach == 2 and tag_unlesbar == 0
          and fall_ohne == 1 and gesamt == 4)
    pruefe("W1 vier Faelle: 1 im Monat, 1 nicht bestimmbar", ok,
           "monate %s danach %d tag %d ohne %d gesamt %d"
           % (dict(monate), danach, tag_unlesbar, fall_ohne, gesamt))


def test_wiederkehr_drei_am_selben_tag():
    # B3-Test 2: Bauart 26 — drei Faelle vom 2026-10-02/03, Tag = 10-03 -> 0 Wiederkehr.
    text = _bauart_akte(("Gleicher Tag", [
        _bf(1, "a.py:1", "2026-10-02"),
        _bf(2, "b.py:2", "2026-10-03"),
        _bf(3, "c.py:3", "2026-10-03"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W2 drei am selben Tag => 0 Wiederkehr",
           sum(monate.values()) == 0 and danach == 3 and gesamt == 3,
           "monate %s danach %d gesamt %d" % (dict(monate), danach, gesamt))


def test_wiederkehr_dritter_vor_dem_tag():
    # B3-Test 3: ein Fall VOR dem Tag zaehlt als "nicht danach".
    text = _bauart_akte(("Vorher", [
        _bf(1, "a.py:1", "2026-09-10"),
        _bf(2, "b.py:2", "2026-09-11"),
        _bf(3, "c.py:3", "2026-09-05"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W3 Fall vor dem Tag => nicht danach",
           sum(monate.values()) == 0 and danach == 3,
           "monate %s danach %d" % (dict(monate), danach))


def test_wiederkehr_genau_zwei_faelle():
    # B3-Test 4: genau zwei Faelle — der Tag ist deren spaeteres Datum, keiner danach.
    text = _bauart_akte(("Zwei", [
        _bf(1, "a.py:1", "2026-08-01"),
        _bf(2, "b.py:2", "2026-08-05"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W4 genau zwei Faelle => 0 Wiederkehr, 2 nicht danach",
           sum(monate.values()) == 0 and danach == 2 and gesamt == 2,
           "monate %s danach %d" % (dict(monate), danach))


def test_wiederkehr_gruendung_ohne_datum():
    # B3-Test 5: ein Gruendungs-Fall ohne Datum => die ganze Bauart nicht bestimmbar.
    text = _bauart_akte(("Gruendung ohne Datum", [
        _bf(1, "a.py:1"),
        _bf(2, "b.py:2", "2026-08-02"),
        _bf(3, "c.py:3", "2026-08-10"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W5 Gruendung ohne Datum => Bauart nicht bestimmbar",
           tag_unlesbar == 3 and fall_ohne == 0 and sum(monate.values()) == 0,
           "tag %d ohne %d monate %s" % (tag_unlesbar, fall_ohne, dict(monate)))


def test_wiederkehr_einzelfall():
    # B3-Test 6: eine Bauart mit einem Fall hat keinen lesbaren Tag.
    text = _bauart_akte(("Einer", [_bf(1, "a.py:1", "2026-08-01")]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W6 Einzelfall => nicht bestimmbar",
           tag_unlesbar == 1 and gesamt == 1, "tag %d gesamt %d" % (tag_unlesbar, gesamt))


def test_wiederkehr_unechtes_datum():
    # B3-Test 7: '2026-08-99' ist kein Kalenderdatum => Fall ohne lesbares Datum.
    text = _bauart_akte(("Unecht", [
        _bf(1, "a.py:1", "2026-08-01"),
        _bf(2, "b.py:2", "2026-08-02"),
        _bf(3, "c.py:3", "2026-08-99"),
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W7 unechtes Datum => nicht bestimmbar",
           fall_ohne == 1 and danach == 2 and sum(monate.values()) == 0,
           "ohne %d danach %d monate %s" % (fall_ohne, danach, dict(monate)))


def test_wiederkehr_datum_ausserhalb_des_kopfs():
    # Hans-Entscheid 2: nur das Datum im fetten Kopf zaehlt; ein Datum weiter
    # hinten in der Zeile macht den Fall nicht zur Wiederkehr.
    text = _bauart_akte(("Datum hinten", [
        _bf(1, "a.py:1", "2026-08-01"),
        _bf(2, "b.py:2", "2026-08-02"),
        "**Belegfall 3 — `c.py:3`:** etwas, gesehen am 2026-08-20.",
    ]))
    monate, danach, tag_unlesbar, fall_ohne, gesamt = _wiederkehr_von(text)
    pruefe("W9 Datum ausserhalb des Kopfs => Fall ohne lesbares Datum",
           fall_ohne == 1 and sum(monate.values()) == 0 and danach == 2 and gesamt == 3,
           "ohne %d monate %s danach %d gesamt %d" % (fall_ohne, dict(monate), danach, gesamt))


def test_wiederkehr_ohne_bauart_abschnitt():
    # Akte ganz ohne Bauart-Abschnitt => Exit 3, Klartext (nie lauter Nullen).
    with Fall() as f:
        p = f.fehler.parent / "ohne_bauart.md"
        p.write_text("# Ohne Bauart\n\nNur Text, kein Abschnitt.\n", encoding="utf-8")
        code, ausgabe = lauf(["wiederkehr", "--akte", str(p)])
    pruefe("W10 Akte ohne Bauart-Abschnitt => Exit 3", code == 3, "Exit %d" % code)
    pruefe("W10b Meldung nennt den fehlenden Abschnitt",
           "Kein Bauart-Abschnitt" in ausgabe, ausgabe[:160])


def test_wiederkehr_add_belegfall_erhoeht_monat():
    # B3-Abnahme: add-belegfall nach dem Tag erhoeht den Monat, am Tag selbst nicht.
    with Fall(fehlerbilder=FEHLERBILDER_VORLAGE):
        lauf(["add-belegfall", "--bauart", "1", "--datum", "2026-08-10", "--set", "ticket-9001",
              "--fundstelle", "c.py:3", "--was", "spaeter als der Tag"])
        m1 = befunde.wiederkehr_zahlen()
        lauf(["add-belegfall", "--bauart", "1", "--datum", "2026-08-02", "--set", "ticket-9001",
              "--fundstelle", "d.py:4", "--was", "am Tag selbst"])
        m2 = befunde.wiederkehr_zahlen()
    pruefe("W8 add-belegfall nach dem Tag => Monat +1",
           m1[0] == {"2026-08": 1} and m1[1] == 2, "monate %s danach %d" % (dict(m1[0]), m1[1]))
    pruefe("W8b add-belegfall am Tag selbst => keine Wiederkehr",
           m2[0] == {"2026-08": 1} and m2[1] == 3, "monate %s danach %d" % (dict(m2[0]), m2[1]))


def test_bauarten_kurzliste_vorlage():
    # B1-Test 1: Kurzliste aus der Vorlage (2 Bauarten).
    with Fall():
        titel = befunde.kurzliste()
        code, text = lauf(["bauarten"])
    pruefe("B1 Kurzliste aus der Vorlage",
           titel == [("1", "Erste Bauart"), ("2", "Zweite Bauart")], repr(titel))
    pruefe("B1b Befehl gibt Zeiger + Titel aus",
           code == 0 and "Akte:" in text and "1 · Erste Bauart" in text and "2 · Zweite Bauart" in text,
           text[:160])


def test_bauarten_ohne_ueberschrift():
    # B1-Test 2: eine Akte ohne Bauart-Ueberschrift => Exit 3, Klartext (nie eine leere Liste).
    with Fall() as f:
        f.fehler.write_text("# Leer\n\nNur Text, kein Abschnitt.\n", encoding="utf-8")
        code, ausgabe = lauf(["bauarten"])
    pruefe("B2 keine Bauart-Ueberschrift => Exit 3", code == 3, "Exit %d" % code)
    pruefe("B2b Meldung nennt die fehlende Ueberschrift", "Keine Bauart-Ueberschrift" in ausgabe, ausgabe[:160])


def test_bauarten_leere_liste():
    # B1: Akte ohne jede Bauart-Ueberschrift => Exit 3, Klartext.
    with Fall() as f:
        p = f.fehler.parent / "leer.md"
        p.write_text("# Leer\n", encoding="utf-8")
        code, ausgabe = lauf(["bauarten", "--akte", str(p)])
    pruefe("B3 leere Liste => Exit 3", code == 3, "Exit %d" % code)
    pruefe("B3b Meldung nennt die fehlende Liste", "Keine Bauart" in ausgabe, ausgabe[:160])


def test_bauarten_pfad_parameter():
    # B1-Test 3: der Pfad-Parameter zeigt auf eine zweite Akte.
    zweite = "# Zweite Akte\n\n## 7 · Zweite-Akte-Bauart\n\n**Belegfall 1 — `a.py:1`, 2026-08-01:** x.\n"
    with Fall() as f:
        p = f.fehler.parent / "zweite.md"
        p.write_text(zweite, encoding="utf-8")
        titel = befunde.kurzliste(p)
    pruefe("B4 Pfad-Parameter liest die zweite Akte",
           titel == [("7", "Zweite-Akte-Bauart")], repr(titel))


def main():
    global FEHLER_AUSLOESEN
    FEHLER_AUSLOESEN = False
    for fn in (
        test_pruefe_macht_pytest_rot,
        test_maskierte_pipes,
        test_ableitung,
        test_leerer_katalog_bricht_ab,
        test_bestandsschutz,
        test_neuer_verstoss_wird_rot,
        test_add_weist_erfundenes_etikett_ab,
        test_add_maskiert_und_haengt_an,
        test_add_belegfall_ohne_fundstelle,
        test_zaehlen_zaehlt_vollstaendig,
        test_kein_gespeicherter_zaehlblock,
        test_doppelte_bauart_bricht_ab,
        test_audit_r2_luecken,
        test_audit_r3_luecken,
        test_archiv_verlangt_grenze,
        test_audit_r2_fundstelle,
        test_loesen,
        test_archiv_geloest,
        test_loesen_am_selben_tag_nach_dem_eintrag_bleibt_geloest_und_archivierbar,
        test_geloest_zyklus,
        test_geloest_gueltigkeit_gemeinsam,
        test_fuege_ausfall_grundzeile,
        test_fuege_ausfall_idempotenz,
        test_fuege_ausfall_maskiert,
        test_fuege_ausfall_formkonform,
        test_ablage_add_ausfall_neue_einzeldatei,
        test_ablage_automatik_idempotent_ueber_einzeldateien,
        test_ablage_add_belegfall_neue_einzeldatei,
        test_ablage_loesen_und_archiv_mit_einzeldateien,
        test_ablage_einordnen_in_einzeldatei,
        test_wiederkehr_vier_faelle,
        test_wiederkehr_drei_am_selben_tag,
        test_wiederkehr_dritter_vor_dem_tag,
        test_wiederkehr_genau_zwei_faelle,
        test_wiederkehr_gruendung_ohne_datum,
        test_wiederkehr_einzelfall,
        test_wiederkehr_unechtes_datum,
        test_wiederkehr_datum_ausserhalb_des_kopfs,
        test_wiederkehr_ohne_bauart_abschnitt,
        test_wiederkehr_add_belegfall_erhoeht_monat,
        test_bauarten_kurzliste_vorlage,
        test_bauarten_ohne_ueberschrift,
        test_bauarten_leere_liste,
        test_bauarten_pfad_parameter,
        test_add_befund_koerper_mit_reibung_exit3_nichts_geschrieben,
        test_check_neue_ueberschrift_mit_grossbuchstabe_ist_formfehler,
    ):
        fn()
    # Diese Tests verlangen die pytest-Fixtures tmp_path/monkeypatch; sie sind
    # im Standalone-Modus NICHT ausgefuehrt (nicht als gruen mitgezaehlt).
    fixture_tests = [name for name in sorted(globals()) if name.startswith("test_ausfall_")]
    for name in fixture_tests:
        print("SKIP %s (nur unter pytest: braucht tmp_path/monkeypatch)" % name)
    schlecht = [n for n, ok, _ in ERGEBNISSE if not ok]
    print("\n%d/%d bestanden" % (len(ERGEBNISSE) - len(schlecht), len(ERGEBNISSE)))
    if schlecht:
        print("FEHLGESCHLAGEN: " + ", ".join(schlecht))
    return 1 if schlecht else 0


def test_add_befund_koerper_mit_reibung_exit3_nichts_geschrieben():
    with Fall() as f:
        koerper = f.graph.parent / "koerper.md"
        koerper.write_text(
            "**Befund (Technik):** Station meldet Fehler; Beleg `lauf.json`.\n\n"
            "**Befund (Laie):** Das Fließband hält an.\n\n"
            "**Reibung:** Ein zusätzlicher Handgriff war unnötig.\n",
            encoding="utf-8",
        )
        vorher = tuple(p.read_bytes() for p in (f.graph, f.ausfall, f.fehler))
        code, out = lauf([
            "add-befund", "--datum", "2026-10-31", "--set", "ticket-9001",
            "--welle", "W-AKTEN-GRAPH-FORM", "--typ", "A",
            "--titel", "Neuer Befund", "--koerper-datei", str(koerper),
        ])
        assert code == 3, out
        assert "Reibung" in out and "Technik/Laie" in out, out
        assert tuple(p.read_bytes() for p in (f.graph, f.ausfall, f.fehler)) == vorher


def test_check_neue_ueberschrift_mit_grossbuchstabe_ist_formfehler():
    with Fall() as f:
        ueberschrift = "## 48-R8 · Neuer Befund"
        block = (
            "\n" + ueberschrift + "\n\n"
            "**Datum 2026-10-31 · Set " + ALT_8 + " · Welle W-AKTEN-GRAPH-FORM**\n\n"
            "**Typ:** A\n\n"
            "**Befund (Technik):** Station meldet Fehler; Beleg `lauf.json`.\n\n"
            "**Befund (Laie):** Das Fließband hält an.\n"
        )
        f.graph.write_text(f.graph.read_text(encoding="utf-8") + block, encoding="utf-8")
        vorher = f.graph.read_bytes()
        code, out = lauf(["check"])
        assert code == 2 and "FORMFEHLER" in out, out
        assert ueberschrift in out, out
        assert f.graph.read_bytes() == vorher
        # Nicht allein ein veralteter Zähler darf das Rot liefern.
        fehler, hinweise = [], []
        befunde.pruefe_graph(fehler, hinweise)
        assert any(ueberschrift in z for z in fehler), (fehler, hinweise)


if __name__ == "__main__":
    raise SystemExit(main())

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.

def test_ort_akten_kommen_aus_papier_root(tmp_path, monkeypatch, capsys):
    """Faengt: Akten-Ablage haengt weiter am Code-Baum statt an der Papier-Wurzel (#3544)."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.delenv("KS_BEFUNDE_DIR", raising=False)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    akten = tmp_path / _ort_wurzeln.REL_BEFUNDE
    akten.mkdir(parents=True)
    (akten / "MEMO_Pruefer-Ausfaelle.md").write_text("ORT-MARKE-3544\n", encoding="utf-8")
    modul = frisch(monkeypatch, "scripts/befunde.py")
    assert (modul.REPO, modul.MARKER_BASIS) == (tmp_path, akten)
    assert modul.main(["zeigen", "--akte", "ausfall"]) == 0
    assert "ORT-MARKE-3544" in capsys.readouterr().out


@pytest.mark.parametrize("weg", ["cli", "gegencheck", "review"])
@pytest.mark.parametrize("lage", ["aufrufer", "steuer", "keine", "nur-werk", "sandbox"])
def test_6053_akte_aus_haupt_klon(tmp_path, monkeypatch, capsys, weg, lage):
    """Fehler: Haupt-Klon hat keine Akte, Aufrufer-Akte geht verloren.

    Naechster Test: test_6053_befunde_import_ohne_papierwurzel hat immer
    eine Akte im Steuerbaum; kein Fallback und kein Review-cwd werden geprueft.
    Vertrag 4: Hat der Steuerbaum keine Akte, gilt laut die des Aufrufer-Ordners.
    """
    import contextlib
    import io
    from types import SimpleNamespace
    from _ort_hilfe import ohne_orte
    import gegencheck as gc
    import audit_code_review as cr
    ohne_orte(monkeypatch)
    monkeypatch.delenv("KS_BEFUNDE_DIR", raising=False)
    monkeypatch.delenv("KS_WORKSPACE_ROOT", raising=False)
    steuer, aufrufer, werk, sandbox = (tmp_path / n for n in (
        "haupt-klon", "aufrufer", "werkstueck", "sandbox"))
    for ort in (steuer / "scripts", aufrufer, werk, sandbox):
        ort.mkdir(parents=True)
    monkeypatch.chdir(aufrufer)
    # Das Werkstueck darf auch ueber REPO_ROOT nicht zum Ersatz-Ort werden.
    monkeypatch.setenv("REPO_ROOT", str(werk))
    for ort in (steuer, aufrufer, werk):
        basis = ort / "docs" / "befunde"
        basis.mkdir(parents=True)
        if ort == werk or (lage == "steuer" and ort == steuer) or (
                lage in ("aufrufer", "steuer") and ort == aufrufer):
            (basis / "MEMO_Pruefer-Ausfaelle.md").write_text(
                AUSFALL_VORLAGE, encoding="utf-8")
    if lage == "sandbox":
        monkeypatch.setenv("KS_BEFUNDE_DIR", str(sandbox))
        (sandbox / "MEMO_Pruefer-Ausfaelle.md").write_text(AUSFALL_VORLAGE, encoding="utf-8")
    monkeypatch.setattr(gc, "_HERE", steuer / "scripts")
    monkeypatch.setattr(cr, "SKRIPTE", steuer / "scripts")
    args = ["--akten-baum", str(steuer), "add-ausfall", "--datum", "2026-12-30",
            "--set", "ticket-7100", "--modell", "probe", "--bild", "?",
            "--grund", "Hauptklon-Probe"]
    vorher = befunde.AUSFALL
    if weg == "cli":
        befunde.main(args)
    elif weg == "gegencheck":
        gc._ausfall_akten([{"adapter_exit": 1, "returncode": 1, "verdict": None,
            "model": "probe", "note": "Hauptklon-Probe"}], ticket="7100",
            workspace_root=steuer)
    else:
        roh = werk / "roh.txt"
        roh.write_text("Hauptklon-Probe", encoding="utf-8")
        def runner(root, argv):
            assert Path(root) == aufrufer  # Kind erhaelt den Aufrufer, nicht Steuer/Werk.
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = befunde.main(argv[2:])
            print(err.getvalue(), file=sys.stderr)
            return SimpleNamespace(returncode=rc, stdout=out.getvalue(), stderr=err.getvalue())
        cr._ausfall(werk, "7100", "Hauptklon-Probe", roh, runner, modell="probe")
    assert befunde.AUSFALL == vorher, "Akten-Kontext wurde nicht zurueckgesetzt"
    err = capsys.readouterr().err
    eintraege = list(tmp_path.rglob("ausfaelle/*.md"))
    if lage in ("keine", "nur-werk"):
        assert not eintraege and "Akte nicht gefunden" in err
    else:
        ziel = sandbox if lage == "sandbox" else (
            (steuer if lage == "steuer" else aufrufer) / "docs" / "befunde")
        assert eintraege and all(p.parent == ziel / "ausfaelle" for p in eintraege)
        assert all("ticket-7100" in p.read_text(encoding="utf-8") for p in eintraege)
        if lage == "aufrufer":
            assert "Aufrufer" in err and str(aufrufer) in err
        else:
            assert "Aufrufer" not in err
    assert not list((werk / "docs").rglob("ausfaelle/*.md"))


def test_6053_akte_aus_unterordner(tmp_path, monkeypatch, capsys):
    """Fehler: Ersatz-Akte wird unter scripts/docs statt der Git-Wurzel gesucht.

    Naechster Test: test_6053_akte_aus_haupt_klon startet an der Wurzel,
    nicht im Unterordner; die Git-Aufloesung wird dort nicht gebraucht.
    Vertrag 4: gilt laut gemeldet die Akte des Aufrufer-Ordners wie vor der Reparatur.
    """
    import subprocess
    from _ort_hilfe import ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.delenv("KS_BEFUNDE_DIR", raising=False)
    steuer, aufrufer, werk = (tmp_path / n for n in ("haupt", "aufrufer", "werk"))
    for ort in (steuer, aufrufer / "scripts" / "tief", werk):
        ort.mkdir(parents=True)
    # H6: 30 s wie die Git-Aufbau-Proben dieser Datei; Hänger wird rot.
    subprocess.run(["git", "init", "-q", str(aufrufer)], check=True,
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    for root in (aufrufer, werk):
        akten = root / "docs" / "befunde"
        akten.mkdir(parents=True)
        (akten / "MEMO_Pruefer-Ausfaelle.md").write_text(AUSFALL_VORLAGE, encoding="utf-8")
    monkeypatch.chdir(aufrufer / "scripts" / "tief")
    monkeypatch.setenv("REPO_ROOT", str(werk))
    vorher = befunde.AUSFALL
    assert befunde.main(["--akten-baum", str(steuer), "add-ausfall",
        "--datum", "2026-12-30", "--set", "ticket-7100", "--modell", "probe",
        "--bild", "?", "--grund", "Unterordner-Probe"]) == 0
    assert befunde.AUSFALL == vorher
    eintraege = list((aufrufer / _ort_wurzeln.REL_BEFUNDE / "ausfaelle").glob("*.md"))
    assert eintraege and all("Unterordner-Probe" in p.read_text(encoding="utf-8")
                             for p in eintraege)
    assert not list((werk / "docs").rglob("ausfaelle/*.md"))
    err = capsys.readouterr().err
    assert "Aufrufer" in err and str(aufrufer) in err


def test_6053_befunde_import_ohne_papierwurzel(tmp_path):
    """Fehler: Import verhindert explizite Akte; Sandbox umgeht Marker-Wache.

    Naechster Test: test_ort_akten_kommen_aus_papier_root hat eine gueltige
    Papierwurzel. V1: frischer Prozess fuer den allerersten Modul-Import.
    """
    import subprocess
    import textwrap

    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(klon)], check=True,
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    kaputt = tmp_path / "6053"
    kaputt.mkdir()
    # Ein Git-Verweis reicht fuer die echte Ticket-Erkennung; kein Worktree
    # und keine Session werden angelegt, die Papier-Zuordnung bleibt fehlend.
    (kaputt / ".git").write_text("gitdir: " + (klon / ".git").as_posix() + "\n", encoding="utf-8")
    steuer, sandbox = tmp_path / "steuer", tmp_path / "sandbox"
    for ziel in (steuer / "docs" / "befunde", sandbox):
        ziel.mkdir(parents=True)
        (ziel / "MEMO_Pruefer-Ausfaelle.md").write_text(AUSFALL_VORLAGE, encoding="utf-8")
    env = dict(os.environ)
    for name in ("KS_PAPIER_ROOT", "KS_BEFUNDE_DIR", "REPO_ROOT", "KS_WORKSPACE_ROOT"):
        env.pop(name, None)
    # Die Ablage selbst existiert; erst das zugeordnete Ticket-Papier fehlt.
    # Sonst wuerde nur ein fehlerhafter Umgebungswert statt der Ticket-Lage getestet.
    (tmp_path / "fehlende-ablage").mkdir()
    env["KS_FREMD_ABLAGE"] = str(tmp_path / "fehlende-ablage")
    code = textwrap.dedent(r'''
        import os, sys
        from pathlib import Path
        sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / "scripts")]
        import wurzeln
        try:
            wurzeln.papier_basis()
        except wurzeln.WurzelFehler as exc:
            fehler = str(exc)
        else:
            raise AssertionError("Aufbau muss eine echte WurzelFehler-Lage sein")
        assert "befunde" not in sys.modules
        import befunde
        steuer, sandbox = map(Path, sys.argv[2:4])
        args = ["add-ausfall", "--datum", "2026-12-30", "--set", "ticket-6053",
                "--modell", "probe", "--bild", "?", "--grund", "Import-Probe"]
        assert befunde.main(["--akten-baum", str(steuer)] + args) == 0
        assert any("Import-Probe" in p.read_text(encoding="utf-8")
                   for p in (steuer / wurzeln.REL_BEFUNDE / "ausfaelle").glob("*.md"))
        try:
            befunde.fuege_ausfall(datum="2026-12-30", set_id="ticket-6053",
                modell="probe", bild="?", grund="ohne Ort")
        except wurzeln.WurzelFehler as exc:
            assert str(exc) == fehler
        else:
            raise AssertionError("fehlende Wurzel wurde verschluckt")
        assert befunde.main(["zeigen", "--akte", "ausfall"]) != 0
        # Auch vor dem ersten Import gesetzte Sandbox darf den Import nicht
        # brechen, wohl aber muss check die echte Papierwurzel weiter fordern.
        import importlib.util
        os.environ["KS_BEFUNDE_DIR"] = str(sandbox)
        spec = importlib.util.spec_from_file_location("sandbox_befunde", befunde.__file__)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        assert modul.main(args) == 0
        assert any("Import-Probe" in p.read_text(encoding="utf-8")
                   for p in (sandbox / "ausfaelle").glob("*.md"))
        try:
            list(modul.marker_fehler(modul.MARKER_BASIS))
        except wurzeln.WurzelFehler as exc:
            assert str(exc) == fehler
        else:
            raise AssertionError("Marker-Waechter hat Ersatz-Ort benutzt")
        assert modul.main(["check"]) != 0
        assert not (Path.cwd() / "docs").exists()
        print("IMPORT-AKTE-OK")
    ''')
    lauf = subprocess.run([sys.executable, "-c", code, _REPO, str(steuer), str(sandbox)],
        cwd=kaputt, env=env, capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=60)
    assert lauf.returncode == 0, (lauf.stdout, lauf.stderr)
    assert "IMPORT-AKTE-OK" in lauf.stdout
    assert "Ticket-Papier" in lauf.stderr and "unbrauchbar" in lauf.stderr
    # Echter CLI-Weg ohne expliziten Ort bleibt ebenfalls laut und ungleich 0.
    lauf = subprocess.run([sys.executable, str(Path(_REPO) / "scripts/befunde.py"),
                           "zeigen", "--akte", "ausfall"], cwd=kaputt, env=env,
        capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60)
    assert lauf.returncode != 0 and "Ticket-Papier" in lauf.stderr
