"""W8-E1: tests at external boundaries, never live network."""
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from datetime import date, timedelta
from pathlib import Path

import pytest
import worker_spielwissen as w
from _prozess import LEBT, TOT, griffe_bis_testende, halte
from _warten import warte_bis
from packaging.version import Version
from worker_ablage import eingeschraenkt_pruefen
from worker_start import (
    _fall_schluessel,
    erwaehnungen_entschaerfen,
    klartext_bericht,
    neue_faelle,
    pruefe_ergebnis,
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Datei enthaelt echten Prozessbaum und Bootstrap-Kind; sonst reine Offline-Tests",
    zustaendig="Ticket #5820 W8-E1")

HEUTE = date(2026, 12, 27)
ECHTES_NV = w.nvchecker_aufrufen
ECHTE_TAGS = w.tags_abrufen


def eintrag(k="alt", version="1.0", quelle="https://registry.npmjs.org/demo", **extra):
    e = {"kennung": k, "quelle": quelle, "abruf": "2026-01-02", "geprueft": HEUTE.isoformat()}
    if version is not None:
        e["version"] = version
    e.update(extra)
    return e


@pytest.fixture
def welt(tmp_path, monkeypatch):
    (tmp_path / "docs/referenz").mkdir(parents=True)
    (tmp_path / "config").mkdir()
    zu = tmp_path / "config/spielwissen_quellen.json"
    zu.write_text("{}", encoding="utf-8")
    # Der Stamm ist das Repo, in dem das Skript liegt; die Werkstatt-Wurzel bleibt als fremder Ort gesetzt.
    monkeypatch.setattr(w, "stamm_wurzel", lambda: tmp_path, raising=False)
    monkeypatch.setattr(w, "werkstatt_wurzel", lambda: tmp_path, raising=False)
    werte, tags, gesehen = {}, {}, {}
    # Package discovery is the external boundary too, including empty queries.
    original_spec = w.importlib.util.find_spec
    monkeypatch.setattr(w.importlib.util, 'find_spec', lambda name: (
        object() if name in ('nvchecker', 'jq', 'packaging') else original_spec(name)))

    def nv(config, old, env):
        # Fake external selection: generated regexes are also asserted directly.
        gesehen.clear()
        gesehen.update(config)
        result, errors, comparisons = {}, {}, {}
        for k, c in config.items():
            v = werte.get(k, old[k])
            if isinstance(v, Exception):
                errors[k] = str(v)
                continue
            if c["source"] == "git":
                candidates = [t for t in tags[c["git"]] if re.fullmatch(c["include_regex"], t)]
                v = max((re.sub(c["from_pattern"], c["to_pattern"], t) for t in candidates),
                        key=Version, default=None)
            if c["source"] == "regex" and isinstance(v, tuple):
                v = max(re.findall(c["regex"], v[0]), key=Version, default=None)
            if v:
                result[k] = v
                n = w.nummer(v)
                if n is not None:
                    comparisons[k] = (Version(n) > Version(old[k])) - (Version(n) < Version(old[k]))
            else:
                errors[k] = "version string not found"
        return result, errors, comparisons

    def tag_abruf(repo, env):
        v = tags[repo]
        if isinstance(v, Exception):
            raise v
        return v

    monkeypatch.setattr(w, "nvchecker_aufrufen", nv)
    monkeypatch.setattr(w, "tags_abrufen", tag_abruf)

    return tmp_path, werte, tags, gesehen, zu


def lauf(welt, entries, *, heute=HEUTE, stand=None, nur_pruefen=False):
    tmp_path = welt[0]
    p = tmp_path / "docs/referenz/REFERENZ_Spiele-Wissen_Test.md"
    p.write_text("\n".join("```spielwissen\n" + "\n".join(f"{k}: {v}" for k, v in e.items())
                           + "\n```" for e in entries), encoding="utf-8")
    d = w.laufen(heute=heute, stand=stand, nur_pruefen=nur_pruefen)
    pruefe_ergebnis(d)
    assert eingeschraenkt_pruefen(d["eingeschraenkt"]) == d["eingeschraenkt"]
    return d


def test_b4_alt_wird_gemeldet_aktuell_bleibt_still(welt, monkeypatch, capsys):
    _, v, *_ = welt
    v.update(alt="1.1", aktuell="2.0")
    d = lauf(welt, [eintrag(), eintrag("aktuell", "2.0")])
    assert len(d["melden"]) == 1
    for k, value in {"eintrag": "alt", "alt": "1.0", "neu": "1.1", "quelle": "https://registry.npmjs.org/demo",
                         "abruf": "2026-01-02", "lauf_abruf": HEUTE.isoformat()}.items():
        assert d["melden"][0][k] == value
        assert value in d["klartext"]
    # Exercise the actual CLI/config/verfile adapter with only its process boundary
    # replaced; the outer orchestration fake alone cannot catch wrong nv keys.
    configs = []
    def prozess(argv, env, *, zeitgrenze):
        assert argv[0] == sys.executable and zeitgrenze is None
        assert env["GCM_INTERACTIVE"] == "never" and env["GIT_CONFIG_VALUE_0"] == ""
        assert "GIT_ASKPASS" not in env and "SSH_ASKPASS" not in env
        bootstrap = Path(argv[1]).read_text(encoding='utf-8')
        assert "sort_version_keys" in bootstrap and "create_subprocess_shell" in bootstrap
        assert "netrc.netrc=lambda" in bootstrap  # No implicit ~/.netrc credential read.
        compile(bootstrap, "nvchecker-bootstrap", "exec")
        root = Path(argv[3]).parent
        config = tomllib.loads((root / "nv.toml").read_text(encoding="utf-8"))
        configs.append(root)
        assert config["__config__"]["max_concurrency"] == w.PARALLEL
        assert config["__config__"]["http_timeout"] == 60
        assert config["alt"]["npm"] == "demo"
        assert json.loads((root / "oldver.json").read_text(encoding="utf-8"))["data"]["alt"]["version"] == "1.0"
        (root / "newver.json").write_text(json.dumps({"version": 2, "data": {"alt": {"version": "1.1"}}}), encoding="utf-8")
        (root / "comparisons.json").write_text('{"alt": 1}', encoding="utf-8")
        return 3, '', 'partial failure'
    monkeypatch.setattr(w, "prozess_ausgabe", prozess)
    monkeypatch.setattr(w.importlib.util, "find_spec", lambda name: object())
    result = ECHTES_NV({"alt": {"source": "npm", "npm": "demo"}}, {"alt": "1.0"}, w.git_umgebung())
    assert result == ({"alt": "1.1"}, {}, {"alt": 1})
    assert all(not root.exists() for root in configs)
    # Drive public output too: JSON stays machine-readable, not helper logs.
    assert w.main(["--json", "--nur-pruefen", "--stand", "{} "]) == 0
    pruefe_ergebnis(json.loads(capsys.readouterr().out))


def test_sonderformen_keine_falschmeldung(welt):
    _, v, *_ = welt
    v.update(a="0.188.0", b="4.8", c="1.0.0", d="5.9", e="2.0")
    d = lauf(welt, [eintrag("a", "0.188.0 (r188)"), eintrag("b", "4.8-stable"),
              eintrag("c", "v1.0;"), eintrag("d", "Unreal Engine 5.9"), eintrag("e", "Schema 2.0")])
    assert not d["melden"] and not d["nicht_pruefbar"]


def test_quelle_kleiner_steht_unter_nicht_pruefbar(welt):
    _, v, *_ = welt
    v["alt"] = "0.9"
    d = lauf(welt, [eintrag()])
    assert not d["melden"] and "kleiner" in d["nicht_pruefbar"][0]["grund"]
    assert "1.0" in d["klartext"] and "0.9" in d["klartext"]


def test_ohne_quelle_ohne_wert_und_einzelner_ausfall(welt):
    _, v, *_ = welt
    v["ausfall"] = OSError("Quelle offline")
    d = lauf(welt, [eintrag("kein", quelle="Text"), eintrag("leer", "nicht erhoben"),
              eintrag("ausfall"), eintrag("gut")])
    assert {e["kennung"] for e in d["nicht_pruefbar"]} == {"kein", "leer", "ausfall"}
    assert len(d["eingeschraenkt"]) == 1 and "offline" in d["eingeschraenkt"][0]["grund"]


def test_tagform_fremde_vorab_und_formwechsel(welt):
    _, _, tags, gesehen, _ = welt
    repo = "https://github.com/a/b"
    tags[repo] = ["v4.7.2-stable", "v4.8-stable", "foreign9.0", "v9.0-rc1"]
    d = lauf(welt, [eintrag(version="4.7.2", quelle=repo + "/releases/tag/v4.7.2-stable"),
              eintrag("kein", "3.0", repo), eintrag("gut")])
    assert d["melden"][0]["neu"] == "4.8"
    p = gesehen["alt"]["include_regex"]
    assert not re.fullmatch(p, "foreign9.0") and not re.fullmatch(p, "v9.0-rc1")
    assert "kein Tag zur Version" in d["klartext"]


