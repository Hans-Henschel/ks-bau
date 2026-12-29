"""Mini-Repo-Integration: echter Git-Export, Scanner als Fremdprogramm ersetzt.

Betroffene Stellen: Export -> Sortierung/Git/start_hilfe/Scanner; Settings,
Hooks, Regeln: leer. Vorab-Fehler: ohne Export fehlt exakte Dateimenge;
LF-Regression ist separat auf altem Stand verhaltensbedingt rot belegt.
"""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import ks_bau_export as exporteur
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes git archive/Neu-Init mit Fake-Scanner als Prozess prueft Dateimenge und Historie",
    zustaendig="ticket-3545",
)


def namen_testdaten():
    return {
        "version": 1,
        "suchen": {
            "immer": ["Anna-Beispiel", "annak", "beispiel-projekt", "Q:/",
                      "V:/00_Beispiele", "Pc-Anna", "pc-beta", "gamma", "M:/werk",
                      "/m/werk", "/v/00_Beispiele", "/q/00_Beispiele"],
            "git_bash_laufwerke": ["q"],
            "ganzes_wort": ["agent-alpha", "agent-beta", "agent-gamma"],
            "teilwort": ["dienst-anna"], "wortanfang": ["zort"],
        },
        "ersetzen": [
            [r"anna(?:-beispiel|beispiel)\d*(?:-ops)?", "konto_hier_eintragen"],
            ["annak", "<nutzer>"], ["beispiel-projekt", "dein_projekt"],
            ["pc-anna", "rechner-a"], ["pc-beta", "rechner-b"],
            ["dienst-anna", "dienst-privat"], ["@ANFANG@zort", "firma"],
            ["@ANFANG@agent-gamma(?![a-z])", "runner-c"], ["gamma", "rechner-c"],
            ["@ANFANG@agent-alpha(?![a-z])", "runner-a"],
            ["@ANFANG@agent-beta(?![a-z])", "runner-b"],
            ["@ANFANG@[qv]:@TRENNER@00_Beispiele", "x:/<ort>"],
            ["@ANFANG@q:@TRENNER@", "x:/<ort>/"],
            ["@ANFANG@m:@TRENNER@werk", "x:/<ort>/werk"],
            [r"@BASH@(?P<striche>[\\/]+)q@TRENNER@00_Beispiele", r"\g<striche>x/<ort>"],
            [r"@BASH@(?P<striche>/+)q/+(?=@NAME@)", r"\g<striche>x/<ort>/"],
            [r"@BASH@(?P<striche>[\\/]+)v@TRENNER@00_Beispiele", r"\g<striche>x/<ort>"],
            [r"@BASH@(?P<striche>[\\/]+)m@TRENNER@werk", r"\g<striche>x/<ort>/werk"],
        ],
    }


@pytest.fixture(autouse=True)
def namen_liste():
    pfad = Path(os.environ["KS_ABLAGE_ORDNER"]) / "export_namen.json"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(namen_testdaten()), encoding="utf-8")
    return pfad


def suche(text, *, neutral=False):
    return exporteur._hans_begriffe(text, namen_testdaten()["suchen"], neutral=neutral)


def git(wurzel, *args):
    # 120 s: H6-Testhaenger-Schutz, kein Pipeline-Limit; Mini-Repos, kein Produktlauf.
    p = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    return p.stdout.decode("utf-8").strip()


