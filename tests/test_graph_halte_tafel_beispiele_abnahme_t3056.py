# ruff: noqa: F811  (Fixtures kommen per monkeypatch, Tests nennen sie als Argument)
"""SYS-GRAPH-PFLEGE-01 · Welle SYS-GRAPH-PFLEGE-01-t3056 (Ticket #3056):
die Halte-Tafel fuer `h4` und `beispiele` am Bau-Graphen (`scripts/
graph_prototype_w_graph2.py`, `gp`) und am Starter (`scripts/graph_starter.py`,
`gs`).

**Tests vor dem Bau rot.** Die neuen Stellen gibt es vor dem Bau noch nicht
(`halte_tafel.tafel_gilt`, `halte_tafel.protokoll_schreiben(..., ausgabe=...)`,
`gp._rand_lesen`, `gp._regel_halt_noetig`, die Zustandsfelder `halte_h4` /
`halte_beispiele`, `--tafel-gilt`, `gs._regel_draft_loeschung` und der Absatz
der Detail-Regel). Diese Datei laedt trotzdem fehlerfrei: alles Neue wird erst
im Test ueber `_muss(..., ...)` geholt, eine fehlende Stelle meldet der eine
Test mit „fehlt noch: <Modul>.<Name>“. Die Gegenproben zu `an` bleiben gruen.

Beispiele (woertlich, schreibgeschuetzt):
 1. **Gegeben** Halt 4 steht auf `an` und der Zweig-Diff aendert eine Datei
    unter `regeln/`, **wenn** der Graph nach der Pruefung routet, **dann** geht
    es in den Antwort-Halt (Halt 4), und `go` ohne `--regel-go` endet benannt
    wie bisher.
 2. **Gegeben** Halt 4 steht auf `aus`, die Tafel gilt, und der Diff aendert nur
    eine bestehende Regel-Datei (keine Loeschung, Schnitt hoechstens 50 %),
    **wenn** der Graph nach der Pruefung routet, **dann** geht es direkt in den
    Abschluss ohne Halt, und vor dem Landen entsteht genau eine Protokoll-Zeile
    (Schluessel `h4`, Stellung `aus`).
 3. **Gegeben** Halt 4 steht auf `semi`, sonst wie Beispiel 2, **wenn** der
    Graph landet, **dann** traegt die Protokoll-Zeile die Stellung `semi`, und
    der Lauf haelt nicht an.
 4. **Gegeben** Halt 4 steht auf `aus`, aber der Diff loescht eine Regel-Datei
    oder kuerzt eine um mehr als 50 %, **wenn** der Graph routet, **dann** haelt
    er an (Halt 4) und oeffnet nur mit `--regel-go`, das `Loeschung <pfad>` bzw.
    `Schnitt <pfad>` nennt.
 5. **Gegeben** Halt 4 steht auf `aus`, aber der Diff ist nicht lesbar
    (git-Fehler), **wenn** der Graph routet, **dann** haelt er an (fail-closed),
    kein Protokoll, nichts gelandet.
 6. **Gegeben** der Starter laeuft ohne `CLAUDECODE` in der Umgebung oder die
    Tafel ist nicht lesbar, **wenn** Halt 4 auf `aus` stuende, **dann** gilt
    `an`: Graph und Starter halten wie bisher.
 7. **Gegeben** Halt 4 steht auf `aus`, die Tafel gilt, und der Plan nennt im
    Block „Beruehrte Dateien" einen Regel-Pfad, **wenn** der Starter ohne
    `--steuer-profil vor_bau` startet, **dann** startet er (kein Abbruch vor dem
    Graph-Start) und schreibt eine Protokoll-Zeile; bei `an` bleibt der Abbruch
    mit dem bisherigen Text.
 8. **Gegeben** Halt 4 steht auf `an` oder die Tafel gilt nicht, **wenn** der
    Starter mit `--fortsetzen go` aufgerufen wird, **dann** verhaelt er sich
    unveraendert und schreibt keine Protokoll-Zeile.
 9. **Gegeben** `beispiele` steht auf `an`, **wenn** der Graph die
    Beispiel-Abnahme vorlegt, **dann** ist die Vorlage unveraendert die
    Hans-Form `**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Pruefziffer
    <ziffer>`.
10. **Gegeben** `beispiele` steht auf `aus` und die Tafel gilt, **wenn** der
    Graph die Abnahme vorlegt, **dann** ist die Vorlage `**Abnahme:** Sitzung
    <JJJJ-MM-TT> · Halte-Tafel beispiele=aus · Zeile <Kommentar-Nr> ·
    Pruefziffer <ziffer>`, sie passt auf die Lese-Funktion in `gate_vorflug`,
    und die Frage verlangt kein Hans-Wort.
11. **Gegeben** `beispiele` steht auf `semi`, **wenn** der Graph die Abnahme
    vorlegt, **dann** endet die Vorlage mit ` · vorlaeufig`, und die Frage nennt
    den Befehl fuer die Protokoll-Zeile (Schluessel `beispiele`).
12. **Gegeben** `beispiele` steht auf `aus` und der Beispiel-Halt schreibt seine
    Spur am Ticket, **wenn** die Halte-Tafel die Spur liest, **dann** zaehlt sie
    nicht als Halt der Zeile `beispiele`.
13. **Gegeben** die Detail-Regel zur Halte-Tafel, **wenn** man ihren Abschnitt
    „Halte-Tafel" liest, **dann** steht dort der Satz zu Halt 4 „aus":
    Regel-aenderung zuerst als Entwurf mit sichtbarem Diff
    (Bilanz/Pull-Request), kein Hans-Go; Loeschung und Schnitt ueber 50 %
    bleiben Halt.
14. **Gegeben** Halt 4 steht auf `aus`, die Tafel gilt, und der Plan kuendigt im
    Block „Beruehrte Dateien" fuer einen Regel-Pfad eine Loeschung an (Zeile mit
    Zusatz `(loeschen)`) oder einen Schnitt ueber 50 % (Zusatz `(schnitt)`),
    **wenn** der Starter ohne `--regel-go` startet, **dann** bricht er vor dem
    Graph-Start ab wie bei `an`; mit `--regel-go`, das `Loeschung <pfad>` bzw.
    `Schnitt <pfad>` nennt, startet er.
15. **Gegeben** ein Lauf wartet am Regel-Halt (Start mit Halt 4 auf `an`, der
    Diff aendert nur eine bestehende Regel-Datei), und Halt 4 wird auf `aus`
    gestellt, **wenn** die Sitzung mit `--fortsetzen go` ohne `--regel-go`
    fortsetzt, **dann** loest sich der Halt, es entsteht genau eine
    Protokoll-Zeile (Schluessel `h4`, Stellung `aus`), und der Lauf geht zur
    Landung.

Kein echtes `gh`, kein Netz, kein echter `landen`-Lauf, kein echter Graph-/
Starter-Prozess; Git ist echt im Wegwerf-Ordner (`tmp_path`). Der Starter wird
in-process ueber `gs.main`/`gs._starte_lauf` gefahren (kein Kindprozess); der
Graph-Fortsetz-Weg ueber `gp.run` mit einer Attrappe der kompilierten Maschine.
"""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import gate_vorflug  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import graph_starter as gs  # noqa: E402
from _gh_kommentar_seiten import seiten_gh  # #5423: alte Lese-Attrappen als REST.
import halte_tafel  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt echte git-Diffs in temporaeren Repos, den "
                         "echten main()-Ausgang bis zum Antwort-Halt/Protokoll "
                         "und den echten run()-Fortsetz-Weg; genau diese "
                         "Prozess-, Git- und Faden-Grenze ist das Pruefziel",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

from subprocess import run as _echt_run  # noqa: E402  (vom spaeteren monkeypatch auf subprocess.run unberuehrt)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
from _prozess import schreibe_bau_auftrag  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


def _ECHT_RUN(cmd, *a, **kw):
    """Der echte Programmstart, ohne Fenster (Fenster-Verbot)."""
    zusatz = kw.pop("creationflags", 0)
    return _echt_run(cmd, *a, **kw, **verborgen_kwargs(zusatz))


_REGEL_DATEI = "regeln/beispiel-regel.md"
_DETAIL_REGEL = ("regeln/vor-jedem-bau-schritt-ueberhaupt/"
                 "regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md")
