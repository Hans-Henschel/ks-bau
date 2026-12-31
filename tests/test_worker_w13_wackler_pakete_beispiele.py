"""W13/#2807 E0: Beispiele 1–8 und 10–15, vor dem Bau absichtlich rot.
Schreib-Scope: nur diese Datei. Produkt-Abhaengigkeiten (read-only):
worker_pakete, worker_ideen, worker_ablage, worker_wackler, worker_start,
worker_tafel, docs/worker/wackler.md und die fünf worker_pakete.LISTEN.
Weitere Schreib-Abhaengigkeiten: leer. Conftest bewacht KS_ABLAGE_ORDNER.
V5: Lastprobe erst vor Landung des Produkt-Baus; jetzt absichtlich ROT.

Explizit festgelegte offene Signaturen, keine adaptive Erkennung:
- worker_ablage.gedaechtnis_export() ohne Parameter -> dict mit Listen
  laeufe, tests, fixes, abschluesse; abschluesse=[{test, abgeschlossen}],
  fixes=[{test, fix_zeit, fix_commit, gesetzt}], Zeiten als UTC-ISO-Text.
- lauf_schreiben(..., *, beobachtungen=None): beobachtungen ist
  {laeufe:[Lauf], tests:[Test]}; dieselben Listen stehen im Export.
  Lauf={lauf_id:int, versuch:int, head_sha, baum, zeit:UTC-ISO,
        ergebnis:success|failure, art:"test", eintraege:list, tests:list}.
  Test={test, lauf_id:int, versuch:int, ergebnis:rot|gruen,
        quelle:log|junit, einziger:bool}.
- Skript-Treiber: worker_wackler.main(["--json", "--gedaechtnis", DATEI],
  gh=welt.gh, gh_bin=welt.gh_bin, jetzt=JETZT) -> int, stdout JSON.
  DATEI: UTF-8-JSON mit genau dem gedaechtnis_export()-Objekt.
- worker_start.Aussen.festes_skript(..., *, gedaechtnis=None) transportiert
  dieses Objekt als --gedaechtnis DATEI; nicht an andere Routinen.
  Nur subprocess.run wird als Prozess-Transport ersetzt.
- worker_pakete.pin_abweichungen(pins) -> Liste
  [{paket, versionen:{liste:version}, hauptsprung:bool}].
- worker_ablage.fall_fix(test, commit): Commit-Aufloesung an der Naht
  ticket_sitzung._gh("api", "repos/{owner}/{repo}/commits/"+commit)
  -> JSON {sha, commit:{committer:{date}, message}}; unbekannt: WorkerFehler.
  worker_tafel.main(["fall-fix", test, commit]) delegiert nur an fall_fix.
- fix_vorschlaege=[{test, commit, zeit, nachricht}], nachmessung wie Auftrag,
  zaehlung.dauerhaft_rot = Anzahl Tests mit Rot-Anteil >0.5.
  Vorschlag-Suche: gh api repos/{owner}/{repo}/commits?sha=main --paginate
  -> JSON-Liste derselben Commit-Form; Compare wie Auftrag mit --jq .status.
Alle Zeiten fest UTC; nur gh, Netz, Git, Modell und Transport sind Fakes.
"""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import inspect
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
JETZT = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
HEUTE = date(2026, 11, 23)
ZEIT = "2026-11-20T12:00:00Z"
T = "tests/test_dummy.py::test_beispiel_25"
U = "tests/test_dummy.py::test_b6_kinder_waehrend_stopp"
F = "f" * 40
EXPORT_FELDER = {"laeufe", "tests", "fixes", "abschluesse"}
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Abnahme treibt echte Starter-, Tafel- und SQLite-Wege; "
                        "Prozess-Transport im Prozess eingespritzt, kein Kindprozess.",
    zustaendig="Ticket #2807 (W13)")


