"""Tests scripts/pruef_stufe.py (SYS-PRUEF-MASS-01, W1, Ticket #2594).

Kein Netz: die eine gh-Naht `halte_tafel._gh` wird durch eine Attrappe ersetzt; jeder Schreib-Aufruf
landet in `Welt.aufrufe`, damit "kein Schreiben" pruefbar ist.

Abgenommene Beispiele, soweit sie diesen Bau-Schritt (Werkzeug) betreffen:
  Beispiel 5 - eine Absenkung ohne Hans' Wort wird beim Lesen nicht angenommen (test_lesen_verwirft_*).
  Beispiel 3 (Hochstufung bei Loeschungs-Tor im Graph) gehoert zum folgenden Verdrahtungs-Bau.
"""
import importlib.util
import json
import re
from pathlib import Path

import pytest
from _gh_kommentar_seiten import seiten_gh  # #5423: alte Ticket-Daten als REST-Seiten.

WURZEL = Path(__file__).resolve().parents[1]
SKRIPTE = WURZEL / "scripts"
TICKET = "2594"
HANS = "herabgesetzt von Hans"


@pytest.mark.parametrize("klasse,werte", [
    ("Ziel", (True, True, True)), ("Nicht-rückholbar", (True, True, True)),
    ("Pflichtfrage", (True, True, True)), ("Kern", (True, True, True)),
    ("Schaden", (False, True, True)), ("Rand", (False, False, True)),
    ("Lücke", (False, False, False)),
])
def test_w3_klassen_schwelle(klasse, werte):
    ps = _modul()
    assert tuple(ps.bindet(klasse, stufe) for stufe in ps.STUFEN) == werte
    assert ps.bindet(klasse, None) == werte[-1]
    assert ps.KLASSEN_SCHWELLE[klasse] == dict(zip(ps.STUFEN, werte))


@pytest.mark.parametrize("text,klasse", [(None, "Kern"), ("", "Kern"),
    ("unbekannt", "Kern"), (" kern ", "Kern"), ("NICHT-RUECKHOLBAR", "Nicht-rückholbar"),
    ("luecke", "Lücke"), ("LÜCKE", "Lücke"), ("rAnD", "Rand")])
def test_w3_normalisieren(text, klasse):
    assert _modul().klasse_normalisieren(text) == klasse


def test_w3_pruefer_zahl():
    assert _modul().PRUEFER_ZAHL == {"leicht": 1, "mittel": 2, "schwer": 2}


def _modul():
    spec = importlib.util.spec_from_file_location("pruef_stufe_test", SKRIPTE / "pruef_stufe.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class Welt:
    def __init__(self, ps):
        self.ps = ps
        self.tickets = {TICKET: {"body": "", "comments": []}}
        self.aufrufe = []
        self.lese_fehler = {}          # nr -> Grund fuer "issue view"
        self.schreib_fehler = None     # Grund fuer jeden schreibenden Aufruf
        self.uhr = 0

    def _zeit(self):
        self.uhr += 1
        return "2026-11-19T10:00:%02dZ" % self.uhr

    def kommentar(self, text):
        """Kommentar von aussen einsetzen (aeltere Zeit als alles Folgende)."""
        self.tickets[TICKET]["comments"].append({"body": text, "createdAt": self._zeit()})

    def gh(self, args, zeit, eingabe=None):
        self.aufrufe.append((list(args), eingabe))
        if args[:2] == ["issue", "view"]:
            nr = args[2]
            if nr in self.lese_fehler:
                return None, self.lese_fehler[nr]
            return json.dumps(self.tickets[nr]), None
        if self.schreib_fehler:
            return None, self.schreib_fehler
        if args[:2] == ["issue", "comment"]:
            self.tickets[args[2]]["comments"].append({"body": eingabe, "createdAt": self._zeit()})
            return "https://github.com/x/y/issues/%s#issuecomment-1" % args[2], None
        return "", None

    def schreibend(self):
        return [a for a, _ in self.aufrufe if a[:2] == ["issue", "comment"]]

    def lauf(self, capsys, *argv):
        rc = self.ps.main(list(argv))
        o = capsys.readouterr()
        return rc, o.out, o.err


@pytest.fixture
def welt(monkeypatch):
    ps = _modul()
    w = Welt(ps)
    monkeypatch.setattr(ps.ht, "_gh", seiten_gh(w.gh))  # #5423
    return w


# --- Tabelle -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rueckholbar,reichweite,erwartet", [
    (True, "kaum", "leicht"),
    (True, "initiative", "mittel"),
    (True, "uebergreifend", "schwer"),
    (False, "kaum", "schwer"),
])
def test_tabelle_alle_vier_zeilen(welt, rueckholbar, reichweite, erwartet):
    assert welt.ps.einstufen(rueckholbar, reichweite) == erwartet


