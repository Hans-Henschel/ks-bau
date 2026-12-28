"""W10 E1: Replay der gespeicherten Probe und Tests der echten gh-Huelle (ohne Netz)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import worker_neuerungen as wn  # noqa: E402
import test_worker_neuerungen_beispiele as beispiele  # noqa: E402
import worker_start as ws  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Messfenster stammen vom main-Stand vor dem Laufzeit-Fix aus #2124 (Repo wurde je Aufruf neu gelesen); lokal <= 5 s je Test. Marke nach zwei neuen Messfenstern pruefen und dann entfernen.",
    zustaendig="Ticket #2124 (W11)",
)



@pytest.fixture(autouse=True)
def _repo_gemerkt(repo_zeilen_gemerkt):
    """Repo-Bestand je Test per monkeypatch (Rueckbau), einmal je Sitzung gelesen (conftest.py)."""


@pytest.mark.parametrize("befehl", [["test-gh"], ["python", "fake-gh.py"]])
def test_echte_aussen_lesenaht_bis_prozessgrenze(tmp_path, monkeypatch, befehl):
    """W11-E2: Default-Quellen müssen auch ohne injizierte gh_lesen-Attrappe laufen."""
    import subprocess
    aufrufe = []

    def lauf(argv, cwd, eingabe=None, *, env=None):
        aufrufe.append((argv, cwd))
        return subprocess.CompletedProcess(argv, 0, json.dumps([[{
            "tag_name": "rust-v1.2.3", "body": "hook fix", "prerelease": False
        }]]), "")

    monkeypatch.setenv("KS_GH_BIN", json.dumps(befehl))
    monkeypatch.setattr(ws, "_lauf", lauf)
    assert wn.Quellen(tmp_path).holen("codex") == [beispiele.ver("1.2.3", ["hook fix"])]
    assert aufrufe == [([*befehl, "api", "--paginate", "--slurp",
                        "repos/openai/codex/releases?per_page=100"], tmp_path)]


def test_echte_aussen_lesefehler_bleiben_laut(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setenv("KS_GH_BIN", "test-gh")
    monkeypatch.setattr(ws, "_lauf", lambda argv, cwd, eingabe=None, *, env=None: subprocess.CompletedProcess(
        argv, 1, "", "HTTP 503"))
    with pytest.raises(wn.QuelleFehler, match="HTTP 503") as fehler:
        wn.Quellen(tmp_path).holen("codex")
    assert isinstance(fehler.value.__cause__, ws.WorkerFehler)


def test_nicht_utf8_dateien_gleich_bestand(tmp_path):
    # Auswahl einschliesslich Archiv-, Beleg-, Konfig- und Suffix-Grenzen muss identisch bleiben.
    for rel in ("scripts/kaputt.py", "tests/kaputt.txt", "AGENTS.md", "config/kaputt.json",
                ".opencode/kaputt.yaml", f"scripts/{_ort_wurzeln.ARCHIV_ORDNER}/alt.py", "scripts/node_modules/x.py",
                "scripts/__pycache__/x.py", "scripts/ignoriert.bin", "config/ignoriert.md",
                f"{_REL_BELEGE}/kaputt.txt"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\xff\xfe\x80")
    (tmp_path / "scripts/gut.py").write_text("# gueltig\n", encoding="utf-8")
    erwartet = wn._bestand_e4(tmp_path).nicht_utf8
    assert erwartet == [".opencode/kaputt.yaml", "AGENTS.md", "config/kaputt.json",
                        "scripts/kaputt.py", "tests/kaputt.txt"]
    assert callable(getattr(wn, "nicht_utf8_dateien", None)), "schnelle UTF-8-Suche fehlt"
    assert wn.nicht_utf8_dateien(tmp_path) == erwartet


def test_probe_stand():
    beispiele.test_beispiel_1_probe_stand_treffer_1_2_bleiben_fehlalarm_faellt_weg(wn)


def test_deckel_je_version():
    beispiele.test_beispiel_14_deckel_je_version(wn)
    beispiele.test_beispiel_14_naechster_lauf_beginnt_mit_der_folgenden_version(wn)


class GhFake:
    def __init__(self, antwort):
        self.antwort = antwort
        self.aufrufe = []

    def gh_lesen(self, *args):
        self.aufrufe.append(args)
        return self.antwort


def test_claude_changelog_abschnitte_und_vorab(tmp_path):
    gh = GhFake("# Changelog\n## 2.1.4-alpha.1\npreview hook\n## 2.1.3\nhook fix\n"
                "## 2.1.2\npermission change\n")
    res = wn.Quellen(tmp_path, gh).holen("claude-code")
    assert res == [beispiele.ver("2.1.4-alpha.1", ["preview hook"], True),
                   beispiele.ver("2.1.3", ["hook fix"]),
                   beispiele.ver("2.1.2", ["permission change"])]
    assert "anthropics/claude-code/contents/CHANGELOG.md" in gh.aufrufe[0][1]


@pytest.mark.parametrize("werkzeug,praefix", [("codex", "rust-v"), ("opencode", "v"),
                                           ("pi", "v"), ("agy", "")])
def test_releases_alle_seiten_und_tag_normalisierung(tmp_path, werkzeug, praefix):
    def release(v, **extra):
        return dict(tag_name=praefix + v, body="hook fix\nsettings fix", prerelease=False, **extra)
    gh = GhFake(json.dumps([[release("1.2.2", draft=True), release("1.2.1")], [release("1.2.0")]]))
    res = wn.Quellen(tmp_path, gh).holen(werkzeug)
    assert [v["version"] for v in res] == ["1.2.1", "1.2.0"]
    assert res[0]["zeilen"] == ["hook fix", "settings fix"]
    assert "--paginate" in gh.aufrufe[0] and "--slurp" in gh.aufrufe[0]
    assert wn.REPOS[werkzeug] in gh.aufrufe[0][-1]


@pytest.mark.parametrize("antwort", ["kein json", "[]", '[[]]', '[[{"tag_name":"v1.2.0"}]]'])
def test_beschaedigte_quelle_ist_laut(tmp_path, antwort):
    with pytest.raises(wn.QuelleFehler):
        wn.Quellen(tmp_path, GhFake(antwort)).holen("codex")


def test_versionendeckel_zehn_neueste_laut():
    q = beispiele.FakeQuellen({"codex": [beispiele.ver("1.0.%d" % i, []) for i in range(12, 0, -1)]})
    res = wn.verarbeite(q, {"codex": "1.0.0"}, beispiele._REPO)
    assert res["staende"]["codex"] == "1.0.12"
    assert res["uebersprungen"][0]["anzahl"] == 2
    assert {d["version"] for d in res["uebersprungen"] if "version" in d} == {
        "1.0.%d" % i for i in range(3, 13)}


def test_kein_lauf_deckel_alter_zweig():
    """W10-Fix2 E7: auch der alte Zweig ohne Inventar kennt keinen Lauf-Deckel mehr."""
    q = beispiele.FakeQuellen({"codex": [beispiele.ver("1.0.2", [beispiele.hook_zeile(i) for i in range(30)]),
                                          beispiele.ver("1.0.1", [beispiele.hook_zeile(i) for i in range(29)])],
                              "pi": [beispiele.ver("1.0.1", [beispiele.hook_zeile(i) for i in range(10)])],
                              "agy": [beispiele.ver("1.0.1", [beispiele.hook_zeile(1)])]})
    res = wn.verarbeite(q, None, beispiele._REPO)
    assert len(res["melden"]) == 30 + 29 + 10 + 1
    assert res["staende"]["pi"] == "1.0.1" and res["staende"]["agy"] == "1.0.1"
    assert res["ueber_deckel"] == []
    assert res["eingeschraenkt"] == []


def test_suchbegriffe_read_normalisiert_und_teilstring():
    assert ".env" in wn.suchbegriffe("deny `Read(./.env)`", ["deny"])
    assert wn.suchbegriffe("untrusted", ["trust"]) == ["trust"]
    assert wn.fundstellen("untrusted", ["trust"], [("AGENTS.md", 1, "TRUSTED")])


def test_fundstellen_generator_wie_liste():
    zeilen = [("f", 1, "x"), ("f", 3, "TRUST a"), ("f", 4, "y"), ("f", 5, "TRUST b")]
    erwartet = wn.fundstellen("trust", ["trust"], list(zeilen))
    assert erwartet and len(erwartet) == 2
    assert wn.fundstellen("trust", ["trust"], (z for z in zeilen)) == erwartet
    assert wn.fundstellen("trust", ["trust"], iter(zeilen)) == erwartet


def test_laengen_und_binaerdateien(tmp_path):
    hooks = tmp_path / "scripts" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "__pycache__").mkdir()
    (hooks / "__pycache__" / "x.pyc").write_bytes(b"\xff\x00")
    for i in range(7):
        (hooks / ("a%d.py" % i)).write_text("hook " + "x" * 400, encoding="utf-8")
    q = beispiele.FakeQuellen({"pi": [beispiele.ver("1.0.1", ["HOOK " + "x" * 500])]})
    res = wn.verarbeite(q, None, tmp_path)
    t = res["melden"][0]
    assert len(t["zitat"]) == 300 and t["zitat"].endswith("…")
    assert len(t["fundstellen"]) == 5
    assert all(len(f.split(": ", 1)[1]) == 200 for f in t["fundstellen"])


@pytest.mark.parametrize("mit_altbelegen", [False, True])
@pytest.mark.parametrize("mit_inventar", [False, True])
def test_nicht_utf8_im_echten_bericht(tmp_path, capsys, mit_inventar, mit_altbelegen):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    # Im Inventarweg zaehlt nur ein Gebrauch (Import + Name), im alten Zweig ohne Inventar das Stichwort.
    gut = "import demo\ndemo.interrupt_after\n" if mit_inventar else "# hook gültig\n"
    (scripts / "gut.py").write_text(gut, encoding="utf-8")
    belege = tmp_path / _REL_BELEGE
    belege.mkdir(parents=True)
    (belege / "gut.txt").write_text("gültiger Beleg\n", encoding="utf-8")
    erwartet = []
    if mit_altbelegen:
        # Die Python-Datei wird im Inventarweg von beiden Lesern gesehen.
        (scripts / "alt.py").write_bytes(b"abc \x97 def\n")
        (belege / "alt.txt").write_bytes(b"abc \x97 def\n")
        erwartet = ["scripts/alt.py"]          # <Belege>/ ist kein Bestand (E9): der Alt-Beleg zaehlt nie
    inv = {"programme": [{"name": "demo", "art": "bibliothek", "version": "1.0.0",
                           "quelle": {"art": "github", "adresse": "x/demo"},
                           "installiert": "1.0.0", "installiert_art": "exakt",
                           "installiert_quelle": "pip list", "installiert_fehler": None,
                           "neueste": "1.0.1", "neueste_quelle": "pip outdated", "neueste_fehler": None}],
           "warnungen": []} if mit_inventar else None
    quellen = beispiele.FakeQuellen({"demo": [beispiele.ver("1.0.1", ["Fixed `interrupt_after`"])]} if mit_inventar
                                    else {"codex": [beispiele.ver("1.0.1", ["hook gültig"])]})
    assert wn.main(["--json"], quellen=quellen, root=tmp_path, inventar=inv) == 0
    ausgabe = capsys.readouterr()
    assert not ausgabe.err
    res = json.loads(ausgabe.out)
    assert res["zaehler"]["nicht_utf8"] == len(erwartet)
    hinweise = [w for w in res["warnungen"] if "nicht als UTF-8 lesbar" in w["text"]]
    assert hinweise == ([{"text": "%d Dateien nicht als UTF-8 lesbar, übersprungen: %s" %
                         (len(erwartet), ", ".join(erwartet)), "hinweis": True}] if erwartet else [])
    assert res["melden"][0]["fundstellen"] == (["scripts/gut.py:2: demo.interrupt_after"] if mit_inventar
                                                 else ["scripts/gut.py:1: # hook gültig"])
    bestand = wn._bestand_e4(tmp_path) if mit_inventar else wn.repo_zeilen(tmp_path)
    assert bestand.nicht_utf8 == erwartet
    assert (("scripts/gut.py", 2, "demo.interrupt_after") if mit_inventar
            else ("scripts/gut.py", 1, "# hook gültig")) in bestand
    if mit_inventar:
        assert (f"{_REL_BELEGE}/gut.txt", 1, "gültiger Beleg") not in bestand
        assert [e["quelle"] for e in res["eingeschraenkt"]] == (["Bestand"] if erwartet else [])
    if mit_altbelegen:
        assert (scripts / "alt.py").read_bytes() == b"abc \x97 def\n"
        assert (belege / "alt.txt").read_bytes() == b"abc \x97 def\n"


def test_inventar_einzelner_altbeleg(tmp_path):
    """E9 / Beispiel 20: ein nicht lesbarer Alt-Beleg unter <Belege>/ ist kein Bestand und bleibt unveraendert."""
    belege = tmp_path / _REL_BELEGE
    belege.mkdir(parents=True)
    (belege / "alt.txt").write_bytes(b"abc \x97 def\n")
    (belege / "gut.txt").write_text("gültiger Beleg\n", encoding="utf-8")
    inv = {"programme": [{"name": "codex", "art": "werkzeug-cli", "version": "1.0.0",
                           "quelle": {"art": "github", "adresse": "openai/codex"},
                           "installiert": "1.0.0", "installiert_art": "exakt",
                           "installiert_quelle": "codex --version", "installiert_fehler": None,
                           "neueste": "1.0.0", "neueste_quelle": "npm outdated", "neueste_fehler": None}],
           "warnungen": []}
    res = wn._verarbeite_inventar(beispiele.FakeQuellen({"codex": []}), None, tmp_path, inv)
    assert res["zaehler"]["nicht_utf8"] == 0
    assert [w for w in res["warnungen"] if "nicht als UTF-8 lesbar" in w["text"]] == []
    assert res["eingeschraenkt"] == []
    assert (f"{_REL_BELEGE}/gut.txt", 1, "gültiger Beleg") not in wn._bestand_e4(tmp_path)
    assert (belege / "alt.txt").read_bytes() == b"abc \x97 def\n"


@pytest.mark.parametrize("stand", ["null", "[]", '{"codex": 1}', '{"codex": "kaputt"}'])
def test_unlesbarer_stand_cli(stand, capsys):
    assert wn.main(["--json", "--stand", stand], quellen=beispiele.FakeQuellen({})) != 0
    cap = capsys.readouterr()
    assert cap.err and not cap.out

# #2586 W10-Fix2: abgelöste Tests (Lauf-Deckel, Wortabgleich) sind per Commit-Zeile Test-entfernt abgemeldet.


def test_ort_archiv_name_aus_wurzeln(tmp_path, monkeypatch):
    """Faengt: der Bestand erkennt das Archiv an einem eigenen Literal statt an `wurzeln.ARCHIV_ORDNER`."""
    monkeypatch.setattr(wn.wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    for rel in ("scripts/_probe_archiv/alt.py", "scripts/neu.py"):
        ziel = tmp_path / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("x = 1", encoding="utf-8")
    assert {zeile[0] for zeile in wn._bestand_e4(tmp_path)} == {"scripts/neu.py"}
