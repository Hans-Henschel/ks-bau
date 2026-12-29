"""SYS-GRAPH-STUFE2 E1/E1b — Tests fuer "Bau-Ausgabe aufheben + Fingerabdruck-Zutat".

Deckt die Abnahme aus BAUPLAN_SYS-GRAPH-STUFE2.md (Etappen E1 + E1b) ab:
- Bau-Fehler legt den Ausgabe-Schwanz in den State,
- zwei Bau-Fehler mit VERSCHIEDENEM Grund auf demselben Stand ergeben
  VERSCHIEDENE Fingerabdruecke — mit Gegenprobe gegen den Alt-Stand
  (ohne die Zutat sind sie belegt GLEICH; sonst prueft der Test nichts),
- zwei mit GLEICHEM normalisiertem Grund ergeben denselben,
- abgeschaltet: keine E1-Ausgabefelder und Fingerabdruck byte-gleich zu vor E1;
  #3473 haelt unabhaengig davon die Bau-Plan-Fassung in `plan_fp_bau` fest,
- sehr lange Ausgabe wird gekappt (Zeilenzahl UND Zeilenlaenge),
- `stderr` landet im Schwanz (die bewusste Abweichung von `test_node`),
- TEST_ROT bleibt unveraendert (keine Regression an der Nachbar-Zutat).

E1b (2026-08-10) aendert, WELCHE Zeilen gehasht werden: nicht mehr die letzten
fuenf beliebigen (`build_output_tail`), sondern die POSITIV ausgewaehlten
Fehlergrund-Zeilen (`build_fehlergrund`, Auswahl in `g.e1_fehlergrund`).
`build_output_tail` bleibt als Roh-Sicht fuer Menschen bestehen und wird
weiterhin geprueft — es wandert nur nicht mehr in den Fingerabdruck. Der
Block ab "Nachweis 1" prueft die zwei Defekte, die E1b geheilt hat.

Jeder Punkt hat Positiv- UND Negativfall. Wo eine REIHENFOLGE zugesichert ist,
prueft der Test die Reihenfolge, nicht nur den Rueckgabewert (Bauart 4 aus
der Befund-Akte MEMO_Bau-Fehlerbilder.md — ein Test, der nur den Wert prueft,
sichert die Position nicht).
"""
import os
import subprocess
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import eskalation  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #
def _fp(situation, **state_over):
    """Fingerabdruck fuer einen Zustand — Blocker/Commit bewusst konstant.

    Der E1-Schalter steht per Default AN, weil die meisten Tests hier die
    scharfe Seite pruefen; wer die Reissleine prueft, setzt ihn ausdruecklich
    auf False (bzw. laesst ihn weg).
    """
    state = {"test_commit_sha": "abc123", "e1_bau_ausgabe_scharf": True}
    state.update(state_over)
    return eskalation.fingerprint(situation, state, {"findings": []})


