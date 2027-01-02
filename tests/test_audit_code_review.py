"""#3236 E9.3/E9.4: echte Konsumenten, nur Modell/GitHub an der Grenze ersetzt."""
import copy
import json
import io
from contextlib import redirect_stdout, redirect_stderr
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

import audit_code_review as cr
import cli_adapter as ca
import gegencheck as gc
import pruef_zeilen as pz
from start_hilfe import flags_verborgen, verborgen_kwargs
import ticket_sitzung as ts

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Baeume sowie Graph- und Hand-Verbraucher bis zum "
    "gemeinsamen Audit-Abschluss; nur Modellprozesse und GitHub sind ersetzt.",
    zustaendig="#3236 / #3392",
)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=30,
                          **verborgen_kwargs()).stdout.strip()


@pytest.fixture
def werk(tmp_path, monkeypatch):
    # 30 s nur Git-Systemgrenze; Modelle werden nie als Kindprozess gestartet.
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "plan.md").write_text("# Testplan\n", encoding="utf-8")
    (tmp_path / "code.py").write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "basis")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    (tmp_path / "code.py").write_text("x = 2\n", encoding="utf-8")
    _git(tmp_path, "commit", "-am", "bau")
    # Steuerordner der hermetischen Handweg-Testwelt.
    monkeypatch.setattr(gc, "_HERE", tmp_path / "scripts")
    monkeypatch.setattr(cr, "SKRIPTE", tmp_path / "scripts")
    return tmp_path, cr.kontext(tmp_path, "3392", "laufprobe", ["plan.md"])


def _event(text, *, parent="forked-command-code-review", agent="review"):
    return json.dumps(dict(type="assistant", parent_tool_use_id=parent,
                           session_id="sitzung", agent_id=agent,
                             message={"content": [{"type": "text", "text": text}]}))


def _s39_kommentar(daten):
    daten["quellen"] = {"code-review": dict(
        status="erfolgreich", bericht="cr.md", fund_ids=[])}
    daten["abgeschlossen"] = True
    return {"body": pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=[("pruefer", "GO")],
        fundstelle="cr.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])}


@pytest.mark.parametrize("fremde_art", ["neue_datei", "gleiche_datei"])
def test_s39_fremder_main_commit_rebase_bleibt_geprueft(werk, fremde_art):
    """#3236 E9.4: Nachbar test_e9_bau_aktualitaet_getrennt_von_papiernachtrag
    aendert nur Papier; hier darf fremder Code auf main kein neues Audit erzwingen."""
    repo, daten = werk
    if fremde_art == "gleiche_datei":
        _git(repo, "checkout", "-b", "vorbereitet", "origin/main")
        (repo / "code.py").write_text("x = 1\na = 0\nb = 0\nfremd = 1\n", encoding="utf-8")
        _git(repo, "commit", "-am", "gemeinsame Basis mit Kontext")
        _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        (repo / "code.py").write_text("x = 2\na = 0\nb = 0\nfremd = 1\n", encoding="utf-8")
        _git(repo, "commit", "-am", "eigener Patch")
        daten = cr.kontext(repo, "3392", "laufprobe", ["plan.md"])
    kommentar = _s39_kommentar(daten)
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    _git(repo, "checkout", "-b", "fremd", "origin/main")
    if fremde_art == "gleiche_datei":
        (repo / "code.py").write_text("x = 1\na = 0\nb = 0\nfremd = 2\n", encoding="utf-8")
    else:
        (repo / "fremd.py").write_text("fremd = True\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fremde Arbeit")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", ticket)
    _git(repo, "rebase", "origin/main")
    assert _git(repo, "rev-parse", "HEAD") != daten["kopf"]
    assert ts._audit_baum(repo, ["."]) == daten["baum"]
    assert ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar]) == []


def test_s39_konfliktloesung_aendert_eigenen_patch_sperrt(werk):
    """#3236 E9.4: Nachbar test_s39_fremder_main_commit_rebase_bleibt_geprueft
    hat keinen Konflikt; hier veraendert dessen Loesung die eigene Code-Zeile."""
    repo, daten = werk
    kommentar = _s39_kommentar(daten)
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    _git(repo, "checkout", "-b", "fremd", "origin/main")
    (repo / "code.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "commit", "-am", "fremde Zeile")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", ticket)
    # H6: 30 s Git-Systemgrenze wie _git(); echter Konflikt ist der Pruefstoff.
    konflikt = subprocess.run(["git", "-C", str(repo), "rebase", "origin/main"],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
        **verborgen_kwargs())
    assert konflikt.returncode != 0
    (repo / "code.py").write_text("x = 4\n", encoding="utf-8")
    _git(repo, "add", "code.py")
    _git(repo, "-c", "core.editor=true", "rebase", "--continue")
    assert ts._audit_baum(repo, ["."]) != daten["baum"]
    assert any("Baum" in m for m in ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar]))


def test_s39_neuer_eigener_commit_sperrt(werk):
    """#3236 E9.4: Nachbar test_e9_bau_aktualitaet_getrennt_von_papiernachtrag
    laesst Code uncommittiert; hier veraendert ein neuer eigener Commit den Patch."""
    repo, daten = werk
    kommentar = _s39_kommentar(daten)
    (repo / "code.py").write_text("x = 5\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigener Nachbau")
    assert ts._audit_baum(repo, ["."]) != daten["baum"]
    assert any("Baum" in m for m in ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar]))


@pytest.mark.parametrize("committen", [False, True])
def test_r12_nur_einrueckung_aendert_audit_patch(werk, committen):
    """#3236 E9.4: Nachbar test_s39_neuer_eigener_commit_sperrt aendert
    einen Zahlenwert; nur dieser Fall faengt ignorierten Python-Leerraum."""
    repo, _ = werk
    code = "def f(flag):\n    if flag:\n        return 2\n    return 3\n"
    (repo / "code.py").write_text(code, encoding="utf-8")
    _git(repo, "commit", "-am", "vor Audit")
    daten = cr.kontext(repo, "3392", "einrueckung", ["plan.md"])
    kommentar = _s39_kommentar(daten)
    (repo / "code.py").write_text(
        code.replace("    return 3", "        return 3"), encoding="utf-8")
    if committen:
        _git(repo, "commit", "-am", "nur Einrueckung")
    assert ts._audit_baum(repo, ["."]) != daten["baum"]
    assert any("Baum" in m for m in ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar]))


@pytest.mark.parametrize("art", ["commit", "arbeitsbaum", "index", "neu", "papier"])
def test_r12_entfaellt_ohne_inventar_prueft_eigenen_code_patch(werk, art):
    """#3236 E9.4: Nachbar test_entfaellt_nur_mit_grund_und_ohne_audit
    prueft nur Kommentar/Grund; hier wird Code-Bau ohne jeden Audit erkannt."""
    repo, _ = werk
    if art == "papier":
        _git(repo, "reset", "--hard", "origin/main")
        (repo / "plan.md").write_text("# Papiernachtrag\n", encoding="utf-8")
        _git(repo, "commit", "-am", "nur Papier")
    elif art == "neu":
        _git(repo, "reset", "--hard", "origin/main")
        (repo / "neu.py").write_text("neu = 1\n", encoding="utf-8")
    elif art in ("arbeitsbaum", "index"):
        _git(repo, "reset", "--hard", "origin/main")
        (repo / "code.py").write_text("x = 3\n", encoding="utf-8")
        if art == "index":
            _git(repo, "add", "code.py")
    maengel = ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nentfällt, weil nur Stand-Nachzug\n", [])
    if art == "papier":
        assert maengel == []
    else:
        assert any("Code-Bau ohne Audit-Inventar" in m for m in maengel)


@pytest.mark.parametrize("vertrag", [None, "E9-ARBEITSBAUM-v2", "E9-TICKET-PATCH-v3"])
def test_s39_alter_abdruckvertrag_verlangt_neues_audit(werk, vertrag):
    """#3236 E9.4: Nachbar test_s39_neuer_eigener_commit_sperrt veraendert Code;
    hier sperrt allein der veraltete Vertrag, selbst bei gleichem Hashwert."""
    repo, daten = werk
    if vertrag is None:
        del daten["baum_vertrag"]
    else:
        daten["baum_vertrag"] = vertrag
    kommentar = _s39_kommentar(daten)
    assert any("veraltet" in m and "neues Audit" in m for m in ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar]))


def test_s16_header_nur_am_zeilenanfang(monkeypatch):
    """Nachbar test_gh_audit_header_auch_bei_fehler_ohne_seitenverlust:
    dort fehlt HTTP im JSON-Kommentar; hier zerstoerte der Strip Seite 1."""
    header = "HTTP/2 200 OK\r\nContent-Type: application/json\r\n\r\n"
    seiten = [[{"body": "Fehler HTTP/2 403"}], [{"body": "zweite Seite"}]]
    roh = "[" + header + json.dumps(seiten[0]) + ",\n" + header + json.dumps(seiten[1]) + "]"
    monkeypatch.setattr(ts.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout=roh, stderr="", returncode=0))
    assert json.loads(ts._gh("api", "test", "--include", "--slurp")) == seiten


@pytest.mark.parametrize("beleg", ["behoben: betroffen", "behoben · Prüfbeleg"])
def test_s14_s17_a_beleg_ohne_falsche_sperre(werk, beleg):
    """Nachbar test_zwei_automatische_lauefe_behalten_nogo_fund_trotz_cr_ausfall:
    dort fehlen 'betroffen' und der Feldtrenner im Beleg."""
    _, daten = werk
    daten["quellen"] = {"code-review": dict(
        status="erfolgreich", bericht="cr.md", fund_ids=["cr-laufprobe-1"])}
    body = pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=[("pruefer", "GO")],
        fundstelle="cr.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])
    assert pz.audit_fund_abgleich([{"body": body}], "3392",
        "code-review · cr-laufprobe-1 · A · " + beleg)[0] == []


@pytest.mark.parametrize("beleg,gueltig", [
    ("scripts/pruef_zeilen.py:240", True), ("commit abcdef1234", True),
    ("https://github.com/Hans-Henschel/kalter-stern/issues/3639#issuecomment-1", True),
    ("widersprochen", False), ("", False), ("12:30", False), ("Beleg:5", False),
])
def test_gegenposition_mit_beleg_ist_gueltig_ohne_beleg_mangel(werk, beleg, gueltig):
    """Nachbar test_s14_s17_a_beleg_ohne_falsche_sperre prueft A, nicht G.
    Faengt: G wird als unlesbar verworfen bzw. ohne Fundstelle akzeptiert.
    """
    _, daten = werk
    fid = "gc-%s-r1-s0-v1-1" % daten["lauf"]
    daten["quellen"] = {"cli/modell": dict(status="erfolgreich", bericht="gc.md", fund_ids=[fid])}
    body = pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=[("pruefer", "GO")],
        fundstelle="gc.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])
    maengel, inventare = pz.audit_fund_abgleich(
        [{"body": body}], daten["ticket"], "cli/modell · %s · G · %s" % (fid, beleg))
    assert len(inventare) == 1
    if gueltig:
        assert maengel == []
    else:
        assert any("G ohne Beleg der Gegenposition" in m for m in maengel)


def test_s8_inventar_und_patch_urteil_verlustfrei(werk, issue):
    """Nachbar test_zwei_automatische_lauefe_behalten_nogo_fund_trotz_cr_ausfall
    nutzt keine @-Werte; hier veraenderte Zitat-Schutz das Inventar beim Lesen."""
    _, daten = werk
    daten["quellen"] = {"cli/model@version": dict(
        status="ausfall", bericht="bericht.md", fund_ids=[],
        grund="fail user@host", akte="Schreibversuch user@host fehlgeschlagen")}
    urteile = [("model@version", "AUSFALL")]
    ts.audit_inventar_sichern("3392", daten, urteile)
    assert pz.audit_inventar_lesen(issue[0][0]["body"]) == daten
    ts.audit_inventar_sichern("3392", daten, urteile + [("weiter@host", "GO")])
    assert pz.audit_inventar_lesen(issue[0][0]["body"]) == daten
    assert pz.lies_kommentar(issue[0][0]["body"])["urteile"] == [
        "Prüfer: model@\u200bversion · Urteil: AUSFALL",
        "Prüfer: weiter@\u200bhost · Urteil: GO"]


@pytest.mark.parametrize("mit_plan", [False, True])
def test_s3_handweg_plan_im_steuerordner(werk, monkeypatch, tmp_path, tmp_path_factory, mit_plan):
    """Nachbar test_reine_cr_funde_verlangen_einordnung_im_menschtext:
    Werkstueck und Steuerordner dort gleich; Temp-Prompt ist hier kein Plan."""
    repo, _ = werk
    steuer = tmp_path_factory.mktemp("steuer")
    (steuer / "plan.md").write_text("# Steuerplan\n", encoding="utf-8")
    monkeypatch.setattr(gc, "_HERE", steuer / "scripts")
    prompt = tmp_path / "temp_auftrag.md"
    prompt.write_text("temporaerer Pruefauftrag", encoding="utf-8")
    args = SimpleNamespace(pruef_art="audit", bau_modell="claude-opus-5-5", audit_workspace_root=str(repo),
        audit_ticket="3392", audit_plan_doc=[str(steuer / "plan.md")] if mit_plan else [],
        prompt_file=str(prompt))
    if not mit_plan:
        with pytest.raises(pz.PruefZeilenFehler, match="keine Plan-Dokumente"):
            gc._audit_start(args, "planprobe", [("opencode", "openai/gpt-6.1-sol")])
        return
    # Hermetisch: AuditLauf liest sonst echte Ticket-Kommentare per `gh api` (ohne Anmeldung/GH_TOKEN rot).
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    lauf = gc._audit_start(args, "planprobe", [("opencode", "openai/gpt-6.1-sol")])
    erwartet = pz.plan_stand(steuer, ["plan.md"])
    assert lauf.daten["fingerabdruck"] == erwartet[0]
    assert lauf.daten["plan_paare"] == [list(p) for p in erwartet[1]]


def test_fk2_s21_auftrag_benennt_auszug_und_volltext(werk):
    """Nachbar test_fk2_graph_echter_auftrag_bis_gemeinsamem_audit_abschluss prueft
    Anschluss, nicht die falsche Vollstaendigkeitszusage bei build-Kappung.
    test_fk2_ verlangt den echten Auftrag statt des globalen conftest-Fakes."""
    import graph_prototype_w_graph2 as gp
    repo, _ = werk
    prompt = repo / "auftrag.md"
    prompt.write_text("Audit", encoding="utf-8")
    pfad = Path(gp._auftrag_mit_diff(str(prompt), str(repo),
        bau_bericht="gekappt; Volltext: _runtime/bau_berichte/voll.txt"))
    try:
        text = pfad.read_text(encoding="utf-8")
        assert "vollstaendige build-Ausgabe" not in text
        assert "Auszug" in text
        assert "Volltext: _runtime/bau_berichte/voll.txt" in text
    finally:
        pfad.unlink()  # eigene, nie versionierte Tempdatei


def _antwort(text, *, stream=None):
    if stream is None:
        stream = [_event(text), _event("aeussere Zusammenfassung", parent=None)]
    return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
        "raw_output": "nicht die Fundquelle", "meta": {
            "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))


def test_letzte_forkantwort_statt_aeusserer_zusammenfassung():
    """E9.3: verhindert den in E8 gemessenen Verlust der vollstaendigen Liste."""
    rezept = "high effort → 4 inline angles (bugs + conventions) → dedup (no verify) → all findings"
    text, rezepte = cr.letzte_fundantwort([
        json.dumps(dict(type="system", subtype="task_started",
                        description="/code-review", prompt=rezept)),
        _event("Zwischenstand"), _event('[{"summary":"Fehler"}]'),
        _event("(none)", parent=None)])
    assert cr.funde_lesen(text)[0]["schweregrad"] == "nicht geliefert"
    assert "Fehler" in cr.funde_lesen(text)[0]["text"]
    assert rezepte == [rezept]


@pytest.mark.parametrize("text,anzahl", [
    ('[{"summary":"Fehler","severity":"important"}]', 1),
    ("(none)", 0), ("[]", 0), ("1. Fehler eins\n2) Fehler zwei", 2),
])
def test_externe_fundformate(text, anzahl):
    assert len(cr.funde_lesen(text)) == anzahl


@pytest.mark.parametrize("stream", [
    [], ["kaputtes JSON"], [_event("[]", parent=None)],
    [_event("[]"), _event("[]", agent="fremd")], [_event("")],
])
def test_fehlende_kaputte_fremde_mitschrift_ist_ausfall(stream):
    with pytest.raises((ValueError, KeyError, TypeError)):
        cr.letzte_fundantwort(stream)


@pytest.mark.parametrize("fehler", ["format", "start", "adapter", "secret", "akte"])
def test_ausfall_mit_akte_nie_nullfund(werk, monkeypatch, fehler):
    repo, daten = werk
    aufrufe = []
    # Synthetisches Muster, kein Zugangswert; echter Secret-Scanner (V4).
    geheim = "ghp_" + "Z" * 36

    def runner(repo, argv):
        aufrufe.append(argv)
        if "add-ausfall" in argv:
            if fehler == "akte":
                raise OSError("Aktenplatte nicht erreichbar")
            return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")
        if fehler == "start":
            raise OSError("CLI fehlt")
        res = _antwort('unbekannt' if fehler != "secret" else
                       json.dumps([{"summary": geheim}]))
        if fehler == "format":
            # #3236: mehrere Bloecke sind nicht als erste, leere Liste lesbar.
            res = _antwort('```json\n[]\n```\n```json\n[{"summary":"nicht verlieren"}]\n```')
        if fehler == "adapter":
            res.returncode = 1
        return res

    q = cr.pruefen(repo, daten, runner=runner)
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert len(aufrufe) == 2  # genau ein Review, genau ein Aktenversuch
    assert "add-ausfall" in aufrufe[-1]
    bericht = (repo / q["bericht"]).read_text(encoding="utf-8")
    assert "Status: Ausfall" in bericht and geheim not in bericht
    assert ("fehlgeschlagen" in q["akte"]) == (fehler == "akte")


def test_6053_ausfall_akte_im_bau_system(werk, monkeypatch, tmp_path):
    """Fehler: befunde.py startet im fremden Git-Ordner; Beleg ist falsch relativ."""
    repo, daten = werk
    # Die werk-Fixture versetzt den Steuerbaum fuer andere Handweg-Tests;
    # hier muss gerade das echte laufende Skript (befunde.py) erreicht werden.
    monkeypatch.setattr(cr, "SKRIPTE", Path(cr.__file__).resolve().parent)
    papier = tmp_path / "papier"
    akten = papier / "docs" / "befunde"
    akten.mkdir(parents=True)
    akte = akten / "MEMO_Pruefer-Ausfaelle.md"
    akte.write_text("# Probe\n\n## Die bekannten Fehlerbilder\n\n"
        "**A · Probe.** Beispiel.\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund |\n|---|---|---|---|---|\n\n"
        "## Was die Reihe bisher zeigt\n", encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    monkeypatch.delenv("KS_BEFUNDE_DIR", raising=False)
    aufrufe = []
    def runner(root, argv):
        # Vertrag 4 neu: Aktenbaum explizit, Kind-CWD bleibt der Aufrufer.
        assert Path(root).resolve() == Path.cwd().resolve()
        assert Path(argv[argv.index("--akten-baum") + 1]) == cr.SKRIPTE.parent
        assert repo.resolve() != Path(root).resolve()
        beleg = Path(argv[argv.index("--beleg") + 1])
        assert beleg.is_absolute() and beleg.is_file()
        assert argv[argv.index("--beleg") + 1] == beleg.as_posix()
        aufrufe.append(argv)
        # Echter Akten-Konsument, nur Papier-Wurzel und Werkstueck sind temporaer.
        return subprocess.run(argv, cwd=root, capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    roh = repo / "_runtime" / "audit" / "6053" / "probe" / "roh.txt"
    roh.parent.mkdir(parents=True)
    roh.write_text("Probeausfall", encoding="utf-8")
    status = cr._ausfall(repo, "6053", "Probeausfall", roh, runner, modell="probe")
    assert len(aufrufe) == 1
    assert "fehlgeschlagen" not in status, status
    # Befunde schreibt neue Einzeldateien, nicht in die Stammdatei (#2019).
    text = "\n".join(p.read_text(encoding="utf-8") for p in akten.rglob("*.md"))
    assert "ticket-6053" in text and "Probeausfall" in text
    assert roh.as_posix() in text
    assert not (repo / "docs" / "befunde").exists()
    # Im eigenen Baum bleibt der Beleg wie bisher relativ.
    eigene = cr.SKRIPTE.parent / "_runtime" / "audit" / "6053" / "roh.txt"
    gesehen = []
    cr._ausfall(cr.SKRIPTE.parent, "6053", "Probe", eigene,
        lambda root, argv: gesehen.append(argv) or SimpleNamespace(returncode=0, stdout="ok", stderr=""))
    assert gesehen[0][gesehen[0].index("--beleg") + 1] == "_runtime/audit/6053/roh.txt"


def test_6053_ausfall_akte_trotz_repo_root(tmp_path, monkeypatch):
    """Fehler: REPO_ROOT schlaegt cwd=Steuerbaum beim echten Akten-Befehl.

    Naechster Test: test_6053_ausfall_akte_im_bau_system setzt KS_PAPIER_ROOT
    ausdruecklich; diese Variable verdeckt den REPO_ROOT-Fehler.
    """
    import contextlib
    import io
    import befunde

    steuer, werk = tmp_path / "steuer", tmp_path / "werk"
    (steuer / "scripts").mkdir(parents=True)
    werk.mkdir()
    akten = steuer / "docs" / "befunde"
    akten.mkdir(parents=True)
    (akten / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "# Probe\n\n## Die bekannten Fehlerbilder\n\n**A · Probe.** Beispiel.\n\n"
        "## Die Reihe\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n"
        "|---|---|---|---|---|\n", encoding="utf-8")
    monkeypatch.setattr(cr, "SKRIPTE", steuer / "scripts")
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    monkeypatch.delenv("KS_BEFUNDE_DIR", raising=False)
    monkeypatch.setenv("REPO_ROOT", str(werk))
    roh = werk / "roh.txt"
    roh.write_text("Ausfall", encoding="utf-8")
    def runner(root, argv):
        # Vertrag 4 neu: REPO_ROOT darf trotz Aufrufer-CWD nicht gewinnen.
        assert Path(root) == Path.cwd()
        assert Path(argv[argv.index("--akten-baum") + 1]) == steuer
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = befunde.main(argv[2:])
        return SimpleNamespace(returncode=rc, stdout=out.getvalue(), stderr=err.getvalue())
    status = cr._ausfall(werk, "6053", "REPO_ROOT-Probe", roh, runner, modell="probe")
    assert "fehlgeschlagen" not in status, status
    eintraege = list((akten / "ausfaelle").glob("*.md"))
    assert eintraege
    text = "\n".join(p.read_text(encoding="utf-8") for p in eintraege)
    assert "ticket-6053" in text and "REPO_ROOT-Probe" in text and roh.as_posix() in text
    assert not (werk / "docs").exists()


def test_code_review_ausfall_nennt_anbieter_ursache(werk):
    """#5345 Runde 2: Nachbar test_ausfall_mit_akte_nie_nullfund prueft nur Status
    und ID-Leere. Fehler: Akte und Inventar nennen nur 1/1/run_error, obwohl der
    Lauf selbst den Fehlertext (strukturierter_fehler_text) liefert.
    """
    repo, daten = werk
    ursache = "rate_limit_event status=rejected (hartes Limit erreicht)"
    aufrufe = []

    def runner(root, argv):
        if "add-ausfall" in argv:
            # Vertrag 4: Akten-Prozess behaelt den Aufrufer-CWD; repo ist
            # das Werkstueck, nicht mehr der Lauf-Ort des Akten-Schreibers.
            assert Path(root) == Path.cwd()
            assert Path(argv[argv.index("--akten-baum") + 1]) == cr.SKRIPTE.parent
            aufrufe.append(argv)
            return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md",
                                   stderr="")
        envelope = json.loads(_antwort("[]").stdout)
        envelope["meta"]["returncode"] = 1
        envelope["meta"]["run_status"] = "run_error"
        envelope["meta"]["strukturierter_fehler_text"] = ursache
        return SimpleNamespace(returncode=1, stdout=json.dumps(envelope), stderr="")

    q = cr.pruefen(repo, daten, runner=runner)
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert q["grund"].startswith(
        "Code-Review-Ausfall: Adapter-/Prozessausfall: 1/1/run_error")
    assert q["grund"].endswith(" · Ursache: " + ursache)
    assert len(aufrufe) == 1
    argv = aufrufe[0]
    assert argv[argv.index("--grund") + 1] == q["grund"]


@pytest.mark.parametrize("ort", ["fund", "stderr", "meta"])
def test_secret_in_vollausgabe_wird_vor_jeder_ablage_gesperrt(werk, ort):
    """#3236 E9.3: Nachbar test_ausfall_mit_akte_nie_nullfund prueft nur Bericht.
    Fehler: Rohbeleg/Metadaten enthalten trotz gesperrtem Bericht ein Secret.
    """
    repo, daten = werk
    geheim = "ghp_" + "Z" * 36  # synthetisches Scanner-Muster, kein Zugangswert
    writes = []
    original = cr.atomic_write_text

    def schreiben(pfad, inhalt, **kw):
        assert geheim not in inhalt, "Secret bereits an Datei-Writer uebergeben"
        writes.append(Path(pfad))
        return original(pfad, inhalt, **kw)

    def runner(root, argv):
        if "add-ausfall" in argv:
            return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")
        res = _antwort(json.dumps([{"summary": geheim}]) if ort == "fund" else "[]")
        if ort == "stderr":
            res.stderr = geheim
        elif ort == "meta":
            envelope = json.loads(res.stdout)
            envelope["meta"]["diagnose"] = geheim
            res.stdout = json.dumps(envelope)
        return res

    # Writer ist die Dateisystemgrenze, echter Scanner und Ablauf bleiben echt.
    from unittest.mock import patch
    with patch.object(cr, "atomic_write_text", side_effect=schreiben):
        q = cr.pruefen(repo, daten, runner=runner)
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert "Secret" in q["grund"] and writes
    for pfad in writes:
        assert geheim not in pfad.read_text(encoding="utf-8")


def test_ursache_mit_secret_wird_gesperrt(werk, monkeypatch):
    """#5345 Runde 2 Absicherung: Nachbar
    test_secret_in_vollausgabe_wird_vor_jeder_ablage_gesperrt sperrt Secrets in
    der Rohausgabe. Fehler: ein Secret aus stderr_tail gelangt ueber die an den
    Akten-Grund angehaengte Ursache in Akte, Rohbeleg oder Inventar.
    """
    repo, daten = werk
    geheim = "ghp_" + "Z" * 36  # synthetisches Scanner-Muster, kein Zugangswert
    finding = _finding()
    finding.update(verdict=None, raw_output="Lauf beendet", stderr_tail=geheim)
    aufrufe = []

    def runner(root, argv):
        aufrufe.append(argv)
        return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")

    monkeypatch.setattr(cr, "_lauf", runner)
    quelle, q = cr.fremde_quelle(repo, daten, finding, "1")
    assert q["status"] == "ausfall"
    assert q["grund"].endswith(" · Ursache: gesperrte Ausgabe (Secret-Muster)")
    assert geheim not in q["grund"] and geheim not in q["akte"]
    assert len(aufrufe) == 1
    argv = aufrufe[0]
    assert geheim not in argv[argv.index("--grund") + 1]
    assert geheim not in (repo / q["bericht"]).read_text(encoding="utf-8")


def test_json_escaptes_token_nicht_im_bericht(werk):
    """#3392 S58: Nachbar test_secret_in_vollausgabe_wird_vor_jeder_ablage_gesperrt
    prueft nur Klartext-Muster in Rohausgabe/Rohantwort.
    Fehler: Ein JSON-escaptes Muster-Token (u005f statt Unterstrich) besteht den
    Rohscan, steht aber nach funde_lesen dekodiert im Klartext in code_review.md.
    """
    repo, daten = werk
    # synthetisches Scanner-Muster, zusammengesetzt, kein Zugangswert
    geheim = "ghp_" + "A" * 36
    escaped = "ghp" + "\\" + "u005f" + "A" * 36
    roh_json = '[{"summary":"%s"}]' % escaped

    def runner(root, argv):
        if "add-ausfall" in argv:
            return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")
        return _antwort(roh_json)

    assert geheim not in roh_json  # Vorbedingung: der Rohscan sieht nichts
    q = cr.pruefen(repo, daten, runner=runner)
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert "Secret" in q["grund"]
    for pfad in (repo / q["bericht"], repo / q["bericht"].replace(
            "code_review.md", "code_review_roh.txt")):
        assert geheim not in pfad.read_text(encoding="utf-8")


@pytest.mark.parametrize("art", ["arbeitsbaum", "index", "neu", "geloescht"])
def test_audit_lehnt_uncommittierten_code_vor_quellenstart_ab(werk, issue, art):
    """#3236 E9.3: Nachbar test_bericht_werkstueck_argv_und_alle_ids ist sauber.
    Fehler: Fingerabdruck bestaetigt Code, der nicht im Review-Bereich HEAD liegt.
    """
    repo, _ = werk
    if art == "neu":
        (repo / "neu.py").write_text("neu = True\n", encoding="utf-8")
    elif art == "geloescht":
        (repo / "code.py").unlink()
    else:
        (repo / "code.py").write_text("x = 999\n", encoding="utf-8")
        if art == "index":
            _git(repo, "add", "code.py")
    with pytest.raises(pz.PruefZeilenFehler, match="uncommittiert"):
        cr.AuditLauf(repo, "3392", "unsauber", ["plan.md"])
    assert issue[0] == []  # kein Quellen-Inventar, kein erfolgreicher Leerlauf


def test_reine_cr_funde_verlangen_einordnung_im_menschtext(
        werk, issue, monkeypatch, capsys):
    """#3236 E9.4: Nachbar test_hand_cmd_check_gemeinsamer_abschluss_ohne_exitwechsel
    liefert keine CR-IDs; faengt fehlende Lektuere-Meldung fuer reine CR-Funde nicht.
    """
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    monkeypatch.setattr(cr, "pruefen", lambda root, daten: dict(
        status="erfolgreich", bericht="cr.md",
        fund_ids=["cr-" + daten["lauf"] + "-" + daten["kopf"][:7] + "-1"]))
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])
    assert gc.cmd_check(args) == 0
    ausgabe = capsys.readouterr()
    assert json.loads(ausgabe.out)["router_lektuere_noetig"] is True
    assert "vor dem Landen in `## Prüf-Funde` einordnen" in ausgabe.err
    assert "nach der Landung" not in ausgabe.err


