"""#5420: Neon prueft nur noch auf Denkstufe medium, sein Anteil bleibt gleich.

Naechster vorhandener Test: tests/test_w_agy_neon_reihenfolge.py (Stufen-Namen
und Karten-Freigaben). Nur diese Datei faengt die Pruefer-WAHL: gestarteter
Name, Reihum-Vermerk, Override und Ersatz.

Ersetzt wird nur an Systemgrenzen (V4): Zugangsliste, Adapter-Lauf, Namens-
pruefung gegen die Live-Liste; Rotations- und Sperr-Speicher liegen in tmp_path.
Kein Netz, kein Modell-Lauf.
"""
import contextlib
import io
import json
import types

import pytest

import eskalation as es
import gegencheck as gc
import graph_prototype_w_graph2 as gp
import model_registry as mr
import pruefer_rotation as pr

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


def test_auswahl_nur_medium_gleicher_anteil(tmp_path, monkeypatch):
    for gesperrt in ("opencode-go", "openai"):
        vor, nach = tmp_path / (gesperrt + "-vor"), tmp_path / (gesperrt + "-nach")
        vor.mkdir()
        nach.mkdir()
        with monkeypatch.context() as m:
            m.setattr(mr, "STARTNAMEN", {}, raising=False)
            paare_vor, vermerke_vor = _laeufe(vor, gesperrt)
        paare_nach, vermerke_nach = _laeufe(nach, gesperrt)

        neon_nach = [m for paar in paare_nach for _c, m in paar if _ist_neon(m)]
        assert neon_nach, "Neon kam nie dran (%s)" % gesperrt
        assert set(neon_nach) == {_MEDIUM}, gesperrt
        assert vermerke_nach == vermerke_vor, gesperrt
        assert paare_nach == [[(c, _MEDIUM if _ist_neon(m) else m) for c, m in paar]
                              for paar in paare_vor], gesperrt


def test_nachtrag_haelt_platz(tmp_path, monkeypatch):
    """Ohne Rueckuebersetzung am Laufende kaeme je Neon-Lauf ein Medium-Eintrag dazu."""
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
        pruef_art=None, _kandidaten_fn=lambda: _pool(_DEEPSEEK),
        _rotation_pfad=pfad)
    ausgabe = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)

    assert len(json.loads(ausgabe.getvalue())["findings"]) == 2
    vermerk = pr.lies(pfad)["claude"]
    assert len(vermerk) == 2, vermerk
    assert pr.schluessel("agy", _MEDIUM) not in vermerk, vermerk


    # Eskalations-Ersatz: Wahl -> Pin -> Lauf. Gezogen ist der Platz neon-high;
    # genau er (nicht medium) muss am Laufende im Vermerk stehen.
    pfad = str(tmp_path / "rotation-eskalation.json")
    args._rotation_pfad = pfad
    monkeypatch.setattr(pr, "speicher_pfad", lambda: pfad)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **k: [dict(_NEONS[2])])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    ((slot, cli, model),) = _eskaliere(_GPT).pruefer_override
    args.pruefer_override = ["%d=%s:%s" % (slot, cli, model),
                             "1=%s:%s" % _DEEPSEEK]
    ausgabe = io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
        gc.cmd_check(args)

    assert json.loads(ausgabe.getvalue())["findings"][slot]["model"] == _MEDIUM
    vermerk = pr.lies(pfad)["claude"]
    assert pr.schluessel("agy", _STUFEN[2]) in vermerk, vermerk
    assert pr.schluessel("agy", _MEDIUM) not in vermerk, vermerk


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


def test_override_wird_medium(tmp_path):
    meldungen = []
    paar, _quelle, _reserve = gc.waehle_pairing(
        "claude", {0: ("agy", "agy/gemini-4-neon-low")},
        kandidaten_fn=lambda: _pool(_DEEPSEEK), reserve_fn=lambda: [],
        rotation_pfad=str(tmp_path / "rotation.json"), melder=meldungen.append)

    assert paar[0] == ("agy", _MEDIUM)
    assert any("HINWEIS" in t and "neon-low" in t and _MEDIUM in t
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
    """Ohne Platz im Befund vermerkt die Wiederholung zusaetzlich neon-medium."""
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
        pruef_art=None, _kandidaten_fn=lambda: [_NEONS[2], _pool(_DEEPSEEK)[-1]],
        _rotation_pfad=pfad)

    def pruefe():
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
        return json.loads(ausgabe.getvalue())

    erst = pruefe()
    vorher = pr.lies(pfad)["claude"]
    assert pr.schluessel("agy", _STUFEN[2]) in vorher, vorher

    args.pruefer_override = pins_fn(erst, monkeypatch)
    zweit = pruefe()

    assert [f["model"] for f in zweit["findings"]] == [f["model"] for f in erst["findings"]]
    assert _MEDIUM in [f["model"] for f in zweit["findings"]]
    assert pr.lies(pfad)["claude"] == vorher
