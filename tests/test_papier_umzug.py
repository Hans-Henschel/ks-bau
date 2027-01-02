"""E3b: Umzug-Baustein `scripts/papier_umzug.py` in Wegwerf-Git-Repos unter tmp_path.

Kein Netz, kein Modellaufruf. Der docmv-Test braucht die Wegwerf-venv (Umgebungsvariable
KS_DOCMV_PYTHON) und wird ohne sie mit benanntem Grund uebersprungen (einzige erlaubte
Ueberspringung).
"""
import hashlib
import importlib
import os
import subprocess
from pathlib import Path

import pytest

from _ort_hilfe import REPO, frisch
from scripts import papier_umzug as pu
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
VORHABEN = _ort_wurzeln.REL_VORHABEN
BELEGE = _ort_wurzeln.REL_BELEGE
ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

pytestmark = pytest.mark.schwer(warum_nicht_leichter="Lauf faehrt die echte docmv-Anwendung bis 60 s je Fall (echte Wegwerf-venv, echte Git-Repos)", zustaendig="ticket-1397")

BAUPLAN = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
REGEL = "docs/rules/regel.md"
ZIEL_NEU = f"{VORHABEN}/bau-system/1374-papier-ordnung/BAUPLAN_X.md"
ZIEL_ARCHIV = f"{VORHABEN}/{ARCHIV}/BAUPLAN_X.md"


def git(root, *args):
    # Testbau H6: 120 s als grosszuegiger Haenger-Deckel (Vorbild Nachbar-
    # Fake-gh-Tests); Timeout = roter Test, KEINE Frist fuer den produktiven Umzug.
    return subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120).stdout


def schreibe(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


def commit(root, msg="stand"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg)


def sha(root, rel):
    return hashlib.sha256((Path(root) / rel).read_bytes()).hexdigest()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.org")
    git(root, "config", "user.name", "Test")
    git(root, "config", "core.autocrlf", "false")
    schreibe(root, BAUPLAN, "# Plan\n\nSiehe [Regel](../../rules/regel.md#abschnitt) und `docs/rules/regel.md:12`.\n")
    schreibe(root, REGEL,
             f"# Regel\n\n[Plan](../vorhaben/bauplaene/BAUPLAN_X.md#ziel) und `{VORHABEN}/bauplaene/BAUPLAN_X.md:7`.\n"
             f"Fliesstext {VORHABEN}/bauplaene/BAUPLAN_X.md. Ende.\n\n"
             f"```\nls {VORHABEN}/bauplaene/BAUPLAN_X.md\n[x](../vorhaben/bauplaene/BAUPLAN_X.md)\n```\n"
             "[ref]: ../vorhaben/bauplaene/BAUPLAN_X.md\n")
    schreibe(root, "docs/rules/frei.md", "# Frei\n\nKein Verweis.\n")
    schreibe(root, f"{VORHABEN}/{ARCHIV}/alt.md", "[Plan](../bauplaene/BAUPLAN_X.md)\n")
    schreibe(root, "AGENTS.md", f"Regel: `{VORHABEN}/bauplaene/BAUPLAN_X.md`\n")
    commit(root, "anfang")
    return root


def liste(tmp_path, *zeilen, name="liste.tsv"):
    p = tmp_path / name
    p.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return str(p)


def lauf(root, *argv):
    return pu.main([argv[0], "--root", str(root), *argv[1:]])


# --- Siegel (#4766): nur echte Bindungen schuetzen ----------------------------

def _siegel_plan(root, rel, pfade):
    import gate_vorflug as gv

    zeilen = []
    for pfad in pfade:
        datei = Path(pfad.replace("\\", "/"))
        if not datei.is_absolute():
            datei = Path(root) / datei
        # Fehlende/Projekt-Dateien sind absichtliche Eingaben von T6.
        text = datei.read_text(encoding="utf-8") if datei.is_file() else ""
        ziffer = gv._beispiel_ziffer(text)
        zeilen.append(f"**Test:** {pfad} · Prüfziffer {ziffer}\n")
    schreibe(root, rel, "# Plan\n\n### Beispiele zur Abnahme\n\n1. Unberuehrt.\n\n" + "".join(zeilen))


@pytest.mark.parametrize("schalter", ["--eigene-verweise", "--mit-archiv-verweisen"])
def test_siegel_neue_pfade_bei_eigener_umzug_quelle(repo, tmp_path, monkeypatch, capsys, schalter):
    # Fangt anders als T3: die gebundene Datei ist selbst Quelle des Umzugs.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    alt = "tests/test_umziehend.py"
    neu = f"{BELEGE}/siegel/test_umziehend.py"
    schreibe(repo, alt, f'"""Plan: {BAUPLAN}"""\r\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [alt])
    commit(repo)
    vorher = (repo / alt).read_bytes()
    li = liste(tmp_path, f"{alt}\t{neu}", f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "eigener-umzug", "--liste", li, schalter) == 0
    assert not (repo / alt).exists()
    assert (repo / neu).read_bytes() == vorher
    assert git(repo, "diff", "--cached", "--", neu).endswith(
        f'+"""Plan: {BAUPLAN}"""\n')
    assert neu in capsys.readouterr().out


def test_siegel_nicht_umziehender_plan_bindet(repo, tmp_path, monkeypatch, capsys):
    # T3: anders als T1 bindet NICHT der umziehende Plan die betroffene Datei.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    rel = "tests/test_gebunden.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [rel])
    commit(repo)
    vorher = (repo / rel).read_bytes()
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li, "--mit-archiv-verweisen") == 0
    assert (repo / rel).read_bytes() == vorher
    assert rel in capsys.readouterr().out


def test_siegel_archiv_plan_bindet(repo, tmp_path, monkeypatch):
    # T4: der Sammler muss auch nicht mehr lebende Plaene sehen.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    rel = "tests/test_archiv_gebunden.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\n')
    _siegel_plan(repo, f"{ARCHIV}/BAUPLAN_Bindung.md", [rel])
    commit(repo)
    vorher = (repo / rel).read_bytes()
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / rel).read_bytes() == vorher


def test_ungebundene_py_wird_umgebogen_trocken_nennt_siegel(repo, tmp_path, monkeypatch, capsys):
    # T5: kein Pauschal-Ausschluss von Python; Zaun/HTML sind keine Bindungen.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    import gate_vorflug as gv

    fest, frei = "tests/test_fest.py", "tests/test_frei.py"
    for rel in (fest, frei):
        schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [fest])
    ziffer = gv._beispiel_ziffer((repo / frei).read_text(encoding="utf-8"))
    with (repo / "docs/BAUPLAN_Bindung.md").open("a", encoding="utf-8") as f:
        f.write(f"\n```\n**Test:** {frei} · Prüfziffer {ziffer}\n```\n"
                f"<!--\n**Test:** {frei} · Prüfziffer {ziffer}\n-->\n")
    commit(repo)
    vorher = (repo / fest).read_bytes()
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li, "--trocken") == 0
    out = capsys.readouterr().out
    assert f"Siegel: 1 versiegelte Testdatei(en) unberührt (Prüfziffer-gebunden): {fest}" in out
    assert git(repo, "status", "--porcelain") == ""
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / fest).read_bytes() == vorher
    assert (repo / frei).read_text(encoding="utf-8") == f'"""Plan: {ZIEL_ARCHIV}"""\n'


def test_siegel_projektform_und_fehlende_datei_werfen_nichts(repo, monkeypatch):
    # T6: Projekt-Form ist KEIN relativer Schutzpfad in diesem Repo.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", ["proj:tests/x.py", "tests/fehlt.py", "tests/untracked.py"])
    schreibe(repo, "tests/untracked.py", "# nicht verfolgt\n")
    git(repo, "add", "docs/BAUPLAN_Bindung.md")
    git(repo, "commit", "-qm", "Bindungen")
    assert pu.gebundene_testdateien(repo) == set()


def test_siegel_absoluter_pfad_unter_root_und_ausserhalb(repo, tmp_path, monkeypatch):
    # T6b: absolut innen schuetzt; absolut aussen darf keinen Schutzpfad liefern.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    rel = "tests/test_absolut.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\n')
    aussen = tmp_path / "aussen.py"
    aussen.write_text("# aussen\n", encoding="utf-8")
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [str(repo / rel), str(aussen)])
    commit(repo)
    assert pu.gebundene_testdateien(repo) == {rel}
    vorher = (repo / rel).read_bytes()
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / rel).read_bytes() == vorher


