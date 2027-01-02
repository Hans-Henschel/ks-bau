"""E7.12e (a), #2678: --helfer-lauf legt Helfer-Laeufe von cli_adapter auf Rang 2 (Stelle `helfer`,
Zusatzfeld `quelle: cli_adapter`); ohne Schalter bleibt es Stelle `cli_adapter`, Rang 5.

Echte Startkoordination in einem Wegwerf-Ordner (``KS_START_DIR``), nur das Modell-Kind ist ersetzt.
Keine echten Modell-Laeufe, keine Wartezeiten.
"""
import json
import math
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import cli_adapter  # noqa: E402
import startkoordination as sk  # noqa: E402


@pytest.fixture
def welt(tmp_path, monkeypatch):
    verz = tmp_path / "start"
    monkeypatch.setenv("KS_START_DIR", str(verz))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("RUNNER_NAME", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    monkeypatch.setattr(sk, "messen", lambda: 10.0)
    monkeypatch.setattr(cli_adapter, "_resolve_bin", lambda cli: "fake-bin")
    monkeypatch.setattr(cli_adapter, "_trace_an", lambda: False)
    aufrufe = []
    nr_dateien = []

    def fake_spawn(argv, stdin, timeout, **kw):
        aufrufe.append(list(argv))
        # der Einlass wird gehalten, solange das Kind laeuft: Nummern-Datei lesen
        for p in sorted(verz.glob("nr_*.json")):
            nr_dateien.append(json.loads(p.read_text(encoding="ascii")))
        return "VERDIKT GO\n", "", 0

    monkeypatch.setattr(cli_adapter, "_spawn", fake_spawn)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Harmloser Prompt.\n", encoding="utf-8")
    return verz, prompt, aufrufe, nr_dateien


def _args(prompt, **extra):
    basis = dict(cli="opencode", model="opencode-go/glm-5.3-flash", prompt_file=str(prompt), effort=None,
                 timeout=0, set_id="ticket-2678")
    basis.update(extra)
    return Namespace(**basis)


def _ereignisse(verz):
    pfad = verz / "ereignisse.jsonl"
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z.get("ereignis", "einlass") == "einlass"]


def test_ohne_schalter_bleibt_stelle_cli_adapter_rang_5(welt, capsys):
    verz, prompt, aufrufe, nr_dateien = welt
    assert cli_adapter.cmd_run(_args(prompt)) == 0
    capsys.readouterr()
    assert len(aufrufe) == 1
    ev = _ereignisse(verz)
    assert [(z["stelle"], z["rang"]) for z in ev] == [("cli_adapter", 5)]
    assert "quelle" not in ev[0]
    assert nr_dateien and "quelle" not in nr_dateien[0]


def test_mit_schalter_stelle_helfer_rang_2_und_quelle(welt, capsys):
    verz, prompt, aufrufe, nr_dateien = welt
    assert cli_adapter.cmd_run(_args(prompt, helfer_lauf=True)) == 0
    capsys.readouterr()
    ev = _ereignisse(verz)
    assert [(z["stelle"], z["rang"], z.get("quelle")) for z in ev] == [("helfer", 2, "cli_adapter")]
    assert nr_dateien[0]["stelle"] == "helfer" and nr_dateien[0]["quelle"] == "cli_adapter"
    assert nr_dateien[0]["rang"] == 2


def test_helfer_lauf_mit_papier_schreiben_startet_auf_rang_2(welt, capsys):
    verz, prompt, aufrufe, _ = welt
    code = cli_adapter.cmd_run(_args(prompt, helfer_lauf=True, erlaube_datei_schreiben=True,
                                     anlass="pruefung", lauf_rolle="worker"))
    capsys.readouterr()
    assert code == 0 and len(aufrufe) == 1
    assert [(z["stelle"], z["rang"]) for z in _ereignisse(verz)] == [("helfer", 2)]


@pytest.mark.parametrize("extra", [
    {"anlass": "bau"},
    {"lauf_rolle": "bauer"},
    {"lauf_rolle": "planer"},
    {"lauf_rolle": "test-schreiber"},
])
def test_widerspruch_bricht_vor_einlass_mit_exit_2_ab(welt, capsys, extra):
    verz, prompt, aufrufe, _ = welt
    code = cli_adapter.cmd_run(_args(prompt, helfer_lauf=True, **extra))
    err = capsys.readouterr().err
    assert code == 2
    assert "--helfer-lauf widerspricht" in err
    assert aufrufe == []
    assert not verz.exists() or not list(verz.glob("nr_*.json"))
    assert _ereignisse(verz) == []


def test_widerspruch_ohne_schalter_ist_kein_widerspruch(welt, capsys):
    verz, prompt, aufrufe, _ = welt
    assert cli_adapter.cmd_run(_args(prompt, anlass="bau", lauf_rolle="bauer")) == 0
    capsys.readouterr()
    assert [(z["stelle"], z["rang"]) for z in _ereignisse(verz)] == [("cli_adapter", 5)]


