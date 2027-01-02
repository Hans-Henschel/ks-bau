"""Offline tests for the E4 collectors and the real source reader (not only fake sources)."""
import ast
import io
import json
import re
from pathlib import Path
import socket
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import programm_liste as pl
import worker_neuerungen as wn
import worker_start as ws
from test_worker_programm_liste_beispiele import FakeBefehle, FakeRegister, FakeQuellen, prog, mini_inventar, mit_versionen, ver
from test_worker_programm_liste_beispiele import FakeN, AUFTRAG_N, HEUTE
from _worker_ablage import texte


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def verboten(*a, **kw):
        raise AssertionError("Tests dürfen keine Prozesse oder Netzzugriffe starten")
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(socket.socket, "connect", verboten)


# Naechster: test_main_echter_einstieg_nimmt_inventar prueft keine zwei Quellen-Fassungen.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_quellen_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    from test_worker_werte_beispiele import _neuerungen
    w = text_orte(tmp_path, monkeypatch)
    assert _neuerungen(w, w.werkzeug, monkeypatch) == 'NEBEN'
    gesehen = []
    monkeypatch.setattr(pl, '__file__', str(w.werkzeug / 'scripts/programm_liste.py'))
    monkeypatch.setattr(pl, 'Befehle', lambda root: None)
    monkeypatch.setattr(pl, 'Register', lambda: None)
    monkeypatch.setattr(pl, 'inventar', lambda *a, **kw: {'programme': [{}], 'warnungen': []})
    monkeypatch.setattr(pl, 'quellen_aufloesen', lambda inv, register, zuordnung: gesehen.append(zuordnung))
    monkeypatch.setattr(pl, 'installiert_lesen', lambda *a: None)
    monkeypatch.setattr(pl, 'werkzeugnamen_zuordnen', lambda *a: None)
    assert pl.main(['--json']) == 0
    assert gesehen == [{'probe': {'grund': 'NEBEN'}}]


