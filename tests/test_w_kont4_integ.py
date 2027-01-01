#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W-KONT-4-INTEG — Integrations-Tests: Code 7, agy-Bau-Pfad, Materialisierung, kill_fn.

B1: belegtes Kontingent-Ende -> build.EX_KONTINGENT (7), eskalation ordnet es
    VOR BAU_FEHLER als eigene Infra-Lage ein; leerer Pool bleibt Exit 1.
B2: agy als Bau-Runner — argv/Permissions-Konfigurationssatz (fail-closed,
    K1/K3-belegt) + ENV-Schalter am Kindprozess; Pruefer-Amt unveraendert.
B3: materialisiere_baum — M1 (Ziel unverändert -> exakt), M2 (fremde Aenderung
    andere Datei -> Kombination, fremde Bytes byteexakt), M3 (Kollision -> STOP,
    nichts verändert), M4 (identisch -> sauber); dazu dirty/kollision-Guards.
B4: kill_fn-Durchreichung — unbestaetigter Kill wird LAUT benannt.

Keine Provider-/Modell-Aufrufe: Runner/Adapter sind injiziert, die git-Faelle
laufen in Wegwerf-Repos (`-c user.name/-c user.email` nur am Befehl).
"""
import contextlib
import inspect
import io
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Repos und Wegwerf-Worktrees pruefen Materialisierung, bytegleiche Kombination und unveraenderte Konflikt-Ziele; gemockte Git-Aufrufe belegen diese Zusicherungen nicht.",
    zustaendig="ticket-1399",
)

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "scripts"))

import adapter_puls  # noqa: E402
import build  # noqa: E402
import cli_adapter  # noqa: E402
import eskalation  # noqa: E402


# --------------------------------------------------------------------------- #
# Wegwerf-Git-Helfer (M1-M4)
# --------------------------------------------------------------------------- #

def _git(repo, *args):
    """Ein git-Befehl im Wegwerf-Repo; Identitaet NUR am Befehl (kein Repo-Config)."""
    cp = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=fixture", "-c",
         "user.email=fixture@ks.local"] + list(args),
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert cp.returncode == 0, (args, cp.stdout, cp.stderr)
    return cp.stdout.strip()


def _schreibe(pfad, name, inhalt):
    datei = pfad / name
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(inhalt.encode("utf-8"))  # LF, ohne Newline-Translation


def _commit(repo, meldung):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", meldung)


def _worktree_ziel(repo, commit, ziel):
    _git(repo, "worktree", "add", "--detach", str(ziel), commit)


def _snapshot(ziel):
    """{relativer pfad: bytes} aller Dateien im Ziel-Arbeitsbaum."""
    out = {}
    for wurzel, _dirs, namen in os.walk(ziel):
        for n in namen:
            voll = Path(wurzel) / n
            rel = voll.relative_to(ziel).as_posix()
            out[rel] = voll.read_bytes()
    return out


# --------------------------------------------------------------------------- #
# B1 — Code 7: Kontingent-Endsignal
# --------------------------------------------------------------------------- #

def _kontingent_result(adapter_exit=1):
    return {"adapter_exit": adapter_exit, "raw_output": "", "returncode": 1,
            "error": "Adapter-Lauf fehlgeschlagen", "abbruch_grund": None,
            "abbruch_beleg": "", "run_status": "run_error",
            "zustand": None,
            "strukturierter_fehler": True,
            "strukturierter_fehler_text": "rate limit exceeded (429)",
            "strukturierter_fehler_art": "provider"}


def _lauf_cmd_build(fake_result, cli="opencode", model="openai/gpt-6.1-sol",
                    modellwahl=None):
    """cmd_build mit injiziertem run_adapter -> (exit, stderr, stdout)."""
    orig = build.run_adapter
    auftraege = []

    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        auftraege.append((cli_, model_))
        return dict(fake_result, cli=cli_, model=model_)

    build.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False,
                                     encoding="utf-8")
    tf.write("Baue eine Datei.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="wk4_out_")
    fehler, ausgabe = io.StringIO(), io.StringIO()
    try:
        args = types.SimpleNamespace(cli=cli, model=model, task_file=tf.name,
                                     out_dir=out_dir, effort=None, timeout=5)
        if modellwahl is not None:
            args.modellwahl = modellwahl
        with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
            code = build.cmd_build(args)
        return code, fehler.getvalue(), ausgabe.getvalue()
    finally:
        build.run_adapter = orig
        os.unlink(tf.name)


def test_kontingent_meta_ergibt_exit_7():
    code, err, _out = _lauf_cmd_build(_kontingent_result(adapter_exit=1))
    assert code == build.EX_KONTINGENT, code
    assert "KONTINGENT-ENDE" in err, err


def test_kontingent_bei_modell_returncode_ergibt_exit_7():
    res = _kontingent_result(adapter_exit=0)
    res["returncode"] = 1
    code, err, _out = _lauf_cmd_build(res)
    assert code == build.EX_KONTINGENT, code
    assert "KONTINGENT-ENDE" in err, err


def test_lokaler_fehler_bleibt_exit_1():
    res = _kontingent_result(adapter_exit=1)
    res["strukturierter_fehler_art"] = "local"
    code, err, _out = _lauf_cmd_build(res)
    assert code == build.EX_RUN_ERROR, code
    assert "KONTINGENT-ENDE" not in err, err


def test_leerer_pool_bleibt_exit_1_kein_kontingent():
    """Leerer Bau-Pool (kein geeignetes/freies Modell) ist der bewusste
    fail-closed-Abbruch — NIEMALS zu Kontingent umetikettiert (build.py:1146).
    `_waehle_bau_modell` liefert in genau diesem Fall None; die cmd_build-
    Verdrahtung dieses Falls wird hier geprueft (Pool-Innereien unveraendert)."""
    orig = build._waehle_bau_modell
    build._waehle_bau_modell = lambda melder=None: None
    try:
        code, err, _out = _lauf_cmd_build(_kontingent_result(),
                                          modellwahl="engine")
    finally:
        build._waehle_bau_modell = orig
    assert code == build.EX_RUN_ERROR, code
    assert "Kontingent" not in err, err


def test_ist_kontingent_ende_varianten():
    ja, grund = build._ist_kontingent_ende(_kontingent_result())
    assert ja and "Kontingent" in grund
    res = _kontingent_result()
    res["abbruch_grund"] = "kontingent_erschoepft"
    res["strukturierter_fehler_text"] = ""
    ja, grund = build._ist_kontingent_ende(res)
    assert ja and "kontingent_erschoepft" in grund
    res = _kontingent_result()
    res["strukturierter_fehler_art"] = "local"
    assert build._ist_kontingent_ende(res) == (False, "")
    res = _kontingent_result()
    res["adapter_exit"] = 3
    assert build._ist_kontingent_ende(res) == (False, "")  # Secret ist nie Konto
    sauber = {"adapter_exit": 0, "returncode": 0, "abbruch_grund": None,
              "strukturierter_fehler_art": "", "strukturierter_fehler_text": ""}
    assert build._ist_kontingent_ende(sauber) == (False, "")


def test_classify_bau_rc7_ist_kontingent_vor_bau_fehler():
    assert eskalation.classify({"build_returncode": 7}, quelle="bau") \
        is eskalation.Situation.BAU_KONTINGENT
    assert eskalation.classify({"build_returncode": 1}, quelle="bau") \
        is eskalation.Situation.BAU_FEHLER
    assert eskalation.classify({"build_returncode": 0}, quelle="bau") \
        is eskalation.Situation.GRUEN


def test_bau_kontingent_reaktion_wechselt_modell_ohne_baufehler_zaehler():
    reihe = eskalation.REAKTIONEN[eskalation.Situation.BAU_KONTINGENT]
    assert reihe[0].ziel == "bauen"
    assert reihe[0].achse == "modell"
    assert reihe[0].slot == "bauer"
    assert reihe[0].zaehler == "kontingent"
    assert reihe[0].terminal is False


def test_bau_kontingent_entscheid_wechselt_bau_modell():
    ent = eskalation.entscheide({"build_returncode": 7}, quelle="bau")
    assert ent.situation is eskalation.Situation.BAU_KONTINGENT
    assert ent.ziel == "bauen"
    assert ent.achse == "modell"
    assert ent.slot == "bauer"
    assert ent.bau_ausschluss_art == "konto"


# --------------------------------------------------------------------------- #
# B2 — agy als Bau-Runner
# --------------------------------------------------------------------------- #

def _settings(datei, regeln):
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"permissions": {"allow": regeln}}),
                     encoding="utf-8")
    return str(datei)


def test_agy_bau_argv_mit_vollstaendigem_konfigurationssatz(tmp_path, monkeypatch):
    pfad = _settings(tmp_path / "s.json", ["read_file(*)", "write_file(*)"])
    monkeypatch.setattr(cli_adapter, "AGY_SETTINGS_PATH", Path(pfad))
    argv = cli_adapter._agy_argv("agy", "agy/gemini-3.7-flash-low",
                                 prompt_text="Baue x.", bau_modus=True)
    assert "--output-format" in argv and "stream-json" in argv
    assert "-p" in argv
    assert "--permission-mode" not in argv  # K3: kein Flag ersetzt Permissions


def test_agy_bau_ohne_home_datei_laeuft_mit_inline_satz(tmp_path, monkeypatch):
    # Umgestellt (#3126): alt = ValueError "fehlt" ohne Home-Datei; neu = Bau traegt den
    # Satz inline und liest die Home-Datei nicht.
    monkeypatch.setattr(cli_adapter, "AGY_SETTINGS_PATH",
                        tmp_path / "fehlt" / "s.json")
    argv = cli_adapter._agy_argv("agy", "agy/gemini-3.7-flash-low",
                                 prompt_text="Baue x.", bau_modus=True)
    assert "--settings" in argv


def test_agy_bau_argv_fail_closed_bei_kaputtem_inline_satz(monkeypatch):
    # Umgestellt (#3126, E3): fail-closed-Zweig in _agy_argv wieder ueber _agy_argv
    # geprueft — Inline-Satz ohne write_file bricht VOR dem Senden mit ValueError ab.
    monkeypatch.setattr(cli_adapter, "_agy_inline_settings",
                        lambda profil: {"permissions": {"allow": ["read_file(*)"]}})
    with pytest.raises(ValueError):
        cli_adapter._agy_argv("agy", "agy/gemini-3.7-flash-low",
                              prompt_text="Baue x.", bau_modus=True)


def test_agy_bau_nur_lese_regel_reicht_nicht():
    # Umgestellt (#3126): gleiche Pruefung (write_file Pflicht), jetzt am Inline-Satz
    # statt an der Home-Datei.
    ok, grund = cli_adapter._agy_bau_erlaubnis(
        {"permissions": {"allow": ["read_file(*)"]}})
    assert not ok and "write_file" in grund


def test_agy_pruefer_pfad_braucht_keine_settings(tmp_path, monkeypatch):
    """Das Pruefer-Amt bleibt unveraendert: ohne bau_modus kein Settings-Zwang."""
    monkeypatch.setattr(cli_adapter, "AGY_SETTINGS_PATH",
                        tmp_path / "fehlt" / "s.json")
    argv = cli_adapter._agy_argv("agy", "agy/gemini-3.7-flash-low",
                                 prompt_text="kurz")
    assert "-p" in argv


def test_agy_env_schalter_nur_kindprozess():
    env = cli_adapter.clean_child_env(
        extra={"AGY_CLI_DISABLE_AUTO_UPDATE": "true"})
    assert env.get("AGY_CLI_DISABLE_AUTO_UPDATE") == "true"


class _AttrappeProc:
    def __init__(self, gefangen):
        self.pid = 4711
        self.returncode = 0
        self.stdin = None
        self.stdout = io.BytesIO(b"ERGEBNIS\n")   # _spawn liest BINAER
        self.stderr = io.BytesIO(b"")
        self._gefangen = gefangen

    def poll(self):
        return self.returncode


def test_spawn_extra_env_landet_im_kind_env():
    """`extra_env` (nur agy-Bau) erreicht den Kindprozess-ENV-Block."""
    gefangen = {}
    orig_popen = cli_adapter.subprocess.Popen
    cli_adapter.subprocess.Popen = (
        lambda argv, **kw: (gefangen.update(env=kw.get("env")),
                            _AttrappeProc(gefangen))[1])
    try:
        out, err, rc = cli_adapter._spawn(
            ["fake-cli", "-p", "x"], "", 0, cli=None,
            extra_env={"AGY_CLI_DISABLE_AUTO_UPDATE": "true"})
    finally:
        cli_adapter.subprocess.Popen = orig_popen
    assert rc == 0
    assert gefangen["env"].get("AGY_CLI_DISABLE_AUTO_UPDATE") == "true"
    assert "ERGEBNIS" in out


def test_cmd_run_verdrahtet_agy_env_am_bau_weg():
    """Der Dispatcher setzt den ENV-Schalter NUR bei cli=agy + bau_modus."""
    quelle = inspect.getsource(cli_adapter.cmd_run)
    assert ('spawn_kwargs["extra_env"] = {"AGY_CLI_DISABLE_AUTO_UPDATE": "true"}'
            in quelle)
    zeilen = quelle.splitlines()
    idx = [i for i, z in enumerate(zeilen)
           if 'extra_env"] = {"AGY_CLI_DISABLE_AUTO_UPDATE"' in z][0]
    kontext = "\n".join(zeilen[max(0, idx - 3):idx])
    assert '"agy"' in kontext and "erlaube_datei_schreiben" in kontext


def test_agy_pool_waehlbar_und_registry_kennbar():
    """agy ist im Bau-Pool (SCHREIBFAEHIGE_CLIS) und die Registry kennt
    agy-Modellnamen — die automatische Auswahl kann agy ziehen."""
    import model_registry  # noqa: E402
    assert "agy" in build.SCHREIBFAEHIGE_CLIS
    ok, meldung = model_registry.pruefe_modellname(
        "agy", "agy/gemini-4-carbon-low")
    assert ok, meldung


# --------------------------------------------------------------------------- #
# B3 — Materialisierung (M1-M4 + Guards)
# --------------------------------------------------------------------------- #

@pytest.fixture()
def repo(tmp_path):
    """Basis-Repo: B0 (main) + result-Zweig (baseline geaendert, neu/, weg.txt
    geloescht)."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "core.autocrlf", "false")  # byte-deterministische Fixtures
    _schreibe(r, "baseline.txt", "B0\n")
    _schreibe(r, "fremd.txt", "F0\n")
    _schreibe(r, "kollid.txt", "K0\n")
    _schreibe(r, "weg.txt", "WEG\n")
    _commit(r, "B0")
    base = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-q", "-b", "result")
    _schreibe(r, "baseline.txt", "B0+result\n")
    _schreibe(r, "neu/neu.txt", "NEU\n")
    _git(r, "rm", "-q", "weg.txt")
    _commit(r, "R")
    result = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-q", "main")
    return r, base, result