def test_helfer_schalter_und_rolle_gehen_nie_ans_cli_argv(welt, capsys):
    # E7.12e (a), #2678: --helfer-lauf und --lauf-rolle sind Adapter-Etiketten
    # (Stellen-Wahl bzw. Mitschrift) und duerfen nie in das argv des Modell-CLI
    # gelangen (`--lauf-rolle` geht NIE an ein CLI-argv, cli_adapter.py:602-603).
    _verz, prompt, aufrufe, _ = welt
    code = cli_adapter.cmd_run(_args(prompt, helfer_lauf=True, lauf_rolle="worker"))
    capsys.readouterr()
    assert code == 0 and len(aufrufe) == 1
    argv = aufrufe[0]
    assert "--helfer-lauf" not in argv
    assert "--lauf-rolle" not in argv
    assert "worker" not in argv


def test_parser_kennt_schalter_und_default_aus(capsys):
    with pytest.raises(SystemExit) as e:
        cli_adapter.main(["run", "--help"])
    assert e.value.code == 0
    assert "--helfer-lauf" in capsys.readouterr().out


def test_tabellen_unveraendert_keine_neue_stelle():
    assert "helfer" in sk.STELLEN and "cli_helfer" not in sk.STELLEN
    assert sk.RANG_JE_STELLE["helfer"] == 2
    assert sk.RANG_JE_STELLE["cli_adapter"] == 5 and sk.RANG_JE_STELLE["build"] == 5


# --- Quellen-Test: Bau-Aufrufer tragen den Schalter nie (Schicht 3) -----------------------------
@pytest.mark.parametrize("name", [
    "build.py", "gegencheck.py", "langstack_bau.py", "langstack_probe.py",
    "worker_start.py", "holdout_probe.py",
])
def test_bau_aufrufer_tragen_den_schalter_nie(name):
    pfad = SCRIPTS / name
    if not pfad.exists():
        pytest.skip(f"{name} fehlt")
    assert "--helfer-lauf" not in pfad.read_text(encoding="utf-8-sig")
    assert "helfer_lauf" not in pfad.read_text(encoding="utf-8-sig")


# --- Altleser: Eintrag mit `quelle` wird angenommen --------------------------------------------
def altleser_eintrag_pruefen(t):
    """Feste Kopie des Pruefers fuer Nummern-Dateien VOR E7.12e (ohne `quelle`), unabhaengig vom Produkt."""
    stellen = ("cli_adapter", "build", "gegencheck", "graph_pytest", "ci", "helfer", "landen")

    def ganz(x, lo=1, hi=2**62):
        return isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi

    def zahl(x):
        return (not isinstance(x, bool) and isinstance(x, (int, float))
                and -10**12 <= x <= 10**12 and math.isfinite(x))

    assert isinstance(t, dict)
    assert ganz(t.get("nr")) and ganz(t.get("pid"), 1, 2**31 - 1)
    assert zahl(t.get("start")) and zahl(t.get("eintritt"))
    assert t.get("zustand") in ("wartet", "eingelassen")
    assert t.get("stelle") in stellen and isinstance(t.get("set"), str)
    if "runner" in t:
        assert isinstance(t["runner"], str)
    if "rang" in t:
        assert ganz(t["rang"], 1, 6)
    if "vorgriff" in t:
        assert zahl(t["vorgriff"]) and t["vorgriff"] >= 0
    if "vorrang" in t:
        assert isinstance(t["vorrang"], str)


def test_altleser_nimmt_nummern_datei_mit_quelle_an(welt, capsys):
    _, prompt, _, nr_dateien = welt
    cli_adapter.cmd_run(_args(prompt, helfer_lauf=True))
    capsys.readouterr()
    assert nr_dateien[0]["quelle"] == "cli_adapter"
    altleser_eintrag_pruefen(nr_dateien[0])
    sk._eintrag_pruefen(nr_dateien[0])  # und der heutige Pruefer


def test_eintrag_pruefen_weist_quelle_kein_text_ab():
    gut = {"nr": 1, "pid": 1, "start": 1.0, "eintritt": 1.0, "zustand": "wartet",
           "stelle": "helfer", "set": "x", "rang": 2, "vorgriff": 1.0, "vorrang": ""}
    sk._eintrag_pruefen({**gut, "quelle": "cli_adapter"})
    with pytest.raises(ValueError):
        sk._eintrag_pruefen({**gut, "quelle": 5})


def test_anfragen_quelle_nur_wenn_gesetzt(welt):
    verz, _, _, _ = welt
    t1 = sk.anfragen("helfer", "a", quelle="cli_adapter")
    t2 = sk.anfragen("helfer", "b")
    sk.freigeben(t1)
    sk.freigeben(t2)
    ev = _ereignisse(verz)
    assert ev[0].get("quelle") == "cli_adapter" and "quelle" not in ev[1]
    z = json.loads((verz / "zaehler.json").read_text(encoding="utf-8"))
    assert set(z) == {"naechste_nr", "letzter_einlass", "einlass_total"}
