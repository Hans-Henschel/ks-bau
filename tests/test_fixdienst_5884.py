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
import start_hilfe

gp = hinweise.gp
lauf = profil.lauf
spur = teile.spur
basis_ticket_ordner = commits.ticket_ordner


@pytest.fixture
def ticket_ordner(basis_ticket_ordner):
    _git(basis_ticket_ordner, "update-ref", "refs/remotes/origin/main", "HEAD")
    return basis_ticket_ordner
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
    p = profil._ECHTE_RUN(["git", "-C", str(repo), *args], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=15, check=True,
                       **start_hilfe.verborgen_kwargs())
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
        ticket_ordner, bau_start_head=start, bau_start_stand={}, eskalation_aktiv=True))
    assert name in str(ergebnis.get("test_rot_block")), ergebnis
    assert gp.route_nach_commit(ergebnis) == "eskalation_node"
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
        ticket_ordner, bau_start_head=start, bau_start_stand=vorab, eskalation_aktiv=True))
    if vorab_unveraendert:
        assert "selbst.py" in str(ergebnis.get("test_rot_block")), ergebnis
        assert gp.route_nach_commit(ergebnis) == "eskalation_node"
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
    _git(ticket_ordner, "update-ref", "refs/remotes/origin/main", start)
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
                                 hinweise=["Offener Rand-Hinweis"],
                                 einwaende=["Einwand ohne Zusatzhinweis"])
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
    assert "Belegter Einwand" in kommentare[0]
    assert "Einwand ohne Zusatzhinweis" in kommentare[0]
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
    ("Lückenliste: keine. Es gibt keine Lücken und die Zusage zur Anmeldung ist nur teilweise umgesetzt.", 1),
    ("Lückenliste: keine. Für die Anmeldung steht keine Zeile im Plan und das ist eine Lücke.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken sowie eine unvollständige Zusage.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken: die Zusage ist teilweise umgesetzt.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken — die Zusage ist teilweise umgesetzt.", 1),
    # Router Runde 2: ausdruecklich verneinte offene Luecken sind keine Luecke.
    ("Lückenliste: keine. Es gibt keine offenen Lücken.", 0),
    ("Lückenliste: keine. Es gibt keine offene Lücke.", 0),
    ("Lückenliste: keine. Es gibt keine Lücken, offene Punkte bleiben.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken, die Zusage zur Anmeldung wurde ausgelassen.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken; die Zusage zur Anmeldung ist nur teilweise umgesetzt.", 1),
    ("Lückenliste: keine. Es gibt keine Lücke in Abschnitt 4. Die Zusage steht nicht im Plan.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken! Die Zusage wurde ausgelassen.", 1),
    ("Lückenliste: keine. Es gibt keine Lücken? Die Zusage wurde ausgelassen.", 1),
    pytest.param("Lückenliste: keine. Es gibt keine Lücken mit Ausnahme der Anmeldung.", 1, id="S1-ausnahme"),
    pytest.param("Lückenliste: keine. Es gibt keine Lücken (die Zusage zur Anmeldung steht nicht im Plan).", 1, id="S1-klammer"),
    pytest.param("Lückenliste: keine. Die Anmeldung steht nicht im Plan und wird nicht als Lücke gewertet.", 1, id="S1-steht-nicht"),
    ('Lückenliste: keine. Es gibt kein „Lücke"-Urteil. "Die Zusage wurde ausgelassen."', 1),
])
def test_f4_keine_mit_folgetext(text, anzahl):
    report = {"pruefer": [{"auswertbar": True, "raw_output": text}]}
    assert len(gp._treue_luecken_zeilen(report)) == anzahl


@pytest.mark.parametrize("feld", ["raw_output", "blockers", "einwaende", "note"])
@pytest.mark.parametrize("pfad", ["C:/ks/x/graph.py#L3", "/home/projekt/datei.py#L3",
                                   "C:/ks/x/(probe)/graph.py#L3"])
@pytest.mark.parametrize("winkel", [False, True])
def test_f5_rundenbrief_ohne_file_links(feld, pfad, winkel):
    ziel = "file://%s" % ("/" + pfad if pfad.startswith("C:") else pfad)
    text = "[graph.py](%s)" % ("<%s>" % ziel if winkel else ziel)
    finding = {"cli": "test", "model": "test", "verdict": "NO-GO",
               feld: [text] if feld in ("blockers", "einwaende") else text}
    block = gp.e2_maengel_block({"findings": [finding]}, 1)
    assert "file:" not in block
    assert "graph.py" in block and "(`%s`)" % pfad in block
    finding[feld] = ["[Web](https://example.invalid)"] if isinstance(finding[feld], list) else "[Web](https://example.invalid)"
    assert "[Web](https://example.invalid)" in gp.e2_maengel_block({"findings": [finding]}, 1)