class _Result:
    def __init__(self, rc=1, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


def _build_state(tmp_path, **over):
    st = {
        "welle_id": "TEST-E1", "set_id": "ticket-9001",
        "build_cli": "opencode", "build_model": "m",
        "build_task_file": str(tmp_path / "auftrag.md"),
        "build_out_dir": str(tmp_path),
    }
    st.update(over)
    return st


def _run_build_node(monkeypatch, state, result):
    gesehen = {}

    def _fake_run(cmd, **kw):
        gesehen["cmd"] = list(cmd)
        return result

    monkeypatch.setattr(subprocess, "run", _fake_run)
    return g.build_node(state), gesehen


# --------------------------------------------------------------------------- #
# 1 · Bau-Fehler legt den Schwanz in den State  (+ Negativfall: Schalter aus)
# --------------------------------------------------------------------------- #
def test_scharf_legt_schwanz_in_den_state(tmp_path, monkeypatch):
    st = _build_state(tmp_path, e1_bau_ausgabe_scharf=True)
    out, _ = _run_build_node(
        monkeypatch, st, _Result(rc=1, out="Zeile A\n\nZeile B\n"))
    assert out["build_output_tail"] == ["Zeile A", "Zeile B"]
    assert out["build_returncode"] == 1


def test_aus_gibt_returncode_und_planstand_ohne_ausgabe_zurueck(tmp_path, monkeypatch):
    """Negativfall zum Test darueber: identische Ausgabe, Schalter aus."""
    st = _build_state(tmp_path)          # Feld fehlt ganz = Alt-Aufrufer
    out, _ = _run_build_node(
        monkeypatch, st, _Result(rc=1, out="Zeile A\n\nZeile B\n"))
    # #5815: Audit-Bericht reist mit Rundenkopf, auch ohne E1-Diagnosefelder.
    assert out == {"build_returncode": 1, "plan_fp_bau": None,
                   "bau_bericht": "## Bau-Nachlauf (Exit 1) · Runde 1 · Stand unbekannt\n\nZeile A\n\nZeile B\n\n"}
    assert "build_output_tail" not in out


def test_aus_explizit_falsy_gibt_returncode_und_planstand(tmp_path, monkeypatch):
    st = _build_state(tmp_path, e1_bau_ausgabe_scharf=False)
    out, _ = _run_build_node(monkeypatch, st, _Result(rc=1, out="x\n"))
    # #5815: Rundenkopf ergaenzt, unveraenderte E1-Reissleine.
    assert out == {"build_returncode": 1, "plan_fp_bau": None,
                   "bau_bericht": "## Bau-Nachlauf (Exit 1) · Runde 1 · Stand unbekannt\n\nx\n\n"}


@pytest.mark.parametrize("schalter", [{}, {"e1_bau_ausgabe_scharf": False,
                                        "e2_rueckkanal_scharf": False}])
def test_3473_planstand_bei_jedem_bau_auch_ohne_ausgabe_und_rueckkanal(
        tmp_path, monkeypatch, capsys, schalter):
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\nFassung A\n", encoding="utf-8")
    st = _build_state(tmp_path, workspace_root=str(tmp_path),
                      plan_docs=["plan.md"], **schalter)
    fp, _, _ = g._plan_pruefwert(g.plan_wurzel(st), st["plan_docs"])
    assert fp
    out, _ = _run_build_node(monkeypatch, st, _Result(rc=0))
    # #3236 E9.2: leerer Bau-Umschlag wird neben der Plan-Fassung transportiert.
    assert out == {"build_returncode": 0, "plan_fp_bau": fp, "bau_bericht": "\n"}
    # Ein fehlender Plan muss auch eine alte Marke ausdruecklich entwerten.
    st["plan_fp_bau"] = fp
    plan.unlink()
    out, _ = _run_build_node(monkeypatch, st, _Result(rc=0))
    assert out == {"build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n"}
    assert "Plan-Stand nicht vergleichbar" in capsys.readouterr().err


def test_argv_unveraendert_egal_ob_schalter_an(tmp_path, monkeypatch):
    """E1 darf den Aufruf an build.py NICHT anfassen — nur die Rueckgabe."""
    _, aus = _run_build_node(
        monkeypatch, _build_state(tmp_path), _Result(rc=1, out="x\n"))
    _, an = _run_build_node(
        monkeypatch, _build_state(tmp_path, e1_bau_ausgabe_scharf=True),
        _Result(rc=1, out="x\n"))
    assert aus["cmd"] == an["cmd"]


# --------------------------------------------------------------------------- #
# 2 · stderr landet im Schwanz — die bewusste Abweichung von test_node
# --------------------------------------------------------------------------- #
def test_stderr_landet_im_schwanz(tmp_path, monkeypatch):
    st = _build_state(tmp_path, e1_bau_ausgabe_scharf=True)
    out, _ = _run_build_node(
        monkeypatch, st,
        _Result(rc=1, out="nur stdout\n", err="ABBRUCH-GRUND: kreist\n"))
    assert "ABBRUCH-GRUND: kreist" in out["build_output_tail"]


def test_stderr_gewinnt_bei_knappem_fenster(tmp_path, monkeypatch):
    """REIHENFOLGE, nicht nur Inhalt: stdout DANN stderr.

    Ohne die zugesicherte Reihenfolge fiele der Abbruch-Grund aus dem Fenster.
    Der Test wuerde bei vertauschter Reihenfolge rot — genau das ist sein Zweck.
    """
    viele = "\n".join("out%d" % i for i in range(20))
    st = _build_state(tmp_path, e1_bau_ausgabe_scharf=True)
    out, _ = _run_build_node(
        monkeypatch, st, _Result(rc=1, out=viele, err="GRUND: notbremse\n"))
    schwanz = out["build_output_tail"]
    assert schwanz[-1] == "GRUND: notbremse"
    assert len(schwanz) == g.BAU_TAIL_ZEILEN


# --------------------------------------------------------------------------- #
# 3 · Kappung — Zeilenzahl UND Zeilenlaenge
# --------------------------------------------------------------------------- #
def test_zeilenzahl_wird_gekappt():
    roh = "\n".join("z%d" % i for i in range(50))
    assert len(g.e1_ausgabe_schwanz(roh, "")) == g.BAU_TAIL_ZEILEN


def test_sehr_lange_zeile_wird_gekappt():
    lang = "x" * (g.BAU_TAIL_ZEICHEN + 500)
    schwanz = g.e1_ausgabe_schwanz(lang, "")
    assert len(schwanz) == 1
    assert schwanz[0].endswith(g.BAU_TAIL_KAPPMARKE)
    assert len(schwanz[0]) == g.BAU_TAIL_ZEICHEN + len(g.BAU_TAIL_KAPPMARKE)


def test_kurze_zeile_wird_nicht_gekappt():
    """Negativfall zur Kappung — sonst wuerde ein Immer-Kappen gruen bleiben."""
    schwanz = g.e1_ausgabe_schwanz("kurz", "")
    assert schwanz == ["kurz"]
    assert g.BAU_TAIL_KAPPMARKE not in schwanz[0]


def test_leere_und_reine_leerraum_zeilen_fallen_raus():
    assert g.e1_ausgabe_schwanz("a\n\n   \n\tb\n", "") == ["a", "b"]


def test_leere_ausgabe_ergibt_leeren_schwanz():
    assert g.e1_ausgabe_schwanz("", "") == []
    assert g.e1_ausgabe_schwanz(None, None) == []


# --------------------------------------------------------------------------- #
# 4 · Fingerabdruck — der eigentliche Zweck von E1
# --------------------------------------------------------------------------- #
#: E1b (2026-08-10): gehasht wird `build_fehlergrund`, nicht mehr
#: `build_output_tail`. Die Beispielzeilen tragen deshalb ab hier einen
#: ECHTEN `build.py`-Grund-Praefix — eine Zeile ohne Praefix waehlt
#: `e1_fehlergrund` gar nicht mehr aus, ein Test damit pruefte nichts.
GRUND_A = "FEHLER: Task-Datei nicht gefunden: /repo/auftrag.md"
GRUND_B = "FEHLER: keine verwertbare Quittung — build.py hat NICHTS geschrieben"


def test_verschiedener_grund_ergibt_verschiedene_fingerabdruecke():
    a = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[GRUND_A])
    b = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[GRUND_B])
    assert a != b


