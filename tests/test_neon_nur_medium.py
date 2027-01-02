"""#5420/#6084: Neon nutzt beim Pruefen die Kartenstufe, sein Anteil bleibt gleich.

Naechster vorhandener Test: tests/test_w_agy_neon_reihenfolge.py (Stufen-Namen
und Karten-Freigaben). Nur diese Datei faengt die Pruefer-WAHL: gestarteter
Name, Reihum-Vermerk, Override und Ersatz.

Teil 2 (Hans 2026-12-24; Pruef-Ausnahme Hans 2026-12-30): Adapter-Eingang ohne Aufgabe,
Bauer-Wahl, fester Bau-Weg, Erstwahl im Graph und Fall-Probe. Naechste
vorhandene Tests dazu: tests/test_w_agy_bau_wie_pi.py (Adapter mit ersetztem
Prozessstart), tests/test_build_bauschleife.py (Bauer-Wahl und cmd_build).

Ersetzt wird nur an Systemgrenzen (V4): Programmsuche, Prozessstart,
Zugangsliste, Adapter-Lauf, Namenspruefung gegen die Live-Liste; Rotations- und
Sperr-Speicher liegen in tmp_path. Kein Netz, kein Modell-Lauf.
"""
import contextlib
import io
import json
import types

import pytest

import build
import cli_adapter as ca
import eskalation as es
import gegencheck as gc
import graph_prototype_w_graph2 as gp
import graph_starter as gs
import holdout_probe as hp
import langstack_bau as lb
import model_registry as mr
import pruefer_rotation as pr
import worker_start as ws
from bench.gobias import gobias_messung as gm
from bench.pruefreihe2 import pruefgut_bau as pg
from bench.pruefreihe2 import r1_start as rs

_MEDIUM = "agy/gemini-4-neon-medium"
_STUFEN = ["agy/gemini-4-neon-%s" % s for s in ("low", "medium", "high", "xhigh")]
_NEONS = [{"cli": "agy", "model": m} for m in _STUFEN]
_GPT = ("opencode", "openai/gpt-6.1-sol")
_DEEPSEEK = ("opencode", "opencode-go/deepseek-v4.1-flash")


def _ist_neon(model):
    return model.startswith("agy/gemini-4-neon")


def _pool(*paare):
    return _NEONS + [{"cli": c, "model": m} for c, m in paare]


def _neon_zuerst(kandidaten):
    return sorted(kandidaten, key=lambda k: (not _ist_neon(k["model"]),
                                             k["familie"] != "openai", k["model"]))


def _karten_pool():
    karte = gc._pruefkarte()
    return karte, [{"cli": c, "model": m} for (c, m), u in karte.items()
                   if "pruefung" in u.get("freigabe", ())]


def _laeufe(ordner, gesperrt, anzahl=24):
    """(Paare, Vermerk nach jedem Lauf) der echten Wahl in einer Sperr-Lage."""
    karte, pool = _karten_pool()
    pfad = str(ordner / "rotation.json")
    ok, _bis = pr.merke_sperre(gesperrt, pfad=pfad, melder=lambda t: None)
    assert ok
    paare, vermerke = [], []
    for _ in range(anzahl):
        paar, _quelle, _reserve = gc.waehle_pairing(
            "claude", kandidaten_fn=lambda: pool, karte_fn=lambda: karte,
            reserve_fn=lambda: [], rotation_pfad=pfad, pruef_art="plan",
            pruef_stufe="schwer", melder=lambda t: None)
        paare.append(paar)
        vermerke.append(pr.lies(pfad).get("claude"))
    return paare, vermerke


def _pruefkarte_high(tmp_path, monkeypatch):
    """Feste Test-Kopie statt Abhaengigkeit von der spaeteren Karten-Einstellung."""
    zeilen = []
    in_e = False
    for z in mr._kartentabellen.lese_zeilen():
        if z.startswith("## "):
            in_e = z.startswith("## Tabelle E")
        if not in_e:
            zeilen.append(z)
    ohne_e = tmp_path / "karte-ohne-e.md"
    ohne_e.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    pruefname = "agy/gemini-4-neon-high"
    zeilen += ["", "## Tabelle E — Start je Aufgabe", "",
               "| basismodell | aufgabe | startet_als | beleg |", "|---|---|---|---|",
               "| Gemini 4 Neon | pruefung | %s | Test #6084 |" % pruefname]
    kopie = tmp_path / "karte-high.md"
    kopie.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    monkeypatch.setattr(mr._kartentabellen, "_REFERENZ_PFAD", str(kopie))
    monkeypatch.setattr(mr, "_KARTENLISTEN", None)
    return pruefname, ohne_e