def test_bericht_werkstueck_argv_und_alle_ids(werk):
    repo, daten = werk
    argv = []

    def runner(root, args):
        assert root == repo
        argv.extend(args)
        assert Path(args[args.index("--prompt-file") + 1]).read_text(
            encoding="utf-8").strip() == (
                "/code-review medium --max-findings all %s..%s"
                % (daten["basis"], daten["kopf"]))
        return _antwort('[{"summary":"eins"},{"summary":"zwei","severity":"nit"}]')

    q = cr.pruefen(repo, daten, runner=runner)
    assert q["fund_ids"] == ["cr-laufprobe-" + daten["kopf"][:7] + "-" + str(i)
                              for i in (1, 2)]
    assert argv[argv.index("--workspace-root") + 1] == str(repo)
    assert argv[argv.index("--claude-setting-sources") + 1] == "user"
    assert "--claude-code-review" in argv
    assert q["status"] == "erfolgreich" and (repo / q["bericht"]).exists()
    # #3236: dieselben Identitaeten bilden Ordnernamen; vor jedem Lauf pruefen.
    for ticket, lauf in (("../fremd", "lauf"), ("3392", "../fremd")):
        with pytest.raises(pz.PruefZeilenFehler):
            cr.kontext(repo, ticket, lauf, ["plan.md"])


def test_papier_und_leer_ausdruecklich_nicht_anwendbar(werk):
    repo, daten = werk
    daten["basis"] = daten["kopf"]
    q = cr.pruefen(repo, daten, runner=lambda *_: pytest.fail("kein Review fuer leeren Diff"))
    assert q["status"] == "nicht anwendbar" and q["grund"] == "leerer Diff"
    (repo / "plan.md").write_text("# Papiernachtrag\n", encoding="utf-8")
    _git(repo, "commit", "-am", "papier")
    daten["kopf"] = _git(repo, "rev-parse", "HEAD")
    q = cr.pruefen(repo, daten, runner=lambda *_: pytest.fail("kein Papier-Review"))
    assert q["status"] == "nicht anwendbar" and q["grund"] == "reiner Papier-Audit"


@pytest.mark.parametrize("groesse", [0, ca.JSONL_RESTPUFFER_MAX * 2])
@pytest.mark.parametrize("zeilenende", ["", "\n"])
def test_review_rechte_quellenwahl_und_stream(monkeypatch, tmp_path, groesse, zeilenende):
    argv = ca._claude_argv("claude", cr.REVIEW_MODELL, setting_sources="user",
                           code_review=True)
    assert "--forward-subagent-text" in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--setting-sources") + 1] == "user"
    assert argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")] == [
        "Bash", "Read", "Grep", "Glob", "Agent", "Skill"]
    assert "Bash(git push:*)" in argv and "Write" in argv[argv.index("--disallowedTools"):]
    # Echter Stream-Leser, Betriebssystemprozess als Systemgrenze ersetzt.
    import io
    # S23: Nachbar test_letzte_forkantwort_statt_aeusserer_zusammenfassung
    # hat nur kleine Ereignisse; hier darf die letzte grosse Antwort nicht fehlen.
    stream = _event("[]") + "\n" + _event("1. " + "x" * groesse) + zeilenende

    class Prozess:
        pid = 123
        stdin = io.BytesIO()
        stdout = io.BytesIO(stream.encode())
        stderr = io.BytesIO()
        returncode = 0

        def wait(self, **kw):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(ca.subprocess, "Popen", lambda *a, **kw: Prozess())
    puls = ca.adapter_puls.Puls()
    puls.code_review_stream = []
    ca._spawn(argv, "prompt", 0, puls=puls, cli="claude")
    assert puls.code_review_stream == stream.splitlines()
    assert cr.letzte_fundantwort(puls.code_review_stream)[0] == "1. " + "x" * groesse


@pytest.fixture
def issue(monkeypatch):
    kommentare, schritte = [], []
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: list(kommentare))

    def senden(text, schalter, *args):
        if "--method" in args:
            kid = int(args[-1].split("/")[-1])
            kommentare[kid - 1]["body"] = json.loads(text)["body"]
        else:
            kid = len(kommentare) + 1
            kommentare.append({"id": kid, "body": text})
        schritte.append(pz.audit_inventar_lesen(kommentare[kid - 1]["body"]))
        return "https://github.com/test/repo/issues/3392#issuecomment-" + str(kid)

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    return kommentare, schritte


def _finding(urteil="GO", hinweise=None):
    return dict(cli="opencode", model="openai/gpt-6.1-sol", adapter_exit=0, returncode=0,
                verdict=urteil, einwaende=[], hinweise=[] if hinweise is None else hinweise)


@pytest.mark.parametrize("fehler", ["adapter", "prozess", "urteil", "akte"])
def test_fremder_pflichtpruefer_ausfall_hat_wahren_bericht_und_aktenstatus(
        werk, monkeypatch, capsys, fehler):
    """#3236 E9.4/F2: Nachbar test_ausfall_mit_akte_nie_nullfund prueft nur CR.

    Fehler: fremder Pflichtpruefer ohne Fundliste wird als keine Funde gesichert,
    und sein Inventar nennt weder eine Akte noch den gescheiterten Schreibversuch.
    """
    repo, daten = werk
    finding = _finding()
    finding.update(raw_output="Anbieter nicht erreichbar", note="Pruefer-Ausfall")
    if fehler == "adapter":
        finding["adapter_exit"] = 1
    elif fehler == "prozess":
        finding["returncode"] = 1
    else:
        finding["verdict"] = None
    aufrufe = []

    def runner(root, argv):
        # #6053 Vertrag 4 neu: Schalter bindet Steuerbaum, CWD den Aufrufer.
        assert root == Path.cwd()
        assert Path(argv[argv.index("--akten-baum") + 1]) == cr.SKRIPTE.parent
        assert "add-ausfall" in argv
        assert argv[argv.index("--modell") + 1] == finding["model"]
        beleg = repo / argv[argv.index("--beleg") + 1]
        assert "Status: Ausfall" in beleg.read_text(encoding="utf-8")
        aufrufe.append(argv)
        if fehler == "akte":
            raise OSError("Aktenplatte nicht erreichbar")
        return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")

    monkeypatch.setattr(cr, "_lauf", runner)
    quelle, q = cr.fremde_quelle(repo, daten, finding, "1")
    bericht = (repo / q["bericht"]).read_text(encoding="utf-8")
    assert "Status: Ausfall" in bericht
    assert "keine Funde" not in bericht
    assert "Anbieter nicht erreichbar" in bericht
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert len(aufrufe) == 1
    assert ("fehlgeschlagen" in q["akte"]) == (fehler == "akte")
    if fehler == "akte":
        assert "Aktenplatte nicht erreichbar" in q["akte"]
        assert "fehlgeschlagen" in capsys.readouterr().err
    else:
        assert q["akte"] == "Akte: docs/befunde/probe.md"
    daten["quellen"][quelle] = q
    assert pz.audit_inventar_pruefen(daten, "3392") is daten


def test_pflichtpruefer_ausfall_nennt_ursache(werk, monkeypatch):
    """#5345 Runde 2: Nachbar
    test_fremder_pflichtpruefer_ausfall_hat_wahren_bericht_und_aktenstatus prueft
    nur Exit-Codes und Note im Bericht. Fehler: der Akten-Grund nennt nur die
    Exit-Codes, obwohl note/stderr_tail des Befunds die Ursache tragen.
    """
    repo, daten = werk
    ursache = "rate_limit_event status=rejected (hartes Limit erreicht)"
    finding = _finding()
    finding.update(verdict=None, raw_output="Lauf beendet", note=ursache)
    aufrufe = []

    def runner(root, argv):
        aufrufe.append(argv)
        return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")

    monkeypatch.setattr(cr, "_lauf", runner)
    quelle, q = cr.fremde_quelle(repo, daten, finding, "1")
    assert q["status"] == "ausfall" and q["fund_ids"] == []
    assert q["grund"].startswith(
        "Pflichtpruefer-Ausfall: Adapter-Exit=0, Prozess-Exit=0, Urteil=None")
    assert q["grund"].endswith(" · Ursache: " + ursache)
    assert len(aufrufe) == 1
    argv = aufrufe[0]
    assert argv[argv.index("--grund") + 1] == q["grund"]


@pytest.mark.parametrize("fundart", ["einwaende", "hinweise"])
@pytest.mark.parametrize("mit_vorlauf", [False, True])
def test_pflichtpruefer_ausfall_behaelt_gelieferte_funde_im_inventar(
        werk, issue, monkeypatch, fundart, mit_vorlauf):
    """#3236 E9.4/F1: Nachbar test_fremder_pflichtpruefer_ausfall_hat_wahren_bericht_und_aktenstatus
    hat keine Funde. Hier muessen bereits gelieferte Einwaende/Hinweise trotz
    Ausfall im Issue bleiben und auch nach einem neuen GO eingeordnet werden.
    """
    repo, _ = werk
    monkeypatch.setattr(cr, "_lauf", lambda *a: SimpleNamespace(
        returncode=0, stdout="Akte: docs/befunde/probe.md", stderr=""))
    monkeypatch.setattr(cr, "pruefen", lambda *a: dict(
        status="erfolgreich", bericht="cr.md", fund_ids=[]))
    quelle = "opencode/openai/gpt-6.1-sol"
    lauf = cr.AuditLauf(repo, "3392", "ausfallfund", ["plan.md"])
    if mit_vorlauf:
        lauf.sichern(_finding(hinweise=["Vorlauffund"]))
    finding = _finding()
    finding[fundart] = ["EINWAND: vor Ausfall geliefert" if fundart == "einwaende"
                        else "HINWEIS: vor Ausfall geliefert"]
    finding.update(adapter_exit=1, verdict=None, raw_output=finding[fundart][0])
    lauf.sichern(finding)
    inventar = pz.audit_inventar_lesen(issue[0][0]["body"], "3392")
    q = inventar["quellen"][quelle]
    ids = ["gc-ausfallfund-%s-1" % n for n in range(1, 3 if mit_vorlauf else 2)]
    assert q["fund_ids"] == ids
    assert q["status"] == "ausfall"
    assert q["akte"] == "Akte: docs/befunde/probe.md"
    roh = (repo / q["bericht"].split("; ")[-1]).read_text(encoding="utf-8")
    assert ids[-1] in roh and finding[fundart][0] in roh
    lauf.abschliessen()
    spaeter = cr.AuditLauf(repo, "3392", "spaetergo", ["plan.md"])
    spaeter.sichern(_finding())
    spaeter.abschliessen()
    maengel = ts._audit_funde_maengel(repo, "3392", "## Prüf-Funde\nkeine Funde", issue[0])
    for fid in ids:
        assert any("fehlende Einordnung" in m and fid in m for m in maengel)
    zeilen = "\n".join(quelle + " · " + fid + " · D · behoben in abc123" for fid in ids)
    assert ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\n" + zeilen, issue[0]) == []


@pytest.mark.parametrize("erfolg", [True, False])
def test_abfragelimit_wiederholt_bis_versuch_nach_reset(monkeypatch, capsys, erfolg):
    """#3236 E9.4: Nachbar test_e9_api_ausfall_ist_keine_leere_sollmenge
    faengt keinen Limitfehler mit Restkontingent und keinem spaeten Versuch.
    Uhr/Schlaf sind Systemgrenzen; kein echtes Warten im Test (V3).
    """
    uhr, versuche, pausen = [1000.0], [], []
    monkeypatch.setattr(ts.time, "time", lambda: uhr[0])

    def schlafen(sekunden):
        pausen.append(sekunden)
        uhr[0] += sekunden

    def gh(*args, **kwargs):
        if args == ("api", "rate_limit"):
            return json.dumps({"resources": {"core": {"reset": 1300, "remaining": 900}}})
        versuche.append(uhr[0])
        if len(versuche) == 4 and erfolg:
            return '[[{"body":"Audit"}]]'
        raise SystemExit("gh: API rate limit exceeded (HTTP 403)")

    monkeypatch.setattr(ts.time, "sleep", schlafen)
    monkeypatch.setattr(ts, "_gh", gh)
    if erfolg:
        assert ts._audit_kommentare_lesen("3392") == [{"body": "Audit"}]
    else:
        with pytest.raises(pz.PruefZeilenFehler, match="nach.*Reset"):
            ts._audit_kommentare_lesen("3392")
    # Auch die letzte Pause bleibt exponentiell; kein Kuerzen am Reset.
    assert versuche == [1000, 1060, 1180, 1420]
    assert pausen == [60, 120, 240]
    assert capsys.readouterr().err.count("Lebenszeichen") == 3


@pytest.mark.parametrize("header,wartezeit", [
    ({"retry-after": "400"}, 400),
    ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1500"}, 501),
])
def test_abfragelimit_beachtet_antwort_header(monkeypatch, header, wartezeit):
    """#3236 E9.4: Nachbar prueft nur Backoff, keine Server-Wartevorgabe."""
    uhr, versuche = [1000.0], []
    monkeypatch.setattr(ts.time, "time", lambda: uhr[0])
    monkeypatch.setattr(ts.time, "sleep", lambda s: uhr.__setitem__(0, uhr[0] + s))

    def gh(*args, **kwargs):
        if args == ("api", "rate_limit"):
            return '{"resources":{"core":{"reset":1300}}}'
        versuche.append(uhr[0])
        if len(versuche) == 1:
            raise ts.GitHubAbfrageFehler("secondary rate limit exceeded", header)
        return "[[]]"

    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._audit_kommentare_lesen("3392") == []
    assert versuche == [1000, 1000 + wartezeit]


@pytest.mark.parametrize("audit,grund,gueltig", [
    (False, "nur Stand nachgetragen", True),
    (False, "   ", False),
    (True, "nur Stand nachgetragen", False),
])
def test_entfaellt_nur_mit_grund_und_ohne_audit(audit, grund, gueltig):
    """#3236 E9.4: Nachbar test_e9_vier_einordnungen hat immer Inventare.
    Fehler: Audit ohne Inventar wird faelschlich als auditfrei anerkannt.
    """
    body = pz.baue_kommentar(
        station="audit", pruef_kennung="lauf1", fingerabdruck="a" * 64,
        plan_paare=[("plan.md", "b" * 64)], urteile=[("pruefer", "GO")],
        fundstelle="audit.md", einwaende=[], antwort=["kein Inventar geliefert"])
    kommentare = [{"body": body}] if audit else []
    fehler, _ = pz.audit_fund_abgleich(kommentare, "3392", "entfällt, weil " + grund)
    assert (not fehler) == gueltig


@pytest.mark.parametrize("exitcode", [0, 1])
def test_gh_audit_header_auch_bei_fehler_ohne_seitenverlust(monkeypatch, exitcode):
    """#3236 E9.4: Nachbar test_abfragelimit_beachtet_antwort_header setzt
    _gh voraus; dieser Test treibt dessen echte Prozess-/Header-Verarbeitung.
    """
    kopf = ("HTTP/2.0 403 Forbidden\r\nRetry-After: 80\r\n"
            "X-Ratelimit-Remaining: 0\r\nX-Ratelimit-Reset: 1500\r\n\r\n")
    ausgabe = "[" + kopf + '[{"body":"eins"}],\n' + kopf + '[]]'
    argv = []

    def run(args, **kw):
        argv.extend(args)
        return SimpleNamespace(returncode=exitcode, stdout=ausgabe,
                               stderr="secondary rate limit exceeded")

    monkeypatch.setattr(ts.subprocess, "run", run)
    if exitcode:
        with pytest.raises(ts.GitHubAbfrageFehler, match="secondary rate limit") as exc:
            ts._gh("api", "test", "--paginate", "--slurp", "--include")
        assert exc.value.header == {"retry-after": "80", "x-ratelimit-remaining": "0",
                                    "x-ratelimit-reset": "1500"}
    else:
        assert json.loads(ts._gh(
            "api", "test", "--paginate", "--slurp", "--include")) == [
                [{"body": "eins"}], []]
    assert "--include" in argv