def test_gegenprobe_ohne_zutat_waeren_sie_gleich():
    """Der Unterscheider MUSS die Zutat sein, nicht irgendetwas anderes.

    Alt-Stand nachgestellt: derselbe Zustand ohne `build_fehlergrund`. Waeren
    die beiden Faelle oben auch ohne E1 schon verschieden, bewiese der Test
    nichts.
    """
    a = _fp(eskalation.Situation.BAU_FEHLER)
    b = _fp(eskalation.Situation.BAU_FEHLER)
    assert a == b


def test_gleicher_grund_ergibt_denselben_fingerabdruck():
    a = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[GRUND_A])
    b = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[GRUND_A])
    assert a == b


def test_nur_gross_klein_und_leerraum_kollidiert_weiterhin():
    """Die im Bauplan benannte GRENZE, als Test festgehalten statt behauptet."""
    a = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=["FEHLER: X"])
    b = _fp(eskalation.Situation.BAU_FEHLER,
            build_fehlergrund=["  FEHLER:   x "])
    assert a == b


#: Fingerabdruck des Vor-E1-Stands fuer genau den Zustand aus `_fp`
#: (BAU_FEHLER · commit "abc123" · keine Blocker). UNABHAENGIG gerechnet, nicht
#: aus dem laufenden Code abgelesen: sha256 ueber
#: `[["blockers", []], ["commit", "abc123"], ["situation", "BAU_FEHLER"]]`,
#: die ersten FINGERPRINT_LEN (12) Stellen.
#: Zweck (Gegencheck R1, `glm-5.2`, C-Befund — zutreffend): der fruehere Test
#: verglich drei LEER-Varianten nur untereinander. Entfernte jemand die
#: `if bau_tail:`-Bedingung, bekaemen alle drei dieselbe leere Zutat und der
#: Test bliebe GRUEN. Gegen einen festen Alt-Wert kann er das nicht mehr.
FP_VOR_E1_BAU_FEHLER = "d54d82d006bb"


def test_leerer_schwanz_ist_byte_gleich_zum_altstand():
    """REISSLEINE: keine Zutat statt leerer Zutat — sonst aendert sich der Hash.

    Geprueft gegen einen FESTEN Vor-E1-Wert, nicht gegen sich selbst.
    """
    ohne = _fp(eskalation.Situation.BAU_FEHLER)
    leer = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[])
    nur_leerraum = _fp(eskalation.Situation.BAU_FEHLER,
                       build_fehlergrund=["   ", ""])
    assert ohne == leer == nur_leerraum
    assert ohne == FP_VOR_E1_BAU_FEHLER
    assert leer == FP_VOR_E1_BAU_FEHLER
    assert nur_leerraum == FP_VOR_E1_BAU_FEHLER


def test_schalter_aus_ignoriert_vorbelegten_schwanz():
    """A-Blocker aus Gegencheck R2: `run(state_in)` nimmt einen beliebigen
    Zustand entgegen. Schalter aus PLUS gefuellter Schwanz muss den Alt-Hash
    ergeben — sonst haengt die Reissleine allein daran, dass `build_node` das
    Feld nicht fuellt. Der SCHALTER ist die Wache, nicht das Feld."""
    aus = _fp(eskalation.Situation.BAU_FEHLER,
              e1_bau_ausgabe_scharf=False, build_fehlergrund=[GRUND_A])
    fehlt = eskalation.fingerprint(
        eskalation.Situation.BAU_FEHLER,
        {"test_commit_sha": "abc123", "build_fehlergrund": [GRUND_A]},
        {"findings": []})
    assert aus == FP_VOR_E1_BAU_FEHLER
    assert fehlt == FP_VOR_E1_BAU_FEHLER