def test_tabelle_unbekannte_reichweite_ist_fehler(welt):
    with pytest.raises(ValueError):
        welt.ps.einstufen(True, "weltweit")


# --- Untergrenze ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pfad", ["regeln/x.md", "AGENTS.md", "scripts/hooks/a.py",
                                  "docs/rules/a.md", ".claude/settings.json",
                                  ".claude/skills/x/SKILL.md", ".opencode/agent/x.md"])
def test_untergrenze_regel_pfad_ist_schwer(welt, pfad):
    stufe, treffer = welt.ps.untergrenze([pfad])
    assert stufe == "schwer"
    assert treffer == [pfad]


@pytest.mark.parametrize("pfad", ["scripts/foo.py", "tests/test_pruef_stufe.py", "plan/notiz.md"])
def test_untergrenze_kein_regel_pfad_ist_leicht(welt, pfad):
    stufe, treffer = welt.ps.untergrenze([pfad])
    assert (stufe, treffer) == ("leicht", [])


@pytest.mark.parametrize("pfad", ["opencode.json", "./opencode.json", "scripts/../opencode.json",
                                  ".\\opencode.json"])
def test_untergrenze_werkzeug_einstellung_ist_schwer(welt, pfad):
    """Werkzeug-Einstellung: `opencode.json` ist Untergrenze `schwer` (Uebergabe #2595 Punkt 2)."""
    stufe, treffer = welt.ps.untergrenze([pfad])
    assert stufe == "schwer"
    assert treffer == [pfad]


def test_untergrenze_werkzeug_einstellung_nur_exakter_pfad(welt):
    """Gleiche Regel wie REGEL_PFADE: kein Ordner-Praefix - `sub/opencode.json` ist nicht der Treffer."""
    assert welt.ps.untergrenze(["sub/opencode.json"]) == ("leicht", [])


def test_untergrenze_absoluter_pfad_im_repo_wird_relativ(welt):
    stufe, _ = welt.ps.untergrenze([str(WURZEL / "regeln" / "x.md")])
    assert stufe == "schwer"


def test_untergrenze_liste_nicht_lesbar_ist_fail_closed(welt, monkeypatch):
    monkeypatch.setattr(welt.ps, "regel_pfade", lambda *a, **k: (None, "Datei kaputt"))
    with pytest.raises(welt.ps.RegelPfadeNichtLesbar):
        welt.ps.untergrenze(["scripts/foo.py"])


def test_regel_pfade_aus_der_graph_datei_gelesen(welt):
    liste, grund = welt.ps.regel_pfade()
    assert grund is None
    assert "AGENTS.md" in liste and "regeln/" in liste and "scripts/hooks/" in liste


# --- Pfad-Normalisierung vor dem Regel-Abgleich (Audit W1-E3) ---------------------------------------------

@pytest.mark.parametrize("pfad", ["scripts/../AGENTS.md",   # gemessener Audit-Fall
                                  "./regeln/x.md",
                                  "scripts\\hooks\\a.py",
                                  "regeln//x.md",
                                  "regeln/./x.md",
                                  "docs/rules/../rules/a.md",
                                  "regeln/"])
def test_untergrenze_loest_pfad_vor_dem_abgleich_auf(welt, pfad):
    """`..`, `.`, doppelte Trenner und Backslashes duerfen den Regel-Treffer nicht umgehen."""
    stufe, treffer = welt.ps.untergrenze([pfad])
    assert stufe == "schwer"
    assert treffer == [pfad]