def test_zeiger_tag_zaehlt_nicht(welt):
    _, _, tags, gesehen, _ = welt
    repo = "https://github.com/a/b"
    tags[repo] = ["v4.4.1", "v5", "v5.0.0-beta.1"]
    assert not lauf(welt, [eintrag(version="4.4.1", quelle=repo)])["melden"]
    assert not re.fullmatch(gesehen["alt"]["include_regex"], "v5")
    tags[repo] = ["4.7.2-stable", "4.8-stable"]
    assert lauf(welt, [eintrag(version="4.7.2", quelle=repo)])["melden"][0]["neu"] == "4.8"


def test_quellen_ableitung_und_zuordnung(welt):
    _, _, _, gesehen, zu = welt
    zu.write_text(json.dumps({"alt": {"source": "npm", "npm": "sonder"}}), encoding="utf-8")
    lauf(welt, [eintrag(quelle="https://github.com/a/b | https://pypi.org/project/demo/")])
    assert gesehen["alt"] == {"source": "npm", "npm": "sonder"}
    assert w.quelle_ableiten("https://github.com/a/b | https://pypi.org/project/demo/ | https://registry.npmjs.org/z")["pypi"] == "demo"
    assert w.quelle_ableiten("https://registry.npmjs.org/@a/b Hinweis")["npm"] == "@a/b"
    assert w.quelle_ableiten("https://packages.unity.com/com.x")["filter"] == '."dist-tags".latest'
    assert w.quelle_ableiten("https://github.com/a/b/releases")["git"] == "https://github.com/a/b"
    zu.write_text("no json", encoding="utf-8")
    with pytest.raises(w.Abbruch, match="Zuordnung"):
        lauf(welt, [eintrag()])
    zu.unlink()
    with pytest.raises(w.Abbruch, match="Zuordnung"):
        lauf(welt, [eintrag()])


def test_stamm_ist_das_eigene_repo(welt, monkeypatch, tmp_path):
    """Liest Sammlung und Zuordnung aus dem Repo, in dem das Skript liegt, nicht aus werkstatt_wurzel()."""
    v = welt[1]
    fremd = tmp_path / "fremder_stamm"
    (fremd / "docs/referenz").mkdir(parents=True)
    (fremd / "docs/worker").mkdir(parents=True)
    (fremd / "config").mkdir(parents=True)
    (fremd / "docs/referenz/REFERENZ_Spiele-Wissen_Fremd.md").write_text(
        "```spielwissen\n" + "\n".join(f"{k}: {val}" for k, val in eintrag("SW-T99-01").items()) + "\n```",
        encoding="utf-8")
    for pfad in (fremd / "docs/worker/spielwissen_quellen.json", fremd / "config/spielwissen_quellen.json"):
        pfad.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(w, "werkstatt_wurzel", lambda: fremd, raising=False)
    v["alt"] = "1.1"
    v["SW-T99-01"] = "9.0"
    d = lauf(welt, [eintrag()])
    assert [m["eintrag"] for m in d["melden"]] == ["alt"]
    assert d["zaehler"]["gelesen"] == 1
    # Ohne Test-Stamm zeigt die Funktion auf das Repo, in dem das Skript liegt.
    monkeypatch.undo()
    assert w.stamm_wurzel() == Path(w.__file__).resolve().parents[1]


def test_cratesio_und_nuget(welt):
    _, v, *_ = welt
    for url in ("https://crates.io/api/v1/crates/bevy", "https://crates.io/api/v1/crates/bevy/0.18.0"):
        assert w.quelle_ableiten(url) == {"source": "cratesio", "cratesio": "bevy"}
    for url in ("https://www.nuget.org/packages/My.Pkg/1.0", "https://api.nuget.org/v3-flatcontainer/my.pkg/index.json"):
        c = w.quelle_ableiten(url)
        assert c["url"] == "https://api.nuget.org/v3-flatcontainer/my.pkg/index.json"
        assert c["filter"] == '.versions[] | select(contains("-") | not)'
    v["alt"] = "2.0-preview1"
    assert not lauf(welt, [eintrag(quelle="https://nuget.org/packages/My.Pkg")])["melden"]


def test_frist_grenze_und_sammelmeldung(welt):
    es = [eintrag("grenze", geprueft=(HEUTE - timedelta(days=180)).isoformat())]
    es += [eintrag(f"SW-{i:04}", None, geprueft=(HEUTE - timedelta(days=181)).isoformat()) for i in range(1100)]
    d = lauf(welt, es)
    assert len(d["melden"]) == 1
    assert len(d["ueberfaellig"]) == 1100 and "grenze" not in d["ueberfaellig"]
    assert "SW-1099" in d["klartext"] and len(d["klartext"]) < 65536


def test_prueflauf_ohne_empfangene_frist(welt):
    d = lauf(welt, [eintrag(geprueft="2020-01-01")], nur_pruefen=True)
    assert d["staende"] == {"frist": "Frist 180 Tage, Stand 2026-12"}
    assert d["melden"][0]["kennung"] == d["staende"]["frist"] and not d["schliessen"]
    stand = {"frist": "Frist 180 Tage, Stand 2026-09"}
    d = lauf(welt, [eintrag(geprueft="2020-01-01")], stand=stand, nur_pruefen=True)
    assert d["staende"] == stand and d["melden"][0]["kennung"] == stand["frist"]
    assert not d["schliessen"]


def test_vorabfassung_in_quelle_und_sammlung(welt):
    _, v, _, gesehen, _ = welt
    v["alt"] = "7.0.0-exp.2"
    d = lauf(welt, [eintrag(), eintrag("vorab", "2.0.0-dev.3.10")])
    assert not d["melden"] and "vorab" not in gesehen
    assert "Quelle nennt Vorabfassung" in d["klartext"] and "keine Nummer" in d["klartext"]


def test_gamemaker_nur_lts_abschnitt(welt):
    _, v, _, _, zu = welt
    special = {"SW-T01-30": {"source": "regex", "url": "https://releases.gamemaker.io/",
                "regex": r'id="-lts"(?:(?!<h2)[\s\S])*?>(20\d\d\.\d+\.\d+)</a> - '}}
    zu.write_text(json.dumps(special), encoding="utf-8")
    v["SW-T01-30"] = ('<h2 id="-lts">LTS</h2><a>2026.1.1</a> - <h2>Beta</h2><a>2026.900.1</a> - ',)
    d = lauf(welt, [eintrag("SW-T01-30", "2025.1.1"), eintrag("gut")])
    assert d["melden"][0]["neu"] == "2026.1.1"
    v["SW-T01-30"] = ('<h2>Beta</h2><a>2026.900.1</a> - ',)
    d = lauf(welt, [eintrag("SW-T01-30", "2025.1.1"), eintrag("gut")])
    assert not d["melden"] and d["nicht_pruefbar"][0]["kennung"] == "SW-T01-30"


def test_tag_vorabruf_ausfaelle(welt, monkeypatch):
    _, _, tags, *_ = welt
    def git_fehler(argv, env, *, zeitgrenze):
        assert argv[:4] == ["git", "ls-remote", "--tags", "--refs"]
        assert zeitgrenze == 60 and env["GIT_CONFIG_VALUE_1"] == ""
        assert env["GIT_TERMINAL_PROMPT"] == "0" and "GIT_ASKPASS" not in env
        return 128, "", "remote offline"
    monkeypatch.setattr(w, "prozess_ausgabe", git_fehler)
    with pytest.raises(w.AbrufFehler, match="Exit 128"):
        ECHTE_TAGS("https://github.com/a/b", w.git_umgebung())
    for error in (w.AbrufFehler("Exit 128"), subprocess.TimeoutExpired("git", .01), OSError("Startfehler")):
        tags["https://github.com/a/b"] = error
        d = lauf(welt, [eintrag(quelle="https://github.com/a/b"), eintrag("gut")])
        assert len(d["eingeschraenkt"]) == 1
        assert "kein Tag zur Version" not in d["klartext"]


@pytest.mark.schwer(warum_nicht_leichter="Echter Prozessbaum mit gehaltenem Kindgriff, eingespeiste 0.05 s Grenze",
                    zustaendig="Ticket #5820 W8-E1")