_PLAN_DOC = (_REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/" +
             "BAUPLAN_SYS-GRAPH-PLANPHASE-01.md")


# --------------------------------------------------------------------------- #
# Helfer
# --------------------------------------------------------------------------- #

@pytest.fixture(autouse=True)
def _orca_lookup_isoliert(monkeypatch):
    # Nur W-HT-8-Proben setzen ihren Lookup selbst; nie die echte Runner-Id nutzen.
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)


def _muss(modul, name):
    """Die neue Stelle holen; fehlt sie, ist DAS der Grund fuer den roten Test."""
    wert = getattr(modul, name, None)
    if wert is None:
        pytest.fail("fehlt noch: %s.%s (der Bauer legt die Stelle an)"
                    % (modul.__name__, name))
    return wert


def _mit_geltung(args):
    """Direktprobe: dieselbe explizite Entscheidung wie im echten Starter."""
    args._tafel_gilt = halte_tafel.tafel_gilt()
    return args


def _git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr or p.stdout
    return p


def _temp_repo(tmp_path, name="repo"):
    """Leeres Git-Repo mit `origin/main` auf dem Ausgangs-Commit."""
    repo = tmp_path / name
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    (repo / "anfang.txt").write_text("anfang\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Anfang")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def _regel_repo(tmp_path, name="repo", zeilen=10):
    """Repo, in dem `_REGEL_DATEI` eine BESTEHENDE Datei an `origin/main` ist."""
    repo = _temp_repo(tmp_path, name)
    pfad = repo / _REGEL_DATEI
    pfad.parent.mkdir(parents=True)
    pfad.write_text("".join("Zeile %d\n" % i for i in range(1, zeilen + 1)),
                    encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Regel-Datei")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def _regel_aendern(repo, text="Zeile eins\n" + "".join(
        "Zeile %d\n" % i for i in range(2, 11))):
    (repo / _REGEL_DATEI).write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Aenderung")


def _regel_loeschen(repo):
    _git(repo, "rm", "-q", _REGEL_DATEI)
    _git(repo, "commit", "-q", "-m", "geloescht")


def _landungs_state(**felder):
    """Zustand nach der Pruefung: Abschluss bereit, Landungs-Phase."""
    state = {
        "welle_id": "ticket-3056",
        "set_id": "ticket-3056",
        "produktiv": True,
        "build_returncode": 0,
        "test_returncode": 0,
        "test_gate_ok": True,
        "pruefen_returncode": 0,
        "pruefen_verdict": "GO",
        "pruefen_report": {"router_lektuere_noetig": False},
        "uebergabe_lauf": False,
        "halte_h4": "an",
        "halte_beispiele": "an",
    }
    state.update(felder)
    return state


def _hole(a, kw, name, pos):
    """Argument eines Naht-Aufrufs, positional oder als Keyword."""
    if name in kw:
        return kw[name]
    return a[pos] if len(a) > pos else None


class _Protokoll:
    """Ersatz fuer `halte_tafel.protokoll_schreiben`: zeichnet jede Zeile auf.

    `ereignisse` ist eine gemeinsame Reihenfolge-Liste (Beispiel 2: Protokoll
    VOR dem Landen). Ist `ausgabe_nr` gesetzt, traegt der Aufruf sie in ein
    uebergebenes `ausgabe`-Dict ein (Nahtvertrag `kommentar_nr`)."""

    def __init__(self, returncode=0, ereignisse=None, ausgabe_nr="777"):
        self.aufrufe = []
        self.returncode = returncode
        self.ereignisse = ereignisse
        self.ausgabe_nr = ausgabe_nr

    def __call__(self, *a, **kw):
        self.aufrufe.append((a, kw))
        if self.ereignisse is not None:
            self.ereignisse.append("protokoll")
        ausgabe = kw.get("ausgabe")
        if isinstance(ausgabe, dict):
            ausgabe.setdefault("kommentar_nr", self.ausgabe_nr)
        return self.returncode


class _FakeTicket:
    """Ersetzt `ts._gh`: Ticket-Text und Kommentare im Speicher."""

    def __init__(self):
        self.body = "# Ticket\n\n## Wartet auf Hans\nNichts\n"
        self.kommentare = []

    def __call__(self, *args):
        if args[:2] == ("issue", "view"):
            return json.dumps({"body": self.body})
        text = Path(args[args.index("--body-file") + 1]).read_text(
            encoding="utf-8")
        if args[:2] == ("issue", "edit"):
            self.body = text
        elif args[:2] == ("issue", "comment"):
            self.kommentare.append({"createdAt": "2026-11-29T10:00:00Z",
                                    "body": text})
        else:
            raise AssertionError(args)
        return ""


class _Landen:
    """Ersetzt den `landen`-Unterprozess; alles andere (git) bleibt echt."""

    def __init__(self, returncode=0, ereignisse=None):
        self.aufrufe = []
        self.returncode = returncode
        self.ereignisse = ereignisse

    def __call__(self, cmd, *a, **kw):
        namen = [str(c) for c in cmd]
        if any(n.endswith("ticket_sitzung.py") for n in namen):
            self.aufrufe.append(namen)
            if self.ereignisse is not None:
                self.ereignisse.append("landen")
            return SimpleNamespace(returncode=self.returncode)
        return _ECHT_RUN(cmd, *a, **kw)


def _landen_fake(monkeypatch, returncode=0, ereignisse=None):
    fake = _Landen(returncode, ereignisse)
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def _graph_rand(monkeypatch, repo):
    """Der Graph liest den Diff aus dem Wegwerf-Repo; Ticket #3056 liegt dort."""
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: str(repo))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("3056", None))
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)


def _einsetzen(vorlage, datum="2026-11-29", zeile_nr="777", ziffer="1234"):
    return (vorlage.replace("<JJJJ-MM-TT>", datum)
                   .replace("<Kommentar-Nr>", zeile_nr)
                   .replace("<ziffer>", ziffer))


def _argparse_kennt(modul, flag):
    """Reiner Formtest: kennt der Parser den Schalter? (kein SystemExit im Test)"""
    return any(flag in action.option_strings
               for action in modul._build_arg_parser()._actions)


# --------------------------------------------------------------------------- #
# Beispiel 1 — Halt 4 auf `an`: Regel-Datei im Diff haelt, `go` ohne
# `--regel-go` endet benannt. (Heute schon gruen — Gegenprobe.)
# --------------------------------------------------------------------------- #
# Beispiel 1: Gegeben Halt 4 steht auf `an` und der Zweig-Diff aendert eine
# Datei unter `regeln/`, wenn der Graph nach der Pruefung routet, dann geht es
# in den Antwort-Halt (Halt 4), und `go` ohne `--regel-go` endet benannt.