@pytest.mark.parametrize("kommentar_id", [7855520307, 7855842792])
def test_inventar_ignoriert_zitierende_kontra_und_stopp_kommentare(
        werk, issue, kommentar_id):
    """#3236 E9.4: Erwaehnungen sind keine Inventare.

    Gekuerzte Formen der am 2026-12-19 gelesenen echten Kommentare von #3392;
    erhalten bleiben Kopf/Block und die ausloesende zitierte Zeichenkette.
    Nachbar test_quellen_inkrementell_ein_kommentar_resume_ohne_idwechsel
    hat keine fremden Kommentare in der gelesenen Ticket-Historie.
    """
    zitat = (
        "E9.4 · Fund-Abgleich vor Landen -> behalten — Beleg: "
        "`git grep -iE 'einordnungsabgleich|fund.?inventar|Prüf-Funde|"
        "E9-AUDIT-INVENTAR' -- scripts tests .github` leer")
    if kommentar_id == 7855520307:
        body = pz.baue_kommentar(
            station="kontra", pruef_kennung="689c8a3e9576",
            fingerabdruck="a179740a04317adc4496ffc5da0cac1f44971d1be1871ce53ceaddcee19d0bac",
            plan_paare=[("plan.md", "8" * 64)],
            urteile=[("opencode/openai/gpt-6.1-terra", "auswertbar=ja, Angriffs-Zeilen=7")],
            fundstelle="graph.log", einwaende=[zitat],
            antwort=["Kontra Fassung 4: 13 × „behalten“, 1 × „falsch gedacht“"])
    else:
        body = (
            "Stopp (Beweislast nach der Treue offen): Beweislast nach der Treue\n"
            "Lauf wartet nach der Treue auf die beantwortete Beweislast: "
            + repr({"welle_id": "ticket-3392", "kontra_angriffe": [zitat]}))
    repo, daten = werk
    issue[0].append({"id": kommentar_id, "body": body})
    assert pz.audit_inventar_lesen(body, "3392") is None
    # Echte Sicherung liest die gesamte Historie, nicht nur den Parser treiben.
    lauf = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    lauf.sichern(_finding(hinweise=["echter Audit-Fund"]))
    maengel, inventare = pz.audit_fund_abgleich(issue[0], "3392", "")
    assert inventare == [lauf.daten]
    fund = lauf.daten["quellen"]["opencode/openai/gpt-6.1-sol"]["fund_ids"][0]
    assert any("fehlende Einordnung" in m and fund in m for m in maengel)


@pytest.mark.parametrize("ort", ["erwaehnung", "einwaende", "antwort"])
def test_nur_eigene_markenzeile_in_audit_antwort_ist_inventar(ort):
    """#3236 E9.4: echte Inventare bleiben bei kaputten Pflichtdaten laut.

    Nachbar test_e9_kaputtes_inventar_und_fremdes_ticket_sperren prueft
    Datenfehler, nicht die Abgrenzung zu Erwaehnungen oder zum Einwand-Block.
    """
    block = [pz.AUDIT_INVENTAR_MARKE, '{"schema": 1}', pz.AUDIT_INVENTAR_ENDE]
    body = pz.baue_kommentar(
        station="audit", pruef_kennung="lauf1", fingerabdruck="a" * 64,
        plan_paare=[("plan.md", "b" * 64)], urteile=[("pruefer", "GO")],
        fundstelle="audit.md", einwaende=block if ort == "einwaende" else [],
        antwort=block if ort == "antwort" else ["Nur erwaehnt: E9-AUDIT-INVENTAR v1"])
    if ort == "antwort":
        with pytest.raises(pz.PruefZeilenFehler, match="Pflichtfeld ticket fehlt"):
            pz.audit_inventar_lesen(body, "3392")
    else:
        assert pz.audit_inventar_lesen(body, "3392") is None


def test_quellen_inkrementell_ein_kommentar_resume_ohne_idwechsel(werk, issue, monkeypatch):
    repo, daten = werk
    kommentare, schritte = issue
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "test-sitzung-e9")
    lauf = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    assert kommentare == []  # kein Start-Vermerk
    lauf.sichern(_finding(hinweise=["Hinweis"]))
    alte_ids = schritte[-1]["quellen"]["opencode/openai/gpt-6.1-sol"]["fund_ids"]

    def review(repo, daten):
        assert len(kommentare) == 1
        assert "code-review" not in schritte[-1]["quellen"]
        return dict(status="erfolgreich", bericht="cr.md", fund_ids=[])

    monkeypatch.setattr(cr, "pruefen", review)
    report = lauf.abschliessen()
    assert len(kommentare) == 1 and len(schritte) == 3
    assert report["audit_inventar"]["abgeschlossen"]
    assert kommentare[0]["body"].endswith("<!-- ks-sitzung test-sitzung-e9 -->")
    assert schritte[-1]["quellen"]["opencode/openai/gpt-6.1-sol"]["fund_ids"] == alte_ids
    assert ts.audit_inventar_sichern("3392", report["audit_inventar"], lauf.urteile) == "1"
    assert len(schritte) == 3  # identischer Nachtrag ist read-only
    geaendert = json.loads(json.dumps(report["audit_inventar"]))
    geaendert["quellen"]["opencode/openai/gpt-6.1-sol"]["fund_ids"] = []
    with pytest.raises(pz.PruefZeilenFehler):
        ts.audit_inventar_sichern("3392", geaendert, lauf.urteile)


def test_zwei_automatische_lauefe_behalten_nogo_fund_trotz_cr_ausfall(
        werk, issue, monkeypatch):
    """E9.4 F1/F2: neuer leerer/ausgefallener Bericht heilt alte Funde nicht."""
    repo, _ = werk

    def review(repo, daten):
        return dict(status="ausfall", bericht="cr.md", fund_ids=[],
                    grund="CLI-Ausfall", akte="Ausfall-Akte fehlgeschlagen: Platte")

    monkeypatch.setattr(cr, "pruefen", review)
    lauf1 = cr.AuditLauf(repo, "3392", "lauf1", ["plan.md"])
    lauf1.sichern(_finding(urteil="NO-GO", hinweise=["Fund aus Vorlauf"]))
    lauf1.abschliessen()
    fund = lauf1.daten["quellen"]["opencode/openai/gpt-6.1-sol"]["fund_ids"][0]
    (repo / "code.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "commit", "-am", "beheben")
    lauf2 = cr.AuditLauf(repo, "3392", "lauf2", ["plan.md"])
    lauf2.sichern(_finding())
    lauf2.abschliessen()
    assert len(issue[0]) == 2
    offen = ts._audit_funde_maengel(repo, "3392", "## Prüf-Funde\nkeine Funde", issue[0])
    assert any("fehlende Einordnung" in m and fund in m for m in offen)
    import graph_prototype_w_graph2 as gp
    state = dict(workspace_root=str(repo), pruefen_report=dict(
        router_lektuere_noetig=True, audit_inventar=lauf2.daten))
    assert gp._hinweise_ungesichtet(state)
    zeile = "opencode/openai/gpt-6.1-sol · %s · D · behoben in %s" % (
        fund, _git(repo, "rev-parse", "HEAD"))
    assert ts._audit_funde_maengel(repo, "3392", "## Prüf-Funde\n" + zeile, issue[0]) == []
    (repo / "Uebergabe.md").write_text("## Prüf-Funde\n" + zeile, encoding="utf-8")
    assert not gp._hinweise_ungesichtet(state)
    monkeypatch.setattr(cr, "pruefen", lambda *_: pytest.fail("kein Review bei Resume"))
    resume = cr.AuditLauf(repo, "3392", "lauf2", ["plan.md"])
    assert resume.abschliessen()["audit_kommentar_id"] == "2"
    assert len(issue[0]) == 2


def test_wiederholte_quelle_ergaenzt_funde_ohne_vorlauf_zu_verlieren(werk, issue):
    """#3236 E9.4: gleicher Pruefer liefert nach NO-GO einen weiteren Bericht.

    Nachbar test_quellen_inkrementell_ein_kommentar_resume_ohne_idwechsel
    ergaenzt nur ANDERE Quellen; er faengt den abgewiesenen zweiten Versuch
    derselben Quelle nicht. Alle alten IDs und Rohbelege muessen bleiben.
    """
    repo, daten = werk
    lauf = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    lauf.sichern(_finding(urteil="NO-GO", hinweise=["erster Fund"]))
    quelle = "opencode/openai/gpt-6.1-sol"
    erster = dict(issue[1][-1]["quellen"][quelle])
    lauf.sichern(_finding(hinweise=["zweiter Fund"]))
    assert len(issue[0]) == 1
    aktuell = issue[1][-1]["quellen"][quelle]
    assert len(aktuell["fund_ids"]) == 2
    assert set(erster["fund_ids"]) < set(aktuell["fund_ids"])
    assert aktuell["bericht"].split("; ")[0] == erster["bericht"]
    assert len(aktuell["bericht"].split("; ")) == 2
    assert len(pz.lies_kommentar(issue[0][0]["body"])["urteile"]) == 2
    # Ein additiver Nachtrag darf trotzdem weder alte IDs noch Belege streichen.
    for feld in ("fund_ids", "bericht"):
        kaputt = json.loads(json.dumps(lauf.daten))
        kaputt["quellen"][quelle][feld] = (
            aktuell[feld][1:] if feld == "fund_ids"
            else aktuell[feld].split("; ")[-1])
        with pytest.raises(pz.PruefZeilenFehler):
            ts.audit_inventar_sichern("3392", kaputt, lauf.urteile)


def test_resume_verweigert_geaenderte_fundantwort_ohne_rohbeleg_zu_ersetzen(
        werk, issue):
    """#3236 E9.4: ein Resume darf bestehende Fund-IDs nicht umdeuten.

    Nachbar test_quellen_inkrementell_ein_kommentar_resume_ohne_idwechsel
    prueft den Abschluss, aber keinen erneut gelieferten, geaenderten Inhalt.
    """
    repo, daten = werk
    lauf = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    finding = _finding(hinweise=["urspruenglicher Fund"])
    lauf.sichern(finding)
    quelle = "opencode/openai/gpt-6.1-sol"
    pfad = repo / lauf.daten["quellen"][quelle]["bericht"]
    rohbeleg = pfad.read_bytes()
    kommentar = issue[0][0]["body"]

    resume = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    resume.sichern(finding)
    assert pfad.read_bytes() == rohbeleg
    assert issue[0][0]["body"] == kommentar

    resume = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    with pytest.raises(pz.PruefZeilenFehler, match="widerspruechlicher Rohbeleg"):
        resume.sichern(_finding(hinweise=["anderer Fund unter derselben ID"]))
    assert pfad.read_bytes() == rohbeleg
    assert issue[0][0]["body"] == kommentar


def _gc_grenzen(monkeypatch, issue, urteil, cr_status):
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", "openai/gpt-6.1-sol")], "probe", []))
    monkeypatch.setattr(gc, "assert_pairing_fremd", lambda *a, **kw: (True, ""))
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: {})
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "run_adapter", lambda cli, model, *a, **kw: dict(
        cli=cli, model=model, adapter_exit=0, returncode=0,
        raw_output="VERDIKT: %s\n%s" % (urteil, "EINWAND: defekt" if urteil == "NO-GO" else ""),
        error=""))

    def review(repo, daten):
        assert issue[0] and not issue[1][-1]["abgeschlossen"]
        q = dict(status=cr_status, bericht="cr.md", fund_ids=[])
        if cr_status == "ausfall":
            q.update(grund="CLI-Ausfall", akte="docs/befunde/probe.md")
        return q

    monkeypatch.setattr(cr, "pruefen", review)


@pytest.mark.parametrize("urteil,cr_status,exit_code", [
    ("GO", "erfolgreich", 0), ("NO-GO", "erfolgreich", 2), ("GO", "ausfall", 0),
])
def test_hand_cmd_check_gemeinsamer_abschluss_ohne_exitwechsel(
        werk, issue, monkeypatch, capsys, urteil, cr_status, exit_code):
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, urteil, cr_status)
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])
    code = gc.cmd_check(args)
    ausgabe = capsys.readouterr()
    assert code == exit_code, ausgabe.err + ausgabe.out
    # atomic_write_text meldet auf stdout; Produkt-JSON muss trotzdem der
    # einzige stdout-Inhalt des gemeinsamen Gegenchecks sein.
    report = json.loads(ausgabe.out)
    assert report["code_review"]["status"] == cr_status
    assert report["audit_kommentar_id"] == "1"
    assert report["audit_inventar"]["abgeschlossen"]


def test_fk2_graph_echter_auftrag_bis_gemeinsamem_audit_abschluss(werk, issue, monkeypatch):
    """E9.3/Beispiel 5: kein Fake von _auftrag_mit_diff oder pruefen_node."""
    # #3236: test_fk2_ ist die ausdrueckliche E3-Ausnahme in conftest.py:563.
    # Ohne sie hing der echte Auftragsweg davon ab, ob gp schon importiert war.
    import graph_prototype_w_graph2 as gp
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    from subprocess import run as echt_run
    auftraege = []
    lauf_auftraege = []
    echter_adapter = gc.run_adapter

    def adapter(cli, model, prompt_file, *a, **kw):
        lauf_auftraege.append(Path(prompt_file).read_text(encoding="utf-8"))
        return echter_adapter(cli, model, prompt_file, *a, **kw)

    monkeypatch.setattr(gc, "run_adapter", adapter)

    def run(argv, **kwargs):
        if len(argv) < 2 or Path(argv[1]).name != "gegencheck.py":
            return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"}, creationflags=flags_verborgen(kwargs.get("creationflags", 0)))
        auftrag = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        auftraege.append(auftrag)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gc.main(argv[2:])
        return SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda *_: ("3392", ""))
    state = dict(
        welle_id="TEST-e9-verbraucher", native="claude", workspace_root=str(repo),
        prompt_file=str(repo / "plan.md"), plan_docs=[str(repo / "plan.md")],
        build_model="claude-opus-5-5", pruef_stufe="leicht", bau_bericht="Bau-Bericht")
    ergebnis = gp.pruefen_node(state)
    assert ergebnis["pruefen_returncode"] == 0, ergebnis
    assert "Basis: " in auftraege[0] and "+x = 2" in auftraege[0]
    assert lauf_auftraege
    for auftrag in lauf_auftraege:
        assert str((repo / "plan.md").resolve()) in auftrag.splitlines()
        assert "sie liegen absichtlich nicht im Code-Ordner" in auftrag
    report = ergebnis["pruefen_report"]
    assert report["code_review"]["status"] == "erfolgreich"
    assert report["audit_inventar"]["abgeschlossen"] and len(issue[0]) == 1
    assert gp._pruef_kommentar_senden(dict(state, pruefen_report=report), "audit", "") == "1"


def test_erste_quelle_gesichert_waehrend_zweiter_slot_noch_laeuft(
        werk, issue, monkeypatch, capsys):
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    gesichert = threading.Event()
    echt_sichern = ts.audit_inventar_sichern

    def sichern(*args):
        kid = echt_sichern(*args)
        gesichert.set()
        return kid

    monkeypatch.setattr(ts, "audit_inventar_sichern", sichern)
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", "openai/gpt-6.1-sol"),
         ("opencode", "opencode-go/deepseek-v4.1-flash")], "probe", []))

    def adapter(cli, model, *args, **kw):
        if "deepseek" in model:
            # H2: Ereignis, keine feste Wartezeit. 5 s ist nur der Test-
            # Haengerdeckel; der Produkt-Lauf erhaelt keine Warteuhr.
            assert gesichert.wait(5), "erste gelieferte Quelle wurde nicht sofort gesichert"
        return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                    raw_output="VERDIKT: GO\n", error="")

    monkeypatch.setattr(gc, "run_adapter", adapter)
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="mittel", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])
    code = gc.cmd_check(args)
    ausgabe = capsys.readouterr()
    assert code == 0, ausgabe.err + ausgabe.out
    assert len(issue[1][0]["quellen"]) == 1
    assert len(issue[1][-1]["quellen"]) == 3


@pytest.mark.parametrize("bauer,pruefer,erlaubt", [
    ("claude-opus-5-5", "openai/gpt-6.1-sol", True),
    ("openai/gpt-6.1-sol", "openai/gpt-6.1-sol", False),
    (None, "openai/gpt-6.1-sol", False),
])
def test_bauer_statt_router_bestimmt_fremdhersteller(werk, issue, bauer, pruefer, erlaubt):
    repo, _ = werk
    args = SimpleNamespace(pruef_art="audit", bau_modell=bauer, native="codex",
                           audit_workspace_root=str(repo), audit_ticket="3392",
                           audit_plan_doc=["plan.md"], prompt_file=str(repo / "plan.md"))
    if erlaubt:
        assert gc._audit_start(args, "hersteller", [("opencode", pruefer)]).daten["lauf"] == "hersteller"
    else:
        with pytest.raises(pz.PruefZeilenFehler):
            gc._audit_start(args, "hersteller", [("opencode", pruefer)])


def test_audit_ohne_ticket_bleibt_lauter_vertragsfehler(werk, issue):
    """#3236 E9.3: Nachbar test_bauer_statt_router_bestimmt_fremdhersteller
    hat immer ein Ticket; fehlende Pflichtdaten duerfen nicht durch Migration gehen.
    """
    repo, _ = werk
    args = SimpleNamespace(
        pruef_art="audit", bau_modell="claude-opus-5-5", native="claude",
        audit_workspace_root=str(repo), prompt_file=str(repo / "plan.md"))
    with pytest.raises(pz.PruefZeilenFehler, match="Ticket fehlt"):
        gc._audit_start(args, "ohneticket", [("opencode", "openai/gpt-6.1-sol")])
    assert issue[0] == []


def test_leichte_audit_auswahl_filtert_bauhersteller_auch_aus_reserve(monkeypatch):
    """E9.3: ein passender freier Kandidat wird gewaehlt, kein vermeidbarer Abbruch."""
    import pruefer_rotation
    kandidaten = [
        dict(cli="opencode", model="openai/gpt-6.1-sol", familie="openai"),
        dict(cli="claude", model="claude-opus-5-5", familie="anthropic"),
    ]

    def quelle(*args, **kw):
        # V4: gebundene Kandidatenquelle statt Live-Registry/Freigabe-Netz.
        # Der gepruefte Filter und _fuelle_paar bleiben echte Produktfunktionen.
        kw["statistik"]["ausgeschlossen"] = []
        return list(kandidaten)

    monkeypatch.setattr(gc, "kandidaten_pruefer", quelle)
    monkeypatch.setattr(pruefer_rotation, "zieh", lambda key, fn, **kw: fn([]))
    monkeypatch.setattr(gc, "assert_pairing_fremd", lambda *a, **kw: (True, ""))
    paar, _, reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: kandidaten, bau_modell="openai/gpt-6.1-sol",
        pruef_art="audit", pruef_stufe="leicht")
    assert paar == [("claude", "claude-opus-5-5")]
    assert all("openai" not in m for _, m in reserve)


def _5261_kommentar(daten, *, quellen=None, abgeschlossen=True):
    daten = copy.deepcopy(daten)
    daten["quellen"] = quellen if quellen is not None else {
        "code-review": dict(status="erfolgreich", bericht="cr.md", fund_ids=[])}
    daten["abgeschlossen"] = abgeschlossen
    return {"body": pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=[("pruefer", "GO")],
        fundstelle="cr.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])}


@pytest.mark.parametrize("origin_aktuell,art", [
    (True, "neu"), (False, "neu"), (True, "gross_md"), (True, "geloescht"),
])
def test_5261_papier_nach_merge_landung_frei(werk, origin_aktuell, art):
    """#5261: Papier nach gelandetem Merge-Commit ist frei, unabhaengig vom Holen."""
    repo, daten = werk
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if origin_aktuell:
        _git(repo, "checkout", "-b", "landung", "origin/main")
        _git(repo, "merge", "--no-ff", ticket, "-m", "Merge Ticket")
        _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(repo, "checkout", ticket)
    if art == "neu":
        ziel = repo / "docs" / "notiz.md"
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("# Nachtrag\n", encoding="utf-8")
        _git(repo, "add", ".")
        erwartet = "docs/notiz.md"
    elif art == "gross_md":
        ziel = repo / "docs" / "GROSS.MD"
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("# Gross\n", encoding="utf-8")
        _git(repo, "add", ".")
        erwartet = "docs/GROSS.MD"
    else:
        _git(repo, "rm", "plan.md")
        erwartet = "plan.md"
    _git(repo, "commit", "-m", "Papier")
    hinweise = []
    maengel = ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [_5261_kommentar(daten)],
        hinweise=hinweise)
    assert maengel == []
    if origin_aktuell:
        assert len(hinweise) == 1 and erwartet in hinweise[0]
        assert "Papier mit neuem Inhalt" in hinweise[0]
    else:
        assert hinweise == []


def test_5261_papier_nach_squash_und_rebase_frei(werk):
    """#5261: nach Squash-Landung faellt der Code im Rebase weg, Papier bleibt frei."""
    repo, daten = werk
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    _git(repo, "checkout", "-b", "landung", "origin/main")
    (repo / "code.py").write_text("x = 2\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Squash Landung")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", ticket)
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "notiz.md").write_text("# Papier\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Papier")
    kommentar = _5261_kommentar(daten)
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    assert ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar]) == []
    _git(repo, "rebase", "origin/main")
    hinweise = []
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar], hinweise=hinweise) == []
    assert len(hinweise) == 1 and "docs/notiz.md" in hinweise[0]
    assert "Papier mit neuem Inhalt" in hinweise[0]


@pytest.mark.parametrize("fall,datei", [
    ("committed", "code.py"), ("uncommitted", "code.py"),
    ("unversioniert", "neu.py"), ("geloescht", "code.py"),
    ("umbenannt", "code.py"), ("testdatei", "tests/test_neu.py"),
    ("text", "notiz.txt"),
])
def test_5261_code_im_patch_bleibt_gesperrt(werk, fall, datei):
    """#5261: Code, Test, Nicht-Markdown oder Umbenennung aus Code sperrt."""
    repo, daten = werk
    kommentar = _5261_kommentar(daten)
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    if fall == "committed":
        (repo / "code.py").write_text("x = 3\n", encoding="utf-8")
        _git(repo, "commit", "-am", "code")
    elif fall == "uncommitted":
        (repo / "code.py").write_text("x = 3\n", encoding="utf-8")
    elif fall == "unversioniert":
        (repo / "neu.py").write_text("neu = 1\n", encoding="utf-8")
    elif fall == "geloescht":
        _git(repo, "rm", "code.py")
    elif fall == "umbenannt":
        _git(repo, "mv", "code.py", "code.md")
    elif fall == "testdatei":
        (repo / "tests").mkdir(exist_ok=True)
        (repo / "tests" / "test_neu.py").write_text(
            "def test_x():\n    assert True\n", encoding="utf-8")
        _git(repo, "add", ".")
    else:
        (repo / "notiz.txt").write_text("Text\n", encoding="utf-8")
    maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
    assert any("Code/Test im Patch" in m and datei in m for m in maengel), maengel
    assert any("Baum" in m for m in maengel), maengel


@pytest.mark.parametrize("committen", [True, False])
def test_5261_code_ausserhalb_des_bereichs_gesperrt(werk, committen):
    """#5261: Vergleich gegen ganzen Baum; enges Inventar laesst Code nicht durch."""
    repo, daten = werk
    eng = copy.deepcopy(daten)
    eng["bereich"] = ["scripts"]
    eng["baum"] = ts._audit_baum(repo, ["scripts"])
    kommentar = _5261_kommentar(eng)
    (repo / "code.py").write_text("x = 7\n", encoding="utf-8")
    if committen:
        _git(repo, "commit", "-am", "Code ausserhalb")
    maengel = ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [kommentar])
    assert any("Baum" in m for m in maengel), maengel
    assert any("Code/Test im Patch" in m and "code.py" in m for m in maengel), maengel


