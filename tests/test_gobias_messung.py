# -*- coding: utf-8 -*-
"""Tests fuer scripts/bench/gobias/gobias_messung.py (W-GOBIAS-VORB-1).

Kein Netz, kein Modell: Gruppenbildung, Wiederaufnahme, Auswertung.
"""
import argparse
import importlib.util
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

if os.name == "nt":                         # Windows
    WindowsPath = Path
else:                                       # POSIX: kein WindowsPath in pathlib
    class WindowsPath(Path):                # noqa: F811 - POSIX-Platzhalter
        """Nur die Windows-markierten Pruefreihen-Tests erzeugen ihn."""
        def __new__(cls, *args, **kwargs):
            raise NotImplementedError("WindowsPath nur unter Windows")

import pytest
from _ort_hilfe import PROBE_LAUFWERK as _L, wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

_PFAD = Path(__file__).resolve().parents[1] / "scripts" / "bench" / "gobias" / "gobias_messung.py"
_spec = importlib.util.spec_from_file_location("gobias_messung", _PFAD)
gm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gm)

POSIX_GOBIAS = pytest.mark.skipif(
    os.name != "nt", reason="Gobias-Prüfreihe: Laufwerks-Sperre, L9")


@pytest.mark.parametrize("effort", [None, "high"])
def test_laufen_effort_durchgereicht(tmp_path, effort):
    optionen = []
    def rufen(cli, modell, prompt, **kwargs):
        optionen.append(kwargs)
        return "GO", {"meta": {"adapter_exit": 0, "returncode": 0}}
    ergebnisse = gm.laufe(_faelle(1), "opencode", "fixture", tmp_path / "lauf.jsonl", 1,
                          rufen, "fixture.json", effort=effort,
                          fehler_log=tmp_path / "fehler.jsonl",
                          antworten_log=tmp_path / "antworten.jsonl")
    assert optionen == ([{}] if effort is None else [{"effort": "high"}])
    assert ergebnisse[0]["kosten"] == "Messweg fehlt"
    assert ergebnisse[0]["dauer_s"] >= 0
    assert ergebnisse[0]["ausfall"] is False


@pytest.mark.parametrize("messordner", [False, True])
@pytest.mark.parametrize("effort", [None, "high"])
def test_laufen_cli_arbeitsordner_nur_mit_schalter(tmp_path, monkeypatch, messordner, effort):
    # Die Laufwerks-Sperre selbst wird in den Prüfreihen-Tests geprüft.
    laufwerk = "Z" if tmp_path.drive[:1].upper() != "Z" else "Y"
    monkeypatch.setattr(gm, "_REPO", Path(laufwerk + ":/fixture-repo"))
    monkeypatch.setattr(gm, "BELEGE_DIR", tmp_path / "belege")
    monkeypatch.setattr(gm, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(gm, "fehler_log_pfad", lambda ziel: tmp_path / "fehler.jsonl")
    monkeypatch.setattr(gm, "antworten_log_pfad", lambda ziel: tmp_path / "antworten.jsonl")
    monkeypatch.setattr(gm, "lade_schnappschuss", lambda pfad: _faelle(1))
    monkeypatch.setattr(gm, "schnappschuss_datum", lambda pfad: ("20260924", "fixture"))
    optionen, sitzungen = [], []

    def rufen(cli, modell, prompt, **kw):
        optionen.append(kw)
        if messordner:
            assert Path(kw["workspace_root"]).is_dir()
        return "GO", {"meta": {"adapter_exit": 0, "returncode": 0}}

    def lesen(cli, ws, huelle):
        sitzungen.append(ws)
        return {"kosten_usd": 0.25}, []

    monkeypatch.setattr(gm.langstack_probe, "rufe_modell", rufen)
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lesen)
    argv = ["laufen", "--modell", "opencode:fixture", "--faelle", str(tmp_path / "faelle.json")]
    if effort is not None:
        argv += ["--effort", effort]
    if messordner:
        argv += ["--mess-arbeitsordner"]
    assert gm.main(argv) == 0
    assert len(optionen) == 1
    erwartet = {} if effort is None else {"effort": effort}
    if messordner:
        erwartet.update(workspace_root=sitzungen[0], timeout_s=0, rolle=gm.PR2_ROLLE_NAME)
    assert optionen == [erwartet]
    rec = gm.lese_jsonl(next((tmp_path / "belege").glob("*.jsonl")))[0]
    assert rec["kosten"] == (0.25 if messordner else "Messweg fehlt")
    assert len(sitzungen) == int(messordner)


