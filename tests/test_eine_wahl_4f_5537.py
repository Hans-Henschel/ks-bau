"""4f: echter Adapter-Eingang, Abbruch vor Transport/Modell; keine Fremdstarts.
V5: maximal vier unabhaengige Dateien parallel laut Bau-Auftrag statt xdist.
"""
from types import SimpleNamespace

import pytest
import cli_adapter as ca
import modellkarte as mk
import verteiler


class StartGrenze(Exception):
    """Der Transport ist die erste ersetzte Systemgrenze."""


@pytest.fixture
def welt(monkeypatch):
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    karte = {("claude", "claude-haiku-5-5"): {"freigabe": {"routing"}, "basismodell": "haiku"},
             ("claude", "haiku"): {"freigabe": set(), "basismodell": "haiku"},
             ("claude", "claude-opus-5-6"): {"freigabe": {"code-review"}, "basismodell": "opus"},
             ("claude", "opus"): {"freigabe": set(), "basismodell": "opus"},
             ("pi", "bau-modell"): {"freigabe": {"bau"}, "basismodell": "bau"}}
    gelesen = []
    def quelle():
        gelesen.append(True)
        return karte
    monkeypatch.setattr(mk, "kategorie_quelle", quelle)
    def grenze():
        raise StartGrenze
    monkeypatch.setattr(verteiler, "aktiv", grenze)
    def args(**kw):
        return SimpleNamespace(**(dict(cli="claude", model="ohne-freigabe", lauf_rolle=None,
            helfer_lauf=False, freigabe_ausnahme=None, claude_code_review=False) | kw))
    return args, karte, gelesen


def test_direktstart_ohne_freigabe_abgewiesen(welt, capsys, monkeypatch):
    args, _, gelesen = welt
    for rolle in (None, "bauer"):
        assert ca.cmd_run(args(lauf_rolle=rolle)) == ca.EX_USAGE
        err = capsys.readouterr().err
        assert all(w in err for w in ("bauer", "ohne-freigabe", "pi/bau-modell", "--lauf-rolle"))
    assert len(gelesen) == 2
    def defekt():
        raise mk.ModellkarteError("Karte fehlt")
    monkeypatch.setattr(mk, "kategorie_quelle", defekt)
    assert ca.cmd_run(args(freigabe_ausnahme="Messung")) == ca.EX_USAGE
    assert "Karte fehlt" in capsys.readouterr().err
    # Auch die fruehe Alias-Aufloesung darf keinen Karten-Traceback ausloesen.
    assert ca.main(["run", "--cli", "claude", "--model", "haiku",
                    "--prompt-file", "nicht-gelesen.txt", "--lauf-rolle", "helfer"]) == ca.EX_USAGE
    assert "Freigabe-Riegel" in capsys.readouterr().err
    monkeypatch.setenv("KS_FAKE_CLI", "Attrappe")
    with pytest.raises(StartGrenze):
        ca.cmd_run(args())


def test_papier_helfer_bleibt_offen(welt, monkeypatch):
    args, _, gelesen = welt
    with pytest.raises(StartGrenze):
        ca.cmd_run(args(model="haiku", helfer_lauf=True, erlaube_datei_schreiben=True))
    assert len(gelesen) == 1, "Alias und Freigabe lesen dieselbe Karte"
    with pytest.raises(StartGrenze):
        ca.cmd_run(args(model="claude-haiku-5-5", lauf_rolle="helfer",
                        erlaube_datei_schreiben=True))
    # Main muss bereits vor der Mitschrift denselben vollen Startnamen tragen.
    gesehen = []
    def trace(fn, a):
        gesehen.append((a.model, ca._trace_felder(a, mit_kontingent=False)["model"]))
        return fn(a)
    monkeypatch.setattr(ca, "_mit_trace", trace)
    vorher = len(gelesen)
    with pytest.raises(StartGrenze):
        ca.main(["run", "--cli", "claude", "--model", "haiku",
                 "--prompt-file", "nicht-gelesen.txt", "--helfer-lauf"])
    assert gesehen == [("claude-haiku-5-5", "claude-haiku-5-5")]
    assert len(gelesen) == vorher + 1, "Alias vor Mitschrift und Riegel teilen eine Karte"


def test_messung_nur_mit_grund(welt, capsys):
    args, _, _ = welt
    for rolle in ("messung", "smoke"):
        for grund in (None, "", "  "):
            assert ca.cmd_run(args(lauf_rolle=rolle, freigabe_ausnahme=grund)) == ca.EX_USAGE
        with pytest.raises(StartGrenze):
            ca.cmd_run(args(lauf_rolle=rolle, freigabe_ausnahme="Bench-Vergleich"))
        err = capsys.readouterr().err
        assert "FREIGABE-AUSNAHME" in err and "ohne-freigabe" in err and "Bench-Vergleich" in err
    a = args(lauf_rolle="messung", freigabe_ausnahme="Bench-Vergleich")
    assert ca._trace_felder(a, mit_kontingent=False)["freigabe_ausnahme"] == "Bench-Vergleich"


