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


def test_code_review_ausfall_nennt_anbieter_ursache(werk):
    """#5345 Runde 2: Nachbar test_ausfall_mit_akte_nie_nullfund prueft nur Status
    und ID-Leere. Fehler: Akte und Inventar nennen nur 1/1/run_error, obwohl der
    Lauf selbst den Fehlertext (strukturierter_fehler_text) liefert.
    """
    repo, daten = werk
    ursache = "rate_limit_event status=rejected (hartes Limit erreicht)"
    aufrufe = []

    def runner(root, argv):
        if root == repo and "add-ausfall" in argv:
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
        assert root == repo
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