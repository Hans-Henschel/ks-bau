"""Git-Schicht der Ort-Unabhaengigkeit (W-KSBAU-8, Etappe 8.2, Ticket #3608).

Echte Git-Laeufe in einem Wegwerf-Repo mit zwei Arbeitsordnern unter tmp_path
(nie der echte Hauptordner, kein Werkstatt-Pfad; Export-Regel).
Der Umbenenn-Test treibt den echten Ablauf (Ort umbenennen, dann Git in allen drei
Ordnern und ein Hook), nicht nur die Verweis-Texte.
"""
import json
import os
import subprocess
import sys

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_ort_git as og

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Umbenennen des Orts und Git/Hook in drei Checkouts verlangt echte Git-Kindprozesse; Textvergleiche der Verweise belegten das Laufen nicht",
    zustaendig="ticket-3608",
)

HOOK = "#!/bin/sh\necho gelaufen >> hook_marker.txt\nexit 0\n"
_GIT_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(cwd, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_DIR")}
    p = subprocess.run(["git", *_GIT_ID, *args], cwd=str(cwd), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env, **verborgen_kwargs())
    if check:
        assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p


@pytest.fixture
def system(tmp_path):
    """Hauptordner + zwei Arbeitsordner (Ort `ort_alt`), heutiger Stand:
    absolute Verweise, absoluter core.hooksPath."""
    ort = tmp_path / "ort_alt"
    haupt = ort / "Bau_System"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    hooks = haupt / "scripts" / "githooks"
    hooks.mkdir(parents=True)
    (hooks / "commit-msg").write_text(HOOK, newline="\n")
    (haupt / "datei.txt").write_text("x")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    dach = ort / "Bau_System.worktrees"
    dach.mkdir()
    for nr in ("1", "2"):
        git(haupt, "worktree", "add", "-q", str(dach / nr), "-b", "t" + nr)
    git(haupt, "config", "core.hooksPath", (hooks).as_posix())   # heutiger Stand: absolut
    return ort, haupt, [dach / "1", dach / "2"]


def _checkouts(haupt, arbeit):
    return [haupt, *arbeit]


def test_pruefen_meldet_abweichung_am_heutigen_stand(system):
    _ort, haupt, _a = system
    abw = og.soll_ist(str(haupt))
    text = "\n".join(abw)
    assert og.KONFIG_RELATIV in text
    assert text.count("gitdir-Verweis") == 4          # je Richtung, zwei Arbeitsordner
    assert "core.hooksPath" in text


def test_cli_pruefen_exit_1_bei_abweichung_und_0_danach(system):
    _ort, haupt, _a = system
    skript = os.path.join(os.path.dirname(og.__file__), "ks_ort_git.py")
    p = subprocess.run([sys.executable, skript, "pruefen", "--hauptordner", str(haupt), "--json"],
                       capture_output=True, text=True, **verborgen_kwargs())
    assert p.returncode == 1 and json.loads(p.stdout)["abweichungen"]
    og.anwenden(str(haupt))
    p = subprocess.run([sys.executable, skript, "pruefen", "--hauptordner", str(haupt), "--json"],
                       capture_output=True, text=True, **verborgen_kwargs())
    assert p.returncode == 0 and json.loads(p.stdout)["abweichungen"] == []


def test_anwenden_macht_verweise_und_hookspath_relativ(system):
    _ort, haupt, arbeit = system
    og.anwenden(str(haupt))
    assert og.soll_ist(str(haupt)) == []
    assert git(haupt, "config", "--local", "--get", "core.hooksPath").stdout.strip() == "scripts/githooks"
    assert git(haupt, "config", "--local", "--get", og.KONFIG_RELATIV).stdout.strip() == "true"
    for a in arbeit:
        zeile = (a / ".git").read_text().strip()
        assert not og._ist_absolut(zeile[len("gitdir:"):].strip()), zeile
    for g in (haupt / ".git" / "worktrees").glob("*/gitdir"):
        assert not og._ist_absolut(g.read_text().strip())


def test_repair_bekommt_die_arbeitsordner_ausdruecklich(system, monkeypatch):
    _ort, haupt, arbeit = system
    aufrufe = []
    echt = og._git

    def spion(args, cwd, **kw):
        aufrufe.append(list(args))
        return echt(args, cwd, **kw)
    monkeypatch.setattr(og, "_git", spion)
    og.anwenden(str(haupt))
    repair = [a for a in aufrufe if a[:2] == ["worktree", "repair"]]
    assert len(repair) == 1 and repair[0][2] == "--relative-paths"
    assert {os.path.normcase(os.path.realpath(p)) for p in repair[0][3:]} == \
        {os.path.normcase(os.path.realpath(str(a))) for a in arbeit}


def test_nach_umbenennen_laufen_git_und_hook_in_allen_drei(system, tmp_path):
    ort, haupt, _a = system
    og.anwenden(str(haupt))
    neu = tmp_path / "ort_neu"
    os.rename(ort, neu)
    haupt2 = neu / "Bau_System"
    arbeit2 = [neu / "Bau_System.worktrees" / "1", neu / "Bau_System.worktrees" / "2"]
    for c in _checkouts(haupt2, arbeit2):
        assert git(c, "status", "--short", check=False).returncode == 0, c
        assert git(c, "worktree", "list", check=False).returncode == 0, c
    liste = git(haupt2, "worktree", "list", "--porcelain").stdout
    assert "ort_alt" not in liste and liste.count("ort_neu") == 3
    for c in _checkouts(haupt2, arbeit2):
        git(c, "commit", "-q", "--allow-empty", "-m", "nach Umzug")
        assert (c / "hook_marker.txt").is_file(), "Hook griff nicht in %s" % c


def test_ohne_anwenden_bricht_der_umzug_den_arbeitsordner_und_den_hook(system, tmp_path):
    """Gegenprobe (heutiger Stand): faengt, dass die Tests wirklich etwas messen."""
    ort, haupt, _a = system
    neu = tmp_path / "ort_neu"
    os.rename(ort, neu)
    assert git(neu / "Bau_System.worktrees" / "1", "status", check=False).returncode != 0
    git(neu / "Bau_System", "commit", "-q", "--allow-empty", "-m", "x")
    assert not (neu / "Bau_System" / "hook_marker.txt").exists()   # Hook faellt still aus


def test_anwenden_ist_idempotent(system):
    _ort, haupt, arbeit = system
    erst = og.anwenden(str(haupt))
    assert erst
    vorher = [(a / ".git").read_text() for a in arbeit]
    assert og.anwenden(str(haupt)) == []
    assert [(a / ".git").read_text() for a in arbeit] == vorher


def test_rueckweg_no_relative_paths_macht_verweise_absolut_hookspath_bleibt_relativ(system):
    _ort, haupt, arbeit = system
    og.anwenden(str(haupt))
    schritte = og.anwenden(str(haupt), relativ=False)
    assert any("--no-relative-paths" in s for s in schritte)
    assert og.soll_ist(str(haupt), relativ=False) == []
    for a in arbeit:
        assert og._ist_absolut((a / ".git").read_text().strip()[len("gitdir:"):].strip())
    assert git(haupt, "config", "--local", "--get", "core.hooksPath").stdout.strip() == "scripts/githooks"


def test_anwenden_gegen_den_echten_hauptordner_verweigert_ohne_ja_echt(system, monkeypatch):
    _ort, haupt, _a = system
    monkeypatch.setattr(og, "_echte_hauptordner", lambda: {og._norm(str(haupt))})
    with pytest.raises(og.OrtGitFehler, match="--ja-echt"):
        og.anwenden(str(haupt))
    assert og.soll_ist(str(haupt))                       # nichts geschrieben
    og.anwenden(str(haupt), ja_echt=True)
    assert og.soll_ist(str(haupt)) == []


def test_falscher_hookspath_ist_abweichung(system):
    _ort, haupt, _a = system
    og.anwenden(str(haupt))
    git(haupt, "config", "--local", "core.hooksPath", "anderswo")
    assert any("core.hooksPath" in a for a in og.soll_ist(str(haupt)))


def test_nach_anwenden_neu_angelegter_arbeitsordner_hat_relativen_verweis(system):
    """Bauplan 8.2: die Einstellung gilt auch fuer Arbeitsordner, die erst nach `anwenden`
    entstehen (so legt `anlegen()` in ticket_sitzung.py sie an: `git worktree add`)."""
    ort, haupt, _a = system
    og.anwenden(str(haupt))
    neu = ort / "Bau_System.worktrees" / "3"
    git(haupt, "worktree", "add", "-q", str(neu), "-b", "t3")
    assert not og._ist_absolut((neu / ".git").read_text().strip()[len("gitdir:"):].strip())
    gitdirs = {p.parent.name: p.read_text().strip() for p in (haupt / ".git" / "worktrees").glob("*/gitdir")}
    assert len(gitdirs) == 3 and not any(og._ist_absolut(v) for v in gitdirs.values())
    assert og.soll_ist(str(haupt)) == []


def test_fremder_arbeitsordner_ausserhalb_des_orts_bricht_vor_dem_schreiben_ab(system, tmp_path, monkeypatch):
    """Faengt: eine Kopie mit verbliebenem Verweis auf einen Ordner ausserhalb des Orts.
    Gemessen: `git worktree repair --relative-paths <eigene pfade>` schreibt auch diesen
    Ordner um (Schreibgrenze ueber die Pfad-Liste nicht haltbar) -> anwenden muss laut
    abbrechen, bevor irgendetwas geschrieben wird; pruefen meldet es als Abweichung."""
    _ort, haupt, arbeit = system
    draussen = tmp_path / "draussen" / "x"
    git(haupt, "worktree", "add", "-q", str(draussen), "-b", "tx")
    assert any("ausserhalb des Orts" in a for a in og.soll_ist(str(haupt)))
    aufrufe = []
    echt = og._git

    def spion(args, cwd, **kw):
        aufrufe.append(list(args))
        return echt(args, cwd, **kw)
    monkeypatch.setattr(og, "_git", spion)
    vorher = [(p / ".git").read_text() for p in (draussen, *arbeit)]
    with pytest.raises(og.OrtGitFehler, match="ausserhalb des Orts"):
        og.anwenden(str(haupt))
    assert not [a for a in aufrufe if a[0] in ("config", "worktree") and a[1:2] != ["list"]]
    assert [(p / ".git").read_text() for p in (draussen, *arbeit)] == vorher


def test_repair_laeuft_nie_ohne_pfade(tmp_path, monkeypatch):
    """Faengt: leere Arbeitsordner-Liste -> `git worktree repair --relative-paths` ohne Pfad."""
    haupt = tmp_path / "ort" / "Bau_System"
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    aufrufe = []
    echt = og._git

    def spion(args, cwd, **kw):
        aufrufe.append(list(args))
        return echt(args, cwd, **kw)
    monkeypatch.setattr(og, "_git", spion)
    og.anwenden(str(haupt))
    assert not [a for a in aufrufe if a[:2] == ["worktree", "repair"]]
    assert og.soll_ist(str(haupt)) == []


def test_abbruch_nach_teilaenderung_nennt_geschriebene_einstellungen_und_rueckweg(system, capsys):
    """Faengt: Exit 2 nach bereits geschriebenen Einstellungen (Nachpruefung scheitert, Hook-Ordner fehlt) nannte die
    Teiländerung nicht; der Rueckweg war unvollstaendig (Audit Bau 4)."""
    import shutil
    _ort, haupt, _a = system
    shutil.rmtree(haupt / "scripts" / "githooks")
    assert og.main(["anwenden", "--hauptordner", str(haupt), "--ja-echt"]) == 2
    err = capsys.readouterr().err
    assert "BEREITS GESCHRIEBEN: config %s true" % og.KONFIG_RELATIV in err
    assert "BEREITS GESCHRIEBEN: config core.hooksPath" in err and "Rueckweg" in err


def test_kein_hauptordner_bricht_laut_ab(tmp_path):
    with pytest.raises(og.OrtGitFehler):
        og.soll_ist(str(tmp_path))


def _schreib_spion(monkeypatch):
    aufrufe = []
    echt = og._git

    def spion(args, cwd, **kw):
        aufrufe.append(list(args))
        return echt(args, cwd, **kw)
    monkeypatch.setattr(og, "_git", spion)
    return aufrufe


def _nichts_geschrieben(aufrufe):
    return not [a for a in aufrufe if a[0] in ("config", "worktree") and a[1:2] != ["list"]]


def test_prunable_fremder_ordner_mit_beschaedigter_git_datei_bricht_vor_dem_schreiben_ab(system, tmp_path, monkeypatch):
    """Faengt (Audit Runde 2): der prunable-Filter nahm einen fremden Arbeitsordner mit
    vorhandenem Verzeichnis, aber beschaedigter .git-Datei aus der Pruefung; `repair` legte
    dessen .git im Fremd-Ordner neu an, erst danach kam der Abbruch."""
    _ort, haupt, arbeit = system
    draussen = tmp_path / "draussen" / "x"
    git(haupt, "worktree", "add", "-q", str(draussen), "-b", "tx")
    (draussen / ".git").unlink()                      # prunable bei vorhandenem Verzeichnis
    assert "prunable" in git(haupt, "worktree", "list", "--porcelain").stdout
    assert any("ausserhalb des Orts" in a for a in og.soll_ist(str(haupt)))
    aufrufe = _schreib_spion(monkeypatch)
    with pytest.raises(og.OrtGitFehler, match="ausserhalb des Orts"):
        og.anwenden(str(haupt))
    assert _nichts_geschrieben(aufrufe)
    assert not (draussen / ".git").exists()           # fremder Ordner nicht beschrieben


def test_eigener_eintrag_mit_fehlendem_ordner_bricht_ab(system, monkeypatch):
    _ort, haupt, arbeit = system
    import shutil
    shutil.rmtree(arbeit[1])                          # prunable, eigen, ungesund
    aufrufe = _schreib_spion(monkeypatch)
    with pytest.raises(og.OrtGitFehler, match="fehlt am registrierten Ort"):
        og.anwenden(str(haupt))
    assert _nichts_geschrieben(aufrufe)


def test_eigener_eintrag_mit_fehlender_git_datei_bricht_ab(system, monkeypatch):
    _ort, haupt, arbeit = system
    (arbeit[0] / ".git").unlink()
    aufrufe = _schreib_spion(monkeypatch)
    with pytest.raises(og.OrtGitFehler, match=".git-Datei"):
        og.anwenden(str(haupt))
    assert _nichts_geschrieben(aufrufe)


def test_eintrag_ohne_gitdir_datei_ist_nicht_zuzuordnen_und_bricht_ab(system, monkeypatch):
    _ort, haupt, arbeit = system
    (haupt / ".git" / "worktrees" / "1" / "gitdir").unlink()
    aufrufe = _schreib_spion(monkeypatch)
    with pytest.raises(og.OrtGitFehler, match="nicht zuzuordnen"):
        og.anwenden(str(haupt))
    assert _nichts_geschrieben(aufrufe)
    assert any("nicht zuzuordnen" in a for a in og.soll_ist(str(haupt)))


def test_cli_fremd_grundkopie_ohne_hooks_wird_relativ_gestellt(tmp_path):
    """Fehler, den nur dieser Test faengt: die CLI kannte nur den Bau-System-Hauptordner mit Hooks; eine Fremd-Grundkopie
    (`_haupt`, ohne Hook-Ordner) blieb im Schritt 0 der Umzugs-Anleitung auf absoluten Verweisen (Audit Bau 4 Runde 2)."""
    haupt = tmp_path / "ort_alt" / "Bau_System.fremd" / "RTS-BR" / "_haupt"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "datei.txt").write_text("x")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    git(haupt, "worktree", "add", "-q", str(haupt.parent / "wk"), "-b", "t1")
    skript = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(og.__file__))), "scripts", "ks_ort_git.py")

    def cli(*a):
        return subprocess.run([sys.executable, skript, *a, "--hauptordner", str(haupt)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", **verborgen_kwargs())
    assert cli("pruefen", "--fremd").returncode == 1                  # absolute Verweise: Abweichung
    assert cli("pruefen").returncode == 1 and "core.hooksPath" in cli("pruefen").stdout     # ohne --fremd verlangt es Hooks
    p = cli("anwenden", "--fremd", "--ja-echt")
    assert p.returncode == 0, p.stderr
    assert cli("pruefen", "--fremd").returncode == 0
    assert not og._ist_absolut(open(str(haupt.parent / "wk" / ".git"), encoding="utf-8").read().split("gitdir:", 1)[1].strip())