def test_beispiel_1_an_diff_haelt_und_go_ohne_regel_go_endet_benannt(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b1")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    state = _landungs_state(halte_h4="an")

    befund = gp._regel_diff_befund(str(repo))
    assert befund["fehler"] is None
    assert [t["pfad"] for t in befund["treffer"]] == [_REGEL_DATEI]
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN

    erg = gp._regel_halt_antwort(state, "go", befund)
    assert erg["antwort_halt_grund"]
    assert "Hans' Go fehlt" in erg["antwort_halt_grund"]


# --------------------------------------------------------------------------- #
# Beispiel 2 — Halt 4 auf `aus`, nur Aenderung: direkt in den Abschluss, genau
# eine Protokoll-Zeile (h4/aus), geschrieben VOR dem Landen.
# --------------------------------------------------------------------------- #
# Beispiel 2: Gegeben Halt 4 steht auf `aus`, die Tafel gilt, und der Diff
# aendert nur eine bestehende Regel-Datei (keine Loeschung, Schnitt hoechstens
# 50 %), wenn der Graph nach der Pruefung routet, dann geht es direkt in den
# Abschluss ohne Halt, und vor dem Landen entsteht genau eine Protokoll-Zeile
# (Schluessel `h4`, Stellung `aus`).

def test_beispiel_2_aus_aenderung_geht_in_abschluss_und_protokolliert_vor_landen(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b2")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    reihenfolge = []
    landen = _landen_fake(monkeypatch, 0, ereignisse=reihenfolge)
    proto = _Protokoll(ereignisse=reihenfolge)
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    state = _landungs_state(halte_h4="aus")

    befund = gp._regel_diff_befund(str(repo))
    assert befund["fehler"] is None
    assert befund["treffer"] and not any(
        t["loeschung"] or t["schnitt"] for t in befund["treffer"])
    noetig = _muss(gp, "_regel_halt_noetig")
    assert noetig(state, befund) is False
    assert gp._regel_diff_blockt(state) is False
    assert gp.route_nach_pruefung(state) == "abschluss_node"

    erg = gp.abschluss_node(state)
    assert erg.get("abschluss_ergebnis") == "gelandet"
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "ticket", 0) == "3056"
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == "aus"
    # "vor dem Landen": genau eine Zeile, und sie steht vor dem landen-Aufruf
    assert reihenfolge == ["protokoll", "landen"]
    assert len(landen.aufrufe) == 1
    assert erg.get("regel_protokoll_geschrieben") is True


def test_beispiel_2_zweiter_abschluss_schreibt_keine_zweite_zeile(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b2b")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    _landen_fake(monkeypatch, 0)
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erst = gp.abschluss_node(_landungs_state(halte_h4="aus"))
    assert len(proto.aufrufe) == 1
    assert erst.get("regel_protokoll_geschrieben") is True

    gp.abschluss_node(_landungs_state(halte_h4="aus",
                                      regel_protokoll_geschrieben=True))
    assert len(proto.aufrufe) == 1


def test_beispiel_2_protokoll_scheitert_abschluss_endet_benannt(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b2c")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    landen = _landen_fake(monkeypatch, 0)
    proto = _Protokoll(returncode=1)
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    state = _landungs_state(halte_h4="aus")

    erg = gp.abschluss_node(state)
    assert erg.get("abschluss_block_grund")
    assert erg.get("abschluss_ergebnis") != "gelandet"
    assert landen.aufrufe == []


def test_beispiel_2_an_schreibt_keine_protokoll_zeile(tmp_path, monkeypatch):
    """Bei `an` landet der Abschluss nach Hans' Go OHNE Protokoll-Zeile."""
    repo = _regel_repo(tmp_path, "b2an")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    _landen_fake(monkeypatch, 0)
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erg = gp.abschluss_node(_landungs_state(
        halte_h4="an", regel_go="2026-11-29 Hans-Go im Wortlaut"))
    assert erg.get("abschluss_ergebnis") == "gelandet"
    assert proto.aufrufe == []


# --------------------------------------------------------------------------- #
# Beispiel 3 — Halt 4 auf `semi`: Protokoll-Zeile traegt `semi`, kein Halt.
# --------------------------------------------------------------------------- #
# Beispiel 3: Gegeben Halt 4 steht auf `semi`, sonst wie Beispiel 2, wenn der
# Graph landet, dann traegt die Protokoll-Zeile die Stellung `semi`, und der
# Lauf haelt nicht an.

def test_beispiel_3_semi_aenderung_protokoll_zeile_semi_und_kein_halt(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b3")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    _landen_fake(monkeypatch, 0)
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    state = _landungs_state(halte_h4="semi")

    befund = gp._regel_diff_befund(str(repo))
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is False
    assert gp._regel_diff_blockt(state) is False
    assert gp.route_nach_pruefung(state) == "abschluss_node"

    erg = gp.abschluss_node(state)
    assert erg.get("abschluss_ergebnis") == "gelandet"
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == "semi"


# --------------------------------------------------------------------------- #
# Beispiel 4 — Halt 4 auf `aus`, aber Loeschung oder Schnitt > 50 %: Halt
# bleibt, `--regel-go` muss die Angabe nennen.
# --------------------------------------------------------------------------- #
# Beispiel 4: Gegeben Halt 4 steht auf `aus`, aber der Diff loescht eine
# Regel-Datei oder kuerzt eine um mehr als 50 %, wenn der Graph routet, dann
# haelt er an (Halt 4) und oeffnet nur mit `--regel-go`, das `Loeschung <pfad>`
# bzw. `Schnitt <pfad>` nennt.

def test_beispiel_4_aus_loeschung_haelt_und_verlangt_loeschung_angabe(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b4d")
    _regel_loeschen(repo)
    _graph_rand(monkeypatch, repo)
    state = _landungs_state(halte_h4="aus")

    befund = gp._regel_diff_befund(str(repo))
    assert [t["loeschung"] for t in befund["treffer"]] == [True]
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is True
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN

    ohne = gp._regel_halt_antwort(state, "go", befund)
    assert ohne["antwort_halt_grund"]
    assert "Hans' Go fehlt" in ohne["antwort_halt_grund"]

    mit = gp._regel_halt_antwort(
        {**state, "regel_go": "2026-11-29 Loeschung %s — Hans-Go" % _REGEL_DATEI},
        "go", befund)
    assert mit["antwort_halt_grund"] is None


def test_beispiel_4_aus_schnitt_ueber_50_prozent_haelt_und_verlangt_angabe(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b4s")
    (repo / _REGEL_DATEI).write_text("nur\nnoch\ndrei\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Schnitt")
    _graph_rand(monkeypatch, repo)
    state = _landungs_state(halte_h4="aus")

    befund = gp._regel_diff_befund(str(repo))
    assert [t["schnitt"] for t in befund["treffer"]] == [True]
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is True
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN

    ohne = gp._regel_halt_antwort(state, "go", befund)
    assert ohne["antwort_halt_grund"]
    assert "Hans' Go fehlt" in ohne["antwort_halt_grund"]

    mit = gp._regel_halt_antwort(
        {**state, "regel_go": "2026-11-29 Schnitt %s — Hans-Go" % _REGEL_DATEI},
        "go", befund)
    assert mit["antwort_halt_grund"] is None


@pytest.mark.parametrize("go_text", [
    "2026-11-29 Loeschung regeln/andere-regel.md — Hans-Go",  # falscher Pfad
    "2026-11-29 Loeschung — Hans-Go",                          # ohne Pfad
    "2026-11-29 Schnitt <pfad> — Hans-Go",                     # falsche Art
])
def test_beispiel_4_falsche_angabe_oeffnet_die_loeschung_nicht(
        tmp_path, monkeypatch, go_text):
    repo = _regel_repo(tmp_path, "b4n")
    _regel_loeschen(repo)
    _graph_rand(monkeypatch, repo)
    state = _landungs_state(halte_h4="aus")
    befund = gp._regel_diff_befund(str(repo))
    assert befund["treffer"][0]["loeschung"] is True

    erg = gp._regel_halt_antwort(
        {**state, "regel_go": go_text.replace("<pfad>", _REGEL_DATEI)},
        "go", befund)
    assert erg["antwort_halt_grund"]
    assert "Hans' Go fehlt" in erg["antwort_halt_grund"]


# --------------------------------------------------------------------------- #
# Beispiel 5 — Halt 4 auf `aus`, Diff nicht lesbar: fail-closed, kein
# Protokoll, nichts gelandet.
# --------------------------------------------------------------------------- #
# Beispiel 5: Gegeben Halt 4 steht auf `aus`, aber der Diff ist nicht lesbar
# (git-Fehler), wenn der Graph routet, dann haelt er an (fail-closed), kein
# Protokoll, nichts gelandet.

def test_beispiel_5_aus_git_fehler_haelt_ohne_protokoll(tmp_path, monkeypatch):
    kein_repo = tmp_path / "keinrepo"
    kein_repo.mkdir()
    _graph_rand(monkeypatch, kein_repo)
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    state = _landungs_state(halte_h4="aus")

    befund = gp._regel_diff_befund(str(kein_repo))
    assert befund["fehler"], "Verzeichnis ohne origin/main muss ein git-Fehler sein"
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is True
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN
    assert proto.aufrufe == []

    # auch ein formgueltiges --regel-go oeffnet den ungeklaerten Diff nicht
    erg = gp._regel_halt_antwort(
        {**state, "regel_go": "2026-11-29 Alles gut — Hans-Go"}, "go", befund)
    assert erg["antwort_halt_grund"]
    assert "nicht prüfbar" in erg["antwort_halt_grund"]


# --------------------------------------------------------------------------- #
# Beispiel 6 — ohne `CLAUDECODE` oder unlesbare Tafel gilt `an`.
# --------------------------------------------------------------------------- #
# Beispiel 6: Gegeben der Starter laeuft ohne `CLAUDECODE` in der Umgebung oder
# die Tafel ist nicht lesbar, wenn Halt 4 auf `aus` stuende, dann gilt `an`:
# Graph und Starter halten wie bisher.

def test_beispiel_6_tafel_gilt_nur_mit_claudecode(monkeypatch):
    gilt = _muss(halte_tafel, "tafel_gilt")
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    assert gilt() is False
    monkeypatch.setenv("CLAUDECODE", "1")
    assert gilt() is True


def test_beispiel_6_rand_lesen_ohne_ticket_und_unlesbar_ergibt_an(monkeypatch):
    """Ob die Tafel gilt, entscheidet der STARTER (er reicht `--tafel-gilt`
    weiter); der Graph prueft die Umgebung nicht selbst. Hier: ohne
    Ticket-Kennung und bei unlesbarer Tafel (gh liefert `(None, Grund)`) ist
    beides `an` (fail-closed)."""
    rand_lesen = _muss(gp, "_rand_lesen")
    monkeypatch.setenv("CLAUDECODE", "1")

    # ohne Ticket-Kennung: beides `an`
    assert rand_lesen(None) == {"h4": "an", "beispiele": "an"}

    # unlesbare Tafel ueber den ECHTEN Leser (`stellung` bleibt unveraendert;
    # der gh-Aufruf faellt aus): beides `an`
    monkeypatch.setattr(halte_tafel, "_gh", lambda *a, **k: (None, "Netz weg"))
    assert rand_lesen("3056") == {"h4": "an", "beispiele": "an"}


def test_beispiel_6_rand_lesen_meldung_ist_an_lesbar_kommt_durch(monkeypatch):
    """Eine Meldung aus dem Leser ist fail-closed `an`; eine lesbare Tafel
    liefert die Stellung durch."""
    rand_lesen = _muss(gp, "_rand_lesen")
    monkeypatch.setenv("CLAUDECODE", "1")

    # eine Meldung aus dem Leser: beides `an` (fail-closed)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", ["Hinweis"]))
    assert rand_lesen("3056") == {"h4": "an", "beispiele": "an"}

    # lesbare Tafel: die Stellung kommt durch (beide Schluessel gelesen)
    gelesen = []

    def stellung(nr, schluessel):
        gelesen.append(schluessel)
        return ("aus", "Ticket", [])

    monkeypatch.setattr(halte_tafel, "stellung", stellung)
    assert rand_lesen("3056") == {"h4": "aus", "beispiele": "aus"}
    assert sorted(gelesen) == ["beispiele", "h4"]


def test_beispiel_6_graph_main_liest_tafel_nur_mit_schalter(monkeypatch):
    """Der Lauf selbst benutzt den Leser: mit `--tafel-gilt` steht die frische
    Stellung im Start-Zustand, ohne den Schalter gilt `an` und es wird gar
    nicht gelesen."""
    if not _argparse_kennt(gp, "--tafel-gilt"):
        pytest.fail("fehlt noch: gp.main-Parser kennt --tafel-gilt "
                    "(der Bauer legt den Schalter an)")
    gelesen = []

    def rand_lesen(*a, **k):
        gelesen.append(a)
        return {"h4": "aus", "beispiele": "semi"}

    monkeypatch.setattr(gp, "_rand_lesen", rand_lesen)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "pruefe_schalter_invarianten", lambda s: (True, None))
    monkeypatch.setattr(gp, "pruefe_ticket_zweig", lambda s: (True, None))
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, None))
    zustand = {}

    def run_fangen(state_in, **k):
        zustand.update(state_in)
        # vollstaendiger Endzustand: main() wertet nach `run` Bau/Test/Pruefung
        # und den Abschluss aus (fehlende Felder waeren ein Test-Fehler).
        return {"welle_id": "ticket-3056", "set_id": "ticket-3056",
                "halte_h4": state_in.get("halte_h4"),
                "halte_beispiele": state_in.get("halte_beispiele"),
                "build_returncode": 0, "test_returncode": 0,
                "test_gate_ok": True, "test_commit_sha": "abc123",
                "test_output_tail": "", "pruefen_returncode": 0,
                "pruefen_verdict": "GO",
                "pruefen_report": {"router_lektuere_noetig": False},
                "abschluss_ergebnis": "gelandet", "abschluss_exit": 0}

    monkeypatch.setattr(gp, "run", run_fangen)
    basis = ["--welle-id", "ticket-3056", "--set-id", "ticket-3056",
             "--build-cli", "opencode", "--produktiv", "--fortsetzen", "go"]

    assert gp.main(basis + ["--tafel-gilt"]) == 0
    assert zustand["halte_h4"] == "aus"
    assert zustand["halte_beispiele"] == "semi"
    assert gelesen, "mit --tafel-gilt muss der Lauf den Tafel-Leser benutzen"

    zustand.clear()
    gelesen.clear()
    assert gp.main(basis) == 0
    assert zustand["halte_h4"] == "an"
    assert zustand["halte_beispiele"] == "an"
    assert gelesen == [], "ohne --tafel-gilt darf der Lauf nichts lesen"


def _starte_umgebung(tmp_path, monkeypatch, plan_text="# Plan\n"):
    """Ticket-Ordner + Plan-Doc + die fuenf Voll-Lauf-Angaben.

    Der Starter laeuft in-process ueber `gs.main`; `_starte_lauf` ist die
    Attrappe (kein Kindprozess)."""
    ticket = tmp_path / "tickets" / "3056"
    (ticket / _PLAN_DOC).parent.mkdir(parents=True, exist_ok=True)
    (ticket / _PLAN_DOC).write_text(plan_text, encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(ticket))
    monkeypatch.setattr(gs, "_ticket_identitaet",
                        lambda: ("3056", "ticket-3056"))
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))
    monkeypatch.setattr(gs, "_lebender_lauf", lambda *a, **k: None)
    # Wie _faden_mit_teil in test_graph_starter: der ersetzte Graph-Prozess
    # hat beim Fortsetzen einen lesbaren Faden mit vollstaendigem Bau-Paar.
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": ["build_node"],
        "werte": {"teil": None, "build_cli": "opencode",
                  "build_model": "opencode-go/deepseek-v4.1-flash"}, "halt_art": None})
    calls = []

    def starten(argv, python, log_pfad):
        calls.append(list(argv))
        return gs.LaufStart(4242, None)

    monkeypatch.setattr(gs, "_starte_lauf", starten)
    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = ["--plan-doc", _PLAN_DOC, "--plan-modell", "m",
            "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
            "--build-task-file", str(task), "--prompt-file", str(prompt),
            "--build-out-dir", str(bau), "--test-path", str(bau / "tests"),
            "--konzept-doc", "keins", "--hauptplan-doc", str(prompt)]
    return argv, calls


