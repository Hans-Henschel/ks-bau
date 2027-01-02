"""#4802 W-FIX-9-B3-E1: Ein roter Schritt `gegencheck` behaelt seinen Grund.

Plan: _archive/vorhaben/BAUPLAN_SYS-FIXDIENST-01_W-FIX-9-B3.md
(Abschnitte "Beispiele zur Abnahme", "Technik", "Testliste und Testgrenzen").

Nur der Test-Schreiber, nicht der Bauer, aendert diese Datei; die Erwartungen
stammen woertlich aus den Beispielen 1 bis 9 des Plans.

Naechster vorhandener Test: tests/test_kontingent_agy_3839.py
(`test_praxis_lauf_marke_nicht_pruefbar`, Marke NICHT-PRUEFBAR/ROT mit der
gegencheck-Attrappe). Er prueft nur, DASS ein Rot entsteht, nie WAS in der
Zeile steht; nur diese Datei fangt fehlenden Exit-Namen, Pruefer-Urteil,
erste Fehlzeile, Auszug, Schwaerzung und Begrenzung.

Die Tests fahren `praxis_lauf()` bzw. `fuehre_schritt()` mit einem echten
Kindprozess, der den JSON-Bericht des Schritts druckt (Attrappe nach
scripts/gegencheck.py Z. 2994-3010, 5059, 5078). Kein Netz, kein echter Pruefer.
"""
import json
import re
import sys

import pytest

from scripts import praxis_lauf as pl

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Kindprozess belegt, dass Exit und stdout-Bericht des "
                         "gegencheck-Schritts zusammen zur Protokollzeile werden.",
    zustaendig="#4802")

_SHA = "a" * 40
_DAUER = r"\d+(?:\.\d+)?"
_KOPF = "  Auszug gegencheck (geschwärzt, je Prüfer das Ende, höchstens 500 Zeichen):"
_GLM = "opencode/commandcode/z-ai/glm-5.3-flash"
_DEEPSEEK = "pi/commandcode/deepseek/deepseek-v4.1-flash"
_OPENCODE_GO = "pi/opencode-go/glm-5.3-flash"
_ENTFALLEN = "[Auszug entfällt: Geheimnis-Muster erkannt]"


# --- Hilfen --------------------------------------------------------------------- #

def _pruefer(name, verdict, raw="", note="", adapter_exit=0, returncode=0, blockers=()):
    """Prüfer-Eintrag wie `findings[]` im echten Bericht (cli/model getrennt)."""
    cli, model = name.split("/", 1)
    return {"cli": cli, "model": model, "adapter_exit": adapter_exit,
            "returncode": returncode, "verdict": verdict, "blockers": list(blockers),
            "note": note, "raw_output": raw}


def _bericht(exit_verdict, *pruefer, **extra):
    inhalt = {"findings": list(pruefer), "exit_verdict": exit_verdict}
    inhalt.update(extra)
    return json.dumps(inhalt, indent=2)       # eingerückt, Anfang in Spalte 0


def _kind(stdout, stderr, exit_code, name="gegencheck"):
    """Echter Kindprozess: schreibt stdout/stderr (UTF-8) und endet mit `exit_code`."""
    code = ("import sys\n"
            f"sys.stdout.buffer.write({stdout.encode('utf-8')!r})\n"
            "sys.stdout.buffer.flush()\n"
            f"sys.stderr.buffer.write({stderr.encode('utf-8')!r})\n"
            "sys.stderr.buffer.flush()\n"
            f"raise SystemExit({exit_code})\n")
    return pl.Schritt(name, [sys.executable, "-c", code])


class _Lauf:
    def __init__(self, ergebnis, kommentare, befunde):
        self.ergebnis = ergebnis
        self.kommentare = kommentare
        self.befunde = befunde
        self.text = ergebnis.protokoll
        self.zeilen = ergebnis.protokoll.splitlines()


def _lauf(stdout, exit_code, stderr="", name="gegencheck"):
    kommentare, befunde = [], []
    ergebnis = pl.praxis_lauf(
        4802, [_kind(stdout, stderr, exit_code, name=name)], commit=_SHA, art="code",
        heute="2026-12-18", kommentar_fn=lambda *a: kommentare.append(a),
        befund_fn=lambda *a: befunde.append(a))
    return _Lauf(ergebnis, kommentare, befunde)


