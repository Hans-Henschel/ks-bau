"""Bau-Tests W-FIX-7 (Ticket #4783) fuer scripts/fixdienst_zaehlen.py.

Die Tests lenken nur die Akten-Pfade von `befunde` um (wie `Fall` in
tests/test_befunde.py) und ersetzen `gh` durch eine Attrappe. Das Modul wird
erst in der Fixture importiert, damit ohne Modul jeder Test rot ist.
"""

import hashlib
import importlib
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


def _stand():
    return {"origin_main": "abc1234567", "kopf": "def7654321"}


def _guter_block(kennung, geloest=False, extra=""):
    """Graph-Block mit gueltigem Gelöst-Marker (Umlaut im Marker)."""
    text = (
        f"## {kennung} · Testfund\n\n"
        "**Datum 2026-12-16 · Set ticket-4378 · Welle #4378**\n\n"
        "**Typ:** A\n\n"
    )
    if geloest:
        text += (
            f"> **Gel\u00f6st {kennung}** \u2014 2026-12-17 · "
            "commit `abc1234567` · Behoben.\n\n"
        )
    return text + extra


def _ausfall_text(rows=()):
    kopf = (
        "# MEMO - Test\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund |\n"
        "|---|---|---|---|---|\n"
    )
    return kopf + "".join(rows)


def _schreibe(welt, name, text):
    welt.pfade[name].write_text(text, encoding="utf-8")


def _einzel(welt, art, name, text):
    (welt.ordner[art] / name).write_text(text, encoding="utf-8")


def _gh_fake(fz, issues=None, kommentare=None, kommentar_antwort=None,
             issue_antwort=None, fehler=None):
    issues = [] if issues is None else list(issues)
    if kommentar_antwort is None:
        bodies = [] if kommentare is None else list(kommentare)
        kommentar_antwort = [[{"id": i, "body": b}
                              for i, b in enumerate(bodies, start=1)]]
    aufrufe = []

    def gh(*args):
        aufrufe.append(tuple(args))
        if args[0] == "issue":
            if fehler == "issue":
                raise fz.ZaehlFehler("gh issue list fehlgeschlagen")
            if issue_antwort is not None:
                return issue_antwort
            return json.dumps(issues)
        if args[0] == "api":
            if fehler == "api":
                raise fz.ZaehlFehler("gh api fehlgeschlagen")
            if isinstance(kommentar_antwort, str):
                return kommentar_antwort
            return json.dumps(kommentar_antwort)
        raise AssertionError(f"Unerwarteter gh-Aufruf: {args!r}")

    gh.aufrufe = aufrufe
    return gh


def _lauf(welt, capsys, argv=None, gh=None, **kwargs):
    args = ["--json"] if argv is None else list(argv)
    stand = kwargs.pop("stand", _stand)
    capsys.readouterr()
    code = welt.fz.main(args, gh=gh, stand=stand, **kwargs)
    aus = capsys.readouterr()
    return code, aus


def _bericht(welt, capsys, gh, argv=None, **kwargs):
    code, aus = _lauf(welt, capsys, argv=argv, gh=gh, **kwargs)
    assert code == 0, aus.err
    return json.loads(aus.out)


def _hash_baum(wurzel):
    ergebnis = {}
    for pfad in sorted(p for p in Path(wurzel).rglob("*") if p.is_file()):
        ergebnis[str(pfad.relative_to(wurzel))] = hashlib.sha256(
            pfad.read_bytes()).hexdigest()
    return ergebnis


@pytest.fixture
def welt(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(repo))
    monkeypatch.syspath_prepend(str(repo / "scripts"))
    befunde = importlib.import_module("befunde")
    basis = tmp_path / "befunde"
    basis.mkdir()
    namen = {
        "AUSFALL": "MEMO_Pruefer-Ausfaelle.md",
        "AUSFALL_ARCHIV": "ARCHIV_Pruefer-Ausfaelle.md",
        "GRAPH": "MEMO_Graph-Betriebsbefunde.md",
        "TICKETWEG": "MEMO_Ticketweg-Befunde.md",
        "FREMDREPO": "MEMO_Fremdrepo-Befunde.md",
        "FEHLERBILDER": "MEMO_Bau-Fehlerbilder.md",
    }
    pfade = {name: basis / datei for name, datei in namen.items()}
    for name, pfad in pfade.items():
        monkeypatch.setattr(befunde, name, pfad)
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    ordner = {}
    for art in ("graph", "ticketweg", "fremdrepo", "ausfaelle", "fehlerbilder"):
        ordner[art] = basis / art
        ordner[art].mkdir()
    pfade["AUSFALL"].write_text(_ausfall_text(), encoding="utf-8")
    for name in ("GRAPH", "TICKETWEG", "FREMDREPO", "FEHLERBILDER"):
        pfade[name].write_text("# MEMO\n", encoding="utf-8")
    monkeypatch.setenv("KS_PRUEFER_ROTATION", str(tmp_path / "buch.json"))
    fz = importlib.import_module("fixdienst_zaehlen")
    return SimpleNamespace(tmp_path=tmp_path, basis=basis, pfade=pfade,
                           ordner=ordner, befunde=befunde, fz=fz)