@pytest.fixture(autouse=True)
def isoliert(monkeypatch, tmp_path, _ablage_ordner_isoliert):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    vorher = set(sys.modules)
    common = tmp_path / "wurzel" / ".git"
    common.mkdir(parents=True)

    def verboten(*args, **kwargs):
        raise AssertionError("W13: echter Prozess/Netz-Zugriff verboten: %r" % (args,))

    def ortsprobe(argv, **kwargs):
        assert argv[:2] == ["git", "-C"] and Path(argv[2]) == ROOT, argv
        assert argv[3:] == ["rev-parse", "--path-format=absolute",
                           "--git-common-dir", "--show-toplevel"], argv
        return subprocess.CompletedProcess(argv, 0, f"{common.as_posix()}\n{ROOT.as_posix()}\n", "")

    monkeypatch.setattr(subprocess, "run", ortsprobe)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(urllib.request, "urlopen", verboten)
    import worker_ablage as wa
    import worker_start as ws

    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is not None, "W13 erwartet zonierte Uhr"
            return JETZT.astimezone(tz)

    monkeypatch.setattr(wa, "datetime", Uhr)
    # Modul-lokale Uhr: stdlib.datetime bleibt fuer Wacklers isinstance intakt.
    monkeypatch.setattr(ws, "datetime", SimpleNamespace(**(vars(ws.datetime) | {"datetime": Uhr})))
    try:
        yield
    finally:
        for name in set(sys.modules) - vorher:
            pfad = getattr(sys.modules[name], "__file__", None)
            if pfad is not None and Path(pfad).is_relative_to(ROOT):
                sys.modules.pop(name)


def neu(modul, name):
    funktion = getattr(modul, name, None)
    assert funktion is not None, f"{modul.__name__}.{name} fehlt noch"
    return funktion


def leer():
    return {"laeufe": [], "tests": [], "fixes": [], "abschluesse": []}


def export():
    import worker_ablage as wa
    daten = neu(wa, "gedaechtnis_export")()
    assert EXPORT_FELDER <= daten.keys(), daten
    assert all(isinstance(daten[k], list) for k in EXPORT_FELDER), daten
    return daten


def ziel():
    return Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite"


def sql(text):
    with sqlite3.connect(ziel()) as db:
        return db.execute(text).fetchall()


