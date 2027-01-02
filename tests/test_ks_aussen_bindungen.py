"""Aussen-Zaehler (W-KSBAU-8, Etappe 8.1, Ticket #3608).

Nur tmp_path und eingespeiste Umgebung/Befehlsausgabe: kein echtes schtasks, kein
echtes Konto, kein Werkstatt-Pfad (Export-Regel). Die Test-Orte tragen ein
erfundenes Laufwerk (Z:); der Schluessel-Ort wird aus Teilen gebaut, damit die
Messlatte (Zaehler der Repo-Literale) hier nichts zaehlt.
"""
import builtins
import json
import os
import subprocess
import sys
import types

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_aussen_bindungen as ab
from scripts import ks_ort_git as og

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Repo-Muster-Art und die Git-Verweis-Art brauchen echte Git-Kindprozesse (git grep, worktree); reine Text-Tests belegten sie nicht",
    zustaendig="ticket-3608",
)

ALT = "Z:/alt_ort"
SOLL = "Z:/neu_ort"
SCHLUESSEL = "G" + ":/config" + ".txt"          # K4-Schutzpfad, aus Teilen
SCHLUESSEL_G = "//g" + "/config" + ".txt"
SCHLUESSEL_G2 = "/g/config" + ".txt"
MUSTER_A = "//" + "g/"
MUSTER_B = '"G' + ':"'


@pytest.fixture(autouse=True)
def _konto_unter_tmp(tmp_path, monkeypatch):
    """Der Zaehler liest auch die Codex-System-Datei: ProgramData, Home und APPDATA liegen je Test unter
    `tmp_path`."""
    for name, teil in (("ProgramData", "programdata"), ("USERPROFILE", "heim"), ("HOME", "heim"),
                       ("APPDATA", "appdata")):
        ordner = tmp_path / "_konto" / teil
        ordner.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(ordner))


def _spion_subprocess(gesehen):
    """Ersatz nur fuer `ks_ort_git.subprocess` (nicht subprocess.run global): echter Lauf, die
    Ausgabe von `git grep` wird mitgeschrieben."""
    def run(argv, *a, **kw):
        kw.pop("creationflags", None)
        p = subprocess.run(argv, *a, **kw, **verborgen_kwargs())
        if argv[:2] == ["git", "grep"]:
            gesehen.append(p.stdout)
        return p
    return types.SimpleNamespace(
        run=run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, CompletedProcess=subprocess.CompletedProcess,
        TimeoutExpired=subprocess.TimeoutExpired, CalledProcessError=subprocess.CalledProcessError,
        SubprocessError=subprocess.SubprocessError)


def ctx(modus="echt", **kw):
    k = ab.Kontext(modus=modus, soll=SOLL, alt=[ALT])
    for n, v in kw.items():
        setattr(k, n, v)
    return k


def art(erg, name):
    return next(a for a in erg["arten"] if a["art"] == name)


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_DIR")}
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=str(cwd), capture_output=True, text=True, env=env, **verborgen_kwargs())
    assert p.returncode == 0, (args, p.stderr)
    return p


# --- Klassen-Zuordnung ----------------------------------------------------------

@pytest.mark.parametrize("pfad,erwartet", [
    (ALT + "/Bau_System/scripts", "K3"),                 # alter Ort
    ("Z:\\alt_ort\\Bau_System", "K3"),                   # Backslash
    (SOLL + "/Bau_System/scripts", "ok"),                # unter dem Soll-Ort
    ("Z:/anderer/Bau_System.worktrees/1", "K1"),         # System-Pfad, weder Soll noch alt
    ("Z:/anderer/Programm/python.exe", "fremd"),         # K2-artig, kein System-Pfad
    (SCHLUESSEL, "K4"), (SCHLUESSEL_G, "K4"), (SCHLUESSEL_G2, "K4"),
])
def test_klassifiziere_je_klasse(pfad, erwartet):
    assert ab.klassifiziere(pfad, SOLL, [ALT]) == erwartet


def test_k4_geht_vor_alt_ort_auch_wenn_alt_ort_das_ganze_laufwerk_ist():
    assert ab.klassifiziere(SCHLUESSEL, SOLL, ["G" + ":/"]) == "K4"


def test_zaehle_text_zaehlt_json_escapes_und_nie_den_schutzpfad():
    text = json.dumps({"c": "Z:\\alt_ort\\Bau_System\\x.py", "k": SCHLUESSEL.replace("/", "\\"),
                       "n": SOLL + "/Bau_System/y.py"})
    z = ab.zaehle_text(text, SOLL, [ALT])
    assert (z.k3, z.k1, z.k4, z.ok) == (1, 0, 1, 1)
    assert z.treffer == 1


# --- Klassenliste aus einer Quelle -------------------------------------------------

def test_ort_mit_leerzeichen_wird_gezaehlt():
    alt = "Z:/alt ort"
    z = ab.zaehle_text("pfad Z:/alt ort/Bau_System/x.py ende", SOLL, [alt])
    assert z.k3 == 1