@pytest.mark.parametrize("pfad", ["scripts/./foo.py", "regeln/../scripts/foo.py", "scripts//foo.py"])
def test_untergrenze_aufgeloester_pfad_bleibt_leicht_wenn_kein_regel_pfad(welt, pfad):
    assert welt.ps.untergrenze([pfad]) == ("leicht", [])


@pytest.mark.parametrize("pfad", ["../AGENTS.md", "..", "C:/ausserhalb/AGENTS.md", "../../x.py"])
def test_untergrenze_pfad_aus_dem_repo_ist_laut_und_nie_leicht(welt, capsys, pfad):
    """Ein Pfad, der aus dem Repo herausfuehrt, kann eine Regeldatei sein: streng Treffer + Meldung."""
    stufe, treffer = welt.ps.untergrenze([pfad])
    assert stufe == "schwer"
    assert treffer == [pfad]
    assert "fuehrt aus dem Repo heraus" in capsys.readouterr().err


def test_vorschlagen_normalisiert_den_dateipfad(welt, capsys):
    """Gemessen: `vorschlagen --datei scripts/../AGENTS.md` ergab `leicht` statt `schwer`."""
    rc, out, _ = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                           "--datei", "scripts/../AGENTS.md")
    assert rc == 0
    assert "Stufe: schwer" in out
    assert "Regel-Pfad getroffen: scripts/../AGENTS.md" in out


# --- vorschlagen ------------------------------------------------------------------------------------------

def test_vorschlagen_schreibt_nichts(welt, capsys):
    rc, out, err = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                             "--datei", "regeln/x.md")
    assert rc == 0
    assert "Stufe: schwer" in out
    assert "Reichweite: kaum" in out
    assert welt.aufrufe == []
    assert err == ""


def test_vorschlagen_json(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "initiative",
                           "--datei", "scripts/foo.py", "--json")
    assert rc == 0
    daten = json.loads(out)
    assert daten["tabelle"] == "mittel"
    assert daten["untergrenze"] == "leicht"
    assert daten["stufe"] == "mittel"
    assert daten["treffer"] == []
    assert daten["dateien"] == ["scripts/foo.py"]
    assert welt.aufrufe == []


def test_vorschlagen_werkzeug_einstellung_im_grund(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                           "--datei", "opencode.json")
    assert rc == 0
    assert "Stufe: schwer" in out
    assert "opencode.json" in out


def test_vorschlagen_regel_pfade_nicht_lesbar_exit2(welt, capsys, monkeypatch):
    monkeypatch.setattr(welt.ps, "regel_pfade", lambda *a, **k: (None, "Graph-Datei fehlt"))
    rc, _, err = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum")
    assert rc == 2
    assert "Graph-Datei fehlt" in err


def test_vorschlagen_dateien_aus_block(welt, capsys, tmp_path):
    plan = tmp_path / "Auftrag.md"
    plan.write_text("# Auftrag\n\n<!-- reno:dateien -->\n- regeln/x.md\n- `scripts/foo.py`\n"
                    "<!-- /reno:dateien -->\n", encoding="utf-8")
    rc, out, _ = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                           "--dateien-aus", str(plan))
    assert rc == 0
    assert "Stufe: schwer" in out and "regeln/x.md" in out


def test_vorschlagen_ohne_dateien_block_ist_laut_aber_leicht(welt, capsys, tmp_path):
    plan = tmp_path / "Auftrag.md"
    plan.write_text("# Auftrag ohne Block\n", encoding="utf-8")
    rc, out, err = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                             "--dateien-aus", str(plan))
    assert rc == 0
    assert "Stufe: leicht" in out
    assert "keinen Block" in err


def test_vorschlagen_datei_nicht_lesbar_exit2(welt, capsys, tmp_path):
    rc, _, err = welt.lauf(capsys, "vorschlagen", "--rueckholbar", "ja", "--reichweite", "kaum",
                           "--dateien-aus", str(tmp_path / "gibtsnicht.md"))
    assert rc == 2
    assert "nicht lesbar" in err


# --- W6: Aufwand als Hinweis; Stufe und Schreibfreiheit bleiben unveraendert -------------------------------
# Gefangene Fehler: fehlendes --anlass, falsche/harte Hinweise, Anlass beeinflusst Stufe/JSON.
# Naechste Bestandstests: test_vorschlagen_schreibt_nichts / test_vorschlagen_json;
# beide kennen keinen Anlass und sichern daher dessen Ausgabe und Invarianz nicht.

