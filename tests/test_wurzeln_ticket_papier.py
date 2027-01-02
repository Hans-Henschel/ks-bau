"""B′6.1: echte Wegwerf-Git-Baeume, keine Platte ausser Temp, kein Netz.

Testgrenze (Plan, woertlich): faengt „Pfad- und Zweig-Logik, Bedingung des Einstiegs“;
faengt nicht „Orca-Pfad des Papier-Arbeitsbaums (❓ B′1.4), echte Größe und Dauer;
einen echten Graph-Lauf und eine echte Holdout-Probe in einem `ks-bau`-Ticket
(nur Funktionsaufrufe, M8 (d) am Probe-Ticket)“.
60 s je Test-Kindprozess: Haenger werden rot (H6), kein Betriebs-Limit.
"""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import wurzeln as w
from scripts.start_hilfe import flags_verborgen, verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="legt je Test echte Wegwerf-Git-Repos an und startet git und scripts/wurzeln.py als Kindprozess, weil Pfad- und Zweig-Logik nur an echten Git-Baeumen belegt ist; ein Mock liesse genau diese Git-Ausgaben aus",
    zustaendig="W-KSBAU-6-B6",
)

# Die Protokoll-Huellen der Tests ersetzen `subprocess.run`; die echte Ausfuehrung laeuft darum ueber
# `Popen` (gleiche Semantik wie `run` fuer die hier genutzten Schluessel) und immer ohne Fenster.
def echt_run(cmd, *, capture_output=False, check=False, timeout=None, input=None, creationflags=0,
             stdin=None, cwd=None, env=None, text=None, encoding=None, errors=None):
    """Echter Programmstart ohne Fenster, Ergebnis wie `subprocess.run`."""
    kanal = subprocess.PIPE if capture_output else None
    with subprocess.Popen(cmd, stdin=stdin, stdout=kanal, stderr=kanal, cwd=cwd, env=env, text=text,
                          encoding=encoding, errors=errors,
                          creationflags=flags_verborgen(creationflags)) as prozess:
        try:
            aus, fehl = prozess.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            prozess.kill()
            prozess.communicate()
            raise
        fertig = subprocess.CompletedProcess(prozess.args, prozess.returncode, aus, fehl)
    if check:
        fertig.check_returncode()
    return fertig

SKRIPT = Path(__file__).resolve().parents[1] / "scripts/wurzeln.py"


def test_nicht_git_ziffern_ordner_mit_deutscher_git_sprache(tmp_path, monkeypatch):
    """H1: lokalisierte Nicht-Git-Meldung bleibt None, andere Git-Fehler nicht erfasst."""
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setenv("LANGUAGE", "de")
    ort = tmp_path / "9102"
    ort.mkdir()
    echt = echt_run
    def lokalisiert(cmd, **kwargs):
        # Die Systemgrenze emuliert auch auf Git-ohne-de-Katalog den deutschen Fehler.
        if kwargs["env"].get("LC_ALL") != "C" or kwargs["env"].get("LANGUAGE") != "C":
            return subprocess.CompletedProcess(cmd, 128, "", "fatal: kein Git-Repository")
        return echt(cmd, **kwargs)
    monkeypatch.setattr(w.subprocess, "run", lokalisiert)
    assert w.ticket_papier_ordner(str(ort)) is None


def git(ort, *args):
    return subprocess.run(
        ["git", "-C", str(ort), *args], check=True, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60,
        env=w._git_umgebung(), **verborgen_kwargs()).stdout.strip()


def repo(ort):
    ort.mkdir(parents=True)
    git(ort, "init", "-b", "main")
    git(ort, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
        "commit", "--allow-empty", "-m", "Probe")
    return ort


def baum(quelle, ziel):
    git(quelle, "worktree", "add", "-b", "ticket/9102-x", str(ziel))
    return ziel


