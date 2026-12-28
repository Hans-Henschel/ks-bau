"""SYS-FIXDIENST-01 E2 (b) (Ticket #4768): Kern-Schalter-Wächter an der Engstelle `cli_adapter.py run`.

Plan: `docs/vorhaben/bau-system/4768-core-worktree-waechter/BAUPLAN_SYS-FIXDIENST-01_core-worktree.md`,
Abschnitte „Meldungsvertrag“ (M1–M4) und „E2“, Tests 1, 2, 3, 4, 7, 9, 10.

Aufbau: echte Fremd-Repos (Haupt + verknuepfter Arbeitsordner) unter tmp_path; der Fake-Helfer ist die
Test-Naht `KS_FAKE_CLI` hinter dem echten `cli_adapter.py run` und setzt `core.worktree`/`core.bare` wie
der Vorfall #4597 (`GIT_DIR=<wt-gitdir> GIT_WORK_TREE=<wt> git init`, Fall d2: nur `GIT_DIR`).

Testgrenzen (E2 b):
  faengt: Meldung nach M1/M2 auf stderr bei direktem Start (`--workspace-root` und Umgebung `REPO_ROOT`),
          Vorher-Wert-Reparatur (kein `--unset`), Ausnahme-Ausgang meldet UND reicht die Ausnahme durch,
          Erkennung unter ueberlagerter Konfiguration und geerbtem `GIT_DIR`, Trennung „kein Repository“
          (Hinweis) von Aufloesungsfehler (Warnung), kein Selbst-Heilen.
  faengt NICHT: Parallel-Laeufe auf dasselbe gemeinsame Repo (bekannte Grenze: beide melden dieselbe
          Aenderung); Orcas direkten Host (`orca_ticket.py:4297`) und prozessinterne Importe von
          `cli_adapter` (rufen `main` nicht); Linux/macOS (ungemessen).
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft echte git-Config-Schreibung durch Kindprozesse (git init mit GIT_DIR/GIT_WORK_TREE) und echte cli_adapter-Prozesslaeufe; ein Double wuerde den Wirkweg nicht fangen",
    zustaendig="ticket-4768 SYS-FIXDIENST-01",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402
from scripts import ks_ort_git as og  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

MARKE = "KERN-SCHALTER-BEFUND:"
_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
_ORTSVARIABLEN = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")

FAKE_CLI = r'''
import json, os, subprocess, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))   # Pfad per KS_FAKE_CLI_ARGS (der Adapter reicht fremde Variablen nicht durch)
roh = dict(os.environ)
for a in cfg.get("aktionen", []):
    if a["art"] == "worktree":
        env = dict(roh, GIT_DIR=a["gitdir"], GIT_WORK_TREE=a["wt"])
        subprocess.run(["git", "init", "-q"], cwd=a["wt"], env=env, check=True, capture_output=True)
    elif a["art"] == "bare":
        env = dict(roh, GIT_DIR=a["gitdir"])
        env.pop("GIT_WORK_TREE", None)
        subprocess.run(["git", "init", "-q"], cwd=a["sub"], env=env, check=True, capture_output=True)
    elif a["art"] == "config":
        subprocess.run(["git", "config", "--file", a["datei"], a["schluessel"], a["wert"]],
                       check=True, capture_output=True)
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write(json.dumps({"type": "text", "sessionID": "ses_fake",
                             "part": {"type": "text", "text": "OK"}}) + "\n")
# Complete the native replay; watcher assertions below remain unchanged.
sys.stdout.write(json.dumps({"type": "step_finish", "sessionID": "ses_fake",
                             "part": {"reason": "stop"}}) + "\n")
sys.stdout.flush()
'''


def git(cwd, *args, check=True):
    env = {k: v for k, v in os.environ.items() if k not in _ORTSVARIABLEN}
    p = subprocess.run(["git", *_ID, *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, **verborgen_kwargs())
    if check:
        assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p


class Fremd:
    def __init__(self, wurzel, name="fremd"):
        self.haupt = Path(wurzel) / name
        git(wurzel, "init", "-q", "-b", "main", str(self.haupt))
        rolle = self.haupt / ".opencode" / "agent"
        rolle.mkdir(parents=True)
        (rolle / "ks-maschine.md").write_text("---\nmode: primary\n---\nRolle\n", encoding="utf-8")
        (self.haupt / "datei.txt").write_text("eins")
        git(self.haupt, "add", "-A")
        git(self.haupt, "commit", "-q", "-m", "start")
        self.wt = Path(wurzel) / (name + "_wt")
        git(self.haupt, "worktree", "add", "-q", "-b", "wtzweig", str(self.wt))
        self.gitdir = git(self.wt, "rev-parse", "--absolute-git-dir").stdout.strip()
        self.config = self.haupt / ".git" / "config"
        self.sub = self.wt / "sub"
        self.sub.mkdir()

    def lies(self, schluessel):
        p = git(self.haupt, "config", "--file", str(self.config), "--get", schluessel, check=False)
        return p.stdout.strip() if p.returncode == 0 else None

    def setze(self, schluessel, wert):
        git(self.haupt, "config", "--file", str(self.config), schluessel, wert)

    def aktion_worktree(self):
        return {"art": "worktree", "gitdir": self.gitdir, "wt": str(self.wt)}

    def aktion_bare(self):
        return {"art": "bare", "gitdir": self.gitdir, "sub": str(self.sub)}


def adapter_lauf(tmp_path, aktionen, *, workspace=None, umgebung_workspace=None, extra_env=None):
    """`python scripts/cli_adapter.py run` als echter Prozess gegen die Fake-CLI-Naht."""
    fake = tmp_path / "fake_kern_cli.py"
    fake.write_text(FAKE_CLI, encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("sag OK\n", encoding="utf-8")
    heim = tmp_path / "heim"
    heim.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in _ORTSVARIABLEN}
    cfg_datei = tmp_path / "fake_kern_cfg.json"
    cfg_datei.write_text(json.dumps({"aktionen": aktionen}), encoding="utf-8")
    env.update(KS_FAKE_CLI=str(fake), KS_FAKE_CLI_ARGS=cfg_datei.as_posix(),   # shlex: nur Schraegstriche
               PYTHONIOENCODING="utf-8", USERPROFILE=str(heim), HOME=str(heim))
    env.pop("REPO_ROOT", None)
    if umgebung_workspace is not None:
        env["REPO_ROOT"] = str(umgebung_workspace)
    env.update(extra_env or {})
    argv = [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
            "--cli", "opencode", "--model", "fake/x", "--prompt-file", str(prompt)]
    if workspace is not None:
        argv += ["--workspace-root", str(workspace)]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(_REPO), env=env, timeout=240, **verborgen_kwargs())


def marken(cp):
    return [z for z in cp.stderr.splitlines() if z.startswith(MARKE)]


def test_e2_01_core_worktree_neu_gemeldet(tmp_path):
    """Plan E2 Test 1 · Beispiel 2. Faengt: stiller Eintrag nach dem Lauf. M1 + M2 (`--unset`), Exit != 0,
    Config unveraendert."""
    fremd = Fremd(tmp_path)
    cp = adapter_lauf(tmp_path, [fremd.aktion_worktree()], workspace=fremd.haupt)
    zeilen = marken(cp)
    assert len(zeilen) == 1, cp.stderr
    z = zeilen[0]
    assert "Änderung an core.worktree im Laufzeitfenster dieses Laufs (nicht gesetzt → " in z, z
    assert z.endswith("--unset core.worktree"), z
    assert "git config --file " in z and str(fremd.config).replace("\\", "/") in z.replace("\\", "/"), z
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr)
    assert fremd.lies("core.worktree"), "kein Selbst-Heilen"


def test_e2_02_core_bare_d2_gemeldet(tmp_path):
    """Plan E2 Test 2 (Fall d2, nur geerbtes GIT_DIR). Faengt: `core.bare` false -> true bleibt stumm."""
    fremd = Fremd(tmp_path)
    assert fremd.lies("core.bare") == "false"
    cp = adapter_lauf(tmp_path, [fremd.aktion_bare()], workspace=fremd.haupt)
    zeilen = marken(cp)
    assert len(zeilen) == 1, cp.stderr
    z = zeilen[0]
    assert "Änderung an core.bare im Laufzeitfenster dieses Laufs (false → true)" in z, z
    assert z.endswith("core.bare false"), z
    assert "--unset" not in z, z
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr)
    assert fremd.lies("core.bare") == "true", "kein Selbst-Heilen"


def test_e2_03_vorher_wert_reparatur_setzt_zurueck(tmp_path):
    """Plan E2 Test 3. Faengt: Reparatur-Befehl mit `--unset`, obwohl vorher ein Wert `A` stand."""
    fremd = Fremd(tmp_path)
    a = str(fremd.haupt)
    b = str(fremd.wt)
    fremd.setze("core.worktree", a)
    vorher = fremd.lies("core.worktree")
    cp = adapter_lauf(tmp_path, [{"art": "config", "datei": str(fremd.config),
                                  "schluessel": "core.worktree", "wert": b}], workspace=fremd.haupt)
    zeilen = marken(cp)
    assert len(zeilen) == 1, cp.stderr
    z = zeilen[0]
    assert "(%s → " % vorher in z, z
    assert z.endswith("core.worktree %s" % shlex.quote(vorher)), z
    assert "--unset" not in z, z
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr)


def test_e2_03b_vorher_wert_mit_leerzeichen_gequotet(tmp_path):
    """Nachbesserung Runde 1. Faengt: Vorher-Wert mit Leerzeichen ungequotet im Ruecksetz-Befehl
    (zwei Argumente statt eines Werts)."""
    fremd = Fremd(tmp_path)
    alt = str(tmp_path / "Alter Ordner")
    fremd.setze("core.worktree", alt)
    vorher = fremd.lies("core.worktree")
    assert " " in vorher, vorher
    cp = adapter_lauf(tmp_path, [{"art": "config", "datei": str(fremd.config),
                                  "schluessel": "core.worktree", "wert": str(fremd.wt)}],
                      workspace=fremd.haupt)
    zeilen = marken(cp)
    assert len(zeilen) == 1, cp.stderr
    assert zeilen[0].endswith("core.worktree %s" % shlex.quote(vorher)), zeilen[0]


def test_e2_04_ausnahme_ausgang_meldet_und_reicht_durch(tmp_path, monkeypatch, capsys):
    """Plan E2 Test 4. Faengt: Ausnahme im Lauf verschluckt die Meldung (oder die Meldung die Ausnahme).
    Gilt fuer (b) `_mit_kern_waechter` und (a) `build._cmd_build_inner`."""
    fremd = Fremd(tmp_path)

    def setze_und_wirf(*_a, **_k):
        env = dict(os.environ, GIT_DIR=fremd.gitdir, GIT_WORK_TREE=str(fremd.wt))
        subprocess.run(["git", "init", "-q"], cwd=str(fremd.wt), env=env, check=True, capture_output=True, **verborgen_kwargs())
        raise RuntimeError("Lauf kaputt")

    # (b)
    args = types.SimpleNamespace(workspace_root=str(fremd.haupt), control_root=None)
    with pytest.raises(RuntimeError, match="Lauf kaputt"):
        ca._mit_kern_waechter(setze_und_wirf, args)
    assert MARKE in capsys.readouterr().err
    # Zustand fuer (a) von Hand zuruecksetzen (der Wächter selbst heilt nie)
    git(fremd.haupt, "config", "--file", str(fremd.config), "--unset", "core.worktree")
    # (a)
    import build
    import befunde
    monkeypatch.setattr(build, "run_adapter", setze_und_wirf)
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: 0)
    task = tmp_path / "task.txt"
    task.write_text("Baue a.txt.\n", encoding="utf-8")
    bargs = types.SimpleNamespace(cli="opencode", model="openai/gpt-6.1-sol", task_file=str(task),
                                  out_dir=str(fremd.haupt), effort=None, timeout=0)
    with pytest.raises(RuntimeError, match="Lauf kaputt"):
        build.cmd_build(bargs)
    assert MARKE in capsys.readouterr().err


def test_e2_07_direkter_start_cli_adapter_run(tmp_path):
    """Plan E2 Test 7 · Beispiel 2. Faengt: direkter Start (`python scripts/cli_adapter.py run`) meldet nichts.
    Workspace-Wurzel ueber die Umgebung (`REPO_ROOT`); die Variante `--workspace-root` steckt in Test 1/2/3."""
    fremd = Fremd(tmp_path)
    cp = adapter_lauf(tmp_path, [fremd.aktion_worktree()], umgebung_workspace=fremd.haupt)
    assert len(marken(cp)) == 1, cp.stderr
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr)


def test_e2_09_ueberlagerte_konfiguration_erkannt(tmp_path, monkeypatch, capsys):
    """Plan E2 Test 9. Faengt: Lesung ueber `git config --get` ohne `--file` (ueberlagertes `core.bare=false` bzw.
    geerbtes `GIT_DIR` verdecken den Eintrag)."""
    fremd = Fremd(tmp_path)
    ueber = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.bare", "GIT_CONFIG_VALUE_0": "false"}
    cp = adapter_lauf(tmp_path, [fremd.aktion_bare()], workspace=fremd.haupt, extra_env=ueber)
    assert len(marken(cp)) == 1 and "core.bare" in marken(cp)[0], cp.stderr
    # geerbtes GIT_DIR im Wächter-Prozess
    fremd2 = Fremd(tmp_path, "fremd2")
    monkeypatch.setenv("GIT_DIR", str(_REPO / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(_REPO))
    waechter = og.kern_waechter(str(fremd2.haupt))
    git(fremd2.haupt, "config", "--file", str(fremd2.config), "core.worktree", str(fremd2.wt))
    neu = waechter.nachher_vergleich()
    assert len(neu) == 1 and neu[0].startswith(MARKE) and "core.worktree" in neu[0], neu


def test_e2_10_aufloesung_kein_repo_und_fehler(tmp_path, monkeypatch, capsys):
    """Plan E2 Test 10. Faengt: jeder Aufloesungsfehler als „kein Repo“ gestummt (K14); falscher Alarm ohne Aenderung;
    Lesefehler als falsches Gruen."""
    # (i) Ordner ohne Repo -> nur Hinweis, kein Befund
    leer = tmp_path / "kein_repo"
    leer.mkdir()
    w = og.kern_waechter(str(leer))
    err = capsys.readouterr().err
    assert err.startswith("HINWEIS (Kern-Wächter): ausgelassen — "), err
    assert w.nachher_vergleich() == [] and MARKE not in capsys.readouterr().err
    # (ii) Fehlerfaelle -> laute Warnung, nicht „ausgelassen“
    f_head = Fremd(tmp_path, "f_head")
    (f_head.haupt / ".git" / "HEAD").write_text("kein gueltiger kopf\n")
    f_cfg = Fremd(tmp_path, "f_cfg")
    f_cfg.config.write_text("[core\n   kaputt = ===\n")
    gf = tmp_path / "gf"
    gf.mkdir()
    (gf / ".git").write_text("gitdir: " + str(tmp_path / "nirgends_gitdir") + "\n")
    for ziel in (f_head.haupt, f_cfg.haupt, gf, tmp_path / "ziel_fehlt"):
        og.kern_waechter(str(ziel))
        err = capsys.readouterr().err
        assert err.startswith("WARNUNG (Kern-Wächter): Auflösung gescheitert — "), (ziel, err)
        assert "ausgelassen" not in err, (ziel, err)
    # (iii) Lauf ohne Config-Aenderung -> keine Meldung
    ok = Fremd(tmp_path, "ok")
    w = og.kern_waechter(str(ok.haupt))
    assert w.nachher_vergleich() == []
    assert capsys.readouterr().err == ""
    cp = adapter_lauf(tmp_path, [], workspace=ok.haupt)
    assert "Kern-Wächter" not in cp.stderr and MARKE not in cp.stderr, cp.stderr
    assert cp.returncode == 0, (cp.returncode, cp.stderr)
    # (iv) Lesefehler vorher -> „ungemessen“, kein falsches Gruen und kein Befund
    monkeypatch.setattr(og, "_kern_lesen_eins", lambda config, schluessel: ("lesefehler", "boom"))
    w = og.kern_waechter(str(ok.haupt))
    err = capsys.readouterr().err
    assert "ungemessen" in err and "boom" in err, err
    assert w.nachher_vergleich() == []


def test_e2_03b_reparatur_befehl_quotet_vorher_wert_und_meldet_entfernen(tmp_path):
    """Plan E2 Test 3 (Zusatz), M1/M2: Vorher-Wert mit Leerzeichen oder `&` bleibt EIN Argument; auch eine
    Aenderung auf unbedenklichen Endzustand (Eintrag entfernt, bare true->false) wird gemeldet.
    Faengt: ungequotete Vorher-Werte im Ruecksetz-Befehl; stilles Entfernen/Zuruecksetzen."""
    haupt = tmp_path / "fremd"
    subprocess.run(["git", "init", "-q", str(haupt)], check=True, capture_output=True, **verborgen_kwargs())
    cfg = str(haupt / ".git" / "config")

    def setze(k, v):
        subprocess.run(["git", "config", "--file", cfg, k, v], check=True, capture_output=True, **verborgen_kwargs())

    setze("core.worktree", "D:/Alter Ordner & mehr")
    setze("core.bare", "true")
    w = og.kern_waechter(haupt)
    subprocess.run(["git", "config", "--file", cfg, "--unset", "core.worktree"], check=True, capture_output=True, **verborgen_kwargs())
    setze("core.bare", "false")
    zeilen = w.nachher_vergleich()
    assert len(zeilen) == 2, zeilen
    wt = [z for z in zeilen if "Änderung an core.worktree" in z][0]
    assert wt.endswith("core.worktree 'D:/Alter Ordner & mehr'"), wt
    bare = [z for z in zeilen if "Änderung an core.bare" in z][0]
    assert "(true → false)" in bare and bare.endswith("core.bare true"), bare


def _bash():
    git_exe = shutil.which("git")
    kandidaten = [Path(git_exe).parents[1] / "bin" / "bash.exe", Path(git_exe).parents[1] / "usr" / "bin" / "bash.exe"] if git_exe else []
    for k in kandidaten:
        if k.exists():
            return str(k)
    gefunden = shutil.which("bash")
    assert gefunden, "bash (Git-Bash) nicht gefunden — Rücksetz-Befehl nicht prüfbar"
    return gefunden


def test_e2_03c_ruecksetz_befehl_in_bash_stellt_wert_byte_genau_her(tmp_path):
    """Router-Festlegung Runde 2. Faengt: Rücksetz-Befehl, der bei Leerzeichen, `&`, `$` oder `%` im
    Config-Pfad oder Vorher-Wert nicht EIN Argument bleibt oder expandiert wird (in `bash -c` ausgeführt)."""
    haupt = tmp_path / "fremd mit & $x %y%"
    subprocess.run(["git", "init", "-q", str(haupt)], check=True, capture_output=True, **verborgen_kwargs())
    cfg = str(haupt / ".git" / "config")
    vorher_wert = "D:/Alter Ordner & mehr $HOME %PATH% 'x'"
    subprocess.run(["git", "config", "--file", cfg, "core.worktree", vorher_wert], check=True, capture_output=True, **verborgen_kwargs())
    w = og.kern_waechter(haupt)
    subprocess.run(["git", "config", "--file", cfg, "core.worktree", "D:/anders"], check=True, capture_output=True, **verborgen_kwargs())
    zeilen = w.nachher_vergleich()
    assert len(zeilen) == 1, zeilen
    befehl = zeilen[0].split("Reparatur-Vorschlag: ", 1)[1]
    cp = subprocess.run([_bash(), "-c", befehl], capture_output=True, text=True, **verborgen_kwargs())
    assert cp.returncode == 0, cp.stderr
    gelesen = subprocess.run(["git", "config", "--file", cfg, "--get", "core.worktree"],
                             capture_output=True, text=True, check=True, **verborgen_kwargs()).stdout.rstrip("\r\n")
    assert gelesen.encode() == vorher_wert.encode(), gelesen


def test_e2_03b_wert_mit_randleerzeichen_exakt(tmp_path):
    """Plan E2 Test 3 („Reparatur-Befehl nach M2“), Nachbesserung Audit. Faengt: `strip()` kuerzt Randleerzeichen
    des Config-Werts, Vorher-Wert und Ruecksetz-Befehl tragen dann nicht den exakten Wert."""
    haupt = tmp_path / "fremd"
    subprocess.run(["git", "init", "-q", str(haupt)], check=True, capture_output=True, **verborgen_kwargs())
    # Ein Wert mit fuehrendem Leerzeichen macht ein Repo fuer git unauflösbar; darum liegt die Config als
    # eigene Datei ausserhalb eines Repos, die Lesung wird direkt geprueft und der Befehl aus einem
    # sauber angelegten Waechter gebaut.
    cfg = str(tmp_path / "lose_config")
    alt = " D:/Alt mit Rand "
    subprocess.run(["git", "config", "--file", cfg, "core.worktree", alt], check=True, capture_output=True, **verborgen_kwargs())
    vorher = og._kern_lesen_eins(cfg, "core.worktree")
    assert vorher == ("gesetzt", alt), vorher
    w = og.kern_waechter(haupt)
    nachher = ("gesetzt", "D:/anders")
    zeile = w._befund_zeile("core.worktree", vorher, nachher)
    assert "(%s → D:/anders)" % alt in zeile, zeile
    assert zeile.endswith("core.worktree %s" % shlex.quote(alt)), zeile