def test_auswahl_nur_medium_gleicher_anteil(tmp_path, monkeypatch):
    # Hans 2026-12-30: Pruef-Start nach Tabelle E, Rotations-Anteil unveraendert.
    pruefname, ohne_e = _pruefkarte_high(tmp_path, monkeypatch)
    for gesperrt in ("opencode-go", "openai"):
        vor, nach = tmp_path / (gesperrt + "-vor"), tmp_path / (gesperrt + "-nach")
        vor.mkdir()
        nach.mkdir()
        with monkeypatch.context() as m:
            m.setattr(mr, "STARTNAMEN", {}, raising=False)
            m.setattr(mr._kartentabellen, "_REFERENZ_PFAD", str(ohne_e))
            m.setattr(mr, "_KARTENLISTEN", None)
            paare_vor, vermerke_vor = _laeufe(vor, gesperrt)
        paare_nach, vermerke_nach = _laeufe(nach, gesperrt)

        neon_nach = [m for paar in paare_nach for _c, m in paar if _ist_neon(m)]
        assert neon_nach, "Neon kam nie dran (%s)" % gesperrt
        assert set(neon_nach) == {pruefname}, gesperrt
        assert vermerke_nach == vermerke_vor, gesperrt
        assert paare_nach == [[(c, pruefname if _ist_neon(m) else m) for c, m in paar]
                              for paar in paare_vor], gesperrt


def test_nachtrag_haelt_platz(tmp_path, monkeypatch):
    """Ohne Rueckuebersetzung am Laufende kaeme ein Pruef-Startname als Platz dazu."""
    # Hans 2026-12-30: Start nach Tabelle E; low bleibt davon unterscheidbarer Platz.
    pruefname, _ = _pruefkarte_high(tmp_path, monkeypatch)
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *a, **k: None)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a, **k: (True, ""))

    def adapter(cli, model, *a, **k):
        return {"cli": cli, "model": model, "adapter_exit": 0,
                "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": ""}

    monkeypatch.setattr(gc, "run_adapter", adapter)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    pfad = str(tmp_path / "rotation.json")
    args = types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=5,
        pruef_art=None, _kandidaten_fn=lambda: [_NEONS[0], _pool(_DEEPSEEK)[-1]],
        _rotation_pfad=pfad)
    ausgabe = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)

    assert len(json.loads(ausgabe.getvalue())["findings"]) == 2
    vermerk = pr.lies(pfad)["claude"]
    assert len(vermerk) == 2, vermerk
    assert pr.schluessel("agy", pruefname) not in vermerk, vermerk


    # Eskalations-Ersatz: Wahl -> Pin -> Lauf. Gezogen ist der Platz neon-low;
    # genau er (nicht der Pruef-Startname) muss im Vermerk stehen.
    pfad = str(tmp_path / "rotation-eskalation.json")
    args._rotation_pfad = pfad
    monkeypatch.setattr(pr, "speicher_pfad", lambda: pfad)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **k: [dict(_NEONS[0])])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    ((slot, cli, model),) = _eskaliere(_GPT).pruefer_override
    args.pruefer_override = ["%d=%s:%s" % (slot, cli, model),
                             "1=%s:%s" % _DEEPSEEK]
    ausgabe = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)

    assert json.loads(ausgabe.getvalue())["findings"][slot]["model"] == pruefname
    vermerk = pr.lies(pfad)["claude"]
    assert pr.schluessel("agy", _STUFEN[0]) in vermerk, vermerk
    assert pr.schluessel("agy", pruefname) not in vermerk, vermerk


def _eskaliere(ausgefallen):
    """Echte Eskalations-Wahl: `ausgefallen` (Slot 0) faellt zum zweiten Mal aus."""
    bericht = {"exit_code": 1, "findings": [
        {"cli": ausgefallen[0], "model": ausgefallen[1], "adapter_exit": 1,
         "returncode": 0, "verdict": None, "stderr_tail": "", "raw_output": ""},
        {"cli": _DEEPSEEK[0], "model": _DEEPSEEK[1], "adapter_exit": 0,
         "returncode": 0, "verdict": "GO", "raw_output": "VERDIKT: GO\n"}]}
    stand = {"welle_id": "TEST-neon", "set_id": "ticket-9001", "native": "claude",
             "build_returncode": 0, "test_returncode": 0, "test_commit_sha": "abc123",
             "test_gate_ok": True, "test_output_tail": [], "pruefen_returncode": None,
             "stufe": 1, "versuche_inhalt": 0, "versuche_infra": 1,
             "versuche_stale": 0, "modell_wechsel": 0, "pruefer_override": [],
             "effort_override": [], "lauf_start_ts": 1000.0, "eskalation_aktiv": True}
    stand["fingerprint_historie"] = [es.fingerprint(
        es.Situation.PRUEF_INFRA_SONST, stand, bericht)]
    # Uhr an den Lauf-Start koppeln, sonst reisst die Laufzeit-Grenze.
    return es.entscheide(stand, bericht, jetzt=1001.0)


