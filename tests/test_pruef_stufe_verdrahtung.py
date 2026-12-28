"""Tests der duennen Verdrahtung von `scripts/pruef_stufe.py` (SYS-PRUEF-MASS-01, W1, #2594).

Drei Stellen: (1) `## Pruef-Stufe` in `Auftrag.md` (`ticket_sitzung._auftrag_schreiben`),
(2) `--pruef-stufe` im Starter (`graph_starter`), (3) Hochstufung auf `schwer` bei
Loeschung/Schnitt im Regel-Diff des Graphen (`graph_prototype_w_graph2._pruef_stufe_hochstufen`).

Kein Netz: die eine gh-Naht (`halte_tafel._gh`) ist eine Attrappe; jedes Schreiben landet in
`Welt.kommentare`, damit "genau eine Zeile" und "kein Schreiben" zaehlbar sind.

Abgenommenes Beispiel 3 (Hochstufung bei Loeschungs-Tor im Graph): test_hochstufung_*.
Beispiel 5 (Absenkung ohne Hans' Wort wird nicht angenommen) traegt das Werkzeug aus Teil 1
(tests/test_pruef_stufe.py) und bleibt davon unberuehrt.
"""
import inspect
import json
import re
import types
from pathlib import Path

import halte_tafel as ht
import pytest
from _gh_kommentar_seiten import seiten_gh  # #5423: vorhandene Journal-Daten als REST-Seiten.

import graph_prototype_w_graph2 as gp
import graph_starter as gs
import ticket_sitzung as ts

TICKET = "2594"
WURZEL = Path(__file__).resolve().parents[1]


