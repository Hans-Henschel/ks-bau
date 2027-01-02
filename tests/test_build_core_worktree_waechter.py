"""SYS-FIXDIENST-01 E2 (a) (Ticket #4768): Kern-Schalter-Wächter in `scripts/build.py`.

Plan: `docs/vorhaben/bau-system/4768-core-worktree-waechter/BAUPLAN_SYS-FIXDIENST-01_core-worktree.md`,
Abschnitte „Meldungsvertrag“ (M1/M2) und „E2“, Tests 5, 6, 6b, 6c, 11, 12, 13.

Aufbau: Fremd-Werkstueck = echtes Git-Repo mit verknuepftem Arbeitsordner unter tmp_path (nie ein echter
Hauptordner). Der „Fake-Helfer“ setzt `core.worktree` genau so wie der Vorfall #4597
(`GIT_DIR=<wt-gitdir> GIT_WORK_TREE=<wt> git init`). Die Tests 5, 6 und 13 fahren `build.py` als
echten Prozess gegen die Test-Naht `KS_FAKE_CLI` (echter `cli_adapter`, echte Stderr); 6b, 6c, 11 und
12 laufen im Prozess mit ersetztem `run_adapter` bzw. `adapter_puls.warte_beobachtet`.

Testgrenzen (E2 a):
  faengt: Befund im Ziel `out_dir` (Wrapper), Befund nur im Adapter-Ziel (Kanal `res["kern_schalter_befund"]`
          auch bei 60 000 Hinweiszeilen), Exit-Regel (0/EX_KONTINGENT -> EX_RUN_ERROR, EX_PATH/EX_SECRET
          bleiben), kein Weiterziehen bei Kontingent-Ende, Reihenfolge Befund vor Nachvergleich-Meldung,
          kein Selbst-Heilen.
  faengt NICHT: zwei Laeufe, die gleichzeitig auf dasselbe gemeinsame Repo schreiben (bekannte Grenze des
          Plans, beide Wrapper melden dieselbe Aenderung); Orcas direkten Host und prozessinterne Importe
          (laufen nicht durch `main`); Verhalten auf Linux/macOS (ungemessen).
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft echte git-Config-Schreibung durch Kindprozesse (git init mit GIT_DIR/GIT_WORK_TREE) und echte build.py-Prozesslaeufe; ein Double wuerde den Wirkweg nicht fangen",
    zustaendig="ticket-4768 SYS-FIXDIENST-01",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_puls  # noqa: E402
import befunde  # noqa: E402
import build  # noqa: E402
import eskalation  # noqa: E402
import modellkarte  # noqa: E402
import pruefer_rotation  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

MARKE = "KERN-SCHALTER-BEFUND:"
_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
_ORTSVARIABLEN = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")

# Fake-Helfer als KS_FAKE_CLI: fuehrt die Aktionen aus KERN_FAKE_JSON aus und gibt einen gueltigen
# opencode-Text-Strom mit Bau-Umschlag aus (Form wie tests/fixtures/fake_cli_ruhig_struct.py).
FAKE_CLI = r'''
import json, os, subprocess, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))   # Pfad per KS_FAKE_CLI_ARGS (der Adapter reicht fremde Variablen nicht durch)
roh = dict(os.environ)
for a in cfg.get("aktionen", []):
    if a["art"] == "worktree":          # Fall (a): GIT_DIR + GIT_WORK_TREE
        env = dict(roh, GIT_DIR=a["gitdir"], GIT_WORK_TREE=a["wt"])
        subprocess.run(["git", "init", "-q"], cwd=a["wt"], env=env, check=True, capture_output=True)
    elif a["art"] == "bare":            # Fall (d2): nur GIT_DIR geerbt
        env = dict(roh, GIT_DIR=a["gitdir"])
        env.pop("GIT_WORK_TREE", None)
        subprocess.run(["git", "init", "-q"], cwd=a["sub"], env=env, check=True, capture_output=True)
    elif a["art"] == "config":
        subprocess.run(["git", "config", "--file", a["datei"], a["schluessel"], a["wert"]],
                       check=True, capture_output=True)
    elif a["art"] == "datei":
        os.makedirs(os.path.dirname(a["pfad"]), exist_ok=True)
        with open(a["pfad"], "w", encoding="utf-8") as fh:
            fh.write(a.get("inhalt", "x"))
    elif a["art"] == "stderr":
        sys.stderr.write(a["text"])
        sys.stderr.flush()
    elif a["art"] == "ausnahme":
        raise RuntimeError(a["text"])
text = cfg.get("text", "")
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write(json.dumps({"type": "text", "sessionID": "ses_fake",
                             "part": {"type": "text", "text": text}}) + "\n")
# Complete native replay; watcher/exit assertions stay unchanged.
sys.stdout.write(json.dumps({"type": "step_finish", "sessionID": "ses_fake",
                             "part": {"reason": "stop"}}) + "\n")
sys.stdout.flush()
'''

UMSCHLAG_A = "<<<KS_BUILD_BEGIN>>>\n{\"files\":[{\"path\":\"a.txt\"}]}\n<<<KS_BUILD_END>>>\n"


def git(cwd, *args, check=True):
    env = {k: v for k, v in os.environ.items() if k not in _ORTSVARIABLEN}
    p = subprocess.run(["git", *_ID, *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, **verborgen_kwargs())
    if check:
        assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p


class Fremd:
    """Fremd-Werkstueck: Haupt-Repo + verknuepfter Arbeitsordner (`wt`)."""

    def __init__(self, wurzel, name):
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


def schreibe_fake(tmp_path):
    pfad = tmp_path / "fake_kern_cli.py"
    pfad.write_text(FAKE_CLI, encoding="utf-8")
    return pfad


def prozess_build(tmp_path, *, aktionen, text, out_dir, task_text="Baue a.txt.\n", extra_argv=()):
    """build.py als echter Prozess (cwd = dieses Repo), echter cli_adapter, Fake-CLI-Naht."""
    task = tmp_path / "task.txt"
    task.write_text(task_text, encoding="utf-8")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = str(schreibe_fake(tmp_path))
    cfg_datei = tmp_path / "fake_kern_cfg.json"
    cfg_datei.write_text(json.dumps({"aktionen": aktionen, "text": text}), encoding="utf-8")
    env["KS_FAKE_CLI_ARGS"] = cfg_datei.as_posix()     # shlex: nur Schraegstriche
    env["PYTHONIOENCODING"] = "utf-8"
    heim = tmp_path / "heim"
    heim.mkdir(exist_ok=True)
    env["USERPROFILE"] = str(heim)
    env["HOME"] = str(heim)
    for k in _ORTSVARIABLEN:
        env.pop(k, None)
    return subprocess.run(
        [sys.executable, str(_REPO / "scripts" / "build.py"),
         "--cli", "opencode", "--model", "dummy/modell",
         "--task-file", str(task), "--out-dir", str(out_dir), *extra_argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(_REPO), env=env, timeout=240, **verborgen_kwargs())


# --------------------------------------------------------------------------- #
# Test 5 · Beispiel 2 — out_dir ≠ Workspace-Wurzel/CWD, echter Prozess
# --------------------------------------------------------------------------- #
def test_e2_05_fremd_werkstueck_out_dir_ungleich_workspace(tmp_path):
    """Plan E2 Test 5. Faengt: Befund im Fremd-Repo `out_dir` bleibt stumm, weil nur CWD (Steuer-Repo) geprueft
    wuerde. M1 mit `<vorher>` = nicht gesetzt, M2 mit `--unset`, Exit EX_RUN_ERROR, Config unveraendert."""
    fremd = Fremd(tmp_path, "fremd")
    cp = prozess_build(
        tmp_path, out_dir=fremd.haupt, text=UMSCHLAG_A,
        aktionen=[fremd.aktion_worktree(), {"art": "datei", "pfad": str(fremd.haupt / "a.txt")}])
    zeilen = [z for z in cp.stderr.splitlines() if z.startswith(MARKE)]
    assert zeilen, cp.stderr
    z = zeilen[0]
    assert "Änderung an core.worktree im Laufzeitfenster dieses Laufs (nicht gesetzt → " in z, z
    assert "Reparatur-Vorschlag: git config --file " in z and " --unset core.worktree" in z, z
    assert str(fremd.config).replace("\\", "/") in z.replace("\\", "/"), z
    assert cp.returncode == build.EX_RUN_ERROR, (cp.returncode, cp.stderr)
    assert fremd.lies("core.worktree"), "kein Selbst-Heilen: der Eintrag bleibt"


# --------------------------------------------------------------------------- #
# Test 6 / 6b / 6c — Exit-Prioritaet
# --------------------------------------------------------------------------- #
def test_e2_06_befund_plus_fremde_datei_exit_path(tmp_path):
    """Plan E2 Test 6. Faengt: Befund unerwaehnt neben „nicht zugewiesene Datei“; Exit bleibt EX_PATH."""
    fremd = Fremd(tmp_path, "fremd")
    task = ("Baue a.txt.\n<<<KS_ASSIGNED_FILES_BEGIN>>>[\"a.txt\"]<<<KS_ASSIGNED_FILES_END>>>\n")
    cp = prozess_build(
        tmp_path, out_dir=fremd.haupt, text=UMSCHLAG_A, task_text=task,
        aktionen=[fremd.aktion_worktree(),
                  {"art": "datei", "pfad": str(fremd.haupt / "a.txt")},
                  {"art": "datei", "pfad": str(fremd.haupt / "fremd.txt")}])
    assert any(z.startswith(MARKE) for z in cp.stderr.splitlines()), cp.stderr
    assert "nicht zugewiesene Datei(en): fremd.txt" in cp.stderr, cp.stderr
    assert cp.returncode == build.EX_PATH, (cp.returncode, cp.stderr)


def _in_prozess(monkeypatch, tmp_path, fake_run_adapter, out_dir, task_text="Baue a.txt.\n"):
    """cmd_build im Prozess mit ersetztem run_adapter (Muster tests/test_build.py::test_q)."""
    task = tmp_path / "task.txt"
    task.write_text(task_text, encoding="utf-8")
    monkeypatch.setattr(build, "run_adapter", fake_run_adapter)
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: 0)
    args = types.SimpleNamespace(cli="opencode", model="openai/gpt-6.1-sol", task_file=str(task),
                                 out_dir=str(out_dir), effort=None, timeout=0)
    ausgabe, fehler = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
        code = build.cmd_build(args)
    return code, fehler.getvalue(), ausgabe.getvalue()


def _fake_adapter_mit_befund(fremd, **ergebnis):
    """Fake-Helfer im Prozess: setzt den Eintrag wie der Vorfall und liefert `ergebnis`."""
    def fake(cli, model, prompt_file, timeout, effort=None, **kw):
        env = {k: v for k, v in os.environ.items()}
        env.update(GIT_DIR=fremd.gitdir, GIT_WORK_TREE=str(fremd.wt))
        subprocess.run(["git", "init", "-q"], cwd=str(fremd.wt), env=env, check=True,
                       capture_output=True, **verborgen_kwargs())
        return dict({"cli": cli, "model": model, "adapter_exit": 0, "raw_output": UMSCHLAG_A,
                     "returncode": 0, "error": "", "abbruch_grund": None, "abbruch_beleg": "",
                     "run_status": "ok", "zustand": None}, **ergebnis)
    return fake


def test_e2_06b_befund_plus_geheimnis_exit_secret(tmp_path, monkeypatch):
    """Plan E2 Test 6b. Faengt: Befund geht neben der Geheimnis-Meldung verloren; Exit bleibt EX_SECRET."""
    fremd = Fremd(tmp_path, "fremd")
    code, fehler, _aus = _in_prozess(
        monkeypatch, tmp_path,
        _fake_adapter_mit_befund(fremd, adapter_exit=3, returncode=None, raw_output="",
                                 error="gesperrter Pfad"),
        fremd.haupt)
    assert any(z.startswith(MARKE) for z in fehler.splitlines()), fehler
    assert "GEHEIMNIS-RIEGEL" in fehler, fehler
    assert code == build.EX_SECRET, code


def test_e2_06c_befund_sonst_gruen_exit_run_error(tmp_path, monkeypatch):
    """Plan E2 Test 6c. Faengt: sonst gruener Lauf (Exit 0) trotz Befund; Befund auch in der Abschlussmeldung."""
    fremd = Fremd(tmp_path, "fremd")
    (fremd.haupt / "a.txt").write_text("x")
    code, fehler, _aus = _in_prozess(monkeypatch, tmp_path, _fake_adapter_mit_befund(fremd), fremd.haupt)
    zeilen = [z for z in fehler.splitlines() if z.startswith(MARKE)]
    assert len(zeilen) >= 2, "sofort UND in der Abschlussmeldung: %r" % fehler
    assert code == build.EX_RUN_ERROR, code
    assert fremd.lies("core.worktree"), "kein Selbst-Heilen"


# --------------------------------------------------------------------------- #
# Test 11 / 12 — Kontingent-Ende: kein Weiterziehen bei Befund
# --------------------------------------------------------------------------- #
_KONT_RES = {"adapter_exit": 1, "returncode": None, "error": "", "abbruch_grund": "kontingent_erschoepft",
             "raw_output": "", "abbruch_beleg": "level=ERROR error.error=quota_exhausted — Konto leer",
             "kontingent": True}


def _k(cli, model, konto):
    return ({"cli": cli, "model": model, "rang_gesperrt": 0,
             "familie": "test", "konto": konto},
            {"freigabe": frozenset({"bau"}), "basismodell": model})


def _schleife(monkeypatch, tmp_path, out_dir, run_adapter_fn, *, aufrufe, warte=None):
    """cmd_build mit --modellwahl bauer und zwei Konten; zaehlt `_cmd_build_inner_lauf`-Aufrufe."""
    pool, karte = [], {}
    for k, v in (_k("opencode", "konto-a/m1", "konto-a"), _k("opencode", "konto-b/m2", "konto-b")):
        pool.append(k)
        karte[(k["cli"], k["model"])] = v
    auftrag = tmp_path / "auftrag.txt"
    auftrag.write_text("Baue eine Datei.\n", encoding="utf-8")
    monkeypatch.setattr(eskalation, "kandidaten", lambda rolle, *a, **kw: [dict(k) for k in pool])
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(build, "_ist_kontingent_ende",
                        lambda res: ((True, "konto leer (Attrappe)") if res.get("kontingent") or
                                     res.get("abbruch_grund") == "kontingent_erschoepft" else (False, "")))
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: 0)
    monkeypatch.setattr(build, "_merke_bau_kontingent", lambda res: None)
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "vermerk.json"))
    monkeypatch.setenv("KS_FAKE_CLI", "1")
    if run_adapter_fn is not None:
        monkeypatch.setattr(build, "run_adapter", run_adapter_fn)
    if warte is not None:
        monkeypatch.setattr(adapter_puls, "warte_beobachtet", warte)
    echt = build._cmd_build_inner_lauf

    def zaehlend(*a, **kw):
        aufrufe.append(1)
        return echt(*a, **kw)
    monkeypatch.setattr(build, "_cmd_build_inner_lauf", zaehlend)
    args = types.SimpleNamespace(cli=None, model=None, modellwahl="bauer", task_file=str(auftrag),
                                 out_dir=str(out_dir), effort=None, timeout=5, bau_ausschluss=None,
                                 wahl_bericht=None, welle_id=None, set_id=None)
    ausgabe, fehler = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
        code = build.cmd_build(args)
    return code, fehler.getvalue()


def test_e2_11_befund_plus_kontingent_kein_zweiter_lauf(tmp_path, monkeypatch):
    """Plan E2 Test 11. Faengt: bei Befund + Kontingent-Ende startet die Schleife den naechsten Versuch.
    Zusatz (gruen): Kontingent-Ende ohne Befund zieht weiter wie bisher."""
    fremd = Fremd(tmp_path, "fremd")
    laeufe = []
    fake_befund = _fake_adapter_mit_befund(fremd, **{k: v for k, v in _KONT_RES.items()
                                                    if k not in ("raw_output",)}, raw_output="")

    def mit_zaehlung(*a, **kw):
        laeufe.append(1)
        return fake_befund(*a, **kw)
    aufrufe = []
    code, fehler = _schleife(monkeypatch, tmp_path, fremd.haupt, mit_zaehlung, aufrufe=aufrufe)
    assert code == build.EX_RUN_ERROR, (code, fehler)
    assert len(aufrufe) == 1 and len(laeufe) == 1, (aufrufe, laeufe)
    assert any(z.startswith(MARKE) for z in fehler.splitlines()), fehler


def test_e2_11_zusatz_kontingent_ohne_befund_zieht_weiter(tmp_path, monkeypatch):
    fremd = Fremd(tmp_path, "fremd")
    nummer = []

    def ohne_befund(cli, model, prompt_file, timeout, effort=None, **kw):
        nummer.append(1)
        if len(nummer) == 1:
            return dict(_KONT_RES, cli=cli, model=model, run_status=None, zustand=None)
        return {"cli": cli, "model": model, "adapter_exit": 0, "raw_output": UMSCHLAG_A,
                "returncode": 0, "error": "", "abbruch_grund": None, "abbruch_beleg": "",
                "run_status": "ok", "zustand": None}
    (fremd.haupt / "a.txt").write_text("x")
    aufrufe = []
    code, fehler = _schleife(monkeypatch, tmp_path, fremd.haupt, ohne_befund, aufrufe=aufrufe)
    assert code == build.EX_OK, (code, fehler)
    assert len(aufrufe) == 2, aufrufe


def _lange_stderr(marke_zeile):
    # Plan Test 12: 60 000 Hinweiszeilen VOR der Marke (gemessen K16: Marke steht nur im vollen stderr).
    return "[S1-1] Lauf arbeitet in X (Parameter) · Steuerbaum Y\n" * 60000 + marke_zeile + "\n"


def test_e2_12_befund_nur_adapter_ziel_kontingent_lange_ausgabe(tmp_path, monkeypatch):
    """Plan E2 Test 12. Faengt: Marke geht im Kanal `res["stderr_tail"]` (vom Kind-Auszug ueberschrieben) und
    in `error[:500]` verloren; ohne Kanal zieht die Schleife bei Kontingent-Ende weiter."""
    adapter_ziel = Fremd(tmp_path, "adapterziel")     # Adapter-Ziel ≠ out_dir
    out_dir = tmp_path / "ausgabe"
    out_dir.mkdir()
    marke_zeile = ("%s Änderung an core.worktree im Laufzeitfenster dieses Laufs (nicht gesetzt → %s) — "
                   "Reparatur-Vorschlag: git config --file %s --unset core.worktree"
                   % (MARKE, adapter_ziel.wt, adapter_ziel.config))
    umschlag = json.dumps({"cli": "opencode", "model": "x", "raw_output": "", "meta": {
        "returncode": None, "run_status": "abgebrochen", "abbruch_grund": "kontingent_erschoepft",
        "abbruch_beleg": "quota", "zustand": "blockiert",
        "stderr_tail": "Kind-CLI-Auszug ohne die Marke"}})
    warte_aufrufe = []

    def warte(argv, puls_datei, on_tick=None, **kw):
        warte_aufrufe.append(1)
        return 1, umschlag, _lange_stderr(marke_zeile)

    # (1) Kanal im Ergebnis-Dict
    monkeypatch.setattr(adapter_puls, "warte_beobachtet", warte)
    with contextlib.redirect_stderr(io.StringIO()):
        res = build.run_adapter("opencode", "x", "prompt.txt", 0)
    assert res["stderr_tail"] == "Kind-CLI-Auszug ohne die Marke"        # Ueberschreibung wie bisher
    assert res["kern_schalter_befund"] == [marke_zeile], res.get("kern_schalter_befund")
    # (2) ganzer Weg: sofort auf Stderr, EX_RUN_ERROR, kein zweiter Lauf
    del warte_aufrufe[:]
    aufrufe = []
    code, fehler = _schleife(monkeypatch, tmp_path, out_dir, None, aufrufe=aufrufe, warte=warte)
    assert any(z.startswith(MARKE) for z in fehler.splitlines()), fehler[-2000:]
    assert code == build.EX_RUN_ERROR, code
    assert len(aufrufe) == 1 and len(warte_aufrufe) == 1, (aufrufe, warte_aufrufe)


# --------------------------------------------------------------------------- #
# Test 13 · Beispiel 2 — Befund nur im Adapter-Ziel plus Nachvergleich-Fehler (echter Prozess)
# --------------------------------------------------------------------------- #
def test_e2_13_befund_nur_adapter_ziel_plus_nachvergleich(tmp_path):
    """Plan E2 Test 13. Faengt: Befund aus dem Adapter-Ziel steht nicht oder erst NACH der Nachvergleich-Meldung;
    Exit bleibt EX_PATH."""
    adapter_ziel = Fremd(tmp_path, "adapterziel")
    out_dir = tmp_path / "ausgabe"
    out_dir.mkdir()
    task = ("Baue a.txt.\n<<<KS_ASSIGNED_FILES_BEGIN>>>[\"a.txt\"]<<<KS_ASSIGNED_FILES_END>>>\n")
    cp = prozess_build(
        tmp_path, out_dir=out_dir, text=UMSCHLAG_A, task_text=task,
        extra_argv=["--workspace-root", str(adapter_ziel.haupt), "--control-root", str(_REPO)],
        aktionen=[adapter_ziel.aktion_worktree(),
                  {"art": "datei", "pfad": str(out_dir / "a.txt")},
                  {"art": "datei", "pfad": str(out_dir / "fremd.txt")}])
    zeilen = cp.stderr.splitlines()
    marke_index = next((i for i, z in enumerate(zeilen) if z.startswith(MARKE)), None)
    nach_index = next((i for i, z in enumerate(zeilen) if "Zuweisungs-Nachvergleich: nicht zugewiesene" in z), None)
    assert marke_index is not None, cp.stderr
    assert nach_index is not None, cp.stderr
    assert marke_index < nach_index, (marke_index, nach_index)
    assert cp.returncode == build.EX_PATH, (cp.returncode, cp.stderr)


def test_e2_12b_echte_aenderung_im_adapter_ziel_plus_kontingent(tmp_path, monkeypatch):
    """Nachbesserung Runde 3 zu Plan E2 Test 12. Faengt: die Marke im Adapter-Ziel stammt hier aus einer
    ECHTEN Config-Aenderung (Fake-Helfer `git init` mit GIT_DIR/GIT_WORK_TREE) und dem echten Wächter,
    nicht aus einem selbst geschriebenen Marken-Text; Kontingent-Ende ohne zweiten Lauf."""
    from scripts import ks_ort_git
    adapter_ziel = Fremd(tmp_path, "adapterziel")
    out_dir = tmp_path / "ausgabe"
    out_dir.mkdir()
    umschlag = json.dumps({"cli": "opencode", "model": "x", "raw_output": "", "meta": {
        "returncode": None, "run_status": "abgebrochen", "abbruch_grund": "kontingent_erschoepft",
        "abbruch_beleg": "quota", "zustand": "blockiert", "stderr_tail": "Kind-CLI-Auszug"}})
    warte_aufrufe = []

    def warte(argv, puls_datei, on_tick=None, **kw):
        warte_aufrufe.append(1)
        w = ks_ort_git.kern_waechter(adapter_ziel.haupt)          # vorher lesen (Adapter-Prozess-Rolle)
        env = dict(os.environ, GIT_DIR=adapter_ziel.gitdir, GIT_WORK_TREE=str(adapter_ziel.wt))
        subprocess.run(["git", "init", "-q"], cwd=str(adapter_ziel.wt), env=env, check=True,
                       capture_output=True, **verborgen_kwargs())
        puffer = io.StringIO()
        with contextlib.redirect_stderr(puffer):
            w.nachher_vergleich()
        return 1, umschlag, "[S1-1] Hinweis\n" * 1000 + puffer.getvalue()

    aufrufe = []
    code, fehler = _schleife(monkeypatch, tmp_path, out_dir, None, aufrufe=aufrufe, warte=warte)
    assert any(z.startswith(MARKE) and "core.worktree" in z for z in fehler.splitlines()), fehler[-2000:]
    assert code == build.EX_RUN_ERROR, code
    assert len(aufrufe) == 1 and len(warte_aufrufe) == 1, (aufrufe, warte_aufrufe)
    assert adapter_ziel.lies("core.worktree"), "kein Selbst-Heilen"


def test_e2_14_waechter_warnung_adapter_ziel_sichtbar_exit_unveraendert(tmp_path):
    """Router-Festlegung Runde 2. Faengt: Warnzeile des Wächters (Auflösung gescheitert, kaputter HEAD im
    Adapter-Ziel) geht im abgefangenen Adapter-stderr verloren, obwohl der Build sonst grün ist; eine
    Warnung darf den Exit nicht aendern."""
    kaputt = tmp_path / "kaputt"
    git(tmp_path, "init", "-q", "-b", "main", str(kaputt))
    (kaputt / ".opencode" / "agent").mkdir(parents=True)
    (kaputt / ".opencode" / "agent" / "ks-maschine.md").write_text("---\nmode: primary\n---\nRolle\n",
                                                                   encoding="utf-8")
    (kaputt / ".git" / "HEAD").write_text("kaputter HEAD\n", encoding="utf-8")
    out_dir = tmp_path / "ausgabe"
    out_dir.mkdir()
    task = ("Baue a.txt.\n<<<KS_ASSIGNED_FILES_BEGIN>>>[\"a.txt\"]<<<KS_ASSIGNED_FILES_END>>>\n")
    cp = prozess_build(
        tmp_path, out_dir=out_dir, text=UMSCHLAG_A, task_text=task,
        extra_argv=["--workspace-root", str(kaputt), "--control-root", str(_REPO)],
        aktionen=[{"art": "datei", "pfad": str(out_dir / "a.txt")}])
    warnungen = [z for z in cp.stderr.splitlines()
                 if z.startswith("WARNUNG (Kern-Wächter): Auflösung gescheitert")]
    assert len(warnungen) >= 2, cp.stderr          # vom Adapter selbst UND vom Build-Abschluss wiederholt
    assert not any(z.startswith(MARKE) for z in cp.stderr.splitlines()), cp.stderr
    assert cp.returncode == build.EX_OK, (cp.returncode, cp.stderr)
