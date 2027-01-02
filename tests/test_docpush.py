#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abnahme fuer W-DOCPUSH-1, Teil 1 — der Melder ``unpublished_report``.

Gegenstand ist das Gegenstueck zu ``stale_report``: nicht „liest DU veraltet?",
sondern „laesst DU ANDERE auf altem Stand?". Jedes Set prueft heute nur, ob ES
SELBST veraltete Docs liest; niemand prueft, ob es andere auf altem Stand
sitzenlaesst. ``main_read.py:398`` (``if rel in dirty or rel in ahead: continue``)
ueberspringt in ``stale_report`` genau die Dateien, um die es hier geht.

Sechs Punkte sind aus drei Pruefrunden erklaempft; jeder Test traegt den Punkt,
den er deckt, im Namen. Jeder Test MUSS fallen koennen — einer, der nur
 bestaetigt, was ohnehin gilt, ist wertlos (deshalb laeuft fast jeder Test als
 GEGENPROBE gegen das engere Verhalten von ``stale_report``).

Lauffaehig ohne pytest:  python tests/test_docpush.py
Temp-Git-Fixturen (Muster: ``run_selftest`` in main_read.py) — KEIN Touch der
echten Hauptordners oder des echten main."""
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

pytestmark = [
    pytest.mark.usefixtures("temp_aufgeraeumt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Skripte laufen schon im Prozess und die Git-Welt kommt aus einer Vorlage (W-TESTBAU-LEICHT-1); der Rest der Zeit sind Git-Aufrufe des Produkts selbst",
        zustaendig="SYS-TESTBAU-01",
    ),
]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import main_read as mr  # noqa: E402
import testgate as tg  # noqa: E402
from _im_prozess import Vorlage  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

_SKRIPTE = os.path.join(_REPO, "scripts")


# --------------------------------------------------------------------------
# Fixture-Basis — echtes Git-Worktree-Paar (produktionsgetreu: geteilter main-Ref).
# --------------------------------------------------------------------------
def _gx(root, *args, env=None, check=True):
    e = dict(os.environ)
    if env:
        e.update(env)
    # H6: nie Eingabe, Zeitgrenze 120 s (Wert/Quelle/Folge wie GIT_ZEITGRENZE_S in
    # tests/test_schlank_w3_beispiele.py: haengt Git, wird der Test rot statt offen).
    r = subprocess.run(("git", "-C", root) + args, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=e,
                       stdin=subprocess.DEVNULL, timeout=120)
    if check and r.returncode != 0:
        raise RuntimeError("fixture-git %s @ %s: %s"
                           % (" ".join(args), root, r.stderr))
    return r


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _norm(p):
    return os.path.normpath(p).replace("\\", "/")


def _main_bauen(wurzel):
    """Das leere main der Fixtur (init + Konfiguration + Fail-closed-Liste);
    fuer alle Tests gleich, darum einmal je Test-Prozess als Vorlage gebaut (V2)."""
    main = _norm("%s/main" % wurzel)
    os.makedirs(main)
    _gx(main, "init", "-q", "-b", "main")
    _gx(main, "config", "user.email", "t@e.st")
    _gx(main, "config", "user.name", "T")
    _gx(main, "config", "commit.gpgsign", "false")
    # Fail-closed-Liste (testgate._lade_code_eingang_docs) muss aus dem
    # untersuchten Baum lesbar sein, sobald --execute den echten P3-Publish-
    # Weg (frueherer Publish-Kandidat in welle_merge -> testgate; mit W-ABBAU-4C entfernt)
    # durchlaeuft — sonst bricht die Klassifikation an einer synthetischen
    # Fixture ab, die die Liste nie kannte (Muster: test_testgate.py pdoc_repo).
    _write("%s/%s" % (main, tg.CODE_EINGANG_DOCS_DATEI),
           open(os.path.join(_REPO, tg.CODE_EINGANG_DOCS_DATEI),
                encoding="utf-8").read())


# Vorlage (SYS-TESTBAU-01 W-TESTBAU-LEICHT-1, Richtlinie V2): je `make()` eine
# Ordner-Kopie samt `.git` statt vier Git-Starts. `.git/config` traegt hier keinen
# absoluten Pfad (nur init + config), darum nichts umzubiegen (0 Zeilen, sonst laut).
VORLAGE_MAIN = Vorlage("docpush_main", _main_bauen, ["main/.git/config"], 0)


@pytest.fixture
def git_factory(tmp_path_factory):
    """Baut pro Aufruf ein frisches main+worktree-Paar. Nimmt C0 als
    merge-base vor (die einzelnen Tests committen auf main/feat weiter)."""
    tds = []
    pairs = []

    def make():
        td = tempfile.mkdtemp(prefix="docpush_")
        tds.append(td)
        main = _norm("%s/main" % td)
        repo = _norm("%s/repo" % td)
        VORLAGE_MAIN.kopie(tmp_path_factory, td)
        pairs.append((main, repo))
        return main, repo

    yield make
    for main, repo in pairs:
        # Worktree erst abmelden (sonst blockiert rmtree evtl. sparse-checkout-Sperrdateien).
        _gx(main, "worktree", "remove", "--force", repo, check=False)
    for td in tds:
        shutil.rmtree(td, ignore_errors=True)


def _names(rep):
    return {e.path for e in rep}


def _by_path(rep, path):
    for e in rep:
        if e.path == path:
            return e
    return None


# --------------------------------------------------------------------------
# Punkt 1 — Kandidatenraum schliesst dirty ein (brandneues, nie eingechecktes Doc).
# --------------------------------------------------------------------------
def test_p1_ungetracktes_doc_erscheint(git_factory):
    """Gegenprobe: mit dem Kandidatenraum von stale_report (main_map|head_map)
    faelle ein brandneues, ungetracktes Doc durch — es steht in keinem Baum."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")        # mindestens ein Commit (main-Ref)
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _write("%s/docs/neu_ungetrackt.md" % repo, "frisch\n")   # ungetrackt ('??')

    rep = mr.unpublished_report(main, repo)
    e = _by_path(rep, "docs/neu_ungetrackt.md")
    assert e is not None, "ungetracktes Doc fehlt — dirty nicht im Kandidatenraum (Punkt 1)"
    assert e.zustand == "uncommittet"

    # Gegenprobe an stale_report: dieses schliesst self-referentiell (dirty) aus und
    # sieht das ungetrackte Doc NICHT. Beweist, dass Punkt 1 hier wirklich zusaetzlich greift.
    assert "neu_ungetrackt" not in "\n".join(mr.stale_report(main, repo))


