# -*- coding: utf-8 -*-
"""W10-Fix2 (Ticket #2586): ausfuehrbare Abnahme-Beispiele 1-85 (Plan-Nummern).

Plan: `<Archiv>/vorhaben/BAUPLAN_T2586_W10-FIX2.md`, Abschnitt
"Beispiele zur Abnahme". Nur Attrappen: kein Netz, kein echtes `gh`, kein Modell. Ein "Treffer" ist ein
Eintrag in `melden`. Die Beispiele 86 und 87 sind der echte Lauf (Abnahme-Beweis des Plans), kein Test.
"""
import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import programm_liste as pl  # noqa: E402
import worker_neuerungen as wn  # noqa: E402
import worker_start as ws  # noqa: E402
from test_worker_programm_liste_beispiele import (  # noqa: E402
    FakeQuellen, FakeRegister, GrenzeQuellen, mini_inventar, mit_versionen, prog, ver, warn_text)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_BELEGE = _ort_wurzeln.REL_BELEGE

HAKEN = "Fixed `interrupt_after` option"


def _schreibe(root, dateien):
    for rel, inhalt in dateien.items():
        pfad = Path(root) / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(inhalt, bytes):
            pfad.write_bytes(inhalt)
        else:
            pfad.write_text(inhalt, encoding="utf-8")
    return Path(root)


def _lauf(root, programm, zeilen, stand="1.0.0", versionen=None, neueste=None):
    """Gebrauchs-/Tag-Test mit lesbarer Installation; GitHub liest die neueste.

    Die synthetische Installation entspricht der bisherigen Untergrenze `stand`;
    das Rohfeld `version` wird dazu konsistent gesetzt (wie im echten Inventar).
    Ohne stabile Tags liefert der Test die unabhaengige Kanal-neueste explizit.
    """
    name = programm["name"]
    versionen = versionen if versionen is not None else [ver("2.0.0", zeilen)]
    programm = mit_versionen(dict(programm, version=stand), stand, neueste)
    return wn.verarbeite(FakeQuellen({name: versionen}), {name: stand}, root, inventar=mini_inventar(programm))


def _fundstellen(res):
    return [f for m in res["melden"] for f in m["fundstellen"]]


class GhFake:
    """gh-Attrappe fuer die echte Quellen-Klasse: Releases je Repo und Seitengroesse, Fehler je Aufruf."""

    def __init__(self, releases=None, fehler=None, remaining=5000, fehler_seite=None):
        self.releases = releases or {}        # repo -> Liste von Release-Dicts
        self.fehler = fehler or {}            # (repo, per_page) -> Fehlertext
        self.fehler_seite = fehler_seite or {}  # (repo, per_page, seite) -> Fehlertext
        self.remaining = remaining
        self.calls = []

    def gh_lesen(self, *args):
        self.calls.append(args)
        endpoint = args[1]
        if endpoint == "rate_limit":
            return json.dumps({"resources": {"core": {"remaining": self.remaining}}})
        if endpoint.endswith("/releases/latest"):
            # Attrappe ergänzt: getrennte Versionsquelle vor Textseiten (Runde 6.1).
            repo = endpoint.removeprefix("repos/").removesuffix("/releases/latest")
            if (repo, 100) in self.fehler:
                raise ws.WorkerFehler(self.fehler[(repo, 100)])
            rows = self.releases.get(repo, [])
            if not rows:
                raise ws.WorkerFehler("gh: Not Found (HTTP 404)")
            return json.dumps(rows[0])
        import re
        m = re.fullmatch(r"repos/([^/]+/[^/]+)/releases\?per_page=(\d+)&page=(\d+)", endpoint)
        if not m:
            raise AssertionError(args)
        repo, je_seite, seite = m[1], int(m[2]), int(m[3])
        if (repo, je_seite) in self.fehler:
            raise ws.WorkerFehler("gh api %s fehlgeschlagen: %s" % (endpoint[:20], self.fehler[(repo, je_seite)]))
        if (repo, je_seite, seite) in self.fehler_seite:
            raise ws.WorkerFehler("gh api %s fehlgeschlagen: %s" % (endpoint[:20], self.fehler_seite[(repo, je_seite, seite)]))
        rows = self.releases.get(repo, [])
        return json.dumps(rows[(seite - 1) * je_seite:seite * je_seite])


def release(tag, body="", vorab=False):
    return {"tag_name": tag, "prerelease": vorab, "draft": False, "body": body}


# --------------------------------------------------------------------------- #
# Punkt 6 - Falsch-Treffer
# --------------------------------------------------------------------------- #
WORKFLOW_OHNE = ("jobs:\n  b:\n    steps:\n      - uses: actions/setup-python@v5\n"
                 "        with:\n          python-version: \"3.12\"\n")
WORKFLOW_MIT = WORKFLOW_OHNE + "          mirror-token: abc\n"
ACTION_ZEILE = "Add `mirror` and `mirror-token` inputs"


def test_beispiel_1_kebab_name_wird_nicht_zerlegt(tmp_path):
    root = _schreibe(tmp_path, {".github/workflows/ci.yml": WORKFLOW_OHNE,
                                "scripts/andere.py": "token = 1  # das Wort token steht hier\n"})
    res = _lauf(root, prog("actions/setup-python", "5.0.0", "action"), [ACTION_ZEILE])
    assert res["melden"] == []


def test_beispiel_2_action_eingabe_ist_ein_treffer(tmp_path):
    root = _schreibe(tmp_path, {".github/workflows/ci.yml": WORKFLOW_MIT})
    res = _lauf(root, prog("actions/setup-python", "5.0.0", "action"), [ACTION_ZEILE])
    assert len(res["melden"]) == 1
    assert res["melden"][0]["fundstellen"] == [".github/workflows/ci.yml:7: mirror-token: abc"]


def test_beispiel_2_gleichnamiger_schluessel_anderer_schritt_zaehlt_nicht(tmp_path):
    workflow = ("jobs:\n  b:\n    steps:\n      - uses: actions/setup-python@v5\n        with:\n"
                "          python-version: \"3.12\"\n      - uses: andere/action@v1\n        with:\n"
                "          mirror-token: abc\n")
    root = _schreibe(tmp_path, {".github/workflows/ci.yml": workflow})
    assert _lauf(root, prog("actions/setup-python", "5.0.0", "action"), [ACTION_ZEILE])["melden"] == []


def test_beispiel_3_bibliothek_ohne_import_ist_kein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/y.py": "Timezone = 1\nprint(Timezone)\n"})
    res = _lauf(root, prog("annotated-types", "0.7.0"), ["Allow `Timezone` objects"])
    assert res["melden"] == []


ANYIO_ZEILE = "Fixed `to_thread.run_sync`"
ANYIO_X = "import anyio\n\n\nasync def f(g):\n    await anyio.to_thread.run_sync(g)\n"


def test_beispiel_4_bibliothek_mit_import_ist_ein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": ANYIO_X})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert len(res["melden"]) == 1
    assert res["melden"][0]["fundstellen"] == ["scripts/x.py:5: await anyio.to_thread.run_sync(g)"]


def test_beispiel_5_nur_kommentar_oder_text_ist_kein_treffer(tmp_path):
    inhalt = 'import anyio\n# to_thread.run_sync steht nur hier im Kommentar\nS = "anyio.to_thread.run_sync"\n'
    root = _schreibe(tmp_path, {"scripts/x.py": inhalt})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []


@pytest.mark.parametrize("ort", [f"regeln/{_ARCHIV}/x.py", f"scripts/{_ARCHIV}/x.py", f"docs/{_ARCHIV}/tief/x.py"])
def test_beispiel_6_archiv_ist_kein_bestand(tmp_path, ort):
    root = _schreibe(tmp_path, {ort: ANYIO_X})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []


def test_beispiel_7_paketname_ungleich_importname(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_dist_module", lambda: {"beautifulsoup4": {"bs4"}})
    code = ("from bs4 import BeautifulSoup\n\n\ndef lies(html):\n    soup = BeautifulSoup(html, 'html.parser')\n"
            "    return soup.find_all('a')\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("beautifulsoup4", "4.12.0"), ["Fix `find_all`"])
    assert len(res["melden"]) == 1
    assert res["melden"][0]["fundstellen"][0].startswith("scripts/x.py:6:")


RUN_SYNC = "Fixed `run_sync`"


def test_beispiel_8_gleichnamige_lokale_funktion_ist_kein_treffer(tmp_path):
    code = "import anyio\n\n\ndef run_sync(f):\n    return f()\n\n\nrun_sync(print)\n"
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert _lauf(root, prog("anyio", "4.0.0"), [RUN_SYNC])["melden"] == []


@pytest.mark.parametrize("code", [
    "from anyio.to_thread import run_sync\n\n\nasync def f(g):\n    return await run_sync(g)\n",
    "import anyio as a\n\n\nasync def f(g):\n    return await a.to_thread.run_sync(g)\n",
])
def test_beispiel_8_gegenprobe_gebundener_name_ist_ein_treffer(tmp_path, code):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [RUN_SYNC])
    assert len(res["melden"]) == 1


def test_beispiel_15_stichwort_argument_allein_ist_kein_treffer(tmp_path):
    code = 'import pytest\n\n\n@pytest.fixture(scope="module")\ndef f():\n    return 1\n'
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("pytest", "8.0.0"), ["`Metafunc.parametrize` accepts `scope`"])
    assert res["melden"] == []


@pytest.mark.parametrize("neuerung, code, treffer", [
    ("`scipy.stats` improvements", "from scipy import stats\nprint(stats)\nstats.norm.pdf(1)\n", 0),
    ("Fixed `scipy.stats.norm`", "from scipy.stats import norm\nnorm.pdf(1)\n", 1),
])
def test_beispiel_16_reiner_modulpfad_und_mitglied(tmp_path, monkeypatch, neuerung, code, treffer):
    # Dateiliste des Pakets als Attrappe: `scipy.stats` ist ein Unterpaket, `norm` ein Mitglied darin.
    monkeypatch.setitem(wn._MODULPFADE, "scipy", frozenset({"scipy", "scipy.stats"}))
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert len(_lauf(root, prog("scipy", "1.16.0"), [neuerung])["melden"]) == treffer


def test_modulpfade_aus_der_dateiliste_des_installierten_pakets():
    pytest.importorskip("scipy")
    pfade = wn.modulpfade("scipy")
    assert "scipy.stats" in pfade and "scipy.stats.norm" not in pfade
    assert wn.modulpfade("gibt-es-nicht-xyz") == frozenset()


def test_beispiel_9_bindung_aus_aufruf_ergebnis(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_dist_module", lambda: {"beautifulsoup4": {"bs4"}})
    kopf = "from bs4 import BeautifulSoup\n\nsoup = BeautifulSoup('<a/>')\n"
    zeile = ["Fix `find_all` ..."]
    root = _schreibe(tmp_path, {"scripts/x.py": kopf + "soup.find_all('a')\n"})
    res = _lauf(root, prog("beautifulsoup4", "4.12.0"), zeile)
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:4: soup.find_all('a')"]]
    root = _schreibe(tmp_path / "b", {"scripts/x.py": kopf + "print(soup)\n"})        # nackt: nie ein Treffer
    assert _lauf(root, prog("beautifulsoup4", "4.12.0"), zeile)["melden"] == []
    root = _schreibe(tmp_path / "c", {"scripts/x.py": kopf + "soup = anderes()\nsoup.find_all('a')\n"})
    assert _lauf(root, prog("beautifulsoup4", "4.12.0"), zeile)["melden"] == []        # umgebunden
    root = _schreibe(tmp_path / "d", {"scripts/x.py": kopf + "soup.find_all('a')\n"})
    res = _lauf(root, prog("beautifulsoup4", "4.12.0"), ["Changed `BeautifulSoup` class"])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:3: soup = BeautifulSoup('<a/>')"]]


def test_bindung_ableitung_tiefe_ist_benannt_und_gemessen(tmp_path):
    ketten = "import lib\na0 = lib.erst\n" + "".join("a%d = a%d\n" % (i, i - 1) for i in range(1, 7)) + "a6.zuletzt\n"
    root = _schreibe(tmp_path, {"scripts/x.py": ketten})
    res = _lauf(root, prog("lib", "1.0.0"), ["Fixed `zuletzt`"])
    assert wn.BINDUNG_ABLEITUNG_TIEFE == 4 and res["melden"] == []
    assert res["zaehler"]["bindung_tiefe_erreicht"] > 0


# --------------------------------------------------------------------------- #
# E6b - Werkzeug-CLI, Programme und Abbilder: unterscheidbare Bezeichner in Konfig-/Aufruf-Dateien
# --------------------------------------------------------------------------- #
CLI = prog("claude-code", "2.1.0", "werkzeug-cli")


def test_beispiel_10_prosa_stichwort_ist_kein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "# Statuszeile\nstatus = 1\n"})
    assert _lauf(root, CLI, ["Fixed /status showing wrong values"])["melden"] == []