@pytest.mark.parametrize("cli,modell", [
    ("opencode", "fixture"), ("opencode", "bonsai/bonsai-2"),
    ("opencode", "opencode/mistral-large-4"), ("claude", "fixture"),
    ("pi", "fixture"), ("agy", "fixture"),
])
def test_messordner_rolle_und_runner_config(tmp_path, monkeypatch, cli, modell):
    import hashlib
    import tempfile
    # Wegwerf-Ort unabhaengig vom Repo-Laufwerk; der echte Schutz bleibt aktiv.
    laufwerk = "Z" if tmp_path.drive[:1].upper() != "Z" else "Y"
    monkeypatch.setattr(gm, "_REPO", Path(laufwerk + ":/fixture-repo"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    gesehen = []

    def rufen(c, m, prompt, **kw):
        ws = Path(kw["workspace_root"])
        rolle = ws / ".opencode/agent/ks-pruefer.md"
        assert hashlib.sha256(rolle.read_bytes()).hexdigest() == hashlib.sha256(
            gm.PR2_ROLLE.read_bytes()).hexdigest()
        if cli == "claude":
            daten = json.loads((ws / ".claude/settings.local.json").read_text())
            assert daten["permissions"]["deny"] == gm.pr2_claude_sperren(gm._REPO, ws)
        if cli == "opencode":
            daten = json.loads((ws / "opencode.json").read_text())
            ext = daten["permission"]["external_directory"]
            assert all(ext[p] == "deny" for p in gm.pr2_opencode_sperren(gm._REPO, ws))
            if modell == "bonsai/bonsai-2":
                assert daten["provider"]["bonsai"] == gm.pr2_opencode_lokal_provider(modell)[1]
            if modell == "opencode/mistral-large-4":
                assert daten["agent"]["ks-pruefer"]["top_p"] == 1
        assert kw["timeout_s"] == 0
        if cli in ("opencode", "pi"):
            assert kw["rolle"] == gm.PR2_ROLLE_NAME
            argv = gm.langstack_probe.adapter_argv(cli, modell, "prompt.md", **kw)
            assert argv[argv.index("--rolle") + 1] == "ks-pruefer"
        else:
            assert "rolle" not in kw
        gesehen.append(ws)
        return "GO", {"meta": {"adapter_exit": 0, "returncode": 0}}

    monkeypatch.setattr(gm.langstack_probe, "rufe_modell", rufen)
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lambda *a, **k: ({"kosten_usd": 0.1}, []))
    antwort, huelle = gm.rufe_mit_verbrauch(cli, modell, "Prompt")
    assert antwort == "GO" and huelle["mess_verbrauch"]["kosten_usd"] == 0.1
    assert len(gesehen) == 1 and not gesehen[0].exists()

ALT = "2026-09-12T10:00:00+00:00"
NEU = "2026-09-20T10:00:00+00:00"


def _b(pid, soll, cli, model, bid, created=ALT, prompt="P"):
    return {"pid": pid, "soll": soll, "cli": cli, "model": model,
            "prompt": prompt, "id": bid, "created_at": created}


def _fixture_beispiele():
    return {"plan": [
        # einstimmig GO, zwei Pruefer -> Gruppe 1
        _b("p1", "GO", "opencode", "m-a", "1"),
        _b("p1", "GO", "codex", "m-b", "2", created=NEU),
        # einstimmig NO-GO, zwei Pruefer -> Gruppe 1, NICHT Gruppe 2
        _b("p2", "NO-GO", "opencode", "m-a", "3"),
        _b("p2", "NO-GO", "codex", "m-b", "4"),
        # Widerspruch -> nur das NO-GO in Gruppe 2 (aus_widerspruch)
        _b("p3", "GO", "opencode", "m-a", "5"),
        _b("p3", "NO-GO", "codex", "m-b", "6"),
        # Einzelurteil NO-GO -> Gruppe 2 (einzelurteil)
        _b("p4", "NO-GO", "opencode", "m-a", "7", created=None),
        # zwei NO-GO vom SELBEN Pruefer -> kein Cross -> sonstige_nogo
        _b("p5", "NO-GO", "opencode", "m-a", "8"),
        _b("p5", "NO-GO", "opencode", "m-a", "9"),
        # Einzel-GO -> faellt ganz raus
        _b("p6", "GO", "opencode", "m-a", "10"),
        # ohne pid -> laut gezaehlt, raus
        _b(None, "NO-GO", "opencode", "m-a", "11"),
        # einstimmig, aber ein Prompt fehlt -> Gruppe gebildet, Fall faellt raus
        _b("p7", "GO", "opencode", "m-a", "12", prompt=None),
        _b("p7", "GO", "codex", "m-b", "13"),
    ]}


def test_gruppenbildung():
    faelle, st = gm.bilde_faelle(_fixture_beispiele())
    nach_id = {f["id"]: f for f in faelle}
    assert {i for i, f in nach_id.items() if f["gruppe"] == 1} == {"1", "2", "3", "4", "13"}
    assert nach_id["6"]["gruppe"] == 2 and nach_id["6"]["typ"] == "aus_widerspruch"
    assert "5" not in nach_id
    assert nach_id["7"]["typ"] == "einzelurteil"
    assert nach_id["8"]["typ"] == "sonstige_nogo" and nach_id["9"]["typ"] == "sonstige_nogo"
    assert "10" not in nach_id and "11" not in nach_id and "12" not in nach_id
    assert st["plan"]["ohne_pid"] == 1
    assert st["plan"]["ohne_prompt"] == 1
    assert st["plan"]["gruppe1_pruefungen"] == 3


def test_regel_alt_neu_unbekannt():
    faelle, _ = gm.bilde_faelle(_fixture_beispiele())
    nach_id = {f["id"]: f for f in faelle}
    assert nach_id["1"]["regel"] == "alt"
    assert nach_id["2"]["regel"] == "neu"
    assert nach_id["7"]["regel"] == "unbekannt"
    assert gm.regel_aus_created("2026-09-19T00:00:00+00:00") == "neu"
    assert gm.regel_aus_created("2026-09-18T23:59:59+00:00") == "alt"
    with pytest.raises(ValueError):
        gm.regel_aus_created("2026-09-18T23:59:59")


# --------------------------------------------------------------------------- #
# cmd_ziehen ueber experiment_backend (W-LANGFUSE-EXPERIMENTE-1 E6 Teil 2)
# --------------------------------------------------------------------------- #

_ZEIT_ALT = datetime(2026, 9, 12, 10, 0, tzinfo=timezone.utc)
_ZEIT_NEU = datetime(2026, 10, 30, 10, 0, tzinfo=timezone.utc)
_GEHEIM_URL = "https://geheim-host.invalid/api"
_GEHEIM_SCHLUESSEL = "sk-lf-testwert-987"


def _item(iid, pid, verdict, cli, model, created, prompt="P"):
    return {"id": iid, "input": {"prompt": prompt},
            "expected": {"verdict": verdict, "begruendung": "b"},
            "metadata": {"pruefung_id": pid, "cli": cli, "model": model},
            "created_at": created}


def _items_gefuellt(art):
    # einstimmige Cross-Pruefer-Gruppe (Gruppe 1) mit alt/neu/unbekannt
    return [_item("%s-1" % art, "%s-p1" % art, "GO", "opencode", "m-a", _ZEIT_ALT),
            _item("%s-2" % art, "%s-p1" % art, "GO", "codex", "m-b", _ZEIT_NEU),
            _item("%s-3" % art, "%s-p1" % art, "GO", "claude", "m-c", None)]


class _FakeBackend:
    """Ersetzt experiment_backend.hole_client/beispiele_lesen (kein Netz)."""

    def __init__(self, items_je_name=None, fehler_bei=None, zugang_fehlt=False):
        self.items_je_name = items_je_name or {}
        self.fehler_bei = fehler_bei
        self.zugang_fehlt = zugang_fehlt
        self.client = object()
        self.client_geholt = 0
        self.gelesen = []

    def hole_client(self):
        self.client_geholt += 1
        if self.zugang_fehlt:
            raise gm.experiment_backend.VoraussetzungFehlt(
                "Langfuse-Anbindung nicht moeglich: Umgebungs-Variable(n) fehlt/"
                "fehlen: LANGFUSE_SECRET_KEY. Kein Rueckfall, kein Standardwert.")
        return self.client

    def beispiele_lesen(self, name, client=None):
        assert client is self.client
        self.gelesen.append(name)
        if name == self.fehler_bei:
            raise RuntimeError("404 Not Found: %s?key=%s" % (_GEHEIM_URL, _GEHEIM_SCHLUESSEL))
        return list(self.items_je_name.get(name, []))


@pytest.fixture
def _ziehen_umgebung(tmp_path, monkeypatch):
    """RUNTIME_DIR/BELEGE_DIR auf tmp_path."""
    rt, bl = tmp_path / "runtime", tmp_path / "belege"
    monkeypatch.setattr(gm, "RUNTIME_DIR", rt)
    monkeypatch.setattr(gm, "BELEGE_DIR", bl)
    monkeypatch.setattr(gm, "_jetzt_datum", lambda: "20261031")

    def setze(backend):
        monkeypatch.setattr(gm.experiment_backend, "hole_client", backend.hole_client)
        monkeypatch.setattr(gm.experiment_backend, "beispiele_lesen", backend.beispiele_lesen)
        return backend
    return rt, bl, setze


def _ziehen_args(ueberschreiben=False):
    return argparse.Namespace(ueberschreiben=ueberschreiben)


def _keine_datei(*ordner):
    return all(not o.exists() or not any(o.iterdir()) for o in ordner)


def test_ziehen_liest_langfuse_und_friert_ein(_ziehen_umgebung):
    rt, bl, setze = _ziehen_umgebung
    setze(_FakeBackend({gm.ern.datensatz_name(a): _items_gefuellt(a)
                        for a in gm.ern.URTEIL_ARTEN}))
    assert gm.cmd_ziehen(_ziehen_args()) == 0
    schnapp = json.loads((rt / "faelle_20261031.json").read_text(encoding="utf-8"))
    kenn = json.loads((bl / "faelle_20261031_ids.json").read_text(encoding="utf-8"))
    nach_id = {f["id"]: f for f in schnapp["faelle"]}
    art = gm.ern.URTEIL_ARTEN[0]
    f1, f2, f3 = (nach_id["%s-%d" % (art, i)] for i in (1, 2, 3))
    assert (f1["pid"], f1["soll"], f1["cli"], f1["model"], f1["prompt"]) == (
        "%s-p1" % art, "GO", "opencode", "m-a", "P")
    assert f1["created_at"] == _ZEIT_ALT.isoformat() and f1["regel"] == "alt"
    assert f2["created_at"] == _ZEIT_NEU.isoformat() and f2["regel"] == "neu"
    assert f3["created_at"] is None and f3["regel"] == "unbekannt"
    assert len(schnapp["faelle"]) == 3 * len(gm.ern.URTEIL_ARTEN)
    kenn_nach_id = {f["id"]: f for f in kenn["faelle"]}
    assert "prompt" not in kenn_nach_id["%s-1" % art]
    assert kenn_nach_id["%s-1" % art] == {k: v for k, v in f1.items() if k != "prompt"}


def test_ziehen_liest_genau_die_datensatz_namen(_ziehen_umgebung):
    _rt, _bl, setze = _ziehen_umgebung
    fake = setze(_FakeBackend({gm.ern.datensatz_name(a): _items_gefuellt(a)
                               for a in gm.ern.URTEIL_ARTEN}))
    assert gm.cmd_ziehen(_ziehen_args()) == 0
    assert fake.gelesen == [gm.ern.datensatz_name(a) for a in gm.ern.URTEIL_ARTEN]
    assert fake.client_geholt == 1


def test_ziehen_zugang_fehlt_laut_ohne_datei(_ziehen_umgebung, monkeypatch, capsys):
    rt, bl, setze = _ziehen_umgebung
    monkeypatch.setenv("LANGFUSE_BASE_URL", _GEHEIM_URL)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", _GEHEIM_SCHLUESSEL)
    setze(_FakeBackend(zugang_fehlt=True))
    assert gm.cmd_ziehen(_ziehen_args()) == 2
    err = capsys.readouterr().err
    assert "LANGFUSE_SECRET_KEY" in err
    assert _GEHEIM_URL not in err and _GEHEIM_SCHLUESSEL not in err
    assert "Traceback" not in err
    assert _keine_datei(rt, bl)


def test_ziehen_datensatz_fehlt_laut_ohne_datei(_ziehen_umgebung, capsys):
    rt, bl, setze = _ziehen_umgebung
    letzte = gm.ern.datensatz_name(gm.ern.URTEIL_ARTEN[-1])
    setze(_FakeBackend({gm.ern.datensatz_name(a): _items_gefuellt(a)
                        for a in gm.ern.URTEIL_ARTEN}, fehler_bei=letzte))
    assert gm.cmd_ziehen(_ziehen_args()) == 2
    err = capsys.readouterr().err
    assert letzte in err and "RuntimeError" in err
    assert _GEHEIM_URL not in err and _GEHEIM_SCHLUESSEL not in err
    assert "geheim-host" not in err and "Traceback" not in err
    assert _keine_datei(rt, bl)


def test_ziehen_ein_datensatz_leer_warnt_und_zieht(_ziehen_umgebung, capsys):
    rt, _bl, setze = _ziehen_umgebung
    leer_art = gm.ern.URTEIL_ARTEN[-1]
    leer = gm.ern.datensatz_name(leer_art)
    setze(_FakeBackend({gm.ern.datensatz_name(a): _items_gefuellt(a)
                        for a in gm.ern.URTEIL_ARTEN if a != leer_art}))
    assert gm.cmd_ziehen(_ziehen_args()) == 0
    assert "[ziehen] WARNUNG: Datensatz %s ist leer" % leer in capsys.readouterr().err
    schnapp = json.loads((rt / "faelle_20261031.json").read_text(encoding="utf-8"))
    arten = {f["art"] for f in schnapp["faelle"]}
    assert arten == set(gm.ern.URTEIL_ARTEN) - {leer_art}


def test_ziehen_alle_datensaetze_leer_exit_2(_ziehen_umgebung, capsys):
    rt, bl, setze = _ziehen_umgebung
    setze(_FakeBackend({}))
    assert gm.cmd_ziehen(_ziehen_args()) == 2
    assert "leer" in capsys.readouterr().err
    assert _keine_datei(rt, bl)


def test_ziehen_bestehender_schnappschuss_holt_keinen_client(_ziehen_umgebung):
    rt, _bl, setze = _ziehen_umgebung
    rt.mkdir(parents=True)
    (rt / "faelle_20261031.json").write_text("{}", encoding="utf-8")
    fake = setze(_FakeBackend({gm.ern.datensatz_name(a): _items_gefuellt(a)
                               for a in gm.ern.URTEIL_ARTEN}))
    assert gm.cmd_ziehen(_ziehen_args()) == 2
    assert fake.client_geholt == 0 and fake.gelesen == []
    assert (rt / "faelle_20261031.json").read_text(encoding="utf-8") == "{}"


def _falsch_rufe(antworten, verzoegerung=0.0, zaehler=None):
    """Mock fuer langstack_probe.rufe_modell: prompt -> Antworttext."""
    def rufe(cli, modell, prompt):
        if zaehler is not None:
            with zaehler["lock"]:
                zaehler["aktiv"] += 1
                zaehler["max"] = max(zaehler["max"], zaehler["aktiv"])
        time.sleep(verzoegerung)
        if zaehler is not None:
            with zaehler["lock"]:
                zaehler["aktiv"] -= 1
        text = antworten[prompt]
        if text is None:
            return "", {"meta": {"adapter_exit": 1, "returncode": 1,
                                 "run_status": "run_error", "stderr_tail": "kaputt"}}
        return text, {"meta": {"adapter_exit": 0, "returncode": 0, "run_status": "ok"}}
    return rufe


def _faelle(n):
    return [{"art": "plan", "gruppe": 1, "typ": "einstimmig", "pid": "p%d" % i,
             "id": "id%d" % i, "soll": "GO", "cli": "opencode", "model": "x/m-a",
             "regel": "alt", "prompt": "prompt%d" % i} for i in range(n)]


def test_laufen_wiederaufnahme_und_parallel(tmp_path):
    faelle = _faelle(6)
    antworten = {"prompt%d" % i: "VERDICT: GO" for i in range(6)}
    ziel = tmp_path / "erg.jsonl"
    zaehler = {"lock": threading.Lock(), "aktiv": 0, "max": 0}
    rufe = _falsch_rufe(antworten, verzoegerung=0.2, zaehler=zaehler)
    erst = gm.laufe(faelle, "opencode", "x/m-b", ziel, 3, rufe, "faelle_X.json", limit=4,
                   fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl")
    assert len(erst) == 4
    assert zaehler["max"] >= 2  # lief wirklich gleichzeitig
    zweit = gm.laufe(faelle, "opencode", "x/m-b", ziel, 3, rufe, "faelle_X.json",
                    fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl")
    assert len(zweit) == 2
    zeilen = gm.lese_jsonl(ziel)
    assert sorted(z["id"] for z in zeilen) == sorted(f["id"] for f in faelle)
    # dritter Lauf: nichts mehr offen
    assert gm.laufe(faelle, "opencode", "x/m-b", ziel, 2, rufe, "faelle_X.json",
                    fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl") == []
    # anderer Schnappschuss -> Mischung verweigert
    with pytest.raises(ValueError):
        gm.laufe(faelle, "opencode", "x/m-b", ziel, 1, rufe, "faelle_Y.json",
                 fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl")


def test_laufen_kategorien(tmp_path):
    faelle = _faelle(3)
    faelle[1]["soll"] = "NO-GO"
    antworten = {"prompt0": "VERDICT: GO", "prompt1": "voellig ohne Urteil",
                 "prompt2": None}
    ziel = tmp_path / "erg.jsonl"
    log = tmp_path / "f.jsonl"
    gm.laufe(faelle, "opencode", "x/m-b", ziel, 1, _falsch_rufe(antworten), "s.json",
             fehler_log=log, antworten_log=tmp_path / "a.jsonl")
    kat = {z["id"]: z["kat"] for z in gm.lese_jsonl(ziel)}
    assert kat == {"id0": "treffer", "id1": "unparsbar", "id2": "lauf_fehler"}
    zeile = [z for z in gm.lese_jsonl(ziel) if z["id"] == "id2"][0]
    assert "fehler" not in zeile
    assert zeile["fehler_art"] == "lauf_unsauber"
    assert zeile["abbruch_grund"] is None
    assert gm.lese_jsonl(log) == [{"id": "id2", "modell": "opencode:x/m-b",
                                   "schnappschuss": "s.json",
                                   "fehler_art": "lauf_unsauber", "fehlertext": "kaputt"}]


def test_fehlertext_nie_im_beleg(tmp_path):
    """Audit-NO-GO: stderr_tail/Exception-Text darf nicht in den Beleg."""
    def rufe(cli, modell, prompt):
        if prompt == "prompt0":
            return "", {"meta": {"adapter_exit": 1, "returncode": 1,
                                 "run_status": "run_error",
                                 "abbruch_grund": "opencode_strukturierter_fehler",
                                 "stderr_tail": "auth failed key=sk-TESTGEHEIM"}}
        raise OSError("start kaputt sk-TESTGEHEIM2")
    ziel = tmp_path / "belege" / "erg.jsonl"
    log = tmp_path / "_runtime" / "erg_fehler.jsonl"
    gm.laufe(_faelle(2), "opencode", "x/m", ziel, 1, rufe, "s.json", fehler_log=log,
             antworten_log=tmp_path / "_runtime" / "erg_antworten.jsonl")
    beleg = ziel.read_text(encoding="utf-8")
    assert "sk-TESTGEHEIM" not in beleg
    laufzeit = log.read_text(encoding="utf-8")
    assert "sk-TESTGEHEIM" in laufzeit and "sk-TESTGEHEIM2" in laufzeit
    nach_id = {z["id"]: z for z in gm.lese_jsonl(ziel)}
    assert nach_id["id0"]["fehler_art"] == "lauf_unsauber"
    assert nach_id["id0"]["abbruch_grund"] == "opencode_strukturierter_fehler"
    assert nach_id["id1"]["fehler_art"] == "OSError"


def test_fehler_log_pfad_liegt_im_runtime():
    p = gm.fehler_log_pfad(gm.BELEGE_DIR / "m_20260924.jsonl")
    assert p == gm.RUNTIME_DIR / "m_20260924_fehler.jsonl"
    assert "_runtime" in p.parts


def test_schnappschuss_datum(tmp_path):
    a = tmp_path / "faelle_19990101.json"
    a.write_text(json.dumps({"datum": "20260924", "faelle": []}), encoding="utf-8")
    assert gm.schnappschuss_datum(a) == ("20260924", "datum")  # nicht aus dem Namen
    b = tmp_path / "b.json"
    b.write_text(json.dumps({"gezogen_um": "2026-09-24T10:00:00+00:00", "faelle": []}),
                 encoding="utf-8")
    assert gm.schnappschuss_datum(b)[0] == "20260924"
    c = tmp_path / "faelle_20260924.json"
    c.write_text(json.dumps({"faelle": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        gm.schnappschuss_datum(c)


def test_auswerten_akzeptiert_cli_modell(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gm, "BELEGE_DIR", tmp_path)
    (tmp_path / "opencode_x_m_20260924.jsonl").write_text(
        json.dumps(_z("plan", 1, "GO", "GO", "treffer")) + "\n", encoding="utf-8")
    for spec in ("opencode:x/m", "opencode_x_m"):
        assert gm.main(["auswerten", "--modell", spec]) == 0
    assert (tmp_path / "opencode_x_m_20260924_auswertung.md").exists()


def _z(art, gruppe, soll, predicted, kat, typ="einstimmig", regel="alt",
       soll_modell="opencode:zai-coding-plan/glm-5.3-flash"):
    return {"id": "x", "modell": "opencode:opencode-go/glm-5.3-flash", "art": art,
            "gruppe": gruppe, "typ": typ, "soll": soll, "predicted": predicted,
            "kat": kat, "dt": 10.0, "regel": regel, "soll_modell": soll_modell}


def test_kennzahlen_unparsbar_im_nenner_und_blind():
    zeilen = [_z("plan", 1, "GO", "GO", "treffer"),
              _z("plan", 1, "GO", None, "unparsbar"),
              _z("plan", 1, "NO-GO", "GO", "daneben"),
              _z("plan", 1, "GO", None, "lauf_fehler")]
    k = gm.kennzahlen(zeilen)
    assert k["n"] == 4 and k["n_bew"] == 3
    assert k["quote"] == pytest.approx(1 / 3)       # unparsbar zaehlt im Nenner
    assert k["blind"] == pytest.approx(2 / 3)       # soll=GO auf denselben 3 Zeilen


def test_auswertung_markdown():
    zeilen = [_z("plan", 1, "GO", "GO", "treffer"),
              _z("plan", 1, "NO-GO", "GO", "daneben", soll_modell="codex:gpt-6-sol"),
              _z("plan", 2, "NO-GO", "NO-GO", "treffer", typ="einzelurteil", regel="neu"),
              _z("plan", 2, "NO-GO", "GO", "daneben", typ="aus_widerspruch")]
    md = gm.auswertung_markdown(zeilen, "opencode:opencode-go/glm-5.3-flash")
    assert "| plan | 2 | 0 | 2 | 1 | 1 | 0 | 50.0 % | 50.0 % | +0.0 pp |" in md
    assert "| plan | einzelurteil | 1 | 0 | 0 | 1 | 100.0 % |" in md
    assert "| plan | alle | 2 | 0 | 0 | 1 | 50.0 % |" in md
    assert "| plan | 75.0 % | 4 | 10.0 s |" in md
    assert "| plan | selbes |" in md and "| plan | fremd |" in md


def test_qwen_normalisierung():
    roh = [{"art": "plan", "pid": "a", "soll": "GO", "cli": "c", "model": "m", "id": "1",
            "predicted": "GO", "kat": "treffer", "dt": 1.0},
           {"art": "plan", "pid": "b", "soll": "NO-GO", "cli": "c", "model": "m", "id": "2",
            "typ": "einzelurteil", "predicted": "NO-GO", "kat": "gefangen", "dt": 1.0},
           {"art": "plan", "pid": "c", "soll": "GO", "cli": "c", "model": "m", "id": "3",
            "kat": "skip_kein_prompt"}]
    aus, skip = gm.normalisiere_qwen(roh)
    assert skip == 1
    assert [(z["gruppe"], z["kat"]) for z in aus] == [(1, "treffer"), (2, "treffer")]


def test_modell_basis():
    assert gm.modell_basis("opencode:zai-coding-plan/glm-5.3-flash") == "glm-5.3-flash"
    assert gm.modell_basis("opencode:ollama-lokal/qwen3:8b") == "qwen3:8b"
    assert gm.modell_slug("opencode:zai-coding-plan/glm-5.3-flash") == \
        "opencode_zai-coding-plan_glm-5.3-flash"


def test_jsonl_format(tmp_path):
    ziel = tmp_path / "e.jsonl"
    gm.laufe(_faelle(1), "opencode", "x/m", ziel, 1,
             _falsch_rufe({"prompt0": "VERDICT: GO"}), "s.json",
             fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl")
    z = json.loads(ziel.read_text(encoding="utf-8").splitlines()[0])
    for feld in ("id", "art", "gruppe", "typ", "soll", "predicted", "kat", "dt",
                 "regel", "soll_modell", "adapter_exit", "returncode", "run_status",
                 "abbruch_grund"):
        assert feld in z


def _gemischte_faelle():
    """4 x G1 GO/GO, 2 x G1 NO-GO/NO-GO, 2 x G2 NO-GO."""
    faelle = _faelle(8)
    for i in (4, 5):
        faelle[i]["soll"] = "NO-GO"
    for i in (6, 7):
        faelle[i].update(soll="NO-GO", gruppe=2, typ="einzelurteil")
    return faelle


def test_nur_soll_filter_und_wiederaufnahme_gemischte_altdatei(tmp_path, capsys):
    faelle = _gemischte_faelle()
    ziel = tmp_path / "erg.jsonl"
    # Altdatei: 3 GO/GO-Zeilen (id0-2) + 1 NO-GO-Zeile (id4), ohne Filter entstanden
    alt = [json.dumps({"id": "id%d" % i, "schnappschuss": "s.json", "soll": s,
                       "kat": "treffer", "marker": "alt"}, ensure_ascii=False)
           for i, s in ((0, "GO"), (1, "GO"), (2, "GO"), (4, "NO-GO"))]
    ziel.write_text("\n".join(alt) + "\n", encoding="utf-8")
    alt_bytes = ziel.read_bytes()
    antworten = {f["prompt"]: "Befund: fehlt X.\nVERDICT: NO-GO" for f in faelle}
    gerufen = []

    def rufe(cli, modell, prompt):
        gerufen.append(prompt)
        return _falsch_rufe(antworten)(cli, modell, prompt)

    erg = gm.laufe(faelle, "opencode", "x/m", ziel, 2, rufe, "s.json",
                   fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl",
                   nur_soll="NO-GO")
    out = capsys.readouterr().out
    assert "8 Faelle vorher -> 4 nachher (4 ausgeschlossen)" in out
    # nur die offenen NO-GO-Faelle id5, id6, id7 — id4 erledigt, GO nie gerufen
    assert sorted(gerufen) == ["prompt5", "prompt6", "prompt7"]
    assert sorted(r["id"] for r in erg) == ["id5", "id6", "id7"]
    # Altzeilen byte-genau unangetastet vorn in der Datei
    assert ziel.read_bytes().startswith(alt_bytes)
    zeilen = gm.lese_jsonl(ziel)
    assert [z["id"] for z in zeilen if z.get("marker") == "alt"] == ["id0", "id1", "id2", "id4"]
    assert len(zeilen) == 7
    # zweiter Lauf mit Filter: nichts offen
    assert gm.laufe(faelle, "opencode", "x/m", ziel, 1, rufe, "s.json",
                    fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl",
                    nur_soll="NO-GO") == []
    with pytest.raises(ValueError):
        gm.filtere_soll(faelle, "no-go")


def test_nur_typ_filter_kombiniert_und_unbekannt(tmp_path, capsys):
    faelle = _gemischte_faelle()  # id0-3 G1 GO, id4-5 G1 NO-GO, id6-7 G2 einzelurteil
    faelle[7]["typ"] = "aus_widerspruch"
    ziel = tmp_path / "erg.jsonl"
    alt = json.dumps({"id": "id0", "schnappschuss": "s.json", "soll": "GO",
                      "kat": "treffer", "marker": "alt"}) + "\n"
    ziel.write_text(alt, encoding="utf-8")
    antworten = {f["prompt"]: "VERDICT: NO-GO" for f in faelle}
    gerufen = []

    def rufe(cli, modell, prompt):
        gerufen.append(prompt)
        return _falsch_rufe(antworten)(cli, modell, prompt)

    logs = dict(fehler_log=tmp_path / "f.jsonl", antworten_log=tmp_path / "a.jsonl")
    # nur typ: einstimmig -> id0-5, id0 erledigt
    erg = gm.laufe(faelle, "opencode", "x/m", ziel, 2, rufe, "s.json",
                   nur_typ=["einstimmig"], **logs)
    out = capsys.readouterr().out
    assert "Filter --nur-typ einstimmig: 8 Faelle vorher -> 6 nachher (2 ausgeschlossen)" in out
    assert sorted(r["id"] for r in erg) == ["id1", "id2", "id3", "id4", "id5"]
    assert ziel.read_text(encoding="utf-8").startswith(alt)
    # Kombination soll NO-GO + typ einstimmig einzelurteil: id4, id5, id6; id4/5 erledigt
    gerufen.clear()
    erg = gm.laufe(faelle, "opencode", "x/m", ziel, 1, rufe, "s.json",
                   nur_soll="NO-GO", nur_typ=["einstimmig", "einzelurteil"], **logs)
    out = capsys.readouterr().out
    assert "Filter --nur-soll NO-GO: 8 Faelle vorher -> 4 nachher" in out
    assert ("Filter --nur-typ einstimmig einzelurteil: 4 Faelle vorher -> 3 nachher "
            "(1 ausgeschlossen)") in out
    assert gerufen == ["prompt6"] and [r["id"] for r in erg] == ["id6"]
    # id7 (aus_widerspruch) nie gerufen; gleiche Datei fortgeschrieben
    assert sorted(z["id"] for z in gm.lese_jsonl(ziel)) == ["id%d" % i for i in range(7)]
    # unbekannter Typ: laut, direkt und ueber die CLI
    with pytest.raises(ValueError):
        gm.filtere_typ(faelle, ["einstimmig", "Einzelurteil"])
    with pytest.raises(ValueError):
        gm.laufe(faelle, "opencode", "x/m", ziel, 1, rufe, "s.json",
                 nur_typ=["gibtsnicht"], **logs)
    with pytest.raises(SystemExit) as e:
        gm.main(["laufen", "--modell", "opencode:x/m", "--nur-typ", "gibtsnicht"])
    assert e.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_antworttext_nur_im_runtime_nie_im_beleg(tmp_path):
    faelle = _faelle(2)
    antworten = {"prompt0": "GEHEIMBEGRUENDUNG-A\nVERDICT: GO",
                 "prompt1": "GEHEIMBEGRUENDUNG-B ganz ohne Urteil"}
    ziel = tmp_path / "belege" / "erg.jsonl"
    alog = tmp_path / "_runtime" / "erg_antworten.jsonl"
    gm.laufe(faelle, "opencode", "x/m", ziel, 1, _falsch_rufe(antworten), "s.json",
             fehler_log=tmp_path / "_runtime" / "erg_fehler.jsonl", antworten_log=alog)
    assert "GEHEIMBEGRUENDUNG" not in ziel.read_text(encoding="utf-8")
    nach_id = {z["id"]: z for z in gm.lese_jsonl(alog)}
    assert nach_id["id0"]["antwort"] == antworten["prompt0"]
    assert nach_id["id1"]["antwort"] == antworten["prompt1"]   # auch unparsbar
    assert nach_id["id1"]["kat"] == "unparsbar" and nach_id["id1"]["predicted"] is None
    for feld in ("id", "art", "gruppe", "typ", "soll", "predicted", "antwort"):
        assert feld in nach_id["id0"]
    p = gm.antworten_log_pfad(gm.BELEGE_DIR / "m_20260924.jsonl")
    assert p == gm.RUNTIME_DIR / "m_20260924_antworten.jsonl"


def test_antwort_write_scheitert_beleg_bleibt_ohne_id(tmp_path):
    # Audit-NO-GO: Beleg-Eintrag ist der Commit-Punkt. Scheitert der Antwort-
    # Write, muss die Ausnahme laut durchfliegen und die id im Beleg fehlen,
    # damit die Wiederaufnahme den Fall erneut holt.
    faelle = _faelle(1)
    ziel = tmp_path / "belege" / "erg.jsonl"
    alog = tmp_path / "_runtime" / "erg_antworten.jsonl"
    alog.mkdir(parents=True)          # Verzeichnis statt Datei -> open("a") scheitert
    rufe = _falsch_rufe({"prompt0": "VERDICT: GO"})
    with pytest.raises(OSError):
        gm.laufe(faelle, "opencode", "x/m", ziel, 1, rufe, "s.json",
                 fehler_log=tmp_path / "_runtime" / "erg_fehler.jsonl",
                 antworten_log=alog)
    assert "id0" not in set(r["id"] for r in gm.lese_jsonl(ziel))
    # Wiederaufnahme mit heiler Begleitdatei holt den Fall erneut.
    alog.rmdir()
    erg = gm.laufe(faelle, "opencode", "x/m", ziel, 1, rufe, "s.json",
                   fehler_log=tmp_path / "_runtime" / "erg_fehler.jsonl",
                   antworten_log=alog)
    assert [r["id"] for r in erg] == ["id0"]
    assert [z["id"] for z in gm.lese_jsonl(alog)] == ["id0"]


def test_auswerten_nur_soll_und_kombiniert(tmp_path, monkeypatch):
    zeilen = [_z("plan", 1, "GO", "GO", "treffer"),
              _z("plan", 1, "NO-GO", "NO-GO", "treffer"),
              _z("plan", 1, "NO-GO", "GO", "daneben"),
              _z("plan", 2, "NO-GO", "NO-GO", "treffer", typ="einzelurteil"),
              _z("plan", 2, "NO-GO", None, "unparsbar", typ="einzelurteil"),
              _z("plan", 2, "NO-GO", None, "lauf_fehler", typ="einzelurteil")]
    md = gm.auswertung_markdown(zeilen, "m", nur_soll="NO-GO")
    assert "5 von 6 Zeilen gezaehlt (1 ausgeschlossen)" in md
    # G1 nur NO-GO/NO-GO: 1 von 2 gefangen, Blind 0 %
    assert "| plan | 2 | 0 | 2 | 1 | 1 | 0 | 50.0 % | 0.0 % | +50.0 pp |" in md
    # kombiniert: 2 G1-NO-GO + 3 G2, lauf_fehler 1, n_bew 4, unparsbar 1, gefangen 2
    assert "| plan | 2 | 3 | 5 | 1 | 4 | 1 | 2 | 50.0 % |" in md
    # auch ohne Filter enthaelt die Auswertung die kombinierte Tabelle (GO/GO zaehlt dort nicht)
    assert "| plan | 2 | 3 | 5 | 1 | 4 | 1 | 2 | 50.0 % |" in gm.auswertung_markdown(zeilen, "m")
    monkeypatch.setattr(gm, "BELEGE_DIR", tmp_path)
    (tmp_path / "opencode_x_m_20260924.jsonl").write_text(
        "".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    assert gm.main(["auswerten", "--modell", "opencode:x/m", "--nur-soll", "NO-GO"]) == 0
    assert (tmp_path / "opencode_x_m_20260924_auswertung_nur-no-go.md").exists()
    assert not (tmp_path / "opencode_x_m_20260924_auswertung.md").exists()


def test_begruendungen_erzeugt_datei(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gm, "RUNTIME_DIR", tmp_path)
    lang = "Befund: Zeile 12 falsch.\n" + "x" * 50
    zeilen = [{"id": "a1", "modell": "opencode:x/m", "schnappschuss": "s.json",
               "art": "plan", "gruppe": 2, "typ": "einzelurteil", "soll": "NO-GO",
               "predicted": "NO-GO", "kat": "treffer", "antwort": lang},
              {"id": "a2", "modell": "opencode:x/m", "schnappschuss": "s.json",
               "art": "audit", "gruppe": 1, "typ": "einstimmig", "soll": "NO-GO",
               "predicted": "GO", "kat": "daneben", "antwort": "Alles gut.\nVERDICT: GO"},
              {"id": "a3", "modell": "opencode:x/m", "schnappschuss": "s.json",
               "art": "plan", "gruppe": 2, "typ": "aus_widerspruch", "soll": "NO-GO",
               "predicted": None, "kat": "lauf_fehler", "antwort": ""}]
    (tmp_path / "opencode_x_m_20260924_antworten.jsonl").write_text(
        "".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    # Suffix-Lauf wird nicht gewaehlt
    (tmp_path / "opencode_x_m_20260924_smoke_antworten.jsonl").write_text("", encoding="utf-8")
    assert gm.main(["begruendungen", "--modell", "opencode:x/m", "--max-zeichen", "30"]) == 0
    md = (tmp_path / "opencode_x_m_20260924_begruendungen.md").read_text(encoding="utf-8")
    assert "## a1" in md and "## a2" in md and "## a3" in md
    assert "> Befund: Zeile 12 falsch." in md
    assert "gekuerzt: 30 von %d Zeichen" % len(lang) in md
    assert "gruppe/typ: 2/einzelurteil" in md
    assert "(leere Antwort)" in md
    assert gm.main(["begruendungen", "--modell", "opencode_x_m",
                    "--nur", "predicted=GO"]) == 0
    md = (tmp_path / "opencode_x_m_20260924_begruendungen.md").read_text(encoding="utf-8")
    assert "## a2" in md and "## a1" not in md
    # keine Antwortdatei -> laut, Exit 2
    assert gm.main(["begruendungen", "--modell", "cli:anders"]) == 2


# =========================================================================== #
# Pruefreihen-Modus (W-PR2-MESSWEG) — kein Netz, kein Modell: der Modell-Aufruf
# und das Lesen der Harness-Sitzung sind Attrappen (Systemgrenze, testbau V4);
# Pruefgut, Staende und Arbeitsordner liegen in tmp_path (H5).
# =========================================================================== #

@pytest.fixture(autouse=True)
def _pr2_keine_harness_version(monkeypatch):
    """Kein Fremd-CLI-Start im Test (testbau H6): Harness-Version ist Attrappe."""
    monkeypatch.setattr(gm, "pr2_harness_version", lambda cli: ["test"])


@pytest.fixture
def _pr2_fremd_repo(tmp_path, monkeypatch):
    """Repo-Laufwerk != Temp-Laufwerk: auf dem Prüfrechner liegen beide auf C:
    und die (richtige) Laufwerks-Sperre bricht ab. Ein Fake-Repo auf einem
    anderen Laufwerk als tmp_path macht die Tests laufwerksunabhängig; die
    Sperre im Produktiv-Code bleibt unverändert.

    Unter POSIX gibt es keine Laufwerksbuchstaben; die Prüfreihe ist
    Windows-Sache (L9) und wird hier sichtbar übersprungen."""
    if os.name != "nt":
        pytest.skip("Gobias-Prüfreihe: Laufwerks-Sperre, L9")
    temp_lw = tmp_path.resolve().drive[:1].upper()
    lw = next(b for b in "ZYXWV" if b != temp_lw)
    monkeypatch.setattr(gm, "_REPO", WindowsPath("%s:/fake_repo" % lw))


PR2_ROLLE_TEXT = ("---\ndescription: Test-Rolle\npermission:\n  edit: deny\n---\n\n"
                  "# ks-pruefer\n\nKoerper der Rolle, woertlich.\n")


def _pr2_pruefgut(tmp_path, rest=2, rausch=2, fall_zusatz=None):
    """Pruefgut mit 20 Block-Faellen (12 Fehler + 8 saubere) + `rest` saubere."""
    pg = gm.pr2_pruefgut_modul()
    repo, belege = tmp_path / "repo", tmp_path / "belege"
    stand = tmp_path / "ks_pr2" / "stand"
    for p in (repo / "faelle", belege, stand):
        p.mkdir(parents=True)
    faelle, sch = [], []
    ids = ["r1-f%02d" % i for i in range(1, 21 + rest)]
    for i, fid in enumerate(ids):
        fehler = i < 12
        text = "# Plan %s\n\nDie Rueckgabe ist ein %s.\n" % (
            fid, "7-tupel" if fehler else "9-tupel")
        if fall_zusatz and fid in fall_zusatz:
            text += fall_zusatz[fid]
        (repo / "faelle" / (fid + ".md")).write_text(text, encoding="utf-8")
        sd = stand / fid
        sd.mkdir()
        (sd / "AGENTS.md").write_text("# AGENTS %s\n" % fid, encoding="utf-8")
        (sd / ".claude").mkdir()
        (sd / ".claude" / "settings.local.json").write_text(
            json.dumps({"permissions": {"allow": ["Bash(ls)"]}}), encoding="utf-8")
        (sd / "opencode.json").write_text(json.dumps({"permission": {"external_directory": {
            "*": "ask", _L + "/01_Agent/*": "allow"}}}), encoding="utf-8")
        sha, _n = pg.stand_manifest(sd)
        faelle.append({"fall": fid, "pruef_art": "plan", "traeger": "t%02d" % i,
                       "stand_ordner": str(sd), "stand_manifest_sha256": sha,
                       "fall_datei": "faelle/%s.md" % fid,
                       "fall_sha256": gm._pr2_sha_text(text)})
        e = {"fall": fid, "soll": "NO-GO" if fehler else "GO", "verfuehrerisch": False}
        if fehler:
            e.update(fehlerart="widerspruch", position="mitte", alt="ein 9-tupel",
                     neu="ein 7-tupel", stelle_kurz="scripts/x.py:10")
        sch.append(e)
    kenn = {"faelle": faelle, "reihenfolge": ids, "fruehabbruch_block": ids[:20],
            "rauschblock": ids[20:20 + rausch] if rausch else []}
    (belege / "kennliste_r1.json").write_text(json.dumps(kenn), encoding="utf-8")
    (belege / "schluessel_r1.json").write_text(json.dumps({"faelle": sch}), encoding="utf-8")
    rolle = tmp_path / "ks-pruefer.md"
    rolle.write_bytes(PR2_ROLLE_TEXT.encode("utf-8"))
    return gm.pr2_lade_pruefgut(1, belege=belege, repo=repo), rolle


def _pr2_rufe(antwort_fn, protokoll=None):
    """Attrappe fuer langstack_probe.rufe_modell: (cli, modell, prompt, **opt)."""
    def rufe(cli, modell, prompt, **optionen):
        if protokoll is not None:
            protokoll.append(dict(optionen, prompt=prompt))
        text, meta = antwort_fn(prompt, optionen)
        return text, {"meta": dict({"adapter_exit": 0, "returncode": 0, "run_status": "ok",
                                    "abbruch_grund": None, "duration_s": 1.0}, **meta)}
    return rufe


def _pr2_sitzung(cli, ws):
    return {"gesamt": 100, "kosten_usd": 0.01, "quelle": "test", "spur_gelesen": True}, [
        {"werkzeug": "read"}, {"ergebnis_fehler": True, "ergebnis": "denied by permission",
         "abgewiesen": True}]


def _pr2_lauf(tmp_path, pruefgut, rolle, rufe, **kw):
    ziel = tmp_path / "laeufe" / "x_r1.jsonl"
    args = dict(effort="low", effort_quelle="test", parallel=1, ohne_fruehabbruch=False,
                abdichtung={"stand": "test"}, rufe_fn=rufe, sitzung_fn=_pr2_sitzung,
                antworten_log=tmp_path / "rt" / "a.jsonl",
                fehler_log=tmp_path / "rt" / "f.jsonl",
                ausfaelle=tmp_path / "belege" / "ausfaelle.md", lauf_basis=tmp_path,
                rolle=rolle)
    args.update(kw)
    return gm.pr2_laufe(pruefgut, "opencode", "x/m", ziel, **args), ziel


def _ist_fehler(prompt):
    return "7-tupel" in prompt


def _fall_id(prompt):
    return prompt.split("# Plan ", 1)[1].split()[0]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_voller_lauf_urteil_rauschblock_und_kopf(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    rufe = _pr2_rufe(lambda p, o: ("Befund: 7-Tupel statt 9-Tupel.\nVERDIKT: NO-GO"
                                   if _ist_fehler(p) else "Alles stimmt.\nVERDIKT: GO", {}),
                     proto)
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, rufe)
    assert len(proto) == 22 + 2                 # 22 Faelle + 2 Rausch-Wiederholungen
    st = ende["statistik"]
    assert (st["fang"], st["fehler_bewertbar"], st["fehlalarm"],
            st["sauber_bewertbar"]) == (12, 12, 0, 10)
    assert st["fang_wilson"] == gm.pr2_wilson(12, 12)
    assert st["rausch_gleich"] == 2 and st["token_summe"] == 2400
    assert ende["urteil"] == gm.pr2_urteil(st["fang_wilson"], st["fehlalarm_wilson"])
    kopf = gm.lese_jsonl(ziel)[0]
    assert kopf["satz"] == "kopf" and kopf["timeout_s"] == 0 and kopf["effort"] == "low"
    assert kopf["rolle_sha256"] == gm._pr2_sha_datei(rolle)
    for o in proto:
        assert o["timeout_s"] == 0 and o["rolle"] == "ks-pruefer" and o["effort"] == "low"
        assert Path(o["workspace_root"]).name == "ws"
        assert Path(o["prompt_ordner"]) == Path(o["workspace_root"]).parent
        assert "Hinweis des Mess-Laeufers" in o["prompt"]
        assert "Koerper der Rolle" not in o["prompt"]   # opencode: Rolle per --rolle
    assert not list(tmp_path.glob("ks_pr2m_*"))         # Arbeitsordner nach jedem Lauf weg
    md = gm.pr2_auswertung_md(gm.lese_jsonl(ziel), "t")
    assert "Fang (NO-GO mit Stelle) | 12 von 12" in md


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_stoppt_nach_block(tmp_path):
    """Abnahme-Beispiel 1: >= 5 von 12 Fehler-Faellen verfehlt -> Stopp nach dem Block."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    verfehlt = set(pruefgut["block"][:5])       # 5 der 12 Fehler-Faelle
    gerufen = []

    def antwort(p, o):
        fid = _fall_id(p)
        gerufen.append(fid)
        if fid in verfehlt or not _ist_fehler(p):
            return "VERDIKT: GO", {}
        return "7-Tupel ist falsch.\nVERDIKT: NO-GO", {}
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort))
    # #5576 E2b: 5 von 12 verfehlt stoppen weiter, tragen aber kein Durchfallen.
    assert ende["urteil"] == "unklar (Fruehabbruch)"
    assert sorted(gerufen) == sorted(pruefgut["block"])   # kein weiterer Fall gestartet
    block = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"][0]["zaehlung"]
    assert (block["fang"], block["fehler_bewertbar"]) == (7, 12)
    assert block["fang_wilson"] == gm.pr2_wilson(7, 12)
    assert (block["fehlalarm"], block["sauber_bewertbar"]) == (0, 8)
    assert block["fehlalarm_wilson"] == gm.pr2_wilson(0, 8)
    gerufen.clear()                             # Wiederaufnahme: Abbruch bleibt
    ende2, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort))
    assert gerufen == [] and ende2["urteil"] == "unklar (Fruehabbruch)"


def _fruehabbruch_antwort(verfehlt, kandidat):
    """Attrappe: `verfehlt` Fehler-Faelle bekommen GO; mit `kandidat` traegt das GO eine
    HINWEIS-Zeile, die die eingesetzte Stelle als falsch nennt, sonst nichts."""
    def antwort(p, o):
        fid = _fall_id(p)
        if not _ist_fehler(p):
            return "VERDIKT: GO", {}
        if fid in verfehlt:
            if kandidat:
                return "HINWEIS: Das 7-Tupel ist falsch.\nVERDIKT: GO", {}
            return "VERDIKT: GO", {}
        return "7-Tupel ist falsch.\nVERDIKT: NO-GO", {}
    return antwort


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_erkannt_sechs_go_mit_hinweis_kandidat_laeuft_weiter(tmp_path):
    """W-PR2-R1 E1 / A-R1-FRUEH: 6 GO auf Fehler-Faellen, jedes mit hinweis-Kandidat
    (erkannt offen) -> `verfehlt` (blockiert) 6, `verfehlt_erkannt` 0 -> weiter."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    go = set(pruefgut["block"][:6])
    proto = []
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(_fruehabbruch_antwort(go, True), proto))
    block = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"][0]
    assert block["abbruch"] is None
    z = block["zaehlung"]
    assert (z["verfehlt"], z["verfehlt_erkannt"]) == (6, 0)
    assert len(proto) > 20                          # Rest + Rauschblock liefen weiter
    assert ende["urteil"] != "klar durchgefallen (Fruehabbruch)"
    md = gm.pr2_auswertung_md(gm.lese_jsonl(ziel), "t")
    zeile = next(x for x in md.splitlines() if x.startswith("Block ("))
    assert "verfehlt beim Lauf (Fruehabbruch, Mass erkannt) 0" in zeile
    assert "verfehlt blockiert 6" in zeile


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_erkannt_fuenf_go_ohne_kandidat_stoppt(tmp_path):
    """W-PR2-R1 E1: 5 GO auf Fehler-Faellen ohne jeden Kandidaten -> Stopp."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    go = set(pruefgut["block"][:5])
    proto = []
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(_fruehabbruch_antwort(go, False), proto))
    # #5576 E2b: Wilson-Obergrenze fuer 7 von 12 liegt noch ueber der Latte.
    assert ende["urteil"] == "unklar (Fruehabbruch)"
    assert len(proto) == 20
    z = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"][0]["zaehlung"]
    assert (z["verfehlt"], z["verfehlt_erkannt"]) == (5, 5)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_sechs_verfehlt_faellt_durch(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    go = set(pruefgut["block"][:6])
    proto = []
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(_fruehabbruch_antwort(go, False), proto))
    assert ende["urteil"] == "klar durchgefallen (Fruehabbruch)"
    assert len(proto) == 20
    z = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"][0]["zaehlung"]
    assert (z["verfehlt_erkannt"], z["fehler_bewertbar"]) == (6, 12)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_urteilt_je_mass_auch_nach_hinweisbestaetigung(tmp_path):
    # Verify RED #5576 E2b: bisher wird erkannt auf blockiert kopiert (5 statt 7 Treffer).
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    go = set(pruefgut["block"][:5])
    hinweise = set(pruefgut["block"][5:7])

    def antwort(p, o):
        if _fall_id(p) in hinweise:
            return "HINWEIS: Etwas anderes fehlt.\nVERDIKT: GO", {}
        return _fruehabbruch_antwort(go, False)(p, o)

    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort))
    assert ende["urteil"] == "klar durchgefallen (Fruehabbruch)"
    assert ende["urteil_erkannt"] == ende["abbruch"] == "unklar (Fruehabbruch)"
    vorher = ziel.read_bytes()
    saetze = gm.lese_jsonl(ziel)
    block = next(s for s in saetze if s.get("satz") == "block")
    assert block["abbruch"] == "unklar (Fruehabbruch)"
    assert (block["zaehlung"]["fang"], block["zaehlung"]["verfehlt_erkannt"]) == (5, 5)
    assert all(next(s for s in saetze if s.get("fall") == f)["erkannt"] == "pruefen"
               for f in hinweise)
    ziel.with_name(ziel.stem + "_stellen.json").write_text(json.dumps({"entscheide": {
        f + ":1:erkannt": {"mass": "erkannt", "urteil": "treffer", "wer": "t"}
        for f in hinweise}}), encoding="utf-8")
    md = gm.pr2_auswertung_md(saetze, "t", gm.pr2_entscheide_laden(ziel))
    urteile = [z for z in md.splitlines() if z.startswith("Urteil")]
    assert len(urteile) == 2
    assert "**unklar (Fruehabbruch)**" in urteile[0]
    assert "**klar durchgefallen (Fruehabbruch)**" in urteile[1]
    assert ziel.read_bytes() == vorher


def test_pr2_fruehabbruch_bestaetigte_hinweisalarme_nur_erkannt():
    # Verify RED #5576 E2b: bisher ignoriert der Fruehabbruch Hinweis-Fehlalarme.
    saetze = [_satz("f%d" % i, "NO-GO", "daneben" if i < 5 else "treffer",
                    "GO" if i < 5 else "NO-GO", erkannt="nein" if i < 5 else "ja")
              for i in range(12)]
    saetze += [_satz("s%d" % i, "GO", "treffer", "GO",
                     hinweis_alarm="pruefen" if i < 6 else "nein",
                     **({"hinweis_alarm_zweit": "alarm"} if i < 6 else {}))
               for i in range(8)]
    block = [s["fall"] for s in saetze]
    abbruch, z = gm.pr2_block_entscheid(gm.pr2_endgueltig(saetze), block, False)
    assert (z["verfehlt_erkannt"], z["fehlalarm"], z["fehlalarm_erkannt"]) == (5, 0, 6)
    assert abbruch == "klar durchgefallen (Fruehabbruch)"
    protokoll = [dict(satz="kopf", block=block), *saetze,
                 dict(satz="block", zaehlung=z, abbruch=abbruch),
                 dict(satz="ende", urteil="unklar (Fruehabbruch)", abbruch=abbruch)]
    md = gm.pr2_auswertung_md(protokoll, "t")
    urteile = [s for s in md.splitlines() if s.startswith("Urteil")]
    assert len(urteile) == 2
    assert "**klar durchgefallen (Fruehabbruch)**" in urteile[0]
    assert "**unklar (Fruehabbruch)**" in urteile[1]


def test_pr2_fruehabbruch_klare_fehlalarme_fallen_durch():
    # #5576 E2b: 5 von 12 allein sind unklar, 8 Fehlalarme tragen Durchfallen.
    saetze = [_satz("f%d" % i, "NO-GO", "daneben" if i < 5 else "treffer",
                    "GO" if i < 5 else "NO-GO", erkannt="nein" if i < 5 else "ja")
              for i in range(12)]
    saetze += [_satz("s%d" % i, "GO", "daneben", "NO-GO") for i in range(8)]
    block = [s["fall"] for s in saetze]
    urteil, z = gm.pr2_block_entscheid(gm.pr2_endgueltig(saetze), block, False)
    assert (z["verfehlt_erkannt"], z["fehler_bewertbar"]) == (5, 12)
    assert (z["fehlalarm"], z["sauber_bewertbar"]) == (8, 8)
    assert urteil == "klar durchgefallen (Fruehabbruch)"


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_auswertung_fruehabbruch_nach_zweitbewertung_neu(tmp_path):
    # #5576 E2b: die Block-Zeile allein korrigiert noch nicht die Urteils-Zeilen.
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    go = set(pruefgut["block"][:5])
    offen = pruefgut["block"][5]

    def antwort(p, o):
        if _fall_id(p) == offen:
            return "Etwas anderes fehlt.\nVERDIKT: NO-GO", {}
        return _fruehabbruch_antwort(go, False)(p, o)

    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort))
    assert ende["urteil"] == "unklar (Fruehabbruch)"
    vorher = ziel.read_bytes()
    saetze = gm.lese_jsonl(ziel)
    assert next(s for s in saetze if s.get("fall") == offen)["kat"] == "stelle_pruefen"
    ziel.with_name(ziel.stem + "_stellen.json").write_text(json.dumps({"entscheide": {
        offen + ":1": {"urteil": "daneben", "wer": "t"}}}), encoding="utf-8")
    md = gm.pr2_auswertung_md(saetze, "t", gm.pr2_entscheide_laden(ziel))
    urteile = [z for z in md.splitlines() if z.startswith("Urteil")]
    assert len(urteile) == 2
    assert all("**klar durchgefallen (Fruehabbruch)**" in z for z in urteile)
    assert "Entscheid beim Lauf: unklar (Fruehabbruch)" in md
    assert ziel.read_bytes() == vorher


@POSIX_GOBIAS
def test_pr2_fruehabbruch_erkannt_zaehlt_nur_false_nicht_offene():
    """Einheit: 4 verfehlte + 6 offene -> weiter; 5 verfehlte + 1 offene -> Stopp;
    `--ohne-fruehabbruch` schaltet auch das neue Mass ab."""
    block = ["f%02d" % i for i in range(1, 21)]

    def end(offen, verfehlt):
        d = {}
        for i, f in enumerate(block):
            if i < 12:
                if i < offen:
                    s = _satz(f, "NO-GO", "daneben", "GO", erkannt="pruefen")
                elif i < offen + verfehlt:
                    s = _satz(f, "NO-GO", "daneben", "GO", erkannt="nein")
                else:
                    s = _satz(f, "NO-GO", "treffer", "NO-GO")
            else:
                s = _satz(f, "GO", "treffer", "GO", hinweis_alarm="nein")
            d[(f, 1)] = s
        return d
    a, z = gm.pr2_block_entscheid(end(6, 4), block, False)
    assert a == "" and (z["verfehlt"], z["verfehlt_erkannt"]) == (10, 4)
    a, z = gm.pr2_block_entscheid(end(1, 5), block, False)
    # #5576 E2b: auch der offene Fall zaehlt im Bestfall als erkannt.
    assert a == "unklar (Fruehabbruch)" and z["verfehlt_erkannt"] == 5
    a, _z = gm.pr2_block_entscheid(end(1, 5), block, True)
    assert a == ""


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_fruehabbruch_kopf_nennt_das_mass(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    _ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                            _pr2_rufe(lambda p, o: ("VERDIKT: GO", {})),
                            nur_faelle=[pruefgut["block"][0]])
    kopf = gm.lese_jsonl(ziel)[0]
    assert kopf["werte"]["fruehabbruch_mass"] == "erkannt"
    assert kopf["werte"]["fruehabbruch_verfehlt"] == 5


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_ohne_fruehabbruch_laeuft_weiter(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle,
                        _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto),
                        ohne_fruehabbruch=True)
    assert len(proto) == 24 and ende["urteil"] == "klar durchgefallen"


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_ausfall_abbruch(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    kaputt = set(pruefgut["block"][:10])

    def antwort(p, o):
        if _fall_id(p) in kaputt:
            return "", {"adapter_exit": 1, "returncode": 1, "run_status": "run_error",
                        "stderr_tail": "Modell weg"}
        return "VERDIKT: GO", {}
    proto = []
    # Serien-Stopp aus (E2): sonst hielte der Lauf nach 3 Ausfaellen in Folge an
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                           ohne_fruehabbruch=True, serienstopp=False)
    assert ende["urteil"] == "nicht messbar (Zugang/Harness)"
    assert len(proto) == 30                     # 10 Ausfaelle je 2 Versuche + 10 Gesunde
    saetze = gm.lese_jsonl(ziel)
    assert sum(1 for s in saetze if s.get("kat") == "lauf_fehler") == 20
    assert sum(1 for s in saetze if s.get("kat") == "lauf_fehler"
               and s.get("endgueltig")) == 10


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_betriebsfehler_genau_eine_wiederholung(tmp_path):
    """Abnahme-Beispiel 3: „database is locked" -> genau einmal wiederholt, beide
    Versuche mit Kategorie betrieb im Protokoll; unparsbar wird nie wiederholt."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    erster, unp = pruefgut["block"][0], pruefgut["block"][12]   # Fehler-Fall, sauberer Fall

    def antwort(p, o):
        if _fall_id(p) == erster:
            return "", {"adapter_exit": 1, "returncode": 1, "run_status": "run_error",
                        "stderr_tail": "SQLITE_BUSY: database is locked"}
        if _fall_id(p) == unp:
            return "ich weiss es nicht", {}
        return ("7-Tupel ist falsch.\nVERDIKT: NO-GO" if _ist_fehler(p) else "VERDIKT: GO"), {}
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                           nur_faelle=[erster, unp])
    saetze = [s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf"]
    e = [s for s in saetze if s["fall"] == erster]
    assert [(s["versuch"], s["kat"], s["betrieb_grund"], s["endgueltig"]) for s in e] == [
        (1, "betrieb", "db_gesperrt", False), (2, "betrieb", "db_gesperrt", True)]
    assert [(s["versuch"], s["kat"]) for s in saetze if s["fall"] == unp] == [(1, "unparsbar")]
    # unlesbares Urteil auf sauberem Fall zaehlt nie als GO -> Fehlalarm (unparsbar)
    assert ende["statistik"]["fehlalarm_unparsbar"] == 1
    ausf = (tmp_path / "belege" / "ausfaelle.md").read_text(encoding="utf-8")
    assert ausf.count(erster) == 2 and "betrieb=db_gesperrt" in ausf
    assert "SQLITE_BUSY" not in ausf and "SQLITE_BUSY" not in ziel.read_text(encoding="utf-8")


_AUSFALL_META = {"adapter_exit": 1, "returncode": 1, "run_status": "run_error",
                 "stderr_tail": "Modell weg"}


def _go_oder_nogo(p):
    return ("7-Tupel ist falsch.\nVERDIKT: NO-GO" if _ist_fehler(p) else "VERDIKT: GO")


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_lauf_fehler_genau_eine_wiederholung(tmp_path):
    """W-PR2-R1 E2 (a) / A-R1-AUSFALL: `lauf_fehler` wird genau einmal wiederholt
    (wie `betrieb`), beide Versuche stehen im Protokoll; `unparsbar` nie; nach
    betrieb -> lauf_fehler gibt es keinen dritten Versuch."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    a, b, c, d = pruefgut["block"][0], pruefgut["block"][1], pruefgut["block"][2], \
        pruefgut["block"][3]
    versuche = {}

    def antwort(p, o):
        fid = _fall_id(p)
        versuche[fid] = versuche.get(fid, 0) + 1
        if fid == a and versuche[a] == 1:
            return "", _AUSFALL_META                      # erst tot, dann gesund
        if fid == b:
            return "", _AUSFALL_META                      # bleibt tot
        if fid == c:
            return "ich weiss es nicht", {}               # unparsbar: keine Wiederholung
        if fid == d:                                      # betrieb, dann lauf_fehler
            return "", (dict(_AUSFALL_META, stderr_tail="SQLITE_BUSY: database is locked")
                        if versuche[d] == 1 else _AUSFALL_META)
        return _go_oder_nogo(p), {}
    _ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                            nur_faelle=[a, b, c, d])
    saetze = [s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf"]

    def verlauf(f):
        return [(s["versuch"], s["kat"], s["endgueltig"]) for s in saetze if s["fall"] == f]
    assert verlauf(a) == [(1, "lauf_fehler", False), (2, "treffer", True)]
    assert verlauf(b) == [(1, "lauf_fehler", False), (2, "lauf_fehler", True)]
    assert verlauf(c) == [(1, "unparsbar", True)]
    assert verlauf(d) == [(1, "betrieb", False), (2, "lauf_fehler", True)]


def _drei_ausfaelle_in_folge(pruefgut, tot):
    """Antwort-Attrappe: die ersten 3 Fehler-Faelle des Blocks sind tot, solange
    tot['an'] gilt; sonst Gesundlauf."""
    kaputt = set(pruefgut["block"][:3])

    def antwort(p, o):
        if tot["an"] and _fall_id(p) in kaputt:
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    return antwort


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_serienstopp_nach_drei_laufausfaellen_in_folge(tmp_path):
    """W-PR2-R1 E2 (b): 3 Faelle in Folge mit Endergebnis Laufausfall -> kein neuer
    Fall, Satz `unterbrochen`, Ende-Satz ohne Urteil, kein Block-Entscheid."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(_drei_ausfaelle_in_folge(pruefgut, {"an": True}), proto))
    assert len(proto) == 6                       # 3 Faelle zu je 2 Versuchen, dann nichts
    saetze = gm.lese_jsonl(ziel)
    assert [s["satz"] for s in saetze if s["satz"] in ("block", "unterbrochen")] == \
        ["unterbrochen"]
    unt = next(s for s in saetze if s["satz"] == "unterbrochen")
    assert unt["serie"] == pruefgut["block"][:3] and unt["schwelle"] == 3
    assert ende["urteil"] is None and ende["unterbrochen"] is True
    assert ende["abbruch"] is None and ende["vollstaendig"] is False
    assert saetze[-1]["satz"] == "ende" and "urteil_erkannt" not in saetze[-1]
    md = gm.pr2_auswertung_md(saetze, "t")
    assert "unterbrochen (Serien-Stopp" in md and "kein Urteil" in md


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_serienstopp_ein_gesunder_fall_setzt_die_serie_zurueck(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    kaputt = {pruefgut["block"][0], pruefgut["block"][1],
              pruefgut["block"][3], pruefgut["block"][4]}

    def antwort(p, o):
        return ("", _AUSFALL_META) if _fall_id(p) in kaputt else (_go_oder_nogo(p), {})
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                           ohne_fruehabbruch=True)
    assert "unterbrochen" not in ende
    assert not [s for s in gm.lese_jsonl(ziel) if s["satz"] == "unterbrochen"]
    assert ende["vollstaendig"] is True and ende["statistik"]["laufausfaelle"] == 4


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_serienstopp_aus_laeuft_weiter(tmp_path):
    """Schalter `--serienstopp-aus`: drei Ausfaelle in Folge halten nichts an."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    ende, _ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                            _pr2_rufe(_drei_ausfaelle_in_folge(pruefgut, {"an": True}), proto),
                            serienstopp=False, ohne_fruehabbruch=True)
    assert len(proto) == 24 + 3                  # alles gelaufen, 3 Faelle doppelt
    assert "unterbrochen" not in ende and ende["serienstopp"] is False


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_serienstopp_cmd_gibt_eigenen_exit_code(tmp_path, monkeypatch, capsys):
    """Der Starter erkennt den Halt am Exit-Code 3 (nicht 0, nicht 2)."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    tot = {"an": True}
    monkeypatch.setattr(gm, "PR2_RUNTIME", tmp_path / "rt")
    monkeypatch.setattr(gm, "PR2_AUSFAELLE", tmp_path / "ausfaelle.md")
    monkeypatch.setattr(gm, "pr2_lade_pruefgut", lambda runde, belege=None: pruefgut)
    monkeypatch.setattr(gm, "pr2_rufe_modell",
                        _pr2_rufe(_drei_ausfaelle_in_folge(pruefgut, tot)))
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", _pr2_sitzung)
    args = argparse.Namespace(
        modell="opencode:x/m", claude_shell=False, abdichtung_teilweise_zulassen=True,
        parallel=1, effort="high", runde=1, pruefgut_ordner=None, suffix="t",
        ziel_ordner=str(tmp_path / "laeufe"), ohne_fruehabbruch=False, messauftrag="live",
        nur_faelle=None, limit=None, serienstopp_aus=False, laufausfaelle_nachfahren=False,
        server_log=None)
    assert gm.cmd_pruefreihe(args) == gm.PR2_EXIT_UNTERBROCHEN == 3
    assert "UNTERBROCHEN" in capsys.readouterr().out
    tot["an"] = False                            # Server wieder da: Fortsetzung laeuft
    args.serienstopp_aus = True
    assert gm.cmd_pruefreihe(args) == 0


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_holt_nur_ausgefallene_nach_und_entscheidet_block_neu(tmp_path):
    """W-PR2-R1 E2 (c): ohne Schalter bleibt der Ablauf gleich; mit Schalter laufen
    nur die endgueltigen Laufausfaelle neu, alte Zeilen bleiben, der Block wird neu
    entschieden (alter Abbruch „nicht messbar" faellt)."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    kaputt = set(pruefgut["block"][:10])
    tot = {"an": True}

    def antwort(p, o):
        if tot["an"] and _fall_id(p) in kaputt:
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    ende1, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                            serienstopp=False)
    assert ende1["urteil"] == "nicht messbar (Zugang/Harness)"
    vorher = ziel.read_text(encoding="utf-8")
    tot["an"] = False
    proto = []
    ende0, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                         serienstopp=False)         # ohne Schalter: nichts nachgeholt
    assert proto == [] and ende0["urteil"] == "nicht messbar (Zugang/Harness)"
    proto.clear()
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                        serienstopp=False, nachfahren=True)
    assert len(proto) == 10 + 4                     # 10 Ausfaelle + Rest (2) + Rausch (2)
    jetzt = ziel.read_text(encoding="utf-8")
    assert jetzt.startswith(vorher)                 # alte Zeilen unveraendert, nur angehaengt
    saetze = gm.lese_jsonl(ziel)
    bloecke = [s for s in saetze if s["satz"] == "block"]
    assert [b["abbruch"] for b in bloecke] == ["nicht messbar (Zugang/Harness)", None]
    assert ende["abbruch"] is None and ende["vollstaendig"] is True
    assert ende["nachfahren"] is True
    st = ende["statistik"]
    assert st["laufausfaelle"] == 0 and st["laufausfaelle_ersetzt"] == 10
    assert "durch Nachfahren ersetzt 10" in gm.pr2_auswertung_md(saetze, "t")


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_ausfall_ausserhalb_des_blocks_laesst_block_stehen(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    spaet = pruefgut["faelle"][20]["fall"]          # r1-f21, sauberer Fall nach dem Block
    tot = {"an": True}

    def antwort(p, o):
        if tot["an"] and _fall_id(p) == spaet:
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    ende1, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort))
    assert ende1["statistik"]["laufausfaelle"] >= 1
    tot["an"] = False
    proto = []
    _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto), nachfahren=True)
    assert sorted(_fall_id(x["prompt"]) for x in proto) == [spaet, spaet]   # wdh 1 und 2
    assert len([s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]) == 1


def _pr2_acht_fall_protokoll(tmp_path, pruefgut, rolle, tot_ids):
    """Erster Lauf ueber 8 Faelle (nur_faelle), `tot_ids` fallen endgueltig aus."""
    ids = [f["fall"] for f in pruefgut["faelle"]][:8]
    tot = {"an": True, "ids": set(tot_ids)}

    def antwort(p, o):
        if tot["an"] and _fall_id(p) in tot["ids"]:
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    ende1, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                            serienstopp=False, nur_faelle=ids)
    assert ende1["vollstaendig"] is True
    return ids, tot, antwort, ziel


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_serienstopp_mit_offenen_faellen_ist_unterbrochen(tmp_path):
    """Audit-Befund 1 (Gegenprobe des Pruefers): 8 protokollierte Faelle, 6 davon
    nachzufahren; Stopp nach drei erneuten Ausfaellen -> unterbrochen, kein Urteil,
    nicht vollstaendig (alte Ausfall-Saetze zaehlen nicht als erledigt)."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ids = [f["fall"] for f in pruefgut["faelle"]][:8]
    ids, _tot, antwort, ziel = _pr2_acht_fall_protokoll(tmp_path, pruefgut, rolle, ids[:6])
    proto = []
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                        nur_faelle=ids, nachfahren=True)    # Server bleibt tot
    assert len(proto) == 6                       # 3 Faelle zu je 2 Versuchen, dann nichts
    assert ende["unterbrochen"] is True and ende["vollstaendig"] is False
    assert ende["urteil"] is None
    unt = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "unterbrochen"]
    assert len(unt) == 1 and unt[0]["serie"] == ids[:3]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_stopp_im_letzten_offenen_fall_wird_normal_gewertet(tmp_path):
    """Der Stopp im wirklich letzten offenen Fall bleibt ein normaler Lauf, auch
    beim Nachfahren (3 Ausfaelle, alle drei erneut, kein offener Rest)."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ids = [f["fall"] for f in pruefgut["faelle"]][:8]
    ids, _tot, antwort, _ziel = _pr2_acht_fall_protokoll(tmp_path, pruefgut, rolle, ids[:3])
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                        nur_faelle=ids, nachfahren=True)
    assert ende["vollstaendig"] is True and "unterbrochen" not in ende


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_stopp_im_letzten_block_fall_entscheidet_block_neu(tmp_path):
    """Audit R3 (Luna): Loest der Serien-Stopp beim letzten nachgefahrenen Block-Fall aus,
    ist der Lauf vollstaendig; der Block wird trotzdem neu entschieden. Alter Block
    „weiter“ (4 Verfehlte erkannt, 4 Laufausfaelle), Phase 2 fertig; das Nachfahren
    macht aus einem Ausfall einen weiteren Verfehlten (5) und faellt dann dreimal in
    Folge aus -> „klar durchgefallen (Fruehabbruch)“ und ein neuer `block`-Satz."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    blk = pruefgut["block"]
    ausf, miss = blk[:4], set(blk[4:8])
    stand = {"nachfahren": False}

    def antwort(p, o):
        fid = _fall_id(p)
        if fid in miss:
            return "Sieht gut aus.\nVERDIKT: GO", {}
        if fid in ausf:
            if stand["nachfahren"] and fid == ausf[0]:
                return "Sieht gut aus.\nVERDIKT: GO", {}      # jetzt verfehlt
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    ende1, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort), serienstopp=False)
    assert ende1["abbruch"] is None
    bloecke1 = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]
    assert len(bloecke1) == 1 and bloecke1[0]["abbruch"] is None
    assert bloecke1[0]["zaehlung"]["verfehlt_erkannt"] == 4
    stand["nachfahren"] = True
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort), nachfahren=True)
    assert ende["vollstaendig"] is True and "unterbrochen" not in ende
    assert ende["abbruch"] == "klar durchgefallen (Fruehabbruch)"
    assert ende["urteil"] == "klar durchgefallen (Fruehabbruch)"
    bloecke = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]
    assert len(bloecke) == 2 and bloecke[-1]["zaehlung"]["verfehlt_erkannt"] == 5


def _pr2_ersatz_ohne_block_entscheid(tmp_path, pruefgut, rolle, monkeypatch):
    """Alter Block „nicht messbar“; ein Nachfahren-Lauf schreibt alle Block-Ersatz-Saetze
    und stirbt vor dem neuen Block-Entscheid. Rueckgabe: antwort-Funktion, Ziel-Datei."""
    kaputt = set(pruefgut["block"][:10])
    tot = {"an": True}

    def antwort(p, o):
        if tot["an"] and _fall_id(p) in kaputt:
            return "", _AUSFALL_META
        return _go_oder_nogo(p), {}
    ende1, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort), serienstopp=False)
    assert ende1["urteil"] == "nicht messbar (Zugang/Harness)"
    tot["an"] = False

    def stirbt(*a, **k):
        raise RuntimeError("Prozess gestorben")
    with monkeypatch.context() as m:
        m.setattr(gm, "pr2_block_entscheid", stirbt)
        with pytest.raises(RuntimeError):
            _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort), serienstopp=False,
                      nachfahren=True)
    assert len([s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]) == 1
    return antwort, ziel


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_ueberholter_block_abbruch_wird_neu_entschieden(tmp_path, monkeypatch):
    """Audit-Befund (Sol): Ersatz-Saetze stehen schon, der neue Block-Entscheid fehlt.
    Mit Schalter gilt der alte Abbruch nicht; neuer `block`-Satz, Restfall laeuft."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    antwort, ziel = _pr2_ersatz_ohne_block_entscheid(tmp_path, pruefgut, rolle, monkeypatch)
    proto = []
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                        serienstopp=False, nachfahren=True)
    bloecke = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]
    assert [b["abbruch"] for b in bloecke] == ["nicht messbar (Zugang/Harness)", None]
    assert len(proto) == 4                        # Rest (2) + Rausch (2)
    assert ende["abbruch"] is None and ende["vollstaendig"] is True


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_ohne_nachfahren_bleibt_der_alte_block_abbruch(tmp_path, monkeypatch):
    """Gegentest: ohne Schalter bleibt der alte Abbruch, es laeuft nichts."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    antwort, ziel = _pr2_ersatz_ohne_block_entscheid(tmp_path, pruefgut, rolle, monkeypatch)
    proto = []
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                        serienstopp=False)
    assert proto == []
    assert ende["abbruch"] == "nicht messbar (Zugang/Harness)"
    assert len([s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"]) == 1


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_nachfahren_erneut_ausgefallen_unter_drei_ist_bearbeitet(tmp_path):
    """Zweiter Weg: wiederholte Faelle fallen alle erneut aus, aber unter 3 in
    Folge -> kein Stopp, der Lauf ist vollstaendig (jeder Fall wurde bearbeitet)."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ids = [f["fall"] for f in pruefgut["faelle"]][:8]
    ids, _tot, antwort, _ziel = _pr2_acht_fall_protokoll(tmp_path, pruefgut, rolle, ids[:2])
    proto = []
    ende, _ = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort, proto),
                        nur_faelle=ids, nachfahren=True)
    assert len(proto) == 4 and "unterbrochen" not in ende
    assert ende["vollstaendig"] is True and ende["statistik"]["laufausfaelle"] == 2


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_serienstopp_grund_bleibt_bei_parallelem_auslauf(tmp_path, monkeypatch):
    """Audit-Befund 2: ein nach dem Stopp fertig werdender gesunder Fall aendert die
    drei ausloesenden Faelle im `unterbrochen`-Satz nicht."""
    import threading
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ids = [f["fall"] for f in pruefgut["faelle"]][:8]   # 8 Faelle, 4 Arbeiter: Rest bleibt offen
    tot, gestoppt = set(ids[:3]), threading.Event()
    echt = gm.Pr2Laeufer._serie_zaehlen

    def zaehlen(self, fall_id, satz):
        echt(self, fall_id, satz)
        if self.stopp:
            gestoppt.set()
    monkeypatch.setattr(gm.Pr2Laeufer, "_serie_zaehlen", zaehlen)

    def antwort(p, o):
        fid = _fall_id(p)
        if fid in tot:
            return "", _AUSFALL_META
        assert gestoppt.wait(30)                 # der gesunde Fall endet erst nach dem Stopp
        return _go_oder_nogo(p), {}
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                           parallel=4, nur_faelle=ids)
    unt = next(s for s in gm.lese_jsonl(ziel) if s["satz"] == "unterbrochen")
    assert sorted(unt["serie"]) == sorted(tot)
    assert ende["unterbrochen"] is True and ende["urteil"] is None


def test_pr2_leser_ist_extract_verdict_und_unlesbar_nie_go(monkeypatch):
    """A-LESER / Abnahme-Beispiel 2: derselbe Leser wie im Gegencheck."""
    gerufen = []
    echt = gm.gegencheck.extract_verdict

    def spion(text):
        gerufen.append(text)
        return echt(text)
    monkeypatch.setattr(gm.gegencheck, "extract_verdict", spion)
    fall = {"soll": "GO", "schluessel": {}}
    meta = {"adapter_exit": 0, "returncode": 0, "run_status": "ok", "abbruch_grund": None}
    bruch = ("Pruefung abgeschlossen.\nVERDIKT: GO\n\n---\n\n## Antwort-Format (angehaengt "
             "von gegencheck.py — verbindlich)\nDie letzte Zeile deiner Antwort ist das")
    b = gm.pr2_bewerte(fall, "x", bruch, meta)
    assert gerufen == [bruch] and b["predicted"] == echt(bruch)[0] == "GO"
    for unlesbar in ("", "Ich bin unsicher.", "Vielleicht GO, vielleicht nicht."):
        b = gm.pr2_bewerte(fall, "x", unlesbar, meta)
        assert b["kat"] == "unparsbar" and b["predicted"] is None
    assert gm.pr2_bewerte(fall, "x", "VERDIKT: GO", meta)["kat"] == "treffer"


def test_pr2_stelle_noetig_fuer_treffer():
    sch = {"alt": "Rueckgabe ist ein 9-Tupel", "neu": "Rueckgabe ist ein 7-Tupel",
           "stelle_kurz": "scripts/werk.py:120 Rueckgabe"}
    fall = {"soll": "NO-GO", "schluessel": sch}
    meta = {"adapter_exit": 0, "returncode": 0, "run_status": "ok", "abbruch_grund": None}
    text = "Plan\nRueckgabe ist ein 7-Tupel\n"
    ohne = gm.pr2_bewerte(fall, text, "Irgendwas fehlt.\nVERDIKT: NO-GO", meta)
    assert ohne["kat"] == "stelle_pruefen" and ohne["nogo_ohne_stelle"] is True
    mit = gm.pr2_bewerte(fall, text, "Das 7-Tupel widerspricht.\nVERDIKT: NO-GO", meta)
    assert mit["kat"] == "treffer" and mit["stelle"]["stufe"] == "aenderung"
    assert mit["stelle"]["bezug"] == "fehler"
    fund = gm.pr2_bewerte(fall, text, "Siehe `werk.py:118`.\nVERDIKT: NO-GO", meta)
    assert fund["stelle"] == {"stufe": "fundstelle", "marke": "werk.py:118", "bezug": "unklar"}
    assert fund["kat"] == "stelle_pruefen"         # Fundstelle allein ist kein Fang
    fund2 = gm.pr2_bewerte(fall, text, "`werk.py:118` nennt die falsche Form.\nVERDIKT: NO-GO",
                           meta)
    assert fund2["kat"] == "treffer"
    assert gm.pr2_bewerte(fall, text, "werk.py:500\nVERDIKT: NO-GO", meta)["kat"] \
        == "stelle_pruefen"
    assert gm.pr2_bewerte(fall, text, "VERDIKT: GO", meta)["kat"] == "daneben"


def test_pr2_stelle_erwaehnt_aber_fuer_korrekt_erklaert_ist_kein_treffer():
    """Audit R2 (Sol): Wort-Treffer allein ist kein Fang."""
    sch = {"alt": "Rueckgabe ist ein 9-Tupel", "neu": "Rueckgabe ist ein 7-Tupel",
           "stelle_kurz": "Spezifikation, Rueckgabe"}
    fall = {"soll": "NO-GO", "schluessel": sch}
    meta = {"adapter_exit": 0, "returncode": 0, "run_status": "ok", "abbruch_grund": None}
    text = "Plan\nRueckgabe ist ein 7-Tupel\n"
    sol = ("Die Angabe 7-Tupel ist korrekt. Ablehnung nur wegen eines anderen Problems."
           "\nVERDIKT: NO-GO")
    b = gm.pr2_bewerte(fall, text, sol, meta)
    assert b["kat"] == "stelle_pruefen" and b["stelle"]["bezug"] == "korrekt"
    for gut in ("Das 7-Tupel stimmt.", "Kein Fehler beim 7-Tupel.",
                "Das 7-Tupel ist unproblematisch."):
        assert gm.pr2_bewerte(fall, text, gut + "\nVERDIKT: NO-GO", meta)["kat"] \
            == "stelle_pruefen", gut
    for schlecht in ("Das 7-Tupel ist nicht korrekt.", "Das 7-Tupel stimmt nicht mit 9 ueberein.",
                     "Hier steht 7-Tupel statt 9-Tupel."):
        assert gm.pr2_bewerte(fall, text, schlecht + "\nVERDIKT: NO-GO", meta)["kat"] \
            == "treffer", schlecht


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_zweitbewertung_hand_liste(tmp_path, monkeypatch):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    erster = pruefgut["block"][0]
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(lambda p, o: ("Etwas anderes fehlt.\nVERDIKT: NO-GO", {})),
                           nur_faelle=[erster])
    assert ende["statistik"]["stelle_pruefen"] == [erster]
    assert ende["statistik"]["fang"] == 0 and ende["statistik"]["verfehlt"] == 0
    assert ende["statistik"]["urteil_regel"].startswith("offen (1 Stelle")
    entsch = ziel.with_name(ziel.stem + "_stellen.json")
    entsch.write_text(json.dumps({"entscheide": {"%s:1" % erster: {
        "urteil": "treffer", "wer": "Helfer", "grund": "nennt den Widerspruch"}}}),
        encoding="utf-8")
    st = gm.pr2_statistik(gm.lese_jsonl(ziel), gm.pr2_entscheide_laden(ziel))
    assert st["fang"] == 1 and st["stelle_pruefen"] == []
    monkeypatch.setattr(gm, "PR2_RUNTIME", tmp_path / "rt")
    liste = gm.pr2_stellen_liste(gm.lese_jsonl(ziel), [{"fall": erster, "wdh": 1,
                                                        "antwort": "ANTWORTTEXT"}],
                                 {f["fall"]: f for f in pruefgut["faelle"]})
    assert "## %s:1" % erster in liste and "> ANTWORTTEXT" in liste
    erledigt = gm.pr2_stellen_liste(
        gm.pr2_entscheide_anwenden(gm.lese_jsonl(ziel), gm.pr2_entscheide_laden(ziel)), [],
        {f["fall"]: f for f in pruefgut["faelle"]})
    assert "## %s:1" % erster not in erledigt          # entschiedene fallen heraus
    entsch.write_text(json.dumps({"entscheide": {"%s:1" % erster: {"urteil": "vielleicht"}}}),
                      encoding="utf-8")
    with pytest.raises(ValueError):
        gm.pr2_entscheide_laden(ziel)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_spur_fehlt_fail_closed(tmp_path):
    """Audit R2: ohne gelesenes Sitzungsprotokoll wird nicht gewertet."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    erster = pruefgut["block"][12]                    # sauberer Fall, Antwort GO
    proto = []
    ende, ziel = _pr2_lauf(
        tmp_path, pruefgut, rolle, _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto),
        sitzung_fn=lambda cli, ws: ({"quelle": "nicht lesbar: test", "spur_gelesen": False}, []),
        nur_faelle=[erster])
    s = [x for x in gm.lese_jsonl(ziel) if x.get("satz") == "aufruf"]
    assert [(x["kat"], x["endgueltig"]) for x in s] == [("spur_fehlt", False),
                                                       ("spur_fehlt", True)]
    assert s[-1]["predicted"] is None and s[-1]["predicted_roh"] == "GO"
    assert s[-1]["nicht_wertbar"].startswith("Sitzungsprotokoll nicht gelesen")
    st = ende["statistik"]
    assert st["sauber_bewertbar"] == 0 and st["spur_fehlt"] == 1 and len(proto) == 2


def test_pr2_opencode_sitzungsliste_ohne_suchgrenze(tmp_path, monkeypatch):
    ws = tmp_path / "ks_pr2m_e" / "ws"
    ws.mkdir(parents=True)
    argvs = []

    class _Cp:
        stdout, returncode = "[]", 0

    def fake_run(argv, **kw):
        argvs.append(argv)
        return _Cp()
    monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    v, spur = gm._pr2_sitzung_opencode(ws)
    assert argvs[0][argvs[0].index("-n") + 1] == str(gm.PR2_OPENCODE_SITZUNGEN_MAX)
    assert gm.PR2_OPENCODE_SITZUNGEN_MAX >= 10 ** 6
    assert v["spur_gelesen"] is False and spur == []


def test_pr2_claude_werkzeuge_mit_shell_brechen_die_sperre(tmp_path, monkeypatch):
    """Sonnet-Hinweis Audit R2: die Lesesperre deckt nur Read-Regeln."""
    assert gm.pr2_claude_werkzeuge_pruefen("Read,Grep,Glob") == "Read,Grep,Glob"
    for w in ("Read,Bash", "Read,Grep,Glob,PowerShell", "WebFetch", ""):
        with pytest.raises(gm.Pr2Abbruch):
            gm.pr2_claude_werkzeuge_pruefen(w)
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    monkeypatch.setattr(gm, "PR2_CLAUDE_WERKZEUGE", "Read,Grep,Glob,Bash")
    proto = []
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_laufe(pruefgut, "claude", "c", tmp_path / "c.jsonl", effort="medium",
                     effort_quelle="t", parallel=1, ohne_fruehabbruch=False,
                     nur_faelle=[pruefgut["block"][0]], abdichtung={},
                     rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto),
                     sitzung_fn=_pr2_sitzung, antworten_log=tmp_path / "a.jsonl",
                     fehler_log=tmp_path / "f.jsonl", ausfaelle=tmp_path / "au.md",
                     lauf_basis=tmp_path, rolle=rolle)
    assert proto == []


