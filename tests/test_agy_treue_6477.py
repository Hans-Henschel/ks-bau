"""#6477: `agy` fuer die Treue-Pruefung - enger Waechter-Modus, Start nur mit Haken,
Ausfall zaehlt nicht und wird einmal wiederholt.

Faengt Luecken im Treue-Modus des Waechters, in der zweiten Schicht, in der Wahl und in
der Wiederholung; faengt nicht das Verhalten des echten `agy` (Live-Laeufe).
"""
import contextlib
import json
import os
import types
from pathlib import Path

import pytest

import test_agy_zweite_schicht_6530 as schicht  # legt scripts/ und scripts/hooks/ auf den Pfad
from test_agy_zweite_schicht_6530 import ca, gate
import gegencheck as gc
import pruef_runden
import test_kontingent_wahl as wahlwelt
from test_kontingent_wahl import A, B, C, KARTE, _leser, _paare, _stand, _zeile, pr

welt = wahlwelt.welt  # Fixture: feste Karte und Familien, kein echter Bestand
_ECHTE_AUSFALL_AKTEN = gc._ausfall_akten  # `welt` ersetzt sie durch eine Attrappe


def _papiere(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    papiere = [job / "konzept.md", job / "plan.md"]
    for datei in papiere + [job / "nachbar.md", tmp_path / "fremd.md"]:
        datei.write_text("x", encoding="utf-8")
    return job, papiere


def _urteil(job, werkzeug, args):
    return gate.pruefe({"toolCall": {"name": werkzeug, "args": args}, "cwd": str(job)})


def test_waechter_laesst_nur_zwei_papiere(monkeypatch, tmp_path):
    job, papiere = _papiere(tmp_path)
    erstes = str(papiere[0])
    monkeypatch.setenv(gate.TREUE_ENV, json.dumps([str(p) for p in papiere]))
    assert _urteil(job, "read_file", {"Path": erstes}) is None
    assert _urteil(job, "view_file", {"AbsolutePath": str(papiere[1])}) is None
    if os.name == "nt":
        assert _urteil(job, "read_file", {"Path": erstes.upper()}) is None
    for werkzeug, args in (
        ("read_file", {"Path": str(job / "nachbar.md")}),
        ("read_file", {"Path": str(tmp_path / "fremd.md")}),
        ("read_file", {"Path": str(job)}),
        ("read_file", {"Path": erstes, "TargetFile": str(tmp_path / "fremd.md")}),
        ("read_file", {"Path": ""}),
        ("read_file", {}),
        ("run_command", {"CommandLine": "type konzept.md"}),
        ("search_web", {"Query": "x"}),
        ("write_file", {"Path": erstes}),
        ("grep_search", {"Path": erstes}),
    ):
        assert _urteil(job, werkzeug, args), (werkzeug, args)
    for liste in ("", "[]", "{kaputt", '"%s"' % "x", '["konzept.md"]', "[1]"):
        monkeypatch.setenv(gate.TREUE_ENV, liste)
        assert _urteil(job, "read_file", {"Path": erstes}), repr(liste)


def test_waechter_ohne_schalter_unveraendert(monkeypatch, tmp_path):
    job, _ = _papiere(tmp_path)
    monkeypatch.delenv(gate.TREUE_ENV, raising=False)
    monkeypatch.delenv(gate.PRUEFER_ENV, raising=False)
    assert _urteil(job, "read_file", {"Path": str(job / "nachbar.md")}) is None
    assert _urteil(job, "search_web", {"Query": "x"}) is None
    assert _urteil(job, "run_command", {"CommandLine": "echo x"}) is None
    assert _urteil(job, "read_file", {"Path": str(job / ".env")})


def _treue_lauf(monkeypatch, tmp_path, capsys, protokoll=schicht.GELADEN, prompt="Pruefe.\n",
                unbekanntes_ereignis=False):
    """Echter cmd_run mit pruef_art=treue bis _spawn; liefert (rc, Ausgabe, Aufrufe)."""
    job, papiere = _papiere(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.setattr(ca, "echtes_home", lambda: tmp_path / "heim")
    aufrufe = []

    def fake_spawn(argv, text, timeout, **kw):
        aufrufe.append((argv, kw))
        with open(argv[argv.index("--log-file") + 1], "w", encoding="utf-8") as fh:
            fh.write(protokoll)
        if unbekanntes_ereignis:  # Merker, den der echte Zeilen-Leser in _spawn setzt
            kw["puls"].lauf_unauswertbar = True
        return "GO\n", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    datei = tmp_path / "p.txt"
    datei.write_text(prompt, encoding="utf-8")
    args = types.SimpleNamespace(
        cli="agy", model="agy/gemini-4-neon-medium", prompt_file=str(datei), effort=None,
        timeout=60, pruef_art="treue", papier_datei=[str(p) for p in papiere],
        workspace_root=str(job), control_root=str(job))
    rc = ca.cmd_run(args)
    return rc, capsys.readouterr(), aufrufe, job, papiere


def test_adapter_startet_treue_nur_mit_haken(monkeypatch, tmp_path, capsys):
    lang = "Pruefe. " + "x" * ca.AGY_ARGV_MAX_ZEICHEN
    monkeypatch.delenv(gate.TREUE_ENV, raising=False)
    (tmp_path / "gut").mkdir()
    rc, _, aufrufe, job, papiere = _treue_lauf(monkeypatch, tmp_path / "gut", capsys,
                                               prompt=lang)
    assert rc == ca.EX_OK
    argv, kw = aufrufe[0]
    haken = json.loads((job / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    (gruppe,) = haken["ks-treue"]["PreToolUse"]
    # 45 s ist eine fachliche Vorgabe (E11, Messung #6530: bis 28 s), keine Gruen-Reparatur.
    assert gruppe["matcher"] == "*" and gruppe["hooks"][0]["timeout"] == 45
    assert "\\" not in gruppe["hooks"][0]["command"]
    assert ca._agy_haken_aktiv(job) == (True, None)
    assert json.loads(kw["extra_env"][gate.TREUE_ENV]) == [str(p.resolve()) for p in papiere]
    assert gate.TREUE_ENV not in os.environ
    # Der lange Auftrag bleibt in der Befehlszeile, keine Auftragsdatei.
    assert argv[argv.index("-p") + 1].endswith("x" * 100)
    assert not list((tmp_path / "gut" / "agy").glob("auftrag_*"))

    monkeypatch.setattr(ca, "_agy_haken_aktiv", lambda ort: (False, "Probe ohne Haken"))
    (tmp_path / "ohne").mkdir()
    rc, aus, aufrufe, _, _ = _treue_lauf(monkeypatch, tmp_path / "ohne", capsys)
    assert rc == ca.EX_USAGE and not aufrufe and "Probe ohne Haken" in aus.err


def test_settings_erlauben_nur_zwei_papiere(monkeypatch, tmp_path):
    schicht._heim(monkeypatch, tmp_path)
    job, papiere = _papiere(tmp_path)
    (job / "probe.key").write_text("attrappe", encoding="utf-8")
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=0, workspace_root=str(job),
                        control_root=str(job), treue_papiere=[str(p) for p in papiere])
    satz = schicht._satz(argv)
    assert satz["agentMode"] == ""
    assert satz["permissions"]["allow"] == ["read_file(%s)" % p for p in papiere]
    deny = satz["permissions"]["deny"]
    assert {"command(*)", "write_file(*)", "read_url(*)", "mcp(*)"} <= set(deny)
    assert "read_file(%s)" % (job / "probe.key") in deny


def test_fehlender_ladebeleg_zaehlt_als_ausfall(monkeypatch, tmp_path, capsys):
    rc, aus, _, _, _ = _treue_lauf(monkeypatch, tmp_path, capsys, protokoll="")
    meta = json.loads(aus.out[aus.out.index("{"):])["meta"]
    assert rc == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "agy_waechter_nicht_messbar"


def test_unbekanntes_ereignis_verdeckt_keinen_ausfall(monkeypatch, tmp_path, capsys):
    for name, protokoll, grund in (
            ("heil", schicht.GELADEN, "agy_unbekanntes_ereignis"),
            ("ausfall", schicht.GELADEN + schicht.AUSFALL, "agy_waechter_ausfall"),
            ("ungeladen", "", "agy_waechter_nicht_messbar")):
        (tmp_path / name).mkdir()
        _, aus, _, _, _ = _treue_lauf(monkeypatch, tmp_path / name, capsys,
                                      protokoll=protokoll, unbekanntes_ereignis=True)
        meta = json.loads(aus.out[aus.out.index("{"):])["meta"]
        assert meta["abbruch_grund"] == grund, name
        assert meta["run_status"] == "run_error", name


def test_ladebeleg_gilt_nur_fuer_eigenen_haken(monkeypatch, tmp_path, capsys):
    # Ein zweiter Arbeitsordner laedt dessen Haken mit und taeuscht den Ladebeleg vor.
    _, _, aufrufe, job, _ = _treue_lauf(monkeypatch, tmp_path, capsys)
    assert "--add-dir" not in aufrufe[0][0]
    schicht._heim(monkeypatch, tmp_path)
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=0, workspace_root=str(job),
                        control_root=str(job))
    assert argv[argv.index("--add-dir") + 1] == str(job)  # plan/audit unveraendert


def _befund(cli, model, grund):
    return {"cli": cli, "model": model, "adapter_exit": 1 if grund else 0,
            "returncode": 0, "raw_output": "" if grund else "VERDIKT: GO",
            "error": "", "abbruch_grund": grund,
            "run_status": "run_error" if grund else "ok"}


def _treue_check(monkeypatch, welt, capsys, ausfaelle, akten=None):
    """Echter cmd_check mit treue; `agy` faellt `ausfaelle`-mal aus.

    Liefert (Starts als (cli, (Platz, Versuch)), Ausgabe, Bericht)."""
    _leser(monkeypatch, _stand(_zeile(prozent=10)))  # alle Konten frei
    # H5: Laufprotokoll und Befund-Akten des echten Rechners bleiben unberuehrt.
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", welt / "runtime")
    if akten is None:
        monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
    else:
        import befunde
        monkeypatch.setattr(gc, "_ausfall_akten", _ECHTE_AUSFALL_AKTEN)
        monkeypatch.setattr(befunde, "akten_ort", lambda *a, **kw: contextlib.nullcontext())
        monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    zugaenge = lambda: _paare([A, B, C])
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: zugaenge())
    monkeypatch.setattr(gc, "treue_faehig", lambda cli, *a: (True, "Test-Probe"))
    monkeypatch.setattr(pruef_runden, "git_orte", lambda start=None: (welt, welt / "buch"))
    monkeypatch.setattr(gc, "familien_frei", lambda args, hinweis=False: False)
    starts = []

    def adapter(cli, model, *a, **kw):
        kennung = (kw["pruef_platz"], kw["pruef_versuch"])
        starts.append((cli, kennung))
        aus = cli == "agy" and [c for c, _ in starts].count("agy") <= ausfaelle
        befund = _befund(cli, model, "agy_waechter_ausfall" if aus else None)
        befund["pruef_platz"], befund["pruef_versuch"] = kennung  # wie run_adapter
        return befund

    monkeypatch.setattr(gc, "run_adapter", adapter)
    prompt, konzept, plan = (welt / n for n in ("prompt.md", "k.md", "p.md"))
    for datei in (prompt, konzept, plan):
        datei.write_text("Pruefen " + datei.name, encoding="utf-8")
    args = types.SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art="treue", bau_modell=None,
        pruefer_override=["1=%s:%s" % C], papier_datei=[str(konzept), str(plan)],
        _karte_fn=lambda: KARTE, _drift_namen=[], _kandidaten_fn=zugaenge,
        _rotation_pfad=str(welt / "rotation.json"))
    assert gc.cmd_check(args) == gc.EX_GO
    aus = capsys.readouterr()
    return starts, aus, json.loads(aus.out[aus.out.index("{"):])