@pytest.mark.parametrize('waise', [False, True])
def test_git_umgebung_und_prozessbaum(welt, monkeypatch, tmp_path, waise):
    env = w.git_umgebung({"GIT_ASKPASS": "secret", "SSH_ASKPASS": "secret"})
    expected = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_CONFIG_COUNT": "2",
                    "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": "",
                    "GIT_CONFIG_KEY_1": "core.askPass", "GIT_CONFIG_VALUE_1": "",
                    "GIT_HTTP_LOW_SPEED_LIMIT": "1", "GIT_HTTP_LOW_SPEED_TIME": "60", "PYTHONIOENCODING": "utf-8"}
    assert all(env[k] == value for k, value in expected.items())
    assert "GIT_ASKPASS" not in env and "SSH_ASKPASS" not in env
    pidfile = tmp_path / "pid"
    parent_code = ("import subprocess,sys,time; from pathlib import Path; "
                   "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],stdin=subprocess.DEVNULL); "
                   f"Path({str(pidfile)!r}).write_text(str(p.pid)); "
                   + ('sys.exit(0)' if waise else 'time.sleep(120)'))
    griffe, prozesse = [], []

    def warten(proc, *, timeout):
        # Capture the actual child through wait, without wrapping its factory.
        if proc.args[0] == sys.executable and proc not in prozesse:
            prozesse.append(proc)
        # Handshake after the production job assignment/resume, not Popen:
        # the suspended child deliberately cannot run before containment.
        if not griffe:
            warte_bis(pidfile.exists, deckel_s=10, meldung='Kind gestartet')
            griffe.append(halte(int(pidfile.read_text())))
            assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()
            if waise:
                original_wait(proc, timeout=10)
                # Force the exact race: TimeoutExpired delivered after the
                # direct parent exited; orphan is still held by our test grip.
                raise subprocess.TimeoutExpired(proc.args, timeout)
        return original_wait(proc, timeout=timeout)

    original_wait = subprocess.Popen.wait

    with griffe_bis_testende():
        monkeypatch.setattr('subprocess.Popen.wait', warten)
        try:
            ohne_baumbeleg = waise and w.os.name != 'nt'
            fehler = w.Abbruch if ohne_baumbeleg else w.AbrufFehler
            with pytest.raises(fehler, match="Zeitgrenze"):
                w.prozess_ausgabe([sys.executable, "-c", parent_code], w.git_umgebung(), zeitgrenze=.05)
            if not ohne_baumbeleg:
                warte_bis(lambda: griffe[0].zustand() == TOT, deckel_s=10, meldung="Kind beendet")
                assert griffe[0].zustand() == TOT, griffe[0].meldung()
        finally:
            for griff in griffe:
                if griff.zustand() == LEBT:
                    griff.beenden(10000)
            for proc in prozesse:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=10)
    _, _, tags, *_ = welt
    tags["https://github.com/a/b"] = w.AbrufFehler("Zeitgrenze")
    assert lauf(welt, [eintrag(quelle="https://github.com/a/b"), eintrag("gut")])["eingeschraenkt"]


def test_nur_vorab_tag_zur_version(welt):
    _, _, tags, gesehen, _ = welt
    repo = "https://github.com/a/b"
    tags[repo] = ["v1.0-rc1", "v1.0-beta"]
    for q in (repo, repo + "/releases/tag/v1.0-rc1"):
        d = lauf(welt, [eintrag(quelle=q), eintrag("gut")])
        assert not d["melden"] and "alt" not in gesehen
        assert "kein Tag zur Version" in d["klartext"]


def test_frist_zwei_monate_nacheinander(welt):
    a = lauf(welt, [eintrag(geprueft="2020-01-01")])
    b = lauf(welt, [eintrag(geprueft="2020-01-01")], heute=date(2027, 1, 1), stand=a["staende"])
    assert b["schliessen"] == [a["staende"]["frist"]]
    assert b["staende"]["frist"] == "Frist 180 Tage, Stand 2027-01"
    assert b["staende"]["frist"] not in b["schliessen"]


def test_frist_ausgefallener_monat_und_leer(welt):
    stand = {"frist": "Frist 180 Tage, Stand 2026-09"}
    d = lauf(welt, [eintrag(geprueft="2020-01-01")], stand=stand)
    assert d["schliessen"] == [stand["frist"]]
    d = lauf(welt, [eintrag()], stand=stand)
    assert d["staende"] == {} and d["schliessen"] == [stand["frist"]]


def test_sammlung_unveraendert(welt):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag()])
    root = zu.parents[1] / "docs/referenz"
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}
    w.laufen(heute=HEUTE)
    assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}


def test_totalausfall_exit_1(welt, monkeypatch, capsys):
    _, v, *_ = welt
    v["alt"] = OSError("offline")
    for setup in (lambda: lauf(welt, [eintrag()]), lambda: lauf(welt, [])):
        with pytest.raises(w.Abbruch):
            setup()
        assert w.main(["--json"]) == 1
        assert "ABBRUCH" in capsys.readouterr().err
    lauf(welt, [eintrag("gut")])
    def fehlt(*args):
        raise w.Abbruch("nvchecker fehlt")
    monkeypatch.setattr(w, "nvchecker_aufrufen", fehlt)
    assert w.main(["--json"]) == 1
    assert "nvchecker fehlt" in capsys.readouterr().err
    monkeypatch.setattr(w.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(w.Abbruch, match="nvchecker fehlt"):
        w.laufen(heute=HEUTE)  # Discovery moved to the run entrance, before queries.


def test_buchstaben_anhang_echter_vergleich(welt, monkeypatch):
    echt = w.prozess_ausgabe
    paare = [("0.2.7", "0.2.7b", 1), ("0.3.0e", "0.3.0", -1),
             ("0.3.0e", "0.3.1e", 1), ("6000.1.0f2", "6000.1.0f10", 1)]

    def kind(argv, env, *, zeitgrenze):
        # External retrieval only is replaced. Production bootstrap, comparison,
        # and (when installed) nvchecker's actual parser run in a real child.
        # CI installs packaging but not nvchecker/jq: a narrow package shim there
        # supplies the parser, never the comparison or the suffix adapter.
        prefix = '''import sys,types,importlib.util,json
from pathlib import Path
if importlib.util.find_spec('nvchecker') is None:
 from packaging.version import parse
 pkg=types.ModuleType('nvchecker'); pkg.__path__=[]
 sort=types.ModuleType('nvchecker.sortversion'); sort.sort_version_keys={'parse_version':parse}
 sys.modules['nvchecker']=pkg; sys.modules['nvchecker.sortversion']=sort
mainmod=types.ModuleType('nvchecker.__main__')
def retrieve():
 root=Path(sys.argv[2]).parent
 old=json.loads((root/'oldver.json').read_text(encoding='utf-8'))['data']
 values={k:{'version':supplied[k]} for k in old}
 (root/'newver.json').write_text(json.dumps({'version':2,'data':values}),encoding='utf-8')
mainmod.main=retrieve
sys.modules['nvchecker.__main__']=mainmod
'''
        supplied = {str(i): neu for i, (_, neu, _) in enumerate(paare)}
        bootstrap = Path(argv[1])
        shim = bootstrap.with_name('offline.py')
        shim.write_text(prefix + 'supplied=' + repr(supplied) + '\n' + bootstrap.read_text(encoding='utf-8'), encoding='utf-8')
        return echt([argv[0], str(shim), *argv[2:]], env, zeitgrenze=10)

    monkeypatch.setattr(w, "nvchecker_aufrufen", ECHTES_NV)
    monkeypatch.setattr(w, "prozess_ausgabe", kind)
    # Dependency check only; actual child parser import above remains genuine.
    original_spec = w.importlib.util.find_spec
    monkeypatch.setattr(w.importlib.util, "find_spec", lambda name: object() if name in ("nvchecker", "jq") else original_spec(name))
    d = lauf(welt, [eintrag(str(i), alt) for i, (alt, _, _) in enumerate(paare)])
    assert {m["eintrag"] for m in d["melden"]} == {"0", "2", "3"}
    assert d["nicht_pruefbar"][0]["kennung"] == "1"
    assert "kleiner" in d["nicht_pruefbar"][0]["grund"]


def test_auswahl_mehrere_treffer_mit_anhang():
    # CI's declared dependency is packaging. Always check the production key
    # contract; when nvchecker is installed, also drive its WHOLE real CLI path.
    # No skip: the packaging contract remains mandatory on every test runner.
    if w.importlib.util.find_spec("nvchecker") is not None and w.importlib.util.find_spec("jq") is not None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread

        class Seite(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"0.3.0e 0.3.0 v4.8-stable v4.10-stable release-4.9 release-4.10"
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Seite)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            config = {
                "suffix": {"source": "regex", "url": url, "regex": r"(0\.3\.0e?)"},
                "v": {"source": "regex", "url": url, "regex": r"(v4\.\d+-stable)",
                      "from_pattern": r"^v(.*)-stable$", "to_pattern": r"\1"},
                "release": {"source": "regex", "url": url, "regex": r"(release-4\.\d+)",
                            "from_pattern": r"^release-(.*)$", "to_pattern": r"\1"},
            }
            values, errors, comparisons = ECHTES_NV(config, {"suffix": "0.2.9", "v": "4.8", "release": "4.9"}, w.git_umgebung())
            assert values == {"suffix": "0.3.0e", "v": "4.10", "release": "4.10"}
            assert not errors and comparisons == {"suffix": 1, "v": 1, "release": 1}
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)  # Generous test cleanup bound; not a product limit.
            assert not thread.is_alive()

    # max is the test caller, not another production sorting algorithm.
    def key(t):
        return w.versions_schluessel(t, Version)

    assert max(["0.3.0e", "0.3.0"], key=key) == "0.3.0e"
    assert max(["v4.8-stable", "v4.10-stable"], key=key) == "v4.10-stable"
    assert max(["release-4.9", "release-4.10"], key=key) == "release-4.10"
    assert max(["1.0f10", "1.0f2"], key=key) == "1.0f10"