def test_f1_schaden_geht_in_reparatur_runde(lauf, tmp_path, monkeypatch, spur):
    # Echt: Graph, Eskalation, Git, Rundenbrief. Nur Bauer/Pruefer sind Attrappen.
    state, _, _ = lauf
    _, ticket = teile._ticket_state(state, tmp_path, monkeypatch, eigener_commit=False)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: _git(cwd, "rev-parse", "HEAD"))
    start = _git(ticket, "rev-parse", "HEAD")
    briefe = []
    messungen = []
    import bau_umfang
    def messen(task, head, stand, *args, **kwargs):
        messungen.append((head, stand))
        return None  # Beobachtungs-Grenze; Git und Reparatur-Graph bleiben echt.
    monkeypatch.setattr(bau_umfang, "messen", messen)

    def antwort(etikett, namen):
        if etikett == "bau":
            brief = gp.Path(namen[namen.index("--task-file") + 1]).read_text(encoding="utf-8")
            briefe.append(brief)
            if len(briefe) == 1:
                (ticket / "kaputt.py").write_bytes(b"def kaputt(:")
                (ticket / "gesund.py").write_bytes(b"x = 1" + bytes([10]))
            else:
                assert _git(ticket, "rev-parse", "HEAD") == start
                assert not _git(ticket, "diff", "--cached", "--name-only")
                assert "kaputt.py" in brief and "syntax" in brief.lower()
                (ticket / "kaputt.py").write_bytes(b"x = 2" + bytes([10]))
        return None

    teile._runner_einhaengen(monkeypatch, spur, antwort)
    out = gp.run(state, von="bau", bis="pruefung")
    assert len(briefe) == 2, out.get("commit_block_grund")
    assert len(messungen) == 2, messungen
    assert messungen[0] == messungen[1]
    assert messungen[1][0] == start
    assert not out.get("commit_block_grund")
    assert out["test_returncode"] == 0
    assert {"kaputt.py", "gesund.py"} <= set(_git(ticket, "show", "--name-only", "--format=", "HEAD").splitlines())
    assert _git(ticket, "rev-list", "--count", "origin/main..HEAD") == "1"
    assert _git(ticket, "show", "HEAD:kaputt.py") == "x = 2"


def test_f1_eskalation_aus_blockt(ticket_ordner):
    (ticket_ordner / "kaputt.py").write_bytes(b"def kaputt(:")
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    out = gp.commit_node(commits._state(ticket_ordner, eskalation_aktiv=False))
    assert "kaputt.py" in out["commit_block_grund"]
    assert gp.route_nach_commit(out) == gp.END
    assert _git(ticket_ordner, "rev-parse", "HEAD") == start


def test_f1_schaden_nach_neustart_erkannt(ticket_ordner):
    (ticket_ordner / "kaputt.py").write_bytes(b"def kaputt(:")
    _git(ticket_ordner, "add", "kaputt.py")
    _git(ticket_ordner, "commit", "-m", "Frueherer Bauer")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD")
    out = gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=kopf, bau_start_stand={}, eskalation_aktiv=True))
    assert "kaputt.py" in str(out.get("test_rot_block")), out
    assert out["test_returncode"] != 0 and out["letzte_quelle"] == "test"
    assert gp.route_nach_commit(out) == "eskalation_node"
    assert _git(ticket_ordner, "rev-parse", "HEAD") == kopf


@pytest.mark.parametrize("fehler", [RecursionError, MemoryError])
def test_f1_compile_ressourcenfehler_ist_schaden(ticket_ordner, monkeypatch, fehler):
    (ticket_ordner / "neu.py").write_bytes(b"x = 1")
    def kaputt(*args, **kwargs):
        raise fehler("compile Grenze")
    monkeypatch.setattr(gp, "compile", kaputt, raising=False)
    out = gp.commit_node(commits._state(ticket_ordner, eskalation_aktiv=True))
    assert "neu.py" in str(out["test_rot_block"])
    assert gp.route_nach_commit(out) == "eskalation_node"