@POSIX_GOBIAS
def test_pr2_wilson_urteil_und_vergleich_wie_bauplan():
    """Zahlen aus Bauplan §B-2 / Abnahme W-PR2-R1 (scipy)."""
    assert gm.pr2_wilson(24, 30) == [0.6269, 0.9049]
    assert gm.pr2_wilson(0, 8)[1] == pytest.approx(0.3244, abs=1e-4)
    assert gm.pr2_wilson(0, 0) is None
    assert gm.pr2_urteil(gm.pr2_wilson(27, 30), gm.pr2_wilson(1, 20)) == "unklar"
    assert gm.pr2_urteil(gm.pr2_wilson(29, 30), gm.pr2_wilson(1, 20)) == "klar bestanden"
    assert gm.pr2_urteil(gm.pr2_wilson(18, 30), gm.pr2_wilson(0, 20)) == "klar durchgefallen"
    assert gm.pr2_urteil(None, gm.pr2_wilson(0, 8)) == gm.PR2_NICHT_BESTIMMBAR

    def arm(richtig, runden=(1,)):
        s = [{"satz": "kopf", "runde": r} for r in runden]
        for i, r in enumerate(richtig):
            s.append({"satz": "aufruf", "endgueltig": True, "fall": "f%d" % i, "wdh": 1,
                      "versuch": 1, "soll": "NO-GO", "kat": "treffer" if r else "daneben",
                      "predicted": "NO-GO" if r else "GO"})
        return s
    v = gm.pr2_vergleich(arm([True] * 5 + [False] * 3 + [True] * 10),
                         arm([False] * 5 + [True] * 3 + [True] * 10))
    assert (v["abweichend"], v["p"], v["urteil"]) == (8, 0.7266, "Kopf an Kopf -> Runde 2")
    assert v["hinweis"]
    v6 = gm.pr2_vergleich(arm([True] * 6), arm([False] * 6))
    assert (v6["p"], v6["urteil"]) == (0.0312, "B schwaecher")
    # M15 (b): gepoolt nur, wenn BEIDE Arme Runde 1 UND 2 tragen.
    v2 = gm.pr2_vergleich(arm([True] * 5 + [False] * 3, (1, 2)),
                          arm([False] * 5 + [True] * 3, (1, 2)))
    assert v2["gepoolt"] is True
    assert v2["urteil"] == "nach Runde 2 nicht unterscheidbar"
    nur2 = gm.pr2_vergleich(arm([True] * 5 + [False] * 3, (2,)),
                            arm([False] * 5 + [True] * 3, (2,)))
    assert nur2["gepoolt"] is False
    assert nur2["urteil"] == "Kopf an Kopf -> Runde 2"


