"""SYS-GRAPH-PFLEGE-01 E9 (Ticket #2228): Pruefer-Override beim Fortsetzen.

Befund 103-t1844 / Luecke 9: ein `--pruefer-override`, der beim Fortsetzen
(`--fortsetzen go`) angegeben wird, ging verloren; der Plan-Gegencheck lief mit
dem Start-Paar. Beispiele des Plans (verbindliche Bau-Vorgabe):

1. Nachstellung 103-t1844: Start, Halt, Fortsetzen mit Override; der folgende
   Plan-Gegencheck laeuft mit genau diesen Pruefern (je Slot zusammengefuehrt).
2. Ohne Override beim Fortsetzen gilt der im Faden gespeicherte unveraendert.
3. Ein ungueltiger Override beim Fortsetzen endet vor dem Fortsetzen benannt
   (a: `gp.main`, b: Vorflug im Starter); ein gueltiger wird im Vorflug gemeldet.

Echter Graph + Checkpoint-DB (Halt vor `gegencheck_node`), Modelle und
`gegencheck.py` als Prozessgrenze ersetzt; kein Netz, kein Modellstart.
"""
import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten Graph mit Checkpoint-DB und echtem Halt/Fortsetzen ueber den Faden; genau diese Prozessgrenze (Override im Faden-Zustand, argv an gegencheck.py) ist das Pruefziel",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

import graph_starter as gs  # noqa: E402
from test_graph_prototype_w_graph2 import gp  # noqa: E402
import test_graph_steuer_profil as _steuer_profil  # noqa: E402
from test_graph_steuer_profil import _profil  # noqa: E402
from test_graph_starter import _basis_args, _modell_ok  # noqa: E402

# Fixture der Steuer-Profil-Tests (Checkpoint-DB, Prozessgrenze als Attrappe).
lauf = _steuer_profil.lauf

# Freigegebene Pruefer laut Modellkarte (Freigabe `pruefung`).
_PRUEFER_0 = (0, "pi", "openai/gpt-6.1-sol")
_PRUEFER_1 = (1, "opencode", "commandcode/z-ai/glm-5.3-flash")
_START_0 = (0, "opencode", "deepseek/deepseek-flash")
_START_1 = (1, "claude", "claude-sonnet-5-6")


def _argv_form(eintraege):
    return ["%d=%s:%s" % (i, c, m) for i, c, m in eintraege]


def _plan_gc_overrides(aufrufe):
    """Die `--pruefer-override`-Werte der Plan-Gegencheck-Aufrufe (argv an
    `gegencheck.py ... --pruef-art plan`), je Aufruf eine Liste."""
    ergebnis = []
    for cmd in aufrufe:
        teile = [str(c) for c in cmd]
        if str(gp.GEGENCHECK_SCRIPT) in teile and "plan" in teile:
            ergebnis.append([teile[i + 1] for i, a in enumerate(teile)
                             if a == "--pruefer-override"])
    return ergebnis


def _mit_aufzeichnung(monkeypatch):
    """Zeichnet die argv aller Prozessaufrufe auf und reicht an die Attrappe
    der `lauf`-Fixture weiter (die Prozessgrenze bleibt ersetzt)."""
    aufrufe = []
    dahinter = gp.subprocess.run

    def aufzeichnen(cmd, *a, **k):
        aufrufe.append(list(cmd))
        return dahinter(cmd, *a, **k)

    monkeypatch.setattr(gp.subprocess, "run", aufzeichnen)
    return aufrufe


def _halt_vor_plan_gegencheck(lauf, start_override, monkeypatch):
    """Erster Lauf bis zum statischen Halt VOR `gegencheck_node` (Faden mit
    dem Start-Override); gibt (state, aufrufe) zurueck."""
    state, profile, pfad = lauf
    _profil(profile, pfad, "regie", vor=["gegencheck_node"])
    aufrufe = _mit_aufzeichnung(monkeypatch)
    erster = gp.run(dict(state, pruefer_override=list(start_override)),
                    steuer_profil="regie")
    assert erster["statisch_halt_vor"] == ["gegencheck_node"]
    assert _plan_gc_overrides(aufrufe) == [], "Plan-Gegencheck lief vor dem Halt"
    return state, aufrufe


# ---------------------------------------------------------------------------
# Beispiel 1: Override beim Fortsetzen gilt fuer den Plan-Gegencheck
# ---------------------------------------------------------------------------

def test_beispiel_1_override_beim_fortsetzen_gilt_im_plan_gegencheck(
        lauf, monkeypatch):
    """103-t1844: Start ohne Override, Halt, `--fortsetzen go` mit zwei
    Pruefern — der Plan-Gegencheck bekommt genau diese zwei."""
    state, aufrufe = _halt_vor_plan_gegencheck(lauf, [], monkeypatch)
    zweiter = gp.run(dict(state, pruefer_override=[_PRUEFER_0, _PRUEFER_1]),
                     fortsetzen="go", steuer_profil="test")
    assert _plan_gc_overrides(aufrufe) == [_argv_form([_PRUEFER_0, _PRUEFER_1])]
    assert [tuple(e) for e in zweiter["pruefer_override"]] == [
        _PRUEFER_0, _PRUEFER_1]


def test_beispiel_1_override_beim_fortsetzen_ersetzt_start_paar(
        lauf, monkeypatch):
    """Der beim Fortsetzen genannte Slot ersetzt den Start-Wert desselben Slots."""
    state, aufrufe = _halt_vor_plan_gegencheck(
        lauf, [_START_0, _START_1], monkeypatch)
    gp.run(dict(state, pruefer_override=[_PRUEFER_0, _PRUEFER_1]),
           fortsetzen="go", steuer_profil="test")
    assert _plan_gc_overrides(aufrufe) == [_argv_form([_PRUEFER_0, _PRUEFER_1])]