def test_beispiel_11_einzelwort_in_backticks_ist_kein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/y.py": "config = 1\n", ".claude/settings.json": '{"config": 1}\n'})
    res = _lauf(root, CLI, ["Fixed `config` handling"])
    assert res["melden"] == [] and res["zaehler"]["nicht_unterscheidbar_verworfen"] == 1


def test_beispiel_12_prosa_datei_ist_kein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"AGENTS.md": "# KS\n`PreToolUse` Hook\n", "regeln/x.md": "PreToolUse\n"})
    assert _lauf(root, CLI, ["Added `PreToolUse` hook input"])["melden"] == []


def test_beispiel_13_konfig_schluessel_ist_ein_treffer(tmp_path):
    settings = '{\n  "hooks": {\n    "PreToolUse": [\n      {}\n    ]\n  }\n}\n'
    root = _schreibe(tmp_path, {".claude/settings.json": settings, "scripts/y.py": "PreToolUse = 1\n"})
    res = _lauf(root, CLI, ["Added `PreToolUse` hook input"])
    assert [m["fundstellen"] for m in res["melden"]] == [['.claude/settings.json:3: "PreToolUse": [']]


def test_beispiel_13_zweite_probe_nur_ganzer_bezeichner(tmp_path):
    opencode = prog("opencode", "1.0.0", "werkzeug-cli")
    root = _schreibe(tmp_path, {"opencode.json": '{\n  "permission": {"edit": "ask"}\n}\n'})
    assert _lauf(root, opencode, ["`permission.edit` added"], stand="0.9.0")["melden"] == []
    root = _schreibe(tmp_path / "b", {"opencode.json": '{\n  "permission.edit": "ask"\n}\n'})
    res = _lauf(root, opencode, ["`permission.edit` added"], stand="0.9.0")
    assert [m["fundstellen"] for m in res["melden"]] == [['opencode.json:2: "permission.edit": "ask"']]


def test_beispiel_14_generisches_einzelwort_ist_kein_treffer_schluessel_schon(tmp_path):
    otel = prog("otelcol-contrib", "0.158.0", "programm")
    yaml = "# otelcol-contrib (Collector)\nexporters:\n  otlp:\n    sending_queue:\n      enabled: true\n"
    root = _schreibe(tmp_path, {"tests/t.py": "endpoint = 1\n", "config/otel_collector.yaml": yaml})
    assert _lauf(root, otel, ["Fixed `endpoint` validation"], stand="0.1.0")["melden"] == []
    res = _lauf(root, otel, ["`sending_queue` default changed"], stand="0.1.0")
    assert [m["fundstellen"] for m in res["melden"]] == [["config/otel_collector.yaml:4: sending_queue:"]]


def test_aufruf_datei_zaehlt_bezeichner_nur_als_zeichenketten_argument(tmp_path):
    code = ('"""Doku nennt `--output-format` nur im Text."""\nimport subprocess\n\n'
            'subprocess.run(["claude", "-p", "--output-format", "json"])\n# --output-format im Kommentar\n')
    ohne = 'import subprocess\n\nsubprocess.run(["git", "status", "--output-format"])\n'
    root = _schreibe(tmp_path, {"scripts/ruft.py": code, "scripts/andere.py": ohne})
    res = _lauf(root, CLI, ["Added `--output-format` flag"])
    assert [m["fundstellen"] for m in res["melden"]] == [['scripts/ruft.py:4: subprocess.run(["claude", "-p", "--output-format", "json"])']]


def test_aufruf_skript_zaehlt_bezeichner_als_ganzes_wort_ausserhalb_von_kommentaren(tmp_path):
    sh = "# claude --output-format\nclaude -p --output-format json\n"
    root = _schreibe(tmp_path, {"scripts/lauf.sh": sh, "scripts/anders.sh": "echo --output-format\n"})
    res = _lauf(root, CLI, ["Added `--output-format` flag"])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/lauf.sh:2: claude -p --output-format json"]]


def test_unterscheidbar_formregel():
    for gut in ("--model", "mirror-token", "sending_queue", "permission.edit", "PreToolUse", "FileLock", "a/b-c"):
        assert wn.unterscheidbar(gut), gut
    for schlecht in ("config", "status", "thread", "endpoint", "summary", "scope", "otelcol", "12345", "Timezone"):
        assert not wn.unterscheidbar(schlecht), schlecht


def test_nicht_parsebare_python_datei_steht_in_eingeschraenkt(tmp_path):
    root = _schreibe(tmp_path, {"scripts/kaputt.py": "def (:\n", "scripts/x.py": ANYIO_X})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert len(res["melden"]) == 1
    assert [e["quelle"] for e in res["eingeschraenkt"]] == ["Bestand"]
    assert "scripts/kaputt.py" in res["eingeschraenkt"][0]["auswirkung"]


# --------------------------------------------------------------------------- #
# Punkt 7 - Lauf-Deckel
# --------------------------------------------------------------------------- #
def test_beispiel_17_alle_programme_abgefragt(tmp_path):
    namen = ["p%03d" % i for i in range(1, 101)]
    code = "".join("import %s\n%s.interrupt_after\n" % (n, n) for n in namen)
    root = _schreibe(tmp_path, {"scripts/viele.py": code})
    inv = mini_inventar(*[mit_versionen(prog(n, "1.0.0"), "1.0.0", "1.0.1") for n in namen])
    q = FakeQuellen({n: [ver("1.0.1", [HAKEN])] for n in namen})
    res = wn.verarbeite(q, {n: "1.0.0" for n in namen}, root, inventar=inv)
    assert len(res["melden"]) == 100
    assert q.gefragt == namen
    assert all(z["nicht_abgefragt"] == 0 for z in res["zaehler_arten"].values())
    assert not any("Lauf-Deckel" in w["text"] for w in res["warnungen"])
    assert res["staende"]["__zeiger"] == namen[-1]
    assert res["eingeschraenkt"] == []


def test_beispiel_19_github_grenze_nach_dem_ersten_abruf(tmp_path):
    namen = ["p1", "p2", "p3", "p4"]
    root = _schreibe(tmp_path, {"scripts/x.py": "import p1\n"})
    inv = mini_inventar(*[prog(n, "1.0.0") for n in namen])
    q = GrenzeQuellen(wn, 1, {n: [ver("1.0.1", [HAKEN])] for n in namen})
    res = wn.verarbeite(q, {n: "1.0.0" for n in namen}, root, inventar=inv)
    grenze = [e for e in res["eingeschraenkt"] if e["quelle"] == "GitHub"]
    assert len(grenze) == 1
    assert "p2, p3, p4" in grenze[0]["auswirkung"] and "p1" not in grenze[0]["auswirkung"]
    # Runde 6.2 löst die BAUCH-Grenze 1000 durch GitHubs 5000/Stunde ab.
    assert "5000" in grenze[0]["grund"] and "200" in grenze[0]["grund"]
    assert res["staende"]["__zeiger"] == "p1"                                  # vor dem ersten nicht abgefragten
    assert res["zaehler_arten"]["bibliothek"]["nicht_abgefragt"] == 3


def test_beispiel_18_restgrenze_150_bei_beginn_ist_fehler(tmp_path):
    inv = mini_inventar(prog("p1", "1.0.0"), prog("p2", "1.0.0"))
    gh = GhFake(remaining=150)
    with pytest.raises(wn.QuelleFehler, match=r"kein Programm abgefragt \(Grenze\)"):
        wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"p1": "1.0.0", "p2": "1.0.0"}, tmp_path, inv)
    assert gh.calls == [("api", "rate_limit")]


def test_beispiel_18_main_gibt_nur_fehler_aus_kein_json(tmp_path, capsys):
    inv = mini_inventar(prog("p1", "1.0.0"))
    gh = GhFake(remaining=150)
    assert wn.main(["--json"], quellen=wn.Quellen(tmp_path, gh, inv), root=tmp_path, inventar=inv) == 1
    ausgabe = capsys.readouterr()
    assert ausgabe.out == "" and "FEHLER: kein Programm abgefragt (Grenze)" in ausgabe.err


def test_beispiel_20_deckel_je_version_bleibt(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN] * 45)
    assert len(res["melden"]) == 30
    assert res["ueber_deckel"] == [{"werkzeug": "lib", "version": "2.0.0", "anzahl": 15}]


def test_beispiel_21_abruf_zaehler(tmp_path):
    # Attrappe: Kanal-neueste ist bereits im Inventar gelesen; Gegenstand bleibt der Text-Abrufzähler.
    inv = mini_inventar(*[mit_versionen(prog(n, "1.0.0"), "1.0.0", "1.0.1") for n in ("p1", "p2")])
    gh = GhFake({"x/p1": [release("v1.0.1")], "x/p2": [release("v1.0.1")]})
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"p1": "1.0.0", "p2": "1.0.0"}, tmp_path, inv)
    assert len(gh.calls) == 3                       # 1 Probe (rate_limit) + 2 Abrufe
    assert gh.calls[0] == ("api", "rate_limit")
    assert res["zaehler"]["github_abrufe"] == 2     # die Probe zaehlt nicht mit


def test_abruf_zaehler_fehlt_bei_quelle_ohne_zaehler(tmp_path):
    res = _lauf(tmp_path, prog("lib", "1.0.0"), [HAKEN])
    assert "github_abrufe" not in res["zaehler"]


# --------------------------------------------------------------------------- #
# Punkt 8 - Versionen und Repo
# --------------------------------------------------------------------------- #
def _pypi(urls):
    return {"info": {"name": "x", "version": "1.0.0", "project_urls": urls}}


def test_beispiel_22_attrs_sponsor_seite_vor_repo(tmp_path):
    urls = {"Funding": "https://github.com/sponsors/hynek", "GitHub": "https://github.com/python-attrs/attrs"}
    inv = pl.quellen_aufloesen(mini_inventar(prog("attrs", "25.0.0", quelle=None)),
                               FakeRegister(pypi={"attrs": _pypi(urls)}))
    assert inv["programme"][0]["quelle"] == {"art": "github", "adresse": "python-attrs/attrs"}


@pytest.mark.parametrize("urls, erwartet", [
    ({"Homepage": "https://github.com/o/home", "Source": "https://github.com/o/quelle"}, "o/quelle"),
    ({"Documentation": "https://github.com/o/doku", "Homepage": "https://github.com/o/home"}, "o/home"),
    ({"Chat": "https://github.com/o/chat", "Tidelift": "https://github.com/o/t"}, None),
    ({"Sponsor": "https://github.com/sponsors/x", "Web": "https://github.com/orgs/x"}, None),
])
def test_repo_aus_adressen_rang_und_sperre(urls, erwartet):
    assert pl.repo_aus_adressen(list(urls.items())) == erwartet


def test_beispiel_23_nur_sponsor_seite_ist_ohne_quelle(tmp_path):
    urls = {"Funding": "https://github.com/sponsors/x"}
    inv = pl.quellen_aufloesen(mini_inventar(prog("sp", "1.0.0", quelle=None)),
                               FakeRegister(pypi={"sp": _pypi(urls)}))
    assert inv["programme"][0]["quelle"] is None
    assert "ohne Quelle: sp" in warn_text(inv)
    q = FakeQuellen({})
    res = wn.verarbeite(q, {"sp": "1.0.0"}, tmp_path, inventar=inv)
    assert q.gefragt == [] and res["melden"] == []


def test_beispiel_24_node20_ist_lesbar(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "3.0.0"), [], stand="3.0.0", versionen=[ver("v3.1.0-node20", [HAKEN])])
    assert res["staende"]["lib"] == "3.0.0" and len(res["melden"]) == 1  # W10b E2.4: installiert
    assert "keine lesbare Version" not in warn_text(res)
    assert res["eingeschraenkt"] == []


def test_beispiel_24_node20_ueber_die_echte_quellen_klasse(tmp_path):
    inv = mini_inventar(prog("lib", "3.0.0"))
    gh = GhFake({"x/lib": [release("v3.1.0-node20", HAKEN)]})
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"lib": "3.0.0"}, tmp_path, inv)
    assert res["staende"]["lib"] == "3.1.0"
    assert "keine lesbare Version" not in warn_text(res)


