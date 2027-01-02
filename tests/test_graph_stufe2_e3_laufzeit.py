"""SYS-GRAPH-STUFE2 E3 — Tests fuer "Gesamtlaufzeit-Grenze wird Melder".

Deckt die Abnahme aus BAUPLAN_SYS-GRAPH-STUFE2.md (Etappe E3) ab:
- ein Lauf ueber `max_laufzeit_s`, dessen Schritte ZURUECKKEHREN, wird nicht
  mehr abgebrochen, sondern laeuft bis zu einer ZAEHLER-Grenze weiter,
- die gerissene Zeit steht im Grund, MIT WERT,
- eine Infrastruktur-Panne nach ueberschrittener Gesamtzeit bekommt ihre erste
  Leiter-Stufe — gegen den Alt-Stand belegt: dort Abbruch,
- die Runden bleiben begrenzt (Zaehler-Grenzen greifen weiterhin),
- abgeschaltet = heutiges Abbruch-Verhalten, Wortlaut unveraendert.

Ausdruecklich NICHT Teil der Abnahme (und deshalb auch nicht getestet): dass ein
haengender Unterprozess beendet wird. Das leistet weder Alt- noch Neu-Stand.

Jeder Punkt hat Positiv- UND Negativfall; wo eine POSITION zugesichert ist
(Zeitpruefung vor/nach der Leiter), prueft der Test die Position, nicht nur den
Rueckgabewert (Bauart 4 aus der Befund-Akte MEMO_Bau-Fehlerbilder.md).
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import eskalation  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402


GRENZE = eskalation.DEFAULT_POLICY["max_laufzeit_s"]
#: Fest ueber der Grenze, damit kein Test von der echten Uhr abhaengt.
JETZT = 100000.0
START_UEBERZOGEN = JETZT - (GRENZE + 60)
START_FRISCH = JETZT - 5


def _state(**over):
    """Zustand fuer eine INFRA-Panne (PRUEF_INFRA_SONST) — nicht terminal, also
    genau der Fall, dessen Leiter-Stufen der Alt-Stand verschluckt hat."""
    st = {
        "test_commit_sha": "abc123",
        "lauf_start_ts": START_UEBERZOGEN,
        "stufe": 0,
        "versuche_inhalt": 0, "versuche_infra": 0, "versuche_stale": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "build_returncode": 0,
        "test_returncode": 0,
        "test_gate_ok": True,
        "pruefen_returncode": 1,      # Lauf-Fehler -> Infra-Situation
    }
    st.update(over)
    return st


#: Ein Pruef-Bericht, der `PRUEF_INFRA_SONST` ergibt (gemessen, nicht geraten):
#: Exit 1 mit einem gescheiterten Befund ohne erkanntes Muster und ohne
#: stderr-Spur. Genau die Lage, deren Leiter-Stufen der Alt-Stand verschluckte.
INFRA_REPORT = {
    "exit_code": 1,
    "findings": [{"cli": "opencode", "model": "m", "verdict": "",
                  "adapter_exit": 1, "stderr_tail": "",
                  "raw_output": "irgendwas"}],
}
#: Exit 2 = PRUEF_NO_GO — nicht terminal, aber eine ANDERE Situation.
NO_GO_REPORT = {"exit_code": 2, "findings": [
    {"cli": "opencode", "model": "m", "verdict": "NO-GO", "blockers": ["x"]}]}
#: Exit 3 = Geheimnis-Riegel, die einzige Art, die alles schlaegt und terminal ist.
SECRET_REPORT = {"exit_code": 3, "findings": []}


def _ent(state, report=None, policy=None, **kw):
    kw.setdefault("quelle", "pruefung")
    kw.setdefault("jetzt", JETZT)
    return eskalation.entscheide(state, report or INFRA_REPORT,
                                 policy=policy, **kw)


# --------------------------------------------------------------------------- #
# 1 · Reissleine — abgeschaltet ist der Abbruch-Weg unveraendert
# --------------------------------------------------------------------------- #
def test_aus_bricht_weiterhin_ab():
    ent = _ent(_state())                      # Feld fehlt = Alt-Aufrufer
    assert ent.abbruch is True
    assert ent.ziel == "ende"
    assert "max_laufzeit_s" in ent.grund
    assert "Abbruch-Weg" in ent.grund


def test_aus_explizit_falsy_bricht_ab():
    ent = _ent(_state(e3_laufzeit_melder=False))
    assert ent.abbruch is True


#: Der Abbruch-Grund des Vor-E3-Stands fuer genau `_state()` — WOERTLICH, nicht
#: per `endswith` (Gegencheck R3, `gpt-5.6-luna`: ein Teil-Vergleich laesst eine
#: veraenderte Satzmitte durch).
GRUND_VOR_E3 = ("Grenze max_laufzeit_s=%ds gerissen (%.0fs gelaufen) bei "
                "Situation PRUEF_INFRA_SONST — Abbruch-Weg."
                % (GRENZE, JETZT - START_UEBERZOGEN))


def test_aus_wortlaut_unveraendert():
    """Der Abbruch-Grund ist WOERTLICH derselbe Satz wie vor E3 — kein
    Melder-Anhang, keine veraenderte Satzmitte."""
    ent = _ent(_state())
    assert "ZEIT-MELDER" not in ent.grund
    assert ent.grund == GRUND_VOR_E3


# --------------------------------------------------------------------------- #
# 2 · Scharf — die Zeit bricht nicht mehr ab, meldet aber
# --------------------------------------------------------------------------- #
def test_scharf_bricht_wegen_zeit_NICHT_ab():
    ent = _ent(_state(e3_laufzeit_melder=True))
    assert ent.abbruch is False
    assert ent.ziel != "ende"


def test_scharf_meldet_die_gerissene_zeit_mit_wert():
    ent = _ent(_state(e3_laufzeit_melder=True))
    assert "ZEIT-MELDER" in ent.grund
    assert str(GRENZE) in ent.grund
    assert "%.0fs" % (JETZT - START_UEBERZOGEN) in ent.grund


def test_scharf_erreicht_die_erste_leiter_stufe():
    """Der eigentliche Zweck: die Situations-Leiter kommt ueberhaupt zum Zug.

    Gegen den Alt-Stand belegt — derselbe Zustand ohne Schalter bricht ab.
    """
    alt = _ent(_state())
    neu = _ent(_state(e3_laufzeit_melder=True))
    assert alt.abbruch is True and alt.neue_stufe == 0
    assert neu.abbruch is False and neu.neue_stufe >= 1


def test_scharf_unterhalb_der_grenze_meldet_nichts():
    """Negativfall — sonst haenge der Melder-Text immer dran."""
    ent = _ent(_state(e3_laufzeit_melder=True, lauf_start_ts=START_FRISCH))
    assert "ZEIT-MELDER" not in ent.grund
    assert ent.abbruch is False


def test_aus_unterhalb_der_grenze_ist_unveraendert():
    ent = _ent(_state(lauf_start_ts=START_FRISCH))
    assert ent.abbruch is False
    assert "ZEIT-MELDER" not in ent.grund


# --------------------------------------------------------------------------- #
# 3 · Die Runden bleiben begrenzt — E3 macht den Lauf NICHT unendlich
# --------------------------------------------------------------------------- #
def test_zaehler_grenze_greift_trotz_melder():
    """POSITION, nicht nur Wert: die Zeitpruefung faellt weg, die
    Versuchs-Grenze NICHT. Waere die Zaehler-Pruefung mit entfernt worden,
    liefe dieser Fall durch."""
    voll = eskalation.DEFAULT_POLICY["max_versuche_gesamt"]
    ent = _ent(_state(e3_laufzeit_melder=True, versuche_inhalt=voll))
    assert ent.abbruch is True
    assert "max_versuche_gesamt" in ent.grund
    # ... und der Zeit-Hinweis haengt trotzdem dran (Melde-Weg bleibt)
    assert "ZEIT-MELDER" in ent.grund


def test_stufen_grenze_greift_trotz_melder():
    fp = eskalation.fingerprint(
        eskalation.Situation.PRUEF_INFRA_SONST, _state(), INFRA_REPORT)
    st = _state(e3_laufzeit_melder=True,
                stufe=eskalation.DEFAULT_POLICY["max_stufen"],
                fingerprint_historie=[fp])
    ent = _ent(st)
    assert ent.abbruch is True
    assert "max_stufen" in ent.grund


def test_terminale_art_bleibt_terminal_trotz_melder():
    """Ein terminaler Fall wird VOR der Zeitpruefung entschieden — der Melder
    darf daran nichts aendern."""
    ent = _ent(_state(e3_laufzeit_melder=True, pruefen_returncode=3),
               report=SECRET_REPORT)
    assert ent.abbruch is True
    assert "terminal" in ent.grund


def test_infra_grenze_greift_trotz_melder():
    """`max_infra_versuche` — eine der drei Grenzen, die die E3-Suite nach dem
    Gegencheck-Befund von `gpt-5.4` selbst festnagelt statt sich auf
    Nachbar-Suiten zu verlassen."""
    st = _state(e3_laufzeit_melder=True,
                versuche_infra=eskalation.DEFAULT_POLICY["max_infra_versuche"])
    ent = _ent(st)
    assert ent.abbruch is True
    assert "max_infra_versuche" in ent.grund


def test_stale_grenze_greift_trotz_melder():
    st = {
        "test_commit_sha": "abc123", "lauf_start_ts": START_UEBERZOGEN,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
        "versuche_stale": eskalation.DEFAULT_POLICY["max_stale"],
        "modell_wechsel": 0, "fingerprint_historie": [],
        "build_returncode": 0, "test_returncode": 0,
        "test_gate_ok": False, "test_commit_sha_getestet": "alt",
        "e3_laufzeit_melder": True,
    }
    ent = eskalation.entscheide(st, {"findings": [], "exit_code": 0},
                                quelle="test", jetzt=JETZT)
    assert ent.abbruch is True
    assert "max_stale" in ent.grund


def test_modellwechsel_grenze_greift_trotz_melder():
    fp = eskalation.fingerprint(
        eskalation.Situation.PRUEF_INFRA_SONST, _state(), INFRA_REPORT)
    st = _state(
        e3_laufzeit_melder=True, stufe=1, fingerprint_historie=[fp],
        modell_wechsel=eskalation.DEFAULT_POLICY["max_modell_wechsel"])
    ent = _ent(st)
    assert ent.abbruch is True
    assert "max_modell_wechsel" in ent.grund


def test_melder_gilt_auch_fuer_eine_ANDERE_situation():
    """Der Melder haengt an der ZEIT, nicht an einer bestimmten Situation.
    Gegenprobe mit PRUEF_NO_GO statt der Infra-Panne."""
    alt = _ent(_state(), report=NO_GO_REPORT)
    neu = _ent(_state(e3_laufzeit_melder=True), report=NO_GO_REPORT)
    assert alt.abbruch is True                 # Alt-Stand: Zeit bricht ab
    assert neu.abbruch is False                # Melder: die Leiter kommt zum Zug
    assert "ZEIT-MELDER" in neu.grund
    assert neu.situation is eskalation.Situation.PRUEF_NO_GO


# --------------------------------------------------------------------------- #
# 4 · Die reine Hinweis-Funktion, ohne Umweg
# --------------------------------------------------------------------------- #
def test_hinweis_leer_ohne_startstempel():
    st = _state(e3_laufzeit_melder=True)
    st.pop("lauf_start_ts")
    assert eskalation.e3_laufzeit_hinweis(
        st, eskalation.DEFAULT_POLICY, JETZT) == ""


def test_hinweis_leer_bei_lauf_start_null():
    """`lauf_start_ts = 0.0` ist ein gueltiger Stempel, kein 'fehlt' —
    dieselbe Falle, die der Kern mit `is not None` vermeidet."""
    st = _state(e3_laufzeit_melder=True, lauf_start_ts=0.0)
    assert eskalation.e3_laufzeit_hinweis(
        st, eskalation.DEFAULT_POLICY, JETZT) != ""


def test_hinweis_leer_bei_schalter_aus():
    assert eskalation.e3_laufzeit_hinweis(
        _state(), eskalation.DEFAULT_POLICY, JETZT) == ""


def test_hinweis_genau_an_der_grenze_meldet_nicht():
    """Grenzfall: exakt `max_laufzeit_s` ist NICHT gerissen (`>`, nicht `>=`) —
    dieselbe Vergleichsrichtung wie im Alt-Stand."""
    st = _state(e3_laufzeit_melder=True, lauf_start_ts=JETZT - GRENZE)
    assert eskalation.e3_laufzeit_hinweis(
        st, eskalation.DEFAULT_POLICY, JETZT) == ""


def test_hinweis_eine_sekunde_darueber_meldet():
    st = _state(e3_laufzeit_melder=True, lauf_start_ts=JETZT - GRENZE - 1)
    assert "ZEIT-MELDER" in eskalation.e3_laufzeit_hinweis(
        st, eskalation.DEFAULT_POLICY, JETZT)


# --------------------------------------------------------------------------- #
# 4b · Abgeschaltete Eskalation (A1.6-Reissleine) — der Melder schweigt
# --------------------------------------------------------------------------- #
AUS_POLICY = dict(eskalation.DEFAULT_POLICY, aktiv=False)


def test_eskalation_abgeschaltet_bekommt_KEINEN_melder_anhang():
    """Gegencheck R2, A-Befund: bei `aktiv=False` liefert der Kern eine gerade
    Kette ohne Stufen und Zaehler. Ein Melde-Text, der dort eine Begrenzung
    'ueber die Versuchs-/Stufen-Zaehler' verspricht, waere schlicht falsch —
    und er wuerde einen Grund veraendern, der ohne E3 unveraendert bliebe."""
    mit = _ent(_state(e3_laufzeit_melder=True), policy=AUS_POLICY)
    ohne = _ent(_state(), policy=AUS_POLICY)
    assert "ZEIT-MELDER" not in mit.grund
    assert mit.grund == ohne.grund          # byte-gleich, Schalter egal
    assert mit.ziel == "ende"


def test_hinweis_funktion_schweigt_bei_abgeschalteter_eskalation():
    assert eskalation.e3_laufzeit_hinweis(
        _state(e3_laufzeit_melder=True), AUS_POLICY, JETZT) == ""


def test_hinweis_spricht_bei_aktiver_eskalation():
    """Negativfall zum Test darueber — sonst schwiege der Melder immer."""
    assert "ZEIT-MELDER" in eskalation.e3_laufzeit_hinweis(
        _state(e3_laufzeit_melder=True), eskalation.DEFAULT_POLICY, JETZT)


def test_zaehler_steigt_ueber_die_runden_bis_zur_grenze():
    """Die Behauptung 'jeder nicht-terminale Ruecksprung erhoeht vorher einen
    Zaehler' als Ablauf geprueft, nicht nur als Einzelwert: der Infra-Zaehler
    wird hochgezaehlt, bis die Grenze greift."""
    grenze = eskalation.DEFAULT_POLICY["max_infra_versuche"]
    zaehler = 0
    for _ in range(grenze + 1):
        ent = _ent(_state(e3_laufzeit_melder=True, versuche_infra=zaehler))
        if ent.abbruch:
            break
        assert ent.zaehler == "infra"
        zaehler += 1
    assert ent.abbruch is True
    assert zaehler == grenze
    assert "max_infra_versuche" in ent.grund


# --------------------------------------------------------------------------- #
# 5 · Verdrahtung + Alt-Aufrufer
# --------------------------------------------------------------------------- #
def test_cli_schalter_default_ist_aus():
    args = g._build_arg_parser().parse_args([
        "--welle-id", "TEST-E3", "--set-id", "ticket-9001",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "f", "--build-out-dir", "d",
        "--test-path", "t", "--native", "claude", "--prompt-file", "p",
    ])
    assert args.e3_laufzeit_melder == "aus"


def test_cli_schalter_scharf_wird_angenommen():
    args = g._build_arg_parser().parse_args([
        "--welle-id", "TEST-E3", "--set-id", "ticket-9001",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "f", "--build-out-dir", "d",
        "--test-path", "t", "--native", "claude", "--prompt-file", "p",
        "--e3-laufzeit-melder", "scharf",
    ])
    assert args.e3_laufzeit_melder == "scharf"


def test_state_feld_deklariert():
    assert "e3_laufzeit_melder" in g.GraphState.__annotations__


def test_kern_bleibt_erreichbar_und_signaturgleich():
    """Der Mantel darf Alt-Aufrufer nicht brechen: `entscheide` hat dieselbe
    Signatur wie vor E3, und der Kern ist weiterhin direkt aufrufbar."""
    import inspect
    sig = inspect.signature(eskalation.entscheide)
    assert list(sig.parameters) == [
        "state", "pruef_report", "quelle", "policy",
        "jetzt"]
    kern = eskalation._entscheide_kern(
        _state(), INFRA_REPORT, "pruefung", None, jetzt=JETZT)
    assert kern.abbruch is True          # Kern allein kennt keinen Melder