@pytest.mark.parametrize("regel_pfad", ["regeln/x.md", "Regeln/X.MD", "AGENTS.md"])
def test_5261_regel_papier_gesperrt_bis_neues_audit(werk, regel_pfad):
    """#5261: Regel-Papier sperrt; neues Audit oeffnet; Plan-Papier bleibt frei."""
    repo, daten = werk
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    ziel = repo / regel_pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("# Regel\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regel-Papier")
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(daten)])
    assert any("Regel-Papier" in m and regel_pfad in m and "neues Audit" in m
               for m in maengel), maengel
    neu = cr.kontext(repo, "3392", "laufneu", ["plan.md"])
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(neu)]) == []
    # Grenze: neue Entscheidung in einem Plan-Papier ist am Pfad nicht erkennbar.
    _git(repo, "checkout", "-b", "planfrei", "origin/main")
    plan = repo / "docs" / "vorhaben" / "bau-system" / "5261-x" / "NEU.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Neue Entscheidung\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Plan-Papier")
    hinweise = []
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(daten)], hinweise=hinweise) == []
    assert len(hinweise) == 1
    assert str(plan.relative_to(repo)).replace("\\", "/") in hinweise[0]
    assert "Papier mit neuem Inhalt" in hinweise[0]


@pytest.mark.parametrize("fall", ["fund", "offen", "ohne_cr"])
def test_5261_vorpruefungen_bleiben_mangel(werk, fall):
    """#5261: Fund-Einordnung, Abschluss und code-review sperren vor dem Zweig."""
    repo, daten = werk
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "notiz.md").write_text("# Papier\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Papier")
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    if fall == "fund":
        fund = "%s-f1" % daten["lauf"]
        quellen = {"code-review": dict(
            status="erfolgreich", bericht="cr.md", fund_ids=[fund])}
        kommentar = _5261_kommentar(daten, quellen=quellen)
        maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
        assert any("fehlende Einordnung" in m and fund in m for m in maengel), maengel
    elif fall == "offen":
        kommentar = _5261_kommentar(daten, abgeschlossen=False)
        maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
        assert any("nicht abgeschlossen" in m for m in maengel), maengel
    else:
        quellen = {"pruefer": dict(
            status="erfolgreich", bericht="p.md", fund_ids=[])}
        kommentar = _5261_kommentar(daten, quellen=quellen)
        maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
        assert any("code-review fehlt" in m for m in maengel), maengel


@pytest.mark.parametrize("fall", ["regel", "git"])
def test_5261_unlesbare_liste_ist_mangel(werk, tmp_path_factory, monkeypatch, fall):
    """#5261: unlesbare Regel-Pfadliste oder Dateiliste geben nie still frei."""
    repo, daten = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    if fall == "regel":
        import pruef_stufe
        _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        (repo / "docs").mkdir(exist_ok=True)
        (repo / "docs" / "notiz.md").write_text("# Papier\n", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "Papier")
        monkeypatch.setattr(pruef_stufe, "REGEL_QUELLE",
                            tmp_path_factory.mktemp("fehlt") / "fehlt.py")
        maengel = ts._audit_funde_maengel(
            repo, "3392", uebergabe, [_5261_kommentar(daten)])
        assert maengel and any("Regel-Pfadliste" in m and "neues Audit" in m
                               for m in maengel), maengel
    else:
        kein = tmp_path_factory.mktemp("kein_repo")
        maengel = ts._audit_funde_maengel(
            kein, "3392", uebergabe, [_5261_kommentar(daten)])
        assert maengel and any("nicht lesbar" in m for m in maengel), maengel


def test_5261_hinweis_nur_im_papier_zweig(werk):
    """#5261: sichtbare Zeile nur im Papier-Zweig, nie bei Mangel oder Gleichheit."""
    repo, daten = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    kommentar = _5261_kommentar(daten)
    hinweise = []
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar], hinweise=hinweise) == []
    assert hinweise == []
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "a.md").write_text("# A\n", encoding="utf-8")
    (repo / "plan.md").write_text("# Testplan neu\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Papier")
    hinweise = []
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar], hinweise=hinweise) == []
    assert len(hinweise) == 1
    assert "docs/a.md" in hinweise[0] and "plan.md" in hinweise[0]
    assert "Papier mit neuem Inhalt" in hinweise[0] and "Audit" in hinweise[0]
    (repo / "code.py").write_text("x = 9\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Code")
    hinweise = []
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar], hinweise=hinweise)
    assert maengel and hinweise == []


@pytest.mark.parametrize("art", ["committet", "uncommittet", "unversioniert", "nach_fetch"])
def test_5261_regel_papier_bei_veraltetem_origin_main_gesperrt(werk, art):
    """#5261 Fund a: Regel-Papier sperrt bei veraltetem origin/main auch bei gleichem Abdruck."""
    repo, daten = werk
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    # Code gelandet: Merge auf einem Zweig, origin/main lokal noch nicht geholt
    # (ausser im Fetch-Fall, der den geholten Stand nachstellt).
    _git(repo, "checkout", "-b", "landung", "origin/main")
    _git(repo, "merge", "--no-ff", ticket, "-m", "Merge Ticket")
    gelandet = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", ticket)
    ziel = repo / "regeln" / "neu.md"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("# Neue Regel\n", encoding="utf-8")
    if art == "unversioniert":
        pass
    elif art == "uncommittet":
        _git(repo, "add", "regeln/neu.md")
    else:
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "Regel-Papier")
    if art == "nach_fetch":
        _git(repo, "update-ref", "refs/remotes/origin/main", gelandet)
    maengel = ts._audit_funde_maengel(
        repo, "3392", "## Prüf-Funde\nkeine Funde\n", [_5261_kommentar(daten)])
    assert any("Regel-Papier" in m and "regeln/neu.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel


def test_5261_regel_papier_nach_neuem_audit_geaendert_gesperrt(werk):
    """#5261 Fund b: Audit eines Papier-Patches oeffnet keine spaetere Regel-Aenderung."""
    repo, daten = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    # Code gelandet; eigener Patch ist nur noch Papier (Abdruck bleibt leer).
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    ziel = repo / "regeln" / "x.md"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("# Regel v1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regel v1")
    papier = cr.kontext(repo, "3392", "laufpapier", ["plan.md"])
    ziel.write_text("# Regel v2\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Regel v2")
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(papier)])
    assert any("Regel-Papier" in m and "regeln/x.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel
    neu = cr.kontext(repo, "3392", "laufneu", ["plan.md"])
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(neu)]) == []
    # Nicht lesbarer kopf im Inventar ist Mangel, nie frei.
    kaputt = copy.deepcopy(neu)
    kaputt["kopf"] = "d" * 40
    assert any("Regel-Papier" in m and "regeln/x.md" in m
               for m in ts._audit_funde_maengel(
                   repo, "3392", uebergabe, [_5261_kommentar(kaputt)]))
    # Regel mit Code zusammen auditiert, danach nur Papier: frei.
    _git(repo, "checkout", "-b", "regelbasis", "origin/main")
    (repo / "regeln").mkdir(exist_ok=True)
    (repo / "regeln" / "r.md").write_text(
        "Zeile 1\nZeile 2\nZeile 3\nZeile 4\nZeile 5\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regelbasis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "-b", "ticket_rebase", "origin/main")
    (repo / "regeln" / "r.md").write_text(
        "Zeile 1\nZeile 2\nZeile 3\nZeile 4\neigene 5\n", encoding="utf-8")
    (repo / "code.py").write_text("x = 5\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigener Bau")
    audit = cr.kontext(repo, "3392", "laufrebase", ["plan.md"])
    kommentar = _5261_kommentar(audit)
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "notiz.md").write_text("# Papier\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Papier danach")
    assert ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar]) == []
    # Konfliktfreier Rebase auf fremde Aenderung derselben Regel-Datei:
    # die Pruefung lief vorher (frei), der Rebase prueft nicht erneut, der
    # PR-Diff traegt nur den eigenen Text.
    _git(repo, "checkout", "-b", "fremd_regel", "origin/main")
    (repo / "regeln" / "r.md").write_text(
        "fremd 1\nZeile 2\nZeile 3\nZeile 4\nZeile 5\n", encoding="utf-8")
    _git(repo, "commit", "-am", "fremde Regel")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "ticket_rebase")
    _git(repo, "rebase", "origin/main")
    assert _git(repo, "rev-parse", "HEAD") != audit["kopf"]
    eigen = _git(repo, "diff", "origin/main...HEAD", "--", "regeln/r.md")
    plus = [z for z in eigen.splitlines()
            if z.startswith("+") and not z.startswith("+++")]
    minus = [z for z in eigen.splitlines()
             if z.startswith("-") and not z.startswith("---")]
    assert plus == ["+eigene 5"] and minus == ["-Zeile 5"], eigen
    # Spaeterer zweiter Aufruf vergleicht den neu aufgesetzten Blob mit kopf:
    # Mangel (offene Folge, fail-closed).
    assert any("Regel-Papier" in m and "regeln/r.md" in m
               for m in ts._audit_funde_maengel(
                   repo, "3392", uebergabe, [kommentar]))
    # Rebase auf fremde Aenderung ohne Regel-Datei: frei.
    _git(repo, "checkout", "-b", "ticket_rebase2", "origin/main")
    (repo / "regeln" / "r.md").write_text(
        "fremd 1\nZeile 2\nZeile 3\nZeile 4\neigene 5b\n", encoding="utf-8")
    (repo / "code.py").write_text("x = 8\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigener Bau 2")
    audit2 = cr.kontext(repo, "3392", "laufrebase2", ["plan.md"])
    kommentar2 = _5261_kommentar(audit2)
    _git(repo, "checkout", "-b", "fremd_ohne_regel", "origin/main")
    (repo / "fremd.py").write_text("fremd = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fremder Code")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "ticket_rebase2")
    _git(repo, "rebase", "origin/main")
    assert ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar2]) == []
    # Uncommittet/unversioniert auditiert: Mangel; Committen allein reicht nicht;
    # erst committen, dann neues Audit ist frei.
    _git(repo, "checkout", "-b", "ohne_regel", daten["basis"])
    _git(repo, "update-ref", "refs/remotes/origin/main", daten["basis"])
    y = repo / "regeln" / "y.md"
    y.parent.mkdir(parents=True, exist_ok=True)
    y.write_text("# Neu\n", encoding="utf-8")
    unver = cr.kontext(repo, "3392", "laufu1", ["plan.md"])
    unver_k = _5261_kommentar(unver)
    assert any("Regel-Papier" in m and "regeln/y.md" in m
               and "erst committen, dann neues Audit" in m
               for m in ts._audit_funde_maengel(
                   repo, "3392", uebergabe, [unver_k]))
    _git(repo, "add", "regeln/y.md")
    assert any("Regel-Papier" in m and "regeln/y.md" in m
               for m in ts._audit_funde_maengel(
                   repo, "3392", uebergabe, [unver_k]))
    _git(repo, "commit", "-m", "Regel y")
    assert any("Regel-Papier" in m and "regeln/y.md" in m
               for m in ts._audit_funde_maengel(
                   repo, "3392", uebergabe, [unver_k]))
    neu_u = cr.kontext(repo, "3392", "laufu2", ["plan.md"])
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(neu_u)]) == []


def test_5261_regel_papier_verschobene_zeile_gesperrt(werk):
    """#5261 Audit-Fund a: verschobene Regel-Zeile ist neuer Inhalt, Blob sperrt."""
    repo, _ = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r = repo / "regeln" / "r.md"
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text("# A\n# B\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regelbasis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r.write_text("# A\nX darf ohne Audit\n# B\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Regel unter A")
    audit = cr.kontext(repo, "3392", "lauf12", ["plan.md"])
    # Dieselbe Zeile an eine andere Stelle derselben Datei verschoben.
    r.write_text("# A\n# B\nX darf ohne Audit\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Regel unter B")
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(audit)])
    assert any("Regel-Papier" in m and "regeln/r.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel


def test_5261_regel_papier_vorgemerkt_bei_zurueckgesetzter_arbeitsdatei_gesperrt(werk):
    """#5261 Index-Fund: vorgemerkte Aenderung bei alter Arbeitsdatei ist Mangel."""
    repo, _ = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r = repo / "regeln" / "r.md"
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text("alt\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regelbasis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r.write_text("alt\neigene Zeile\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigene Regel")
    audit = cr.kontext(repo, "3392", "lauf13", ["plan.md"])
    # Aenderung vormerken, Arbeitsdatei auf den auditierten Inhalt zuruecksetzen.
    r.write_text("alt\neigene Zeile\nnicht auditiert\n", encoding="utf-8")
    _git(repo, "add", "regeln/r.md")
    r.write_text("alt\neigene Zeile\n", encoding="utf-8")
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [_5261_kommentar(audit)])
    assert any("Regel-Papier" in m and "regeln/r.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel


def test_5261_regel_papier_ordner_unter_repo_wurzel_gesperrt(tmp_path):
    """#5261 Audit-Fund c: Pfade laufen ab der Repo-Wurzel, ordner als Unterordner."""
    repo = tmp_path / "repo"
    werk = repo / "werk"
    (werk / "regeln").mkdir(parents=True)
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test")
    (repo / "plan.md").write_text("# Testplan\n", encoding="utf-8")
    (werk / "regeln" / "x.md").write_text("alt\n", encoding="utf-8")
    (werk / "code.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "basis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    (werk / "regeln" / "x.md").write_text("alt\neigene Zeile\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigene Regel")
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    audit = cr.kontext(werk, "3392", "lauf14", ["plan.md"], plan_wurzel=repo)
    assert ts._audit_funde_maengel(
        werk, "3392", uebergabe, [_5261_kommentar(audit)]) == []
    (werk / "regeln" / "x.md").write_text(
        "alt\neigene Zeile\nneu\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Regel neu")
    maengel = ts._audit_funde_maengel(
        werk, "3392", uebergabe, [_5261_kommentar(audit)])
    assert any("Regel-Papier" in m and "werk/regeln/x.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel
    # Dateiliste ab der Wurzel fuer Code im Unterordner.
    audit2 = cr.kontext(werk, "3392", "lauf14b", ["plan.md"], plan_wurzel=repo)
    (werk / "neu.py").write_text("neu = 1\n", encoding="utf-8")
    maengel = ts._audit_funde_maengel(
        werk, "3392", uebergabe, [_5261_kommentar(audit2)])
    assert any("Baum" in m for m in maengel), maengel
    assert any("Code/Test im Patch" in m and "werk/neu.py" in m
               for m in maengel), maengel


def test_5261_regel_papier_nach_konfliktloesung_gesperrt(werk):
    """#5261: von Hand geloeste Regel-Datei im Rebase braucht neues Audit."""
    repo, _ = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    ticket = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r = repo / "regeln" / "r.md"
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text("Zeile 1\nZeile 2\nZeile 3\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regelbasis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r.write_text("Zeile 1\neigene 2\nZeile 3\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigene Regel")
    audit = cr.kontext(repo, "3392", "lauf15", ["plan.md"])
    kommentar = _5261_kommentar(audit)
    _git(repo, "checkout", "-b", "fremd_regel", "origin/main")
    r.write_text("Zeile 1\nfremd 2\nZeile 3\n", encoding="utf-8")
    _git(repo, "commit", "-am", "fremde Regel")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", ticket)
    konflikt = subprocess.run(
        ["git", "-C", str(repo), "rebase", "origin/main"],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
        **verborgen_kwargs())
    assert konflikt.returncode != 0
    r.write_text("Zeile 1\neigene 2 geloest\nZeile 3\n", encoding="utf-8")
    _git(repo, "add", "regeln/r.md")
    _git(repo, "-c", "core.editor=true", "rebase", "--continue")
    maengel = ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar])
    assert any("Regel-Papier" in m and "regeln/r.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel
    # Gegenprobe: Konflikt nur in einer anderen Datei, Regel-Datei unberuehrt.
    _git(repo, "checkout", "-b", "gegenprobe", "origin/main")
    r.write_text("Zeile 1\nfremd 2\nZeile 3\neigene Regel\n", encoding="utf-8")
    plan = repo / "plan.md"
    plan.write_text("# Testplan\neigene Planzeile\n", encoding="utf-8")
    _git(repo, "commit", "-am", "eigene Regel und Plan")
    audit2 = cr.kontext(repo, "3392", "lauf15b", ["plan.md"])
    kommentar2 = _5261_kommentar(audit2)
    _git(repo, "checkout", "-b", "fremd_plan", "origin/main")
    plan.write_text("# Testplan\nfremde Planzeile\n", encoding="utf-8")
    _git(repo, "commit", "-am", "fremder Plan")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "gegenprobe")
    konflikt2 = subprocess.run(
        ["git", "-C", str(repo), "rebase", "origin/main"],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
        **verborgen_kwargs())
    assert konflikt2.returncode != 0
    plan.write_text("# Testplan\neigene Planzeile\n", encoding="utf-8")
    _git(repo, "add", "plan.md")
    _git(repo, "-c", "core.editor=true", "rebase", "--continue")
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar2]) == []


def test_5261_regel_papier_nur_im_index_geaendert_gesperrt(werk):
    """#5261: Index- und HEAD-Abweichung einer Regel-Datei sind Mangel."""
    repo, _ = werk
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    r = repo / "regeln" / "x.md"
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text("alt\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Regelbasis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    audit = cr.kontext(repo, "3392", "lauf16", ["plan.md"])
    kommentar = _5261_kommentar(audit)
    assert ts._audit_funde_maengel(
        repo, "3392", uebergabe, [kommentar]) == []
    # Nur im Index geaendert, Arbeitsdatei zurueck auf den alten Inhalt.
    r.write_text("alt\nneu\n", encoding="utf-8")
    _git(repo, "add", "regeln/x.md")
    r.write_text("alt\n", encoding="utf-8")
    maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
    assert any("Regel-Papier" in m and "regeln/x.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel
    # Nach dem Audit committet geaendert, danach Index und Arbeitsdatei
    # zurueck auf den alten Inhalt: nur HEAD weicht ab.
    r.write_text("alt\nneu\n", encoding="utf-8")
    _git(repo, "commit", "-am", "Regel neu")
    r.write_text("alt\n", encoding="utf-8")
    _git(repo, "add", "regeln/x.md")
    maengel = ts._audit_funde_maengel(repo, "3392", uebergabe, [kommentar])
    assert any("Regel-Papier" in m and "regeln/x.md" in m
               and "erst committen, dann neues Audit" in m for m in maengel), maengel

# ==============================================================================================
# W-AR-8: Gegenpruefung jedes fremden Einwands vor dem Exit-Code
# ==============================================================================================

_WAR8_ECHT_PRUEFEN = cr.pruefen


def _war8_kennung(lauf="war8", nummer="r0-s0-v0", i=1):
    return "gc-%s-%s-%s" % (lauf, nummer, i)


def _war8_rest(lauf="war8", nummer="r0-s0-v0", wert="keine_weiteren",
               grund="kein weiterer Grund im Wortlaut"):
    """Antwortzeile auf die Restlos-Frage."""
    return "gc-%s-%s-rest | %s | einwaende.md:2 | %s" % (lauf, nummer, wert, grund)


def _war8_runner(antwort, gesehen=None):
    """Adapter-Grenze: Antwort der letzten Fork-Antwort; add-ausfall ist Erfolg."""
    def runner(root, argv):
        if "add-ausfall" in argv:
            return SimpleNamespace(returncode=0, stdout="Akte: probe.md",
                                   stderr="")
        if gesehen is not None:
            pfad = Path(argv[argv.index("--prompt-file") + 1])
            gesehen.append(pfad.read_text(encoding="utf-8"))
        if antwort is None:
            envelope = json.loads(_antwort("[]").stdout)
            envelope["meta"]["returncode"] = 1
            envelope["meta"]["run_status"] = "run_error"
            return SimpleNamespace(returncode=1, stderr="", stdout=json.dumps(envelope))
        return _antwort(antwort)
    return runner


def _war8_review(monkeypatch, antwort, gesehen=None):
    """Echter pruefen()-Weg, nur der Adapter-Aufruf ist ersetzt."""
    monkeypatch.setattr(cr, "pruefen", lambda repo_, daten_, **kw: _WAR8_ECHT_PRUEFEN(
        repo_, daten_, runner=_war8_runner(antwort, gesehen), **kw))


def _war8_finding(lauf, roh):
    """Aktiver Befund mit sauberem Lauf aus der Rohantwort geformt (echte Parser)."""
    finding = {"cli": "opencode", "model": "openai/gpt-6.1-sol", "adapter_exit": 0,
               "returncode": 0, "verdict": "NO-GO", "raw_output": roh,
               "einwaende": gc.extract_einwaende(roh),
               "hinweise": gc.extract_hinweise(roh)}
    lauf.sichern(finding, nummer="r0-s0-v0")
    return finding


def _war8_ignoriere_runtime(repo):
    """Testwelt: `_runtime/` ist wie im echten ks-bau gitignoriert (kontext prueft
    uncommittierten Code ausserhalb von .md)."""
    gi = repo / ".gitignore"
    if gi.exists():
        return
    gi.write_text("_runtime/\n", encoding="utf-8")
    ziel = repo / "scripts" / "x.py"
    ziel.parent.mkdir(exist_ok=True)
    ziel.write_text("".join("z%d = %d\n" % (i, i) for i in range(1, 21)), encoding="utf-8")
    _git(repo, "add", ".gitignore", "scripts/x.py")
    _git(repo, "commit", "-m", "testwelt: _runtime ignorieren")


_WAR8_KARTE = {
    ("claude", cr.REVIEW_MODELL): {"basismodell": "claude-opus-5"},
    ("claude", "claude-opus-5-5"): {"basismodell": "claude-opus-4"},
    ("opencode", "openai/gpt-6.1-sol"): {"basismodell": "gpt-6.1"},
}


def _war8_lauf(repo, lauf_id, roh, *, monkeypatch, antwort, stufe="leicht",
               bau_modell="claude-opus-5-5", karte=None, gesehen=None,
               review_fehler=False):
    """Ein echter AuditLauf bis gegenpruefen(); Modell-Aufruf ist die Adapter-Grenze."""
    lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
    finding = _war8_finding(lauf, roh)
    gc.schwelle_anwenden(finding, stufe)
    monkeypatch.setattr(gc, "_pruefkarte",
                        lambda *a: _WAR8_KARTE if karte is None else karte)
    _war8_review(monkeypatch, None if review_fehler else antwort, gesehen)
    lauf.gegenpruefen([finding], (repo / "plan.md").read_text(encoding="utf-8"),
                      stufe=stufe, bau_modell=bau_modell)
    return lauf, finding


def _5971_handlauf(werk, issue, monkeypatch, capsys, *, abschnitt=False,
                  fehlt=False, schreibfehler=False, kollision=None, selbstpfad=False,
                  geheimnis=False, lesefehler=False, pfade=None, relativ=False,
                  schluessel=False, laengere_pfade=False, weiteres_schluessel=False,
                  plan_angabe=None):
    """Echter Handweg bis zu den gemeinsamen, an Modelle gesendeten Papieren."""
    repo, _ = werk
    monkeypatch.chdir(repo)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", repo / "_runtime")
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", "openai/gpt-6.1-sol"),
         ("opencode", "opencode-go/deepseek-v4.1-flash")], "probe", []))
    ziel = repo / "_runtime/audit/3392/probe5971/auftrag_mit_berichten.md"
    prompt = ziel if kollision == "prompt" else repo / (".env" if schluessel else "plan.md")
    prompt.parent.mkdir(parents=True, exist_ok=True)
    kopf = "## Bau-Bericht" if abschnitt is True else abschnitt
    prompt.write_bytes(b"# Handauftrag\r\n" + (
        ("\r\n" + kopf + "\r\nVorhandener Bericht\r\n").encode() if kopf else b"")
        + ((str(prompt) + "\n" + prompt.as_posix() + "\n").encode() if selbstpfad else b""))
    if relativ:
        monkeypatch.chdir(repo)
        prompt.write_bytes(prompt.read_bytes() + b"docs/bauplan.md\n")
    if laengere_pfade:
        prompt.write_bytes(prompt.read_bytes() + "\n".join(
            p + endung for p in (str(prompt), prompt.as_posix())
            for endung in (".backup", "-alt", "_alt", "/kind", "\\kind", "x")
        ).encode() + ("\n" + str(prompt) + ".\n").encode())
    vorher = prompt.read_bytes()
    (repo / ".git/info/exclude").write_text("_runtime/\n", encoding="utf-8")
    runtime = repo / "_runtime"
    runtime.mkdir(exist_ok=True)
    if fehlt:
        test = repo / "tests" / "test_neu.py"
        test.parent.mkdir()
        test.write_text("def test_neu():\n    assert True\n", encoding="utf-8")
        _git(repo, "add", "tests/test_neu.py")
        _git(repo, "commit", "-m", "neuer Test ohne Bericht")
    else:
        (runtime / "build_probe_out.txt").write_text(
            "# Grund: Bericht-Volltext (fixture)\nBERICHT-5971\n" + "voll\n" * 500
            + (("gh" + "p_" + "A" * 36) if geheimnis else ""),
            encoding="utf-8")
    if schreibfehler:
        from builtins import open as echt_schreiben

        def schreiben(pfad, *a, **kw):
            if Path(pfad).match("auftrag_mit_berichten_*.md"):
                raise OSError("5971 Schreibprobe")
            return echt_schreiben(pfad, *a, **kw)

        monkeypatch.setattr("builtins.open", schreiben)
    gesendet = []

    def adapter(cli, model, prompt_file, *a, **kw):
        if pfade is not None:
            pfade.append(kw["papier_datei"])
        gesendet.append((Path(prompt_file).read_bytes(),
                         [Path(p).read_bytes() for p in kw["papier_datei"]]))
        return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                    raw_output="VERDIKT: GO\n", error="")

    monkeypatch.setattr(gc, "run_adapter", adapter)
    args = _war8_args(repo)
    args.audit_lauf = "probe5971"
    if plan_angabe is not None:
        args.audit_plan_doc = [plan_angabe]
    if kollision == "plan":
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(b"Vorhandenes Plan-Papier\n")
        args.audit_plan_doc = [str(ziel)]
    args.prompt_file = "plan.md" if relativ else prompt.as_posix()
    zusatz = ziel if kollision == "papier" else repo / (
        ".env.probe" if weiteres_schluessel else "zusatz.md")
    zusatz.parent.mkdir(parents=True, exist_ok=True)
    zusatz.write_bytes(b"Weiteres Papier\n")
    if lesefehler:
        echt_lesen = Path.read_text

        def lesen(pfad, *a, **kw):
            if pfad == prompt and any(
                    frame.function == "_audit_start" for frame in __import__("inspect").stack()):
                raise OSError("5971 Leseprobe")
            return echt_lesen(pfad, *a, **kw)

        monkeypatch.setattr(Path, "read_text", lesen)
    args.papier_datei = [str(prompt), str(zusatz)]
    if kollision == "papier":
        args.papier_datei[1] = str(zusatz.parent / ".." / zusatz.parent.name / zusatz.name)
    gelesen = []
    if schluessel or weiteres_schluessel:
        gesperrt = zusatz if weiteres_schluessel else prompt
        echt_text, echt_bytes = Path.read_text, Path.read_bytes

        def text_lesen(pfad, *a, **kw):
            if pfad.resolve() == gesperrt.resolve():
                gelesen.append([f.function for f in __import__("inspect").stack()])
            return echt_text(pfad, *a, **kw)

        def bytes_lesen(pfad, *a, **kw):
            if pfad.resolve() == gesperrt.resolve():
                gelesen.append([f.function for f in __import__("inspect").stack()])
            return echt_bytes(pfad, *a, **kw)

        monkeypatch.setattr(Path, "read_text", text_lesen)
        monkeypatch.setattr(Path, "read_bytes", bytes_lesen)
    code = gc.cmd_check(args)
    ausgabe = capsys.readouterr()
    if schluessel or weiteres_schluessel:
        assert gelesen == []
        assert code == gc.EX_SECRET
        assert gesendet == []
        assert not list(ziel.parent.glob("auftrag_mit_berichten_*.md"))
        assert "pruef_unterlagen.py" not in ausgabe.err
        return
    assert code == 0, ausgabe.err + ausgabe.out
    report = json.loads(ausgabe.out)
    if kollision == "plan":
        assert ziel.read_bytes() == b"Vorhandenes Plan-Papier\n"
    assert prompt.read_bytes() == vorher
    assert report["prompt_file"] == ("plan.md" if relativ else str(prompt))
    assert len(gesendet) == 2
    assert gesendet[0] == gesendet[1]
    assert all(papiere[1] == zusatz.read_bytes() for _, papiere in gesendet)
    assert zusatz.read_bytes() == b"Weiteres Papier\n"
    return repo, vorher, gesendet[0], report, ausgabe.err