def test_gefuellter_grund_weicht_vom_altstand_ab():
    """Gegenprobe zum Test darueber — sonst waere ein Immer-Alt-Wert gruen."""
    mit = _fp(eskalation.Situation.BAU_FEHLER, build_fehlergrund=[GRUND_A])
    assert mit != FP_VOR_E1_BAU_FEHLER


def test_nur_leerraum_ausgabe_end_to_end_haelt_die_reissleine(tmp_path, monkeypatch):
    """Die von `gpt-5.6-terra` benannte Luecke: scharfer Schalter, aber die
    Bau-Ausgabe besteht NUR aus Leerraum. Der Schwanz muss leer bleiben und der
    Fingerabdruck auf dem Alt-Wert."""
    st = _build_state(tmp_path, e1_bau_ausgabe_scharf=True)
    out, _ = _run_build_node(
        monkeypatch, st, _Result(rc=1, out="   \n\n\t\n", err="  \n"))
    assert out["build_output_tail"] == []
    assert out["build_fehlergrund"] == []
    assert _fp(eskalation.Situation.BAU_FEHLER,
               build_fehlergrund=out["build_fehlergrund"]) == FP_VOR_E1_BAU_FEHLER


def test_zutat_greift_NUR_bei_bau_fehler():
    """Positionsfest: derselbe Schwanz darf andere Situationen nicht anfassen."""
    for sit in (eskalation.Situation.PRUEF_NO_GO, eskalation.Situation.UNBEKANNT):
        ohne = _fp(sit)
        mit = _fp(sit, build_fehlergrund=[GRUND_A])
        assert ohne == mit, sit


def test_test_rot_zutat_unveraendert():
    """Nachbar-Zutat: TEST_ROT haengt weiterhin an `test_output_tail`."""
    a = _fp(eskalation.Situation.TEST_ROT, test_output_tail=["assert 1 == 2"])
    b = _fp(eskalation.Situation.TEST_ROT, test_output_tail=["assert 3 == 4"])
    assert a != b
    # und der BAU-Schwanz aendert an TEST_ROT nichts
    c = _fp(eskalation.Situation.TEST_ROT, test_output_tail=["assert 1 == 2"],
            build_fehlergrund=[GRUND_A])
    assert a == c


# --------------------------------------------------------------------------- #
# 5 · Verdrahtung — Schalter, Feld, Startzustand
# --------------------------------------------------------------------------- #
def test_cli_schalter_default_ist_aus():
    args = g._build_arg_parser().parse_args([
        "--welle-id", "TEST-E1", "--set-id", "ticket-9001",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "f", "--build-out-dir", "d",
        "--test-path", "t", "--native", "claude", "--prompt-file", "p",
    ])
    assert args.e1_bau_ausgabe == "aus"


def test_cli_schalter_scharf_wird_angenommen():
    args = g._build_arg_parser().parse_args([
        "--welle-id", "TEST-E1", "--set-id", "ticket-9001",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "f", "--build-out-dir", "d",
        "--test-path", "t", "--native", "claude", "--prompt-file", "p",
        "--e1-bau-ausgabe", "scharf",
    ])
    assert args.e1_bau_ausgabe == "scharf"


def test_state_felder_deklariert():
    felder = g.GraphState.__annotations__
    assert "e1_bau_ausgabe_scharf" in felder
    assert "build_output_tail" in felder
    assert "build_fehlergrund" in felder