def test_k4_je_fundstelle_nicht_je_zeile(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    # Dateiart .py statt .txt: .txt liegt seit der Erlaubnisliste (Audit Runde 3) ausserhalb; Pruefung unveraendert
    (repo / "a.py").write_text(SCHLUESSEL_G + " " + MUSTER_A + "alt/Bau_System\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert (a["k3"], a["k4_nicht_gezaehlt"]) == (1, 1)


def test_k4_wert_in_programm_ort_und_naht_variable_wird_nie_gezaehlt():
    k = ctx(env={"KS_GH_BIN": SCHLUESSEL, "KS_TEST_ROOT": SCHLUESSEL},
            klassen={"KS_TEST_ROOT": "naht"})
    k.alt = ["G" + ":/"]
    assert ab.art_programm_orte(k)["treffer"] == 0
    assert ab.art_programm_orte(k)["k4_nicht_gezaehlt"] == 1
    assert ab.art_orts_variablen(k)["treffer"] == 0


def test_benutzer_path_k2_eintrag_ohne_existenz_zaehlt_fehlt(tmp_path):
    da = tmp_path / "da"
    da.mkdir()
    a = ab.art_benutzer_path(ctx(user_path="%s;%s" % (da, tmp_path / "weg")))
    assert a["k2_fehlt"] == 1 and a["treffer"] == 0


def test_alt_vorgabe_enthaelt_laufwerks_literal(monkeypatch):
    monkeypatch.setattr(ab.wurzeln, "systemorte",
                        lambda env=None: type("S", (), {"system_ort": ALT})())
    assert ab._alt_vorgabe()[0] == ALT
    if os.name == "nt":
        assert ab._alt_vorgabe()[1] == "Z:/"


def test_cli_ungueltiges_git_endet_mit_exit_2_nicht_1(tmp_path, monkeypatch):
    """Faengt: Exit 1 statt 2 bei kaputtem Git. Das Haupt-Repo hier ist kaputt, die Messung laeuft aber
    ueber ALLE Arten; darum sind alle Quellen ausserhalb des Repos eingespeist (kein echtes schtasks,
    kein HKCU, kein ~/.claude, keine echte Prometheus-/Umgebungs-Datei) und es wird belegt, dass sie
    gefragt wurden (Attrappen, nicht die echte Maschine)."""
    gefragt = []
    monkeypatch.setattr(ab, "_schtasks_echt", lambda: gefragt.append("schtasks") or "<Tasks></Tasks>")
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(tmp_path / "home"))     # kein echtes ~/.claude, ~/.codex
    monkeypatch.setattr(ab, "PROMETHEUS_KONFIG", str(tmp_path / "keine_prometheus.yml"))
    monkeypatch.setattr(ab, "_VENV_FEST", ())                                          # kein echtes C:/ks-runner-py
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lokal"))                        # kein echtes %LOCALAPPDATA%

    class Hkcu:                                  # Attrappe fuer winreg: Benutzer-PATH nicht lesbar
        HKEY_CURRENT_USER = 0

        @staticmethod
        def OpenKey(*_a, **_k):
            gefragt.append("HKCU")
            raise OSError("eingespeist")
    monkeypatch.setitem(__import__("sys").modules, "winreg", Hkcu)
    (tmp_path / "Bau_System").mkdir()
    (tmp_path / "Bau_System" / ".git").write_text("kaputt")
    vertrag = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(ab.__file__))), *ab.VERTRAG_REL)
    code = ab.main(["--modus", "echt", "--ort", str(tmp_path), "--alt-ort", ALT, "--vertrag", vertrag,
                    "--hauptordner", str(tmp_path / "Bau_System")])
    assert code == 2
    assert "schtasks" in gefragt            # die eingespeiste Quelle wurde statt der echten benutzt


def test_benutzer_path_klassenfeld_nennt_k2(tmp_path):
    """Faengt: die Ausgabe nennt K2 nicht, obwohl der Zaehler K2-Eintraege auf Existenz prueft (Zahl "fehlt")."""
    a = ab.art_benutzer_path(ctx(user_path=str(tmp_path / "weg")))
    assert a["klassen"] == "K1,K2,K3" and a["k2_fehlt"] == 1
    assert ab.art_benutzer_path(ctx(user_path=None, modus="probe"))["klassen"] == "K1,K2,K3"


def _vorb(tmp_path, art, text, name=None):
    f = tmp_path / (name or (art + ".ps1"))
    f.write_text(text, encoding="utf-8")
    return str(f)


def _satz(art, ort=SOLL):
    return "# " + ab.VORBEREITET_SATZ % (art, ort.replace("/", "\\"))


@pytest.mark.parametrize("art", ab.VORBEREITET_ARTEN)
def test_vorbereitet_mit_festem_satz_und_neuem_ort_ist_sauber(tmp_path, art):
    f = _vorb(tmp_path, art, _satz(art) + "\n$n = '%s/Bau_System'\n" % SOLL)
    erg = ab.messen(ctx("probe", vorbereitet=[(art, f)], hauptordner=str(tmp_path / "keins"), repo=""))
    a = art_(erg, "vorbereitet:" + art)
    assert a["treffer"] == 0 and a["geprueft"] == 1 and a["unter_soll"] == 1


def art_(erg, name):
    return next(a for a in erg["arten"] if a["art"] == name)


@pytest.mark.parametrize("fehler", ["ohne_satz", "andere_art", "anderer_ort", "alter_ort_im_text"])
def test_vorbereitet_zaehlt_treffer_bei_verletztem_satz_oder_altem_ort(tmp_path, fehler):
    text = {"ohne_satz": "$n = 'nix'\n",
            "andere_art": _satz("benutzer_path") + "\n",
            "anderer_ort": _satz("benutzer_hooks", "Z:/ganz_anders") + "\n",
            "alter_ort_im_text": _satz("benutzer_hooks") + "\n$x = '%s/Bau_System/scripts'\n" % ALT}[fehler]
    f = _vorb(tmp_path, "benutzer_hooks", text)
    erg = ab.messen(ctx("probe", vorbereitet=[("benutzer_hooks", f)], hauptordner=str(tmp_path / "keins"), repo=""))
    assert art_(erg, "vorbereitet:benutzer_hooks")["treffer"] >= 1 and erg["treffer_gesamt"] >= 1


def test_vorbereitet_unbekannte_art_und_fehlende_datei(tmp_path):
    with pytest.raises(ab.AussenFehler, match="unbekannte vorbereitete Art"):
        ab.messen(ctx("probe", vorbereitet=[("irgendwas", str(tmp_path / "x"))], hauptordner=str(tmp_path / "k"), repo=""))
    erg = ab.messen(ctx("probe", vorbereitet=[("benutzer_path", str(tmp_path / "fehlt.ps1"))], hauptordner=str(tmp_path / "k"), repo=""))
    assert art_(erg, "vorbereitet:benutzer_path")["status"].startswith("nicht messbar")      # nie "sauber"


