# -*- coding: utf-8 -*-
"""Rohausgabe-Sicherung in build.py (SYS-BUILD-ENVELOPE-01 / W-ENVELOPE-ROHAUSGABE-1).

Geprueft wird genau das, was die Reparatur zusichert — und die eine Stelle, an
der sie ausdruecklich NICHT greifen darf (Geheimnis-Pfad).
"""
import io
import os
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein echtes Wegwerf-Git-Repo prueft, dass ignorierte Modell-Dateien als geschrieben erkannt werden; ein Mock belegt den Git-Status nicht.",
    zustaendig="ticket-1399",
)

_HIER = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(os.path.dirname(_HIER), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import build  # noqa: E402
from start_hilfe import flags_verborgen  # noqa: E402


def _args(cli="opencode", model="m/x", out_dir=".", timeout=0):
    return types.SimpleNamespace(cli=cli, model=model, out_dir=out_dir,
                                 timeout=timeout, effort=None, rolle=None)


# --- sichere_rohausgabe: der Kern ------------------------------------------- #

@pytest.mark.parametrize("ladeweg", ["geladen", "im_test"])
def test_bau_im_test_schreibt_nicht_ins_echte_runtime(tmp_path, monkeypatch, ladeweg):
    # Nachbar test_kurzer_erfolgsbericht_wird_abgelegt setzt den Zielpfad selbst;
    # nur hier wird die zentrale Isolation mit dem echten Schreibweg geprueft.
    import importlib.util
    import json

    modul = build
    if ladeweg == "im_test":
        spec = importlib.util.spec_from_file_location("build_isolationsprobe", build.__file__)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
    runtime = Path(build.__file__).resolve().parents[1] / "_runtime"
    vorher = set(runtime.glob("build_*_out.txt"))
    ziel = modul._rohausgabe_pfad("ISOLATION")
    # Vor dem Schreiben pruefen: auch Verify RED hinterlaesst keinen Kunst-Bericht.
    assert ziel.parent != runtime, "Bau-Test wuerde ins echte _runtime schreiben"
    assert ziel.name == "build_ISOLATION_out.txt"
    assert not ziel.parent.exists()  # Pfadbildung allein legt keinen Ordner an.
    bericht = "Kunst-Bericht nur im Wegwerf-Ort"
    env = ("<<<KS_BUILD_BEGIN>>>" + json.dumps({
        "files": [{"path": "a.txt"}], "bericht": bericht}) + "<<<KS_BUILD_END>>>")
    monkeypatch.setattr(modul, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": env, "returncode": 0,
        "error": "", "run_status": "ok"})
    rc = modul._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                 None, None, None)
    assert rc == modul.EX_OK
    ausgaben = list(ziel.parent.glob("build_*_out.txt"))
    assert len(ausgaben) == 1
    assert bericht in ausgaben[0].read_text(encoding="utf-8")
    assert set(runtime.glob("build_*_out.txt")) == vorher