def test_siegel_docmv_attrappe_stellt_datei_zurueck(repo, tmp_path, monkeypatch, capsys):
    # T6c / V4: nur docmv ist Attrappe; Umzug, Umbieger und Git-Index bleiben echt.
    import sys

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    # Die Attrappe prueft Byte-Schutz, nicht docmvs Markdown-Link-Umbieger.
    schreibe(repo, BAUPLAN, "# Plan ohne Links\n")
    schreibe(repo, REGEL, "# Regel ohne Links\n")
    rel = "tests/test_docmv_gebunden.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\r\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [rel])
    commit(repo)
    vorher = (repo / rel).read_bytes()
    fake = tmp_path / "fake" / "docmv"
    fake.mkdir(parents=True)
    (fake / "__init__.py").write_text("", encoding="utf-8")
    (fake / "__main__.py").write_text(
        "import subprocess, sys\nfrom pathlib import Path\n"
        "def git(*args):\n"
        "    subprocess.run(['git', *args], check=True, stdin=subprocess.DEVNULL, timeout=120)\n"
        "git('mv', *sys.argv[-2:])\n"
        f"p = Path({rel!r})\np.write_bytes(b'# docmv hat geaendert\\n')\n"
        f"git('add', '--', {rel!r})\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(fake.parent))
    monkeypatch.setattr(pu, "_docmv_pruefen", lambda exe: None)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", sys.executable) == 0
    assert (repo / rel).read_bytes() == vorher
    assert git(repo, "diff", "--cached", "--", rel) == ""
    assert f"Siegel: {rel} von docmv verändert, zurückgesetzt" in capsys.readouterr().out


def test_siegel_docmv_attrappe_stellt_index_her(repo, tmp_path, monkeypatch, capsys):
    # V4: Fremd-CLI als Attrappe, echter Umzug und Index; nur der Index bleibt veraendert.
    import sys

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    schreibe(repo, BAUPLAN, "# Plan ohne Links\n")
    schreibe(repo, REGEL, "# Regel ohne Links\n")
    rel = "tests/test_index_gebunden.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\r\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [rel])
    commit(repo)
    vorher = (repo / rel).read_bytes()
    index_vorher = git(repo, "rev-parse", f":{rel}").strip()
    umbiegen = pu.umbiegen_lauf

    def nach_docmv(*args, **kwargs):
        # Vor dem allgemeinen git add pruefen: dessen Nebenwirkung verdeckt sonst den Fehler.
        if kwargs.get("links") is False:
            assert (repo / rel).read_bytes() == vorher
            assert git(repo, "rev-parse", f":{rel}").strip() == index_vorher
        return umbiegen(*args, **kwargs)

    monkeypatch.setattr(pu, "umbiegen_lauf", nach_docmv)
    fake = tmp_path / "fake_index" / "docmv"
    fake.mkdir(parents=True)
    (fake / "__init__.py").write_text("", encoding="utf-8")
    (fake / "__main__.py").write_text(
        "import subprocess, sys\nfrom pathlib import Path\n"
        "def git(*args):\n"
        "    subprocess.run(['git', *args], check=True, stdin=subprocess.DEVNULL, timeout=120)\n"
        "git('mv', *sys.argv[-2:])\n"
        f"p = Path({rel!r})\nvorher = p.read_bytes()\n"
        "p.write_bytes(b'# nur im Index veraendert\\n')\n"
        f"git('add', '--', {rel!r})\n"
        "p.write_bytes(vorher)\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(fake.parent))
    monkeypatch.setattr(pu, "_docmv_pruefen", lambda exe: None)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", sys.executable) == 0
    assert (repo / rel).read_bytes() == vorher
    assert git(repo, "rev-parse", f":{rel}").strip() == index_vorher
    assert git(repo, "diff", "--cached", "--", rel) == ""
    assert f"Siegel: {rel} von docmv verändert, zurückgesetzt" in capsys.readouterr().out


def _docmv_verschiebe_attrappe(tmp_path, monkeypatch, nach_umzug=""):
    import sys

    fake = tmp_path / "fake_verschiebe" / "docmv"
    fake.mkdir(parents=True)
    (fake / "__init__.py").write_text("", encoding="utf-8")
    (fake / "__main__.py").write_text(
        "import subprocess, sys\nfrom pathlib import Path\n"
        "subprocess.run(['git', 'mv', *sys.argv[-2:]], check=True,\n"
        "               stdin=subprocess.DEVNULL, timeout=120)\n" + nach_umzug,
        encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(fake.parent))
    monkeypatch.setattr(pu, "_docmv_pruefen", lambda exe: None)
    return sys.executable


def test_siegel_docmv_quelle_gebunden_ziel_wird_nachgefuehrt(repo, tmp_path, monkeypatch):
    # Fangt anders als eigener-umzug: die docmv-Sicherung darf die Quelle nicht wiederbeleben.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    # docmv verschiebt nur Markdown; auch eine .md-Datei kann per **Test:** gebunden sein.
    alt, neu = "docs/referenz/test_umziehend.md", f"{BELEGE}/siegel/test_umziehend.md"
    schreibe(repo, BAUPLAN, "# Plan ohne Links\n")
    schreibe(repo, REGEL, "# Regel ohne Links\n")
    schreibe(repo, alt, f'"""Quelle: {alt}"""\r\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [alt])
    commit(repo)
    vorher = (repo / alt).read_bytes()
    exe = _docmv_verschiebe_attrappe(
        tmp_path, monkeypatch,
        "Path(sys.argv[-1]).write_bytes(b'# docmv veraendert am Ziel\\n')\n")
    umbiegen = pu.umbiegen_lauf

    def nach_docmv(*args, **kwargs):
        if kwargs.get("links") is False:
            assert not (repo / alt).exists(), "Sicherung hat die alte Quelle wieder angelegt"
            assert (repo / neu).read_bytes() == vorher
            assert neu in kwargs["siegel"]
        return umbiegen(*args, **kwargs)

    monkeypatch.setattr(pu, "umbiegen_lauf", nach_docmv)
    li = liste(tmp_path, f"{alt}\t{neu}")
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", exe) == 0
    assert not (repo / alt).exists()
    assert (repo / neu).read_bytes() == vorher
    assert git(repo, "rev-parse", f":{neu}").strip() == git(repo, "rev-parse", f"HEAD:{alt}").strip()


def test_siegel_docmv_index_vergleich_autocrlf_keine_fehlmeldung(repo, tmp_path, monkeypatch, capsys):
    # Anders als T6c sind LF-Index und CRLF-Arbeitsdatei absichtlich verschieden, aber unveraendert.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    git(repo, "config", "core.autocrlf", "true")
    schreibe(repo, BAUPLAN, "# Plan ohne Links\n")
    schreibe(repo, REGEL, "# Regel ohne Links\n")
    rel = "tests/test_crlf_gebunden.py"
    schreibe(repo, rel, f'"""Plan: {BAUPLAN}"""\r\n')
    _siegel_plan(repo, "docs/BAUPLAN_Bindung.md", [rel])
    commit(repo)
    vorher = (repo / rel).read_bytes()
    blob_vorher = git(repo, "rev-parse", f":{rel}").strip()
    assert b"\r\n" in vorher
    assert git(repo, "ls-files", "--eol", "--", rel).startswith("i/lf    w/crlf")
    exe = _docmv_verschiebe_attrappe(tmp_path, monkeypatch)
    echt_git = pu._git
    adds = []

    def git_beobachten(root, *args, **kwargs):
        if args[0] == "add" and rel in args:
            adds.append(args)
        return echt_git(root, *args, **kwargs)

    monkeypatch.setattr(pu, "_git", git_beobachten)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", exe) == 0
    assert (repo / rel).read_bytes() == vorher
    assert git(repo, "rev-parse", f":{rel}").strip() == blob_vorher
    assert "von docmv verändert, zurückgesetzt" not in capsys.readouterr().out
    assert adds == [], "Unveraenderter Index darf kein git add fuer die Siegel-Datei ausloesen"


# --- liste-pruefen -----------------------------------------------------------

def test_liste_sauber(repo, tmp_path, capsys):
    li = liste(tmp_path, "# Kommentar", "", f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "liste-pruefen", "--liste", li) == 0
    assert "1 Zeile(n) sauber" in capsys.readouterr().out


def test_liste_alle_befunde_auf_einmal(repo, tmp_path, capsys):
    li = liste(tmp_path,
               f"{BAUPLAN}\t{ZIEL_NEU}",                       # ok
               f"{BAUPLAN}\t{ZIEL_NEU}",                       # Doppel Quelle + Ziel
               "docs/gibts/nicht.md\t" + ZIEL_NEU.replace("X", "Y"),  # Quelle fehlt
               f"{REGEL}\t{VORHABEN}/bauplaene/BAUPLAN_NEU.md",    # Tiefe falsch
               f"docs/rules\t{VORHABEN}/bau-system/1/Z.md",          # Ordner als Quelle
               f"docs/rules/frei.md\t{VORHABEN}/{ARCHIV}/alt.md",    # Ziel belegt
               "kaputt-ohne-tab",                                      # Form
               f"{BAUPLAN}\t../ausserhalb.md")                         # unsauberer Pfad
    assert lauf(repo, "liste-pruefen", "--liste", li) == 2
    out = capsys.readouterr().out
    for teil in ("Quelle doppelt", "Ziel doppelt", "existiert nicht", "keinem erlaubten Ziel-Ort",
                 "ist ein Ordner", "Ziel ist nicht frei", "erwartet `quelle<TAB>ziel`", "sauberer repo-relativer Pfad"):
        assert teil in out, teil


def test_liste_archiv_ziel_und_modus(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "liste-pruefen", "--liste", li) == 0
    zeilen, _ = pu.liste_lesen(li)
    assert pu.liste_pruefen(repo, zeilen, "archivieren") == []
    assert pu.liste_pruefen(repo, zeilen, "umziehen") == []   # _archive ist auch ein Ziel-Ort
    zeilen2, _ = pu.liste_lesen(liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}", name="b.tsv"))
    assert any(f"nicht unter `{ARCHIV}/`" in b for b in pu.liste_pruefen(repo, zeilen2, "archivieren"))


def test_liste_kettenumzug_gemeldet(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}", f"{ZIEL_NEU}\t{VORHABEN}/bau-system/1374-x/BAUPLAN_X.md")
    assert lauf(repo, "liste-pruefen", "--liste", li) == 2
    assert "Kettenumzug" in capsys.readouterr().out


# --- archivieren -------------------------------------------------------------

def test_archivieren_bytegleich_und_verweise_umgebogen(repo, tmp_path, capsys):
    vorher = sha(repo, BAUPLAN)
    archiv_alt = sha(repo, f"{VORHABEN}/{ARCHIV}/alt.md")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert not (repo / BAUPLAN).exists()
    assert sha(repo, ZIEL_ARCHIV) == vorher                          # A6a / Beispiel 6
    assert sha(repo, f"{VORHABEN}/{ARCHIV}/alt.md") == archiv_alt  # Archiv unberuehrt
    regel = (repo / REGEL).read_text(encoding="utf-8")
    assert f"[Plan](../vorhaben/{ARCHIV}/BAUPLAN_X.md#ziel)" in regel   # Link, Anker bleibt
    assert f"`{VORHABEN}/{ARCHIV}/BAUPLAN_X.md:7`" in regel          # datei:zeile
    assert f"Fliesstext {VORHABEN}/{ARCHIV}/BAUPLAN_X.md. Ende." in regel
    assert f"[ref]: ../vorhaben/{ARCHIV}/BAUPLAN_X.md" in regel          # Referenz-Definition
    assert "[x](../vorhaben/bauplaene/BAUPLAN_X.md)" in regel           # Zaun bleibt Zaun
    assert f"ls {VORHABEN}/bauplaene/BAUPLAN_X.md" in regel           # Zaun: undurchsichtig, bleibt
    assert (repo / "AGENTS.md").read_text(encoding="utf-8") == f"Regel: `{VORHABEN}/{ARCHIV}/BAUPLAN_X.md`\n"
    assert (repo / "docs/rules/frei.md").read_text(encoding="utf-8") == "# Frei\n\nKein Verweis.\n"


def test_archivieren_trocken_aendert_nichts(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li, "--trocken") == 0
    assert (repo / BAUPLAN).exists() and not (repo / ZIEL_ARCHIV).exists()
    assert git(repo, "status", "--porcelain").strip() == ""
    assert "eingehende Verweise: 5" in capsys.readouterr().out


def test_archiv_schalter_biegt_archiv_und_eigene_relative_links_um(repo, tmp_path):
    quelle = f"{VORHABEN}/bau-system/1374-papier-ordnung/BAUPLAN_TIEF.md"
    ziel = f"{VORHABEN}/{ARCHIV}/BAUPLAN_TIEF.md"
    schreibe(repo, quelle, "# Tief\n\n[Regel](../../../rules/regel.md#abschnitt)\n"
             "[X](../../bauplaene/BAUPLAN_X.md)\n[selbst](BAUPLAN_TIEF.md#ziel)\n"
             "\n[r]: ../../../rules/regel.md\n\n[r]\n")
    commit(repo, "tief")
    assert pu.tote_links(repo, mit_archiv=True) == []
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}", f"{quelle}\t{ziel}")
    assert lauf(repo, "archivieren", "--liste", li, "--mit-archiv-verweisen") == 0
    assert (repo / f"{VORHABEN}/{ARCHIV}/alt.md").read_text(encoding="utf-8") == "[Plan](BAUPLAN_X.md)\n"
    assert (repo / ziel).read_text(encoding="utf-8") == (
        "# Tief\n\n[Regel](../../rules/regel.md#abschnitt)\n"
        "[X](BAUPLAN_X.md)\n[selbst](BAUPLAN_TIEF.md#ziel)\n"
        "\n[r]: ../../rules/regel.md\n\n[r]\n")
    assert pu.tote_links(repo, mit_archiv=True) == []


def test_archiv_schalter_probelauf_ist_schreibfrei(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    vorher = {rel: (repo / rel).read_bytes() for rel in pu._tracked(repo)}
    assert lauf(repo, "archivieren", "--liste", li, "--mit-archiv-verweisen", "--trocken") == 0
    assert f"{VORHABEN}/{ARCHIV}/alt.md" in capsys.readouterr().out
    assert git(repo, "status", "--porcelain") == ""
    assert vorher == {rel: (repo / rel).read_bytes() for rel in pu._tracked(repo)}


def test_archiv_schalter_prueft_unveraenderten_archiv_link(repo, tmp_path, capsys):
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/alt.md", "[Plan]( ../bauplaene/BAUPLAN_X.md )\n")
    commit(repo, "nicht umbiegbare Stelle")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li, "--mit-archiv-verweisen") == 2
    assert f"neu toter Link: {VORHABEN}/{ARCHIV}/alt.md:1" in capsys.readouterr().out


def test_landen_papiere_probelauf_nutzt_stdin_statt_tempdatei(repo, monkeypatch, capsys):
    """A4: echter Vorschau-Kindprozess; keine kurzlebige Listen-Datei erlaubt."""
    from scripts import ticket_sitzung as ts
    import pfadliste

    def verboten(*args, **kwargs):
        pytest.fail("Probelauf darf keine temporaere Liste schreiben")

    monkeypatch.setattr(pfadliste, "temp_liste", verboten)
    vorher = {rel: (repo / rel).read_bytes() for rel in pu._tracked(repo)}
    assert ts._papiere_aufruf(repo, {BAUPLAN: ZIEL_ARCHIV}, trocken=True) is None
    ausgabe = capsys.readouterr().out
    assert "eingehende Verweise:" in ausgabe
    assert f"{VORHABEN}/{ARCHIV}/alt.md" in ausgabe
    assert git(repo, "status", "--porcelain") == ""
    assert vorher == {rel: (repo / rel).read_bytes() for rel in pu._tracked(repo)}


def test_tote_links_schalter_schliesst_archiv_ein(repo, capsys):
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/tot.md", "[Fehlt](FEHLT.md)\n")
    commit(repo, "alter toter Archiv-Link")
    assert pu.tote_links(repo) == []
    assert pu.tote_links(repo, mit_archiv=True) == [
        (f"{VORHABEN}/{ARCHIV}/tot.md", 1, "FEHLT.md", f"{VORHABEN}/{ARCHIV}/FEHLT.md")]
    assert lauf(repo, "tote-links", "--mit-archiv") == 0
    assert "tot.md:1 -> FEHLT.md" in capsys.readouterr().out


def test_archiv_schalter_fremde_alte_tote_links_blockieren_nicht(repo, tmp_path):
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/tot.md", "[Fehlt](FEHLT.md)\n")
    commit(repo, "alter Befund")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li, "--mit-archiv-verweisen") == 0
    assert len(pu.tote_links(repo, mit_archiv=True)) == 1


def test_archivieren_lehnt_falsche_liste_ab(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    assert (repo / BAUPLAN).exists()


def test_archivieren_biegt_auch_plan_papiere_um(repo, tmp_path, capsys):
    schreibe(repo, "plan/bauplaene/P.md", f"[A](../../{VORHABEN}/bauplaene/BAUPLAN_X.md)\n")
    schreibe(repo, "_runtime/log.md", f"`{VORHABEN}/bauplaene/BAUPLAN_X.md`\n")   # Laufzeit: bleibt
    commit(repo, "plan")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "plan/bauplaene/P.md").read_text(encoding="utf-8") == \
        f"[A](../../{VORHABEN}/{ARCHIV}/BAUPLAN_X.md)\n"
    assert (repo / "_runtime/log.md").read_text(encoding="utf-8") == f"`{VORHABEN}/bauplaene/BAUPLAN_X.md`\n"


def test_linktext_ist_tabu_beim_archivieren(repo, tmp_path, capsys):
    schreibe(repo, "docs/rules/lt.md",
             f"[`{VORHABEN}/bauplaene/BAUPLAN_X.md`](frei.md) und `{VORHABEN}/bauplaene/BAUPLAN_X.md`\n"
             f"[{VORHABEN}/bauplaene/BAUPLAN_X.md](../vorhaben/bauplaene/BAUPLAN_X.md)\n")
    commit(repo, "lt")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    text = (repo / "docs/rules/lt.md").read_text(encoding="utf-8")
    assert text == (f"[`{VORHABEN}/bauplaene/BAUPLAN_X.md`](frei.md) und `{VORHABEN}/{ARCHIV}/BAUPLAN_X.md`\n"
                    f"[{VORHABEN}/bauplaene/BAUPLAN_X.md](../vorhaben/{ARCHIV}/BAUPLAN_X.md)\n")


def test_liste_akzeptiert_alle_ziel_orte(repo, tmp_path, capsys):
    schreibe(repo, f"{VORHABEN}/referenz/REFERENZ_X.md", "# Ref\n")
    schreibe(repo, f"{VORHABEN}/memos/MEMO_B.md", "# B\n")
    schreibe(repo, f"{VORHABEN}/memos/MEMO_C.md", "# C\n")
    commit(repo, "ref")
    li = liste(tmp_path,
               f"{VORHABEN}/referenz/REFERENZ_X.md\tdocs/referenz/REFERENZ_X.md",
               f"{VORHABEN}/memos/MEMO_B.md\t{BELEGE}/messreihe-1/MEMO_B.md",
               f"{VORHABEN}/memos/MEMO_C.md\t{ARCHIV}/vorhaben/MEMO_C.md")
    assert lauf(repo, "liste-pruefen", "--liste", li) == 0
    zeilen, _ = pu.liste_lesen(li)
    assert pu.liste_pruefen(repo, zeilen, "umziehen") == []
    schlecht = liste(tmp_path, f"{VORHABEN}/memos/MEMO_B.md\tdocs/referenz/tief/MEMO_B.md",
                     f"{VORHABEN}/memos/MEMO_C.md\t{BELEGE}/MEMO_C.md", name="s.tsv")
    assert lauf(repo, "liste-pruefen", "--liste", schlecht) == 2
    assert capsys.readouterr().out.count("keinem erlaubten Ziel-Ort") == 2


def test_referenz_und_shortcut_linktext_geschuetzt(repo, tmp_path, capsys):
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    # [P][r] = Referenz-Link, [P] = Shortcut-Link (Definition `[P]: frei.md` vorhanden)
    text = f"Siehe [{P}][r] und [{P}] dazu\n\n[r]: frei.md\n[{P}]: frei.md\n"
    schreibe(repo, "docs/rules/r.md", text)
    commit(repo, "r")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/r.md").read_text(encoding="utf-8") == text


def test_undefinierte_klammer_ist_gewoehnlicher_text(repo, tmp_path, capsys):
    # CommonMark: `[text]` ohne Definition ist KEIN Link, die Pfad-Nennung darin wird wie Text umgebogen
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    schreibe(repo, "docs/rules/u.md", f"Siehe [{P}] dazu\n")
    commit(repo, "u")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/u.md").read_text(encoding="utf-8") == f"Siehe [{VORHABEN}/{ARCHIV}/BAUPLAN_X.md] dazu\n"


def test_archivieren_nicht_pruefbare_datei_bricht_vor_aenderung_ab(repo, tmp_path, capsys):
    (repo / "docs/rules/blob.dat").write_bytes(b"\xff\xfe BAUPLAN_X.md \xff")
    (repo / "docs/rules/bild.bin").write_bytes(b"\xff\xfe nichts \xff")
    commit(repo, "bin")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    err = capsys.readouterr().err
    assert "blob.dat" in err and "bild.bin" not in err
    assert (repo / BAUPLAN).exists() and not (repo / ZIEL_ARCHIV).exists()
    assert git(repo, "status", "--porcelain").strip() == ""


def test_archivieren_verlangt_sauberen_stand(repo, tmp_path, capsys):
    schreibe(repo, "AGENTS.md", f"Fremde Aenderung `{VORHABEN}/bauplaene/BAUPLAN_X.md`\n")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    assert "nicht sauber" in capsys.readouterr().err
    assert (repo / BAUPLAN).exists()
    assert git(repo, "diff", "--cached", "--name-only").strip() == ""


def test_umziehen_abbruch_mitten_im_lauf_nennt_fertige_schritte(repo, tmp_path, capsys, monkeypatch):
    # Attrappe statt docmv (Python-Paket `docmv` im PYTHONPATH): Schritt 1 = git mv, Zeile mit FAIL = Exit 2.
    fake = tmp_path / "fake" / "docmv"
    fake.mkdir(parents=True)
    (fake / "__init__.py").write_text("", encoding="utf-8")
    (fake / "__main__.py").write_text(
        "import subprocess, sys\n"
        "src, dst = sys.argv[-2], sys.argv[-1]\n"
        "if 'FAIL' in src:\n    print('REVIEW Zeile 1'); sys.exit(2)\n"
        "subprocess.run(['git', 'mv', src, dst], check=True)\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(fake.parent))
    monkeypatch.setattr(pu, "_docmv_pruefen", lambda exe: None)
    schreibe(repo, f"{VORHABEN}/memos/MEMO_FAIL.md", "# Memo\n")
    commit(repo)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}",
               f"{VORHABEN}/memos/MEMO_FAIL.md\t{VORHABEN}/bau-system/1374-papier-ordnung/MEMO_FAIL.md")
    import sys as _sys
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", _sys.executable, "--commit-je-schritt") == 2
    err = capsys.readouterr().err
    kurz = git(repo, "rev-parse", "--short", "HEAD").strip()
    assert "BEREITS AUSGEFUEHRT" in err and f"(Commit {kurz})" in err and BAUPLAN in err
    assert "REVIEW Zeile 1" in err
    assert (repo / ZIEL_NEU).exists() and (repo / f"{VORHABEN}/memos/MEMO_FAIL.md").exists()