def _zweig_target(repo_r, base, aenderung):
    """Ziel-Zweig von base aus bauen, Commit-Hash zurueck."""
    _git(repo_r, "checkout", "-q", "-b", "zielx", base)
    aenderung(repo_r)
    _commit(repo_r, "T")
    target = _git(repo_r, "rev-parse", "HEAD")
    _git(repo_r, "checkout", "-q", "main")
    _git(repo_r, "branch", "-q", "-D", "zielx")
    return target


def _materialisiere(tmp_path, repo_r, base, result, target):
    ziel = tmp_path / "ziel"
    _worktree_ziel(repo_r, target, ziel)
    zeilen = []
    status, meldung, pfade = build.materialisiere_baum(
        base, result, target, str(ziel),
        melder=lambda t: zeilen.append(t))
    return ziel, status, meldung, pfade, zeilen


def test_m1_ziel_unveraendert_exakt(tmp_path, repo):
    repo_r, base, result = repo
    ziel, status, _meldung, pfade, _zeilen = _materialisiere(
        tmp_path, repo_r, base, result, base)
    assert status == "ok", _meldung
    assert (ziel / "baseline.txt").read_text(encoding="utf-8") == "B0+result\n"
    assert (ziel / "neu/neu.txt").read_text(encoding="utf-8") == "NEU\n"
    assert not (ziel / "weg.txt").exists()
    assert set(pfade) == {"baseline.txt", "neu/neu.txt", "weg.txt"}