def test_ausnahme_oeffnet_keine_pruef_rolle(welt):
    args, _, _ = welt
    for rolle, noetig in mk.LAUF_ROLLEN_FREIGABEN.items():
        if "pruefung" not in noetig or rolle in ("smoke", "messung"):
            continue
        assert ca.cmd_run(args(lauf_rolle=rolle, freigabe_ausnahme="Bench")) == ca.EX_USAGE
    assert ca.cmd_run(args(model="opus", lauf_rolle="pruefer-audit")) == ca.EX_USAGE
    with pytest.raises(StartGrenze):
        ca.cmd_run(args(model="opus", lauf_rolle="pruefer-audit", claude_code_review=True))


def test_verteilter_lauf_prueft_vor_dem_absenden(welt, monkeypatch):
    args, _, _ = welt
    aufrufe = []
    monkeypatch.setattr(verteiler, "aktiv", lambda: aufrufe.append("aktiv") or True)
    assert ca.cmd_run(args(lauf_rolle="bauer")) == ca.EX_USAGE
    assert aufrufe == []
    a = args(lauf_rolle="messung", freigabe_ausnahme="Messzweck")
    from pathlib import Path
    befehl = ca._verteiler_befehl(a, Path.cwd())
    assert befehl[befehl.index("--freigabe-ausnahme") + 1] == "Messzweck"
    assert "--freigabe-ausnahme" in verteiler.MITSCHRIFT_ARGUMENTE


def test_aufrufer_nennen_ihren_grund(welt, monkeypatch):
    import abnahme_router_matrix as ab
    import langstack_bau as lb
    import langstack_probe as lp
    args, karte, _ = welt
    karte[("claude", "claude-haiku-5-5")]["freigabe"] = set()
    aufrufe = []
    def lauf(argv, *a, **kw):
        aufrufe.append(argv)
        return SimpleNamespace(returncode=0, stdout='{"raw_output":"ok"}', stderr="")
    monkeypatch.setattr(ab, "_run", lauf)
    for _, cli, model, _ in ab.ROUTERS + ab.SUBS:
        ab.ask(cli, model, "Prompt", 1)
    for argv in aufrufe:
        assert "--freigabe-ausnahme" in argv
        grund = argv[argv.index("--freigabe-ausnahme") + 1]
        assert grund.strip()
        with pytest.raises(StartGrenze):
            ca.cmd_run(args(cli=argv[argv.index("--cli") + 1],
                            model=argv[argv.index("--model") + 1],
                            lauf_rolle="abnahme", freigabe_ausnahme=grund))
    karte[("claude", "claude-haiku-5-5")]["freigabe"] = {"routing"}
    ab.ask("claude", "claude-haiku-5-5", "Prompt", 1)
    assert "--freigabe-ausnahme" not in aufrufe[-1]
    # Echte Argumentliste der Gegenprobe, nicht nachgebaute Adapter-Argumente.
    import gegenprobe_test as gp
    monkeypatch.setattr(gp, "_git", lambda *a: "def kern(): return 1")
    grenze = []
    exits = []
    def gegenprobe_lauf(argv, *a, **kw):
        try:
            rc = ca.main(argv[2:])
        except StartGrenze:
            grenze.append(argv)
            rc = 0
        exits.append(rc)
        return rc, '{"raw_output":"","meta":{"returncode":0}}', ""
    monkeypatch.setattr(gp, "_lauf_sichtbar", gegenprobe_lauf)
    import tempfile
    import contextlib
    from pathlib import Path
    monkeypatch.setattr(gp.git_lesen, "mit_index_kopie", lambda *a: contextlib.nullcontext({}))
    monkeypatch.setattr(gp, "_git_mit_env", lambda *a: "kern.py\0")
    # H5: nur Bericht und Prompt in eigenen Wegwerf-Ordnern. main -> _auswerten
    # -> _erzeuge -> echter Adapter-Riegel; Git und Modell sind Systemgrenzen.
    with tempfile.TemporaryDirectory() as ort:
        bericht = Path(ort) / "bericht.md"
        bericht.write_text("Rückverfolgung: tests/test_kern.py::test_kern | Plan | Satz\n",
                           encoding="utf-8")
        for optionen, erlaubt in (([], True),
                                 (["--erzeuger-modell", "ohne-freigabe", "--erzeuger-grund", "Gegenprobe"], True),
                                 (["--erzeuger-modell", "ohne-freigabe"], False)):
            vorher = len(grenze)
            # Die leere Modellantwort endet erwartbar als nicht pruefbar, nicht
            # als echte Gegenprobe; hier wird allein die Startgrenze gemessen.
            assert gp.main(["--repo", ort, "--base", "BASE", "--head", "HEAD",
                            "--tests", "tests/test_kern.py::test_kern", "--anzahl", "1",
                            "--bericht-file", str(bericht), *optionen]) == 3
            assert len(grenze) - vorher == int(erlaubt)
            assert exits[-1] == (ca.EX_OK if erlaubt else ca.EX_USAGE)
        assert grenze[0][grenze[0].index("--model") + 1] == "claude-haiku-5-5"
        assert grenze[1][grenze[1].index("--freigabe-ausnahme") + 1] == "Gegenprobe"
    for modul in (lb, lp):
        argv = modul.adapter_argv("claude", "ohne-freigabe", "prompt")
        assert "--freigabe-ausnahme" in argv
        with pytest.raises(StartGrenze):
            ca.cmd_run(args(lauf_rolle="messung", freigabe_ausnahme=argv[argv.index("--freigabe-ausnahme") + 1]))