def test_verschachtelter_linktext_geschuetzt(repo, tmp_path, capsys):
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    schreibe(repo, "docs/rules/v.md", f"[Label [x] {P}](frei.md) und `{P}`\n")
    commit(repo, "v")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/v.md").read_text(encoding="utf-8") == (
        f"[Label [x] {P}](frei.md) und `{VORHABEN}/{ARCHIV}/BAUPLAN_X.md`\n")


def test_vier_backtick_zaun_commonmark(repo, tmp_path, capsys):
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    text = f"````\n```\nls {P}\n```\n````\nProsa {P} Ende\n"
    schreibe(repo, "docs/rules/z4.md", text)
    commit(repo, "z4")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/z4.md").read_text(encoding="utf-8") == text.replace(
        f"Prosa {P}", f"Prosa {VORHABEN}/{ARCHIV}/BAUPLAN_X.md")           # Zaun unveraendert, Prosa umgebogen


def test_gesperrte_zeilen_commonmark():
    g = pu.gesperrte_zeilen
    assert g("~~~\n```\nx\n~~~\ny\n") == {0, 1, 2, 3}
    assert g("```\n~~~\nx\n```\ny\n") == {0, 1, 2, 3}
    assert g("```\n````\nx\n") == {0, 1}                       # laengerer Zaun schliesst
    assert g("````\n```\nx\n````\ny\n") == {0, 1, 2, 3}
    assert g("   ```\nx\n   ```\ny\n") == {0, 1, 2}
    assert g("para\n\n    eingerueckter code\n") == {2}        # code_block
    assert g("> ```\n> ls docs/a.md\n> ```\n") == {0, 1, 2}     # Zaun im Zitat
    assert g("- punkt\n\n      ```\n      ls docs/a.md\n      ```\n") != set()   # eingerueckt (Code-Block)
    assert g("- punkt\n\n  ```\n  ls docs/a.md\n  ```\n") == {2, 3, 4}            # Zaun in Liste