_W6_ANLAESSE = ("ziel-karte", "initiative", "neue-faehigkeit", "reparatur")
_W6_BASIS = ("vorschlagen", "--rueckholbar", "ja", "--reichweite", "initiative")


def test_w6_vorschlagen_initiative_zeigt_hinweis_mit_zweck_stufe_unveraendert(welt, capsys):
    rc_alt, alt, err_alt = welt.lauf(capsys, *_W6_BASIS)
    rc, out, err = welt.lauf(capsys, *_W6_BASIS, "--anlass", "initiative")
    assert rc_alt == rc == 0
    assert err_alt == err == ""
    assert out.splitlines()[:2] == alt.splitlines()
    assert len(out.splitlines()) == 3
    assert out.splitlines()[2].startswith("Hinweis: ")
    for wort in ("Blick nach außen", "Alternativen", "damit", "Untergrenze", "Recherche"):
        assert wort in out.splitlines()[2]
    assert welt.aufrufe == []


def test_w6_vorschlagen_ziel_karte_hat_denselben_hinweis_wie_initiative(welt, capsys):
    rc_a, a, err_a = welt.lauf(capsys, *_W6_BASIS, "--anlass", "initiative")
    rc_b, b, err_b = welt.lauf(capsys, *_W6_BASIS, "--anlass", "ziel-karte")
    assert rc_a == rc_b == 0
    assert err_a == err_b == ""
    assert a == b
    assert "Hinweis: " in a


def test_w6_vorschlagen_neue_faehigkeit_nennt_fremdloesung(welt, capsys):
    rc, out, err = welt.lauf(capsys, *_W6_BASIS, "--anlass", "neue-faehigkeit")
    assert rc == 0 and err == ""
    hinweis = out.splitlines()[2]
    assert hinweis.startswith("Hinweis: ")
    assert "WFB-FVE-01" in hinweis and "Fremdlösungs-Nachweis" in hinweis
    assert "auslässt" not in hinweis


def test_w6_vorschlagen_reparatur_keine_hinweis_zeile(welt, capsys):
    rc, out, err = welt.lauf(capsys, *_W6_BASIS, "--anlass", "reparatur")
    assert rc == 0 and err == ""
    assert "Hinweis:" not in out
    assert len(out.splitlines()) == 2


def test_w6_vorschlagen_ohne_anlass_ausgabe_unveraendert(welt, capsys):
    rc, out, err = welt.lauf(capsys, *_W6_BASIS)
    assert rc == 0 and err == ""
    zeilen = out.splitlines()
    assert len(zeilen) == 2
    assert zeilen[0].startswith("Stufe: ") and zeilen[1].startswith("Grund: ")
    assert welt.aufrufe == []


@pytest.mark.parametrize("anlass", _W6_ANLAESSE)
@pytest.mark.parametrize("pfad", ["regeln/x.md", "scripts/foo.py"])
@pytest.mark.parametrize("reichweite", ["kaum", "initiative"])
def test_w6_vorschlagen_hinweis_aendert_die_stufe_nie(welt, capsys, anlass, pfad, reichweite):
    basis = ("vorschlagen", "--rueckholbar", "ja", "--reichweite", reichweite, "--datei", pfad)
    rc_alt, alt, err_alt = welt.lauf(capsys, *basis)
    rc, out, err = welt.lauf(capsys, *basis, "--anlass", anlass)
    assert rc_alt == rc == 0
    assert err_alt == err == ""
    assert out.splitlines()[:2] == alt.splitlines()
    assert welt.aufrufe == []