def test_beispiel_6_starter_reicht_tafel_gilt_nur_bei_geltung_weiter(
        tmp_path, monkeypatch):
    """Der Starter reicht `--tafel-gilt` weiter — auch beim Fortsetzen."""
    argv, calls = _starte_umgebung(tmp_path, monkeypatch)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    monkeypatch.setenv("CLAUDECODE", "1")

    assert gs.main(argv + ["--fortsetzen", "go"]) == 0
    assert len(calls) == 1, calls
    assert "--tafel-gilt" in calls[0]

    monkeypatch.delenv("CLAUDECODE", raising=False)
    assert gs.main(argv + ["--fortsetzen", "go"]) == 0
    assert len(calls) == 2, calls
    assert "--tafel-gilt" not in calls[1]


@pytest.mark.parametrize("fortsetzen", [None, "go"])
@pytest.mark.parametrize("weg", ["claude", "codex", "pi", "opencode", "runtime",
                                 "id_fremd", "worktree_fremd", "mehrdeutig", "ausfall"])
def test_wht8_starter_eine_identitaet_fuer_beide_konsumenten(
        tmp_path, monkeypatch, fortsetzen, weg):
    import orca_ticket
    from test_halte_tafel_rand_t3056 import _orca_show
    argv, starts = _starte_umgebung(tmp_path, monkeypatch, _PLAN_MIT_REGEL)
    argv += ["--steuer-profil", "vor_bau"]
    if fortsetzen is not None:
        argv += ["--fortsetzen", fortsetzen]
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    if weg == "claude":
        monkeypatch.setenv("CLAUDECODE", "")
    elif weg != "runtime":
        monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "probe-id")
    aufrufe, protokolle, vorflug_werte, kommando_werte = [], [], [], []
    def show(self, *args, **kwargs):
        aufrufe.append((args, kwargs))
        assert weg not in ("claude", "runtime")
        if weg == "ausfall":
            raise orca_ticket.OrcaAusfall("keine Antwort")
        daten = _orca_show(gs.REPO_ROOT, weg if weg in ("codex", "pi", "opencode") else "codex")
        if weg == "id_fremd":
            daten["orcaSessionId"] = "fremd"
        elif weg == "worktree_fremd":
            daten["places"][0]["worktreeId"] = "repo::" + str(tmp_path / "fremd")
        elif weg == "mehrdeutig":
            daten["places"].append(dict(daten["places"][0]))
        return daten
    monkeypatch.setattr(orca_ticket.Naht, "orca", show)
    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=aus beispiele=semi"}]}), None
        if args[:2] == ["issue", "comment"]:
            protokolle.append(eingabe)
        return "https://github.com/o/r/issues/3056#issuecomment-123", None
    monkeypatch.setattr(halte_tafel, "_gh", seiten_gh(gh))  # #5423
    vorflug, kommando = gs._vorflug_regel_draft, gs._graph_kommando
    def draft(args, teil):
        vorflug_werte.append(args._tafel_gilt)
        result = vorflug(args, teil)
        # Die Identitaet darf nach dem Vorflug nicht erneut aus der Umgebung
        # bestimmt werden (abgekoppelter Starter verliert sie ebenfalls).
        monkeypatch.delenv("CLAUDECODE", raising=False)
        monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
        return result
    def cmd(args):
        kommando_werte.append(args._tafel_gilt)
        return kommando(args)
    monkeypatch.setattr(gs, "_vorflug_regel_draft", draft)
    monkeypatch.setattr(gs, "_graph_kommando", cmd)
    assert gs.main(argv) == 0
    gilt = weg in ("claude", "codex", "pi", "opencode")
    assert vorflug_werte == kommando_werte == [gilt]
    assert len(starts) == 1
    assert ("--tafel-gilt" in starts[0]) is gilt
    assert len(protokolle) == int(gilt and fortsetzen is None)
    assert len(aufrufe) == int(weg not in ("claude", "runtime"))
    if aufrufe:
        assert aufrufe == [(("agent", "show", "orca_session_id:probe-id"),
                            {"zeit": ts.STARTER_ABFRAGE_ZEIT})]
    # Der wirkliche Graph-Rand bekommt dieselbe Geltung; ohne Freigabe kein gh.
    assert gp._rand_lesen("3056", gilt=gilt) == {
        "h4": "aus" if gilt else "an", "beispiele": "semi" if gilt else "an"}