def test_beispiel_25_doppelte_version(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "3.0.0"), [], stand="3.0.0",
                versionen=[ver("v3.1.0-node20", [HAKEN]), ver("v3.1.0", [HAKEN])])
    assert res["staende"]["lib"] == "3.0.0"  # W10b E2.4: Merkpunkt ist installiert, nicht letzter Tag
    assert len(res["melden"]) == 1                  # die Version zaehlt einmal (Tag ohne Anhang)
    assert {"werkzeug": "lib", "anzahl": 1, "grund": "gleiche Version mehrfach"} in res["uebersprungen"]
    assert "gleiche Version mehrfach" in ws.feste_hinweise(res)     # Starter liest die Form ohne Fehler


def test_beispiel_26_meilenstein_ist_vorab(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import redis\nredis.interrupt_after\n"})
    res = _lauf(root, prog("redis", "7.0.0", "bibliothek"), [], stand="7.0.0",
                versionen=[ver("8.0-m01", [HAKEN]), ver("7.4.0", [HAKEN])])
    assert {m["version"] for m in res["melden"]} == {"7.4.0"}
    assert "8.0" not in json.dumps(res["staende"]) and "keine lesbare Version" not in warn_text(res)
    assert res["eingeschraenkt"] == []


def test_beispiel_27_paket_praefix_und_fremdpaket(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import fal_client\nfal_client.interrupt_after\n"})
    res = _lauf(root, prog("fal-client", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("fal_client_v1.0.3", [HAKEN]), ver("fal_v1.84.1", [HAKEN]),
                           ver("isolate_proto_v0.34.5", [HAKEN])])
    assert res["staende"]["fal-client"] == "1.0.0" and len(res["melden"]) == 1  # W10b E2.4
    assert "keine lesbare Version" not in warn_text(res)
    eintrag = next(u for u in res["uebersprungen"] if u["werkzeug"] == "fal-client")
    assert eintrag["anzahl"] == 2 and "Tags anderer Teilpakete" in eintrag["grund"]


@pytest.mark.parametrize("tag, name, erwartet", [
    ("v1.2.3", "x", ("direkt", "1.2.3", False)),
    ("rust-v0.5.0", "x", ("direkt", "0.5.0", False)),
    ("v3.1.0-node20", "x", ("laufzeit", "3.1.0", False)),
    ("1.2.3-cli", "@openhands/agent-canvas", ("laufzeit", "1.2.3", False)),
    ("v8.15.1-test3", "gitleaks", ("test", "8.15.1", True)),
    ("8.0-m01", "redis", ("meilenstein", "8.0a1", True)),
    ("fal_client_v1.0.3", "fal-client", ("praefix", "1.0.3", False)),
    ("networkx-3.7", "networkx", ("praefix", "3.7", False)),
    ("release_2026.6", "x", ("praefix", "2026.6", False)),
    ("rel_2_1_9", "x", ("praefix", "2.1.9", False)),
    ("langchain-core==1.2.3", "langchain-core", ("praefix", "1.2.3", False)),
    ("codex-rs-HEX-1-rust-v0.2.0-alpha.2", "codex", ("rust", "0.2.0-alpha.2", True)),
    ("v4.51.3-Qwen2.5-Omni-preview", "transformers", ("preview", "4.51.3", True)),
    ("v4.50.3-DeepSeek-3", "transformers", ("unlesbar", None, False)),
    ("google-shopping-merchant-reports-v2.0.0", "google-auth", ("fremd", None, False)),
    ("google-auth-httplib2-v0.4.4", "google-auth", ("fremd", None, False)),
    ("fal_v1.84.1", "fal-client", ("fremd", None, False)),
    ("cli-latest", "x", ("unlesbar", None, False)),
    ("pypi-untagged-releases", "x", ("unlesbar", None, False)),
    ("v.5.2.0", "x", ("unlesbar", None, False)),
    ("banane", "kaputt", ("unlesbar", None, False)),
])
def test_version_lesen_regeln(tag, name, erwartet):
    assert wn.version_lesen(tag.replace("HEX", "a" * 40), name) == erwartet


def test_version_lesen_build_nummer_nur_auf_wunsch():
    assert wn.version_lesen("b311", "pywin32") == ("unlesbar", None, False)
    assert wn.version_lesen("b311", "pywin32", True) == ("build", "311", False)


def test_beispiel_28_build_nummer(tmp_path, monkeypatch):
    monkeypatch.setitem(wn._DATEIMODULE, "pywin32", frozenset())      # Attrappe: Dateiliste nicht pruefbar
    root = _schreibe(tmp_path, {"scripts/x.py": "import pywin32\npywin32.interrupt_after\n"})
    res = _lauf(root, prog("pywin32", "310"), [], stand="310",
                versionen=[ver("b312", [HAKEN]), ver("b311", [HAKEN]), ver("b310", [])])
    assert res["staende"]["pywin32"] == "310" and len(res["melden"]) == 2  # W10b E2.4
    assert "keine lesbare Version" not in warn_text(res)
    assert res["eingeschraenkt"] == []


def test_beispiel_28_build_nummer_nur_wenn_alle_tags_so_aussehen(tmp_path):
    res = _lauf(tmp_path, prog("gemischt", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("b312", [HAKEN]), ver("1.1.0", [HAKEN])])
    assert "keine lesbare Version: gemischt b312" in warn_text(res)


def test_beispiel_29_varianten_und_test_anhang(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import gitleaks\ngitleaks.interrupt_after\n"})
    res = _lauf(root, prog("gitleaks", "8.15.0"), [], stand="8.15.0",
                versionen=[ver("v8.15.1-test3", [HAKEN], vorab=False), ver("v8.15.0", [])])
    assert "8.15.1" not in json.dumps(res["staende"]) and res["melden"] == []        # Vorab, trotz Flag false
    assert "keine lesbare Version" not in warn_text(res)
    res = _lauf(tmp_path, prog("@openhands/agent-canvas", "1.2.0", "npm-paket"), [], stand="1.2.0",
                versionen=[ver("1.2.3-cli", [])])
    assert res["staende"]["@openhands/agent-canvas"] == "1.2.0" and "keine lesbare Version" not in warn_text(res)  # W10b E2.4
    assert res["zaehler"]["gelesen"] == 0 and res["zaehler_arten"]["npm-paket"]["veraltet"] == 1


def test_beispiel_30_rust_build_tags_und_preview(tmp_path):
    rust = "codex-rs-%s-1-rust-v0.2.0-alpha.2" % "2925136536b06a324551627468d17e959afa18d4"
    res = _lauf(tmp_path, prog("codex", "0.1.0", "werkzeug-cli"), [], stand="0.1.0", versionen=[ver(rust, [HAKEN])])
    assert res["staende"]["codex"] == "0.1.0" and res["melden"] == []                 # Vorab: nicht abgeglichen
    assert "keine lesbare Version" not in warn_text(res)
    res = _lauf(tmp_path, prog("transformers", "4.50.0"), [], stand="4.50.0",
                versionen=[ver("v4.51.3-Qwen2.5-Omni-preview", [HAKEN]), ver("v4.50.3-DeepSeek-3", [HAKEN])])
    assert [w["text"] for w in res["warnungen"] if "keine lesbare Version" in w["text"]] == [
        "keine lesbare Version: transformers v4.50.3-DeepSeek-3"]                    # nur die Form ohne Regel bleibt laut
    assert "4.51.3" not in json.dumps(res["staende"])


def test_beispiel_31_teilpaket_mit_eigennamen_anfang(tmp_path):
    res = _lauf(tmp_path, prog("google-auth", "2.0.0"), [], stand="2.0.0",
                versionen=[ver("google-auth-httplib2-v0.4.4", [HAKEN]), ver("v2.1.0", [])])
    assert "keine lesbare Version" not in warn_text(res)
    assert {"werkzeug": "google-auth", "anzahl": 1, "grund": "Tags anderer Teilpakete im selben Repo"} in res["uebersprungen"]


def test_beispiel_32_wirklich_unlesbar_bleibt_laut(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import kaputt\nkaputt.interrupt_after\n"})
    res = _lauf(root, prog("kaputt", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("banane", [HAKEN]), ver("1.1.0", [HAKEN]), ver("1.0.0", [])])
    assert "keine lesbare Version: kaputt banane" in warn_text(res)
    assert res["staende"]["kaputt"] == "1.0.0" and len(res["melden"]) == 1  # W10b E2.4; uebrige laufen weiter
    assert [(e["quelle"], "banane" in e["grund"]) for e in res["eingeschraenkt"]] == [("kaputt", True)]


def test_alle_tags_fremd_ist_eigener_eintrag(tmp_path):
    res = _lauf(tmp_path, prog("mono", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("andere_v1.0.0", []), ver("weitere-v2.0.0", [])], neueste="1.0.0")
    assert [e["grund"] for e in res["eingeschraenkt"]] == [
        "alle 2 Tags nicht abgleichbar (Vorab 0, Tags anderer Teilpakete 2, unlesbar 0)"]


def test_beispiel_33_ursache_im_fehlertext(tmp_path):
    inv = mini_inventar(prog("demo", "1.0.0"), prog("gut", "1.0.0"))
    gh = GhFake({"x/gut": [release("v1.0.1")]}, fehler={("x/demo", 100): "gh: Not Found (HTTP 404)"})
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"demo": "1.0.0", "gut": "1.0.0"}, tmp_path, inv)
    assert "demo: GitHub HTTP 404 (x/demo)" in warn_text(res)
    assert {"quelle": "demo", "grund": "GitHub HTTP 404 (x/demo)",
            "auswirkung": "Neuerungen dieses Programms nicht abgeglichen"} in res["eingeschraenkt"]
    assert res["staende"]["demo"] == "1.0.0" and res["staende"]["gut"] == "1.0.1"


def test_beispiel_34_zeitueberschreitung_wird_einmal_mit_kleinen_seiten_wiederholt(tmp_path):
    rows = [release("v1.0.%d" % i) for i in range(35, 0, -1)]            # 35 Releases: 30 + 5 bei per_page=30
    inv = mini_inventar(prog("demo", "1.0.0"))
    gh = GhFake({"x/demo": rows}, fehler={("x/demo", 100): "gh: Gateway Timeout (HTTP 504)"})
    ergebnis = wn.Quellen(tmp_path, gh, inv).holen("demo")
    assert [v["version"] for v in ergebnis] == ["v1.0.%d" % i for i in range(35, 0, -1)]   # ohne Doppelte, ohne Luecke
    endpunkte = [a[1] for a in gh.calls if a[1] != "rate_limit"]
    assert endpunkte == ["repos/x/demo/releases?per_page=100&page=1", "repos/x/demo/releases?per_page=30&page=1",
                         "repos/x/demo/releases?per_page=30&page=2"]


def test_beispiel_34_scheitert_auch_die_kleine_seite_ist_es_ein_teilausfall(tmp_path):
    inv = mini_inventar(mit_versionen(prog("demo", "1.0.0"), "1.0.0", "1.0.1"),
                        mit_versionen(prog("gut", "1.0.0"), "1.0.0", "1.0.1"))
    gh = GhFake({"x/gut": [release("v1.0.1")]},
                fehler={("x/demo", 100): "gh: Gateway Timeout (HTTP 504)", ("x/demo", 30): "gh: Gateway Timeout (HTTP 504)"})
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"demo": "1.0.0", "gut": "1.0.0"}, tmp_path, inv)
    assert [e["grund"] for e in res["eingeschraenkt"]] == ["GitHub HTTP 504 (x/demo)"]
    assert len([a for a in gh.calls if "x/demo" in a[1]]) == 2        # genau eine Wiederholung, keine weitere


def test_fehler_4xx_wird_nicht_wiederholt(tmp_path):
    inv = mini_inventar(prog("demo", "1.0.0"))
    gh = GhFake(fehler={("x/demo", 100): "gh: Not Found (HTTP 404)"})
    with pytest.raises(wn.QuelleFehler) as fehler:
        wn.Quellen(tmp_path, gh, inv).holen("demo")
    assert fehler.value.ursache == "GitHub HTTP 404 (x/demo)"
    assert len([a for a in gh.calls if "x/demo" in a[1]]) == 1