def test_override_wird_medium(tmp_path, monkeypatch):
    # Hans 2026-12-30: Auch ein Override nutzt die Pruef-Zeile aus Tabelle E.
    pruefname, _ = _pruefkarte_high(tmp_path, monkeypatch)
    meldungen = []
    paar, _quelle, _reserve = gc.waehle_pairing(
        "claude", {0: ("agy", "agy/gemini-4-neon-low")},
        kandidaten_fn=lambda: _pool(_DEEPSEEK), reserve_fn=lambda: [],
        rotation_pfad=str(tmp_path / "rotation.json"), melder=meldungen.append)

    assert paar[0] == ("agy", pruefname)
    assert any("HINWEIS" in t and "neon-low" in t and pruefname in t
               for t in meldungen), meldungen


def test_kein_scheinwechsel(tmp_path, monkeypatch):
    """Ein ausgefallener Neon darf nicht durch einen weiteren Neon ersetzt werden."""
    pfad = str(tmp_path / "rotation.json")
    # (a) Ersatz-Kette im Lauf. Modell-Zugangsfehler: sperrt kein Konto, sonst
    # verdeckte die Konto-Sperre "agy" den Fehler.
    paar, _quelle, reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _pool(_GPT, _DEEPSEEK),
        reserve_fn=lambda: [], sortier_fn=_neon_zuerst, rotation_pfad=pfad,
        pruef_art="plan", melder=lambda t: None)
    assert _ist_neon(paar[0][1]) and paar[1] == _GPT, paar
    ausfall = {"cli": paar[0][0], "model": paar[0][1], "adapter_exit": 1,
               "returncode": 1, "verdict": None, "raw_output": "",
               "strukturierter_fehler_art": "provider",
               "strukturierter_fehler_text": "Your plan does not yet include access"}
    gut = {"cli": _GPT[0], "model": _GPT[1], "adapter_exit": 0, "returncode": 0,
           "verdict": "GO", "raw_output": "VERDIKT: GO\n"}

    def runde(paare, efforts, nr, flag, plaetze=None, versuche=None):
        cli, model = paare[0]
        return [{"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                 "raw_output": "VERDIKT: GO\n", "error": ""}]

    _f, _v, historie = gc._ersatz_kette(
        "claude", paar, [None, None], [ausfall, gut], reserve, runde,
        types.SimpleNamespace(pruef_art="plan"), melder=lambda t: None)
    assert historie, "kein Ersatz gelaufen"
    assert not [h for h in historie if _ist_neon(h["ersatz"]["model"])], historie

    # (b) Eskalations-Wahl mit einem alten Stand (neon-low ausgefallen).
    monkeypatch.setattr(pr, "speicher_pfad", lambda: pfad)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **k: list(_NEONS))
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    entscheid = _eskaliere(("agy", "agy/gemini-4-neon-low"))

    assert entscheid.slot == "pruefer", entscheid
    assert not [m for _s, _c, m in (entscheid.pruefer_override or [])
                if _ist_neon(m)], entscheid


def _pins_denkstufe(bericht, monkeypatch):
    """Echte Eskalation: unlesbare Ausgabe -> Denkstufen-Pin auf dasselbe Paar."""
    unlesbar = dict(bericht, exit_code=gc.EX_UNPARSED,
                    findings=[dict(f, verdict=None) for f in bericht["findings"]])
    stand = {"welle_id": "TEST-neon", "set_id": "ticket-9001", "native": "claude",
             "build_returncode": 0, "test_returncode": 0, "test_commit_sha": "abc123",
             "test_gate_ok": True, "test_output_tail": [], "pruefen_returncode": None,
             "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
             "versuche_stale": 0, "modell_wechsel": 0, "pruefer_override": [],
             "effort_override": [], "lauf_start_ts": 1000.0, "eskalation_aktiv": True,
             "fingerprint_historie": []}
    entscheid = es.entscheide(stand, unlesbar, jetzt=1001.0)
    assert entscheid.achse == "effort", entscheid
    return ["%d=%s:%s" % pin for pin in entscheid.pruefer_override]


def _pins_festes_paar(bericht, monkeypatch):
    """Echter Graph-Knoten: erster Lauf schreibt das Paar fest, zweiter reicht es."""
    aufrufe = []

    def lauf(argv, **kw):
        aufrufe.append(argv)
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(bericht), stderr="")

    stand = {"welle_id": "TEST-neon", "set_id": "ticket-9001", "build_cli": "opencode",
             "build_model": "some-model", "build_task_file": "task.md",
             "build_out_dir": "out", "native": "claude", "prompt_file": "prompt.md"}
    with monkeypatch.context() as m:
        m.setattr(gp.subprocess, "run", lauf)
        stand.update(gp.pruefen_node(stand))
        aufrufe.clear()
        gp.pruefen_node(stand)
    argv = aufrufe[-1]
    return [argv[i + 1] for i, teil in enumerate(argv) if teil == "--pruefer-override"]