class Welt:
    """Attrappe der gh-Naht: ein Ticket mit Kommentaren, gezaehlte Schreib-Aufrufe."""

    def __init__(self):
        self.kommentare = []
        self.schreib_fehler = None
        self.lese_fehler = None
        self.uhr = 0

    def _zeit(self):
        self.uhr += 1
        return "2026-11-19T10:00:%02dZ" % self.uhr

    def gh(self, args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            if self.lese_fehler:
                return None, self.lese_fehler
            return json.dumps({"body": "", "comments": self.kommentare}), None
        if args[:2] == ["issue", "comment"]:
            if self.schreib_fehler:
                return None, self.schreib_fehler
            self.kommentare.append({"body": eingabe, "createdAt": self._zeit()})
            return "https://github.com/x/y/issues/%s#issuecomment-1" % args[2], None
        return "", None


@pytest.fixture
def welt(monkeypatch):
    w = Welt()
    monkeypatch.setattr(ht, "_gh", seiten_gh(w.gh))  # #5423
    return w


def _befund(treffer):
    return {"fehler": None, "treffer": treffer, "diff": ""}


# --- 1: Auftrag.md traegt den Abschnitt `## Pruef-Stufe` ---------------------


def test_auftrag_hat_abschnitt_pruef_stufe_mit_ticket_nummer(tmp_path, monkeypatch):
    """Der statische Abschnitt nennt die echten Befehle mit DIESER Ticket-Nummer."""
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    monkeypatch.setattr(ts, "_datei_ausschliessen", lambda ordner, name: None)
    monkeypatch.setattr(ts, "_werkstueck_abschnitt", lambda *a: "")
    args = types.SimpleNamespace(rolle=None, worktrees_dir=None)
    issue = {"number": TICKET, "title": "T", "body": "Ziel", "url": "u/issues/" + TICKET,
             "labels": []}
    ts._auftrag_schreiben(tmp_path, issue, args)
    text = (tmp_path / "Auftrag.md").read_text(encoding="utf-8")
    assert "\n## Prüf-Stufe\n" in text
    abschnitt = text.split("\n## Prüf-Stufe\n", 1)[1].split("\n## ", 1)[0]
    assert "pruef_stufe.py setzen %s " % TICKET in abschnitt
    assert "pruef_stufe.py herabsetzen %s " % TICKET in abschnitt
    assert "pruef_stufe.py vorschlagen" in abschnitt
    assert "halte_tafel.py handgriff … --fester-halt urteil" in abschnitt
    # nur EIN Abschnitt, und der Rollen-Leser bleibt unberuehrt
    assert text.count("\n## Prüf-Stufe\n") == 1
    assert "## Erster Schritt" in text


# --- W6: Anlass im echten erzeugten Auftrag, kein zusaetzlicher Stufen-Import ---
# Gefangene Fehler: PLAN-Ableitung fehlt/ist zu weit, Bedienzeile oder Formatierung fehlen.
# Bestand: test_auftrag_hat_abschnitt_pruef_stufe_mit_ticket_nummer prueft nur Titel T,
# weder Anlass-Befehl noch Titel-Muster oder Bedienzeile.

_W6_BEDIENZEILE = (
    "Den Anlass (`--anlass ziel-karte|initiative|neue-faehigkeit|reparatur`) ergänzt die Sitzung selbst, "
    "wenn das Ticket eine Initiative, Ziel-Karte oder neue Fähigkeit ist."
)
_W6_ANLASS_BEFEHL = r"--anlass (ziel-karte|initiative|neue-faehigkeit|reparatur) --dateien-aus"


def _w6_auftrag_abschnitt(tmp_path, monkeypatch, titel):
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    monkeypatch.setattr(ts, "_datei_ausschliessen", lambda ordner, name: None)
    args = types.SimpleNamespace(rolle=None, worktrees_dir=None)
    issue = {"number": TICKET, "title": titel, "body": "Ziel", "url": "u/issues/" + TICKET,
             "labels": []}
    ts._auftrag_schreiben(tmp_path, issue, args)
    text = (tmp_path / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("\n## Prüf-Stufe\n") == 1
    return text.split("\n## Prüf-Stufe\n", 1)[1].split("\n## ", 1)[0]


def test_w6_auftrag_titel_mit_plan_traegt_anlass_initiative(tmp_path, monkeypatch):
    abschnitt = _w6_auftrag_abschnitt(tmp_path, monkeypatch, "SYS-X-01 PLAN: Hauptplan")
    assert abschnitt.count("--anlass initiative --dateien-aus Auftrag.md") == 1
    assert "pruef_stufe.py vorschlagen" in abschnitt


@pytest.mark.parametrize("titel", ["SYS-X-01 W6: Aufwand als Hinweis",
    "SYS-FIXDIENST-01: Verweise auf … ziehen", "T"])
def test_w6_auftrag_titel_ohne_plan_hat_keinen_anlass_im_befehl(tmp_path, monkeypatch, titel):
    abschnitt = _w6_auftrag_abschnitt(tmp_path, monkeypatch, titel)
    assert not re.search(_W6_ANLASS_BEFEHL, abschnitt)
    assert "--reichweite kaum|initiative|uebergreifend --dateien-aus Auftrag.md" in abschnitt
    assert "Hinweis:" not in abschnitt


def test_w6_auftrag_initiative_ohne_plan_titel_hat_bedienzeile_aber_kein_anlass(tmp_path, monkeypatch):
    abschnitt = _w6_auftrag_abschnitt(
        tmp_path, monkeypatch, "SYS-PRUEFER-PLAN-01: Hauptplan Prüfer-Wahl und -Messung")
    assert not re.search(_W6_ANLASS_BEFEHL, abschnitt)
    assert _W6_BEDIENZEILE in abschnitt


@pytest.mark.parametrize("titel,erwartet", [
    ("SYS-REGELN-RICHTUNG-01 PLAN: Hauptplan …", "initiative"),
    ("SYS-REVIEWBOT-01 Plan: Hauptplan Review-Bot", "initiative"),
    ("RTS-BR S3-PLAN: Paralleler Bau …", "initiative"),
    ("SYS-KONTOWECHSEL-02-PLAN: Hauptplan Kontowechsel", "initiative"),
    ("SYS-FIXDIENST-01: Beispiel-Prüfung von landen folgt dem Plan-Umzug nicht", None),
    ("SYS-HALTE-TAFEL-01: Hauptplan-Nachzug Tafel-Stand", None),
    ("SYS-SICHTBARKEIT-01: Hauptplan prüfen und abschließen", None),
    ("BAUPLAN_X", None), ("planen", None), ("", None), (None, None),
])
def test_w6_anlass_muster_trifft_nur_plan_titel_mit_doppelpunkt(titel, erwartet):
    assert ts._pruef_anlass({"title": titel}) == erwartet
    assert ts._pruef_anlass({}) is None


def test_w6_abgeleiteter_anlass_ist_ein_gueltiger_wert_von_pruef_stufe():
    import pruef_stufe as ps

    assert ts._pruef_anlass({"title": "X PLAN: Y"}) in ps.ANLAESSE
    assert "import pruef_stufe" not in inspect.getsource(ts)


def test_w6_auftrag_traegt_den_satz_zum_anlass_ohne_neues_prozentzeichen(tmp_path, monkeypatch):
    abschnitt = _w6_auftrag_abschnitt(tmp_path, monkeypatch, "T")
    assert _W6_BEDIENZEILE in abschnitt
    assert "%" not in abschnitt
    assert "pruef_stufe.py setzen %s " % TICKET in abschnitt
    assert "pruef_stufe.py herabsetzen %s " % TICKET in abschnitt


# --- 2: der Starter reicht --pruef-stufe durch -------------------------------


def _starter_args():
    args = gs.build_parser().parse_args([])
    args.welle_id = args.set_id = "ticket-%s" % TICKET
    args.build_cli = "opencode"
    return args


def test_starter_reicht_pruef_stufe_nur_gesetzt_durch():
    args = _starter_args()
    assert "--pruef-stufe" not in gs._graph_kommando(args)
    args.pruef_stufe = "schwer"
    cmd = gs._graph_kommando(args)
    i = cmd.index("--pruef-stufe")
    assert cmd[i + 1] == "schwer"


def test_starter_lehnt_unbekannte_stufe_ab():
    with pytest.raises(SystemExit):
        gs.build_parser().parse_args(["--pruef-stufe", "extrem"])


def test_starter_nennt_stufe_in_der_fortsetz_zeile():
    args = _starter_args()
    args.pruef_stufe = "leicht"
    angaben = gs._fortsetz_angaben(args)
    i = angaben.index("--pruef-stufe")
    assert angaben[i + 1] == "leicht"


# --- 3: Hochstufung am Loeschungs-Tor ---------------------------------------


def test_hochstufung_bei_loeschung_schreibt_genau_eine_zeile(welt, capsys):
    state = {"welle_id": "ticket-%s" % TICKET}
    befund = _befund([{"pfad": "regeln/x.md", "status": "D",
                       "loeschung": True, "schnitt": False}])
    assert gp._pruef_stufe_hochstufen(state, befund) == "schwer"
    assert len(welt.kommentare) == 1
    assert welt.kommentare[0]["body"] == (
        "Prüf-Stufe: schwer · Grund: Löschungs-Tor berührt: Löschung regeln/x.md")
    # Audit W1-E3: der Helfer mutiert den Zustand NICHT — der Knoten nimmt den Wert in sein
    # Rueckgabe-Dict auf (nur das uebernimmt der Graph beim Checkpoint).
    assert "pruef_stufe" not in state
    assert "[PRÜF-STUFE] hochgestuft auf schwer: Löschungs-Tor berührt: Löschung regeln/x.md" \
        in capsys.readouterr().err
    # zweiter Durchlauf (Knoten laeuft beim Fortsetzen von vorn an): keine zweite Zeile
    assert gp._pruef_stufe_hochstufen(state, befund) == "schwer"
    assert len(welt.kommentare) == 1


def test_hochstufung_nennt_schnitt_und_mehrere_treffer(welt):
    state = {"welle_id": "ticket-%s" % TICKET}
    befund = _befund([{"pfad": "AGENTS.md", "status": "M",
                       "loeschung": False, "schnitt": True},
                      {"pfad": "regeln/y.md", "status": "D",
                       "loeschung": True, "schnitt": False}])
    assert gp._pruef_stufe_hochstufen(state, befund) == "schwer"
    assert welt.kommentare[0]["body"] == (
        "Prüf-Stufe: schwer · Grund: Löschungs-Tor berührt: Schnitt AGENTS.md, "
        "Löschung regeln/y.md")


def test_kein_schreiben_ohne_loeschung_oder_schnitt(welt):
    state = {"welle_id": "ticket-%s" % TICKET}
    assert gp._pruef_stufe_hochstufen(state, _befund([
        {"pfad": "regeln/x.md", "status": "M", "loeschung": False, "schnitt": False}])) is None
    assert welt.kommentare == []
    assert "pruef_stufe" not in state
    # ein git-Fehler (kein Treffer) schreibt ebenso nichts
    assert gp._pruef_stufe_hochstufen(state, {"fehler": "git weg", "treffer": [], "diff": ""}) is None
    assert welt.kommentare == []


def test_kein_schreiben_wenn_stufe_schon_schwer(welt):
    welt.kommentare.append({"body": "Prüf-Stufe: schwer · Grund: schon vorher",
                            "createdAt": "2026-11-18T09:00:00Z"})
    state = {"welle_id": "ticket-%s" % TICKET}
    assert gp._pruef_stufe_hochstufen(state, _befund([
        {"pfad": "regeln/x.md", "status": "D", "loeschung": True, "schnitt": False}])) == "schwer"
    assert len(welt.kommentare) == 1
    assert "pruef_stufe" not in state


def test_schreibfehler_stoppt_den_lauf_nicht(welt, capsys):
    welt.schreib_fehler = "Netz weg"
    state = {"welle_id": "ticket-%s" % TICKET}
    befund = _befund([{"pfad": "regeln/x.md", "status": "D",
                       "loeschung": True, "schnitt": False}])
    assert gp._pruef_stufe_hochstufen(state, befund) is None          # keine Exception
    assert welt.kommentare == []
    assert "pruef_stufe" not in state
    assert "[PRÜF-STUFE] ⚠ Hochstufung nicht geschrieben: " in capsys.readouterr().err


def test_ohne_ticket_kennung_wird_laut_gemeldet(welt, capsys):
    assert gp._pruef_stufe_hochstufen({"welle_id": "TEST-1"}, _befund([
        {"pfad": "regeln/x.md", "status": "D", "loeschung": True, "schnitt": False}])) is None
    assert welt.kommentare == []
    assert "keine Kennung ticket-<nr>" in capsys.readouterr().err


# --- 3b: der Knoten traegt die Hochstufung im Rueckgabe-Dict (Audit W1-E3) --


def _knoten_state(monkeypatch, befund):
    """Den Knoten ohne git/Halt-Aufruf fahren: Ort, Wurzel und Regel-Diff sind Attrappen."""
    monkeypatch.setattr(gp, "_regel_halt_ort", lambda state: True)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: WURZEL)
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda wurzel: befund)
    return {"welle_id": "ticket-%s" % TICKET}