@pytest.mark.parametrize("sperre", ["keine", "loeschen", "kuerzen"])
def test_abgebrochenes_schreiben_hinterlaesst_keinen_bericht(
        tmp_path, monkeypatch, capsys, sperre):
    # Nachbar test_schreibfehler_ist_kein_absturz scheitert schon vor dem Oeffnen.
    # Hier scheitert UTF-8 erst nach dem bereits geschriebenen Bericht-Kopf.
    ziel = tmp_path / "build_TEST_out.txt"
    monkeypatch.setattr(build, "_rohausgabe_pfad", lambda stempel=None: ziel)
    assert build.sichere_rohausgabe("Bericht mit Surrogat: \ud83d", "Bericht-Volltext") is None
    assert not list(tmp_path.glob("build_*_out.txt"))
    assert not list(tmp_path.iterdir())
    assert build.sichere_rohausgabe("VOLLSTAENDIG", "Bericht-Volltext") == ziel
    assert ziel.read_text(encoding="utf-8").endswith("VOLLSTAENDIG")
    assert list(tmp_path.iterdir()) == [ziel]

    from contextlib import contextmanager

    echt_open = io.open
    echt_unlink = os.unlink
    echt_truncate = os.truncate

    @contextmanager
    def abgebrochen_open(datei, *args, **kwargs):
        with echt_open(datei, *args, **kwargs) as fh:
            if datei == ziel:
                def write(text):
                    if text == "VOLLSTAENDIG":
                        raise OSError("Schreiben nach Bericht-Kopf abgebrochen")
                    return fh.write(text)
                yield types.SimpleNamespace(write=write)
            else:
                yield fh

    def gesperrt_replace(*args):
        raise PermissionError("Umbenennen gesperrt")

    def unlink(datei):
        if Path(datei) == ziel and sperre != "keine":
            raise PermissionError("Loeschen gesperrt")
        return echt_unlink(datei)

    def truncate(datei, laenge):
        if Path(datei) == ziel and sperre == "kuerzen":
            raise PermissionError("Kuerzen gesperrt")
        return echt_truncate(datei, laenge)

    monkeypatch.setattr(build.os, "truncate", truncate)
    monkeypatch.setattr(build.io, "open", abgebrochen_open)
    monkeypatch.setattr(build.os, "replace", gesperrt_replace)
    monkeypatch.setattr(build.os, "unlink", unlink)
    # Zeitnaht: kein echtes Warten, Backoff wird im Nachbartest geprueft.
    monkeypatch.setattr(build.time, "sleep", lambda sekunden: None)
    assert build.sichere_rohausgabe("VOLLSTAENDIG", "Bericht-Volltext") is None
    kopien = list(tmp_path.glob(".bau_roh_*.tmp"))
    assert len(kopien) == 1
    assert "Volltext-Zwischendatei erhalten: " + str(kopien[0]) in capsys.readouterr().err
    assert kopien[0].read_text(encoding="utf-8").endswith("VOLLSTAENDIG")
    if sperre == "kuerzen":
        # OS-Grenze: weder Loeschen noch Kuerzen moeglich; Verlust bleibt laut.
        assert ziel.exists()
    elif sperre == "loeschen":
        assert ziel.stat().st_size == 0
    else:
        assert not ziel.exists()
    if sperre != "kuerzen":
        assert all(p.stat().st_size == 0 for p in tmp_path.glob("build_*_out.txt"))


def test_leere_ausgabe_schreibt_nichts():
    assert build.sichere_rohausgabe("", "grund") is None
    assert build.sichere_rohausgabe(None, "grund") is None


@pytest.mark.parametrize("sperren", [0, 2, build.adapter_puls.ERSETZ_VERSUCHE])
@pytest.mark.parametrize("bereinigung_gesperrt", [False, True])
def test_schreibt_datei_mit_inhalt_und_kopf(tmp_path, monkeypatch, capsys, sperren,
                                          bereinigung_gesperrt):
    ziel = tmp_path / "build_TEST_out.txt"
    monkeypatch.setattr(build, "_rohausgabe_pfad", lambda stempel=None: ziel)
    # Audit Fund 3: kurze Windows-Sperre und endgueltig gesperrtes Rename.
    # Zeitnaht: kein echtes Warten; Anzahl/Backoff bleiben Produktwerte.
    echt_replace = os.replace
    echt_unlink = os.unlink
    versuche, pausen = [], []

    def replace(quelle, ziel):
        versuche.append(quelle)
        if len(versuche) <= sperren:
            raise PermissionError("kurze Windows-Sperre")
        return echt_replace(quelle, ziel)

    def unlink(datei):
        if bereinigung_gesperrt and Path(datei).exists():
            raise PermissionError("Zwischenkopie gesperrt")
        return echt_unlink(datei)

    monkeypatch.setattr(os, "unlink", unlink)
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(build.time, "sleep", pausen.append)
    p = build.sichere_rohausgabe("MODELL-TEXT-42", "Envelope fehlt",
                                 cli="opencode", model="m/x")
    assert p == ziel
    text = io.open(str(ziel), encoding="utf-8").read()
    assert "MODELL-TEXT-42" in text
    assert "Envelope fehlt" in text          # Grund steht im Kopf
    assert "opencode" in text and "m/x" in text
    assert len(versuche) == min(sperren + 1, build.adapter_puls.ERSETZ_VERSUCHE)
    assert pausen == [build.adapter_puls.ERSETZ_PAUSE_S * (2 ** i)
                      for i in range(len(versuche) - 1)]
    kopien = list(tmp_path.glob(".bau_roh_*.tmp"))
    err = capsys.readouterr().err
    if bereinigung_gesperrt and sperren == build.adapter_puls.ERSETZ_VERSUCHE:
        assert len(kopien) == 1
        assert kopien[0].read_text(encoding="utf-8") == text
        assert "Volltext-Zwischendatei erhalten: " + str(kopien[0]) in err
    else:
        assert kopien == []
        assert "Volltext-Zwischendatei erhalten" not in err
        assert list(tmp_path.iterdir()) == [ziel]