def test_cli_vorbereitet_art_pfad_und_exit_rot_bei_falschem_satz(tmp_path, capsys):
    ort = tmp_path / "neu"
    (ort / "Bau_System").mkdir(parents=True)
    gut = _vorb(tmp_path, "runner_sperrpfad", _satz("runner_sperrpfad", str(ort).replace("\\", "/")) + "\n", "g.ps1")
    basis = ["--modus", "probe", "--ort", str(ort), "--alt-ort", str(tmp_path / "alt"), "--json"]
    assert ab.main(basis + ["--vorbereitet", "runner_sperrpfad=" + gut]) == 0
    schlecht = _vorb(tmp_path, "runner_sperrpfad", "kein satz\n", "s.ps1")
    assert ab.main(basis + ["--vorbereitet", "runner_sperrpfad=" + schlecht]) == 1
    assert ab.main(basis + ["--vorbereitet", "runner_sperrpfad"]) == 2          # art=pfad ist Pflicht


def test_repo_mit_git_datei_arbeitsordner_ist_messbar(tmp_path):
    haupt = tmp_path / "h"
    haupt.mkdir()
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "a.txt").write_text("x")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "x")
    wt = tmp_path / "w"
    git(haupt, "worktree", "add", "-q", str(wt), "-b", "t")
    a = ab.art_repo_muster(ctx(repo=str(wt)))
    assert a["status"] == "gemessen"


def test_klassenliste_wird_aus_dem_vertrag_gelesen():
    vertrag = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(ab.__file__))), *ab.VERTRAG_REL)
    kl = ab.lese_klassenliste(vertrag)
    assert kl["KS_MAIN_ROOT"] == "abgeleitet" and kl["KS_TEST_ROOT"] == "naht"
    assert kl["KS_TOR_TEXTFILE_DIR"] == "betrieb" and kl["KS_ORCA_BIN"] == "naht"


def test_klasse_folgt_dem_vertrag_nicht_einer_eingebauten_liste(tmp_path):
    v = tmp_path / "vertrag.md"
    v.write_text("### 7.3 Klassen\n\n| Variable | Klasse | Fundstelle |\n|---|---|---|\n"
                 "| `KS_TEST_ROOT` | abgeleitet (Probe) | x |\n", encoding="utf-8")
    kl = ab.lese_klassenliste(str(v))
    assert kl == {"KS_TEST_ROOT": "abgeleitet"}
    erg = ab.messen(ctx(env={"KS_TEST_ROOT": "Z:/irgendwo/sonst"}, klassen=kl,
                        user_path="", schtasks_ausgabe="", prometheus_datei=str(tmp_path / "nein")))
    assert art(erg, "orts_variablen")["k1"] == 1                 # abgeleitet: unter Soll-Ort Pflicht


def test_vertrag_ohne_abschnitt_bricht_laut_ab(tmp_path):
    v = tmp_path / "v.md"
    v.write_text("nichts", encoding="utf-8")
    with pytest.raises(ab.AussenFehler):
        ab.lese_klassenliste(str(v))


# --- Arten ----------------------------------------------------------------------------

def test_registrierte_aufgaben_aus_eingespeister_schtasks_ausgabe():
    xml = ('<Task version="1.2"><Exec><Command>Z:\\alt_ort\\Bau_System\\scripts\\a.cmd</Command>'
           '<WorkingDirectory>%s/Bau_System</WorkingDirectory></Exec></Task>' % SOLL)
    erg = ab.messen(ctx(schtasks_ausgabe=xml, user_path="", env={}, prometheus_datei="nein"))
    a = art(erg, "aufgaben_registriert")
    assert (a["k3"], a["unter_soll"], a["geprueft"]) == (1, 1, 1)


def test_git_verweise_absolut_sind_treffer_relativ_nicht(tmp_path):
    ort = tmp_path / "alt"
    haupt = ort / "Bau_System"
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "scripts" / "githooks" / "commit-msg").write_text("#!/bin/sh\n", newline="\n")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "s")
    git(haupt, "worktree", "add", "-q", str(ort / "Bau_System.worktrees" / "1"), "-b", "t1")
    git(haupt, "config", "core.hooksPath", (haupt / "scripts" / "githooks").as_posix())
    k = ctx(hauptordner=str(haupt), soll=(tmp_path / "neu").as_posix(), alt=[ort.as_posix()])
    vorher = ab.messen(ctx("probe", hauptordner=str(haupt), soll=k.soll, alt=k.alt))
    assert art(vorher, "git_hooks_path")["k3"] == 1
    assert art(vorher, "git_gitdir_verweise")["k3"] == 2
    assert vorher["treffer_gesamt"] == 3
    og.anwenden(str(haupt))
    # echter Umzug: der Ort zieht an den Soll-Ort; relative Verweise folgen, nichts bleibt am alten
    os.rename(ort, tmp_path / "neu")
    haupt2 = tmp_path / "neu" / "Bau_System"
    nachher = ab.messen(ctx("probe", hauptordner=str(haupt2), soll=k.soll, alt=k.alt))
    assert art(nachher, "git_hooks_path")["treffer"] == 0
    g = art(nachher, "git_gitdir_verweise")
    assert g["treffer"] == 0 and g["geprueft"] == 2 and g["status"] == "gemessen"


def test_absoluter_hookspath_unter_dem_soll_ort_ist_kein_treffer(tmp_path):
    haupt = tmp_path / "neu" / "Bau_System"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    git(haupt, "config", "core.hooksPath", (haupt / "scripts" / "githooks").as_posix())
    erg = ab.messen(ctx("probe", hauptordner=str(haupt), soll=(tmp_path / "neu").as_posix(), alt=[ALT]))
    assert art(erg, "git_hooks_path")["treffer"] == 0