@pytest.mark.parametrize("pins_fn", [_pins_denkstufe, _pins_festes_paar])
def test_wiederholung_haelt_platz(tmp_path, monkeypatch, pins_fn):
    """Ohne Platz im Befund vermerkt die Wiederholung zusaetzlich den Startnamen."""
    # Hans 2026-12-30: high in Test-Kopie; low als davon verschiedener Platz.
    pruefname, _ = _pruefkarte_high(tmp_path, monkeypatch)
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *a, **k: None)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a, **k: (True, ""))
    monkeypatch.setattr(gc, "run_adapter", lambda cli, model, *a, **k: {
        "cli": cli, "model": model, "adapter_exit": 0,
        "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": ""})
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    pfad = str(tmp_path / "rotation.json")
    args = types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=5,
        pruef_art=None, _kandidaten_fn=lambda: [_NEONS[0], _pool(_DEEPSEEK)[-1]],
        _rotation_pfad=pfad)

    def pruefe():
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
        return json.loads(ausgabe.getvalue())

    erst = pruefe()
    vorher = pr.lies(pfad)["claude"]
    assert pr.schluessel("agy", _STUFEN[0]) in vorher, vorher

    args.pruefer_override = pins_fn(erst, monkeypatch)
    zweit = pruefe()

    assert [f["model"] for f in zweit["findings"]] == [f["model"] for f in erst["findings"]]
    assert pruefname in [f["model"] for f in zweit["findings"]]
    assert pr.lies(pfad)["claude"] == vorher


# --- Teil 2: Ohne Pruef-Aufgabe weiter medium (Hans 2026-12-24/2026-12-30) ------

_NEON_HIGH = "agy/gemini-4-neon-high"


@pytest.mark.parametrize("modell, effort", [
    ("agy/gemini-4-neon-high", None),
    ("gemini-4-neon-xhigh", None),
    ("agy/gemini-4-neon", "high"),
    ("gemini-4-neon", None),
    ("gemini-4-neon-low", "high"),
    ("agy/gemini-4-neon-medium", "high"),
    ("agy/gemini-4-neon-medium", "xhigh"),
])
def test_adapter_eingang_alle_formen(tmp_path, monkeypatch, capsys, modell, effort):
    starts, felder = [], []

    def spawn(argv, text, timeout, **kw):
        starts.append(list(argv))
        return "", "", 0

    echt = ca._mit_trace

    def mitschrift(fn, args):
        felder.append(ca._trace_felder(args))
        return echt(fn, args)

    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_mit_trace", mitschrift)  # Spion, ruft das Original
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Sag hallo.\n", encoding="utf-8")
    argv = ["run", "--cli", "agy", "--model", modell, "--prompt-file", str(prompt),
            "--lauf-rolle", "bauer"]
    if effort:
        argv += ["--effort", effort]

    ca.main(argv)

    aus = capsys.readouterr()
    assert len(starts) == 1, aus.err
    start = starts[0]
    assert start[start.index("--model") + 1] == "gemini-4-neon-medium"
    # "ohne andere Stufe": kein --effort, oder genau medium.
    assert "--effort" not in start or start[start.index("--effort") + 1] == "medium"
    bericht = json.loads(aus.out.strip().splitlines()[-1])
    assert bericht["model"] == _MEDIUM
    assert [f["model"] for f in felder] == [_MEDIUM]
    if effort:
        assert [f["effort"] for f in felder] == ["medium"]
    assert any(modell in z and _MEDIUM in z for z in aus.err.splitlines()), aus.err


def _bauer_grenzen(monkeypatch, kandidaten):
    """Zugangsliste ersetzt; Wahl, Karte und Rotation laufen echt."""
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **k: [dict(c) for c in kandidaten])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])


def _bauer_zuege(monkeypatch, pfad, anzahl=12):
    monkeypatch.setenv(pr.SPEICHER_ENV, str(pfad))
    paare, vermerke = [], []
    for _ in range(anzahl):
        paare.append(build._waehle_bau_modell(melder=lambda t: None))
        vermerke.append(pr.lies(str(pfad)).get("bauer"))
    return paare, vermerke


def test_bauer_wahl_medium_gleiche_platzfolge(tmp_path, monkeypatch):
    _bauer_grenzen(monkeypatch, _pool(_DEEPSEEK, _GPT))
    with monkeypatch.context() as m:
        m.setattr(mr, "STARTNAMEN", {})
        paare_vor, vermerke_vor = _bauer_zuege(monkeypatch, tmp_path / "vor.json")
    paare_nach, vermerke_nach = _bauer_zuege(monkeypatch, tmp_path / "nach.json")

    assert vermerke_nach == vermerke_vor
    assert paare_nach == [(c, _MEDIUM if _ist_neon(m) else m) for c, m in paare_vor]
    # 6a: Ein stabiler Misch-Pool dreht nicht mehr bis Neon. Den echten
    # Neon-Start deshalb zusaetzlich im Neon-Pool erzwingen, nicht wegpruefen.
    _bauer_grenzen(monkeypatch, _NEONS)
    with monkeypatch.context() as m:
        m.setattr(mr, "STARTNAMEN", {})
        neon_vor, _ = _bauer_zuege(monkeypatch, tmp_path / "neon-vor.json")
    neon_nach, _ = _bauer_zuege(monkeypatch, tmp_path / "neon-nach.json")
    assert all(_ist_neon(m) for _c, m in neon_vor)
    assert neon_nach == [(c, _MEDIUM) for c, _m in neon_vor]
    assert {m for _c, m in neon_nach} == {_MEDIUM}