def test_schreibfehler_ist_kein_absturz(tmp_path, monkeypatch):
    # Ziel liegt unter einer DATEI statt unter einem Ordner -> mkdir scheitert.
    datei = tmp_path / "keinordner"
    datei.write_text("x", encoding="utf-8")
    monkeypatch.setattr(build, "_rohausgabe_pfad",
                        lambda stempel=None: datei / "sub" / "a_out.txt")
    assert build.sichere_rohausgabe("text", "grund") is None


def test_pfad_ist_cwd_unabhaengig_und_gitignore_konform(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)               # fremdes Arbeitsverzeichnis
    p = build._rohausgabe_pfad(stempel="STEMPEL")
    assert p.name == "build_STEMPEL_out.txt"
    assert p.parent.name == "_runtime"
    # E5d-1 (#1399): der Wegwerf-Ort liegt direkt am Wurzel-Ordner des
    # Arbeitsbaums, nicht mehr unter `plan/`.
    assert p.parent.parent == Path(build.__file__).resolve().parent.parent
    assert p.is_absolute()


# --- Verdrahtung: welche Pfade sichern, welcher NICHT ------------------------ #

def _lauf(monkeypatch, res, out_dir):
    """Fuehrt _cmd_build_inner mit gefaelschtem Adapter aus; liefert (exit, gesichert)."""
    gesichert = []
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: res)
    monkeypatch.setattr(build, "sichere_rohausgabe",
                        lambda raw, grund, cli=None, model=None, stempel=None, lauf_rolle="bauer":
                        (gesichert.append((raw, grund)) or None))
    rc = build._cmd_build_inner(_args(out_dir=str(out_dir)), "auftrag",
                                out_dir, None, None, None)
    return rc, gesichert


def test_geheimnis_pfad_sichert_NICHTS(tmp_path, monkeypatch):
    """Haerteste Zusicherung: auf dem Secret-Riegel wird nichts weggeschrieben."""
    res = {"adapter_exit": 3, "raw_output": "GEHEIM-abc", "returncode": 0,
           "error": "secret", "run_status": "ok"}
    rc, gesichert = _lauf(monkeypatch, res, tmp_path)
    assert rc == build.EX_SECRET
    assert gesichert == []


def test_adapter_fehler_sichert(tmp_path, monkeypatch):
    res = {"adapter_exit": 1, "raw_output": "TEIL-AUSGABE", "returncode": 1,
           "error": "boom", "run_status": "run_error"}
    rc, gesichert = _lauf(monkeypatch, res, tmp_path)
    assert rc == build.EX_RUN_ERROR
    assert gesichert and gesichert[0][0] == "TEIL-AUSGABE"


