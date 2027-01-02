"""Tests board_abgleich.py (Ticket #970, Weg B): Soll-Spalte, Abweichungen, Paginierung, Setzen. Kein Netz."""
import json
import sys
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import board_abgleich as ba  # noqa: E402

# Der Abgleich ist durch die Testsperre (tests/conftest.py) ausgeschaltet; diese Tests holen ihn zurueck und
# arbeiten ausschliesslich mit der Attrappe `Gh` - nie mit dem echten gh.
pytestmark = pytest.mark.usefixtures("board_abgleich_frei")

OPTIONEN = {"Offen": "o1", "Läuft": "o2", "Wartet auf Hans": "o3", "Blockiert": "o4", "Fertig": "o5",
            "Geparkt": "o6"}


def _it(nr, marken=(), geschlossen=False, blockiert=False, ist=None):
    return {"item": "I%d" % nr, "nr": nr, "geschlossen": geschlossen, "blockiert": blockiert,
            "marken": list(marken), "ist": ist, "ist_id": OPTIONEN.get(ist)}


# --- soll_spalte: Vorrang -------------------------------------------------------------------------

@pytest.mark.parametrize("item,soll", [
    (_it(1), "Offen"),
    (_it(2, ["laeuft"]), "Läuft"),
    (_it(3, ["wartet-auf-hans"]), "Wartet auf Hans"),
    (_it(4, ["geparkt"]), "Geparkt"),
    (_it(5, blockiert=True), "Blockiert"),
    (_it(6, geschlossen=True), "Fertig"),
    (_it(753, ["laeuft", "wartet-auf-hans"]), "Wartet auf Hans"),                 # #753-Fall
    (_it(691, ["wartet-auf-hans", "geparkt"]), "Wartet auf Hans"),                # #691-Fall
    (_it(7, ["laeuft", "geparkt"]), "Läuft"),
    (_it(8, ["geparkt", "wartet-auf-hans", "laeuft"], blockiert=True), "Blockiert"),
    (_it(9, ["geparkt", "wartet-auf-hans", "laeuft"], blockiert=True, geschlossen=True), "Fertig"),
    (_it(10, ["weg:schlank", "grund:x"]), "Offen"),                               # fremde Marken zaehlen nicht
])
def test_soll_spalte_vorrang(item, soll):
    assert ba.soll_spalte(item) == soll


# --- abweichungen --------------------------------------------------------------------------------

def test_abweichungen_nennt_nur_noetige_aenderungen():
    items = [_it(1, ist="Offen"), _it(2, ["laeuft"], ist="Offen"), _it(3, ["laeuft"], ist="Läuft"),
             _it(4, geschlossen=True, ist="Läuft")]
    aend, fehlt = ba.abweichungen(items, OPTIONEN)
    assert fehlt == []
    assert [(a["nr"], a["von"], a["nach"], a["option_id"]) for a in aend] == [
        (2, "Offen", "Läuft", "o2"), (4, "Läuft", "Fertig", "o5")]


def test_geschlossener_blocker_blockiert_nicht():
    """Der Abgleich fragt `blockiert` nur aus offenen Blockern ab; ein Item ohne offenen Blocker bleibt Offen."""
    knoten = {"id": "I1", "isArchived": False, "fieldValueByName": {"name": "Offen", "optionId": "o1"},
              "content": {"__typename": "Issue", "number": 5, "state": "OPEN",
                          "labels": {"pageInfo": {"hasNextPage": False}, "nodes": []},
                          "blockedBy": {"pageInfo": {"hasNextPage": False},
                                        "nodes": [{"number": 4, "state": "CLOSED"}]}}}
    item, grund = ba._item_aus(knoten)
    assert grund is None and item["blockiert"] is False and ba.soll_spalte(item) == "Offen"
    knoten["content"]["blockedBy"]["nodes"].append({"number": 3, "state": "OPEN"})
    assert ba.soll_spalte(ba._item_aus(knoten)[0]) == "Blockiert"


def test_fehlende_option_ueberspringt_und_meldet_einmal():
    optionen = {k: v for k, v in OPTIONEN.items() if k != "Geparkt"}
    items = [_it(1, ["geparkt"], ist="Offen"), _it(2, ["geparkt"], ist="Offen"), _it(3, ["laeuft"], ist="Offen")]
    aend, fehlt = ba.abweichungen(items, optionen)
    assert fehlt == ["Geparkt"]                    # einmal, nicht je Item
    assert [a["nr"] for a in aend] == [3]          # die geparkten bleiben unberuehrt


# --- gh-Attrappe: Paginierung, Setzen, Ausfall --------------------------------------------------------