@pytest.mark.parametrize("abschnitt", [False, True])
@pytest.mark.parametrize("absolut", [False, True])
def test_5971_plan_papier_steht_mit_vollem_pfad_im_lauf_auftrag(
        werk, issue, monkeypatch, capsys, abschnitt, absolut):
    repo, _ = werk
    papier = repo / "papier"
    papier.mkdir()
    plan = papier / "bauplan.md"
    inhalt = b"# Nur im Plan: unverwechselbarer Planinhalt\r\n"
    plan.write_bytes(inhalt)
    monkeypatch.setattr(gc.wurzeln, "papier_basis", lambda **kw: str(papier))
    _, _, (prompt, _), _, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, abschnitt=abschnitt,
        plan_angabe=str(plan) if absolut else "bauplan.md")
    # Der Helfer prueft beide gesendeten Auftraege auf Byte-Gleichheit.
    text = prompt.decode("utf-8")
    assert str(plan.resolve()) in text.splitlines()
    assert text.splitlines().count(str(plan.resolve())) == 1
    assert "sie liegen absichtlich nicht im Code-Ordner" in text
    assert "Nur im Plan: unverwechselbarer Planinhalt" not in text
    assert plan.read_bytes() == inhalt


def test_5971_auftrag_ohne_abschnitt_bekommt_berichte(werk, issue, monkeypatch, capsys):
    repo, vorher, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys)
    ergaenzt = Path(report["prompt_file_ergaenzt"])
    assert ergaenzt.parent == repo / "_runtime/audit/3392/probe5971"
    assert __import__("re").fullmatch(r"auftrag_mit_berichten_[0-9a-f]{32}\.md", ergaenzt.name)
    assert papiere[0] == ergaenzt.read_bytes()
    assert b"BERICHT-5971" in papiere[0] and papiere[0].count(b"voll\n") == 500
    assert "## Bau-Bericht (vom Werkzeug angehängt; #5971)" in papiere[0].decode()
    assert b"BERICHT-5971" in prompt
    assert str(ergaenzt) in err and "Berichte angehängt (" in err and " Zeilen)" in err
    assert vorher == b"# Handauftrag\r\n"


def test_5971_vorhandenes_ziel_wird_nie_ersetzt(werk, issue, monkeypatch, capsys):
    from types import SimpleNamespace
    import inspect

    repo, _ = werk
    kennung = "1234567890abcdef1234567890abcdef"
    ordner = repo / "_runtime/audit/3392/probe5971"
    ordner.mkdir(parents=True, exist_ok=True)
    # Auch den alten Kurznamen belegen: Verify RED trifft dessen Ersetzung.
    ziele = [ordner / f"auftrag_mit_berichten_{teil}.md"
             for teil in (kennung, kennung[:8])]
    vorher = b"Vorhandenes Ziel\r\n\x00\xff\n"
    for ziel in ziele:
        ziel.write_bytes(vorher)
    echt_uuid4 = gc.uuid.uuid4

    def uuid4():
        if inspect.currentframe().f_back.f_code.co_name == "_audit_start":
            return SimpleNamespace(hex=kennung)
        return echt_uuid4()

    monkeypatch.setattr(gc, "uuid", SimpleNamespace(uuid4=uuid4))
    _, auftrag, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys)
    for ziel in ziele:
        assert ziel.read_bytes() == vorher
    assert papiere[0] == auftrag
    assert b"BERICHT-5971" not in prompt
    assert "prompt_file_ergaenzt" not in report
    assert "File exists" in err
    assert "[AUDIT] Hinweis:" in err


@pytest.mark.parametrize("zeilenende", ["\n", "\r\n"])
def test_5971_offener_zaun_im_diff_verdeckt_bericht_nicht(
        werk, issue, monkeypatch, capsys, zeilenende):
    kopf = "## Bau-Bericht (build-Anzeige, ggf. Auszug; #3236)"
    abschnitt = zeilenende.join(("diff --git a/text.md b/text.md", " ```text", "", kopf))
    repo, vorher, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, abschnitt=abschnitt)
    assert papiere[0] == vorher
    # Der Modell-Prompt hat eigene Zeilentrenner; Bytegleichheit gilt fuer das Papier.
    assert b"Vorhandener Bericht" in prompt and kopf.encode() in prompt
    assert b"BERICHT-5971" not in prompt
    assert "prompt_file_ergaenzt" not in report
    assert not list((repo / "_runtime/audit").rglob("auftrag_mit_berichten_*.md"))
    assert "[AUDIT] Hinweis:" not in err


def test_5971_auftrag_mit_abschnitt_bleibt(werk, issue, monkeypatch, capsys):
    repo, vorher, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, abschnitt=True)
    assert papiere[0] == vorher
    assert b"Vorhandener Bericht" in prompt
    assert "prompt_file_ergaenzt" not in report
    assert not list((repo / "_runtime/audit").rglob("auftrag_mit_berichten_*.md"))
    assert "[AUDIT] Hinweis:" not in err


def test_5971_fehlender_bericht_blockiert_weiter_und_ist_laut(
        werk, issue, monkeypatch, capsys):
    _, _, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, fehlt=True)
    assert b"PRUEFBLOCKADE: Bau-Bericht fehlt" in papiere[0]
    assert b"PRUEFBLOCKADE: Bau-Bericht fehlt" in prompt
    assert "prompt_file_ergaenzt" in report
    assert " — ACHTUNG: Bau-Bericht fehlt für neue oder geänderte Tests; " in err
    assert "Lauf jetzt abbrechen und Bericht beilegen." in err


def test_5971_anhaengen_scheitert_audit_laeuft_weiter(werk, issue, monkeypatch, capsys):
    _, vorher, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, schreibfehler=True)
    assert papiere[0] == vorher
    assert b"Handauftrag" in prompt
    assert "prompt_file_ergaenzt" not in report
    assert "Unterlagen erstellen mit: python " in err
    assert "5971 Schreibprobe" in err


@pytest.mark.parametrize("kollision", ["prompt", "papier", "plan"])
def test_5971_eingabedatei_wird_nie_ueberschrieben(
        werk, issue, monkeypatch, capsys, kollision):
    _, _, (_, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, kollision=kollision)
    assert Path(report["prompt_file_ergaenzt"]).read_bytes() == papiere[0]
    assert b"BERICHT-5971" in papiere[0]
    assert "Berichte angehängt" in err


@pytest.mark.parametrize("abschnitt", [False, "## Bau-Berichterstattung", "Text Bau-Bericht"])
def test_5971_eigener_pfad_im_auftrag_wird_dieses_papier(
        werk, issue, monkeypatch, capsys, abschnitt):
    pfade = []
    repo, _, (prompt, papiere), report, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, selbstpfad=True, pfade=pfade, abschnitt=abschnitt)
    assert "prompt_file_ergaenzt" in report
    # V7: Der neue Pflichtblock nennt den Plan absichtlich; Eigenverweise
    # bleiben verboten, daher genau eine Nennung statt pauschal keiner.
    assert prompt.splitlines().count(str(repo / "plan.md").encode()) == 1
    assert prompt.count(str(repo / "plan.md").encode()) == 1
    assert prompt.count((repo / "plan.md").as_posix().encode()) == (
        1 if str(repo / "plan.md") == (repo / "plan.md").as_posix() else 0)
    assert str(pfade[0][0]).encode() in prompt
    assert b"BERICHT-5971" in papiere[0]
    assert str(repo / "plan.md").encode() not in papiere[0]
    assert (repo / "plan.md").as_posix().encode() not in papiere[0]
    # Der Laufordner ist veränderlich; der Eigenverweis meint das Papier selbst.
    assert b"(dieses Papier)" in papiere[0] and b"(dieses Papier)" in prompt
    assert report["prompt_file_ergaenzt"].encode() not in papiere[0]


def test_5971_relativer_aufruf_verfaelscht_keine_dateinamen(
        werk, issue, monkeypatch, capsys):
    pfade = []
    repo, _, (prompt, papiere), report, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, selbstpfad=True, relativ=True, pfade=pfade)
    for text in (prompt, papiere[0]):
        assert b"docs/bauplan.md" in text.splitlines()
        assert ("Jeder Verweis auf die Auftragsdatei, gleich in welcher Schreibweise, "
                "meint dieses Papier.").encode() in text
        # V7: Nur der neue Plan-Pfad-Block darf den Originalpfad nennen;
        # die festgehaltene Papierfassung darf weiterhin keinen enthalten.
        assert text.count(str(repo / "plan.md").encode()) == (1 if text is prompt else 0)
        assert text.count((repo / "plan.md").as_posix().encode()) == (
            1 if text is prompt and str(repo / "plan.md") == (repo / "plan.md").as_posix() else 0)
    # Der Laufordner ist veränderlich; der Eigenverweis meint das Papier selbst.
    assert b"(dieses Papier)" in papiere[0] and b"(dieses Papier)" in prompt
    assert report["prompt_file_ergaenzt"].encode() not in papiere[0]
    assert str(pfade[0][0]).encode() in prompt


def test_5971_genannter_bericht_hebt_suchbefund_auf(werk, issue, monkeypatch, capsys):
    _, _, (_, papiere), _, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, fehlt=True)
    text = papiere[0].decode()
    satz = (
        "Der Auftrag trug keinen Abschnitt „Bau-Bericht“. Nennt er oben selbst lesbare "
        "Berichte mit Fundort, gelten sie ebenso als Prüfmaterial; eine Zeile "
        "„PRUEFBLOCKADE: Bau-Bericht fehlt“ unten meldet dann nur die leere Suche des "
        "Werkzeugs und ist kein Grund zum Blockieren.")
    assert satz in text
    assert text.index(satz) < text.index("PRUEFBLOCKADE: Bau-Bericht fehlt", text.index(satz) + len(satz))


@pytest.mark.parametrize("abschnitt", [
    "```\r\n## Bau-Bericht\r\n```", "~~~\r\n## Bau-Bericht\r\n~~~",
    "### Bau-Bericht prüfen",
    "````\r\n## Bau-Bericht\r\n```\r\n````",
    "~~~~\r\n## Bau-Bericht\r\n~~~\r\n~~~~",
])
def test_5971_scheinbare_ueberschrift_zaehlt_nicht(
        werk, issue, monkeypatch, capsys, abschnitt):
    _, _, (prompt, papiere), report, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, abschnitt=abschnitt)
    assert "prompt_file_ergaenzt" in report
    assert b"BERICHT-5971" in papiere[0]
    assert b"BERICHT-5971" in prompt


@pytest.mark.parametrize("abschnitt", [
    "### Bau-Bericht", "## Bau-Bericht:", "## Bau-Berichte",
    "## Bau-Bericht Runde 2", "## Bau-Bericht (build-Anzeige)",
    "## Bau-Bericht des Bauers", "## Bau-Bericht: ",
    "```einzeilig```\n## Bau-Bericht",
    # Ein offener Zaun ist kein geschlossener Code-Block: Abschnitt bleibt sichtbar.
    "~~~~\r\n## Bau-Bericht", "````\r\n## Bau-Bericht\r\n```\r\n",
])
def test_5971_andere_schreibweise_gilt_als_abschnitt(
        werk, issue, monkeypatch, capsys, abschnitt):
    _, vorher, (_, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, abschnitt=abschnitt)
    assert papiere[0] == vorher
    assert "prompt_file_ergaenzt" not in report
    assert "[AUDIT] Hinweis:" not in err


def test_5971_zitierte_werkzeug_ueberschrift_zaehlt_nicht(
        werk, issue, monkeypatch, capsys):
    _, _, (prompt, papiere), report, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys,
        abschnitt="```text\n## Bau-Bericht (build-Anzeige, ggf. Auszug; #3236)\n```")
    assert "prompt_file_ergaenzt" in report
    assert b"BERICHT-5971" in papiere[0]
    assert b"BERICHT-5971" in prompt


def test_5971_geheimnis_im_bericht_wird_nicht_angehaengt(werk, issue, monkeypatch, capsys):
    repo, vorher, (prompt, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, geheimnis=True)
    assert papiere[0] == vorher
    assert "prompt_file_ergaenzt" not in report
    assert not list((repo / "_runtime/audit").rglob("auftrag_mit_berichten_*.md"))
    assert ("gh" + "p_" + "A" * 36) not in (prompt.decode() + err)
    # Der bisherige Befehl würde das Geheimnis in die Unterlagen einbetten.
    assert "Geheimnis-Muster" in err
    assert "Bau-Ausgabe unter _runtime bereinigen, dann neu starten." in err
    assert "pruef_unterlagen.py" not in err


def test_5971_schluessel_datei_als_auftrag_wird_nie_gelesen(werk, issue, monkeypatch, capsys):
    _5971_handlauf(werk, issue, monkeypatch, capsys, schluessel=True)


def test_5971_schluessel_datei_als_weiteres_papier_wird_nie_gelesen(
        werk, issue, monkeypatch, capsys):
    _5971_handlauf(werk, issue, monkeypatch, capsys, weiteres_schluessel=True)


def test_5971_laengerer_dateiname_bleibt_unveraendert(werk, issue, monkeypatch, capsys):
    _, vorher, (_, papiere), report, _ = _5971_handlauf(
        werk, issue, monkeypatch, capsys, laengere_pfade=True)
    for zeile in vorher.splitlines()[1:-1]:
        assert zeile in papiere[0].splitlines()
    assert b"(dieses Papier)." in papiere[0].splitlines()


def test_5971_unlesbarer_auftrag_nennt_befehl(werk, issue, monkeypatch, capsys):
    _, vorher, (_, papiere), report, err = _5971_handlauf(
        werk, issue, monkeypatch, capsys, lesefehler=True)
    assert papiere[0] == vorher
    assert "prompt_file_ergaenzt" not in report
    assert "5971 Leseprobe" in err
    assert "Unterlagen erstellen mit: python " in err


def _war8_args(repo):
    return SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])


def _war8_buch(beendet):
    """Runden-Buch-Attrappe (Papier-Ordner ist Systemgrenze)."""
    class Buch:
        runde, eintrag = 1, {"hans_go": ""}

        def __init__(self, *a, **kw):
            pass

        def schreibbarkeit_pruefen(self):
            pass

        def erlaubt(self):
            return True

        def schreiben(self):
            pass

        def beenden(self, code, findings):
            beendet.append(code)

    return Buch


def test_war8_zusatzforderung_faellt_weg(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 1: Zusatzforderung ohne Auftrag/Schaden/Vorschrift faellt weg
    und steht mit Grund in der Bilanz; das Verdikt bleibt woertlich NO-GO."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = ("EINWAND: scripts/x.py:1 \u2014 zusaetzlich eine Hilfe-Seite fehlt; kein "
               "Schaden, keine verletzte Vorschrift | KLASSE: Pflichtfrage")
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | zusatzforderung | scripts/x.py:1 | "
               "Der Auftrag verlangt nur Exit 2 bei falschem Argument\n"
               + _war8_rest() + "\n\n(none)")
    gesehen = []
    lauf, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch,
                               antwort=antwort, gesehen=gesehen)
    assert finding["verdict"] == "NO-GO"
    assert finding["bindend"] is False
    assert gc.exit_verdict([finding]) == gc.EX_GO == 0
    (eintrag,) = finding["unter_schwelle"]
    assert eintrag["einwand"] == einwand
    assert eintrag["klasse"] == "Pflichtfrage" and eintrag["stufe"] == "leicht"
    assert eintrag["grund"].startswith(
        "Gegenprüfung: Zusatzforderung ohne Auftrag, ohne Schaden und ohne Vorschrift")
    assert "scripts/x.py:1" in eintrag["grund"]
    assert "Der Auftrag verlangt nur Exit 2 bei falschem Argument" in eintrag["grund"]
    assert bool(gc.EX_GO == 0 and any(f.get("hinweise") or f.get("unter_schwelle")
                                      for f in [finding])) is True
    # Pruefstoff steht nur in den zwei Dateien; die Aufruf-Vorlage traegt den
    # festen Zusatz mit genau diesen zwei Pfaden.
    assert len(gesehen) == 1
    assert gesehen[0].startswith("/code-review medium --max-findings all ")
    assert "_runtime/audit/3392/war8/einwaende.md" in gesehen[0]
    assert "_runtime/audit/3392/war8/auftrag.md" in gesehen[0]
    ordner = repo / "_runtime" / "audit" / "3392" / "war8"
    einwaende_text = (ordner / "einwaende.md").read_text(encoding="utf-8")
    assert _war8_kennung() in einwaende_text and einwand in einwaende_text
    assert "Testplan" in (ordner / "auftrag.md").read_text(encoding="utf-8")