def test_pyvenv_home_ist_k2_nur_existenz_command_mit_altem_ort_ist_treffer(tmp_path):
    venv = tmp_path / "v"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text(
        "home = %s\ncommand = python -m venv %s/Bau_System.fremd/v\n" % ((tmp_path / "fehlt").as_posix(), ALT))
    a = ab.art_pyvenv(ctx(venv_ordner=[str(venv)]))
    assert (a["k2_fehlt"], a["k3"], a["geprueft"]) == (1, 1, 1)


def test_benutzer_path_zaehlt_nur_alten_ort_und_system_eintraege():
    pfad = ";".join([ALT + "/Bau_System.worktrees/9/tools", "Z:/anderer/Bau_System.fremd/x",
                     SOLL + "/Bau_System/bin", "Z:/Programme/git/bin", "relativ/dir"])
    a = ab.art_benutzer_path(ctx(user_path=pfad))
    assert (a["k3"], a["k1"], a["geprueft"]) == (1, 1, 5)


def test_programm_orte_nur_existenz_und_alter_ort_ohne_wert_in_der_ausgabe(tmp_path):
    vorhanden = tmp_path / "python.exe"
    vorhanden.write_text("")
    a = ab.art_programm_orte(ctx(env={"KS_TEST_PYTHON": str(vorhanden), "KS_ORCA_BIN": str(tmp_path / "fehlt.exe"),
                                     "KS_GH_BIN": ALT + "/Bau_System/gh.exe"}))
    assert (a["k2_fehlt"], a["k3"], a["geprueft"]) == (1, 1, 3)
    assert str(tmp_path) not in json.dumps(a)


def test_orts_variablen_nach_klasse_und_werte_nie_in_der_ausgabe(tmp_path):
    geheim = "Z:/alt_ort/GEHEIMER_ORDNER"
    kl = {"KS_MAIN_ROOT": "abgeleitet", "KS_TEST_ROOT": "naht", "KS_FREMD_ABLAGE": "abgeleitet"}
    erg = ab.messen(ctx(env={"KS_MAIN_ROOT": geheim, "KS_TEST_ROOT": str(tmp_path / "fehlt"),
                             "KS_FREMD_ABLAGE": SOLL + "/Bau_System.fremd"}, klassen=kl, user_path="",
                        schtasks_ausgabe="", prometheus_datei=str(tmp_path / "nein")))
    a = art(erg, "orts_variablen")
    assert (a["k3"], a["k2_fehlt"], a["unter_soll"], a["geprueft"]) == (1, 1, 1, 3)
    assert "GEHEIMER_ORDNER" not in json.dumps(erg) and "GEHEIMER_ORDNER" not in ab.text_ausgabe(erg)


def test_runner_sperrpfad_aus_variable_und_runner_konfiguration_nicht_messbar():
    erg = ab.messen(ctx(env={"KS_RUNNER_SPERRPFAD": ALT}, user_path="", schtasks_ausgabe="",
                        prometheus_datei="nein"))
    assert art(erg, "runner_sperrpfad")["k3"] == 1
    assert art(erg, "runner_konfiguration")["status"].startswith("nicht messbar, Handgriff")
    assert art(erg, "orca_liste")["status"].startswith("nicht messbar, Handgriff")
    assert {"runner_konfiguration", "orca_liste"} <= set(erg["nicht_messbar"])