def speichern(beobachtungen, melden=(), *, art="bericht"):
    import worker_ablage as wa
    parameter = inspect.signature(wa.lauf_schreiben).parameters
    assert "beobachtungen" in parameter, "lauf_schreiben: beobachtungen fehlt noch"
    assert parameter["beobachtungen"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter["beobachtungen"].default is None
    return wa.lauf_schreiben("wackler", art, "W13 Bericht", list(melden), bool(melden),
                            lauf_datum=HEUTE, gestartet=ZEIT, beendet=ZEIT,
                            beobachtungen=beobachtungen, exit_code=int(art == "fehler"))


def lauf(nr, *, rot=(), zeit="2026-11-19T08:00:00Z", versuch=1,
         gruen=(T,), sha=None, baum=None):
    return {"lauf_id": nr, "versuch": versuch,
            "head_sha": f"sha{nr}" if sha is None else sha,
            "baum": f"baum{nr}" if baum is None else baum,
            "zeit": zeit, "ergebnis": "failure" if rot else "success", "art": "test",
            "eintraege": [{"test": t, "ergebnis": "rot"} for t in rot],
            "tests": list(rot if rot else gruen)}


def beobachtet(*laeufe):
    tests = [{"test": t, "lauf_id": r["lauf_id"], "versuch": r["versuch"],
              "ergebnis": "rot" if r["ergebnis"] == "failure" else "gruen",
              "quelle": "log" if r["ergebnis"] == "failure" else "junit",
              "einziger": r["ergebnis"] == "failure" and len(r["tests"]) == 1}
             for r in laeufe for t in r["tests"]]
    return {"laeufe": list(laeufe), "tests": tests}


class Welt:
    """Strikte gh-REST-Grenze; nur benannte Antworten, kein Fallback."""
    def __init__(self, *laeufe):
        self.laeufe = list(laeufe)
        self.aufrufe, self.vorschlaege = [], []
        self.vergleiche, self.commits = {}, {}

    def gh(self, *args):
        import worker_wackler as ww
        assert args[0] == "api" and args[1].startswith(ww.REPO), args
        assert not {"-X", "--method", "-f", "-F", "--input"}.intersection(args), args
        self.aufrufe.append(args)
        pfad = args[1][len(ww.REPO):]
        roh = pfad.split("?")[0]
        if roh == "actions/workflows/ks-tests-pc.yml/runs":
            m = re.search(r"created=([^&]+)\.\.([^&]+)&", pfad)
            assert m, pfad
            a, b = m.groups()
            finale = {}
            for r in self.laeufe:
                nr = r["lauf_id"]
                if nr not in finale or r["versuch"] > finale[nr]["versuch"]:
                    finale[nr] = r
            return "\n".join(json.dumps({"id": r["lauf_id"], "run_attempt": r["versuch"],
                "head_sha": r["head_sha"], "conclusion": r["ergebnis"], "event": "merge_group",
                "created_at": r["zeit"], "html_url": f"https://example.org/runs/{r['lauf_id']}"})
                for r in finale.values() if a <= r["zeit"] <= b)
        if roh.startswith("git/commits/"):
            treffer = {r["baum"] for r in self.laeufe if r["head_sha"] == roh.removeprefix("git/commits/")}
            assert len(treffer) == 1, (roh, treffer)
            return next(iter(treffer))
        m = re.fullmatch(r"actions/runs/(\d+)/attempts/(\d+)(/jobs)?", roh)
        if m:
            nr, versuch = int(m[1]), int(m[2])
            treffer = [r for r in self.laeufe if (r["lauf_id"], r["versuch"]) == (nr, versuch)]
            assert len(treffer) == 1, (nr, versuch)
            r = treffer[0]
            if m[3] is None:
                return json.dumps({"conclusion": r["ergebnis"], "run_started_at": r["zeit"],
                                   "html_url": f"https://example.org/runs/{nr}/attempts/{versuch}"})
            return json.dumps({"total_count": 1, "jobs": [{"id": nr * 100 + versuch,
                "name": "ks-tests-teil 1", "conclusion": r["ergebnis"],
                "steps": [{"name": "Testlauf (Bau-Auswahl, xdist 6)", "conclusion": r["ergebnis"]}]}]})
        m = re.fullmatch(r"actions/jobs/(\d+)/logs", roh)
        if m:
            nr, versuch = divmod(int(m[1]), 100)
            treffer = [r for r in self.laeufe if (r["lauf_id"], r["versuch"]) == (nr, versuch)]
            assert len(treffer) == 1, (nr, versuch)
            r = treffer[0]
            return "Stufe voll (KS_TESTSTUFE nicht gesetzt)\n" + "\n".join(
                f"FAILED {t} - AssertionError: W13" for t in r["tests"] if r["ergebnis"] == "failure")
        if re.fullmatch(r"check-runs/\d+/annotations", roh):
            return "[]"
        m = re.fullmatch(r"actions/runs/(\d+)/artifacts", roh)
        if m:
            assert any(r["lauf_id"] == int(m[1]) for r in self.laeufe), roh
            return json.dumps({"total_count": 1, "artifacts": [
                {"id": int(m[1]), "name": "junit-teil-1", "expired": False}]})
        if roh.startswith("compare/"):
            assert args[2:] == ("--jq", ".status"), args
            schluessel = roh.removeprefix("compare/")
            assert schluessel in self.vergleiche, schluessel
            wert = self.vergleiche[schluessel]
            if wert == "404":
                raise ww.GhFehler(404, "HTTP 404 compare")
            return wert
        if roh == "commits":
            assert pfad == "commits?sha=main" and args[2:] == ("--paginate",), args
            return json.dumps(self.vorschlaege)
        if roh.startswith("commits/"):
            commit = roh.removeprefix("commits/")
            assert args[2:] == (), args
            if commit not in self.commits:
                raise SystemExit("HTTP 404 unbekannter Commit " + commit)
            return json.dumps(self.commits[commit])
        raise AssertionError("W13: unerwarteter gh-Aufruf " + repr(args))

    def gh_bin(self, *args):
        assert args[:1] == ("api",) and len(args) == 2, args
        m = re.fullmatch(r"repos/Hans-Henschel/kalter-stern/actions/artifacts/(\d+)/zip", args[1])
        assert m, args
        self.aufrufe.append(args)
        treffer = [r for r in self.laeufe if r["lauf_id"] == int(m[1])]
        assert treffer, args
        r = max(treffer, key=lambda x: x["versuch"])
        suite = ET.Element("testsuite")
        for t in r["tests"]:
            pfad, name = t.split("::")
            tc = ET.SubElement(suite, "testcase", classname=pfad[:-3].replace("/", "."), name=name)
            if r["ergebnis"] == "failure":
                ET.SubElement(tc, "failure")
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            z.writestr("junit.xml", ET.tostring(suite))
        return puffer.getvalue()


def routine(tmp_path, welt, gedaechtnis=None, *, jetzt=JETZT):
    import worker_wackler as ww
    pfad = tmp_path / "gedaechtnis.json"
    pfad.write_text(json.dumps(leer() if gedaechtnis is None else gedaechtnis), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = ww.main(["--json", "--gedaechtnis", str(pfad)], gh=welt.gh,
                         gh_bin=welt.gh_bin, jetzt=jetzt)
        except SystemExit as exc:
            pytest.fail(f"W13 --gedaechtnis fehlt noch: Exit {exc.code}: {err.getvalue()}")
    assert rc == 0, (rc, out.getvalue(), err.getvalue())
    assert out.getvalue().strip().startswith("{"), out.getvalue()
    return json.loads(out.getvalue())


def verdachtswelt(*, baeume=3, tage=2, andere=4, gruene=20, mehrere=False):
    rote = [lauf(1 + i, rot=(T, U) if mehrere else (T,),
                 zeit=f"2026-11-{19 + i % tage:02d}T08:00:00Z") for i in range(baeume)]
    rest = [lauf(1 + baeume + i, rot=(f"tests/test_andere.py::test_{i}",),
                 zeit="2026-11-19T09:00:00Z") for i in range(andere)]
    return Welt(*rote, *rest, *[lauf(1 + baeume + andere + i,
                                   zeit="2026-11-20T08:00:00Z") for i in range(gruene)])


def fixdaten():
    return {"sha": F, "commit": {"committer": {"date": ZEIT}, "message": "Fix test_beispiel_25"}}


def fix_setzen(monkeypatch, welt):
    import ticket_sitzung as ts
    import worker_ablage as wa
    welt.commits[F] = fixdaten()
    monkeypatch.setattr(ts, "_gh", welt.gh)
    neu(wa, "fall_fix")(T, F)


def nachmessbasis():
    # p=0,02: ein roter von 50 beobachteten Versuchen, vor dem Fix.
    return beobachtet(lauf(1, rot=(T,)), *[lauf(i) for i in range(2, 51)])


def nachmessung(daten):
    assert "nachmessung" in daten, "Ergebnis-Feld nachmessung fehlt noch"
    treffer = [n for n in daten["nachmessung"] if n["test"] == T]
    assert len(treffer) == 1, daten
    return treffer[0]


def starter(monkeypatch, tmp_path, daten, *, routine_name="wackler", fehler=False, modell=True):
    """Echter Aussen.festes_skript-Tempdateiweg; nur subprocess.run ist Transport-Fake."""
    import worker_start as ws
    root = tmp_path / ("welt-" + routine_name)
    (root / ".git").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(exist_ok=True)
    (root / "docs/worker").mkdir(parents=True, exist_ok=True)
    for name in ("worker_start.py", "worker_" + routine_name + ".py"):
        shutil.copyfile(ROOT / "scripts" / name, root / "scripts" / name)
    auftrag = (ROOT / "docs/worker" / (routine_name + ".md")).read_text(encoding="utf-8")
    if not modell:
        auftrag = re.sub(r"modell: ja[^\n]*", "modell: nein", auftrag)
    (root / "docs/worker" / (routine_name + ".md")).write_text(auftrag, encoding="utf-8")
    aufrufe, prompts, kommentare = [], [], []

    def prozess(argv, **kwargs):
        assert argv[:2] == [sys.executable, str(root / "scripts" / ("worker_" + routine_name + ".py"))], argv
        assert "--json" in argv, argv
        erinnerung = None
        if "--gedaechtnis" in argv:
            pfad = Path(argv[argv.index("--gedaechtnis") + 1])
            assert pfad.is_file(), "Gedächtnis muss beim Skript-Aufruf als Datei existieren"
            erinnerung = json.loads(pfad.read_text(encoding="utf-8"))
        aufrufe.append((list(argv), erinnerung))
        return subprocess.CompletedProcess(argv, int(fehler), json.dumps(deepcopy(daten)),
                                           "W13 Skript Exit 1" if fehler else "")

    monkeypatch.setattr(subprocess, "run", prozess)

    class Aussen(ws.Aussen):
        def git(self, *args):
            if args[:1] == ("show",):
                return auftrag
            assert args[0] in ("fetch", "rev-parse"), args
            return "a" * 40

        def waehle(self, *, benutzt=()):
            from _worker_ablage import wahl_aus_testdaten
            return wahl_aus_testdaten([("test", "modell")], benutzt=benutzt)

        def adapter(self, argv):
            if argv == ["run", "--help"]:
                return 0, ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE, ""
            assert "--prompt-file" in argv, argv
            prompts.append(Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
            return 0, json.dumps({"cli": "test", "model": "modell", "raw_output": "Modell schweigt zu Fällen.",
                                  "meta": {"returncode": 0, "run_status": "ok"}}), ""

        def ticket_kommentieren(self, nr, text):
            kommentare.append((str(nr), text))

        def gh_lesen(self, *args):
            raise AssertionError("W13 unerwartetes gh_lesen: " + repr(args))

    aussen = Aussen(root)

    def starten(*, trocken=False):
        ausgabe = []
        rc = ws.starten(routine_name, trocken, root=root, main_root=root, aussen=aussen,
                        heute=HEUTE, ausgabe=ausgabe.append)
        return rc, "\n".join(ausgabe)

    return starten, aufrufe, prompts, kommentare


def skriptdaten(melden=(), beobachtungen=None):
    daten = {"routine": "wackler", "geraeumt": [], "uebersprungen": [], "warnungen": [],
             "melden": list(melden), "zaehlung": {}}
    if beobachtungen is not None:
        daten["beobachtungen"] = beobachtungen
    return daten


def paketfund(paket, version, fix, *, nr="CVE-W13"):
    return {"nr": 0, "grund": "sicherheit", "detail": f"{paket}=={version}:{nr}",
            "paket": paket, "version": version, "id": nr, "behoben_ab": list(fix),
            "listen": ["requirements-stack.txt"], "quelle": "pip-audit"}


def audit(*fixlisten):
    return {"liste": {"dependencies": [{"name": "pillow", "version": "12.2.0",
        "vulns": [{"id": f"CVE-{i}", "fix_versions": fixes}
                  for i, fixes in enumerate(fixlisten)]}]}}


def test_beispiel_1_hauptsprung_steht_am_fund():
    """Hauptsprung steht am Fund (E1)."""
    import worker_pakete as wp
    eins = wp.python_funde(audit(["13.0.0"]))[0][0]
    zwei = wp.python_funde(audit(["12.3.0", "13.0.0"]))[0][0]
    ohne_fix_versions = audit([])
    del ohne_fix_versions["liste"]["dependencies"][0]["vulns"][0]["fix_versions"]
    ohne = wp.python_funde(ohne_fix_versions)[0][0]
    assert "fix_hauptsprung" in eins, "Fund: fix_hauptsprung fehlt noch"
    assert eins["fix_hauptsprung"] is True
    assert zwei["fix_hauptsprung"] is False
    assert ohne["fix_hauptsprung"] is False
    npm = wp.npm_funde({"vulnerabilities": {"x": {"via": [{"source": 1}],
        "nodes": ["node_modules/x"], "fixAvailable": True}}},
        json.dumps({"packages": {"node_modules/x": {"version": "1.0"}}}))[0]
    assert len(npm) == 1 and "fix_hauptsprung" not in npm[0]


def test_beispiel_2_alte_achse_bleibt():
    """Alte Achse bleibt."""
    import worker_pakete as wp
    pins = {"liste": [("pillow", "12.2.0")]}
    for neueste, erwartet in (("13.0.0", True), ("12.3.0", False)):
        updates, warnungen = wp.updates_und_warnungen(pins, {"pillow": {"version": neueste}})
        assert not warnungen and len(updates) == 1
        assert updates[0]["hauptversion_hoeher"] is erwartet
        for fixes, sprung in ((["13.0.0"], True), (["12.3.0", "13.0.0"], False)):
            fund = wp.python_funde(audit(fixes))[0][0]
            assert "fix_hauptsprung" in fund, "Neue Fix-Achse fehlt noch am Fund"
            assert fund["fix_hauptsprung"] is sprung
            assert wp.updates_und_warnungen(pins, {"pillow": {"version": neueste}})[0] == updates


def test_beispiel_4_verdacht_wird_gemeldet(tmp_path):
    """Verdacht wird gemeldet (E4)."""
    import worker_wackler as ww
    daten = routine(tmp_path, verdachtswelt())
    assert getattr(ww, "VERDACHT_BAEUME", None) == 3
    assert getattr(ww, "VERDACHT_TAGE", None) == 2
    assert getattr(ww, "ROT_ANTEIL_MAX", None) == 0.5
    assert len(daten["melden"]) == 1, daten
    assert daten["melden"][0] == {
        "nr": 0, "grund": "wackler-verdacht", "detail": T, "baeume": 3, "tage": 2,
        "rot_anteil": pytest.approx(3 / 27), "laeufe": [1, 2, 3],
        "zuletzt": "2026-11-20T08:00:00Z", "beleg": "wiederholung", "bestaetigung": "wiederholung"}
    assert not any(m["grund"] == "wackler" and m["detail"] == T for m in daten["melden"])


def test_beispiel_5_kein_verdacht_wo_er_nicht_traegt(tmp_path):
    """Kein Verdacht, wo er nicht trägt (E4)."""
    faelle = [verdachtswelt(baeume=2), verdachtswelt(tage=1),
              verdachtswelt(andere=0, gruene=2), verdachtswelt(mehrere=True)]
    for index, welt in enumerate(faelle):
        daten = routine(tmp_path, welt)
        assert not any(m["grund"] == "wackler-verdacht" for m in daten["melden"]), (index, daten)
        assert "dauerhaft_rot" in daten["zaehlung"], "Zahl dauerhaft rot fehlt noch"
        if index == 2:
            assert daten["zaehlung"]["dauerhaft_rot"] == 1
            import worker_wackler as ww
            assert "dauerhaft rot" in ww.klartext(daten).lower()


def test_beispiel_7_nachmessung(monkeypatch, tmp_path):
    """Nachmessung (E5)."""
    import worker_wackler as ww
    speichern(nachmessbasis())
    welt = Welt(*[lauf(100 + i, zeit="2026-11-21T08:00:00Z") for i in range(40)])
    fix_setzen(monkeypatch, welt)
    assert max(20, math.ceil(math.log(0.05) / math.log(1 - 0.02))) == 149
    for r in welt.laeufe:
        welt.vergleiche[f"{F}...{r['head_sha']}"] = "ahead"
    daten = routine(tmp_path, welt, export())
    n = nachmessung(daten)
    assert (n["gruen"], n["ziel"], n["stand"]) == (40, 149, "beobachtet")
    assert "seit Fix 40 von 149 grün, noch nicht bestätigt" in ww.klartext(daten)
    welt.laeufe += [lauf(140 + i, zeit="2026-11-21T09:00:00Z") for i in range(109)]
    welt.laeufe.append(lauf(249, gruen=(U,), zeit="2026-11-21T10:00:00Z"))
    for r in welt.laeufe:
        welt.vergleiche[f"{F}...{r['head_sha']}"] = "identical"
    daten = routine(tmp_path, welt, export())
    n = nachmessung(daten)
    assert (n["gruen"], n["ziel"], n["stand"]) == (149, 149, "bestaetigt")
    assert "bestätigt" in ww.klartext(daten) and "fall-erledigt" in ww.klartext(daten)
    assert not export()["abschluesse"], "Nachmessung schliesst nie automatisch"
    welt.laeufe.append(lauf(250, rot=(T,), zeit="2026-11-22T08:00:00Z"))
    welt.vergleiche[f"{F}...sha250"] = "ahead"
    daten = routine(tmp_path, welt, export())
    n = nachmessung(daten)
    assert n["stand"] == "rueckfall" and n["gruen"] == 0
    assert daten["melden"][0]["grund"] == "wackler-rueckfall"
    assert daten["melden"][0]["detail"] == T
    assert "Rückfall" in ww.klartext(daten)


def test_beispiel_8_fix_vorschlag(monkeypatch, tmp_path, capsys):
    """Fix-Vorschlag (E5)."""
    import ticket_sitzung as ts
    import worker_ablage as wa
    import worker_tafel as wt
    import worker_wackler as ww
    welt = verdachtswelt()
    welt.vorschlaege = [fixdaten()]
    daten = routine(tmp_path, welt)
    assert "fix_vorschlaege" in daten, "Fix-Vorschlag fehlt noch"
    assert daten["fix_vorschlaege"] == [{"test": T, "commit": F, "zeit": ZEIT,
                                         "nachricht": "Fix test_beispiel_25"}]
    assert "Vorschlag" in ww.klartext(daten)
    assert daten["nachmessung"] == [] and not ziel().exists()
    welt.vorschlaege = [dict(fixdaten(), commit={"committer": {"date": ZEIT}, "message": "Fix ohne Namen"})]
    assert routine(tmp_path, welt)["fix_vorschlaege"] == []
    welt.commits[F] = fixdaten()
    monkeypatch.setattr(ts, "_gh", welt.gh)
    funktion = neu(wa, "fall_fix")
    funktion(T, F)  # Kein Umweg ueber die Tafel.
    direct = sql("SELECT test,fix_zeit,fix_commit,gesetzt FROM wackler_fix")
    assert len(direct) == 1 and direct[0][0] == T and direct[0][2] == F
    assert direct[0][1].replace("+00:00", "Z") == ZEIT
    try:
        rc = wt.main(["fall-fix", T, F])
    except SystemExit as exc:
        pytest.fail(f"Tafel fall-fix fehlt noch: Exit {exc.code}")
    assert rc == 0, capsys.readouterr().out
    assert sql("SELECT test,fix_zeit,fix_commit,gesetzt FROM wackler_fix") == direct
    assert len(sql("SELECT * FROM laeufe")) == 0, "fall-fix schreibt keinen Bericht"
    with pytest.raises(wa.WorkerFehler, match="(?i)(commit|404|unbekannt)"):
        funktion(T, "unbekannt")
    assert sql("SELECT test,fix_zeit,fix_commit,gesetzt FROM wackler_fix") == direct


def test_beispiel_10_wiederholungsversuch_bleibt_erhalten(tmp_path):
    """Wiederholungsversuch bleibt erhalten (E3)."""
    welt = Welt(lauf(103, rot=(T,), sha="stand103", zeit="2026-11-19T08:00:00Z"),
                lauf(103, versuch=2, sha="stand103", zeit="2026-11-19T09:00:00Z"))
    daten = routine(tmp_path, welt)
    assert "beobachtungen" in daten, "Beobachtungen fehlen noch"
    speichern(daten["beobachtungen"], daten["melden"])
    assert sql("SELECT lauf_id,versuch,ergebnis FROM wackler_lauf ORDER BY versuch") == [
        (103, 1, "failure"), (103, 2, "success")]
    assert sql("SELECT test,lauf_id,versuch FROM wackler_test WHERE ergebnis='rot'") == [(T, 103, 1)]

    def klassifikationen():
        return sum("actions/runs/103/" in a[1] or "actions/jobs/10301/" in a[1]
                   or "actions/jobs/10302/" in a[1] or "actions/artifacts/103/" in a[1]
                   for a in welt.aufrufe)

    anzahl = klassifikationen()
    assert anzahl > 0
    daten2 = routine(tmp_path, welt, export())
    speichern(daten2["beobachtungen"], daten2["melden"])
    assert klassifikationen() == anzahl, "Versuch 103/1 wurde nochmals klassifiziert"
    assert len(sql("SELECT * FROM wackler_lauf")) == 2
    tests = [t for t in export()["tests"] if t["test"] == T]
    assert len(tests) == 2
    assert sum(t["ergebnis"] == "rot" for t in tests) / len(tests) == 0.5


def test_beispiel_11_lauf_ohne_fix_im_stand(monkeypatch, tmp_path):
    """Lauf nach dem Fix-Zeitpunkt, aber ohne Fix im Stand (E5)."""
    speichern(nachmessbasis())
    welt = Welt(lauf(101, zeit="2026-11-20T14:00:00Z"),
                lauf(102, zeit="2026-11-20T15:00:00Z"),
                lauf(103, rot=(T,), zeit="2026-11-20T16:00:00Z"),
                lauf(104, zeit="2026-11-20T17:00:00Z"))
    fix_setzen(monkeypatch, welt)
    for nr, status in ((101, "diverged"), (102, "ahead"), (103, "behind"), (104, "404")):
        welt.vergleiche[f"{F}...sha{nr}"] = status
    daten = routine(tmp_path, welt, export())
    n = nachmessung(daten)
    assert n["gruen"] == 1 and n["stand"] == "beobachtet"
    assert n["fix_commit"] == F and n["fix_zeit"].replace("+00:00", "Z") == ZEIT
    assert n["nicht_zugeordnet"] == [104]
    assert not any(m["grund"] == "wackler-rueckfall" for m in daten["melden"])
    import worker_wackler as ww
    text = ww.klartext(daten)
    assert "104" in text and "nicht zugeordnet" in text.lower()
    for r in welt.laeufe:
        assert ("api", f"repos/Hans-Henschel/kalter-stern/compare/{F}...{r['head_sha']}",
                "--jq", ".status") in welt.aufrufe
    welt.laeufe.append(lauf(105, rot=(T,), zeit="2026-11-20T18:00:00Z"))
    welt.vergleiche[f"{F}...sha105"] = "identical"
    daten = routine(tmp_path, welt, export())
    assert nachmessung(daten)["stand"] == "rueckfall"
    assert any(m["grund"] == "wackler-rueckfall" and m["detail"] == T for m in daten["melden"])


def test_beispiel_12_vorschlag_mit_kleinster_behebender_version():
    """Vorschlag mit kleinster behebender Version (E1)."""
    import worker_ablage as wa
    import worker_ideen as wi
    daten = {"melden": [paketfund("pillow", "12.2.0", ["12.3.0", "13.0.0"]),
                         paketfund("cryptography", "49.0.0", ["50.0.0"]),
                         paketfund("pypdf", "1.0", ["1.2", "2.0"], nr="CVE-a"),
                         paketfund("pypdf", "1.0", ["2.0"], nr="CVE-b")]}
    v = wi.ideen_sammeln("pakete", daten, HEUTE)
    je = {e["schluessel"]: e for e in v}
    assert "auf 12.3.0 heben" in je["pakete:pillow==12.2.0"]["titel"]
    assert "13.0.0" not in je["pakete:pillow==12.2.0"]["titel"]
    assert "Hauptsprung" not in je["pakete:pillow==12.2.0"]["text"]
    for key, version in (("pakete:cryptography==49.0.0", "50.0.0"), ("pakete:pypdf==1.0", "2.0")):
        assert f"auf {version} heben" in je[key]["titel"]
        assert "Hauptsprung" in je[key]["titel"] + je[key]["text"]
    wa.lauf_schreiben("pakete", "bericht", "Bericht", [], False, vorschlaege=v,
                      gestartet=ZEIT, beendet=ZEIT, lauf_datum=HEUTE)
    vorher = wa.vorschlaege_lesen("offen")
    geaendert = [dict(e, text="Darf nicht ersetzt werden") for e in v]
    wa.lauf_schreiben("pakete", "bericht", "Bericht 2", [], False, vorschlaege=geaendert,
                      gestartet=ZEIT, beendet=ZEIT, lauf_datum=HEUTE)
    assert wa.vorschlaege_lesen("offen") == vorher


def test_beispiel_15_geschlossener_verdacht_bleibt_zu(monkeypatch, tmp_path, capsys):
    """Geschlossener Verdacht bleibt ohne neuen Fehler zu (E4, Abschluss-Grenze)."""
    import worker_ablage as wa
    import worker_tafel as wt
    welt = verdachtswelt()
    daten = routine(tmp_path, welt)
    assert len(daten["melden"]) == 1 and daten["melden"][0]["grund"] == "wackler-verdacht"
    speichern(daten["beobachtungen"], daten["melden"])
    assert len(wa.lage_lesen()["faelle"]) == 1
    assert wt.main(["fall-erledigt", "wackler", "--nr", "0", "--grund", "wackler-verdacht",
                    "--detail", T], jetzt=JETZT) == 0, capsys.readouterr().out
    assert sql("SELECT offen FROM faelle") == [(0,)]
    abschluss = export()["abschluesse"]
    assert len(abschluss) == 1 and abschluss[0]["test"] == T
    (beendet,) = sql("SELECT l.beendet FROM faelle f JOIN laeufe l ON l.id = f.zuletzt_lauf_id "
                     "WHERE f.offen = 0")[0]
    assert abschluss[0]["abgeschlossen"].replace("+00:00", "Z") == beendet.replace("+00:00", "Z")
    welt.laeufe += [lauf(100 + i, zeit="2026-11-23T12:01:00Z") for i in range(20)]
    folgezeit = JETZT + timedelta(days=2, hours=4)
    for _ in range(2):
        daten = routine(tmp_path, welt, export(), jetzt=folgezeit)
        assert not any(m["detail"] == T for m in daten["melden"])
        speichern(daten["beobachtungen"], daten["melden"])
        assert sql("SELECT offen FROM faelle") == [(0,)]
    # 3 neue Einzelfehler in 3 neuen Baeumen an 2 Tagen, je 3 gruene Laeufe dazwischen (Rot-Anteil 3/9)
    for i, zeit in enumerate(("2026-11-24T13:00:00Z", "2026-11-25T13:00:00Z", "2026-11-25T13:40:00Z")):
        if i:
            vorher = ("2026-11-24T14:00:00Z", "2026-11-24T15:00:00Z", "2026-11-24T16:00:00Z") if i == 1 else                 ("2026-11-25T13:10:00Z", "2026-11-25T13:20:00Z", "2026-11-25T13:30:00Z")
            welt.laeufe += [lauf(250 + 10 * i + j, zeit=z) for j, z in enumerate(vorher)]
        welt.laeufe.append(lauf(200 + i, rot=(T,), zeit=zeit))
    daten = routine(tmp_path, welt, export(), jetzt=folgezeit)
    assert any(m["grund"] == "wackler-verdacht" and m["detail"] == T for m in daten["melden"])
    speichern(daten["beobachtungen"], daten["melden"])
    assert sql("SELECT offen FROM faelle") == [(1,)]
    fix_setzen(monkeypatch, welt)
    welt.laeufe.append(lauf(300, rot=(T,), zeit="2026-11-25T14:00:00Z"))
    for r in welt.laeufe:
        welt.vergleiche[f"{F}...{r['head_sha']}"] = "ahead"
    daten = routine(tmp_path, welt, export(), jetzt=folgezeit)
    assert not any(m["grund"] == "wackler-verdacht" and m["detail"] == T for m in daten["melden"])
    assert any(m["grund"] == "wackler-rueckfall" and m["detail"] == T for m in daten["melden"])
