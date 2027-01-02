"""Weg-Schalter je Set (SYS-SCHLANK-01 W1): alle Zustands-Writes bleiben in tmp_path."""
import json
import os
from datetime import date
from types import SimpleNamespace

import pytest

from scripts import set_schalter as ss
from scripts import wurzeln
from _verzeichnis_alias import lege_verzeichnis_alias  # noqa: E402

SET_ID = "ticket-9001"
TICKET_BASIS = wurzeln.DEFAULT_MAIN_ROOT + ".worktrees"


def test_kennung_im_ks_bau_baum_nutzt_ort_einstellung(tmp_path, monkeypatch):
    """B′6 Test 37: Code-Ort darf nicht Ticket-Dach sein; spezifische Env filtern."""
    import importlib.util
    import ticket_sitzung
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(tmp_path / "ks-bau" / "_haupt"))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_WORKTREES_ROOT", str(tmp_path / "nicht-die-basis"))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    spec = importlib.util.spec_from_file_location("ksbau_schalter_probe", ss.__file__)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)  # frischer Import statt globalem reload (H4)
    assert probe.ticket_kennung_aus_cwd(str(tmp_path / "Bau_System.worktrees/9102")) == "ticket-9102"
    erwartet = ticket_sitzung._standard_ort("STANDARD_BASIS").replace("\\", "/").rstrip("/") + "/"
    assert probe.TICKET_DACH == (erwartet.lower() if os.name == "nt" else erwartet)


def test_kennung_hauptordner_ticket_und_fremde_orte_unveraendert(tmp_path, monkeypatch):
    """B′6 Test 38: Zusatz-Dach bleibt, fremder Ort ist kein Ticket."""
    import importlib.util
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    extra = tmp_path / "extra"
    extra.mkdir()
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(extra))
    spec = importlib.util.spec_from_file_location("ksbau_schalter_alt", ss.__file__)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    assert probe.ticket_kennung_aus_cwd(probe.TICKET_DACH + "9102") == "ticket-9102"
    assert probe.ticket_kennung_aus_cwd(str(extra / "9103")) == "ticket-9103"
    assert probe.ticket_kennung_aus_cwd(str(tmp_path / "fremd")) is None
    with pytest.raises(ValueError):
        probe.lies_weg(None, cwd=str(tmp_path / "fremd"))


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("basis", [
    "/home/user/repo",
    pytest.param("X:/repo", id="laufwerk", marks=pytest.mark.skipif(
        os.name != "nt", reason="Laufwerksform nur unter Windows")),
])
@pytest.mark.parametrize("segment,erwartet", [("0597", "ticket-0597"), ("falsch", None)])
def test_ticket_dach_bleibt_reine_pfadauswertung(monkeypatch, basis, segment, erwartet):
    monkeypatch.setattr(ss, "TICKET_DACH", basis.lower() + ".worktrees/")
    def verboten(*a, **k):
        pytest.fail("unter dem Ticket-Dach darf kein Git laufen")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.ticket_kennung_aus_cwd(basis + ".worktrees/" + segment + "/sub") == erwartet


@pytest.mark.parametrize("zweig,erwartet", [
    ("ticket/1301-probe", "ticket-1301"), ("ticket/0597-probe", "ticket-0597"),
    ("main", None), ("HEAD", None), ("ticket/1301-", None),
    ("ticket/abc-probe", None),
])
def test_ticket_kennung_aus_zweig_ausserhalb_des_daches(monkeypatch, zweig, erwartet):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    cwd = "/home/user/repo/anderswo/1301-probe"
    aufrufe = []
    def git(cmd, **kwargs):
        aufrufe.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stdout=zweig + "\n", stderr="")
    monkeypatch.setattr(ss.subprocess, "run", git)
    assert ss.ticket_kennung_aus_cwd(cwd) == erwartet
    assert ss.kennung_aus_cwd(cwd) == erwartet
    assert aufrufe[0][0] == ["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"]
    assert not set(wurzeln._GIT_LEAK_VARS) & set(aufrufe[0][1]["env"])


@pytest.mark.parametrize("os_fehler", [False, True])
def test_ticket_zweig_git_fehler_bleibt_laut(monkeypatch, capsys, os_fehler):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    def git(*a, **k):
        if os_fehler:
            raise OSError("git fehlt")
        return SimpleNamespace(returncode=128, stdout="", stderr="kein Git-Bestand")
    monkeypatch.setattr(ss.subprocess, "run", git)
    assert ss.kennung_aus_cwd("/home/user/anderswo") is None
    assert "WARNUNG" in capsys.readouterr().err