# --------------------------------------------------------------------------- #
# Punkt 9 - Nicht-UTF-8
# --------------------------------------------------------------------------- #
def test_beispiel_35_alt_beleg_zaehlt_nicht(tmp_path):
    root = _schreibe(tmp_path, {f"{_REL_BELEGE}/alt.txt": b"abc \x97 def\n", "scripts/x.py": "import lib\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN])
    assert res["zaehler"]["nicht_utf8"] == 0
    assert not any("nicht als UTF-8" in w["text"] for w in res["warnungen"])
    assert (root / _REL_BELEGE / "alt.txt").read_bytes() == b"abc \x97 def\n"


def test_beispiel_36_neue_datei_ausserhalb_bleibt_laut(tmp_path):
    root = _schreibe(tmp_path, {"docs/neu.md": b"abc \x97 def\n", "scripts/x.py": "import lib\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN])
    assert res["zaehler"]["nicht_utf8"] == 1
    assert {"text": "1 Dateien nicht als UTF-8 lesbar, übersprungen: docs/neu.md", "hinweis": True} in res["warnungen"]
    assert res["eingeschraenkt"] == [{"quelle": "Bestand", "grund": "1 Dateien nicht als UTF-8 lesbar",
                                      "auswirkung": "Fundstellen in diesen Dateien fehlen: docs/neu.md"}]


@pytest.mark.schwer(warum_nicht_leichter="liest den echten Bestand des Repos (Bestandslesen gemessen 30-60 s)",
                    zustaendig="Ticket #2586")
def test_beispiel_37_echter_bestand_hat_keine_nicht_utf8_datei():
    assert wn._bestand_e4(_REPO).nicht_utf8 == []


# --------------------------------------------------------------------------- #
# Querschnitt
# --------------------------------------------------------------------------- #
def test_beispiel_38_eingeschraenkt_ist_immer_da(tmp_path, capsys):
    root = _schreibe(tmp_path, {"scripts/x.py": ANYIO_X})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert res["eingeschraenkt"] == []
    assert wn.main(["--json"], quellen=FakeQuellen({"anyio": []}), root=root,
                   inventar=mini_inventar(mit_versionen(prog("anyio", "4.0.0"), "4.0.0", "4.0.0"))) == 0
    assert json.loads(capsys.readouterr().out)["eingeschraenkt"] == []
    alt = wn.verarbeite(FakeQuellen({"codex": [ver("0.1.0", [])]}), None, root)    # alter Zweig ohne Inventar
    assert alt["eingeschraenkt"] == []
    alt = wn.verarbeite(FakeQuellen({"pi": wn.QuelleFehler("offline")}), None, root)
    assert alt["eingeschraenkt"] == [{"quelle": "pi", "grund": "nicht erreichbar",
                                      "auswirkung": "Neuerungen dieses Werkzeugs nicht abgeglichen"}]


def test_eingeschraenkt_eintraege_haben_genau_drei_schluessel(tmp_path):
    root = _schreibe(tmp_path, {"docs/neu.md": b"\x97", "scripts/x.py": "import lib\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN], versionen=[ver("banane", [HAKEN]), ver("1.0.1", [])])
    assert res["eingeschraenkt"]
    assert all(set(e) == {"quelle", "grund", "auswirkung"} for e in res["eingeschraenkt"])


def test_eingeschraenkt_schluessel_muster_wird_nicht_uebernommen(tmp_path):
    res = {"eingeschraenkt": []}
    wn._einschraenkung(res, "x", "https://x.example/?token=geheim1234", "y")
    assert "geheim1234" not in json.dumps(res)
    assert res["eingeschraenkt"][0]["grund"] == "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"


def test_beispiel_43_starter_liest_den_neuen_bericht(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN] * 45,
                versionen=[ver("2.0.0", [HAKEN] * 45), ver("1.9.0", []), ver("v1.8.0-node20", []), ver("banane", [])])
    hinweise = ws.feste_hinweise(res)
    assert "lib 2.0.0: 15 Treffer über dem Deckel, nicht beurteilt" in hinweise
    assert "bibliothek: Programme 1" in hinweise
    assert res["ueber_deckel"] == [{"werkzeug": "lib", "version": "2.0.0", "anzahl": 15}]
    assert set(res["zaehler_arten"]["bibliothek"]) == {"programme", "neu", "nicht_mehr_im_bestand",
        "ohne_quelle", "nur_versionsquelle", "nicht_abgefragt", "veraltet", "aktuell", "festgelegt", "installiert_unbekannt", "neueste_unbekannt"}
    ws.pruefe_ergebnis(res)


def test_workflow_automat_liest_nur_schluessel_unter_with_des_eigenen_schritts():
    text = ["steps:", "  - name: a", "    uses: actions/x@v1", "    with:", "      eins: 1", "      zwei:",
            "        - tief: 2", "    env:", "      fremd: 3", "  - uses: actions/y@v1", "    with:", "      drei: 4"]
    zeilen = list(enumerate(text, 1))
    schritte = wn._workflow_schritte(zeilen)
    assert [(a, sorted(k)) for a, k in schritte] == [("actions/x", ["eins", "zwei"]), ("actions/y", ["drei"])]


def test_beispiel_39_aufgeschobene_versionen(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    neue = [ver("1.%d.0" % i, [HAKEN]) for i in range(12, 0, -1)]                  # 12 neue stabile Versionen
    p = prog("lib", "1.0.0")
    p.update(installiert="1.0.0", installiert_art="exakt", neueste="1.12.0")
    res = _lauf(root, p, [], stand="1.0.0", versionen=neue)
    assert len(res["melden"]) == 12
    assert res["staende"]["lib"] == "1.0.0"
    assert res["uebersprungen"] == [] and res["eingeschraenkt"] == []


def test_beispiel_40_verworfene_version(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("unlesbar?token=vertraulich", [HAKEN]), ver("1.1.0", [HAKEN])])
    assert "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen" in warn_text(res)
    assert "vertraulich" not in json.dumps(res)
    assert [e["auswirkung"] for e in res["eingeschraenkt"]] == ["nicht abgeglichen"]


def test_verworfene_zeile_steht_je_programm_in_eingeschraenkt(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [HAKEN, "Added `x?token=vertraulich`"])
    assert len(res["melden"]) == 1 and "vertraulich" not in json.dumps(res)
    assert [(e["quelle"], e["auswirkung"]) for e in res["eingeschraenkt"]] == [("lib", "Zeile nicht abgeglichen")]


def test_beispiel_41_py_fehler_auch_ohne_bibliotheks_abgleich(tmp_path):
    root = _schreibe(tmp_path, {"scripts/kaputt.py": "def (:\n"})
    res = _lauf(root, prog("etwas", "1.0.0", "programm"), ["Fixed `config` handling"])
    assert res["melden"] == []
    assert [(e["quelle"], e["grund"]) for e in res["eingeschraenkt"]] == [("Bestand", "Python-Datei nicht lesbar (1)")]
    assert "scripts/kaputt.py" in res["eingeschraenkt"][0]["auswirkung"]


def test_dist_fehler_steht_in_eingeschraenkt(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_dist_module", lambda: None)
    res = _lauf(tmp_path, prog("etwas", "1.0.0", "programm"), ["Fixed `config` handling"])
    assert [e["quelle"] for e in res["eingeschraenkt"]] == ["Python-Pakete"]


def test_beispiel_42_weitere_aenderungen(tmp_path):
    root = _schreibe(tmp_path, {"regeln/lage/blender.md": "Blender-MCP (`blender-mcp`): `execute_blender_code`.\n"})
    quelle = {"art": "aenderungsprotokoll", "adresse": "ahujasid/blender-mcp"}
    inv = mini_inventar(mit_versionen(prog("blender-mcp", "1.5.0", art="mcp-server", quelle=quelle), "1.5.0", "1.5.0"))
    commits = [{"id": "c%d" % i, "betreff": "Add `execute_blender_code` option %d" % i} for i in range(25, 0, -1)]
    res = wn.verarbeite(FakeQuellen({}, protokolle={"blender-mcp": commits}), {"blender-mcp": "c0"}, root, inventar=inv)
    assert "5 weitere Änderungen folgen im nächsten Lauf" in warn_text(res)
    # W10b E2.5(6): ohne Tag/Registerdatum ist der bisherige 20er-Weg nur noch lauter Rueckfall.
    assert [(e["quelle"], e["auswirkung"]) for e in res["eingeschraenkt"]] == [
        ("blender-mcp", "Abgleich nur ab Lauf, höchstens 20 Änderungen"),
        ("blender-mcp", "folgt im nächsten Lauf")]
    assert "nicht ab installiert: blender-mcp (kein Tag zu 1.5.0, kein Register-Datum)" in warn_text(res)


def test_programm_ohne_stabile_version_ist_eigener_eintrag_auch_bei_nur_vorab(tmp_path):
    res = _lauf(tmp_path, prog("nurvorab", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("2.0.0rc1", [HAKEN], vorab=True), ver("v2.0.0-test1", [HAKEN])], neueste="1.0.0")
    assert [e["grund"] for e in res["eingeschraenkt"]] == [
        "alle 2 Tags nicht abgleichbar (Vorab 2, Tags anderer Teilpakete 0, unlesbar 0)"]


def test_konfig_zuordnung_benannte_cli_nur_feste_orte_andere_nicht_in_daten_orten(tmp_path):
    daten = {"config/anders.yaml": "# claude-code\nPreToolUse: 1\n", "docs/messung.json": '{"agy": 1, "agy_ding": 2}\n'}
    root = _schreibe(tmp_path, daten)
    assert _lauf(root, CLI, ["Added `PreToolUse` hook input"])["melden"] == []        # benannt: nur `.claude/`
    agy = prog("agy", "1.0.0", "programm")      # Programm (kein Werkzeug-CLI): Namens-Regel, ausser in Daten-Orten
    assert _lauf(root, agy, ["Added `agy_ding` option"], stand="0.9.0")["melden"] == []   # `docs/` ist Daten, kein Konfig
    root = _schreibe(tmp_path / "b", {"config/agy.yaml": "# agy\nagy_ding: 1\n"})
    res = _lauf(root, agy, ["Added `agy_ding` option"], stand="0.9.0")
    assert [m["fundstellen"] for m in res["melden"]] == [["config/agy.yaml:2: agy_ding: 1"]]
    cli = prog("agy", "1.0.0", "werkzeug-cli")  # Werkzeug-CLI: nie die Namens-Regel
    assert _lauf(root, cli, ["Added `agy_ding` option"], stand="0.9.0")["melden"] == []


# --------------------------------------------------------------------------- #
# Runde 3 (Audit 2 und Echt-Lauf Runde 2): Beispiele 44-52
# --------------------------------------------------------------------------- #
def test_beispiel_44_parameter_verdeckt_die_bindung_nur_in_seiner_funktion(tmp_path):
    code = ("import anyio\n\n\ndef f(anyio):\n    return anyio\n\n\nasync def g(h):\n"
            "    await anyio.to_thread.run_sync(h)\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:9: await anyio.to_thread.run_sync(h)"]]
    nur_innen = "import anyio\n\n\ndef f(anyio):\n    return anyio.to_thread.run_sync(1)\n"
    root = _schreibe(tmp_path / "b", {"scripts/x.py": nur_innen})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []


@pytest.mark.parametrize("code, treffer", [
    ('import subprocess\nsubprocess.run(["claude", "--output-format", "json"])\n', 1),
    ('from subprocess import run as r\nr(["claude", "--output-format"])\n', 1),
    ('import subprocess as sp\nsp.Popen("claude --output-format json", shell=True)\n', 1),
    ('import asyncio\n\n\nasync def f():\n    await asyncio.create_subprocess_exec("claude", "--output-format")\n', 1),
    ('class Runner:\n    def run(self, a):\n        return a\n\n\nRunner().run(["claude", "--output-format"])\n', 0),
    ('import subprocess\nsubprocess.run(["git", "--output-format"])\n', 0),
])
def test_beispiel_45_nur_echte_start_funktionen_zaehlen(tmp_path, code, treffer):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert len(_lauf(root, CLI, ["Added `--output-format` flag"])["melden"]) == treffer


def test_beispiel_46_bezeichner_muss_im_aufruf_dieses_programms_stehen(tmp_path):
    code = ('import argparse\nimport subprocess\n\np = argparse.ArgumentParser()\np.add_argument("--model")\n'
            'subprocess.run(["claude", "-p"])\nsubprocess.run(["opencode", "--model", "x"])\n')
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert _lauf(root, CLI, ["Added `--model` flag"])["melden"] == []                   # fremde Argumente der Datei
    mit_liste = 'import subprocess\n\ncmd = ["claude", "-p"]\ncmd.append("--model")\nsubprocess.run(cmd)\n'
    root = _schreibe(tmp_path / "b", {"scripts/x.py": mit_liste})
    res = _lauf(root, CLI, ["Added `--model` flag"])
    assert [m["fundstellen"] for m in res["melden"]] == [['scripts/x.py:4: cmd.append("--model")']]


def test_beispiel_47_fehler_auf_seite_2_wird_mit_kleinen_seiten_ohne_doppelte_wiederholt(tmp_path):
    rows = [release("v1.0.%d" % i) for i in range(150, 0, -1)]
    inv = mini_inventar(prog("demo", "1.0.0"))
    gh = GhFake({"x/demo": rows}, fehler_seite={("x/demo", 100, 2): "gh: Gateway Timeout (HTTP 504)"})
    ergebnis = wn.Quellen(tmp_path, gh, inv).holen("demo")
    assert [v["version"] for v in ergebnis] == ["v1.0.%d" % i for i in range(150, 0, -1)]    # ohne Doppelte, ohne Luecke
    endpunkte = [a[1].split("releases?")[1] for a in gh.calls if a[1] != "rate_limit"]
    assert endpunkte == ["per_page=100&page=1", "per_page=100&page=2"] + ["per_page=30&page=%d" % i for i in range(1, 7)]   # 150 = 5 volle Seiten, dazu die leere Abschlussseite


def test_beispiel_48_mehrzeiliger_eintrag_ist_hoechstens_ein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    zeilen = ["- Fixed `interrupt_after` option", "  more about `interrupt_after` here", "  and again `interrupt_after`",
              "- Second `interrupt_after` entry", "plain continuation of the second", "", "- Third `interrupt_after`"]
    res = _lauf(root, prog("lib", "1.0.0"), zeilen)
    assert [m["kennung"] for m in res["melden"]] == ["lib@2.0.0#1", "lib@2.0.0#4", "lib@2.0.0#7"]
    assert "more about" in res["melden"][0]["zitat"] and "plain continuation" in res["melden"][1]["zitat"]
    assert res["zaehler"]["gelesen"] == 3
    assert wn._eintraege(["a", "b"]) == [(1, "a"), (2, "b")]                              # einzelne Zeilen bleiben einzeln


def test_beispiel_49_dunder_namen_sind_nicht_unterscheidbar(tmp_path):
    assert not wn.unterscheidbar("__cause__") and not wn.unterscheidbar("__slots__")
    root = _schreibe(tmp_path, {".claude/settings.json": '{"__cause__": 1}\n'})
    assert _lauf(root, CLI, ["Set `__cause__` on errors"])["melden"] == []


@pytest.mark.parametrize("tag", ["nightly-20251119", "latest-1.2.3"])
def test_beispiel_50_allgemeine_praefixe_bleiben_laut_unlesbar(tmp_path, tag):
    assert wn.version_lesen(tag, "x")[0] == "unlesbar"
    res = _lauf(tmp_path, prog("mono", "1.0.0"), [], stand="1.0.0", versionen=[ver(tag, []), ver("1.1.0", [])])
    assert "keine lesbare Version: mono " + tag in warn_text(res)
    assert not any(u["werkzeug"] == "mono" for u in res["uebersprungen"])


def test_beispiel_51_paketwurzel_allein_ist_kein_treffer(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": ANYIO_X})
    assert _lauf(root, prog("anyio", "4.0.0"), ["Changed `anyio` handling"])["melden"] == []      # reiner Modulpfad


def test_beispiel_52_gleiche_version_in_anderer_schreibweise(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    res = _lauf(root, prog("lib", "1.0.0"), [], stand="1.0.0", versionen=[ver("v1.1", [HAKEN]), ver("v1.1.0", [HAKEN])])
    assert len(res["melden"]) == 1
    assert {"werkzeug": "lib", "anzahl": 1, "grund": "gleiche Version mehrfach"} in res["uebersprungen"]


def test_abruf_fehler_oserror_steht_in_eingeschraenkt(tmp_path):
    inv = mini_inventar(*[mit_versionen(prog(n, "1.0.0"), "1.0.0", "1.0.1") for n in ("p1", "p2")])
    q = FakeQuellen({"p1": OSError("kaputt"), "p2": [ver("1.0.1", [])]})
    res = wn.verarbeite(q, {"p1": "1.0.0", "p2": "1.0.0"}, tmp_path, inventar=inv)
    assert [(e["quelle"], e["auswirkung"]) for e in res["eingeschraenkt"]] == [
        ("p1", "Neuerungen dieses Programms nicht abgeglichen")]


def test_inventar_warnung_mit_ausfall_charakter_steht_in_eingeschraenkt_ohne_quelle_nicht(tmp_path):
    inv = mini_inventar(mit_versionen(prog("p1", "1.0.0", quelle=None), "1.0.0", "1.0.0"),
                        mit_versionen(prog("p2", "1.0.0", quelle=None), "1.0.0", "1.0.0"),
                        warnungen=[{"text": "p1: Quellenauflösung nicht erreichbar"},
                                   {"text": "Fundweg nicht lesbar: requirements.txt"},
                                   {"text": "ohne Quelle: p2"},
                                   {"text": "installiert 1.0 → neueste der Linie 1.2"}])
    for p in inv["programme"]:
        p["neueste_quelle"] = None  # Attrappe: ausdrücklich ohne jede Quelle, kein Versionskanal.
    res = wn.verarbeite(FakeQuellen({}), {}, tmp_path, inventar=inv)
    assert sorted((e["quelle"], e["grund"]) for e in res["eingeschraenkt"]) == [
        ("Inventar", "Fundweg nicht lesbar: requirements.txt"), ("p1", "Quellenauflösung nicht erreichbar")]
    assert "ohne Quelle: 2 Programme: p2, p1" in warn_text(res)    # bleibt Warnung (gebuendelt), kein `eingeschraenkt`


# --------------------------------------------------------------------------- #
# Runde 4 (Konsumenten-Lauf: Berichts-Budget, Dauer-Warnungen): Beispiele 53-59
# --------------------------------------------------------------------------- #
def test_beispiel_53_je_programm_zeilen_werden_gebuendelt(tmp_path):
    namen = ["p%03d" % i for i in range(1, 301)]
    inv = mini_inventar(*[prog(n, "1.0.0") for n in namen[:100]],
                        *[prog(n, "1.0.0", quelle=None) for n in namen[100:200]],
                        *[prog(n, "1.0.0", art="mcp-server",
                               quelle={"art": "aenderungsprotokoll", "adresse": "x/" + n}) for n in namen[200:]])
    inv["programme"] = [mit_versionen(p, "1.0.0", "1.0.1" if p["name"] in namen[:100] else "1.0.0")
                        for p in inv["programme"]]
    for p in inv["programme"]:
        if p["quelle"] is None:
            p["neueste_quelle"] = None  # Attrappe: diese 100 Programme haben auch keinen Versionskanal.

    class AnkerQuellen(wn.Quellen):
        """Lesbare Quellen mit Installationsanker; der Test misst Buendelung, nicht Ankersuche."""
        def holen(self, name):
            return [ver("1.0.1", ["Unrelated note"])]

        def protokoll_ab_installiert(self, name):
            return [{"id": "c1", "betreff": "Update README"}], "c1", None

    q = AnkerQuellen(tmp_path, GhFake(), inv)
    res = wn.verarbeite(q, None, tmp_path, inventar=inv)
    texte = [w["text"] for w in res["warnungen"]]
    assert len(texte) == 7  # W10b E3.2: zusaetzlich zwei Art-Zaehlzeilen und ein veraltet-Buendel
    assert any(t.startswith("neu im Bestand: 300 Programme: ") and "p001" in t and "p300" in t for t in texte)
    assert any(t.startswith("ohne Quelle: 100 Programme: ") and "p101" in t and "p200" in t for t in texte)
    assert any(t.startswith("Quelle: Änderungsprotokoll, keine Releases: 100 Programme: ") for t in texte)
    assert any("200 Programme ohne KS-Bezug" in t and "p001 (1)" in t for t in texte)
    gesamt = len(ws.feste_hinweise(res))
    assert gesamt < 20000                                             # weit unter dem Budget des Starters (65 536)


def test_beispiel_54_dauer_einschraenkung_nur_bei_neuem(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import lib\nlib.interrupt_after\n"})
    inv = mini_inventar(mit_versionen(prog("lib", "1.0.0"), "1.0.0", "1.2.0"))
    erst = [ver("1.1.0", [HAKEN]), ver("pr-38252-videos", []), ver("voice-cygwin-x", [])]
    res1 = wn.verarbeite(FakeQuellen({"lib": erst}), {"lib": "1.0.0"}, root, inventar=inv)
    assert sum("keine lesbare Version" in w["text"] for w in res1["warnungen"]) == 2     # Erstlauf meldet alle einmal
    assert res1["staende"]["__unlesbar:lib"] == "pr-38252-videos voice-cygwin-x"
    stand = json.loads(json.dumps(res1["staende"]))                                      # so speichert der Starter
    res2 = wn.verarbeite(FakeQuellen({"lib": [ver("1.2.0", [HAKEN])] + erst}), stand, root, inventar=inv)
    assert not any("keine lesbare Version" in w["text"] for w in res2["warnungen"])
    assert res2["eingeschraenkt"] == [] and res2["zaehler"]["unlesbar_bekannt"] == 2
    assert res2["staende"]["__unlesbar:lib"] == "pr-38252-videos voice-cygwin-x"          # bleibt gemerkt
    assert not any("nicht mehr im Bestand" in w["text"] for w in res2["warnungen"])      # Schluessel ist kein Programm
    neu = erst + [ver("neuer-tag-x", [])]
    res3 = wn.verarbeite(FakeQuellen({"lib": neu}), json.loads(json.dumps(res2["staende"])), root, inventar=inv)
    assert [w["text"] for w in res3["warnungen"] if "keine lesbare Version" in w["text"]] == [
        "keine lesbare Version: lib neuer-tag-x"]
    assert res3["zaehler"]["unlesbar_bekannt"] == 2
    assert wn.stand_pruefen(res3["staende"], inv)                                         # Form ist gueltiger Stand


def test_beispiel_55_python_datei_mit_bom_ist_lesbar(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": b"\xef\xbb\xbfimport anyio\n\n\nasync def f(g):\n"
                                b"    await anyio.to_thread.run_sync(g)\n"})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert len(res["melden"]) == 1 and res["eingeschraenkt"] == []
    assert res["zaehler"]["nicht_utf8"] == 0


def test_beispiel_56_werkzeug_cli_hat_keine_namens_regel(tmp_path):
    settings = '{\n  "hooks": {\n    "PreToolUse": [],\n    "SessionStart": []\n  },\n  "_": "pi agy"\n}\n'
    root = _schreibe(tmp_path, {".claude/settings.json": settings})
    for name in ("pi", "agy"):
        res = _lauf(root, prog(name, "1.0.0", "werkzeug-cli"), ["Added `PreToolUse` and `SessionStart` hooks"])
        assert res["melden"] == []
    res = _lauf(root, CLI, ["Added `PreToolUse` and `SessionStart` hooks"])               # fester Ort bleibt
    assert len(res["melden"]) == 1


def test_beispiel_57_dunder_namen_zaehlen_auch_bei_action_nicht(tmp_path):
    workflow = WORKFLOW_OHNE + "          __cause__: x\n"
    root = _schreibe(tmp_path, {".github/workflows/ci.yml": workflow})
    assert _lauf(root, prog("actions/setup-python", "5.0.0", "action"), ["Add `__cause__` input"])["melden"] == []


def test_beispiel_58_lokale_zuweisung_hebt_die_bindung_nur_in_ihrer_funktion_auf(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_dist_module", lambda: {"beautifulsoup4": {"bs4"}})
    code = ("from bs4 import BeautifulSoup\n\nsoup = BeautifulSoup('<a/>')\n\n\ndef f():\n    soup = anderes()\n"
            "    return soup.find_all('x')\n\n\ndef g():\n    return soup.find_all('a')\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("beautifulsoup4", "4.12.0"), ["Fix `find_all` ..."])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:12: return soup.find_all('a')"]]
    lokal = "from bs4 import BeautifulSoup\n\n\ndef f(html):\n    soup = BeautifulSoup(html)\n    return soup.find_all('x')\n"
    root = _schreibe(tmp_path / "b", {"scripts/x.py": lokal})                               # lokale Bindung zaehlt
    assert len(_lauf(root, prog("beautifulsoup4", "4.12.0"), ["Fix `find_all` ..."])["melden"]) == 1


@pytest.mark.parametrize("tag, name, erwartet", [
    ("rel_2_0_44", "sqlalchemy", ("praefix", "2.0.44", False)),
    ("rel_2_0_44b1", "sqlalchemy", ("praefix", "2.0.44b1", True)),
    ("rel_2_0_44rc2", "sqlalchemy", ("praefix", "2.0.44rc2", True)),
    ("lxml-6.1.3-1", "lxml", ("praefix", "6.1.3-1", False)),
])
def test_beispiel_59_praefix_tags_mit_unterstrichen_und_nachveroeffentlichung(tag, name, erwartet):
    assert wn.version_lesen(tag, name) == erwartet


def test_beispiel_59_sqlalchemy_vorab_tags_werden_nicht_abgeglichen(tmp_path):
    root = _schreibe(tmp_path, {"scripts/x.py": "import sqlalchemy\nsqlalchemy.interrupt_after\n"})
    res = _lauf(root, prog("sqlalchemy", "2.0.43"), [], stand="2.0.43",
                versionen=[ver("rel_2_0_44b1", [HAKEN]), ver("rel_2_0_44", [HAKEN]), ver("rel_2_0_44rc2", [HAKEN])])
    assert res["staende"]["sqlalchemy"] == "2.0.43" and len(res["melden"]) == 1  # W10b E2.4
    assert "keine lesbare Version" not in warn_text(res)


# --------------------------------------------------------------------------- #
# Runde 5 (Audit 4): Beispiele 60-63
# --------------------------------------------------------------------------- #
def test_beispiel_60_lokal_definierter_name_verdeckt_nur_seinen_bereich(tmp_path):
    code = ("import anyio\n\n\ndef f():\n    def anyio():\n        return 1\n    return anyio()\n\n\n"
            "async def g(x):\n    await anyio.to_thread.run_sync(x)\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:11: await anyio.to_thread.run_sync(x)"]]
    klasse = "import anyio\n\n\ndef f():\n    class anyio:\n        pass\n    return anyio.to_thread.run_sync(1)\n"
    root = _schreibe(tmp_path / "b", {"scripts/x.py": klasse})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []             # im eigenen Bereich verdeckt
    modul = "import anyio\n\n\ndef anyio():\n    return 1\n\n\nanyio.to_thread.run_sync(1)\n"
    root = _schreibe(tmp_path / "c", {"scripts/x.py": modul})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []             # Modul-Ebene: neu gebunden


def test_beispiel_61_ergaenzung_nach_dem_aufruf_zaehlt_nicht(tmp_path):
    davor = 'import subprocess\n\ncmd = ["claude", "-p"]\ncmd.append("--model")\nsubprocess.run(cmd)\n'
    danach = 'import subprocess\n\ncmd = ["claude", "-p"]\nsubprocess.run(cmd)\ncmd.append("--model")\n'
    root = _schreibe(tmp_path, {"scripts/x.py": davor})
    assert len(_lauf(root, CLI, ["Added `--model` flag"])["melden"]) == 1
    root = _schreibe(tmp_path / "b", {"scripts/x.py": danach})
    assert _lauf(root, CLI, ["Added `--model` flag"])["melden"] == []
    anderer_bereich = ('import subprocess\n\ncmd = ["claude", "-p"]\n\n\ndef f():\n    cmd.append("--model")\n\n\n'
                       'subprocess.run(cmd)\n')
    root = _schreibe(tmp_path / "c", {"scripts/x.py": anderer_bereich})
    assert _lauf(root, CLI, ["Added `--model` flag"])["melden"] == []                     # Ergaenzung in anderer Funktion


def test_beispiel_62_unlesbare_dateien_stehen_auch_als_eine_warnung(tmp_path, monkeypatch):
    root = _schreibe(tmp_path, {"scripts/kaputt.py": "def (:\n", "scripts/auch.py": "x = (\n"})
    monkeypatch.setattr(wn, "_dist_module", lambda: None)
    res = _lauf(root, prog("etwas", "1.0.0", "programm"), ["Fixed `config` handling"])
    warnungen = [w["text"] for w in res["warnungen"] if w["text"].startswith("Bestand unvollständig gelesen")]
    assert len(warnungen) == 1 and "2 Python-Dateien nicht lesbar" in warnungen[0]
    assert "scripts/kaputt.py" in warnungen[0] and "Paketzuordnung" in warnungen[0]
    assert {e["quelle"] for e in res["eingeschraenkt"]} == {"Bestand", "Python-Pakete"}   # `eingeschraenkt` bleibt
    assert not any(w.get("hinweis") for w in res["warnungen"] if "unvollständig" in w["text"])


def test_beispiel_63_alias_der_start_funktion_und_inline_kommentare(tmp_path):
    alias = ('from asyncio import create_subprocess_exec as cse\n\n\nasync def f():\n'
             '    await cse("claude", "--output-format")\n')
    root = _schreibe(tmp_path, {"scripts/x.py": alias})
    assert len(_lauf(root, CLI, ["Added `--output-format` flag"])["melden"]) == 1
    popen = 'import os\nos.popen("claude --output-format json")\n'
    root = _schreibe(tmp_path / "p", {"scripts/x.py": popen})
    assert len(_lauf(root, CLI, ["Added `--output-format` flag"])["melden"]) == 1
    kommentar = {"config/anders.yaml": "# agy\nkey: 1  # agy_ding im Kommentar\nagy_ding2: 1\n",
                 "scripts/l.sh": "agy run  # --agy-flag nur im Kommentar\n"}
    root = _schreibe(tmp_path / "k", kommentar)
    agy = prog("agy", "1.0.0", "programm")
    assert _lauf(root, agy, ["Added `agy_ding` option"])["melden"] == []
    assert _lauf(root, agy, ["Added `--agy-flag` flag"])["melden"] == []
    res = _lauf(root, agy, ["Added `agy_ding2` option"])
    assert [m["fundstellen"] for m in res["melden"]] == [["config/anders.yaml:3: agy_ding2: 1"]]
    assert wn._code_teil('a: "x # y"  # z', ".yaml") == 'a: "x # y"  '


# --------------------------------------------------------------------------- #
# Runde 6 (Audit 5, Folge-Lauf): Beispiele 64-67
# --------------------------------------------------------------------------- #
def test_beispiel_64_geschwister_paket_mit_gleicher_import_wurzel(tmp_path, monkeypatch):
    monkeypatch.setattr(wn, "_dist_module", lambda: {"langgraph": {"langgraph"}, "langgraph-prebuilt": {"langgraph"}})
    monkeypatch.setitem(wn._DATEIMODULE, "langgraph", frozenset({"langgraph.graph", "langgraph.graph.state"}))
    monkeypatch.setitem(wn._DATEIMODULE, "langgraph-prebuilt", frozenset({"langgraph.prebuilt"}))
    monkeypatch.setitem(wn._MODULPFADE, "langgraph", frozenset({"langgraph", "langgraph.graph"}))
    monkeypatch.setitem(wn._MODULPFADE, "langgraph-prebuilt", frozenset({"langgraph", "langgraph.prebuilt"}))
    code = "from langgraph.graph import StateGraph\nfrom langgraph.prebuilt import ToolNode\n\nStateGraph()\nToolNode(x)\n"
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    zeile = "Fixed `StateGraph` handling"
    assert _lauf(root, prog("langgraph-prebuilt", "1.1.0"), [zeile])["melden"] == []      # gehoert zu `langgraph`
    assert len(_lauf(root, prog("langgraph", "1.2.0"), [zeile])["melden"]) == 1
    res = _lauf(root, prog("langgraph-prebuilt", "1.1.0"), ["Fixed `ToolNode` handling"])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:5: ToolNode(x)"]]


def test_beispiel_65_global_gilt_nur_in_der_funktion_die_es_nennt(tmp_path):
    code = ("import anyio\n\n\ndef f():\n    global anyio\n    return 1\n\n\ndef g():\n    anyio = 0\n"
            "    return anyio.to_thread.run_sync(1)\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"] == []             # g bindet lokal
    mit_global = ("import anyio\n\n\ndef g():\n    global anyio\n    anyio = anyio\n"
                  "    return anyio.to_thread.run_sync(1)\n")
    root = _schreibe(tmp_path / "b", {"scripts/x.py": mit_global})
    assert len(_lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"]) == 1         # dort ist es das Modul


def test_beispiel_65_klassenrumpf_ist_ein_eigener_bereich(tmp_path):
    code = ("import anyio\n\n\nclass C:\n    anyio = 1\n\n    def anyio(self):\n        return 2\n\n\n"
            "async def g(h):\n    await anyio.to_thread.run_sync(h)\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:12: await anyio.to_thread.run_sync(h)"]]
    methode = ("import anyio\n\n\nclass C:\n    anyio = 1\n\n    def m(self):\n"
               "        return anyio.to_thread.run_sync(1)\n")                 # Klassenname ist in Methoden nicht sichtbar
    root = _schreibe(tmp_path / "b", {"scripts/x.py": methode})
    assert len(_lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])["melden"]) == 1


def test_beispiel_66_python_praefix_ist_bei_bibliotheken_die_eigene_linie(tmp_path):
    assert wn.version_lesen("python-v1.0.2", "magika", bibliothek=True) == ("praefix", "1.0.2", False)
    assert wn.version_lesen("python-v0.6.1-rc1", "magika", bibliothek=True) == ("praefix", "0.6.1-rc1", True)
    assert wn.version_lesen("py/1.2.3", "magika", bibliothek=True)[:2] == ("praefix", "1.2.3")
    assert wn.version_lesen("python-v1.0.2", "magika")[0] == "fremd"          # kein Sonderfall fuer andere Arten
    root = _schreibe(tmp_path, {"scripts/x.py": "import magika\nmagika.interrupt_after\n"})
    res = _lauf(root, prog("magika", "1.0.0"), [], stand="1.0.0",
                versionen=[ver("python-v1.0.2", [HAKEN]), ver("python-v0.6.1-rc1", [HAKEN]), ver("cli/v1.1.0", [HAKEN])])
    assert res["staende"]["magika"] == "1.0.0" and len(res["melden"]) == 1  # W10b E2.4
    assert "keine lesbare Version" not in warn_text(res) and res["eingeschraenkt"] == []
    assert {"werkzeug": "magika", "anzahl": 1, "grund": "Tags anderer Teilpakete im selben Repo"} in res["uebersprungen"]


def test_beispiel_67_dauer_einschraenkung_nur_bei_neuem_oder_geaendertem(tmp_path):
    inv = mini_inventar(mit_versionen(prog("resemblyzer", "0.1.0"), "0.1.0", "0.1.0"),
                        mit_versionen(prog("onnxruntime", "1.0.0"), "1.0.0", "1.0.0"),
                        mit_versionen(prog("gut", "1.0.0"), "1.0.0", "1.0.1"))
    gh = GhFake({"x/resemblyzer": [release("v0.2.0b1", vorab=True)], "x/gut": [release("v1.0.1")]},
                fehler={("x/onnxruntime", 100): "gh: Not Found (HTTP 404)"})
    stand0 = {n: "1.0.0" for n in ("resemblyzer", "onnxruntime", "gut")}
    res1 = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), stand0, tmp_path, inv)
    assert sorted(e["quelle"] for e in res1["eingeschraenkt"]) == ["onnxruntime", "resemblyzer"]    # Erstlauf: alle
    assert res1["zaehler"]["einschraenkung_bekannt"] == 0 and wn.EINSCHR_SCHLUESSEL in res1["staende"]
    stand = json.loads(json.dumps(res1["staende"]))
    wn.stand_pruefen(stand, inv)                                               # Starter speichert/uebergibt unveraendert
    res2 = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), stand, tmp_path, inv)
    assert res2["eingeschraenkt"] == [] and res2["zaehler"]["einschraenkung_bekannt"] == 2
    assert "onnxruntime: GitHub HTTP 404 (x/onnxruntime)" in warn_text(res2)         # die Warnung bleibt sichtbar
    assert not any("nicht mehr im Bestand" in w["text"] for w in res2["warnungen"])
    gh3 = GhFake({"x/resemblyzer": [release("v0.2.0b1", vorab=True)], "x/gut": [release("v1.0.1")]},
                 fehler={("x/onnxruntime", 100): "gh: Gateway Timeout (HTTP 504)",
                         ("x/onnxruntime", 30): "gh: Gateway Timeout (HTTP 504)"})        # geaendert: anderer Grund
    res3 = wn.verarbeite(wn.Quellen(tmp_path, gh3, inv), json.loads(json.dumps(res2["staende"])), tmp_path, inv)
    assert [e["quelle"] for e in res3["eingeschraenkt"]] == ["onnxruntime"]
    assert res3["zaehler"]["einschraenkung_bekannt"] == 1