def test_bauer_ausfall_kein_neon_zurueck(tmp_path, monkeypatch):
    """Nur Neon im Zugang: nach Ausfall oder Ausschluss darf keiner uebrig sein."""
    _bauer_grenzen(monkeypatch, _NEONS)
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "vermerk.json"))

    def zug(**kw):
        return build._waehle_bau_modell(melder=lambda t: None, **kw)

    erster = zug()
    assert erster is not None and _ist_neon(erster[1]), erster
    assert zug(benutzt={erster}) is None
    for art in (build.AUSSCHLUSS_ART_KONTO, build.AUSSCHLUSS_ART_MODELL):
        for name in (_MEDIUM, "agy/gemini-4-neon", _NEON_HIGH):
            assert zug(ausschluss=(art, "agy", name)) is None, (art, name)


def test_fester_bauweg_nennt_medium(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    # Leeres Repository-Geruest statt `git init`: build.py liest nur den Wurzelordner,
    # so braucht der Test keinen Kindprozess.
    for ordner in ("objects", "refs"):
        (repo / ".git" / ordner).mkdir(parents=True)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    out_dir = repo / "ziel"
    out_dir.mkdir()
    auftrag = tmp_path / "auftrag.txt"
    auftrag.write_text("Baue eine Datei.\n", encoding="utf-8")
    laeufe = []

    def adapter(cli, model, *a, **k):
        laeufe.append((cli, model))
        (out_dir / "neu.txt").write_text("gebaut\n", encoding="utf-8")
        return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                "error": "", "abbruch_grund": None,
                "raw_output": '%s\n{"files": [{"path": "neu.txt"}]}\n%s\n'
                              % (build.BUILD_BEGIN, build.BUILD_END)}

    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(build, "run_adapter", adapter)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    args = types.SimpleNamespace(
        cli="agy", model=_NEON_HIGH, modellwahl=None, task_file=str(auftrag),
        out_dir=str(out_dir), effort=None, timeout=5, bau_ausschluss=None,
        wahl_bericht=None, welle_id="TEST-neon", set_id="ticket-9001")

    code = build.cmd_build(args)

    aus = capsys.readouterr()
    assert code == 0, aus.err
    assert laeufe == [("agy", _MEDIUM)]
    assert _MEDIUM in aus.out, aus.out
    quittung = list(repo.glob("**/bau_berichte/TEST-neon.jsonl"))
    assert len(quittung) == 1, aus.err
    assert json.loads(quittung[0].read_text(encoding="utf-8"))["model"] == _MEDIUM


def test_erstwahl_und_fallprobe_nennen_medium(tmp_path, monkeypatch):
    _bauer_grenzen(monkeypatch, [_NEONS[2]])
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "vermerk.json"))

    # Erstwahl am Tor des Graphen.
    profil = {"stationen": {"bauer": {"erstwahl": True}}}
    assert gp.erstwahl("bauer", profil) == ("agy", _MEDIUM)

    # Fall-Probe: der Ausfuehrer-Lauf (Slot bauer), Adapter-Lauf ersetzt.
    gestartet = []
    monkeypatch.setattr(hp, "_adapter_lauf",
                        lambda auftrag, **kw: gestartet.append(kw["kandidat"]["model"]))
    hp._echter_ausfuehrer(tmp_path, [])([], kopie_vorher=tmp_path / "v",
                                        kopie_nachher=tmp_path / "n",
                                        fixture_root=tmp_path / "f")
    assert gestartet == [_MEDIUM]

    # Anlegen des Zustands: Bau- und Test-Schreiber-Modell.
    zustaende = []
    monkeypatch.setattr(gp, "run",
                        lambda zustand, *a, **k: zustaende.append(zustand) or dict(zustand))
    auftrag = tmp_path / "beispiel.md"
    auftrag.write_text("x\n", encoding="utf-8")
    basis = ["--welle-id", "TEST-neon", "--set-id", "ticket-9001", "--von", "bau",
             "--vorfeld-tor", "aus", "--build-cli", "agy"]
    gp.main(basis + ["--build-model", _NEON_HIGH])
    # Zweiter Lauf: anderer Bauer, sonst griffe schon die Sperre gegen den Bauer.
    gp.main(basis + ["--build-model", _DEEPSEEK[1], "--beispiel-auftrag", str(auftrag),
                     "--beispiel-test", "tests/test_x.py", "--beispiel-cli", "agy",
                     "--beispiel-model", "gemini-4-neon-xhigh",
                     "--plan-docs", str(auftrag)])
    assert len(zustaende) == 2
    assert zustaende[0]["build_model"] == _MEDIUM
    assert zustaende[1]["beispiel_model"] == _MEDIUM

    # Sperre Test-Schreiber gegen Bauer: zwei Neon-Schreibweisen sind EIN Modell.
    args = types.SimpleNamespace(
        beispiel_auftrag=str(auftrag), beispiel_test=["tests/test_x.py"],
        beispiel_cli="agy", beispiel_model="agy/gemini-4-neon-low",
        build_model=_NEON_HIGH, workspace_root=None)
    assert "Bau-Modell" in (gp._beispiel_start_fehler(args, ["plan.md"]) or "")