def test_l6_gegenproben_codespan_mit_klammer_und_zitat_zaun(repo, tmp_path, capsys):
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    text = (f"[a `]` {P}](target.md)\n\n> ```\n> ls {P}\n> ```\n\n- punkt\n\n      ```\n"
            f"      ls {P}\n      ```\n")
    schreibe(repo, "docs/rules/l6.md", text)
    commit(repo, "l6")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/l6.md").read_text(encoding="utf-8") == text         # nichts umgebogen


def test_zaun_in_eingerueckter_liste_unveraendert(repo, tmp_path, capsys):
    P = f"{VORHABEN}/bauplaene/BAUPLAN_X.md"
    text = f"1. Schritt\n\n   ```sh\n   ls {P}\n   ```\n\n   Prosa {P} Ende\n"
    schreibe(repo, "docs/rules/liste.md", text)
    commit(repo, "liste")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert (repo / "docs/rules/liste.md").read_text(encoding="utf-8") == text.replace(
        f"Prosa {P}", f"Prosa {VORHABEN}/{ARCHIV}/BAUPLAN_X.md")




# --- A5: tote Links zaehlen --------------------------------------------------

def test_tote_links_zaehlt_nur_echte_tote(repo, capsys):
    schreibe(repo, "docs/rules/bild.png", "x")
    schreibe(repo, "docs/rules/l.md",
             "[web](https://example.org/a.md) [mail](mailto:a@b.de) [anker](#oben) [abs](/etc/x.md)\n"
             "![bild](bild.png) [ok](frei.md#abschnitt) [ok2](frei.md?x=1) [ok3](<frei.md>)\n"
             "[tot](gibts-nicht.md#a) ![tot-bild](weg.png)\n\n"
             "[ref]: noch-weg.md\n"
             "```\n[im-zaun](zaun-tot.md)\n```\n")
    commit(repo, "links")
    tot = pu.tote_links(repo)
    assert sorted((d, z, ziel) for d, z, ziel, _ in tot) == [
        ("docs/rules/l.md", 3, "gibts-nicht.md#a"), ("docs/rules/l.md", 3, "weg.png"),
        ("docs/rules/l.md", 5, "noch-weg.md")]
    assert lauf(repo, "tote-links") == 0
    out = capsys.readouterr().out
    assert "3 tote(r) Link(s)" in out and "docs/rules/l.md:3 -> gibts-nicht.md#a" in out


