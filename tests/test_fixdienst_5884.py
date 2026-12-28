"""#5884: echte Git-/Graph-Regressionsproben ohne Modell oder Netz.
V5: Lastprobe bleibt beim Router; hier nur die beauftragten sechs Dateien.
Git-Kinder: 15 s wie rohrepo; H6, keine interaktive Eingabe.
"""
import json
import re
import subprocess

import pytest
import test_graph_commit_knoten_1861 as commits
import test_ticket_sitzung_grosse_texte as texte
import test_graph_hinweis_teilende as hinweise
import test_graph_steuer_profil as profil
import test_graph_teile_beispiele as teile
import ticket_sitzung as ts

gp = hinweise.gp
lauf = profil.lauf
spur = teile.spur
ticket_ordner = commits.ticket_ordner
rohrepo = texte.rohrepo
_hinweis_versand_grenze = hinweise._hinweis_versand_grenze
_griffe_zu = hinweise._griffe_zu
_lauf_dir_isoliert = hinweise._lauf_dir_isoliert
_ticket_kennung_fest = hinweise._ticket_kennung_fest
_zugangsliste_isoliert = hinweise._zugangsliste_isoliert

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Commit, Diff und Checkpoint-Fortsetzung brauchen echte Wegwerf-Repos",
    zustaendig="#5884",
)


def _git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=15, check=True)
    return p.stdout.decode("utf-8", "surrogateescape").strip()


@pytest.mark.parametrize("name,inhalt", [
    ("neu.py", b"x = " + bytes([0])),
    ("neu.py", b"def kaputt(:"),
    ("neu.md", b"Text" + bytes([0])),
])
@pytest.mark.parametrize("selbst_commit", [False, True])
def test_f1_beschaedigte_datei_wird_nicht_committet(
        ticket_ordner, name, inhalt, selbst_commit):
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    (ticket_ordner / name).write_bytes(inhalt)
    if selbst_commit:
        _git(ticket_ordner, "add", name)
        _git(ticket_ordner, "commit", "-m", "Bauer")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD")
    ergebnis = gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=start, bau_start_stand={}))
    assert name in ergebnis.get("commit_block_grund", ""), ergebnis
    assert _git(ticket_ordner, "rev-parse", "HEAD") == kopf
    assert not _git(ticket_ordner, "diff", "--cached", "--name-only")


@pytest.mark.parametrize("vorab_unveraendert", [True, False])
def test_f1_selbst_commit_prueft_ergebnisfassung(ticket_ordner, vorab_unveraendert):
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    datei = ticket_ordner / "selbst.py"
    datei.write_bytes(b"def kaputt(:")
    _git(ticket_ordner, "add", "selbst.py")
    _git(ticket_ordner, "commit", "-m", "Bauer")
    kaputter_kopf = _git(ticket_ordner, "rev-parse", "HEAD")
    repariert = b"x = 1" + bytes([10])
    datei.write_bytes(repariert)
    vorab = {"selbst.py": gp._pfad_fingerabdruck(ticket_ordner, "selbst.py")} if vorab_unveraendert else {}
    ergebnis = gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=start, bau_start_stand=vorab))
    if vorab_unveraendert:
        assert "selbst.py" in ergebnis.get("commit_block_grund", ""), ergebnis
        assert _git(ticket_ordner, "rev-parse", "HEAD") == kaputter_kopf
    else:
        assert ergebnis == {"bau_commits": 1}
        assert _git(ticket_ordner, "rev-parse", "HEAD") != kaputter_kopf
        assert _git(ticket_ordner, "show", "HEAD:selbst.py") == repariert.decode().strip()
    assert not _git(ticket_ordner, "diff", "--cached", "--name-only")


def test_f1_schon_vorher_kaputte_datei_blockiert_nicht(ticket_ordner, capsys):
    (ticket_ordner / "alt.py").write_bytes(b"def alt(:")
    _git(ticket_ordner, "add", "alt.py")
    _git(ticket_ordner, "commit", "-m", "Altfehler")
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    (ticket_ordner / "alt.py").write_bytes(b"def alt(:" + bytes([10]))
    (ticket_ordner / "neu.py").write_bytes(b"x = 1" + bytes([10]))
    assert gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=start, bau_start_stand={})) == {"bau_commits": 1}
    assert "alt.py" in capsys.readouterr().err


def _diff_mit_folge(repo, ende):
    for name in ("b.log", "c.py"):
        (repo / name).write_bytes(b"x = 1" + bytes([10]))
    texte._git(repo, "add", ".")
    texte._git(repo, "commit", "-m", "Zwei Dateien")
    texte._git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "b.log").write_bytes(b"x = 2" + ende)
    (repo / "c.py").write_bytes(b"x = 2" + bytes([10]))


def test_f2_cr_cr_lf_ergibt_eine_kennung(rohrepo):
    _diff_mit_folge(rohrepo, bytes([13, 13, 10]))
    diff, _ = ts._audit_eigener_patch(rohrepo, ["."])
    assert diff.index("b.log") < diff.index("c.py")
    ids = ts._audit_patch_id(rohrepo, diff)
    assert len(ids) == 1
    assert re.fullmatch(r"[0-9a-f]{64}", ts._audit_baum(rohrepo, ["."]))