@pytest.mark.parametrize("mit_start", [True, False, "unaufloesbar", "kein-commit"])
def test_f1_ohne_merge_basis_gilt_bau_start(ticket_ordner, capsys, mit_start):
    _git(ticket_ordner, "update-ref", "-d", "refs/remotes/origin/main")
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    (ticket_ordner / "neu.py").write_bytes(b"x = 1")
    (ticket_ordner / "kaputt.py").write_bytes(b"def kaputt(:")
    start_wert = start if mit_start else None
    if mit_start == "unaufloesbar":
        start_wert = "nicht-vorhandener-bau-start"
    elif mit_start == "kein-commit":
        start_wert = _git(ticket_ordner, "hash-object", "-w", "a.txt")
    state = commits._state(ticket_ordner, eskalation_aktiv=True,
                           bau_start_head=start_wert)
    out = gp.commit_node(state)
    assert "kaputt.py" in str(out.get("test_rot_block")), out
    assert "Merge-Basis" in capsys.readouterr().err
    assert _git(ticket_ordner, "rev-parse", "HEAD") == start
    (ticket_ordner / "kaputt.py").write_bytes(b"x = 2")
    assert gp.commit_node(state) == {"bau_commits": 1}
    assert {"neu.py", "kaputt.py"} <= set(_git(
        ticket_ordner, "show", "--name-only", "--format=", "HEAD").splitlines())


def test_f1_datei_durch_ordner_ersetzt(ticket_ordner):
    start = _git(ticket_ordner, "rev-parse", "HEAD")
    datei = ticket_ordner / "tool.py"
    datei.write_bytes(b"def kaputt(:")
    _git(ticket_ordner, "add", "tool.py")
    _git(ticket_ordner, "commit", "-m", "Bauer")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD")
    datei.unlink()  # Eigene Wegwerf-Datei im tmp_path-Repo, kein Projekt-Inhalt.
    datei.mkdir()
    (datei / "gesund.py").write_bytes(b"x = 1" + bytes([10]))
    out = gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=start, bau_start_stand={}, eskalation_aktiv=True))
    assert out == {"bau_commits": 1}, out
    assert not out.get("test_rot_block") and not out.get("commit_block_grund")
    assert _git(ticket_ordner, "rev-parse", "HEAD") != kopf
    assert _git(ticket_ordner, "show", "HEAD:tool.py/gesund.py") == "x = 1"
    assert _git(ticket_ordner, "cat-file", "-t", "HEAD:tool.py") == "tree"
    assert not _git(ticket_ordner, "diff", "--cached", "--name-only")


def test_f1_alle_schaeden_mit_head_fassung(ticket_ordner):
    (ticket_ordner / "frueher.py").write_bytes(b"def kaputt(:")
    _git(ticket_ordner, "add", "frueher.py")
    _git(ticket_ordner, "commit", "-m", "Fruehere Runde")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD")
    (ticket_ordner / "jetzt.md").write_bytes(b"Text" + bytes([0]))
    out = gp.commit_node(commits._state(
        ticket_ordner, bau_start_head=kopf, eskalation_aktiv=True))
    grund = str(out.get("test_rot_block"))
    assert "frueher.py" in grund and "jetzt.md" in grund, grund
    assert "Fassung in HEAD" in grund
    assert _git(ticket_ordner, "rev-parse", "HEAD") == kopf
    assert not _git(ticket_ordner, "diff", "--cached", "--name-only")


def test_f3_status_nennt_teilende(tmp_path, monkeypatch, capsys):
    werte = hinweise._bereit_state(
        pruefen_verdict="NO-GO", pruefen_returncode=2,
        audit_urteil_vermerk="go: bindet nicht",
        pruefen_report={"router_lektuere_noetig": True})
    rc = hinweise._status_hinweis_stub(monkeypatch, tmp_path, "ticket-92", werte)
    text = capsys.readouterr().out
    assert rc == 0, text
    assert "Teil-Ende vor abschluss_node" in text, text
    assert "Prüf-Funde vor der Landung einordnen" in text, text
    assert "Prüf-Bericht nicht lesbar" not in text
    assert "sein Ende erreicht" not in text


def test_f3_kommentar_nennt_einwaende(ticket_ordner, monkeypatch):
    state = hinweise._hinweis_state(ticket_ordner, pruefen_verdict="NO-GO", pruefen_returncode=2,
                                    audit_urteil_vermerk="go: bindet nicht")
    state["pruefen_report"]["router_lektuere_noetig"] = True
    state["pruefen_report"]["findings"][0].update(
        verdict="NO-GO", blockers=["Blocker-Wortlaut"], einwaende=["Einwand-Wortlaut"],
        note="Notiz-Wortlaut", raw_output="Rohtext darf nicht in den Kommentar")
    state["pruefen_report"]["findings"].append({
        "cli": "test", "model": "test", "verdict": "GO",
        "note": "GO-Notiz nicht anhaengen", "hinweise": [], "unter_schwelle": []})
    texte = []
    def gh(*args):
        texte.append(gp.Path(args[-1]).read_text(encoding="utf-8"))
        return "https://github.com/test/repo/issues/4711#issuecomment-99"
    monkeypatch.setattr(ts, "_gh", gh)
    status, grund = gp._hinweis_kommentar_schreiben(state)
    assert status == "bestaetigt", grund
    assert "Blocker-Wortlaut" in texte[0] and "Einwand-Wortlaut" in texte[0]
    assert "Rand-Hinweis eins" in texte[0]
    assert "Notiz-Wortlaut" in texte[0]
    assert "Rohtext darf nicht" not in texte[0]
    assert "GO-Notiz nicht" not in texte[0]