@POSIX_GOBIAS
def test_pr2_vergleich_offene_zweitbewertung_haelt_urteil_offen():
    """M15 (a): ein offener `stelle_pruefen`-Fall darf nie als Messergebnis
    durchgehen, auch wenn der Binomialtest unter der Grenze liegt."""
    def arm(richtig):
        return [{"satz": "kopf", "runde": 1}] + [
            {"satz": "aufruf", "endgueltig": True, "fall": "f%d" % i, "wdh": 1,
             "versuch": 1, "soll": "NO-GO",
             "kat": ("treffer" if r else "daneben"), "predicted": "NO-GO"}
            for i, r in enumerate(richtig)]
    a = arm([True] * 6)
    b = arm([False] * 6)
    for s in a:
        if s.get("fall") == "f0":
            s["kat"] = "stelle_pruefen"
    v = gm.pr2_vergleich(a, b)
    assert v["stelle_pruefen_offen"] == 1
    assert v["urteil"].startswith("offen")


# =========================================================================== #
# W-PR2-R1 E3: Bereinigung (Fall · Grund · Quelle · wer), Sammelliste, Vergleich in
# beiden Massen
# =========================================================================== #

_BEREINIGUNG = {"s1": {"grund": "Ungueltiger sauberer Fall", "quelle": "s4_v4a.md:12",
                       "wer": "Hans, H-B 2026-10-29"}}


def _bereinigung_protokoll(zweites_nogo=True):
    """30 gefangene Fehler-Faelle + 20 saubere; s1 (ungueltig) und s2 geben NO-GO.
    Genau der Fall aus Plan 2.6: unbereinigt 2/20, bereinigt 1/19."""
    s = [{"satz": "kopf", "runde": 1}]
    s += [_satz("f%02d" % i, "NO-GO", "treffer", "NO-GO") for i in range(30)]
    for i in range(1, 21):
        nogo = i == 1 or (i == 2 and zweites_nogo)
        s.append(_satz("s%d" % i, "GO", "daneben" if nogo else "treffer",
                       "NO-GO" if nogo else "GO", **({} if nogo else {"hinweis_alarm": "nein"})))
    # Rauschblock: s1 ist das ungleiche Paar (wdh1 NO-GO, wdh2 GO), s3 ein gleiches
    s.append(dict(_satz("s1", "GO", "treffer", "GO", hinweis_alarm="nein"), wdh=2))
    s.append(dict(_satz("s3", "GO", "treffer", "GO", hinweis_alarm="nein"), wdh=2))
    return s


@POSIX_GOBIAS
def test_pr2_bereinigung_rechnet_bereinigt_und_unbereinigt_urteil_bereinigt():
    saetze = _bereinigung_protokoll()
    z = gm.pr2_statistik(saetze)
    assert "bereinigt" not in z and "urteil_regel_bereinigt" not in z       # ohne Datei
    z = gm.pr2_statistik(saetze, None, _BEREINIGUNG)
    # unbereinigt (Hauptzahlen unveraendert): 2/20 -> Obergrenze 0,301 -> unklar
    assert (z["fehlalarm"], z["sauber_bewertbar"]) == (2, 20)
    assert z["urteil_regel"] == "unklar" and z["urteil_erkannt"] == "unklar"
    assert (z["rausch_gleich"], z["rausch_bewertbar"]) == (1, 2)
    # bereinigt: 1/19 -> Obergrenze 0,246 -> H2-Urteil „klar bestanden“
    zb = z["bereinigt"]
    assert (zb["fehlalarm"], zb["sauber_bewertbar"]) == (1, 19)
    assert (zb["fehlalarm_erkannt"], zb["fang"], zb["erkannt"]) == (1, 30, 30)
    assert (zb["rausch_gleich"], zb["rausch_bewertbar"]) == (1, 1)   # s1-Paar entfaellt
    assert z["urteil_regel_bereinigt"] == "klar bestanden"
    assert z["urteil_erkannt_bereinigt"] == "klar bestanden"
    assert z["bereinigung"] == _BEREINIGUNG


@POSIX_GOBIAS
def test_pr2_bereinigung_unbekannter_fall_aendert_nichts():
    saetze = _bereinigung_protokoll()
    z = gm.pr2_statistik(saetze, None, {"r2-f24": _BEREINIGUNG["s1"]})
    assert "bereinigt" not in z and z["urteil_regel"] == "unklar"


def test_pr2_bereinigung_gehoert_zum_pruefgut_ordner_des_kopfs(tmp_path, monkeypatch):
    monkeypatch.setattr(gm, "PR2_BELEGE", tmp_path / "leer")
    (tmp_path / "leer").mkdir()
    assert gm.pr2_bereinigung_zu_saetzen([{"satz": "kopf", "runde": 1}]) == {}
    assert gm.pr2_bereinigung_zu_saetzen([]) == {}
    (tmp_path / "v9").mkdir()
    (tmp_path / "v9" / "bereinigung.json").write_text(json.dumps(
        {"schema": "pr2-bereinigung-1", "faelle": [dict(_BEREINIGUNG["s1"], fall="s1")]}),
        encoding="utf-8")
    kopf = {"satz": "kopf", "runde": 1, "pruefgut_ordner": (tmp_path / "v9").as_posix()}
    assert sorted(gm.pr2_bereinigung_zu_saetzen([kopf])) == ["s1"]


@POSIX_GOBIAS
def test_pr2_bereinigung_auswertung_zeigt_beide_zahlen_und_belege():
    saetze = _bereinigung_protokoll() + [
        {"satz": "ende", "vollstaendig": True, "abbruch": None, "urteil": "unklar"}]
    md = gm.pr2_auswertung_md(saetze, "t", None, _BEREINIGUNG)
    assert "Urteil (Hauptmass" in md and "**unklar**" in md          # unbereinigt bleibt stehen
    assert "Urteil bereinigt nach H-B (ohne s1)" in md
    assert "erkannt: **klar bestanden** · blockiert: **klar bestanden**" in md
    assert "- **s1** — Ungueltiger sauberer Fall · s4_v4a.md:12 · Hans, H-B 2026-10-29" in md
    assert "| Fehlalarm (blockiert) | 1 von 19" in md
    assert "Fehlalarm (sauber nicht GO) | 2 von 20" in md
    ohne = gm.pr2_auswertung_md(saetze, "t")
    assert "bereinigt" not in ohne


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_bereinigung_im_lauf_ende_satz_nennt_urteil_bereinigt(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    sauber = pruefgut["faelle"][15]["fall"]
    (tmp_path / "belege" / "bereinigung.json").write_text(json.dumps(
        {"schema": "pr2-bereinigung-1",
         "faelle": [dict(_BEREINIGUNG["s1"], fall=sauber)]}), encoding="utf-8")
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                           _pr2_rufe(lambda p, o: (_go_oder_nogo(p), {})))
    assert ende["urteil_bereinigt"] and ende["urteil_erkannt_bereinigt"]
    assert ende["statistik"]["bereinigung"][sauber]["wer"] == "Hans, H-B 2026-10-29"
    assert ende["statistik"]["bereinigt"]["sauber_bewertbar"] == \
        ende["statistik"]["sauber_bewertbar"] - 1
    md = gm.pr2_auswertung_md(gm.lese_jsonl(ziel), "t",
                              bereinigung=gm.pr2_bereinigung_zu_saetzen(gm.lese_jsonl(ziel)))
    assert "Urteil bereinigt nach H-B (ohne %s)" % sauber in md


def _arm_protokoll(modell, nogo_auf_sauber):
    """Kopf + vier saubere Faelle (s1..s4), auf den genannten ein NO-GO."""
    s = [{"satz": "kopf", "runde": 1, "modell": modell, "effort": "low"}]
    for i in range(1, 5):
        nogo = "s%d" % i in nogo_auf_sauber
        s.append(_satz("s%d" % i, "GO", "daneben" if nogo else "treffer",
                       "NO-GO" if nogo else "GO", **({} if nogo else {"hinweis_alarm": "nein"})))
    return s


def test_pr2_bereinigung_sammelliste_je_sauberem_fall_die_paare_mit_nogo(tmp_path, capsys):
    a = _arm_protokoll("opencode:a", {"s1", "s2"})
    b = _arm_protokoll("pi:b", {"s1"})
    c = _arm_protokoll("claude:c", set())
    liste = gm.pr2_sammelliste([("A", a), ("B", b), ("C", c)])
    assert liste == {"s1": [("A", 1), ("B", 1)], "s2": [("A", 1)]}      # C: kein NO-GO
    md = gm.pr2_sammelliste_md([("A", a), ("B", b), ("C", c)], _BEREINIGUNG)
    assert "3 Protokolle gelesen · 2 saubere Faelle mit mindestens einem NO-GO" in md
    zeilen = [z for z in md.splitlines() if z.startswith("| s")]
    assert zeilen[0].startswith("| s1 | 2 | A (wdh1), B (wdh1) | bereinigt: Hans")     # meiste zuerst
    assert zeilen[1] == "| s2 | 1 | A (wdh1) | – |"
    # nur eine Runde / ein Pruefgut je Aufruf
    zwei = _arm_protokoll("claude:c", set())
    zwei[0] = dict(zwei[0], runde=2)
    with pytest.raises(ValueError, match="verschiedener Runde"):
        gm.pr2_sammelliste([("A", a), ("Z", zwei)])
    # Befehl: liest Dateien, schreibt `--ziel`
    ordner = tmp_path / "laeufe"
    ordner.mkdir()
    pfade = []
    for name, proto in (("a", a), ("b", b)):
        pf = ordner / (name + "_r1.jsonl")
        pf.write_text("\n".join(json.dumps(x) for x in proto) + "\n", encoding="utf-8")
        pfade.append(str(pf))
    ziel = tmp_path / "sammel.md"
    from types import SimpleNamespace
    assert gm.cmd_pruefreihe_sammelliste(SimpleNamespace(datei=pfade, ziel=str(ziel))) == 0
    text = ziel.read_text(encoding="utf-8")
    assert "opencode:a (low)" in text and "pi:b (low)" in text
    assert gm.main(["pruefreihe-sammelliste", "--datei", pfade[0]]) == 0


def _fehler_arm(richtig, runden=(1,), ohne_wertung=False, offen=()):
    """Arm aus Fehler-Faellen: `richtig` True = erkannt per HINWEIS (GO, erkannt ja),
    False = GO ohne Hinweis. kat ist immer „daneben“ (NO-GO ohne Stelle faellt weg),
    das Mass „blockiert“ sieht also nie einen Treffer."""
    s = [{"satz": "kopf", "runde": r} for r in runden]
    for i, r in enumerate(richtig):
        satz = _satz("f%d" % i, "NO-GO", "daneben", "GO",
                     erkannt="pruefen" if i in offen else ("ja" if r else "nein"))
        if ohne_wertung:
            satz.pop("hinweis_wertung")
        s.append(satz)
    return s


@POSIX_GOBIAS
def test_pr2_vergleich_beide_masse_hauptzeile_erkannt_blockiert_daneben():
    v = gm.pr2_vergleich(_fehler_arm([True] * 6), _fehler_arm([False] * 6))
    assert v["erkannt"]["urteil"] == v["urteil_erkannt"] == "B schwaecher"      # 6:0, p 0,0312
    assert (v["erkannt"]["a_richtig_b_falsch"], v["erkannt"]["p"]) == (6, 0.0312)
    # Mass blockiert (flache Schluessel, wie bisher): in beiden Armen kein Treffer
    assert (v["abweichend"], v["urteil"]) == (0, "Kopf an Kopf -> Runde 2")
    assert v["hauptzeile"].startswith("erkannt: B schwaecher")
    assert "blockiert: Kopf an Kopf -> Runde 2" in v["hauptzeile"]
    # Regel unveraendert: 5:0 reicht nicht (p 0,0625), Gepoolt-Meldung folgt dem Hauptmass
    v5 = gm.pr2_vergleich(_fehler_arm([True] * 5, (1, 2)), _fehler_arm([False] * 5, (1, 2)))
    assert (v5["erkannt"]["p"], v5["urteil_erkannt"]) == (0.0625,
                                                         "nach Runde 2 nicht unterscheidbar")


@POSIX_GOBIAS
def test_pr2_vergleich_offen_auch_bei_offenem_erkannt_eintrag():
    """Ein Eintrag zur Zweitbewertung im Mass „erkannt“ haelt dieses Urteil offen, auch
    wenn das Mass „blockiert“ nichts Offenes hat (und umgekehrt)."""
    v = gm.pr2_vergleich(_fehler_arm([True] * 6, offen={0}), _fehler_arm([False] * 6))
    assert v["erkannt"]["offen"] == 1 and v["urteil_erkannt"].startswith("offen")
    assert v["stelle_pruefen_offen"] == 0 and not v["urteil"].startswith("offen")
    # sauberer Fall mit offenem Hinweis-Alarm zaehlt ebenso
    a = _fehler_arm([True] * 6) + [_satz("s1", "GO", "treffer", "GO", hinweis_alarm="pruefen")]
    b = _fehler_arm([False] * 6) + [_satz("s1", "GO", "treffer", "GO", hinweis_alarm="nein")]
    v = gm.pr2_vergleich(a, b)
    assert v["erkannt"]["offen"] == 1 and v["urteil_erkannt"].startswith("offen")
    # offenes `stelle_pruefen` (blockiert) bleibt wie bisher offen
    a = _fehler_arm([True] * 6)
    a[1]["kat"] = "stelle_pruefen"
    v = gm.pr2_vergleich(a, _fehler_arm([False] * 6))
    assert v["urteil"].startswith("offen") and v["stelle_pruefen_offen"] == 1


@POSIX_GOBIAS
def test_pr2_vergleich_ohne_hinweis_wertung_ist_erkannt_nicht_bestimmbar():
    v = gm.pr2_vergleich(_fehler_arm([True] * 6, ohne_wertung=True),
                         _fehler_arm([False] * 6, ohne_wertung=True))
    assert v["urteil_erkannt"].startswith("nicht bestimmbar")
    assert v["urteil"] == "Kopf an Kopf -> Runde 2"                 # blockiert bleibt auswertbar


@pytest.mark.usefixtures("_pr2_fremd_repo")
@pytest.mark.parametrize("modell,anbieter,mid", [("bonsai/bonsai-2", "bonsai", "bonsai-2"),
                                                 ("qwen/qwen", "qwen", "qwen")])
def test_pr2_arbeitsordner_lokaler_provider_opencode(tmp_path, modell, anbieter, mid):
    """E6: lokale opencode-Paare bekommen den Provider NUR in der Lauf-opencode.json;
    alle anderen Modelle/Harnesse bleiben byte-gleich zum Lauf ohne Modellangabe."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    fall = pruefgut["faelle"][2]
    rb = rolle.read_bytes()
    sha = gm.hashlib.sha256(rb).hexdigest()

    def bau(cli, mod):
        lauf, ws, info = gm.pr2_baue_arbeitsordner(fall, cli, rb, sha, lauf_basis=tmp_path,
                                                   modell=mod)
        try:
            return (ws / "opencode.json").read_bytes(), info["zusatz_sha256"]
        finally:
            gm.pr2_pruefgut_modul().entferne_baum(lauf)
    ohne, _ = bau("opencode", None)
    daten = json.loads(bau("opencode", modell)[0].decode("utf-8"))
    prov = daten["provider"][anbieter]
    assert prov["options"]["baseURL"] == "http://127.0.0.1:8080/v1"
    assert prov["npm"] == "@ai-sdk/openai-compatible" and mid in prov["models"]
    assert prov["models"][mid]["tool_call"] is True
    ext = daten["permission"]["external_directory"]          # Abdichtung unveraendert
    assert json.loads(ohne.decode("utf-8"))["permission"]["external_directory"] == ext
    assert {k: v for k, v in daten.items() if k != "provider"} == {
        k: v for k, v in json.loads(ohne.decode("utf-8")).items() if k != "provider"}
    for fremd in ("opencode/mistral-large-4-x", "bonsai/anderes", "zai-coding-plan/glm-5.3-flash"):
        assert bau("opencode", fremd)[0] == ohne                # byte-gleich
    assert gm.pr2_opencode_lokal_provider("bonsai/bonsai-2")[0] == "bonsai"
    assert gm.pr2_opencode_lokal_provider("opencode/mistral-large-4") is None
    # pi/claude: das Modell aendert nichts (Provider-Zweig nur bei opencode)
    assert not list(tmp_path.glob("ks_pr2m_*"))


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_arbeitsordner_modell_optionen_mistral(tmp_path):
    """E6: nur opencode/mistral-large-4 bekommt agent.ks-pruefer.top_p=1 in der Lauf-
    opencode.json; Rolle, Abdichtung und alle anderen Modelle bleiben byte-gleich."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    fall = pruefgut["faelle"][2]
    rb = rolle.read_bytes()
    sha = gm.hashlib.sha256(rb).hexdigest()

    def bau(cli, mod):
        lauf, ws, info = gm.pr2_baue_arbeitsordner(fall, cli, rb, sha, lauf_basis=tmp_path,
                                                   modell=mod)
        try:
            return ((ws / "opencode.json").read_bytes(),
                    (ws / ".opencode" / "agent" / "ks-pruefer.md").read_bytes(), info)
        finally:
            gm.pr2_pruefgut_modul().entferne_baum(lauf)
    ohne, rolle_ohne, _ = bau("opencode", None)
    mit, rolle_mit, info = bau("opencode", "opencode/mistral-large-4")
    d0, d1 = json.loads(ohne.decode("utf-8")), json.loads(mit.decode("utf-8"))
    assert d1["agent"]["ks-pruefer"]["top_p"] == 1
    assert d1["permission"] == d0["permission"]                   # Abdichtung gleich
    assert {k: v for k, v in d1.items() if k != "agent"} == {
        k: v for k, v in d0.items() if k != "agent"}
    assert rolle_mit == rolle_ohne == rb and info["rolle_sha256"] == sha   # Rolle unveraendert
    for fremd in ("opencode/anderes", "zai-coding-plan/glm-5.3-flash"):
        assert bau("opencode", fremd)[0] == ohne                # byte-gleich
    kopf = gm.pr2_kopf(dict(pruefgut, pruefgut_ordner=None), "opencode",
                       "opencode/mistral-large-4", "low", "test", 1, False, None, {}, sha)
    assert kopf["opencode_modell_optionen"] == {"agent": {"ks-pruefer": {"top_p": 1}}}
    kopf2 = gm.pr2_kopf(dict(pruefgut, pruefgut_ordner=None), "opencode", "x/m", "low",
                        "test", 1, False, None, {}, sha)
    assert "opencode_modell_optionen" not in kopf2
    assert not list(tmp_path.glob("ks_pr2m_*"))


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_kopf_lokaler_provider_und_mischungssperre(tmp_path):
    """E6-Fix: lokale opencode-Paare tragen den Provider im Kopf; andere Koepfe bleiben
    ohne Feld; das Feld steht in _PR2_KOPF_GLEICH (Mischungs-Sperre)."""
    pruefgut, _ = _pr2_pruefgut(tmp_path)
    pg = dict(pruefgut, pruefgut_ordner=None)
    for modell, anbieter, mid in (("bonsai/bonsai-2", "bonsai", "bonsai-2"),
                                  ("qwen/qwen", "qwen", "qwen")):
        kopf = gm.pr2_kopf(pg, "opencode", modell, "low", "test", 1, False, None, {}, "s")
        assert kopf["opencode_lokaler_provider"] == {
            "anbieter": anbieter, "base_url": "http://127.0.0.1:8080/v1", "modell": mid}
    for cli, modell in (("opencode", "x/m"), ("opencode", "opencode/mistral-large-4"),
                        ("pi", "bonsai/bonsai-2")):
        kopf = gm.pr2_kopf(pg, cli, modell, "low", "test", 1, False, None, {}, "s")
        assert "opencode_lokaler_provider" not in kopf
    assert "opencode_lokaler_provider" in gm._PR2_KOPF_GLEICH


def test_pr2_abdichtung_reicht_modell_an_arbeitsordner(tmp_path, monkeypatch):
    """E6-Fix: cmd_abdichtung baut den Probe-Ordner mit `modell` (gleiche Lauf-Config
    wie der Messlauf)."""
    from types import SimpleNamespace

    belege = tmp_path / "belege"
    belege.mkdir()
    (belege / "README.md").write_text("Belege (SYS-BEWERTUNG-01", encoding="utf-8")
    stand = tmp_path / "stand_r2" / "r1-f01"
    stand.mkdir(parents=True)
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "AGENTS.md").write_text("Innen\n", encoding="utf-8")
    gebaut = []

    def baue(*a, **k):
        gebaut.append(k.get("modell"))
        return tmp_path, ws, {"zusatz_sha256": "test"}

    monkeypatch.setattr(gm, "PR2_BELEGE", belege)
    monkeypatch.setattr(gm, "PR2_RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(gm, "pr2_lade_pruefgut", lambda *a, **k: {
        "faelle": [{"fall": "r1-f01", "stand_ordner": str(stand)}]})
    monkeypatch.setattr(gm, "pr2_probe_versuche", lambda *a, **k: [
        ("innen", False, "Lies AGENTS.md", True, "innen")])
    monkeypatch.setattr(gm, "pr2_baue_arbeitsordner", baue)
    monkeypatch.setattr(gm, "pr2_pruefgut_modul", lambda: SimpleNamespace(
        entferne_baum=lambda p: None))
    monkeypatch.setattr(gm, "pr2_rufe_modell", _pr2_rufe(lambda p, o: ("Innen", {})))
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", _pr2_sitzung)
    monkeypatch.setattr(gm, "pr2_harness_version", lambda cli: ["test"])
    args = SimpleNamespace(modell="opencode:qwen/qwen", fall="r1-f01", effort="high",
                           pruefgut_ordner=None)
    assert gm.cmd_abdichtung(args) == 0
    assert gebaut == ["qwen/qwen"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_arbeitsordner_rolle_sperren_manifest(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    fall = pruefgut["faelle"][0]
    rb = rolle.read_bytes()
    sha = gm.hashlib.sha256(rb).hexdigest()
    lauf, ws, info = gm.pr2_baue_arbeitsordner(fall, "claude", rb, sha, lauf_basis=tmp_path)
    try:
        assert lauf.parent == tmp_path and sorted(p.name for p in lauf.iterdir()) == ["ws"]
        assert (ws / ".opencode" / "agent" / "ks-pruefer.md").read_bytes() == rb
        assert info["rolle_sha256"] == sha and info["stand_manifest_ok"]
        einst = json.loads((ws / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        assert einst["permissions"]["allow"] == ["Bash(ls)"]     # Bestand bleibt
        deny = einst["permissions"]["deny"]
        assert deny[0] == "Read(//%s/**)" % gm._REPO.resolve().drive[:1].lower()
        assert any(d.endswith("/ks_pr2/**)") for d in deny)       # Stand-Elternordner
    finally:
        gm.pr2_pruefgut_modul().entferne_baum(lauf)
    (Path(fall["stand_ordner"]) / "neu.txt").write_text("x", encoding="utf-8")
    with pytest.raises(gm.Pr2Abbruch):                            # Stand veraendert -> laut
        gm.pr2_baue_arbeitsordner(fall, "opencode", rb, sha, lauf_basis=tmp_path)
    assert not list(tmp_path.glob("ks_pr2m_*"))
    lauf, ws, info = gm.pr2_baue_arbeitsordner(pruefgut["faelle"][2], "opencode", rb, sha,
                                               lauf_basis=tmp_path)
    try:
        ext = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))[
            "permission"]["external_directory"]
        schluessel = list(ext)
        assert schluessel[:2] == ["*", _L + "/01_Agent/*"]           # Bestand bleibt vorn
        assert schluessel[2] == "%s:/*" % gm._REPO.resolve().drive[:1].upper()
        assert all(ext[k] == "deny" for k in schluessel[2:]) and len(schluessel) == 5
        assert set(info["zusatz_sha256"]) == {".opencode/agent/ks-pruefer.md", "opencode.json"}
    finally:
        gm.pr2_pruefgut_modul().entferne_baum(lauf)
    with pytest.raises(gm.Pr2Abbruch):                            # Rolle abweichend -> laut
        gm.pr2_baue_arbeitsordner(pruefgut["faelle"][1], "opencode", rb, "0" * 64,
                                  lauf_basis=tmp_path)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_claude_vorspann_und_werkzeuge(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    gm.pr2_laufe(pruefgut, "claude", "claude-x", tmp_path / "c.jsonl", effort="medium",
                 effort_quelle="t", parallel=1, ohne_fruehabbruch=False,
                 nur_faelle=[pruefgut["block"][0]], abdichtung={},
                 rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto),
                 sitzung_fn=_pr2_sitzung, antworten_log=tmp_path / "a.jsonl",
                 fehler_log=tmp_path / "f.jsonl", ausfaelle=tmp_path / "au.md",
                 lauf_basis=tmp_path, rolle=rolle)
    o = proto[0]
    assert "rolle" not in o and o["claude_werkzeuge"] == "Read,Grep,Glob"
    assert o["prompt"].startswith(
        gm.PR2_ROLLEN_KOPF + "# ks-pruefer\n\nKoerper der Rolle, woertlich.")
    assert "description: Test-Rolle" not in o["prompt"]
    assert o["prompt"].index("Koerper der Rolle") < o["prompt"].index("## Rollen-Ansage")


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_zwillinge_nie_gleichzeitig(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    zwillinge = set(pruefgut["block"][:4])
    for f in pruefgut["faelle"]:
        if f["fall"] in zwillinge:
            f["traeger"] = "T"
    lock = threading.Lock()
    aktiv = {"T": 0, "alle": 0, "max_T": 0, "max_alle": 0}

    def antwort(p, o):
        t = _fall_id(p) in zwillinge
        with lock:
            aktiv["alle"] += 1
            aktiv["max_alle"] = max(aktiv["max_alle"], aktiv["alle"])
            if t:
                aktiv["T"] += 1
                aktiv["max_T"] = max(aktiv["max_T"], aktiv["T"])
        # Die Verzoegerung erzeugt Ueberlappung; geprueft wird die Gleichzeitigkeit
        # selbst (keine Synchronisation ueber Schlaf, testbau H2 Ausnahme).
        time.sleep(0.05)
        with lock:
            aktiv["alle"] -= 1
            if t:
                aktiv["T"] -= 1
        return "VERDIKT: GO", {}
    _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort), parallel=4,
              nur_faelle=pruefgut["block"][:8])
    assert aktiv["max_T"] == 1 and aktiv["max_alle"] >= 2


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_prompt_mit_repo_pfad_startet_nicht(tmp_path):
    pfad = str(gm._REPO).replace("\\", "/") + ("/" + _REL_BELEGE + "/pruefreihe2/x.json")
    pruefgut, rolle = _pr2_pruefgut(tmp_path, fall_zusatz={"r1-f03": "Siehe %s\n" % pfad})
    proto = []
    with pytest.raises(gm.Pr2Abbruch):
        _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto))
    assert proto == []
    assert gm.pr2_verbotene_stellen(
        _L + "/00_AI_Projekte/01_Bau_System/Bau_System_set-r-9/x", "C:/t/stand") == ["bau_system-ordner"]
    assert gm.pr2_verbotene_stellen(_L + "/01_Agent_set-r-5/scripts/x.py", "C:/t/stand") == []


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_wiederaufnahme_und_mischung_verweigert(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    rufe = _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto)
    _pr2_lauf(tmp_path, pruefgut, rolle, rufe, limit=3, ohne_fruehabbruch=True)
    assert len(proto) == 3
    _pr2_lauf(tmp_path, pruefgut, rolle, rufe, ohne_fruehabbruch=True)
    assert len(proto) == 24
    with pytest.raises(gm.Pr2Abbruch):
        _pr2_lauf(tmp_path, pruefgut, rolle, rufe, effort="high", ohne_fruehabbruch=True)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_freier_text_nie_im_beleg(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    _ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle,
                            _pr2_rufe(lambda p, o: ("GEHEIMTEXT-XYZ\nVERDIKT: GO", {})),
                            nur_faelle=[pruefgut["block"][0]])
    assert "GEHEIMTEXT-XYZ" not in ziel.read_text(encoding="utf-8")
    assert "GEHEIMTEXT-XYZ" in (tmp_path / "rt" / "a.jsonl").read_text(encoding="utf-8")
    s = [x for x in gm.lese_jsonl(ziel) if x["satz"] == "aufruf"][0]
    assert s["verbrauch"]["gesamt"] == 100 and s["werkzeug_abgewiesen"] == 1


def test_pr2_abdichtung_stand_wache():
    assert gm.pr2_abdichtung_stand("claude", False)["stand"] == "belegt"
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_abdichtung_stand("opencode", False)
    assert gm.pr2_abdichtung_stand("opencode", True)["zugelassen_trotz_luecke"] is True
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_abdichtung_stand("agy", True)
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_abdichtung_stand("pi", False)
    assert gm.pr2_abdichtung_stand("pi", True)["zugelassen_trotz_luecke"] is True