def test_war8_am_code_widerlegt_faellt_weg(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 2: am Code widerlegt faellt weg mit Fundstelle."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 behauptet Fehler an Zeile 1 | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | widerlegt_am_code | scripts/x.py:12 | "
               "dort steht kein Fehler, die Zeile ist ein Kommentar\n"
               + _war8_rest() + "\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["verdict"] == "NO-GO"
    assert finding["bindend"] is False
    assert gc.exit_verdict([finding]) == gc.EX_GO == 0
    (eintrag,) = finding["unter_schwelle"]
    assert eintrag["grund"].startswith("Gegenprüfung: am Code widerlegt")
    assert "scripts/x.py:12" in eintrag["grund"]
    assert "dort steht kein Fehler" in eintrag["grund"]


def test_war8_bestaetigt_bindet(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 3: bestaetigter Einwand bindet; unter der Schwelle sperrt
    er auch bestaetigt nicht."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | bestaetigt | scripts/x.py:1 | "
               "Der Fehler besteht\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["verdict"] == "NO-GO"
    assert finding["bindend"] is True
    assert finding["unter_schwelle"] == []
    assert gc.exit_verdict([finding]) == gc.EX_NO_GO == 2

    # Gleiche Aussage, Einwand schon unter der Schwelle (Rand bei leicht):
    # bestaetigt aendert nichts, er sperrt nicht und bekommt keinen Gegenpruef-Grund.
    roh2 = ("VERDIKT: NO-GO\n"
            "EINWAND: scripts/x.py:2 \u2014 Stilfrage | KLASSE: Rand\n")
    antwort2 = (_war8_kennung(lauf="war8b") + " | bestaetigt | "
                "scripts/x.py:2 | Die Stilfrage besteht\n\n(none)")
    _, finding2 = _war8_lauf(repo, "war8b", roh2, monkeypatch=monkeypatch,
                             antwort=antwort2)
    assert finding2["bindend"] is False
    assert gc.exit_verdict([finding2]) == gc.EX_GO == 0
    (eintrag2,) = finding2["unter_schwelle"]
    assert eintrag2["klasse"] == "Rand"
    assert eintrag2["grund"].startswith(
        "Klasse Rand ist bei Prüf-Stufe leicht nur Bilanz, nicht bindend.")
    assert "Gegenprüfung" not in eintrag2["grund"]


def test_war8_ausfall_und_unlesbar_binden(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 4: fehlende, doppelte, unlesbare Zeile, Fundstelle ohne
    datei:zeile, Review-Ausfall, 'nicht anwendbar' und gesperrter Pruefstoff
    lassen den Einwand binden (fail-closed)."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"

    def fall(lauf_id, antwort, *, repo_=repo, review_fehler=False, karte=None):
        lauf_, finding = _war8_lauf(repo_, lauf_id, roh, monkeypatch=monkeypatch,
                                    antwort=antwort, review_fehler=review_fehler,
                                    karte=karte)
        assert gc.exit_verdict([finding]) == gc.EX_NO_GO, lauf_id
        assert finding["verdict"] == "NO-GO" and finding["bindend"] is True, lauf_id
        assert finding["unter_schwelle"] == [], lauf_id
        return lauf_, finding

    # fehlende Zeile
    fall("w8fehlt", _war8_rest("w8fehlt") + "\n\n(none)")
    # doppelte Zeile (zwei Urteile zur selben Kennung)
    fall("w8dopp",
         _war8_kennung("w8dopp") + " | widerlegt_am_code | scripts/x.py:1 | erster\n"
         + _war8_rest("w8dopp") + "\n\n"
         + _war8_kennung("w8dopp") + " | bestaetigt | scripts/x.py:1 | zweiter\n\n(none)")
    # unlesbares Urteil
    fall("w8urt", _war8_kennung("w8urt")
         + " | kein_urteil | scripts/x.py:1 | Grund\n"
         + _war8_rest("w8urt") + "\n\n(none)")
    # leerer Grund
    fall("w8leer", _war8_kennung("w8leer")
         + " | widerlegt_am_code | scripts/x.py:1 | \n"
         + _war8_rest("w8leer") + "\n\n(none)")
    # Fundstelle ohne datei:zeile
    fall("w8fund", _war8_kennung("w8fund")
         + " | widerlegt_am_code | irgendwo im Code | Grund\n"
         + _war8_rest("w8fund") + "\n\n(none)")
    # Review-Ausfall
    fall("w8ausf", None, review_fehler=True)
    # Mit Zaun oder Zitat-Zeichen ist keine gc-Zeile mehr ein Urteil.
    fall("w8zitat", _war8_rest("w8zitat") + '\n\n```json\n[]\n```\n\nZitat:\n```\n'
         + _war8_kennung("w8zitat") + " | widerlegt_am_code | scripts/x.py:1 | zitiert\n```")
    fall("w8zitat2", _war8_rest("w8zitat2") + '\n\n```json\n[]\n```\n\n> '
         + _war8_kennung("w8zitat2")
         + " | widerlegt_am_code | scripts/x.py:1 | zitiert")

    # 'nicht anwendbar': leerer Diff, die Einwaende binden wie heute.
    leer = repo.parent / (repo.name + "_leer")
    leer.mkdir()
    _git(leer, "init")
    _git(leer, "config", "user.email", "test@example.invalid")
    _git(leer, "config", "user.name", "Test")
    (leer / "plan.md").write_text("# Testplan\n", encoding="utf-8")
    _git(leer, "add", ".")
    _git(leer, "commit", "-m", "basis")
    _git(leer, "update-ref", "refs/remotes/origin/main", "HEAD")
    lauf_leer, _ = fall("w8papier", "(none)", repo_=leer)
    assert lauf_leer.daten["quellen"]["code-review"]["status"] == "nicht anwendbar"

    # secret_scan auf einer der zwei Eingaben: Review laeuft ohne Zusatz,
    # alle Einwaende binden, der Grund steht im Bericht.
    geheim = "ghp_" + "Z" * 36  # synthetisches Scanner-Muster, kein Zugangswert
    lauf_s = cr.AuditLauf(repo, "3392", "w8sec", ["plan.md"])
    finding_s = _war8_finding(lauf_s, roh)
    gc.schwelle_anwenden(finding_s, "leicht")
    geheim_auftrag = "# Auftrag\n" + geheim + "\n"
    antwort_s = (_war8_kennung("w8sec") + " | widerlegt_am_code | "
                 "scripts/x.py:1 | Der Fehler kommt nicht vor\n"
                 + _war8_rest("w8sec") + "\n\n(none)")
    gesehen_s = []
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: {})
    _war8_review(monkeypatch, antwort_s, gesehen_s)
    lauf_s.gegenpruefen([finding_s], geheim_auftrag, stufe="leicht",
                        bau_modell="claude-opus-5-5")
    assert finding_s["bindend"] is True and finding_s["unter_schwelle"] == []
    assert gc.exit_verdict([finding_s]) == gc.EX_NO_GO
    assert "einwaende.md" not in gesehen_s[0] and "auftrag.md" not in gesehen_s[0]
    bericht_s = (repo / lauf_s.daten["quellen"]["code-review"]["bericht"]).read_text(
        encoding="utf-8")
    assert "Zusatz" in bericht_s and "Secret" in bericht_s


def test_war8_fehler_ohne_auftrag_bindet(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 5: belegter Fehler am Code bindet, auch wenn der Auftrag
    das Thema nicht nennt."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    (repo / "plan.md").write_text("# Auftrag\nExit 2 bei falschem Argument.\n",
                                  encoding="utf-8")
    einwand = ("EINWAND: scripts/x.py:7 \u2014 x or \"default\" auf einem Pflichtfeld "
               "(Verstoss gegen die Fallback-Philosophie) | KLASSE: Pflichtfrage")
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | bestaetigt | scripts/x.py:7 | "
               "Der Pflichtwert wird still durch einen Standardwert ersetzt\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["verdict"] == "NO-GO"
    assert finding["bindend"] is True
    assert finding["unter_schwelle"] == []
    assert gc.exit_verdict([finding]) == gc.EX_NO_GO == 2
    ordner = repo / "_runtime" / "audit" / "3392" / "war8"
    assert "Exit 2 bei falschem Argument" in (ordner / "auftrag.md").read_text(
        encoding="utf-8")


def test_war8_hinweis_entbindet_nicht(werk, issue, monkeypatch):
    """W-AR-8: Hinweise stehen nie in einwaende.md und koennen nie entbinden."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:3 \u2014 Pflichtpruefung fehlt | KLASSE: Pflichtfrage"
    hinweis = "HINWEIS: scripts/x.py:4 \u2014 nur eine Beobachtung"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n" + hinweis + "\n"
    # Nur die Kennung des Hinweises (i=2) wird widerlegt; der Einwand (i=1) nicht.
    antwort = (_war8_kennung(i=2) + " | widerlegt_am_code | "
               "scripts/x.py:4 | dort ist kein Fehler\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["einwaende"] == [einwand]
    assert finding["bindend"] is True and finding["unter_schwelle"] == []
    assert gc.exit_verdict([finding]) == gc.EX_NO_GO
    ordner = repo / "_runtime" / "audit" / "3392" / "war8"
    inhalt = (ordner / "einwaende.md").read_text(encoding="utf-8")
    # V7: der Wortlaut des Pruefers traegt den Hinweis mit; nur die Kennungs-Liste
    # darf ihn nicht fuehren, sonst bekaeme er ein Urteil.
    liste, wortlaut = inhalt.split("\n\n## Wortlaut der Prüfer")
    assert liste == "%s | %s\ngc-war8-r0-s0-v0-rest | %s" % (
        _war8_kennung(i=1), einwand,
        cr.GEGENPRUEF_RESTLOS_FRAGE % "opencode/openai/gpt-6.1-sol")
    assert hinweis not in liste and hinweis in wortlaut


def test_war8_ein_lauf_und_resume(werk, issue, monkeypatch):
    """W-AR-8: genau ein Review-Lauf je Audit; der Resume liest dieselben Urteile
    aus dem gespeicherten code_review.md, ohne zweiten Lauf."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | widerlegt_am_code | scripts/x.py:1 | "
               "Der Fehler kommt nicht vor\n" + _war8_rest() + "\n\n(none)")
    gesehen = []
    lauf, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch,
                               antwort=antwort, gesehen=gesehen)
    assert finding["bindend"] is False
    (eintrag_erst,) = finding["unter_schwelle"]
    erster_grund = eintrag_erst["grund"]
    lauf.abschliessen()
    assert len(gesehen) == 1
    assert len(issue[0]) == 1

    # Resume: Quelle liegt im Inventar, kein neuer Review-Lauf, gleiche Streichung.
    monkeypatch.setattr(cr, "pruefen", lambda *a, **kw: pytest.fail(
        "kein zweiter Review-Lauf beim Resume"))
    resume = cr.AuditLauf(repo, "3392", "war8", ["plan.md"])
    finding2 = {"cli": "opencode", "model": "openai/gpt-6.1-sol", "adapter_exit": 0,
                "returncode": 0, "verdict": "NO-GO", "einwaende": [einwand], "hinweise": [],
                # Wie jeder echte Befund: ohne Rohtext bindet die Gegenpruefung.
                "raw_output": roh}
    gc.schwelle_anwenden(finding2, "leicht")
    resume.gegenpruefen([finding2], "# Testplan\n", stufe="leicht",
                        bau_modell="claude-opus-5-5")
    assert finding2["bindend"] is False
    (eintrag,) = finding2["unter_schwelle"]
    assert eintrag["grund"] == erster_grund
    assert len(issue[0]) == 1

    # Resume ohne die einwaende.md des Laufs: keine gueltige Restlos-Fundstelle,
    # das NO-GO bindet weiter (fail-closed).
    (repo / "_runtime" / "audit" / "3392" / "war8" / "einwaende.md").unlink()
    resume2 = cr.AuditLauf(repo, "3392", "war8", ["plan.md"])
    finding3 = dict(finding2)
    gc.schwelle_anwenden(finding3, "leicht")
    resume2.gegenpruefen([finding3], "# Testplan\n", stufe="leicht",
                         bau_modell="claude-opus-5-5")
    assert finding3["bindend"] is True
    assert gc.exit_verdict([finding3]) == gc.EX_NO_GO == 2
    # #3639 W-AR-10 Nachtrag (b): ohne einwaende.md fehlt der Vergleichs-Wortlaut,
    # es wird nichts gestrichen; der Grund steht in `note` (vorher Restlos-Zeile).
    assert "der Wortlaut weicht von einwaende.md" in finding3.get("note", "")
    assert finding3["unter_schwelle"] == []


def test_war8_gleiches_basismodell_streicht_nicht(werk, issue, monkeypatch):
    """W-AR-8: hat das Review-Modell dasselbe Basismodell wie der Bauer, streicht
    es nicht; die Einwaende binden."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    karte = {
        ("claude", cr.REVIEW_MODELL): {"basismodell": "claude-opus-5"},
        ("claude", "claude-opus-5-6"): {"basismodell": "claude-opus-5"},
        ("opencode", "openai/gpt-6.1-sol"): {"basismodell": "gpt-6.1"},
    }
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung() + " | widerlegt_am_code | scripts/x.py:1 | "
               "Der Fehler kommt nicht vor\n" + _war8_rest() + "\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort,
                            bau_modell="claude-opus-5-6", karte=karte)
    assert finding["verdict"] == "NO-GO"
    assert finding["bindend"] is True and finding["unter_schwelle"] == []
    assert gc.exit_verdict([finding]) == gc.EX_NO_GO == 2
    # Unvollstaendige Zuordnung ist fail-closed: nichts wird gestrichen.
    for i, (karte_klein, bau) in enumerate([
            ({}, cr.REVIEW_MODELL),
            ({("opencode", "openai/gpt-6.1-sol"): {"basismodell": "gpt-6.1"}},
             cr.REVIEW_MODELL),
            ({("claude", cr.REVIEW_MODELL): {},
              ("claude", "claude-opus-5-6"): {"basismodell": "claude-opus-5"}},
             "claude-opus-5-6"),
            ({("claude", cr.REVIEW_MODELL): {"basismodell": "claude-opus-5"}},
             "unbekanntes-modell"),
    ]):
        lauf_id = "w8bm%d" % i
        _, f = _war8_lauf(
            repo, lauf_id, roh, monkeypatch=monkeypatch,
            antwort=(_war8_kennung(lauf_id)
                    + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
                    + _war8_rest(lauf_id) + "\n\n(none)"),
            bau_modell=bau, karte=karte_klein)
        assert f["bindend"] is True and f["unter_schwelle"] == [], (i, karte_klein)
        assert gc.exit_verdict([f]) == gc.EX_NO_GO == 2


def test_war8_zeilen_stoeren_funde_nicht(werk):
    """W-AR-8: die Kennungs-Zeilen werden vor funde_lesen() herausgenommen; so
    bleiben ein JSON-Block, eine nackte Liste und (none) lesbar."""
    repo, daten = werk
    zeile = _war8_kennung("laufprobe") + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler"
    faelle = [
        ('```json\n[{"summary":"Fehler","severity":"nit"}]\n```', 1),
        ('[{"summary":"eins"},{"summary":"zwei"}]', 2),
        ("(none)", 0),
    ]
    for fundtext, anzahl in faelle:
        antwort = fundtext + "\n\n" + zeile
        q = cr.pruefen(repo, daten, runner=_war8_runner(antwort))
        assert q["status"] == "erfolgreich", (fundtext, q)
        assert len(q["fund_ids"]) == anzahl, (fundtext, q)
        bericht = (repo / q["bericht"]).read_text(encoding="utf-8")
        assert zeile in bericht


def test_war8_leser_zeigen_streichung(werk, issue, monkeypatch):
    """W-AR-8: die Leser nennen einen gestrichenen Einwand nicht mehr bindend
    (eskalation) und begruenden es mit der Gegenpruefung (Uebergabe)."""
    import eskalation as es
    import uebergabe_graph as ug
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:5 \u2014 Pflichtpruefung fehlt | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"
    antwort = (_war8_kennung("war8l") + " | widerlegt_am_code | "
               "scripts/x.py:5 | die Pruefung steht in scripts/y.py:9\n"
               + _war8_rest("war8l") + "\n\n(none)")
    _, finding = _war8_lauf(repo, "war8l", roh, monkeypatch=monkeypatch,
                            antwort=antwort, stufe="schwer")
    assert finding["bindend"] is False
    werte = es.pruef_einwand_wertungen(finding, "schwer")
    assert len(werte) == 1 and werte[0]["einwand"] == einwand
    assert werte[0]["bindend"] is False
    bilanz = es.pruef_urteile({"findings": [finding], "pruef_art": "audit",
                               "pruef_stufe": "schwer"}, None)
    text = es.pruef_urteile_text(bilanz)
    assert einwand in text and "bindend" not in text.replace("nicht bindend", "")
    zeile_f = dict(finding, pruefung_id="war8l", pruef_platz=0, pruef_stufe="schwer",
                   herkunft="aktiv")
    zeile = ug._nogo_zeile(zeile_f, "lauf-1", "log-1")
    assert "nicht bindend" in zeile and "widerlegt" in zeile
    assert "Gegenprüfung" in zeile and "scripts/x.py:5" in zeile


def test_war8_regeltext_passt_zum_exit(tmp_path):
    """W-AR-8: Regeltext und exit_verdict() stimmen ueberein (alle Einwaende
    widerlegt -> Exit 0, ein bestaetigter Einwand -> Exit 2); eskalation gibt
    keinen Reparatur-Auftrag, das Runden-Buch zaehlt GO."""
    import eskalation as es
    import pruef_runden as pr
    regel = (Path(__file__).resolve().parent.parent
             / "regeln/bei-auditor-lauf-pruefung"
               "/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md"
             ).read_text(encoding="utf-8")
    zeilen = regel.splitlines()
    exit_matrix = next(z for z in zeilen if z.startswith("**Exit-Matrix:**"))
    for wort in ("verbleibender bindender Einwand", "Gegenprüfung", "widerlegt",
                 "Zusatzforderung", "`2` = NO-GO"):
        assert wort in exit_matrix, wort
    cr_zeile = next(z for z in zeilen
                    if z.startswith("Im gemeinsamen Audit-Weg kommt der Bericht"))
    assert "binden nicht" in cr_zeile and "entscheidet" in cr_zeile
    assert "Exit-Matrix" in cr_zeile
    assert "verändert dessen Exit-Vertrag nicht" not in cr_zeile
    grenze = next(z for z in zeilen if z.startswith("Abweichung vom Regelfall"))
    assert "Exit-Matrix" in grenze and "Gegenprüfung" in grenze

    alle_widerlegt = {"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                      "bindend": False, "model": "a",
                      "unter_schwelle": [{"einwand": "x", "klasse": "Pflichtfrage",
                                          "stufe": "schwer",
                                          "grund": cr.GEGENPRUEF_GRUND_AM_CODE}]}
    bestaetigt = {"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                  "bindend": True, "model": "a", "unter_schwelle": [],
                  "einwaende": ["EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld"]}
    assert gc.exit_verdict([alle_widerlegt]) == gc.EX_GO == 0
    assert gc.exit_verdict([bestaetigt]) == gc.EX_NO_GO == 2
    assert es.classify({"pruefen_returncode": 0}, {"findings": [alle_widerlegt]},
                       quelle="pruefung") is es.Situation.GRUEN
    assert es.classify({"pruefen_returncode": 2}, {"findings": [bestaetigt]},
                       quelle="pruefung") is es.Situation.PRUEF_NO_GO

    # Runden-Buch: alle Einwaende widerlegt zaehlt als GO, ein bindender nicht.
    p = tmp_path / "B.md"
    p.write_text("# Audit\n", encoding="utf-8")
    ort = tmp_path / "buch"
    zeiten = iter(["001-start", "001-ende"])
    b = pr.Buch("audit", [p], p, "lauf-1", "", orte=(tmp_path, ort),
                uhr=lambda: next(zeiten))
    b.beenden(0, [dict(alle_widerlegt, raw_output="EINWAND: x\n")])
    assert b.eintrag["alle_go"] is True
    zeiten2 = iter(["002-start", "002-ende"])
    b2 = pr.Buch("audit", [p], p, "lauf-2", "", orte=(tmp_path, ort),
                 uhr=lambda: next(zeiten2))
    b2.beenden(2, [dict(bestaetigt, raw_output="EINWAND: x\n")])
    assert b2.eintrag["alle_go"] is False


def test_war8_nur_eindeutige_zeile_streicht(werk, issue, monkeypatch):
    """W-AR-8: gestrichen wird nur aus dem Zeilenblock, mit dem die Antwort beginnt;
    nie bei zwei Zeilen oder spaeterer Nennung derselben Kennung. Gemessen: Das
    Produkt haengt an eine leere Fundliste selbst einen Satz an."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"

    def urteil(lauf_id):
        return _war8_kennung(lauf_id) + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler"

    def bindend(lauf_id, antwort):
        _, finding = _war8_lauf(repo, lauf_id, roh, monkeypatch=monkeypatch, antwort=antwort)
        return finding["bindend"]

    block = "```json\n[]\n```"
    # p = Urteils- und Restlos-Zeile gemeinsam verpackt: wer die Verpackung
    # faelschlich liest, liest beide und entbindet.
    mehrdeutig = {
        "w8pre": lambda z, r, p, k: "<pre>\n" + p + "\n</pre>\n\n" + block,
        "w8zaun": lambda z, r, p, k: "```\n" + p + "\n```\n\n" + block,
        "w8vier": lambda z, r, p, k: "````\n```\n" + p + "\n````\n\n" + block,
        "w8tilde": lambda z, r, p, k: "~~~\n" + p + "\n~~~\n\n" + block,
        "w8zit": lambda z, r, p, k: "> " + z + "\n> " + r + "\n\n" + block,
        "w8list": lambda z, r, p, k: "- " + z + "\n- " + r + "\n\n" + block,
        "w8tick": lambda z, r, p, k: "`" + z + "`\n`" + r + "`\n\n" + block,
        "w8einr": lambda z, r, p, k: "  " + z + "\n  " + r + "\n\n" + block,
        "w8einl": lambda z, r, p, k: "Hier die Urteile:\n" + p + "\n\n" + block,
        "w8hint": lambda z, r, p, k: r + "\n\n" + block + "\n\n" + z,
        "w8doppel": lambda z, r, p, k: z + "\n" + z + "\n" + r + "\n\n" + block,
        "w8prosa": lambda z, r, p, k: p + "\n\nZu " + k + " siehe oben.",
        "w8zweiz": lambda z, r, p, k: p + "\n\n" + block + "\n- " + z,
    }
    for lauf_id, form in mehrdeutig.items():
        z, r = urteil(lauf_id), _war8_rest(lauf_id)
        antwort = form(z, r, z + "\n" + r, _war8_kennung(lauf_id))
        assert bindend(lauf_id, antwort) is True, lauf_id

    eindeutig = {
        # gemessener Fall: leere Liste plus Satz des Produkts
        "w8mess": lambda p, k: (p + "\n\n" + block + "\n\n"
                                "No important findings. Tell the user in those words."),
        "w8leerv": lambda p, k: "\n\n" + p + "\n(none)",
        "w8none": lambda p, k: p + "\n\n(none)",
        "w8nackt": lambda p, k: p + '\n\n[{"summary":"eins"}]',
        "w8json": lambda p, k: p + '\n\n```json\n[{"summary":"' + k + '"}]\n```',
    }
    for lauf_id, form in eindeutig.items():
        antwort = form(urteil(lauf_id) + "\n" + _war8_rest(lauf_id),
                       _war8_kennung(lauf_id))
        assert bindend(lauf_id, antwort) is False, lauf_id