def test_wht8_starter_fortsetzen_prueft_identitaet_neu(tmp_path, monkeypatch):
    import orca_ticket
    from test_halte_tafel_rand_t3056 import _orca_show
    argv, starts = _starte_umgebung(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "probe-id")
    aufrufe = []
    def show(self, *args, **kwargs):
        aufrufe.append(args)
        return _orca_show(gs.REPO_ROOT if len(aufrufe) == 1 else tmp_path / "fremd", "pi")
    monkeypatch.setattr(orca_ticket.Naht, "orca", show)
    assert gs.main(argv) == 0
    assert gs.main(argv + ["--fortsetzen", "go"]) == 0
    assert len(aufrufe) == 2
    assert "--tafel-gilt" in starts[0]
    assert "--tafel-gilt" not in starts[1]


# --------------------------------------------------------------------------- #
# Beispiel 7 — Starter-Draft-Go bei `aus`: kein Abbruch, eine Protokoll-Zeile.
# --------------------------------------------------------------------------- #
# Beispiel 7: Gegeben Halt 4 steht auf `aus`, die Tafel gilt, und der Plan nennt
# im Block „Beruehrte Dateien" einen Regel-Pfad, wenn der Starter ohne
# `--steuer-profil vor_bau` startet, dann startet er (kein Abbruch vor dem
# Graph-Start) und schreibt eine Protokoll-Zeile; bei `an` bleibt der Abbruch
# mit dem bisherigen Text.

_PLAN_MIT_REGEL = ("# BAUPLAN\n\n<!-- reno:dateien -->\n"
                   "`" + _REGEL_DATEI + "`\n<!-- /reno:dateien -->\n")


def _starter_rig(tmp_path, monkeypatch, plan_text=_PLAN_MIT_REGEL):
    (tmp_path / _ort_wurzeln.REL_VORHABEN / "bauplaene").mkdir(parents=True,
                                                          exist_ok=True)
    plan_rel = _REL_VORHABEN + "/bauplaene/BAUPLAN_TAFEL.md"
    (tmp_path / plan_rel).write_text(plan_text, encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    monkeypatch.setattr(gs, "_ticket_identitaet",
                        lambda: ("3056", "ticket-3056"))
    return SimpleNamespace(fortsetzen=None, steuer_profil=None,
                           plan_doc=[plan_rel], plan_docs_from=None,
                           build_task_file=None, regel_go=None)


@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_beispiel_7_aus_und_semi_tafel_gilt_startet_und_protokolliert(
        tmp_path, monkeypatch, stellung):
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: (stellung, "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erg = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert erg is None
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "ticket", 0) == "3056"
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == stellung
    # die Protokoll-Nummer aus `gh issue comment` wird zurueckgetragen
    ausgabe = kw.get("ausgabe")
    if isinstance(ausgabe, dict):
        assert ausgabe.get("kommentar_nr") == "777"


def test_beispiel_7_an_bricht_ab_wie_bisher(tmp_path, monkeypatch):
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("an", "Grundstellung", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erg = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert erg and "Regel-Datei im Plan/Auftrag" in erg
    assert "vor_bau" in erg
    assert proto.aufrufe == []


def test_beispiel_7_ohne_tafel_geltung_bricht_ab_wie_an(tmp_path, monkeypatch):
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erg = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert erg and "Regel-Datei im Plan/Auftrag" in erg
    assert proto.aufrufe == []


def test_beispiel_7_ohne_ticket_kennung_bricht_ab_wie_an(tmp_path, monkeypatch):
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    def _kein_ticket():
        raise gs.TicketOrdnerFehler("kein Ticket-Ordner")

    monkeypatch.setattr(gs, "_ticket_identitaet", _kein_ticket)
    erg = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert erg and "Regel-Datei im Plan/Auftrag" in erg
    assert proto.aufrufe == []


def test_beispiel_7_unlesbare_tafel_bricht_ab_wie_an(tmp_path, monkeypatch):
    """Unlesbar ist kein `aus`: der Leser meldet `an` plus Meldung."""
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("an", "Grundstellung",
                                                ["Tafel nicht lesbar"]))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    erg = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert erg and "Regel-Datei im Plan/Auftrag" in erg
    assert proto.aufrufe == []


def test_beispiel_7_starter_main_startet_bei_aus_und_protokolliert(
        tmp_path, monkeypatch):
    """Der echte Starter-Weg (nicht nur die Vorflug-Funktion): bei `aus`
    startet `gs.main` den Graphen (der Start-Aufruf kommt) und schreibt genau
    eine Protokoll-Zeile; bei `an` bleibt der Abbruch vor dem Graph-Start."""
    argv, calls = _starte_umgebung(tmp_path, monkeypatch, _PLAN_MIT_REGEL)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    assert gs.main(argv) == 0
    assert len(calls) == 1, calls
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == "aus"

    # Gegenprobe `an`: Abbruch vor dem Graph-Start, keine Protokoll-Zeile
    argv2, calls2 = _starte_umgebung(tmp_path / "an", monkeypatch,
                                     _PLAN_MIT_REGEL)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("an", "Grundstellung", []))
    proto2 = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto2)
    assert gs.main(argv2) == 2
    assert calls2 == []
    assert proto2.aufrufe == []


# --------------------------------------------------------------------------- #
# Beispiel 8 — `--fortsetzen go`: unveraendert, keine Protokoll-Zeile.
# --------------------------------------------------------------------------- #
# Beispiel 8: Gegeben Halt 4 steht auf `an` oder die Tafel gilt nicht, wenn der
# Starter mit `--fortsetzen go` aufgerufen wird, dann verhaelt er sich
# unveraendert und schreibt keine Protokoll-Zeile.

