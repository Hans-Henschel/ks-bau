"""Abgenommene Beispiele SYS-FIXDIENST-01, #4768, Pruefziffer dc0fb680f592.

Quelle: BAUPLAN_SYS-FIXDIENST-01_core-worktree.md, Beispiele 1-3 und M1-M5.
Nur diese Datei wird gebaut; Abhaengigkeiten: echte Git-Temp-Repos,
welle_merge._hauptordner_nachziehen/pr_landen, build.py, cli_adapter.py run.
Produktcode-Aenderungen: leer.

Gefangene Fehler vor dem Testbau:
1: Landung schreibt trotz core.worktree in einen sauberen falschen Ordner.
2: Helfer veraendert gemeinsame Config unbemerkt; Fehler-/Kontingent-Prioritaet.
3: Kein-Repo, unveraenderter Lauf und kaputter HEAD werden verwechselt.
Bestand vor Bau: git grep -n core.worktree 8a475a2a32 -- tests: leer.
Grenzen: keine parallelen Schreiber, kein echter Fremd-Klon, kein Netz.
"""

import os
from pathlib import Path
import shlex
import subprocess
import sys

import pytest

import build
import cli_adapter
import ticket_sitzung
import welle_merge
from start_hilfe import verborgen_kwargs


ROOT = Path(__file__).resolve().parents[1]
# H6: 60 s aus dem vorhandenen Adapter-Beispieltest; nur Haengerschutz,
# keine Synchronisation und kein Produkt-Limit.
TIMEOUT = 60
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Config und Prozess-stderr/Exit sind die Zusicherung; "
    "ein gemockter Waechter wuerde sie nicht belegen.",
    zustaendig="SYS-FIXDIENST-01",
)


def _env():
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_", "KS_", "CLAUDE"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true",
               GIT_SEQUENCE_EDITOR="true", EDITOR="true", GIT_PAGER="cat",
               PYTHONIOENCODING="utf-8")
    # conftest isoliert Akten, Messordner und Einlass; Kinder muessen das erben.
    for name in ("KS_BEFUNDE_DIR", "KS_TOR_TEXTFILE_DIR", "KS_START_DIR",
                 "KS_CPU_MESSUNG", "KS_START_KOORDINATION"):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def _run(argv, cwd, env=None):
    return subprocess.run(
        list(map(str, argv)), cwd=cwd, env=env or _env(),
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=TIMEOUT, **verborgen_kwargs(),
    )


def _git(repo, *args):
    cp = _run(["git", "-C", repo, "-c", "user.name=Beispiel",
               "-c", "user.email=beispiel@invalid", *args], repo)
    assert cp.returncode == 0, (args, cp.stdout, cp.stderr)
    return cp.stdout.strip()


def _repo(path):
    path.mkdir(parents=True)
    _git(path, "init", "-b", "main")
    (path / "datei.txt").write_bytes(b"eins\n")
    _git(path, "add", "datei.txt")
    _git(path, "commit", "-m", "eins")
    return path


def _snapshot(path):
    return {p.relative_to(path).as_posix(): p.read_bytes()
            for p in path.rglob("*") if p.is_file()}


