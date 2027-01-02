"""#5586: echte Ende-/Tafel-Wege und echter Git-Nachzug; kein Netz/Orca.
Abhaengigkeiten: absender_vormerkung -> orca_ticket/Naht.gebunden -> Tafel;
herzschlag Filter; fern_lauf -> worker_automationen nachziehen-kind.
V1/V5: Ferncode als Interpreter fuer echten Nachzug; ohne -n laut Auftrag.
60 s Testdeckel gegen haengende Kinder, keine Produktgrenze.
"""
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import absender_vormerkung as av
import herzschlag as hz
from scripts import orca_ticket as ot
from scripts.start_hilfe import verborgen_kwargs
from test_orca_ticket import Fake, ARBEITET
from test_orca_ticket_4763_beispiele import Ende4763
from test_orca_ticket_protokolle_4763 import Verworfen4763
from test_orca_ticket_4632_beispiele import ende

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Git-Fast-Forward und Nachzug-Kindprozess in Temp-Repos.",
    zustaendig="ticket-5586")


def _kommentare(w):
    return [e for e in w.effects if e[:2] == ("gh", "issue")
            and e[2] in ("comment", "close", "reopen")
            and ("--body" in e or "--comment" in e)]


@pytest.mark.parametrize("absender", [None, "aufrufer"])
@pytest.mark.parametrize("fall", ["normal", "ordner_bleibt", "reopen", "ordnerlos", "verworfen", "verworfen_ordnerlos"])
def test_ende_kommentare_tragen_endemarke(tmp_path, monkeypatch, capsys, fall, absender):
    if absender is None:
        monkeypatch.delenv(av.SESSION_ENV, raising=False)
    else:
        monkeypatch.setenv(av.SESSION_ENV, absender)
    w = (Verworfen4763 if fall.startswith("verworfen") else Ende4763)(tmp_path, monkeypatch)
    w.st = "aus"
    w.journal.protokoll("900", 21, "h4", "aus")
    if fall == "ordner_bleibt":
        w.st = "semi"
        w.state = "CLOSED"
        w.journal.tickets["900"]["state"] = "CLOSED"
    if fall == "reopen":
        w.sitzungen_folge[ot.norm(w.target)] = [[], [ARBEITET]]
    if "ordnerlos" in fall:
        w.ziele = []
        w.entry = False
        w.target.rmdir()
    extra = ["--verworfen"] if fall.startswith("verworfen") else []
    wort = [] if fall == "ordner_bleibt" else ["--hans-wort", "ja"]
    rc, out = ende(w, capsys, *wort, *extra)
    assert rc == (1 if fall == "reopen" else 0), out
    kommentare = [e for e in _kommentare(w) if str(e[3]) == "900"]
    assert kommentare
    for e in kommentare:
        text = e[e.index("--body" if e[2] == "comment" else "--comment") + 1]
        assert av.marke_abtrennen(text)[1] == "ende-900", e
        assert text.count("<!-- ks-sitzung") == 1
    assert "gh" not in w.__dict__


