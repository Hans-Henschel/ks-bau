"""B′6.9 Tests 51/52/54: echte Wegwerf-Repos, kein Graph-/Modell-Lauf.

Faengt Wurzel-/Zweiglogik und Test-Pruefziffern, nicht echte Hosts oder Export B′7.
60s Git-Zeitgrenze aus dem gemeinsamen Wegwerf-Helfer, nur Haengerschutz.
"""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import graph_prototype_w_graph2 as g
import graph_starter as starter
import gate_vorflug as gv
from start_hilfe import verborgen_kwargs
from tests.test_wurzeln_ticket_papier import welt as _welt, baum, repo, git, echt_run

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert die Wegwerf-Git-Helfer, die je Test echte Git-Repos als Kindprozess starten, weil Wurzel- und Zweiglogik nur an echten Git-Baeumen belegt ist",
    zustaendig="W-KSBAU-6-B6",
)

welt = _welt


@pytest.mark.parametrize("fall", ["lesen", "neuer_plan", "fehlt", "wurzelfehler", "ohne_plan"])
def test_vorflug_findet_plan_im_papier_ordner(welt, monkeypatch, fall):
    """Faengt falsche Vorflug-Wurzel und rohe Wurzelfehler, nicht Graph-Start."""
    if fall not in ("wurzelfehler", "ohne_plan"):
        baum(welt.haupt, welt.papier)
        (welt.papier / "plan.md").write_text("# Papierplan\n", encoding="utf-8")
    monkeypatch.setattr(starter, "REPO_ROOT", str(welt.ticket))
    flags = [] if fall == "ohne_plan" else ["--plan-doc", "plan.md"]
    if fall == "neuer_plan":
        flags = ["--plan-doc", "neu.md", "--plan-auftrag", "auftrag.md"]
    if fall == "fehlt":
        flags = ["--plan-doc", "fehlt.md"]
    args = starter.build_parser().parse_args(flags)
    fehler = starter._vorflug_plan_docs(args)
    if fall == "wurzelfehler":
        assert fehler is not None
        assert "Ticket-Papier" in fehler
        assert "Abbruch vor dem Graph-Start." in fehler
    elif fall == "fehlt":
        assert fehler is not None
        assert f"(Wurzel {g.plan_wurzel({'workspace_root': str(welt.ticket)})})" in fehler
    else:
        assert fehler is None, fehler


@pytest.mark.parametrize("plan_auftrag", [False, True])
def test_auftrag_hinweis_findet_plan_im_papier_ordner(
        welt, monkeypatch, capsys, plan_auftrag):
    """Faengt falsche Hinweis-Wurzel und falsches 'noch nicht pruefbar', nicht Graph-Start."""
    import brief_preflight
    baum(welt.haupt, welt.papier)
    doc = "BAUPLAN_x.md"
    papier = welt.papier / doc
    papier.write_text("# Papierplan\n", encoding="utf-8")
    assert not (welt.ticket / doc).exists()
    monkeypatch.setattr(starter, "REPO_ROOT", str(welt.ticket))
    gesehen = []

    def pruefen(cmd):
        gesehen.append(cmd)
        return 0

    monkeypatch.setattr(brief_preflight, "main", pruefen)
    flags = ["--plan-doc", doc, "--build-task-file", str(welt.ticket / "auftrag.md")]
    if plan_auftrag:
        flags += ["--plan-auftrag", "plan_auftrag.md"]
    args = starter.build_parser().parse_args(flags)
    args.welle_id = "ticket-9102"
    args.set_id = "ticket-9102"
    starter._hinweis_auftrag_self_check(args, {"laeuft": ["bau"]})
    out = capsys.readouterr().out
    assert "noch nicht pruefbar" not in out
    assert len(gesehen) == 1
    cmd = gesehen[0]
    assert Path(cmd[cmd.index("--plan-papier") + 1]) == papier
    assert Path(cmd[cmd.index("--plan-papier") + 1]).is_file()
    assert cmd[cmd.index("--plan-doc") + 1] == doc
    assert cmd[cmd.index("--repo-root") + 1] == str(welt.ticket)
    assert cmd[cmd.index("--main-root") + 1] == str(welt.ticket)
    assert "Auftrag: self-check OK." in out