# --------------------------------------------------------------------------- #
# NACHTRAG 2026-08-10 (`W-VORLAGE-BUILDPY-DRIFT`) — fluechtige Werte im Schwanz
#
# WARUM DIESE TESTS NOETIG WURDEN: die 24 Tests darueber waren gruen, waehrend
# E1 nachweislich kaputt war. Sie arbeiten samt und sonders mit ERFUNDENEM
# stderr-Text. `build.py` schreibt aber seit `W-REPO-RUNTIME-A1b` bei jedem
# gesicherten Fehl-Lauf einen ZEITGESTEMPELTEN Pfad — und der landete im
# Fingerabdruck. Zwei identische Fehler ergaben verschiedene Hashes; die
# Wiederholungs-Erkennung haette nie mehr angeschlagen.
#
# DESHALB HOLEN DIESE TESTS DEN WORTLAUT AUS `build.py` SELBST, statt ihn
# abzuschreiben.
#
# E1b (2026-08-10): dieser Block prueft jetzt die POSITIV-Liste. Die alten
# Masken-Tests (`_entfluechtige`) sind mit der Maske entfallen — ihre
# Aufgabe, die Sicherungszeile aus dem Hash zu halten, erledigt die Auswahl
# selbst. `_echte_sicherungszeile` BLEIBT: sie liefert echten build.py-Text,
# an dem sich zeigen laesst, dass die Zeile NICHT mehr ausgewaehlt wird.
#
# WAS SIE NICHT LEISTEN — hier stand die falsche Zusage "aendert sich dort das
# Format, werden sie rot" (Audit-Tor Runde 3, `gpt-5.6-sol`, A-Befund, PRAKTISCH
# belegt: der Pruefer aenderte `Rohausgabe gesichert:` zu `AUSGABE GESICHERT:`
# und ALLE 31 Tests blieben gruen). Das ist logisch zwingend — die Tests
# vergleichen ZWEI Aufrufe DERSELBEN Funktion; aendert sich das Format, aendern
# sich beide gleich.
#
# Was sie WIRKLICH leisten: sie sichern die EIGENSCHAFT (zwei gleiche Fehler ->
# EIN Fingerabdruck) gegen den ECHTEN Ausgabekanal statt gegen erfundenen Text.
# Verschwindet die Sicherungs-Meldung ganz, schlaegt die Zusicherung in
# `_echte_sicherungszeile` an. Ein Format-WECHSEL faellt hier nicht auf — und
# muss es auch nicht, denn der Fingerabdruck haengt nicht am Wortlaut.
# --------------------------------------------------------------------------- #

import atexit  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
import pathlib  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

import build as b  # noqa: E402


def _nachtrag_state(stderr_text, scharf=True):
    """Beide E1-Felder aus DEMSELBEN Rohtext — genau wie `build_node`."""
    return {
        "welle_id": "TEST-E1", "set_id": "ticket-9001", "build_returncode": 1,
        "e1_bau_ausgabe_scharf": scharf,
        "build_output_tail": g.e1_ausgabe_schwanz("", stderr_text),
        "build_fehlergrund": g.e1_fehlergrund("", stderr_text),
    }


def _fp_bau(stderr_text, scharf=True):
    st = _nachtrag_state(stderr_text, scharf)
    return eskalation.fingerprint(
        eskalation.classify(st, quelle="bau"), st, None)


#: EIN Wegwerf-Ordner fuer die ganze Datei — siehe Begruendung in
#: `_echte_sicherungszeile`.
_SICHERUNGS_ORDNER = pathlib.Path(tempfile.mkdtemp(prefix="ks_e1_test_"))
# W-TESTBAU-RICHTLINIE-1 T1: Abbau am Prozessende, NICHT zwischen den Tests (der
# Ordner ist absichtlich einer fuer die ganze Datei); ignore_errors=True wie in
# tests/conftest.py (kurze Windows-Dateisperre faerbt keinen Lauf rot).
atexit.register(shutil.rmtree, _SICHERUNGS_ORDNER, ignore_errors=True)


class _Args:
    def __init__(self, cli="opencode", model="m"):
        self.cli = cli
        self.model = model


def _echte_sicherungszeile(stempel, roh=None):
    """Ruft `build._melde_sicherung` WIRKLICH auf und faengt stderr ab.

    KEIN nachgebauter Wortlaut. Gegencheck Runde 2 (`gpt-5.6-terra`,
    zutreffend): die Vorfassung rief nur `_rohausgabe_pfad` echt auf und tippte
    das Format daneben ab — eine Aenderung an `_melde_sicherung` waere NICHT
    aufgefallen, obwohl der Docstring genau das versprach. **Dieselbe Bauart
    wie der Defekt, den diese Tests fangen sollen:** eine Zusage im selben
    Atemzug gegeben und gebrochen. Jetzt kommt die Zeile Zeichen fuer Zeichen
    aus `build.py`.

    Geschrieben wird in ein Wegwerf-Verzeichnis: `_rohausgabe_pfad` wird fuer
    die Dauer des Aufrufs umgebogen, damit der Test nichts ins Repo legt.
    """
    roh = "x" * 900 if roh is None else roh
    # EIN gemeinsames Wegwerf-Verzeichnis fuer alle Aufrufe. In der Wirklichkeit
    # ist der Ordner konstant (`_runtime/`) und NUR der Zeitstempel wechselt
    # — ein Test mit wechselndem Ordner wuerde einen Unterschied messen, den es
    # im Betrieb nicht gibt.
    ziel = _SICHERUNGS_ORDNER
    echt = b._rohausgabe_pfad

    def _ersatz(stempel_arg=None):
        return ziel / ("build_%s_out.txt" % (stempel_arg or stempel))

    b._rohausgabe_pfad = _ersatz
    puffer = io.StringIO()
    try:
        with contextlib.redirect_stderr(puffer):
            b._melde_sicherung(roh, "notbremse", _Args())
    finally:
        b._rohausgabe_pfad = echt
    zeile = puffer.getvalue()
    assert zeile.strip(), (
        "build._melde_sicherung hat nichts auf stderr geschrieben — "
        "entweder ist die Sicherung ausgebaut oder der Kanal gewechselt")
    return zeile