@pytest.mark.parametrize("anlass", [None, *_W6_ANLAESSE])
def test_w6_vorschlagen_json_hat_schluessel_hinweis(welt, capsys, anlass):
    basis = (*_W6_BASIS, "--datei", "scripts/foo.py", "--json")
    rc_alt, alt, err_alt = welt.lauf(capsys, *basis)
    zusatz = () if anlass is None else ("--anlass", anlass)
    rc, out, err = welt.lauf(capsys, *basis, *zusatz)
    assert rc_alt == rc == 0 and err_alt == err == ""
    daten, vorher = json.loads(out), json.loads(alt)
    schluessel = {"stufe", "grund", "tabelle", "untergrenze", "treffer", "dateien"}
    assert set(daten) == schluessel | {"hinweis"}
    assert {k: daten[k] for k in schluessel} == {k: vorher[k] for k in schluessel}
    if anlass in (None, "reparatur"):
        assert daten["hinweis"] is None
    else:
        assert isinstance(daten["hinweis"], str) and daten["hinweis"]
        assert daten["hinweis"] == welt.ps.hinweis_fuer(anlass)
    assert welt.aufrufe == []


def test_w6_vorschlagen_unbekannter_anlass_blockiert_nie(welt, capsys):
    rc_alt, alt, err_alt = welt.lauf(capsys, *_W6_BASIS)
    rc, out, err = welt.lauf(capsys, *_W6_BASIS, "--anlass", "quatsch")
    assert rc_alt == rc == 0 and err_alt == ""
    assert out == alt and "Hinweis:" not in out
    assert len(err.splitlines()) == 1 and "quatsch" in err
    for anlass in _W6_ANLAESSE:
        assert anlass in err
    assert welt.ps.hinweis_fuer("quatsch") is None
    assert welt.aufrufe == []


def test_w6_hinweis_texte_ohne_harte_woerter_mit_zweck_und_untergrenze(welt):
    for anlass in ("initiative", "neue-faehigkeit"):
        text = welt.ps.hinweis_fuer(anlass)
        assert not re.search(r"\b(muss|nie|Pflicht|zwingend)\b", text, re.IGNORECASE)
        for wort in ("damit", "Untergrenze", "keine Obergrenze", "Recherche"):
            assert wort in text
    assert welt.ps.hinweis_fuer(None) is None


def test_w6_anlaesse_und_hinweise_decken_sich(welt):
    assert welt.ps.ANLAESSE == _W6_ANLAESSE
    assert set(welt.ps.ANLAESSE) == set(welt.ps.HINWEISE)
    assert all(v is None or isinstance(v, str) for v in welt.ps.HINWEISE.values())
    assert welt.ps.HINWEISE["reparatur"] is None


# --- setzen -----------------------------------------------------------------------------------------------

def test_setzen_hoch_erlaubt_erste_zeile_genau(welt, capsys, monkeypatch):
    # Neuer Vertrag W9.7, Plan-Gegencheck W9 R5 E4, keine Abschwaechung.
    monkeypatch.delenv('ORCA_AGENT_SESSION_ID', raising=False)
    welt.kommentar("Prüf-Stufe: leicht · Grund: Start")
    rc, out, _ = welt.lauf(capsys, "setzen", TICKET, "--stufe", "mittel", "--grund", "Loeschungs-Tor beruehrt")
    assert rc == 0
    assert len(welt.schreibend()) == 1
    _, eingabe = welt.aufrufe[-1]
    assert eingabe == "Prüf-Stufe: mittel · Grund: Loeschungs-Tor beruehrt"
    assert "geschrieben: mittel" in out


def test_setzen_mit_kennung_sendet_marke_vormerkung_markenfrei(welt, capsys, monkeypatch, tmp_path):
    import absender_vormerkung as av
    from herzschlag import marke_abtrennen

    monkeypatch.setenv(av.SESSION_ENV, 'test-pruef-stufe')
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    rc, _, _ = welt.lauf(capsys, 'setzen', TICKET, '--stufe', 'mittel', '--grund', 'Test')
    assert rc == 0
    _, text = welt.aufrufe[-1]
    rest, sitzung = marke_abtrennen(text)
    assert rest == 'Prüf-Stufe: mittel · Grund: Test'
    assert sitzung == 'test-pruef-stufe'
    assert text == rest + '\n\n<!-- ks-sitzung test-pruef-stufe -->'
    # W10.3: Marke unveraendert, Merkzettel abgeschafft.
    assert not list(tmp_path.rglob('absender.json'))


def test_setzen_ohne_bestehende_stufe_erlaubt(welt, capsys):
    rc, _, _ = welt.lauf(capsys, "setzen", TICKET, "--stufe", "leicht", "--grund", "nur dieses Ticket")
    assert rc == 0
    assert len(welt.schreibend()) == 1