# --------------------------------------------------------------------------
# Punkt 2 — kein Dateityp-Filter: .html und .tsv sind echte Referenz-Docs.
# --------------------------------------------------------------------------
def test_p2_html_und_tsv_erscheinen(git_factory):
    """Gegenprobe zu DOC_SUFFIX=.md: ein .md-Filter verschwiege 83 HTML- und 11
    TSV-Dateien (Mockup-*.html als Vorlage, *.tsv werden von Tests gelesen)."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    # committet-ahead (damit der Zustand eindeutig committet-unveroeffentlicht ist):
    _write("%s/docs/mockups/seite.html" % repo, "<html>feat</html>\n")
    _write(("%s/" + _REL_VORHABEN + "/repo_runtime_data/messung.tsv") % repo, "a\tb\n")
    _gx(repo, "add", "-A")
    _gx(repo, "commit", "-q", "-m", "feat non-md refs")

    rep = mr.unpublished_report(main, repo)
    assert "docs/mockups/seite.html" in _names(rep), \
        ".html fehlt — Dateityp-Filter aktiv (Punkt 2)"
    assert (_REL_VORHABEN + "/repo_runtime_data/messung.tsv") in _names(rep), \
        ".tsv fehlt — Dateityp-Filter aktiv (Punkt 2)"

    # Gegenprobe: stale_report filtert .md und sieht beide NICHT.
    stale = "\n".join(mr.stale_report(main, repo))
    assert "seite.html" not in stale
    assert "messung.tsv" not in stale


# --------------------------------------------------------------------------
# Punkt 3 — Bereiche genau docs/ · regeln/ (nicht mehr, nicht weniger).
# --------------------------------------------------------------------------
def test_p3_datei_ausserhalb_der_bereiche_fehlt(git_factory):
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    # committet-ahead, aber AUSSERHALB der drei Bereiche:
    _write("%s/scripts/foo.md" % repo, "x\n")
    _write("%s/prompts/bar.md" % repo, "y\n")
    _write("%s/wurzel.md" % repo, "z\n")
    _gx(repo, "add", "-A")
    _gx(repo, "commit", "-q", "-m", "feat ausserhalb")

    rep = mr.unpublished_report(main, repo)
    n = _names(rep)
    assert "scripts/foo.md" not in n
    assert "prompts/bar.md" not in n
    assert "wurzel.md" not in n


def test_p3_class3_pfad_erscheint_trotz_is_allowed(git_factory):
    """Melder-Menge, nicht Transport-Menge: AGENTS.md liegt unter
    keinem der drei Bereiche, fallen also hier ohnehin raus. Wichtiger ist der
    KOMMENTAR am Praedikat: is_allowed duerfte NICHT uebernommen werden. Das
    pruefen wir direkt am Praedikat — _in_push_area muss eine area-Pruefung sein,
    keine B3-Pruefung. Der fruehere Doc-Transport ist mit W-ABBAU-4A entfallen."""
    # Eine (hypothetische) Pfad-Form, die in docs/ liegt: erlaubt.
    assert mr._in_push_area("docs/AGENTS.md") is True
    # .py unter docs/ waere nach is_allowed verboten, nach _in_push_area aber drin:
    # genau der Punkt — Veroeffentlichen != Lesen.
    assert mr._in_push_area("docs/skripte/x.py") is True
    assert mr._in_push_area("scripts/x.py") is False
    assert mr._in_push_area("plan/x.md") is False   # E5e: plan/ ist keine Push-Area mehr
    assert mr._in_push_area("regeln/x.md") is True


# --------------------------------------------------------------------------
# Punkt 4 — drei Zustaende werden korrekt unterschieden.
# --------------------------------------------------------------------------
def test_p4_drei_zustaende(git_factory):
    main, repo = git_factory()
    # C0 mit a/b/g — g wird spaeter auf main geloescht, a dirty, b committed-ahead.
    _write("%s/docs/a.md" % main, "a0\n")
    _write("%s/docs/b.md" % main, "b0\n")
    _write("%s/docs/g.md" % main, "g0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    # main-Seite: g loeschen (=> in feat noch vorhanden, nicht ahead => Zustand 3).
    _gx(main, "rm", "-q", "docs/g.md")
    _gx(main, "commit", "-q", "-m", "main loescht g")

    # feat-Seite: b committen (Zustand 2), a nur im Working-Tree aendern (Zustand 1).
    _write("%s/docs/b.md" % repo, "b-feat\n")
    _gx(repo, "add", "docs/b.md")
    _gx(repo, "commit", "-q", "-m", "feat b")
    _write("%s/docs/a.md" % repo, "a-dirty\n")     # uncommittet

    rep = mr.unpublished_report(main, repo)
    ea = _by_path(rep, "docs/a.md")
    eb = _by_path(rep, "docs/b.md")
    eg = _by_path(rep, "docs/g.md")
    assert ea is not None and ea.zustand == "uncommittet", ea
    assert eb is not None and eb.zustand == "committet-unveroeffentlicht", eb
    assert eg is not None and eg.zustand == "auf main geloescht", eg


# --------------------------------------------------------------------------
# Punkt 5 — Alter: uncommittet geloescht => „Alter unbekannt" (kein mtime).
# --------------------------------------------------------------------------
def test_p5_uncommittet_geloescht_alter_unbekannt(git_factory):
    main, repo = git_factory()
    _write("%s/docs/del.md" % main, "del0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    os.remove("%s/docs/del.md" % repo)             # uncommittet geloescht (' D')

    rep = mr.unpublished_report(main, repo)
    e = _by_path(rep, "docs/del.md")
    assert e is not None and e.zustand == "uncommittet", e
    assert e.alter_tage is None, \
        "geloeschte Datei hat kein mtime — Alter muss None sein, nicht erfunden (Punkt 5)"


# --------------------------------------------------------------------------
# Punkt 5 — Alter bei Gabelung: nur HEAD-Seite (2 Punkte), nicht beide Seiten.
# --------------------------------------------------------------------------
# Der Test wuerde mit DREI Punkten (`main...HEAD` als LOG) ROT: dort erschiene
# der neuere main-seitige Commit (2024) und gaebe ein viel kleineres Alter. Mit
# ZWEI Punkten (`main..HEAD`) siegt der aeltere HEAD-seitige Commit (2020). Der
# Abstand beider Seiten ist ~4 Jahre, also fuer jedes „now" nach 2024 eindeutig.
_HEAD_DATE = "2020-01-01T00:00:00+0000"   # HEAD-Seite (aelter => groesseres Alter)
_MAIN_DATE = "2024-01-01T00:00:00+0000"   # main-Seite (juenger => kleineres Alter)
_MAIN_EPOCH = 1577836800               # 2020-01-01 UTC
# (Epoch von 2024-01-01 = 1704067200; Differenz ~1460 Tage.)
_MERGE_DATE = "2025-01-01T00:00:00+0000"
_MERGE_EPOCH = 1735689600
_OLD_AUTHOR_DATE = "2019-01-01T00:00:00+0000"
_NEW_COMMITTER_DATE = "2024-06-01T00:00:00+0000"
_NEW_COMMITTER_EPOCH = 1717200000


def test_p5_gabelung_zaehlt_nur_head_seite(git_factory):
    main, repo = git_factory()
    _write("%s/docs/f.md" % main, "f0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    # main-Seite: f mit Datum 2024 aendern.
    _write("%s/docs/f.md" % main, "f-main\n")
    _gx(main, "add", "docs/f.md")
    _gx(main, "commit", "-q", "-m", "main f 2024",
        env={"GIT_AUTHOR_DATE": _MAIN_DATE, "GIT_COMMITTER_DATE": _MAIN_DATE})

    # HEAD-Seite: f mit Datum 2020 aendern (GABELUNG entsteht).
    _write("%s/docs/f.md" % repo, "f-feat\n")
    _gx(repo, "add", "docs/f.md")
    _gx(repo, "commit", "-q", "-m", "feat f 2020",
        env={"GIT_AUTHOR_DATE": _HEAD_DATE, "GIT_COMMITTER_DATE": _HEAD_DATE})

    rep = mr.unpublished_report(main, repo)
    e = _by_path(rep, "docs/f.md")
    assert e is not None and e.zustand == "committet-unveroeffentlicht", e
    assert e.alter_tage is not None, "committet-ahead muss ein Alter aus main..HEAD haben"

    # main-seitiges Alter (das FALSCHE bei 3 Punkten) in Tagen zum Test-„now":
    import time as _t
    main_side_days = max(0, int((_t.time() - 1704067200) // 86400))   # 2024-01-01
    head_side_days = max(0, int((_t.time() - _MAIN_EPOCH) // 86400))  # 2020-01-01
    # Das gemeldete Alter muss auf der HEAD-Seite (2020, gross) liegen, weit weg
    # vom main-seitigen (2024, klein). Ein 3-Punkte-Fehler landete bei main_side.
    assert e.alter_tage >= head_side_days - 2, \
        "Alter %d zu klein — koennte main-Seite (2024=%d) sein, erwartet HEAD-Seite (2020=%d)" \
        % (e.alter_tage, main_side_days, head_side_days)
    assert e.alter_tage - main_side_days > 365, \
        "Alter (%d) trennt sich nicht eindeutig vom main-seitigen (%d) — 3-Punkte-Fehler?" \
        % (e.alter_tage, main_side_days)


def test_p5_merge_only_pfad_bekommt_alter(git_factory):
    """Ohne `git log -m` wird beim Merge-Commit nur der Zeitstempel ausgegeben,
    nicht der Pfad; dann fehlte docs/merge_only.md in _head_side_ages."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _gx(repo, "checkout", "-q", "-b", "side")
    _write("%s/docs/side.md" % repo, "side\n")
    _gx(repo, "add", "docs/side.md")
    _gx(repo, "commit", "-q", "-m", "side")
    _gx(repo, "checkout", "-q", "feat")
    _gx(repo, "merge", "--no-ff", "--no-commit", "side")
    _write("%s/docs/merge_only.md" % repo, "nur merge\n")
    _gx(repo, "add", "docs/merge_only.md")
    _gx(repo, "commit", "-q", "-m", "merge adds path",
        env={"GIT_AUTHOR_DATE": _MERGE_DATE, "GIT_COMMITTER_DATE": _MERGE_DATE})

    ages = mr._head_side_ages(repo)
    assert ages.get("docs/merge_only.md") == _MERGE_EPOCH, \
        "Merge-only-Pfad fehlt oder hat falsches Alter — `git log -m` noetig"