def test_echter_sicherungspfad_traegt_wirklich_einen_zeitstempel():
    """Vorbedingung des ganzen Blocks — schlaegt fehl, wenn build.py umbaut."""
    a = str(b._rohausgabe_pfad("20260810T210000_111111Z"))
    z = str(b._rohausgabe_pfad("20260810T215530_222222Z"))
    assert a != z, "build.py baut keinen wechselnden Pfad mehr — Block pruefen"
    assert "_runtime" in a


def _puls_zeile(sekunden, kilobyte):
    """Die ECHTE Puls-Zeile — aus `adapter_puls`, nicht abgetippt.

    Sie ist der zweite fluechtige Wert (wechselnde Sekunden UND Byte-Menge) und
    der Grund, warum eine Maske allein nie reichte. `build.py:315` reicht genau
    diesen Melder mit dem Praefix `[build:puls]` durch.
    """
    import adapter_puls
    puffer = io.StringIO()
    melder = adapter_puls.fortschritt_melder(praefix="[build:puls]",
                                             strom=puffer)
    melder({"zustand": "arbeitet",
            "bytes_stdout": int(kilobyte * 1000), "bytes_stderr": 0,
            "ruhe_s": sekunden})
    zeile = puffer.getvalue()
    assert zeile.strip(), "adapter_puls meldet nichts mehr — Test pruefen"
    return zeile


def _fehl_lauf(sekunden, kilobyte, stempel, grund=None):
    """Ein vollstaendiger Fehl-Lauf auf stderr, aus ECHTEN Bausteinen."""
    grund = grund or ("FEHLER: Modell-Lauf fehlgeschlagen (returncode 1) "
                      "-> build.py hat nichts geschrieben.")
    return (_puls_zeile(sekunden, kilobyte)
            + grund + chr(10)
            + _echte_sicherungszeile(stempel))


# --------------------------------------------------------------------------- #
# Nachweis 1 — die Zeitabhaengigkeit ist weg (der A-Blocker)
# --------------------------------------------------------------------------- #
def test_zwei_gleiche_baufehler_sind_EIN_fingerabdruck_trotz_puls_und_stempel():
    """DER DEFEKT, vollstaendig. Vor E1b: 417736127c71 gegen 950eaa3638da.

    Beide fluechtigen Werte gleichzeitig verschieden — Puls-Sekunden,
    Puls-Bytes UND Sicherungs-Zeitstempel. Die Vorfassung (Maske nur auf den
    Zeitstempel) faellt hier durch; das ist der Zweck des Tests.
    """
    a = _fp_bau(_fehl_lauf(3, 12.4, "20260810T210000_111111Z"))
    z = _fp_bau(_fehl_lauf(31, 98.7, "20260810T215530_222222Z"))
    assert a == z, ("derselbe Bau-Fehler ergibt zwei Fingerabdruecke (%s / %s) "
                    "— die Wiederholungs-Erkennung greift dann nie" % (a, z))


def test_puls_und_sicherungszeile_stehen_NICHT_im_gehashten_feld():
    """Positionsfest statt nur ergebnisfest: WO landen die zwei Zeilen?"""
    roh = _fehl_lauf(3, 12.4, "20260810T210000_111111Z")
    st = _nachtrag_state(roh)
    grund = st["build_fehlergrund"]
    assert grund, "Vorbedingung: der Grund wurde ausgewaehlt"
    assert all(not ln.startswith("[build:puls]") for ln in grund)
    assert all("Rohausgabe gesichert" not in ln for ln in grund)
    assert all("20260810T210000_111111Z" not in ln for ln in grund)
    # ... und die Roh-Sicht behaelt beide, unveraendert fuer Menschen
    roh_sicht = " ".join(st["build_output_tail"])
    assert "20260810T210000_111111Z" in roh_sicht


# --------------------------------------------------------------------------- #
# Nachweis 2 — der Grund faellt nicht mehr aus dem Fenster (Defekt 2)
# --------------------------------------------------------------------------- #
def test_grund_ueberlebt_einen_mehrzeiligen_nachsatz():
    """Vor E1b fiel die FEHLER-Zeile bei fuenfzeiligem Nachsatz GANZ heraus.

    `build.py:686` haengt `res["error"]` an (bis 500 Zeichen, `:350`), und der
    kann mehrzeilig sein. Der 5-Zeilen-Ringpuffer schob den Grund dann hinaus.
    """
    nachsatz = chr(10).join("traceback zeile %d" % i for i in range(1, 6))
    roh = ("FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1) -> build.py hat "
           "nichts geschrieben." + chr(10) + nachsatz + chr(10)
           + _echte_sicherungszeile("20260810T210000_111111Z"))
    # Vorbedingung: die Roh-Sicht verliert ihn tatsaechlich — sonst prueft
    # dieser Test nichts.
    assert not any(ln.startswith("FEHLER:")
                   for ln in g.e1_ausgabe_schwanz("", roh)), (
        "Vorbedingung entfallen: der Ringpuffer verliert den Grund nicht mehr")
    grund = g.e1_fehlergrund("", roh)
    assert len(grund) == 1
    assert grund[0].startswith("FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1)")