@pytest.mark.parametrize("ausfaelle", [1, 2])
def test_wiederholung_hat_eigene_versuchs_kennung(monkeypatch, welt, capsys, ausfaelle):
    starts, _, bericht = _treue_check(monkeypatch, welt, capsys, ausfaelle)
    kennungen = [k for _, k in starts]
    assert len(set(kennungen)) == len(kennungen), starts
    erster, zweiter = [k for c, k in starts if c == "agy"]
    assert erster[0] == zweiter[0] and int(zweiter[1]) > int(erster[1])
    # Das Urteil haengt am gueltigen Lauf: zweiter Lauf, sonst der spaetere Ersatz.
    (platz,) = [f for f in bericht["findings"] if f["pruef_platz"] == erster[0]]
    assert int(platz["pruef_versuch"]) == int(zweiter[1]) + (ausfaelle - 1), starts


@pytest.mark.parametrize("ausfaelle", [1, 2])
def test_waechter_ausfall_einmal_wiederholt_dann_naechster(monkeypatch, welt, capsys,
                                                           ausfaelle):
    starts, aus, bericht = _treue_check(monkeypatch, welt, capsys, ausfaelle)
    assert [c for c, _ in starts].count("agy") == 2, starts
    assert aus.err.count("laeuft genau einmal erneut") == 1
    endpaar = [f["cli"] for f in bericht["findings"]]
    if ausfaelle == 1:
        assert "agy" in endpaar
        assert [f.get("waechter_wiederholt") for f in bericht["findings"]
                if f["cli"] == "agy"] == [True]
    else:
        assert "agy" not in endpaar and len(starts) == 4, (starts, endpaar)
    assert all(f["verdict"] == "GO" for f in bericht["findings"])