def test_modell_returncode_sichert(tmp_path, monkeypatch):
    res = {"adapter_exit": 0, "raw_output": "TEIL-AUSGABE", "returncode": 2,
           "error": "", "run_status": "ok"}
    rc, gesichert = _lauf(monkeypatch, res, tmp_path)
    assert rc == build.EX_RUN_ERROR
    assert gesichert and gesichert[0][0] == "TEIL-AUSGABE"


def test_envelope_fehlt_sichert(tmp_path, monkeypatch):
    res = {"adapter_exit": 0, "raw_output": "viel text ohne marker",
           "returncode": 0, "error": "", "run_status": "ok"}
    rc, gesichert = _lauf(monkeypatch, res, tmp_path)
    assert rc == build.EX_ENVELOPE
    assert gesichert and gesichert[0][0] == "viel text ohne marker"


def test_erfolg_sichert_nichts(tmp_path, monkeypatch):
    """Erfolg ohne optionalen Bericht hat keinen Bericht zu sichern.
    Die gemeldete Nutzdatei schreibt allein das Modell, nicht build.py."""
    env = ('<<<KS_BUILD_BEGIN>>>{"files":[{"path":"a.txt"}]}'
           '<<<KS_BUILD_END>>>')
    res = {"adapter_exit": 0, "raw_output": env, "returncode": 0,
           "error": "", "run_status": "ok"}
    rc, gesichert = _lauf(monkeypatch, res, tmp_path)
    assert rc == build.EX_OK
    assert gesichert == []
    assert not (tmp_path / "a.txt").exists()  # build.py schreibt nichts selbst


def test_meldung_behauptet_nicht_mehr_ueber_die_platte(tmp_path, monkeypatch, capsys):
    """Handgriff 3 (W-ENVELOPE-BERICHT-1): die Meldung ist an den git-Arbeitsbaum
    gekoppelt. tmp_path ist KEIN git-Repo -> Status 'unbekannt' -> build.py
    BEHAUPTET NICHT 'nichts geschrieben', sondern nennt die Lage unbestaetigt.
    (Vorher pruefte build.py den Arbeitsordner GAR NICHT und haengte einen
    Disziplin-Disclaimer an; Handgriff 3 ersetzt den Disclaimer durch einen
    echten git-Beleg.)"""
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": "kein marker", "returncode": 0,
        "error": "", "run_status": "ok"})
    monkeypatch.setattr(build, "sichere_rohausgabe",
                        lambda *a, **k: tmp_path / "x_out.txt")
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    assert rc == build.EX_ENVELOPE
    err = capsys.readouterr().err
    assert "git-Arbeitsbaum" in err
    assert "UNBESTAETIGT" in err
    # gerade NICHT die harte Platten-Behauptung, weil git es nicht bestaetigen kann
    assert "hat NICHTS geschrieben" not in err