def test_p5_head_side_age_nutzt_commit_zeit_nicht_autor_zeit(git_factory):
    """Autor-Zeit kann aelter sein als Commit-Zeit; git log sortiert default nach
    Commit-Zeit, also muss _head_side_ages auch diese Zeit ausgeben."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _write("%s/docs/autor_vs_commit.md" % repo, "feat\n")
    _gx(repo, "add", "docs/autor_vs_commit.md")
    _gx(repo, "commit", "-q", "-m", "old author, new committer",
        env={"GIT_AUTHOR_DATE": _OLD_AUTHOR_DATE,
             "GIT_COMMITTER_DATE": _NEW_COMMITTER_DATE})

    ages = mr._head_side_ages(repo)
    assert ages.get("docs/autor_vs_commit.md") == _NEW_COMMITTER_EPOCH, \
        "Alter muss der Commit-Zeit folgen; %at wuerde hier die alte Autor-Zeit melden"


def test_p5_normaler_commit_und_spaeterer_merge_liefert_neuesten(git_factory):
    """Gegenprobe zu `-m`: Mehrfachausgabe eines spaeteren Merge-Commits darf
    den normalen aelteren Commit nicht als erstes Alter gewinnen lassen."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _write("%s/docs/normal_plus_merge.md" % repo, "normal\n")
    _gx(repo, "add", "docs/normal_plus_merge.md")
    _gx(repo, "commit", "-q", "-m", "normal 2020",
        env={"GIT_AUTHOR_DATE": _HEAD_DATE, "GIT_COMMITTER_DATE": _HEAD_DATE})
    _gx(repo, "checkout", "-q", "-b", "side")
    _write("%s/docs/side.md" % repo, "side\n")
    _gx(repo, "add", "docs/side.md")
    _gx(repo, "commit", "-q", "-m", "side")
    _gx(repo, "checkout", "-q", "feat")
    _gx(repo, "merge", "--no-ff", "--no-commit", "side")
    _write("%s/docs/normal_plus_merge.md" % repo, "merge\n")
    _gx(repo, "add", "docs/normal_plus_merge.md")
    _gx(repo, "commit", "-q", "-m", "merge updates path",
        env={"GIT_AUTHOR_DATE": _MERGE_DATE, "GIT_COMMITTER_DATE": _MERGE_DATE})

    ages = mr._head_side_ages(repo)
    assert ages.get("docs/normal_plus_merge.md") == _MERGE_EPOCH, \
        "Spaeterer Merge muss den aelteren normalen Commit ueberstimmen"