def test_benutzer_hooks_nur_zahl_nie_inhalt(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text('{"hooks": "python Z:\\\\alt_ort\\\\Bau_System\\\\h.py", "token": "GEHEIM123"}')
    erg = ab.messen(ctx(benutzer_dateien=[str(f)], user_path="", schtasks_ausgabe="",
                        prometheus_datei="nein", env={}))
    assert art(erg, "benutzer_hooks")["k3"] == 1
    assert "GEHEIM123" not in json.dumps(erg) + ab.text_ausgabe(erg)


@pytest.mark.parametrize("neu_da,alt_da,erwartet", [
    (True, False, "neu"),
    (False, True, "alt"),
    (True, True, "neu"),
    (False, False, "neu"),
])
def test_prometheus_konfig_nimmt_neuen_ort_vor_altem(tmp_path, neu_da, alt_da, erwartet):
    """Faengt festen Einzel-Ort und falschen Vorrang; prueft keinen laufenden Dienst."""
    neu = tmp_path / "neu" / "prometheus.yml"
    alt = tmp_path / "alt" / "prometheus.yml"
    for pfad, vorhanden in ((neu, neu_da), (alt, alt_da)):
        if vorhanden:
            pfad.parent.mkdir()
            pfad.write_text("global: {}\n", encoding="utf-8")
    kandidaten = (str(neu), str(alt))
    assert ab.prometheus_konfig(kandidaten) == str(neu if erwartet == "neu" else alt)


def test_ueberwachung_konfig_fehlende_datei_ist_k2_nicht_treffer(tmp_path):
    a = ab.art_ueberwachung(ctx(prometheus_datei=str(tmp_path / "nein.yml")))
    assert (a["k2_fehlt"], a["treffer"]) == (1, 0)


def test_repo_muster_zaehlt_die_zwei_muster_ohne_schutzpfad_und_ohne_papier(tmp_path):
    repo = tmp_path / "r"
    (repo / "scripts").mkdir(parents=True)
    (repo / "docs" / "vorhaben").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "scripts" / "a.py").write_text("x = '%s/Bau_System'\ny = %s\nk = '%s'\n" % (MUSTER_A, MUSTER_B, SCHLUESSEL_G))
    (repo / "docs" / "vorhaben" / "p.md").write_text(MUSTER_A + "papier\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "s")
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert (a["k3"], a["k4_nicht_gezaehlt"], a["treffer"]) == (2, 1, 2)


def test_rechner_ablagen_k2_nur_existenz(tmp_path):
    lokal, home = tmp_path / "lokal", tmp_path / "home"
    (lokal / "ks-bau").mkdir(parents=True)
    home.mkdir()
    a = ab.art_rechner_ablagen(ctx(env={"LOCALAPPDATA": str(lokal)}, home=str(home)))
    assert (a["k2_fehlt"], a["treffer"], a["geprueft"]) == (1, 0, 2)       # .orca/bots fehlt
    (home / ".orca" / "bots").mkdir(parents=True)
    assert ab.art_rechner_ablagen(ctx(env={"LOCALAPPDATA": str(lokal)}, home=str(home)))["k2_fehlt"] == 0
    a = ab.art_rechner_ablagen(ctx(env={}, home=str(home)))                # Basis nicht gesetzt
    assert a["k2_fehlt"] == 1 and "Basis nicht gesetzt" in a["hinweis"]


def test_git_grep_durchsucht_versionierte_zugangsdateien_nicht(tmp_path, monkeypatch):
    """Faengt: git grep liest `.runner`/`.env`/`.credentials*` (auch in Unterordnern),
    obwohl der Zaehler sie nie oeffnen darf."""
    repo = tmp_path / "r"
    (repo / "sub").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    inhalt = MUSTER_A + "x\n"
    for p in (".runner", ".env", ".credentials", "sub/.credentials_rsaparams", "sub/.runner"):
        (repo / p).write_text(inhalt)
    (repo / "ok.py").write_text(inhalt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "s")
    gesehen = []
    monkeypatch.setattr(og, "subprocess", _spion_subprocess(gesehen))
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert a["k3"] == 1                       # nur ok.py
    ausgabe = "".join(gesehen)
    assert "ok.py" in ausgabe and ".runner" not in ausgabe and ".env" not in ausgabe \
        and ".credentials" not in ausgabe


def test_cli_echt_ohne_hauptordner_nimmt_den_echten_hauptordner_nicht_soll_ort(tmp_path, monkeypatch, capsys):
    """Faengt: A10-Rezept (nur --ort/--alt-ort) liess die Git-Arten "nicht messbar"."""
    haupt = tmp_path / "alt" / "Bau_System"
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    git(haupt, "config", "core.hooksPath", (haupt / "scripts" / "githooks").as_posix())
    monkeypatch.setattr(ab.wurzeln, "hauptordner_ort", lambda **kw: str(haupt))
    # kein echtes Konto: Aufgaben, Benutzer-PATH, Ueberwachung und Home eingespeist
    monkeypatch.setattr(ab, "_schtasks_echt", lambda: "")
    monkeypatch.setattr(ab, "art_benutzer_path", lambda k: ab._art("benutzer_path", "K1,K3"))
    monkeypatch.setattr(ab, "art_ueberwachung", lambda k: ab._art("ueberwachung_konfig", "K1,K3"))
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(tmp_path / "home"))
    vertrag = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(ab.__file__))), *ab.VERTRAG_REL)
    code = ab.main(["--modus", "echt", "--ort", str(tmp_path / "neu"), "--alt-ort", (tmp_path / "alt").as_posix(),
                    "--vertrag", vertrag, "--json"])
    erg = json.loads(capsys.readouterr().out)
    assert code == 1
    assert art(erg, "git_hooks_path")["k3"] == 1 and not art(erg, "git_hooks_path")["status"].startswith("nicht messbar")


# --- Zugangsdaten und Schutzpfad werden nie geoeffnet ----------------------------------

def test_runner_und_schutz_dateien_werden_nie_geoeffnet(tmp_path, monkeypatch):
    erz = tmp_path / "erzeugt"
    (erz / "g").mkdir(parents=True)
    wachs = "Z:/alt_ort/Bau_System/SENTINEL"
    verboten = [erz / ".runner", erz / ".credentials", erz / ".credentials_rsaparams", erz / ".env",
                erz / "g" / "config.txt"]
    for p in verboten:
        p.write_text(wachs)
    (erz / "ok.xml").write_text("<a>%s/Bau_System</a>" % SOLL)
    geoeffnet = []
    echt_open = builtins.open

    def spion(datei, *a, **kw):
        geoeffnet.append(os.path.normcase(os.path.realpath(str(datei))))
        return echt_open(datei, *a, **kw)
    monkeypatch.setattr(builtins, "open", spion)
    erg = ab.messen(ctx("probe", erzeugt=[("aufgaben", str(erz))], hauptordner=str(tmp_path / "keins"),
                        repo=""))
    monkeypatch.undo()
    assert not set(os.path.normcase(os.path.realpath(str(p))) for p in verboten) & set(geoeffnet)
    a = art(erg, "erzeugt:aufgaben")
    assert a["treffer"] == 0 and a["geprueft"] == 1 and "nicht messbar, Handgriff" in a["hinweis"]


# --- Modi, Exit-Code, CLI --------------------------------------------------------------------

def test_probe_fragt_weder_schtasks_noch_benutzer_dateien(tmp_path, monkeypatch):
    def nie(*a, **kw):
        raise AssertionError("probe darf Echt-System nicht lesen")
    monkeypatch.setattr(ab, "_schtasks_echt", nie)
    erg = ab.messen(ctx("probe", benutzer_dateien=[str(tmp_path / "x")], hauptordner=str(tmp_path), repo=""))
    namen = {a["art"] for a in erg["arten"]}
    assert "aufgaben_registriert" not in namen and "benutzer_hooks" not in namen
    assert "git_hooks_path" in namen
    # Plan 8.1: probe zaehlt keine Repo-Muster (Repo traegt Schutz-Zeilen selbst)
    assert "repo_muster" not in namen


def test_probe_an_repo_mit_schutz_zeilen_zaehlt_0_treffer_echt_zaehlt_sie(tmp_path):
    repo = tmp_path / "r"
    (repo / "scripts" / "hooks").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, **verborgen_kwargs())
    muster = chr(71) + chr(58) + "/config" + ".txt"
    (repo / "scripts" / "hooks" / "deny_policy.json").write_text('{"x": "%s"}' % muster)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, **verborgen_kwargs())
    probe = ab.messen(ctx("probe", repo=str(repo), hauptordner=str(tmp_path / "keins")))
    assert probe["treffer_gesamt"] == 0
    assert "repo_muster" not in {a["art"] for a in probe["arten"]}
    echt = ab.messen(ctx("echt", repo=str(repo), hauptordner=str(tmp_path / "keins")))
    assert "repo_muster" in {a["art"] for a in echt["arten"]}