def _wege_einmal(lauf):
    """Rot: Kommentar und Befund-Weg bekommen genau einmal genau den Protokolltext."""
    assert not lauf.ergebnis.gruen
    assert lauf.kommentare == [(4802, lauf.text)]
    assert lauf.befunde == [(4802, lauf.text)]


def _passt(zeile, vorlage):
    """Wörtliche Gleichheit; nur `<dauer>` steht für die gemessene Zeit."""
    teile = [re.escape(t) for t in vorlage.split("<dauer>")]
    assert re.fullmatch(_DAUER.join(teile), zeile), f"{zeile!r} != {vorlage!r}"


def _gesamtdauer(zeile):
    assert re.fullmatch(rf"Gesamtdauer: {_DAUER} s", zeile), zeile


# --- Beispiel 1 ------------------------------------------------------------------ #

def test_nogo_grund_nennt_pruefer_exit_name_und_auszug():
    """Gefangener Fehler: ein roter gegencheck-Schritt schreibt nur "ROT: exit 2",
    ohne Pruefer-Urteil, Exit-Name, Fehlzeile und Auszug (Bsp. 1, Form t4609)."""
    bericht = _bericht(
        "NO-GO",
        _pruefer(_GLM, "GO", raw="VERDIKT: GO"),
        _pruefer(_DEEPSEEK, "NO-GO", raw="Das ist kein prüfbarer Plan.\nVERDIKT: NO-GO"))
    lauf = _lauf(bericht, 2)
    assert len(lauf.zeilen) == 5, lauf.text
    _passt(lauf.zeilen[1],
           f"- gegencheck · exit 2 · <dauer> s · ROT: exit 2 (NO-GO) · {_GLM} GO; "
           f"{_DEEPSEEK} NO-GO · erste Fehlzeile: Das ist kein prüfbarer Plan.")
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == f"  | {_DEEPSEEK} NO-GO: Das ist kein prüfbarer Plan. VERDIKT: NO-GO"
    _gesamtdauer(lauf.zeilen[4])
    assert _GLM not in lauf.zeilen[3]                  # der GO-Prüfer hat keine Auszug-Zeile
    _wege_einmal(lauf)                                 # Lauf bleibt rot, Befund genau einmal


# --- Beispiel 2 ------------------------------------------------------------------ #

def test_lauf_fehler_grund_mit_fehlzeile_und_kontingent_gegenprobe():
    """Gefangener Fehler: Prüfer-Ausfall (LAUF-FEHLER) ohne Grund im Protokoll; die
    S1-1-Hinweiszeile wird nie zur Fehlzeile (Bsp. 2, Form t4632). Gegenprobe:
    Kontingent bleibt NICHT-PRUEFBAR ohne Auszug und ohne Befund."""
    ausfall = _pruefer(
        _OPENCODE_GO, None, adapter_exit=1, returncode=None,
        note="HINWEIS (S1-1): Lauf arbeitet in x\n"
             "FEHLER: Verbindung zum Anbieter getrennt (ECONNRESET)")
    gut = _pruefer(_GLM, "GO", raw="VERDIKT: GO")
    lauf = _lauf(_bericht("LAUF-FEHLER", ausfall, gut), 1)
    assert len(lauf.zeilen) == 5, lauf.text
    _passt(lauf.zeilen[1],
           f"- gegencheck · exit 1 · <dauer> s · ROT: exit 1 (LAUF-FEHLER) · "
           f"{_OPENCODE_GO} LAUF-FEHLER; {_GLM} GO · "
           "erste Fehlzeile: FEHLER: Verbindung zum Anbieter getrennt (ECONNRESET)")
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == (f"  | {_OPENCODE_GO} LAUF-FEHLER: "
                              "FEHLER: Verbindung zum Anbieter getrennt (ECONNRESET)")
    assert "S1-1" not in lauf.text                     # Hinweiszeile fehlt
    _gesamtdauer(lauf.zeilen[4])
    _wege_einmal(lauf)

    # Gegenprobe: Kontingent. #5871 E2: das Urteil faellt an den Befunden — nur ein
    # BELEGTER Ausfall ohne Ja ist "nicht pruefbar" (der Verbindungsfehler oben
    # bliebe trotz Feld rot, GO plus belegter Ausfall waere gruen).
    leer = dict(ausfall, note="", abbruch_grund="pi_assistant_error",
                strukturierter_fehler_art="provider",
                strukturierter_fehler_text="402: Your OpenCode Go limit is used up")
    kont = _lauf(_bericht("LAUF-FEHLER", leer, nicht_pruefbar="kontingent"), 1)
    assert len(kont.zeilen) == 3, kont.text
    assert kont.zeilen[0] == f"PRAXIS-LAUF NICHT-PRUEFBAR commit={_SHA} datum=2026-12-18 art=code"
    _passt(kont.zeilen[1], "- gegencheck · exit 1 · <dauer> s · nicht pruefbar: Kontingent"
           " · Konto leer: opencode-go (frei unbekannt)"
           " · neuer Versuch: Freigabezeit unbekannt")
    _gesamtdauer(kont.zeilen[2])
    assert kont.ergebnis.nicht_pruefbar
    assert pl.marke_lesen(kont.text)["nicht_pruefbar"] is True
    assert kont.befunde == []                          # kein Befund
    assert kont.kommentare == [(4802, kont.text)]