def test_war8_einwand_ohne_fundstelle_haelt_nogo(werk, issue, monkeypatch):
    """W-AR-8: eine sichtbare EINWAND-Zeile ohne datei:zeile wird nie geprueft;
    die Streichung der anderen bleibt sichtbar, das NO-GO bindet weiter."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\nEINWAND: Datenverlust beim Resume\n"
    antwort = (_war8_kennung() + " | widerlegt_am_code | scripts/x.py:1 | "
               "kein Fehler\n" + _war8_rest() + "\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["einwaende"] == [einwand]
    assert [e["einwand"] for e in finding["unter_schwelle"]] == [einwand]
    assert finding["bindend"] is True
    assert gc.exit_verdict([finding]) == gc.EX_NO_GO

    # Klasse Rand bei leicht liegt schon unter der Schwelle: seit #3639 W-AR-10
    # Nachtrag (a) hebt die unerfasste Zeile `bindend=False` nicht mehr an (vorher
    # True), mit und ohne Streichung des lesbaren Einwands.
    rand = "EINWAND: scripts/x.py:2 \u2014 Stilfrage | KLASSE: Rand"
    roh_rand = "VERDIKT: NO-GO\n" + rand + "\nEINWAND: Datenverlust beim Resume\n"
    for lauf_id, wert in (("w8rand", "widerlegt_am_code"), ("w8rand2", "bestaetigt")):
        _, f = _war8_lauf(
            repo, lauf_id, roh_rand, monkeypatch=monkeypatch,
            antwort=f"{_war8_kennung(lauf_id)} | {wert} | scripts/x.py:2 | Grund\n"
                    f"{_war8_rest(lauf_id)}\n\n(none)")
        assert f["einwaende"] == [rand], lauf_id
        assert f["bindend"] is False, lauf_id
        assert gc.exit_verdict([f]) == gc.EX_GO, lauf_id


def test_war8_geheimnis_vor_gescheiterter_gegenpruefung(werk, issue, monkeypatch):
    """W-AR-8: scheitert gegenpruefen() bei einem Geheimnis-Fund, bleibt Exit 3."""
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, "NO-GO", "erfolgreich")
    echt = gc.run_adapter
    monkeypatch.setattr(gc, "run_adapter", lambda *a, **kw: dict(
        echt(*a, **kw), adapter_exit=gc._ADAPTER_EXIT_SECRET))
    # Ausfall-Akte und Runden-Buch sind Systemgrenzen (Papier-Ordner).
    monkeypatch.setattr(cr, "_lauf", lambda *a: SimpleNamespace(
        returncode=0, stdout="Akte: probe.md", stderr=""))
    beendet = []

    class Buch:
        runde, eintrag = 1, {"hans_go": ""}

        def __init__(self, *a, **kw):
            pass

        def schreibbarkeit_pruefen(self):
            pass

        def erlaubt(self):
            return True

        def schreiben(self):
            pass

        def beenden(self, code, findings):
            beendet.append(code)

    def kaputt(*a, **kw):
        raise OSError("Probe-Fehler")

    import pruef_runden
    monkeypatch.setattr(pruef_runden, "Buch", Buch)
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
    monkeypatch.setattr(cr.AuditLauf, "gegenpruefen", kaputt)
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])
    assert gc.cmd_check(args) == gc.EX_SECRET == 3
    assert beendet == [gc.EX_SECRET]


def test_war8_fehler_der_gegenpruefung_schliesst_runde(werk, issue, monkeypatch, capsys):
    """W-AR-8: scheitert gegenpruefen(), endet die Runde mit Exit 1 und Befunden."""
    import pruef_runden
    repo, _ = werk
    _gc_grenzen(monkeypatch, issue, "NO-GO", "erfolgreich")
    beendet = []

    class Buch:
        runde, eintrag = 1, {"hans_go": ""}

        def __init__(self, *a, **kw):
            pass

        def schreibbarkeit_pruefen(self):
            pass

        def erlaubt(self):
            return True

        def schreiben(self):
            pass

        def beenden(self, code, findings):
            beendet.append((code, [f["verdict"] for f in findings]))

    def kaputt(*a, **kw):
        raise OSError("Probe-Fehler")

    monkeypatch.setattr(pruef_runden, "Buch", Buch)
    # Ohne Ausfall nichts zu schreiben; der echte Weg verlangt den Papier-Ordner.
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
    monkeypatch.setattr(cr.AuditLauf, "gegenpruefen", kaputt)
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket="3392", audit_plan_doc=["plan.md"])
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert beendet == [(gc.EX_RUN_ERROR, ["NO-GO"])]
    assert "Probe-Fehler" in capsys.readouterr().err


def test_war8_einwand_jeder_schreibweise_haelt_nogo(werk, issue, monkeypatch):
    """W-AR-8: jede sichtbare, nicht erfasste EINWAND-Zeile eines NO-GO bindet;
    das Wort mitten im Satz und ein geschlossener Zaun zaehlen nicht."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Stilfrage am Feld | KLASSE: Pflichtfrage"

    def fall(lauf_id, zusatz):
        roh = "VERDIKT: NO-GO\n" + einwand + "\n" + zusatz + "\n"
        _, finding = _war8_lauf(
            repo, lauf_id, roh, monkeypatch=monkeypatch,
            antwort=_war8_kennung(lauf_id)
            + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
            + _war8_rest(lauf_id) + "\n\n(none)")
        assert finding["einwaende"] == [einwand], lauf_id
        return finding["bindend"], gc.exit_verdict([finding])

    schaden = "scripts/x.py:9 \u2014 Datenverlust | KLASSE: Nicht-r\u00fcckholbar"
    for i, zeile in enumerate([
            "> EINWAND 2: " + schaden, "Einwand 2: Datenverlust beim Resume",
            "`EINWAND 2:` " + schaden, "\u2022 EINWAND 2: " + schaden,
            "| EINWAND 2 | " + schaden, "[EINWAND 2] " + schaden,
            "EINWAND 2: " + schaden, "EINWAND (Kern): " + schaden,
            "## EINWAND: " + schaden, "### 2. EINWAND: " + schaden,
            "- **EINWAND 2:** " + schaden, "3) EINWAND 3 " + schaden,
            "__EINWAND__ " + schaden]):
        assert fall("w8s%d" % i, zeile) == (True, gc.EX_NO_GO), zeile
    assert fall("w8satz", "Der EINWAND oben ist der einzige.") == (False, gc.EX_GO)
    assert fall("w8zaun", "```\nEINWAND 2: " + schaden + "\n```") == (False, gc.EX_GO)


def test_war8_fundstelle_muss_am_kopf_existieren(werk, issue, monkeypatch):
    """W-AR-8: gestrichen wird nur mit einer Zeile, die es im Kopf-Commit gibt."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    (repo / "neu.md").write_text("nur im Arbeitsbaum\n", encoding="utf-8")
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"

    def fall(lauf_id, fundstelle):
        _, finding = _war8_lauf(
            repo, lauf_id, roh, monkeypatch=monkeypatch,
            antwort="%s | widerlegt_am_code | %s | kein Fehler\n%s\n\n(none)"
            % (_war8_kennung(lauf_id), fundstelle, _war8_rest(lauf_id)))
        return finding["bindend"]

    for i, fundstelle in enumerate([
            "scripts/gibtsnicht.py:1", "scripts/x.py:9999", "scripts/x.py:21",
            "scripts/x.py:0", "12:30", "scripts:1", "neu.md:1",
            "../x.py:1", "scripts/../scripts/x.py:1", "/scripts/x.py:1",
            "C:/scripts/x.py:1", "scripts/x.py:1, scripts/gibtsnicht.py:2"]):
        assert fall("w8o%d" % i, fundstelle) is True, fundstelle
    for i, fundstelle in enumerate(["scripts/x.py:20", "`scripts/x.py:3`",
                                    "scripts/x.py:3-5"]):
        assert fall("w8p%d" % i, fundstelle) is False, fundstelle

    # Nicht dekodierbare Datei im Kopf-Commit: bindet, kein Abbruch.
    (repo / "latin1.csv").write_bytes(b"a;b\nK\xf6ln;1\n")
    _git(repo, "add", "latin1.csv")
    _git(repo, "commit", "-m", "latin1")
    assert fall("w8latin", "latin1.csv:1") is True
    # Zeitgrenze von Git beim Lesen: bindet ebenso.
    echt = subprocess.run

    def traege(argv, *a, **kw):
        if "show" in argv:
            raise subprocess.TimeoutExpired(argv, 15)
        return echt(argv, *a, **kw)

    monkeypatch.setattr(cr.subprocess, "run", traege)
    assert fall("w8zeit", "scripts/x.py:1") is True


def test_war8_bauer_auftrag_nennt_streichung(werk, issue, monkeypatch):
    """W-AR-8: Reparatur-Auftrag und Abbruch-Zeile fuehren einen gestrichenen
    Einwand nicht unter den Einwaenden; ohne Streichung bleibt alles wie bisher."""
    import graph_prototype_w_graph2 as gp
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    echt = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    extra = "EINWAND: scripts/x.py:2 \u2014 Hilfe-Seite fehlt | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + echt + "\n" + extra + "\n"
    antwort = (_war8_kennung(i=1) + " | bestaetigt | scripts/x.py:1 | besteht\n"
               + _war8_kennung(i=2) + " | zusatzforderung | scripts/x.py:2 | nicht verlangt"
               "\n\n(none)")
    _, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch, antwort=antwort)
    assert finding["bindend"] is True
    finding["raw_output"] = roh

    import uebergabe_graph as ug
    zeile_f = dict(finding, pruefung_id="war8", pruef_platz=0, pruef_stufe="leicht",
                   herkunft="aktiv")
    zeile = ug._nogo_zeile(zeile_f, "lauf-1", "log-1")
    ohne_zeile = ug._nogo_zeile(dict(zeile_f, unter_schwelle=[]), "lauf-1", "log-1")
    assert ug.MARKE_URTEIL in zeile and zeile.startswith(ohne_zeile)
    nachsatz = zeile[len(ohne_zeile):]
    assert nachsatz.startswith(" | Gestrichen, nicht umsetzen: " + extra)
    assert "Zusatzforderung ohne Auftrag" in nachsatz and echt not in nachsatz
    assert "Gestrichen" not in ohne_zeile

    block = gp.e2_maengel_block({"findings": [finding]}, 1)
    liste = block.split("Einwaende:\n", 1)[1].split("\nGestrichen", 1)[0]
    assert liste == "  - " + echt
    (gestrichen,) = [z for z in block.splitlines()
                     if z.startswith("Gestrichen, nicht umsetzen: ")]
    assert extra in gestrichen and "Zusatzforderung ohne Auftrag" in gestrichen
    assert block.index("sind darin nicht umzusetzen") < block.index("Befund im Wortlaut:")
    assert block.endswith(roh.strip())

    zeilen = gp.e3_einwand_zeilen({"findings": [finding]})
    assert extra not in zeilen
    (gestrichen3,) = [z for z in zeilen if z.startswith("Gestrichen, nicht umsetzen: ")]
    assert extra in gestrichen3 and "Zusatzforderung ohne Auftrag" in gestrichen3
    assert any("sind darin nicht umzusetzen" in z for z in zeilen)

    # Nur unter der Schwelle (ohne Gegenpruefung): zeichengleich wie ohne Eintrag.
    ohne = dict(finding, unter_schwelle=[])
    schwelle = dict(finding, unter_schwelle=[
        {"einwand": extra, "klasse": "Rand", "stufe": "leicht", "grund": "nur Bilanz"}])
    for leser in (lambda f: gp.e2_maengel_block({"findings": [f]}, 1),
                  lambda f: gp.e3_einwand_zeilen({"findings": [f]})):
        assert leser(schwelle) == leser(ohne)
        assert "Gestrichen" not in str(leser(ohne))

    # Gestrichener Einwand auch als Listenpunkt unter den Blockern.
    als_blocker = dict(finding, blockers=["- " + echt, "- " + extra])
    block = gp.e2_maengel_block({"findings": [als_blocker]}, 1)
    liste = block.split("Blocker:\n", 1)[1].split("\nEinwaende:", 1)[0]
    assert liste == "  - - " + echt

    # Antwort-Halt: gestrichen mit Grund, nicht mehr als offener Einwand.
    (halt,) = gp._audit_nogo_wortlaut({"findings": [als_blocker]})
    kopfteil = halt.split("ROHTEXT: ")[0]
    assert "EINWAND: " + echt in kopfteil and "BLOCKER: - " + echt in kopfteil
    assert "EINWAND: " + extra not in kopfteil and "BLOCKER: - " + extra not in kopfteil
    assert "Gestrichen, nicht umsetzen: " + extra in kopfteil
    assert "sind darin nicht umzusetzen" in kopfteil
    assert "bindet nach der Gegenprüfung nicht mehr" not in halt
    (frei,) = gp._audit_nogo_wortlaut({"findings": [dict(als_blocker, bindend=False)]})
    assert frei.startswith("opencode/openai/gpt-6.1-sol (NO-GO bindet nach der "
                           "Gegenprüfung nicht mehr) — ")
    # Ohne Streichung zeichengleich wie vorher.
    (unveraendert,) = gp._audit_nogo_wortlaut({"findings": [dict(ohne, bindend=False)]})
    assert unveraendert == ("opencode/openai/gpt-6.1-sol — EINWAND: %s\nEINWAND: %s\n"
                            "ROHTEXT: %s\n%s" % (echt, extra, echt, extra))


def test_war8_eigene_funde_bleiben_lesbar(werk):
    """W-AR-8: nur Zeilen `Kennung |` werden herausgenommen; eigene Funde mit
    Kennung im Text und Sonder-Trennzeichen im JSON bleiben erhalten."""
    repo, daten = werk
    kennung = _war8_kennung("laufprobe")
    zeile = kennung + " | widerlegt_am_code | code.py:1 | kein Fehler"
    trenner = "a\u2028b\u2029c\u0085d"
    faelle = [
        (zeile + "\n\n1. eins\n2. " + kennung + " zeigt einen Fehler in code.py:1", 2),
        (zeile + "\n\n1. " + kennung + " zeigt einen Fehler\n2. zwei", 2),
        ("- " + zeile + "\n> " + zeile + "\n`" + kennung + "` | x | y | z\n\n(none)", 0),
        (zeile + '\n\n```json\n[{"summary":"' + trenner + '"}]\n```', 1),
        (zeile + '\r\n\r\n```json\r\n[{"summary":"eins"}]\r\n```', 1),
    ]
    for antwort, anzahl in faelle:
        q = cr.pruefen(repo, daten, runner=_war8_runner(antwort))
        assert q["status"] == "erfolgreich", (antwort, q)
        assert len(q["fund_ids"]) == anzahl, (antwort, q)
    assert cr._gc_urteile(zeile + " " + trenner)[kennung][2].endswith(trenner)


def test_war8_gegenpruefer_sieht_auftrag_und_wortlaut_ganz(werk, issue, monkeypatch):
    """W-AR-8: auftrag.md ist der gesendete Auftrag samt Pflichtbloecken,
    einwaende.md traegt die volle Antwort; gekuerzt ohne volle Fassung bindet."""
    import pruef_runden
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Pruefung fehlt | KLASSE: Pflichtfrage"
    folge = "Folge: beim Resume gehen Daten verloren, Verstoss gegen die Fallback-Regel"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n" + folge + "\n"

    gesehen = []
    with monkeypatch.context() as m:
        _gc_grenzen(m, issue, "NO-GO", "erfolgreich")
        m.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
        m.setattr(gc, "run_adapter", lambda cli, model, *a, **kw: dict(
            cli=cli, model=model, adapter_exit=0, returncode=0, raw_output=roh,
            error=""))
        m.setattr(pruef_runden, "Buch", _war8_buch([]))
        _war8_review(m, "(none)", gesehen)
        gc.cmd_check(_war8_args(repo))
    (lauf_ordner,) = (repo / "_runtime" / "audit" / "3392").iterdir()
    auftrag = (lauf_ordner / "auftrag.md").read_text(encoding="utf-8")
    assert "# Testplan" in auftrag
    assert gc.PROMPT_AUDIT_TESTFRAGE.strip() in auftrag
    liste, wortlaut = (lauf_ordner / "einwaende.md").read_text(encoding="utf-8").split(
        "\n\n## Wortlaut der Prüfer")
    assert folge not in liste
    assert "### opencode/openai/gpt-6.1-sol\n\n" + roh in wortlaut
    assert "Erlaeuterung im Wortlaut" in gesehen[0]

    # Auch ein Pruefer ohne erfassten Einwand steht mit vollem Wortlaut darin,
    # ein nicht sauber gelaufener nicht.
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
    stuetze = "VERDIKT: GO\nHINWEIS: scripts/x.py:4 \u2014 stuetzt den Einwand\n"
    zweiter = {"cli": "claude", "model": "zweit", "adapter_exit": 0, "returncode": 0,
               "verdict": "GO", "raw_output": stuetze, "einwaende": [],
               "hinweise": gc.extract_hinweise(stuetze)}
    kaputt = dict(zweiter, model="kaputt", returncode=1, raw_output="Abbruchtext")
    lauf = cr.AuditLauf(repo, "3392", "w8zwei", ["plan.md"])
    finding = _war8_finding(lauf, roh)
    lauf.sichern(zweiter, nummer="r0-s1-v0")
    gc.schwelle_anwenden(finding, "leicht")
    _war8_review(monkeypatch, "(none)", [])
    lauf.gegenpruefen([finding, zweiter, kaputt], "# Auftrag\n", stufe="leicht",
                      bau_modell="claude-opus-5-5")
    liste, wortlaut = (repo / "_runtime" / "audit" / "3392" / "w8zwei"
                       / "einwaende.md").read_text(encoding="utf-8").split(
        "\n\n## Wortlaut der Prüfer")
    assert "### claude/zweit\n\n" + stuetze in wortlaut
    assert "claude/zweit" not in liste and "Abbruchtext" not in wortlaut
    # Gar kein Einwand: der Aufruf bleibt ohne Zusatz.
    lauf = cr.AuditLauf(repo, "3392", "w8null", ["plan.md"])
    lauf.sichern(zweiter, nummer="r0-s1-v0")
    prompt = []
    _war8_review(monkeypatch, "(none)", prompt)
    lauf.gegenpruefen([zweiter], "# Auftrag\n", stufe="leicht",
                      bau_modell="claude-opus-5-5")
    assert len(prompt) == 1 and "einwaende.md" not in prompt[0]

    # Gekuerzt ohne volle Fassung MIT erfasstem Einwand: Platzhalter unter dem
    # Namen, keine Kennungs-Zeile, das NO-GO bindet; der andere ist pruefbar.
    lauf = cr.AuditLauf(repo, "3392", "w8teil", ["plan.md"])
    finding = _war8_finding(lauf, roh)
    erster = dict(finding, cli="claude", model="erste", raw_output_truncated=True)
    lauf.sichern(erster, nummer="r0-s1-v0")
    for f in (erster, finding):
        gc.schwelle_anwenden(f, "leicht")
    _war8_review(monkeypatch, "".join(
        _war8_kennung("w8teil", n) + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
        + _war8_rest("w8teil", n) + "\n" for n in ("r0-s0-v0", "r0-s1-v0"))
        + "\n(none)", [])
    lauf.gegenpruefen([erster, finding], "# Auftrag\n", stufe="leicht",
                      bau_modell="claude-opus-5-5")
    liste, wortlaut = (repo / "_runtime" / "audit" / "3392" / "w8teil"
                       / "einwaende.md").read_text(encoding="utf-8").split(
        "\n\n## Wortlaut der Prüfer")
    assert "### claude/erste\n\n" + cr.GEGENPRUEF_KEIN_WORTLAUT in wortlaut
    assert _war8_kennung("w8teil", "r0-s1-v0") not in liste and "claude/erste" not in liste
    assert erster["bindend"] is True and erster["unter_schwelle"] == []
    assert finding["bindend"] is False

    # Ohne gesendeten Auftrag und bei gekuerzter Antwort ohne volle Fassung.
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
    for lauf_id, text, gekuerzt, grund in (
            ("w8ohne", None, False, "gesendeter Auftrag fehlt"),
            ("w8kurz", "# Auftrag\n", True, "keine ungekürzte Antwort")):
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        finding = _war8_finding(lauf, roh)
        finding["raw_output_truncated"] = gekuerzt
        gc.schwelle_anwenden(finding, "leicht")
        prompt = []
        _war8_review(monkeypatch, _war8_kennung(lauf_id)
                     + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
                     + _war8_rest(lauf_id) + "\n\n(none)",
                     prompt)
        lauf.gegenpruefen([finding], text, stufe="leicht", bau_modell="claude-opus-5-5")
        assert finding["bindend"] is True and finding["unter_schwelle"] == [], lauf_id
        assert "einwaende.md" not in prompt[0], lauf_id
        bericht = lauf.daten["quellen"]["code-review"]["bericht"]
        assert grund in (repo / bericht).read_text(encoding="utf-8"), lauf_id


def test_war8_blocker_ausserhalb_der_einwaende_haelt_nogo(werk, issue, monkeypatch):
    """W-AR-8: ein Blocker, der kein erfasster Einwand ist, wurde nie geprueft."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Feld | KLASSE: Pflichtfrage"

    def fall(lauf_id, zeilen):
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        roh = "VERDIKT: NO-GO\n" + zeilen
        finding = _war8_finding(lauf, roh)
        finding["blockers"] = gc.extract_verdict(roh)[1]
        assert finding["blockers"], lauf_id
        gc.schwelle_anwenden(finding, "leicht")
        monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
        _war8_review(monkeypatch, _war8_kennung(lauf_id)
                     + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
                     + _war8_rest(lauf_id) + "\n\n(none)")
        lauf.gegenpruefen([finding], "# Auftrag\n", stufe="leicht",
                          bau_modell="claude-opus-5-5")
        return finding["bindend"], gc.exit_verdict([finding])

    assert fall("w8b1", einwand + "\nBlocker: Migration loescht Daten\n") == (
        True, gc.EX_NO_GO)
    assert fall("w8b2", einwand + "\n2. Datenverlust beim Resume\n") == (True, gc.EX_NO_GO)
    # Nur der erfasste Einwand als Listenpunkt: die Streichung wirkt.
    assert fall("w8b3", "- " + einwand + "\n") == (False, gc.EX_GO)

    # Ein Blocker VOR der Verdikt-Zeile steht nicht in `blockers`, bindet aber.
    def fall_davor(lauf_id, davor):
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        roh = davor + "\nVERDIKT: NO-GO\n" + einwand + "\n"
        finding = _war8_finding(lauf, roh)
        finding["blockers"] = gc.extract_verdict(roh)[1]
        gc.schwelle_anwenden(finding, "leicht")
        monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
        _war8_review(monkeypatch, _war8_kennung(lauf_id)
                     + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
                     + _war8_rest(lauf_id) + "\n\n(none)")
        lauf.gegenpruefen([finding], "# Auftrag\n", stufe="leicht",
                          bau_modell="claude-opus-5-5")
        return finding["bindend"], gc.exit_verdict([finding])

    for i, zeile in enumerate(["Blocker: Migration loescht Daten",
                               "- **BLOCKER** Migration loescht Daten",
                               "> 2. blocker: Migration loescht Daten"]):
        assert fall_davor(f"w8v{i}", zeile) == (True, gc.EX_NO_GO), zeile
    assert fall_davor("w8vsatz", "Kein Blocker im Sinn des Auftrags.") == (False, gc.EX_GO)


def test_war8_git_stoerung_ist_benannter_lauf_fehler(werk, issue, monkeypatch, capsys):
    """W-AR-8: eine Zeitgrenze von Git in Gegenpruefung oder Abschluss endet
    benannt mit Exit 1, die Runde ist geschlossen."""
    import pruef_runden
    repo, _ = werk

    def traege(*a, **kw):
        raise subprocess.TimeoutExpired(["git", "diff"], 15)

    for ziel, name in ((cr, "Audit-Gegenprüfung"), (cr.AuditLauf, "Audit-Abschluss")):
        with monkeypatch.context() as m:
            _gc_grenzen(m, issue, "NO-GO", "erfolgreich")
            m.setattr(gc, "_ausfall_akten", lambda *a, **kw: None)
            beendet = []
            m.setattr(pruef_runden, "Buch", _war8_buch(beendet))
            if ziel is cr:
                m.setattr(cr, "pruefen", traege)
            else:
                m.setattr(cr.AuditLauf, "abschliessen", traege)
            assert gc.cmd_check(_war8_args(repo)) == gc.EX_RUN_ERROR, name
        assert len(beendet) == 1, name
        assert "FEHLER (%s)" % name in capsys.readouterr().err