# --- Audit Runde 1: Schreibweisen und die Wege am Adapter-Eingang vorbei --------

def test_startname_jede_schreibweise():
    for name in ("agy/gemini-4-neon-high", "gemini-4-neon-high", "GEMINI-4-NEON",
                 "Agy/Gemini-4-Neon-XHigh", "gemini-4-neon-medium",
                 "AGY/Gemini-4-Neon-Medium", _MEDIUM):
        assert mr.startname(name) == _MEDIUM, name
    for fremd in (None, 7, "openai/GPT-6.1-Sol", "keins"):
        assert mr.startname(fremd) is fremd
    # `cli:modell` der Messskripte behaelt seine Schreibart mit/ohne Konto.
    assert mr.startspec("agy:Gemini-4-Neon-High") == "agy:gemini-4-neon-medium"
    assert mr.startspec("agy:agy/gemini-4-neon") == "agy:" + _MEDIUM
    assert mr.startspec("opencode:openai/gpt-6.1-sol") == "opencode:openai/gpt-6.1-sol"


def test_graph_starter_schreibt_modelle_um(monkeypatch):
    geprueft, freigabe = [], []
    karte = types.SimpleNamespace(
        bau_freigegeben=lambda cli, model: freigabe.append(model) or False,
        bau_freigegebene=lambda: [], kategorie_quelle=lambda: {})
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: (9001, "ticket-9001"))
    monkeypatch.setattr(gs, "_angaben_aus_quittung", lambda args: None)
    monkeypatch.setattr(gs, "_modellkarte", lambda: karte)
    monkeypatch.setattr(mr, "pruefe_modellname",
                        lambda cli, model: (geprueft.append(model) or True, ""))
    args = gs.build_parser().parse_args(
        ["--build-cli", "agy", "--build-model", "gemini-4-neon-high",
         "--plan-auftrag", "auftrag.md", "--plan-modell", "agy/gemini-4-neon-xhigh",
         "--beispiel-model", "GEMINI-4-NEON", "--plan-doc", "plan.md",
         "--konzept-doc", "keins", "--hauptplan-doc", "keins"])

    gs.starte(args)  # endet an der (ersetzten) Freigabe, vor jedem Lauf

    assert (args.build_model, args.plan_modell, args.beispiel_model) == (_MEDIUM,) * 3
    assert geprueft == [_MEDIUM]
    assert freigabe == [_MEDIUM]

    # Direkter Graph-Aufruf: dasselbe beim Anlegen des Zustands.
    zustaende = []
    monkeypatch.setattr(gp, "run",
                        lambda zustand, *a, **k: zustaende.append(zustand) or dict(zustand))
    gp.main(["--welle-id", "TEST-neon", "--set-id", "ticket-9001", "--von", "bau",
             "--vorfeld-tor", "aus", "--build-cli", "agy",
             "--build-model", _NEON_HIGH, "--plan-modell", "gemini-4-neon-low"])
    assert zustaende[0]["plan_modell"] == _MEDIUM


def test_worker_probiert_neon_einmal(monkeypatch):
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: {
        (k["cli"], k["model"]): {"freigabe": {"routing"}} for k in _NEONS})
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        dict(k, familie="google", konto="Test") for k in _NEONS])
    aussen = types.SimpleNamespace(
        waehle=lambda **kw: es.waehle("worker", kontingent=False, **kw))
    versuche = []

    def schreiber(a, cli, model, prompt):
        versuche.append((cli, model))
        raise ws.WorkerFehler("Adapter-Ausfall")

    profil = ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE
    monkeypatch.setattr(ws, "adapter_profile", lambda a: {profil})
    monkeypatch.setattr(ws, "schreiber_text", schreiber)

    with pytest.raises(ws.WorkerFehler):
        ws.stufen_modell(aussen, profil, "Sag hallo.")

    assert versuche == [("agy", _MEDIUM)]