# --------------------------------------------------------------------------- #
# Runde 7 (Audit 6): Beispiele 68-72
# --------------------------------------------------------------------------- #
def test_beispiel_68_start_funktion_ist_bereichsgebunden(tmp_path):
    ZEILE = ["Added `--model` flag"]
    parameter = 'from subprocess import run\n\n\ndef f(run):\n    run(["claude", "--model"])\n'
    root = _schreibe(tmp_path, {"scripts/x.py": parameter})
    assert _lauf(root, CLI, ZEILE)["melden"] == []                                    # `run` ist hier ein Parameter
    gebunden = 'from subprocess import run\n\n\ndef f(x):\n    run(["claude", "--model"])\n'
    root = _schreibe(tmp_path / "b", {"scripts/x.py": gebunden})
    assert len(_lauf(root, CLI, ZEILE)["melden"]) == 1
    umbenannt = 'import subprocess\n\n\ndef f():\n    subprocess = Fake()\n    subprocess.run(["claude", "--model"])\n'
    root = _schreibe(tmp_path / "c", {"scripts/x.py": umbenannt})
    assert _lauf(root, CLI, ZEILE)["melden"] == []                                    # lokal umgebunden
    klasse = 'import subprocess\n\n\nclass C:\n    def run(self):\n        subprocess.run(["claude", "--model"])\n'
    root = _schreibe(tmp_path / "d", {"scripts/x.py": klasse})
    assert len(_lauf(root, CLI, ZEILE)["melden"]) == 1                                # Methode `run` verdeckt nichts