# --- T01 bis T22 -----------------------------------------------------------


def test_triage_abzug_je_akte(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("178-t4378")
              + _guter_block("179-t4378") + _guter_block("180-t4378"))
    _schreibe(welt, "TICKETWEG", "# MEMO\n\n" + _guter_block("200-t4400"))
    gh = _gh_fake(welt.fz, kommentare=[
        "Triage 178-t4378, 200-t4400: sofort",
    ])
    b = _bericht(welt, capsys, gh)
    g = b["akten"]["graph"]
    assert (g["gesamt"], g["geloest"], g["offen"], g["abgezogen"],
            g["unsortiert"]) == (3, 0, 3, 1, 2)
    assert g["unsortiert_kennungen"] == ["179-t4378", "180-t4378"]
    t = b["akten"]["ticketweg"]
    assert (t["abgezogen"], t["unsortiert"],
            t["unsortiert_kennungen"]) == (1, 0, [])
    assert b["akten"]["fremdrepo"]["gesamt"] == 0
    assert b["triage"]["abgezogen"] == ["178-t4378", "200-t4400"]
    assert b["triage"]["ohne_treffer"] == []
    assert b["triage"]["ungueltig"] == []


def test_triage_ungueltige_zeilen_ziehen_nichts_ab(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + "".join(
        _guter_block(k) for k in (
            "181-t4378", "182-t4378", "183-t4378", "184-t4378", "185-t4378")))
    gh = _gh_fake(welt.fz, kommentare=[
        "Triage 181-t4378: verwerfen",
        "Triage 182-t4378: bald",
        "> Triage 183-t4378: sofort",
        "Triage 184-t4378: verwerfen (von selbst erledigt) - erledigt",
        "Triage 185-t4378: verwerfen (Aufwand)",
    ])
    b = _bericht(welt, capsys, gh)
    g = b["akten"]["graph"]
    assert g["unsortiert"] == 3
    assert g["unsortiert_kennungen"] == [
        "181-t4378", "182-t4378", "183-t4378"]
    assert b["triage"]["abgezogen"] == ["184-t4378", "185-t4378"]
    ungueltig = b["triage"]["ungueltig"]
    assert len(ungueltig) == 3
    assert {e["kommentar"] for e in ungueltig} == {1, 2, 3}
    zeilen = [e["zeile"] for e in ungueltig]
    assert any("181-t4378" in z and "verwerfen" in z for z in zeilen)
    assert any("182-t4378" in z for z in zeilen)
    assert any(z.startswith(">") and "183-t4378" in z for z in zeilen)


def test_triage_geloest_mehrfach_ohne_treffer_mehrdeutig(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("190-t4378", True)
              + _guter_block("191-t4378") + _guter_block("300-t4378"))
    _schreibe(welt, "TICKETWEG", "# MEMO\n\n" + _guter_block("300-t4378"))
    gh = _gh_fake(welt.fz, kommentare=[
        "Triage 190-t4378: sofort",
        "Triage 191-t4378: sofort",
        "Triage 191-t4378: naechster Durchgang",
        "Triage 999-t4378: sofort",
        "Triage #777: sofort",
        "Triage 300-t4378: sofort",
    ])
    b = _bericht(welt, capsys, gh)
    g = b["akten"]["graph"]
    assert (g["gesamt"], g["geloest"], g["offen"], g["abgezogen"],
            g["unsortiert"]) == (3, 1, 2, 2, 0)
    assert g["unsortiert_kennungen"] == []
    t = b["akten"]["ticketweg"]
    assert (t["abgezogen"], t["unsortiert"]) == (1, 0)
    assert b["triage"]["abgezogen"] == ["191-t4378", "300-t4378"]
    assert b["triage"]["ohne_treffer"] == [
        "#777", "190-t4378", "999-t4378"]
    assert b["triage"]["mehrdeutig"] == ["300-t4378"]
    assert b["triage"]["ungueltig"] == []


def test_teilbaum_ausschluss(welt, capsys, monkeypatch):
    issues = [
        {"number": 4565, "title": "Fixdienst Fix", "parent": None},
        {"number": 5001, "title": "Fehler im Unterticket",
         "parent": {"number": 4565}},
        {"number": 5002, "title": "Folgepunkt zwei Ebenen",
         "parent": {"number": 5001}},
        {"number": 6001, "title": "Reparatur Wurzel", "parent": None},
        {"number": 6002, "title": "Dokumentation", "parent": None},
        {"number": 6003, "title": "Bug mit fehlendem Elternteil",
         "parent": {"number": 9999}},
    ]
    gh = _gh_fake(welt.fz, issues=issues)
    b = _bericht(welt, capsys, gh)
    ft = b["fix_tickets"]
    assert [e["nummer"] for e in ft["liste"]] == [6003, 6001]
    assert ft["anzahl"] == 2 and ft["geholt"] == 6
    assert ft["kette_unvollstaendig"] == [6003]
    # Schleife in der parent-Kette ist ein lauter Abbruch.
    schleife = [
        {"number": 7001, "title": "Fix Schleife A",
         "parent": {"number": 7002}},
        {"number": 7002, "title": "Fix Schleife B",
         "parent": {"number": 7001}},
    ]
    gh2 = _gh_fake(welt.fz, issues=schleife)
    with pytest.raises(welt.fz.ZaehlFehler):
        welt.fz.zaehlen(gh=gh2, stand=_stand)