def _fake_lauf(base, ziel, *, art="still", weg="adapter", gitdir=None,
               modus="worktree"):
    """V1-Abweichung: echte Prozess-Huelle fuer stderr/Exit und CLI-Umgebung.

    Nur die Fremd-CLI ist fake; Git und beide oeffentlichen Skript-Einstiege echt.
    Eingaben stehen im Fake selbst, nicht in durchgefilterten Env-Variablen.
    """
    base.mkdir(parents=True, exist_ok=True)
    zaehler = base / "starts.txt"
    fake = base / "fake_cli.py"
    fake.write_text(
        "import json, os, pathlib, subprocess, sys\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        f"p=pathlib.Path({str(zaehler)!r})\n"
        "with p.open('a', encoding='utf-8') as f: f.write('start\\n')\n"
        f"gitdir={str(gitdir) if gitdir else None!r}\n"
        "if gitdir:\n"
        "    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}\n"
        "    env.update(GIT_DIR=gitdir, GIT_CONFIG_NOSYSTEM='1', "
        "GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0', GIT_PAGER='cat', "
        "GIT_EDITOR='true', GIT_SEQUENCE_EDITOR='true', EDITOR='true')\n"
        f"    if {modus!r} == 'worktree': env['GIT_WORK_TREE']={str(ziel)!r}\n"
        f"    cwd=pathlib.Path({str(ziel)!r})/'unterordner'\n"
        "    cwd.mkdir(exist_ok=True)\n"
        "    subprocess.run(['git','init','-q'], cwd=cwd, env=env, check=True,\n"
        f"                   stdin=subprocess.DEVNULL, timeout={TIMEOUT})\n"
        f"art={art!r}\n"
        f"if art == 'pfad': (pathlib.Path({str(ziel)!r})/'fremd.txt').write_text('fremd')\n"
        "text='<<<KS_BUILD_BEGIN>>>{\"files\":[{\"path\":\"datei.txt\"}]}<<<KS_BUILD_END>>>'\n"
        "if art == 'kontingent':\n"
        "    print(json.dumps({'type':'error','error':{'name':'APIError','data':{\n"
        "        'statusCode':429,'message':'rate limit exceeded (429)',"
        "'isRetryable':True}}}))\n"
        "else:\n"
        "    print(json.dumps({'type':'assistant','message':{'content':[\n"
        "        {'type':'text','text':text}]},'session_id':'beispiel'}))\n"
        "    print(json.dumps({'type':'result','subtype':'success','is_error':False,\n"
        "        'result':text,'session_id':'beispiel'}))\n",
        encoding="utf-8",
    )
    prompt = base / "auftrag.txt"
    prompt.write_text(
        'Nur datei.txt quittieren.\n'
        '<<<KS_ASSIGNED_FILES_BEGIN>>>["datei.txt"]<<<KS_ASSIGNED_FILES_END>>>\n',
        encoding="utf-8")
    env = _env()
    env["KS_FAKE_CLI"] = str(fake)
    # Der Modell-Pool ist fest; keine echte Konto-Abfrage im Bau-Vorlauf.
    env["KS_KONTINGENT_LESEN"] = "aus"
    # Netz ist eine Systemgrenze: auch die optionale Last-Auskunft darf
    # keinen lokalen Prometheus ansprechen. Nur im Wegwerf-Kindprozess.
    (base / "sitecustomize.py").write_text(
        "import sys\n"
        "def kein_netz(event, args):\n"
        "    if event == 'socket.connect': raise OSError('Netz im Beispieltest gesperrt')\n"
        "sys.addaudithook(kein_netz)\n", encoding="utf-8")
    env["PYTHONPATH"] = str(base)
    if art == "kontingent":
        rollen = base / ".opencode/agent"
        rollen.mkdir(parents=True)
        (rollen / "ks-maschine.md").write_text(
            "---\ndescription: Testattrappe\nmode: all\n---\n"
            "Auftrag steht in der Prompt-Datei.\n", encoding="utf-8")
    if weg == "adapter":
        argv = [sys.executable, ROOT / "scripts/cli_adapter.py", "run",
                "--cli", "claude", "--model", "sonnet",
                "--prompt-file", prompt, "--workspace-root", ziel]
    else:
        # Steuer-CWD und out_dir sind absichtlich verschiedene Repos.
        argv = [sys.executable, ROOT / "scripts/build.py",
                "--cli", "opencode" if art == "kontingent" else "claude",
                "--model", "dummy/modell" if art == "kontingent" else "sonnet",
                "--task-file", prompt, "--out-dir", ziel]
        if art == "kontingent":
            # Nur der Modell-Pool ist fake: echte Auswahl, Weiterzieh-Schleife,
            # Wrapper und Adapter bleiben aktiv. Zwei freie Konten sorgen dafuer,
            # dass unerlaubtes Weiterziehen einen zweiten Fake-Start erzeugt.
            launcher = base / "modellwahl.py"
            launcher.write_text(
                "import os, sys\n"
                f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
                "import build, eskalation, modellkarte, pruefer_rotation\n"
                "pool=[{'cli':'opencode','model':k+'/modell',"
                "'familie':'test','konto':k,'rang_gesperrt':0} for k in ('konto-a','konto-b')]\n"
                "karte={(k['cli'],k['model']):"
                "{'freigabe':frozenset({'bau'}),'basismodell':k['model']} "
                "for k in pool}\n"
                "eskalation.kandidaten=lambda *a, **kw: [dict(k) for k in pool]\n"
                "modellkarte.kategorie_quelle=lambda: karte\n"
                # Konto-Vermerke duerfen keine echte Kontosperre schreiben.
                "build._merke_bau_kontingent=lambda res: None\n"
                f"os.environ[pruefer_rotation.SPEICHER_ENV]={str(base / 'rotation.json')!r}\n"
                "sys.exit(build.main())\n", encoding="utf-8")
            argv = [sys.executable, launcher, "--modellwahl", "bauer",
                    "--task-file", prompt, "--out-dir", ziel]
    cp = _run(argv, base, env)
    assert zaehler.exists(), ("Fake-Helfer wurde nicht gestartet", cp.stderr)
    return cp, zaehler.read_text(encoding="utf-8").splitlines()