# Nachbesserung 4: Quellen-Orts-Test legt beide Dateien an; fehlende Werkzeug-Datei bleibt dort unsichtbar.
@pytest.mark.parametrize('einstieg', ['programm', 'neuerungen'])
def test_text_ort_fehlende_quellen_brechen_ab(tmp_path, monkeypatch, capsys, einstieg):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    (w.werkstatt / 'docs/worker/programm_quellen.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(pl, '__file__', str(w.werkzeug / 'scripts/programm_liste.py'))
    monkeypatch.setattr(wn, '__file__', str(w.werkzeug / 'scripts/worker_neuerungen.py'))
    monkeypatch.setattr(pl, 'Befehle', lambda root: None)
    monkeypatch.setattr(pl, 'Register', lambda: None)
    monkeypatch.setattr(pl, 'inventar', lambda *a, **kw: {'programme': [{}], 'warnungen': []})
    monkeypatch.setattr(pl, 'quellen_aufloesen', lambda *a: None)
    monkeypatch.setattr(pl, 'installiert_lesen', lambda *a: None)
    monkeypatch.setattr(pl, 'werkzeugnamen_zuordnen', lambda *a: None)
    monkeypatch.setattr(wn, 'Quellen', lambda *a, **kw: None)
    monkeypatch.setattr(wn, 'verarbeite', lambda *a, **kw: {})
    rc = pl.main(['--json']) if einstieg == 'programm' else wn.main(['--nur-pruefen'])
    aus = capsys.readouterr()
    assert rc == 1, aus
    assert 'Quellen-Zuordnung fehlt' in aus.err
    assert str(w.werkzeug / 'docs/worker/programm_quellen.json') in aus.err
    assert aus.out == ''


def test_inventar_alle_fundwege(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/cli_adapter.py").write_text('CLIS = {"claude": {}, "codex": {}, "opencode": {}, "pi": {}, "agy": {}}\n')
    (tmp_path / "scripts/tool.py").write_text('import shutil\nx = shutil.which("gitleaks")\n')
    (tmp_path / ".github/actions/demo").mkdir(parents=True)
    (tmp_path / ".github/actions/demo/action.yml").write_text('steps:\n  - uses: actions/checkout@v4\n')
    (tmp_path / ".opencode").mkdir()
    (tmp_path / ".opencode/package.json").write_text('{"devDependencies":{"example":"^1.0"}}')
    (tmp_path / ".mcp.json").write_text('{"mcpServers":{"blender":{"command":"uvx","args":["blender-mcp"]}}}')
    (tmp_path / "opencode.json").write_text('{"plugin":["./.opencode/plugins/ks_local.js","@org/foreign"],"mcp":{}}')
    f = FakeBefehle({"pip list": "Demo_Package==1.2\n", "npm ls": "├── @org/tool@2.0.0\n",
                     "claude plugin list": "• produktions-ordnung@hans-henschel\n  Version: 1.0.4\n",
                     "docker ps": "ghcr.io/langfuse/langfuse:3.0\nsha256:abc\n",
                     "blender.exe": "Blender 5.2.1 LTS\n",
                     "pwsh": "21.0.2.4\n", "claude --version": "2.1.1 (Claude Code)\n"})
    inv = pl.inventar(tmp_path, f)
    by_key = {(p["art"], p["name"]): p for p in inv["programme"]}
    assert len(by_key) == inv["zahlen"]["gesamt"]
    assert inv["zahlen"]["werkzeug-cli"] == 5
    assert by_key["werkzeug-cli", "claude-code"]["version"] == "2.1.1"
    assert by_key["action", "actions/checkout"]["pin"] == "v4"
    assert by_key["mcp-server", "blender"]["paket"] == "blender-mcp"
    assert by_key["plugin", "produktions-ordnung@hans-henschel"]["version"] == "1.0.4"
    assert by_key["anwendung", "DaVinci Resolve"]["version"] == "21.0.2.4"
    assert by_key["bibliothek", "demo-package"]["version"] == "1.2"
    assert by_key["mcp-server", "blender"]["abgleichsbasis"] == "skills-agents-regeln"
    assert not any("ks_local" in p["name"] for p in inv["programme"])


def test_werkzeug_cli_aus_worker_neuerungen_werkzeuge(tmp_path):
    """E7.11d (#2678): die fruehere Quelle `ticket_sitzung.OEFFNEN_PROGRAMME` ist archiviert.
    `worker_neuerungen.WERKZEUGE` ist die aktive Liste und haelt `codex` im Inventar."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/worker_neuerungen.py").write_text(
        'WERKZEUGE = ("claude-code", "codex", "opencode", "pi", "agy")\n', encoding="utf-8")
    inv = pl.inventar(tmp_path, FakeBefehle())
    namen = sorted(p["name"] for p in inv["programme"] if p["art"] == "werkzeug-cli")
    assert namen == ["agy", "claude-code", "codex", "opencode", "pi"]
    assert inv["zahlen"]["werkzeug-cli"] == 5
    codex = next(p for p in inv["programme"] if p["name"] == "codex")
    assert codex["fundstelle"] == "scripts/worker_neuerungen.py:1"


def test_inventar_requirements_pin_und_ist_vereinigen(tmp_path):
    (tmp_path / "requirements.txt").write_text("Demo_Package[extra]==1.5\n-r other.txt\n# skip\n")
    inv = pl.inventar(tmp_path, FakeBefehle({"pip list": "demo-package==1.6\n"}))
    assert len(inv["programme"]) == 1
    assert inv["programme"][0]["pin"] == "1.5"
    assert inv["programme"][0]["version"] == "1.6"
    assert inv["programme"][0]["fundstelle"] == "requirements.txt:1"


def test_schluessel_zeilenposition_bleibt(tmp_path):
    (tmp_path / "requirements.txt").write_text("# https://example.org/?token=unsafe\nhttpx==1.0\n")
    inv = pl.inventar(tmp_path, FakeBefehle())
    assert inv["programme"][0]["fundstelle"] == "requirements.txt:2"
    assert "unsafe" not in json.dumps(inv)


def test_inventar_fundweg_ausfall_ohne_ausgabe_leck(tmp_path):
    inv = pl.inventar(tmp_path, FakeBefehle({"claude mcp": OSError("secret output must not escape")}))
    assert "Fundweg nicht erreichbar: claude mcp list" in json.dumps(inv)
    assert "secret output" not in json.dumps(inv)


def test_befehle_windows_shim_aufgeloest_ohne_shell(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pl.shutil, "which", lambda name: "C:/tools/npm.cmd")
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="@org/tool@1.0\n", stderr="")
    monkeypatch.setattr(pl.subprocess, "run", run)
    assert pl.Befehle(tmp_path).lauf(["npm", "ls", "-g", "--depth=0"]) == "@org/tool@1.0\n"
    assert calls[0][0][0] == "C:/tools/npm.cmd"
    assert not calls[0][1].get("shell", False)


def test_blender_im_programme_ordner_ohne_path(tmp_path, monkeypatch):
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.setattr(pl.shutil, "which", lambda name: None)
    for version in ("5.2", "5.10"):
        p = tmp_path / "Blender Foundation" / ("Blender " + version) / "blender.exe"
        p.parent.mkdir(parents=True)
        p.touch()
    calls = []
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="Blender 5.10.1 LTS\n", stderr="")
    monkeypatch.setattr(pl.subprocess, "run", run)
    inv = pl.inventar(tmp_path, pl.Befehle(tmp_path))
    blender = next(p for p in inv["programme"] if p["name"] == "blender")
    assert blender["version"] == "5.10.1"
    assert calls[0][0] == [str(tmp_path / "Blender Foundation/Blender 5.10/blender.exe"), "--version"]
    assert not calls[0][1].get("shell", False)
    assert not any("blender.exe --version" in w["text"] for w in inv["warnungen"])


def test_repo_text_unicode_zeilentrenner_bleiben_python_kommentar(tmp_path):
    (tmp_path / "scripts").mkdir()
    p = tmp_path / "scripts/tool.py"
    raw = 'import shutil\nif True:\n    # Kommentar\u2028kein Code\u2029auch nicht\n    shutil.which("gitleaks")\n'
    p.write_text(raw, encoding="utf-8")
    warnings = []
    clean = pl.repo_text(tmp_path, p, warnings)
    assert clean == raw
    ast.parse(clean)
    inv = pl.inventar(tmp_path, FakeBefehle())
    tool = next(p for p in inv["programme"] if p["name"] == "gitleaks")
    assert tool["fundstelle"] == "scripts/tool.py:4"
    assert not any("Fundweg nicht lesbar" in w["text"] for w in inv["warnungen"])


@pytest.mark.parametrize("command", [
    r"C:\Users\user\.local\bin\uvx.exe blender-mcp - Connected",  # benutzerpfad-ok: synthetische Werkzeug-Ausgabe
    r'"C:\Program Files\tools\uvx.exe" blender-mcp - Connected',
    "uvx blender-mcp", "pipx.exe run blender-mcp", "npx.cmd -y blender-mcp",
])
def test_mcp_paket_windows_executable_und_ausnahme(tmp_path, command):
    assert pl._paket(command) == "blender-mcp"
    inv = pl.inventar(tmp_path, FakeBefehle({"claude mcp list": "blender: " + command}))
    mapping = {"blender-mcp": {"art": "aenderungsprotokoll", "adresse": "ahujasid/blender-mcp",
                               "grund": "keine Releases"},
               "absent": {"art": None, "grund": "Test"}}
    pl.quellen_aufloesen(inv, FakeRegister(), mapping)
    p = next(p for p in inv["programme"] if p["name"] == "blender")
    assert p["quelle"] == {"art": "aenderungsprotokoll", "adresse": "ahujasid/blender-mcp"}
    text = json.dumps(inv["warnungen"], ensure_ascii=False)
    assert "ohne Quelle: blender" not in text
    assert "nicht im Bestand verwendet: blender-mcp" not in text
    assert "nicht im Bestand verwendet: absent" in text


def test_anwendungshinweise_browser_user_agent_und_nur_installierte_linie(tmp_path, monkeypatch):
    url = "https://developer.blender.org/docs/release_notes/5.2/python_api/"
    inv = mini_inventar(prog("blender", "5.2.1", "anwendung", {
        "art": "endoflife", "adresse": "blender", "hinweise": url, "neueste": "5.2.4", "linie": "5.2"}))
    calls = []
    def fetch(request):
        calls.append(request)
        assert request.full_url == url
        assert request.get_header("User-agent").startswith("Mozilla/5.0")
        return io.BytesIO(b"<ul><li>Changed <code>unknown_setting</code></li></ul>")
    monkeypatch.setattr(wn, "urlopen", fetch)
    res = wn.verarbeite(wn.Quellen(tmp_path, Gh(), inv), {}, tmp_path, inv)
    assert len(calls) == 1
    assert not res["melden"]
    assert any("ohne KS-Bezug in ihren Änderungen" in w["text"] and "blender (1)" in w["text"] for w in res["warnungen"])
    assert not any("nicht erreichbar" in w["text"] for w in res["warnungen"])


@pytest.mark.parametrize("url,repo", [
    ("git+https://github.com/org/repo.git", "org/repo"),
    ("git@github.com:org/repo.git", "org/repo"),
    ("https://notgithub.com/org/repo", None),
])
def test_quellen_repo_adresse(url, repo):
    assert pl.github_repo(url) == repo


def test_ohne_quelle_ausnahme_absichtlich_ungeklaert():
    inv = mini_inventar(prog("comfy-mcp", "1.0", quelle=None))
    pl.quellen_aufloesen(inv, FakeRegister(), {"comfy-mcp": {"art": None, "adresse": None, "grund": "nicht belegt"}})
    assert inv["programme"][0]["quelle"] is None
    assert "ohne Quelle: comfy-mcp" in inv["warnungen"][0]["text"]


def test_quellen_npm_mcp_action_zuordnung():
    inv = mini_inventar(prog("@org/tool", None, "npm-paket", None),
                        dict(prog("server", None, "mcp-server", None), paket="@org/mcp"),
                        dict(prog("actions/checkout", None, "action", None), quelle_repo="actions/checkout"))
    register = FakeRegister(npm={"@org/tool": {"repository": {"url": "git+https://github.com/org/tool.git"}},
                                 "@org/mcp": {"repository": "https://github.com/org/mcp"}})
    pl.quellen_aufloesen(inv, register)
    assert [p["quelle"]["adresse"] for p in inv["programme"]] == ["org/tool", "org/mcp", "actions/checkout"]


class Gh:
    def __init__(self, releases=None, commits=(), remaining=5000):
        self.releases = [] if releases is None else releases
        self.commits, self.remaining, self.calls = list(commits), remaining, []

    def gh_lesen(self, *args):
        self.calls.append(args)
        endpoint = args[1]
        if endpoint == "rate_limit":
            return json.dumps({"resources": {"core": {"remaining": self.remaining}}})
        if endpoint.endswith("/releases/latest"):
            # Attrappe ergänzt für Runde 6: neueste vor dem Textlesen.
            if not self.releases:
                raise wn.WorkerFehler("gh: Not Found (HTTP 404)")
            return json.dumps(self.releases[0])
        if "/releases?" in endpoint:
            return json.dumps(self.releases)
        if "/commits?" in endpoint:
            return json.dumps(self.commits)
        if "/contents/CHANGELOG.md" in endpoint:
            return "## 1.2.0\nAdded hook\n"
        raise AssertionError(args)


def test_echte_quelle_ohne_releases_protokoll_aelteste_20(tmp_path):
    inv = mini_inventar(prog("demo", "1.0"))
    gh = Gh(commits=[{"sha": "c%d" % n, "commit": {"message": "change %d\nbody" % n}} for n in range(25, -1, -1)])
    q = wn.Quellen(tmp_path, gh, inv)
    res = wn.verarbeite(q, {"demo": "c0"}, tmp_path, inv)
    assert res["staende"]["demo"] == "c20"
    assert any("5 weitere Änderungen" in w["text"] for w in res["warnungen"])
    # Runde 6.1: getrennte neueste-Abfrage vor allen Textseiten; Textabrufe unverändert einmalig.
    assert [a[1].split("?")[0] for a in gh.calls] == ["rate_limit", "repos/x/demo/releases/latest", "repos/x/demo/releases", "repos/x/demo/commits"]


def test_protokoll_gemerkte_aenderung_fehlt_ist_laut(tmp_path):
    inv = mini_inventar(prog("demo", "1.0", quelle={"art": "aenderungsprotokoll", "adresse": "x/demo"}))
    q = wn.Quellen(tmp_path, Gh(), inv)
    with pytest.raises(wn.QuelleFehler, match="gemerkte Änderung"):
        q.protokoll("demo", "missing")


def test_protokoll_erstlauf_fragt_nur_neueste_20_ab(tmp_path):
    inv = mini_inventar(prog("demo", "1.0"))
    class Historie(Gh):
        def gh_lesen(self, *args):
            if "/commits?" in args[1]:
                assert args[1] == "repos/x/demo/commits?per_page=20&page=1"
            return super().gh_lesen(*args)
    gh = Historie(commits=[{"sha": "c%d" % n, "commit": {"message": "change %d" % n}}
                           for n in range(100, 80, -1)])
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {}, tmp_path, inv)
    assert res["staende"]["demo"] == "c100"
    assert res["zaehler"]["gelesen"] == 20
    assert len([a for a in gh.calls if "/commits?" in a[1]]) == 1


def test_kein_lauf_deckel_alle_programme_zeiger_am_ende(tmp_path):
    """W10-Fix2 E7: der 60er-Lauf-Deckel ist entfallen; jedes Programm wird abgefragt."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/x.py").write_text("import a, b, c\na.interrupt_after\nb.interrupt_after\nc.interrupt_after\n")
    inv = mini_inventar(prog("a", "1.0"), prog("b", "1.0"), prog("c", "1.0"))
    releases = {name: [ver("2.0", ["Fixed `interrupt_after`"] * 30)] for name in "abc"}
    first = wn.verarbeite(FakeQuellen(releases), {name: "1.0" for name in "abc"}, tmp_path, inv)
    assert len(first["melden"]) == 90
    assert first["staende"]["c"] == "2.0"
    assert first["staende"]["__zeiger"] == "c"
    assert first["ueber_deckel"] == []
    assert not any("Lauf-Deckel" in w["text"] for w in first["warnungen"])
    class Reihenfolge(FakeQuellen):
        def holen(self, name):
            calls.append(name)
            return super().holen(name)
    calls = []
    wn.verarbeite(Reihenfolge(releases), first["staende"], tmp_path, inv)
    assert calls == ["a", "b", "c"]


@pytest.mark.parametrize("inventar_pfad", [False, True])
def test_schluessel_release_tag_nie_in_ergebnis(tmp_path, inventar_pfad):
    tag = "unlesbar?token=vertraulich"
    inv = mini_inventar(prog("demo", "1.0")) if inventar_pfad else None
    names = ["demo"] if inventar_pfad else wn.WERKZEUGE
    q = FakeQuellen({name: [ver(tag, []), ver("1.0", [])] for name in names})
    res = wn.verarbeite(q, {}, tmp_path, inv)
    serialized = json.dumps(res, ensure_ascii=False)
    assert tag not in serialized
    assert "vertraulich" not in serialized
    assert "Schlüssel-Muster, nicht übernommen" in serialized


@pytest.mark.parametrize("art,name", [("bibliothek", "demo"), ("werkzeug-cli", "claude-code")])
def test_grenze_gilt_auch_fuer_cli(tmp_path, art, name):
    inv = mini_inventar(prog(name, "1.0", art))
    gh = Gh(remaining=199)
    with pytest.raises(wn.GrenzeErreicht):
        wn.Quellen(tmp_path, gh, inv).holen(name)
    assert gh.calls == [("api", "rate_limit")]


def test_grenze_5000_abrufe(tmp_path):
    """Ersetzt test_grenze_1000_abrufe (W10b, Grenze an der GitHub-Restgrenze)."""
    inv = mini_inventar(prog("demo", "1.0"))
    q = wn.Quellen(tmp_path, Gh(), inv)
    q.abrufe, q.rest = 5000, 4000  # Erwartung abgelöst durch Runde 6.2 (GitHub-Doku).
    with pytest.raises(wn.GrenzeErreicht):
        q.holen("demo")


def test_namenskollisionen_stand_und_quelle_getrennt(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/x.py").write_text("import demo\nx = demo.interrupt_after\n")
    (tmp_path / "config").mkdir()
    (tmp_path / "config/demo.yaml").write_text("demo:\n  interrupt_after: true\n")      # Konfig-Datei des npm-Pakets
    inv = mini_inventar(prog("demo", "1.0"), prog("demo", "2.0", "npm-paket"))
    res = wn.verarbeite(FakeQuellen({"demo": [ver("3.0", ["Fixed `interrupt_after`"])]}),
                        {"bibliothek/demo": "1.0", "npm-paket/demo": "2.0"}, tmp_path, inv)
    assert res["staende"]["bibliothek/demo"] == res["staende"]["npm-paket/demo"] == "3.0"
    assert {m["kennung"] for m in res["melden"]} == {"bibliothek/demo@3.0#1", "npm-paket/demo@3.0#1"}


def test_nur_zaehlhinweise_erhoehen_warnungen_nicht(tmp_path):
    inv = mini_inventar(mit_versionen(prog("neu", "1.0"), "1.0", "1.0"))
    res = wn.verarbeite(FakeQuellen({"neu": [ver("1.0", ["Unrelated note"])]}), {}, tmp_path, inv)
    assert all(w.get("hinweis") for w in res["warnungen"])
    assert "bibliothek: Programme 1 · neu 1" in ws.feste_hinweise(res)


def test_main_echter_einstieg_nimmt_inventar(tmp_path, monkeypatch, capsys):
    inv = mini_inventar(prog("unbekannt", None, quelle=None))
    monkeypatch.setattr(pl, "sammeln", lambda root: inv)
    assert wn.main(["--json"], root=tmp_path) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["zaehler_arten"]["bibliothek"]["programme"] == 1


def test_wortgrenze_nur_backtick_und_mindestlaenge():
    """E6: nur ganze Backtick-Ausdruecke; kein Zerlegen, keine losen Woerter, mindestens fuenf Zeichen."""
    basis = wn._BasisZeilen([("scripts/a.py", 1, "SomeClass"), ("scripts/a.py", 2, "update_state"),
                             ("scripts/a.py", 3, "abc"), ("scripts/a.py", 4, "token")])
    assert not wn._bezeichner_fundstellen("Fixed SomeClass", basis)               # lose Woerter zaehlen nicht
    assert wn._bezeichner_fundstellen("Fixed `update_state`", basis)
    assert not wn._bezeichner_fundstellen("Fixed `abc`", basis)
    assert not wn._bezeichner_fundstellen("Add `mirror-token` input", basis)      # kein Zerlegen in `token`
    verworfen = []
    assert wn.bezeichner("`abc` and `update_state()` and `print` and `a b`", verworfen) == ["update_state"]
    assert verworfen == ["abc"]


def test_scoped_npm_name_merkmal_bleibt_rundlauffaehig():
    stand = {"@org/demo": "1.0", "__zeiger": "@org/demo"}
    assert json.loads(ws.erwaehnungen_entschaerfen(ws.marker_json(stand))) == stand
    marker = ws.erwaehnungen_entschaerfen(ws.faelle_merkmal("neuerungen", [{"kennung": "@org/demo@1.0#1"}]))
    assert "@org" not in marker
    raw = re.search(r"worker-faelle: neuerungen (.+) -->", marker)[1]
    assert json.loads(raw) == [["@org/demo@1.0#1", "", ""]]


def test_starter_bericht_zaehler_grenze_und_stand(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/worker_start.py").write_text("# fake script\n")
    (tmp_path / "scripts/worker_neuerungen.py").write_text("# fake script\n")
    (tmp_path / "docs/worker").mkdir(parents=True)
    (tmp_path / "docs/worker/neuerungen.md").write_text(AUFTRAG_N)
    inv = mini_inventar(mit_versionen(prog("@org/demo", "1.0", "npm-paket", None), "1.0", "1.0"))
    inv["programme"][0]["neueste_quelle"] = None  # Attrappe: keine Quelle, auch kein Versionskanal.
    res = wn.verarbeite(FakeQuellen({}), {}, tmp_path, inv)
    aussen = FakeN(tmp_path, res, antwort=("@jemand " * 10000) + "\nVORSCHLAEGE: 0")
    output = []
    # W11: Merkmale stehen nur im abgelegten Bericht (Chat-Ansicht ohne Merkmale), Ablage nur ohne `trocken`.
    assert ws.starten("neuerungen", False, root=tmp_path, main_root=tmp_path,
                      aussen=aussen, heute=HEUTE, ausgabe=output.append) == 0
    bericht = texte(aussen)[0]
    assert "worker-stand:" not in output[0]
    assert len(bericht) <= 65536
    assert "Bericht an der Zeichengrenze gekürzt" in bericht
    assert "Warnungen 2" in bericht.splitlines()[0]  # no-source + shortening, not the new-program information
    assert "npm-paket: Programme 1 · neu 1" in bericht
    assert aussen.schreib == []
    raw = re.search(r"worker-stand: neuerungen (.+) -->", bericht)[1]
    assert json.loads(raw) == res["staende"]


def _anwendung(name="blender", tools=None):
    p = prog(name, "5.2.1", art="anwendung",
             quelle={"art": "endoflife", "adresse": name, "linie": "5.2", "neueste": "5.2.4"})
    if tools is not None:
        p["tool_namen"] = tools
    return p


def test_werkzeugnamen_aus_projekt_konfiguration_gesetzt(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"allow": [
        "mcp__blender__execute_blender_code", "mcp__blender__get_scene_info",
        "mcp__fal-ai__run_model"]}}), encoding="utf-8")
    inv = mini_inventar(_anwendung("blender"), _anwendung("DaVinci Resolve"))
    pl.werkzeugnamen_zuordnen(tmp_path, inv)
    blender, resolve = inv["programme"]
    assert blender["tool_namen"] == ["execute_blender_code", "get_scene_info"]
    assert resolve["tool_namen"] == []
    assert [w["text"] for w in inv["warnungen"]] == [
        "keine MCP-Werkzeugnamen gefunden: DaVinci Resolve (Abgleich nur gegen Dokumente)"]