def test_regel_r1_titel_und_4565_selbst(welt, capsys):
    issues = [
        {"number": 4565, "title": "Fixdienst Fix", "parent": None},
        {"number": 10, "title": "FIX Gross", "parent": None},
        {"number": 11, "title": "ein BUG hier", "parent": None},
        {"number": 12, "title": "Folgepunkt offen", "parent": None},
        {"number": 13, "title": "Befund Nummer", "parent": None},
        {"number": 14, "title": "Reparatur noetig", "parent": None},
        {"number": 15, "title": "FEHLER im Bau", "parent": None},
        {"number": 16, "title": "Dokumentation", "parent": None},
    ]
    gh = _gh_fake(welt.fz, issues=issues, kommentare=[
        "Triage #14: n\u00e4chster Durchgang",
        "Triage #999: sofort",
    ])
    b = _bericht(welt, capsys, gh)
    ft = b["fix_tickets"]
    assert [e["nummer"] for e in ft["liste"]] == [15, 14, 13, 12, 11, 10]
    assert ft["anzahl"] == 6
    assert ft["abgezogen"] == [14]
    assert b["triage"]["abgezogen"] == ["#14"]
    assert b["triage"]["ohne_treffer"] == ["#999"]
    assert b["gesamt_unsortiert"]["fix_tickets"] == 5


def test_gh_attrappe_31_issues(welt, capsys):
    issues = [{"number": i, "title": f"Fix Nummer {i}", "parent": None}
              for i in range(1, 32)]
    gh = _gh_fake(welt.fz, issues=issues)
    b = _bericht(welt, capsys, gh)
    ft = b["fix_tickets"]
    assert ft["geholt"] == 31
    assert ft["anzahl"] == 31
    assert [e["nummer"] for e in ft["liste"]] == list(range(31, 0, -1))


def test_gh_attrappe_157_issues(welt, capsys):
    treffer = {5, 17, 33, 64, 101, 150}
    issues = [
        {"number": i,
         "title": (f"Befund {i}" if i in treffer
                   else f"Dokumentation {i}"),
         "parent": None}
        for i in range(1, 158)
    ]
    gh = _gh_fake(welt.fz, issues=issues)
    b = _bericht(welt, capsys, gh)
    ft = b["fix_tickets"]
    assert ft["geholt"] == 157
    assert ft["anzahl"] == 6
    assert [e["nummer"] for e in ft["liste"]] == [150, 101, 64, 33, 17, 5]


def test_gh_anzahl_gleich_limit_bricht_laut_ab(welt, capsys):
    issues = [{"number": i, "title": f"Doku {i}", "parent": None}
              for i in range(1, 1001)]
    gh = _gh_fake(welt.fz, issues=issues)
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1
    assert aus.out == ""
    assert "ABBRUCH:" in aus.err
    assert "Anzahl erreicht das Limit" in aus.err
    assert [a[0] for a in gh.aufrufe] == ["issue"]
    # Gegenprobe: 999 Issues laufen durch.
    issues_999 = issues[:999]
    gh2 = _gh_fake(welt.fz, issues=issues_999)
    b = _bericht(welt, capsys, gh2)
    assert b["fix_tickets"]["geholt"] == 999
    assert b["fix_tickets"]["anzahl"] == 0


def test_gleiche_zahl_bei_gleichem_stand(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("401-t4378")
              + _guter_block("402-t4378", True) + _guter_block("403-t4378"))
    _einzel(welt, "graph", "t1_20261218T060000Z_abcdef.md",
            _guter_block("404-t4378") + "index.lock\n")
    _schreibe(welt, "TICKETWEG", "# MEMO\n\n" + _guter_block("501-t4400"))
    _schreibe(welt, "FREMDREPO", "# MEMO\n\n" + _guter_block("601-t4564", True))
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2026-12-16 | ticket-1 | `m1` | ? | Grund |\n",
        ("| 2026-12-16 | ticket-1 | `m1` | H | Klasse: Limit · Konto: A · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: A\\|2026-12-17 |\n"),
        "| 2026-12-17 | ticket-2 | `m2` | ? | Grund |\n",
        ("| 2026-12-17 | ticket-2 | `m2` | H | Klasse: Limit · Konto: A · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: A\\|2026-12-17 |\n"),
    ]))
    (welt.tmp_path / "buch.json").write_text(json.dumps(
        {"schema": 2, "gesperrt": {"k": {"unterdrueckt": 2}}}),
        encoding="utf-8")
    kommentar_antwort = [
        [{"id": 10, "body": "Triage 401-t4378: sofort"}],
        [{"id": 11, "body": "Triage #77: n\u00e4chster Durchgang"}],
    ]
    issues = [
        {"number": 77, "title": "Fix 77", "parent": None},
        {"number": 78, "title": "Doku", "parent": None},
    ]
    gh = _gh_fake(welt.fz, issues=issues,
                  kommentar_antwort=kommentar_antwort)
    b1 = welt.fz.zaehlen(gh=gh, stand=_stand)
    b2 = welt.fz.zaehlen(gh=gh, stand=_stand)
    assert b1 == b2
    assert json.dumps(b1, ensure_ascii=True) == json.dumps(
        b2, ensure_ascii=True)
    assert b1["akten"]["graph"]["unsortiert"] == 2
    assert b1["fix_tickets"]["abgezogen"] == [77]
    assert b1["ausfall"]["doppel"] == 1


