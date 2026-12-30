"""SYS-FIXDIENST-01 W-FIX-14 (#6052): die vier Beispiele des Plans, vor dem Bau geschrieben.

Echter Audit-Weg (`gegencheck.cmd_check`) und echter Befehlsweg (`ticket_sitzung.main`) gegen echte
kleine Git-Repos. Ersetzt sind nur Systemgrenzen: Modelllauf, Review-Prozess und GitHub.
"""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

import audit_code_review as cr
import gegencheck as gc
import pruef_zeilen as pz
from start_hilfe import verborgen_kwargs
import ticket_sitzung as ts

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Baeume und der ganze Audit- bzw. Befehlsweg; nur Modell und "
    "GitHub sind ersetzt.",
    zustaendig="#6052",
)

# Einmal beim Laden gesichert: ein zweiter `_review_mit()` darf nicht die erste Attrappe einpacken.
ECHT_PRUEFEN = cr.pruefen
NR = "3392"
BAU_REPO = "Hans-Henschel/ks-bau"
FUNDE = [
    {"file": "code.py", "line": 1, "severity": "important", "summary": "Erster Fund:\nWert falsch"},
    {"file": "code.py", "line": 7, "severity": "nit", "summary": "Zweiter Fund"},
    {"file": "plan.md", "line": 3, "severity": "pre_existing", "summary": "Dritter Fund"},
]
# (Schweregrad, Fundstelle, Zusammenfassung in einer Zeile) wie in Ausgabe und Report verlangt.
ERWARTET = [
    ("important", "code.py:1", "Erster Fund: Wert falsch"),
    ("nit", "code.py:7", "Zweiter Fund"),
    ("pre_existing", "plan.md:3", "Dritter Fund"),
]


def _git(repo, *args):
    # 30 s: technische Git-Systemgrenze wie in test_audit_code_review.py.
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30,
                          **verborgen_kwargs()).stdout.strip()


def _neues_repo(repo):
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test")
    (repo / "plan.md").write_text("# Testplan\n", encoding="utf-8")
    (repo / "code.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "basis")


# --- Beispiele 1 und 2: Audit-Weg von gegencheck.py ---------------------------------------------


@pytest.fixture
def audit_welt(tmp_path, monkeypatch):
    repo = tmp_path / "werk"
    _neues_repo(repo)
    # Wie im echten Werkstueck ist die Lauf-Ablage ignoriert; sonst lehnt die Wiederaufnahme
    # den Baum als uncommittiert ab.
    (repo / ".git" / "info" / "exclude").write_text("_runtime/\nscripts/\n", encoding="utf-8")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "code.py").write_text("x = 2\n", encoding="utf-8")
    _git(repo, "commit", "-am", "bau")
    monkeypatch.setattr(gc, "_HERE", repo / "scripts")
    monkeypatch.setattr(cr, "SKRIPTE", repo / "scripts")

    # GitHub-Grenze: Inventar-Kommentare im Speicher.
    kommentare = []
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: list(kommentare))

    def senden(text, schalter, *args):
        if "--method" in args:
            kid = int(args[-1].split("/")[-1])
            kommentare[kid - 1]["body"] = json.loads(text)["body"]
        else:
            kid = len(kommentare) + 1
            kommentare.append({"id": kid, "body": text})
        return "https://github.com/test/repo/issues/%s#issuecomment-%s" % (NR, kid)

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)

    # Modell-Grenze: ein fremder Pruefer mit GO.
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **kw: (
        [("opencode", "openai/gpt-6.1-sol")], "probe", []))
    monkeypatch.setattr(gc, "assert_pairing_fremd", lambda *a, **kw: (True, ""))
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: {})
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "run_adapter", lambda cli, model, *a, **kw: dict(
        cli=cli, model=model, adapter_exit=0, returncode=0, raw_output="VERDIKT: GO\n", error=""))
    return repo


