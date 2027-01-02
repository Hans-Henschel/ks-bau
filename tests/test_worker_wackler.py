# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W3 (#1898): Tests fuer scripts/worker_wackler.py, ohne Netz, ohne Kindprozess, ohne Modell.

gh und gh_bin sind eingespritzte Fakes (Klasse Welt), die Antworten stammen aus tests/fixtures/worker_wackler/:
nachgebaut nach Beschreibung, nicht aufgezeichnet; echte Gestalt prueft der Router in E4.
Beispiele 1 bis 14 des Auftrags; der Starter-Anteil laeuft ueber worker_start.starten mit Fake-Aussenhuelle.
"""
import contextlib
import datetime
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402
import worker_wackler as ww  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "worker_wackler"
JETZT = datetime.datetime(2026, 11, 14, 12, 0, tzinfo=datetime.timezone.utc)
HEUTE = datetime.date(2026, 11, 14)
ROT_ZEIT = "2026-11-10T08:00:00Z"
GRUEN_ZEIT = "2026-11-10T09:00:00Z"
T1 = "tests/test_graph_lauf_ueberlebt_beispiele.py::test_beispiel_1_lauf_ueberlebt_sitzungsende"
T2 = "tests/test_tor_metrik.py::test_parallele_fortschreibung_8_prozesse_zaehlt_8"
LAEUFE_PFAD = "actions/workflows/ks-tests-pc.yml/runs"


def fix(name):
    return (FIX / name).read_text(encoding="utf-8")


JUNIT = fix("junit_gruen.xml")


def zip_aus(xml):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("junit.xml", xml)
    return puffer.getvalue()


LEERES_JUNIT = '<testsuites><testsuite name="pytest" tests="0"/></testsuites>'


class Welt:
    """Fake fuer gh(*args) und gh_bin(*args): antwortet nach dem Pfad (zweites Argument nach "api")."""

    def __init__(self):
        self.runs, self.baeume, self.attempts, self.jobs = [], {}, {}, {}
        self.logs, self.annot, self.artefakte, self.zips, self.fehler = {}, {}, {}, {}, {}
        self.aufrufe = []

    # --- Aufbau -----------------------------------------------------------------------------
    def lauf(self, nr, sha, conclusion, created, attempt=1, baum=None):
        self.runs.append({"id": nr, "run_attempt": attempt, "head_sha": sha, "conclusion": conclusion,
                          "event": "merge_group", "created_at": created, "html_url": "https://x/runs/%d" % nr})
        self.baeume[sha] = baum or "baum-" + sha

    def jobs_aus(self, nr, attempt, datei, stufe="log_stufe_voll.txt", ersetze=()):
        text = fix(datei)
        for alt, neu in ersetze:
            text = text.replace(alt, neu)
        off = nr * 10000
        daten = json.loads(text)
        for j in daten["jobs"]:
            j["id"] += off
        self.jobs[(nr, attempt)] = json.dumps(daten)
        self.logs[2001 + off] = fix(stufe)
        return 2002 + off          # Job-Id des zweiten Teil-Jobs

    def junit(self, nr, xml=JUNIT, teil=3, ablauf=False, teile=5):
        arts = []
        for n in range(1, teile + 1):
            aid = nr * 10 + n
            arts.append({"id": aid, "name": "junit-teil-%d" % n, "expired": ablauf})
            self.zips[aid] = zip_aus(xml if n == teil else LEERES_JUNIT)
        self.artefakte[nr] = json.dumps({"artifacts": arts})

    # --- Antworten --------------------------------------------------------------------------
    def _pfad(self, args):
        assert args[0] == "api" and args[1].startswith(ww.REPO), args
        pfad = args[1][len(ww.REPO):]
        for f in ("-X", "--method", "-f", "-F", "--input", "--field", "--raw-field"):
            assert f not in args, "Schreib-Aufruf: %r" % (args,)
        self.aufrufe.append(pfad)
        roh = pfad.split("?")[0]
        if roh in self.fehler:
            raise self.fehler[roh]
        return pfad, roh

    def gh(self, *args):
        pfad, roh = self._pfad(args)
        if roh == LAEUFE_PFAD:
            von, bis = re.search(r"created=([^.&]+Z)\.\.([^&]+Z)", pfad).groups()
            treffer = [r for r in self.runs if von <= r["created_at"] <= bis]
            return "\n".join(json.dumps(r) for r in treffer)
        m = re.fullmatch(r"git/commits/(\w[\w-]*)", roh)
        if m:
            return self.baeume[m.group(1)] + "\n"
        m = re.fullmatch(r"actions/runs/(\d+)/attempts/(\d+)/jobs", roh)
        if m:
            return self.jobs[(int(m.group(1)), int(m.group(2)))]
        m = re.fullmatch(r"actions/runs/(\d+)/attempts/(\d+)", roh)
        if m:
            return json.dumps(self.attempts[(int(m.group(1)), int(m.group(2)))])
        m = re.fullmatch(r"actions/runs/(\d+)/artifacts", roh)
        if m:
            return self.artefakte[int(m.group(1))]
        m = re.fullmatch(r"actions/jobs/(\d+)/logs", roh)
        if m:
            return self.logs[int(m.group(1))]
        m = re.fullmatch(r"check-runs/(\d+)/annotations", roh)
        if m:
            return self.annot.get(int(m.group(1)), "[]")
        if roh == "commits":          # W13 E5: Fix-Vorschlag-Suche; hier gibt es keine Commits
            return "[]"
        raise AssertionError("unbekannter Pfad: %s" % pfad)

    def gh_bin(self, *args):
        pfad, roh = self._pfad(args)
        m = re.fullmatch(r"actions/artifacts/(\d+)/zip", roh)
        assert m, pfad
        if int(m.group(1)) in self.fehler:
            raise self.fehler[int(m.group(1))]
        return self.zips[int(m.group(1))]


def auswerten(welt, tage=7):
    return ww.auswerten(tage, JETZT, welt.gh, welt.gh_bin)


def gleicher_baum(welt, rot=101, gruen=102, log="log_beispiel1.txt", jobs="jobs_testlauf_rot.json",
                  junit=JUNIT, baum="T1", gruen_stufe="log_stufe_voll.txt", rot_stufe="log_stufe_voll.txt"):
    """Zwei Laeufe mit gleichem Git-Baum: rot (Job 2 des Teils rot) und gruen."""
    welt.lauf(rot, "aaa%d" % rot, "failure", ROT_ZEIT, baum=baum)
    welt.lauf(gruen, "bbb%d" % gruen, "success", GRUEN_ZEIT, baum=baum)
    job = welt.jobs_aus(rot, 1, jobs, stufe=rot_stufe)
    welt.jobs_aus(gruen, 1, "jobs_gruen.json", stufe=gruen_stufe)
    if log:
        welt.logs[job] = fix(log)
    if junit is not None:
        welt.junit(gruen, junit)
    return job


# --- Beispiel 1 ---------------------------------------------------------------------------------
def test_beispiel_1_gleicher_baum_merge_queue():
    w = Welt()
    gleicher_baum(w)
    b = auswerten(w)
    assert b["melden"] == [{"nr": 0, "grund": "wackler", "detail": T1, "haeufigkeit": 1, "laeufe": [101],
                            "zuletzt": ROT_ZEIT, "beleg": "gleicher-baum", "bestaetigung": "junit"}]
    assert b["uebersprungen"] == [] and b["geraeumt"] == [] and b["warnungen"] == []
    assert b["zaehlung"]["wechsel"] == 1 and b["zaehlung"]["wackler_tests"] == 1
    ws.pruefe_ergebnis(b)                      # Starter-Vertrag
    assert w.aufrufe and all(isinstance(a, str) for a in w.aufrufe)


def test_beispiel_1_main_json_exit_0_und_nur_lesend(capsys):
    w = Welt()
    gleicher_baum(w)
    rc = ww.main(["--json", "--nur-pruefen"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT)
    aus = capsys.readouterr()
    assert rc == 0 and all(z.startswith("[wackler] ") for z in aus.err.splitlines())   # nur Lebenszeichen
    daten = json.loads(aus.out)                # genau ein Objekt, nichts sonst auf stdout
    assert daten["nur_pruefen"] is True and daten["melden"][0]["detail"] == T1


# --- Beispiel 2 ---------------------------------------------------------------------------------
def test_beispiel_2_wiederholungsversuch_desselben_laufs():
    w = Welt()
    w.lauf(103, "ccc", "success", GRUEN_ZEIT, attempt=2)
    w.attempts[(103, 1)] = {"conclusion": "failure", "run_started_at": ROT_ZEIT, "html_url": "https://x/runs/103/attempts/1"}
    job = w.jobs_aus(103, 1, "jobs_testlauf_rot.json")
    w.jobs_aus(103, 2, "jobs_gruen.json")
    w.logs[job] = fix("log_tor_metrik.txt")
    w.junit(103)
    b = auswerten(w)
    assert [m["detail"] for m in b["melden"]] == [T2]
    assert b["melden"][0]["beleg"] == "versuche" and b["melden"][0]["laeufe"] == [103]
    assert b["zaehlung"]["laeufe_gruen"] == 1 and b["zaehlung"]["wechsel"] == 1


# --- Beispiel 3 ---------------------------------------------------------------------------------
def test_beispiel_3_rechner_abriss_ist_infrastruktur(capsys):
    w = Welt()
    gleicher_baum(w, rot=104, gruen=105, jobs="jobs_infrastruktur.json", log=None, junit=None, baum="T3")
    w.annot[104 * 10000 + 2002] = fix("annotations_lost.json")
    b = auswerten(w)
    assert b["melden"] == []
    assert [(e["nr"], e["grund"]) for e in b["uebersprungen"]] == [(104, "infrastruktur")]
    assert b["zaehlung"]["infrastruktur"] == 1
    assert ww.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT) == 0
    capsys.readouterr()


# --- Beispiel 4 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("schritt", ["Skip-Vergleich", "Testlisten-Vergleich"])
def test_beispiel_4_zaehl_vergleich_ist_massstab(schritt):
    w = Welt()
    w.lauf(111, "ddd", "success", GRUEN_ZEIT)
    w.lauf(112, "ddd", "failure", ROT_ZEIT)          # gleiche SHA, gleicher Baum
    w.jobs_aus(112, 1, "jobs_massstab.json", ersetze=[("Skip-Vergleich", schritt)])
    w.jobs_aus(111, 1, "jobs_gruen.json")
    b = auswerten(w)
    assert b["melden"] == []
    assert [(e["grund"], e["detail"]) for e in b["uebersprungen"]] == [("massstab", schritt)]
    assert b["zaehlung"]["massstab"] == 1


# --- Beispiel 5 (Starter-Naht) ------------------------------------------------------------------
from _worker_ablage import AblageAussen, texte, handlungen


class StarterFake(AblageAussen):
    """Aussen-Huelle ohne Netz und Modell; das feste Skript laeuft im selben Prozess gegen die Welt."""

    def __init__(self, root, welt, kommentare=()):
        super().__init__(root)
        self.welt, self.kommentare = welt, list(kommentare)
        self.schreib, self.skript_aufrufe, self.prompt = [], 0, None

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            # V7 (Nachtrag Luecke 6 U1 #5029): wackler.md ist hier Eingabe-Text; Kopie unter tests/fixtures statt docs/worker (Papier).
            return (Path(__file__).resolve().parent / "fixtures" / "worker_wackler" / "wackler.md").read_text(encoding="utf-8")
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)

    def berichte(self, routine):
        return self.vorberichte(routine, self.kommentare)

    def festes_skript(self, skript_pfad, nur_pruefen, gedaechtnis=None):
        self.skript_aufrufe += 1
        argv = ["--json"] + (["--nur-pruefen"] if nur_pruefen else [])
        aus, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(err):
            rc = ww.main(argv, gh=self.welt.gh, gh_bin=self.welt.gh_bin, jetzt=JETZT)
        if rc != 0:
            raise ws.WorkerFehler("festes Skript %s endete mit Exit %d: %s"
                                  % (Path(skript_pfad).name, rc, err.getvalue().strip()[-400:]))
        return json.loads(aus.getvalue())

    def waehle(self, *, benutzt=()):
        from _worker_ablage import wahl_aus_testdaten
        return wahl_aus_testdaten([("x", "m1")], benutzt=benutzt)

    def adapter(self, argv):
        self.prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        huelle = {"cli": "x", "model": "m1", "raw_output": "Alles ruhig.",
                  "meta": {"returncode": 0, "run_status": "ok"}}
        return 0, json.dumps(huelle), ""


@pytest.fixture
def ort(tmp_path):
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    for n in ("worker_start.py", "worker_wackler.py"):
        (main / "scripts" / n).write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "wackler.md").write_text(
        # V7 (Nachtrag Luecke 6 U1 #5029): wackler.md ist hier Eingabe-Text; Kopie unter tests/fixtures statt docs/worker (Papier).
        (Path(__file__).resolve().parent / "fixtures" / "worker_wackler" / "wackler.md").read_text(encoding="utf-8"), encoding="utf-8")
    return main


def starte(ort, fake, trocken=False):
    ausgabe = []
    rc = ws.starten("wackler", trocken, root=ort, main_root=ort, aussen=fake, heute=HEUTE, ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


def kommentare(fake):
    return texte(fake)


def marken(fake):
    return handlungen(fake)


def bericht_mit(faelle):
    return {"body": "wackler · Lauf 2026-11-10 · vorheriger Lauf keiner · Modell x/m1 · geräumt 0 · übersprungen 0 · "
                    "melden %d · Warnungen 0 · Skriptstand a (origin/main b)\n\nText\n\n"
                    "<!-- worker-faelle: wackler %s -->" % (len(faelle), json.dumps(faelle))}


# --- Beispiel 6 ---------------------------------------------------------------------------------


# --- Beispiel 7 ---------------------------------------------------------------------------------
def test_beispiel_7_rot_ohne_gegenstueck_wird_nur_gezaehlt():
    w = Welt()
    w.lauf(121, "eee", "failure", ROT_ZEIT)
    w.logs[w.jobs_aus(121, 1, "jobs_testlauf_rot.json")] = fix("log_beispiel1.txt")   # W13 E4: wird jetzt klassifiziert
    b = auswerten(w)
    assert b["melden"] == [] and b["uebersprungen"] == []
    assert b["zaehlung"]["rot_ohne_gegenstueck"] == 1 and b["zaehlung"]["laeufe_rot"] == 1
    assert any("/jobs" in a for a in w.aufrufe) and any("/logs" in a for a in w.aufrufe)   # W13 E4: klassifiziert, kein Wackler-Urteil


# --- Beispiel 8 ---------------------------------------------------------------------------------
def test_beispiel_8_derselbe_test_in_zwei_wechseln():
    w = Welt()
    w.lauf(131, "f1", "failure", "2026-11-09T08:00:00Z", baum="T8")
    w.lauf(133, "f3", "failure", "2026-11-10T08:00:00Z", baum="T8")
    w.lauf(132, "f2", "success", "2026-11-11T08:00:00Z", baum="T8")
    for nr in (131, 133):
        w.logs[w.jobs_aus(nr, 1, "jobs_testlauf_rot.json")] = fix("log_beispiel1.txt")
    w.jobs_aus(132, 1, "jobs_gruen.json")
    w.junit(132)
    b = auswerten(w)
    assert len(b["melden"]) == 1
    m = b["melden"][0]
    assert m["detail"] == T1 and m["haeufigkeit"] == 2 and m["laeufe"] == [131, 133]
    assert m["zuletzt"] == "2026-11-10T08:00:00Z"


# --- Beispiel 9 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("status", [404, 410])
def test_beispiel_9_abgelaufenes_log(status, capsys):
    w = Welt()
    job = gleicher_baum(w)
    w.fehler["actions/jobs/%d/logs" % job] = ww.GhFehler(status, "HTTP %d" % status)
    b = auswerten(w)
    assert b["melden"] == []
    assert [(e["nr"], e["grund"]) for e in b["uebersprungen"]] == [(101, "log-unlesbar")]
    assert len(b["warnungen"]) == 1 and "101" in b["warnungen"][0]["text"] and "ks-tests-teil 2" in b["warnungen"][0]["text"]
    assert ww.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT) == 0
    capsys.readouterr()


def test_beispiel_9_log_serverfehler_bleibt_sichtbare_luecke(monkeypatch):
    w = Welt()
    job = gleicher_baum(w)
    w.fehler["actions/jobs/%d/logs" % job] = ww.GhFehler(500, "HTTP 500")
    pausen = []
    monkeypatch.setattr(ww.time, "sleep", pausen.append)
    # W17: erschoepftes Einzel-Log ist nun eine sichtbare Luecke, kein Gesamtabbruch; kein Gruen ohne Beleg.
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["log-serverfehler"]
    assert b["zaehlung"]["log_serverfehler"] == 1 and b["eingeschraenkt"] and b["warnungen"]
    assert w.aufrufe.count("actions/jobs/%d/logs" % job) == 2 and pausen == [5]


# --- Beispiel 10 --------------------------------------------------------------------------------
def test_beispiel_10_testlauf_rot_ohne_testnamen():
    w = Welt()
    gleicher_baum(w, log="log_ohne_namen.txt")
    b = auswerten(w)
    assert b["melden"] == []
    assert [e["grund"] for e in b["uebersprungen"]] == ["unbenannt"] and len(b["warnungen"]) == 1
    assert b["zaehlung"]["unbenannt"] == 1


# --- Beispiel 11 --------------------------------------------------------------------------------
def test_beispiel_11_obergrenze_der_suche(capsys):
    w = Welt()
    for i in range(1000):
        w.lauf(5000 + i, "g%d" % i, "failure", "2026-11-13T00:00:00Z")
    with pytest.raises(ww.WacklerFehler, match="Fenster zu groß, mögliche Kürzung"):
        auswerten(w)
    assert ww.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "Fenster zu groß, mögliche Kürzung" in aus.err
    w2 = Welt()
    for i in range(999):                                     # knapp darunter laeuft durch
        w2.lauf(5000 + i, "g%d" % i, "failure", "2026-11-13T00:00:00Z")
        w2.jobs[(5000 + i, 1)] = json.dumps({"total_count": 0, "jobs": []})   # W13 E4: rote Laeufe werden klassifiziert
    assert auswerten(w2)["zaehlung"]["laeufe_rot"] == 999


# --- Beispiel 12 --------------------------------------------------------------------------------
def _log_zeilen(zeilen):
    return "".join("2026-11-10T08:12:40.0000000Z %s\n" % z for z in zeilen)


def test_beispiel_12_umgebung_massenausfall_mit_signatur():
    w = Welt()
    sig = ["FAILED tests/test_codex_disziplin_adapter.py::test_n%d - OSError: Programm kann nicht ausgeführt werden" % i
           for i in range(40)]
    log = _log_zeilen(sig + ["FAILED %s - AssertionError" % T2])
    gleicher_baum(w, log=None)
    w.logs[101 * 10000 + 2002] = log
    b = auswerten(w)
    assert [m["detail"] for m in b["melden"]] == [T2]
    umg = [e for e in b["uebersprungen"] if e["grund"] == "umgebung"]
    assert len(umg) == 1 and len(umg[0]["tests"]) == 40 and "40" in umg[0]["detail"]
    assert "kann nicht ausgef" in umg[0]["detail"] and umg[0]["detail"].count("test_n") <= 3
    assert b["zaehlung"]["umgebung"] == 1
    assert all(t not in [m["detail"] for m in b["melden"]] for t in umg[0]["tests"])


def test_beispiel_12_schwelle_ohne_signatur():
    w = Welt()
    gleicher_baum(w, log=None)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_a.py::test_n%d - AssertionError" % i for i in range(12)])
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["umgebung"]
    assert "Schwelle" in b["uebersprungen"][0]["detail"] and len(b["uebersprungen"][0]["tests"]) == 12


def test_beispiel_12_drei_rote_tests_bleiben_wackler():
    w = Welt()
    namen = ["tests/test_a.py::test_n%d" % i for i in range(3)]
    xml = "<testsuites><testsuite>%s</testsuite></testsuites>" % "".join(
        '<testcase classname="tests.test_a" name="test_n%d"/>' % i for i in range(3))
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED %s - AssertionError" % n for n in namen])
    b = auswerten(w)
    assert sorted(m["detail"] for m in b["melden"]) == namen and b["uebersprungen"] == []


def test_beispiel_12_winerror_32_ist_keine_signatur():
    w = Welt()
    xml = '<testsuites><testsuite><testcase classname="tests.test_a" name="test_w"/></testsuite></testsuites>'
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_a.py::test_w - PermissionError: [WinError 32] belegt"])
    b = auswerten(w)
    assert [m["detail"] for m in b["melden"]] == ["tests/test_a.py::test_w"] and b["uebersprungen"] == []


# --- Beispiel 13 --------------------------------------------------------------------------------
def junit_abgelaufen(w, gruen=102):
    w.fehler["actions/runs/%d/artifacts" % gruen] = ww.GhFehler(410, "gh: Gone (HTTP 410)")


@pytest.mark.parametrize("rot_stufe,gruen_stufe", [
    ("log_stufe_voll.txt", "log_stufe_leicht.txt"),      # Stufe verschieden
    ("log_stufe_leicht.txt", "log_stufe_voll.txt"),
])
def test_beispiel_13_stufe_verschieden_nur_unbestaetigt(rot_stufe, gruen_stufe):
    w = Welt()
    gleicher_baum(w, junit=None, rot_stufe=rot_stufe, gruen_stufe=gruen_stufe)
    junit_abgelaufen(w)
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["unbestaetigt"]
    assert b["zaehlung"]["verdacht"] == 0 and b["zaehlung"]["unbestaetigt"] == 1


def test_beispiel_13_datei_in_ausgelassen_liste_nur_unbestaetigt():
    w = Welt()
    gleicher_baum(w, junit=None, rot_stufe="log_stufe_leicht.txt", gruen_stufe="log_stufe_leicht.txt",
                  log="log_beispiel1.txt")
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_langsam_a.py::test_q - AssertionError"])
    junit_abgelaufen(w)
    assert [e["grund"] for e in auswerten(w)["uebersprungen"]] == ["unbestaetigt"]
    w2 = Welt()                      # dieselbe leichte Stufe, Datei NICHT ausgelassen: Verdacht
    gleicher_baum(w2, junit=None, rot_stufe="log_stufe_leicht.txt", gruen_stufe="log_stufe_leicht.txt")
    junit_abgelaufen(w2)
    assert [e["grund"] for e in auswerten(w2)["uebersprungen"]] == ["verdacht"]


# --- Beispiel 14 --------------------------------------------------------------------------------
def test_beispiel_14_junit_bestaetigt_mit_voller_kennung():
    w = Welt()
    gleicher_baum(w, log=None, junit=JUNIT.replace("test_x[2]", "test_x[1]"))
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_x.py::test_x[1] - AssertionError"])
    b = auswerten(w)
    assert [(m["detail"], m["bestaetigung"]) for m in b["melden"]] == [("tests/test_x.py::test_x[1]", "junit")]


def test_beispiel_14_anderer_parametersatz_bestaetigt_nichts():
    w = Welt()
    gleicher_baum(w, log=None)             # JUnit fuehrt nur test_x[2] als bestanden
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_x.py::test_x[1] - AssertionError"])
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["unbestaetigt"]
    assert "im grünen Lauf nicht als bestanden belegt" in b["uebersprungen"][0]["detail"]


def test_beispiel_14_fehlt_oder_uebersprungen_oder_rot_ist_unbestaetigt():
    for zeile in ("tests/test_fehlt.py::test_nirgends",
                  "tests/test_ci_tests_vergessen.py::test_pwsh_pruefung",    # Laufzeit-Skip, Teststufe gleich
                  "tests/test_immer_rot.py::test_rot"):
        w = Welt()
        gleicher_baum(w, log=None)
        w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED %s - x" % zeile])
        b = auswerten(w)
        assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["unbestaetigt"], zeile
        assert "im grünen Lauf nicht als bestanden belegt" in b["uebersprungen"][0]["detail"]


def test_beispiel_14_test_in_klasse_wird_gefunden():
    w = Welt()
    gleicher_baum(w, log=None)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_klasse.py::TestKlasse::test_in_klasse - x"])
    assert [m["detail"] for m in auswerten(w)["melden"]] == ["tests/test_klasse.py::TestKlasse::test_in_klasse"]


def test_beispiel_14_gleichnamiger_test_anderer_klasse_bestaetigt_nichts():
    w = Welt()
    gleicher_baum(w, log=None)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_klasse.py::TestAndere::test_in_klasse - x"])
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["unbestaetigt"]


def test_beispiel_14_juengerer_gruener_lauf_ohne_test_verdraengt_den_beleg_nicht():
    w = Welt()
    gleicher_baum(w, log="log_beispiel1.txt")
    w.lauf(103, "bbb103", "success", "2026-11-10T10:00:00Z", baum="T1")
    w.jobs_aus(103, 1, "jobs_gruen.json")
    w.junit(103, LEERES_JUNIT)                              # neuerer gruener Lauf ohne den Test
    b = auswerten(w)
    assert [m["detail"] for m in b["melden"]] == [T1]


@pytest.mark.parametrize("weg", ["liste_abgelaufen", "zip_410", "zip_404", "artefakt_expired", "ohne_artefakte"])
def test_beispiel_14_artefakt_abgelaufen_geht_den_verdacht_pfad_ohne_warnung(weg):
    w = Welt()
    gleicher_baum(w, junit=None if weg != "artefakt_expired" else JUNIT)
    if weg == "liste_abgelaufen":
        junit_abgelaufen(w)
    elif weg in ("zip_410", "zip_404"):
        w.junit(102)
        w.fehler[1023] = ww.GhFehler(int(weg[-3:]), "HTTP %s" % weg[-3:])
    elif weg == "artefakt_expired":
        w.junit(102, ablauf=True)
    else:
        w.artefakte[102] = json.dumps({"artifacts": []})
    b = auswerten(w)
    assert b["melden"] == [] and b["warnungen"] == []
    assert [e["grund"] for e in b["uebersprungen"]] == ["verdacht"]


def test_junit_in_beliebigem_teil_und_fehler_anderer_art_brechen_ab():
    w = Welt()
    gleicher_baum(w, junit=None)
    w.junit(102, teil=5)                                   # Test steht erst im fuenften Teil
    assert len(auswerten(w)["melden"]) == 1
    w2 = Welt()
    gleicher_baum(w2, junit=None)
    w2.junit(102)
    w2.fehler[1023] = ww.GhFehler(500, "HTTP 500")
    with pytest.raises(ww.WacklerFehler):
        auswerten(w2)


# --- Weg (a) und (b) zusammen, Zaehlung und Klartext ---------------------------------------------
def test_beleg_beides_und_klartext():
    w = Welt()
    gleicher_baum(w, rot=141, gruen=142, junit=None)
    w.runs[1]["run_attempt"] = 2                                     # der gruene Lauf 142 ist Versuch 2
    w.attempts[(142, 1)] = {"conclusion": "failure", "run_started_at": ROT_ZEIT}
    w.logs[w.jobs_aus(142, 1, "jobs_testlauf_rot.json")] = fix("log_beispiel1.txt")
    w.jobs_aus(142, 2, "jobs_gruen.json")
    w.junit(142)
    b = auswerten(w)
    assert len(b["melden"]) == 1 and b["melden"][0]["beleg"] == "beides" and b["melden"][0]["laeufe"] == [141, 142]
    text = ww.klartext(b)
    assert T1 in text and "Wackler" in text


def test_nichts_zu_melden_und_aufruf_formen(capsys):
    w = Welt()
    assert auswerten(w)["zaehlung"]["laeufe_rot"] == 0
    assert ww.main([], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT) == 0
    assert "Wackler: keine" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        ww.main(["--help"])
    assert e.value.code == 0
    capsys.readouterr()
    with pytest.raises(SystemExit):
        ww.main(["--tage", "0"], gh=w.gh, gh_bin=w.gh_bin)


def test_standard_wrapper_macht_aus_abbruch_einen_gh_fehler(monkeypatch):
    def tot(*args):
        raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: gh: Gone (HTTP 410) Nichts angelegt.")
    monkeypatch.setattr(ww.ts, "_gh", tot)
    with pytest.raises(ww.GhFehler) as e:
        ww.gh_standard("api", "x")
    assert e.value.status == 410


def test_fenster_und_scheiben():
    w = Welt()
    b = auswerten(w, tage=7)
    assert b["fenster"] == {"von": "2026-11-07T12:00:00Z", "bis": "2026-11-14T12:00:00Z", "tage": 7}
    scheiben = [a for a in w.aufrufe if a.startswith(LAEUFE_PFAD)]
    assert len(scheiben) == 4 and "created=2026-11-07T12:00:00Z..2026-11-09T12:00:00Z" in scheiben[0]


# --- Auftrag und Aufgabe --------------------------------------------------------------------------


def test_skript_ruft_nie_schreibend():
    quelle = (_REPO / "scripts" / "worker_wackler.py").read_text(encoding="utf-8")
    assert not re.search(r"\"(issue|run|workflow|pr)\"\s*,", quelle)
    assert "rerun" not in quelle.replace("Wiederholungsversuch", "")


def test_testlauf_job_mit_rechner_abriss_ist_infrastruktur_nicht_wackler():
    """Runde-2-Befund: roter Testlauf MIT Namen und "lost communication" ist ein Abriss, kein Wackler."""
    w = Welt()
    job = gleicher_baum(w)
    w.annot[job] = fix("annotations_lost.json")
    b = auswerten(w)
    assert b["melden"] == []
    assert [(e["nr"], e["grund"]) for e in b["uebersprungen"]] == [(101, "infrastruktur")]
    assert b["zaehlung"]["infrastruktur"] == 1


def test_junit_aelter_als_sieben_tage_belegt_nichts():
    """Runde-2-Befund: lesbares, aber 9 Tage altes Artefakt gilt als nicht lesbar (Fenster 14 Tage)."""
    w = Welt()
    gleicher_baum(w)
    w.runs[1]["created_at"] = "2026-11-05T09:00:00Z"
    b = auswerten(w, tage=14)
    assert b["melden"] == []
    assert [e["grund"] for e in b["uebersprungen"]] == ["verdacht"]


def test_stufe_log_410_gibt_log_unlesbar_mit_warnung():
    """Runde-2-Befund: HTTP 410 beim Stufe-Log wird nicht verschluckt."""
    w = Welt()
    gleicher_baum(w, junit=None)
    junit_abgelaufen(w)
    w.fehler["actions/jobs/%d/logs" % (2001 + 102 * 10000)] = ww.GhFehler(410, "HTTP 410")
    b = auswerten(w)
    assert b["melden"] == []
    assert [e["grund"] for e in b["uebersprungen"]] == ["log-unlesbar"]
    assert b["zaehlung"]["log_unlesbar"] == 1 and len(b["warnungen"]) == 1


# --- Audit-Nachbesserung ------------------------------------------------------------------------
def test_beispiel_14_parameter_kennung_mit_doppelpunkten_bleibt_ganz():
    xml = JUNIT.replace("test_x[2]", "test_x[a::b]")
    w = Welt()
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_x.py::test_x[a::b] - AssertionError"])
    b = auswerten(w)
    assert [(m["detail"], m["bestaetigung"]) for m in b["melden"]] == [("tests/test_x.py::test_x[a::b]", "junit")]


def test_beispiel_14_parameter_kennung_in_klasse_mit_doppelpunkten():
    xml = JUNIT.replace('classname="tests.test_klasse.TestKlasse" name="test_in_klasse"',
                        'classname="tests.test_klasse.TestKlasse" name="test_in_klasse[x::y]"')
    w = Welt()
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_klasse.py::TestKlasse::test_in_klasse[x::y] - x"])
    assert [m["detail"] for m in auswerten(w)["melden"]] == ["tests/test_klasse.py::TestKlasse::test_in_klasse[x::y]"]


def test_beispiel_2_gruener_versuch_nicht_der_letzte_belegt_nichts_per_junit():
    """Versuch 1 rot, 2 gruen, 3 rot: das Artefakt (nur Lauf-ID, keine Versuchsnummer) kann aus Versuch 3 stammen."""
    w = Welt()
    w.lauf(103, "ccc", "failure", GRUEN_ZEIT, attempt=3)
    w.attempts[(103, 1)] = {"conclusion": "failure", "run_started_at": ROT_ZEIT, "html_url": "https://x/runs/103/attempts/1"}
    w.attempts[(103, 2)] = {"conclusion": "success", "run_started_at": GRUEN_ZEIT, "html_url": "https://x/runs/103/attempts/2"}
    job = w.jobs_aus(103, 1, "jobs_testlauf_rot.json")
    w.jobs_aus(103, 2, "jobs_gruen.json")
    w.jobs_aus(103, 3, "jobs_testlauf_rot.json")
    w.logs[job] = fix("log_tor_metrik.txt")
    w.junit(103)                                 # enthaelt T2 als bestanden, aber Herkunft (Versuch) unklar
    b = auswerten(w)
    assert b["melden"] == []
    assert b["uebersprungen"] and {e["grund"] for e in b["uebersprungen"]} <= {"verdacht", "unbestaetigt"}
    assert not any(a.startswith("actions/runs/103/artifacts") for a in w.aufrufe)


def test_keine_tote_konstante_im_skript():
    quelle = (_REPO / "scripts" / "worker_wackler.py").read_text(encoding="utf-8")
    konstanten = re.findall(r"^([A-Z][A-Z0-9_]+) = ", quelle, flags=re.M)
    tot = [k for k in konstanten if len(re.findall(r"\b%s\b" % k, quelle)) < 2]
    assert tot == []


def test_fehlender_junit_teil_ist_nicht_lesbar_statt_unbestaetigt():
    """Gruener Lauf hat 2 Teil-Jobs, aber nur 1 Artefakt: ein dort nicht gefundener Test geht den Verdacht-Pfad."""
    w = Welt()
    gleicher_baum(w, junit=None)
    w.junit(102, LEERES_JUNIT, teil=1, teile=1)
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["verdacht"]


def test_fehlender_junit_teil_findet_test_in_vorhandener_datei_normal():
    w = Welt()
    gleicher_baum(w, junit=None)
    w.junit(102, JUNIT, teil=1, teile=1)
    assert [(m["detail"], m["bestaetigung"]) for m in auswerten(w)["melden"]] == [(T1, "junit")]


@pytest.mark.parametrize("datei", ["log_stufe_voll_ungesetzt.txt", "log_stufe_aus.txt", "log_stufe_unbekannt.txt"])
def test_stufe_voll_varianten_von_ci_teststufe_gelten_als_voll(datei):
    """scripts/ci_teststufe.py:117-124: alle vier Zeilen meinen die volle Auswahl -> Verdacht, nicht unbestaetigt."""
    w = Welt()
    gleicher_baum(w, junit=None, rot_stufe=datei, gruen_stufe=datei)
    junit_abgelaufen(w)
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["verdacht"]


def test_stufe_voll_variante_gemischt_mit_voll_ist_gleich():
    w = Welt()
    gleicher_baum(w, junit=None, rot_stufe="log_stufe_voll.txt", gruen_stufe="log_stufe_aus.txt")
    junit_abgelaufen(w)
    assert [e["grund"] for e in auswerten(w)["uebersprungen"]] == ["verdacht"]


ECHTE_IDS = [
    "tests/test_x.py::test_x[a - b]",                                                          # Pruefer-Beispiel
    "tests/test_w2.py::test_w2_lokale_ausgabe_bytegleich[-KS_TEST_WEG nicht gesetzt - lokal | KS_TEST_WEG nicht gesetzt - lokal]",
    "tests/test_t10.py::test_t10_gueltig_abgemeldet_ist_gruen[tests/test_x.py::test_a]",
]


@pytest.mark.parametrize("tid", ECHTE_IDS)
def test_testname_mit_klammern_wird_ganz_aus_dem_log_gelesen(tid):
    assert ww.namen_aus_log(_log_zeilen(["FAILED %s - AssertionError: x - y" % tid])) == [(tid, "AssertionError: x - y")]
    assert ww.namen_aus_log(_log_zeilen(["ERROR %s" % tid])) == [(tid, "")]


def test_testname_ohne_klammer_wie_bisher():
    log = _log_zeilen(["FAILED tests/a.py::T::test_a - boom - zwei", "ERROR tests/b.py", "ERROR tests/c.py - Fehler"])
    assert ww.namen_aus_log(log) == [("tests/a.py::T::test_a", "boom - zwei"), ("tests/b.py", ""), ("tests/c.py", "Fehler")]


@pytest.mark.parametrize("tid", ECHTE_IDS)
def test_testname_mit_klammern_wird_gegen_junit_mit_voller_kennung_bestaetigt(tid):
    datei, _, rest = tid.partition("::")
    name = rest
    xml = JUNIT.replace('</testsuite>', '<testcase classname="%s" name="%s" time="0.1"/></testsuite>'
                        % (ww._modul(datei), name.replace("&", "&amp;").replace('"', "&quot;")))
    w = Welt()
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED %s - AssertionError" % tid])
    assert [(m["detail"], m["bestaetigung"]) for m in auswerten(w)["melden"]] == [(tid, "junit")]


# --- Wurzel-Fix: Testname ueber den JUnit-Abgleich statt Raten -----------------------------------
def _junit_mit(*faelle):
    """JUnit mit zusaetzlichen bestandenen testcases (classname, name)."""
    from xml.sax.saxutils import quoteattr
    extra = "".join("<testcase classname=%s name=%s time=\"0.1\"/>" % (quoteattr(c), quoteattr(n)) for c, n in faelle)
    return JUNIT.replace("</testsuite>", extra + "</testsuite>", 1)


def _melden_zu(xml, zeile):
    w = Welt()
    gleicher_baum(w, log=None, junit=xml)
    w.logs[101 * 10000 + 2002] = _log_zeilen([zeile])
    return auswerten(w)


def test_name_ueber_junit_mehrdeutige_zeile_wird_nie_bestaetigt():
    """FAILED test_x[a] - b] - ...: koennte die laengere Kennung test_x[a] - b] meinen, die das JUnit nicht fuehrt."""
    b = _melden_zu(_junit_mit(("tests.test_x", "test_x[a]")), "FAILED tests/test_x.py::test_x[a] - b] - AssertionError")
    assert b["melden"] == []
    assert [(e["grund"], e["name_quelle"]) for e in b["uebersprungen"]] == [("unbestaetigt", "log")]
    assert "Testname nicht eindeutig" in b["uebersprungen"][0]["detail"]


def test_name_ueber_junit_zeile_ohne_weitere_klammer_stelle_bestaetigt_normal():
    b = _melden_zu(_junit_mit(("tests.test_x", "test_x[a]")), "FAILED tests/test_x.py::test_x[a] - E: a - b (x) - c")
    assert [m["detail"] for m in b["melden"]] == ["tests/test_x.py::test_x[a]"]


def test_name_ueber_junit_gruenes_langes_x_a_b_bestaetigt():
    langer = "tests/test_x.py::test_x[a] - b]"
    b = _melden_zu(_junit_mit(("tests.test_x", "test_x[a] - b]")), "FAILED %s - AssertionError" % langer)
    assert [(m["detail"], m["bestaetigung"]) for m in b["melden"]] == [(langer, "junit")]


def test_name_ueber_junit_laengste_id_gewinnt():
    xml = _junit_mit(("tests.test_x", "test_x[a]"), ("tests.test_x", "test_x[a] - b]"))
    b = _melden_zu(xml, "FAILED tests/test_x.py::test_x[a] - b] - AssertionError")
    assert [m["detail"] for m in b["melden"]] == ["tests/test_x.py::test_x[a] - b]"]


@pytest.mark.parametrize("zeile,erwartet", [
    ("FAILED tests/test_pre.py::test_x - E", "tests/test_pre.py::test_x"),
    ("FAILED tests/test_pre.py::test_x_lang - E", "tests/test_pre.py::test_x_lang"),
])
def test_name_ueber_junit_praefix_eines_anderen_namens(zeile, erwartet):
    xml = _junit_mit(("tests.test_pre", "test_x"), ("tests.test_pre", "test_x_lang"))
    assert [m["detail"] for m in _melden_zu(xml, zeile)["melden"]] == [erwartet]


def test_name_ueber_junit_praefix_ohne_eigenen_testcase_bestaetigt_nichts():
    b = _melden_zu(_junit_mit(("tests.test_pre", "test_x")), "FAILED tests/test_pre.py::test_x_lang - E")
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["unbestaetigt"]


def test_name_ohne_junit_ist_log_anzeigename_und_bestaetigt_nie():
    w = Welt()
    gleicher_baum(w, junit=None)
    junit_abgelaufen(w)
    b = auswerten(w)
    assert b["melden"] == []
    assert [(e["grund"], e["name_quelle"], e["tests"]) for e in b["uebersprungen"]] == [("verdacht", "log", [T1])]
    ws.pruefe_ergebnis(b)


def test_name_ueber_junit_mehrdeutig_auch_am_zeilenende_ohne_fehlertext():
    b = _melden_zu(_junit_mit(("tests.test_x", "test_x[a]")), "ERROR tests/test_x.py::test_x[a] - b]")
    assert b["melden"] == []
    assert [(e["grund"], e["name_quelle"]) for e in b["uebersprungen"]] == [("unbestaetigt", "log")]
    assert "Testname nicht eindeutig" in b["uebersprungen"][0]["detail"]


def test_name_ueber_junit_zeile_ist_gewaehlte_id_am_ende_bestaetigt_normal():
    b = _melden_zu(_junit_mit(("tests.test_x", "test_x[a]")), "ERROR tests/test_x.py::test_x[a]")
    assert [m["detail"] for m in b["melden"]] == ["tests/test_x.py::test_x[a]"]


# --- Seiten-Kuerzung laut, fruehe rote Versuche im Baum-Vergleich ---------------------------------
def _seiten_gh(feld, gesamt, je_seite=100):
    """gh-Fake: liefert `gesamt` Eintraege seitenweise (page=n), mit total_count."""
    def gh(*args):
        seite = int(re.search(r"[&?]page=(\d+)", args[1]).group(1))
        teil = list(range((seite - 1) * je_seite, min(seite * je_seite, gesamt)))
        return json.dumps({"total_count": gesamt, feld: [{"id": i} for i in teil]})
    return gh


def test_listen_folgen_den_seiten_bis_total_count():
    ctx = ww._Lauf(_seiten_gh("jobs", 250), None)
    assert [j["id"] for j in ctx.liste("actions/runs/1/attempts/1/jobs", "jobs")] == list(range(250))


def test_jobliste_kuerzung_bricht_laut_ab():
    w = Welt()
    gleicher_baum(w)
    orig = w.gh

    def gh(*args):
        text = orig(*args)
        if re.search(r"attempts/\d+/jobs", args[1]):
            d = json.loads(text)
            d["total_count"] = 150                # GitHub meldet mehr Jobs, als die Seite traegt
            return json.dumps(d)
        return text
    with pytest.raises(ww.WacklerFehler, match="Kuerzung"):
        ww.auswerten(7, JETZT, gh, w.gh_bin)


def test_artefaktliste_kuerzung_bricht_laut_ab():
    w = Welt()
    gleicher_baum(w)
    orig = w.gh

    def gh(*args):
        text = orig(*args)
        if re.search(r"runs/\d+/artifacts", args[1]):
            d = json.loads(text)
            d["total_count"] = 150
            return json.dumps(d)
        return text
    with pytest.raises(ww.WacklerFehler, match="Kuerzung"):
        ww.auswerten(7, JETZT, gh, w.gh_bin)


def test_beispiel_8_fruehe_rote_versuche_zaehlen_im_baum_vergleich():
    """Lauf 201: Versuch 1 und 2 rot (derselbe Test), Lauf 202 gleicher Baum gruen. Beide Versuche sind Wechsel-Faelle,
    haeufigkeit zaehlt aber den LAUF einmal (Beispiel 8: haeufigkeit = Zahl verschiedener roter Laeufe)."""
    w = Welt()
    w.lauf(201, "aaa201", "failure", ROT_ZEIT, attempt=2, baum="T9")
    w.attempts[(201, 1)] = {"conclusion": "failure", "run_started_at": ROT_ZEIT, "html_url": "https://x/runs/201/attempts/1"}
    w.lauf(202, "bbb202", "success", GRUEN_ZEIT, baum="T9")
    for versuch in (1, 2):
        job = w.jobs_aus(201, versuch, "jobs_testlauf_rot.json")
    w.logs[job] = fix("log_tor_metrik.txt")
    w.jobs_aus(202, 1, "jobs_gruen.json")
    w.junit(202)
    b = auswerten(w)
    assert b["zaehlung"]["wechsel"] == 2
    assert [(m["detail"], m["haeufigkeit"], m["laeufe"], m["beleg"]) for m in b["melden"]] == [(T2, 1, [201], "gleicher-baum")]


def test_umgebungs_signatur_gilt_auf_der_rohen_zeile_auch_bei_klammer_im_namen():
    """FAILED tests/test_x.py::test_x[[] - ... Programm kann nicht ausgefuehrt werden: der Namensschnitt findet hier keinen
    Fehlertext (offene Klammer), die Signatur muss trotzdem greifen: Umgebung, kein Wackler."""
    w = Welt()
    gleicher_baum(w, log=None, junit=_junit_mit(("tests.test_x", "test_x[[]")))
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_x.py::test_x[[] - OSError: Programm kann nicht ausgeführt werden"])
    b = auswerten(w)
    assert b["melden"] == []
    assert [e["grund"] for e in b["uebersprungen"]] == ["umgebung"]


def test_schwelle_zaehlt_rohe_zeilen_nicht_geratene_namen():
    """Zehn verschiedene Zeilen, deren geratener Anzeigename gleich ist (offene Klammer), sind zehn Tests."""
    w = Welt()
    gleicher_baum(w, log=None)
    zeilen = ["FAILED tests/test_x.py::test_x[[%d] - AssertionError" % i for i in range(10)]
    w.logs[101 * 10000 + 2002] = _log_zeilen(zeilen)
    b = auswerten(w)
    assert b["melden"] == [] and [e["grund"] for e in b["uebersprungen"]] == ["umgebung"]


# --- E4-Fund: Schrittnamen mit Zusatz, Detailtext, Lebenszeichen ----------------------------------
def test_testlauf_schritt_mit_zusatz_xdist_wird_erkannt():
    """Aeltere Laeufe heissen "Testlauf (Bau-Auswahl, xdist 6)" (Lauf 40797149415): Testnamen muessen gelesen werden."""
    w = Welt()
    gleicher_baum(w, log=None)
    for nr in (101, 102):                      # Jobdaten der Laeufe mit dem Zusatz im Schrittnamen
        w.jobs[(nr, 1)] = w.jobs[(nr, 1)].replace("Testlauf (Bau-Auswahl)", "Testlauf (Bau-Auswahl, xdist 6)")
    w.logs[101 * 10000 + 2002] = fix("log_beispiel1.txt")
    b = auswerten(w)
    assert [m["detail"] for m in b["melden"]] == [T1]
    assert b["zaehlung"]["infrastruktur"] == 0


@pytest.mark.parametrize("schritt", ["Skip-Vergleich (alt)", "Testlisten-Vergleich (x 2)"])
def test_massstab_schritt_mit_zusatz_wird_erkannt(schritt):
    w = Welt()
    w.lauf(111, "ddd", "success", GRUEN_ZEIT)
    w.lauf(112, "ddd", "failure", ROT_ZEIT)
    w.jobs_aus(112, 1, "jobs_massstab.json", ersetze=[("Skip-Vergleich", schritt)])
    w.jobs_aus(111, 1, "jobs_gruen.json")
    b = auswerten(w)
    assert [(e["grund"], e["detail"]) for e in b["uebersprungen"]] == [("massstab", schritt)]


def test_aufbau_schritt_rot_ist_infrastruktur_ohne_rechner_abriss_wort():
    w = Welt()
    gleicher_baum(w, log=None, junit=None, baum="T5")
    d = json.loads(w.jobs[(101, 1)])
    for schritt in d["jobs"][2]["steps"]:                       # roter Teil-Job: nur "Teststufe waehlen" rot
        schritt["conclusion"] = "failure" if schritt["name"] == "Teststufe waehlen" else "success"
    w.jobs[(101, 1)] = json.dumps(d)
    b = auswerten(w)
    e = b["uebersprungen"][0]
    assert e["grund"] == "infrastruktur" and "Aufbau-Schritt Teststufe waehlen rot" in e["detail"]
    assert "Rechner-Abriss" in e["detail"] and "kein Rechner-Abriss belegt" in e["detail"]


def test_lebenszeichen_auf_stderr_je_scheibe_stdout_bleibt_json(capsys):
    w = Welt()
    gleicher_baum(w)
    assert ww.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT) == 0
    aus = capsys.readouterr()
    assert aus.err.count("[wackler] Läufe bis") == 4            # 7 Tage in 2-Tage-Scheiben
    assert json.loads(aus.out)["routine"] == "wackler"


def test_lebenszeichen_je_hundert_commit_baeume():
    meldungen = []
    w = Welt()
    for i in range(205):
        w.lauf(1000 + i, "sha%03d" % i, "success", GRUEN_ZEIT, baum="B%d" % i)
    ctx = ww._Lauf(w.gh, w.gh_bin, meldungen.append)
    ww.wechsel_finden(ctx, w.runs)
    assert [m for m in meldungen if "Commit-Bäume" in m] == ["[wackler] Commit-Bäume gelesen: 100",
                                                              "[wackler] Commit-Bäume gelesen: 200"]


# --- Ein-Job-Aufbau fruehe Laeufe, Abriss ohne Schritt, Schwelle je Test --------------------------
def _ein_job(welt, nr, ergebnis, schritt="Testlauf (Bau-Auswahl, xdist 6)"):
    """Fruehe Laeufe (bis ~2026-10-29): ein einziger Job "ks-tests", der Testlauf-Schritt steckt darin."""
    jid = nr * 10000 + 1
    schritte = [{"name": "Teststufe waehlen", "conclusion": "success"},
                {"name": schritt, "conclusion": "failure" if ergebnis == "failure" else "success"}]
    welt.jobs[(nr, 1)] = json.dumps({"jobs": [{"id": jid, "name": "ks-tests", "conclusion": ergebnis, "steps": schritte}]})
    welt.logs[jid] = fix("log_stufe_voll.txt")
    welt.artefakte[nr] = json.dumps({"artifacts": []})          # frueher kein junit-teil-*
    return jid


def test_ein_job_aufbau_umgebungsfall_wie_lauf_40567177235():
    w = Welt()
    w.lauf(301, "aaa301", "failure", ROT_ZEIT, baum="E1")
    w.lauf(302, "bbb302", "success", GRUEN_ZEIT, baum="E1")
    jid = _ein_job(w, 301, "failure")
    _ein_job(w, 302, "success")
    sig = ["FAILED tests/test_codex_disziplin_adapter.py::test_c%d - OSError: Programm kann nicht ausgeführt werden" % i
           for i in range(13)]
    w.logs[jid] = fix("log_stufe_voll.txt") + _log_zeilen(sig + ["FAILED %s - AssertionError" % T2,
                                                              "FAILED tests/test_andere.py::test_y - AssertionError"])
    b = auswerten(w)
    assert b["melden"] == []
    gruende = [e["grund"] for e in b["uebersprungen"]]
    assert gruende.count("umgebung") == 1 and "infrastruktur" not in gruende
    umg = next(e for e in b["uebersprungen"] if e["grund"] == "umgebung")
    assert len(umg["tests"]) == 13
    verdacht = [t for e in b["uebersprungen"] if e["grund"] == "verdacht" for t in e["tests"]]
    assert sorted(verdacht) == sorted([T2, "tests/test_andere.py::test_y"])      # JUnit fehlt, Stufe aus dem Ein-Job-Log


def test_ein_job_aufbau_testlauf_job_unabhaengig_vom_jobnamen():
    w = Welt()
    w.lauf(303, "aaa303", "failure", ROT_ZEIT, baum="E2")
    w.lauf(304, "bbb304", "success", GRUEN_ZEIT, baum="E2")
    jid = _ein_job(w, 303, "failure")
    _ein_job(w, 304, "success")
    w.logs[jid] = fix("log_stufe_voll.txt") + fix("log_beispiel1.txt")
    b = auswerten(w)
    assert [e["grund"] for e in b["uebersprungen"]] == ["verdacht"] and b["zaehlung"]["infrastruktur"] == 0


def test_job_ohne_schritt_mit_lost_communication_ist_rechner_abriss():
    w = Welt()
    gleicher_baum(w, rot=104, gruen=105, jobs="jobs_infrastruktur.json", log=None, junit=None, baum="T6")
    w.annot[104 * 10000 + 2002] = fix("annotations_lost.json")
    d = json.loads(w.jobs[(104, 1)])
    for j in d["jobs"]:
        if j["name"] == "ks-tests-teil 2":
            j["steps"] = []                       # kein fehlgeschlagener Schritt
    w.jobs[(104, 1)] = json.dumps(d)
    b = auswerten(w)
    assert [(e["grund"], "Rechner-Abriss (lost communication)" in e["detail"]) for e in b["uebersprungen"]] == [("infrastruktur", True)]


def test_schwelle_zaehlt_je_test_nicht_je_zeile():
    """Sechs Tests mit je ERROR- und FAILED-Zeile sind sechs Tests (unter der Schwelle 10), nicht zwoelf."""
    w = Welt()
    gleicher_baum(w, junit=None, log=None)
    w.artefakte[102] = json.dumps({"artifacts": []})
    zeilen = []
    for i in range(6):
        zeilen += ["ERROR tests/test_s.py::test_s%d - Setup" % i, "FAILED tests/test_s.py::test_s%d - Call" % i]
    w.logs[101 * 10000 + 2002] = _log_zeilen(zeilen)
    b = auswerten(w)
    assert "umgebung" not in [e["grund"] for e in b["uebersprungen"]]


def test_signatur_im_parameternamen_ist_keine_umgebung_wenn_fehlertext_da_ist():
    w = Welt()
    gleicher_baum(w, log=None, junit=_junit_mit(("tests.test_x", "test_x[0xC0000142]")))
    w.logs[101 * 10000 + 2002] = _log_zeilen(["FAILED tests/test_x.py::test_x[0xC0000142] - AssertionError"])
    b = auswerten(w)
    assert [(m["detail"], m["bestaetigung"]) for m in b["melden"]] == [("tests/test_x.py::test_x[0xC0000142]", "junit")]
    assert "umgebung" not in [e["grund"] for e in b["uebersprungen"]]


def _bericht_mit_nachmessung(n):
    return {"fenster": {"von": "a", "bis": "b", "tage": 7}, "nur_pruefen": False,
            "zaehlung": {"laeufe_gruen": 0, "laeufe_rot": 0, "wechsel": 0, "rot_ohne_gegenstueck": 0},
            "melden": [], "uebersprungen": [], "warnungen": [], "nachmessung": [n]}


def test_w13_rueckfall_mit_folgenden_gruenen_laeufen_bleibt_sichtbar():
    n = {"test": "t", "fix_zeit": "z", "fix_commit": "f", "gruen": 149, "ziel": 149, "rot_anteil": 0.02,
         "nicht_zugeordnet": [], "stand": "bestaetigt", "rueckfall_am": "2026-11-22T08:00:00Z",
         "bestaetigt_ab": "2026-11-25T08:00:00Z"}
    text = ww.klartext(_bericht_mit_nachmessung(n))
    assert "Rückfall am 2026-11-22T08:00:00Z, seither bestätigt ab 2026-11-25T08:00:00Z" in text
    n2 = dict(n, gruen=40, stand="rueckfall", bestaetigt_ab=None)
    assert "Rückfall am 2026-11-22T08:00:00Z, seit Rückfall 40 von 149 grün, noch nicht bestätigt" in ww.klartext(
        _bericht_mit_nachmessung(n2))
    assert "Rückfall am" not in ww.klartext(_bericht_mit_nachmessung(dict(n, rueckfall_am=None)))


# --- W13 Nachbesserung Runde 3 ------------------------------------------------------------------
def _zeile(nr, versuch, zeit, ergebnis, baum=None):
    return {"lauf_id": nr, "versuch": versuch, "head_sha": "s%d_%d" % (nr, versuch), "baum": baum or "b%d" % nr,
            "zeit": zeit, "ergebnis": ergebnis}


def _rot(test, nr, versuch=1, einziger=True):
    return {"test": test, "lauf_id": nr, "versuch": versuch, "ergebnis": "rot", "quelle": "log", "einziger": einziger}


def test_w13_runde3_retry_ueber_mitternacht_zaehlt_nicht_als_zweiter_tag():
    laeufe = {(1, 1): _zeile(1, 1, "2026-11-10T23:59:00Z", "failure", "A"),
              (1, 2): _zeile(1, 2, "2026-11-11T00:01:00Z", "failure", "A"),
              (2, 1): _zeile(2, 1, "2026-11-10T20:00:00Z", "failure", "B"),
              (3, 1): _zeile(3, 1, "2026-11-10T21:00:00Z", "failure", "C")}
    for i in range(10, 30):
        laeufe[(i, 1)] = _zeile(i, 1, "2026-11-10T22:00:00Z", "success")
    tests = [_rot("t", 1, 1), _rot("t", 1, 2), _rot("t", 2), _rot("t", 3)]
    verdacht, dauerhaft = ww.verdacht_pruefen(laeufe, tests, [], [])
    assert verdacht == [] and dauerhaft == []        # 3 Baeume, aber nur 1 Tag (erste Beobachtung je Baum)
    laeufe[(3, 1)]["zeit"] = "2026-11-12T01:00:00Z"
    verdacht, _ = ww.verdacht_pruefen(laeufe, tests, [], [])
    assert [(v["baeume"], v["tage"]) for v in verdacht] == [(3, 2)]


def test_w13_runde3_nenner_nach_abschluss_grenze_ab_erstem_neuen_rot():
    laeufe = {(1, 1): _zeile(1, 1, "2026-11-01T08:00:00Z", "failure")}
    tests = [_rot("t", 1)]
    for i in range(20):                              # gruen NACH der Grenze, VOR dem ersten neuen Rot
        laeufe[(100 + i, 1)] = _zeile(100 + i, 1, "2026-11-05T%02d:00:00Z" % i, "success")
    for k, tag in enumerate(("2026-11-10", "2026-11-11", "2026-11-12")):
        laeufe[(200 + k, 1)] = _zeile(200 + k, 1, tag + "T08:00:00Z", "failure")
        tests.append(_rot("t", 200 + k))
    ab = [{"test": "t", "abgeschlossen": "2026-11-04T00:00:00Z"}]
    verdacht, dauerhaft = ww.verdacht_pruefen(laeufe, tests, [], ab)
    assert verdacht == [] and [d["rot_anteil"] for d in dauerhaft] == [1.0]      # 3/3, nicht 3/23


class _KeinGh:
    def __init__(self):
        self.vergleiche, self.einheiten, self.warnungen = {}, [], []

    def warne(self, text):
        self.warnungen.append(text)


def test_w13_runde4_gruen_vor_der_grenze_schliesst_verdacht_nicht_aus():
    laeufe = {(900, 1): _zeile(900, 1, "2026-11-01T08:00:00Z", "success", baum="b1")}      # vor G(T)
    tests = []
    for k, tag in enumerate(("2026-11-10", "2026-11-11", "2026-11-12")):
        laeufe[(1 + k, 1)] = _zeile(1 + k, 1, tag + "T08:00:00Z", "failure", baum="b%d" % (1 + k))
        tests.append(_rot("t", 1 + k))
    for i in range(20):
        laeufe[(100 + i, 1)] = _zeile(100 + i, 1, "2026-11-11T%02d:30:00Z" % i, "success")
    ab = [{"test": "t", "abgeschlossen": "2026-11-05T00:00:00Z"}]
    verdacht, _ = ww.verdacht_pruefen(laeufe, tests, [], ab)
    assert [v["detail"] for v in verdacht] == ["t"]                  # das alte Gruen von b1 zaehlt nach G(T) nicht mehr
    laeufe[(901, 1)] = _zeile(901, 1, "2026-11-10T20:00:00Z", "success", baum="b1")      # NACH G(T): Gegenstueck
    verdacht, _ = ww.verdacht_pruefen(laeufe, tests, [], ab)
    assert verdacht == []                                            # nur noch 2 Baeume ohne Gruen


def test_w13_runde4_nachmessung_zaehlt_hoechstens_einen_gruenen_versuch_je_baum():
    nach, _, _ = _rueckfall_welt(5, baum="gleich")
    assert nach[0]["gruen"] == 1                                     # 5 gruene Versuche desselben Baums = 1
    nach, _, _ = _rueckfall_welt(200, baum="gleich")                 # weit ueber M: trotzdem nicht bestaetigt
    assert nach[0]["gruen"] == 1 and nach[0]["gruen"] < nach[0]["ziel"] and nach[0]["stand"] == "rueckfall"


def _rueckfall_welt(gruen_nach, baum=None):
    laeufe = {(0, 1): _zeile(0, 1, "2026-11-08T00:00:00Z", "failure")}
    tests = [_rot("t", 0)]
    for i in range(1, 10):
        laeufe[(i, 1)] = _zeile(i, 1, "2026-11-09T%02d:00:00Z" % i, "success")
    laeufe[(50, 1)] = _zeile(50, 1, "2026-11-11T00:00:00Z", "failure")      # roter Lauf mit enthaltenem Fix
    tests.append(_rot("t", 50))
    for i in range(gruen_nach):
        laeufe[(100 + i, 1)] = _zeile(100 + i, 1, "2026-11-12T00:00:00Z", "success", baum=baum)
        tests.append({"test": "t", "lauf_id": 100 + i, "versuch": 1, "ergebnis": "gruen", "quelle": "junit",
                      "einziger": False})
    ctx = _KeinGh()
    ctx.vergleiche = {("F", z["head_sha"]): True for z in laeufe.values()}
    fixes = [{"test": "t", "fix_zeit": "2026-11-10T00:00:00Z", "fix_commit": "F"}]
    return ww.nachmessen(ctx, laeufe, tests, fixes)


def test_w13_runde3_rueckfall_bleibt_melden_trotz_folgender_gruener_laeufe():
    nach, rueck, _ = _rueckfall_welt(5)
    assert nach[0]["stand"] == "rueckfall" and nach[0]["gruen"] == 5      # Zaehlung neu ab dem Rueckfall
    assert [r["grund"] for r in rueck] == ["wackler-rueckfall"] and rueck[0]["lauf"] == 50
    nach, rueck, _ = _rueckfall_welt(nach[0]["ziel"])                     # M gruene Laeufe nach dem Rueckfall
    assert nach[0]["stand"] == "bestaetigt" and rueck == []


def test_w13_runde3_gespeicherter_rot_versuch_bekommt_spaeter_gegenstueck():
    w = Welt()
    w.lauf(101, "aaa101", "failure", ROT_ZEIT, baum="T1")
    job = w.jobs_aus(101, 1, "jobs_testlauf_rot.json")
    w.logs[job] = fix("log_beispiel1.txt")
    erst = auswerten(w)
    assert erst["melden"] == [] and erst["beobachtungen"]["tests"]
    w.lauf(102, "bbb102", "success", GRUEN_ZEIT, baum="T1")
    w.jobs_aus(102, 1, "jobs_gruen.json")
    w.junit(102, JUNIT)
    w.aufrufe.clear()
    gedaechtnis = {"laeufe": erst["beobachtungen"]["laeufe"], "tests": erst["beobachtungen"]["tests"],
                   "fixes": [], "abschluesse": []}
    zweit = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert [m["detail"] for m in zweit["melden"] if m["grund"] == "wackler"] == [T1]
    assert not any(a.startswith("actions/jobs/") for a in w.aufrufe)      # keine erneute Log-Klassifikation


# --- W13 Nachbesserung Runde 5 ------------------------------------------------------------------
def test_w13_runde5_gespeicherter_versuch_behaelt_einschraenkung_und_warnung():
    w = Welt()
    gleicher_baum(w, junit=None)
    junit_abgelaufen(w)
    w.fehler["actions/jobs/%d/logs" % (2001 + 102 * 10000)] = ww.GhFehler(410, "HTTP 410")
    erst = auswerten(w)
    assert erst["eingeschraenkt"] and erst["warnungen"]
    assert all(not k.startswith("_") for e in erst["uebersprungen"] for k in e)            # intern, nie im Bericht
    gedaechtnis = {"laeufe": erst["beobachtungen"]["laeufe"], "tests": erst["beobachtungen"]["tests"],
                   "fixes": [], "abschluesse": []}
    w.aufrufe.clear()
    zweit = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert zweit["eingeschraenkt"] == erst["eingeschraenkt"]            # weiter EINGESCHRAENKT, ohne Neu-Klassifizierung
    assert zweit["warnungen"] == erst["warnungen"]
    assert all(not k.startswith("_") for e in zweit["uebersprungen"] for k in e)
    assert not any(a.startswith("actions/jobs/") for a in w.aufrufe)


def test_w13_runde5_gruener_beleg_nur_aus_vollstaendigem_junit():
    w = Welt()
    gleicher_baum(w, junit=None)
    w.junit(102, JUNIT, teil=1, teile=1)                                  # weniger Artefakte als Teil-Jobs: unvollstaendig
    b = auswerten(w)
    assert not [t for t in b["beobachtungen"]["tests"] if t["ergebnis"] == "gruen"]
    w2 = Welt()
    gleicher_baum(w2)                                                     # vollstaendig: Beleg wird gespeichert
    b2 = auswerten(w2)
    assert [t for t in b2["beobachtungen"]["tests"] if t["ergebnis"] == "gruen"]


# --- W13 Nachbesserung Runde 7 ------------------------------------------------------------------
def test_w13_runde7_wackler_bleibt_bei_wiederholung_aus_dem_gedaechtnis():
    w = Welt()
    w.lauf(103, "ccc", "success", GRUEN_ZEIT, attempt=2)
    w.attempts[(103, 1)] = {"conclusion": "failure", "run_started_at": ROT_ZEIT, "html_url": "https://x/runs/103/attempts/1"}
    job = w.jobs_aus(103, 1, "jobs_testlauf_rot.json")
    w.jobs_aus(103, 2, "jobs_gruen.json")
    w.logs[job] = fix("log_tor_metrik.txt")
    w.junit(103)
    erst = auswerten(w)
    assert [m["detail"] for m in erst["melden"]] == [T2]
    gedaechtnis = {"laeufe": erst["beobachtungen"]["laeufe"], "tests": erst["beobachtungen"]["tests"],
                   "fixes": [], "abschluesse": []}
    w.aufrufe.clear()
    zweit = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert [m["detail"] for m in zweit["melden"] if m["grund"] == "wackler"] == [T2]
    assert zweit["zaehlung"]["wackler_tests"] == 1
    assert zweit["melden"][0]["laeufe"] == [103]


def test_w13_runde7_rohbeleg_wird_gespeichert_und_bei_spaeterem_gegenstueck_genutzt():
    zeile = "FAILED tests/test_x.py::test_x[a] - b] - AssertionError"
    w = Welt()
    w.lauf(101, "aaa101", "failure", ROT_ZEIT, baum="T1")
    job = w.jobs_aus(101, 1, "jobs_testlauf_rot.json")
    w.logs[job] = _log_zeilen([zeile])
    erst = auswerten(w)
    assert erst["melden"] == []
    zeilen = erst["beobachtungen"]["laeufe"]
    assert list(zeilen[0]["roh"]) == ["tests/test_x.py::test_x[a]"]
    w.lauf(102, "bbb102", "success", GRUEN_ZEIT, baum="T1")
    w.jobs_aus(102, 1, "jobs_gruen.json")
    w.junit(102, _junit_mit(("tests.test_x", "test_x[a]")))
    gedaechtnis = {"laeufe": zeilen, "tests": erst["beobachtungen"]["tests"], "fixes": [], "abschluesse": []}
    zweit = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert zweit["melden"] == []
    assert any("Testname nicht eindeutig" in e["detail"] for e in zweit["uebersprungen"])


def test_w13_runde7_rot_anteil_genau_an_der_grenze_ist_kein_verdacht():
    laeufe, tests = {}, []
    for k, tag in enumerate(("2026-11-10", "2026-11-11", "2026-11-12")):
        laeufe[(1 + k, 1)] = _zeile(1 + k, 1, tag + "T08:00:00Z", "failure")
        tests.append(_rot("t", 1 + k))
        laeufe[(100 + k, 1)] = _zeile(100 + k, 1, "2026-11-11T%02d:00:00Z" % (9 + k), "success")
    verdacht, dauerhaft = ww.verdacht_pruefen(laeufe, tests, [], [])
    assert verdacht == [] and [d["rot_anteil"] for d in dauerhaft] == [0.5]
    laeufe[(200, 1)] = _zeile(200, 1, "2026-11-11T12:00:00Z", "success")
    verdacht, dauerhaft = ww.verdacht_pruefen(laeufe, tests, [], [])
    assert [v["detail"] for v in verdacht] == ["t"] and dauerhaft == []


# --- W17 Audit-Nachbesserung ------------------------------------------------------------------
def test_w17_serverluecke_gegenstueck_bleibt_vorlaeufig(monkeypatch):
    """Faengt: neue gruene Gegenstuecke sperren nach 502 die Nachpruefung. Nicht: echte gh-/Schlafdauer."""
    monkeypatch.setattr(ww.time, "sleep", lambda sekunden: None)
    w = Welt()
    w.lauf(101, "aaa101", "failure", ROT_ZEIT, baum="T1")
    job = w.jobs_aus(101, 1, "jobs_testlauf_rot.json")
    w.logs[job] = fix("log_beispiel1.txt")
    erst = auswerten(w)
    gedaechtnis = {"laeufe": erst["beobachtungen"]["laeufe"], "tests": erst["beobachtungen"]["tests"],
                   "fixes": [], "abschluesse": []}
    # Mehr als ein Gegenstueck: keines darf die vorlaeufige Gegenprobe als erledigt speichern.
    for nr in (102, 103):
        w.lauf(nr, "bbb%d" % nr, "success", GRUEN_ZEIT, baum="T1")
        w.jobs_aus(nr, 1, "jobs_gruen.json")
        w.junit(nr, ablauf=True)
    pfad = "actions/jobs/%d/logs" % (101 * 10000 + 2001)
    w.fehler[pfad] = ww.GhFehler(502, "HTTP 502")
    w.aufrufe.clear()
    zweit = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert w.aufrufe.count(pfad) == 2
    assert zweit["eingeschraenkt"] and zweit["zaehlung"]["log_serverfehler"]
    assert zweit["beobachtungen"]["laeufe"] == []
    assert zweit["beobachtungen"]["tests"] == []
    gedaechtnis["laeufe"] += zweit["beobachtungen"]["laeufe"]
    gedaechtnis["tests"] += zweit["beobachtungen"]["tests"]
    del w.fehler[pfad]
    w.aufrufe.clear()
    dritt = ww.auswerten(7, JETZT, w.gh, w.gh_bin, gedaechtnis=gedaechtnis)
    assert w.aufrufe.count(pfad) == 1                     # erneute echte Gegenprobe trotz bekanntem Rot
    assert dritt["eingeschraenkt"] == []
    assert {z["lauf_id"] for z in dritt["beobachtungen"]["laeufe"]} == {102, 103}


def test_w17_serverluecke_warnung_einmal():
    """Faengt: doppelte Detail-Zeilen im Starter-Bericht. Nicht: Versand oder Chat-Kuerzung."""
    daten = {"routine": "wackler", "melden": [], "uebersprungen": [
        {"grund": "log-serverfehler", "detail": "Luecke A"},
        {"grund": "log-serverfehler", "detail": "Luecke A"},
        {"grund": "log-serverfehler", "detail": "Luecke B"},
        {"grund": "log-unlesbar", "detail": "Keine Serverluecke"}]}
    assert ws.feste_hinweise(daten).splitlines() == ["WARNUNG: Luecke A", "WARNUNG: Luecke B"]