@pytest.fixture
def welt(tmp_path, monkeypatch):
    # Keine geerbten Wurzeln duerfen die Wegwerf-Welt verstellen.
    for namen in (w.ENV_PAPIER_ROOT, w.ENV_STATE_ROOT, w.ENV_WORKSPACE_ROOT,
                  w.ENV_ARBEITSORDNER_DACH, w.ENV_FREMD_ORDNER, w.ENV_SYSTEM_ORT,
                  w.ENV_CONTROL_ROOT_VERBOTEN, w.ENV_TEST_ROOT):
        for name in namen:
            monkeypatch.delenv(name, raising=False)
    haupt = repo(tmp_path / "Bau_System")
    klon = repo(tmp_path / "ks-bau/_haupt")
    ticket = baum(klon, tmp_path / "Bau_System.worktrees/9102")
    ablage = tmp_path / "Bau_System.fremd"
    ablage.mkdir()
    papier = ablage / "kalter-stern/9102"
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    return SimpleNamespace(ort=tmp_path, haupt=haupt, klon=klon, ticket=ticket,
                           ablage=ablage, papier=papier)


def test_papier_basis_findet_papier_ordner_zum_ticket_baum(welt, monkeypatch, capsys):
    """29: Papiere nicht im Werkzeug-Baum lesen."""
    baum(welt.haupt, welt.papier)
    aufrufe = []
    echt = echt_run
    def protokoll(cmd, **kwargs):
        aufrufe.append(cmd)
        return echt(cmd, **kwargs)
    monkeypatch.setattr(w.subprocess, "run", protokoll)
    assert w.papier_basis(workspace_root=str(welt.ticket)) == welt.papier.as_posix()
    assert len(aufrufe) <= 5
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("fall", ["a", "b", "c", "d"])
def test_papier_basis_rangfolge_und_ohne_papier_bleibt_arbeitsbaum(
        welt, monkeypatch, capsys, fall):
    """30: Umgebung zuerst; alt und Hauptordner unveraendert; gewoehnlicher Ordner laut."""
    if fall == "a":
        monkeypatch.setenv("KS_PAPIER_ROOT", str(welt.ort))
        assert w.papier_basis(workspace_root=str(welt.ticket)) == welt.ort.as_posix()
        ergebnis = w.aufloesen(str(SKRIPT), workspace_root=str(welt.ticket),
                              papier_root=str(welt.haupt))
        assert ergebnis.papier_root == welt.haupt.as_posix()
        assert ergebnis.herkunft["papier_root"] == "parameter"
    elif fall == "b":
        alt = baum(welt.haupt, welt.ort / "alt/9102")
        assert w.papier_basis(workspace_root=str(alt)) == alt.as_posix()
    elif fall == "c":
        welt.papier.mkdir(parents=True)
        with pytest.raises(w.WurzelFehler) as fehler:
            w.papier_basis(workspace_root=str(welt.ticket))
        assert welt.papier.as_posix() in str(fehler.value)
    else:
        def verboten(*args, **kwargs):
            pytest.fail("Nicht-Ziffern-Ordner darf keinen Git-Aufruf ausloesen")
        monkeypatch.setattr(w.subprocess, "run", verboten)
        assert w.papier_basis(workspace_root=str(welt.haupt)) == welt.haupt.as_posix()
    assert capsys.readouterr() == ("", "")


def test_aufloesen_papier_root_quelle_ticket_papier_ohne_warnung(welt):
    """31: eigene Quelle, keine Widerspruchsmeldung."""
    baum(welt.haupt, welt.papier)
    ergebnis = w.aufloesen(str(SKRIPT), workspace_root=str(welt.ticket),
                          system_ort=str(welt.ort))
    assert ergebnis.papier_root == welt.papier.as_posix()
    assert ergebnis.herkunft["papier_root"] == "ticket_papier"
    assert ergebnis.meldungen == ()


@pytest.mark.parametrize("seite", ["ticket", "papier"], ids=["a", "b"])
def test_papier_basis_falscher_zweig_je_seite_arbeitsbaum_und_hinweis(welt, seite):
    """46: Zweig des Ticket-Baums pruefen UND Zweige vergleichen."""
    baum(welt.haupt, welt.papier)
    git(getattr(welt, seite), "branch", "-m", "wip/9102")
    with pytest.raises(w.WurzelFehler) as fehler:
        w.papier_basis(workspace_root=str(welt.ticket))
    assert welt.papier.as_posix() in str(fehler.value)
    if seite == "ticket":
        # Bedingung (2) eigenstaendig belegen: auch passende Zweige duerfen
        # nicht beide wip/9102 sein. Sonst verdeckt (4) die fehlende Pruefung.
        git(welt.papier, "branch", "-m", "wip/9102")
        with pytest.raises(w.WurzelFehler) as fehler:
            w.papier_basis(workspace_root=str(welt.ticket))
        assert welt.papier.as_posix() in str(fehler.value)