def _review_mit(monkeypatch, antwort):
    """Ersetzt nur den Review-Prozess; `pruefen()` schreibt Bericht und Kennungen selbst."""
    stream = [json.dumps(dict(
        type="assistant", parent_tool_use_id="forked-command-code-review", session_id="s",
        agent_id="a", message={"content": [{"type": "text", "text": antwort}]}))]
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"raw_output": "", "meta": {
        "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))
    monkeypatch.setattr(cr, "pruefen",
                        lambda root, daten: ECHT_PRUEFEN(root, daten, runner=lambda *a: res))


def _audit(repo, capsys, lauf=None):
    args = SimpleNamespace(
        native="claude", prompt_file=str(repo / "plan.md"), effort=None, timeout=0,
        pruef_art="audit", pruef_stufe="leicht", bau_modell="claude-opus-5-5",
        audit_workspace_root=str(repo), audit_ticket=NR, audit_plan_doc=["plan.md"],
        audit_lauf=lauf)
    assert gc.cmd_check(args) == 0
    ausgabe = capsys.readouterr()
    return json.loads(ausgabe.out), ausgabe.err


def _zeilen_mit(text, teil):
    return [z for z in text.splitlines() if teil in z]


def test_beispiel_1_drei_review_funde_im_klartext(audit_welt, monkeypatch, capsys):
    """Gegeben ein Audit mit drei Review-Funden, wenn `gegencheck.py --pruef-art audit` endet, dann
    stehen drei Zeilen mit Kennung, Schweregrad, Datei:Zeile und Zusammenfassung in `stderr`, und
    `code_review_funde` hat drei Eintraege.

    Faengt: Funde nur als Kennungen, fehlendes oder gekuerztes Feld, mehrzeilige Zusammenfassung;
    faengt nicht: eine neue Ausgabeform des Review-Werkzeugs.
    """
    _review_mit(monkeypatch, json.dumps(FUNDE))
    report, err = _audit(audit_welt, capsys)
    ids = report["code_review"]["fund_ids"]
    assert len(ids) == 3
    assert report.get("code_review_funde") == [
        {"kennung": k, "schweregrad": s, "fundstelle": f, "zusammenfassung": z}
        for k, (s, f, z) in zip(ids, ERWARTET)]
    assert "[code-review] 3 Funde" in err
    for kennung, (schwere, stelle, text) in zip(ids, ERWARTET):
        zeile = "- %s · %s · %s · %s" % (kennung, schwere, stelle, text)
        assert [z.strip() for z in _zeilen_mit(err, "- " + kennung)] == [zeile]

    # Gegenprobe: ein Lauf ohne Funde darf keine Fundzeilen erfinden.
    _review_mit(monkeypatch, "(none)")
    report, err = _audit(audit_welt, capsys)
    assert report["code_review_funde"] == []
    assert "[code-review] keine Funde" in err
    assert not _zeilen_mit(err, "- cr-")


def test_beispiel_2_wiederaufnahme_ohne_berichtsdatei(audit_welt, monkeypatch, capsys):
    """Gegeben eine Wiederaufnahme, deren `code_review.md` fehlt, wenn der Lauf endet, dann nennt
    jede Kennung „Fundtext nicht lesbar“ mit Pfad.

    Faengt: Funde verschwinden still, Lauf bricht ab, Text aus altem Speicher; faengt nicht: eine
    vorhandene, aber inhaltlich verfaelschte Berichtsdatei.
    """
    _review_mit(monkeypatch, json.dumps(FUNDE))
    erst, err = _audit(audit_welt, capsys)
    ids = erst["code_review"]["fund_ids"]
    bericht = erst["code_review"]["bericht"]
    # Gegenprobe: mit vorhandener Datei steht der echte Text da, keine Ersatzmeldung.
    assert [e["zusammenfassung"] for e in erst.get("code_review_funde", [])] == [
        z for _, _, z in ERWARTET]
    assert "Fundtext nicht lesbar" not in err

    (audit_welt / bericht).unlink()
    monkeypatch.setattr(cr, "pruefen", lambda *a: pytest.fail("Wiederaufnahme prueft nicht neu"))
    report, err = _audit(audit_welt, capsys, lauf=erst["audit_inventar"]["lauf"])
    funde = report["code_review_funde"]
    assert [e["kennung"] for e in funde] == ids
    for eintrag, kennung in zip(funde, ids):
        assert eintrag["zusammenfassung"].startswith("Fundtext nicht lesbar: ")
        assert eintrag["zusammenfassung"].endswith(", " + bericht)
        (zeile,) = _zeilen_mit(err, "- " + kennung)
        assert "Fundtext nicht lesbar" in zeile and bericht in zeile


# --- Beispiele 3 und 4: Befehl `einordnung` ------------------------------------------------------

FAKE_GH = '''import json, os, sys
argv = sys.argv[1:]
with open(os.environ["W14_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(argv) + "\\n")
welt = json.load(open(os.environ["W14_GH_WELT"], encoding="utf-8"))
if argv[:2] == ["pr", "view"]:
    print(json.dumps(welt["pr"]))
elif argv[:1] == ["api"] and any("/statuses/" in a for a in argv):
    print("{}")
elif argv[:1] == ["api"] and any(a.endswith("/comments") for a in argv):
    print(json.dumps([welt["kommentare"]]))
else:
    sys.stderr.write("unerwarteter gh-Aufruf: %r" % argv)
    sys.exit(1)
'''


class BefehlsWelt:
    """ks-bau-Arbeitsordner mit Antrags-Zweig, Audit-Inventar mit zwei Funden und gh-Attrappe.

    Der Antrags-Kopf ist ein reiner Markdown-Commit ueber dem geprueften Code: der Audit-Abdruck ist
    davor und danach gleich, nur der Kopf-Vergleich unterscheidet die beiden Staende.
    """

    IDS = ["cr-lauf-1", "cr-lauf-2"]

    def __init__(self, tmp_path, monkeypatch):
        fern = tmp_path / "Hans-Henschel" / "ks-bau.git"
        fern.mkdir(parents=True)
        _git(fern, "init", "--bare", "-b", "main")
        self.ordner = tmp_path / "antrag"
        _neues_repo(self.ordner)
        _git(self.ordner, "remote", "add", "origin", fern.as_posix())
        _git(self.ordner, "push", "origin", "main")
        basis = _git(self.ordner, "rev-parse", "HEAD")
        self.zweig = "ticket/%s-probe" % NR
        _git(self.ordner, "checkout", "-b", self.zweig)
        (self.ordner / "code.py").write_text("x = 2\n", encoding="utf-8")
        _git(self.ordner, "commit", "-am", "bau")
        self.davor = _git(self.ordner, "rev-parse", "HEAD")
        (self.ordner / "notiz.md").write_text("Nachtrag\n", encoding="utf-8")
        _git(self.ordner, "add", "notiz.md")
        _git(self.ordner, "commit", "-m", "papier")
        self.kopf = _git(self.ordner, "rev-parse", "HEAD")
        _git(self.ordner, "push", "origin", self.zweig)

        daten = dict(
            schema=1, ticket=NR, lauf="lauf", basis=basis, kopf=self.davor, bereich=["."],
            baum=ts._audit_baum(self.ordner, ["."]), baum_vertrag=pz.AUDIT_BAUM_VERTRAG,
            abgeschlossen=True, quellen={"code-review": dict(
                status="erfolgreich", bericht="cr.md", fund_ids=list(self.IDS))})
        self.inventar = pz.baue_kommentar(
            station="audit", pruef_kennung="lauf", fingerabdruck="a" * 64,
            plan_paare=[("plan.md", "a" * 64)], urteile=[("pruefer", "GO")],
            fundstelle="cr.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])
        skript = tmp_path / "fake_gh.py"
        skript.write_text(FAKE_GH, encoding="utf-8")
        self.welt = tmp_path / "welt.json"
        self.log = tmp_path / "gh.log"
        monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(skript)]))
        monkeypatch.setenv("W14_GH_WELT", str(self.welt))
        monkeypatch.setenv("W14_GH_LOG", str(self.log))

    def antrag(self, eingeordnet):
        zeilen = ["code-review · %s · A · behoben: Commit %s" % (k, self.davor[:12])
                  for k in eingeordnet]
        self.welt.write_text(json.dumps({
            "pr": {"number": 7, "state": "OPEN", "isCrossRepository": False,
                   "headRefOid": self.kopf, "headRefName": self.zweig,
                   "body": "Refs x\r\n\r\n## Prüf-Funde\r\n" + "\r\n".join(zeilen) + "\r\n"},
            "kommentare": [{"id": 1, "body": self.inventar}]}), encoding="utf-8")

    def einordnung(self, capsys):
        try:
            code = ts.main(["einordnung", NR, "--pr", "7", "--ordner", str(self.ordner)])
        except SystemExit as exc:
            code = exc.code
        ausgabe = capsys.readouterr()
        return code, ausgabe.out + ausgabe.err

    def status_aufrufe(self):
        if not self.log.exists():
            return []
        aufrufe = [json.loads(z) for z in self.log.read_text(encoding="utf-8").splitlines()]
        return [a for a in aufrufe if any("/statuses/" in teil for teil in a)]

    def assert_genau_ein_status(self):
        (aufruf,) = self.status_aufrufe()
        assert "repos/%s/statuses/%s" % (BAU_REPO, self.kopf) in aufruf
        assert "state=success" in aufruf and "context=ks-einordnung" in aufruf
        assert "description=Ticket #%s: Pruef-Funde eingeordnet" % NR in aufruf