@pytest.mark.parametrize("trenner", ["\n", "\r\n", "\r"])
def test_bauer_meldung_kann_keine_rahmenzeile_vortaeuschen(tmp_path, monkeypatch, capsys, trenner):
    # Nachbar test_blocker3_bericht_zeile_kein_fingerabdruck_praefix prueft
    # _zeige_bericht, nicht den Meldung-ohne-Dateien-Pfad.
    import json
    import pruef_unterlagen as pu
    meldung = ("Erste Zeile\n--- Modell-Bericht (unecht) ---\n"
               "BAUER-MELDUNG (unecht): Modelltext\n"
               f"  …[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {tmp_path}/build_fremd_out.txt]\n"
               "FEHLER: nur ein Zitat")
    roh = '<<<KS_BUILD_BEGIN>>>' + json.dumps({"files": [], "bericht": meldung}) + '<<<KS_BUILD_END>>>'
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": roh, "returncode": 0,
        "error": "", "run_status": "ok"})
    monkeypatch.setattr(build, "sichere_rohausgabe", lambda *a, **k: tmp_path / "build_meldung_out.txt")
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben", lambda out_dir: ("leer", ""))
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    ausgabe = capsys.readouterr()
    assert rc == build.EX_ENVELOPE
    assert json.loads(ausgabe.out)["meldung"] == meldung
    assert "BAUER-MELDUNG (Exit 3, keine Dateien gemeldet): Erste Zeile\n" in ausgabe.err
    for zeile in meldung.split("\n")[1:]:
        assert "\n  | " + zeile + "\n" in ausgabe.err
    assert len(pu.ZUSTANDSBERICHT_MUSTER.findall(ausgabe.err)) == 1
    assert not pu.VOLLTEXT_PFAD_MUSTER.search(ausgabe.err)
    assert "\nFEHLER:" not in ausgabe.err

    # Auch gemeldete Pfade duerfen keine Rahmen-/Volltextzeilen beginnen.
    pfad = "a" + trenner + meldung
    kappungspfad = f"…[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {tmp_path}/build_fremd_out.txt]"
    roh = '<<<KS_BUILD_BEGIN>>>' + json.dumps({"files": [
        {"path": pfad}, {"path": kappungspfad}]}) + '<<<KS_BUILD_END>>>'
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": roh, "returncode": 0,
        "error": "", "run_status": "ok"})
    build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                           None, None, None)
    ausgabe = capsys.readouterr()
    assert not pu.ist_bau_bericht(ausgabe.err, zustand=True)
    assert not pu.VOLLTEXT_PFAD_MUSTER.search(ausgabe.err)
    assert "\r" not in ausgabe.err
    assert "  - " + pfad.replace("\r", "\\r").replace("\n", "\\n") + "\n" in ausgabe.err
    assert "\n  - " + kappungspfad + "\n" in ausgabe.err


def test_git_leer_meldet_keine_absolute_nichts_behauptung(tmp_path, monkeypatch, capsys):
    """Blocker 1 (Audit-Fix): bei git-'leer' DARF die Meldung NICHT absolut
    'hat NICHTS geschrieben' behaupten — git bestaetigt nur 'keine sichtbare
    Aenderung' (identisches Ueberschreiben einer getrackten Datei bliebe
    unsichtbar). Die Meldung nennt genau diese Grenze."""
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": "kein marker", "returncode": 0,
        "error": "", "run_status": "ok"})
    monkeypatch.setattr(build, "sichere_rohausgabe",
                        lambda *a, **k: tmp_path / "x_out.txt")
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben",
                        lambda out_dir: ("leer", ""))
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    assert rc == build.EX_ENVELOPE
    err = capsys.readouterr().err
    assert "git zeigt KEINE Aenderung" in err
    assert "identisch" in err.lower()          # die ehrliche Grenze wird genannt
    assert "hat NICHTS geschrieben" not in err  # keine absolute Behauptung


def test_git_meldet_dateien_kein_falsches_nichts(tmp_path, monkeypatch, capsys):
    """Handgriff 3: liegen laut git Dateien, sagt build.py das statt 'nichts'."""
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": "kein marker", "returncode": 0,
        "error": "", "run_status": "ok"})
    monkeypatch.setattr(build, "sichere_rohausgabe",
                        lambda *a, **k: tmp_path / "x_out.txt")
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben",
                        lambda out_dir: ("dateien", "?? a.py"))
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    assert rc == build.EX_ENVELOPE
    err = capsys.readouterr().err
    assert "zeigt Dateien" in err
    assert "hat NICHTS geschrieben" not in err