def test_kurzform_vorabfassung_zaehlt_nicht(welt):
    _, v, _, gesehen, _ = welt
    for pre in ("0.4.0b1", "1.3.0a1", "1.3.0rc1", "1.3.0m1", "1.3.0c1"):
        v["alt"] = pre
        d = lauf(welt, [eintrag(), eintrag("vorab", pre)])
        assert not d["melden"] and "vorab" not in gesehen
        assert "Quelle nennt Vorabfassung" in d["klartext"]
        for q in ("https://github.com/a/b", "https://github.com/a/b/releases/tag/v" + pre):
            assert w.tag_form(eintrag(version="1.3.0", quelle=q), "1.3.0", ["v" + pre]) is None
        form = w.tag_form(eintrag(version="1.0"), "1.0", ["v1.0"])
        assert not re.fullmatch(form["include_regex"], "v" + pre)
    assert w.nummer("0.2.7b") == "0.2.7b"
    assert w.nummer("0.3.0e") == "0.3.0e"
    assert w.nummer("6000.1.0f1") == "6000.1.0f1"


def test_einzelne_unsaubere_adresse_bricht_nicht_ab(welt):
    # R10: a lone ')' is now valid prose punctuation; keep this test's
    # invalid-address boundary with '!' that remains invalid after cleanup.
    d = lauf(welt, [eintrag(quelle="https://github.com/a/b!kaputt)"), eintrag("gut")])
    assert len(d["eingeschraenkt"]) == 1
    assert d["nicht_pruefbar"][0]["kennung"] == "alt"
    assert "Git-Adresse" in d["nicht_pruefbar"][0]["grund"]
    assert d["zaehler"]["nach_gegencheck"] == 1


def test_zeitgrenze_kind_schon_weg_und_nicht_beendbar(monkeypatch):
    from adapter_puls import KillErgebnis

    class Kind:
        returncode = 0
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pytest.fail("Popen-Kontext wartet nach unbestaetigtem Ende unbegrenzt")
        def wait(self, *, timeout):
            assert timeout == .01
            raise subprocess.TimeoutExpired("git", timeout)

    monkeypatch.setattr(w.subprocess, "Popen", lambda *a, **kw: Kind())
    # Stronger tree contract: a dead direct child ALONE no longer proves
    # orphan termination. Confirmed whole-tree end remains a source failure.
    monkeypatch.setattr(w, "kill_baum", lambda proc, **kw: KillErgebnis(True, True, "taskkill_rc_job_leer", "Job leer"))
    with pytest.raises(w.AbrufFehler, match="Zeitgrenze"):
        w.prozess_ausgabe(["git"], {}, zeitgrenze=.01, plattform='posix')
    monkeypatch.setattr(w, "kill_baum", lambda proc, **kw: KillErgebnis(True, False, "war_schon_weg", "bereits beendet"))
    with pytest.raises(w.Abbruch, match='nicht bestaetigt'):
        w.prozess_ausgabe(['git'], {}, zeitgrenze=.01, plattform='posix')
    monkeypatch.setattr(w, "kill_baum", lambda proc, **kw: KillErgebnis(False, False, "taskkill_rc", "lebt weiter"))
    with pytest.raises(w.Abbruch, match="nicht bestaetigt"):
        w.prozess_ausgabe(["git"], {}, zeitgrenze=.01, plattform='posix')


def test_kaputter_block_faellt_auf(welt, capsys):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag()])
    pfad = zu.parents[1] / "docs/referenz/REFERENZ_Spiele-Wissen_Test.md"
    normal = pfad.read_text(encoding="utf-8")
    for kaputt in (normal + "\n```spielwissen\nkennung: kaputt\n", normal.replace("kennung: alt", "kennung: alt\nkennung: verschluckt")):
        pfad.write_text(kaputt, encoding="utf-8")
        assert w.main(["--json"]) == 1
        err = capsys.readouterr().err
        assert pfad.name in err and ("kaputt" in err or "alt" in err)


def test_zuordnung_nur_bekannte_quellen_und_felder(welt, capsys):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag()])
    for c in ({"source": "cmd", "cmd": "calc"},
              {"source": "git", "git": "https://github.com/a/b?x&calc"},
              {"source": "npm", "npm": "demo", "unbekannt": "ja"},
              {"source": "git", "git": "https://github.com/a/b#fragment"},
              {"source": "git", "git": "https://user@github.com/a/b"}):
        zu.write_text(json.dumps({"alt": c}), encoding="utf-8")
        assert w.main(["--json"]) == 1
        assert "Zuordnung" in capsys.readouterr().err


def auswahl_im_bootstrap(monkeypatch, config, old, treffer):
    """Real production bootstrap; replace only remote retrieval, offline in CI."""
    echt = w.prozess_ausgabe
    prefix = '''import sys,types,importlib.util,json,re,tomllib
from pathlib import Path
if importlib.util.find_spec('nvchecker') is None:
 from packaging.version import parse
 pkg=types.ModuleType('nvchecker'); pkg.__path__=[]
 sort=types.ModuleType('nvchecker.sortversion'); sort.sort_version_keys={'parse_version':parse}
 sys.modules['nvchecker']=pkg; sys.modules['nvchecker.sortversion']=sort
from nvchecker.sortversion import sort_version_keys
mainmod=types.ModuleType('nvchecker.__main__')
def retrieve():
 root=Path(sys.argv[2]).parent
 config=tomllib.loads((root/'nv.toml').read_text(encoding='utf-8'))
 values={}
 for k,raw in supplied.items():
  c=config[k]
  candidates=[v for v in raw if re.fullmatch(c['include_regex'],v)] if 'include_regex' in c else list(raw)
  if importlib.util.find_spec('nvchecker.core') is not None:
   from nvchecker.core import apply_list_options
   v=apply_list_options(candidates,c,k)
  else:
   # Explicit foreign-library test boundary on CI, never product fallback.
   v=max(candidates,key=sort_version_keys[c['sort_version_key']]) if candidates else None
  if v is not None:
   if 'from_pattern' in c: v=re.sub(c['from_pattern'],c['to_pattern'],v)
   values[k]={'version':v}
 (root/'newver.json').write_text(json.dumps({'version':2,'data':values}),encoding='utf-8')
mainmod.main=retrieve
sys.modules['nvchecker.__main__']=mainmod
'''

    def kind(argv, env, *, zeitgrenze):
        # Support the old transport too so Verify RED still tests its real
        # overlong Windows command, rather than failing on test setup.
        if argv[1] == '-c':
            return echt([argv[0], '-c', prefix + 'supplied=' + repr(treffer) + '\n' + argv[2], *argv[3:]],
                        env, zeitgrenze=10)
        bootstrap = Path(argv[1])
        shim = bootstrap.with_name('offline.py')
        shim.write_text(prefix + 'supplied=' + repr(treffer) + '\n' + bootstrap.read_text(encoding='utf-8'), encoding='utf-8')
        return echt([argv[0], str(shim), *argv[2:]], env, zeitgrenze=10)  # H6 transport bound.

    with monkeypatch.context() as mp:
        mp.setattr(w, 'prozess_ausgabe', kind)
        original_spec = w.importlib.util.find_spec
        mp.setattr(w.importlib.util, 'find_spec', lambda name: object() if name in ('nvchecker', 'jq') else original_spec(name))
        return ECHTES_NV(config, old, w.git_umgebung())


def test_schluessel_je_eintrag_mit_zahl_im_vorsatz(monkeypatch):
    config, old, treffer, erwartet = {}, {}, {}, {}
    for i, (pre, a, b, suf) in enumerate([
            ('box2d-v', '3.9.0', '3.10.0', ''), ('python3-v', '1.9', '1.10', ''),
            ('release-', '4.9', '4.10', ''), ('v', '4.8', '4.10', '-stable')]):
        k = str(i)
        form = w.tag_form(eintrag(version=a), a, [pre + a + suf])
        config[k] = {'source': 'git', 'git': 'https://github.com/a/b', **form}
        old[k], treffer[k], erwartet[k] = a, [pre + b + suf, pre + a + suf], b
    values, errors, comparisons = auswahl_im_bootstrap(monkeypatch, config, old, treffer)
    assert values == erwartet
    assert not errors and comparisons == dict.fromkeys(config, 1)