@pytest.fixture
def befehl(tmp_path, monkeypatch):
    return BefehlsWelt(tmp_path, monkeypatch)


def test_beispiel_3_nicht_eingeordneter_fund_setzt_keinen_status(befehl, capsys):
    """Gegeben ein Antrag von Hand mit einem nicht eingeordneten Fund, wenn `einordnung` laeuft,
    dann Exit 2, die Kennung steht in der Meldung, kein Status wird gesetzt.

    Faengt: Status ohne oder trotz Maengel, Kennung fehlt, Antragstext nicht gelesen; faengt nicht:
    eine inhaltlich falsche Einordnung und das echte Schreibrecht auf GitHub.
    """
    befehl.antrag(eingeordnet=befehl.IDS[:1])
    code, ausgabe = befehl.einordnung(capsys)
    assert befehl.IDS[1] in ausgabe
    assert code == 2
    assert befehl.status_aufrufe() == []

    # Gegenprobe: derselbe Antrag mit beiden Einordnungen setzt genau diesen einen Status.
    befehl.antrag(eingeordnet=befehl.IDS)
    code, ausgabe = befehl.einordnung(capsys)
    assert code == 0, ausgabe
    befehl.assert_genau_ein_status()


def test_beispiel_4_ordner_hinter_dem_antrags_kopf(befehl, capsys):
    """Gegeben alle Funde eingeordnet, der Ordner steht aber einen Commit hinter dem Antrags-Kopf,
    wenn `einordnung` laeuft, dann Exit 2 ohne Status.

    Faengt: fehlender Kopf-Vergleich (der Audit-Abdruck allein bliebe hier gruen); faengt nicht:
    einen Antrag, dessen Kopf sich erst nach dem Lesen aendert.
    """
    befehl.antrag(eingeordnet=befehl.IDS)
    _git(befehl.ordner, "reset", "--hard", befehl.davor)
    code, ausgabe = befehl.einordnung(capsys)
    assert befehl.davor[:12] in ausgabe and befehl.kopf[:12] in ausgabe
    assert code == 2
    assert befehl.status_aufrufe() == []

    # Gegenprobe: steht der Ordner wieder auf dem Antrags-Kopf, wird gesetzt.
    _git(befehl.ordner, "reset", "--hard", befehl.kopf)
    code, ausgabe = befehl.einordnung(capsys)
    assert code == 0, ausgabe
    befehl.assert_genau_ein_status()