# --- Beispiel 3 ------------------------------------------------------------------ #

def test_unparsbar_grund_mit_rohtext_ende():
    """Gefangener Fehler: unlesbares Urteil (Exit 4) ohne Note und Rohtext-Ende im
    Protokoll (Bsp. 3, Form t4606); auch ueber `fuehre_schritt()`."""
    note = "kein Verdikt im Output -> manuell pruefen (nie falsch-GO)"
    bericht = _bericht(
        "UNPARSBAR",
        _pruefer(_DEEPSEEK, None, note=note, raw="Ich kann das nicht sicher beurteilen.\nVielleicht."))
    lauf = _lauf(bericht, 4)
    assert len(lauf.zeilen) == 5, lauf.text
    _passt(lauf.zeilen[1],
           f"- gegencheck · exit 4 · <dauer> s · ROT: exit 4 (UNPARSBAR) · "
           f"{_DEEPSEEK} UNPARSBAR · erste Fehlzeile: {note}")
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == (
        f"  | {_DEEPSEEK} UNPARSBAR: {note} · Rohtext-Ende: "
        "Ich kann das nicht sicher beurteilen. Vielleicht.")
    _gesamtdauer(lauf.zeilen[4])
    _wege_einmal(lauf)
    # Gleiche Aussage direkt am Schritt-Ergebnis.
    ergebnis = pl.fuehre_schritt(_kind(bericht + "\n", "", 4))
    assert not ergebnis.gruen and ergebnis.exit_code == 4
    assert ergebnis.grund == (f"exit 4 (UNPARSBAR) · {_DEEPSEEK} UNPARSBAR · "
                              f"erste Fehlzeile: {note}")


# --- Beispiel 4 ------------------------------------------------------------------ #

def test_ohne_bericht_stderr_auszug_und_unbekannter_exit():
    """Gefangener Fehler: Exit ohne lesbaren Bericht bleibt "ROT: exit 1" ohne
    stderr-Auszug; unbekannter Exit bekommt keinen Namen (Bsp. 4)."""
    lauf = _lauf("", 1, stderr="FEHLER: Prompt-Datei fehlt")
    assert len(lauf.zeilen) == 5, lauf.text
    _passt(lauf.zeilen[1],
           "- gegencheck · exit 1 · <dauer> s · ROT: exit 1 (LAUF-FEHLER) · "
           "kein lesbarer Bericht · erste Fehlzeile: FEHLER: Prompt-Datei fehlt")
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == "  | stderr: FEHLER: Prompt-Datei fehlt"
    _gesamtdauer(lauf.zeilen[4])
    _wege_einmal(lauf)

    unbekannt = _lauf("", 7, stderr="FEHLER: Prompt-Datei fehlt")
    assert len(unbekannt.zeilen) == 5, unbekannt.text
    _passt(unbekannt.zeilen[1],
           "- gegencheck · exit 7 · <dauer> s · ROT: exit 7 (unbekannt) · "
           "kein lesbarer Bericht · erste Fehlzeile: FEHLER: Prompt-Datei fehlt")
    _gesamtdauer(unbekannt.zeilen[4])
    _wege_einmal(unbekannt)


# --- Beispiel 5 ------------------------------------------------------------------ #