def test_m2_fremde_aenderung_andere_datei_kombiniert_byteexakt(tmp_path, repo):
    repo_r, base, result = repo

    def aend(r):
        _schreibe(r, "fremd.txt", "F0+target\n")

    target = _zweig_target(repo_r, base, aend)
    ziel, status, _meldung, _pfade, _zeilen = _materialisiere(
        tmp_path, repo_r, base, result, target)
    assert status == "ok", _meldung
    assert (ziel / "baseline.txt").read_text(encoding="utf-8") == "B0+result\n"
    assert (ziel / "fremd.txt").read_text(encoding="utf-8") == "F0+target\n"
    baum_bytes = subprocess.run(
        ["git", "-C", str(repo_r), "show", "%s:fremd.txt" % target],
        capture_output=True).stdout
    assert (ziel / "fremd.txt").read_bytes() == baum_bytes  # byteexakt


def test_m3_kollision_stoppt_unangetastet(tmp_path, repo):
    repo_r, base, result = repo
    # result-Zweig fuer DIESEN Fall: dieselbe Datei aendern wie das Ziel.
    _git(repo_r, "checkout", "-q", "-b", "resultx", base)
    _schreibe(repo_r, "kollid.txt", "K0+result\n")
    _commit(repo_r, "R2")
    result2 = _git(repo_r, "rev-parse", "HEAD")
    _git(repo_r, "checkout", "-q", "main")
    _git(repo_r, "branch", "-q", "-D", "resultx")

    def aend(r):
        _schreibe(r, "kollid.txt", "K0+target\n")

    target = _zweig_target(repo_r, base, aend)
    ziel, status, meldung, pfade, _zeilen = _materialisiere(
        tmp_path, repo_r, base, result2, target)
    assert status == "konflikt", meldung
    assert "kollid.txt" in meldung
    assert pfade == []
    assert _git(ziel, "rev-parse", "HEAD") == target
    snapshot = _snapshot(ziel)
    assert snapshot["kollid.txt"] == b"K0+target\n"
    cp = subprocess.run(["git", "-C", str(ziel), "status", "--porcelain"],
                        capture_output=True, text=True)
    assert cp.stdout.strip() == ""  # Arbeitsbaum unangetastet