def test_nachsatz_zeilen_sind_nicht_teil_des_grundes():
    """Gegenprobe: die Positiv-Liste nimmt NUR die Grund-Zeile, nicht den Rest."""
    roh = ("FEHLER: keine verwertbare Quittung" + chr(10)
           + "irgendein Modelltext" + chr(10) + "noch einer" + chr(10))
    assert g.e1_fehlergrund("", roh) == ["FEHLER: keine verwertbare Quittung"]


# --------------------------------------------------------------------------- #
# Nachweis 3 — Unterscheidungskraft bleibt
# --------------------------------------------------------------------------- #
def test_verschiedene_baufehler_bleiben_verschieden():
    """Die Positiv-Liste darf nicht zu viel schlucken."""
    stempel = "20260810T210000_111111Z"
    a = _fp_bau(_fehl_lauf(3, 12.4, stempel, grund=(
        "FEHLER: CLI-Zweig 'claude' ist fuer den Bau nicht schreibfaehig")))
    z = _fp_bau(_fehl_lauf(3, 12.4, stempel, grund=(
        "FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1)")))
    assert a != z, "zwei VERSCHIEDENE Bau-Fehler duerfen nicht kollidieren"


def test_alle_drei_praefixe_werden_erkannt():
    """Jeder Praefix aus `_E1_GRUND_PRAEFIXE` mit einem echten build.py-Wortlaut."""
    proben = [
        "FEHLER: --out-dir ist leer -> nichts gebaut, nichts geschrieben.",
        "GEHEIMNIS-RIEGEL (cli_adapter): moegliches Secret -> build.py schreibt nichts",
        "WARNUNG: Eingangspruefung des Modellnamens uebersprungen (ImportError)",
    ]
    for p in proben:
        assert g.e1_fehlergrund("", p + chr(10)) == [p], p
    assert set(g._E1_GRUND_PRAEFIXE) == {"FEHLER:", "GEHEIMNIS-RIEGEL", "WARNUNG:"}


def test_erfolgs_bericht_und_run_marker_fallen_raus():
    """Negativfall zur Auswahl — sonst waere ein Nimm-alles gruen."""
    roh = (chr(10).join([
        "=== build: 2 Datei(en) gemeldet (opencode/m) ===",
        "  scripts/foo.py",
        "  scripts/bar.py",
        "[run-marker] build (welle=W set=S) rc=0: ok",
        '{"gemeldet": [{"path": "scripts/foo.py"}], "cli": "opencode"}',
    ]) + chr(10))
    assert g.e1_fehlergrund(roh, "") == []


# --------------------------------------------------------------------------- #
# Nachweis 4 — Reissleine
# --------------------------------------------------------------------------- #
def test_reissleine_haelt_mit_echtem_gefuelltem_grund():
    """Schalter aus -> Alt-Hash byte-gleich, trotz ECHT gefuelltem Grund-Feld."""
    grund = g.e1_fehlergrund("", _fehl_lauf(3, 12.4, "20260810T210000_111111Z"))
    assert grund, "Vorbedingung: das Feld ist gefuellt"
    aus = _fp(eskalation.Situation.BAU_FEHLER,
              e1_bau_ausgabe_scharf=False, build_fehlergrund=grund)
    assert aus == FP_VOR_E1_BAU_FEHLER


def test_scharfe_seite_weicht_nachweislich_ab():
    """Gegenprobe: mit Schalter AN ist der Hash NICHT der Alt-Wert."""
    grund = g.e1_fehlergrund("", _fehl_lauf(3, 12.4, "20260810T210000_111111Z"))
    an = _fp(eskalation.Situation.BAU_FEHLER,
             e1_bau_ausgabe_scharf=True, build_fehlergrund=grund)
    assert an != FP_VOR_E1_BAU_FEHLER