def test_geheilter_waechter_ausfall_bleibt_im_bericht(monkeypatch, welt, capsys):
    import pruefer_rotation
    sperren, akten = [], []
    monkeypatch.setattr(pruefer_rotation, "merke_sperre",
                        lambda *a, **kw: sperren.append(a) or (False, None))
    _, _, bericht = _treue_check(monkeypatch, welt, capsys, 1, akten=akten)
    (alt,) = bericht["verworfene_befunde"]
    assert alt["cli"] == "agy" and alt["abbruch_grund"] == "agy_waechter_ausfall"
    assert len(akten) == 1
    assert bericht["ausfall_statistik"]["s5_zaehler"] == 1
    assert bericht["wechsel_historie"] == [] and not sperren


def test_waechter_liste_braucht_genau_zwei_papiere(monkeypatch, tmp_path):
    job, papiere = _papiere(tmp_path)
    erstes, zweites = [str(p) for p in papiere]
    for liste in ([erstes], [erstes, erstes], [erstes, zweites, str(job / "nachbar.md")]):
        monkeypatch.setenv(gate.TREUE_ENV, json.dumps(liste))
        assert _urteil(job, "read_file", {"Path": erstes}), liste


def test_wiederholung_zaehlt_nicht_als_ersatz(monkeypatch, tmp_path):
    import spuren_backend

    def huelle(platz, versuch, modell):
        return {"extra": {"metadata": {
            "pruefung_id": "p", "pruef_art": "treue", "pruef_runde": "1", "cli": "c",
            "model": modell, "pruef_platz": platz, "pruef_versuch": versuch}}}

    # Platz 0: A, A wiederholt, B ersetzt. Platz 1: C, D ersetzt.
    daten = [huelle("0", "0", "A"), huelle("0", "1", "A"), huelle("0", "2", "B"),
             huelle("1", "0", "C"), huelle("1", "1", "D")]
    monkeypatch.setattr(pruef_runden, "git_orte", lambda start=None: (tmp_path, tmp_path))
    monkeypatch.setattr(spuren_backend, "laeufe_der_welle", lambda *a, **kw: (daten, False))
    assert pruef_runden.messen("42")["nebenzahlen"]["ersatz_versuche"] == 2