def test_treffer_bleibt_wenn_aenderungszeile_nur_einen_tool_namen_nennt(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "x.md").write_text("Aufruf get_scene_info im Skript\n", encoding="utf-8")
    zeile = "Changed `get_scene_info` output format"
    inv = mini_inventar(_anwendung("blender", tools=["get_scene_info"]))
    q = FakeQuellen({"blender": [ver("5.2.4", [zeile])]})
    res = wn.verarbeite(q, {}, tmp_path, inv)
    assert [t["zitat"] for t in res["melden"]] == [zeile]
    assert res["melden"][0]["fundstellen"][0].startswith("docs/x.md:1")


def test_quellenfehler_ursache_bleibt_erhalten(tmp_path):
    inv = mini_inventar(prog("a", "1.0"), prog("b", "1.0"), prog("c", "1.0"), prog("d", "1.0"))
    q = FakeQuellen({"a": wn.QuelleFehler("GitHub nicht erreichbar"),
                     "b": wn.QuelleFehler("x", "gemerkte Änderung fehlt im Änderungsprotokoll"),
                     "c": wn.QuelleFehler("x", "Antwort nicht lesbar"),
                     "d": [ver("1.0.1", [])]})
    res = wn.verarbeite(q, {}, tmp_path, inv)
    texte = {w["text"] for w in res["warnungen"]}
    assert "a: nicht erreichbar" in texte
    assert "b: gemerkte Änderung fehlt im Änderungsprotokoll" in texte
    assert "c: Antwort nicht lesbar" in texte
    assert res["staende"]["d"] == "1.0.1" and res["staende"]["b"] is None


