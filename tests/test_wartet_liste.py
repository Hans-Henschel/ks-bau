"""Tests wartet_liste.py (Ticket #2082, SYS-AQ-MOD-01 W1): Liste der wartenden Tickets, --seit, Warnungen,
Lese-Fehler. Nur eingespeiste gh-Funktion, kein Netz, kein Unterprozess (V1)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import wartet_liste as wl

M = "wartet-auf-hans"


def _k(kennung, text, autor="hans", zeit="2026-11-17T10:00:00Z"):
    return {"id": f"NODE_{kennung}",
            "url": f"https://github.com/o/r/issues/1#issuecomment-{kennung}",
            "author": {"login": autor}, "createdAt": zeit, "body": text}


def _t(nr, body="", kommentare=(), labels=(M,), title=None):
    return {"number": nr, "title": title or f"T{nr}", "labels": [{"name": n} for n in labels],
            "body": body, "comments": list(kommentare), "state": "OPEN"}


class Gh:
    def __init__(self, liste=None, tickets=None):
        self.liste = liste or []
        self.tickets = {str(t['number']): t for t in self.liste}
        self.tickets.update(tickets or {})
        self.aufrufe = []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ('api', 'graphql'):
            assert '--paginate' in args and '--slurp' in args
            assert 'issues(first: 20,' in args[-1] and 'labels: ["wartet-auf-hans"]' in args[-1]
            assert 'url' in args[-1]  # _kommentar_kennung braucht die numerische URL-Kennung.
            nodes = []
            for t in self.liste:
                labels = t['labels']
                voll = self.tickets[str(t['number'])]['comments']
                nodes.append(dict(t, labels={'totalCount': len(labels), 'nodes': labels}
                                  if isinstance(labels, list) else labels,
                                  comments={'totalCount': len(voll), 'nodes': voll[-wl.wm.KOMMENTAR_GRENZE:]}))
            return json.dumps([{'data': {'repository': {'issues': {'totalCount': len(nodes),
                'pageInfo': {'hasNextPage': False, 'endCursor': None}, 'nodes': nodes}}}}])
        if args[:2] == ("issue", "view"):
            return json.dumps(self.tickets[args[2]])
        raise AssertionError(args)

    @property
    def views(self):
        return [a[2] for a in self.aufrufe if a[:2] == ("issue", "view")]


def _lauf(monkeypatch, capsys, gh, argv=()):
    monkeypatch.setattr(wl.wm, "_gh_cli", lambda repo=None: gh)
    code = wl.main(list(argv))
    cap = capsys.readouterr()
    return code, (json.loads(cap.out) if cap.out.strip() else None), cap.err


# --- Beispiel 1 ---------------------------------------------------------------------------------------

def test_beispiel_1_nennt_genau_die_zwei_offenen_tickets(monkeypatch, capsys):
    gh = Gh(liste=[
        _t(1, kommentare=[_k(11, "Wartet auf Hans: Go fuer A?")]),
        _t(2, kommentare=[_k(12, "Wartet auf Hans: Nichts")]),
        _t(3, kommentare=[_k(13, "Kopf\nWartet auf Hans: Frage B")]),
    ])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 0
    assert daten == [
        {"nr": 1, "titel": "T1", "frage": "Go fuer A?", "frage_echt": "Go fuer A?", "stand_notiz": None,
         "letzter_kommentar_id": 11},
        {"nr": 3, "titel": "T3", "frage": "Frage B", "frage_echt": "Frage B", "stand_notiz": None,
         "letzter_kommentar_id": 13},
    ]
    assert all("neue_kommentare" not in e for e in daten)
    assert "WARNUNG: #2" in err                       # Marke gesetzt, juengste Zeile Nichts


# --- Beispiel 2 ---------------------------------------------------------------------------------------

def test_beispiel_2_marke_ohne_offene_zeile_warnt_und_erscheint_nicht(monkeypatch, capsys):
    gh = Gh(liste=[_t(5, kommentare=[_k(21, "Wartet auf Hans: Nichts.")])])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 0 and daten == []
    assert "WARNUNG: #5" in err and "Marke" in err and "NICHTS" in err


# --- Beispiel 3 ---------------------------------------------------------------------------------------

def test_beispiel_3_seit_liefert_nur_die_neueren_kommentare(monkeypatch, capsys):
    gh = Gh(liste=[_t(4, kommentare=[
        _k(100, "Wartet auf Hans: alt"),
        _k(101, "Frage B"),
        _k(102, "Wartet auf Hans: Frage C"),
    ])])
    code, daten, _err = _lauf(monkeypatch, capsys, gh, ["--seit", "100"])
    assert code == 0
    assert [k["id"] for k in daten[0]["neue_kommentare"]] == [101, 102]
    assert [k["text"] for k in daten[0]["neue_kommentare"]] == ["Frage B", "Wartet auf Hans: Frage C"]
    assert daten[0]["neue_kommentare"][0]["autor"] == "hans"
    assert daten[0]["neue_kommentare"][0]["zeit"] == "2026-11-17T10:00:00Z"
    assert daten[0]["frage"] == "Frage C"


# --- Beispiel 4 ---------------------------------------------------------------------------------------

def test_beispiel_4_130_kommentare_werden_vollstaendig_nachgelesen(monkeypatch, capsys):
    alle = [_k(i, f"Kommentar {i}") for i in range(1, 131)]
    alle[-1] = _k(130, "Wartet auf Hans: spaet")
    ohne_titel = {s: w for s, w in _t(6, kommentare=alle).items() if s != "title"}   # `issue view` liefert keinen Titel
    gh = Gh(liste=[_t(6)], tickets={"6": ohne_titel})
    code, daten, err = _lauf(monkeypatch, capsys, gh, ["--seit", "100"])
    assert code == 0 and err == ""
    assert gh.views == ["6"]
    ids = [k["id"] for k in daten[0]["neue_kommentare"]]
    assert ids == list(range(101, 131))
    assert daten[0]["letzter_kommentar_id"] == 130
    assert daten[0]["titel"] == "T6"                  # Titel kommt aus der Liste (view liefert keinen)


# --- Grenzen und Fehler -------------------------------------------------------------------------------

def test_liste_grenze_bricht_ohne_ausgabe_ab(monkeypatch, capsys):
    gh = Gh(liste=[_t(i, kommentare=[_k(i, "Wartet auf Hans: x")]) for i in range(wl.wm.LISTE_GRENZE)])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 1 and daten is None
    assert "LISTE_GRENZE" in err


def test_unlesbares_einzel_ticket_stoppt_die_anderen_nicht(monkeypatch, capsys):
    gh = Gh(liste=[
        {"number": 1, "title": "kaputt", "labels": "keine Liste", "body": "", "comments": []},
        _t(2, kommentare=[_k(31, "Wartet auf Hans: Frage?")]),
    ])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 1
    assert [e["nr"] for e in daten] == [2]
    assert "FEHLER: #1" in err and "labels nicht lesbar" in err


def test_grund_aktivierung_ohne_warnung(monkeypatch, capsys):
    gh = Gh(liste=[
        _t(7, kommentare=[_k(41, "Wartet auf Hans: Nichts")], labels=[M, "grund:aktivierung"]),
        _t(8, labels=[M, "grund:aktivierung"]),          # Marke ohne Zeile, aber Aktivierung
    ])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 0 and daten == [] and err == ""


def test_kommentar_ohne_lesbare_kennung_ist_lese_fehler(monkeypatch, capsys):
    ohne = _k(51, "Wartet auf Hans: Frage?")
    ohne["url"] = "https://github.com/o/r/issues/9"     # kein '#issuecomment-<zahl>'
    gh = Gh(liste=[_t(9, kommentare=[ohne]), _t(10, kommentare=[_k(52, "Wartet auf Hans: ok")])])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 1 and [e["nr"] for e in daten] == [10]
    assert "FEHLER: #9" in err and "Kennung" in err
    assert gh.views == []  # unter 101 Kommentaren keine Einzelansicht


# --- Stand-Notiz --------------------------------------------------------------------------------------

def test_stand_notiz_aus_kommentar_vor_abschnitt(monkeypatch, capsys):
    body = "## Stand\nStand aus dem Ticket-Text\n\n## Ziel\nx\n"
    gh = Gh(liste=[_t(11, body=body, kommentare=[
        _k(61, "## Stand\nNotiz aus Kommentar"),
        _k(62, "Wartet auf Hans: Frage?"),
    ])])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 0 and err == ""
    assert daten[0]["stand_notiz"] == "## Stand\nNotiz aus Kommentar"
    assert daten[0]["letzter_kommentar_id"] == 62


def test_stand_notiz_aus_abschnitt_und_ohne_notiz():
    gh = Gh(liste=[_t(12, body="## Stand\nNur im Text\n\n## Ziel\nx\n",
                      kommentare=[_k(71, "Wartet auf Hans: Frage?")])])
    assert wl.liste(gh).eintraege[0]["stand_notiz"] == "Nur im Text"
    gh = Gh(liste=[_t(13, kommentare=[_k(72, "Wartet auf Hans: Frage?")])])
    assert wl.liste(gh).eintraege[0]["stand_notiz"] is None


# --- Form der Ausgabe ---------------------------------------------------------------------------------

def test_nach_nummer_sortiert_und_letzter_kommentar_null(monkeypatch, capsys):
    gh = Gh(liste=[
        _t(20, kommentare=[_k(80, "Wartet auf Hans: B")]),
        _t(3, body="## Wartet auf Hans\nFrage ohne Kommentar\n"),   # ohne Kommentare
        _t(15, kommentare=[_k(81, "Wartet auf Hans: A")]),
    ])
    code, daten, err = _lauf(monkeypatch, capsys, gh)
    assert code == 0 and err == ""
    assert [e["nr"] for e in daten] == [3, 15, 20]
    assert daten[0]["letzter_kommentar_id"] is None
    assert daten[0]["stand_notiz"] is None


def test_leere_liste_ist_leeres_json(monkeypatch, capsys):
    code, daten, err = _lauf(monkeypatch, capsys, Gh(liste=[]))
    assert code == 0 and daten == [] and err == ""


def test_frage_echt(monkeypatch, capsys):
    """W18: `halt-`-Gründe sind Maschinentext; die erste andere offene Zeile ist die Frage, sonst null."""
    halt = "Wartet auf Hans: [halt-20261117T100000Z] Lauf abgebrochen"
    gh = Gh(liste=[
        _t(1, kommentare=[_k(11, halt)]),
        _t(2, kommentare=[_k(12, halt), _k(13, "Wartet auf Hans: Welche Variante?")]),
        _t(3, body="## Wartet auf Hans\nGraph-Abbruch 20261117T100000Z: Probe"),
        _t(4, kommentare=[_k(14, "Wartet auf Hans: [frage-a] Darf das weg?")]),
    ])
    code, daten, _err = _lauf(monkeypatch, capsys, gh)
    assert code == 0
    assert [e["frage_echt"] for e in daten] == [None, "Welche Variante?", None, "Darf das weg?"]
    assert "Lauf abgebrochen" in daten[0]["frage"]


# --- #6418 AB-1: Stand-Anzeige ohne Bilanz ------------------------------------------------------------

def test_ab1_stand_anzeige_ohne_bilanz(monkeypatch, tmp_path):
    kopf = ("## Stand 2027-01-01 (ticket-11) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
            "Wartet auf Hans: Nichts")
    stand = wl.wm.bilanz_anhaengen(kopf, 11, "FERTIG: Erzähltes aus der Bilanz")
    kommentare = [_k(61, "Wartet auf Hans: Frage?"), _k(62, stand.replace("\n", "\r\n"))]
    gh = Gh(liste=[_t(11, kommentare=kommentare)])
    notiz = wl.liste(gh).eintraege[0]["stand_notiz"]
    ts = wl.ts
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: "11")
    monkeypatch.setattr(ts, "_wieder_git", lambda cwd, *a: str(tmp_path) if a[0] == "rev-parse" else "")
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: ({"body": "", "comments": kommentare}, None))
    monkeypatch.setattr(ts, "_wieder_ereignisse_beginnen", lambda *a: lambda ziel: ([], []))
    monkeypatch.setattr(ts, "_wieder_tafel_zeile", lambda *a: "Tafel: Attrappe")
    monkeypatch.setattr(ts, "_tafel_lesen_parallel", lambda kurz: (lambda: (None, "Attrappe")))
    monkeypatch.setattr(ts, "_wieder_spiele_zeilen", lambda nr: [])
    wieder = ts._wieder_text(SimpleNamespace(kurz=True), str(tmp_path))
    for text in (notiz, wieder):
        assert "Quelle: FERTIG-Meldung (nachzug)" in text
        assert "Erzähltes aus der Bilanz" not in text and "ks-bilanz" not in text
        assert "Volle Bilanz: im Kommentar am Ticket" in text