@pytest.mark.parametrize("claudecode,stellung", [
    ("1", "an"),      # Halt 4 auf `an`
    (None, "aus"),    # Tafel gilt nicht (ohne CLAUDECODE)
])
def test_beispiel_8_fortsetzen_unveraendert_keine_protokoll_zeile(
        tmp_path, monkeypatch, claudecode, stellung):
    args = _starter_rig(tmp_path, monkeypatch)
    args.fortsetzen = "go"
    if claudecode is None:
        monkeypatch.delenv("CLAUDECODE", raising=False)
    else:
        monkeypatch.setenv("CLAUDECODE", claudecode)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: (stellung, "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    assert gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]}) is None
    assert proto.aufrufe == []


def test_beispiel_8_fortsetzen_startet_ohne_protokoll_zeile(
        tmp_path, monkeypatch):
    """Der echte Starter-Weg beim Fortsetzen: Regel-Pfad im Plan, aber kein
    Vorflug-Abbruch und keine Protokoll-Zeile (der Bau-Einstieg fiel frueher)."""
    argv, calls = _starte_umgebung(tmp_path, monkeypatch, _PLAN_MIT_REGEL)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("an", "Grundstellung", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    assert gs.main(argv + ["--fortsetzen", "go"]) == 0
    assert len(calls) == 1, calls
    assert proto.aufrufe == []
    assert "--tafel-gilt" in calls[0]   # Geltung reist auch beim Fortsetzen mit


# --------------------------------------------------------------------------- #
# Beispiel 9 — `beispiele` auf `an`: Vorlage unveraendert die Hans-Form.
# --------------------------------------------------------------------------- #
# Beispiel 9: Gegeben `beispiele` steht auf `an`, wenn der Graph die
# Beispiel-Abnahme vorlegt, dann ist die Vorlage unveraendert die Hans-Form
# `**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Pruefziffer <ziffer>`.

def test_beispiel_9_an_vorlage_ist_die_hans_form():
    state = {"welle_id": "ticket-3056", "beispiel_abnahme_ziffer": "1234",
             "halte_beispiele": "an"}
    vorlage = gp._beispiel_halt_frage(state)["abnahme_zeile_vorlage"]
    # "unveraendert": die ganze Zeichenkette, nicht nur Anfang und Ziffer
    assert vorlage == ("**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>\" "
                       "· Prüfziffer 1234")
    zeile = _einsetzen(vorlage)
    m = gate_vorflug._BEISPIEL_ABNAHME_ZEILE_RE.match(zeile)
    assert m, zeile
    assert m.group("datum") == "2026-11-29"
    assert m.group("ziffer") == "1234"


# --------------------------------------------------------------------------- #
# Beispiel 10 — `beispiele` auf `aus`: Sitzungs-Form, Frage ohne Hans-Wort.
# --------------------------------------------------------------------------- #
# Beispiel 10: Gegeben `beispiele` steht auf `aus` und die Tafel gilt, wenn der
# Graph die Abnahme vorlegt, dann ist die Vorlage `**Abnahme:** Sitzung
# <JJJJ-MM-TT> · Halte-Tafel beispiele=aus · Zeile <Kommentar-Nr> ·
# Pruefziffer <ziffer>`, sie passt auf die Lese-Funktion in `gate_vorflug`, und
# die Frage verlangt kein Hans-Wort.

def test_beispiel_10_aus_sitzungsform_und_frage_ohne_hans_wort(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    state = {"welle_id": "ticket-3056", "beispiel_abnahme_ziffer": "1234",
             "halte_beispiele": "aus"}
    frage = gp._beispiel_halt_frage(state)
    vorlage = frage["abnahme_zeile_vorlage"]
    assert vorlage.startswith("**Abnahme:** Sitzung <JJJJ-MM-TT> · ")
    assert "Halte-Tafel beispiele=aus" in vorlage
    zeile = _einsetzen(vorlage)
    assert "· vorläufig" not in zeile
    m = gate_vorflug._BEISPIEL_ABNAHME_SITZUNG_RE.match(zeile)
    assert m, zeile
    assert m.group("stellung") == "aus"
    assert m.group("zeile") == "777"
    assert m.group("ziffer") == "1234"
    assert m.group("vorl") is None
    assert "halte_tafel.py protokoll" in frage["frage"]
    assert "--schluessel beispiele" in frage["frage"]
    assert "--stellung aus" in frage["frage"]
    # "verlangt kein Hans-Wort": keine Hans-Go-Forderung; die Sitzung nimmt ab
    # (der Satz „kein Hans-Wort nötig" darf „Hans" nennen — geprueft wird die
    # Forderung, nicht das Vorkommen des Namens).
    assert "Sitzung" in frage["frage"]
    assert "Hans' Go" not in frage["frage"]
    assert "Hans-Go" not in frage["frage"]


def test_beispiel_10_protokoll_nr_kommt_aus_der_gh_antwort(monkeypatch):
    """Die Sitzungs-Vorlage braucht die Kommentar-Nr — `protokoll_schreiben`
    traegt sie ueber `ausgabe` aus der `gh issue comment`-URL zurueck."""
    import inspect
    if "ausgabe" not in inspect.signature(
            halte_tafel.protokoll_schreiben).parameters:
        pytest.fail("fehlt noch: halte_tafel.protokoll_schreiben(..., ausgabe=...)")
    aufrufe = []

    def gh(args, zeit, eingabe=None):
        aufrufe.append(list(args))
        if args[:2] == ["issue", "comment"]:
            return ("https://github.com/o/r/issues/3056#issuecomment-12345", None)
        return ("", None)

    monkeypatch.setattr(halte_tafel, "_gh", gh)
    ausgabe = {}
    rc = halte_tafel.protokoll_schreiben(
        "3056", "beispiele", "aus", "Frage", "Wahl", "Grund",
        "Rückholweg", halte_tafel.GEGENCHECK_ENTFAELLT, ausgabe=ausgabe)
    assert rc == 0
    assert ausgabe.get("kommentar_nr") == "12345"
    assert any(a[:2] == ["issue", "comment"] for a in aufrufe)


# --------------------------------------------------------------------------- #
# Beispiel 11 — `beispiele` auf `semi`: Vorlage endet mit ` · vorläufig`.
# --------------------------------------------------------------------------- #
# Beispiel 11: Gegeben `beispiele` steht auf `semi`, wenn der Graph die Abnahme
# vorlegt, dann endet die Vorlage mit ` · vorlaeufig`, und die Frage nennt den
# Befehl fuer die Protokoll-Zeile (Schluessel `beispiele`).

def test_beispiel_11_semi_vorlaeufig_und_frage_nennt_befehl(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    state = {"welle_id": "ticket-3056", "beispiel_abnahme_ziffer": "1234",
             "halte_beispiele": "semi"}
    frage = gp._beispiel_halt_frage(state)
    vorlage = frage["abnahme_zeile_vorlage"]
    zeile = _einsetzen(vorlage)
    assert zeile.rstrip().endswith("· vorläufig")
    m = gate_vorflug._BEISPIEL_ABNAHME_SITZUNG_RE.match(zeile)
    assert m, zeile
    assert m.group("stellung") == "semi"
    assert m.group("vorl")
    assert "halte_tafel.py protokoll" in frage["frage"]
    assert "--schluessel beispiele" in frage["frage"]
    assert "--stellung semi" in frage["frage"]
    # kein Hans-Go verlangt (das Wort „Hans" in „kein Hans-Wort nötig" ist ok)
    assert "Hans' Go" not in frage["frage"]
    assert "Hans-Go" not in frage["frage"]


# --------------------------------------------------------------------------- #
# Beispiel 12 — `beispiele` auf `aus`: die Spur zaehlt nicht als Halt.
# --------------------------------------------------------------------------- #
# Beispiel 12: Gegeben `beispiele` steht auf `aus` und der Beispiel-Halt
# schreibt seine Spur am Ticket, wenn die Halte-Tafel die Spur liest, dann
# zaehlt sie nicht als Halt der Zeile `beispiele`.

def _main_zum_beispiel_halt(tmp_path, monkeypatch, halte_beispiele):
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task, "Fixture-Bau")
    frage = {"anlass": gp.BEISPIEL_HALT_ANLASS, "frage": "Abnehmen?"}
    final = {"welle_id": "ticket-3056",
             "halte_beispiele": halte_beispiele,
             "__interrupt__": [SimpleNamespace(value=frage)]}
    monkeypatch.setattr(gp, "run", lambda *a, **k: final)
    monkeypatch.setattr(gp, "bau_go_wartet", lambda s: True)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_checkpoint_db_pfad", lambda pfad: str(pfad))
    return gp.main(["--welle-id", "ticket-3056", "--set-id", "ticket-3056",
                    "--produktiv",
                    "--build-cli", "opencode", "--build-model", "m",
                    "--build-task-file", str(task),
                    "--build-out-dir", str(tmp_path),
                    "--test-path", str(tmp_path / "tests"),
                    "--native", "claude", "--prompt-file", str(task),
                    "--workspace-root", str(tmp_path),
                    "--checkpoint-db", str(tmp_path / "cp.sqlite"),
                    "--fortsetzen", "go"])


@pytest.mark.parametrize("stellung", ["aus", "semi"])
def test_beispiel_12_aus_und_semi_keine_stopp_zeile_aber_lauf_marker(
        tmp_path, monkeypatch, capsys, stellung):
    fake = _FakeTicket()
    monkeypatch.setattr(ts, "_gh", fake)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: str(tmp_path))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner",
                        lambda wurzel: ("3056", None))

    assert _main_zum_beispiel_halt(tmp_path, monkeypatch, stellung) == 2
    aus = capsys.readouterr()
    text = aus.out + aus.err
    # Die Spur am Ticket wird NICHT als Halt der Zeile `beispiele` gelesen:
    # was immer der Aufrufer schreibt (nichts oder eine anders gekennzeichnete
    # Zeile), der ECHTE Leser darf daraus keinen `beispiele`-Halt machen. Eine
    # `Stopp (`-Zeile waere die eine Form, die er sicher zaehlt — sie darf bei
    # `aus`/`semi` nicht entstehen (Plan E4).
    assert all("Stopp (" not in k["body"] for k in fake.kommentare), \
        fake.kommentare
    halte = halte_tafel._halte_in(fake.kommentare, "2026-11-01")
    assert [h for h in halte if h[2] == "beispiele"] == []
    # ... aber der Halt wurde verarbeitet: der Lauf-Marker steht im Log
    assert "[LAUF-ZUSATZ] halt=Beispiel-Abnahme offen" in text, text


def test_beispiel_12_an_spur_ergibt_schluessel_beispiele(
        tmp_path, monkeypatch, capsys):
    fake = _FakeTicket()
    monkeypatch.setattr(ts, "_gh", fake)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: str(tmp_path))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner",
                        lambda wurzel: ("3056", None))

    assert _main_zum_beispiel_halt(tmp_path, monkeypatch, "an") == 2
    capsys.readouterr()
    assert len(fake.kommentare) == 1
    assert fake.kommentare[0]["body"].startswith("Stopp (Beispiel-Abnahme offen)")
    halte = halte_tafel._halte_in(fake.kommentare, "2026-11-01")
    assert [h[2] for h in halte] == ["beispiele"]