def _knoten(nr, marken=(), state="OPEN", ist="Offen", archiviert=False, typ="Issue"):
    inhalt = {"__typename": typ}
    if typ == "Issue":
        inhalt.update({"number": nr, "state": state,
                       "labels": {"pageInfo": {"hasNextPage": False}, "nodes": [{"name": m} for m in marken]},
                       "blockedBy": {"pageInfo": {"hasNextPage": False}, "nodes": []}})
    return {"id": "I%d" % nr, "isArchived": archiviert,
            "fieldValueByName": {"name": ist, "optionId": OPTIONEN[ist]} if ist else None, "content": inhalt}


class Gh:
    """Ersetzt die gh-Funktion: liefert Feld, Seiten und nimmt Mutationen an. `ausfall`: Item-IDs, deren
    Setzen mit SystemExit endet wie das echte `_gh`."""

    def __init__(self, seiten, optionen=None, ausfall=(), lese_fehler=None):
        self.seiten, self.optionen = seiten, OPTIONEN if optionen is None else optionen
        self.ausfall, self.lese_fehler = set(ausfall), lese_fehler
        self.aufrufe, self.gesetzt, self.cursor = [], [], []

    def __call__(self, *args):
        self.aufrufe.append(args)
        assert args[:3] == ("api", "graphql", "-f"), args
        werte = dict(a.split("=", 1) for a in args if "=" in a and not a.startswith("query="))
        abfrage = next(a for a in args if a.startswith("query="))
        if self.lese_fehler:
            sys.exit(self.lese_fehler)
        if "updateProjectV2ItemFieldValue" in abfrage:
            if werte["i"] in self.ausfall:
                sys.exit("ABBRUCH: `gh api` fehlgeschlagen: boom")
            self.gesetzt.append((werte["i"], werte["o"]))
            return json.dumps({"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": werte["i"]}}}})
        if "items(" in abfrage:
            self.cursor.append(werte.get("after"))
            seite = self.seiten[len(self.cursor) - 1]
            weiter = len(self.cursor) < len(self.seiten)
            return json.dumps({"data": {"organization": {"projectV2": {"items": {
                "pageInfo": {"hasNextPage": weiter, "endCursor": "c%d" % len(self.cursor) if weiter else None},
                "nodes": seite}}}}})
        return json.dumps({"data": {"organization": {"projectV2": {"id": "PRJ", "field": {
            "id": "FELD", "name": "Status", "options": [{"id": v, "name": k} for k, v in self.optionen.items()]}}}}})


def test_paginierung_liest_bis_zum_ende():
    seiten = [[_knoten(1, ["laeuft"])], [_knoten(2, ["geparkt"])], [_knoten(3, state="CLOSED")]]
    gh = Gh(seiten)
    erg = ba.abgleichen(gh, nur_zeigen=True)
    assert gh.cursor == [None, "c1", "c2"]               # drei Seiten, jede mit dem Cursor der vorigen
    assert erg.gelesen == 3
    assert sorted((a["nr"], a["nach"]) for a in erg.abweichungen) == [(1, "Läuft"), (2, "Geparkt"), (3, "Fertig")]


def test_archivierte_und_nicht_issues_werden_uebersprungen():
    seiten = [[_knoten(1, ["laeuft"], archiviert=True), _knoten(2, typ="PullRequest"), _knoten(3, ["laeuft"])]]
    erg = ba.abgleichen(Gh(seiten), nur_zeigen=True)
    assert erg.gelesen == 3
    assert [a["nr"] for a in erg.abweichungen] == [3]
    assert erg.uebersprungen == []


def test_unvollstaendige_marken_liste_wird_laut_uebersprungen():
    k = _knoten(1, ["laeuft"])
    k["content"]["labels"]["pageInfo"]["hasNextPage"] = True
    erg = ba.abgleichen(Gh([[k]]), nur_zeigen=True)
    assert erg.abweichungen == [] and erg.uebersprungen and erg.uebersprungen[0][0] == 1
    assert any("#1" in z for z in ba.meldungen(erg))


def test_nur_zeigen_setzt_nichts():
    gh = Gh([[_knoten(1, ["laeuft"]), _knoten(2, ["wartet-auf-hans"])]])
    erg = ba.abgleichen(gh, nur_zeigen=True)
    assert len(erg.abweichungen) == 2 and erg.gesetzt == 0 and erg.nur_gezeigt
    assert gh.gesetzt == []
    assert not any("updateProjectV2ItemFieldValue" in a for aufruf in gh.aufrufe for a in aufruf)