def test_fertige_fassung_schlaegt_vorabfassung_bei_mehreren_treffern(monkeypatch):
    config, old, treffer = {}, {}, {}
    for source in ('regex', 'jq', 'httpheader'):
        config[source] = {'source': source, 'url': 'https://example.invalid/'}
        old[source], treffer[source] = '1.9', ['2.0', '2.0rc1', '2.0b1', '99.0-exp.2']
    values, errors, comparisons = auswahl_im_bootstrap(monkeypatch, config, old, treffer)
    assert values == dict.fromkeys(config, '2.0')
    assert not errors and comparisons == dict.fromkeys(config, 1)
    assert w.nummer('2.9.0.post0') == '2.9.0.post0'
    values, errors, comparisons = auswahl_im_bootstrap(
        monkeypatch, {'post': config['regex']}, {'post': '2.9.0'}, {'post': ['2.9.0.post0', '2.9.0']})
    assert values == {'post': '2.9.0.post0'} and not errors and comparisons == {'post': 1}
    assert w.versions_schluessel('2.0rc1', Version) < w.versions_schluessel('1.0', Version)


def test_form_tag_ohne_exp_pre_und_mit_nullen(welt):
    _, _, tags, gesehen, _ = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['4.7-exp', '4.7-stable', '4.8-exp', '4.8-stable']
    d = lauf(welt, [eintrag(version='4.7', quelle=repo)])
    assert d['melden'][0]['neu'] == '4.8'
    assert re.fullmatch(gesehen['alt']['include_regex'], '4.8-stable')
    for word in ('pre', 'exp', 'experimental', 'canary', 'nightly', 'snapshot', 'alpha', 'beta', 'rc', 'preview', 'dev'):
        for quelle in (repo, repo + '/releases/tag/v1.0.0-' + word):
            assert w.tag_form(eintrag(quelle=quelle), '1.0.0', ['v1.0.0-' + word]) is None
        assert w.nummer('1.0.0-' + word) is None
        assert w.versions_schluessel('1.0.0-' + word, Version) < w.versions_schluessel('0.9', Version)
    for word in ('express', 'prefab', 'alphabet', 'betamax'):
        assert not w.PRE.search(word)
    for unknown in ('x', 'test'):
        form = w.tag_form(eintrag(), '4.7', ['4.7-' + unknown, '4.7-stable'])
        assert re.fullmatch(form['include_regex'], '4.8-stable')
        form = w.tag_form(eintrag(), '4.7', ['4.7-' + unknown, '4.7'])
        assert re.fullmatch(form['include_regex'], '4.8')
    for n, ts in [('4.0', ['v4.0.0', 'v4.1.0']), ('4.0.0', ['v4.0', 'v4.1'])]:
        tags[repo] = ts
        assert lauf(welt, [eintrag(version=n, quelle=repo)])['melden'][0]['neu'] in ('4.1', '4.1.0')
    assert w.tag_form(eintrag(), '0.3.0', ['v0.3.0e', 'v0.3.1']) is None
    assert w.tag_form(eintrag(), '6000.1.0', ['6000.1.0f1']) is None


def test_hinweis_hinter_der_version_stoert_nicht(welt):
    _, v, _, gesehen, _ = welt
    for alt, neu in [('4.7.2 (4.8 beta verfuegbar)', '4.8'), ('5.9 (Preview-Features aus)', '5.10'),
                     ('Schema 2.0 (beta geplant)', '2.1'), ('Unreal Engine 5.9 (preview aus)', '5.10')]:
        v['alt'] = neu
        d = lauf(welt, [eintrag(version=alt), eintrag('dev', '2.0.0-dev.3.10'), eintrag('pre', '2.23.0-pre.2')])
        assert d['melden'][0]['neu'] == neu
        assert 'alt' in gesehen and 'dev' not in gesehen and 'pre' not in gesehen
        assert {e['kennung'] for e in d['nicht_pruefbar']} == {'dev', 'pre'}


def test_grosser_bestand_startet_unter_windows(monkeypatch):
    # V1: genuine bootstrap child is the Windows command-line regression target;
    # retrieval alone is replaced by the shared offline boundary.
    config, old, treffer = {}, {}, {}
    form = w.tag_form(eintrag(), '1.0', ['v1.0'])
    for i in range(400):
        k = str(i)
        config[k] = {'source': 'git', 'git': 'https://github.com/a/b', **form}
        old[k], treffer[k] = '1.0', ['v1.0', 'v1.1']
    values, errors, comparisons = auswahl_im_bootstrap(monkeypatch, config, old, treffer)
    assert values == dict.fromkeys(config, '1.1')
    assert not errors and comparisons == dict.fromkeys(config, 1)


def test_form_passt_immer_zum_eigenen_tag(monkeypatch):
    cases = [('3.0', ['python3-v3.0', 'python3-v3.1'], 'python3-v3.0', '3.1'),
             ('1.0.0', ['r1', 'v1.0.0', 'v1.1.0'], 'v1.0.0', '1.1.0'),
             ('1.0.post1', ['v1.0', 'v1.0.post1', 'v1.0.post2'], 'v1.0.post1', '1.0.post2'),
             ('4.0', ['v4'], None, None),
             # R6 point 5: shortest stable tag, not exact spelling first.
             ('4.0', ['v4.0.0', 'release-4.0', 'release-4.1'], 'v4.0.0', '4.0.0')]
    for n, tags, own, newest in cases:
        form = w.tag_form(eintrag(version=n), n, tags)
        if own is None:
            assert form is None
            continue
        assert form is not None
        assert re.fullmatch(form['include_regex'], own)
        extracted = re.sub(form['from_pattern'], form['to_pattern'], own)
        assert Version(extracted) == Version(n)
        values, errors, comparisons = auswahl_im_bootstrap(
            monkeypatch, {'x': {'source': 'git', 'git': 'https://github.com/a/b', **form}},
            {'x': n}, {'x': tags})
        assert values == {'x': newest} and not errors and comparisons == {'x': (Version(newest) > Version(n))}


def test_build_zusatz_ist_fertige_fassung(welt, monkeypatch):
    _, v, *_ = welt
    v['alt'] = '1.0.1+spec-1.1.0'
    d = lauf(welt, [eintrag(version='1.0.0', quelle='https://crates.io/api/v1/crates/demo')])
    assert d['melden'][0]['neu'] == '1.0.1'
    assert not d['nicht_pruefbar']
    values, errors, comparisons = auswahl_im_bootstrap(
        monkeypatch, {'x': {'source': 'cratesio', 'cratesio': 'demo'}},
        {'x': '1.0.0'}, {'x': ['1.0.1+spec-1.1.0']})
    assert values == {'x': '1.0.1+spec-1.1.0'}
    assert not errors and comparisons == {'x': 1}


def test_offener_block_vor_fremdem_codeblock(welt, capsys):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag()])
    p = zu.parents[1] / 'docs/referenz/REFERENZ_Spiele-Wissen_Test.md'
    text = p.read_text(encoding='utf-8').replace('version: 1.0\n', '').removesuffix('```')
    p.write_text(text + '\n```yaml\nversion: 3.9\n```\n', encoding='utf-8')
    assert w.main(['--json']) == 1
    err = capsys.readouterr().err
    assert p.name in err and 'alt' in err


def test_verlinktes_tag_geht_vor(welt, monkeypatch):
    _, _, tags, gesehen, _ = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['v4.0', 'release-4.0.0', 'release-4.1.0', 'v9.0']
    d = lauf(welt, [eintrag(version='4.0', quelle=repo + '/releases/tag/release-4.0.0')])
    assert d['melden'][0]['neu'] == '4.1.0'
    assert re.fullmatch(gesehen['alt']['include_regex'], 'release-4.0.0')
    values, errors, comparisons = auswahl_im_bootstrap(
        monkeypatch, gesehen, {'alt': '4.0'}, {'alt': tags[repo]})
    assert values == {'alt': '4.1.0'} and not errors and comparisons == {'alt': 1}


def test_fehlendes_psutil_bricht_vor_dem_start_ab(monkeypatch, capsys):
    import builtins

    original_import = builtins.__import__
    starts = []

    def ohne_psutil(name, *args, **kwargs):
        if name == 'psutil':
            raise ModuleNotFoundError('psutil')
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', ohne_psutil)
    monkeypatch.setattr(w.subprocess, 'Popen', lambda *a, **kw: starts.append(a))
    monkeypatch.setattr(w, 'laufen', lambda **kw: w.prozess_ausgabe(
        ['git'], {}, zeitgrenze=1, plattform='nt'))
    assert w.main(['--json']) == 1
    assert not starts
    assert 'psutil' in capsys.readouterr().err

    # Every error between suspended start and resume must reap the direct child,
    # even if job assignment fails outside the documented OS-error cases.
    monkeypatch.setattr(builtins, '__import__', original_import)
    events = []

    class Job:
        def zuweisen(self, pid):
            raise RuntimeError('assignment failed')
        def schliessen(self):
            events.append('closed')

    class Kind:
        pid = 123  # Synthetic interface value, never a liveness assertion (H7).
        def kill(self):
            events.append('killed')
        def wait(self):
            events.append('reaped')

    monkeypatch.setattr(w, 'Job', Job)
    monkeypatch.setattr(w.subprocess, 'Popen', lambda *a, **kw: Kind())
    with pytest.raises(RuntimeError, match='assignment failed'):
        w.prozess_ausgabe(['git'], {}, zeitgrenze=1, plattform='nt')
    assert events == ['killed', 'reaped', 'closed']