def test_m4_identische_aenderung_sauber(tmp_path, repo):
    repo_r, base, result = repo

    def aend(r):
        _schreibe(r, "baseline.txt", "B0+result\n")  # exakt wie result

    target = _zweig_target(repo_r, base, aend)
    ziel, status, _meldung, pfade, _zeilen = _materialisiere(
        tmp_path, repo_r, base, result, target)
    assert status == "ok", _meldung
    assert (ziel / "baseline.txt").read_text(encoding="utf-8") == "B0+result\n"
    # Identischer Stand ist kein Schreibvorgang: nur die echten
    # Aenderungen (neu/, geloeschtes weg.txt) erscheinen in der Pfadliste.
    assert set(pfade) == {"neu/neu.txt", "weg.txt"}


def test_dirty_ziel_stoppt_und_bewahrt_fremde_arbeit(tmp_path, repo):
    repo_r, base, result = repo
    ziel = tmp_path / "ziel"
    _worktree_ziel(repo_r, base, ziel)
    _schreibe(ziel, "fremd.txt", "F0+FRFREMD\n")  # uncommittete fremde Aenderung
    status, meldung, pfade = build.materialisiere_baum(
        base, result, base, str(ziel), melder=lambda t: None)
    assert status == "dirty", meldung
    assert pfade == []
    assert (ziel / "fremd.txt").read_text(encoding="utf-8") == "F0+FRFREMD\n"
    assert not (ziel / "neu/neu.txt").exists()  # nichts nachgetragen