def test_messung_speichert_startnamen(tmp_path, monkeypatch):
    # gobias `laufen`: Modell-Aufruf ersetzt, gespeicherter Satz gelesen.
    gestartet = []

    def rufe(cli, modell, prompt, **optionen):
        gestartet.append((modell, optionen.get("effort")))
        meta = dict(adapter_exit=0, returncode=0, run_status="ok", abbruch_grund=None)
        return "VERDIKT: GO\n", dict(meta=meta)

    monkeypatch.setattr(gm.langstack_probe, "rufe_modell", rufe)
    monkeypatch.setattr(gm, "BELEGE_DIR", tmp_path)
    fall = dict(id="1", art="plan", gruppe=1, typ="einstimmig", pid="p", soll="GO",
                cli="agy", model="x", regel="r", prompt="p")
    schnapp = tmp_path / "faelle.json"
    schnapp.write_text(json.dumps(dict(datum="20261224", faelle=[fall])), encoding="utf-8")

    assert gm.main(["laufen", "--modell", "agy:gemini-4-neon-high",
                    "--effort", "high", "--faelle", str(schnapp)]) == 0

    assert gestartet == [("gemini-4-neon-medium", "medium")]
    (datei,) = tmp_path.glob("agy_*_20261224.jsonl")
    satz = json.loads(datei.read_text(encoding="utf-8"))
    assert (satz["modell"], satz["effort"]) == ("agy:gemini-4-neon-medium", "medium")

    # pruefgut_bau: das gezogene Modell traegt den Startnamen, der Vermerk den Platz.
    pfad = tmp_path / "rotation.json"
    monkeypatch.setenv(pr.SPEICHER_ENV, str(pfad))
    monkeypatch.setattr(pg, "_rotation_kandidaten", lambda *a, **k: [
        dict(_NEONS[2], familie="google", konto="agy", rang_gesperrt=0, rang_sperre=0)])
    assert pg.modell_aus_rotation("pruefgut_schreiber")["model"] == _MEDIUM
    assert pr.lies(str(pfad))["pruefgut_schreiber"] == [pr.schluessel("agy", _STUFEN[2])]


# --- Code-Review Runde 3: Bau-Modell beim Pruefen und die Messwerkzeuge ---------

@pytest.mark.parametrize("bau", [
    "agy/gemini-4-neon-high", "gemini-4-neon", " GEMINI-4-NEON-XHIGH "])
def test_bau_modell_jede_schreibweise_prueft_nicht_mit(tmp_path, monkeypatch, bau):
    karte = gc._pruefkarte()
    pool = _pool(_DEEPSEEK, _GPT)

    geordnet = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: pool, bau_modell=bau,
        rotation_pfad=str(tmp_path / "rotation.json"), melder=lambda t: None)
    assert geordnet and not [k for k in geordnet if _ist_neon(k["model"])], geordnet

    ok, grund = gc.assert_pairing_fremd(
        "claude", [("agy", _MEDIUM), _GPT], bau_modell=bau, karte_fn=lambda: karte)
    assert not ok and "gebaut" in grund, grund

    # Eingang `check --bau-modell`: echter Lauf, nur der Adapter ist ersetzt.
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *a, **k: None)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a, **k: (True, ""))
    monkeypatch.setattr(gc, "run_adapter", lambda cli, model, *a, **k: {
        "cli": cli, "model": model, "adapter_exit": 0,
        "raw_output": "VERDIKT: GO\n", "returncode": 0, "error": ""})
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    args = types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=5,
        pruef_art=None, bau_modell=bau, _kandidaten_fn=lambda: pool,
        _rotation_pfad=str(tmp_path / "rotation-check.json"))
    ausgabe = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)

    assert args.bau_modell == _MEDIUM
    modelle = [f["model"] for f in json.loads(ausgabe.getvalue())["findings"]]
    assert modelle and not [m for m in modelle if _ist_neon(m)], modelle

    # Eingang `main()` im Audit: die Pflichtangaben sehen schon den Startnamen.
    # `cmd_check` (Modell-Lauf, Audit-Kommentar am Ticket) ist abgefangen.
    gesehen = []
    monkeypatch.setattr(gc, "cmd_check", lambda a: gesehen.append(a.bau_modell) or 0)
    code = gc.main(["--native", "claude", "--prompt-file", str(prompt),
                    "--pruef-art", "audit", "--bau-modell", bau,
                    "--audit-ticket", "9001", "--audit-plan-doc", str(prompt),
                    "--set-id", "ticket-9001", "--welle-id", "TEST-neon"])
    assert (code, gesehen) == (0, [_MEDIUM])
    assert gc.bau_familie(bau) == gc.bau_familie(_MEDIUM)


def _antwort_go(cli, modell, text, **optionen):
    meta = dict(adapter_exit=0, returncode=0, run_status="ok", abbruch_grund=None)
    return "VERDIKT: GO\n", dict(meta=meta)