def test_engine_hinweis_und_vorsatz_mit_vorabwort(welt, monkeypatch):
    _, v, tags, gesehen, _ = welt
    for note in ('Unreal Engine 5.5', 'Schema 5.5'):
        v['alt'] = '1.3.0'
        d = lauf(welt, [eintrag(version='1.2.3 (' + note + ')')])
        assert d['melden'][0]['neu'] == '1.3.0' and not d['nicht_pruefbar']
    for text, expected in [('Doku-Stand Unreal Engine 5.9', '5.9'),
                           ('Schnittstelle v1, Schema 1.2.1', '1.2.1')]:
        assert w.nummer(text) == expected
    repo = 'https://github.com/a/b'
    for pre in ('pre-commit-v', 'dev-tools-v', 'exp-tools-v'):
        tags[repo] = [pre + '1.0', pre + '1.1', pre + '9.0-beta']
        d = lauf(welt, [eintrag(quelle=repo)])
        assert d['melden'][0]['neu'] == '1.1'
        values, errors, comparisons = auswahl_im_bootstrap(
            monkeypatch, gesehen, {'alt': '1.0'}, {'alt': tags[repo]})
        assert values == {'alt': '1.1'} and not errors and comparisons == {'alt': 1}
    for pre in ('beta-', 'nightly-', 'dev-', 'rc-'):
        assert w.tag_form(eintrag(), '1.0', [pre + '1.0']) is None


def test_zeichen_ausserhalb_der_grundebene(monkeypatch):
    # Real UTF-8 TOML transport and production bootstrap; remote retrieval only
    # is replaced. Include DEL, which TOML forbids as a literal control character.
    k = 'emoji-\U0001f680'
    config = {k: {'source': 'regex', 'url': 'https://example.invalid/\U0001f680',
                  'regex': '(1\\.1)\U0001f680\x7f'}}
    values, errors, comparisons = auswahl_im_bootstrap(
        monkeypatch, config, {k: '1.0'}, {k: ['1.1']})
    assert values == {k: '1.1'} and not errors and comparisons == {k: 1}


def test_urteil_ueber_fassung_ist_ueberall_gleich(welt, monkeypatch):
    _, v, _, gesehen, _ = welt
    cases = [('beta-v1.0', None), ('nightly_v1.0', None), ('beta-v2.0-a1', None),
             ('Schema 2.0-beta', None), ('Unreal Engine 2.0-preview', None),
             ('2.0-a1', None), ('2.0-M1', None), ('2.0M1', None), ('2.0-next.3', None),
             ('2.0-unknown.1', None), ('latest', None),
             ('2.0', '2.0'), ('v2.0-stable', '2.0'), ('2.0.post1', '2.0.post1'),
             ('2.0b', '2.0b'), ('2.0+build.3', '2.0')]
    for raw, expected in cases:
        v['quelle'] = raw
        d = lauf(welt, [eintrag('sammlung', raw), eintrag('quelle', '1.0'), eintrag('gut')])
        assert ('sammlung' in gesehen) == (expected is not None), raw
        assert any(m.get('eintrag') == 'quelle' for m in d['melden']) == (expected is not None), raw
        assert w.nummer(raw) == expected, raw
        assert (w.versions_schluessel(raw, Version) > w.versions_schluessel('0.1', Version)) == (expected is not None), raw
        form = w.tag_form(eintrag(), expected or ('1.0' if raw in ('beta-v1.0', 'nightly_v1.0') else '2.0'), [raw])
        assert (form is not None) == (expected is not None), raw
    # Plain unknown suffixes are not final source words. Only the explicit
    # tag-framing mode may treat an unnumbered platform/fixed word as framing.
    for raw in ('2.0-unknown', 'Schema 2.0-unknown', 'Unreal Engine 2.0-unknown'):
        assert w.nummer(raw) is None
        assert w.versions_schluessel(raw, Version) < w.versions_schluessel('0.1', Version)
    assert w.tag_form(eintrag(), '2.0', ['v2.0-linux']) is not None
    rejected = [raw for raw, expected in cases if expected is None]
    values, errors, comparisons = auswahl_im_bootstrap(
        monkeypatch, {'x': {'source': 'jq', 'url': 'https://example.invalid/'}},
        {'x': '1.9'}, {'x': ['1.9', '1.10', *rejected]})
    assert values == {'x': '1.10'} and not errors and comparisons == {'x': 1}


def test_kuerzestes_tag_und_link_nur_aus_eigenem_repo(welt):
    _, _, tags, gesehen, zu = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['release-1.0.0', 'v1.0', 'v1.1']
    d = lauf(welt, [eintrag(version='1.0.0', quelle=repo)])
    assert d['melden'][0]['neu'] == '1.1'
    assert re.fullmatch(gesehen['alt']['include_regex'], 'v1.0')
    tags[repo] = ['1.0', '1.1', 'v1.0', 'v9.0']
    foreign = repo + '/releases | https://github.com/c/d/releases/tag/v1.0'
    d = lauf(welt, [eintrag(quelle=foreign)])
    assert d['melden'][0]['neu'] == '1.1'
    # Mapping is the queried repository, even when quelle first names another.
    zu.write_text(json.dumps({'alt': {'source': 'git', 'git': repo}}), encoding='utf-8')
    d = lauf(welt, [eintrag(quelle='https://github.com/c/d/releases/tag/v1.0')])
    assert d['melden'][0]['neu'] == '1.1'
    d = lauf(welt, [eintrag(quelle=repo + '/releases/tag/v1.0')])
    assert d['melden'][0]['neu'] == '9.0'


def test_ausfall_nennt_die_erste_ursache(welt, monkeypatch):
    def prozess(argv, env, *, zeitgrenze):
        root = Path(argv[3]).parent
        (root / 'newver.json').write_text(json.dumps({'version': 2, 'data': {'gut': {'version': '1.0'}}}), encoding='utf-8')
        (root / 'comparisons.json').write_text('{"gut": 0}', encoding='utf-8')
        events = [{'level': 'error', 'name': 'alt', 'event': 'command exited',
                   'returncode': 128, 'error': 'remote offline'},
                  {'level': 'error', 'name': 'alt', 'event': 'no-result'}]
        return 1, '\n'.join(json.dumps(e) for e in events), ''
    monkeypatch.setattr(w, 'nvchecker_aufrufen', ECHTES_NV)
    monkeypatch.setattr(w, 'prozess_ausgabe', prozess)
    monkeypatch.setattr(w.importlib.util, 'find_spec', lambda name: object())
    d = lauf(welt, [eintrag(), eintrag('gut')])
    assert 'remote offline' in d['eingeschraenkt'][0]['grund']
    assert '128' in d['klartext'] and 'remote offline' in d['klartext']


def test_ausfall_grund_kurz_und_ohne_lokale_pfade(welt, monkeypatch, capsys):
    geheim = 'C:\\Users\\Testbenutzer\\AppData\\nvchecker.py'  # benutzerpfad-ok: erfundener Pfad, prüft das Schwärzen
    unix = '/home/Testbenutzer/.local/nvchecker.py'
    antwort = 'ANTWORT-AUSZUG' * 1000

    def prozess(argv, env, *, zeitgrenze):
        root = Path(argv[3]).parent
        (root / 'newver.json').write_text(json.dumps({'version': 2, 'data': {'gut': {'version': '1.1'}}}), encoding='utf-8')
        (root / 'comparisons.json').write_text('{"gut": 1}', encoding='utf-8')
        events = [{'level': 'error', 'name': f'SW-{i:04}', 'event': 'unexpected error happened',
                   'error': 'HTTP 503: ' + antwort, 'returncode': 1,
                   'exception': 'Traceback\nFile "' + geheim + '"\n' + unix} for i in range(225)]
        return 1, '\n'.join(json.dumps(e) for e in events), geheim + antwort

    monkeypatch.setattr(w, 'nvchecker_aufrufen', ECHTES_NV)
    monkeypatch.setattr(w, 'prozess_ausgabe', prozess)
    monkeypatch.setattr(w.importlib.util, 'find_spec', lambda name: object())
    entries = [eintrag(f'SW-{i:04}', geprueft='2020-01-01') for i in range(225)]
    entries += [eintrag('gut', geprueft='2020-01-01')]
    entries += [eintrag(f'FRIST-{i:04}', version=None, geprueft='2020-01-01') for i in range(829)]
    d = lauf(welt, entries)
    assert len(d['eingeschraenkt']) == 225 and len(d['melden']) == 2
    assert len(d['ueberfaellig']) == 1055
    assert len(klartext_bericht(d, d['melden'], 0)) < 65536
    for f in d['eingeschraenkt']:
        assert len(f['grund']) <= 96 and '503' in f['grund'] and '1' in f['grund']
        assert '\n' not in f['grund'] and '…' in f['grund']
    text = json.dumps(d)
    assert all(s not in text for s in ('Testbenutzer', 'Traceback', 'ANTWORT-AUSZUG', 'AppData', '/home/'))
    # Real git error adapter, not merely a pre-sanitized fake reason.
    monkeypatch.setattr(w, 'prozess_ausgabe', lambda *a, **kw: (128, '', geheim + '\n' + antwort))
    with pytest.raises(w.AbrufFehler) as exc:
        ECHTE_TAGS('https://github.com/a/b', {})
    assert '128' in str(exc.value) and 'Testbenutzer' not in str(exc.value)
    # Missing verfile and total failure also must not echo stdout/stderr.
    with pytest.raises(w.Abbruch) as exc:
        ECHTES_NV({'x': {'source': 'npm', 'npm': 'demo'}}, {'x': '1.0'}, {})
    assert all(s not in str(exc.value) for s in ('Testbenutzer', 'ANTWORT-AUSZUG'))
    monkeypatch.setattr(w, 'tags_abrufen', ECHTE_TAGS)
    monkeypatch.setattr(w, 'nvchecker_aufrufen', lambda *a: ({}, {}, {}))
    with pytest.raises(w.Abbruch):
        lauf(welt, [eintrag(quelle='https://github.com/a/b')])
    assert w.main(['--json']) == 1
    assert 'Testbenutzer' not in capsys.readouterr().err