def test_luecke_unterdrueckt_fehlt_nie_null(welt, capsys):
    buch = welt.tmp_path / "buch.json"
    gh = _gh_fake(welt.fz)

    def hole():
        return welt.fz.zaehlen(gh=gh, stand=_stand)

    # Buch fehlt
    if buch.exists():
        buch.unlink()
    b = hole()
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw["verfuegbar"] is False and aw["wert"] is None
    assert "Kontingent-Buch" in aw["grund"] and str(buch) in aw["grund"]
    assert "andere Rechner: nicht gezaehlt" in b["luecken"]
    assert any(aw["grund"] in l for l in b["luecken"])

    # Buch kein JSON
    buch.write_text("{kaputt", encoding="utf-8")
    b = hole()
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw["verfuegbar"] is False and aw["wert"] is None
    assert str(buch) in aw["grund"]
    assert any(aw["grund"] in l for l in b["luecken"])

    # Feld ohne ganze Zahl (Bool zaehlt nicht)
    buch.write_text(json.dumps(
        {"schema": 2, "gesperrt": {"konto": {"unterdrueckt": True}}}),
        encoding="utf-8")
    b = hole()
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw == {"verfuegbar": False, "wert": None, "grund": "Form unbekannt"}
    assert any("Form unbekannt" in l for l in b["luecken"])

    # Buch lesbar, Zaehler fehlt
    buch.write_text(json.dumps(
        {"schema": 2, "gesperrt": {"konto": {"bis": 1.0}}}),
        encoding="utf-8")
    b = hole()
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw["verfuegbar"] is False and aw["wert"] is None
    assert "Zaehler fehlt" in aw["grund"]
    assert "andere Rechner: nicht gezaehlt" in b["luecken"]


def test_unterdrueckt_vorhanden_wird_summiert(welt, capsys, monkeypatch):
    pruefer_rotation = importlib.import_module("pruefer_rotation")

    def verboten(*args, **kwargs):
        raise AssertionError("Schreib-/Sperr-Weg darf nicht gerufen werden")

    for name in ("lies_sperren", "merke_sperre", "merke"):
        monkeypatch.setattr(pruefer_rotation, name, verboten, raising=False)
    buch = welt.tmp_path / "buch.json"
    gh = _gh_fake(welt.fz)

    buch.write_text(json.dumps({
        "schema": 2,
        "gesperrt": {
            "konto_a": {"bis": 1.0, "unterdrueckt": 2},
            "konto_b": {"bis": 2.0, "unterdrueckt": 3},
        },
    }), encoding="utf-8")
    b = welt.fz.zaehlen(gh=gh, stand=_stand)
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw == {"verfuegbar": True, "wert": 5, "grund": None}
    assert "andere Rechner: nicht gezaehlt" in b["luecken"]

    # Verschachtelte Form je Meldeschluessel
    buch.write_text(json.dumps({
        "schema": 2,
        "gesperrt": {
            "konto_a": {
                "bis": 1.0,
                "marken": {
                    "A|2026-12-17": {"unterdrueckt": 4},
                    "A|unbekannt|2026-12-17": {"unterdrueckt": 1},
                },
            },
        },
    }), encoding="utf-8")
    b = welt.fz.zaehlen(gh=gh, stand=_stand)
    aw = b["ausfall"]["unterdrueckte_doppel"]
    assert aw == {"verfuegbar": True, "wert": 5, "grund": None}


def test_eingeordnet_w_fix_6_zaehlt_vermerk_und_h(welt, capsys):
    # T5: nur Vermerk UND Bild H zaehlt; Vermerk ohne H und H ohne Vermerk (W-FIX-5) nicht.
    # Ersetzt test_eingeordnet_w_fix_6_ist_luecke (Luecke geschlossen, #4838).
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2026-12-16 | ticket-1 | `m1` | H | insufficient credits · Einordnung: W-FIX-6 wortlaut |\n",
        "| 2026-12-16 | ticket-2 | `m2` | ? | Klasse: Limit · Einordnung: W-FIX-6 klasse |\n",
        ("| 2026-12-17 | ticket-3 | `m3` | H | Klasse: Limit · Konto: A · "
         "Fenster-Ende: 2026-12-17 |\n"),
        "| 2026-12-17 | ticket-4 | `m4` | A | Einordnung: W-FIX-6 klasse |\n",
    ]))
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    assert b["ausfall"]["eingeordnet_w_fix_6"] == {
        "verfuegbar": True, "wert": 1, "grund": None}
    assert not any(l.startswith("eingeordnet_w_fix_6") or "Einordnungs-Vermerk" in l
                   for l in b["luecken"])
    assert b["ausfall"]["limit_zeilen"]["bild_h"] == 1  # nur Zeile 3 ist Limit+H