def test_tote_links_ohne_archiv(repo):
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/tot.md", "[x](gibts-nicht.md)\n")
    commit(repo, "archiv")
    assert pu.tote_links(repo) == []


def test_archivieren_zug_der_link_bricht_gibt_befund_mit_stelle(repo, tmp_path, capsys, monkeypatch):
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    monkeypatch.setattr(pu, "umbiegen_lauf", lambda *a, **k: {})   # Umbieger faellt aus -> Links brechen
    assert lauf(repo, "archivieren", "--liste", li) == 2
    out = capsys.readouterr().out
    assert "neu toter Link: docs/rules/regel.md:3 -> ../vorhaben/bauplaene/BAUPLAN_X.md#ziel" in out
    assert "A5 rot" in out


def test_archivieren_korrekter_zug_keine_zunahme(repo, tmp_path, capsys):
    schreibe(repo, "docs/rules/alt-tot.md", "[x](schon-immer-tot.md)\n")   # vorher schon tot: zaehlt nicht neu
    commit(repo, "alt-tot")
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 0
    assert "Tote Links 1 -> 1" in capsys.readouterr().out
    assert [d for d, *_ in pu.tote_links(repo)] == ["docs/rules/alt-tot.md"]


def test_neu_tote_links_verschobene_datei_gilt_als_dieselbe():
    vorher = [("docs/a.md", 3, "../x.md", "x.md")]
    nachher = [("docs/neu/a.md", 3, "../x.md", "docs/x.md")]
    assert pu.neu_tote_links(vorher, nachher, {"docs/a.md": "docs/neu/a.md"}) == []
    assert pu.neu_tote_links(vorher, nachher) == nachher


def test_tote_links_unlesbare_md_datei_laut(repo):
    (repo / "docs/rules/frei.md").write_bytes(b"\xff\xfe[x](a.md)")
    with pytest.raises(pu.Abbruch, match="nicht lesbar"):
        pu.tote_links(repo)


# --- liste-pruefen: Luecken (Audit L8) ----------------------------------------

def test_liste_verfolgte_aber_geloeschte_quelle(repo, tmp_path, capsys):
    (repo / "docs/rules/frei.md").unlink()          # von git verfolgt, aber nicht auf der Platte
    li = liste(tmp_path, f"docs/rules/frei.md\t{ZIEL_ARCHIV.replace('BAUPLAN_X', 'FREI')}")
    assert lauf(repo, "liste-pruefen", "--liste", li) == 2
    assert "nicht auf der Platte" in capsys.readouterr().out


def test_liste_ziel_unter_einer_datei_kein_traceback(repo, tmp_path, capsys):
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/README.md", "# Archiv\n")
    commit(repo, "readme")
    li = liste(tmp_path, f"{BAUPLAN}\t{VORHABEN}/{ARCHIV}/README.md/X.md")
    for befehl in ("liste-pruefen", "archivieren"):
        assert lauf(repo, befehl, "--liste", li) == 2
        assert "unter einer Datei" in capsys.readouterr().out
    assert (repo / BAUPLAN).exists()


# --- umziehen ----------------------------------------------------------------

def test_umziehen_ohne_docmv_exit_2(repo, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv(pu.DOCMV_ENV, raising=False)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}")
    assert lauf(repo, "umziehen", "--liste", li) == 2
    err = capsys.readouterr().err
    assert "docmv fehlt" in err and pu.DOCMV_SHA256 in err
    assert (repo / BAUPLAN).exists()


def test_umziehen_mehrere_zeilen_ohne_commit_option_bricht_vorab_ab(repo, tmp_path, capsys, monkeypatch):
    # Der Abbruch kommt VOR der docmv-Pruefung: der Test braucht kein docmv (keine Ueberspringung).
    monkeypatch.delenv(pu.DOCMV_ENV, raising=False)
    schreibe(repo, f"{VORHABEN}/memos/MEMO_Y.md", "# Memo\n")
    commit(repo)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}",
               f"{VORHABEN}/memos/MEMO_Y.md\t{VORHABEN}/bau-system/1374-papier-ordnung/MEMO_Y.md")
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", "gibt-es-nicht.exe") == 2
    err = capsys.readouterr().err
    assert "--commit-je-schritt" in err and "docmv" in err
    assert (repo / BAUPLAN).exists()