def test_knoten_traegt_hochstufung_im_rueckgabe_dict(welt, monkeypatch):
    """Ein `state[...] =` ginge beim Checkpoint verloren: der Knoten gibt `pruef_stufe` zurueck."""
    befund = _befund([{"pfad": "regeln/x.md", "status": "D",
                       "loeschung": True, "schnitt": False}])
    state = _knoten_state(monkeypatch, befund)
    ergebnis = gp.antwort_halt_node(state)
    assert ergebnis["pruef_stufe"] == "schwer"
    assert state == {"welle_id": "ticket-%s" % TICKET}       # kein Ort-und-Stelle-Schreiben
    assert len(welt.kommentare) == 1
    assert welt.kommentare[0]["body"] == (
        "Prüf-Stufe: schwer · Grund: Löschungs-Tor berührt: Löschung regeln/x.md")


def test_knoten_ohne_loeschung_traegt_kein_pruef_stufe_feld(welt, monkeypatch):
    befund = _befund([{"pfad": "regeln/x.md", "status": "M",
                       "loeschung": False, "schnitt": False}])
    state = _knoten_state(monkeypatch, befund)
    ergebnis = gp.antwort_halt_node(state)
    assert "pruef_stufe" not in ergebnis
    assert welt.kommentare == []


# --- 4: kein Halt liest die Stufe -------------------------------------------


def test_kein_halt_liest_die_stufe():
    """Die Halt-Logik (Ort, Block, Frage) und `halte_tafel.py` kennen `pruef_stufe` nicht."""
    for fn in (gp._regel_halt_ort, gp._regel_diff_blockt, gp._regel_halt_frage):
        quelle = inspect.getsource(fn)
        assert "pruef_stufe" not in quelle, "%s liest die Stufe" % fn.__name__
    assert "pruef_stufe" not in (WURZEL / "scripts" / "halte_tafel.py").read_text(encoding="utf-8")
