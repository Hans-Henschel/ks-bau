"""Mini-Repo-Integration: echter Git-Export, Scanner als Fremdprogramm ersetzt.

Betroffene Stellen: Export -> Sortierung/Git/start_hilfe/Scanner; Settings,
Hooks, Regeln: leer. Vorab-Fehler: ohne Export fehlt exakte Dateimenge;
LF-Regression ist separat auf altem Stand verhaltensbedingt rot belegt.
"""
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
              "ausschluss": [], "einzeln": [{"pfad": "config/ks_bau_sortierung.json",
                                             "seite": "papier", "grund": "Test"}]}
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
    # Naechster Test: test_benutzerpfad_fuehrt_zu_exit_befund; neu: Laufwerk d und Token-Grenzen.
    pfade = ["/d/" + "Users/" + "Erika", "C:/" + "Users/" + "Erika"]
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


def test_git_fehler_exit_2(welt, capsys):
    assert exporteur.main(["export", "--ziel", str(welt[1]), "--scanner", str(welt[2]),
                           "--revision", "fehlt"]) == 2
    assert "git rev-parse fehlgeschlagen" in capsys.readouterr().err
    assert not welt[1].exists()