def test_vorflug_weist_papier_eines_anderen_tickets_ab(welt, monkeypatch):
    """Faengt fremdes Ticket-Papier ueber KS_PAPIER_ROOT, nicht ordnerfremdes Papier ohne Ticket-Zweig."""
    git(welt.haupt, "worktree", "add", "-b", "ticket/9101-x", str(welt.papier))
    (welt.papier / "plan.md").write_text("# Fremder Plan\n", encoding="utf-8")
    monkeypatch.setattr(starter, "REPO_ROOT", str(welt.ticket))
    monkeypatch.setenv("KS_PAPIER_ROOT", str(welt.papier))
    args = starter.build_parser().parse_args(["--plan-doc", "plan.md"])
    fehler = starter._vorflug_plan_docs(args)
    assert fehler is not None
    assert "9101" in fehler and "9102" in fehler
    assert "Abbruch vor dem Graph-Start." in fehler


@pytest.mark.parametrize("schutz", ["regel", "bau"])
@pytest.mark.parametrize("wurzelfehler", [False, True])
def test_vorflug_schutz_liest_plan_im_papier_ordner(
        welt, monkeypatch, schutz, wurzelfehler):
    """Faengt still uebersprungenes Papier und falsche Bau-Bindung, nicht h4-Go."""
    if not wurzelfehler:
        baum(welt.haupt, welt.papier)
        (welt.papier / "plan.md").write_text(
            "# Plan\n<!-- reno:dateien -->\n- AGENTS.md\n<!-- /reno:dateien -->\n",
            encoding="utf-8")
    monkeypatch.setattr(starter, "REPO_ROOT", str(welt.ticket))
    flags = ["--plan-doc", "plan.md"]
    if schutz == "bau":
        auftrag = welt.ticket / "auftrag.md"
        # Die Bindungs-Grammatik bleibt echt; zusaetzlich die uebergebene Wurzel pruefen.
        auftrag.write_text(
            "<!-- reno:dateien -->\n- " + (welt.papier / "plan.md").as_posix()
            + "\n<!-- /reno:dateien -->\n", encoding="utf-8")
        flags += ["--build-task-file", str(auftrag)]
    args = starter.build_parser().parse_args(flags)
    if schutz == "bau" and not wurzelfehler:
        import plan_bindung
        echtes_urteil = plan_bindung.urteil
        def urteil_mit_wurzelbeleg(wurzel, text, docs):
            assert Path(wurzel) == welt.papier
            return echtes_urteil(wurzel, text, docs)
        monkeypatch.setattr(plan_bindung, "urteil", urteil_mit_wurzelbeleg)
    pruefen = (starter._vorflug_regel_draft if schutz == "regel"
               else starter._vorflug_bau_auftrag_plan)
    fehler = pruefen(args, {"laeuft": ["bau"]})
    assert fehler is not None
    if wurzelfehler:
        assert "Ticket-Papier" in fehler
        assert "Abbruch vor dem Graph-Start." in fehler
    else:
        assert ("Draft" if schutz == "regel" else "gebundene Plan-Papier") in fehler