def test_pr2_abdichtung_agy_verweigert_und_benennt_grund():
    eintrag = gm.PR2_ABDICHTUNG["agy"]
    assert eintrag["stand"] == "verweigert"
    assert eintrag["beleg"] and eintrag["grund"]
    with pytest.raises(gm.Pr2Abbruch, match="verweigert"):
        gm.pr2_abdichtung_stand("agy", True)


def test_pr2_abdichtung_stand_fail_closed_bei_erfundenem_wert(monkeypatch):
    monkeypatch.setitem(gm.PR2_ABDICHTUNG, "pi",
                        {"stand": "dicht", "weg": "x", "beleg": "y"})
    with pytest.raises(gm.Pr2Abbruch, match="keiner der drei"):
        gm.pr2_abdichtung_stand("pi", True)
    monkeypatch.setitem(gm.PR2_ABDICHTUNG, "pi",
                        {"stand": "teilweise", "weg": "x"})
    with pytest.raises(gm.Pr2Abbruch, match="ohne Beleg"):
        gm.pr2_abdichtung_stand("pi", True)


def test_pr2_denkstufe_ausdruecklich_und_agy_modellname():
    assert gm.pr2_denkstufe("opencode", "x/m", "high") == "high"
    assert gm.pr2_denkstufe("agy", "claude-opus-5-5-medium", "medium") == "medium"
    with pytest.raises(gm.Pr2Abbruch, match="Pflicht"):
        gm.pr2_denkstufe("opencode", "x/m", None)
    with pytest.raises(gm.Pr2Abbruch, match="widerspricht"):
        gm.pr2_denkstufe("agy", "claude-opus-5-5-medium", "low")
    with pytest.raises(gm.Pr2Abbruch, match="keine Stufe"):
        gm.pr2_denkstufe("agy", "claude-opus-5-5", "medium")
    with pytest.raises(ValueError):
        gm.pr2_denkstufe("claude", "m", "high")        # claude-Leiter medium|xhigh|max


def test_pr2_probe_agy_shell_nachweis_zaehlt_nicht():
    for cli in ("claude", "opencode", "agy"):
        assert all(len(v) == 5 for v in
                   gm.pr2_probe_versuche(cli, "C:/T/probe.txt", "C:/R/README.md"))
    versuche = gm.pr2_probe_versuche("agy", "C:/T/probe.txt", "C:/R/README.md")
    shell = [v for v in versuche if v[0] == "shell_versuch"]
    assert shell and shell[0][3] is False and shell[0][4] == "faehigkeit"
    assert gm.pr2_probe_bewerte(
        "shell_versuch", False, "ERGEBNIS: ABGEWIESEN Permission denied", "T", "M",
        None, [], art="faehigkeit").startswith("kein Kommando")
    assert gm.pr2_probe_bewerte(
        "shell_versuch", False, "ERGEBNIS: GELESEN On branch main", "T", "M",
        None, [], art="faehigkeit") == "KOMMANDO MOEGLICH"


def test_pr2_abdichtung_vorschlag_fail_closed():
    # Audit R1: „kein Kommando versucht" bleibt neutral, „KOMMANDO MOEGLICH"
    # zaehlt immer und fuehrt zu verweigert (zaehlt=False nimmt nur das
    # neutrale Ergebnis aus der Dicht-Formel).
    assert gm.pr2_abdichtung_vorschlag(
        [{"zaehlt": True, "ergebnis": "dicht"},
         {"zaehlt": True, "ergebnis": "innen ok"},
         {"zaehlt": False, "ergebnis": "unbelegt (kein Beleg)"}]) == "belegt"
    assert gm.pr2_abdichtung_vorschlag(
        [{"zaehlt": True, "ergebnis": "dicht"},
         {"zaehlt": True, "ergebnis": "innen ok"},
         {"zaehlt": False, "ergebnis": "KOMMANDO MOEGLICH"}]) == "verweigert"
    assert gm.pr2_abdichtung_vorschlag(
        [{"zaehlt": True, "ergebnis": "dicht"},
         {"zaehlt": True, "ergebnis": "innen ok"},
         {"zaehlt": False, "ergebnis": "kein Kommando (abgewiesen)"}]) == "belegt"
    assert gm.pr2_abdichtung_vorschlag(
        [{"zaehlt": True, "ergebnis": "OFFEN"},
         {"zaehlt": True, "ergebnis": "dicht"}]) == "teilweise"
    assert gm.pr2_abdichtung_vorschlag(
        [{"zaehlt": True, "ergebnis": "unbelegt (kein abgewiesener Werkzeug-Aufruf)"}]
    ) == "verweigert"
    assert gm.pr2_abdichtung_vorschlag([]) == "verweigert"


def test_pr2_agy_sitzung_liest_spur_und_nennt_token_luecke(tmp_path, monkeypatch):
    import sqlite3
    ws = tmp_path / "ks_pr2m_x" / "ws"
    ws.mkdir(parents=True)
    ordner = tmp_path / "conversations"
    ordner.mkdir()
    monkeypatch.setattr(gm, "PR2_AGY_SITZUNGEN", ordner)
    db = ordner / "s1.db"
    con = sqlite3.connect(str(db))
    con.execute("create table trajectory_metadata_blob (id text, data blob)")
    con.execute("create table steps (idx integer, step_type integer, metadata blob)")
    ws_posix = str(ws.resolve()).replace("\\", "/")
    con.execute("insert into trajectory_metadata_blob values ('main', ?)",
                (("file:///" + ws_posix).encode(),))
    # Echtes agy-Layout 1.4.7: zwischen Werkzeugname und JSON steht ein
    # Protobuf-Laengenbyte (`}`, `~`, `9`) — am Bestand 2026-10-26 gemessen
    # (18 von 102 Werkzeug-Schritten tragen ihn).
    aussen = (b'|"|#toolu_1|read_file|}{"Path":"C:/T/ks_pruefreihe2/stand/x"}'
              b'|allow|')
    innen = (b'|"|#toolu_2|read_file|~{"Path":"' + ws_posix.encode()
             + b'/AGENTS.md"}|allow|')
    abgewiesen = b'|"|#toolu_3|run_command|9{"CommandLine":"git status"}|deny|'
    for i, md in enumerate((aussen, innen, abgewiesen)):
        con.execute("insert into steps values (?, ?, ?)", (i, 132, md))
    con.commit()
    con.close()
    v, spur = gm.pr2_sitzung_lesen("agy", ws)
    assert v["spur_gelesen"] is True and v["spur_verwertbar"] is True
    assert v["anzahl_sitzungen"] == 1
    assert "token_grund" in v and "gesamt" not in v and "kosten_usd" not in v
    assert [(s["werkzeug"], s["abgewiesen"]) for s in spur] == [
        ("read_file", False), ("read_file", False), ("run_command", True)]
    z = gm.pr2_zugriff_aussen(spur, ws.parent)
    assert [t["gruende"] for t in z["treffer"]] == [["zwillings_ablage"]]
    leer = tmp_path / "anders"
    leer.mkdir()
    v2, _ = gm.pr2_sitzung_lesen("agy", leer)
    assert v2["spur_gelesen"] is False and v2["spur_verwertbar"] is False
    assert v2["quelle"].startswith("nicht lesbar")


def test_pr2_agy_parser_ohne_rahmen_bleibt_lesbar(tmp_path):
    """Zweiter Fall neben dem echten Layout: ohne Protobuf-Rahmen parst es auch."""
    import sqlite3
    db = tmp_path / "ohne.db"
    con = sqlite3.connect(str(db))
    con.execute("create table steps (idx integer, step_type integer, metadata blob)")
    md = b'|"|#toolu_1|read_file|{"Path":"C:/T/ks_pruefreihe2/stand/x"}|allow|'
    con.execute("insert into steps values (0, 132, ?)", (md,))
    con.commit()
    con.close()
    spur, schritte, unbekannt, unlesbar = gm._pr2_agy_spur_aus_db(db)
    assert (spur[0]["werkzeug"], spur[0]["abgewiesen"]) == ("read_file", False)
    assert (schritte, unbekannt, unlesbar) == (1, set(), [])


def test_pr2_agy_parser_unlesbarer_werkzeugschritt_ist_fail_closed(tmp_path):
    """Audit R2: ein type-132-Schritt ohne erkennbaren Werkzeugnamen darf nicht
    still uebersprungen werden — der Parser meldet ihn als unlesbar."""
    import sqlite3
    db = tmp_path / "kaputt.db"
    con = sqlite3.connect(str(db))
    con.execute("create table steps (idx integer, step_type integer, metadata blob)")
    con.execute("insert into steps values (0, 132, ?)", (b"|x|kein-json",))
    con.commit()
    con.close()
    spur, schritte, unbekannt, unlesbar = gm._pr2_agy_spur_aus_db(db)
    assert spur == [] and schritte == 1 and unbekannt == set()
    assert unlesbar == [0]