def test_umziehen_mit_docmv(repo, tmp_path, capsys, monkeypatch):
    exe = os.environ.get(pu.DOCMV_ENV)
    if not exe:
        pytest.skip(f"bewusst: ${pu.DOCMV_ENV} nicht gesetzt (docmv-Wegwerf-venv fehlt) - einzig erlaubte Ueberspringung")
    schreibe(repo, f"{VORHABEN}/memos/MEMO_Y.md", "# Memo\n\n[Plan](../bauplaene/BAUPLAN_X.md)\n")
    commit(repo)
    basis = git(repo, "rev-parse", "HEAD").strip()
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_NEU}",
               f"{VORHABEN}/memos/MEMO_Y.md\t{VORHABEN}/bau-system/1374-papier-ordnung/MEMO_Y.md")
    # Pin: Version + RECORD-Hashes der installierten Dateien + Digest der geprueften Wheel
    pu._docmv_pruefen(exe)
    monkeypatch.setattr(pu, "DOCMV_RECORD_DIGEST", "0" * 64)
    with pytest.raises(pu.Abbruch, match="RECORD-Eintraege"):
        pu._docmv_pruefen(exe)
    monkeypatch.undo()
    # Trocken: nichts aendert sich
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", exe, "--trocken", "--commit-je-schritt") == 0
    assert (repo / BAUPLAN).exists()
    # Echt
    assert lauf(repo, "umziehen", "--liste", li, "--docmv", exe, "--commit-je-schritt") == 0
    assert "A5 gruen" in capsys.readouterr().out
    assert not (repo / BAUPLAN).exists() and (repo / ZIEL_NEU).exists()
    assert git(repo, "status", "--porcelain").strip() == ""
    assert len(git(repo, "log", "--format=%s", f"{basis}..HEAD").strip().splitlines()) == 2
    plan = (repo / ZIEL_NEU).read_text(encoding="utf-8")
    assert "(../../../rules/regel.md#abschnitt)" in plan             # docmv: Link IN der Datei, Anker bleibt
    assert "`docs/rules/regel.md:12`" in plan                          # fremder Pfad unveraendert
    regel = (repo / REGEL).read_text(encoding="utf-8")
    assert "(../vorhaben/bau-system/1374-papier-ordnung/BAUPLAN_X.md#ziel)" in regel   # Link per docmv (Beispiel 4)
    assert f"`{VORHABEN}/bau-system/1374-papier-ordnung/BAUPLAN_X.md:7`" in regel    # Backtick + datei:zeile
    assert f"`{VORHABEN}/bau-system/1374-papier-ordnung/BAUPLAN_X.md`" in (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "[Plan](./BAUPLAN_X.md)" in (
        repo / f"{VORHABEN}/bau-system/1374-papier-ordnung/MEMO_Y.md").read_text(encoding="utf-8")


def test_a5_zaehlt_vorkommen_nicht_mengen(repo):
    # Audit L9: ein vorher toter UND ein vorher lebender Link, nachher beide tot -> Zaehlung 1 -> 2, rot
    schreibe(repo, "missing.md", "# lebt\n")
    schreibe(repo, "docs/referenz/a.md", "[alt-tot](../missing.md)\n[vorher-lebendig](../../missing.md)\n")
    commit(repo, "l9")
    vorher = pu.tote_links(repo)
    assert len(vorher) == 1
    (repo / f"{BELEGE}/run").mkdir(parents=True)
    pu._git(repo, "mv", "docs/referenz/a.md", f"{BELEGE}/run/a.md")   # Zug ohne Link-Anpassung
    befunde, nachher = pu._tote_pruefen(repo, vorher, {"docs/referenz/a.md": f"{BELEGE}/run/a.md"})
    assert len(nachher) == 2
    assert befunde == [f"neu toter Link: {BELEGE}/run/a.md:2 -> ../../missing.md"]
    # Zahl nicht gestiegen -> gruen, auch wenn sich das Roh-Ziel geaendert hat
    assert pu._tote_pruefen(repo, nachher, {})[0] == []
    # vorher leer -> beide Stellen werden gemeldet
    befunde, _ = pu._tote_pruefen(repo, [], {})
    assert len(befunde) == 2


def test_l13_umgebogenes_totes_ziel_ist_dieselbe_stelle():
    # Audit L13: docmv biegt auch ein schon totes Ziel um (`../weg.md` -> `../../weg.md`), aufgeloest
    # bleibt es `docs/weg.md`: korrekter Zug, Stelle gilt als wiedererkannt.
    vorher = [("docs/a.md", 3, "../weg.md", "weg.md")]
    nachher = [("docs/neu/tief/a.md", 3, "../../../weg.md", "weg.md")]
    mapping = {"docs/a.md": "docs/neu/tief/a.md"}
    assert pu.neu_tote_links(vorher, nachher, mapping) == []
    # Gegenprobe: anderes aufgeloestes Ziel -> neu
    nachher2 = [("docs/neu/tief/a.md", 3, "../../weg.md", "docs/weg.md")]
    assert pu.neu_tote_links(vorher, nachher2, mapping) == nachher2


def test_l10_zwei_gleiche_bild_links_in_einer_zeile_zaehlen_zweimal(repo, tmp_path, capsys):
    # Audit L10: Papier mit altem toten Link (faellt mit dem Archivieren weg) + andere Datei mit zwei
    # gleichen Bild-Links (Bilder biegt der Umbieger nicht um) in derselben Zeile -> real 1 -> 2, rot
    schreibe(repo, BAUPLAN, (repo / BAUPLAN).read_text(encoding="utf-8") + "[alt](gibts-nicht.md)\n")
    schreibe(repo, "docs/rules/bilder.md",
             "![a](../vorhaben/bauplaene/BAUPLAN_X.md) ![b](../vorhaben/bauplaene/BAUPLAN_X.md)\n")
    commit(repo, "l10")
    assert len(pu.tote_links(repo)) == 1
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    out = capsys.readouterr().out
    assert out.count("neu toter Link: docs/rules/bilder.md:1") == 2
    assert "A5 rot" in out


@pytest.mark.parametrize("inhalt, zeile", [
    ("![plan](../vorhaben/bauplaene/BAUPLAN_X.md)\n", 1),
    ("# R\n\n[Plan](\n  ../vorhaben/bauplaene/BAUPLAN_X.md)\n", 4),
])
def test_l11_neu_toter_link_bei_gleicher_summe_ist_rot(repo, tmp_path, capsys, inhalt, zeile):
    # Audit L11: ein vorher toter Link in einer Datei, die ins Archiv geht, darf einen neu toten Link
    # in einer anderen Datei nicht verdecken (Summe 1 -> 1, aber die Stelle ist neu).
    memo = f"{VORHABEN}/memos/MEMO_ALT.md"
    schreibe(repo, memo, "[alt](gibts-nicht.md)\n")
    schreibe(repo, REGEL, inhalt)
    commit(repo, "l11")
    assert len(pu.tote_links(repo)) == 1
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}", f"{memo}\t{VORHABEN}/{ARCHIV}/MEMO_ALT.md")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    out = capsys.readouterr().out
    assert f"neu toter Link: docs/rules/regel.md:{zeile} -> " in out
    assert "A5 rot" in out


def test_l12_link_im_wegwerf_ort_zaehlt_mit(repo, tmp_path, capsys):
    # Audit L12: `_runtime/` liegt ausserhalb des Umbieger-Bereichs, ein Link dort auf ein
    # archiviertes Papier wird nicht umgebogen, muss aber als neu tot gezaehlt werden (Beispiel 4).
    beleg = "_runtime/x.md"
    schreibe(repo, beleg, f"[Plan](../{VORHABEN}/bauplaene/BAUPLAN_X.md)\n")
    commit(repo, "l12")
    assert beleg not in pu.lebende_dateien(repo)
    li = liste(tmp_path, f"{BAUPLAN}\t{ZIEL_ARCHIV}")
    assert lauf(repo, "archivieren", "--liste", li) == 2
    out = capsys.readouterr().out
    assert f"neu toter Link: {beleg}:1 -> " in out
    assert "A5 rot" in out

# --- archiv-umzug (E5b #1399) -------------------------------------------------

def test_archiv_umzug_zieht_aus_dem_archiv_bytegleich(repo, tmp_path, capsys):
    """E5b: Quelle IM Archiv -> Ziel im Vorhaben-Archiv; die verschobene Datei ist bytegleich,
    ein Verweis aus einer lebenden Datei wird umgebogen, eine zweite Archiv-Datei bleibt unberuehrt."""
    alt = f"{VORHABEN}/{ARCHIV}/BAUPLAN_ALT.md"
    zweit = f"{VORHABEN}/{ARCHIV}/MEMO_ALT.md"
    schreibe(repo, alt, "# Alt\n\n[Regel](../rules/regel.md) und [X](../bauplaene/BAUPLAN_X.md)\n")
    schreibe(repo, zweit, "# Zweit\n\n[Zeigt auf fehlt](FEHLT.md)\n")
    schreibe(repo, "AGENTS.md", f"Regel: `{VORHABEN}/{ARCHIV}/BAUPLAN_ALT.md`\n")
    commit(repo, "archiv")
    vorher_alt, vorher_zweit = sha(repo, alt), sha(repo, zweit)

    li = liste(tmp_path, f"{alt}\t{ARCHIV}/vorhaben/BAUPLAN_ALT.md",
               f"{zweit}\t{ARCHIV}/vorhaben/MEMO_ALT.md")
    assert lauf(repo, "archiv-umzug", "--liste", li) == 0

    assert not (repo / alt).exists() and not (repo / zweit).exists()
    assert sha(repo, f"{ARCHIV}/vorhaben/BAUPLAN_ALT.md") == vorher_alt    # bytegleich, Beispiel 6
    assert sha(repo, f"{ARCHIV}/vorhaben/MEMO_ALT.md") == vorher_zweit
    # eigener relativer Verweis der Archiv-Datei bleibt unangetastet (Archiv wird nicht repariert)
    assert (repo / f"{ARCHIV}/vorhaben/BAUPLAN_ALT.md").read_text(encoding="utf-8") == \
        "# Alt\n\n[Regel](../rules/regel.md) und [X](../bauplaene/BAUPLAN_X.md)\n"
    # Verweis aus einer lebenden Datei zeigt auf den neuen Ort (Beispiel 4)
    assert (repo / "AGENTS.md").read_text(encoding="utf-8") == \
        f"Regel: `{ARCHIV}/vorhaben/BAUPLAN_ALT.md`\n"