def test_beispiel_69_jede_zuweisung_an_die_befehlsvariable_hebt_den_nachweis_auf(tmp_path):
    ZEILE = ["Added `--model` flag"]
    verkettet = ('import subprocess\n\ncmd = ["claude", "--model"]\ncmd = ["git"] + ["status"]\n'
                 'subprocess.run(cmd)\n')
    root = _schreibe(tmp_path, {"scripts/x.py": verkettet})
    assert _lauf(root, CLI, ZEILE)["melden"] == []
    ergebnis = 'import subprocess\n\ncmd = ["claude", "--model"]\ncmd = baue()\nsubprocess.run(cmd)\n'
    root = _schreibe(tmp_path / "b", {"scripts/x.py": ergebnis})
    assert _lauf(root, CLI, ZEILE)["melden"] == []
    erweitert = 'import subprocess\n\ncmd = ["claude"]\ncmd += ["--model"]\nsubprocess.run(cmd)\n'
    root = _schreibe(tmp_path / "c", {"scripts/x.py": erweitert})
    assert len(_lauf(root, CLI, ZEILE)["melden"]) == 1                                # `+=` mit Liste erweitert


def test_beispiel_70_dauer_fingerabdruck_aendert_sich_nicht_durch_bekannte_unlesbare_tags(tmp_path):
    inv = mini_inventar(mit_versionen(prog("mono", "1.0.0"), "1.0.0", "1.0.0"))
    q = FakeQuellen({"mono": [ver("pr-1-videos", []), ver("2.0.0rc1", [], vorab=True)]})
    res1 = wn.verarbeite(q, {"mono": "1.0.0"}, tmp_path, inv)
    assert [e["auswirkung"] for e in res1["eingeschraenkt"]].count("Neuerungen dieses Programms nicht abgeglichen") == 1
    stand = json.loads(json.dumps(res1["staende"]))
    res2 = wn.verarbeite(q, stand, tmp_path, inv)
    assert res2["eingeschraenkt"] == [] and res2["zaehler"]["einschraenkung_bekannt"] == 1
    assert res2["zaehler"]["unlesbar_bekannt"] == 1