def test_geheimnis_geschwaerzt_und_secret_ohne_auszug():
    """Gefangener Fehler: ein Bearer-Wert aus dem Pruefer-Text landet in Kommentar und
    Akte; bei SECRET (Exit 3) steht kein Pruefer-Text im Protokoll (Bsp. 5)."""
    roh = "Das Muster ist unlesbar.\nAuthorization: Bearer abc123\nVERDIKT: NO-GO"
    lauf = _lauf(_bericht("NO-GO", _pruefer(_DEEPSEEK, "NO-GO", raw=roh)), 2)
    assert "abc123" not in lauf.text                   # Marke, Auszug, Befund
    assert all("abc123" not in t for _nr, t in lauf.befunde + lauf.kommentare)
    assert len(lauf.zeilen) == 5, lauf.text
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == (
        f"  | {_DEEPSEEK} NO-GO: Das Muster ist unlesbar. [geschwärzt] VERDIKT: NO-GO")
    _wege_einmal(lauf)

    secret = _lauf(_bericht("SECRET", _pruefer(_DEEPSEEK, None, raw="sk-geheim",
                                               adapter_exit=3, returncode=3)), 3)
    assert len(secret.zeilen) == 3, secret.text        # keine Auszug-Zeile
    _passt(secret.zeilen[1], "- gegencheck · exit 3 · <dauer> s · ROT: exit 3 (SECRET)")
    _gesamtdauer(secret.zeilen[2])
    assert "sk-geheim" not in secret.text
    assert all("sk-geheim" not in t for _nr, t in secret.befunde + secret.kommentare)
    _wege_einmal(secret)


# --- Beispiel 6 ------------------------------------------------------------------ #

def test_gruen_und_fremde_schritte_unveraendert():
    """Absicherung: Gruen bleibt wie heute; ein anderer Schritt bekommt weder Namen noch
    Auszug, auch wenn er einen gegencheck-foermigen Bericht druckt (Bsp. 6)."""
    gruen_bericht = _bericht("GO", _pruefer(_GLM, "GO", raw="VERDIKT: GO"))
    gruen = _lauf(gruen_bericht, 0)
    assert gruen.ergebnis.gruen
    assert len(gruen.zeilen) == 3, gruen.text
    _passt(gruen.zeilen[1], "- gegencheck · exit 0 · <dauer> s · gruen")
    assert gruen.befunde == []                         # kein Befund
    assert gruen.kommentare == [(4802, gruen.text)]

    nogo = _bericht("NO-GO", _pruefer(_DEEPSEEK, "NO-GO", raw="Nein.\nVERDIKT: NO-GO"))
    fremd = _lauf(nogo, 3, name="probe")
    assert len(fremd.zeilen) == 3, fremd.text          # ohne Auszug
    _passt(fremd.zeilen[1], "- probe · exit 3 · <dauer> s · ROT: exit 3")
    assert "NO-GO" not in fremd.text.split("Gesamtdauer")[0]   # ohne Namen
    _wege_einmal(fremd)


# --- Beispiel 7 ------------------------------------------------------------------ #

def test_auszug_und_fehlzeile_sind_begrenzt_und_einzeilig():
    """Gefangener Fehler: ein 2000-Zeichen-Rohtext blaeht Zeile 2 und Auszug auf
    (Bsp. 7): Auszug <= 500 x mit "(gekürzt, 2000 Zeichen)", Fehlzeile <= 160 mit "…",
    Zeile 2 einzeilig und <= 500 Zeichen nach "ROT: "."""
    lauf = _lauf(_bericht("NO-GO", _pruefer(_DEEPSEEK, "NO-GO", raw="x" * 2000)), 2)
    assert len(lauf.zeilen) == 5, lauf.text            # Zeile 2 ist einzeilig
    treffer = re.fullmatch(
        rf"- gegencheck · exit 2 · {_DAUER} s · ROT: (exit 2 \(NO-GO\) · "
        rf"{re.escape(_DEEPSEEK)} NO-GO · erste Fehlzeile: (.+))", lauf.zeilen[1])
    assert treffer, lauf.zeilen[1]
    assert len(treffer.group(1)) <= 500
    fehlzeile = treffer.group(2)
    assert len(fehlzeile) <= 160 and fehlzeile.endswith("…")
    assert fehlzeile[:-1] == "x" * (len(fehlzeile) - 1)
    assert lauf.zeilen[2] == _KOPF
    auszug = re.fullmatch(
        rf"  \| {re.escape(_DEEPSEEK)} NO-GO: (x{{1,500}}) ?\(gekürzt, 2000 Zeichen\)",
        lauf.zeilen[3])
    assert auszug, lauf.zeilen[3]
    _gesamtdauer(lauf.zeilen[4])
    _wege_einmal(lauf)


