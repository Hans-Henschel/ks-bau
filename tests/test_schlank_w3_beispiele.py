"""Beispiel-Tests W3 (SYS-SCHLANK-01, Karte W3, Beispiele 12 und 15).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer). Bis
`scripts/ticket_sitzung.py` gebaut ist, laufen sie ROT - erwartet.

Stellvertreter statt GitHub/G:-Pfad: lokales Bare-Repo als `origin`, Ordner in
tmp_path. Zwei Naehte sind hier angenommen und noch nicht im Bauplan benannt
(der Bauer muss sie liefern, oder der Router aendert die Test-Datei vor dem Bau):
  --worktrees-dir <pfad>  statt festem Arbeitsordner-Dach
  --kurz <text>           statt Kurztitel aus dem Issue (offline kein `gh`)
Das Repo wird aus dem Arbeitsverzeichnis (Klon) bestimmt. Zustands-Ort der
Sperrtafel: KS_TAFEL_ROOT (tmp_path).

Beispiele 13, 14, 16 (Hooks, PR, gitleaks) brauchen GitHub/CI: Pruefer von Hand.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
SKRIPT = WURZEL / "scripts" / "ticket_sitzung.py"

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="legt Wegwerf-Repos mit lokalem Bare-origin an und startet ticket_sitzung.py als Kindprozess (Beispiele 12 und 15); Ordner, Zweig und Remote gibt es nur in einem echten git",
        zustaendig="SYS-SCHLANK-01",
    ),
]


#: SYS-TESTBAU-01 E5b: Zeitgrenze je Git-Aufruf. Wert 120 s · Quelle: der ganze
#: Konflikt-Test (tests/test_schlank_w3_landen.py, nutzt diesen Helfer) lief in
#: der Nachstellung 2026-10-23 in 19 s, also jeder Git-Aufruf darin <= 19 s;
#: 120 s ~ das 6-Fache (Faktor ⚠ BAUCH, die 19 s gemessen) · Folge: haengt Git
#: SELBST, endet der Test nach 120 s rot mit `TimeoutExpired` statt offen.
#: Grenze (gemessen 2026-10-23, Windows): haengt ein Enkel, den Git startet
#: (Editor), wartet subprocess.run nach dem Abbruch von Git weiter, bis der
#: Enkel die Ausgabe-Rohre freigibt — gegen den Editor-Haenger wirkt darum die
#: conftest-Fixture `_git_nie_interaktiv` (Editor/Abfrage/Pager aus), nicht
#: diese Zeitgrenze. `stdin=DEVNULL` nimmt Git zusaetzlich jede Eingabe.
#: Reisst der Wert in einem gesunden Test, ist das der Befund — nicht den Wert
#: erhoehen.
GIT_ZEITGRENZE_S = 120


def git(cwd, *args, check=True):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(["git", *args], cwd=str(cwd), env=env, check=check,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S)


@pytest.fixture
def umgebung(tmp_path):
    origin = tmp_path / "origin.git"
    klon = tmp_path / "klon"
    leer = tmp_path / "keine_hooks"
    leer.mkdir()
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", str(origin), str(klon))
    git(klon, "config", "core.hooksPath", str(leer))
    git(klon, "checkout", "-b", "main")
    (klon / "a.txt").write_text("a\n", encoding="utf-8")
    git(klon, "add", "a.txt")
    git(klon, "commit", "-m", "start")
    git(klon, "push", "origin", "main")
    tafel = tmp_path / "tafel"
    tafel.mkdir()
    (tafel / "selbstlauf.json").write_text('{"locks": {}}', encoding="utf-8")
    return {"klon": klon, "wt": tmp_path / "worktrees", "tafel": tafel}


# Unterprozess-Aufruf von ticket_sitzung.py mit ersetztem `gh issue edit` (Marke `laeuft`) und `gh api graphql`
# (Board-Abgleich, #970): start/auf/weg duerfen im Test nie das echte Repo anfassen. Alle anderen gh-Aufrufe laufen unveraendert durch.
SHIM = ("import sys, importlib.util\n"
        "s = importlib.util.spec_from_file_location('ticket_sitzung', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
        "echt = m._gh\n"
        "m._gh = lambda *a: '' if a[:2] in (('issue', 'edit'), ('api', 'graphql')) else echt(*a)\n"
        # #3236 E9: dieselbe Testwelt wie im Prozess, nur bei expliziter Vorgabe.
        "import os\n"
        "if os.environ.get('KS_E9_TESTWELT') == '1':\n"
        "    from pathlib import Path\n"
        "    sys.path.insert(0, str(Path(sys.argv[1]).resolve().parents[1] / 'tests'))\n"
        "    from _e9_testwelt import ticket_vorgabe\n"
        "    from pytest import MonkeyPatch\n"
        "    ticket_vorgabe(m, MonkeyPatch())\n"
        "sys.exit(m.main(sys.argv[2:]))\n")


def ts_argv(*argumente):
    return [sys.executable, "-c", SHIM, str(SKRIPT), *argumente]


def werkzeug(u, *argumente):
    env = dict(os.environ, KS_TAFEL_ROOT=str(u["tafel"]), PYTHONIOENCODING="utf-8")
    return subprocess.run(
        ts_argv(*argumente), cwd=str(u["klon"]), env=env,
        capture_output=True, text=True, encoding="utf-8", timeout=120)


def start(u, nr="42"):
    return werkzeug(u, "start", nr, "--kurz", "probe", "--worktrees-dir", str(u["wt"]))


def test_12_start_legt_ordner_und_zweig_ab_origin_main_ohne_sperre(umgebung):
    u = umgebung
    tafel_vorher = (u["tafel"] / "selbstlauf.json").read_bytes()
    p = start(u)
    assert p.returncode == 0, p.stderr
    ordner = u["wt"] / "42"
    assert ordner.is_dir()
    zweig = git(ordner, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    assert re.fullmatch(r"ticket/42-.+", zweig), zweig
    assert (git(ordner, "rev-parse", "HEAD").stdout
            == git(u["klon"], "rev-parse", "origin/main").stdout)
    assert (u["tafel"] / "selbstlauf.json").read_bytes() == tafel_vorher


# --- SYS-TESTBAU-01 E5c: Beispiele 8-9 (Git im Test nie interaktiv, nie ewig) --

def test_e5_beispiel_9_sperre_ist_gesetzt(tmp_path):
    # Beispiel 9: in jedem Test stehen die fuenf Variablen (conftest-Fixture
    # `_git_nie_interaktiv`) — im Prozess UND so, wie Git sie im Kind aufloest.
    erwartet = {"GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true",
                "EDITOR": "true", "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat"}
    assert {k: os.environ.get(k) for k in erwartet} == erwartet
    git(tmp_path, "init", "-b", "main", str(tmp_path / "r"))
    r = tmp_path / "r"
    assert git(r, "var", "GIT_EDITOR").stdout.strip() == "true"
    assert git(r, "var", "GIT_PAGER").stdout.strip() == "cat"
    # stdin=DEVNULL: ein Git, das Eingabe liest, bekommt sofort Dateiende
    # (Hash des leeren Blobs) statt zu warten.
    assert (git(r, "hash-object", "--stdin").stdout.strip()
            == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