class GhKaputt(Gh):
    def __init__(self, rate=None, fehler=None, **kw):
        super().__init__(**kw)
        self.rate, self.fehler = rate, fehler

    def gh_lesen(self, *args):
        if args[1] == "rate_limit" and self.rate is not None:
            return self.rate
        if args[1] != "rate_limit" and self.fehler is not None:
            raise self.fehler
        return super().gh_lesen(*args)


@pytest.mark.parametrize("programm,gh,erwartet", [
    (prog("p", "1.0"), GhKaputt(rate="kein json"), "GitHub-Restgrenze nicht lesbar"),
    (prog("p", "1.0"), GhKaputt(fehler=ws.WorkerFehler("netz")), "GitHub nicht erreichbar (releases x/p): netz"),
    (prog("p", "1.0"), GhKaputt(releases={"a": 1}), "Antwort nicht lesbar"),
    (prog("p", "1.0", quelle={"art": "gitlab", "adresse": "x/p"}), Gh(),
     "nicht unterstützte Quellenart"),
    (prog("p", "1.0", art="anwendung",
          quelle={"art": "endoflife", "adresse": "p", "linie": "1.0", "neueste": "1.0.1"}), Gh(),
     "keine maschinenlesbaren Änderungshinweise"),
    (prog("claude-code", "1.0", art="werkzeug-cli", quelle={"art": "github", "adresse": "x/c"}),
     type("G", (Gh,), {"gh_lesen": lambda self, *a: "kein Changelog" if "CHANGELOG" in a[1]
                       else Gh.gh_lesen(self, *a)})(), "keine Versionen in der Quelle"),
])
def test_quellenfehler_je_ursache_eigene_meldung(tmp_path, programm, gh, erwartet):
    inv = mini_inventar(programm)
    q = wn.Quellen(tmp_path, gh, inv)
    with pytest.raises(wn.QuelleFehler) as e:
        q.holen(programm["name"])
    assert e.value.ursache == erwartet