def test_setzen_je_abweichung_ein_aufruf():
    gh = Gh([[_knoten(1, ["laeuft"]), _knoten(2), _knoten(3, ["wartet-auf-hans"])]])
    erg = ba.abgleichen(gh)
    assert erg.gesetzt == 2 and erg.ok
    assert gh.gesetzt == [("I1", "o2"), ("I3", "o3")]


def test_item_ausfall_laeuft_weiter_und_wird_genannt():
    gh = Gh([[_knoten(1, ["laeuft"]), _knoten(2, ["laeuft"]), _knoten(3, ["laeuft"])]], ausfall={"I2"})
    erg = ba.abgleichen(gh)
    assert erg.gesetzt == 2 and not erg.ok
    assert [i for i, _ in gh.gesetzt] == ["I1", "I3"]
    assert erg.fehlgeschlagen[0][0] == 2 and "boom" in erg.fehlgeschlagen[0][1]
    assert any("#2" in z for z in ba.meldungen(erg))


def test_fehlende_option_im_ablauf_wird_gemeldet_und_nichts_geraten():
    optionen = {k: v for k, v in OPTIONEN.items() if k != "Geparkt"}
    gh = Gh([[_knoten(1, ["geparkt"]), _knoten(2, ["laeuft"])]], optionen=optionen)
    erg = ba.abgleichen(gh)
    assert gh.gesetzt == [("I2", "o2")]
    assert erg.fehlende_optionen == ["Geparkt"]
    assert any("'Geparkt' fehlt" in z for z in ba.meldungen(erg))


def test_lese_fehler_geht_an_den_aufrufer():
    with pytest.raises(SystemExit):
        ba.abgleichen(Gh([[]], lese_fehler="ABBRUCH: kein Netz"))


def test_ungueltige_antwort_ist_valueerror():
    with pytest.raises(ValueError):
        ba.abgleichen(lambda *a: "kein json")


# --- CLI ------------------------------------------------------------------------------------------

def _cli(monkeypatch, gh, argv):
    import ticket_sitzung
    monkeypatch.setattr(ticket_sitzung, "_gh", gh)
    return ba.main(argv)


def test_cli_nur_zeigen_setzt_nichts_exit_0(monkeypatch, capsys):
    gh = Gh([[_knoten(1, ["laeuft"])]])
    assert _cli(monkeypatch, gh, ["--nur-zeigen"]) == 0
    assert gh.gesetzt == []
    assert "#1: Offen -> Läuft" in capsys.readouterr().out


def test_cli_setzt_und_meldet_fehlschlag_mit_exit_1(monkeypatch, capsys):
    gh = Gh([[_knoten(1, ["laeuft"]), _knoten(2, ["laeuft"])]], ausfall={"I1"})
    assert _cli(monkeypatch, gh, []) == 1
    assert gh.gesetzt == [("I2", "o2")]
    assert "Gesetzt: 1, fehlgeschlagen: 1." in capsys.readouterr().out


def test_cli_exit_0_ohne_fehlschlag(monkeypatch):
    assert _cli(monkeypatch, Gh([[_knoten(1, ["laeuft"])]]), []) == 0


def test_cli_lesefehler_exit_1(monkeypatch, capsys):
    assert _cli(monkeypatch, Gh([[]], lese_fehler="ABBRUCH: kein Netz"), []) == 1
    assert "ABBRUCH: Board-Abgleich" in capsys.readouterr().err


# --- Antwortstruktur: jede Abweichung ist ein ValueError, nie AttributeError/KeyError (Audit #970) ---------

def _feld(options=None, **extra):
    feld = {"id": "FELD", "name": "Status", "options": options}
    feld.update(extra)
    return {"data": {"organization": {"projectV2": {"id": "PRJ", "field": feld}}}}


@pytest.mark.parametrize("antwort", [
    {"data": None},
    {"data": []},
    {"data": {"organization": None}},
    {"data": {"organization": {"projectV2": None}}},
    {"data": {"organization": []}},
    {"data": {"organization": {"projectV2": {"id": "P", "field": "kaputt"}}}},
    {"data": {"organization": {"projectV2": {"id": "P", "field": None}}}},
    _feld(options="kaputt"),
    _feld(options=["Offen"]),
    _feld(options=[{"id": "x"}]),                 # Feldoption ohne name
    _feld(options=[{"name": "Offen"}]),           # Feldoption ohne id
    [], "text", 5,
])
def test_feld_antwort_mit_falscher_struktur_ist_valueerror(antwort):
    with pytest.raises(ValueError):
        ba.abgleichen(lambda *a: json.dumps(antwort), nur_zeigen=True)


def _mit_seite(seite):
    feld = json.dumps(_feld([{"id": "o1", "name": "Offen"}]))

    def gh(*args):
        abfrage = next(a for a in args if a.startswith("query="))
        if "items(" in abfrage:
            return json.dumps(seite)
        return feld
    return gh