# --------------------------------------------------------------------------
# Punkt 6 — keine Kuerzung, kein Deckel: die Liste muss vollstaendig sein.
# --------------------------------------------------------------------------
def test_p6_kein_deckel_vollstaendig(git_factory):
    """Der fruehere Waechter deckelte bei 20 — der Melder darf
    Vollstaendigkeit nicht vortaeuschen. 25 Dateien muessen als 25 erscheinen.

    Bewusst TRACKED + uncommittet modifiziert: einzeln modifizierte, getrackte
    Dateien pruefen hier die Ausgabe-Grenze. (Ungetrackte Ordner klappt der
    wiederverwendete ``_dirty_paths``-Helfer per ``--untracked-files=all`` zu
    Einzeldateien auf — siehe ``test_fix1_dirty_paths_ungetracktes_verzeichnis_einzeln``.)"""
    main, repo = git_factory()
    for i in range(25):
        _write("%s/docs/viel/datei_%02d.md" % (main, i), "c0\n")   # C0: getrackt
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    for i in range(25):
        _write("%s/docs/viel/datei_%02d.md" % (repo, i), "dirty\n")  # einzeln modifiziert
    rep = mr.unpublished_report(main, repo)
    assert len(rep) == 25, \
        "Deckel vermutet: erwartet 25 Eintraege, bekommen %d (Punkt 6)" % len(rep)