def test_messwerkzeuge_nennen_startnamen(tmp_path, monkeypatch, capsys):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Sag hallo.\n", encoding="utf-8")

    # Mitschrift: die Stufe des Startnamens, nicht die angeforderte.
    felder = []
    echt = ca._mit_trace

    def mitschrift(fn, args):
        felder.append(ca._trace_felder(args))
        return echt(fn, args)

    with monkeypatch.context() as m:
        m.delenv("KS_FAKE_CLI", raising=False)
        m.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
        m.setattr(ca, "_spawn", lambda argv, text, timeout, **kw: ("", "", 0))
        m.setattr(ca, "_mit_trace", mitschrift)  # Spion, ruft das Original
        ca.main(["run", "--cli", "agy", "--model", _NEON_HIGH, "--effort", "high",
                 "--prompt-file", str(prompt), "--lauf-rolle", "bauer"])
    assert [f["effort"] for f in felder] == ["medium"]
    err = capsys.readouterr().err
    assert any(_MEDIUM in z for z in err.splitlines()), err

    # gobias `auswerten` / `begruendungen`: neue Datei, nie still die alte.
    monkeypatch.setattr(gm.langstack_probe, "rufe_modell", _antwort_go)
    monkeypatch.setattr(gm, "BELEGE_DIR", tmp_path / "belege")
    monkeypatch.setattr(gm, "RUNTIME_DIR", tmp_path / "runtime")
    fall = dict(id="1", art="plan", gruppe=1, typ="einstimmig", pid="p", soll="GO",
                cli="agy", model="x", regel="r", prompt="p")
    schnapp = tmp_path / "faelle.json"
    schnapp.write_text(json.dumps(dict(datum="20261224", faelle=[fall])), encoding="utf-8")
    assert gm.main(["laufen", "--modell", "agy:gemini-4-neon-high",
                    "--faelle", str(schnapp)]) == 0
    alt_name = "agy_gemini-4-neon-high_20261201"
    (neu,) = (tmp_path / "belege").glob("agy_gemini-4-neon-medium_20261224.jsonl")
    alt = neu.with_name(alt_name + ".jsonl")
    alt.write_bytes(neu.read_bytes())
    (antwort,) = (tmp_path / "runtime").glob("*neon-medium_*_antworten.jsonl")
    antwort.with_name(alt_name + "_antworten.jsonl").write_bytes(antwort.read_bytes())
    capsys.readouterr()

    for befehl in ("auswerten", "begruendungen"):
        assert gm.main([befehl, "--modell", "agy:gemini-4-neon-high"]) == 0
        aus = capsys.readouterr()
        quelle = [z for z in aus.out.splitlines() if "Quelle" in z and "Zeilen" in z]
        assert quelle and "neon-medium_" in quelle[0], aus.out
        assert any(alt_name in z and "neon-medium_20261224" in z
                   for z in aus.err.splitlines()), aus.err

    # Die alte Datei bleibt ueber den vorhandenen Schalter `--datei` lesbar.
    assert gm.main(["auswerten", "--modell", "agy:gemini-4-neon-high",
                    "--datei", alt.name]) == 0
    assert alt.name in capsys.readouterr().out

    # Reihen-Starter: Paare unter dem Startnamen, doppelte laut abgelehnt.
    def liste(*modelle):
        paare = [dict(nr=str(i), name="n", modell=mod, effort="high", gruppe="opencode",
                      parallel=1, teilweise=True, vermerk="")
                 for i, mod in enumerate(modelle)]
        gemeinsam = dict(runde=1, suffix="s", pruefgut_ordner="o", messauftrag="live",
                         rolle="r", rolle_sha256="x")
        pfad = tmp_path / "liste.json"
        pfad.write_text(json.dumps(dict(gemeinsam=gemeinsam, paare=paare)), encoding="utf-8")
        return pfad

    (paar,) = rs.lade_liste(liste("agy:gemini-4-neon-high"))["paare"]
    assert (paar["modell"], paar["effort"]) == ("agy:gemini-4-neon-medium", "medium")
    with pytest.raises(rs.ListenFehler, match="doppelt"):
        rs.lade_liste(liste("agy:gemini-4-neon-high", "agy:gemini-4-neon-low"))

    # langstack_bau `lauf`: nur Langfuse und die Netz-Pruefung sind ersetzt.
    laeufe = []

    def run_experiment(**kw):
        laeufe.append(kw)
        return types.SimpleNamespace(item_results=[], run_name="lauf")

    datensatz = types.SimpleNamespace(items=[], run_experiment=run_experiment)
    monkeypatch.setattr(lb, "hole_client", lambda: types.SimpleNamespace(
        get_dataset=lambda name: datensatz))
    monkeypatch.setattr(lb, "netz_voraussetzung_pruefen", lambda **kw: None)
    assert lb.main(["lauf", "--modell", "agy:gemini-4-neon-high"]) == 0
    assert laeufe[0]["metadata"]["modell"] == "gemini-4-neon-medium"
    assert "neon-medium" in laeufe[0]["name"]