def test_ticket_zweig_ausserhalb_von_git_schweigt(monkeypatch, capsys):
    """W5 L5: „not a git repository“ ist keine Kennung und keine Warnung."""
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(ss.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=128, stdout="",
        stderr="fatal: not a git repository (or any of the parent directories): .git"))
    assert ss.kennung_aus_cwd("/home/user/anderswo") is None
    assert capsys.readouterr().err == ""


def test_ticket_zweig_nicht_vorhandener_ordner_schweigt(monkeypatch, capsys):
    """W5 L5: nicht vorhandener Ordner ist kein Git-Ordner -> keine Kennung, keine Warnung."""
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(ss.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=128, stdout="",
        stderr="fatal: cannot change to 'C:/kein/ticket': No such file or directory"))
    assert ss.kennung_aus_cwd("C:/kein/ticket") is None
    assert capsys.readouterr().err == ""


def test_windows_ticket_pfadauswertung_ausserhalb_dach_bleibt_ohne_git(monkeypatch):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    def verboten(*a, **k):
        pytest.fail("reine Pfadauswertung darf Git nicht aufrufen")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.ticket_kennung_aus_cwd("/home/user/anderswo") is None
    assert ss.ticket_kennung_aus_cwd("X:/anderswo/1301") is None


@pytest.mark.parametrize("schreibweise", ["relativ", "symlink"])
@pytest.mark.parametrize("segment,erwartet", [("1301", "ticket-1301"), ("falsch", None)])
def test_posix_ticket_dach_auch_relativ_und_via_symlink(
        tmp_path, monkeypatch, schreibweise, segment, erwartet):
    ziel = tmp_path / "Repo.worktrees" / segment
    ziel.mkdir(parents=True)
    if schreibweise == "symlink":
        alias = tmp_path / "alias"
        try:
            lege_verzeichnis_alias(alias, ziel)
        except OSError as exc:
            pytest.skip(f"Verzeichnis-Alias (Symlink/Junction) nicht verfuegbar: {exc}")
        cwd = str(alias)
    else:
        monkeypatch.chdir(tmp_path)
        cwd = "Repo.worktrees/" + segment
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(ss, "TICKET_DACH", str(ziel.parent) + "/")
    def verboten(*a, **k):
        pytest.fail("Dach darf auch relativ/via Symlink keinen Git-Rueckfall haben")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.ticket_kennung_aus_cwd(cwd) == erwartet
    assert ss.kennung_aus_cwd(cwd) == erwartet


def test_windows_kennung_ausserhalb_dach_bleibt_none_ohne_warnung(monkeypatch, capsys):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    def verboten(*a, **k):
        pytest.fail("Windows darf ausserhalb des Dachs kein Git aufrufen")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.kennung_aus_cwd("X:/anderswo/1301") is None
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("cwd", ["../repo.worktrees/falsch", "/home/user/alias"])
def test_posix_kanonischer_dachpfad_ohne_symlink_privileg(monkeypatch, cwd):
    import posixpath
    def realpath(pfad):
        return ("/home/user/repo.worktrees/falsch" if pfad == cwd
                else posixpath.normpath(pfad))
    monkeypatch.setattr(ss, "os", SimpleNamespace(
        **{**vars(os), "name": "posix", "path": SimpleNamespace(
            **{**vars(posixpath), "realpath": realpath})}))
    monkeypatch.setattr(ss, "TICKET_DACH", "/home/user/repo.worktrees/")
    def verboten(*a, **k):
        pytest.fail("kanonischer Dachpfad darf keinen Git-Rueckfall haben")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.ticket_kennung_aus_cwd(cwd) is None
    assert ss.kennung_aus_cwd(cwd) is None


def test_posix_ungueltiger_dach_ordner_wird_nicht_durch_zweig_geheilt(monkeypatch):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(ss, "TICKET_DACH", "/home/user/repo.worktrees/")
    def verboten(*a, **k):
        pytest.fail("ungueltiger Dach-Ordner darf nicht auf Git zurueckfallen")
    monkeypatch.setattr(ss.subprocess, "run", verboten)
    assert ss.kennung_aus_cwd("/home/user/repo.worktrees/falsch") is None