@pytest.fixture
def welt(tmp_path, monkeypatch):
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    git(quelle, "init", "-b", "main")
    git(quelle, "config", "user.name", "Test")
    git(quelle, "config", "user.email", "test@invalid")
    git(quelle, "config", "commit.gpgsign", "false")
    # Keine echten lokalen Settings oeffnen: nur kuenstliche Mini-Repo-Dateien.
    dateien = {"scripts/a.txt": "aktiv\n", "scripts/beispiel datei ä.txt": "umlaut\n",
               "scripts/_archive/alt.txt": "alt\n", ".claude/settings.local.json": "{}\n",
               "papier.md": "papier\n"}
    regeln = {"produkt": [{"muster": "scripts/**", "grund": "Test"}],
              # W-KSBAU-9.2: der Rest ist Produkt, papier.md braucht ihre Zeile.
              "ausschluss": [], "einzeln": [{"pfad": p, "seite": "papier", "grund": "Test", "art": "werkstatt"}
                                            for p in ("config/ks_bau_sortierung.json", "papier.md")]}
    dateien["config/ks_bau_sortierung.json"] = json.dumps(regeln)
    for name, text in dateien.items():
        p = quelle / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    git(quelle, "add", "-f", ".")
    git(quelle, "commit", "-m", "erste Quelle")
    (quelle / "scripts/a.txt").write_text("zweiter Stand\n", encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "zweite Quelle")
    fake = tmp_path / "scanner.py"
    fake.write_text(
        "import json, os, pathlib, sys\n"
        "assert '--redact' in sys.argv\n"
        "assert sys.argv[sys.argv.index('--report-format')+1] == 'json'\n"
        "assert pathlib.Path.cwd() == pathlib.Path(sys.argv[2]).resolve()\n"
        "if os.environ.get('KS_FAKE_RELATIV'): assert sys.argv[2] == '.'\n"
        "treffer = json.loads(os.environ.get('KS_FAKE_TREFFER', '[]'))\n"
        "modus = os.environ.get('KS_FAKE_FEHLER', '')\n"
        "bericht = pathlib.Path(sys.argv[sys.argv.index('--report-path')+1])\n"
        "if modus != 'fehlt': bericht.write_text('{' if modus == 'json' else json.dumps(treffer), encoding='utf-8')\n"
        "sys.exit(int(os.environ.get('KS_FAKE_EXIT', int(bool(treffer)))))\n", encoding="utf-8")
    if os.name == "nt":
        scanner = tmp_path / "gitleaks.cmd"
        scanner.write_text(f'@"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
    else:
        scanner = tmp_path / "gitleaks"
        scanner.write_text(f'#!{sys.executable}\n' + fake.read_text(encoding="utf-8"), encoding="utf-8")
        scanner.chmod(0o755)
    ziel = tmp_path / "export"
    monkeypatch.chdir(quelle)
    for variable in ("KS_FAKE_TREFFER", "KS_FAKE_RELATIV", "KS_FAKE_FEHLER", "KS_FAKE_EXIT"):
        monkeypatch.delenv(variable, raising=False)
    # H6: nur die Prozessgrenze injizieren, Git/Scanner bleiben echte Programme.
    # 120 s aus Testbau H6; Produktlauf hat ausdruecklich keine Zeitgrenze.
    def begrenzt(argv, cwd, *, env=None):
        return subprocess.run([str(x) for x in argv], cwd=cwd,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=120, env=env, **verborgen_kwargs())

    def sortier_git(args, wurzel):
        p = begrenzt(["git", "-C", str(wurzel), *args], wurzel)
        if p.returncode:
            raise ValueError("Mini-Repo Git-Fehler")
        return p.stdout.decode("utf-8")

    monkeypatch.setattr(exporteur, "_lauf", begrenzt)
    monkeypatch.setattr(exporteur.sortierung, "_git", sortier_git)
    return quelle, ziel, scanner


def lauf(welt, **kwargs):
    quelle, ziel, scanner = welt
    return exporteur.export(quelle, ziel, scanner=str(scanner), **kwargs)


def bericht(welt):
    return json.loads((welt[1] / ".git/ks-bau-export/bericht.json").read_text(encoding="utf-8"))


def test_cli_export(welt):
    # Einziger Huelle-Test: prueft auch die nicht injizierte Prozessgrenze.
    # 120 s: H6-Testschutz fuer Mini-Repo, kein Produkt-Limit.
    skript = Path(__file__).resolve().parents[1] / "scripts/ks_bau_export.py"
    p = subprocess.run([sys.executable, str(skript), "export", "--ziel", str(welt[1]),
                        "--scanner", str(welt[2])], cwd=welt[0], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr.decode("utf-8", errors="replace")
    assert bericht(welt)["dateizahl"] == 2
    assert bericht(welt)["commit_zahl"] == 1


def test_export_enthaelt_genau_produkt_liste(welt):
    assert lauf(welt) == 0
    assert exporteur._dateien(welt[1]) == ["scripts/a.txt", "scripts/beispiel datei ä.txt"]
    b = bericht(welt)
    assert b["dateizahl"] == b["liste_dateizahl"] == 2
    assert b["scanner"] == {"dir": [], "git": []}
    assert b["benutzerpfade"] == []
    assert "erwartet" not in b
    assert set(b["dauer"]) == {"liste", "archiv", "anfangs_commit", "gitleaks_dir", "gitleaks_git", "benutzerpfade"}


def test_settings_local_und_archive_nie_im_export(welt):
    assert lauf(welt) == 0
    assert not (welt[1] / ".claude/settings.local.json").exists()
    assert not list(welt[1].rglob("_archive"))


def test_ein_anfangs_commit_ohne_historie(welt):
    assert git(welt[0], "rev-list", "--count", "HEAD") == "2"
    assert lauf(welt) == 0
    assert git(welt[1], "rev-list", "--count", "HEAD") == "1"
    assert git(welt[1], "branch", "--show-current") == "main"
    assert git(welt[1], "log", "-1", "--format=%an <%ae>") == "ks-bau-export <ks-bau-export@invalid>"
    assert git(welt[1], "status", "--porcelain") == ""
    assert bericht(welt)["commit_zahl"] == 1


def test_export_identitaet_gegen_git_umgebung(welt, monkeypatch):
    # Betroffene Stellen: config/ks_bau_sortierung.json -> Sortier-/Abbau-Tests;
    # scripts/ks_bau_export.py -> _lauf/_git/anfang -> Git-Kindprozess;
    # tests/test_ks_bau_export.py (Prozessnaht), docs/tech/scripts/11z_ks_bau_export.md.
    # Hooks, Settings, Regeln, globale Git-Konfiguration: leer. notwendigkeit: muss.
    # Vorab-Fehler: GIT_AUTHOR_*/GIT_COMMITTER_* ueberstimmen -c user.*.
    # Naechster Test: test_ein_anfangs_commit_ohne_historie; dort keine gezielt
    # fremde Umgebung und keine Pruefung der Committer-Identitaet.
    fremd = {"GIT_AUTHOR_NAME": "Fremder Autor", "GIT_AUTHOR_EMAIL": "autor@invalid",
             "GIT_COMMITTER_NAME": "Fremder Committer", "GIT_COMMITTER_EMAIL": "committer@invalid"}
    for name, wert in fremd.items():
        monkeypatch.setenv(name, wert)
    assert lauf(welt) == 0
    assert git(welt[1], "log", "-1", "--format=%an <%ae>%n%cn <%ce>") == (
        "ks-bau-export <ks-bau-export@invalid>\nks-bau-export <ks-bau-export@invalid>")
    assert {name: os.environ[name] for name in fremd} == fremd


def test_treffer_fuehrt_zu_exit_befund(welt, monkeypatch, capsys):
    monkeypatch.setenv("KS_FAKE_TREFFER", json.dumps([
        {"RuleID": "test-key", "File": "scripts/a.txt", "StartLine": 1,
         "Secret": "DARF_NICHT_INS_TERMINAL"}]))
    assert lauf(welt) == 1
    assert welt[1].exists()
    b = bericht(welt)
    assert b["scanner"] == {m: [{"regel": "test-key", "datei": "scripts/a.txt", "zeile": 1}]
                            for m in ("dir", "git")}
    assert "DARF_NICHT_INS_TERMINAL" not in capsys.readouterr().out
    assert "Secret" not in json.dumps(b)


def test_benutzerpfad_fuehrt_zu_exit_befund(welt):
    quelle, ziel, _ = welt
    pfade = [wurzel + "Fiktiv/repo" for wurzel in
             ("C:/" + "Users/", "/c/" + "Users/", "/home/")]
    pfade.insert(0, ("C:/" + "Users/" + "Fiktiv/repo").replace("/", "\\"))
    text = "\n".join(pfade + [r"C:\Users\<Name>\repo", "/home/<Name>/repo", "C:/Users/{Name}/repo"])
    (quelle / "scripts/a.txt").write_text(text, encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Pfade")
    assert lauf(welt) == 1
    b = bericht(welt)
    assert [(t["datei"], t["zeile"]) for t in b["benutzerpfade"]] == [("scripts/a.txt", i) for i in range(1, 5)]
    assert all("repo" not in t["pfad"] for t in b["benutzerpfade"])
    assert ziel.exists()


def test_scanner_fehlt_exit_2(welt, capsys):
    assert exporteur.main(["export", "--ziel", str(welt[1]), "--scanner", str(welt[0] / "fehlt")]) == 2
    assert "Scanner fehlt" in capsys.readouterr().err
    assert not welt[1].exists()


def test_ziel_nicht_leer_exit_2(welt, capsys):
    welt[1].mkdir()
    schutz = welt[1] / "bleibt.txt"
    schutz.write_text("bleibt", encoding="utf-8")
    assert exporteur.main(["export", "--ziel", str(welt[1]), "--scanner", str(welt[2])]) == 2
    assert "nicht leer" in capsys.readouterr().err
    assert schutz.read_text(encoding="utf-8") == "bleibt"
    assert list(welt[1].iterdir()) == [schutz]


def test_viele_pfade_in_stuecken(welt, capsys):
    for i in range(7):
        (welt[0] / f"scripts/neu_{i}.txt").write_text(str(i), encoding="utf-8")
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "viele Pfade")
    assert lauf(welt, stueckgroesse=2) == 0
    assert bericht(welt)["dateizahl"] == 9
    assert "Archiv-Stueck 5: 1 Pfade" in capsys.readouterr().out
    assert len(exporteur._dateien(welt[1])) == 9


def test_umlaut_pfad_kommt_mit(welt):
    assert lauf(welt) == 0
    assert (welt[1] / "scripts/beispiel datei ä.txt").read_text(encoding="utf-8") == "umlaut\n"
    assert "scripts/beispiel datei ä.txt" in git(welt[1], "-c", "core.quotepath=off", "ls-files")


def test_falsche_dateizahl_exit_befund(welt):
    assert lauf(welt, erwartet=3) == 1
    b = bericht(welt)
    assert b["erwartet"] == 3 and b["dateizahl"] == 2
    assert any("--erwartet" in x for x in b["befunde"])


def test_archiv_export_ignore_ist_befund(welt):
    (welt[0] / ".gitattributes").write_text("scripts/a.txt export-ignore\n", encoding="utf-8")
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "Archiv schliesst Datei aus")
    assert lauf(welt) == 1
    assert bericht(welt)["fehlend"] == ["scripts/a.txt"]


def test_scanner_erhaelt_repo_relative_quelle(welt, monkeypatch):
    # Naechster Test: test_export_enthaelt_genau_produkt_liste; neu: CLI-Pfad fuer Ignore-Fingerprints.
    monkeypatch.setenv("KS_FAKE_RELATIV", "1")
    assert lauf(welt) == 0
    assert bericht(welt)["scanner"] == {"dir": [], "git": []}


def test_markdown_platzhalter_und_eigene_regex_ohne_befund(welt):
    # Naechster Test: test_benutzerpfad_fuehrt_zu_exit_befund; neu: Markdown und Selbstscan bleiben gruen.
    quelle = welt[0]
    repo = Path(__file__).resolve().parents[1]
    # Arbeitsstand statt HEAD: auch neue Tests/Doku duerfen keine eigenen Befunde einbringen.
    quelltexte = [p.read_text(encoding="utf-8") for p in
                  (Path(exporteur.__file__), Path(__file__), repo / "docs/tech/scripts/11z_ks_bau_export.md")]
    text = "\n".join(quelltexte + [r"`C:\Users\Name`", "`C:/Users/Name`",
                                   "`/c/Users/Name`", "`/home/Name`"])
    (quelle / "scripts/a.txt").write_text(text, encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Platzhalter und Regex")
    assert lauf(welt) == 0
    assert bericht(welt)["benutzerpfade"] == []


def test_msys_laufwerk_und_markdown_echter_name(welt):
    # Naechster Test: test_benutzerpfad_fuehrt_zu_exit_befund; neu: Laufwerk v und Token-Grenzen.
    pfade = ["/v/" + "Users/" + "Erika", "C:/" + "Users/" + "Erika"]
    (welt[0] / "scripts/a.txt").write_text("\n".join("`" + p + "`|" for p in pfade), encoding="utf-8")
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "MSYS und Markdown")
    assert lauf(welt) == 1
    assert [t["pfad"] for t in bericht(welt)["benutzerpfade"]] == pfade


@pytest.mark.parametrize("relativ", ["export", "scripts/x", ".git/x"])
def test_ziel_im_quellbaum_exit_2(welt, relativ, capsys):
    # Naechster Test: test_ziel_nicht_leer_exit_2; neu: fehlendes, aber verbotenes Ziel.
    ziel = welt[0] / relativ
    vorher = git(welt[0], "status", "--porcelain", "--untracked-files=all")
    assert exporteur.main(["export", "--ziel", str(ziel), "--scanner", str(welt[2])]) == 2
    assert "Quellbaum" in capsys.readouterr().err
    assert not ziel.exists()
    assert git(welt[0], "status", "--porcelain", "--untracked-files=all") == vorher


def test_bericht_im_ziel_arbeitsbaum_exit_2(welt, capsys):
    # Naechster Test: test_export_enthaelt_genau_produkt_liste; neu: Bericht darf Produkt nicht erweitern.
    ziel = welt[0] / "_runtime/probe"
    assert exporteur.main(["export", "--ziel", str(ziel), "--bericht", str(ziel / "bericht.json"),
                           "--scanner", str(welt[2])]) == 2
    assert "Bericht" in capsys.readouterr().err
    assert not ziel.exists()


def test_ziel_unter_runtime_erlaubt(welt):
    # Positiver Gegenfall zur neuen Quellbaum-Schranke; echter Export bleibt moeglich.
    ziel = welt[0] / "_runtime/probe"
    assert exporteur.export(welt[0], ziel, scanner=str(welt[2])) == 0
    assert exporteur._dateien(ziel) == ["scripts/a.txt", "scripts/beispiel datei ä.txt"]
    assert git(ziel, "status", "--porcelain") == ""


@pytest.mark.parametrize("fehler,treffer,exitcode", [
    ("", [], 3), ("fehlt", [], 0), ("json", [], 0),
    ("", [{"File": "scripts/a.txt", "StartLine": 1}], 1),
    ("", [], 1),
    ("", [{"RuleID": "test", "File": "scripts/a.txt", "StartLine": 1}], 0),
])
def test_scanner_bericht_fehler_exit_2(welt, monkeypatch, capsys, fehler, treffer, exitcode):
    # Naechster Test: test_treffer_fuehrt_zu_exit_befund; neu: unpruefbar ist Exit 2 statt Befund/Erfolg.
    monkeypatch.setenv("KS_FAKE_FEHLER", fehler)
    monkeypatch.setenv("KS_FAKE_TREFFER", json.dumps(treffer))
    monkeypatch.setenv("KS_FAKE_EXIT", str(exitcode))
    assert exporteur.main(["export", "--ziel", str(welt[1]), "--scanner", str(welt[2])]) == 2
    assert "Fehler:" in capsys.readouterr().err
    assert not (welt[1] / ".git/ks-bau-export/bericht.json").exists()


def test_gitleaksignore_im_export_nur_exportierte_pfade(welt):
    # Naechster Test: test_export_enthaelt_genau_produkt_liste; neu: Inhalt/Kommentarbindung der Ignore-Datei.
    quelle, ziel, _ = welt
    regeln_pfad = quelle / "config/ks_bau_sortierung.json"
    regeln = json.loads(regeln_pfad.read_text(encoding="utf-8"))
    regeln["produkt"].append({"muster": ".gitleaksignore", "grund": "Test"})
    regeln_pfad.write_text(json.dumps(regeln), encoding="utf-8")
    behalten = "# bestaetigte Produkt-Attrappe\n# zweite Kommentarzeile\nscripts/a.txt:test-rule:1\n"
    quelle_ignore = ("# bestaetigtes Papier\npapier.md:test-rule:2\n" + behalten +
                    "# alter Produktpfad mit Commit\n" + "a" * 40 + ":scripts/a.txt:test-rule:3\n" +
                    "# entfallener Pfad\nscripts/fehlt.txt:test-rule:1\n")
    (quelle / ".gitleaksignore").write_text(quelle_ignore, encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Ignore fuer Produkt und Papier")
    assert lauf(welt) == 0
    erwartet = behalten + "# alter Produktpfad mit Commit\n" + "a" * 40 + ":scripts/a.txt:test-rule:3\n"
    assert (ziel / ".gitleaksignore").read_text(encoding="utf-8") == erwartet
    assert (quelle / ".gitleaksignore").read_text(encoding="utf-8") == quelle_ignore
    assert git(ziel, "show", "HEAD:.gitleaksignore") == erwartet.strip()
    assert git(ziel, "status", "--porcelain") == ""


@pytest.mark.parametrize("roh,binaer", [(b"nicht utf8: \xff", False),
                                        ("UTF16 Text".encode("utf-16"), False),
                                        (b"\x00\x01\x02", True)])
def test_nicht_utf8_datei_wird_gemeldet(welt, roh, binaer):
    # Naechster Test: test_benutzerpfad_fuehrt_zu_exit_befund; neu: nicht durchsuchbar darf nie still gruen sein.
    (welt[0] / "scripts/a.txt").write_bytes(roh)
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "Nicht durchsuchbare Datei")
    assert lauf(welt) == 1
    b = bericht(welt)
    assert b["nicht_utf8_dateien"] == ([] if binaer else ["scripts/a.txt"])
    assert b["binaerdateien"] == int(binaer)
    assert b["befunde"]
    assert b["benutzerpfade"] == []


@pytest.fixture
def auszug_quelle(welt):
    quelle, ziel, _ = welt
    befehl = quelle / "scripts/ks_einrichten.ps1"
    befehl.write_bytes(b"Write-Host 'bereit'\r\n")
    soll = {"_zweck": "privat", "_schema": "test-schema", "schichten": {
        "grund": {"programme": [{"id": "Git.Git", "quelle": "test"}]},
        "verbund": {"rechner": ["Pc-Anna"]}}}
    pfad = quelle / "config/rechner_soll.json"
    pfad.write_text(json.dumps(soll), encoding="utf-8")
    return quelle, ziel, soll


def test_auszug_genau_zwei_dateien_und_drei_schluessel(auszug_quelle):
    quelle, ziel, soll = auszug_quelle
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 0
    assert sorted(p.relative_to(ziel).as_posix() for p in ziel.rglob("*") if p.is_file()) == [
        "config/rechner_soll.json", "scripts/ks_einrichten.ps1"]
    roh = (ziel / "config/rechner_soll.json").read_bytes()
    daten = json.loads(roh.decode("utf-8"))
    assert set(daten) == {"_zweck", "_schema", "schichten"}
    assert daten["_zweck"] == "Programm-Liste der Grundinstallation"
    assert daten["_schema"] == soll["_schema"]
    assert b"\r" not in roh and roh.endswith(b"\n")
    assert (ziel / "scripts/ks_einrichten.ps1").read_bytes() == (quelle / "scripts/ks_einrichten.ps1").read_bytes()


def test_auszug_grund_gleich_quelle(auszug_quelle):
    quelle, ziel, soll = auszug_quelle
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 0
    daten = json.loads((ziel / "config/rechner_soll.json").read_text(encoding="utf-8"))
    assert daten["schichten"] == {"grund": soll["schichten"]["grund"]}


def test_auszug_ziel_nicht_leer_ist_fehler(auszug_quelle, capsys):
    _, ziel, _ = auszug_quelle
    ziel.mkdir()
    schutz = ziel / "bleibt.txt"
    schutz.write_text("bleibt", encoding="utf-8")
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert "nicht leer" in capsys.readouterr().err
    assert list(ziel.iterdir()) == [schutz]
    assert schutz.read_text(encoding="utf-8") == "bleibt"


def test_auszug_nichts_hans_eigenes_und_gegenprobe(auszug_quelle, capsys):
    quelle, ziel, _ = auszug_quelle
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 0
    for p in ziel.rglob("*"):
        if p.is_file():
            inhalt = p.read_text(encoding="utf-8").casefold().replace("\\", "/")
            for begriff in ("Anna-Beispiel", "annak", "beispiel-projekt", "Q" + ":/", "V:/00_Beispiele", "Pc-Anna", "pc-beta", "gamma", "M:/werk"):
                assert begriff.casefold() not in inhalt
    (quelle / "scripts/ks_einrichten.ps1").write_text("# pC-AnNa\n", encoding="utf-8")
    gegenprobe = ziel.parent / "gegenprobe"
    assert exporteur.main(["auszug", "--ziel", str(gegenprobe)]) == 1
    ausgabe = capsys.readouterr()
    meldung = ausgabe.out + ausgabe.err
    assert "Pc-Anna" in meldung and "ks_einrichten.ps1:1" in meldung
    assert not list(p for p in gegenprobe.rglob("*") if p.is_file())


@pytest.mark.parametrize("stelle,wert", [
    ("soll", r"m:\wErK\projekt"),
    ("soll", r"v:\00_beispiele\projekt"),
    ("befehl", r"M:\werk\projekt"),
])
def test_auszug_findet_windows_pfade_mit_rueckstrich(auszug_quelle, stelle, wert):
    # Naechster Test: test_auszug_nichts_hans_eigenes_und_gegenprobe; neu: JSON-Escapes und Windows-Pfade.
    quelle, ziel, soll = auszug_quelle
    if stelle == "soll":
        soll["schichten"]["grund"]["programme"][0]["quelle"] = wert
        (quelle / "config/rechner_soll.json").write_text(json.dumps(soll), encoding="utf-8")
    else:
        (quelle / "scripts/ks_einrichten.ps1").write_text(wert, encoding="utf-8")
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 1
    assert not ziel.exists() or not list(ziel.iterdir())


def test_auszug_ziel_im_quellbaum_ist_fehler(auszug_quelle, capsys):
    # Naechster Test: test_ziel_im_quellbaum_exit_2; neu: derselbe Schutz fuer auszug.
    quelle, _, _ = auszug_quelle
    ziel = quelle / "weitergabe"
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert "Quellbaum" in capsys.readouterr().err
    assert not ziel.exists()


def test_auszug_treffer_hinterlaesst_leeres_ziel(auszug_quelle):
    # Naechster Test: test_auszug_nichts_hans_eigenes_und_gegenprobe; neu: auch keine Unterordner.
    quelle, ziel, _ = auszug_quelle
    ziel.mkdir()
    befehl = quelle / "scripts/ks_einrichten.ps1"
    befehl.write_text("# Pc-Anna\n", encoding="utf-8")
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 1
    assert list(ziel.iterdir()) == []
    befehl.write_text("# neutral\n", encoding="utf-8")
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 0


def test_auszug_schreibfehler_hinterlaesst_leeres_ziel(auszug_quelle, monkeypatch):
    # Naechster Test: test_auszug_ziel_nicht_leer_ist_fehler; neu: Teil-Schreibfehler samt Wiederholung.
    _, ziel, _ = auszug_quelle
    ziel.mkdir()
    original = Path.open

    class DefekteDatei:
        def __init__(self, datei):
            self.datei = datei

        def __enter__(self):
            self.datei.__enter__()
            return self

        def __exit__(self, *args):
            return self.datei.__exit__(*args)

        def write(self, roh):
            self.datei.write(roh[:1])
            raise OSError("simulierter Schreibfehler")

    def kaputt(pfad, mode="r", *args, **kwargs):
        datei = original(pfad, mode, *args, **kwargs)
        if pfad == ziel / "config/rechner_soll.json" and mode == "xb":
            return DefekteDatei(datei)
        return datei

    with monkeypatch.context() as m:
        m.setattr(Path, "open", kaputt)
        assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert list(ziel.iterdir()) == []
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 0


def test_auszug_ohne_befehl_ist_fehler(auszug_quelle, capsys):
    quelle, ziel, _ = auszug_quelle
    (quelle / "scripts/ks_einrichten.ps1").unlink()  # Nur Wegwerf-Repo.
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert "Fehler:" in capsys.readouterr().err
    assert not ziel.exists() or not list(ziel.rglob("*"))


@pytest.mark.parametrize("fehlt", ["soll", "grund"])
def test_auszug_ohne_soll_oder_grund_ist_fehler(auszug_quelle, fehlt, capsys):
    quelle, ziel, soll = auszug_quelle
    pfad = quelle / "config/rechner_soll.json"
    if fehlt == "soll":
        pfad.unlink()
    else:
        soll["schichten"] = {}
        pfad.write_text(json.dumps(soll), encoding="utf-8")
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert "Fehler:" in capsys.readouterr().err
    assert not ziel.exists()


def test_auszug_laufwerk_fehlt_ist_fehler(auszug_quelle, capsys):
    # Naechster Test: test_auszug_ziel_nicht_leer_ist_fehler; neu: fehlender Wurzel-Anker.
    if os.name == 'nt':
        buchstabe = next(chr(n) for n in range(65, 91) if not Path(chr(n) + ':/').exists())
        ziel = Path(buchstabe + ':/ks-auszug-test/ziel')
    else:
        pytest.fail('Dieser Regressionstest braucht Windows-Laufwerke')
    assert exporteur.main(['auszug', '--ziel', str(ziel)]) == 2
    assert 'Fehler:' in capsys.readouterr().err
    assert not ziel.exists()


@pytest.mark.parametrize('wert', [
    'C:/' + 'Users/' + 'Erika/repo', '/c/' + 'Users/' + 'Erika/repo',
    '/home/' + 'Erika/repo', '/m/' + 'werk/repo', '/v/' + '00_Beispiele/repo',
    '/q/' + '00_Beispiele/repo',
])
@pytest.mark.parametrize('stelle', ['soll', 'befehl'])
def test_auszug_findet_benutzerpfad_und_git_bash_schreibweise(auszug_quelle, capsys, stelle, wert):
    # Naechster Test: test_auszug_findet_windows_pfade_mit_rueckstrich; neu: Benutzerpfade/MSYS.
    quelle, ziel, soll = auszug_quelle
    if stelle == 'soll':
        soll['schichten']['grund']['programme'][0]['quelle'] = wert
        (quelle / 'config/rechner_soll.json').write_text(json.dumps(soll), encoding='utf-8')
    else:
        (quelle / 'scripts/ks_einrichten.ps1').write_text(wert, encoding='utf-8')
    assert exporteur.main(['auszug', '--ziel', str(ziel)]) == 1
    assert 'Befund:' in capsys.readouterr().out
    assert not ziel.exists()


def test_auszug_platzhalter_bleiben_erlaubt(auszug_quelle):
    # Naechster Test: test_markdown_platzhalter_und_eigene_regex_ohne_befund; neu: auszug.
    quelle, ziel, _ = auszug_quelle
    text = '\n'.join('C:/' + 'Users/' + name + '/repo' for name in
                     ['<Name>', '{Name}', '$env:USERNAME', '%USERNAME%', 'Name', 'username', 'Benutzer'])
    (quelle / 'scripts/ks_einrichten.ps1').write_text(text, encoding='utf-8')
    assert exporteur.main(['auszug', '--ziel', str(ziel)]) == 0


def test_auszug_aufraeumfehler_verdeckt_schreibfehler_nicht(auszug_quelle, monkeypatch, capsys):
    # Naechster Test: test_auszug_schreibfehler_hinterlaesst_leeres_ziel; neu: zwei Aufraeumfehler.
    _, ziel, _ = auszug_quelle
    ziel.mkdir()
    original_open, original_unlink, original_rmdir = Path.open, Path.unlink, Path.rmdir
    versuche = []

    class Defekt:
        def __init__(self, datei):
            self.datei = datei

        def __enter__(self):
            self.datei.__enter__()
            return self

        def __exit__(self, *args):
            return self.datei.__exit__(*args)

        def write(self, roh):
            self.datei.write(roh[:1])
            raise OSError('URSPRUNG Schreibfehler')

    def kaputt(pfad, mode='r', *args, **kwargs):
        datei = original_open(pfad, mode, *args, **kwargs)
        return Defekt(datei) if pfad == ziel / 'config/rechner_soll.json' and mode == 'xb' else datei

    def unlink(pfad, *args, **kwargs):
        versuche.append(pfad)
        if pfad == ziel / 'config/rechner_soll.json':
            raise OSError('AUFRAEUM Datei')
        return original_unlink(pfad, *args, **kwargs)

    def rmdir(pfad, *args, **kwargs):
        versuche.append(pfad)
        if pfad == ziel / 'config':
            raise OSError('AUFRAEUM Ordner')
        return original_rmdir(pfad, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(Path, 'open', kaputt)
        m.setattr(Path, 'unlink', unlink)
        m.setattr(Path, 'rmdir', rmdir)
        assert exporteur.main(['auszug', '--ziel', str(ziel)]) == 2
    err = capsys.readouterr().err
    assert 'URSPRUNG Schreibfehler' in err
    assert 'AUFRAEUM Datei' in err and 'AUFRAEUM Ordner' in err
    assert versuche == [ziel / 'config/rechner_soll.json', ziel / 'scripts/ks_einrichten.ps1',
                        ziel / 'config', ziel / 'scripts']
    assert not (ziel / 'scripts').exists()


# RV-5a E1 notwendigkeit: muss. Beruehrt: Export, Cockpit, beide Testdateien,
# Export-Bedienblatt; Abhaengigkeiten: Sortierung, Git, Scanner, runner_namen,
# ks_abgleich_rechner und raeum_liste_lesen (Lader unveraendert).
# Hooks/Settings/Regeln/Workflow/Quelldaten: leer.
NEUTRAL_DATEIEN = ("config/rechner_soll.json", "config/rechner.json",
                   "config/rechner_abweichungen.json", "scripts/raeum_orte.json")


def neutral_vorbereiten(welt, *, echt=False):
    quelle = welt[0]
    # Archiv-Bytes gezielt setzen, unabhaengig von globalem Windows-autocrlf.
    git(quelle, "config", "core.autocrlf", "false")
    git(quelle, "config", "core.eol", "lf")
    repo = Path(__file__).resolve().parents[1]
    daten = {
        "config/rechner_soll.json": {"_schema": 1, "schichten": {
            "grund": {"programme": [{"id": "Git.Git", "quelle": "winget"}]},
            "verbund": {"privat": "Pc-Anna"}}, "rechner": {"Pc-Anna": {}}},
        "config/rechner.json": {"_zweck": "privat", "rechner": {"Pc-Anna": {}}},
        "config/rechner_abweichungen.json": {"_schema": 1, "rechner": {"Pc-Anna": []}},
        "scripts/raeum_orte.json": {"version": 1, "orte": [{"privat": "Pc-Anna"}]},
    }
    for name, inhalt in daten.items():
        pfad = quelle / name
        pfad.parent.mkdir(parents=True, exist_ok=True)
        if echt and name.startswith("config/"):
            pfad.write_bytes((repo / name).read_bytes())
        else:
            pfad.write_text(json.dumps(inhalt), encoding="utf-8")
    for name in ("tests/privat.txt", "scripts/ks_bau_export.py", "scripts/tests/bleibt.txt"):
        pfad = quelle / name
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(b"Pc-Anna\n" if name != "scripts/tests/bleibt.txt" else b"bleibt\n")
    regel_pfad = quelle / "config/ks_bau_sortierung.json"
    regeln = json.loads(regel_pfad.read_text(encoding="utf-8"))
    regeln["einzeln"].extend({"pfad": name, "seite": "produkt", "grund": "Test"}
                              for name in NEUTRAL_DATEIEN[:3])
    regeln["produkt"].append({"muster": "tests/**", "grund": "Test"})
    regel_pfad.write_text(json.dumps(regeln), encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "add", "--renormalize", ".")
    git(quelle, "commit", "-m", "Daten und Ausschluesse")
    return {name: (quelle / name).read_bytes() for name in NEUTRAL_DATEIEN}


@pytest.fixture
def neutral_welt(welt):
    neutral_vorbereiten(welt)
    return welt


def neutral_lauf(welt, *args):
    return exporteur.main(["export", "--neutral", "--ziel", str(welt[1]),
                           "--scanner", str(welt[2]), *args])


def neutral_bericht(welt):
    return json.loads((welt[0] / "_runtime/ks-bau-export/neutral.json").read_text(encoding="utf-8"))


def test_export_ohne_neutral_bleibt_bytegleich(neutral_welt, capsys):
    # Naechster: test_export_enthaelt_genau_produkt_liste; neu: Bytes und Tests/Exporteur bleiben erhalten.
    quelle, ziel, _ = neutral_welt
    pfade = [*NEUTRAL_DATEIEN, "tests/privat.txt", "scripts/ks_bau_export.py",
             "scripts/a.txt", "scripts/beispiel datei ä.txt", "scripts/tests/bleibt.txt"]
    vorher = {p: (quelle / p).read_bytes() for p in pfade}
    assert lauf(neutral_welt) == 0
    assert {p: (ziel / p).read_bytes() for p in pfade} == vorher
    assert {p: (quelle / p).read_bytes() for p in pfade} == vorher
    assert "neutral" not in bericht(neutral_welt)
    aus = capsys.readouterr().out
    assert all(wort not in aus for wort in ("ausgelassen:", "ersetzt:", "Hans-Begriffe:"))
    assert not (quelle / "_runtime/ks-bau-export").exists()


def test_neutral_ersetzt_datendateien_und_nennt_ausgelassenes(neutral_welt, capsys):
    # Naechster: test_auszug_genau_zwei_dateien_und_drei_schluessel; neu: alle vier Formen und Ausschluesse.
    quelle, ziel, _ = neutral_welt
    vorher = {p: (quelle / p).read_bytes() for p in NEUTRAL_DATEIEN}
    assert neutral_lauf(neutral_welt, "--erwartet", "7") == 0
    assert not (ziel / "tests").exists() and not (ziel / "scripts/ks_bau_export.py").exists()
    assert (ziel / "scripts/tests/bleibt.txt").read_bytes() == b"bleibt\n"
    soll = json.loads((ziel / NEUTRAL_DATEIEN[0]).read_bytes())
    assert soll == {"_zweck": "Programm-Liste der Grundinstallation", "_schema": 1,
                    "schichten": {"grund": json.loads(vorher[NEUTRAL_DATEIEN[0]])["schichten"]["grund"],
                                  "verbund": {}}, "rechner": {"mein-rechner": {"rollen": ["worker"]}}}
    assert json.loads((ziel / NEUTRAL_DATEIEN[1]).read_bytes()) == {
        "_zweck": "Rechner-Daten dieser Installation; mein-rechner ist ein Platzhalter",
        "rechner": {"mein-rechner": {"runner_praefix": "mein-rechner-", "runner_test": [],
                                     "runner_vortest": [], "runner_gate": []}}}
    assert json.loads((ziel / NEUTRAL_DATEIEN[2]).read_bytes()) == {
        "_zweck": "Begründete Abweichungen vom Soll dieser Installation", "_schema": 1,
        "rechner": {"mein-rechner": []}, "feste_stellen": []}
    assert json.loads((ziel / NEUTRAL_DATEIEN[3]).read_bytes()) == {"version": 1, "orte": []}
    for p in NEUTRAL_DATEIEN:
        roh = (ziel / p).read_bytes()
        assert b"\r" not in roh and roh.endswith(b"\n")
        assert (quelle / p).read_bytes() == vorher[p]
    aus = capsys.readouterr().out
    assert "ausgelassen: tests/ (1 Dateien), scripts/ks_bau_export.py" in aus
    assert "ersetzt:" in aus and "Hans-Begriffe: 0 Zeilen in 0 Dateien" in aus
    b = neutral_bericht(neutral_welt)
    assert b["neutral"] is True
    assert [(e["pfad"], e["dateien"]) for e in b["ausgelassen"]] == [
        ("tests/", 1), ("scripts/ks_bau_export.py", 1)]
    assert all(e["grund"] for e in b["ausgelassen"])
    bericht_pfad = quelle / "_runtime/ks-bau-export/neutral.json"
    assert bericht_pfad.with_suffix(".dir.json").exists()
    assert bericht_pfad.with_suffix(".git.json").exists()
    assert not (ziel / ".git/ks-bau-export").exists()
    assert b["erwartet"] == b["dateizahl"] == b["liste_dateizahl"] == 7
    assert b["ersetzt"] == {"stellen": 0, "dateien": 0}
    assert b["hans_begriffe"] == []


def test_neutral_git_log_ohne_hans_begriff(neutral_welt):
    # Naechster: test_ein_anfangs_commit_ohne_historie; neu: Commit enthaelt nur neutralen Inhalt.
    p = neutral_welt[0] / "scripts/a.txt"
    p.write_text("Pc-Anna Anna-Beispiel beispiel-projekt annak agent-beta\n", encoding="utf-8")
    git(neutral_welt[0], "add", ".")
    git(neutral_welt[0], "commit", "-m", "Pc-Anna Quelle")
    assert neutral_lauf(neutral_welt) == 0
    log = git(neutral_welt[1], "log", "--all", "-p").casefold()
    for wort in ("pc-anna", "anna-beispiel", "beispiel-projekt", "annak", "agent-beta"):
        assert wort not in log
    assert git(neutral_welt[1], "rev-list", "--all", "--count") == "1"
    assert git(neutral_welt[1], "status", "--porcelain") == ""


def test_neutral_ersetzt_konto_namen(neutral_welt, capsys):
    # Naechster: test_neutral_echte_daten_ohne_hans_begriffe_und_gegenprobe;
    # neu: dienst-anna/zort werden ersetzt, Pzorta bleibt, Suche meldet beide.
    quelle, ziel, _ = neutral_welt
    (quelle / "scripts/a.txt").write_text("dienst-anna ZORT_Amore Pzorta\n", encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Konto-Namen")
    assert neutral_lauf(neutral_welt) == 0
    assert (ziel / "scripts/a.txt").read_text(encoding="utf-8") == "dienst-privat firma_Amore Pzorta\n"
    assert neutral_bericht(neutral_welt)["hans_begriffe"] == []
    assert list(suche("konto dienst-anna hier", neutral=True)) == ["dienst-anna"]
    assert list(suche("ZORT_Amore", neutral=True)) == ["zort"]
    assert list(suche("konto dienst-anna ZORT_Amore", neutral=False)) == []
    assert list(suche("Pzorta", neutral=True)) == []


def test_neutral_echte_daten_ohne_hans_begriffe_und_gegenprobe(welt, capsys):
    # Naechster: test_auszug_nichts_hans_eigenes_und_gegenprobe; neu: echte drei Rechner-Dateien, Grund bleibt unersetzt.
    neutral_vorbereiten(welt, echt=True)
    assert neutral_lauf(welt) == 0
    assert neutral_bericht(welt)["hans_begriffe"] == []
    p = welt[0] / NEUTRAL_DATEIEN[0]
    soll = json.loads(p.read_bytes())
    soll["schichten"]["grund"]["gegenprobe"] = "VERTRAULICHE_ZEILE Pc-Anna NICHT_AUSGEBEN"
    p.write_text(json.dumps(soll), encoding="utf-8")
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "Gegenprobe")
    anderes_ziel = welt[1].parent / "gegenprobe"
    capsys.readouterr()
    assert neutral_lauf(welt, "--ziel", str(anderes_ziel)) == 3
    b = neutral_bericht(welt)
    assert any(t["datei"] == NEUTRAL_DATEIEN[0] and t["begriff"] == "Pc-Anna" for t in b["hans_begriffe"])
    assert "Pc-Anna" in (anderes_ziel / NEUTRAL_DATEIEN[0]).read_text(encoding="utf-8")
    assert "VERTRAULICHE_ZEILE" not in capsys.readouterr().out
    assert "NICHT_AUSGEBEN" not in json.dumps(b)


def test_neutral_echte_daten_bestehen_die_lader(welt):
    # Naechster: test_auszug_grund_gleich_quelle; neu: beide echten Lader nehmen die Exportdaten an.
    from scripts.runner_namen import lade_rechner
    from scripts.ks_abgleich_rechner import pruefe
    neutral_vorbereiten(welt, echt=True)
    assert neutral_lauf(welt) == 0
    assert set(lade_rechner(welt[1] / NEUTRAL_DATEIEN[1])) == {"mein-rechner"}
    assert pruefe(*(welt[1] / p for p in (NEUTRAL_DATEIEN[0], NEUTRAL_DATEIEN[2], NEUTRAL_DATEIEN[1]))) == []


@pytest.mark.parametrize("scanner_fund,benutzerpfad,falsche_zahl,code", [
    (False, False, False, 3), (True, False, False, 1),
    (False, True, False, 1), (False, False, True, 1)])
def test_neutral_exit_drei_nur_bei_hans_begriffen(neutral_welt, monkeypatch, capsys,
                                               scanner_fund, benutzerpfad, falsche_zahl, code):
    # Naechster: test_treffer_fuehrt_zu_exit_befund; neu: Dateinamen und Prioritaet 1 vor 3.
    quelle, ziel, _ = neutral_welt
    (quelle / "scripts/Pc-Anna.txt").write_text("sauber", encoding="utf-8")
    if benutzerpfad:
        # Daten-Dateien nur durchsuchen: der Benutzerpfad bleibt ein bisheriger Befund.
        p = quelle / NEUTRAL_DATEIEN[0]
        daten = json.loads(p.read_bytes())
        daten["schichten"]["grund"]["pfad"] = "C:/" + "Users/annak"
        p.write_text(json.dumps(daten), encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Rest im Namen")
    if scanner_fund:
        monkeypatch.setenv("KS_FAKE_TREFFER", json.dumps([
            {"RuleID": "test", "File": "scripts/a.txt", "StartLine": 1}]))
    assert neutral_lauf(neutral_welt, *(["--erwartet", "99"] if falsche_zahl else [])) == code
    b = neutral_bericht(neutral_welt)
    assert {"datei": "scripts/Pc-Anna.txt", "zeile": 0, "begriff": "Pc-Anna"} in b["hans_begriffe"]
    assert b["exit"] == code and "scripts/Pc-Anna.txt:0 Pc-Anna" in capsys.readouterr().out
    if benutzerpfad:
        assert b["benutzerpfade"] and any(t["begriff"] == "annak" for t in b["hans_begriffe"])
    assert (ziel / "scripts/Pc-Anna.txt").exists()


@pytest.mark.parametrize("fehlt", [*NEUTRAL_DATEIEN, "grund"])
def test_neutral_fehlende_datendatei_exit_2(neutral_welt, fehlt, capsys):
    # Naechster: test_auszug_ohne_soll_oder_grund_ist_fehler; neu: vier Pflichtpfade der Produktliste.
    quelle = neutral_welt[0]
    if fehlt == "grund":
        p = quelle / NEUTRAL_DATEIEN[0]
        daten = json.loads(p.read_bytes())
        del daten["schichten"]["grund"]
        p.write_text(json.dumps(daten), encoding="utf-8")
    else:
        git(quelle, "rm", "--", fehlt)  # Nur Wegwerf-Repo, keine Projektdatei.
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Pflicht fehlt")
    assert neutral_lauf(neutral_welt) == 2
    err = capsys.readouterr().err
    assert "Fehler:" in err and ("schichten.grund" if fehlt == "grund" else fehlt) in err
    assert not (neutral_welt[1] / ".git").exists()


def test_neutral_folgt_dem_commit_nicht_dem_arbeitsordner(neutral_welt):
    # Naechster: test_export_enthaelt_genau_produkt_liste; neu: Ableitung aus Archiv trotz schmutziger Quelle.
    p = neutral_welt[0] / NEUTRAL_DATEIEN[0]
    vorher = json.loads(p.read_bytes())["schichten"]["grund"]
    p.write_text("kein JSON", encoding="utf-8")
    assert neutral_lauf(neutral_welt) == 0
    assert json.loads((neutral_welt[1] / NEUTRAL_DATEIEN[0]).read_bytes())["schichten"]["grund"] == vorher
    assert p.read_text(encoding="utf-8") == "kein JSON"


@pytest.mark.parametrize("relativ", [None, "bericht.json", ".git/bericht.json", ".git/unter/bericht.json"])
def test_neutral_berichte_liegen_nie_im_ziel(neutral_welt, relativ, capsys):
    # Naechster: test_bericht_im_ziel_arbeitsbaum_exit_2; neu: auch .git verboten; Rohberichte neben Gesamtbericht.
    quelle, ziel, _ = neutral_welt
    if relativ is not None:
        assert neutral_lauf(neutral_welt, "--bericht", str(ziel / relativ)) == 2
        assert "Bericht" in capsys.readouterr().err
        assert not ziel.exists()
        return
    extern = quelle / "_runtime/eigener.json"
    assert neutral_lauf(neutral_welt, "--bericht", str(extern)) == 0
    assert extern.exists()
    assert extern.with_suffix(".dir.json").exists() and extern.with_suffix(".git.json").exists()
    assert not (ziel / ".git/ks-bau-export").exists()
    assert git(ziel, "status", "--porcelain") == ""


def test_neutral_fehlalarme_bleiben_unveraendert(neutral_welt, auszug_quelle):
    # Naechster: test_auszug_findet_windows_pfade_mit_rueckstrich; neu: Laufwerksgrenze in beiden Befehlen.
    text = "einordnung:\\s ks-vortest aq:/x av:/00_Beispiele am:/werk\n"
    quelle, ziel, _ = neutral_welt
    assert list(suche(text, neutral=True)) == []
    assert list(suche(r"einordnung:\s ks-vortest Pzorta", neutral=True)) == []
    (quelle / "scripts/a.txt").write_bytes(text.encode())
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Fehlalarme")
    assert neutral_lauf(neutral_welt) == 0
    assert (ziel / "scripts/a.txt").read_bytes() == text.encode()
    assert neutral_bericht(neutral_welt)["ersetzt"] == {"stellen": 0, "dateien": 0}
    befehl = quelle / "scripts/ks_einrichten.ps1"
    befehl.write_text(text, encoding="utf-8")
    assert exporteur.auszug(quelle, ziel.parent / "auszug") == 0
    befehl.write_text(text + "Q" + ":\\x", encoding="utf-8")
    assert exporteur.auszug(quelle, ziel.parent / "auszug_fund") == 1


def test_neutral_tabelle_ersetzt_alle_formen_und_schont_bytes(neutral_welt):
    # Naechster: test_nicht_utf8_datei_wird_gemeldet; neu: Tabelle vollstaendig, Bytes ausser Treffern identisch.
    paare = [("anna-beispiel", "konto_hier_eintragen"), ("annabeispiel42-ops", "konto_hier_eintragen"),
             ("anna-beispiel17-ops", "konto_hier_eintragen"), ("annak", "<nutzer>"),
             ("beispiel-projekt", "dein_projekt"), ("pc-anna", "rechner-a"), ("pc-beta", "rechner-b"),
             ("dienst-anna", "dienst-privat"), ("zort", "firma"),
             ("agent-gamma", "runner-c"), ("gamma", "rechner-c"), ("agent-alpha", "runner-a"),
             ("agent-beta", "runner-b"), ("Q" + ":/00_Beispiele", "x:/<ort>"),
             ("V:/00_Beispiele", "x:/<ort>"), ("Q" + ":/", "x:/<ort>/"),
             ("M:/werk", "x:/<ort>/werk"), ("/q/" + "00_Beispiele", "/x/<ort>"),
             ("/v/" + "00_Beispiele", "/x/<ort>"), ("/m/" + "werk", "/x/<ort>/werk")]
    original, erwartet = [], []
    for wert, ersatz in paare:
        for form in (wert.lower(), wert.upper()):
            for trenner in ("/", "\\", "\\\\", "//", "///", "/" * 6, "\\" * 6):
                original.append("vor " + form.replace("/", trenner) + " nach\r\n")
                # Git-Bash behaelt die Zahl fuehrender Trenner: // ist in Claude absolut.
                if wert.startswith("/"):
                    ersatz_form = "/" * len(trenner) + ersatz.lstrip("/")
                else:
                    ersatz_form = ersatz
                erwartet.append("vor " + ersatz_form + " nach\r\n")
    quelle, ziel, _ = neutral_welt
    roh = b"\xef\xbb\xbf" + "".join(original).encode()
    (quelle / "scripts/a.txt").write_bytes(roh)
    binaer = b"\x00Pc-Anna\r\n"
    unlesbar = b"\xffPc-Anna\r\n"
    (quelle / "scripts/null.bin").write_bytes(binaer)
    (quelle / "scripts/unlesbar.txt").write_bytes(unlesbar)
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Alle Formen")
    assert neutral_lauf(neutral_welt) == 1  # Nicht durchsuchbar ist nie sauber.
    assert (ziel / "scripts/a.txt").read_bytes() == b"\xef\xbb\xbf" + "".join(erwartet).encode()
    assert (quelle / "scripts/a.txt").read_bytes() == roh
    assert (ziel / "scripts/null.bin").read_bytes() == binaer
    assert (ziel / "scripts/unlesbar.txt").read_bytes() == unlesbar
    b = neutral_bericht(neutral_welt)
    assert b["ersetzt"] == {"stellen": len(original), "dateien": 1}
    assert b["binaerdateien"] == 1 and b["nicht_utf8_dateien"] == ["scripts/unlesbar.txt"]
    assert b["hans_begriffe"] == []


def test_neutral_json_mit_benutzerpfad_bleibt_lesbar(neutral_welt):
    # Naechster: test_benutzerpfad_fuehrt_zu_exit_befund; neu: JSON-Escapes nach Ersatz weiterhin lesbar.
    quelle, ziel, _ = neutral_welt
    pfad = "C:" + "\\Users\\annak\\repo"
    (quelle / "scripts/pfad.json").write_text(json.dumps({"pfad": pfad}), encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Benutzerpfad JSON")
    assert neutral_lauf(neutral_welt) == 0
    assert json.loads((ziel / "scripts/pfad.json").read_bytes()) == {"pfad": pfad.replace("annak", "<nutzer>")}
    assert neutral_bericht(neutral_welt)["benutzerpfade"] == []


def test_neutral_git_bash_laufwerk_q(neutral_welt):
    # Naechster: test_neutral_tabelle_ersetzt_alle_formen_und_schont_bytes; neu: beliebiger Q-Pfad und Grenzen.
    quelle, ziel, _ = neutral_welt
    bash = "/" + "/q/"
    text = "Read(" + bash + "config.txt) Read(" + "Q" + ":/config.txt) /q/anderer\n"
    negativ = ("a/q/b a" + bash + "b ./q/b </q> s/a/b/q regex/q /q/\n" +
               r"/q\d+\.png" + " a/q/" + "00_Beispiele")
    (quelle / "scripts/policy.json").write_text(json.dumps({"regeln": text + negativ}), encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Git-Bash-Laufwerk")
    assert list(suche("Read(" + bash + "config.txt)", neutral=True)) == ["/q/"]
    assert list(suche("Read(" + bash + "config.txt)", neutral=False)) == []
    assert list(suche(negativ, neutral=True)) == []
    assert neutral_lauf(neutral_welt) == 0
    daten = json.loads((ziel / "scripts/policy.json").read_bytes())["regeln"]
    # V7: // bezeichnet in Claude einen absoluten Pfad und darf nicht zu / werden.
    assert daten == "Read(//x/<ort>/config.txt) Read(x:/<ort>/config.txt) /x/<ort>/anderer\n" + negativ
    assert neutral_bericht(neutral_welt)["hans_begriffe"] == []


def test_neutral_ersetzen_laesst_escapes_und_json_heil(neutral_welt, monkeypatch, capsys):
    # Naechster: test_neutral_json_mit_benutzerpfad_bleibt_lesbar; neu: Separator vor Escape und Syntax-Rueckschritt.
    quelle, ziel, _ = neutral_welt
    wert = "Q" + ":/\"Zitat\"\n" + "Q" + ":/\t" + "Q" + ":/\r"
    json_pfad = quelle / "scripts/escapes.json"
    py_pfad = quelle / "scripts/escapes.py"
    json_pfad.write_text(json.dumps({"wert": wert}), encoding="utf-8")
    py_pfad.write_text("wert = " + json.dumps(wert) + "\n", encoding="utf-8")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Escapes erhalten")
    assert neutral_lauf(neutral_welt) == 0
    erwartet = wert.replace("Q" + ":/", "x:/<ort>/")
    assert json.loads((ziel / "scripts/escapes.json").read_bytes()) == {"wert": erwartet}
    baum = ast.parse((ziel / "scripts/escapes.py").read_bytes())
    assert ast.literal_eval(baum.body[0].value) == erwartet
    # V4: nur die Ersetz-Daten sabotieren, damit die echte Syntax-Sperre ausgeloest wird.
    pfad = Path(os.environ["KS_ABLAGE_ORDNER"]) / "export_namen.json"
    daten = namen_testdaten()
    daten["ersetzen"] = [["Zitat", '"']]
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    _, ersetzungen = exporteur._namen_laden()
    for name in ("escapes.json", "escapes.py"):
        probe = ziel.parent / name
        probe.mkdir()
        original = (quelle / "scripts" / name).read_bytes()
        (probe / name).write_bytes(original)
        with pytest.raises(ValueError, match=name):
            exporteur._neutral_ersetzen(probe, [name], ersetzungen)
        assert (probe / name).read_bytes() == original
    kaputtes_ziel = ziel.parent / "syntaxfehler"
    assert neutral_lauf(neutral_welt, "--ziel", str(kaputtes_ziel)) == 2
    assert "escapes.json" in capsys.readouterr().err
    assert not (kaputtes_ziel / ".git").exists()


@pytest.mark.parametrize("eigen", [False, True])
def test_neutral_alter_bericht_verschwindet_bei_abbruch(neutral_welt, monkeypatch, eigen):
    # Naechster: test_neutral_berichte_liegen_nie_im_ziel; neu: alte Erfolgsmeldung bei Abbruch vor dem Scanner.
    quelle, ziel, scanner = neutral_welt
    pfad = quelle / ("_runtime/eigener.json" if eigen else "_runtime/ks-bau-export/neutral.json")
    alte = [pfad, pfad.with_suffix(".dir.json"), pfad.with_suffix(".git.json")]
    pfad.parent.mkdir(parents=True, exist_ok=True)
    for p in alte:
        p.write_text("alter Erfolg", encoding="utf-8")
    nachbar = pfad.parent / "bleibt.json"
    nachbar.write_text("unberuehrt", encoding="utf-8")
    args = ["--bericht", str(pfad)] if eigen else []
    assert neutral_lauf(neutral_welt, *args, "--erwartet", "-1") == 2
    assert all(p.read_text(encoding="utf-8") == "alter Erfolg" for p in alte)
    assert neutral_lauf(neutral_welt, *args, "--revision", "fehlt") == 2
    assert all(p.read_text(encoding="utf-8") == "alter Erfolg" for p in alte)
    with pytest.raises(ValueError, match="Stueckgroesse"):
        lauf(neutral_welt, neutral=True, bericht=pfad, stueckgroesse=0)
    assert all(p.read_text(encoding="utf-8") == "alter Erfolg" for p in alte)
    original = exporteur._git

    def archiv_fehler(args, cwd, **kwargs):
        if args[0] == "archive":
            raise ValueError("simulierter Archiv-Abbruch")
        return original(args, cwd, **kwargs)

    monkeypatch.setattr(exporteur, "_git", archiv_fehler)
    assert neutral_lauf(neutral_welt, *args) == 2
    assert not any(p.exists() for p in alte)
    assert nachbar.read_text(encoding="utf-8") == "unberuehrt"
    assert not (ziel / ".git").exists()
    assert scanner.exists()


def test_neutral_raeumliste_ist_leer(neutral_welt):
    # Naechster: test_neutral_ersetzt_datendateien_und_nennt_ausgelassenes; neu: echter konsumierender Leser.
    from scripts.orca_ticket import raeum_liste_lesen
    p = neutral_welt[0] / NEUTRAL_DATEIEN[3]
    vorher = p.read_bytes()
    assert neutral_lauf(neutral_welt) == 0
    assert raeum_liste_lesen(neutral_welt[1] / NEUTRAL_DATEIEN[3]) == []
    assert p.read_bytes() == vorher


def test_benutzerpfad_ausnahme_nur_fuer_zwei_fehlalarme(welt):
    # Naechster: test_markdown_platzhalter_und_eigene_regex_ohne_befund; neu: exakt zwei Namen ausnehmen.
    wurzel = "C:" + "\\Users\\"
    text = "\n".join(wurzel + name for name in ("[^", "…", "[x", "Erika"))
    (welt[0] / "scripts/a.txt").write_text(text, encoding="utf-8")
    git(welt[0], "add", ".")
    git(welt[0], "commit", "-m", "Zwei Ausnahmen")
    assert lauf(welt) == 1
    assert [(t["zeile"], t["pfad"]) for t in bericht(welt)["benutzerpfade"]] == [
        (3, wurzel + "[x"), (4, wurzel + "Erika")]


def test_neutral_git_bash_grenzen_und_fuehrende_striche(neutral_welt, auszug_quelle):
    # Naechster: test_neutral_git_bash_laufwerk_q; neu: alle Laufwerke, Globs und Strichzahl.
    quelle, ziel, _ = neutral_welt
    paare = []
    negative = []
    for rest, ersatz in (("q/config.txt", "x/<ort>/config.txt"),
                         ("q/00_Beispiele/x", "x/<ort>/x"),
                         ("v/00_Beispiele/x", "x/<ort>/x"),
                         ("m/werk/x", "x/<ort>/werk/x")):
        # Beliebige Q-Namen gelten laut Bestand nur mit /, nicht als Regex-Rueckstrich.
        trenner = ("/", "//", "///") if rest == "q/config.txt" else ("/", "//", "///", "\\", "\\\\")
        for striche in trenner:
            paare.append((striche + rest, "/" * len(striche) + ersatz))
        for davor in ("a", ".", "<", "*", "}", ")", "]", "_", "-", "**"):
            negative.extend(davor + striche + rest for striche in ("/", "//"))
    for text in negative:
        assert list(suche(text, neutral=True)) == [], text
    # Auszug bleibt absichtlich Teilwort-Suche wie origin/main, auch bei relativen Formen.
    teilwoerter = ["**/" + p for p in ("m/werk", "v/00_Beispiele", "q/00_Beispiele")]
    for text in teilwoerter:
        assert list(suche(text)), text
    text = "\n".join("Read(" + alt + ")" for alt, _ in paare) + "\n" + "\n".join(negative)
    erwartet = "\n".join("Read(" + neu + ")" for _, neu in paare) + "\n" + "\n".join(negative)
    (quelle / "scripts/a.txt").write_bytes(text.encode())
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Git-Bash-Grenzen")
    assert neutral_lauf(neutral_welt) == 0
    assert (ziel / "scripts/a.txt").read_bytes() == erwartet.encode()
    assert neutral_bericht(neutral_welt)["hans_begriffe"] == []
    for nr, text in enumerate(teilwoerter):
        (quelle / "scripts/ks_einrichten.ps1").write_text(text, encoding="utf-8")
        assert exporteur.auszug(quelle, ziel.parent / ("teilwort_" + str(nr))) == 1


def test_neutral_findet_begriffe_nach_weiteren_escapes(neutral_welt, auszug_quelle):
    # Naechster: test_neutral_fehlalarme_bleiben_unveraendert; neu: Escape vor der Wortgrenze, auch PowerShell.
    quelle, ziel, _ = neutral_welt
    begriffe = ["Q" + ":/x", "V:" + "/00_Beispiele/x", "M:/werk/x",
                "agent-alpha", "agent-beta", "agent-gamma", "ZORT_Amore"]
    ersatz = ["x:/<ort>/x", "x:/<ort>/x", "x:/<ort>/werk/x",
              "runner-a", "runner-b", "runner-c", "firma_Amore"]
    escapes = [zeichen + buchstabe for zeichen in ("\\", "`") for buchstabe in "abfnrtv0"]
    text = "\n".join(" ".join(e + b for b in begriffe) for e in escapes)
    for e in escapes:
        assert list(suche(e + " ".join(e + b for b in begriffe), neutral=True)) == [
            "Q" + ":/", "V:" + "/00_Beispiele", "gamma", "M:/werk",
            "agent-alpha", "agent-beta", "agent-gamma", "zort"], e
    (quelle / "scripts/a.txt").write_bytes(text.encode())
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Weitere Escapes")
    assert neutral_lauf(neutral_welt) == 0
    assert (ziel / "scripts/a.txt").read_bytes() == "\n".join(
        " ".join(e + b for b in ersatz) for e in escapes).encode()
    assert neutral_bericht(neutral_welt)["hans_begriffe"] == []
    for nr, e in enumerate(escapes):
        (quelle / "scripts/ks_einrichten.ps1").write_text(e + begriffe[0], encoding="utf-8")
        assert exporteur.auszug(quelle, ziel.parent / ("escape_" + str(nr))) == 1


def test_neutral_abbruch_warnt_vor_echten_daten(neutral_welt, monkeypatch, capsys):
    # Naechster: test_neutral_alter_bericht_verschwindet_bei_abbruch; neu: Warnung nach Teil-Schreiben.
    quelle, ziel, _ = neutral_welt
    original = exporteur._git
    def kaputt(args, cwd, **kwargs):
        if args[0] == "archive":
            (ziel / "teil.txt").write_text("Pc-Anna", encoding="utf-8")
            raise ValueError("simulierter Teil-Abbruch")
        return original(args, cwd, **kwargs)
    with monkeypatch.context() as m:
        m.setattr(exporteur, "_git", kaputt)
        assert neutral_lauf(neutral_welt) == 2
    err = capsys.readouterr().err
    assert "simulierter Teil-Abbruch" in err
    assert "Ziel ist NICHT neutral, nicht weitergeben" in err
    assert (ziel / "teil.txt").read_text(encoding="utf-8") == "Pc-Anna"
    assert not (quelle / "_runtime/ks-bau-export/neutral.json").exists()
    assert neutral_lauf(neutral_welt, "--ziel", str(ziel.parent / "vorher"), "--revision", "fehlt") == 2
    assert "NICHT neutral" not in capsys.readouterr().err


@pytest.mark.parametrize("befehl", ["neutral", "auszug"])
def test_ohne_liste_brechen_neutral_und_auszug_vor_dem_schreiben_ab(
        neutral_welt, auszug_quelle, namen_liste, befehl, capsys):
    # Naechster: test_neutral_alter_bericht_verschwindet_bei_abbruch;
    # neu: fehlende Liste ist vor jedem Schreiben ein Eingabefehler.
    namen_liste.unlink()
    quelle, ziel, _ = neutral_welt
    pfad = quelle / "_runtime/ks-bau-export/neutral.json"
    pfad.parent.mkdir(parents=True)
    alte = [pfad, pfad.with_suffix(".dir.json"), pfad.with_suffix(".git.json")]
    for p in alte:
        p.write_bytes(b"alter Bericht")
    code = (neutral_lauf(neutral_welt) if befehl == "neutral" else
            exporteur.main(["auszug", "--ziel", str(ziel)]))
    assert code == 2
    assert f"Namensliste fehlt: {namen_liste.resolve()}" in capsys.readouterr().err
    assert not ziel.exists()
    assert all(p.read_bytes() == b"alter Bericht" for p in alte)


@pytest.mark.parametrize("zustand", [
    "fehlt", "lesefehler", "leer", "json", "wurzel", "objekt_leer", "version", "bool_version",
    "schluessel_fehlt", "schluessel_extra", "suchen_typ", "suchen_fehlt",
    "suchen_extra", "immer_leer", "liste_typ", "eintrag_typ", "eintrag_leer",
    "eintrag_leerzeichen", "ersetzen_leer", "ersetzen_typ", "paar_typ",
    "paar_laenge", "muster_typ", "muster_leer", "ersatz_typ", "ersatz_leerzeichen",
    "regex", "regex_overflow", "regex_rekursion", "marke", "leerer_treffer", "utf8",
    "laufwerk_doppelpunkt", "laufwerk_trenner", "laufwerk_zwei",
    "laufwerk_gross", "laufwerk_ziffer",
    "teilwort_rueckstrich", "teilwort_doppelstrich",
    "doppelt_wurzel", "doppelt_suchen", "doppelt_tief",
    "ersatz_gruppe_fehlt", "ersatz_rand", "regex_valueerror",
    *[f"cc_{ort}_{code:02x}" for ort in ("immer", "ganzes_wort", "teilwort", "wortanfang", "muster", "ersatz")
      for code in (*range(32), *range(127, 160))],
    *[f"rand_{key}_{seite}" for key in ("immer", "ganzes_wort", "teilwort", "wortanfang")
      for seite in ("links", "rechts")],
])
def test_namen_leser_bricht_je_zustand_laut_ab(namen_liste, monkeypatch, zustand, tmp_path, capsys):
    # Naechster: test_ohne_liste_brechen_neutral_und_auszug_vor_dem_schreiben_ab;
    # neu: alle Schema-/Lese-Fehler ohne teure Git- oder Scanner-Prozesse.
    daten = namen_testdaten()
    mutationen = {
        "wurzel": lambda: [], "objekt_leer": lambda: {},
        "version": lambda: dict(daten, version=2),
        "bool_version": lambda: dict(daten, version=True),
        "schluessel_fehlt": lambda: {k: v for k, v in daten.items() if k != "version"},
        "schluessel_extra": lambda: dict(daten, PRIVAT_NICHT_MELDEN=1),
        "suchen_typ": lambda: dict(daten, suchen=[]),
        "suchen_fehlt": lambda: dict(daten, suchen={k: v for k, v in daten["suchen"].items() if k != "teilwort"}),
        "suchen_extra": lambda: dict(daten, suchen=dict(daten["suchen"], PRIVAT_NICHT_MELDEN=[])),
        "laufwerk_doppelpunkt": lambda: dict(daten, suchen=dict(daten["suchen"], git_bash_laufwerke=["q:"])),
        "laufwerk_trenner": lambda: dict(daten, suchen=dict(daten["suchen"], git_bash_laufwerke=["/q/"])),
        "laufwerk_zwei": lambda: dict(daten, suchen=dict(daten["suchen"], git_bash_laufwerke=["qq"])),
        "laufwerk_gross": lambda: dict(daten, suchen=dict(daten["suchen"], git_bash_laufwerke=["Q"])),
        "laufwerk_ziffer": lambda: dict(daten, suchen=dict(daten["suchen"], git_bash_laufwerke=["1"])),
        "immer_leer": lambda: dict(daten, suchen=dict(daten["suchen"], immer=[])),
        "liste_typ": lambda: dict(daten, suchen=dict(daten["suchen"], teilwort="PRIVAT_NICHT_MELDEN")),
        "eintrag_typ": lambda: dict(daten, suchen=dict(daten["suchen"], teilwort=[42])),
        "eintrag_leer": lambda: dict(daten, suchen=dict(daten["suchen"], immer=[""])),
        "eintrag_leerzeichen": lambda: dict(daten, suchen=dict(daten["suchen"], wortanfang=[" \t"])),
    }
    regeln = {"ersetzen_leer": [], "ersetzen_typ": {}, "paar_typ": ["PRIVAT_NICHT_MELDEN"],
              "paar_laenge": [["PRIVAT_NICHT_MELDEN"]], "muster_typ": [[42, "ok"]],
              "muster_leer": [["", "ok"]], "ersatz_typ": [["ok", None]],
              "ersatz_leerzeichen": [["ok", " \t"]], "regex": [["PRIVAT_NICHT_MELDEN[", "ok"]],
              "regex_overflow": [["a{99999999999}", "ok"]],
              "regex_rekursion": [["(" * 2000 + "a" + ")" * 2000, "ok"]],
              "marke": [["@PRIVAT_NICHT_MELDEN@", "ok"]], "leerer_treffer": [["a*", "ok"]]}
    for key in ("immer", "ganzes_wort", "teilwort", "wortanfang"):
        for seite in ("links", "rechts"):
            mutationen[f"rand_{key}_{seite}"] = (
                lambda key=key, seite=seite: dict(daten, suchen=dict(daten["suchen"], **{
                    key: [(" PRIVAT_NICHT_MELDEN" if seite == "links" else "PRIVAT_NICHT_MELDEN\t")]})))
    mutationen["teilwort_rueckstrich"] = lambda: dict(
        daten, suchen=dict(daten["suchen"], teilwort=[r"PRIVAT_NICHT_MELDEN\pfad"]))
    mutationen["teilwort_doppelstrich"] = lambda: dict(
        daten, suchen=dict(daten["suchen"], teilwort=["PRIVAT_NICHT_MELDEN//pfad"]))
    regeln.update({
        "ersatz_gruppe_fehlt": [["PRIVAT_NICHT_MELDEN", r"\g<striche>neutral"]],
        "ersatz_rand": [["PRIVAT_NICHT_MELDEN", " neutral "]],
        "regex_valueerror": [["(?a)(?u)PRIVAT_NICHT_MELDEN", "neutral"]],
    })
    if zustand.startswith("cc_"):
        ort, code = zustand.removeprefix("cc_").rsplit("_", 1)
        wert = "PRIVAT_NICHT_MELDEN" + chr(int(code, 16)) + "rest"
        if ort in ("muster", "ersatz"):
            regeln[zustand] = [[wert, "neutral"] if ort == "muster" else ["privat", wert]]
        else:
            mutationen[zustand] = lambda: dict(daten, suchen=dict(daten["suchen"], **{ort: [wert]}))
    if zustand in mutationen:
        daten = mutationen[zustand]()
    elif zustand in regeln:
        daten["ersetzen"] = regeln[zustand]
    namen_liste.write_text(json.dumps(daten), encoding="utf-8")
    if zustand.startswith("doppelt_"):
        # Auch identische Werte sind doppelte Schluessel; nie still letzter gewinnt.
        text = json.dumps(daten)
        if zustand == "doppelt_wurzel":
            text = text.replace('"version": 1', '"version": 1, "version": 1', 1)
        elif zustand == "doppelt_suchen":
            text = text.replace('"teilwort":', '"teilwort": [], "teilwort":', 1)
        else:
            text = text.replace('"ersetzen":', '"ersetzen": [{"PRIVAT_NICHT_MELDEN": 1, '
                                '"PRIVAT_NICHT_MELDEN": 1}], "ersetzen":', 1)
        namen_liste.write_text(text, encoding="utf-8")
    if zustand == "fehlt":
        namen_liste.unlink()
    elif zustand in ("leer", "json", "utf8"):
        namen_liste.write_bytes({"leer": b"", "json": b"{PRIVAT_NICHT_MELDEN", "utf8": b"\xff"}[zustand])
    elif zustand == "lesefehler":
        original = Path.open
        def kaputt(pfad, *args, **kwargs):
            if pfad == namen_liste:
                raise PermissionError("PRIVAT_NICHT_MELDEN")
            return original(pfad, *args, **kwargs)
        monkeypatch.setattr(Path, "open", kaputt)
    with pytest.raises(ValueError) as fehler:
        exporteur._namen_laden()
    meldung = str(fehler.value)
    assert str(namen_liste.resolve()) in meldung
    assert meldung.startswith("Namensliste fehlt:" if zustand == "fehlt" else "Namensliste ungueltig:")
    assert "PRIVAT_NICHT_MELDEN" not in meldung
    assert "Anna" not in meldung and "annak" not in meldung
    if zustand.startswith("doppelt_"):
        assert meldung.endswith(": JSON-Objekt (doppelter Schluessel)")
    if zustand.startswith("cc_") and ort not in ("muster", "ersatz"):
        assert "suchen." + ort in meldung
    if zustand in regeln and zustand not in ("ersetzen_leer", "ersetzen_typ"):
        assert "Zeile 1" in meldung
    # Nur die Git-Wurzelauskunft ersetzen; Leser und CLI-Fehlerbehandlung bleiben echt.
    monkeypatch.setattr(exporteur, "_git", lambda *a, **k: str(tmp_path).encode("utf-8"))
    ziel = tmp_path / "_runtime" / "auszug"
    assert exporteur.main(["auszug", "--ziel", str(ziel)]) == 2
    assert meldung in capsys.readouterr().err
    assert not ziel.exists()


@pytest.mark.parametrize("gruppe", [r"(?P<striche>/+)?", r"(?P<striche>/*)"])
def test_neutral_wahlfreie_striche_bricht_laut_ab(tmp_path, namen_liste, gruppe):
    # Naechster: test_neutral_abbruch_warnt_vor_echten_daten;
    # neu: fehlende/leere Strichgruppe am echten Ersetzer, ohne weiteren Git-Export.
    daten = namen_testdaten()
    daten["ersetzen"] = [[gruppe + "privat", r"\g<striche>neutral"]]
    namen_liste.write_text(json.dumps(daten), encoding="utf-8")
    _, ersetzungen = exporteur._namen_laden()
    pfad = tmp_path / "probe.txt"
    pfad.write_bytes(b"privat")
    with pytest.raises(ValueError) as fehler:
        exporteur._neutral_ersetzen(tmp_path, ["probe.txt"], ersetzungen)
    assert "Ziel ist NICHT neutral" in str(fehler.value)
    assert "privat" not in str(fehler.value)
    assert pfad.read_bytes() == b"privat"


def test_suche_bleibt_unabhaengig_von_der_ersetz_liste(neutral_welt, namen_liste):
    # Naechster: test_neutral_exit_drei_nur_bei_hans_begriffen;
    # neu: nur in der Such-Liste genannter Begriff im Datei-Inhalt bleibt Befund.
    daten = namen_testdaten()
    daten["suchen"]["immer"].append("pc-omega")
    namen_liste.write_text(json.dumps(daten), encoding="utf-8")
    quelle, ziel, _ = neutral_welt
    (quelle / "scripts/a.txt").write_bytes(b"pc-omega\n")
    git(quelle, "add", ".")
    git(quelle, "commit", "-m", "Unabhaengige Suche")
    assert neutral_lauf(neutral_welt) == 3
    assert (ziel / "scripts/a.txt").read_bytes() == b"pc-omega\n"
    assert {"datei": "scripts/a.txt", "zeile": 1, "begriff": "pc-omega"} in neutral_bericht(neutral_welt)["hans_begriffe"]


@pytest.mark.parametrize("kaputt", [False, True])
def test_export_ohne_neutral_braucht_keine_liste(welt, namen_liste, kaputt):
    # Naechster: test_export_ohne_neutral_bleibt_bytegleich;
    # neu: fehlende/kaputte externe Liste darf den normalen Export nicht betreffen.
    if kaputt:
        namen_liste.write_bytes(b"{kaputt")
    else:
        namen_liste.unlink()
    assert lauf(welt) == 0
    assert bericht(welt)["dateizahl"] == 2


def test_git_fehler_exit_2(welt, capsys):
    assert exporteur.main(["export", "--ziel", str(welt[1]), "--scanner", str(welt[2]),
                           "--revision", "fehlt"]) == 2
    assert "git rev-parse fehlgeschlagen" in capsys.readouterr().err
    assert not welt[1].exists()