def test_archiv_umzug_ordnung_kommt_aus_den_erklaerten_quellen(repo, tmp_path, monkeypatch):
    """Faengt: papier_umzug behaelt eine eigene feste Archiv-/Vorhaben-Ordnung neben
    `wurzeln.ARCHIV_ORDNER` und `papier_pfade.VORHABEN_ROOT`."""
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    monkeypatch.setattr(importlib.import_module("wurzeln"), "ARCHIV_ORDNER", "_probe_archiv")
    monkeypatch.setattr(importlib.import_module("papier_pfade"), "VORHABEN_ROOT", "docs/probe_vorhaben")
    modul = frisch(monkeypatch, "scripts/papier_umzug.py")
    alt = "docs/rules/_probe_archiv/BAUPLAN_ALT.md"
    ziel = "_probe_archiv/probe_vorhaben/BAUPLAN_ALT.md"
    schreibe(repo, alt, "# Alt\n")
    commit(repo, "alt")
    li = liste(tmp_path, f"{alt}\t{ziel}")
    assert modul.main(["archiv-umzug", "--root", str(repo), "--liste", li]) == 0
    assert (repo / ziel).is_file() and not (repo / alt).exists()


def test_archiv_umzug_liste_verlangt_archiv_quelle_und_archiv_ziel(repo, tmp_path, capsys):
    li = liste(tmp_path, f"{BAUPLAN}\t{ARCHIV}/vorhaben/BAUPLAN_X.md",
               f"{VORHABEN}/{ARCHIV}/alt.md\t{VORHABEN}/bauplaene/BAUPLAN_X.md")
    assert lauf(repo, "archiv-umzug", "--liste", li) == 2
    out = capsys.readouterr().out
    assert "Quelle liegt nicht im Archiv" in out
    assert f"Ziel nicht unter `{ARCHIV}/vorhaben/`" in out


def test_archiv_umzug_trocken_aendert_nichts(repo, tmp_path, capsys):
    alt = f"{VORHABEN}/{ARCHIV}/BAUPLAN_ALT.md"
    schreibe(repo, alt, "# Alt\n")
    commit(repo, "alt")
    li = liste(tmp_path, f"{alt}\t{ARCHIV}/vorhaben/BAUPLAN_ALT.md")
    assert lauf(repo, "archiv-umzug", "--liste", li, "--trocken") == 0
    assert "1 Datei(en) per git mv" in capsys.readouterr().out
    assert (repo / alt).exists() and not (repo / f"{ARCHIV}/vorhaben/BAUPLAN_ALT.md").exists()
    assert git(repo, "status", "--porcelain") == ""


def test_archiv_umzug_ausser_laesst_datei_unberuehrt(repo, tmp_path, capsys):
    """`--ausser` (Pruefziffer-Traeger / Form-Halt-Plan): der Text bleibt Wort fuer Wort stehen;
    der dadurch neu tote Verweis wird namentlich gemeldet (nie still)."""
    alt = f"{VORHABEN}/{ARCHIV}/BAUPLAN_ALT.md"
    schreibe(repo, alt, "# Alt\n")
    schreibe(repo, "docs/rules/lt.md", f"Plan [X](../vorhaben/{ARCHIV}/BAUPLAN_ALT.md) hier\n")
    commit(repo, "lt")
    li = liste(tmp_path, f"{alt}\t{ARCHIV}/vorhaben/BAUPLAN_ALT.md")
    assert lauf(repo, "archiv-umzug", "--liste", li, "--ausser", "docs/rules/lt.md") == 2
    assert (repo / "docs/rules/lt.md").read_text(encoding="utf-8") == \
        f"Plan [X](../vorhaben/{ARCHIV}/BAUPLAN_ALT.md) hier\n"
    out = capsys.readouterr().out
    assert "neu toter Link: docs/rules/lt.md:1" in out
    assert "A5 rot" in out

# --- eigener-umzug (E5c #1399) -------------------------------------------------

def test_eigener_umzug_zieht_nicht_markdown_tief_bytegleich(repo, tmp_path, capsys):
    """E5c: Nicht-`.md` und tiefe Ziele unter `<Belege-Ordner>/<messreihe>/` (beliebige Tiefe);
    verschobene Nicht-`.md` bytegleich, Verweis aus einer lebenden Datei umgebogen."""
    daten = "plan/belege/pruefreihe2/laeufe/tief/run/roh.json"
    schreibe(repo, daten, '{"a": 1}\n')
    schreibe(repo, "AGENTS.md", "Quelle: `plan/belege/pruefreihe2/laeufe/tief/run/roh.json`\n")
    commit(repo, "daten")
    vorher = sha(repo, daten)

    li = liste(tmp_path, f"{daten}\t{BELEGE}/pruefreihe2/laeufe/tief/run/roh.json")
    assert lauf(repo, "eigener-umzug", "--liste", li) == 0
    assert not (repo / daten).exists()
    assert sha(repo, f"{BELEGE}/pruefreihe2/laeufe/tief/run/roh.json") == vorher  # bytegleich
    assert (repo / "AGENTS.md").read_text(encoding="utf-8") == \
        f"Quelle: `{BELEGE}/pruefreihe2/laeufe/tief/run/roh.json`\n"       # Beispiel 4
    out = capsys.readouterr().out
    assert "bytegleich verschoben (sha256 geprueft)" in out
    assert "1 Verweis(e) in 1 Datei(en) umgebogen" in out


def test_eigener_umzug_zieht_markdown_und_zieht_eigene_verweise_nach(repo, tmp_path):
    """E5c/E5d-L: eine .md aus Tiefe 1 (`plan/belege/`) zieht tiefer (allgemein/); mit
    --eigene-verweise wird ihr eigener relativer Verweis auf den neuen Ort umgerechnet.
    Ohne den Schalter bleibt die .md bytegleich (E5c-Zug, Beispiel 6)."""
    beleg = "plan/belege/x.md"
    schreibe(repo, beleg, "# Beleg\n\n[Regel](../../rules/regel.md) und [Plan](bauplan.md)\n")
    schreibe(repo, "plan/belege/bauplan.md", "# Plan\n")
    commit(repo, "beleg")
    vorher = sha(repo, "plan/belege/bauplan.md")

    li = liste(tmp_path, f"{beleg}\t{BELEGE}/allgemein/x.md",
               f"plan/belege/bauplan.md\t{BELEGE}/allgemein/bauplan.md")
    assert lauf(repo, "eigener-umzug", "--liste", li, "--eigene-verweise") == 0
    # eigener relativer Verweis: Aufloesung am ALTEN Ort, Ausdruck vom NEUEN Ort
    assert (repo / f"{BELEGE}/allgemein/x.md").read_text(encoding="utf-8") == \
        "# Beleg\n\n[Regel](../../../rules/regel.md) und [Plan](bauplan.md)\n"
    # Geschwister, das ebenfalls zieht, bleibt relativ gleich (beide eine Tiefe tiefer)
    assert sha(repo, f"{BELEGE}/allgemein/bauplan.md") == vorher

    git(repo, "reset", "-q", "--hard", "HEAD")  # Rueckweg: Stand davor, Zweiter Lauf ohne Schalter
    quell_sha = sha(repo, beleg)
    assert lauf(repo, "eigener-umzug", "--liste", li) == 0
    # bytegleich (E5c-Zug, Beispiel 6): keine Inhalts-Aenderung der verschobenen Dateien
    assert sha(repo, f"{BELEGE}/allgemein/x.md") == quell_sha