def test_f2_echter_unterschied_aendert_kennung(rohrepo):
    _diff_mit_folge(rohrepo, bytes([10]))
    # Bisheriger LF-Leseweg und unveraenderter Schreibweg: exakter Alt-Abdruck.
    alt = ts.git("diff", *ts._AUDIT_DIFF_OPTIONEN, "origin/main", "--", ".",
                 ":(exclude,icase)*.md", cwd=str(rohrepo)).stdout
    diff, _ = ts._audit_eigener_patch(rohrepo, ["."])
    assert ts._audit_patch_id(rohrepo, diff) == ts._audit_patch_id(rohrepo, alt)
    erster = ts._audit_baum(rohrepo, ["."])
    (rohrepo / "c.py").write_bytes(b"x = 3" + bytes([10]))
    assert ts._audit_baum(rohrepo, ["."]) != erster


def test_f3_go_nach_nogo_bis_pruefung_exit_0(
        lauf, tmp_path, monkeypatch, spur, capsys):
    daten = json.loads(hinweise._audit_stdout(router_lektuere_noetig=True))
    daten.update(exit_verdict="NO-GO")
    daten["findings"][0].update(verdict="NO-GO", blockers=["Belegter Einwand"],
                                 hinweise=["Offener Rand-Hinweis"])
    def antwort(etikett, namen):
        if etikett == "audit":
            return hinweise.FakeCompletedProcess(2, json.dumps(daten))
        return None
    import ticket_sitzung
    kommentare = []
    echt_gh = ticket_sitzung._gh
    def gh(*args):
        if args[:2] == ("issue", "comment") and "--body-file" in args:
            text = gp.Path(args[-1]).read_text(encoding="utf-8")
            if text.startswith("Prüfer-Hinweise ungesichtet"):
                kommentare.append(text)
                return "https://github.com/test/repo/issues/4711#issuecomment-99"
        return echt_gh(*args)
    monkeypatch.setattr(ticket_sitzung, "_gh", gh)
    rig = teile._rig(tmp_path, monkeypatch, spur, antwort=antwort)
    argv = teile._argv(rig, "--bis", "pruefung", "--konzept-doc", profil.PLAN_DOC,
                      "--hauptplan-doc", profil.PLAN_DOC, "--uebergabe-schreiben")
    assert gp.main(argv) != 0
    assert not kommentare
    assert gp.bau_go_wartet(rig.final[-1])
    fortsetzung = list(argv)
    pos = fortsetzung.index("--bis")
    del fortsetzung[pos:pos + 2]  # Teilprofil kommt beim Fortsetzen aus dem Faden.
    code = gp.main(fortsetzung + ["--fortsetzen", "go"])
    captured = capsys.readouterr()
    assert code == 0, captured.err + captured.out
    assert rig.final[-1].get("hinweis_teil_ende")
    assert not rig.final[-1].get("abschluss_ergebnis")
    assert not spur.von("landen")
    assert len(kommentare) == 1
    assert "Offener Rand-Hinweis" in kommentare[0]


@pytest.mark.parametrize("text,anzahl", [
    ('**Lückenliste: keine.** Unter den aus der Grundlage abgeleiteten Aussagen gibt es kein „Lücke"-Urteil.', 0),
    ("Lückenliste: keine. Aber Aussage A3 fehlt im Plan.", 1),
    ("Lückenliste: keine." + chr(10) + "- A3 fehlt im Plan", 1),
    ("Lückenliste: keine neue Lücke dieser Welle.", 1),
    ("Lückenliste: keine. Die Zusage zur Anmeldung wurde ausgelassen.", 1),
    ("Lückenliste: keine. Es gibt kein Lücke-Urteil. Die Zusage zur Anmeldung wurde ausgelassen.", 1),
    ("Lückenliste: keine. Zwei Lücken bleiben.", 1),
    ('**Lückenliste: keine.** Unter den Aussagen gibt es kein „Lücke"-Urteil. Die verworfenen Bausteine (u. a. Rückfall, ≈Z. 425–441) sind keine Aussagen der Ziel-Karte und werden daher nicht als Lücken gegen sie gewertet; sie sind unter „Freie Befunde" aufgeführt.', 0),
    # Router Runde 2: ausdruecklich verneinte offene Luecken sind keine Luecke.
    ("Lückenliste: keine. Es gibt keine offenen Lücken.", 0),
    ("Lückenliste: keine. Es gibt keine offene Lücke.", 0),
    ("Lückenliste: keine. Es gibt keine Lücken, offene Punkte bleiben.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken! Die Zusage wurde ausgelassen.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken? Die Zusage wurde ausgelassen.", 1),
    ('Lückenliste: keine. Es gibt kein „Lücke"-Urteil. "Die Zusage wurde ausgelassen."', 1),
])
def test_f4_keine_mit_folgetext(text, anzahl):
    report = {"pruefer": [{"auswertbar": True, "raw_output": text}]}
    assert len(gp._treue_luecken_zeilen(report)) == anzahl


@pytest.mark.parametrize("feld", ["raw_output", "blockers", "einwaende", "note"])
@pytest.mark.parametrize("pfad", ["C:/ks/x/graph.py#L3", "/home/projekt/datei.py#L3"])
def test_f5_rundenbrief_ohne_file_links(feld, pfad):
    text = "[graph.py](file://%s)" % ("/" + pfad if pfad.startswith("C:") else pfad)
    finding = {"cli": "test", "model": "test", "verdict": "NO-GO",
               feld: [text] if feld in ("blockers", "einwaende") else text}
    block = gp.e2_maengel_block({"findings": [finding]}, 1)
    assert "file:" not in block
    assert "graph.py" in block and "(`%s`)" % pfad in block
    finding[feld] = ["[Web](https://example.invalid)"] if isinstance(finding[feld], list) else "[Web](https://example.invalid)"
    assert "[Web](https://example.invalid)" in gp.e2_maengel_block({"findings": [finding]}, 1)