def test_setzen_runter_abweisung_ohne_schreiben(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "leicht", "--grund", "schneller")
    assert rc == 2
    assert welt.schreibend() == []
    assert "herunter nur als Hans' Handgriff" in err
    assert "Nichts geschrieben." in err


def test_setzen_gleich_stufe_ist_keine_absenkung(welt, capsys):
    """GLEICHE Stufe ist erlaubt (keine Absenkung); danach bleibt NIEDRIGER Exit 2 ohne Schreiben."""
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    rc, out, _ = welt.lauf(capsys, "setzen", TICKET, "--stufe", "mittel", "--grund",
                           "gleich hoch bestaetigt")
    assert rc == 0
    assert len(welt.schreibend()) == 1
    assert "geschrieben: mittel" in out
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "leicht", "--grund", "schneller")
    assert rc == 2
    assert len(welt.schreibend()) == 1          # keine zweite Zeile
    assert "herunter nur als Hans' Handgriff" in err


def test_setzen_unter_untergrenze_werkzeug_einstellung_abweisung(welt, capsys):
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "leicht", "--grund", "nur dies",
                           "--datei", "opencode.json")
    assert rc == 2
    assert welt.schreibend() == []
    assert "opencode.json" in err


def test_setzen_unter_untergrenze_abweisung_ohne_schreiben(welt, capsys):
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "leicht", "--grund", "Regel beruehrt",
                           "--datei", "regeln/x.md")
    assert rc == 2
    assert welt.schreibend() == []
    assert "herunter nur als Hans' Handgriff" in err


def test_setzen_hoch_ueber_untergrenze_erlaubt(welt, capsys):
    rc, _, _ = welt.lauf(capsys, "setzen", TICKET, "--stufe", "schwer", "--grund", "Regel beruehrt",
                         "--datei", "regeln/x.md")
    assert rc == 0
    assert len(welt.schreibend()) == 1


def test_setzen_grund_formwidrig_ohne_schreiben(welt, capsys):
    rc, _, _ = welt.lauf(capsys, "setzen", TICKET, "--stufe", "schwer")   # ohne --grund
    assert rc == 2
    for grund in ("   ", "...", "x · %s" % HANS):
        rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "schwer", "--grund", grund)
        assert rc == 2
        assert "Grund" in err
    assert welt.schreibend() == []


def test_setzen_ticket_nicht_lesbar_exit2(welt, capsys):
    welt.lese_fehler[TICKET] = "gh endete mit Exit 1"
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "schwer", "--grund", "x")
    assert rc == 2
    assert "nicht lesbar" in err
    assert welt.schreibend() == []


def test_setzen_gh_schreibfehler_exit2(welt, capsys):
    welt.schreib_fehler = "gh endete mit Exit 1"
    rc, _, err = welt.lauf(capsys, "setzen", TICKET, "--stufe", "schwer", "--grund", "x")
    assert rc == 2
    assert "nicht geschrieben" in err


# --- herabsetzen ------------------------------------------------------------------------------------------