def test_weitergereichte_zeile_bleibt_zustellbar(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(av.SESSION_ENV, "aufrufer")
    w = Ende4763(tmp_path, monkeypatch)
    w.st = "semi"
    w.journal.ticket("910")
    w.journal.protokoll("900", 21, "h4", "semi")
    rc, out = ende(w, capsys, "--hans-wort", "ja", "--protokolle", "weiter:910")
    assert rc == 0, out
    ziel = [e for e in _kommentare(w) if str(e[3]) == "910"]
    assert ziel
    for e in ziel:
        assert av.marke_abtrennen(e[e.index("--body") + 1])[1] == "aufrufer"
    for e in _kommentare(w):
        if str(e[3]) == "900":
            assert av.marke_abtrennen(e[-1])[1] == "ende-900"
    # Exakte Argument-Erhaltung, Byte-Erhaltung und idempotente Verschachtelung.
    calls = []
    n = SimpleNamespace(gh=lambda *a, **k: calls.append((a, k)))
    urtext = "a\r\nb\n"
    alt = urtext + av.sitzungsmarke("aufrufer")
    with ot.ende_kommentare(n, "900"), ot.ende_kommentare(n, "900"):
        n.gh("issue", "comment", "900", "--body", alt, zeit=8)
        n.gh("issue", "comment", "900", "--body", "--comment", "--repo", "anderes", zeit=8)
        n.gh("issue", "comment", "901", "--body", alt)
        n.gh("issue", "edit", "900", "--body", alt)
    assert calls == [
        (("issue", "comment", "900", "--body", urtext + av.sitzungsmarke("ende-900")), {"zeit": 8}),
        (("issue", "comment", "900", "--body", "--comment" + av.sitzungsmarke("ende-900"),
          "--repo", "anderes"), {"zeit": 8}),
        (("issue", "comment", "901", "--body", alt), {}),
        (("issue", "edit", "900", "--body", alt), {})]


def _herz(monkeypatch, text):
    protokoll, gesendet, suche = [], [], []
    monkeypatch.setattr(hz, "_orca_weg_mit_quelle", lambda: (["orca-test"], "TEST"))
    monkeypatch.setattr(hz, "_protokoll_schreiben", protokoll.append)
    monkeypatch.setattr(hz, "_sitzung_fuer", lambda nr: (suche.append(nr) or "kind", None))
    monkeypatch.setattr(hz, "_orca_senden", lambda *a: gesendet.append(a))
    felder = dict(ticket="900", kommentar_id="1", url="https://example.test/1",
                  erstellt="2026-12-25T10:00:00Z", autor="hans", text=text)
    monkeypatch.setattr(hz, "_ereignis_felder", lambda: dict(felder))
    return felder, protokoll, gesendet, suche


def test_herzschlag_stellt_ende_kommentar_nicht_zu(monkeypatch, capsys):
    f, p, g, s = _herz(monkeypatch, "Hans-Wort: ja" + av.sitzungsmarke("ende-900"))
    assert hz.kommentar_zustellen(**f) == (0, "gefiltert")
    assert p[0]["grund"] == "ende_kommentar"
    assert hz.cmd_trocken(None) == 0
    assert "ende_kommentar" in capsys.readouterr().out
    assert not g and not s


@pytest.mark.parametrize("kennung", [None, "ende-901", "aufrufer"])
def test_echter_kommentar_weckt_weiter(monkeypatch, capsys, kennung):
    text = "Bitte weiterbauen" + (av.sitzungsmarke(kennung) if kennung else "")
    f, p, g, s = _herz(monkeypatch, text)
    assert hz.kommentar_zustellen(**f) == (0, "gesendet")
    assert p[0]["ergebnis"] == "gesendet"
    assert len(g) == 1 and s == ["900"]
    assert hz.cmd_trocken(None) == 0
    assert "es wuerde gesendet" in capsys.readouterr().out
    assert s == ["900", "900"]


def _git(pfad, *args):
    return subprocess.run(["git", "-C", str(pfad), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs()).stdout.strip()


def _fernwelt(tmp_path, monkeypatch, zustand, *, vorab_fetch_fehler=False,
              fetch_stoerung=None, bytes_bei=None):
    for key, value in (("GIT_AUTHOR_NAME", "test"), ("GIT_AUTHOR_EMAIL", "test@example.invalid"),
                       ("GIT_COMMITTER_NAME", "test"), ("GIT_COMMITTER_EMAIL", "test@example.invalid")):
        monkeypatch.setenv(key, value)
    seed, klon, remote = (tmp_path / n for n in ("seed", "klon", "remote.git"))
    seed.mkdir()
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    (seed / "agents").mkdir()
    (seed / "agents" / "marker.md").write_text("Temp-Repo-Marker\n", encoding="utf-8")
    _git(seed, "init", "-q", "-b", "main")
    (seed / "scripts").mkdir()
    for quelle in (ROOT / "scripts").glob("*.py"):
        shutil.copy2(quelle, seed / "scripts" / quelle.name)
    shutil.copy2(ROOT / "utils.py", seed / "utils.py")
    (seed / "config").mkdir()
    shutil.copy2(ROOT / "config" / "rechner.json", seed / "config" / "rechner.json")
    # Nur die externe Ende-Wirkung ist ersetzt; Nachzug und Git bleiben echt.
    # #6080: der minimale Ziel-Klon muss seine eigene Grundkopie ueber die Naht belegen.
    ziel_orte = ("import os\nfrom pathlib import Path\n"
                 "def norm(pfad): return os.path.normcase(os.path.realpath(pfad))\n"
                 "class Naht:\n"
                 "    def grundkopie_pfad(self, projekt): return Path(__file__).resolve().parent.parent\n")
    (seed / "scripts" / "orca_ticket.py").write_text(ziel_orte + "def ziel(): return 'alt'\n", encoding="utf-8")
    (seed / "stand.txt").write_text("basis\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-qm", "basis")
    _git(seed, "clone", "-q", "--bare", str(seed), str(remote))
    _git(seed, "remote", "add", "origin", str(remote))
    _git(seed, "clone", "-q", str(remote), str(klon))
    # #5586: keine lokale advice-Konfiguration; der Fernprozess muss sie vererben.
    alt = _git(klon, "rev-parse", "HEAD")
    (seed / "scripts" / "orca_ticket.py").write_text(ziel_orte + "def ziel(): return 'frisch'\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-qm", "neu")
    _git(seed, "push", "-q", "origin", "main")
    neu = _git(seed, "rev-parse", "HEAD")
    if zustand == "dirty":
        (klon / "stand.txt").write_text("lokal\n", encoding="utf-8")
    if zustand == "commit":
        _git(klon, "commit", "--allow-empty", "-qm", "eigen")
    vorher = _git(klon, "rev-parse", "HEAD")
    caller = Fake(tmp_path / "caller", monkeypatch)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: str(klon))
    monkeypatch.setattr(caller, "git", lambda *a, cwd=None: SimpleNamespace(stdout=neu))
    original = caller.orca
    ausgabe = []

    def orca(*args, **kw):
        if args[:2] == ("terminal", "create"):
            command = args[args.index("--command") + 1]
            encoded = re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", command).group(1)
            code = base64.b64decode(encoded).decode("utf-8")
            caller.ferncode = code
            # Systemgrenze: erster Fetch kann mit anderem Abruf kollidieren.
            # Nachzug und sein erneuter Fetch/Merge bleiben echte Git-Prozesse.
            code = ("import subprocess, json\n"
                    "import sys\nsys.path.insert(0, 'scripts')\n"
                    "from start_hilfe import verborgen_kwargs\n"
                    "_real_run = subprocess.run\n"
                    "_fetch_fehler = " + repr(vorab_fetch_fehler) + "\n"
                    "_stoerung = " + repr(fetch_stoerung) + "\n"
                    "_bytes_bei = " + repr(bytes_bei) + "\n"
                    "_fetch_anzahl = 0\n"
                    "def _probe_run(argv, **kw):\n"
                    "    global _fetch_fehler, _fetch_anzahl\n"
                    "    if 'fetch' in argv or 'nachziehen-kind' in argv:\n"
                    "        env = kw.get('env', {})\n"
                    "        schutz = {k: env[k] for k in ('GIT_TERMINAL_PROMPT', 'GCM_INTERACTIVE',\n"
                    "                  'GIT_HTTP_LOW_SPEED_LIMIT', 'GIT_HTTP_LOW_SPEED_TIME', 'GIT_CONFIG_COUNT') if k in env}\n"
                    "        for i in range(int(env.get('GIT_CONFIG_COUNT', '0'))):\n"
                    "            key, value = f'GIT_CONFIG_KEY_{i}', f'GIT_CONFIG_VALUE_{i}'\n"
                    "            if key in env:\n"
                    "                schutz[key] = env[key]\n"
                    "                if env[key] in ('test.erhalten', 'advice.diverging') and value in env:\n"
                    "                    schutz[value] = env[value]\n"
                    "        print('TEST_ENV ' + json.dumps(schutz))\n"
                    "    if argv[:4] == ['git', 'fetch', 'origin', 'main']:\n"
                    "        _fetch_anzahl += 1\n"
                    "        print('TEST_FETCH ' + str(_fetch_anzahl))\n"
                    "        if _stoerung == 'dauer' or (_stoerung == 'einmal' and _fetch_anzahl == 1):\n"
                    "            raise subprocess.CalledProcessError(1, argv, stderr='Fetch-Fehler ' + str(_fetch_anzahl))\n"
                    "    if (_bytes_bei == 'git' and 'fetch' in argv) or (_bytes_bei == 'nachzug' and 'nachziehen-kind' in argv):\n"
                    # Echte Pipe-Decodierung, nur Fremdprogramm an der Systemgrenze ersetzt.
                    # #5586: Doppelt maskiert, damit erst das Kind Byte 0xFC und Newline auswertet.
                    "        return _real_run([sys.executable, '-c', \"import os; os.write(2, b'Git-Grund: \\\\xfc\\\\n'); raise SystemExit(1)\"], **kw, **verborgen_kwargs())\n"
                    "    if _fetch_fehler and argv[:4] == ['git', 'fetch', 'origin', 'main']:\n"
                    "        _fetch_fehler = False\n"
                    # #5586: konkurrierender Abruf hat origin/main schon aktualisiert;
                    # der eigene meldet trotzdem Fehler. Ohne neuen lokalen Ref gibt
                    # nachziehen_kind bestimmungsgemaess nur 'schon aktuell' zurueck.
                    "        _real_run(argv, **kw)\n"
                    "        raise subprocess.CalledProcessError(1, argv, stderr='Vorab-Fetch kollidiert')\n"
                    "    return _real_run(argv, **kw)\n"
                    "subprocess.run = _probe_run\n" + code)
            r = subprocess.run([sys.executable, "-c", code], cwd=klon, capture_output=True,
                               text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
            ausgabe.extend(r.stdout.splitlines())
            ausgabe.append(f"KS_ENDE_EXIT {r.returncode}")
            return {"terminal": {"handle": "test"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": ausgabe, "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        return original(*args, **kw)
    monkeypatch.setattr(caller, "orca", orca)
    return caller, klon, alt, neu, vorher, ausgabe


@pytest.mark.parametrize("befehl", ["ende", "neustart"])
def test_pruefen_spult_nicht_vor(tmp_path, monkeypatch, befehl):
    caller, klon, alt, _, vorher, ausgabe = _fernwelt(tmp_path, monkeypatch, "sauber")
    status = _git(klon, "status", "--porcelain")
    assert _git(klon, "rev-parse", "origin/main") == alt
    args = SimpleNamespace(rechner="Hans02", ticket=900, nr="900", hans_wort=None,
                           pruefen=True, agent=None, model=None, selbst=False,
                           abbrechen=False, geprueft=False, trotzdem=False,
                           selbst_lauf=False, zeichen=None, rolle=None)
    # Starter-Sicht ist eine Orca-Grenze; Fern-Einstieg und Git bleiben echt.
    monkeypatch.setattr(ot, "eltern_selektor", lambda *a, **k: "id:test::D:/ticket/901-starter")
    with pytest.raises(ot.Abbruch) as exc:
        if befehl == "ende":
            ot.fern_beenden(caller, args)
        else:
            ot.fern_neustart(caller, args, "starter")
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert _git(klon, "rev-parse", "origin/main") == alt
    assert _git(klon, "status", "--porcelain") == status
    assert not any(z.startswith(("TEST_FETCH ", "TEST_ENV ")) for z in ausgabe), ausgabe
    assert "'fetch'" not in caller.ferncode
    assert "nachziehen-kind" not in caller.ferncode
    assert "Klon am Rechner Hans02 veraltet: dort git pull --ff-only" in str(exc.value)
    assert "--pruefen liest nur; ohne --pruefen wird vorgespult" in str(exc.value)


def test_fern_lauf_spult_sauberen_klon_vor(tmp_path, monkeypatch):
    caller, klon, alt, neu, _, ausgabe = _fernwelt(tmp_path, monkeypatch, "sauber")
    assert _git(klon, "rev-parse", "origin/main") == alt
    def ziel():
        pass
    assert "frisch" in ot.fern_lauf(caller, "Hans02", "900", [ziel], "ziel()", "Hans02")
    assert _git(klon, "rev-parse", "HEAD") == neu
    assert any("vorgespult" in z for z in ausgabe)


@pytest.mark.parametrize("zustand", ["dirty", "commit"])
def test_fern_lauf_laesst_unsauberen_klon_stehen(tmp_path, monkeypatch, zustand):
    caller, klon, _, _, vorher, ausgabe = _fernwelt(tmp_path, monkeypatch, zustand)
    status = _git(klon, "status", "--porcelain")
    inhalt = (klon / "stand.txt").read_bytes()
    def ziel():
        pass
    with pytest.raises(ot.Abbruch, match="Klon am Rechner Hans02 veraltet: dort git pull --ff-only"):
        ot.fern_lauf(caller, "Hans02", "900", [ziel], "ziel()", "Hans02")
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert _git(klon, "status", "--porcelain") == status
    assert (klon / "stand.txt").read_bytes() == inhalt
    # #5586: der ganze Nachzug-Grund bleibt lesbar, auch ohne lokale advice-Konfiguration.
    grund = "Aenderungen" if zustand == "dirty" else "Not possible to fast-forward"
    assert any(grund in z for z in ausgabe), ausgabe


@pytest.mark.parametrize("absender", [None, "aufrufer"])
@pytest.mark.parametrize("rest", [False, True])
@pytest.mark.parametrize("abschluss", [False, True])
def test_handgriff_zeile_von_ende_traegt_endemarke(tmp_path, monkeypatch, absender, rest, abschluss):
    if absender is None:
        monkeypatch.delenv(av.SESSION_ENV, raising=False)
    else:
        monkeypatch.setenv(av.SESSION_ENV, absender)
    calls = []
    def run(argv, **kw):
        assert "halte_tafel.py" in str(argv[1]) and argv[2] == "handgriff"
        calls.append(kw)
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(ot.subprocess, "run", run)
    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            if not rest:
                raise ot.Abbruch("verweigert")
            return {}
        return {"truncated": False, "worktrees": [{"id": "rest"}]}
    naht = SimpleNamespace(orca=orca, gh=lambda *a, **k: None)
    def raeumen():
        with pytest.raises(ot.Abbruch, match="Handgriff"):
            ot._orca_rest_raeumen(naht, "900", {"id": "rest"}, tafel_nach_rm=True)
    if abschluss:
        with ot.ende_kommentare(naht, "900"):
            raeumen()
    else:
        raeumen()  # derselbe Helfer aus ruhen/werkstueck_raeumen bleibt unveraendert
    assert len(calls) == 1
    env = calls[0].get("env")
    if abschluss:
        assert env is not None and env[av.SESSION_ENV] == "ende-900"
        text = "Handgriff" + av.sitzungsmarke(env[av.SESSION_ENV])
        f, p, g, s = _herz(monkeypatch, text)
        assert hz.kommentar_zustellen(**f) == (0, "gefiltert")
        assert p[0]["grund"] == "ende_kommentar" and not g and not s
    else:
        assert env is None or env.get(av.SESSION_ENV) == absender


@pytest.mark.parametrize("zustand", ["sauber", "dirty"])
def test_gescheiterter_vorab_fetch_entscheidet_nicht(tmp_path, monkeypatch, zustand):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "test.erhalten")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "ja")
    caller, klon, _, neu, vorher, ausgabe = _fernwelt(
        tmp_path, monkeypatch, zustand, vorab_fetch_fehler=True)
    def ziel():
        pass
    if zustand == "sauber":
        assert "frisch" in ot.fern_lauf(caller, "Hans02", "900", [ziel], "ziel()", "Hans02")
        assert _git(klon, "rev-parse", "HEAD") == neu
    else:
        with pytest.raises(ot.Abbruch) as exc:
            ot.fern_lauf(caller, "Hans02", "900", [ziel], "ziel()", "Hans02")
        assert "Vorab-Fetch kollidiert" in str(exc.value)
        assert "Aenderungen" in str(exc.value)
        assert _git(klon, "rev-parse", "HEAD") == vorher
    envs = [json.loads(z[len("TEST_ENV "):]) for z in ausgabe if z.startswith("TEST_ENV ")]
    # #5586 N4: nach erstem Fehler genau eine Wiederholung vor dem Nachzug.
    assert len(envs) == 3  # Vorab-Fetch, Wiederholung und Nachzug
    for env in envs:
        for key, value in {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never",
                           "GIT_HTTP_LOW_SPEED_LIMIT": "1000", "GIT_HTTP_LOW_SPEED_TIME": "20",
                           "GIT_CONFIG_KEY_0": "test.erhalten", "GIT_CONFIG_VALUE_0": "ja"}.items():
            assert env[key] == value
        count = int(env["GIT_CONFIG_COUNT"])
        assert any(env[f"GIT_CONFIG_KEY_{i}"] == "advice.diverging"
                   and env[f"GIT_CONFIG_VALUE_{i}"] == "false" for i in range(count))


@pytest.mark.parametrize("rechner", ["Hans-Mini", " HANS-MINI "])
def test_rueckhalt_gilt_fuer_jede_schreibweise(tmp_path, monkeypatch, rechner):
    caller, klon, _, _, vorher, ausgabe = _fernwelt(tmp_path, monkeypatch, "sauber")
    status = _git(klon, "status", "--porcelain")
    def ziel():
        pass
    with pytest.raises(ot.Abbruch, match="Vorspulen fuer diesen Rechner zurueckgehalten"):
        ot.fern_lauf(caller, rechner, "900", [ziel], "ziel()", "Mini-PC")
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert _git(klon, "status", "--porcelain") == status
    assert not any(z.startswith("TEST_ENV ") for z in ausgabe)


@pytest.mark.parametrize("rechner", ["Hans02", "razer"])
@pytest.mark.parametrize("stoerung", ["einmal", "dauer"])
def test_einmaliger_fetch_fehler_wird_wiederholt(tmp_path, monkeypatch, rechner, stoerung):
    caller, klon, alt, neu, vorher, ausgabe = _fernwelt(
        tmp_path, monkeypatch, "sauber", fetch_stoerung=stoerung)
    assert _git(klon, "rev-parse", "origin/main") == alt
    def ziel():
        pass
    if stoerung == "einmal":
        assert "frisch" in ot.fern_lauf(caller, rechner, "900", [ziel], "ziel()", rechner)
        assert _git(klon, "rev-parse", "HEAD") == neu
    else:
        with pytest.raises(ot.Abbruch) as exc:
            ot.fern_lauf(caller, rechner, "900", [ziel], "ziel()", rechner)
        assert "Fetch-Fehler 1" in str(exc.value) and "Fetch-Fehler 2" in str(exc.value)
        assert _git(klon, "rev-parse", "HEAD") == vorher
    assert [z for z in ausgabe if z.startswith("TEST_FETCH ")] == ["TEST_FETCH 1", "TEST_FETCH 2"]


@pytest.mark.parametrize("bytes_bei", ["git", "nachzug"])
def test_git_ausgabe_ohne_utf8_bleibt_lesbarer_abbruch(tmp_path, monkeypatch, bytes_bei):
    caller, klon, _, _, vorher, _ = _fernwelt(tmp_path, monkeypatch, "dirty", bytes_bei=bytes_bei)
    status = _git(klon, "status", "--porcelain")
    def ziel():
        pass
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_lauf(caller, "Hans02", "900", [ziel], "ziel()", "Hans02")
    assert "Git-Grund: \ufffd" in str(exc.value)
    assert "UnicodeDecodeError" not in str(exc.value)
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert _git(klon, "status", "--porcelain") == status


@pytest.mark.parametrize("rechner", ["runtime:mini-id", "unbekannt", " UNBEKANNT "])
def test_unbekannter_rechner_wird_nicht_vorgespult(tmp_path, monkeypatch, rechner):
    caller, klon, _, _, vorher, ausgabe = _fernwelt(tmp_path, monkeypatch, "sauber")
    status = _git(klon, "status", "--porcelain")
    def ziel():
        pass
    with pytest.raises(ot.Abbruch, match="nicht in config/rechner.json"):
        ot.fern_lauf(caller, rechner, "900", [ziel], "ziel()", "Mini-PC")
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert _git(klon, "status", "--porcelain") == status
    assert not any(z.startswith("TEST_ENV ") for z in ausgabe)
    assert "nachziehen-kind" not in caller.ferncode
    assert "'fetch'" not in caller.ferncode


@pytest.mark.parametrize("suffix", [
    "\n\n> <!-- ks-sitzung ende-900 -->", " <!-- ks-sitzung ende-900 -->",
    "\n<!-- ks-sitzung ende-900 -->", "\r\n\r\n> <!-- ks-sitzung ende-900 -->"])
def test_zitiertes_ende_kennzeichen_weckt(monkeypatch, capsys, suffix):
    text = "Bitte weiter; zitiert wird nur die Kennung:" + suffix
    f, p, g, s = _herz(monkeypatch, text)
    assert hz.kommentar_zustellen(**f) == (0, "gesendet")
    assert p[0]["ergebnis"] == "gesendet" and len(g) == 1 and s == ["900"]
    assert hz.cmd_trocken(None) == 0
    assert "es wuerde gesendet" in capsys.readouterr().out
    assert av.marke_abtrennen(text) == (text, None)


def test_zurueckgehaltener_rechner_wird_nicht_vorgespult(tmp_path, monkeypatch):
    assert ot.lade_rechner()["hans-mini"]["vorspulen"] is False
    caller, klon, _, _, vorher, ausgabe = _fernwelt(tmp_path, monkeypatch, "sauber")
    def ziel():
        pass
    with pytest.raises(ot.Abbruch, match="Vorspulen fuer diesen Rechner zurueckgehalten"):
        ot.fern_lauf(caller, "hans-mini", "900", [ziel], "ziel()", "Mini-PC")
    assert _git(klon, "rev-parse", "HEAD") == vorher
    assert not any(z.startswith("TEST_ENV ") for z in ausgabe)