def test_protokoll_fehlende_aenderung_hat_eigene_ursache(tmp_path):
    inv = mini_inventar(prog("demo", "1.0"))
    with pytest.raises(wn.QuelleFehler) as e:
        wn.Quellen(tmp_path, Gh(), inv).protokoll("demo", "missing")
    assert e.value.ursache == "gemerkte Änderung fehlt im Änderungsprotokoll"


def test_json_mit_schluessel_zeile_laute_warnung(tmp_path):
    (tmp_path / "opencode.json").write_text(
        '{"mcp": {\n"x": {"command": ["a"]},\n"api_key": "ghp_' + "a" * 36 + '"\n}}', encoding="utf-8")
    inv = pl.inventar(tmp_path, FakeBefehle({}))
    texte = [w["text"] for w in inv["warnungen"]]
    assert "opencode.json: enthält Schlüssel-Muster, nicht ausgewertet" in texte
    assert not any("Fundweg nicht lesbar: opencode.json" in t for t in texte)


def test_werkzeugnamen_server_mit_unterstrich(tmp_path):
    (tmp_path / "AGENTS.md").write_text("`mcp__ccd_session_mgmt__list_events`", encoding="utf-8")
    inv = mini_inventar(_anwendung("ccd"))
    pl.werkzeugnamen_zuordnen(tmp_path, inv)
    assert inv["programme"][0]["tool_namen"] == ["list_events"]
    assert [m for m in pl.TOOL_NAME.findall("mcp__ccd_session_mgmt__list_events")] == [
        ("ccd_session_mgmt", "list_events")]

# W11 (#2124): test_trockener_starter_bericht_zaehler_grenze_und_stand heisst jetzt test_starter_bericht_zaehler_grenze_und_stand (trocken legt seit E2 nichts mehr ab).

# #2586 W10-Fix2: abgelöste Tests (Lauf-Deckel, Wortabgleich) sind per Commit-Zeile Test-entfernt abgemeldet.