def test_ungetrackte_kollision_stoppt_vor_erstem_schreiben(tmp_path, repo):
    repo_r, base, result = repo
    ziel = tmp_path / "ziel"
    _worktree_ziel(repo_r, base, ziel)
    _schreibe(ziel, "neu/neu.txt", "FREMD-DATEI\n")  # untracked auf Ergebnis-Pfad
    status, meldung, pfade = build.materialisiere_baum(
        base, result, base, str(ziel), melder=lambda t: None)
    assert status == "kollision", meldung
    assert "neu/neu.txt" in meldung
    assert pfade == []
    assert (ziel / "neu/neu.txt").read_text(encoding="utf-8") == "FREMD-DATEI\n"
    assert (ziel / "baseline.txt").read_text(encoding="utf-8") == "B0\n"


def test_materialisiere_lehnt_fehlendes_ziel_ab():
    status, meldung, pfade = build.materialisiere_baum(
        "x", "y", "z", str(Path(_ROOT) / "gibt_es_nicht_xyz"), melder=lambda t: None)
    assert status == "fehler"
    assert pfade == []


# --------------------------------------------------------------------------- #
# B4 — kill_fn-Durchreichung
# --------------------------------------------------------------------------- #

class _KindAttrappe:
    def __init__(self):
        self.pid = 4242
        self.returncode = None

    def poll(self):
        return None

    def kill(self):
        pass

    def wait(self, timeout=None):
        return self.returncode

    def resume(self):
        pass