def test_wahl_nimmt_agy_nur_fuer_treue():
    assert ca.treue_faehig("agy")[0] is True
    assert ca.treue_faehig("agy", "papiere_und_stand")[0] is False
    assert "agy" in gc._erlaubte_lese_clis("treue")
    assert "agy" in gc._erlaubte_lese_clis("treue", wahl=True)
    for art in ("go_nachpruefung", "go_sichtung"):
        for wahl in (False, True):
            assert "agy" not in gc._erlaubte_lese_clis(art, wahl=wahl)
            assert "enge Waechter-Modus" in gc._lese_cli_grund("agy", art, wahl=wahl)
        assert {"claude", "pi"} <= set(gc._erlaubte_lese_clis(art, wahl=True))


def test_leseprotokoll_kennt_agy(tmp_path):
    job, papiere = _papiere(tmp_path)
    protokoll = ca.PapierLeseProtokoll("agy", papiere, Path(job))

    def schritt(nr, status, pfad):
        protokoll.zeile(json.dumps({"event": "step_update", "step_update": {
            "conversation_id": "c", "step_index": nr, "state": status, "step_type": "tool",
            "tool_name": "read_file",
            "tool_info": {"name": "read_file", "parameters": {"Path": str(pfad)}}}}))

    schritt(1, "ACTIVE", papiere[0])
    assert protokoll.nachweis()["status"] == "nicht_belegt"
    schritt(1, "DONE", papiere[0])
    schritt(2, "DONE", papiere[1])
    schritt(3, "DONE", job / "nachbar.md")
    schritt(4, "ERROR", tmp_path / "fremd.md")
    nachweis = protokoll.nachweis()
    assert nachweis["status"] == "belegt"
    assert nachweis["fremd_gelesen"] == [str((job / "nachbar.md").resolve())]
    assert nachweis["fremd_versucht"] == [str((tmp_path / "fremd.md").resolve())]