@pytest.mark.parametrize("fall", ["relativ", "absolut", "code", "beide", "fehlt", "wurzelfehler"])
def test_audit_start_findet_plan_im_papier_ordner(welt, monkeypatch, fall):
    """Faengt Audit-Root-Ausbruch und Handweg-Verlust, nicht echte Pruefer/gh."""
    import gegencheck as gc
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    if fall != "wurzelfehler":
        baum(welt.haupt, welt.papier)
        if fall != "code":
            (welt.papier / "plan.md").write_text("# Papierplan\n", encoding="utf-8")
    if fall in ("code", "beide", "wurzelfehler"):
        (welt.ticket / "plan.md").write_text("# Codeplan\n", encoding="utf-8")
    git(welt.ticket, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setattr(gc, "_HERE", welt.ticket / "scripts")
    # Einzige externe Audit-Grenze: keine echten Issue-Kommentare lesen.
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    doc = str(welt.papier / "plan.md") if fall == "absolut" else "plan.md"
    if fall == "code":
        # V7: Handweg verlangt explizite absolute Code-Pfade, keinen Existenz-Fallback.
        doc = str(welt.ticket / "plan.md")
    if fall == "fehlt":
        doc = "fehlt.md"
    args = SimpleNamespace(pruef_art="audit", bau_modell="claude-opus-5-5",
                           audit_ticket="9102", audit_plan_doc=[doc],
                           audit_workspace_root=str(welt.ticket))
    pairing = [("opencode", "openai/gpt-6.1-sol")]
    if fall in ("fehlt", "wurzelfehler"):
        with pytest.raises(pz.PruefZeilenFehler) as fehler:
            gc._audit_start(args, "papierprobe", pairing)
        if fall == "wurzelfehler":
            assert "Ticket-Papier" in str(fehler.value)
        else:
            # V7: Vertragskorrektur, keine Gruen-Reparatur: plan_stand liest
            # fehlende Dateien vor dem Fingerabdruck und meldet 'nicht lesbar'.
            assert "nicht lesbar" in str(fehler.value)
            assert str(welt.papier / doc) in str(fehler.value)
        return
    lauf = gc._audit_start(args, "papierprobe", pairing)
    basis = welt.ticket if fall == "code" else welt.papier
    fp, paare = pz.plan_stand(basis, ["plan.md"])
    assert lauf.daten["fingerabdruck"] == fp
    assert lauf.daten["plan_paare"] == [list(p) for p in paare]


def test_audit_handweg_braucht_keinen_papier_ordner(welt, monkeypatch):
    """Faengt den Abbruch absoluter Code-Papiere ohne Ticket-Papier-Ordner."""
    import gegencheck as gc
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    (welt.ticket / "plan.md").write_text("# Handplan\n", encoding="utf-8")
    git(welt.ticket, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setattr(gc, "_HERE", welt.ticket / "scripts")
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    args = SimpleNamespace(pruef_art="audit", bau_modell="claude-opus-5-5",
                           audit_ticket="9102",
                           audit_plan_doc=[str(welt.ticket / "plan.md")],
                           audit_workspace_root=str(welt.ticket))
    lauf = gc._audit_start(args, "handweg", [("opencode", "openai/gpt-6.1-sol")])
    fp, paare = pz.plan_stand(welt.ticket, ["plan.md"])
    assert lauf.daten["fingerabdruck"] == fp
    assert lauf.daten["plan_paare"] == [list(p) for p in paare]
    assert not welt.papier.exists()


def test_testreihe_ohne_geerbten_papier_ort(tmp_path):
    """Faengt geerbtes KS_PAPIER_ROOT beim Laden, nicht weitere Orts-Variablen."""
    # V1: Kindprozess prueft den echten conftest-Ladezeitpunkt, ohne Elternzustand.
    # 60 s wie Git-Helfer dieser Datei: Haengerschutz, keine Synchronisation.
    papier = tmp_path / "leeres_papier"
    papier.mkdir()
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run(
        [sys.executable, "-B", "-c",
         "import os, runpy, sys; runpy.run_path(sys.argv[1]); "
         "assert 'KS_PAPIER_ROOT' not in os.environ, 'geerbter Papier-Ort'",
         str(root / "tests/conftest.py")],
        cwd=root, env={**os.environ, "KS_PAPIER_ROOT": str(papier)},
        capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert out.returncode == 0, out.stdout + out.stderr


def test_audit_weicht_nie_still_auf_codeplan_aus(welt, monkeypatch):
    """Fehlendes relatives Papier bleibt laut, auch wenn ein Codeplan existiert."""
    import gegencheck as gc
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    baum(welt.haupt, welt.papier)
    (welt.ticket / "plan.md").write_text("# Nur Codeplan\n", encoding="utf-8")
    git(welt.ticket, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setattr(gc, "_HERE", welt.ticket / "scripts")
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    args = SimpleNamespace(pruef_art="audit", bau_modell="claude-opus-5-5",
                           audit_ticket="9102", audit_plan_doc=["plan.md"],
                           audit_workspace_root=str(welt.ticket))
    with pytest.raises(pz.PruefZeilenFehler) as fehler:
        gc._audit_start(args, "kein_codeplan", [("opencode", "openai/gpt-6.1-sol")])
    assert "nicht lesbar" in str(fehler.value)
    assert str(welt.papier / "plan.md") in str(fehler.value)


@pytest.mark.parametrize("lesefehler", ["zugriff", "encoding"])
@pytest.mark.parametrize("vorflug", ["plan", "bau", "regel"])
def test_vorflug_meldet_unlesbare_git_datei(welt, monkeypatch, lesefehler, vorflug):
    """Git-Lesefehler werden Vorflug-Meldungen; keine echte Windows-Dateisperre."""
    baum(welt.haupt, welt.papier)
    monkeypatch.setattr(starter, "REPO_ROOT", str(welt.ticket))
    auftrag = welt.ticket / "auftrag.md"
    auftrag.write_text("# Bauauftrag\n", encoding="utf-8")
    args = starter.build_parser().parse_args(
        ["--plan-doc", "plan.md", "--build-task-file", str(auftrag)])
    echt_lesen = Path.read_text
    ursache = (PermissionError("Git-Datei gesperrt") if lesefehler == "zugriff"
               else UnicodeDecodeError("utf-8", b"\xff", 0, 1, "Git-Datei unlesbar"))

    def lesen(pfad, *args, **kwargs):
        if pfad == welt.ticket / ".git":
            raise ursache
        return echt_lesen(pfad, *args, **kwargs)

    # Nur die Dateisystemgrenze ersetzen; Graph-Aufloesung und Vorflug bleiben echt.
    monkeypatch.setattr(Path, "read_text", lesen)
    if vorflug == "plan":
        fehler = starter._vorflug_plan_docs(args)
    else:
        pruefen = (starter._vorflug_bau_auftrag_plan if vorflug == "bau"
                   else starter._vorflug_regel_draft)
        fehler = pruefen(args, {"laeuft": ["bau"]})
    assert fehler is not None
    assert str(ursache) in fehler
    assert "Abbruch vor dem Graph-Start." in fehler
    # V7: Zwei Pruefer empfehlen nur den Meldungsvertrag zu pruefen;
    # __cause__ ist ein Umsetzungsdetail, die Meldungs-Pruefungen bleiben.


@pytest.mark.parametrize("aenderung", ["papier_entfernt", "papier_zweig", "ticket_zweig"])
def test_plan_cache_prueft_geaenderten_git_zustand(welt, aenderung):
    """Audit Runde 2: faengt veralteten Erfolg, nicht parallele Aenderungen beim Lesen."""
    baum(welt.haupt, welt.papier)
    state = {"workspace_root": str(welt.ticket)}
    assert Path(g.plan_wurzel(state)) == welt.papier
    if aenderung == "papier_entfernt":
        welt.papier.rename(welt.papier.with_name("verschoben"))
    else:
        root = welt.papier if aenderung == "papier_zweig" else welt.ticket
        git(root, "checkout", "-b", "anderer-zweig")
    with pytest.raises(g._wurzeln.WurzelFehler):
        g.plan_wurzel(state)


def test_plan_alt_braucht_keinen_git_prozess(welt, monkeypatch):
    """Audit Runde 2: reine Alt-Adressen duerfen fremde Prozess-Fakes nicht treffen."""
    alt = baum(welt.haupt, welt.ort / "alt/9102")
    def verboten(*args, **kwargs):
        pytest.fail("Alt-Plan-Adresse darf keinen Git-Prozess starten")
    monkeypatch.setattr(g.subprocess, "run", verboten)
    assert Path(g.plan_wurzel({"workspace_root": str(alt)})) == alt


def test_plan_nicht_existierendes_werkstueck_bleibt_adresse(tmp_path, monkeypatch):
    """FK2-Bestand: faengt neue Existenzpflicht, nicht spaetere Plan-Lesefehler."""
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    ziel = str(tmp_path / "werkstueck")
    assert g.plan_wurzel({"workspace_root": ziel}) == ziel


def test_plan_umgebungsziel_nach_erfolg_entfernt_bleibt_laut(tmp_path, monkeypatch):
    """Faengt veraltete Umgebungs-Erfolge, nicht Aenderungen zwischen Pruefung und Lesen."""
    papier = tmp_path / "papier"
    papier.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    state = {"workspace_root": str(tmp_path)}
    assert Path(g.plan_wurzel(state)) == papier
    papier.rename(tmp_path / "verschoben")
    with pytest.raises(g._wurzeln.WurzelFehler):
        g.plan_wurzel(state)


@pytest.mark.parametrize("fall", list("abcdef"))
def test_plan_wurzel_ks_bau_ticket_ist_papier_ordner_test_basis_ist_ticket_ordner(
        welt, monkeypatch, capsys, fall):
    """51: getrennte Wurzeln, laute Fehler, Starter und nur erfolgreiche Aufloesung merken."""
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    if fall not in ("b", "d"):
        baum(welt.haupt, welt.papier)
    state = {"workspace_root": str(welt.ticket)}
    if fall == "b":
        alt = baum(welt.haupt, welt.ort / "alt/9102")
        state["workspace_root"] = str(alt)
        assert Path(g.plan_wurzel(state)) == alt
        assert Path(g.plan_test_basis(state)) == alt
    elif fall == "d":
        for _ in range(2):
            with pytest.raises(g._wurzeln.WurzelFehler):
                g.plan_wurzel(state)
    elif fall == "f":
        calls = []
        echt = echt_run
        def protokoll(cmd, **kwargs):
            calls.append(cmd)
            return echt(cmd, **kwargs)
        monkeypatch.setattr(g._wurzeln.subprocess, "run", protokoll)
        g.plan_wurzel(state)
        g.plan_wurzel(state)
        assert len(calls) <= 5
    else:
        if fall in ("c", "e"):
            monkeypatch.setattr(g, "REPO_ROOT", welt.ticket)
            state["plan_im_steuerordner"] = True
        if fall == "e":
            args = starter.build_parser().parse_args(["--workspace-root", str(welt.ticket)])
            args.welle_id = "TEST-9102"
            args.set_id = "ticket-9102"
            cmd = starter._graph_kommando(args)
            assert "--plan-im-steuerordner" in cmd
            flags = ["--workspace-root", cmd[cmd.index("--workspace-root") + 1],
                     "--plan-im-steuerordner", "--welle-id", "TEST-9102",
                     "--set-id", "ticket-9102"]
            state = vars(g._build_arg_parser().parse_args(flags))
        assert Path(g.plan_wurzel(state)) == welt.papier
        assert Path(g.plan_test_basis(state)) == welt.ticket
    assert capsys.readouterr() == ("", "")


def test_beispiel_block_liest_plan_im_papier_und_testdatei_im_ticket_ordner(welt):
    """52: dieselbe Wurzel fuer Papier und Test wuerde eine falsche Pruefziffer liefern."""
    baum(welt.haupt, welt.papier)
    tests = welt.ticket / "tests/test_probe.py"
    tests.parent.mkdir()
    tests.write_text("def test_probe():\n    assert True\n", encoding="utf-8")
    ziffer = gv._beispiel_ziffer(tests.read_text(encoding="utf-8"))
    text = ("# Plan\n\n### Beispiele zur Abnahme\n\n1. Ein Beispiel.\n\n"
            f"**Test:** tests/test_probe.py · Prüfziffer {ziffer}\n")
    (welt.papier / "plan.md").write_text(text, encoding="utf-8")
    state = {"workspace_root": str(welt.ticket)}
    blocks = g._beispiel_plan_bloecke(g.plan_wurzel(state), ["plan.md"],
                                     basis_ordner=str(welt.ticket))
    assert len(blocks) == 1
    assert blocks[0][1]["test_zeilen"][0]["abweichung"] is None
    assert g._beispiel_lauf_erkennen(g.plan_wurzel(state), ["plan.md"], None,
                                    test_basis=g.plan_test_basis(state))


@pytest.mark.parametrize("fall", ["alt", "fremd", "haupt", "steuer", "umgebung"])
def test_plan_leser_ohne_papier_ordner_unveraendert(welt, monkeypatch, fall):
    """54: Nicht-ks-bau bleibt unveraendert; gesetztes papier_root gewinnt."""
    import holdout_probe as h
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    root = welt.haupt
    if fall == "alt":
        root = baum(welt.haupt, welt.ort / "alt/9102")
    elif fall == "fremd":
        root = repo(welt.ort / "fremd/9102")
    state = {"workspace_root": str(root)}
    if fall == "steuer":
        monkeypatch.setattr(g, "REPO_ROOT", welt.haupt)
        state["plan_im_steuerordner"] = True
    if fall == "umgebung":
        monkeypatch.setenv("KS_PAPIER_ROOT", str(welt.ort))
        assert Path(g.plan_wurzel(state)) == welt.ort
        return
    assert Path(g.plan_wurzel(state)) == root
    (root / "plan.md").write_text("Alttext", encoding="utf-8")
    git(root, "add", "plan.md")
    git(root, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
        "commit", "-m", "Plan")
    hinweise = []
    assert h._lies_papiere(root, "HEAD", ["plan.md"], hinweise) == (
        [("plan.md", "Alttext")], "ausgangs_commit")
    assert hinweise == []


def test_plan_wurzel_relative_arbeits_wurzel_wie_vorher(tmp_path, monkeypatch):
    """B'6.9 Queue-Lauf: relative Arbeits-Wurzel '.' brach plan_wurzel mit WurzelFehler.

    Faengt: relative Wurzel bricht plan_wurzel. Faengt nicht: andere relative
    Aufrufer von papier_basis ausserhalb des Graphen.
    """
    baum_ohne_papier = tmp_path / "kein_ticket"
    baum_ohne_papier.mkdir()
    monkeypatch.chdir(baum_ohne_papier)
    for k in g._wurzeln.ENV_PAPIER_ROOT:
        monkeypatch.delenv(k, raising=False)
    state = {"workspace_root": "."}
    assert g.plan_wurzel(state) == "."
    assert g.plan_test_basis(state) == "."