@pytest.fixture
def ort(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TAFEL_ROOT", str(tmp_path))
    monkeypatch.chdir(tmp_path)  # unbekannter Arbeitsort, unabhaengig vom aufrufenden Ticket
    # W-RG-9: die Datei wird nicht mehr gelesen; sie liegt als Altlast da und muss unberuehrt bleiben.
    return tmp_path, tmp_path / "selbstlauf.json"


def ablegen(ort, daten):
    ort[1].write_text(json.dumps(daten), encoding="utf-8")


def eintrag(stellung="schlank", bis="2999-01-01"):
    return {"weg": {"standard": "alt", "sets": {SET_ID: {
        "stellung": stellung, "bis": bis, "gesetzt": "2026-10-20"}}}}


def test_ohne_datei_ist_alt_ordner(ort, capsys):
    fehler = "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(ort[0])
    with pytest.raises(ValueError) as exc:
        ss.lies_weg(SET_ID)
    assert str(exc.value) == fehler
    assert ss.main(["zeigen", "--set", SET_ID]) == 2
    out = capsys.readouterr()
    assert out.out == "" and out.err == "SET_SCHALTER ABBRUCH: " + fehler + "\n"
    assert not ort[1].exists()
    ablegen(ort, {"standard": "an"})
    with pytest.raises(ValueError) as exc:
        ss.lies_weg(SET_ID)
    assert str(exc.value) == fehler


def test_altlast_block_weg_hat_keine_wirkung(ort, capsys):
    ablegen(ort, eintrag())
    vorher = ort[1].read_bytes()
    fehler = "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(ort[0])
    for kennung in (SET_ID, "set-" "a"):
        with pytest.raises(ValueError) as exc:
            ss.lies_weg(kennung, heute=date(2030, 1, 1))
        assert str(exc.value) == fehler
    assert ss.main(["zeigen", "--set", SET_ID]) == 2
    out = capsys.readouterr()
    assert out.out == "" and out.err == "SET_SCHALTER ABBRUCH: " + fehler + "\n"
    assert ort[1].read_bytes() == vorher


@pytest.mark.parametrize("text", [
    "{kaputt", "[]", '{"sets": []}', '{"weg": []}', '{"weg": {"sets": 3}}',
    '{"weg": {"sets": {"set-' 'r-8": {"stellung": "x"}}}}'])
def test_kaputte_datei_ist_egal_alt_ohne_warnzeile(ort, capsys, text):
    ort[1].write_text(text, encoding="utf-8")
    vorher = ort[1].read_bytes()
    fehler = "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(ort[0])
    with pytest.raises(ValueError) as exc:
        ss.lies_weg(SET_ID)
    assert str(exc.value) == fehler
    assert capsys.readouterr().err == ""
    assert ss.main(["zeigen", "--set", SET_ID]) == 2
    out = capsys.readouterr()
    assert out.out == "" and out.err == "SET_SCHALTER ABBRUCH: " + fehler + "\n"
    assert ort[1].read_bytes() == vorher
    assert ort[1].read_text(encoding="utf-8") == text


@pytest.mark.skipif(os.name != "nt", reason="Gross/Klein- und Backslash-Form nur unter Windows (POSIX ist case-sensitiv)")
def test_ticket_ordner_ist_schlank(ort):
    e = ss.lies_weg(None, cwd=TICKET_BASIS + "/42")
    assert (e["stellung"], e["quelle"]) == ("schlank", "Ticket-Ordner")
    assert ss.lies_weg(None, cwd=(TICKET_BASIS + "/42/sub").replace("/", "\\").upper())["quelle"] == "Ticket-Ordner"
    for cwd in (TICKET_BASIS, "X:/anderswo/42"):
        assert ss.ticket_kennung_aus_cwd(cwd) is None
        with pytest.raises(ValueError) as exc:
            ss.lies_weg(None, cwd=cwd)
        assert str(exc.value) == "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(cwd)


def test_alter_ort_ist_kein_ticket_ordner(ort):
    cwd = "G:/01_Agent.worktrees/42"
    assert ss.ticket_kennung_aus_cwd(cwd) is None
    with pytest.raises(ValueError) as exc:
        ss.lies_weg(None, cwd=cwd)
    assert str(exc.value) == "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(cwd)


def test_ticket_ordner_zeigen_cli(ort, capsys):
    assert ss.main(["zeigen", "--cwd", TICKET_BASIS + "/42"]) == 0
    assert "schlank (Quelle: Ticket-Ordner)" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["schlank", "--set", SET_ID, "--bis", "2026-11-30"], ["alt", "--set", SET_ID]])
def test_schlank_und_alt_setzen_gibt_es_nicht_mehr(ort, argv):
    ablegen(ort, {"standard": "an", "kontext": {"melden": 42}})
    vorher = ort[1].read_bytes()
    with pytest.raises(SystemExit) as exc:
        ss.main(argv)
    assert exc.value.code != 0
    assert ort[1].read_bytes() == vorher


def test_ungueltige_set_kennung_und_kein_weg_schreiber(ort, capsys):
    assert ss.main(["zeigen", "--set", "quatsch"]) == 2
    assert "ABBRUCH" in capsys.readouterr().err
    assert not hasattr(ss, "WEG_SCHLUESSEL") and not hasattr(ss, "STELLUNGEN")


# --- W-ABBAU-4C: der Schalter landeweg ist entfernt --------------------------