def test_beispiel_1_landeweg_blockiert_bei_kern_schalter(tmp_path, monkeypatch):
    """Beispiel 1: M5 am Eingang; kein Fetch/Merge/Push, beide Ordner unveraendert."""
    for variante in ("sauber_falsch", "fehlt"):
        base = tmp_path / variante
        haupt = _repo(base / "haupt")
        origin = _repo(base / "origin")
        # Gleicher Ausgangs-Commit ohne Annahme ueber zufaellige Commit-Hashes.
        _git(haupt, "remote", "add", "origin", str(origin))
        _git(haupt, "fetch", "origin")
        _git(haupt, "reset", "--hard", "origin/main")
        falsch = base / "falsch"
        if variante == "sauber_falsch":
            falsch.mkdir()
            (falsch / "datei.txt").write_bytes(b"eins\n")
        (origin / "datei.txt").write_bytes(b"zwei\n")
        _git(origin, "commit", "-am", "zwei")
        config = haupt / ".git/config"
        wert = falsch.as_posix()
        _git(haupt, "config", "--file", str(config), "core.worktree", wert)
        vorher = _snapshot(haupt), _snapshot(falsch), _snapshot(origin)
        aufrufe = []
        echt = welle_merge._git

        def beobachtet(args_list, cwd=None):
            aufrufe.append(list(args_list))
            return echt(args_list, cwd=cwd)

        def kein_netz(*args, **kwargs):
            raise AssertionError("Block muss vor jedem gh-Aufruf liegen")

        with monkeypatch.context() as m:
            m.setattr(welle_merge, "_git", beobachtet)
            m.setattr(welle_merge, "_gh", kein_netz)
            ok, grund = welle_merge._hauptordner_nachziehen(str(haupt))
            erwartet = (f"core.worktree gesetzt auf {wert} in {config.resolve()}"
                        " — Änderungsstand unbekannt, nichts überschrieben")
            assert not ok, grund
            assert erwartet in grund, grund
            ergebnis = ticket_sitzung._pr_landen_mit_vortest(
                welle_merge, "fixture/kein-netz", str(haupt), "ticket/beispiel",
                _git(origin, "rev-parse", "HEAD"), titel="Beispiel")
            assert ergebnis.status == "BLOCKED", ergebnis
            assert erwartet in ergebnis.message, ergebnis.message
        assert not any(set(a) & {"fetch", "merge", "push"} for a in aufrufe), aufrufe
        assert (_snapshot(haupt), _snapshot(falsch), _snapshot(origin)) == vorher