@pytest.mark.parametrize("schreibfehler", [False, True])
@pytest.mark.parametrize("lang", [False, True])
def test_kurzer_erfolgsbericht_wird_abgelegt(tmp_path, monkeypatch, capsys,
                                           schreibfehler, lang):
    # Nachbar: test_blocker2_erfolg_grosser_bericht_volltext_gesichert prueft
    # nur Kappung; hier auch kurze Berichte, genau ein Versuch und Schreibfehler.
    import json
    bericht = "Kurzer Bau-Bericht" if not lang else "B" * (build.BERICHT_MAX_ZEICHEN + 1)
    env = ("<<<KS_BUILD_BEGIN>>>"
           + json.dumps({"files": [{"path": "a.txt"}], "bericht": bericht})
           + "<<<KS_BUILD_END>>>")
    ziel = tmp_path / "build_TEST_out.txt"
    versuche = []

    def pfad(stempel=None):
        versuche.append(stempel)
        if schreibfehler:
            raise OSError("Ablage nicht schreibbar")
        return ziel

    monkeypatch.setattr(build, "_rohausgabe_pfad", pfad)
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": env, "returncode": 0,
        "error": "", "run_status": "ok"})
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    err = capsys.readouterr().err
    assert rc == build.EX_OK
    assert len(versuche) == 1
    assert ziel.exists() is not schreibfehler
    if schreibfehler:
        assert "Bericht konnte NICHT gesichert werden" in err
    else:
        assert bericht in ziel.read_text(encoding="utf-8")
    if not lang:
        assert bericht in err
        assert str(ziel) not in err  # Graph-Deduplizierung bleibt wortgleich.
        assert "Volltext:" not in err


@pytest.mark.parametrize("weg", ["direkt", "modellwahl"])
@pytest.mark.parametrize("art", ["erfolg", "adapter", "modell", "envelope", "meldung", "secret", "leer", "schreibfehler"])
def test_quittung_nennt_die_ausgabedatei(tmp_path, monkeypatch, art, weg):
    # Nachbar test_kurzer_erfolgsbericht_wird_abgelegt prueft keine JSONL-Zuordnung.
    import json
    import subprocess

    for argv in (["init"], ["config", "user.name", "Test"],
                 ["config", "user.email", "test@example.invalid"]):
        subprocess.run(["git", "-C", str(tmp_path), *argv], check=True,
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
                       creationflags=flags_verborgen())
    ziel = tmp_path / "steuer" / "build_TEST_out.txt"
    monkeypatch.setattr(build, "_rohausgabe_pfad", lambda stempel=None: ziel)
    env = "<<<KS_BUILD_BEGIN>>>" + json.dumps({
        "files": [{"path": "a.txt"}], "bericht": "BERICHT"}) + "<<<KS_BUILD_END>>>"
    if art == "meldung":
        env = '<<<KS_BUILD_BEGIN>>>{"files":[],"bericht":"blockiert","meldung_art":"blockiert"}<<<KS_BUILD_END>>>'
    if art == "leer":
        env = '<<<KS_BUILD_BEGIN>>>{"files":[{"path":"a.txt"}]}<<<KS_BUILD_END>>>'
    res = {"adapter_exit": 3 if art == "secret" else 1 if art == "adapter" else 0,
           "raw_output": "ROHAUSGABE" if art in ("adapter", "modell", "envelope") else env,
           "returncode": 1 if art == "modell" else 0, "error": "", "run_status": "ok"}
    if art == "schreibfehler":
        ziel.parent.write_text("kein Ordner", encoding="utf-8")
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: res)
    args = _args(out_dir=str(tmp_path))
    args.welle_id, args.set_id = "W", "S"
    # Ein alter args-Wert darf keinen Lauf ohne Ausgabe entwarnen.
    args._bericht_ausgabe = tmp_path / "ALT.txt"
    args._bericht_pfade, args._bericht_quittung = [], False
    if weg == "modellwahl":
        # Echter cmd_build-/Kopierweg; nur Modellprozess und dessen Auswahl
        # sind ersetzt, Vorlauf, Bericht-Sicherung und Quittung bleiben echt.
        monkeypatch.setenv("KS_FAKE_CLI", "1")
        monkeypatch.setattr(build, "_waehle_bau_modell", lambda **kw: ("opencode", "m/x"))
        monkeypatch.setattr(build, "_bau_karte", lambda: {
            ("opencode", "m/x"): {"freigabe": frozenset({"bau"})}})
        args.modellwahl = "bauer"
        args.task_file = str(tmp_path / "auftrag.txt")
        Path(args.task_file).write_text("auftrag", encoding="utf-8")
        rc = build.cmd_build(args)
    else:
        rc = build._cmd_build_inner(args, "auftrag", tmp_path, "W", "S", None)
        build._schreibe_bau_bericht(args, rc)
    quittung = json.loads((tmp_path / "_runtime/bau_berichte/W.jsonl").read_text(encoding="utf-8"))
    assert "ausgabe" in quittung
    if art in ("secret", "leer", "schreibfehler"):
        assert quittung["ausgabe"] is None
    else:
        assert quittung["ausgabe"] == str(ziel.resolve())
        assert ziel.is_file()
    assert rc == (build.EX_SECRET if art == "secret" else
                  build.EX_RUN_ERROR if art in ("adapter", "modell") else
                  build.EX_ENVELOPE if art in ("envelope", "meldung") else build.EX_OK)
    # Additives Quittungsfeld: echte Leser und Nachtrag muessen es erhalten.
    from datetime import datetime
    import bau_umfang
    import bilanz_belege
    import langfuse_verlust_bericht
    zeit = datetime.fromisoformat(quittung["ts"])
    modelle, pfade = bilanz_belege.bau_berichte("W", tmp_path)
    assert bool(modelle) is quittung["erfolg"]
    assert bool(pfade) is quittung["erfolg"]
    assert len(langfuse_verlust_bericht.bau_berichte_lesen([(tmp_path, "S")], zeit, zeit)) == 1
    assert bau_umfang.nachtragen(tmp_path, "W", "S", {}, t0=zeit)
    nachher = json.loads((tmp_path / "_runtime/bau_berichte/W.jsonl").read_text(encoding="utf-8"))
    assert nachher == dict(quittung, umfang={})