def test_landeweg_gibt_es_nicht_mehr(ort):
    with pytest.raises(SystemExit) as exc:
        ss.main(["landeweg", "zeigen"])
    assert exc.value.code == 2
    assert not hasattr(ss, "lies_landeweg")
    assert not ort[1].exists()

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.

# --- W-RG-9 (#1415): der Graph-Schalter und die Schalter-Datei sind abgebaut ----

def test_graph_schalter_gibt_es_nicht_mehr(ort, capsys):
    """Kein Unterbefehl `graph`, keine Lese-/Schreib-Funktionen; eine liegengebliebene
    `selbstlauf.json` (mit altem Block `graph`) wird weder gelesen noch veraendert."""
    alt = json.dumps({"standard": "an", "graph": {"standard": "aus", "sets": {
        SET_ID: {"stellung": "an", "gesetzt": "2026-10-29"}}}})
    ablegen(ort, json.loads(alt))
    vorher = ort[1].read_bytes()
    for argv in (["graph", "zeigen"], ["graph", "an", "--set", SET_ID], ["graph", "aus", "--set", "alle"]):
        with pytest.raises(SystemExit) as exc:
            ss.main(argv)
        assert exc.value.code == 2
    capsys.readouterr()
    for name in ("lies_" + "graph", "_graph_block", "_graph_cli", "_laden", "_lesedaten",
                 "GRAPH_SCHLUESSEL", "GRAPH_STELLUNGEN"):
        assert not hasattr(ss, name), name
    assert ss.main(["zeigen", "--set", SET_ID]) == 2  # Kontextfehler, ohne die Datei zu lesen
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == "SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: " + os.path.realpath(ort[0]) + "\n"
    assert ort[1].read_bytes() == vorher


def test_fremdes_ticket_layout_windows_ohne_kennung(monkeypatch, tmp_path):
    monkeypatch.setattr(ss, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    cwd = str(tmp_path / ".paperclip" / "worktrees" / "ticket" / "1552-x") + os.sep
    assert not ss._ist_ticket_ordner(cwd)
    assert ss.ticket_kennung_aus_cwd(cwd) is None
    assert ss.kennung_aus_cwd(cwd) is None
    with pytest.raises(ValueError, match="keine Ticketnummer im Arbeitsordner") as exc:
        ss.lies_weg(None, cwd=cwd)
    assert str(exc.value) == "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(cwd)


def test_ticket_kennung_aus_ks_ticket_worktrees_verschachtelt(monkeypatch, tmp_path):
    """#3202 (Razer, Orca nestWorkspaces): Ticket-Ordner unter `<X>.worktrees/<Repo>/<nr>`; die Basis kommt aus
    KS_TICKET_WORKTREES. Ohne Umgebung bleibt der Ordner ausserhalb des festen Dachs 'kein Ticket'."""
    basis = tmp_path / "Bau_System.worktrees" / "Bau_System"
    ordner = basis / "3589" / "scripts"
    ordner.mkdir(parents=True)
    monkeypatch.setattr(ss.subprocess, "run", lambda *a, **k: pytest.fail("kein Git unter dem Dach"))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    assert ss.ticket_kennung_aus_cwd(str(ordner)) is None
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(basis))
    assert ss.ticket_kennung_aus_cwd(str(ordner)) == "ticket-3589"
    assert ss.ticket_kennung_aus_cwd(str(basis / "abc")) is None   # Segment ohne Ziffern: nie Ticket


def test_ticket_kennung_env_dach_unter_standarddach_laengstes_gewinnt(monkeypatch, tmp_path):
    """#3202 Audit R2: liegt KS_TICKET_WORKTREES UNTER TICKET_DACH (Razer, DEFAULT_MAIN_ROOT=C:/ks/Bau_System),
    gewinnt das laengere Dach; sonst wuerde der Rest `bau_system/3589/...` keine Nummer liefern."""
    dach = tmp_path / "Bau_System.worktrees"
    basis = dach / "Bau_System"
    ordner = basis / "3589" / "scripts"
    ordner.mkdir(parents=True)
    norm = str(dach).replace("\\", "/") + "/"
    monkeypatch.setattr(ss, "TICKET_DACH", norm.lower() if os.name == "nt" else norm)
    monkeypatch.setattr(ss.subprocess, "run", lambda *a, **k: pytest.fail("kein Git unter dem Dach"))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    assert ss.ticket_kennung_aus_cwd(str(ordner)) is None
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(basis))
    assert ss.ticket_kennung_aus_cwd(str(ordner)) == "ticket-3589"
    assert ss.ticket_kennung_aus_cwd(str(dach / "1234")) == "ticket-1234"   # flach unter dem Standarddach bleibt