def test_eingeordnet_w_fix_6_haupt_und_einzeldatei(welt, capsys):
    # T6: Hauptdatei und Einzeldatei zaehlen zusammen, keine Luecken-Zeile.
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2026-12-16 | ticket-1 | `m1` | H | Anbieter-Wortlaut · Einordnung: W-FIX-6 wortlaut |\n",
    ]))
    _einzel(welt, "ausfaelle", "t1_20261217T060000Z_abcdef.md", _ausfall_text([
        "| 2026-12-17 | ticket-2 | `m2` | H | Klasse: Limit · Einordnung: W-FIX-6 klasse |\n",
        "| 2026-12-17 | ticket-3 | `m3` | H | Klasse: Limit |\n",
    ]))
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    assert b["ausfall"]["eingeordnet_w_fix_6"] == {
        "verfuegbar": True, "wert": 2, "grund": None}
    assert not any(l.startswith("eingeordnet_w_fix_6") for l in b["luecken"])


def test_ausfall_zahlen_gleich_befunde_zaehlung(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("411-t4378")
              + _guter_block("412-t4378", True) + _guter_block("413-t4378"))
    _schreibe(welt, "TICKETWEG", "# MEMO\n\n" + _guter_block("511-t4400")
              + _guter_block("512-t4400"))
    _schreibe(welt, "FREMDREPO", "# MEMO\n\n" + _guter_block("611-t4564", True)
              + _guter_block("612-t4564"))
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2026-12-15 | ticket-1 | `m1` | ? | Grund |\n",
        "| 2026-12-16 | ticket-1 | `m1` | H | Klasse: Limit |\n",
        "| kaputt | nur | zwei |\n",
    ]))
    _einzel(welt, "ausfaelle", "t1_20261217T060000Z_abcdef.md", _ausfall_text([
        "| 2026-12-17 | ticket-1 | `m1` | ? | Grund Neu |\n",
        "| 2026-12-17 | ticket-2 | `m2` | A | Grund A |\n",
    ]))
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    befunde = welt.befunde
    for art in ("graph", "ticketweg", "fremdrepo"):
        text = "\n".join(
            befunde.zaehlung_abschnitte(befunde.ABSCHNITTS_AKTEN[art]))
        gesamt = int(re.search(r"\*\*Befunde gesamt:\*\* (\d+)", text).group(1))
        geloest = int(re.search(r"Gel\u00f6st: (\d+)", text).group(1))
        assert b["akten"][art]["gesamt"] == gesamt
        assert b["akten"][art]["geloest"] == geloest
    ausfall_text = "\n".join(befunde.zaehlung_ausfall())
    zeilen = int(re.search(r"\*\*Zeilen gesamt:\*\* (\d+)",
                           ausfall_text).group(1))
    ohne = int(re.search(r"\| \? \| (\d+) \|", ausfall_text).group(1))
    assert b["ausfall"]["zeilen"] == zeilen
    assert b["ausfall"]["ohne_bild"] == ohne


def test_ausfall_zuwachs_je_tag_fenster(welt, capsys):
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2021-03-01 | ticket-1 | `m1` | ? | Grund |\n",
        "| 2021-03-03 | ticket-2 | `m2` | ? | Grund |\n",
        "| 2021-03-03 | ticket-3 | `m3` | H | Grund |\n",
        "| 2021-03-04 | ticket-4 | `m4` | ? | Grund |\n",
    ]))
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh, argv=["--json", "--tage", "3"])
    af = b["ausfall"]
    assert af["zeilen"] == 4
    assert af["ohne_bild"] == 3
    assert af["tage"] == 3
    assert af["je_tag"] == [
        {"tag": "2021-03-02", "zeilen": 0, "ohne_bild": 0,
         "doppel": 0, "bereinigt": 0},
        {"tag": "2021-03-03", "zeilen": 2, "ohne_bild": 1,
         "doppel": 0, "bereinigt": 2},
        {"tag": "2021-03-04", "zeilen": 1, "ohne_bild": 1,
         "doppel": 0, "bereinigt": 1},
    ]
    assert af["mittel_je_tag"] == {
        "roh": 1.0, "bereinigt": 1.0, "ohne_bild": 0.7}
    b1 = _bericht(welt, capsys, gh, argv=["--json", "--tage", "1"])
    assert b1["ausfall"]["tage"] == 1
    assert b1["ausfall"]["je_tag"] == [
        {"tag": "2021-03-04", "zeilen": 1, "ohne_bild": 1,
         "doppel": 0, "bereinigt": 1},
    ]
    with pytest.raises(SystemExit):
        welt.fz.main(["--tage", "0"], gh=gh, stand=_stand)