def test_cli_probe_exit_gruen_und_rot_und_json(tmp_path, capsys):
    ort = tmp_path / "probe_ort"
    ort.mkdir()
    gut = tmp_path / "gut.xml"
    gut.write_text("<a>%s/Bau_System/x</a>" % ort.as_posix())
    schlecht = tmp_path / "schlecht.xml"
    schlecht.write_text("<a>%s/Bau_System/x</a>" % (tmp_path / "alt").as_posix())
    basis = ["--modus", "probe", "--ort", str(ort), "--alt-ort", str(tmp_path / "alt"),
             "--hauptordner", str(tmp_path / "keins"), "--repo", "", "--json"]
    assert ab.main(basis + ["--erzeugt", "a=%s" % gut]) == 0
    assert json.loads(capsys.readouterr().out)["treffer_gesamt"] == 0
    assert ab.main(basis + ["--erzeugt", "a=%s" % schlecht]) == 1
    assert json.loads(capsys.readouterr().out)["treffer_gesamt"] == 1


def test_text_ausgabe_nennt_zahl_und_klasse_je_art_und_ampel():
    erg = ab.messen(ctx(schtasks_ausgabe="<Task a>%s/Bau_System</Task>" % ALT, user_path="", env={},
                        prometheus_datei="nein"))
    text = ab.text_ausgabe(erg)
    assert "aufgaben_registriert" in text and "K1,K3" in text and "ROT" in text
    assert erg["treffer_gesamt"] == 1


# --- Erlaubnisliste statt Sperrliste (Audit Runde 3, Punkt 1) -----------------------------

@pytest.mark.parametrize("name,erlaubt", [
    ("a.xml", True), ("b.yml", True), ("c.yaml", True), ("d.json", True), ("pyvenv.cfg", True),
    (".gitconfig", True), ("config", True), ("x.ps1", True), ("x.cmd", True), ("x.sh", True),
    ("x.py", True), (".git", True), ("gitdir", True),
    (".env.local", False), ("server.key", False), ("cert.pem", False), ("id_rsa", False),
    ("notizen.txt", False), (".runner", False), (".env", False),
    (".credentials.json", False), ("token.json", False), ("secrets.yml", False),
])
def test_erlaubnisliste_liest_nur_bekannte_bindungs_arten(tmp_path, name, erlaubt):
    """Faengt: Sperrliste kannte `.env.local`/`*.key`/`*.pem` nicht und haette sie geoeffnet."""
    assert ab.darf_lesen(str(tmp_path / name)) is erlaubt


def test_probe_oeffnet_nur_dateien_der_erlaubnisliste(tmp_path, monkeypatch):
    erz = tmp_path / "erzeugt"
    erz.mkdir()
    wachs = "Z:/alt_ort/Bau_System/SENTINEL"
    fremd = [erz / n for n in (".env.local", "server.key", "cert.pem", "notizen.txt", "token.json")]
    for p in fremd:
        p.write_text(wachs)
    (erz / "ok.xml").write_text("<a>%s/Bau_System</a>" % SOLL)
    geoeffnet = []
    echt_open = builtins.open

    def spion(datei, *a, **kw):
        geoeffnet.append(os.path.normcase(os.path.realpath(str(datei))))
        return echt_open(datei, *a, **kw)
    monkeypatch.setattr(builtins, "open", spion)
    erg = ab.messen(ctx("probe", erzeugt=[("aufgaben", str(erz))], hauptordner=str(tmp_path / "keins"), repo=""))
    monkeypatch.undo()
    assert not {os.path.normcase(os.path.realpath(str(p))) for p in fremd} & set(geoeffnet)
    a = art(erg, "erzeugt:aufgaben")
    assert a["geprueft"] == 1 and a["treffer"] == 0 and "nicht messbar, Handgriff" in a["hinweis"]


def test_git_grep_nimmt_nur_erlaubte_arten_in_die_pfadangabe(tmp_path, monkeypatch):
    """Faengt: git grep las versionierte `.env.local`/`*.key`/`*.pem`/unbekannte Arten."""
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    inhalt = MUSTER_A + "x\n"
    for n in (".env.local", "a.key", "b.pem", "c.dat", "d.token.json"):
        (repo / n).write_text(inhalt)
    (repo / "ok.py").write_text(inhalt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "s")
    gesehen = []
    monkeypatch.setattr(og, "subprocess", _spion_subprocess(gesehen))
    assert ab.art_repo_muster(ctx(repo=str(repo)))["k3"] == 1
    ausgabe = "".join(gesehen)
    assert "ok.py" in ausgabe
    for n in (".env.local", "a.key", "b.pem", "c.dat", "token"):
        assert n not in ausgabe


# --- Eigene Dateien tragen kein Muster-Literal (Audit Runde 3, Punkt 5) ---------------------

def test_eigene_dateien_enthalten_kein_repo_muster_literal():
    """Faengt: Docstring mit dem Muster erzeugte einen Selbst-Treffer im Repo-Zaehler."""
    wurzel = os.path.dirname(os.path.dirname(os.path.abspath(ab.__file__)))
    for rel in ("scripts/ks_aussen_bindungen.py", "scripts/ks_ort_git.py",
                "tests/test_ks_aussen_bindungen.py", "tests/test_ks_ort_git.py"):
        with open(os.path.join(wurzel, *rel.split("/")), encoding="utf-8") as f:
            text = f.read().lower()
        for m in ab.REPO_MUSTER:
            assert m.lower() not in text, (rel, "Muster-Literal im Quelltext")


# --- Audit Runde 1 (Nachbesserung): Doku-Dateien und nicht gesetzte Variablen -----------------