def _lauf_run_adapter_mit_abbruch(monkeypatch, kill_erg):
    """run_adapter bis zum Abbruch fahren; Kill-Naht injiziert, kein echter
    Fremdprozess. Gibt (aufzeichnung, stderr_text) zurueck."""
    aufzeichnung = {"kill_fn_da": None, "kill_pid": None, "kill_erg": None}
    kind = _KindAttrappe()

    monkeypatch.setattr(build.subprocess, "Popen",
                        lambda argv, **kw: kind)
    monkeypatch.setattr(adapter_puls, "kill_baum", lambda proc: kill_erg)
    if os.name == "nt":
        import psutil

        # Die PID gehoert nur der Attrappe: weder einem echten Job zuweisen
        # noch einen zufaellig gleich nummerierten fremden Prozess fortsetzen.
        monkeypatch.setattr(build, "_bau_job", lambda: types.SimpleNamespace(
            zuweisen=lambda pid: None, aktive=lambda: 0,
            beenden=lambda: None, schliessen=lambda: None))
        monkeypatch.setattr(psutil, "Process", lambda pid: kind)

    def fake_warte(argv, puls_datei, on_tick=None, popen_fn=None,
                   kill_fn=None, **kw):
        aufzeichnung["kill_fn_da"] = kill_fn is not None
        proc = popen_fn(argv)
        aufzeichnung["kill_pid"] = proc.pid
        erg = kill_fn()
        aufzeichnung["kill_erg"] = erg
        assert erg is kill_erg
        raise KeyboardInterrupt()

    monkeypatch.setattr(adapter_puls, "warte_beobachtet", fake_warte)
    fehler = io.StringIO()
    with contextlib.redirect_stderr(fehler), pytest.raises(KeyboardInterrupt):
        build.run_adapter("opencode", "zai-coding-plan/glm-5.2",
                          str(_ROOT / "plan" / "_runtime" / "wk4_fake.txt"), 5)
    return aufzeichnung, fehler.getvalue()


def test_kill_fn_wird_durchgereicht_unbestaetigt_ist_laut(monkeypatch):
    erg = adapter_puls.KillErgebnis(False, False, "taskkill_rc",
                                    "taskkill rc=5 (test)")
    aufzeichnung, err = _lauf_run_adapter_mit_abbruch(monkeypatch, erg)
    assert aufzeichnung["kill_fn_da"] is True
    assert aufzeichnung["kill_pid"] == 4242
    assert "NICHT bestaetigt" in err, err
    assert "kein stiller Ersatzlauf" in err, err


def test_kill_fn_bestaetigt_ohne_stop_zeile(monkeypatch):
    erg = adapter_puls.KillErgebnis(True, True, "taskkill_baum")
    aufzeichnung, err = _lauf_run_adapter_mit_abbruch(monkeypatch, erg)
    assert aufzeichnung["kill_fn_da"] is True
    assert "NICHT bestaetigt" not in err, err


def test_warte_beobachtet_reicht_kill_fn_an_den_abbruch_durch():
    """adapter_puls-Seam (unveraendert, hier nur gegen-gestellt): kill_fn wird
    im Abbruch-Pfad gerufen und ihr KillErgebnis in die Meldung genommen."""
    class _P:
        pid = 1
        returncode = None
        stdin = None
        stdout = io.StringIO("")
        stderr = io.StringIO("")

        def poll(self):
            return None

        def kill(self):
            self.returncode = -9

    aufrufe = []
    erg = adapter_puls.KillErgebnis(False, False, "taskkill_rc", "rc=5 (test)")

    def kill_fn():
        aufrufe.append("kill")
        return erg

    def _abbruch_schlaf(_s):
        raise KeyboardInterrupt()

    fehler = io.StringIO()
    with contextlib.redirect_stderr(fehler), pytest.raises(KeyboardInterrupt):
        adapter_puls.warte_beobachtet(
            ["fake", "lauf"], "_runtime/wk4_nicht_da.json",
            intervall=0.01, popen_fn=lambda argv, **kw: _P(),
            kill_fn=kill_fn, sleep_fn=_abbruch_schlaf)
    assert aufrufe == ["kill"]
    assert "taskkill_rc" in fehler.getvalue()