def test_limit_doppel_je_schluessel_einmal(welt, capsys):
    _schreibe(welt, "AUSFALL", _ausfall_text([
        ("| 2026-12-16 | ticket-1 | `m1` | H | Klasse: Limit · Konto: A · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: A\\|2026-12-17 · "
        "Groesse: 12 |\n"),
        ("| 2026-12-17 | ticket-2 | `m2` | H | Klasse: Limit · Konto: A · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: A\\|2026-12-17 · "
        "Groesse: 12 |\n"),
        ("| 2026-12-17 | ticket-3 | `m3` | H | Klasse: Limit · Konto: B · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: B\\|2026-12-17 |\n"),
        ("| 2026-12-17 | ticket-4 | `m4` | H | Klasse: Limit · Konto: C · "
        "Fenster-Ende: 2026-12-17 |\n"),
        "| 2026-12-17 | ticket-5 | `m5` | ? | irgendein Grund |\n",
    ]))
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    af = b["ausfall"]
    assert af["zeilen"] == 5
    assert af["ohne_bild"] == 1
    assert af["doppel"] == 1
    assert af["bereinigt"] == 4
    lz = af["limit_zeilen"]
    assert lz == {
        "gesamt": 4, "mit_schluessel": 3, "ohne_schluessel": 1,
        "schluessel_verschieden": 2, "doppel": 1, "bild_h": 4,
    }
    assert any("Limit-Zeilen ohne Schluessel: nicht bereinigt" in l
               and "1" in l for l in b["luecken"])
    tage = {t["tag"]: t for t in af["je_tag"]}
    assert tage["2026-12-16"]["doppel"] == 0
    assert tage["2026-12-17"]["zeilen"] == 4
    assert tage["2026-12-17"]["doppel"] == 1
    assert tage["2026-12-17"]["bereinigt"] == 3


def test_park_treffer_nur_ab_datum(welt, capsys):
    _einzel(welt, "graph", "t1000_20261215T060000Z_abcdef.md", "index.lock\n")
    _einzel(welt, "graph", "t0900_20261210T060000Z_abcdef.md", "index.lock\n")
    (welt.ordner["graph"] / "notiz.md").write_text(
        "index.lock\n", encoding="utf-8")
    _schreibe(welt, "GRAPH", "# MEMO\n\nindex.lock in der Hauptdatei\n")
    welt.pfade["AUSFALL_ARCHIV"].write_text(
        "# ARCHIV\n\nindex.lock im Archiv\n", encoding="utf-8")
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    namen = [g["gruppe"] for g in b["park_treffer"]]
    assert namen == [g[0] for g in welt.fz.PARK_GRUPPEN]
    gruppe = next(g for g in b["park_treffer"]
                  if g["gruppe"] == "Park-Treffer W-FIX-4b")
    assert gruppe["ab"] == "2026-12-12"
    assert gruppe["suchwoerter"] == ["index.lock"]
    assert gruppe["altbestand"] == 3
    assert len(gruppe["treffer"]) == 2
    nach_datei = {t["datei"].rsplit("/", 1)[-1]: t for t in gruppe["treffer"]}
    assert nach_datei["t1000_20261215T060000Z_abcdef.md"]["datum"] == "2026-12-15"
    assert nach_datei["t1000_20261215T060000Z_abcdef.md"]["wort"] == "index.lock"
    assert nach_datei["t1000_20261215T060000Z_abcdef.md"]["zeilen"] == [1]
    assert nach_datei["notiz.md"]["datum"] is None
    assert nach_datei["notiz.md"]["zeilen"] == [1]
    # --seit ersetzt ab fuer alle Gruppen
    b2 = _bericht(welt, capsys, gh, argv=["--json", "--seit", "2026-12-16"])
    assert all(g["ab"] == "2026-12-16" for g in b2["park_treffer"])
    g2 = next(g for g in b2["park_treffer"]
              if g["gruppe"] == "Park-Treffer W-FIX-4b")
    assert g2["altbestand"] == 4
    assert [t["datei"].rsplit("/", 1)[-1] for t in g2["treffer"]] == [
        "notiz.md"]


def test_suche_geht_ueber_befunde_cmd_suche(welt, capsys, monkeypatch):
    gesehen = []

    def fake_suche(args):
        gesehen.append((args.text, args.max_treffer, args.breite))
        if args.text == "index.lock":
            print("befunde/graph/t1_20261218T000000Z_abcdef.md:4  "
                  "index.lock gefunden")
        else:
            print(f"[befunde] kein Treffer fuer {args.text!r} - in allen Akten und im "
                  "Archiv gesucht.")
        return 0

    monkeypatch.setattr(welt.befunde, "cmd_suche", fake_suche)
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    assert [g[0] for g in gesehen] == [
        "index.lock", "BAU_MELDUNG", "182-t4603", "185-t4712", "18-t4564"]
    assert all(g[1] == sys.maxsize for g in gesehen)
    assert all(g[2] == 200 for g in gesehen)
    gruppe = next(g for g in b["park_treffer"]
                  if g["gruppe"] == "Park-Treffer W-FIX-4b")
    assert len(gruppe["treffer"]) == 1
    t = gruppe["treffer"][0]
    assert t["wort"] == "index.lock"
    assert t["datum"] == "2026-12-18"
    assert t["zeilen"] == [4]