def test_herabsetzen_ohne_grund_exit2_ohne_schreiben(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    rc, _, _ = welt.lauf(capsys, "herabsetzen", TICKET, "--stufe", "leicht")
    assert rc == 2
    assert welt.schreibend() == []


def test_herabsetzen_mit_grund_schreibt_zusatz(welt, capsys, monkeypatch):
    # Neuer Vertrag W9.7, Plan-Gegencheck W9 R5 E4, keine Abschwaechung.
    monkeypatch.delenv('ORCA_AGENT_SESSION_ID', raising=False)
    welt.kommentar("Prüf-Stufe: schwer · Grund: Start")
    rc, out, _ = welt.lauf(capsys, "herabsetzen", TICKET, "--stufe", "leicht", "--grund", "nur eine Datei")
    assert rc == 0
    assert len(welt.schreibend()) == 1
    _, eingabe = welt.aufrufe[-1]
    assert eingabe == "Prüf-Stufe: leicht · Grund: nur eine Datei · %s" % HANS
    assert "herabgesetzt: leicht" in out


def test_herabsetzen_nicht_niedriger_exit2(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    for stufe in ("mittel", "schwer"):
        rc, _, err = welt.lauf(capsys, "herabsetzen", TICKET, "--stufe", stufe, "--grund", "x")
        assert rc == 2
        assert "nicht niedriger" in err
    assert welt.schreibend() == []


def test_herabsetzen_ohne_bestehende_stufe_exit2(welt, capsys):
    rc, _, err = welt.lauf(capsys, "herabsetzen", TICKET, "--stufe", "leicht", "--grund", "x")
    assert rc == 2
    assert "keine Pruef-Stufe" in err
    assert welt.schreibend() == []


# --- Lesen ------------------------------------------------------------------------------------------------

def test_lesen_verwirft_absenkung_ohne_zusatz(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    welt.kommentar("Prüf-Stufe: leicht · Grund: Set hat sich selbst abgesenkt")
    rc, out, err = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 0
    assert "Pruef-Stufe mittel" in out                       # die Absenkung gilt nicht
    assert "NICHT ANGENOMMEN" in out
    assert "nicht angenommen" in err


def test_lesen_nimmt_hans_absenkung_an(welt, capsys):
    welt.kommentar("Prüf-Stufe: schwer · Grund: Start")
    welt.kommentar("Prüf-Stufe: leicht · Grund: Hans' Wort · %s" % HANS)
    rc, out, err = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 0
    assert "Pruef-Stufe leicht" in out
    assert "herabgesetzt: ja" in out
    assert "NICHT ANGENOMMEN" not in out
    assert err == ""


def test_lesen_hochstufen_ohne_zusatz_gilt(welt, capsys):
    welt.kommentar("Prüf-Stufe: leicht · Grund: Start")
    welt.kommentar("Prüf-Stufe: schwer · Grund: Loeschungs-Tor")
    rc, out, _ = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 0
    assert "Pruef-Stufe schwer" in out


def test_lesen_formwidrige_zeile_wird_gemeldet(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel")          # ohne · Grund:
    rc, out, err = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 0
    assert "keine Pruef-Stufe gesetzt" in out
    assert "ignoriert" in err


def test_zeigen_ohne_stufe_exit0(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 0
    assert "keine Pruef-Stufe gesetzt" in out


def test_zeigen_json(welt, capsys):
    welt.kommentar("Prüf-Stufe: mittel · Grund: Start")
    welt.kommentar("Prüf-Stufe: leicht · Grund: ohne Hans")
    rc, out, _ = welt.lauf(capsys, "zeigen", TICKET, "--json")
    assert rc == 0
    daten = json.loads(out)
    assert daten["stufe"] == "mittel"
    assert [e["stufe"] for e in daten["verlauf"]] == ["mittel", "leicht"]
    assert [e["angenommen"] for e in daten["verlauf"]] == [True, False]


def test_zeigen_ticket_nicht_lesbar_exit2(welt, capsys):
    welt.lese_fehler[TICKET] = "gh nicht startbar"
    rc, _, err = welt.lauf(capsys, "zeigen", TICKET)
    assert rc == 2
    assert "gh nicht startbar" in err


# --- Suche: kein Halt-Pfad liest die Stufe ----------------------------------------------------------------

def test_kein_halt_pfad_liest_die_stufe():
    """Feste Halte gelten in jeder Stufe gleich: weder die Tafel noch die Hooks kennen die Pruef-Stufe."""
    dateien = [SKRIPTE / "halte_tafel.py"] + sorted((SKRIPTE / "hooks").rglob("*"))
    gelesen = 0
    for pfad in dateien:
        if not pfad.is_file():
            continue
        if pfad.name == "deny_policy.json":
            continue        # Sperr-Eintrag gegen `herabsetzen` (W2): verbietet den Aufruf, liest die Stufe nie
        text = pfad.read_text(encoding="utf-8", errors="replace")
        gelesen += 1
        assert "pruef_stufe" not in text.lower(), "%s liest die Pruef-Stufe" % pfad
        assert "Prüf-Stufe" not in text, "%s liest die Pruef-Stufe" % pfad
    assert gelesen >= 2          # halte_tafel.py plus mindestens ein Hook: die Suche lief wirklich