# --------------------------------------------------------------------------
# Regression — stale_report bleibt unveraendert.
# --------------------------------------------------------------------------
def test_stale_report_unveraendert(git_factory):
    """stale_report darf durch den Bau NICHT ihr Verhalten aendern. Zwei Kanten,
    die genau die Punkte treffen, in denen sich der Melder absichtlich weiter
    fasst: dirty wird uebersprungen (self-ref), und .md wird gefiltert."""
    main, repo = git_factory()
    _write(("%s/" + _REL_VORHABEN + "/bau-system/1500-probe/basis.md") % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _write(("%s/" + _REL_VORHABEN + "/bau-system/1500-probe/dirty.md") % repo, "dirty\n")          # dirty → stale_report ueberspringt
    _write(("%s/" + _REL_VORHABEN + "/bau-system/1500-probe/ref.html") % repo, "<x/>")             # non-.md → stale_report filtert
    _gx(repo, "add", "-A")
    _gx(repo, "commit", "-q", "-m", "feat")               # beides ahead (committet)

    stale = "\n".join(mr.stale_report(main, repo))
    # committet-ahead ist self-referentiell => stale_report listet es NICHT.
    assert (_REL_VORHABEN + "/bau-system/1500-probe/dirty.md") not in stale
    assert (_REL_VORHABEN + "/bau-system/1500-probe/ref.html") not in stale
    # und sie wirft nicht / aendert nicht ihren Rueckgabetyp:
    assert isinstance(mr.stale_report(main, repo), list)


# --------------------------------------------------------------------------
# fail-closed — kaputter main_root => RuntimeError (wie stale_report).
# --------------------------------------------------------------------------
def test_fail_closed_kaputter_main(git_factory):
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    nogit = _norm("%s/kein-git" % os.path.dirname(main))
    os.makedirs(nogit)
    with pytest.raises(RuntimeError):
        mr.unpublished_report(nogit, repo)


# --------------------------------------------------------------------------
# CLI — Melder, kein Tor: Exit 0 auch mit Befunden, Exit 1 nur bei RuntimeError.
# --------------------------------------------------------------------------
def test_cli_melder_nicht_blockieren(git_factory, capsys):
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    _write("%s/docs/offen.md" % repo, "dirty\n")          # ein Befund
    rc = mr.main(["unpublished-report", "--main-root", main, "--repo-root", repo])
    out = capsys.readouterr().out
    assert rc == 0, "Melder darf nicht blockieren — Exit 0 auch mit Befunden"
    assert "offen.md" in out


def test_cli_nichts_offen(git_factory, capsys):
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    rc = mr.main(["unpublished-report", "--main-root", main, "--repo-root", repo])
    assert rc == 0


def test_cli_fail_closed_exit1(git_factory, capsys):
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A")
    _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)

    nogit = _norm("%s/kein-git" % os.path.dirname(main))
    os.makedirs(nogit)
    rc = mr.main(["unpublished-report", "--main-root", nogit, "--repo-root", repo])
    assert rc == 1, "RuntimeError muss als Exit 1 rausgehen"