def test_beispiel_1_ein_slot_beim_fortsetzen_je_slot_zusammengefuehrt(
        lauf, monkeypatch):
    """Nur Slot 0 beim Fortsetzen, Slot 1 steht im Faden: beide gelten."""
    state, aufrufe = _halt_vor_plan_gegencheck(lauf, [_START_1], monkeypatch)
    zweiter = gp.run(dict(state, pruefer_override=[_PRUEFER_0]),
                     fortsetzen="go", steuer_profil="test")
    assert _plan_gc_overrides(aufrufe) == [_argv_form([_PRUEFER_0, _START_1])]
    assert [tuple(e) for e in zweiter["pruefer_override"]] == [
        _PRUEFER_0, _START_1]


# ---------------------------------------------------------------------------
# Beispiel 2: ohne Override beim Fortsetzen gilt der gespeicherte
# ---------------------------------------------------------------------------

def test_beispiel_2_ohne_override_gilt_der_gespeicherte(lauf, monkeypatch):
    state, aufrufe = _halt_vor_plan_gegencheck(
        lauf, [_START_0, _START_1], monkeypatch)
    # `main` legt ohne Angabe eine leere Liste in den Zustand.
    zweiter = gp.run(dict(state, pruefer_override=[]),
                     fortsetzen="go", steuer_profil="test")
    assert _plan_gc_overrides(aufrufe) == [_argv_form([_START_0, _START_1])]
    assert [tuple(e) for e in zweiter["pruefer_override"]] == [
        _START_0, _START_1]


def test_beispiel_2_ohne_override_ohne_gespeicherten_bleibt_leer(
        lauf, monkeypatch):
    state, aufrufe = _halt_vor_plan_gegencheck(lauf, [], monkeypatch)
    gp.run(dict(state, pruefer_override=[]), fortsetzen="go",
           steuer_profil="test")
    assert _plan_gc_overrides(aufrufe) == [[]]


# ---------------------------------------------------------------------------
# Beispiel 3a: ungueltiger Override beim Fortsetzen endet vor dem Fortsetzen
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("wert", ["kaputt", "1=opencode", "2=claude:m",
                                  "0=claude:"])
def test_beispiel_3a_main_ungueltiger_override_endet_vor_dem_fortsetzen(
        monkeypatch, capsys, wert):
    def verboten(*a, **kw):
        pytest.fail("Fortsetzen/Prozessstart trotz ungueltigem Override")
    monkeypatch.setattr(gp, "run", verboten)
    monkeypatch.setattr(gp.subprocess, "run", verboten)
    rc = gp.main(["--welle-id", "TEST-e9", "--set-id", "ticket-2228",
                  "--fortsetzen", "go", "--pruefer-override", wert])
    assert rc != 0
    assert "FEHLER: --pruefer-override" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Beispiel 3b: Vorflug im Starter beim Fortsetzen
# ---------------------------------------------------------------------------

def _vorflug_args(tmp_path, wert):
    args = gs.build_parser().parse_args(
        _basis_args(tmp_path) + ["--fortsetzen", "go",
                                 "--pruefer-override", wert])
    assert args.fortsetzen == "go"
    return args


def test_beispiel_3b_vorflug_formfehler_beim_fortsetzen(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    fehler = gs._vorflug_pruefer_override(
        _vorflug_args(tmp_path, "1=opencode"), None)
    assert fehler and "--pruefer-override" in fehler


def test_beispiel_3b_vorflug_ohne_freigabe_beim_fortsetzen(
        tmp_path, monkeypatch):
    import gegencheck
    _modell_ok(monkeypatch)
    monkeypatch.setattr(gegencheck, "_pruefkarte", lambda: {})
    fehler = gs._vorflug_pruefer_override(
        _vorflug_args(tmp_path, "1=claude:sonnet"), None)
    assert fehler and "keine Freigabe" in fehler


def test_beispiel_3b_vorflug_meldet_uebernommenen_override_beim_fortsetzen(
        tmp_path, monkeypatch, capsys):
    """Gueltiger Override beim Fortsetzen: kein Fehler, aber eine Zeile auf
    stderr nennt den Override und das Fortsetzen (Wortlaut nicht festgenagelt)."""
    _modell_ok(monkeypatch)
    wert = "0=%s:%s" % _PRUEFER_0[1:]
    fehler = gs._vorflug_pruefer_override(_vorflug_args(tmp_path, wert), None)
    assert fehler is None
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines()
              if "Fortsetz" in z and _PRUEFER_0[2] in z]
    assert zeilen, "keine Vorflug-Meldung zum Override beim Fortsetzen: %r" % err


def test_beispiel_3b_vorflug_ohne_fortsetzen_meldet_kein_fortsetzen(
        tmp_path, monkeypatch, capsys):
    """Gegenprobe: ohne `--fortsetzen` keine Fortsetz-Meldung."""
    _modell_ok(monkeypatch)
    args = gs.build_parser().parse_args(
        _basis_args(tmp_path) + ["--pruefer-override",
                                 "0=%s:%s" % _PRUEFER_0[1:]])
    assert args.fortsetzen is None
    assert gs._vorflug_pruefer_override(args, None) is None
    assert "Fortsetz" not in capsys.readouterr().err