def test_war8_nogo_faellt_nur_mit_restlos_zeile(werk, issue, monkeypatch):
    """W-AR-8: ein Grund ausserhalb der erfassten Einwaende (hier in der
    Verdikt-Zeile) haelt das NO-GO, solange die Gegenpruefung nicht eindeutig
    `keine_weiteren` sagt; die einzelne Streichung bleibt sichtbar."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Stilfrage am Feld | KLASSE: Pflichtfrage"
    roh = einwand + "\nVERDIKT: NO-GO \u2014 Migration loescht Daten\n"

    def fall(lauf_id, rest_zeilen):
        antwort = "\n".join(
            [_war8_kennung(lauf_id) + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler",
             *rest_zeilen]) + "\n\n(none)"
        lauf, finding = _war8_lauf(repo, lauf_id, roh, monkeypatch=monkeypatch,
                                   antwort=antwort)
        assert [e["einwand"] for e in finding["unter_schwelle"]] == [einwand], lauf_id
        return lauf, finding["bindend"], gc.exit_verdict([finding])

    def rest(lauf_id, stelle):
        return _war8_rest(lauf_id).replace("einwaende.md:2", stelle)

    for lauf_id, zeilen in (
            ("w8rohne", [rest("w8rohne", "")]),
            ("w8rfremd", [rest("w8rfremd", "scripts/x.py:2")]),
            ("w8rauftrag", [rest("w8rauftrag", "auftrag.md:2")]),
            ("w8rpfad", [rest("w8rpfad", "_runtime/audit/3392/anderer/einwaende.md:2")]),
            ("w8raus", [rest("w8raus", "einwaende.md:999")]),
            ("w8rnull", [rest("w8rnull", "einwaende.md:0")]),
            ("w8rzweite", [rest("w8rzweite", "einwaende.md:2, einwaende.md:999")]),
            ("w8rfehlt", []),
            ("w8rmehr", [_war8_rest("w8rmehr", wert="weitere_gruende")]),
            ("w8rzwei", [_war8_rest("w8rzwei")] * 2),
            ("w8rurt", [_war8_rest("w8rurt", wert="bestaetigt")]),
            ("w8rleer", [_war8_rest("w8rleer", grund="")]),
    ):
        assert fall(lauf_id, zeilen)[1:] == (True, gc.EX_NO_GO), lauf_id

    lauf, bindend, code = fall("w8rok", [_war8_rest("w8rok")])
    assert (bindend, code) == (False, gc.EX_GO)
    pfad_voll = "_runtime/audit/3392/w8rokpfad/einwaende.md:2"
    _, bindend_pfad, code_pfad = fall("w8rokpfad", [rest("w8rokpfad", pfad_voll)])
    assert (bindend_pfad, code_pfad) == (False, gc.EX_GO)
    liste = (repo / "_runtime" / "audit" / "3392" / "w8rok" / "einwaende.md").read_text(
        encoding="utf-8").split("\n\n## Wortlaut der Prüfer")[0]
    assert liste.splitlines()[1] == "gc-w8rok-r0-s0-v0-rest | " + (
        cr.GEGENPRUEF_RESTLOS_FRAGE % "opencode/openai/gpt-6.1-sol")
    # Die Rest-Kennung ist keine Fund-Kennung: nichts einzuordnen.
    assert not [i for q in lauf.daten["quellen"].values() for i in q["fund_ids"]
                if i.endswith("-rest")]


def test_war8_weitere_gruende_binden_auch_unter_schwelle(werk, issue, monkeypatch):
    """W-AR-8: `weitere_gruende` haelt das NO-GO auch dann, wenn alle erfassten
    Einwaende unter der Schwelle liegen; der Grund erreicht den Bauer."""
    import graph_prototype_w_graph2 as gp
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Stilfrage | KLASSE: Rand"
    roh = einwand + "\nVERDIKT: NO-GO \u2014 Migration loescht Daten\n"

    def fall(lauf_id, urteil, rest_zeilen):
        antwort = "\n".join([
            "%s | %s | scripts/x.py:1 | gesehen" % (_war8_kennung(lauf_id), urteil),
            *rest_zeilen]) + "\n\n(none)"
        _, finding = _war8_lauf(repo, lauf_id, roh, monkeypatch=monkeypatch,
                                antwort=antwort)
        return finding

    for lauf_id, urteil in (("w8uw", "widerlegt_am_code"), ("w8ub", "bestaetigt")):
        finding = fall(lauf_id, urteil, [_war8_rest(
            lauf_id, wert="weitere_gruende", grund="Migration ohne Kennung")])
        assert finding["bindend"] is True, lauf_id
        assert gc.exit_verdict([finding]) == gc.EX_NO_GO == 2, lauf_id
        block = gp.e2_maengel_block({"findings": [finding]}, 1)
        assert ("Begruendung:\n  Gegenprüfung: NO-GO bindet weiter, Restlos-Zeile "
                "weitere_gruende: Migration ohne Kennung") in block, lauf_id

    # Alle Einwaende gestrichen, Restlos-Zeile fehlt oder ist unlesbar: das NO-GO
    # bindet weiter, der Grund steht im Bauer-Auftrag; vorhandene note bleibt davor.
    pflicht = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    roh_pflicht = "VERDIKT: NO-GO\n" + pflicht + "\n"
    for lauf_id, rest_zeilen, teil in (
            ("w8unot", [], "Restlos-Zeile fehlt oder unlesbar: keine eindeutige Zeile"),
            ("w8uleer", [_war8_rest("w8uleer", grund="")],
             "Restlos-Zeile fehlt oder unlesbar: Grund leer")):
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        finding = _war8_finding(lauf, roh_pflicht)
        finding["note"] = "Vorheriger Text"
        gc.schwelle_anwenden(finding, "leicht")
        monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
        _war8_review(monkeypatch, "\n".join([
            _war8_kennung(lauf_id) + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler",
            *rest_zeilen]) + "\n\n(none)")
        lauf.gegenpruefen([finding], "# Auftrag\n", stufe="leicht",
                          bau_modell="claude-opus-5-5")
        assert finding["bindend"] is True, lauf_id
        assert gc.exit_verdict([finding]) == gc.EX_NO_GO == 2, lauf_id
        block = gp.e2_maengel_block({"findings": [finding]}, 1)
        assert ("Begruendung:\n  Vorheriger Text Gegenprüfung: NO-GO bindet weiter, "
                + teil) in block, lauf_id

    # Ohne Restlos-Zeile und ohne Streichung entscheidet die Schwelle wie heute.
    finding = fall("w8uo", "bestaetigt", [])
    assert finding["bindend"] is False
    assert gc.exit_verdict([finding]) == gc.EX_GO
    assert not finding.get("note")


def test_war8_zusatzforderung_mit_beleg_im_auftrag(werk, issue, monkeypatch):
    """W-AR-8 Beispiel 1: die Zusatzforderung darf mit dem Auftrag belegt werden,
    `widerlegt_am_code` nicht."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Hilfe-Seite fehlt | KLASSE: Pflichtfrage"
    roh = "VERDIKT: NO-GO\n" + einwand + "\n"

    def fall(lauf_id, urteil, stelle):
        antwort = "%s | %s | %s | nicht verlangt\n%s\n\n(none)" % (
            _war8_kennung(lauf_id), urteil, stelle, _war8_rest(lauf_id))
        _, finding = _war8_lauf(repo, lauf_id, roh, monkeypatch=monkeypatch,
                                antwort=antwort)
        return finding["bindend"], gc.exit_verdict([finding])

    frei, bindet = (False, gc.EX_GO), (True, gc.EX_NO_GO)
    assert fall("w8a1", "zusatzforderung", "auftrag.md:1") == frei
    assert fall("w8a2", "zusatzforderung",
                "_runtime/audit/3392/w8a2/auftrag.md:1, scripts/x.py:2") == frei
    assert fall("w8a3", "zusatzforderung", "auftrag.md:999") == bindet
    assert fall("w8a4", "zusatzforderung", "auftrag.md:1, auftrag.md:999") == bindet
    assert fall("w8a5", "zusatzforderung",
                "_runtime/audit/3392/anderer/auftrag.md:1") == bindet
    assert fall("w8a6", "widerlegt_am_code", "auftrag.md:1") == bindet


def test_war10_schwelle_bleibt_ohne_streichung(werk, issue, monkeypatch):
    """#3639 W-AR-10 (a): ein Listenpunkt nach dem Verdikt macht ein nicht
    bindendes NO-GO wieder bindend, auch ohne Streichung oder ohne Review."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    rand = "EINWAND: scripts/x.py:2 \u2014 Stilfrage | KLASSE: Rand"
    roh = rand + "\nVERDIKT: NO-GO\n- Datenverlust beim Resume\n"
    karte_gleich = {("claude", cr.REVIEW_MODELL): {"basismodell": "claude-opus-5"},
                    ("claude", "claude-opus-5-6"): {"basismodell": "claude-opus-5"}}
    for lauf_id, extra in (
            ("w10ohne", {}), ("w10aus", {"review_fehler": True}),
            ("w10gleich", {"karte": karte_gleich, "bau_modell": "claude-opus-5-6"})):
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        finding = _war8_finding(lauf, roh)
        finding["blockers"] = gc.extract_verdict(roh)[1]
        assert finding["blockers"], lauf_id
        gc.schwelle_anwenden(finding, "leicht")
        karte = extra.get("karte", _WAR8_KARTE)
        monkeypatch.setattr(gc, "_pruefkarte", lambda *a, k=karte: k)
        _war8_review(monkeypatch, None if extra.get("review_fehler") else "(none)")
        lauf.gegenpruefen([finding], "# Auftrag\n", stufe="leicht",
                          bau_modell=extra.get("bau_modell", "claude-opus-5-5"))
        assert finding["bindend"] is False, lauf_id
        assert gc.exit_verdict([finding]) == gc.EX_GO, lauf_id


def test_war10_harmlose_zeilen_halten_nogo_nicht(werk, issue, monkeypatch):
    """#3639 W-AR-10 (a): ausgenommen ist nur die ausdrueckliche Verneinung
    („Blocker: keine"); jede andere unerfasste Zeile haelt das NO-GO wie in
    W-AR-8, mit note."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Feld | KLASSE: Pflichtfrage"

    def fall(lauf_id, davor="", danach=""):
        roh = "%s\nVERDIKT: NO-GO\n- %s\n%s\n" % (davor, einwand, danach)
        lauf = cr.AuditLauf(repo, "3392", lauf_id, ["plan.md"])
        finding = _war8_finding(lauf, roh)
        finding["blockers"] = gc.extract_verdict(roh)[1]
        gc.schwelle_anwenden(finding, "leicht")
        monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _WAR8_KARTE)
        _war8_review(monkeypatch, _war8_kennung(lauf_id)
                     + " | widerlegt_am_code | scripts/x.py:1 | kein Fehler\n"
                     + _war8_rest(lauf_id) + "\n\n(none)")
        lauf.gegenpruefen([finding], "# Auftrag\n", stufe="leicht",
                          bau_modell="claude-opus-5-5")
        return finding

    ausnahmen = ["Blocker: keine", "**Blocker:** keine.", "Einwand: keine",
                 "EINW\u00c4NDE: KEINE", "- _Blocker_: Keine", "2. `blocker : keine`",
                 "Einwaende: keine", "Einwa\u0308nde: keine"]
    haelt = [
        # Umlaut, Ersatzschreibung, zerlegter Umlaut
        "Einw\u00e4nde: Datenverlust beim Resume",
        "Einwaende: Datenverlust beim Resume",
        "Einwa\u0308nde: Datenverlust beim Resume",
        # die vier Beispiele aus den zwei /code-review-Funden
        "## Blocker\n- %s\n- Migration loescht Daten" % einwand,
        "## Blocker\n\n### Datenbank\n\nMigration loescht Daten",
        "- Blockerfund: Migration loescht Daten",
        "- Einwandfrei ist das nicht: beim Abbruch gehen Daten verloren",
        "Einwandfrei umgesetzt", "## Blocker", "Blocker:", "## Blocker: keine",
        "Blocker: keine Tests fuer die Migration", "Blockers: Migration loescht Daten",
    ]
    falsch = []
    for erwartet, zeilen in ((False, ausnahmen), (True, haelt)):
        for i, zeile in enumerate(zeilen):
            for wo, kw in (("v", {"davor": zeile}), ("n", {"danach": zeile})):
                f = fall("w10%s%d%d" % (wo, erwartet, i), **kw)
                code = gc.EX_NO_GO if erwartet else gc.EX_GO
                if (f["bindend"], gc.exit_verdict([f])) != (erwartet, code):
                    falsch.append((wo, zeile))
                elif erwartet:
                    assert "Blocker ohne Gegenpr\u00fcfung" in f["note"], zeile
    assert falsch == []


def test_war10_resume_mit_neuem_wortlaut_entbindet_nicht(werk, issue, monkeypatch):
    """#3639 W-AR-10 (b): beim Resume entbindet das alte Urteil einen Wortlaut,
    den niemand gegengeprueft hat."""
    repo, _ = werk
    _war8_ignoriere_runtime(repo)
    einwand = "EINWAND: scripts/x.py:1 \u2014 Fehler am Pflichtfeld | KLASSE: Pflichtfrage"
    zusatz = "Ausserdem gehen beim Abbruch Daten verloren.\n"
    roh = "VERDIKT: NO-GO\n" + einwand + "\nDer Rest ist in Ordnung.\n"
    antwort = (_war8_kennung() + " | widerlegt_am_code | scripts/x.py:1 | "
               "Der Fehler kommt nicht vor\n" + _war8_rest() + "\n\n(none)")
    lauf, finding = _war8_lauf(repo, "war8", roh, monkeypatch=monkeypatch,
                               antwort=antwort)
    assert finding["bindend"] is False
    lauf.abschliessen()
    monkeypatch.setattr(cr, "pruefen", lambda *a, **kw: pytest.fail(
        "kein zweiter Review-Lauf beim Resume"))

    def resume(neu, verdict="NO-GO", einwaende=(einwand,)):
        lauf_ = cr.AuditLauf(repo, "3392", "war8", ["plan.md"])
        f = {"cli": "opencode", "model": "openai/gpt-6.1-sol", "adapter_exit": 0,
             "returncode": 0, "verdict": verdict, "einwaende": list(einwaende),
             "hinweise": [], "raw_output": neu}
        gc.schwelle_anwenden(f, "leicht")
        lauf_.gegenpruefen([f], "# Testplan\n", stufe="leicht",
                           bau_modell="claude-opus-5-5")
        return f

    assert resume(roh)["bindend"] is False
    for neu in (roh + zusatz, roh.replace("Der Rest ist in Ordnung.\n", ""),
                roh.replace("in Ordnung", "kaputt")):
        f = resume(neu)
        assert (f["bindend"], f["unter_schwelle"]) == (True, []), neu
        assert gc.exit_verdict([f]) == gc.EX_NO_GO, neu
        assert "der Wortlaut weicht von einwaende.md" in f["note"], neu
    # Ohne NO-GO mit erfasstem Einwand keine Notiz: sie zaehlte als Beleg.
    import eskalation as es
    for verdict in ("NO-GO", "GO"):
        f = resume("VERDIKT: %s\n" % verdict, verdict=verdict, einwaende=())
        assert "note" not in f, (verdict, f)
        assert verdict == "GO" or es.einwand_belegt(f) is False


def test_code_review_stoerung_ohne_ausfallakte(werk, monkeypatch):
    """E3: Nachbar test_ausfall_mit_akte_nie_nullfund prueft, DASS eine Akte
    entsteht. Fehler: eine Verteiler-Stoerung legt eine Pruefer-Ausfall-Akte an.
    """
    repo, daten = werk
    aufrufe = []

    def runner(root, argv):
        aufrufe.append(argv)
        envelope = json.loads(_antwort("[]").stdout)
        envelope["meta"].update(returncode=None, run_status="run_error",
                                abbruch_grund="auftragsliste_nicht_erreichbar")
        return SimpleNamespace(returncode=1, stdout=json.dumps(envelope), stderr="")

    q = cr.pruefen(repo, daten, runner=runner)
    assert q["status"] == "ausfall" and "auftragsliste_nicht_erreichbar" in q["akte"]
    assert len(aufrufe) == 1 and "add-ausfall" not in aufrufe[0]
    finding = _finding()
    finding.update(verdict=None, adapter_exit=1, returncode=None,
                   raw_output="", abbruch_grund="verteiler_konflikt")
    monkeypatch.setattr(cr, "_lauf", lambda *_: pytest.fail("Keine Ausfall-Akte"))
    _quelle, q = cr.fremde_quelle(repo, daten, finding, "1")
    assert q["status"] == "ausfall" and "verteiler_konflikt" in q["akte"]


def test_stoerung_der_code_durchsicht_beendet_den_graphen(
        werk, issue, monkeypatch, capsys):
    """Fund 9: kein bestandenes Audit ohne Durchsicht. Der NO-GO-Fall steht in
    test_no_go_bleibt_trotz_stoerung_wirksam (Audit ba9fd902d6d4: er bindet)."""
    import eskalation
    repo, _ = werk
    echt = cr.pruefen
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    aufrufe = []

    def runner(root, argv):
        aufrufe.append(argv)
        envelope = json.loads(_antwort("[]").stdout)
        envelope["meta"].update(returncode=None, run_status="run_error",
                                abbruch_grund="verteiler_abgebrochen")
        return SimpleNamespace(returncode=1, stdout=json.dumps(envelope), stderr="")

    monkeypatch.setattr(cr, "pruefen",
                        lambda root, daten, **kw: echt(root, daten, runner=runner, **kw))
    code = gc.cmd_check(_war8_args(repo))
    report = json.loads(capsys.readouterr().out)
    assert code == gc.EX_RUN_ERROR and len(aufrufe) == 1
    assert report["abbruch_grund"] == "verteiler_abgebrochen"
    assert not any(schritt["abgeschlossen"] for schritt in issue[1])
    assert not any("code-review" in schritt["quellen"] for schritt in issue[1])
    report["exit_code"] = code
    ent = eskalation.entscheide({"pruefen_returncode": code}, report, "pruefung")
    assert (ent.ziel, ent.abbruch) == ("ende", True), ent.grund
    assert ent.grund.startswith(eskalation.VERTEILER_STOERUNG_ANFANG)


@pytest.mark.parametrize("erreichbar", [True, False])
def test_strg_c_in_der_code_durchsicht_bricht_fern_ab(
        tmp_path, monkeypatch, capsys, erreichbar):
    """Fund 10: der Start der Durchsicht bricht seinen Fern-Auftrag ab."""
    import sys
    import psutil
    import verteiler
    _git(tmp_path, "init")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"an": True, "protokoll_ausgaben": [],
                                  "puls_abstand_s": 0.01}), encoding="utf-8")
    monkeypatch.setenv("KS_VERTEILER_CONFIG", str(config))
    monkeypatch.delenv("KS_VERTEILER_WORKER", raising=False)
    ordner = tmp_path / "_runtime" / "verteiler"
    ordner.mkdir(parents=True)
    abgebrochen, prozesse = [], []

    def lage(_auftrag):
        if not erreichbar:
            raise OSError("Liste weg")
        return {"zustand": "laeuft", "rechner": "r1"}

    monkeypatch.setattr(verteiler, "_liste", lambda: SimpleNamespace(
        lage=lage, abbrechen=abgebrochen.append, zuweisungen=lambda _a: []))
    argv = [sys.executable, "-c", "import time; time.sleep(60)"]
    echt = subprocess.Popen.communicate

    def strg_c(proc, *a, **kw):
        if proc.args != argv:
            return echt(proc, *a, **kw)
        prozesse.append(proc)
        kennung = [proc.pid, psutil.Process(proc.pid).create_time()]
        (ordner / "eigen.json").write_text(json.dumps({
            "auftrag": "eigen", "ticket_ordner": str(tmp_path), "zustand": "offen",
            "puls_abstand_s": 0.01, "vertreter": [kennung]}),
            encoding="utf-8")
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", strg_c)
    try:
        with pytest.raises(KeyboardInterrupt):
            cr._lauf(tmp_path, argv)
        assert prozesse and prozesse[0].poll() is not None, "oertlich nicht beendet"
    finally:
        for proc in prozesse:
            proc.kill()
    err = capsys.readouterr().err
    if erreichbar:
        assert abgebrochen == ["eigen"] and "Ende bestätigt" in err
    else:
        assert abgebrochen == [] and "Fern-Auftrag läuft noch" in err


def _durchsicht_endet_mit(monkeypatch, echt, code, grund):
    """Echter Umschlag aus `cli_adapter._verteiler_abbruch`, echter `pruefen()`."""
    import contextlib
    import io
    import cli_adapter
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(io.StringIO()):
        cli_adapter._verteiler_abbruch(SimpleNamespace(cli="claude", model="m"), code, grund)
    aufrufe = []

    def runner(root, argv):
        aufrufe.append(argv)
        return SimpleNamespace(returncode=code, stdout=puffer.getvalue(), stderr="")

    monkeypatch.setattr(cr, "pruefen",
                        lambda root, daten, **kw: echt(root, daten, runner=runner, **kw))
    return aufrufe


def test_geheimnis_treffer_ist_keine_verteilerstoerung(werk, issue, monkeypatch, capsys):
    import eskalation
    repo, _ = werk
    echt = cr.pruefen
    _gc_grenzen(monkeypatch, issue, "GO", "erfolgreich")
    aufrufe = _durchsicht_endet_mit(monkeypatch, echt, 3, "Geheimnis-Treffer: x.py")
    code = gc.cmd_check(_war8_args(repo))
    report = json.loads(capsys.readouterr().out)
    assert code == gc.EX_SECRET and len(aufrufe) == 1 and "add-ausfall" not in aufrufe[0]
    assert "abbruch_grund" not in report
    assert not any(schritt["abgeschlossen"] for schritt in issue[1])
    report["exit_code"] = code
    assert eskalation.classify({"pruefen_returncode": code}, report,
                               "pruefung") is eskalation.Situation.PRUEF_SECRET


def test_no_go_bleibt_trotz_stoerung_wirksam(werk, issue, monkeypatch, capsys):
    import eskalation
    repo, _ = werk
    echt = cr.pruefen
    _gc_grenzen(monkeypatch, issue, "NO-GO", "erfolgreich")
    _durchsicht_endet_mit(monkeypatch, echt, 1, "auftragsliste_nicht_erreichbar: weg")
    code = gc.cmd_check(_war8_args(repo))
    report = json.loads(capsys.readouterr().out)
    assert code == gc.EX_NO_GO and report["abbruch_grund"] == "auftragsliste_nicht_erreichbar"
    assert not any(schritt["abgeschlossen"] for schritt in issue[1])
    assert not any("code-review" in schritt["quellen"] for schritt in issue[1])
    report["exit_code"] = code
    ent = eskalation.entscheide({"pruefen_returncode": code}, report, "pruefung")
    assert not ent.grund.startswith(eskalation.VERTEILER_STOERUNG_ANFANG), ent.grund


def test_geheimnis_riegel_erzeugt_keine_ausfallakte(werk, monkeypatch):
    """Kein Modell lief: keine Akte, keine Zaehlung. Fehler: Ausfall des Pruefers gebucht."""
    import befunde
    repo, daten = werk
    akten = []
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    monkeypatch.setattr(cr, "_lauf", lambda *_: pytest.fail("Keine Ausfall-Akte"))
    finding = _finding()
    finding.update(verdict=None, adapter_exit=3, returncode=None,
                   raw_output="", abbruch_grund="geheimnis_riegel")
    _quelle, q = cr.fremde_quelle(repo, daten, finding, "1")
    assert q["status"] == "ausfall" and "keine Ausfall-Akte" in q["akte"]
    gc._ausfall_akten([finding])
    assert akten == []
    statistik = gc.ausfall_statistik([finding])
    assert (statistik["s5_zaehler"], statistik["s5_nenner"]) == (0, 0)
    assert gc.exit_verdict([finding]) == gc.EX_SECRET