def test_beispiel_2_waechter_meldet_nach_helfer_lauf(tmp_path):
    """Beispiel 2: M1/M2 nach echtem Helfer, Fehler bleibt, kein Selbst-Heilen."""
    for weg, modus, art in (
        ("adapter", "worktree", "still"),
        ("adapter", "bare", "still"),
        ("build", "worktree", "still"),
        ("build", "worktree", "pfad"),
        ("build", "worktree", "kontingent"),
    ):
        base = tmp_path / f"{weg}_{modus}_{art}"
        haupt = _repo(base / "haupt")
        wt = base / "wt"
        _git(haupt, "worktree", "add", "-b", "helfer", str(wt))
        gitdir = Path(_git(wt, "rev-parse", "--absolute-git-dir"))
        config = (haupt / ".git/config").resolve()
        steuer = _repo(base / "steuer")
        steuer_vorher = (steuer / ".git/config").read_bytes()
        cp, starts = _fake_lauf(steuer, wt, weg=weg, modus=modus, art=art,
                               gitdir=gitdir)
        schluessel = "core.bare" if modus == "bare" else "core.worktree"
        vorher = "false" if modus == "bare" else "nicht gesetzt"
        nachher = _git(haupt, "config", "--file", str(config), "--get", schluessel)
        assert nachher == ("true" if modus == "bare" else wt.as_posix())
        prefix = (f"KERN-SCHALTER-BEFUND: Änderung an {schluessel} im Laufzeitfenster "
                  f"dieses Laufs ({vorher} → {nachher}) — Reparatur-Vorschlag: ")
        zeilen = [z for z in cp.stderr.splitlines() if z.startswith(prefix)]
        assert zeilen, (cp.returncode, cp.stderr)
        # Shell-Quoting ist Form, Schluessel/Werte/Pfad sind woertlicher M2-Vertrag.
        # Windows-Pfade enthalten echte Backslashes, keine POSIX-Escapes.
        befehl = [teil.strip("\"'") for teil in
                  shlex.split(zeilen[0][len(prefix):], posix=False)]
        assert befehl == ["git", "config", "--file", str(config),
                          *([schluessel, vorher] if modus == "bare"
                            else ["--unset", schluessel])]
        erwartet = build.EX_PATH if art == "pfad" else cli_adapter.EX_RUN_ERROR
        assert cp.returncode == erwartet, (cp.returncode, cp.stderr)
        if art == "kontingent":
            assert "[build:modellwahl] Rotation gezogen:" in cp.stderr, cp.stderr
        assert starts == ["start"], ("Kein zweiter Lauf, auch bei Kontingent", starts)
        assert (steuer / ".git/config").read_bytes() == steuer_vorher
        # Erneutes Lesen nach dem Prozess belegt: kein automatisches Ruecksetzen.
        assert _git(haupt, "config", "--file", str(config), "--get", schluessel) == nachher


def test_beispiel_3_aufloesung_auslassen_still_warnen(tmp_path):
    """Beispiel 3: M3 kein Repo, still ohne Aenderung, M4/Block bei kaputtem HEAD."""
    ohne = tmp_path / "ohne"
    ohne.mkdir()
    sauber = _repo(tmp_path / "sauber")
    kaputt = _repo(tmp_path / "kaputt")
    (kaputt / ".git/HEAD").write_text("kaputter HEAD\n", encoding="utf-8")
    for fall, ziel in (("ohne", ohne), ("sauber", sauber), ("kaputt", kaputt)):
        cp, starts = _fake_lauf(tmp_path / f"lauf_{fall}", ziel)
        assert cp.returncode == 0, (cp.returncode, cp.stderr)
        assert starts == ["start"]
        meldungen = [z for z in cp.stderr.splitlines()
                     if "Kern-Wächter" in z or "KERN-SCHALTER-BEFUND:" in z]
        if fall == "sauber":
            assert meldungen == [], meldungen
        else:
            prefix = ("HINWEIS (Kern-Wächter): ausgelassen — " if fall == "ohne"
                      else "WARNUNG (Kern-Wächter): Auflösung gescheitert — ")
            assert len(meldungen) == 1, meldungen
            assert meldungen[0].startswith(prefix), meldungen
            assert meldungen[0][len(prefix):].strip(), meldungen
    for ziel in (ohne, kaputt):
        ok, grund = welle_merge._hauptordner_nachziehen(str(ziel))
        assert not ok
        prefix = "Kern-Schalter nicht bestimmbar: "
        suffix = " — Änderungsstand unbekannt, nichts überschrieben"
        assert grund.startswith(prefix) and grund.endswith(suffix), grund
        assert grund[len(prefix):-len(suffix)].strip(), grund