def test_schluessel_urteilt_wie_nummer(monkeypatch):
    for source in ('regex', 'jq', 'httpheader'):
        values, errors, comparisons = auswahl_im_bootstrap(
            monkeypatch, {'x': {'source': source, 'url': 'https://example.invalid/'}},
            {'x': '1.9'}, {'x': ['1.10', 'release-9.0']})
        assert values == {'x': '1.10'} and not errors and comparisons == {'x': 1}
        assert w.eintrag_schluessel('release-9.0', {}, Version) < w.eintrag_schluessel('1.10', {}, Version)
    assert w.nummer('release-9.0') is None


def test_ohne_abfragbare_eintraege_bleibt_die_frist(welt, monkeypatch):
    _, _, tags, _, _ = welt
    def kein_abruf(*args):
        pytest.fail('Keine abfragbaren Eintraege: nvchecker darf nicht starten')
    monkeypatch.setattr(w, 'nvchecker_aufrufen', kein_abruf)
    for entries in ([eintrag(version=None)], [eintrag(version='latest')],
                    [eintrag(quelle='Text')], [eintrag(quelle='https://github.com/a/b')]):
        tags['https://github.com/a/b'] = ['v2.0']  # Reply, but no matching form.
        for e in entries:
            e['geprueft'] = '2020-01-01'
        d = lauf(welt, entries)
        assert d['melden'] == [{'kennung': 'Frist 180 Tage, Stand 2026-12'}]
        assert d['ueberfaellig'] == ['alt'] and 'Frist >180 Tage: 1' in d['klartext']
        assert not d['eingeschraenkt']
        if 'version' in entries[0]:
            assert d['nicht_pruefbar']
    # Invalid derived URL is not an attempted fetch either.
    d = lauf(welt, [eintrag(quelle='https://github.com/a/b!kaputt)', geprueft='2020-01-01')])
    assert d['melden'] == [{'kennung': 'Frist 180 Tage, Stand 2026-12'}]
    assert d['eingeschraenkt'] and 'Git-Adresse' in d['klartext']


def test_tag_mit_unterstrich_und_api_link(welt, monkeypatch):
    _, _, tags, gesehen, _ = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['v1.2.3_release', 'v1.3.0_release', 'v1.2.3', 'v9.0']
    d = lauf(welt, [eintrag(version='1.2.3', quelle='https://api.github.com/repos/a/b/releases/tags/v1.2.3_release')])
    assert d['melden'][0]['neu'] == '1.3.0'
    assert re.fullmatch(gesehen['alt']['include_regex'], 'v1.2.3_release')
    values, errors, comparisons = auswahl_im_bootstrap(monkeypatch, gesehen, {'alt': '1.2.3'}, {'alt': tags[repo]})
    assert values == {'alt': '1.3.0'} and not errors and comparisons == {'alt': 1}
    for suffix in ('-EA', '-milestone', '-next', '-M1', '_EA', '_next', '-M23'):
        tags[repo] = ['v1.2.3' + suffix, 'v1.3.0' + suffix]
        d = lauf(welt, [eintrag(version='1.2.3', quelle=repo), eintrag('gut')])
        assert not d['melden'] and 'kein Tag zur Version' in d['klartext']
        assert w.tag_form(eintrag(), '1.2.3', tags[repo], repo=repo) is None
    tags[repo] = ['v1.2.3_release', 'v1.3.0_release', 'v1.2.3', 'v9.0']
    d = lauf(welt, [eintrag(version='1.2.3', quelle=repo + '/releases | https://api.github.com/repos/c/d/releases/tags/v1.2.3_release')])
    assert d['melden'][0]['neu'] == '9.0'  # foreign API link cannot choose the frame


def test_zuordnung_ohne_eintrag_wird_gewarnt(welt):
    _, _, _, _, zu = welt
    zu.write_text(json.dumps({'vertippt': {'source': 'npm', 'npm': 'demo'}}), encoding='utf-8')
    d = lauf(welt, [eintrag()])
    assert len(d['warnungen']) == 1 and 'vertippt' in json.dumps(d['warnungen'])
    assert 'Sammlung' in json.dumps(d['warnungen'])


def test_baum_bestaetigung_nach_halber_sekunde(monkeypatch):
    import psutil
    zeit = [0.0]
    class Kind:
        pid = 123  # synthetic interface only, not a liveness assertion
        def wait(self, *, timeout):
            raise subprocess.TimeoutExpired('git', timeout)
        def poll(self):
            return 0
    class Job:
        def zuweisen(self, pid):
            pass
        def beenden(self):
            pass
        def pids(self):
            return [123] if zeit[0] < .8 else []
        def schliessen(self):
            pass
    class Prozess:
        def __init__(self, pid):
            pass
        def resume(self):
            pass
    monkeypatch.setattr(w, 'Job', Job)
    monkeypatch.setattr(psutil, 'Process', Prozess)
    monkeypatch.setattr(w.subprocess, 'Popen', lambda *a, **kw: Kind())
    monkeypatch.setattr(w.time, 'monotonic', lambda: zeit[0])
    monkeypatch.setattr(w.time, 'sleep', lambda dt: zeit.__setitem__(0, zeit[0] + dt))
    with pytest.raises(w.AbrufFehler, match='Job leer'):
        w.prozess_ausgabe(['git'], {}, zeitgrenze=.01, plattform='nt')
    assert zeit[0] >= .8


def test_quellenwert_im_bericht_begrenzt(welt, monkeypatch):
    raw = json.dumps({'antwort': 'x' * 70000}, indent=2)
    kleiner = '0.9 \n' + 'y' * 70000
    ungeordnet = '1.1 \n' + 'z' * 70000
    monkeypatch.setattr(w, 'nvchecker_aufrufen', lambda *a: (
        {'objekt': raw, 'kleiner': kleiner, 'ungeordnet': ungeordnet, 'gut': '1.1'},
        {}, {'kleiner': -1, 'ungeordnet': None, 'gut': 1}))
    d = lauf(welt, [eintrag(k) for k in ('objekt', 'kleiner', 'ungeordnet', 'gut')])
    assert {f['grund'] for f in d['nicht_pruefbar']} == {
        'Quelle nennt Vorabfassung / keine vergleichbare Nummer',
        'Quelle kleiner als Sammlung', 'keine vergleichbare Reihenfolge'}
    assert len(d['melden']) == 1 and d['melden'][0]['eintrag'] == 'gut'
    for f, original in zip(d['nicht_pruefbar'], (raw, kleiner, ungeordnet)):
        assert len(f['neu']) <= 96 and f['neu'].endswith('…')
        assert '\n' not in f['neu'] and '\r' not in f['neu']
        assert f['neu'] == ' '.join(original.split())[:95] + '…'
        assert ' | Quelle ' + f['neu'] in d['klartext']
    assert len(klartext_bericht(d, d['melden'], 0)) < 65536