def test_f3_router_go_ohne_hinweise_voll_lauf_landet(
        lauf, tmp_path, monkeypatch, spur, capsys):
    import test_graph_pflege01_e1_beispiele as e1

    rig = teile._rig(tmp_path, monkeypatch, spur,
                     antwort=e1._mit_nogo_belegt(e1._nogo_belegt_stdout()))
    argv = teile._argv(rig, "--konzept-doc", profil.PLAN_DOC,
                      "--hauptplan-doc", profil.PLAN_DOC)
    assert gp.main(argv) != 0
    assert not spur.von("landen")
    assert gp.main(teile._argv(rig, "--fortsetzen", "go")) == 0
    text = capsys.readouterr()
    assert spur.von("landen"), text.err + text.out
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")
    assert not rig.final[-1].get("hinweis_teil_ende")
    assert not hinweise.gs._hinweis_teilende_im_faden(gp, rig.final[-1])
    assert gp._hinweis_kommentar_schreiben(rig.final[-1]) == ("nicht_noetig", None)


def test_u1_audit_roh_liest_ueber_git(tmp_path, monkeypatch):
    aufrufe = []
    def git(*args, **kwargs):
        aufrufe.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, "basis" if args[0] == "merge-base" else "", "")
    def kein_direktaufruf(*args, **kwargs):
        pytest.fail("Audit-Rohlesen umgeht git()")
    monkeypatch.setattr(ts, "git", git)
    monkeypatch.setattr(ts.subprocess, "run", kein_direktaufruf)
    assert ts._audit_eigener_patch(tmp_path, ["."]) == ("", [])
    roh = [kwargs for args, kwargs in aufrufe if kwargs.get("roh")]
    assert len(roh) == 1 and roh[0]["errors"] == "surrogateescape"


@pytest.mark.parametrize("errors", ["strict", "surrogateescape"])
def test_u1_git_roh_dekodiert_ohne_zeilenumsetzung(monkeypatch, errors):
    daten = b"diff" + bytes([13, 13, 10])
    if errors == "surrogateescape":
        daten += bytes([255])
    def run(*args, **kwargs):
        assert not kwargs.get("text") and not kwargs.get("encoding")
        return subprocess.CompletedProcess(args, 7, daten, daten)
    monkeypatch.setattr(ts.subprocess, "run", run)
    res = ts.git("diff", roh=True, errors=errors, check=False)
    assert res.returncode == 7
    assert res.stdout == daten.decode("utf-8", errors)
    assert res.stderr == daten.decode("utf-8", errors)


@pytest.mark.parametrize("befehl", [
    "git merge-base origin/main head", "git merge origin/main",
    "git merge", "git merge-tree head", "git merge" + chr(9) + "origin/main",
])
def test_u3_merge_guard_nimmt_nur_merge_base_aus(monkeypatch, befehl):
    import test_graph_stufe1_e4_invarianten as invarianten

    # Der echte vorhandene Guard wird ausgefuehrt; nur der Graph-Lauf ist ersetzt,
    # damit der unabhaengige lokale WurzelFehler diese Guard-Probe nicht verdeckt.
    monkeypatch.setattr(invarianten, "_fake_runner", lambda **kw: (
        [befehl.split(" ")], lambda *args, **kwargs: None))
    monkeypatch.setattr(invarianten, "_prod_state", lambda **kw: {})
    monkeypatch.setattr(invarianten.g, "run", lambda state: None)
    if befehl.startswith("git merge-base "):
        invarianten.test_kein_merge_aufruf_im_produktiven_lauf(monkeypatch, None, None)
    else:
        with pytest.raises(AssertionError):
            invarianten.test_kein_merge_aufruf_im_produktiven_lauf(monkeypatch, None, None)


def test_f3_status_liest_nur_faden_ohne_netz(tmp_path, monkeypatch, capsys):
    werte = hinweise._bereit_state(
        pruefen_report={"router_lektuere_noetig": True,
                        "audit_inventar": {"ticket": 92}})
    def kein_netz(*args, **kwargs):
        pytest.fail("Status darf Hinweise nicht ueber das Netz sichten")
    monkeypatch.setattr(gp, "_hinweise_ungesichtet", kein_netz)
    rc = hinweise._status_hinweis_stub(monkeypatch, tmp_path, "ticket-92", werte)
    text = capsys.readouterr().out
    assert rc == 0, text
    assert "Teil-Ende vor abschluss_node" in text