def test_repo_muster_sieht_doku_dateien_und_weist_ungelesene_aus(tmp_path):
    """Faengt: `.md`/`.txt` mit dem Muster zaehlten still als sauber; unbekannte Dateien
    (`.dat`) wurden nicht ausgewiesen."""
    repo = tmp_path / "r"
    (repo / "regeln").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "regeln" / "r.md").write_text("x " + MUSTER_A + "\n")
    (repo / "n.txt").write_text(MUSTER_B + "\n")
    (repo / "u.dat").write_text(MUSTER_A + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "s")
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert a["k3"] == 2
    assert "1 versionierte Datei" in a["hinweis"]


def test_nicht_gesetzte_variablen_sind_nicht_messbar_nicht_sauber():
    """Faengt: runner_sperrpfad/programm_orte/orts_variablen ohne Wert meldeten `gemessen`."""
    erg = ab.messen(ctx(env={}, user_path="", schtasks_ausgabe="", prometheus_datei="nein",
                        klassen={"KS_MAIN_ROOT": "abgeleitet"}))
    for n in ("runner_sperrpfad", "programm_orte", "orts_variablen"):
        assert art(erg, n)["status"] == ab.NICHT_GESETZT
        assert n in erg["nicht_messbar"]


def _system_mit_zwei_arbeitsordnern(tmp_path, name="alt"):
    ort = tmp_path / name
    haupt = ort / "Bau_System"
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "scripts" / "githooks" / "commit-msg").write_text("#!/bin/sh\n", newline="\n")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "s")
    for nr in ("1", "2"):
        git(haupt, "worktree", "add", "-q", str(ort / "Bau_System.worktrees" / nr), "-b", "t" + nr)
    return ort, haupt


def test_gitdir_art_sieht_verweise_einer_kopie_auf_den_alten_ort(tmp_path):
    """Faengt (Audit Runde 2/5): Kopie mit absoluten Verweisen auf den alten Ort meldete
    'gemessen, 0 Treffer, geprueft=0' (Pruefmenge auf eigene Ordner verengt)."""
    import shutil
    ort, _haupt = _system_mit_zwei_arbeitsordnern(tmp_path)
    kopie = tmp_path / "kopie"
    shutil.copytree(ort, kopie)
    erg = ab.messen(ctx("probe", hauptordner=str(kopie / "Bau_System"),
                        soll=kopie.as_posix(), alt=[ort.as_posix()]))
    a = art(erg, "git_gitdir_verweise")
    assert a["geprueft"] == 4 and a["k3"] == 4 and a["treffer"] == 4, a
    assert erg["treffer_gesamt"] >= 4


def test_gitdir_art_zaehlt_prunable_eintraege_nach_umbenennen(tmp_path):
    ort, _haupt = _system_mit_zwei_arbeitsordnern(tmp_path)
    neu = tmp_path / "neu"
    os.rename(ort, neu)
    erg = ab.messen(ctx("probe", hauptordner=str(neu / "Bau_System"),
                        soll=neu.as_posix(), alt=[ort.as_posix()]))
    a = art(erg, "git_gitdir_verweise")
    assert a["geprueft"] == 2 and a["treffer"] == 2 and a["status"] == "gemessen", a


def test_gitdir_art_eintrag_ohne_gitdir_ist_nicht_messbar_nicht_sauber(tmp_path):
    ort, haupt = _system_mit_zwei_arbeitsordnern(tmp_path)
    (haupt / ".git" / "worktrees" / "1" / "gitdir").unlink()
    (haupt / ".git" / "worktrees" / "2" / "gitdir").unlink()
    with pytest.raises(ab.AussenFehler, match="geprueft=0"):
        ab.messen(ctx("probe", hauptordner=str(haupt), soll=ort.as_posix(), alt=[]))


def test_gitdir_art_teilweise_unlesbar_ist_nicht_messbar(tmp_path):
    ort, haupt = _system_mit_zwei_arbeitsordnern(tmp_path)
    (haupt / ".git" / "worktrees" / "1" / "gitdir").unlink()
    erg = ab.messen(ctx("probe", hauptordner=str(haupt), soll=ort.as_posix(), alt=[]))
    a = art(erg, "git_gitdir_verweise")
    assert a["status"].startswith("nicht messbar") and "git_gitdir_verweise" in erg["nicht_messbar"]


def test_art_ohne_geprueftes_wird_nie_gemessen_gemeldet():
    a = ab._art("x", "K1", status="gemessen", geprueft=0)
    assert a["status"] != "gemessen" and a["status"].startswith("leer")
    assert ab._art("x", "K1", status="gemessen", geprueft=3)["status"] == "gemessen"
    erg = ab.messen(ctx("echt", schtasks_ausgabe="<Tasks></Tasks>", user_path="", env={},
                        prometheus_datei="nein"))
    assert art(erg, "aufgaben_registriert")["status"].startswith("leer")


# --- Nachbesserung Bau 2 (Audit B-a): eine gemeinsame Git-Umgebungs-Filterliste -----------------------------

def test_b_a_repo_muster_ignoriert_ein_von_aussen_gesetztes_git_index_file(tmp_path, monkeypatch):
    """Alter Filter: nur Namen mit Praefix GIT_DIR. Ein fremder GIT_INDEX_FILE lenkte `git grep` auf einen leeren Index -> 0 Treffer."""
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "a.py").write_text(MUSTER_A + "alt/Bau_System\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "fremder_leerer_index"))
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path))
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert a["k3"] == 1


def test_b_a_beide_skripte_nutzen_dieselbe_filterliste(monkeypatch):
    for name in og.GIT_UMGEBUNG_RAUS:
        monkeypatch.setenv(name, "x")
    assert not set(og.GIT_UMGEBUNG_RAUS) & set(og.git_umgebung())
    assert ab.git_lauf is og.git_lauf                      # keine zweite Liste/Hilfsfunktion in ks_aussen_bindungen