# --- Fix 1: _dirty_paths klappt ungetrackte Verzeichnisse auf ---

def test_fix1_dirty_paths_ungetracktes_verzeichnis_einzeln(git_factory):
    """Fix 1: ein NEUES ungetracktes Verzeichnis mit 2 Dateien -> beide
    erscheinen einzeln im dirty-Set, der Verzeichnispfad NICHT. Ohne
    ``--untracked-files=all`` muss dieser Test rot werden."""
    main, repo = git_factory()
    _write("%s/regeln/basis.md" % main, "c0\n")
    _gx(main, "add", "-A"); _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)
    _write("%s/regeln/_probe_neuer_ordner/a.md" % repo, "a\n")
    _write("%s/regeln/_probe_neuer_ordner/b.md" % repo, "b\n")
    dp = mr._dirty_paths(repo)
    assert "regeln/_probe_neuer_ordner/a.md" in dp, \
        "Einzeldatei a.md fehlt (ohne -uall kaeme nur der Ordner): %s" % sorted(dp)
    assert "regeln/_probe_neuer_ordner/b.md" in dp, \
        "Einzeldatei b.md fehlt: %s" % sorted(dp)
    # Der Verzeichnispfad darf NICHT als Member stehen (sonst kann
    # --files-from ihn nicht aufgeloest verwenden)
    assert "regeln/_probe_neuer_ordner/" not in dp, sorted(dp)
    assert not any(p == "regeln/_probe_neuer_ordner" for p in dp), sorted(dp)