# --------------------------------------------------------------------------- #
# Beispiel 13 — der Absatz zu `h4` in der Detail-Regel.
# --------------------------------------------------------------------------- #
# Beispiel 13: Gegeben die Detail-Regel zur Halte-Tafel, wenn man ihren
# Abschnitt „Halte-Tafel" liest, dann steht dort der Satz zu Halt 4 „aus":
# Regel-aenderung zuerst als Entwurf mit sichtbarem Diff (Bilanz/Pull-Request),
# kein Hans-Go; Loeschung und Schnitt ueber 50 % bleiben Halt.

def test_beispiel_13_detail_regel_traegt_den_absatz_zu_h4():
    text = (Path(_ort_wurzeln.arbeitsbaum()) / _DETAIL_REGEL).read_text(encoding="utf-8")
    ueberschrift = "## Halte-Tafel (Ticket-Sitzung im Chat)"
    start = text.index(ueberschrift)
    rest = text[start + len(ueberschrift):]
    ende = rest.find("\n## ")
    abschnitt = rest if ende < 0 else rest[:ende]

    assert "**`h4` und Erst-Entwurf:**" \
        in abschnitt
    assert ("Die Regeländerung wird zuerst als Entwurf mit sichtbarem Diff "
            "ausgewiesen (Bilanz/Pull-Request), ohne Hans-Go") in abschnitt
    assert ("Löschung statt Verschiebung und Schnitt über 50 % bleiben in jeder "
            "Stellung Halt (Löschungs-Tor)") in abschnitt
    # B1 (#4395): die feste Löschungsausnahme hängt nicht an der Tafel-Stellung.
    assert ("ausgenommen von der Löschung sind die Fälle der Halte-Liste (2): "
            "eigene, nie versionierte Wegwerf-Dateien im eigenen Ticket-Ordner "
            "und die Räum-Orte laut `regel_raeum_orte`") in abschnitt


# --------------------------------------------------------------------------- #
# Beispiel 14 — Loeschung/Schnitt im `reno:dateien`-Block: Abbruch wie `an`,
# `--regel-go` oeffnet (nur mit richtiger Art und richtigem Pfad).
# --------------------------------------------------------------------------- #
# Beispiel 14: Gegeben Halt 4 steht auf `aus`, die Tafel gilt, und der Plan
# kuendigt im Block „Beruehrte Dateien" fuer einen Regel-Pfad eine Loeschung an
# (Zeile mit Zusatz `(loeschen)`) oder einen Schnitt ueber 50 % (Zusatz
# `(schnitt)`), wenn der Starter ohne `--regel-go` startet, dann bricht er vor
# dem Graph-Start ab wie bei `an`; mit `--regel-go`, das `Loeschung <pfad>`
# bzw. `Schnitt <pfad>` nennt, startet er.

@pytest.mark.parametrize("marke,angabe", [
    ("löschen", "Löschung"),
    ("loeschen", "Löschung"),
    ("schnitt", "Schnitt"),
])
def test_beispiel_14_aus_gekennzeichnete_zeile_bricht_ab_und_regel_go_oeffnet(
        tmp_path, monkeypatch, marke, angabe):
    plan = ("# BAUPLAN\n\n<!-- reno:dateien -->\n%s (%s)\n"
            "<!-- /reno:dateien -->\n" % (_REGEL_DATEI, marke))
    args = _starter_rig(tmp_path, monkeypatch, plan)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    # ohne --regel-go: Abbruchtext wie bei `an`
    an_args = _starter_rig(tmp_path, monkeypatch, plan)
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("an", "Grundstellung", []))
    text_an = gs._vorflug_regel_draft(_mit_geltung(an_args), {"laeuft": ["bau"]})
    assert text_an

    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    text_aus = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert text_aus == text_an
    assert proto.aufrufe == []

    # mit der ausdruecklichen Angabe (volle Go-Form des Graphen) startet er
    args.regel_go = "2026-11-29 %s %s — Hans-Go" % (angabe, _REGEL_DATEI)
    assert gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]}) is None


@pytest.mark.parametrize("marke,regel_go", [
    ("löschen", "2026-11-29 Löschung regeln/andere-regel.md — Hans-Go"),
    ("loeschen", "2026-11-29 Löschung regeln/andere-regel.md — Hans-Go"),
    ("schnitt", "2026-11-29 Löschung <pfad> — Hans-Go"),
    ("löschen", "2026-11-29 Schnitt <pfad> — Hans-Go"),
])
def test_beispiel_14_falsche_angabe_bricht_weiter_ab(
        tmp_path, monkeypatch, marke, regel_go):
    """Ein allgemeines, falsch adressiertes oder falsch benanntes Go oeffnet
    den angekuendigten Loeschungs-/Schnitt-Pfad NICHT."""
    plan = ("# BAUPLAN\n\n<!-- reno:dateien -->\n%s (%s)\n"
            "<!-- /reno:dateien -->\n" % (_REGEL_DATEI, marke))
    args = _starter_rig(tmp_path, monkeypatch, plan)
    args.regel_go = regel_go.replace("<pfad>", _REGEL_DATEI)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    text = gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]})
    assert text and "Regel-Datei im Plan/Auftrag" in text
    assert proto.aufrufe == []