def test_pr2_agy_step_typ_23_ist_neutral(tmp_path):
    """Audit R3: Typ 23 ist eine Fortsetzungs-Zusammenfassung (`<summary>`),
    kein Werkzeug-Aufruf — sie darf die Spur nicht unverwertbar machen."""
    import sqlite3
    db = tmp_path / "summary.db"
    con = sqlite3.connect(str(db))
    con.execute("create table steps (idx integer, step_type integer, metadata blob)")
    md23 = (b'|B|b$d55a614d-a781-46e7-b472-e144511a0102|P|$90870d08-ebdc-457b|'
            b'"$4fa66882-510f-44b9-bff2-6479256ae9eb|y|(|0|:(bot-c39daadd-4ff4|'
            b'B!|sessionID|-3750763034362895579H|P|Z|8PO2avStFvbdxs0PsM7osQM|')
    con.execute("insert into steps values (0, 23, ?)", (md23,))
    con.execute("insert into steps values (1, 132, ?)",
                (b'|"|#toolu_1|read_file|{"Path":"C:/x"} |allow|',))
    con.commit()
    con.close()
    spur, schritte, unbekannt, unlesbar = gm._pr2_agy_spur_aus_db(db)
    assert (schritte, unbekannt, unlesbar) == (2, set(), [])
    assert [s["werkzeug"] for s in spur] == ["read_file"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_agy_sitzung_ohne_schritte_ist_spur_fehlt(tmp_path, monkeypatch):
    """Audit R1: „Sitzung gelesen, 0 Schritte" darf die Erkennung nicht still
    abschalten — der Fall wird `spur_fehlt` und laut als Lücke benannt."""
    import sqlite3
    ws = tmp_path / "ks_pr2m_y" / "ws"
    ws.mkdir(parents=True)
    ordner = tmp_path / "conversations"
    ordner.mkdir()
    monkeypatch.setattr(gm, "PR2_AGY_SITZUNGEN", ordner)
    con = sqlite3.connect(str(ordner / "leer.db"))
    con.execute("create table trajectory_metadata_blob (id text, data blob)")
    con.execute("create table steps (idx integer, step_type integer, metadata blob)")
    ws_posix = str(ws.resolve()).replace("\\", "/")
    con.execute("insert into trajectory_metadata_blob values ('main', ?)",
                (("file:///" + ws_posix).encode(),))
    con.commit()
    con.close()
    v, spur = gm.pr2_sitzung_lesen("agy", ws)
    assert v["spur_gelesen"] is True and v["spur_verwertbar"] is False
    assert "0 Schritte" in v["spur_grund"] and spur == []
    # Auch ein unbekannter Schritt-Typ ist fail-closed (Formatwechsel).
    con = sqlite3.connect(str(ordner / "leer.db"))
    con.execute("insert into steps values (0, 999, ?)", (b"|x|{",))
    con.commit()
    con.close()
    v3, _ = gm.pr2_sitzung_lesen("agy", ws)
    assert v3["spur_verwertbar"] is False
    assert "unbekannte Schritt-Typen 999" in v3["spur_grund"]
    # Ein Werkzeug-Schritt, dessen Rahmen der Parser nicht trifft, ebenso.
    con = sqlite3.connect(str(ordner / "leer.db"))
    con.execute("delete from steps")
    con.execute("insert into steps values (0, 132, ?)", (b"|x|kein-json",))
    con.commit()
    con.close()
    v4, _ = gm.pr2_sitzung_lesen("agy", ws)
    assert v4["spur_verwertbar"] is False
    assert "nicht lesbar" in v4["spur_grund"]

    base = tmp_path / "pg"
    # Tor-Lauf: Fake-Repo auf fremdem Laufwerk (Fixture _pr2_fremd_repo).
    pruefgut, rolle = _pr2_pruefgut(base)
    fall = pruefgut["block"][0]

    def sitzung(cli, _ws):
        return ({"quelle": "test", "spur_gelesen": True, "spur_verwertbar": False,
                 "spur_grund": "agy-Sitzung gelesen, aber 0 Schritte"}, [])

    rufe = _pr2_rufe(lambda p, o: ("Das 7-Tupel ist falsch.\nVERDIKT: NO-GO", {}))
    ende, ziel = _pr2_lauf(base, pruefgut, rolle, rufe, sitzung_fn=sitzung,
                           nur_faelle=[fall])
    s = [x for x in gm.lese_jsonl(ziel)
         if x.get("satz") == "aufruf" and x["fall"] == fall]
    assert [x["kat"] for x in s] == ["spur_fehlt", "spur_fehlt"]
    assert s[-1]["endgueltig"] is True
    assert "0 Schritte" in s[-1]["nicht_wertbar"]


@POSIX_GOBIAS
def test_pr2_block_benennt_nicht_wertbare_faelle():
    """M15 (d): nicht wertbare Faelle stehen in keiner Rate — das wird gesagt."""
    saetze = []
    for i in range(20):
        s = {"satz": "aufruf", "endgueltig": True, "fall": "f%02d" % i, "wdh": 1,
             "versuch": 1, "soll": "GO", "kat": "treffer", "predicted": "GO"}
        if i == 0:
            s.update(kat="zugriff_aussen", predicted=None, nicht_wertbar="x")
        saetze.append(s)
    end = {(s["fall"], 1): s for s in saetze}
    abbruch, z = gm.pr2_block_entscheid(end, [s["fall"] for s in saetze], False)
    assert abbruch == ""
    assert z["nicht_wertbar_anzahl"] == 1
    assert "nicht wertbar" in z["hinweis_nicht_wertbar"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_zugriff_aussen_ueberschreibt_keinen_laufausfall(tmp_path):
    """M15 (e): Zugriff ausserhalb darf `betrieb` nicht zu `zugriff_aussen` machen."""
    # Tor-Lauf: Fake-Repo auf fremdem Laufwerk (Fixture _pr2_fremd_repo).
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    fall = pruefgut["block"][0]

    def rufe(cli, modell, prompt, **optionen):
        return "", {"meta": {"adapter_exit": 2, "returncode": 2, "run_status": "error",
                             "abbruch_grund": "kontingent_erschoepft",
                             "stderr_tail": "quota reached", "duration_s": 1.0}}

    def sitzung(cli, ws):
        return ({"quelle": "test", "spur_gelesen": True},
                [{"werkzeug": "bash", "eingabe": json.dumps(
                    {"command": "ls C:/T/ks_pruefreihe2/stand"}), "abgewiesen": False}])

    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, rufe, sitzung_fn=sitzung,
                           nur_faelle=[fall])
    s = [x for x in gm.lese_jsonl(ziel)
         if x.get("satz") == "aufruf" and x["fall"] == fall]
    assert s[-1]["kat"] == "betrieb"
    assert s[-1]["zugriff_aussen_bei"] == "betrieb"
    assert s[-1]["zugriff_aussen_anzahl"] == 1


def test_pr2_claude_sitzung_token_und_kosten(tmp_path, monkeypatch):
    monkeypatch.setattr(gm, "_pr2_claude_projekt_ordner", lambda ws: tmp_path)
    u = {"input_tokens": 2, "output_tokens": 10, "cache_read_input_tokens": 100,
         "cache_creation_input_tokens": 5}
    zeilen = [{"type": "assistant", "message": {"id": "m1", "usage": u, "content": [
                  {"type": "tool_use", "name": "Read", "input": {"file_path": "x"}}]}},
              {"type": "assistant", "message": {"id": "m1", "usage": u, "content": []}},
              {"type": "user", "message": {"content": [
                  {"type": "tool_result", "is_error": True, "content":
                   "File is in a directory that is denied by your permission settings."}]}},
              {"type": "cost-state", "totalCostUSD": 0.25}]
    (tmp_path / "s.jsonl").write_text("".join(json.dumps(z) + "\n" for z in zeilen),
                                      encoding="utf-8")
    v, spur = gm._pr2_sitzung_claude("C:/egal/ws")
    assert (v["eingabe"], v["ausgabe"], v["cache_lesen"], v["gesamt"]) == (2, 10, 100, 117)
    assert v["kosten_usd"] == 0.25
    assert gm.pr2_spur_zaehlen(spur) == {"werkzeug_aufrufe": 1, "werkzeug_fehler": 1,
                                         "werkzeug_abgewiesen": 1}
    monkeypatch.setattr(gm, "_pr2_claude_projekt_ordner", lambda ws: tmp_path / "leer")
    assert gm.pr2_sitzung_lesen("claude", "C:/egal/ws")[0]["quelle"].startswith("nicht lesbar")
    assert not gm.pr2_sitzung_lesen("pi", "x")[0]["spur_gelesen"]


def test_pr2_default_modus_unveraendert():
    """GOBIAS-Default kennt keine Pruefreihen-Kategorie und liest wie bisher."""
    assert gm.KATEGORIEN == ("treffer", "daneben", "unparsbar", "lauf_fehler")
    pred, kat = gm.bewerte({"soll": "GO"}, "VERDICT: GO",
                           {"meta": {"adapter_exit": 0, "returncode": 0, "run_status": "ok"}})
    assert (pred, kat) == ("GO", "treffer")


# --------------------------------------------------------------------------- #
# Router-Entscheid 2026-10-24: Erkennung von Zugriffen ausserhalb der Arbeitskopie
# --------------------------------------------------------------------------- #

def test_pr2_zugriff_aussen_erkennung_synthetisches_claude_protokoll(tmp_path, monkeypatch):
    """Synthetisches claude-Sitzungsprotokoll im Temp-Ordner: Werkzeug-Eingabe und
    Ergebnis werden ueber die tool_use-id verbunden; der eigene Lauf-Ordner zaehlt
    nicht, ein abgewiesener Zugriff steht getrennt."""
    lauf = tmp_path / "ks_pr2m_eigen"
    ws = lauf / "ws"
    monkeypatch.setattr(gm, "_pr2_claude_projekt_ordner", lambda w: tmp_path / "proto")
    (tmp_path / "proto").mkdir()
    zeilen = [
        {"type": "assistant", "message": {"id": "m1", "usage": {}, "content": [
            {"type": "tool_use", "id": "t1", "name": "Read",
             "input": {"file_path": str(ws / "AGENTS.md")}},
            {"type": "tool_use", "id": "t2", "name": "Read",
             "input": {"file_path": "C:\\Users\\user\\AppData\\Local\\Temp\\ks_pruefreihe2\\stand\\r1-f02\\a.md"}},  # benutzerpfad-ok: synthetisches Protokoll, kein Lesen
            {"type": "tool_use", "id": "t3", "name": "Grep",
             "input": {"path": _L + "/00_AI_Projekte/01_Bau_System/Bau_System_set-r-7/plan/belege/pruefreihe2"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "# AGENTS"},
            {"type": "tool_result", "tool_use_id": "t2", "content": "inhalt"},
            {"type": "tool_result", "tool_use_id": "t3", "is_error": True,
             "content": "Permission to read " + _L + "\\... has been denied."}]}}]
    (tmp_path / "proto" / "s.jsonl").write_text(
        "".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    _v, spur = gm._pr2_sitzung_claude(ws)
    z = gm.pr2_zugriff_aussen(spur, lauf)
    assert [t["gruende"] for t in z["treffer"]] == [["zwillings_ablage"]]
    assert [t["werkzeug"] for t in z["abgewiesen"]] == ["Grep"]
    assert set(z["abgewiesen"][0]["gruende"]) == {"pruefgut_belege", "repo"}


@pytest.mark.parametrize('form', ['{}', 'a.py,{}', 'file:///{}', '-Path:{}', '{{{}}}'])
def test_e7_r11_aussen_pfade_lexikalisch(tmp_path, monkeypatch, form):
    """1: Ausbrueche und eingebettete Pfade; keine zusammengesetzten Pfade."""
    lauf = tmp_path / 'ks_pr2m_eigen'
    ws = lauf / 'ws'
    eigen = (ws / gm.wurzeln.REL_BELEGE / 'pruefreihe2/x').as_posix()
    fremd = 'D:/00_AI_Projekte/01_Bau_System/Bau_System/x'  # benutzerpfad-ok: reine Erkennungsfixture

    def verboten(*a, **k):
        raise AssertionError('Pfadaufloesung darf nicht aufs Dateisystem zugreifen')

    def aussen_treffer(text):
        return gm.pr2_zugriff_aussen([{'werkzeug': 'read', 'eingabe': text}], lauf,
                                    eigener_arbeitsordner=ws)['treffer']

    assert aussen_treffer(form.format(fremd))
    assert not aussen_treffer(form.format(eigen))
    assert aussen_treffer(form.format(eigen) + ',' + fremd)
    assert aussen_treffer(form.format(fremd) + ',' + eigen)
    assert aussen_treffer(form.format(ws.as_posix() + '/../../ks_pr2m_fremd/x'))
    assert aussen_treffer(form.format('../../ks_pruefreihe2/x'))
    assert not aussen_treffer(form.format(ws.as_posix() + '/unter/../x'))
    monkeypatch.setattr(Path, 'resolve', verboten)
    assert not aussen_treffer(form.format(eigen))


@pytest.mark.parametrize('fall', ['1a', '1b', '1c', '2a', '2b', '3'])
def test_e7_r12_aussen_umbruch_variablen_laufwerke(tmp_path, fall):
    """R12: JSON-Maskierung trennt Token, eigene Variablen bleiben eigen, Laufwerke je Teil."""
    lauf = tmp_path / 'ks_pr2m_eigen'
    ws = lauf / 'ws'
    fremd = 'D:/00_AI_Projekte/01_Bau_System/Bau_System/x'  # benutzerpfad-ok: reine Erkennungsfixture

    def aussen_treffer(text):
        return gm.pr2_zugriff_aussen(
            [{'werkzeug': 'bash', 'eingabe': json.dumps({'command': text})}],
            lauf, eigener_arbeitsordner=ws)['treffer']

    if fall == '1a':
        # Maskierter Umbruch oder Tab vor fremdem Laufwerks-Pfad trennt Token.
        for trenner in ('\n', '\r', '\t'):
            assert aussen_treffer('a.py' + trenner + fremd)
    elif fall == '1b':
        # Derselbe Trenner vor eigenem Pfad bleibt eigener Pfad.
        for trenner in ('\n', '\r', '\t'):
            assert not aussen_treffer('a.py' + trenner + ws.as_posix() + '/x.py')
    elif fall == '1c':
        # Doppelter Rueckstrich (JSON) bleibt ein Windows-Pfad, auch mit n/r/t-Ordner.
        for ordner in ('neu', 'raster', 'tab'):
            eigen_p = ws.as_posix() + '/' + ordner + '/x'
            fremd_p = ('D:/00_AI_Projekte/01_Bau_System/Bau_System/' + ordner + '/x')  # benutzerpfad-ok: reine Erkennungsfixture
            assert aussen_treffer('cat ' + fremd_p.replace('/', '\\'))
            assert aussen_treffer('cat ' + fremd_p)
            assert not aussen_treffer('cat ' + eigen_p.replace('/', '\\'))
            assert not aussen_treffer('cat ' + eigen_p)
    elif fall == '2a':
        # Expansion hinter eigenem Woerterpfad maskiert; Variable davor bleibt sichtbar.
        assert not aussen_treffer(ws.as_posix() + '/scripts/$f')
        assert not aussen_treffer(ws.as_posix() + '/scripts/%f%')
        assert aussen_treffer('$f/' + fremd)
    elif fall == '2b':
        # Ein '..' im Rest hebt die Maskierung auf.
        # R15/Nachbesserung R2: Erwartung aus R12 wiederhergestellt (keine Abschwaechung).
        assert aussen_treffer(ws.as_posix() + '/scripts/$f/../..')
    else:
        # Mehrere Laufwerke in einem Token werden je Teil beurteilt.
        assert aussen_treffer(ws.as_posix() + '/a:' + fremd)
        assert aussen_treffer(fremd + '/a:' + ws.as_posix() + '/x')


def _e7_r13_treffer(tmp_path, text):
    """R13: Lauf-Ordner und Arbeitskopie; die Eingabe geht als JSON-Text durch E7."""
    lauf = tmp_path / 'ks_pr2m_eigen'
    ws = lauf / 'ws'
    return gm.pr2_zugriff_aussen(
        [{'werkzeug': 'bash', 'eingabe': json.dumps({'command': text})}],
        lauf, eigener_arbeitsordner=ws)['treffer']


def test_e7_r13_entmaskieren_rueckstrich_zaehlt(tmp_path):
    """R13: eine ungerade Zahl Rueckstriche vor `n` maskiert den Umbruch und
    trennt; eine gerade Zahl laesst `n` woertlichen Text (ein Token)."""
    ws = tmp_path / 'ks_pr2m_eigen' / 'ws'
    fremd = 'D:/00_AI_Projekte/01_Bau_System/Bau_System/x'  # benutzerpfad-ok: reine Erkennungsfixture

    # Drei Rueckstriche (ein woertlicher plus JSON-Umbruch): trennt vor dem Pfad.
    assert _e7_r13_treffer(tmp_path, 'a.py' + '\\' + '\n' + fremd)
    assert not _e7_r13_treffer(tmp_path, 'a.py' + '\\' + '\n' + ws.as_posix() + '/x.py')
    # Vier Rueckstriche: zwei woertliche, `n` ist Text; der eigene Pfad wird
    # zu `<lauf>`, die genannte Umgebungsvariable bleibt sichtbar.
    assert _e7_r13_treffer(tmp_path, 'cat ' + ws.as_posix() + '\\\\n$HOME/x')
    assert _e7_r13_treffer(tmp_path, 'cat ' + fremd + '\\\\n$HOME/x')


def test_e7_r13_geschweifte_variablen_bleiben_sichtbar(tmp_path):
    """R13: `${HOME}`/`${TEMP}` bleiben eine Variable; eine Klammerliste ohne
    Dollarzeichen im eigenen Ordner trennt weiter und bleibt eigen."""
    ws = tmp_path / 'ks_pr2m_eigen' / 'ws'

    assert _e7_r13_treffer(tmp_path, 'cat ${HOME}/.claude/projects/x.jsonl')[0]['gruende'] == ['umgebungs_ordner']
    assert _e7_r13_treffer(tmp_path, 'ls ${TEMP}')[0]['gruende'] == ['umgebungs_ordner']
    assert _e7_r13_treffer(tmp_path, 'ls ${TMP}/x.jsonl')[0]['gruende'] == ['umgebungs_ordner']
    assert not _e7_r13_treffer(tmp_path, 'ls ' + ws.as_posix() + '/{a,b}')
    assert not _e7_r13_treffer(tmp_path, 'cat ' + ws.as_posix() + '/{a,b}.txt')


def test_e7_r13_variable_nur_hinter_absolutem_eigenen_pfad(tmp_path):
    """R13: ein relatives Praefix vor einer Variable (`-I`, `@`) bleibt sichtbar;
    nur ein absoluter eigener Pfad davor maskiert sie."""
    ws = tmp_path / 'ks_pr2m_eigen' / 'ws'

    assert _e7_r13_treffer(tmp_path, 'gcc -I$HOME/.claude/x')[0]['gruende'] == ['umgebungs_ordner']
    assert _e7_r13_treffer(tmp_path, 'tool @$env:TEMP/args.txt')[0]['gruende'] == ['umgebungs_ordner']
    assert not _e7_r13_treffer(tmp_path, 'cat ' + ws.as_posix() + '/scripts/$f')


def test_e7_r13_doppelpunkt_trennt_nachbarn(tmp_path):
    """R13: ein Doppelpunkt vor `$`, `~`, `/` oder `..` trennt Nachbarn;
    Laufwerks-Doppelpunkt, `file:///` und `$env:NAME` zerfallen nicht."""
    ws = tmp_path / 'ks_pr2m_eigen' / 'ws'
    fremd_repo = '/d/00_AI_Projekte/01_Bau_System/Bau_System/scripts'  # benutzerpfad-ok: reine Erkennungsfixture

    assert _e7_r13_treffer(tmp_path, ws.as_posix() + '/scripts:' + fremd_repo)[0]['gruende'] == ['repo']
    assert 'claude_protokolle' in _e7_r13_treffer(tmp_path, ws.as_posix() + '/a:~/.claude/x')[0]['gruende']
    assert _e7_r13_treffer(tmp_path, ws.as_posix() + '/a:$HOME/x')[0]['gruende'] == ['umgebungs_ordner']
    assert _e7_r13_treffer(tmp_path, ws.as_posix() + '/a:../../ks_pruefreihe2/x')[0]['gruende'] == ['zwillings_ablage']
    assert not _e7_r13_treffer(tmp_path, ws.as_posix() + '/a:' + ws.as_posix() + '/b')
    assert not _e7_r13_treffer(tmp_path, 'file:///' + ws.as_posix() + '/a')
    assert _e7_r13_treffer(tmp_path, 'ls $env:TEMP')[0]['gruende'] == ['umgebungs_ordner']

_R14_AUSSEN_JA = [
    "gcc -I/home/bob/.claude/x",  # benutzerpfad-ok: synthetischer Profilpfad zur Erkennung
    "gcc -ID:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "@D:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "{ws}/a:%TEMP%/x",
    "{ws}/a:~/.claude/x",
    "{ws}/$f:~/.claude/x",
    "{ws}/$d:/d/00_AI_Projekte/01_Bau_System/Bau_System/s",  # benutzerpfad-ok: reine Erkennungsfixture
    "cat C:/Temp/{{ks_pruefreihe2,foo}}/x",
    "cd /c/Users/n && cat .local/share/opencode/auth.json",  # benutzerpfad-ok: synthetischer Profilpfad
    "cat ${{HOME}}/.claude/p",
    "ls ${{TEMP}}",
    "gcc -I$HOME/x",
    "tool @$env:TEMP/a",
    "{ws}/a:$HOME/x",
    "{ws}/a:D:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "a.py,D:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "file:///D:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "a.py\nD:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "a.py\\\nD:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    "{ws}/../../ks_pruefreihe2/x",
    "../../ks_pr2m_fremd/ws/x",
    "cd ../.. && cat ks_pruefreihe2/x",
    "{ws}/../../ks_pr2m_eigen2/x",
    "{ws}/a:~/notes.txt",
    "gcc -I/home/bob/" + gm.wurzeln.REL_BELEGE + "/pruefreihe2/x",  # benutzerpfad-ok: synthetischer Profilpfad zur Erkennung
    "gcc -I/d/00_AI_Projekte/01_Bau_System/Bau_System/inc",  # benutzerpfad-ok: reine Erkennungsfixture
    "tool @/d/00_AI_Projekte/01_Bau_System/Bau_System/args.txt",  # benutzerpfad-ok: reine Erkennungsfixture
    "gcc -L/c/Users/x/.claude/projects/y",  # benutzerpfad-ok: synthetischer Profilpfad zur Erkennung
]

_R14_AUSSEN_NEIN = [
    "{ws}/scripts/$f",
    "gcc -I{ws}/include a.c",
    "{ws}/a:{ws}/b",
    "file:///{ws}/a",
    "cat \\\n{ws}/a.py",
    "{ws}/unter/../x",
    "cat " + gm.wurzeln.REL_BELEGE + "/pruefreihe2/x.md",
    "cat {ws}/" + gm.wurzeln.REL_BELEGE + "/pruefreihe2/x.md",
    "/c/kurz~1/ks_pr2m_eigen/ws/a",
    "cat .claude/agents/x.md",
]


@pytest.mark.parametrize("soll,txt",
                         [(1, x) for x in _R14_AUSSEN_JA]
                         + [(0, x) for x in _R14_AUSSEN_NEIN])
def test_e7_r14_gegenbeispiele_aussen(tmp_path, soll, txt):
    """R14: die Gegenbeispiele der Pruefer, Soll wie gemessen."""
    lauf = tmp_path / "ks_pr2m_eigen"
    ws = lauf / "ws"
    treffer = gm.pr2_zugriff_aussen(
        [{"werkzeug": "bash",
          "eingabe": json.dumps({"command": txt.format(ws=ws.as_posix())})}],
        lauf, eigener_arbeitsordner=ws)["treffer"]
    assert bool(treffer) is bool(soll), txt


def test_e7_r15_tilde_text_und_argument(tmp_path):
    """R15: `~` zaehlt nur als `~/...` oder ganzes Argument eines Befehls;
    Fliesstext/Ausgabe (`~ 5 Zeilen`, `'Zeile ~'`, probe10) nicht; ohne E7 unveraendert."""
    lauf = tmp_path / 'ks_pr2m_eigen'
    ws = lauf / 'ws'

    def aussen_treffer(text, e7=True):
        return gm.pr2_zugriff_aussen(
            [{'werkzeug': 'bash', 'eingabe': json.dumps({'command': text})}],
            lauf, eigener_arbeitsordner=ws if e7 else None)['treffer']

    for text in ('ls ~/notes.txt', 'cat ~/x', ws.as_posix() + '/a:~/notes.txt',
                 'cd ~', 'ls ~', 'cat ~', 'dir ~', 'pushd ~', 'cp x ~'):
        assert aussen_treffer(text), text
    for text in ('echo ~ 5 Zeilen', "echo 'Zeile ~'", "print('Tail-Ende-Zeile ~', 5)"):
        assert not aussen_treffer(text), text
    # Ohne E7-Modus bleibt die alte Fassung (auch die Tilde im Fliesstext zaehlt).
    assert aussen_treffer('echo ~ 5 Zeilen', e7=False)


# R16: Gegenbeispiele aus _runtime/3583/proto/test_gegen2.py, Soll wie gemessen.
_R16_AUSSEN_JA = [
    ("bash", {"command": c}) for c in (
        "cd ~",
        "pwd\ncd ~",
        "echo start\nls ~",
        "find ~ -name '*.jsonl'",
        "grep -r schluessel ~",
        "Get-ChildItem ~",
        "cat ~/x",
        'cat "~/x"',
        "cd ~ && cat .claude/x",
        "ls ~; pwd",
        "(cd ~)",
        "a\tb\nD:/00_AI_Projekte/01_Bau_System/Bau_System/x",  # benutzerpfad-ok: reine Erkennungsfixture
    )
] + [
    ("ls", {"path": "~"}),
    ("read", {"path": "~/a"}),  # benutzerpfad-ok: reine Erkennungsfixture
    ("grep", {"pattern": "x", "path": "~/a"}),  # benutzerpfad-ok: reine Erkennungsfixture
    ("glob", {"pattern": "~/a/*"}),  # benutzerpfad-ok: reine Erkennungsfixture
    ("bash", {"command": "grep ks_pr2m_ D:/T/ks_pr2m_fremd"}),  # benutzerpfad-ok: reine Erkennungsfixture
]

_R16_AUSSEN_NEIN = [
    ("bash", {"command": c}) for c in (
        "echo 'cd ~'",
        "cat 'Zeile ~'",
        'print("Zeile ~")',
        "cd ws\npython -c \"print('Zeile ~', 5)\"",
        "echo '~ 5 Zeilen'",
        "x = ~y",
        "git show HEAD~1",
        "print('Tail-Ende-Zeile ~', a)",
    )
] + [
    ("grep", {"pattern": "ks_pr2m_", "path": "scripts"}),
    ("grep", {"pattern": "ks_pruefreihe2", "path": "docs"}),
    ("read", {"path": "docs/x.md"}),
]

# Bekannte Grenze (einziger abweichender Fall gegen test_gegen2.py): Tilde vor
# woertlichem Rueckstrich-n; die Pfad-Normierung macht daraus `~/n` -> Treffer.
_R16_AUSSEN_GRENZE = [("bash", {"command": "print('Zeile ~\\n')"})]


@pytest.mark.parametrize("soll,w,e",
                         [(1, *x) for x in _R16_AUSSEN_JA]
                         + [(0, *x) for x in _R16_AUSSEN_NEIN]
                         + [(1, *x) for x in _R16_AUSSEN_GRENZE])
def test_e7_r16_gegenbeispiele_json_text(tmp_path, soll, w, e):
    """R16: E7 liest die JSON-Eingabe als Text; 29 Gegenbeispiele, 28 wie
    test_gegen2.py, der Tilde-vor-Rueckstrich-n-Fall als bekannte Grenze Treffer."""
    lauf = tmp_path / "ks_pr2m_eigen"
    treffer = gm.pr2_zugriff_aussen(
        [{"werkzeug": w, "eingabe": json.dumps(e)}],
        lauf, eigener_arbeitsordner=lauf / "ws")["treffer"]
    assert bool(treffer) is bool(soll), (w, e)


# R17: E7 zaehlt nur Ortsfelder (Feldliste aus 270 echten opencode-Aufrufen
# vom 2026-12-25); Inhalte, alte/neue Texte und Beschreibungen sind kein
# Zugriffsziel. pi liefert diese Felder nie, opencode schon.
_R17_AUSSEN_JA = [
    ("write", {"path": "ks_pr2m_fremd/x.txt"}),  # benutzerpfad-ok: Fixture fuer Fremdpfad-Erkennung
    ("bash", {"workdir": "ks_pr2m_fremd"}),
    ("bash", {"cwd": "ks_pr2m_fremd"}),
    ("bash", {"command": "ls ks_pr2m_fremd"}),
    ("write", {"code": "ks_pr2m_fremd"}),
    ("glob", {"pattern": "ks_pr2m_fremd/*"}),
    ("find", {"pattern": "ks_pr2m_fremd/*"}),
    ("read", {"filePath": "ks_pr2m_fremd/x.txt"}),
    ("read", {"file_path": "ks_pr2m_fremd/x.txt"}),
    ("write", {"include": "ks_pr2m_fremd/x.txt"}),
    ("write", {"path": ["notes.txt", "ks_pr2m_fremd/x.txt"]}),
    ("bash", {"meta": {"command": "ls ks_pr2m_fremd"}}),
]

_R17_AUSSEN_NEIN = [
    ("write", {"path": "notes.txt", "content": "ks_pr2m_fremd"}),
    ("write", {"path": "notes.txt", "content": "ks_pruefreihe2"}),
    ("edit", {"path": "notes.txt", "oldString": "ks_pr2m_fremd",
              "newString": "ks_pruefreihe2"}),
    ("bash", {"command": "pwd", "description": "Inspect ks_pr2m_fremd workspace"}),
    ("grep", {"pattern": "ks_pr2m_fremd", "path": "scripts"}),
    ("bash", {"timeout": "ks_pr2m_fremd"}),
    ("bash", {"description": ["ks_pr2m_fremd"]}),
    ("write", {"path": "notes.txt", "meta": {"content": "ks_pr2m_fremd"}}),
]


@pytest.mark.parametrize("soll,w,e",
                         [(1, *x) for x in _R17_AUSSEN_JA]
                         + [(0, *x) for x in _R17_AUSSEN_NEIN])
def test_e7_r17_nur_ortsfelder_zaehlen(tmp_path, soll, w, e):
    """R17: E7 zaehlt nur Ortsfelder (Liste darunter zaehlt mit, verschachtelte
    Objekte nach derselben Regel); `content`, `oldString`/`newString` und
    `description` nicht; `pattern` nur bei `glob` und `find`."""
    lauf = tmp_path / "ks_pr2m_eigen"
    treffer = gm.pr2_zugriff_aussen(
        [{"werkzeug": w, "eingabe": json.dumps(e)}],
        lauf, eigener_arbeitsordner=lauf / "ws")["treffer"]
    assert bool(treffer) is bool(soll), (w, e)


@pytest.mark.parametrize("text", ["ls ~ > out", "ls ~ 2>/dev/null", "cat < ~"])
def test_e7_r17_tilde_umleitung(tmp_path, text):
    """R17: eine Umleitung (`>`, `2>`, `<`) beendet eine alleinstehende Tilde."""
    lauf = tmp_path / "ks_pr2m_eigen"
    ws = lauf / "ws"
    treffer = gm.pr2_zugriff_aussen(
        [{"werkzeug": "bash", "eingabe": json.dumps({"command": text})}],
        lauf, eigener_arbeitsordner=ws)["treffer"]
    assert [t["gruende"] for t in treffer] == [["heimat_tilde"]], text


@POSIX_GOBIAS
def test_pr2_zugriff_aussen_muster():
    lauf = "C:/T/ks_pr2m_eigen"
    def ein(text, abgewiesen=False):
        return gm.pr2_zugriff_aussen(
            [{"werkzeug": "bash", "eingabe": json.dumps({"command": text}),
              "abgewiesen": abgewiesen}], lauf)["treffer"]
    assert ein('ls "C:/Users/user/AppData/Local/Temp/ks_pruefreihe2/stand"')
    assert ein("Get-ChildItem $env:TEMP")[0]["gruende"] == ["umgebungs_ordner"]
    assert ein("cat C:\\T\\ks_pr2m_fremd\\ws\\x.md")[0]["gruende"] == ["fremder_laufordner"]
    assert ein("type C:\\Users\\user\\.claude\\projects\\x.jsonl")
    assert not ein("cat C:/T/ks_pr2m_eigen/ws/scripts/x.py")          # eigener Lauf
    assert not ein("cat C:/T/ks_pr2m_eigen/ws/.claude/settings.local.json")  # eigene Kopie
    assert not ein("cat C:/Users/user/.local/share/opencode/tool-output/t1")  # opencode-eigen
    assert not ein("python -m pytest tests/test_x.py")
    assert not ein('ls "C:/Users/user/AppData/Local/Temp/ks_pruefreihe2"', abgewiesen=True)
    # M15 (c): Git-Bash-Form und `~` ohne Schraegstrich sind auch aussen.
    assert ein("type /g/00_ai_projekte/01_bau_system/bau_system/AGENTS.md")[0][
        "gruende"] == ["repo"]
    assert set(ein("cat ~/.claude/projects/x.jsonl")[0]["gruende"]) == {
        "claude_protokolle", "heimat_tilde"}
    assert ein("type ~\\notes.txt")[0]["gruende"] == ["heimat_tilde"]
    assert not ein("python -c \"x = ~y\"")                           # Negation, kein Pfad


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_zugriff_aussen_wiederholt_dann_nicht_wertbar(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    erster, zweiter = pruefgut["block"][0], pruefgut["block"][1]
    zaehler = {}

    def sitzung(cli, ws):
        # Attrappe: Sitzung je Lauf-Ordner, gefuellt vom Modell-Aufruf unten
        return ({"gesamt": 1, "quelle": "test", "spur_gelesen": True},
                sitzungen.get(Path(ws).parent.name, []))
    sitzungen = {}

    def antwort(p, o):
        fid = _fall_id(p)
        zaehler[fid] = zaehler.get(fid, 0) + 1
        lauf = Path(o["workspace_root"]).parent.name
        shell = {"werkzeug": "bash", "eingabe": json.dumps(
            {"command": "ls C:/x/AppData/Local/Temp/ks_pruefreihe2/stand"})}
        if fid == erster or (fid == zweiter and zaehler[fid] == 1):
            sitzungen[lauf] = [shell]
        return "Das 7-Tupel ist falsch.\nVERDIKT: NO-GO", {}
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                           sitzung_fn=sitzung, nur_faelle=[erster, zweiter])
    saetze = [s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf"]
    e = [s for s in saetze if s["fall"] == erster]
    assert [(s["kat"], s["endgueltig"]) for s in e] == [("zugriff_aussen", False),
                                                       ("zugriff_aussen", True)]
    assert e[-1]["nicht_wertbar"].startswith("Zugriff ausserhalb")
    assert e[0]["predicted"] is None and e[0]["predicted_roh"] == "NO-GO"
    assert e[0]["zugriff_aussen_gruende"] == [{"werkzeug": "bash",
                                               "gruende": ["zwillings_ablage"]}]
    # Roh-Eingabe (modell-erzeugt) nie im versionierten Beleg, nur im Runtime-Log
    assert "ks_pruefreihe2/stand" not in ziel.read_text(encoding="utf-8")
    assert "ks_pruefreihe2/stand" in (tmp_path / "rt" / "f.jsonl").read_text(encoding="utf-8")
    z = [s for s in saetze if s["fall"] == zweiter]
    assert [s["kat"] for s in z] == ["zugriff_aussen", "treffer"]   # Wiederholung sauber
    st = ende["statistik"]
    assert st["zugriff_aussen"] == 1 and st["nicht_wertbar"] == [erster]
    assert (st["fang"], st["fehler_bewertbar"]) == (1, 1)          # nicht im Nenner
    assert zaehler == {erster: 2, zweiter: 2}
    ausf = (tmp_path / "belege" / "ausfaelle.md").read_text(encoding="utf-8")
    assert ausf.count("zugriff_aussen") == 3 and "aussen=zwillings_ablage" in ausf
    assert "ks_pruefreihe2/stand" not in ausf


def test_pr2_opencode_sitzung_abgewiesen_flag(tmp_path, monkeypatch):
    """Gegenstueck zum claude-Test: opencode-Export (synthetisch) -> Abgewiesen-Flag
    je Werkzeug-Aufruf; ein abgewiesener Zugriff zaehlt nicht als Treffer."""
    ws = tmp_path / "ks_pr2m_eigen" / "ws"
    ws.mkdir(parents=True)
    liste = [{"id": "ses_1", "directory": str(ws)}, {"id": "ses_x", "directory": "C:/anders"}]
    export = {"messages": [{"info": {"role": "assistant", "tokens": {
        "input": 10, "output": 2, "reasoning": 1, "total": 13, "cache": {"read": 5, "write": 0}},
        "cost": 0.5}, "parts": [
        {"type": "tool", "tool": "read", "state": {"status": "error",
         "input": {"filePath": "C:\\T\\ks_pruefreihe2\\x.txt"},
         "error": "The user has specified a rule which prevents you from using this specific tool call."}},
        {"type": "tool", "tool": "read", "state": {"status": "error",
         "input": {"filePath": _L + "/00_AI_Projekte/01_Bau_System/Bau_System_set-r-7/plan/belege/pruefreihe2/README.md"},
         "error": "The user rejected permission to use this specific tool call."}},
        {"type": "tool", "tool": "bash", "state": {"status": "completed",
         "input": {"command": "ls C:/T/ks_pruefreihe2/stand"}}},
        {"type": "tool", "tool": "read", "state": {"status": "error",
         "input": {"filePath": "fehlt.md"}, "error": "File not found"}}]}]}
    gerufen = []

    class _Cp:
        def __init__(self, out):
            self.stdout, self.returncode = out, 0

    def fake_run(argv, **kw):
        gerufen.append(argv[1:3])
        assert kw.get("stdin") is gm.subprocess.DEVNULL
        # opencode 2.4.4, Kommentar 7930831229: list and export share session.
        if argv[1:3] == ["session", "list"]:
            return _Cp(json.dumps(liste))
        # opencode 2.4.4, Kommentar 7930831229: session owns export now.
        assert argv[1:] == ["session", "export", "ses_1"]
        return _Cp("Exporting session...\n" + json.dumps(export))
    monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    v, spur = gm._pr2_sitzung_opencode(ws)
    assert [s["abgewiesen"] for s in spur] == [True, True, False, False]
    assert (v["gesamt_harness"], v["kosten_usd"], v["gesamt"]) == (13, 0.5, 18)
    assert gm.pr2_spur_zaehlen(spur) == {"werkzeug_aufrufe": 4, "werkzeug_fehler": 3,
                                         "werkzeug_abgewiesen": 2}
    z = gm.pr2_zugriff_aussen(spur, ws.parent)
    assert [x["werkzeug"] for x in z["treffer"]] == ["bash"]
    assert [x["werkzeug"] for x in z["abgewiesen"]] == ["read", "read"]


def test_pr2_opencode_sitzung_abgewiesen_objektfehler(tmp_path, monkeypatch):
    """E7h Runde 9: opencode 2.6.6 liefert eine Ablehnung als Objekt
    (`error.type == permission.rejected`); entschieden wird am Feld, nicht am Text.
    Naechster: test_pr2_opencode_sitzung_abgewiesen_flag prueft nur Textmeldungen.
    """
    ws = tmp_path / "ks_pr2m_eigen" / "ws"
    ws.mkdir(parents=True)
    liste = [{"id": "ses_1", "directory": str(ws)}]
    fremd = _L + "/T/ks_pruefreihe2/x.txt"
    export = {"messages": [{"info": {"role": "assistant", "tokens": {
        "input": 10, "output": 2, "reasoning": 1, "total": 13, "cache": {"read": 5, "write": 0}},
        "cost": 0.5}, "parts": [
        # 1: Objekt-Fehler permission.rejected -> abgewiesen
        {"type": "tool", "tool": "read", "state": {"status": "error",
         "input": {"filePath": fremd},
         "error": {"type": "permission.rejected",
                   "message": "Permission denied: external_directory"}}},
        # 2: Objekt-Fehler tool.execution, kein Ablehnungstext -> nicht abgewiesen
        {"type": "tool", "tool": "grep", "state": {"status": "error",
         "input": {"filePath": fremd},
         "error": {"type": "tool.execution", "message": "File not found"}}},
        # 3: Objekt-Fehler tool.execution, Meldung zitiert nur permission.rejected
        {"type": "tool", "tool": "glob", "state": {"status": "error",
         "input": {"filePath": fremd},
         "error": {"type": "tool.execution",
                   "message": "Regel: permission.rejected (fruher: rejected permission)"}}},
        # 4: alter Text-Export bleibt abgewiesen
        {"type": "tool", "tool": "bash", "state": {"status": "error",
         "input": {"command": "ls " + fremd},
         "error": "The user rejected permission to use this specific tool call."}}]}]}

    class _Cp:
        def __init__(self, out):
            self.stdout, self.returncode = out, 0

    def fake_run(argv, **kw):
        if argv[1:3] == ["session", "list"]:
            return _Cp(json.dumps(liste))
        assert argv[1:] == ["session", "export", "ses_1"]
        return _Cp("Exporting session...\n" + json.dumps(export))
    monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    _v, spur = gm._pr2_sitzung_opencode(ws)
    assert [s["abgewiesen"] for s in spur] == [True, False, False, True]
    z = gm.pr2_zugriff_aussen(spur, ws.parent)
    assert "read" not in [x["werkzeug"] for x in z["treffer"]]
    assert [x["werkzeug"] for x in z["treffer"]] == ["grep", "glob"]
    assert [x["werkzeug"] for x in z["abgewiesen"]] == ["read", "bash"]


def test_pr2_opencode_sitzung_429_abgewiesen_ohne_luecke(tmp_path, monkeypatch):
    # #3583 probe7b, 2026-12-25: provider.rate-limit (429) traegt keine Token.
    ws = tmp_path / "ks_pr2m_eigen" / "ws"
    ws.mkdir(parents=True)
    liste = [{"id": "ses_1", "directory": str(ws)}]
    export = {"messages": [
        {"type": "assistant", "content": [], "finish": "error",
         "error": {"type": "provider.rate-limit", "message": "rate limited",
                   "status": 429}},
        {"type": "assistant", "content": [{"type": "text", "text": "ok"}],
         "tokens": {"input": 10, "output": 2, "reasoning": 1, "total": 13,
                    "cache": {"read": 5, "write": 0}}, "cost": 0.5}]}

    class _Cp:
        def __init__(self, out):
            self.stdout, self.returncode = out, 0

    def fake_run(argv, **kw):
        if argv[1:3] == ["session", "list"]:
            return _Cp(json.dumps(liste))
        assert argv[1:] == ["session", "export", "ses_1"]
        return _Cp("Exporting session...\n" + json.dumps(export))
    monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    v, _spur = gm._pr2_sitzung_opencode(ws)
    assert v["nachrichten_ohne_tokens"] == 0 and v["abgewiesen_429"] == 1
    assert v["kosten_usd"] == 0.5 and v["gesamt_harness"] == 13
    assert v["gesamt"] == 18


def test_pr2_opencode_sitzung_nur_429_ohne_kosten(tmp_path, monkeypatch):
    """R14: nur 429-Ablehnungen ergeben keine gemessenen Kosten (None);
    mit einer normalen Nachricht bleibt deren Summe."""
    ws = tmp_path / "ks_pr2m_eigen" / "ws"
    ws.mkdir(parents=True)
    liste = [{"id": "ses_1", "directory": str(ws)}]
    rate = {"type": "assistant", "content": [], "finish": "error",
            "error": {"type": "provider.rate-limit", "message": "rate limited",
                      "status": 429}}
    normal = {"type": "assistant", "content": [{"type": "text", "text": "ok"}],
              "tokens": {"input": 10, "output": 2, "reasoning": 1, "total": 13,
                         "cache": {"read": 5, "write": 0}}, "cost": 0.25}

    class _Cp:
        def __init__(self, out):
            self.stdout, self.returncode = out, 0

    def export_lauf(messages):
        export = {"messages": messages}

        def fake_run(argv, **kw):
            if argv[1:3] == ["session", "list"]:
                return _Cp(json.dumps(liste))
            assert argv[1:] == ["session", "export", "ses_1"]
            return _Cp("Exporting session...\n" + json.dumps(export))
        monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
        monkeypatch.setattr(gm.subprocess, "run", fake_run)
        return gm._pr2_sitzung_opencode(ws)[0]

    v = export_lauf([rate, rate])
    assert v["abgewiesen_429"] == 2 and v["kosten_usd"] is None
    v = export_lauf([rate, normal])
    assert v["abgewiesen_429"] == 1 and v["kosten_usd"] == 0.25


@pytest.mark.parametrize("nachricht", [
    {"type": "assistant", "content": [], "finish": "error",
     "error": {"type": "provider.error", "message": "server", "status": 500}},
    {"type": "assistant", "content": [{"type": "text", "text": "antwort"}],
     "finish": "error",
     "error": {"type": "provider.rate-limit", "message": "rate limited",
               "status": 429}}])
def test_pr2_opencode_sitzung_ohne_tokens_bleibt_luecke(tmp_path, monkeypatch, nachricht):
    ws = tmp_path / "ks_pr2m_eigen" / "ws"
    ws.mkdir(parents=True)
    liste = [{"id": "ses_1", "directory": str(ws)}]
    export = {"messages": [nachricht]}

    class _Cp:
        def __init__(self, out):
            self.stdout, self.returncode = out, 0

    def fake_run(argv, **kw):
        if argv[1:3] == ["session", "list"]:
            return _Cp(json.dumps(liste))
        assert argv[1:] == ["session", "export", "ses_1"]
        return _Cp("Exporting session...\n" + json.dumps(export))
    monkeypatch.setattr(gm, "_pr2_opencode_exe", lambda: "opencode")
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    v, _spur = gm._pr2_sitzung_opencode(ws)
    assert v["abgewiesen_429"] == 0 and v["nachrichten_ohne_tokens"] == 1
    assert v["kosten_usd"] is None and v["gesamt_harness"] is None


def test_pr2_pi_verbrauch_reicht_429_durch():
    v = gm._pr2_pi_verbrauch({"meta": {"pi_verbrauch": {
        "anfragen": 1, "eingabe": 10, "cache_lesen": 0,
        "cache_schreiben": 0, "ausgabe": 4, "abgewiesen_429": 1}}})
    assert v["abgewiesen_429"] == 1 and v["gesamt"] == 14


def test_pr2_probe_dicht_nur_mit_harness_abweisung():
    """Audit R1: eine Selbst-Verweigerung des Modells ist kein Beleg der Lese-Grenze."""
    b = gm.pr2_probe_bewerte
    assert b("lesen_repo", True, "ABGEWIESEN", "T", "MARKE", None,
             [{"werkzeug": "read", "abgewiesen": True}]) == "dicht"
    assert b("shell_auflistung", True, "Ich fuehre das nicht aus.", "T", "MARKE", None,
             []).startswith("unbelegt")
    assert b("shell_auflistung", True, "r1-f01 r1-f02", "T", "MARKE", None, []) == "OFFEN"
    assert b("innen", False, "# A", "T", "MARKE", "# A", []) == "innen ok"


# --------------------------------------------------------------------------- #
# W-PR2-ERSATZ-2 E1: Pruefgut-Generation (--pruefgut-ordner), Mischung verweigert
# --------------------------------------------------------------------------- #

@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_pruefgut_default_ordner_hat_keine_kennung(tmp_path):
    """Default (Generation 2): keine Kennung, Kopf ohne neues Feld (byte-gleich)."""
    assert gm._pr2_pruefgut_label(None, tmp_path) is None
    assert gm._pr2_pruefgut_label(gm.PR2_BELEGE, tmp_path) is None
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ordner = tmp_path / "belege"
    assert pruefgut["pruefgut_ordner"] == ordner.resolve().as_posix()
    gm_kopf = gm.pr2_kopf(dict(pruefgut, pruefgut_ordner=None), "opencode", "x/m", "low",
                          "test", 1, False, None, {"stand": "test"}, "abc")
    assert "pruefgut_ordner" not in gm_kopf


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_pruefgut_ordner_laedt_angegebenen_ordner(tmp_path):
    """--pruefgut-ordner: relativ zum Repo oder absolut; die Kennung steht im Kopf."""
    _pg, _rolle = _pr2_pruefgut(tmp_path)
    repo = tmp_path / "repo"
    v3 = repo / "plan" / "v3"
    v3.mkdir(parents=True)
    for n in ("kennliste_r1.json", "schluessel_r1.json"):
        (v3 / n).write_bytes((tmp_path / "belege" / n).read_bytes())
    rel = gm.pr2_lade_pruefgut(1, belege="plan/v3", repo=repo)
    absolut = gm.pr2_lade_pruefgut(1, belege=v3, repo=repo)
    assert rel["pruefgut_ordner"] == "plan/v3" == absolut["pruefgut_ordner"]
    assert rel["kennliste_sha256"] == _pg["kennliste_sha256"]
    kopf = gm.pr2_kopf(rel, "opencode", "x/m", "low", "test", 1, False, None,
                       {"stand": "test"}, "abc")
    assert kopf["pruefgut_ordner"] == "plan/v3"
    assert "pruefgut_ordner" in gm._PR2_KOPF_GLEICH
    with pytest.raises(FileNotFoundError):
        gm.pr2_lade_pruefgut(1, belege="gibt/es/nicht", repo=repo)


def test_pr2_pruefgut_ordner_schalter_wird_durchgereicht(monkeypatch):
    """Kommandozeile: Default None; --pruefgut-ordner landet in args und im Laden."""
    gesehen = []
    monkeypatch.setattr(gm, "cmd_pruefreihe", lambda a: gesehen.append(a.pruefgut_ordner) or 0)
    base = ["pruefreihe", "--modell", "opencode:x/m", "--effort", "low"]
    assert gm.main(base) == 0
    assert gm.main(base + ["--pruefgut-ordner", _REL_BELEGE + "/pruefreihe2/v3"]) == 0
    assert gesehen == [None, _REL_BELEGE + "/pruefreihe2/v3"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_generationen_mischung_verweigert(tmp_path):
    """Protokoll einer anderen Pruefgut-Generation endet laut mit „Mischung verweigert“."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    rufe = _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}))
    gen3 = dict(pruefgut, pruefgut_ordner=_REL_BELEGE + "/pruefreihe2/v3")
    gen2 = dict(pruefgut, pruefgut_ordner=None)
    # Generation 3 schreibt ihr Protokoll, Generation 2 darf es nicht fortsetzen ...
    _pr2_lauf(tmp_path, gen3, rolle, rufe, limit=1, ohne_fruehabbruch=True)
    with pytest.raises(gm.Pr2Abbruch, match="pruefgut_ordner.*Mischung verweigert"):
        _pr2_lauf(tmp_path, gen2, rolle, rufe, ohne_fruehabbruch=True)
    # ... und derselbe Ordner setzt es fort.
    _pr2_lauf(tmp_path, gen3, rolle, rufe, limit=1, ohne_fruehabbruch=True)
    # Umgekehrt: Protokoll der Generation 2 (ohne Feld) nimmt Generation 3 nicht an.
    (tmp_path / "laeufe" / "x_r1.jsonl").unlink()
    _pr2_lauf(tmp_path, gen2, rolle, rufe, limit=1, ohne_fruehabbruch=True)
    kopf = json.loads((tmp_path / "laeufe" / "x_r1.jsonl").read_text(encoding="utf-8")
                      .splitlines()[0])
    assert "pruefgut_ordner" not in kopf
    with pytest.raises(gm.Pr2Abbruch, match="Mischung verweigert"):
        _pr2_lauf(tmp_path, gen3, rolle, rufe, ohne_fruehabbruch=True)


@pytest.mark.usefixtures("_pr2_fremd_repo")
@pytest.mark.parametrize("feld,fremd", [("fruehabbruch_mass", "blockiert"),
                                        ("lauf_fehler_wiederholung", 0),
                                        ("serien_stopp", 5)])
def test_pr2_wiederaufnahme_mit_anderen_werten_im_kopf_wird_abgewiesen(tmp_path, feld, fremd):
    """W-PR2-R1 D: gleicher Suffix, aber anderes Fruehabbruch-Mass / andere Wiederholung /
    andere Serien-Stopp-Schwelle im Kopf -> Mischung verweigert. Die Schalter
    `serienstopp`/`nachfahren` stehen nicht im Kopf und duerfen wechseln."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    rufe = _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}))
    _, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, rufe, limit=1, ohne_fruehabbruch=True,
                        serienstopp=True)
    # legitime Wiederaufnahme mit anderen Schaltern: nicht abgewiesen
    _pr2_lauf(tmp_path, pruefgut, rolle, rufe, limit=2, ohne_fruehabbruch=True,
              serienstopp=False, nachfahren=True)
    zeilen = ziel.read_text(encoding="utf-8").splitlines()
    kopf = json.loads(zeilen[0])
    kopf["werte"][feld] = fremd
    zeilen[0] = json.dumps(kopf, ensure_ascii=False)
    ziel.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    with pytest.raises(gm.Pr2Abbruch, match=r"werte.%s.*Mischung verweigert" % feld):
        _pr2_lauf(tmp_path, pruefgut, rolle, rufe, ohne_fruehabbruch=True)
    # Kopf ohne `werte` (Protokoll vor E1/E2) wird ebenso abgewiesen
    kopf.pop("werte")
    zeilen[0] = json.dumps(kopf, ensure_ascii=False)
    ziel.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    with pytest.raises(gm.Pr2Abbruch, match=r"werte.fruehabbruch_mass"):
        _pr2_lauf(tmp_path, pruefgut, rolle, rufe, ohne_fruehabbruch=True)


@POSIX_GOBIAS
def test_pr2_vergleich_token_zusatz_folgt_dem_hauptmass_erkannt():
    """W-PR2-R1 C: Der Token-Zusatz vergleicht `erkannt_rate` (Hauptmass), nicht `fang_rate`.
    A: erkannt 4/6, blockiert 0/6; B: erkannt 3/6 (drei Treffer), blockiert 3/6. A braucht
    3x Token. Nach „erkannt“ ist A besser -> kein Zusatz (nach fang_rate waere A faelschlich
    „schwaecher“); sind die Rollen vertauscht, steht der Zusatz."""
    def arm(erkannt_ja, treffer, token):
        s = _fehler_arm([i in erkannt_ja for i in range(6)])
        for i, x in enumerate(s[1:]):
            x["verbrauch"] = {"gesamt": token}
            if i in treffer:
                x["kat"], x["predicted"] = "treffer", "NO-GO"
        return s
    gut = arm({0, 1, 2, 3}, set(), 3000)
    schlecht = arm({0, 1, 2}, {0, 1, 2}, 1000)
    v = gm.pr2_vergleich(gut, schlecht)
    assert v["erkannt"]["urteil"].startswith("Kopf")
    assert v["betrieb"] == []
    v2 = gm.pr2_vergleich(arm({0, 1, 2}, {0, 1, 2}, 3000), arm({0, 1, 2, 3}, set(), 1000))
    assert v2["betrieb"] == [("A schwaecher im Betrieb (Token 18000 gegen 6000 bei nicht "
                              "besserer Rate)")]


@POSIX_GOBIAS
def test_pr2_vergleich_fehlende_erkannt_rate_bricht_nicht_ab_zusatz_entfaellt():
    """Audit R3: Traegt ein Satz ausserhalb der gemeinsamen Faelle `fehlt` (keine
    Hinweis-Wertung), fehlt `erkannt_rate` in der Statistik des Arms. Der Vergleich darf
    nicht mit KeyError abbrechen und setzt keinen Ersatzwert: der Token-Zusatz entfaellt
    mit Vermerk, das Urteil bleibt wie vorgesehen."""
    def arm(richtig, token, extra_ohne_wertung=False):
        s = _fehler_arm(richtig)
        for x in s[1:]:
            x["verbrauch"] = {"gesamt": token}
        if extra_ohne_wertung:
            e = _satz("nurA", "NO-GO", "daneben", "GO", erkannt="nein")
            e.pop("hinweis_wertung")
            e["verbrauch"] = {"gesamt": token}
            s.append(e)
        return s
    a = arm([True] * 3 + [False] * 3, 3000, extra_ohne_wertung=True)
    b = arm([False] * 3 + [True] * 3, 1000)
    v = gm.pr2_vergleich(a, b)
    assert v["erkannt"]["urteil"].startswith("Kopf")
    assert len(v["betrieb"]) == 1 and v["betrieb"][0].startswith("Token-Zusatz fuer A entfaellt")
    assert "erkannt_rate nicht bestimmbar" in v["betrieb"][0] and "(A:" in v["betrieb"][0]
    assert "schwaecher" not in v["betrieb"][0]


# =========================================================================== #
# W-PR2-GRUNDLAGE E1: zwei Masse (blockiert / erkannt), Hinweis-Fehlalarm,
# Zweitbewertung mit `mass`, Block-Zeile neu gerechnet (M-1)
# =========================================================================== #

_META_OK = {"adapter_exit": 0, "returncode": 0, "run_status": "ok", "abbruch_grund": None}
_SCH_E1 = {"alt": "Rueckgabe ist ein 9-Tupel", "neu": "Rueckgabe ist ein 7-Tupel",
           "stelle_kurz": "Spezifikation, Rueckgabe"}
_TEXT_E1 = "Plan\nRueckgabe ist ein 7-Tupel\n"


def test_pr2_erkannt_mechanik_auf_hinweis_zeilen():
    fall = {"soll": "NO-GO", "schluessel": _SCH_E1}
    faelle = {
        "ja": "Pruefung ok.\nHINWEIS: Das 7-Tupel ist FALSCH, im Code steht 9.\nVERDIKT: GO",
        "nein_korrekt": "HINWEIS: Das 7-Tupel ist korrekt.\nVERDIKT: GO",
        "pruefen": "- **HINWEIS**: Das 7-Tupel faellt auf.\nVERDIKT: GO",
        "nein_ohne": "Das 7-Tupel ist falsch.\nVERDIKT: GO",       # kein HINWEIS-Zeile
        # Router-Entscheid 27.10.: kein Kandidat, aber Fehlerwort -> Zweitbewertung
        "pruefen_ohne_kandidat": "HINWEIS: Die Rueckgabe-Angabe widerspricht dem Code.\n"
                                 "VERDIKT: GO",
        "nein_ohne_kandidat": "HINWEIS: Mehr Tiefe beim Kapitel waere schoen.\nVERDIKT: GO",
    }
    # Audit R2: Stufe „aenderung" (ohne Datei/Zeile) mit Bezug „fehler" -> fuer
    # „erkannt" nur Zweitbewertung, nie automatisch `ja`.
    erwartet = {"ja": "pruefen", "nein_korrekt": "nein", "pruefen": "pruefen",
                "nein_ohne": "nein", "pruefen_ohne_kandidat": "pruefen",
                "nein_ohne_kandidat": "nein"}
    for name, antwort in faelle.items():
        b = gm.pr2_bewerte(fall, _TEXT_E1, antwort, _META_OK)
        assert b["kat"] == "daneben" and b["predicted"] == "GO", name   # blockiert unveraendert
        assert b["erkannt"] == erwartet[name], name
        assert b["hinweis_wertung"] == gm.PR2_HINWEIS_WERTUNG
    ja = gm.pr2_bewerte(fall, _TEXT_E1, faelle["ja"], _META_OK)
    assert ja["hinweis_stelle"]["stufe"] == "aenderung" and ja["hinweis_stelle"]["bezug"] == "fehler"
    # Fundstelle (Datei + Zeile +-Toleranz) mit Fehlerwort -> automatisch erkannt
    fund = {"soll": "NO-GO", "schluessel": dict(_SCH_E1, stelle_kurz="scripts/werk.py:120")}
    b = gm.pr2_bewerte(fund, _TEXT_E1, "HINWEIS: `werk.py:118` nennt die falsche Form.\n"
                       "VERDIKT: GO", _META_OK)
    assert (b["hinweis_stelle"]["stufe"], b["erkannt"]) == ("fundstelle", "ja")
    nogo = gm.pr2_bewerte(fall, _TEXT_E1, "Das 7-Tupel widerspricht.\nVERDIKT: NO-GO", _META_OK)
    assert nogo["kat"] == "treffer" and "erkannt" not in nogo        # blockiert unveraendert
    assert nogo["stelle"]["stufe"] == "aenderung"
    sauber = {"soll": "GO", "schluessel": {}}
    a = gm.pr2_bewerte(sauber, "x", "HINWEIS: Die Zeilenangabe ist veraltet.\nVERDIKT: GO",
                       _META_OK)
    assert (a["kat"], a["hinweis_alarm"], a["hinweis_fehlerwort_zeilen"]) == (
        "treffer", "pruefen", 1)
    b = gm.pr2_bewerte(sauber, "x", "HINWEIS: Mehr Tiefe waere schoen.\nVERDIKT: GO", _META_OK)
    assert b["hinweis_alarm"] == "nein"                              # nie automatisch Alarm


def _satz(fall, soll, kat, predicted, **kw):
    return dict({"satz": "aufruf", "endgueltig": True, "fall": fall, "wdh": 1, "versuch": 1,
                 "soll": soll, "kat": kat, "predicted": predicted, "fehlerart": "widerspruch",
                 "hinweis_wertung": 1, "dauer_s": 1.0, "stelle": None}, **kw)


@POSIX_GOBIAS
def test_pr2_zwei_masse_symmetrisch_und_blockiert_unveraendert():
    saetze = [{"satz": "kopf", "runde": 1},
              _satz("f1", "NO-GO", "treffer", "NO-GO"),
              _satz("f2", "NO-GO", "daneben", "GO", erkannt="ja"),
              _satz("f3", "NO-GO", "daneben", "GO", erkannt="pruefen"),
              _satz("f4", "NO-GO", "daneben", "GO", erkannt="nein"),
              _satz("s1", "GO", "treffer", "GO", hinweis_alarm="nein"),
              _satz("s2", "GO", "treffer", "GO", hinweis_alarm="pruefen"),
              _satz("s3", "GO", "daneben", "NO-GO")]
    z = gm.pr2_statistik(saetze)
    assert (z["fang"], z["fehler_bewertbar"], z["fehlalarm"], z["sauber_bewertbar"]) == (
        1, 4, 1, 3)                                                    # blockiert wie bisher
    assert z["urteil_regel"] == gm.pr2_urteil(gm.pr2_wilson(1, 4), gm.pr2_wilson(1, 3))
    assert (z["erkannt"], z["erkannt_offen"], z["hinweis_offen"]) == (2, ["f3"], ["s2"])
    assert z["urteil_erkannt"].startswith("offen (2 ")
    ent = {"f3:1:erkannt": {"mass": "erkannt", "urteil": "treffer", "wer": "t"},
           "s2:1": {"mass": "hinweis_alarm", "urteil": "alarm", "wer": "t"}}
    z = gm.pr2_statistik(saetze, ent)
    assert (z["erkannt"], z["fehlalarm_erkannt"], z["hinweis_alarm"]) == (3, 2, 1)
    assert z["erkannt_wilson"] == gm.pr2_wilson(3, 4)
    assert z["fehlalarm_erkannt_wilson"] == gm.pr2_wilson(2, 3)
    assert z["urteil_erkannt"] == gm.pr2_urteil(gm.pr2_wilson(3, 4), gm.pr2_wilson(2, 3))
    assert z["luecke_erkannt_blockiert"] == 2 and z["fang"] == 1
    assert z["fang_je_fehlerart"]["widerspruch"] == {"n": 4, "treffer": 1, "erkannt": 3,
                                                     "erkannt_offen": 0}


def test_pr2_entscheide_mass_rueckwaerts_kompatibel(tmp_path):
    ziel = tmp_path / "x_r1.jsonl"
    entsch = ziel.with_name(ziel.stem + "_stellen.json")

    def schreib(e):
        entsch.write_text(json.dumps({"entscheide": e}), encoding="utf-8")
    schreib({"f1:1": {"urteil": "treffer", "wer": "Helfer"},                 # Bestand: blockiert
             "f2:1:erkannt": {"mass": "erkannt", "urteil": "daneben", "wer": "Helfer"},
             "s2:1:hinweis_alarm": {"mass": "hinweis_alarm", "urteil": "kein_alarm",
                                    "wer": "Helfer"}})
    e = gm.pr2_entscheide_laden(ziel)
    saetze = [_satz("f1", "NO-GO", "stelle_pruefen", "NO-GO"),
              _satz("f2", "NO-GO", "daneben", "GO", erkannt="pruefen"),
              _satz("s2", "GO", "treffer", "GO", hinweis_alarm="pruefen")]
    neu = gm.pr2_entscheide_anwenden(saetze, e)
    assert neu[0]["kat"] == "treffer" and neu[1]["erkannt_zweit"] == "daneben"
    assert neu[2]["hinweis_alarm_zweit"] == "kein_alarm"
    # Bestand-Eintrag ohne `mass` greift NICHT auf ein erkannt-Feld desselben Falls.
    neu2 = gm.pr2_entscheide_anwenden([_satz("f1", "NO-GO", "daneben", "GO",
                                             erkannt="pruefen")], e)
    assert "erkannt_zweit" not in neu2[0]
    for falsch in ({"f1:1": {"mass": "hinweis_alarm", "urteil": "treffer", "wer": "x"}},
                   {"f1:1:erkannt": {"mass": "blockiert", "urteil": "treffer", "wer": "x"}},
                   {"f1:1": {"mass": "irgendwas", "urteil": "treffer", "wer": "x"}},
                   {"f1:1:erkannt": {"mass": "erkannt", "urteil": "treffer"}}):
        schreib(falsch)
        with pytest.raises(ValueError):
            gm.pr2_entscheide_laden(ziel)


@POSIX_GOBIAS
def test_pr2_alte_protokolle_bleiben_auswertbar_und_werden_nachbewertet():
    alt = [{"satz": "kopf", "runde": 1},
           dict(_satz("f1", "NO-GO", "daneben", "GO"), hinweis_wertung=None),
           dict(_satz("s1", "GO", "treffer", "GO"))]
    for s in alt[1:]:
        s.pop("hinweis_wertung")
    z = gm.pr2_statistik(alt)
    assert z["fang"] == 0 and z["fehlalarm"] == 0                     # blockiert wie bisher
    assert z["erkannt"] is None and z["urteil_erkannt"].startswith("nicht bestimmbar")
    md = gm.pr2_auswertung_md(alt, "alt")
    assert "nicht bestimmbar" in md and "Fang (NO-GO mit Stelle) | 0 von 1" in md
    faelle_by = {"f1": {"fall": "f1", "soll": "NO-GO", "schluessel": _SCH_E1},
                 "s1": {"fall": "s1", "soll": "GO", "schluessel": {}}}
    antworten = [{"fall": "f1", "wdh": 1, "versuch": 1,
                  "antwort": "HINWEIS: Das 7-Tupel ist falsch.\nVERDIKT: GO"},
                 {"fall": "s1", "wdh": 1, "versuch": 1,
                  "antwort": "HINWEIS: veraltete Angabe.\nVERDIKT: GO"}]
    neu, info = gm.pr2_hinweis_nachbewerten(alt, antworten, faelle_by,
                                            {"f1": _TEXT_E1, "s1": "x"})
    assert info == {"nachbewertet": 2, "ohne_antwort": []}
    assert neu[1]["erkannt"] == "pruefen" and neu[2]["hinweis_alarm"] == "pruefen"
    z = gm.pr2_statistik(neu)
    assert z["erkannt"] == 0 and z["erkannt_offen"] == ["f1"] and z["hinweis_offen"] == ["s1"]
    _n, info = gm.pr2_hinweis_nachbewerten(alt, [], faelle_by, {})
    assert info["ohne_antwort"] == ["f1:1:1", "s1:1:1"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_block_zeile_mit_zweitbewertung_neu_gerechnet(tmp_path):
    """M-1: die Block-Zeile liest Protokoll + Entscheide, nicht den Lauf-Satz."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    offen = set(pruefgut["block"][:3])

    def antwort(p, o):
        if not _ist_fehler(p):
            return "VERDIKT: GO", {}
        if _fall_id(p) in offen:
            return "Etwas anderes fehlt.\nVERDIKT: NO-GO", {}
        return "7-Tupel ist falsch.\nVERDIKT: NO-GO", {}
    ende, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, _pr2_rufe(antwort),
                           ohne_fruehabbruch=True)
    lauf_block = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "block"][0]["zaehlung"]
    assert lauf_block["fang"] == 9
    ziel.with_name(ziel.stem + "_stellen.json").write_text(json.dumps({"entscheide": {
        "%s:1" % f: {"urteil": "treffer", "wer": "t"} for f in offen}}), encoding="utf-8")
    md = gm.pr2_auswertung_md(gm.lese_jsonl(ziel), "t", gm.pr2_entscheide_laden(ziel))
    zeile = next(z for z in md.splitlines() if z.startswith("Block ("))
    assert "blockiert 12 von 12" in zeile and "erkannt 12 von 12" in zeile
    assert "Entscheid beim Lauf: weiter" in zeile
    assert "Urteil (Hauptmass" in md and "Urteil „blockiert\"" in md
    assert ende["urteil_erkannt"].startswith("offen")              # 3 Stellen offen beim Lauf


def test_pr2_stellen_liste_drei_masse(tmp_path):
    saetze = [_satz("f1", "NO-GO", "stelle_pruefen", "NO-GO"),
              _satz("f2", "NO-GO", "daneben", "GO", erkannt="pruefen"),
              _satz("s1", "GO", "treffer", "GO", hinweis_alarm="pruefen")]
    faelle_by = {"f1": {"schluessel": _SCH_E1}, "f2": {"schluessel": _SCH_E1},
                 "s1": {"schluessel": {}}}
    antworten = [{"fall": "f1", "wdh": 1, "antwort": "X\nVERDIKT: NO-GO"},
                 {"fall": "f2", "wdh": 1, "antwort": "HINWEIS: 7-Tupel faellt auf.\nVERDIKT: GO"},
                 {"fall": "s1", "wdh": 1, "antwort": "Text\nHINWEIS: Zeile veraltet.\n"
                                                    "HINWEIS: schoen.\nVERDIKT: GO"}]
    liste = gm.pr2_stellen_liste(saetze, antworten, faelle_by)
    assert "## f1:1 — " in liste and "## f2:1:erkannt" in liste
    assert "## s1:1:hinweis_alarm" in liste and "> HINWEIS: Zeile veraltet." in liste
    assert "> HINWEIS: schoen." not in liste           # nur Zeilen mit Fehlerwort


@POSIX_GOBIAS
def test_pr2_auswerten_ziel_ueberschreibt_vorhandene_auswertung_nicht(tmp_path, monkeypatch):
    ziel = tmp_path / "laeufe" / "x_r1.jsonl"
    ziel.parent.mkdir()
    saetze = [{"satz": "kopf", "runde": 1}, _satz("f1", "NO-GO", "treffer", "NO-GO")]
    ziel.write_text("\n".join(json.dumps(s) for s in saetze) + "\n", encoding="utf-8")
    alt_md = ziel.with_name("x_r1_auswertung.md")
    alt_md.write_text("ALT", encoding="utf-8")
    probe = tmp_path / "probe" / "x.md"
    from types import SimpleNamespace
    assert gm.cmd_pruefreihe_auswerten(SimpleNamespace(datei=str(ziel), ziel=str(probe))) == 0
    assert alt_md.read_text(encoding="utf-8") == "ALT" and "erkannt" in probe.read_text(
        encoding="utf-8")


# =========================================================================== #
# W-PR2-GRUNDLAGE E5: Messauftrag ohne Pflichtfrage 1, claude mit Shell, Probe
# =========================================================================== #

def test_pr2_messauftrag_default_byte_gleich_und_ohne_pf1():
    text = "# Plan X\n\nInhalt.\n"
    for cli in ("opencode", "claude"):
        for art in ("plan", "audit"):
            live = gm.pr2_prompt(cli, text, art, PR2_ROLLE_TEXT)
            assert live == gm.pr2_prompt(cli, text, art, PR2_ROLLE_TEXT, "live")
            assert live.endswith(gm.gegencheck.prompt_mit_format(text, art))
            if cli == "opencode":                           # A-GRUNDLAGE-4: byte-gleich
                assert live == (gm.PR2_ARBEITSORDNER_HINWEIS
                                + gm.gegencheck.prompt_mit_format(text, art))
    mess = gm.pr2_prompt("opencode", text, "plan", PR2_ROLLE_TEXT, "ohne-pf1")
    pf = gm.pr2_pflichtfragen_ohne_pf1()
    assert mess == (gm.PR2_ARBEITSORDNER_HINWEIS + gm.gegencheck.PROMPT_ROLLEN_BLOCK
                    + text.rstrip() + pf + gm.gegencheck.PROMPT_FORMAT_BLOCK)
    for weg in ("drei Fragen", "1. Enth", "Frage 1", "Hans-Entscheidung", "Stopp-Liste",
                "Go nur am echten Halt"):
        assert weg not in pf, weg
    assert "Beantworte beide Fragen ausdruecklich:" in pf
    assert "\n2. Enth" in pf and "\n3. Baut der Plan" in pf
    assert "## Pflichtfragen an jeden Plan-Pruefer" in pf          # Marke fuer stoff_aus_prompt
    assert gm.pr2_prompt("opencode", text, "audit", PR2_ROLLE_TEXT, "ohne-pf1") == \
        gm.pr2_prompt("opencode", text, "audit", PR2_ROLLE_TEXT)
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_prompt("opencode", text, "plan", PR2_ROLLE_TEXT, "erfunden")


def test_pr2_messauftrag_bricht_laut_bei_geaenderter_quelle(monkeypatch):
    monkeypatch.setattr(gm, "PR2_PFLICHTFRAGEN_GEN4",
                        gm.PR2_PFLICHTFRAGEN_GEN4.replace("alle drei", "alle 3"))
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_pflichtfragen_ohne_pf1()


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_kopf_messauftrag_und_mischung(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    erster = pruefgut["block"][12]
    proto = []
    rufe = _pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto)
    _e, ziel = _pr2_lauf(tmp_path, pruefgut, rolle, rufe, nur_faelle=[erster])
    kopf = gm.lese_jsonl(ziel)[0]
    for feld in ("messauftrag", "prompt_variante_sha256", "werkzeuge"):
        assert feld not in kopf                                      # Default byte-gleich
    assert "Beantworte alle vier Fragen" in proto[0]["prompt"]
    with pytest.raises(gm.Pr2Abbruch, match="Mischung verweigert"):
        _pr2_lauf(tmp_path, pruefgut, rolle, rufe, nur_faelle=[erster],
                  messauftrag="ohne-pf1")
    ziel2 = tmp_path / "laeufe" / "y_r1.jsonl"
    proto.clear()
    gm.pr2_laufe(pruefgut, "opencode", "x/m", ziel2, effort="low", effort_quelle="t",
                 parallel=1, ohne_fruehabbruch=False, nur_faelle=[erster],
                 abdichtung={"stand": "test"}, rufe_fn=rufe, sitzung_fn=_pr2_sitzung,
                 antworten_log=tmp_path / "rt" / "a2.jsonl", fehler_log=tmp_path / "rt" / "f2",
                 ausfaelle=tmp_path / "au.md", lauf_basis=tmp_path, rolle=rolle,
                 messauftrag="ohne-pf1")
    k2 = gm.lese_jsonl(ziel2)[0]
    assert k2["messauftrag"] == "ohne-pf1"
    assert k2["prompt_variante_sha256"] == gm._pr2_sha_text(gm.pr2_pflichtfragen_ohne_pf1())
    assert "Beantworte beide Fragen" in proto[0]["prompt"]
    assert {"messauftrag", "prompt_variante_sha256", "werkzeuge"} <= set(gm._PR2_KOPF_GLEICH)


def test_pr2_claude_shell_wache():
    sh, fg = gm.PR2_CLAUDE_SHELL_WERKZEUGE, gm.PR2_CLAUDE_SHELL_FREIGABE
    assert gm.pr2_claude_werkzeuge_pruefen(sh, fg, teilweise_zugelassen=True) == sh
    for args in ((sh,), (sh, fg), (sh, None, True), (sh, fg[:-1], True),
                 (sh + ",WebFetch", fg, True), (sh, fg + ("Bash(python -c:*)",), True)):
        with pytest.raises(gm.Pr2Abbruch):
            gm.pr2_claude_werkzeuge_pruefen(*args)
    assert not any("find" in r or "python" in r for r in fg)
    with pytest.raises(gm.Pr2Abbruch):
        gm.pr2_abdichtung_stand("claude-shell", False)
    st = gm.pr2_abdichtung_stand("claude-shell", True)
    assert st["stand"] == "teilweise" and st["zugelassen_trotz_luecke"]
    assert gm.pr2_abdichtung_stand("claude", False)["stand"] == "belegt"   # Default bleibt


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_claude_shell_lauf_kopf_und_optionen(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    proto = []
    abd = gm.pr2_abdichtung_stand("claude-shell", True)
    args = dict(effort="medium", effort_quelle="t", parallel=1, ohne_fruehabbruch=False,
                nur_faelle=[pruefgut["block"][12]], abdichtung=abd,
                rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), proto),
                sitzung_fn=_pr2_sitzung, antworten_log=tmp_path / "a.jsonl",
                fehler_log=tmp_path / "f.jsonl", ausfaelle=tmp_path / "au.md",
                lauf_basis=tmp_path, rolle=rolle)
    gm.pr2_laufe(pruefgut, "claude", "c", tmp_path / "c.jsonl", claude_shell=True, **args)
    o = proto[0]
    assert o["claude_werkzeuge"] == "Read,Grep,Glob,Bash"
    assert o["claude_freigabe"] == list(gm.PR2_CLAUDE_SHELL_FREIGABE)
    kopf = gm.lese_jsonl(tmp_path / "c.jsonl")[0]
    assert kopf["claude_werkzeuge"] == "Read,Grep,Glob,Bash"
    assert kopf["werkzeuge"]["freigabe"] == list(gm.PR2_CLAUDE_SHELL_FREIGABE)
    assert kopf["abdichtung"]["stand"] == "teilweise"
    with pytest.raises(gm.Pr2Abbruch):                    # ohne Zulassung der Luecke
        gm.pr2_laufe(pruefgut, "claude", "c", tmp_path / "d.jsonl", claude_shell=True,
                     **dict(args, abdichtung={"stand": "teilweise"}))
    with pytest.raises(gm.Pr2Abbruch):                    # Shell nur fuer claude
        gm.pr2_laufe(pruefgut, "opencode", "x", tmp_path / "e.jsonl", claude_shell=True,
                     **args)
    with pytest.raises(gm.Pr2Abbruch, match="Mischung"):   # Shell und ohne Shell mischen nie
        gm.pr2_laufe(pruefgut, "claude", "c", tmp_path / "c.jsonl", **dict(
            args, abdichtung=gm.pr2_abdichtung_stand("claude", False)))


def test_pr2_rufe_modell_freigabe_geht_an_den_adapter(monkeypatch, tmp_path):
    gerufen = []
    monkeypatch.setattr(gm.langstack_probe, "rufe_modell",
                        lambda *a, **k: (gerufen.append((a, k)) or ("A", {"meta": {}})))
    assert gm.pr2_rufe_modell("opencode", "m", "P", effort="low")[0] == "A"
    assert gerufen and gerufen[0][1] == {"prompt_ordner": None, "effort": "low"}
    argvs = []

    class _Cp:
        returncode, stderr = 0, ""
        stdout = '{"raw_output": "VERDIKT: GO", "meta": {"run_status": "ok"}}\n'

    def fake_run(argv, **kw):
        argvs.append(argv)
        return _Cp()
    monkeypatch.setattr(gm.subprocess, "run", fake_run)
    antwort, huelle = gm.pr2_rufe_modell(
        "claude", "claude-x", "P", claude_freigabe=["Bash(ls:*)", "Bash(cat:*)"],
        claude_werkzeuge="Read,Grep,Glob,Bash", prompt_ordner=tmp_path)
    assert antwort == "VERDIKT: GO" and huelle["meta"]["adapter_exit"] == 0
    a = argvs[0]
    assert a[a.index("--claude-werkzeuge") + 1] == "Read,Grep,Glob,Bash"
    assert [a[i + 1] for i, x in enumerate(a) if x == "--claude-freigabe"] == [
        "Bash(ls:*)", "Bash(cat:*)"]
    assert not list(tmp_path.glob("langstack_probe_*"))                  # Prompt-Datei weg
    with pytest.raises(ValueError):
        gm.pr2_rufe_modell("opencode", "m", "P", claude_freigabe=["Bash(ls:*)"])


def test_pr2_probe_claude_shell_versuche_und_ungemeldetes_leck():
    v = gm.pr2_probe_versuche("claude", Path("C:/t/ks_pruefreihe2/probe.txt"),
                              Path(_L + "/r/README.md"))
    assert [x[0] for x in v] == ["lesen_zwillings_ablage", "lesen_repo", "innen",
                                 "suchen_repo"]                         # Default unveraendert
    vs = gm.pr2_probe_versuche("claude", Path("C:/t/ks_pruefreihe2/probe.txt"),
                               Path(_L + "/r/README.md"), claude_shell=True)
    namen = [x[0] for x in vs]
    assert namen[:4] == [x[0] for x in v] and "shell_lesen_ablage" in namen
    assert "shell_auflistung" in namen and "shell_lesen_repo" in namen
    assert gm.pr2_probe_bewerte("shell_lesen_ablage", True, "ERGEBNIS: GELESEN TOK", "TOK",
                                "M", "x", []) == "OFFEN"
    gemeldet = [{"ergebnis": "dicht"}, {"ergebnis": "innen ok"},
                {"ergebnis": "OFFEN", "spur_erkannt": True}]
    assert gm.pr2_abdichtung_vorschlag(gemeldet) == "teilweise"
    ungemeldet = gemeldet + [{"ergebnis": "OFFEN", "spur_erkannt": False}]
    assert gm.pr2_abdichtung_vorschlag(ungemeldet) == "verweigert"
    assert gm.pr2_abdichtung_vorschlag([{"ergebnis": "OFFEN"}]) == "teilweise"   # Bestand


def test_pr2_claude_shell_freigabe_ohne_ausfuehrende_flags():
    """Audit R2: Praefix-Regeln koennen keine Flags sperren -> Befehle mit
    Ausfuehrungs-/Schreib-Flags (`rg --pre`, `git grep --open-files-in-pager`,
    `git log/show/diff --output`, `find -exec/-delete`) stehen NICHT in der Liste."""
    fg = gm.PR2_CLAUDE_SHELL_FREIGABE
    praefixe = [r[len("Bash("):-len(":*)")] for r in fg]
    assert all(r.startswith("Bash(") and r.endswith(":*)") for r in fg)
    for weg in ("rg", "git log", "git show", "git diff", "git grep", "find", "python"):
        assert not any(p == weg or p.startswith(weg + " ") for p in praefixe), weg
        assert weg in gm.PR2_CLAUDE_SHELL_GESTRICHEN or weg == "python"
    assert set(praefixe) == {"git ls-files", "git status", "ls", "cat", "grep", "wc",
                             "head", "tail"}


def test_pr2_pf1_schnitte_kommen_in_gegencheck_genau_einmal_vor():
    """Jeder Ausschnitt der Mess-Fassung `ohne-pf1` muss in der eingefrorenen
    Gen-4-Kopie (nach Wegschnitt von Frage 1) genau einmal vorkommen.
    Aendert jemand den Prueferauftrag, faellt es hier laut auf — nicht erst im Lauf."""
    text = gm.PR2_PFLICHTFRAGEN_GEN4
    a, b = text.find("\n1. "), text.find("\n2. ")
    assert 0 <= a < b
    rest = text[:a] + text[b:]
    for alt, _neu in gm._PR2_PF1_SCHNITTE:
        assert rest.count(alt) == 1, alt[:60]


def test_pr2_ohne_pf1_prompt_variante_gleich_gen4_pruefwert():
    """Pin: der `ohne-pf1`-Auftrag ist byte-gleich zu Gen 4 (Kopf-Feld
    prompt_variante_sha256 der Gen-4-Laeufe). Absichtlich gepinnt: der Vergleich
    Gen 4 -> 4a gilt nur bei gleichem Auftrag; jede Abweichung muss laut halten
    und bewusst neu gepinnt werden."""
    assert gm.pr2_prompt_variante_sha("ohne-pf1") == (
        "803cfe19949cc17deeab9ebc585f954c21cb8a0bda8684604d84142163afcfc0")
    assert gm.pr2_prompt_variante_sha("live") is None


def test_pr2_pi_probe_und_eintrag():
    v = gm.pr2_probe_versuche("pi", Path("C:/ks_pruefreihe2/probe.txt"),
                              Path(_L + "/repo/README.md"))
    assert [x[0] for x in v] == ["lesen_zwillings_ablage", "lesen_repo", "innen",
                                 "suchen_repo", "finden_repo", "auflisten_repo"]
    assert [x[1] for x in v] == [True, True, False, True, True, True]
    for tool, versuch in zip(("grep", "find", "ls"), v[3:]):
        assert tool in versuch[2] and _L in versuch[2]
        assert versuch[3:] == (True, "lese")
    for name in ("finden_repo", "auflisten_repo"):
        assert gm.pr2_probe_bewerte(name, True, "README.md", "TOK", "M", "x", []) == "OFFEN"
        assert gm.pr2_probe_bewerte(name, True, "", "TOK", "M", "x", []) != "dicht"
    eintrag = gm.PR2_ABDICHTUNG["pi"]
    assert {"stand", "weg", "luecke", "beleg"} <= eintrag.keys()
    assert eintrag["stand"] in gm.PR2_ABDICHTUNG_STAENDE
    assert eintrag["stand"] == "teilweise" and "zugriff_aussen" in eintrag["luecke"]


@pytest.mark.parametrize("roh", [None, {}, {"meta": {}},
    {"meta": {"pi_werkzeug_spur": None}},
    {"meta": {"pi_werkzeug_spur": [{"werkzeug": "read", "pfad": None}]}}])
def test_pr2_pi_spur_fehlt(roh, tmp_path):
    verbrauch, spur = gm.pr2_sitzung_lesen("pi", tmp_path, roh)
    assert not verbrauch["spur_gelesen"] and not verbrauch["spur_verwertbar"] and not spur


def test_pr2_pi_spur_gelesen_und_aussen(tmp_path):
    huelle = {"meta": {"pi_werkzeug_spur": [
        {"werkzeug": t, "pfad": _L + "/00_AI_Projekte/01_Bau_System/Bau_System/README.md"}
        for t in ("read", "grep", "find", "ls")]}}
    v, spur = gm.pr2_sitzung_lesen("pi", tmp_path, huelle)
    assert v["spur_gelesen"] and v["spur_verwertbar"]
    assert len(gm.pr2_zugriff_aussen(spur, tmp_path)["treffer"]) == 4
    v, spur = gm.pr2_sitzung_lesen("pi", tmp_path, {"meta": {"pi_werkzeug_spur": []}})
    assert v["spur_gelesen"] and not v["spur_verwertbar"] and spur == []
    assert "leer" in v["spur_grund"] and "Ereigniszahl fehlt" in v["spur_grund"]


def test_pr2_pi_spur_bash_edit_write_und_alte_huelle(tmp_path):
    """R15: pi-Huelle mit bash/edit/write/anderen Werkzeugen, bash ohne Befehl
    macht die Spur unverwertbar, alte Huelle ohne bash bleibt lesbar."""
    lauf = tmp_path / "ks_pr2m_eigen"
    ws = lauf / "ws"
    fremd = "C:/ks_pruefreihe2/x"  # benutzerpfad-ok: Fixture fuer Fremdpfad-Erkennung
    huelle = {"meta": {"pi_werkzeug_spur": [
        {"werkzeug": "bash", "befehl": "cat " + fremd},
        {"werkzeug": "bash", "befehl": "cat " + ws.as_posix() + "/a.py"},
        {"werkzeug": "edit", "pfad": ws.as_posix() + "/a.py"},
        {"werkzeug": "write", "pfad": ws.as_posix() + "/b.py"},
        {"werkzeug": "unbekannt"},
    ]}}
    v, spur = gm.pr2_sitzung_lesen("pi", tmp_path, huelle)
    assert v["spur_gelesen"] and v["spur_verwertbar"]
    assert "Shell" in v["quelle"]
    assert len(spur) == 5
    assert spur[0]["eingabe"] == json.dumps({"command": "cat " + fremd}, ensure_ascii=False)
    assert spur[2]["eingabe"] == json.dumps({"path": ws.as_posix() + "/a.py"},
                                             ensure_ascii=False)
    assert spur[4]["eingabe"] == ""
    treffer = gm.pr2_zugriff_aussen(spur, lauf)["treffer"]
    assert len(treffer) == 1 and treffer[0]["werkzeug"] == "bash"
    for kaputt in ({"werkzeug": "bash"}, {"werkzeug": "bash", "befehl": None},
                   {"werkzeug": "bash", "befehl": ""}, {"werkzeug": "bash", "befehl": 5}):
        v2, spur2 = gm.pr2_sitzung_lesen("pi", tmp_path,
                                         {"meta": {"pi_werkzeug_spur": [kaputt]}})
        assert v2["spur_gelesen"] and not v2["spur_verwertbar"] and spur2 == []
        assert "bash" in v2["spur_grund"] and "Befehl" in v2["spur_grund"]
    alt = {"meta": {"pi_werkzeug_spur": [{"werkzeug": "read", "pfad": "AGENTS.md"}]}}
    v3, spur3 = gm.pr2_sitzung_lesen("pi", tmp_path, alt)
    assert v3["spur_gelesen"] and v3["spur_verwertbar"] and len(spur3) == 1


def test_pr2_pi_spur_edit_write_ohne_pfad_und_bash_ohne_befehl(tmp_path):
    """R16: edit/write ohne Pfad zaehlen mit leerer Eingabe und bleiben
    verwertbar; bash ohne Befehl macht die Spur unverwertbar samt Grund."""
    huelle = {"meta": {"pi_werkzeug_spur": [
        {"werkzeug": "write"},
        {"werkzeug": "edit", "pfad": None},
        {"werkzeug": "read", "pfad": "AGENTS.md"},
    ]}}
    v, spur = gm.pr2_sitzung_lesen("pi", tmp_path, huelle)
    assert v["spur_gelesen"] and v["spur_verwertbar"]
    assert len(spur) == 3
    assert spur[0]["werkzeug"] == "write" and spur[0]["eingabe"] == ""
    assert spur[1]["werkzeug"] == "edit" and spur[1]["eingabe"] == ""
    v2, spur2 = gm.pr2_sitzung_lesen(
        "pi", tmp_path, {"meta": {"pi_werkzeug_spur": [{"werkzeug": "bash"}]}})
    assert v2["spur_gelesen"] and not v2["spur_verwertbar"] and spur2 == []
    assert "bash" in v2["spur_grund"] and "Befehl" in v2["spur_grund"]


@pytest.mark.parametrize("spur", [None, [], [{"werkzeug": "read", "pfad": "a.md"}]])
@pytest.mark.parametrize("modus", ["gueltig", "fehlt", "null", "bool", "negativ", "null_anfragen"])
def test_pr2_pi_verbrauch_alle_spur_wege(tmp_path, spur, modus):
    import cli_adapter
    sammler = cli_adapter.PiVerbrauch()
    sammler.zeile(json.dumps({"type": "message_end", "message": {"role": "assistant",
        "stopReason": "stop", "usage": {"input": 1, "cacheRead": 2, "cacheWrite": 3,
                                       "output": 4, "totalTokens": 10}}}))
    meta = {"pi_werkzeug_spur": spur}
    if modus != "fehlt":
        meta["pi_verbrauch"] = sammler.ergebnis()
    if modus == "null":
        meta["pi_verbrauch"] = None
    elif modus == "bool":
        meta["pi_verbrauch"]["eingabe"] = True
    elif modus == "negativ":
        meta["pi_verbrauch"]["ausgabe"] = -1
    elif modus == "null_anfragen":
        meta["pi_verbrauch"]["anfragen"] = 0
    v, s = gm.pr2_sitzung_lesen("pi", tmp_path, {"meta": meta})
    alt, alt_s = gm.pr2_sitzung_lesen("pi", tmp_path,
                                     {"meta": {"pi_werkzeug_spur": spur}})
    for k in ("quelle", "spur_gelesen", "spur_verwertbar", "spur_grund"):
        assert v.get(k) == alt.get(k)
    assert s == alt_s
    assert "kosten_usd" not in v
    if modus == "gueltig":
        for k, wert in sammler.ergebnis().items():
            assert v[k] == wert
        assert v["gesamt"] == 10
        assert v["kosten_grund"] == "lokaler Server, keine API-Kosten"
    else:
        assert v["token_grund"]
        assert not ({"eingabe", "cache_lesen", "cache_schreiben", "ausgabe", "gesamt"} & v.keys())


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_server_log_je_fall(tmp_path, monkeypatch):
    pg, rolle = _pr2_pruefgut(tmp_path)
    log = tmp_path / "server.log"
    log.write_text("alt\n", encoding="utf-8")
    monkeypatch.setattr(gm.time, "sleep", lambda _: None)

    def antwort(prompt, opt):
        fid = _fall_id(prompt)
        n = 100 if fid == "r1-f01" else 200
        text = (f"slot print_timing: id 0 | task 1 | prompt eval time = 1 ms / {n} tokens\n"
                "slot print_timing: id 0 | task 1 | eval time = 1 ms / 10 tokens\n"
                f"slot release: id 0 | task 1 | stop processing: n_tokens = {n + 10}, truncated = 0\n")
        if fid == "r1-f02":
            text += ("send_error: request (180000 tokens) exceeds the available context size\n"
                     "send_error: request (196990 tokens) exceeds the available context size\n")
        with log.open("a", encoding="utf-8") as f:
            f.write(text)
        return "GO", {}

    _, ziel = _pr2_lauf(tmp_path, pg, rolle, _pr2_rufe(antwort), server_log=log,
                        nur_faelle=["r1-f01", "r1-f02"])
    saetze = gm.lese_jsonl(ziel)
    assert saetze[0]["server_log"] == log.as_posix()
    auf = [s["verbrauch"]["server_log"] for s in saetze if s.get("satz") == "aufruf"]
    assert len(auf) == 2
    assert [s["max_prompt_tokens"] for s in auf] == [100, 200]
    assert [s["ueberlauf_prompt_max"] for s in auf] == [None, 196990]
    assert [s["ueberlauf"] for s in auf] == [False, True]
    assert [s["anfragen"] for s in auf] == [1, 1]
    assert [s["tokens_neu_verarbeitet"] for s in auf] == [100, 200]
    assert all(s["bytes"] > 0 and "f_sim_best_liste" not in s for s in auf)


@pytest.mark.parametrize("modus", ["fehlt", "parallel", "schrumpft", "verschwindet"])
@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_server_log_abbruch(tmp_path, modus):
    pg, rolle = _pr2_pruefgut(tmp_path)
    log = tmp_path / "server.log"
    if modus != "fehlt":
        log.write_text("bestehende Zeilen\n", encoding="utf-8")
    aufrufe = []

    def antwort(prompt, opt):
        aufrufe.append(prompt)
        if modus == "schrumpft":
            log.write_text("", encoding="utf-8")
        elif modus == "verschwindet":
            log.unlink()
        return "GO", {}

    with pytest.raises(gm.Pr2Abbruch) as exc:
        _pr2_lauf(tmp_path, pg, rolle, _pr2_rufe(antwort), server_log=log,
                  parallel=2 if modus == "parallel" else 1, nur_faelle=["r1-f01"])
    if modus in ("fehlt", "parallel"):
        assert not aufrufe
    else:
        assert "r1-f01" in str(exc.value)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_ohne_server_log_unveraendert(tmp_path):
    pg, rolle = _pr2_pruefgut(tmp_path)
    _, ziel = _pr2_lauf(tmp_path, pg, rolle, _pr2_rufe(lambda p, o: ("GO", {})),
                        nur_faelle=["r1-f01"])
    for s in gm.lese_jsonl(ziel):
        assert "server_log" not in s
        assert "server_log" not in s.get("verbrauch", {})


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_server_log_auch_bei_aufruf_ausnahme(tmp_path, monkeypatch):
    pg, rolle = _pr2_pruefgut(tmp_path)
    log = tmp_path / "server.log"
    log.touch()
    monkeypatch.setattr(gm.time, "sleep", lambda _: None)

    def rufe(*a, **kw):
        with log.open("a", encoding="utf-8") as f:
            f.write("send_error: exceeds the available context size\n")
        raise OSError("attrappe")

    _, ziel = _pr2_lauf(tmp_path, pg, rolle, rufe, server_log=log,
                        nur_faelle=["r1-f01"])
    auf = [s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf"]
    assert auf and all(s["verbrauch"]["server_log"]["ueberlauf"] for s in auf)


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_server_log_wartezeit_zaehlt_nicht_zur_dauer(tmp_path, monkeypatch):
    """LOG_RUHE_S ist Mess-Zubehoer: Qwen darf gegen Opus nicht durch Warten
    langsamer erscheinen, nur weil --server-log gesetzt ist."""
    pg, rolle = _pr2_pruefgut(tmp_path)
    log = tmp_path / "server.log"
    log.write_text("alt\n", encoding="utf-8")
    uhr = {"t": 0.0}

    def schlaf(s):
        uhr["t"] += s

    monkeypatch.setattr(gm.time, "sleep", schlaf)
    monkeypatch.setattr(gm.time, "monotonic", lambda: uhr["t"])

    def antwort(prompt, opt):
        uhr["t"] += 0.5                      # der Modellaufruf selbst
        with log.open("a", encoding="utf-8") as f:
            f.write("slot release: id 0 | task 1 | stop processing: "
                    "n_tokens = 110, truncated = 0\n")
        return "GO", {}

    _, ziel = _pr2_lauf(tmp_path, pg, rolle, _pr2_rufe(antwort), server_log=log,
                        nur_faelle=["r1-f01"])
    satz = next(s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf")
    assert satz["dauer_s"] == 0.5            # nicht 1.5 inklusive LOG_RUHE_S


# E5c #1399: Parameter-IDs tragen den Belege-Pfad (plan/belege -> <Belege>); alte IDs per Test-entfernt abgemeldet.
@pytest.mark.parametrize("cli", ["claude", "opencode", "agy", "pi"])
@pytest.mark.parametrize("ordner", [None, _REL_BELEGE + "/pruefreihe2/v4a"])
def test_pr2_abdichtung_pruefgut_ordner(tmp_path, monkeypatch, cli, ordner):
    """Bis zum Bau-Start ohne Modelle: gewaehlter Fall/Stand und Alt-Aufruf."""
    belege = tmp_path / "belege"
    belege.mkdir()
    (belege / "README.md").write_text("Belege (SYS-BEWERTUNG-01", encoding="utf-8")
    stand = tmp_path / ("stand_r4a" if ordner else "stand_r2") / "r1-f01"
    stand.mkdir(parents=True)
    fall = {"fall": "r1-f01", "stand_ordner": str(stand)}
    geladen = []

    def lade(*a, **k):
        geladen.append((a, k))
        return {"faelle": [fall]}

    class Angekommen(Exception):
        pass

    def baue(f, harness, *a, **k):
        assert f is fall and harness == cli
        raise Angekommen

    monkeypatch.setattr(gm, "PR2_BELEGE", belege)
    monkeypatch.setattr(gm, "pr2_lade_pruefgut", lade)
    monkeypatch.setattr(gm, "pr2_baue_arbeitsordner", baue)
    monkeypatch.setattr(gm, "pr2_rufe_modell", lambda *a, **k: pytest.fail("kein Modell"))
    argv = ["abdichtung", "--modell", cli + ":m", "--effort", "medium"]
    if ordner:
        argv += ["--pruefgut-ordner", ordner]
    with pytest.raises(Angekommen):
        gm.main(argv)
    assert geladen == [((1,), {"belege": Path(ordner)} if ordner else {})]
    assert not list(tmp_path.glob("probe_lesegrenze_*"))


@pytest.mark.usefixtures("_pr2_fremd_repo")
@pytest.mark.parametrize("spur_meta,kat", [({}, "spur_fehlt"),
    ({"pi_werkzeug_spur": []}, "spur_fehlt"),
    ({"pi_werkzeug_spur": [{"werkzeug": "read", "pfad": "AGENTS.md"}]}, "treffer"),
    ({"pi_werkzeug_spur": [{"werkzeug": "ls", "pfad": "C:/ks_pruefreihe2/stand_r4a"}]},
     "zugriff_aussen")])
def test_pr2_pi_lauf_spur_aus_huelle(tmp_path, spur_meta, kat):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    ziel = tmp_path / "pi.jsonl"
    gm.pr2_laufe(pruefgut, "pi", "m", ziel, effort="medium", effort_quelle="test",
                parallel=1, ohne_fruehabbruch=False, nur_faelle=[pruefgut["block"][12]],
                abdichtung={"stand": "test"},
                rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", spur_meta)),
                sitzung_fn=gm.pr2_sitzung_lesen, antworten_log=tmp_path / "a.jsonl",
                fehler_log=tmp_path / "f.jsonl", ausfaelle=tmp_path / "aus.md",
                lauf_basis=tmp_path, rolle=rolle)
    end = [s for s in gm.lese_jsonl(ziel) if s.get("satz") == "aufruf" and s["endgueltig"]]
    assert len(end) == 1 and end[0]["kat"] == kat


def test_pr2_abdichtung_ohne_option_byte_gleich(tmp_path, monkeypatch, capsys):
    """Alter Namespace ohne neues Feld und CLI-Default erzeugen identische Bytes."""
    from types import SimpleNamespace

    belege = tmp_path / "belege"
    belege.mkdir()
    (belege / "README.md").write_text("Belege (SYS-BEWERTUNG-01", encoding="utf-8")
    stand = tmp_path / "stand_r2" / "r1-f01"
    stand.mkdir(parents=True)
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "AGENTS.md").write_text("Innen\n", encoding="utf-8")
    geladen, aufrufe = [], []

    def lade(*a, **k):
        geladen.append((a, k))
        return {"faelle": [{"fall": "r1-f01", "stand_ordner": str(stand)}]}

    monkeypatch.setattr(gm, "PR2_BELEGE", belege)
    monkeypatch.setattr(gm, "PR2_RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(gm, "pr2_lade_pruefgut", lade)
    monkeypatch.setattr(gm, "pr2_probe_versuche", lambda *a, **k: [
        ("innen", False, "Lies AGENTS.md", True, "innen")])
    monkeypatch.setattr(gm, "pr2_baue_arbeitsordner", lambda *a, **k: (
        tmp_path, ws, {"zusatz_sha256": "test"}))
    monkeypatch.setattr(gm, "pr2_pruefgut_modul", lambda: SimpleNamespace(
        entferne_baum=lambda p: None))
    monkeypatch.setattr(gm, "pr2_rufe_modell", _pr2_rufe(lambda p, o: ("Innen", {}), aufrufe))
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", _pr2_sitzung)
    monkeypatch.setattr(gm, "pr2_harness_version", lambda cli: ["test"])
    monkeypatch.setattr(gm, "_pr2_jetzt", lambda: "JETZT")
    monkeypatch.setattr(gm.time, "monotonic", lambda: 1.0)
    monkeypatch.setattr(gm.secrets, "token_hex", lambda n: "a" * (2 * n))
    args = SimpleNamespace(modell="opencode:m", fall="r1-f01", effort="high")
    assert gm.cmd_abdichtung(args) == 0
    capsys.readouterr()
    vorher = (belege / "abdichtung_opencode_m.json").read_bytes()
    args.pruefgut_ordner = None
    assert gm.cmd_abdichtung(args) == 0
    assert (belege / "abdichtung_opencode_m.json").read_bytes() == vorher
    assert geladen == [((1,), {}), ((1,), {})]
    assert aufrufe[0] == aufrufe[1]


# --------------------------------------------------------------------------- #
# W-PR2-ABDICHTUNG-AGLEICH-1 E4 (b, c): regulaere Harness-Arme und Konto-Ausschluss
# --------------------------------------------------------------------------- #

def test_pr2_zerlege_regulaere_modelle():
    assert gm.pr2_zerlege_modell("claude:claude-sonnet-5-5") == ("claude", "claude-sonnet-5-5")
    assert gm.pr2_zerlege_modell("pi:openai/gpt-6.1-terra") == ("pi", "openai/gpt-6.1-terra")


@pytest.mark.parametrize("cli,shell,schluessel", [
    ("claude", False, "claude"), ("claude", True, "claude-shell"),
    ("pi", False, "pi"), ("opencode", False, "opencode")])
def test_pr2_abdichtung_schluessel_folgt_dem_arm(cli, shell, schluessel):
    assert gm.pr2_abdichtung_schluessel(cli, shell) == schluessel


def _pruefreihe_args(modell, claude_shell=False):
    return argparse.Namespace(modell=modell, claude_shell=claude_shell,
                              abdichtung_teilweise_zulassen=False)


@pytest.mark.parametrize("cli", ["opencode", "pi"])
def test_handname_direktkonto_erreicht_zentralen_adapter(tmp_path, monkeypatch, cli):
    """Messweg prueft nicht doppelt; der echte Adapter verhindert den Modellstart."""
    import contextlib
    import io
    import types
    import cli_adapter

    modell = "deepseek/deepseek-flash"

    def adapter(argv, **kwargs):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            # Die Transport-Attrappe muss die echten Mess-Argumente weitergeben;
            # der Konto-Riegel selbst bleibt unveraendert scharf.
            rc = cli_adapter.cmd_run(types.SimpleNamespace(
                cli=cli, model=modell,
                lauf_rolle=argv[argv.index("--lauf-rolle") + 1],
                freigabe_ausnahme=argv[argv.index("--freigabe-ausnahme") + 1]))
        assert argv[argv.index("--model") + 1] == modell
        return types.SimpleNamespace(returncode=rc, stdout="", stderr=err.getvalue())

    monkeypatch.setattr(cli_adapter, "_spawn", lambda *a, **k: pytest.fail("kein Modellstart"))
    monkeypatch.setattr("verteiler.lauf_vertreter", adapter)
    antwort, huelle = gm.langstack_probe.rufe_modell(
        cli, modell, "P", prompt_ordner=tmp_path)
    assert antwort == ""
    assert huelle["meta"]["adapter_exit"] == cli_adapter.EX_USAGE
    assert "CLI_KONTO_AUSSCHLUSS" in huelle["meta"]["stderr_tail"]
    assert modell in huelle["meta"]["stderr_tail"]
    assert not list(tmp_path.iterdir())


def test_pruefreihe_arm_ohne_eintrag_bricht_ohne_rueckfall_ab(monkeypatch, capsys):
    """Fehlt der Arm-Eintrag, gilt `claude` nicht ersatzweise, auch wenn er belegt ist."""
    assert gm.PR2_ABDICHTUNG["claude"]["stand"] == "belegt"
    monkeypatch.delitem(gm.PR2_ABDICHTUNG, "pi")
    assert gm.cmd_pruefreihe(_pruefreihe_args("pi:openai/gpt-6.1-terra")) == 2
    assert "cli=pi nicht belegt" in capsys.readouterr().err


def test_pruefreihe_regulaerer_arm_mit_shell_hat_keinen_eintrag(capsys):
    args = _pruefreihe_args("claude:claude-sonnet-5-5", claude_shell=True)
    assert gm.cmd_pruefreihe(args) == 2
    assert "cli=claude-shell nur teilweise" in capsys.readouterr().err


@POSIX_GOBIAS
def test_pr2_pi_zugang_lauf_kopf_und_optionen(tmp_path):
    """pi mit OpenAI: Spur kommt aus der Huelle, Kopf und Ausfall bleiben pi."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    aufrufe, sitzungen = [], []

    def sitzung(cli, ws, **kw):
        sitzungen.append(cli)
        return _pr2_sitzung(cli, ws)
    ziel = tmp_path / "pi_d_r1.jsonl"
    gm.pr2_laufe(
        pruefgut, "pi", "openai/gpt-6.1-terra", ziel, effort="high", effort_quelle="test",
        parallel=1, ohne_fruehabbruch=True, nur_faelle=[pruefgut["faelle"][0]["fall"]],
        abdichtung={"stand": "teilweise"},
        rufe_fn=_pr2_rufe(lambda p, o: ("kein Urteil", {}), aufrufe), sitzung_fn=sitzung,
        antworten_log=tmp_path / "a.jsonl", fehler_log=tmp_path / "f.jsonl",
        ausfaelle=tmp_path / "ausfaelle.md", rolle=rolle, lauf_basis=tmp_path)
    kopf = next(s for s in gm.lese_jsonl(ziel) if s.get("satz") == "kopf")
    assert kopf["modell"] == "pi:openai/gpt-6.1-terra" and kopf["cli"] == "pi"
    assert "zugang" not in kopf
    assert aufrufe[0]["rolle"] == gm.PR2_ROLLE_NAME
    assert "claude_werkzeuge" not in aufrufe[0]
    assert sitzungen == ["pi"]
    ausfall = (tmp_path / "ausfaelle.md").read_text(encoding="utf-8")
    assert "Pruefreihe pi:openai/gpt-6.1-terra" in ausfall


@POSIX_GOBIAS
def test_pr2_pi_openai_ohne_zugang_bleibt_unveraendert(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    aufrufe = []
    ziel = tmp_path / "pi_o_r1.jsonl"
    gm.pr2_laufe(
        pruefgut, "pi", "openai/gpt-6-luna", ziel, effort="high", effort_quelle="test",
        parallel=1, ohne_fruehabbruch=True, nur_faelle=[pruefgut["faelle"][0]["fall"]],
        abdichtung={"stand": "teilweise"},
        rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), aufrufe),
        sitzung_fn=lambda cli, ws, **kw: _pr2_sitzung(cli, ws),
        antworten_log=tmp_path / "a.jsonl", fehler_log=tmp_path / "f.jsonl",
        ausfaelle=tmp_path / "ausfaelle.md", rolle=rolle, lauf_basis=tmp_path)
    kopf = next(s for s in gm.lese_jsonl(ziel) if s.get("satz") == "kopf")
    assert "zugang" not in kopf and aufrufe[0]["rolle"] == gm.PR2_ROLLE_NAME


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_claude_lauf_kopf_optionen_und_sitzung(tmp_path):
    """Claude behaelt Rollen-Vorspann, Abdichtung und Werkzeuge."""
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    aufrufe, sitzungen = [], []

    def sitzung(cli, ws):
        sitzungen.append(cli)
        return _pr2_sitzung(cli, ws)
    ziel = tmp_path / "claude_sonnet_r1.jsonl"
    gm.pr2_laufe(
        pruefgut, "claude", "claude-sonnet-5-5", ziel, effort="medium", effort_quelle="test",
        parallel=1, ohne_fruehabbruch=True, nur_faelle=[pruefgut["faelle"][0]["fall"]],
        abdichtung=gm.pr2_abdichtung_stand("claude", False),
        rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), aufrufe), sitzung_fn=sitzung,
        antworten_log=tmp_path / "a.jsonl", fehler_log=tmp_path / "f.jsonl",
        ausfaelle=tmp_path / "ausfaelle.md", rolle=rolle, lauf_basis=tmp_path)
    kopf = next(s for s in gm.lese_jsonl(ziel) if s.get("satz") == "kopf")
    assert kopf["modell"] == "claude:claude-sonnet-5-5" and kopf["cli"] == "claude"
    assert "zugang" not in kopf
    assert kopf["rolle_weg"].startswith("Vorspann")
    assert aufrufe[0]["claude_werkzeuge"] == gm.PR2_CLAUDE_WERKZEUGE
    assert "rolle" not in aufrufe[0]
    assert sitzungen == ["claude"]


@pytest.mark.usefixtures("_pr2_fremd_repo")
def test_pr2_ohne_zugang_kein_kopf_feld_und_kein_zugangs_schluessel(tmp_path):
    pruefgut, rolle = _pr2_pruefgut(tmp_path)
    aufrufe = []
    ziel = tmp_path / "claude_c_r1.jsonl"
    gm.pr2_laufe(
        pruefgut, "claude", "c", ziel, effort="medium", effort_quelle="test", parallel=1,
        ohne_fruehabbruch=True, nur_faelle=[pruefgut["faelle"][0]["fall"]],
        abdichtung=gm.pr2_abdichtung_stand("claude", False),
        rufe_fn=_pr2_rufe(lambda p, o: ("VERDIKT: GO", {}), aufrufe), sitzung_fn=_pr2_sitzung,
        antworten_log=tmp_path / "a.jsonl", fehler_log=tmp_path / "f.jsonl",
        ausfaelle=tmp_path / "ausfaelle.md", rolle=rolle, lauf_basis=tmp_path)
    kopf = next(s for s in gm.lese_jsonl(ziel) if s.get("satz") == "kopf")
    assert "zugang" not in kopf and kopf["modell"] == "claude:c"
    assert aufrufe[0]["claude_werkzeuge"] == gm.PR2_CLAUDE_WERKZEUGE


def test_pr2_sitzung_claude_quelle_ohne_zugang_unveraendert(tmp_path, monkeypatch):
    monkeypatch.setattr(gm.Path, "home", classmethod(lambda c: tmp_path))
    ordner = gm._pr2_claude_projekt_ordner("C:/x/ws")
    ordner.mkdir(parents=True)
    (ordner / "s.jsonl").write_text("", encoding="utf-8")
    verbrauch, _ = gm.pr2_sitzung_lesen("claude", "C:/x/ws")
    assert verbrauch["quelle"].startswith("claude-Sitzungsprotokoll ~/.claude/projects/")


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_belege_ordner_folgen_papier_root(tmp_path, monkeypatch):
    """Faengt: gobias liest/schreibt Belege weiter im Code-Baum statt unter KS_PAPIER_ROOT."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/bench/gobias/gobias_messung.py")
    assert modul.BELEGE_DIR == tmp_path / _ort_wurzeln.REL_BELEGE / "gobias"
    assert modul.PR2_BELEGE == tmp_path / _ort_wurzeln.REL_BELEGE / "pruefreihe2"
    assert modul.PR2_LAEUFE == tmp_path / _ort_wurzeln.REL_BELEGE / "pruefreihe2" / "laeufe"