def test_beispiel_71_except_as_bindet_nur_im_handler_block(tmp_path):
    code = ("import anyio\n\ntry:\n    pass\nexcept Exception as anyio:\n    anyio.to_thread.run_sync(0)\n\n"
            "anyio.to_thread.run_sync(1)\n")
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert [m["fundstellen"] for m in res["melden"]] == [["scripts/x.py:8: anyio.to_thread.run_sync(1)"]]


@pytest.mark.parametrize("tag", ["hotfix-1.2.3", "patch-2.0.0", "preview-1.0.0", "stable-3.1.0", "beta-1.0.0"])
def test_beispiel_72_allgemeine_praefix_woerter_bleiben_laut_unlesbar(tag):
    assert wn.version_lesen(tag, "x")[0] == "unlesbar"


def test_dateimodule_gegen_ein_installiertes_paket():
    module = wn.dateimodule("packaging")
    assert "packaging.version" in module and "packaging" in module
    assert not any(m.startswith("langgraph") for m in module)
    assert wn.dateimodule("gibt-es-nicht-xyz") == frozenset()


# --------------------------------------------------------------------------- #
# Runde 8: eine Namensaufloesung fuer alle Bindungsarten (Beispiele 75-79 mit parametrisiertem Test je Bindungsart)
# --------------------------------------------------------------------------- #
_BINDUNGSARTEN = [
    # (Name, Code mit Treffer-Erwartung 0 oder 1 fuer `anyio.to_thread.run_sync` in der LETZTEN Zeile)
    ("zuweisung", "import anyio\nanyio = other()\nanyio.to_thread.run_sync(1)\n", 0),
    ("annassign", "import anyio\nanyio: int = other()\nanyio.to_thread.run_sync(1)\n", 0),
    ("augassign", "import anyio\nanyio += other()\nanyio.to_thread.run_sync(1)\n", 0),
    ("parameter", "import anyio\n\n\ndef f(anyio):\n    anyio.to_thread.run_sync(1)\n", 0),
    ("parameter_aussen", "import anyio\n\n\ndef f(anyio):\n    pass\n\n\nanyio.to_thread.run_sync(1)\n", 1),
    ("lambda", "import anyio\nf = lambda anyio: anyio.to_thread.run_sync(1)\n", 0),
    ("for_ziel", "import anyio\nfor anyio in xs:\n    anyio.to_thread.run_sync(1)\n", 0),
    ("with_ziel", "import anyio\nwith ctx() as anyio:\n    anyio.to_thread.run_sync(1)\n", 0),
    ("entpacken", "import anyio\nanyio, rest = pair()\nanyio.to_thread.run_sync(1)\n", 0),
    ("comprehension_innen", "import anyio\nr = [anyio.to_thread.run_sync(f) for anyio in xs]\n", 0),
    ("comprehension_aussen", "import anyio\nr = [x for anyio in xs]\nanyio.to_thread.run_sync(1)\n", 1),
    ("except_im_block", "import anyio\ntry:\n    pass\nexcept E as anyio:\n    anyio.to_thread.run_sync(1)\n", 0),
    ("except_danach", "import anyio\ntry:\n    pass\nexcept E as anyio:\n    pass\nanyio.to_thread.run_sync(1)\n", 1),
    ("import_neu", "import anyio\nimport other as anyio\nanyio.to_thread.run_sync(1)\n", 0),
    ("def", "import anyio\n\n\ndef anyio():\n    pass\n\n\nanyio.to_thread.run_sync(1)\n", 0),
    ("class", "import anyio\n\n\nclass anyio:\n    pass\n\n\nanyio.to_thread.run_sync(1)\n", 0),
    ("global_ja", "import anyio\n\n\ndef f():\n    global anyio\n    return anyio.to_thread.run_sync(1)\n", 1),
    ("global_nein", "import anyio\n\n\ndef f():\n    anyio = 1\n    return anyio.to_thread.run_sync(1)\n", 0),
    ("nonlocal", "import anyio\n\n\ndef f():\n    anyio = other()\n\n    def g():\n        nonlocal anyio\n"
                 "        return anyio.to_thread.run_sync(1)\n    return g\n", 0),
    ("walross", "import anyio\nif (anyio := other()):\n    anyio.to_thread.run_sync(1)\n", 0),
    ("walross_in_comprehension", "import anyio\nr = [(anyio := other()) for x in xs]\nanyio.to_thread.run_sync(1)\n", 0),
    ("klasse_attribut", "import anyio\n\n\nclass C:\n    anyio = 1\n\n\nanyio.to_thread.run_sync(1)\n", 1),
    ("unberuehrt", "import anyio\nx = 1\nanyio.to_thread.run_sync(1)\n", 1),
]


@pytest.mark.parametrize("name, code, treffer", _BINDUNGSARTEN, ids=[b[0] for b in _BINDUNGSARTEN])
def test_beispiel_75_jede_bindungsart_loest_die_import_bindung_im_bereich_ab(tmp_path, name, code, treffer):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    res = _lauf(root, prog("anyio", "4.0.0"), [ANYIO_ZEILE])
    assert len(res["melden"]) == treffer, name


_BEFEHLSVARIABLEN = [
    ("literal", 'import subprocess\ncmd = ["claude", "--model"]\nsubprocess.run(cmd)\n', 1),
    ("parameter", 'import subprocess\ncmd = ["claude", "--model"]\n\n\ndef f(cmd):\n    subprocess.run(cmd)\n', 0),
    ("for_ziel", 'import subprocess\ncmd = ["claude", "--model"]\nfor cmd in xs:\n    subprocess.run(cmd)\n', 0),
    ("with_ziel", 'import subprocess\ncmd = ["claude", "--model"]\nwith c() as cmd:\n    subprocess.run(cmd)\n', 0),
    ("verkettet", 'import subprocess\ncmd = ["claude", "--model"]\ncmd = ["git"] + ["status"]\nsubprocess.run(cmd)\n', 0),
    ("comprehension", 'import subprocess\ncmd = ["claude", "--model"]\nr = [subprocess.run(cmd) for cmd in xs]\n', 0),
    ("aussen_sichtbar", 'import subprocess\ncmd = ["claude", "--model"]\n\n\ndef f():\n    subprocess.run(cmd)\n', 1),
    ("schluesselwort", 'import subprocess\nsubprocess.run(args=["claude", "--model"])\n', 1),
    ("walross", 'import subprocess\ncmd = ["claude", "--model"]\nif (cmd := other()):\n    subprocess.run(cmd)\n', 0),
    ("erweitert_davor", 'import subprocess\ncmd = ["claude"]\ncmd.extend(["--model"])\nsubprocess.run(cmd)\n', 1),
    ("erweitert_danach", 'import subprocess\ncmd = ["claude"]\nsubprocess.run(cmd)\ncmd.extend(["--model"])\n', 0),
]


@pytest.mark.parametrize("name, code, treffer", _BEFEHLSVARIABLEN, ids=[b[0] for b in _BEFEHLSVARIABLEN])
def test_beispiel_76_befehlsliste_zaehlt_nur_die_sichtbare_listen_zuweisung(tmp_path, name, code, treffer):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert len(_lauf(root, CLI, ["Added `--model` flag"])["melden"]) == treffer, name


_START_FUNKTIONEN = [
    ("modul", "import subprocess\nsubprocess.run(['claude', '--model'])\n", 1),
    ("parameter", "from subprocess import run\n\n\ndef f(run):\n    run(['claude', '--model'])\n", 0),
    ("comprehension_ziel", "from subprocess import run\nr = [run(['claude', '--model']) for run in xs]\n", 0),
    ("klasse_methode", "import subprocess\n\n\nclass C:\n    def run(self):\n        subprocess.run(['claude', '--model'])\n", 1),
    ("lambda_parameter", "from subprocess import run\nf = lambda run: run(['claude', '--model'])\n", 0),
]


@pytest.mark.parametrize("name, code, treffer", _START_FUNKTIONEN, ids=[b[0] for b in _START_FUNKTIONEN])
def test_beispiel_77_start_funktion_ueber_dieselbe_aufloesung(tmp_path, name, code, treffer):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    assert len(_lauf(root, CLI, ["Added `--model` flag"])["melden"]) == treffer, name


def test_beispiel_78_gh_fehler_ohne_statuscode_nennt_die_ursache_und_wird_einmal_neu_versucht(tmp_path):
    rows = [release("v1.0.%d" % i) for i in range(40, 0, -1)]
    inv = mini_inventar(prog("codex", "1.0.0", "werkzeug-cli"))
    gh = GhFake({"x/codex": rows}, fehler={("x/codex", 100): "Get https://api.github.com: stream error: INTERNAL_ERROR"})
    ergebnis = wn.Quellen(tmp_path, gh, inv).holen("codex")                  # kleine Seiten gelingen
    assert len(ergebnis) == 40
    gh = GhFake({"x/codex": rows}, fehler={("x/codex", 100): "Get https://api.github.com: stream error: INTERNAL_ERROR",
                                           ("x/codex", 30): "Get https://api.github.com: stream error: INTERNAL_ERROR"})
    with pytest.raises(wn.QuelleFehler) as fehler:
        wn.Quellen(tmp_path, gh, inv).holen("codex")
    assert "GitHub nicht erreichbar (releases x/codex): " in fehler.value.ursache
    assert "stream error: INTERNAL_ERROR" in fehler.value.ursache
    gh = GhFake({"x/codex": rows}, fehler={("x/codex", 100): "dial tcp: connection refused"})
    with pytest.raises(wn.QuelleFehler) as fehler:
        wn.Quellen(tmp_path, gh, inv).holen("codex")
    assert "connection refused" in fehler.value.ursache and len([a for a in gh.calls if "x/codex" in a[1]]) == 1