def test_link_vergleich_und_weitere_vorab_woerter(welt, monkeypatch):
    _, _, tags, gesehen, zu = welt
    tagliste = ['v1.0', 'v9.0', 'Release-1.0', 'Release-1.1']
    for repo in ('https://github.com/a/b.git', 'https://github.com/A/B'):
        tags[repo] = tagliste
        zu.write_text(json.dumps({'alt': {'source': 'git', 'git': repo}}), encoding='utf-8')
        for link in ('https://github.com/a/B/releases/tag/Release-1.0',
                     'https://api.github.com/repos/A/b.git/releases/tags/Release-1.0'):
            d = lauf(welt, [eintrag(quelle=link)])
            assert d['melden'][0]['neu'] == '1.1', (repo, link)
            assert re.fullmatch(gesehen['alt']['include_regex'], 'Release-1.0')
            values, errors, comparisons = auswahl_im_bootstrap(
                monkeypatch, gesehen, {'alt': '1.0'}, {'alt': tagliste})
            assert values == {'alt': '1.1'} and not errors and comparisons == {'alt': 1}
        # Only the repository is case-insensitive, never the tag itself.
        d = lauf(welt, [eintrag(quelle='https://github.com/a/b/releases/tag/release-1.0')])
        assert d['melden'][0]['neu'] == '9.0'
    repo = 'https://github.com/a/b'
    zu.write_text('{}', encoding='utf-8')
    for suffix in ('-prerelease', '-devel', '-unstable', '-insider', '-insiders', '-CR1', '-cr23'):
        tags[repo] = ['v1.0' + suffix, 'v1.1' + suffix]
        for quelle in (repo, repo + '/releases/tag/v1.0' + suffix):
            d = lauf(welt, [eintrag(quelle=quelle), eintrag('gut')])
            assert not d['melden'] and 'kein Tag zur Version' in d['klartext'], suffix
            assert 'alt' not in gesehen
        assert w.tag_form(eintrag(), '1.0', tags[repo], repo=repo) is None
    assert w.tag_form(eintrag(), '1.0', ['v1.0-linux'], repo=repo) is not None


def test_fehlendes_paket_auch_ohne_abfrage_exit_1(welt, monkeypatch, capsys):
    _, _, tags, _, _ = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['v2.0']
    for e in (eintrag(version=None), eintrag(version='latest'),
              eintrag(quelle='Text'), eintrag(quelle=repo)):
        lauf(welt, [e])
        with monkeypatch.context() as mp:
            mp.setattr(w.importlib.util, 'find_spec', lambda name: None if name == 'nvchecker' else object())
            mp.setattr(w, 'tags_abrufen', lambda *args: pytest.fail('Paketpruefung muss vor Netz liegen'))
            assert w.main(['--json', '--nur-pruefen']) == 1
            err = capsys.readouterr().err
            assert 'nvchecker fehlt' in err and 'requirements-worker.txt' in err


def test_offener_block_nennt_seine_kennung(welt, capsys):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag(f'SW-{i:04}') for i in range(50)])
    p = zu.parents[1] / 'docs/referenz/REFERENZ_Spiele-Wissen_Test.md'
    normal = p.read_text(encoding='utf-8')
    # The 30th block, not the first or the last, lacks its closing fence.
    text = normal.replace('kennung: SW-0029', 'kennung: SW-OFFEN-' + 'x' * 100)
    blocks = text.split('```spielwissen')
    blocks[30] = blocks[30].removesuffix('```\n')
    p.write_text('```spielwissen'.join(blocks), encoding='utf-8')
    assert w.main(['--json']) == 1
    err = capsys.readouterr().err
    assert p.name in err and 'SW-OFFEN-' + 'x' * 100 in err
    assert 'SW-0000' not in err and 'SW-0030' not in err
    assert str(p.parent) not in err and '…' not in err


def test_npm_paket_mit_kodiertem_schraegstrich(welt):
    _, v, _, gesehen, _ = welt
    v['alt'] = '1.1'
    for path in ('@babel%2Fcore/latest', '@babel%2fcore/latest', '@babel/core/latest'):
        d = lauf(welt, [eintrag(quelle='https://registry.npmjs.org/' + path)])
        assert gesehen['alt'] == {'source': 'npm', 'npm': '@babel/core'}
        assert d['melden'][0]['neu'] == '1.1' and not d['eingeschraenkt']


def test_ausfall_grund_nennt_echten_status(welt, monkeypatch):
    # Literal reprs of nvchecker 2.21 base.HTTPError/TemporaryError; no import
    # needed on CI. Fixed messages: cmd.py:36 and httpheader.py:33.
    cases = [
        ("HTTPError(404, 'Not Found', None)", 'HTTP 404'),
        ("TemporaryError(503, 'Service Unavailable', None)", 'HTTP 503'),
        ("TemporaryError(599, 'no response', None)", '599: keine Antwort/Zeitgrenze'),
        ('command timed out', 'command timed out'),
        ('header not found or is empty', 'header not found or is empty'),
    ]
    for raw, expected in cases:
        def prozess(argv, env, *, zeitgrenze, raw=raw):
            root = Path(argv[3]).parent
            (root / 'newver.json').write_text(
                json.dumps({'version': 2, 'data': {'gut': {'version': '1.0'}}}), encoding='utf-8')
            (root / 'comparisons.json').write_text('{"gut": 0}', encoding='utf-8')
            event = {'level': 'error', 'name': 'alt', 'event': 'unexpected error happened',
                     'error': raw + ' C:\\Users\\Testbenutzer\\trace.py ' + 'x' * 1000}
            return 1, json.dumps(event), ''
        monkeypatch.setattr(w, 'nvchecker_aufrufen', ECHTES_NV)
        monkeypatch.setattr(w, 'prozess_ausgabe', prozess)
        d = lauf(welt, [eintrag(), eintrag('gut')])
        for grund in (d['nicht_pruefbar'][0]['grund'], d['eingeschraenkt'][0]['grund']):
            assert expected in grund and len(grund) <= 96 and '…' in grund
        assert expected in d['klartext']
        assert 'Testbenutzer' not in json.dumps(d) and 'trace.py' not in json.dumps(d)


def test_satzzeichen_hinter_adresse_und_tag_link(welt):
    _, v, tags, gesehen, _ = welt
    repo = 'https://github.com/a/b'
    tags[repo] = ['v1.0', 'v9.0', 'release-1.0', 'release-1.1']
    v['alt'] = '1.1'
    for suffix in (';', ',', '.', ')', ');,.'):
        d = lauf(welt, [eintrag(quelle='https://pypi.org/project/demo' + suffix + ' Stand 2026')])
        assert gesehen['alt'] == {'source': 'pypi', 'pypi': 'demo'}
        assert d['melden'][0]['neu'] == '1.1'
        d = lauf(welt, [eintrag(quelle=repo + '/releases/tag/release-1.0' + suffix)])
        assert d['melden'][0]['neu'] == '1.1'
        assert re.fullmatch(gesehen['alt']['include_regex'], 'release-1.0')
    d = lauf(welt, [eintrag(quelle=repo + '!kaputt);,.'), eintrag('gut')])
    assert d['nicht_pruefbar'][0]['kennung'] == 'alt'
    assert 'Git-Adresse' in d['nicht_pruefbar'][0]['grund']


def test_abweichend_geschriebener_block_faellt_auf(welt, capsys):
    _, _, _, _, zu = welt
    lauf(welt, [eintrag()])
    p = zu.parents[1] / 'docs/referenz/REFERENZ_Spiele-Wissen_Test.md'
    normal = p.read_text(encoding='utf-8')
    for fence in ('  ```spielwissen', '\t```spielwissen', '```Spielwissen',
                  '``` spielwissen', '```spielwissen extra', '````spielwissen'):
        # Valid neighbour must not hide an unread second block.
        p.write_text(normal + '\n' + normal.replace('```spielwissen', fence).replace('kennung: alt', 'kennung: defekt'),
                     encoding='utf-8')
        line = len(normal.splitlines()) + 1
        assert w.main(['--json']) == 1, fence
        err = capsys.readouterr().err
        assert p.name in err and 'Zeile ' + str(line) in err
        assert str(p.parent) not in err


def test_fall_kennung_uebersteht_den_starter_unveraendert(welt):
    _, v, *_ = welt
    alt = "2.61.0 (@rive-app/canvas)"
    v["SW-T07-28"] = "2.62.0"
    d = lauf(welt, [eintrag("SW-T07-28", alt)])
    meldung, = d["melden"]
    kennung = meldung["kennung"]
    assert erwaehnungen_entschaerfen(kennung) == kennung
    assert kennung == "SW-T07-28: 2.61.0 → 2.62.0"
    assert meldung["alt"] == alt
    assert alt in d["klartext"]


def test_zwei_laeufe_kennung(welt):
    _, v, *_ = welt
    v["alt"] = "1.1"
    a = lauf(welt, [eintrag()])
    b = lauf(welt, [eintrag()], heute=date(2027, 1, 1))
    assert a["melden"][0]["kennung"] == b["melden"][0]["kennung"]
    assert not neue_faelle(b["melden"], {_fall_schluessel(a["melden"][0])})
    v["alt"] = "1.2"
    c = lauf(welt, [eintrag()])
    assert neue_faelle(c["melden"], {_fall_schluessel(a["melden"][0])}) == c["melden"]