# --- Beispiel 8 ------------------------------------------------------------------ #

def test_befund_koerper_form_und_marke_bleibt_lesbar():
    """Gefangener Fehler: Pruefer-Rohtext mit `## `, `**Datum`, `**Typ:**` laesst die
    Befund-Annahme (`cmd_add_befund`) den Koerper ablehnen (Bsp. 8)."""
    roh = "## x\n**Datum Probe\n**Typ:** P"
    bericht = _bericht("NO-GO", _pruefer(_DEEPSEEK, "NO-GO", raw=roh))
    lauf = _lauf(bericht, 2)
    verboten = ("## ", "**Datum", "**Typ:**")
    for text in [lauf.text] + [t for _nr, t in lauf.befunde + lauf.kommentare]:
        for zeile in text.splitlines():
            assert not zeile.startswith(verboten), zeile
    assert pl.marke_lesen(lauf.text) == {
        "gruen": False, "commit": _SHA, "datum": "2026-12-18", "art": "code"}
    assert lauf.zeilen[3] == f"  | {_DEEPSEEK} NO-GO: ## x **Datum Probe **Typ:** P"
    _wege_einmal(lauf)
    # Gleiche Aussage am Schritt-Ergebnis (`fuehre_schritt`).
    ergebnis = pl.fuehre_schritt(_kind(bericht + "\n", "", 2))
    assert not ergebnis.gruen and "\n" not in ergebnis.grund
    assert ergebnis.auszug, "Auszug fehlt"
    for zeile in ergebnis.auszug:
        assert not zeile.startswith(verboten), zeile


# --- Beispiel 9 ------------------------------------------------------------------ #

def test_scan_erkennung_laesst_auszug_entfallen():
    """Gefangener Fehler: ein `ghp_`-Token, das `schwaerze()` durchlaesst, stuende im
    Kommentar und in der Akte (Bsp. 9); `secret_scan.scan_text()` laesst den Text
    dieses Pruefers entfallen. Gegenprobe: GO-Pruefer ohne Auszug-Zeile, nicht
    erkannter Text eines anderen Pruefers bleibt."""
    token = "ghp_" + "a" * 36
    roh = f"Das Muster ist unlesbar.\nZugang: {token}\nVERDIKT: NO-GO"
    lauf = _lauf(_bericht("NO-GO", _pruefer(_DEEPSEEK, "NO-GO", raw=roh)), 2)
    assert len(lauf.zeilen) == 5, lauf.text
    _passt(lauf.zeilen[1],
           f"- gegencheck · exit 2 · <dauer> s · ROT: exit 2 (NO-GO) · {_DEEPSEEK} NO-GO · "
           f"erste Fehlzeile: {_ENTFALLEN}")
    assert lauf.zeilen[2] == _KOPF
    assert lauf.zeilen[3] == f"  | {_DEEPSEEK} NO-GO: {_ENTFALLEN}"
    assert "ghp_" not in lauf.text
    assert all("ghp_" not in t for _nr, t in lauf.befunde + lauf.kommentare)
    _wege_einmal(lauf)

    # Gegenprobe: GO-Pruefer ohne Zeile; ein anderer, unauffaelliger Pruefer bleibt im Auszug.
    anderer = "pi/opencode-go/deepseek-v4.1-flash"
    gemischt = _lauf(_bericht(
        "NO-GO",
        _pruefer(_GLM, "GO", raw="VERDIKT: GO"),
        _pruefer(_DEEPSEEK, "NO-GO", raw=roh),
        _pruefer(anderer, "NO-GO", raw="Plan ist unklar.\nVERDIKT: NO-GO")), 2)
    assert len(gemischt.zeilen) == 6, gemischt.text
    assert gemischt.zeilen[2] == _KOPF
    assert gemischt.zeilen[3] == f"  | {_DEEPSEEK} NO-GO: {_ENTFALLEN}"
    assert gemischt.zeilen[4] == f"  | {anderer} NO-GO: Plan ist unklar. VERDIKT: NO-GO"
    assert _GLM not in "\n".join(gemischt.zeilen[2:5])
    assert "ghp_" not in gemischt.text
    _wege_einmal(gemischt)