@pytest.mark.parametrize("fall", ["a", "b"])
def test_papier_basis_fremdes_repo_am_papier_pfad_wird_nicht_geraten(
        welt, monkeypatch, capsys, fall):
    """47: gleiche Zweignamen ersetzen keine Repo-Zugehoerigkeit."""
    if fall == "a":
        fremd = repo(welt.ort / "drittes")
        baum(fremd, welt.papier)
        with pytest.raises(w.WurzelFehler) as fehler:
            w.papier_basis(workspace_root=str(welt.ticket))
        assert welt.papier.as_posix() in str(fehler.value)
    else:
        baum(welt.haupt, welt.papier)
        fremd = repo(welt.ort / "viertes")
        # Den urspruenglichen Baum nicht loeschen: separat abstellen.
        git(welt.klon, "worktree", "move", str(welt.ticket), str(welt.ort / "abgestellt"))
        baum(fremd, welt.ticket)
        aufrufe = []
        echt = echt_run
        def protokoll(cmd, **kwargs):
            aufrufe.append(cmd)
            return echt(cmd, **kwargs)
        monkeypatch.setattr(w.subprocess, "run", protokoll)
        assert w.papier_basis(workspace_root=str(welt.ticket)) == welt.ticket.as_posix()
        assert len(aufrufe) <= 2
        assert all(welt.papier.as_posix() not in str(cmd).replace("\\", "/") for cmd in aufrufe)
        assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("fall", ["a", "b", "c", "d", "e", "f"])
def test_papier_basis_ks_bau_ticket_ohne_papier_ordner_ist_laut(
        welt, monkeypatch, capsys, fall):
    """48: kein stiller Rueckfall; alt und Frischklon sind keine ks-bau-Grundkopie."""
    if fall in ("c", "f"):
        quelle = welt.haupt if fall == "c" else repo(welt.ort / "frisch/ks-bau/ks-bau")
        ticket = baum(quelle, welt.ort / ("alt" if fall == "c" else "frisch") / "9102")
        if fall == "c":
            git(ticket, "branch", "-m", "wip/9102")
        assert w.papier_basis(workspace_root=str(ticket)) == ticket.as_posix()
        assert capsys.readouterr() == ("", "")
        return
    erwartet = welt.papier.as_posix()
    if fall == "b":
        monkeypatch.delenv("KS_SYSTEM_ORT")
        monkeypatch.delenv("KS_FREMD_ABLAGE")
        monkeypatch.setattr(w, "_BAU_SYSTEM_MAIN_ROOT", welt.klon.as_posix())
        erwartet = welt.klon.as_posix() + ".fremd/kalter-stern/9102"
    if fall == "d":
        git(welt.ticket, "branch", "-m", "wip/9102")
    with pytest.raises(w.WurzelFehler) as fehler:
        if fall == "e":
            w.aufloesen(str(SKRIPT), workspace_root=str(welt.ticket))
        else:
            w.papier_basis(workspace_root=str(welt.ticket))
    assert erwartet in str(fehler.value)
    for name in ("KS_SYSTEM_ORT", "KS_FREMD_ABLAGE", "KS_PAPIER_ROOT"):
        assert name in str(fehler.value)
    if fall == "e":
        lauf = subprocess.run(
            [sys.executable, "-X", "utf8", str(SKRIPT)], cwd=welt.ticket,
            capture_output=True, text=True, encoding="utf-8",
            stdin=subprocess.DEVNULL, timeout=60, env=dict(os.environ),
            **verborgen_kwargs())
        assert lauf.returncode == 2, (lauf.stdout, lauf.stderr)
        assert "🔴" in lauf.stdout + lauf.stderr