def test_beispiel_79_ursache_steht_in_warnung_und_eingeschraenkt(tmp_path):
    inv = mini_inventar(mit_versionen(prog("codex", "1.0.0", "werkzeug-cli"), "1.0.0", "1.0.1"),
                        mit_versionen(prog("gut", "1.0.0"), "1.0.0", "1.0.1"))
    gh = GhFake({"x/gut": [release("v1.0.1")]}, fehler={("x/codex", 100): "dial tcp: i/o timeout",
                                                         ("x/codex", 30): "dial tcp: i/o timeout"})
    res = wn.verarbeite(wn.Quellen(tmp_path, gh, inv), {"codex": "1.0.0", "gut": "1.0.0"}, tmp_path, inv)
    text = "codex: GitHub nicht erreichbar (releases x/codex): dial tcp: i/o timeout"
    assert text in warn_text(res)
    assert [e["grund"] for e in res["eingeschraenkt"]] == [text.split(": ", 1)[1]]


# --------------------------------------------------------------------------- #
# Runde 9 (Audit 8): Beispiele 80-83
# --------------------------------------------------------------------------- #
_FILELOCK = "Fixed `FileLock` handling"
_RUNDE9 = [
    # (Name, Code, Neuerungszeile, Zahl der Treffer)
    ("relativ_ueberschreibt", "import anyio\nfrom . import local as anyio\nanyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 0),
    ("relativ_modul", "import anyio\nfrom .lokal import anyio\nanyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 0),
    ("relativ_anderer_name", "import anyio\nfrom . import local\nanyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 1),
    ("annotation_parameter", "from filelock import FileLock\n\n\ndef f(lock: FileLock):\n    return 1\n", _FILELOCK, 1),
    ("annotation_rueckgabe", "from filelock import FileLock\n\n\ndef f() -> FileLock:\n    return 1\n", _FILELOCK, 1),
    ("annotation_variable", "from filelock import FileLock\n\nlock: FileLock\n", _FILELOCK, 1),
    ("annotation_variable_mit_wert", "from filelock import FileLock\n\nlock: FileLock = make()\n", _FILELOCK, 1),
    ("annotation_kwonly_vararg", "from filelock import FileLock\n\n\ndef f(*a: FileLock, k: FileLock, **kw: FileLock):\n    pass\n",
     _FILELOCK, 1),
    ("annotation_zeichenkette", "from filelock import FileLock\n\n\ndef f(lock: 'FileLock'):\n    return 1\n", _FILELOCK, 0),
    ("annotation_verdeckt", "from filelock import FileLock\n\n\ndef f(FileLock, lock: FileLock):\n    return 1\n", _FILELOCK, 1),
    # global: die Funktion aendert die fuer Modul-Code sichtbare Bindung nicht
    ("global_zuweisung_aendert_modul_nicht", "import anyio\n\n\ndef f():\n    global anyio\n    anyio = other()\n\n\n"
     "anyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 1),
    ("global_import_bindet_modul_nicht", "def f():\n    global anyio\n    import anyio\n\n\nanyio.to_thread.run_sync(1)\n",
     ANYIO_ZEILE, 0),
    ("global_import_gilt_in_der_funktion", "def f():\n    global anyio\n    import anyio\n    anyio.to_thread.run_sync(1)\n",
     ANYIO_ZEILE, 1),
    ("global_zuweisung_gilt_in_der_funktion", "import anyio\n\n\ndef f():\n    global anyio\n    anyio = other()\n"
     "    anyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 0),
    ("global_ohne_zuweisung", "import anyio\n\n\ndef f():\n    global anyio\n    anyio.to_thread.run_sync(1)\n", ANYIO_ZEILE, 1),
]


@pytest.mark.parametrize("name, code, zeile, treffer", _RUNDE9, ids=[b[0] for b in _RUNDE9])
def test_beispiel_80_bis_82_relative_imports_annotationen_und_global(tmp_path, name, code, zeile, treffer):
    root = _schreibe(tmp_path, {"scripts/x.py": code})
    programm = prog("filelock", "3.0.0") if "FileLock" in zeile else prog("anyio", "4.0.0")
    assert len(_lauf(root, programm, [zeile])["melden"]) == treffer, name


def test_beispiel_83_flow_stil_with_in_workflows(tmp_path):
    workflow = ("jobs:\n  b:\n    steps:\n      - uses: actions/setup-python@v5\n"
                "        with: {python-version: '3.12', mirror-token: abc}\n")
    root = _schreibe(tmp_path, {".github/workflows/ci.yml": workflow})
    res = _lauf(root, prog("actions/setup-python", "5.0.0", "action"), [ACTION_ZEILE])
    assert [m["fundstellen"] for m in res["melden"]] == [
        [".github/workflows/ci.yml:5: with: {python-version: '3.12', mirror-token: abc}"]]
    ohne = workflow.replace("mirror-token: abc", "other: abc")
    root = _schreibe(tmp_path / "b", {".github/workflows/ci.yml": ohne})
    assert _lauf(root, prog("actions/setup-python", "5.0.0", "action"), [ACTION_ZEILE])["melden"] == []


# --------------------------------------------------------------------------- #
# Runde 10 (Audit 9): Beispiele 84-85
# --------------------------------------------------------------------------- #
def test_beispiel_84_alias_gebrauch_traegt_die_import_zeile(tmp_path):
    langsmith = "from langsmith import trace as _ls_trace\n\nwith _ls_trace('x'):\n    pass\n"
    root = _schreibe(tmp_path, {"scripts/cli.py": langsmith})
    res = _lauf(root, prog("langsmith", "0.4.0"), ["Fixed `trace` context"])
    assert [m["fundstellen"] for m in res["melden"]] == [[
        "scripts/cli.py:3: with _ls_trace('x'): [Import Zeile 1: from langsmith import trace as _ls_trace]"]]
    papier = "from mdit.util import normalizeReference as norm\n\nref = norm(label)\n"
    root = _schreibe(tmp_path / "b", {"scripts/papier.py": papier})
    res = _lauf(root, prog("mdit", "1.0.0"), ["Fixed `normalizeReference` casing"])
    assert [m["fundstellen"] for m in res["melden"]] == [[
        "scripts/papier.py:3: ref = norm(label) [Import Zeile 1: from mdit.util import normalizeReference as norm]"]]
    # Ein Alias deckt nur sein eigenes Kettenglied: ein dahinter liegendes Attribut braucht seinen Text auf der Zeile.
    dahinter = "import langsmith as ls\n\nls.client.Client()\n"
    root = _schreibe(tmp_path / "c", {"scripts/x.py": dahinter})
    assert _lauf(root, prog("langsmith", "0.4.0"), ["Fixed `trace` context"])["melden"] == []
    # Ein abgeleiteter Name traegt den Alias nicht: `soup.find_all` zeigt `BeautifulSoup` nicht.
    abgeleitet = "from bs4 import BeautifulSoup as BS\n\nsoup = BS(x)\nsoup.find_all('a')\n"
    root = _schreibe(tmp_path / "d", {"scripts/x.py": abgeleitet})
    res = _lauf(root, prog("beautifulsoup4", "4.12.0"), ["Changed `BeautifulSoup` class"])
    assert [f.split(" [")[0] for m in res["melden"] for f in m["fundstellen"]] == ["scripts/x.py:3: soup = BS(x)"]


_SHELL = [
    ("opencode_in_zeichenkette", 'gt_note_result 0 "(opencode write) -> pass"\necho "== apply_patch (Tool) =="\n', 0),
    ("opencode_in_einfachen_zeichen", "echo 'opencode apply_patch'\n", 0),
    ("argument_dieses_befehls", "opencode run --tool apply_patch x\n", 1),
    ("argument_eines_anderen_befehls", "opencode run x; echo apply_patch\n", 0),
    ("aufruf_in_unterbefehl", "RC=$(opencode run apply_patch)\n", 1),
    ("zuweisung_davor", "X=1 opencode apply_patch\n", 1),
    ("powershell_aufruf", "& opencode.exe apply_patch\n", 1),
    ("kommentarzeile", "# opencode apply_patch\n", 0),
    ("kommentar_nach_befehl", "opencode run x  # apply_patch\n", 0),
    ("datei_ruft_auf_zeile_ohne_befehl", "opencode run x\necho apply_patch\n", 0),
]


@pytest.mark.parametrize("name, code, treffer", _SHELL, ids=[b[0] for b in _SHELL])
def test_beispiel_85_shell_befehle_statt_zeilen(tmp_path, name, code, treffer):
    root = _schreibe(tmp_path, {"scripts/hooks/tests/t.sh": code})
    opencode = prog("opencode", "1.0.0", "werkzeug-cli")
    assert len(_lauf(root, opencode, ["Added `apply_patch` tool"])["melden"]) == treffer, name
    ps = _schreibe(tmp_path / "ps", {"scripts/t.ps1": code})
    assert len(_lauf(ps, opencode, ["Added `apply_patch` tool"], stand="0.9.0")["melden"]) == treffer, name


def test_shell_befehle_zerlegung():
    assert wn._shell_befehle('echo "a; opencode b" | opencode --x') == [("echo", '"a; opencode b"'), ("opencode", "--x")]
    assert wn._shell_befehle("A=1 sudo opencode run") == [("opencode", "run")]
    assert wn._shell_befehle('x "esc \\" opencode y"') == [("x", '"esc \\" opencode y"')]


def test_beispiel_67_vorab_fall_warnung_bleibt_sichtbar_nur_eingeschraenkt_wird_bekannt(tmp_path):
    """Ergaenzung zu Beispiel 67: ein Programm mit nur Vorab-Tags (echt: resemblyzer) warnt in JEDEM Lauf."""
    inv = mini_inventar(mit_versionen(prog("resemblyzer", "0.1.0"), "0.1.0", "0.1.0"))
    q = FakeQuellen({"resemblyzer": [ver("v0.2.0b1", [], vorab=True)]})
    res1 = wn.verarbeite(q, {"resemblyzer": "0.1.0"}, tmp_path, inv)
    texte1 = [w["text"] for w in res1["warnungen"] if w["text"].startswith("resemblyzer: alle 1 Tags nicht abgleichbar")]
    assert len(texte1) == 1 and "Vorab 1" in texte1[0] and not any(w.get("hinweis") for w in res1["warnungen"]
                                                                  if w["text"] == texte1[0])
    assert [e["quelle"] for e in res1["eingeschraenkt"]] == ["resemblyzer"]
    res2 = wn.verarbeite(q, json.loads(json.dumps(res1["staende"])), tmp_path, inv)
    assert [w["text"] for w in res2["warnungen"] if w["text"].startswith("resemblyzer: alle 1 Tags")] == texte1
    assert res2["eingeschraenkt"] == [] and res2["zaehler"]["einschraenkung_bekannt"] == 1


def test_grenze_nennt_die_namen_der_nicht_abgefragten_programme_in_der_warnung(tmp_path):
    namen = ["p1", "p2", "p3", "p4"]
    root = _schreibe(tmp_path, {"scripts/x.py": "import p1\n"})
    inv = mini_inventar(*[prog(n, "1.0.0") for n in namen])
    q = GrenzeQuellen(wn, 1, {n: [ver("1.0.1", [HAKEN])] for n in namen})
    res = wn.verarbeite(q, {n: "1.0.0" for n in namen}, root, inventar=inv)
    assert "3 Programme nicht abgefragt (Grenze): p2, p3, p4" in warn_text(res)


def test_version_lesen_setzt_vorab_fuer_praefix_tags_mit_b_und_rc_selbst():
    assert wn.version_lesen("rel_2_0_44b1", "sqlalchemy")[2] is True
    assert wn.version_lesen("rel_2_0_44rc2", "sqlalchemy")[2] is True
    assert wn.version_lesen("rel_2_0_44", "sqlalchemy")[2] is False