def test_erfolg_zeigt_optionalen_bericht(tmp_path, monkeypatch, capsys):
    """Handgriff 1: ein Umschlag mit 'bericht' zeigt den Text nach Erfolg auf stderr."""
    monkeypatch.setattr(build, "_rohausgabe_pfad",
                        lambda stempel=None: tmp_path / "build_TEST_out.txt")
    env = ('<<<KS_BUILD_BEGIN>>>{"files":[{"path":"a.txt"}],'
           '"bericht":"habe a.txt gebaut, offen: nichts"}<<<KS_BUILD_END>>>')
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": env, "returncode": 0,
        "error": "", "run_status": "ok"})
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    assert rc == build.EX_OK
    err = capsys.readouterr().err
    assert "Modell-Bericht" in err
    assert "habe a.txt gebaut" in err


# --- Audit-Fix-Runde: die drei Blocker explizit ------------------------------ #

def test_blocker1_git_ignored_out_dir_zaehlt_als_dateien(tmp_path):
    """Blocker 1: liegt out_dir in einem .gitignore'ten Pfad, muss eine dort
    tatsaechlich geschriebene Datei als 'dateien' zaehlen (git --ignored)."""
    import subprocess

    def g(*a):
        subprocess.run(["git", *a], cwd=str(tmp_path), capture_output=True, text=True)
    g("init")
    g("config", "user.email", "x@y.z")
    g("config", "user.name", "x")
    (tmp_path / ".gitignore").write_text("out/\n", encoding="utf-8")
    g("add", ".gitignore")
    g("commit", "-m", "init")
    outdir = tmp_path / "out"
    outdir.mkdir()
    (outdir / "modell.py").write_text("print(1)\n", encoding="utf-8")
    status, detail = build._arbeitsbaum_hat_geschrieben(str(outdir))
    assert status == "dateien", (status, detail)