def test_ls_files_nutzt_git_umgebung_fremder_index(tmp_path, monkeypatch):
    """Faengt: `git ls-files` lief ohne `git_umgebung()`; ein fremdes GIT_INDEX_FILE (leerer Index) lieferte
    geprueft=0 statt 1."""
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "a.py").write_text(MUSTER_A + "alt/Bau_System\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "fremder_leerer_index"))
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    assert a["geprueft"] == 1


def test_kein_direkter_git_aufruf_in_den_ort_skripten():
    """Faengt: ein neuer direkter `subprocess.run(["git", ...])` ausserhalb von `ks_ort_git.git_lauf`
    (dann liefe er ohne `git_umgebung()`)."""
    import re as _re
    scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
    muster = _re.compile(r"""subprocess\.\w+\(\s*\[\s*["']git["']|\[\s*["']git["']\s*\]\s*\+""")
    erwartet = {"ks_ort_git.py": 1}          # genau die eine Stelle in git_lauf
    for name in ("ks_aussen_bindungen.py", "ks_ort_abgleich.py", "ks_umzugs_probe.py", "ks_claude_verlauf.py",
                 "ks_ort_git.py"):
        with open(os.path.join(scripts, name), encoding="utf-8") as f:
            treffer = [z for z in f if muster.search(z)]
        assert len(treffer) == erwartet.get(name, 0), (name, treffer)


# --- Audit Bau 3 Runde 2: Leseschutz auch fuer Eltern-Ordner ----------------------------------------

@pytest.mark.parametrize("rel", [".aws/config", ".ssh/config", ".azure/azureProfile.json", ".config/gh/hosts.yml",
                                 ".gnupg/x.conf", "credentials_store/a.json"])
def test_darf_lesen_verweigert_dateien_in_konto_ordnern(rel):
    """Faengt: `darf_lesen` pruefte nur den Dateinamen; `.aws/config` war lesbar."""
    assert ab.darf_lesen("/x/home/" + rel) is False
    assert ab.darf_lesen("C:\\x\\home\\" + rel.replace("/", "\\")) is False


def test_erzeugt_suche_betritt_konto_ordner_nie(tmp_path):
    """Faengt: rekursive `--erzeugt`-Suche oeffnete Dateien unter `.ssh`/`.aws`/`.config/gh`."""
    for rel in (".ssh/config", ".aws/config", ".config/gh/hosts.yml", "ok/a.json"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("[]")
    gesehen = list(ab._dateien_unter(str(tmp_path)))
    namen = sorted(os.path.relpath(d, tmp_path).replace("\\", "/") for d in gesehen)
    assert namen == ["ok/a.json"]


def test_git_grep_liest_konto_ordner_nicht(tmp_path, monkeypatch):
    """Faengt: `.aws/config` im Repo wurde von git grep gelesen (Konto-Ordner-Sperre fehlte als Pathspec)."""
    repo = tmp_path / "r"
    for d in (".aws", ".ssh", "sub/.azure", ".config/gh"):
        (repo / d).mkdir(parents=True)
        (repo / d / "config").write_text(MUSTER_A + "x\n")
    (repo / "ok.py").write_text(MUSTER_A + "x\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "s")
    gesehen = []
    monkeypatch.setattr(og, "subprocess", _spion_subprocess(gesehen))
    a = ab.art_repo_muster(ctx(repo=str(repo)))
    ausgabe = "".join(gesehen)
    assert a["k3"] == 1 and "ok.py" in ausgabe
    assert not any(x in ausgabe for x in (".aws", ".ssh", ".azure", ".config"))


def test_relativer_hookspath_wird_gegen_die_wurzel_aufgeloest_und_als_k3_gezaehlt(tmp_path):
    # Fehler, den nur dieser Test faengt: `../../alt/Bau_System/scripts/githooks` wurde als "relativ = ok" uebergangen.
    ort = tmp_path / "alt"
    haupt = ort / "Bau_System"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    git(haupt, "config", "core.hooksPath", "../../alt/Bau_System/scripts/githooks")
    k = ctx("probe", hauptordner=str(haupt), soll=(tmp_path / "neu").as_posix(), alt=[ort.as_posix()])
    erg = ab.messen(k)
    h = art(erg, "git_hooks_path")
    assert h["k3"] == 1 and h["geprueft"] == 1


# --- T6109 E5 Runde 2: die System-Datei von Codex zaehlt mit ----------------------------------------------

def test_system_datei_von_codex_wird_mitgezaehlt(tmp_path, monkeypatch, capsys):
    system = tmp_path / "_konto" / "programdata" / "OpenAI" / "Codex" / "hooks.json"
    system.parent.mkdir(parents=True)
    system.write_text(json.dumps({"c": "%s/Bau_System/x.py" % (tmp_path / "alt").as_posix()}), encoding="utf-8")
    monkeypatch.setattr(ab, "_schtasks_echt", lambda: "")
    monkeypatch.setattr(ab, "art_benutzer_path", lambda k: ab._art("benutzer_path", "K1,K3"))
    monkeypatch.setattr(ab, "PROMETHEUS_KONFIG", str(tmp_path / "keine_prometheus.yml"))
    monkeypatch.setattr(ab, "_VENV_FEST", ())
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lokal"))
    vertrag = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(ab.__file__))), *ab.VERTRAG_REL)
    ab.main(["--modus", "echt", "--ort", str(tmp_path / "neu"), "--alt-ort", (tmp_path / "alt").as_posix(),
             "--vertrag", vertrag, "--hauptordner", str(tmp_path / "keins"), "--json"])
    a = art(json.loads(capsys.readouterr().out), "benutzer_hooks")
    assert (a["geprueft"], a["k3"]) == (1, 1)
    # Importkette: aus fremdem Arbeitsordner und ohne PyYAML laden, ohne Zusatz-Zeile vor der Ausgabe.
    start = ("import runpy, sys; sys.modules['yaml'] = None; skript = sys.argv[1]; "
             "sys.argv = [skript, '--help']; runpy.run_path(skript, run_name='__main__')")
    p = subprocess.run([sys.executable, "-c", start, ab.__file__], cwd=str(tmp_path), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=60, stdin=subprocess.DEVNULL,
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout.startswith("usage:"), p.stdout[:200]