def test_beispiel_14_aus_unmarkierte_zeile_startet_mit_protokoll(
        tmp_path, monkeypatch):
    args = _starter_rig(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    assert gs._vorflug_regel_draft(_mit_geltung(args), {"laeuft": ["bau"]}) is None
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == "aus"


@pytest.mark.parametrize("marke,angabe", [
    ("löschen", "Löschung"),
    ("loeschen", "Löschung"),
    ("schnitt", "Schnitt"),
])
def test_beispiel_14_starter_main_bricht_ab_und_regel_go_startet(
        tmp_path, monkeypatch, marke, angabe):
    """Der echte Starter-Weg: mit angekuendigter Loeschung/Schnitt bricht
    `gs.main` bei `aus` VOR dem Graph-Start ab; `--regel-go` mit der richtigen
    Art und dem richtigen Pfad laesst ihn starten."""
    plan = ("# BAUPLAN\n\n<!-- reno:dateien -->\n%s (%s)\n"
            "<!-- /reno:dateien -->\n" % (_REGEL_DATEI, marke))
    argv, calls = _starte_umgebung(tmp_path, monkeypatch, plan)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(halte_tafel, "stellung",
                        lambda nr, schluessel: ("aus", "Ticket", []))
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)

    # ohne --regel-go: Abbruch vor dem Graph-Start (wie bei `an`)
    assert gs.main(argv) == 2
    assert calls == []
    assert proto.aufrufe == []

    # mit der ausdruecklichen Angabe (Form des Graphen): der Start laeuft
    assert gs.main(argv + ["--regel-go", "2026-11-29 %s %s — Hans-Go"
                           % (angabe, _REGEL_DATEI)]) == 0
    assert len(calls) == 1, calls


# --------------------------------------------------------------------------- #
# Beispiel 15 — Wartezustand: `an` -> `aus` loest den Halt, genau eine
# Protokoll-Zeile; Loeschung haelt weiter.
# --------------------------------------------------------------------------- #
# Beispiel 15: Gegeben ein Lauf wartet am Regel-Halt (Start mit Halt 4 auf `an`,
# der Diff aendert nur eine bestehende Regel-Datei), und Halt 4 wird auf `aus`
# gestellt, wenn die Sitzung mit `--fortsetzen go` ohne `--regel-go` fortsetzt,
# dann loest sich der Halt, es entsteht genau eine Protokoll-Zeile (Schluessel
# `h4`, Stellung `aus`), und der Lauf geht zur Landung.

class _FakeCompiled:
    """Attrappe der kompilierten Maschine: zeichnet auf, was der Fortsetz-Weg
    in den Faden schreibt (Command.update UND update_state)."""

    def __init__(self, final):
        self.final = final
        self.updates = []
        self.eingaben = []

    def update_state(self, config, feld):
        self.updates.append(dict(feld))

    def stream(self, eingabe, config=None, stream_mode=None, **kw):
        self.eingaben.append(eingabe)
        yield self.final

    def get_state(self, config):
        return SimpleNamespace(next=())


def test_beispiel_15_fortsetzen_liest_die_stellung_neu(tmp_path, monkeypatch):
    """Der Faden kennt noch `an` (Start am Halt); beim `--fortsetzen go` muss
    die frisch gelesene `aus` in den Faden — sonst bliebe der Halt stehen."""
    final = {"welle_id": "ticket-3056", "halte_h4": "aus",
             "halte_beispiele": "an", "antwort_halt_grund": None,
             "regel_halt_fp": None, "abschluss_ergebnis": None}
    compiled = _FakeCompiled(final)
    monkeypatch.setattr(gp, "build_graph", lambda checkpoint_db=None: compiled)
    monkeypatch.setattr(gp, "_fortsetzen_stand", lambda c, cfg: (
        None, "dynamisch", "antwort_halt_node",
        # der GESPEICHERTE Stand des wartenden Laufs
        {"halte_h4": "an", "halte_beispiele": "an",
         "steuer_profil_name": "standard"}))
    monkeypatch.setattr(gp, "lade_steuer_profil", lambda name=None, pfad=None: {
        "name": name or "standard", "bezeichnung": "x",
        "halte_vor": [], "halte_nach": []})
    monkeypatch.setattr(gp, "lade_stations_profil", lambda pfad=None: None)
    monkeypatch.setattr(gp, "erstwahl", lambda rolle, profil: None)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "pruefe_schalter_invarianten", lambda s: (True, None))
    monkeypatch.setattr(gp, "pruefe_ticket_zweig", lambda s: (True, None))
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, None))
    monkeypatch.setattr(gp._telemetrie, "mit_telemetrie",
                        lambda config, *a, **k: config)
    monkeypatch.setattr(gp._telemetrie, "lauf_ende", lambda *a, **k: None)
    monkeypatch.setattr(gp._telemetrie, "flush", lambda: None)

    # `halte_h4="aus"` ist die frische Tafel-Lesung, die main in den
    # Start-Zustand legt; der Faden selbst traegt weiter `an`.
    gp.run({"welle_id": "ticket-3056", "workspace_root": str(tmp_path),
            "halte_h4": "aus", "halte_beispiele": "an"}, fortsetzen="go")

    assert len(compiled.eingaben) == 1
    eingabe = compiled.eingaben[0]
    assert isinstance(eingabe, gp.Command)
    werte = dict(getattr(eingabe, "update", None) or {})
    for feld in compiled.updates:
        werte.update(feld)
    assert werte.get("halte_h4") == "aus", (
        "der Fortsetz-Weg muss die frische Stellung `aus` in den Faden "
        "schreiben, nicht die gespeicherte `an` behalten")


def test_beispiel_15_wartezustand_aus_aenderung_loest_halt_und_protokolliert(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b15")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    reihenfolge = []
    landen = _landen_fake(monkeypatch, 0, ereignisse=reihenfolge)
    proto = _Protokoll(ereignisse=reihenfolge)
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    # der Lauf wartete unter `an`; jetzt steht `aus`, der gespeicherte
    # Fingerabdruck gehoert zum gezeigten (unveraenderten) Diff
    befund = gp._regel_diff_befund(str(repo))
    state = _landungs_state(halte_h4="aus",
                            regel_halt_fp=gp._regel_halt_fingerabdruck(befund))
    # der gespeicherte Fingerabdruck allein darf die Frage nicht mehr tragen:
    # ohne Loeschung/Schnitt ist `_regel_halt_noetig` falsch -> kein Halt
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is False
    assert gp._halt_frage_je_anlass(state, befund) is None
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")

    erg = gp.antwort_halt_node(state)
    assert erg["antwort_halt_grund"] is None
    assert erg["regel_halt_fp"] is None
    neu = {**state, **erg}
    assert gp.route_nach_antwort_halt(neu) == "abschluss_node"

    abschluss = gp.abschluss_node(neu)
    assert abschluss.get("abschluss_ergebnis") == "gelandet"
    assert len(landen.aufrufe) == 1
    assert len(proto.aufrufe) == 1
    a, kw = proto.aufrufe[0]
    assert _hole(a, kw, "schluessel", 1) == "h4"
    assert _hole(a, kw, "stellung", 2) == "aus"
    assert reihenfolge == ["protokoll", "landen"]


def test_beispiel_15_wartezustand_aus_loeschung_haelt_und_verlangt_go(
        tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b15d")
    _regel_loeschen(repo)
    _graph_rand(monkeypatch, repo)
    proto = _Protokoll()
    monkeypatch.setattr(halte_tafel, "protokoll_schreiben", proto)
    state = _landungs_state(halte_h4="aus")

    befund = gp._regel_diff_befund(str(repo))
    assert _muss(gp, "_regel_halt_noetig")(state, befund) is True
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN
    assert proto.aufrufe == []

    erg = gp._regel_halt_antwort(state, "go", befund)
    assert erg["antwort_halt_grund"]
    assert "Hans' Go fehlt" in erg["antwort_halt_grund"]


def test_beispiel_15_wartezustand_an_haelt_unveraendert(tmp_path, monkeypatch):
    repo = _regel_repo(tmp_path, "b15a")
    _regel_aendern(repo)
    _graph_rand(monkeypatch, repo)
    state = _landungs_state(halte_h4="an")

    befund = gp._regel_diff_befund(str(repo))
    assert befund["fehler"] is None and befund["treffer"]
    assert gp._regel_diff_blockt(state) is True
    assert gp.route_nach_pruefung(state) == gp.ANTWORT_HALT_KNOTEN
    frage = gp._halt_frage_je_anlass(state, befund)
    assert frage is not None and frage["anlass"] == gp.REGEL_HALT_ANLASS