def test_build_node_fuellt_beide_felder_nur_bei_scharf(tmp_path, monkeypatch):
    """Verdrahtung: EIN Schalter, ZWEI Felder — nie nur eins davon."""
    roh = _fehl_lauf(3, 12.4, "20260810T210000_111111Z")
    an, _ = _run_build_node(
        monkeypatch, _build_state(tmp_path, e1_bau_ausgabe_scharf=True),
        _Result(rc=1, err=roh))
    assert an["build_output_tail"] and an["build_fehlergrund"]
    aus, _ = _run_build_node(
        monkeypatch, _build_state(tmp_path), _Result(rc=1, err=roh))
    # #5815: Rundenkopf ja, Rohtext vollstaendig, E1-Diagnosefelder weiterhin nein.
    assert aus == {"build_returncode": 1, "plan_fp_bau": None,
                   "bau_bericht": "## Bau-Nachlauf (Exit 1) · Runde 1 · Stand unbekannt\n\n\n" + roh}


# --------------------------------------------------------------------------- #
# Nachweis 5 — die MESSUNG der offen benannten Restluecke
#
# `grund_text` haengt `Beleg: <bis 300 Zeichen Modelltext>` an die FEHLER-Zeile
# (`adapter_puls.py:980`, eingebettet ueber `build.py:678`). Traegt dieser Beleg
# etwas Fluechtiges, ist es wieder im Hash. Das wird hier GEMESSEN statt
# behauptet — und das Ergebnis steht im Docstring von `eskalation.fingerprint`.
# --------------------------------------------------------------------------- #
def test_restluecke_beleg_ist_gemessen_nicht_behauptet():
    """MISST die Grenze: wechselnder `abbruch_beleg` -> zwei Fingerabdruecke.

    Das ist KEIN Defekt-Test, sondern die Beleg-Zeile fuer eine bewusst offen
    gelassene Grenze. Wird sie eines Tages geschlossen (maschinenlesbares
    Grund-Feld in der build.py-Quittung, `SYS-BUILD-ENVELOPE-01`), wird dieser
    Test rot und gehoert dann umgedreht.
    """
    import adapter_puls
    def zeile(beleg):
        grund = adapter_puls.grund_text(
            {"abbruch_grund": "kreist", "abbruch_beleg": beleg})
        assert "Beleg:" in grund, "grund_text traegt keinen Beleg mehr"
        return "FEHLER: Adapter-Lauf fehlgeschlagen (Exit 1) — " + grund
    a = _fp_bau(zeile("wiederhole seit 12 s") + chr(10))
    z = _fp_bau(zeile("wiederhole seit 47 s") + chr(10))
    assert a != z, (
        "Der Beleg wirkt NICHT mehr in den Hash — dann ist die im Docstring "
        "von eskalation.fingerprint benannte Restluecke geschlossen und die "
        "Beschreibung dort gehoert nachgezogen.")


# --------------------------------------------------------------------------- #
# Nachweis 6 — Mutations-Gegenprobe
#
# Ein Test, der nur bestaetigt, misst nichts. Hier wird die Positiv-Liste
# kuenstlich auf "nimmt alles" gestellt; mindestens Nachweis 1 MUSS dann rot
# werden. Bleibt er gruen, prueft die Suite die Auswahl nicht.
# --------------------------------------------------------------------------- #
def test_mutation_nimm_alles_macht_nachweis_1_rot(monkeypatch):
    monkeypatch.setattr(g, "_E1_GRUND_PRAEFIXE", ("",))
    a = _fp_bau(_fehl_lauf(3, 12.4, "20260810T210000_111111Z"))
    z = _fp_bau(_fehl_lauf(31, 98.7, "20260810T215530_222222Z"))
    assert a != z, (
        "Mit 'nimm alles' muessten die beiden auseinanderlaufen. Tun sie es "
        "nicht, misst Nachweis 1 nicht die Auswahl, sondern etwas anderes.")


#: Vor-E1-Fingerabdruck fuer die `_fp_bau`-Zustandsfamilie. Sie unterscheidet
#: sich von `FP_VOR_E1_BAU_FEHLER` in EINER Zutat: `_nachtrag_state` setzt
#: keinen `test_commit_sha`, der Commit ist also "" statt "abc123".
#: UNABHAENGIG gerechnet, nicht aus dem laufenden Code abgelesen: sha256 ueber
#: `[["blockers", []], ["commit", ""], ["situation", "BAU_FEHLER"]]`, erste 12
#: Stellen.
FP_VOR_E1_OHNE_COMMIT = "725adc865a44"


def test_mutation_leere_liste_laesst_die_reissleine_greifen(monkeypatch):
    """Gegen-Mutation: nimmt die Liste NICHTS, faellt der Hash auf den Alt-Wert.

    Zeigt zugleich das gewollte Verhalten der Positiv-Liste bei einer LUECKE:
    kein Grund erkannt -> keine Zutat -> Stand ohne E1. Kein Beiwerk im Hash.
    """
    monkeypatch.setattr(g, "_E1_GRUND_PRAEFIXE", ("ES-GIBT-MICH-NICHT:",))
    assert _fp_bau(_fehl_lauf(3, 12.4, "20260810T210000_111111Z")) == (
        FP_VOR_E1_OHNE_COMMIT)