def test_fix1_stale_report_unveraendert_durch_uall(git_factory):
    """Fix 1 Begleit-Beleg: stale_report aendert sich durch
    ``--untracked-files=all`` nicht. Kandidaten kommen aus Git-Baeumen
    (verfolgte Dateien); ein ungetracktes Verzeichnis konnte dort nie matchen.
    Der dirty-Skip wird lediglich praeziser."""
    main, repo = git_factory()
    _write("%s/regeln/basis.md" % main, "c0\n")
    _gx(main, "add", "-A"); _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)
    _write("%s/regeln/_probe_ordner/a.md" % repo, "a\n")
    _write("%s/regeln/_probe_ordner/b.md" % repo, "b\n")
    rep = mr.stale_report(main, repo)
    txt = "\n".join(rep)
    assert "_probe_ordner" not in txt, \
        "ungetrackte Dateien duerfen nicht im stale_report stehen: %s" % rep
    assert "basis.md" not in txt, rep


# --- Fix 4: Melder-Ausgabe bleibt unveraendert ---

def test_fix4_unpublished_report_ausgabe_unveraendert(git_factory):
    """Der Melder bekommt Pfade aus Git und sieht keine Traversal-Schreibweisen.
    Normale Ausgabe bleibt unveraendert; der neue Riegel ist dort wirkungslos."""
    main, repo = git_factory()
    _write("%s/docs/basis.md" % main, "c0\n")
    _gx(main, "add", "-A"); _gx(main, "commit", "-q", "-m", "c0")
    _gx(main, "worktree", "add", "-q", "-b", "feat", repo)
    _write("%s/docs/notes..md" % repo, "dirty\n")
    rep = mr.unpublished_report(main, repo)
    assert [(e.path, e.zustand) for e in rep] == [("docs/notes..md", "uncommittet")]
    assert mr._in_push_area("docs/../scripts/code.py") is False


# --------------------------------------------------------------------------
# Standalone ohne pytest.
# --------------------------------------------------------------------------
if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