def test_nur_lesend(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("421-t4378"))
    _schreibe(welt, "AUSFALL", _ausfall_text([
        ("| 2026-12-16 | ticket-1 | `m1` | H | Klasse: Limit · Konto: A · "
        "Fenster-Ende: 2026-12-17 · Schl\u00fcssel: A\\|2026-12-17 |\n"),
    ]))
    (welt.tmp_path / "buch.json").write_text(json.dumps(
        {"schema": 2, "gesperrt": {"k": {"unterdrueckt": 1}}}),
        encoding="utf-8")
    vorher = _hash_baum(welt.tmp_path)
    gh = _gh_fake(welt.fz, issues=[
        {"number": 8001, "title": "Fix 8001", "parent": None},
    ], kommentare=["Triage 421-t4378: sofort"])
    _bericht(welt, capsys, gh)
    nachher = _hash_baum(welt.tmp_path)
    assert vorher == nachher
    assert len(gh.aufrufe) == 2
    assert gh.aufrufe[0] == (
        "issue", "list", "--state", "open", "--limit", "1000",
        "--json", "number,title,parent")
    assert gh.aufrufe[1] == (
        "api", "repos/Hans-Henschel/kalter-stern/issues/4565/comments",
        "--paginate", "--slurp")
    verboten = ("-X", "--method", "-f", "--field", "-F", "--raw-field",
                "--add-label", "--remove-label")
    for aufruf in gh.aufrufe:
        assert not any(w in aufruf for w in verboten)


def test_json_form_und_ascii(welt, capsys):
    _schreibe(welt, "GRAPH", "# MEMO\n\n" + _guter_block("431-t4378"))
    _schreibe(welt, "AUSFALL", _ausfall_text([
        "| 2026-12-17 | ticket-1 | `m1` | ? | Grund |\n",
    ]))
    gh = _gh_fake(welt.fz, issues=[
        {"number": 9001, "title": "Fehler: Gr\u00f6\u00dfe pr\u00fcfen",
         "parent": None},
    ], kommentare=[
        "Triage 999-t4378: spaeter (Gr\u00f6\u00dfe)",
    ])
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 0
    text = aus.out.strip()
    text.encode("ascii")
    assert "Gr\u00f6\u00dfe" not in text
    assert "\\u" in text
    b = json.loads(text)
    assert set(b) == {
        "schema", "stand", "akten", "ausfall", "fix_tickets", "park_treffer",
        "triage", "gesamt_unsortiert", "luecken"}
    assert set(b["akten"]) == {"graph", "ticketweg", "fremdrepo"}
    for art in ("graph", "ticketweg", "fremdrepo"):
        assert set(b["akten"][art]) == {
            "gesamt", "geloest", "offen", "abgezogen", "unsortiert",
            "unsortiert_kennungen"}
    assert set(b["ausfall"]) == {
        "zeilen", "ohne_bild", "doppel", "bereinigt", "tage", "je_tag",
        "mittel_je_tag", "limit_zeilen", "eingeordnet_w_fix_6",
        "unterdrueckte_doppel"}
    assert set(b["ausfall"]["mittel_je_tag"]) == {
        "roh", "bereinigt", "ohne_bild"}
    assert set(b["ausfall"]["limit_zeilen"]) == {
        "gesamt", "mit_schluessel", "ohne_schluessel",
        "schluessel_verschieden", "doppel", "bild_h"}
    for key in ("eingeordnet_w_fix_6", "unterdrueckte_doppel"):
        assert set(b["ausfall"][key]) == {"verfuegbar", "wert", "grund"}
    for tag in b["ausfall"]["je_tag"]:
        assert set(tag) == {
            "tag", "zeilen", "ohne_bild", "doppel", "bereinigt"}
    assert set(b["fix_tickets"]) == {
        "regel", "limit", "geholt", "anzahl", "liste", "abgezogen",
        "kette_unvollstaendig"}
    assert set(b["triage"]) == {
        "kommentare", "zeilen", "abgezogen", "ungueltig", "ohne_treffer",
        "mehrdeutig"}
    assert set(b["gesamt_unsortiert"]) == {
        "akten", "fix_tickets", "ausfall_ohne_bild", "summe"}
    for gruppe in b["park_treffer"]:
        assert set(gruppe) == {
            "gruppe", "suchwoerter", "ab", "altbestand", "treffer"}
    assert b["fix_tickets"]["liste"][0]["titel"] == (
        "Fehler: Gr\u00f6\u00dfe pr\u00fcfen")

    # Klartext unter cp1252/ASCII
    code2, aus2 = _lauf(welt, capsys, argv=[], gh=gh)
    assert code2 == 0
    kl = aus2.out
    kl.encode("ascii")
    kl.encode("cp1252")
    assert "Fehler" in kl
    assert "Gr\u00f6\u00dfe" not in kl
    assert kl.strip() != ""