def test_blocker2_erfolg_grosser_bericht_volltext_gesichert(tmp_path, monkeypatch, capsys):
    """Blocker 2: ein Erfolgs-Bericht ueber dem Anzeige-Deckel wird als VOLLTEXT
    gesichert und die Anzeige verweist auf die Datei (kein stiller Verlust auf
    dem Erfolgs-Pfad)."""
    import json as _json
    ziel = tmp_path / "voll_out.txt"
    monkeypatch.setattr(build, "_rohausgabe_pfad", lambda stempel=None: ziel)
    grosser = "Bericht-Zeile " * 1000   # ~14000 Zeichen, > BERICHT_MAX_ZEICHEN
    assert len(grosser) > build.BERICHT_MAX_ZEICHEN
    env = ("<<<KS_BUILD_BEGIN>>>"
           + _json.dumps({"files": [{"path": "a.txt"}], "bericht": grosser})
           + "<<<KS_BUILD_END>>>")
    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": env, "returncode": 0,
        "error": "", "run_status": "ok"})
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag", tmp_path,
                                None, None, None)
    assert rc == build.EX_OK
    err = capsys.readouterr().err
    assert ziel.exists()                # Volltext liegt auf Platte
    assert str(ziel) in err             # Anzeige verweist darauf
    assert "Anzeige gekappt" in err


@pytest.mark.parametrize("trenner", ["\n", "\r\n", "\r"])
def test_blocker3_bericht_zeile_kein_fingerabdruck_praefix(capsys, trenner):
    """Blocker 3: enthaelt der Modell-Bericht eine Zeile 'FEHLER: ...', darf nach
    _zeige_bericht KEINE ausgegebene Zeile mit einem Fingerabdruck-Praefix
    beginnen (graph_prototype e1_fehlergrund)."""
    text = "Alles gut gelaufen.\nFEHLER: das ist Modelltext, kein Bau-Fehler\nWARNUNG: auch nicht\nGEHEIMNIS-RIEGEL: ebenso"
    build._zeige_bericht(text.replace("\n", trenner), "test/modell")
    err = capsys.readouterr().err
    assert "\r" not in err
    for zeile in err.split("\n"):
        assert not zeile.startswith(("FEHLER:", "WARNUNG:", "GEHEIMNIS-RIEGEL")), zeile
    # der Inhalt bleibt lesbar (nur eingerueckt)
    assert "das ist Modelltext" in err


# --- Nachtrag aus dem Code-Gegencheck (Befund B): fail-soft ist total --------- #

def test_nicht_string_ausgabe_bricht_nichts(tmp_path, monkeypatch):
    """raw_output kommt aus einer fremden Huelle — ein Nicht-String darf keinen
    TypeError ausloesen (der faellt nicht unter OSError/UnicodeError)."""
    monkeypatch.setattr(build, "_rohausgabe_pfad",
                        lambda stempel=None: tmp_path / "a_out.txt")
    for komisch in ({"a": 1}, ["x"], 42, object()):
        assert build.sichere_rohausgabe(komisch, "grund") is None


def test_pfad_fehler_bricht_den_exit_vertrag_nicht(tmp_path, monkeypatch):
    """Auch ein Fehler BEIM ERMITTELN des Pfads darf nichts nach oben lassen."""
    def _boom(stempel=None):
        raise OSError("resolve kaputt")
    monkeypatch.setattr(build, "_rohausgabe_pfad", _boom)
    assert build.sichere_rohausgabe("text", "grund") is None

    monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
        "adapter_exit": 0, "raw_output": "kein marker", "returncode": 0,
        "error": "", "run_status": "ok"})
    rc = build._cmd_build_inner(_args(out_dir=str(tmp_path)), "auftrag",
                                tmp_path, None, None, None)
    assert rc == build.EX_ENVELOPE          # Vertrag haelt


def test_melde_sicherung_schluckt_jede_ausnahme(tmp_path, monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("irgendwas")
    monkeypatch.setattr(build, "sichere_rohausgabe", _boom)
    build._melde_sicherung("text", "grund", _args())   # darf nicht werfen