def test_eigener_umzug_zieht_eigenes_bildziel_nach(repo, tmp_path):
    schreibe(repo, "plan/belege/bild.md", "![Bild](bild.png)\n")
    schreibe(repo, "plan/belege/bild.png", "Bilddaten")
    commit(repo, "bild")
    li = liste(tmp_path, f"plan/belege/bild.md\t{BELEGE}/allgemein/bild.md")
    assert lauf(repo, "eigener-umzug", "--liste", li, "--eigene-verweise") == 0
    assert (repo / f"{BELEGE}/allgemein/bild.md").read_text(encoding="utf-8") == \
        "![Bild](../../../plan/belege/bild.png)\n"


def test_eigener_umzug_zieht_bildziel_auf_umgezogene_nicht_md_in_anderem_papier_nach(repo, tmp_path):
    """E5d-4: zieht eine `.svg` um, zeigt das `![](...)` eines anderen Papiers danach auf den neuen
    Ort (sonst neu toter Link); ein Bild auf eine Datei, die nicht zieht, bleibt unberuehrt."""
    schreibe(repo, f"{VORHABEN}/bauplaene/karte.svg", "<svg/>")
    schreibe(repo, f"{VORHABEN}/bauplaene/bleibt.svg", "<svg/>")
    schreibe(repo, "docs/rules/papier.md", "![K](../vorhaben/bauplaene/karte.svg) ![B](../vorhaben/bauplaene/bleibt.svg)\n")
    commit(repo, "svg")
    li = liste(tmp_path, f"{VORHABEN}/bauplaene/karte.svg\t{ARCHIV}/vorhaben/karte.svg")
    assert lauf(repo, "eigener-umzug", "--liste", li) == 0
    assert (repo / "docs/rules/papier.md").read_text(encoding="utf-8") == \
        f"![K](../../{ARCHIV}/vorhaben/karte.svg) ![B](../vorhaben/bauplaene/bleibt.svg)\n"


def test_eigener_umzug_liste_verlangt_lebende_quelle_und_ziel_ort(repo, tmp_path, capsys):
    """Quelle im Archiv (dafür ist `archiv-umzug` da) und Ziel direkt im Belege-Ordner ohne
    Messreihe (Tiefe 1) sind Listen-Befunde; ein Ziel in beliebiger Tiefe ist ok."""
    schreibe(repo, f"{VORHABEN}/{ARCHIV}/alt.md", "# Alt\n")
    schreibe(repo, f"{VORHABEN}/memos/MEMO_D.md", "# D\n")
    commit(repo, "quellen")
    li = liste(tmp_path, f"{VORHABEN}/{ARCHIV}/alt.md\t{BELEGE}/messreihe-1/alt.md",
               f"{VORHABEN}/memos/MEMO_D.md\t{BELEGE}/MEMO_D.md")
    assert lauf(repo, "eigener-umzug", "--liste", li) == 2
    out = capsys.readouterr().out
    assert "Quelle liegt im Archiv" in out
    assert "Ziel an keinem erlaubten Ziel-Ort" in out
    tief = liste(tmp_path, f"{VORHABEN}/memos/MEMO_D.md\t{BELEGE}/messreihe-1/a/b/MEMO_D.md",
                 name="t.tsv")
    assert lauf(repo, "liste-pruefen", "--liste", tief) == 0


def test_eigener_umzug_testdaten_ziel_und_gitattributes_unter_messreihe(repo, tmp_path):
    """E5d-4: `tests/fixtures/bauplaene_testdaten/<datei>` (Tiefe 1) ist Ziel-Ort fuer Testdaten,
    die zum Test ziehen; `.gitattributes` als Datei unter einer Messreihe ist Beleg-Inhalt und
    erlaubt. Ein anderer Ordner unter `tests/fixtures/` und ein `.`-Ordner bleiben gesperrt."""
    schreibe(repo, f"{VORHABEN}/bauplaene/testdaten/fall.yaml", "a: 1\n")
    schreibe(repo, f"{VORHABEN}/referenz/belege/serie/.gitattributes", "* -text\n")
    commit(repo, "daten")
    ok = liste(tmp_path,
               f"{VORHABEN}/bauplaene/testdaten/fall.yaml\ttests/fixtures/bauplaene_testdaten/fall.yaml",
               f"{VORHABEN}/referenz/belege/serie/.gitattributes\t{BELEGE}/serie/.gitattributes")
    assert lauf(repo, "liste-pruefen", "--liste", ok) == 0
    schlecht = liste(tmp_path,
                     f"{VORHABEN}/bauplaene/testdaten/fall.yaml\ttests/fixtures/anderer/fall.yaml",
                     f"{VORHABEN}/referenz/belege/serie/.gitattributes\t{BELEGE}/.serie/.gitattributes",
                     name="s.tsv")
    zeilen, _ = pu.liste_lesen(schlecht)
    befunde = pu.liste_pruefen(repo, zeilen, "eigener")
    assert sum("keinem erlaubten Ziel-Ort" in b for b in befunde) == 2


def test_ziel_ort_ok_nicht_md_anlage_im_ticket_ordner():
    """E5d-4: eine `.svg` im Ticket-Ordner ist ein Ziel-Ort (wie das Papier, zu dem sie gehoert);
    in ungueltigem Ticket-Ordner, tiefer oder flach bleibt sie gesperrt."""
    assert pu.ziel_ort_ok(f"{VORHABEN}/bau-system/903-sys-decision-layer-01/BAUPLAN_X.svg")
    assert not pu.ziel_ort_ok(f"{VORHABEN}/bau-system/kein-ticket/BAUPLAN_X.svg")
    assert not pu.ziel_ort_ok(f"{VORHABEN}/bau-system/903-sys-x/unter/BAUPLAN_X.svg")
    assert not pu.ziel_ort_ok(f"{VORHABEN}/bauplaene/BAUPLAN_X.svg")


def test_eigener_umzug_trocken_aendert_nichts(repo, tmp_path, capsys):
    daten = "plan/belege/run/roh.json"
    schreibe(repo, daten, "{}\n")
    commit(repo, "daten")
    li = liste(tmp_path, f"{daten}\t{BELEGE}/run/roh.json")
    assert lauf(repo, "eigener-umzug", "--liste", li, "--trocken") == 0
    assert "1 Datei(en) per git mv" in capsys.readouterr().out
    assert (repo / daten).exists() and not (repo / f"{BELEGE}/run/roh.json").exists()
    assert git(repo, "status", "--porcelain") == ""


def test_eigener_umzug_ziel_ordner_bann_gilt_nicht_fuer_datei_inhalt(repo, tmp_path, capsys):
    """E5c: `__init__.py` als Beleg-Inhalt unter einer Messreihe ist erlaubt; ein Ordner
    mit `_`/`.` am Anfang (Struktur-Name) bleibt gesperrt."""
    schreibe(repo, "plan/belege/run/paket/__init__.py", "")
    commit(repo, "paket")
    li = liste(tmp_path, f"plan/belege/run/paket/__init__.py\t{BELEGE}/run/paket/__init__.py")
    assert lauf(repo, "eigener-umzug", "--liste", li) == 0
    assert (repo / f"{BELEGE}/run/paket/__init__.py").exists()
    schlecht = liste(tmp_path, f"{VORHABEN}/memos/MEMO_D.md\t{BELEGE}/_geheim/x.md",
                     name="b.tsv")
    assert lauf(repo, "liste-pruefen", "--liste", schlecht) == 2
    assert "Ziel an keinem erlaubten Ziel-Ort" in capsys.readouterr().out


def test_wegwerf_ort_kommt_aus_wurzeln(repo, monkeypatch):
    """Faengt: der Umbiege-Bereich erkennt den Wegwerf-Ort an einem eigenen Literal neben
    `wurzeln.RUNTIME_ORDNER`."""
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    monkeypatch.setattr(importlib.import_module("wurzeln"), "RUNTIME_ORDNER", "_probe_runtime")
    modul = frisch(monkeypatch, "scripts/papier_umzug.py")
    schreibe(repo, "_probe_runtime/wegwerf.md", "Wegwerf")
    schreibe(repo, "bleibt.md", "Bleibt")
    commit(repo, "zwei")
    dateien = modul.lebende_dateien(repo)
    assert "bleibt.md" in dateien and "_probe_runtime/wegwerf.md" not in dateien