def test_gh_fehler_laut_kein_teilbericht(welt, capsys):
    # Kommentar-Abruf scheitert
    gh = _gh_fake(welt.fz, fehler="api")
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err
    # Issue-Abruf scheitert
    gh = _gh_fake(welt.fz, fehler="issue")
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err
    # Unlesbare Kommentar-Antwort (kein Liste von Listen)
    gh = _gh_fake(welt.fz, kommentar_antwort='{"message": "x"}')
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err
    gh = _gh_fake(welt.fz, kommentar_antwort=json.dumps([{"id": 1}]))
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err
    # Unlesbare Issue-Antwort
    gh = _gh_fake(welt.fz, issue_antwort="kein json")
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err
    # Fehlende Akte (AktenFehler)
    welt.pfade["GRAPH"].unlink()
    gh = _gh_fake(welt.fz)
    code, aus = _lauf(welt, capsys, gh=gh)
    assert code == 1 and aus.out == "" and "ABBRUCH:" in aus.err


def test_importiert_statt_kopiert(welt, capsys, monkeypatch):
    aufrufe_akten = []

    def fake_bloecke(akte):
        aufrufe_akten.append(akte.art)
        return {
            "graph": [
                {"kennung": "901-t4378", "geloest": []},
                {"kennung": "902-t4378", "geloest": ["x"]},
                {"kennung": "903-t4378", "geloest": []},
            ],
            "ticketweg": [
                {"kennung": "911-t4400", "geloest": []},
                {"kennung": "912-t4400", "geloest": []},
            ],
            "fremdrepo": [
                {"kennung": "921-t4564", "geloest": ["x"]},
            ],
        }[akte.art]

    aufrufe_ausfall = []

    def fake_reihe():
        aufrufe_ausfall.append(True)
        return [
            (Path("x"), 3, "| 2021-03-01 | ticket-1 | `m1` | ? | Grund |"),
            (Path("x"), 4, "| 2021-03-01 | ticket-2 | `m2` | H | Grund |"),
            (Path("x"), 5, "| 2021-03-02 | ticket-3 | `m3` | ? | Grund |"),
            (Path("x"), 6, "| 2021-03-02 | ticket-4 | `m4` | A | Grund |"),
        ]

    monkeypatch.setattr(welt.befunde, "abschnitts_bloecke", fake_bloecke)
    monkeypatch.setattr(welt.befunde, "ausfall_reihe", fake_reihe)
    gh = _gh_fake(welt.fz)
    b = _bericht(welt, capsys, gh)
    assert aufrufe_akten == ["graph", "ticketweg", "fremdrepo"]
    assert len(aufrufe_ausfall) == 1
    g = b["akten"]["graph"]
    assert (g["gesamt"], g["geloest"], g["unsortiert"]) == (3, 1, 2)
    t = b["akten"]["ticketweg"]
    assert (t["gesamt"], t["geloest"], t["unsortiert"]) == (2, 0, 2)
    f = b["akten"]["fremdrepo"]
    assert (f["gesamt"], f["geloest"], f["unsortiert"]) == (1, 1, 0)
    assert b["ausfall"]["zeilen"] == 4
    assert b["ausfall"]["ohne_bild"] == 2


def test_stand_nur_rev_parse(welt, monkeypatch):
    aufrufe = []

    class Ergebnis:
        returncode = 0
        stderr = ""

        def __init__(self, text):
            self.stdout = text

    def fake_run(cmd, **kwargs):
        aufrufe.append((list(cmd), kwargs))
        if cmd[-1] == "origin/main":
            return Ergebnis("abc1234567\n")
        if cmd[-1] == "HEAD":
            return Ergebnis("def7654321\n")
        raise AssertionError(f"Unerwarteter git-Aufruf: {cmd!r}")

    monkeypatch.setattr(welt.fz.subprocess, "run", fake_run)
    stand = welt.fz.stand_standard()
    assert stand == {"origin_main": "abc1234567", "kopf": "def7654321"}
    assert len(aufrufe) == 2
    cmds = [cmd for cmd, _ in aufrufe]
    assert cmds == [
        ["git", "rev-parse", "--short", "origin/main"],
        ["git", "rev-parse", "--short", "HEAD"],
    ]
    repo = Path(__file__).resolve().parents[1]
    for cmd, kwargs in aufrufe:
        assert Path(kwargs["cwd"]).resolve() == repo.resolve()
        assert kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"
        assert "fetch" not in cmd and "checkout" not in cmd


def test_ab1_triage_zaehlung_ohne_bilanz(welt):
    wartet_marke = importlib.import_module("wartet_marke")
    kopf = ("## Stand 2027-01-01 (ticket-4565) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
            "Wartet auf Hans: Nichts")
    stand = wartet_marke.bilanz_anhaengen(kopf, 4565, "Triage 182: sofort")
    erg = welt.fz.triage_lesen([{"id": 1, "body": stand}, {"id": 2, "body": "Triage 183: sofort"}])
    assert erg["zeilen"] == 1 and erg["ungueltig"] == [] and erg["abgezogen"] == ["183"]