@pytest.mark.parametrize("seite", [
    {"data": None},
    {"data": {"organization": {"projectV2": {"items": None}}}},
    {"data": {"organization": {"projectV2": {"items": []}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": "x"}}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": ["x"]}}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": [{"id": "I", "content": []}]}}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": [
        {"id": "I", "content": {"__typename": "Issue", "number": 1, "state": "OPEN", "labels": [], "blockedBy": None}}]}}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": [
        {"id": "I", "content": {"__typename": "Issue", "number": 1, "state": "OPEN",
                                "labels": {"nodes": ["x"]}, "blockedBy": None}}]}}}}},
    {"data": {"organization": {"projectV2": {"items": {"nodes": [
        {"content": {"__typename": "Issue", "number": 1, "state": "OPEN"}}]}}}}},         # Item ohne id
    {"data": {"organization": {"projectV2": {"items": {"nodes": [], "pageInfo": []}}}}},
])
def test_items_antwort_mit_falscher_struktur_ist_valueerror(seite):
    with pytest.raises(ValueError):
        ba.abgleichen(_mit_seite(seite), nur_zeigen=True)


@pytest.mark.parametrize("antwort", ["{}", "kein json", '{"data": null}', '{"data": {}}',
                                     '{"data": {"updateProjectV2ItemFieldValue": null}}',
                                     '{"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": null}}}',
                                     '{"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "ANDERES"}}}}'])
def test_mutations_antwort_mit_falscher_struktur_ist_fehlschlag_ohne_abbruch(antwort):
    gh = Gh([[_knoten(1, ["laeuft"]), _knoten(2, ["laeuft"])]])
    echt = gh.__call__

    def mit_schlechter_mutation(*args):
        if any("updateProjectV2ItemFieldValue" in a for a in args):
            return antwort
        return echt(*args)

    erg = ba.abgleichen(mit_schlechter_mutation)
    assert erg.gesetzt == 0 and len(erg.fehlgeschlagen) == 2 and not erg.ok


def test_leere_felder_bleiben_gueltig():
    """Ein Item ohne Marken, ohne Blocker und ohne Feldwert (alles null) ist normal, kein Strukturfehler."""
    k = {"id": "I1", "isArchived": False, "fieldValueByName": None,
         "content": {"__typename": "Issue", "number": 1, "state": "OPEN", "labels": None, "blockedBy": None}}
    erg = ba.abgleichen(_mit_seite({"data": {"organization": {"projectV2": {"items": {
        "nodes": [k], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}), nur_zeigen=True)
    assert erg.gelesen == 1 and [a["nach"] for a in erg.abweichungen] == ["Offen"]   # kein Wert: Soll Offen


# --- Testsperre -----------------------------------------------------------------------------------

def test_sperre_verhindert_jeden_gh_aufruf(monkeypatch):
    monkeypatch.setenv(ba.SPERR_VARIABLE, "1")
    aufrufe = []
    with pytest.raises(ValueError, match="gesperrt"):
        ba.abgleichen(lambda *a: aufrufe.append(a), nur_zeigen=False)
    assert aufrufe == []


def test_sperre_gilt_auch_im_unterprozess():
    """Die Umgebung wird vererbt: ein Unterprozess, der den Abgleich startet, ruft gh nie."""
    import os
    import subprocess
    code = "; ".join([
        "import sys",
        "sys.path.insert(0, %r)" % str(SKRIPTE),
        "import ticket_sitzung as ts",
        "aufrufe = []",
        "ts._gh = lambda *a: aufrufe.append(a) or ''",
        "ts._board_abgleich()",
        "sys.exit(len(aufrufe))",
    ])
    env = dict(os.environ, **{ba.SPERR_VARIABLE: "1"})
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stdout + p.stderr           # Exit-Code = Zahl der gh-Aufrufe
    assert "gesperrt" in p.stderr and "WARNUNG" in p.stderr


def test_ohne_sperre_laeuft_der_abgleich(monkeypatch):
    monkeypatch.delenv(ba.SPERR_VARIABLE, raising=False)
    assert ba.abgleichen(Gh([[_knoten(1, ["laeuft"])]]), nur_zeigen=True).gelesen == 1


def test_frei_fixture_setzt_gh_host_und_token():
    """Auch mit freigegebener Sperre darf ein echter gh-Aufruf (auch im Unterprozess) GitHub nie erreichen."""
    import os
    assert os.environ.get("GH_HOST") == "blocked.invalid"
    assert os.environ.get("GH_TOKEN") == "gesperrt-im-test"
