# -*- coding: utf-8 -*-
"""#3028 Welle 2, E1: Tests fuer scripts/worker_schlange.py, ohne Netz, ohne Kindprozess, ohne Modell.

Mergify, gh, git und Orca sind eingespritzte Fakes (Klasse Welt); die Ablage ist eine echte Wegwerf-SQLite
(`worker_ablage` mit umgebogenem Pfad), der Starter wird durch `speichern()` nachgestellt (genau das, was er tut:
`lauf_schreiben(melden=..., schliessen=..., marke_bis=...)`). Die Starter-Teile der Plan-Tests (9d, 10) stehen in
tests/test_worker_start.py bzw. tests/test_worker_ablage.py; hier wird nur die Skript-Seite geprueft.
Beispiele 1-15, 17-22, 32, 34, 35 des Auftrags; Plan-Tests (1) bis (16) der Etappe E1.
"""
import datetime
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_ablage as wa  # noqa: E402
import worker_schlange as ws  # noqa: E402
import worker_wackler as ww  # noqa: E402

UTC = datetime.timezone.utc
MIN = datetime.timedelta(minutes=1)
H = datetime.timedelta(hours=1)
JETZT = datetime.datetime(2026, 12, 2, 2, 0, tzinfo=UTC)
KEY = "ATTRAPPE-KEIN-SCHLUESSEL-ATTRAPPE-KEIN-SCHLUESSEL"
TEST = "tests/test_absender_vormerkung_schwer.py::test_hook_huelle_exit_null_kein_stdout"
TEST_B = "tests/test_zweiter.py::test_b"
TEST_C = "tests/test_dritter.py::test_c"
BASIS = "/v1/repos/Hans-Henschel/kalter-stern/"


def stamp(d):
    return d.strftime("%Y-%m-%dT%H:%M:%S") + ".123456Z"


class Welt:
    """Fake fuer Mergify (transport), gh, git und die Chef-Wache."""

    def __init__(self):
        self.events, self.zaehler = [], 0
        self.status = {"batches": [], "waiting_pull_requests": [], "forming_batches": []}
        self.prs, self.laeufe, self.logs = {}, {}, {}
        self.geschlossen, self.laeufe_sha, self.commits = [], {}, {}
        self.antworten, self.fehler_vor, self.gh_fehler = {}, None, {}
        self.aufrufe, self.gh_log, self.git_log = [], [], []
        self.seite, self.wachen = 100, []

    # --- Aufbau ----------------------------------------------------------------------------------------------
    def austritt(self, pr, wann, tests=(TEST,), rechner="ks-pc", code="CHECKS_FAILED", reason="", id=None,
                 log="ok", link=True, entwurf=False, merged=False):
        self.zaehler += 1
        lauf, job = 500000 + self.zaehler * 10, 700000 + self.zaehler * 10
        ev_id = id if id is not None else 9000 + self.zaehler
        checks = [{"name": "ks-tests"}]
        if link:
            checks[0]["details_url"] = "%s/actions/runs/%d/job/%d" % (ws.REPO_URL, lauf, job)
        self.events.append({"id": ev_id, "type": ws.LEAVE, "received_at": stamp(wann), "pull_request": pr,
                            "metadata": {"merged": merged, "dequeue_code": code, "reason": reason,
                                         "unsuccessful_checks": checks if code == "CHECKS_FAILED" else []}})
        if code == "CHECKS_FAILED" and (link or entwurf):
            self.laeufe[lauf] = [
                {"id": job, "name": "ks-tests", "conclusion": "failure", "runner_name": "ks-pc-4",
                 "html_url": "%s/actions/runs/%d/job/%d" % (ws.REPO_URL, lauf, job)},
                {"id": job + 1, "name": "ks-tests-teil 2", "conclusion": "failure", "runner_name": rechner,
                 "html_url": "%s/actions/runs/%d/job/%d" % (ws.REPO_URL, lauf, job + 1)}]
            self.logs[job] = "Gate: ks-tests failed\n"
            self.logs[job + 1] = (None if log == "abgelaufen" else "" if log == "leer" else
                                  "\n".join("FAILED %s - AssertionError: x" % t for t in tests) + "\n")
        if entwurf:
            sha = "sha%d" % self.zaehler
            self.geschlossen.append({"title": "merge queue: checking #%d on main (%s)" % (pr, sha),
                                     "closed_at": stamp(wann - datetime.timedelta(seconds=55)),
                                     "updated_at": stamp(wann), "head": {"sha": sha}})
            self.laeufe_sha[sha] = lauf
        return ev_id

    def enter(self, pr, queued, id=None):
        self.zaehler += 1
        self.events.append({"id": id or 8000 + self.zaehler, "type": ws.ENTER, "pull_request": pr,
                            "received_at": stamp(queued + datetime.timedelta(seconds=16)),
                            "metadata": {"queued_at": stamp(queued)}})

    def merge(self, pr, wann):
        self.zaehler += 1
        self.events.append({"id": 7000 + self.zaehler, "type": ws.LEAVE, "pull_request": pr,
                            "received_at": stamp(wann),
                            "metadata": {"merged": True, "dequeue_code": "PR_MERGED"}})

    def warten(self, *eintraege):
        """eintraege: (PR, queued_at) -> wartende PRs der Schlange."""
        self.status["waiting_pull_requests"] = [{"number": n, "queued_at": stamp(q)} for n, q in eintraege]

    def pr(self, nr, state="open", merged=False, ref="ticket/9999-etwas"):
        self.prs[nr] = {"state": state, "merged": merged, "head": {"ref": ref}}

    # --- Mergify ---------------------------------------------------------------------------------------------
    def transport(self, url, kopf, zeit):
        self.aufrufe.append((url, dict(kopf)))
        teile = urlsplit(url)
        pfad = teile.path.split(BASIS)[1]
        q = parse_qs(teile.query)
        if pfad in self.antworten:
            status, text = self.antworten[pfad]
            return status, {}, text
        if pfad == "merge-queue/status":
            return 200, {}, json.dumps(self.status)
        assert pfad == "logs", pfad
        von, bis = ws.dt(q["received_from"][0]), ws.dt(q["received_to"][0])
        assert "," not in "".join(q["event_type"]), "event_type darf nicht kommagetrennt sein"
        if self.fehler_vor and von < self.fehler_vor[0]:
            return self.fehler_vor[1], {}, self.fehler_vor[2]
        treffer = sorted((e for e in self.events if e["type"] in q["event_type"] and von <= ws.dt(e["received_at"]) <= bis),
                         key=lambda e: e["received_at"], reverse=True)
        start = int(q.get("cursor", ["0"])[0])
        kopfzeilen = {}
        if start + self.seite < len(treffer):
            kopfzeilen["Link"] = '<%s&cursor=%d>; rel="next"' % (url.split("&cursor=")[0], start + self.seite)
        return 200, kopfzeilen, json.dumps({"size": len(treffer), "per_page": 100,
                                            "events": treffer[start:start + self.seite]})

    def logs_anfragen(self, typ):
        return [(u, parse_qs(urlsplit(u).query)) for u, _ in self.aufrufe
                if urlsplit(u).path.endswith("/logs") and typ in parse_qs(urlsplit(u).query)["event_type"]]

    # --- GitHub ----------------------------------------------------------------------------------------------
    def gh(self, *args):
        assert args[0] == "api"
        pfad = args[1].split("repos/Hans-Henschel/kalter-stern/", 1)[1]
        self.gh_log.append(pfad)
        for muster, (status, text) in self.gh_fehler.items():
            if muster in pfad:
                raise ww.GhFehler(status, text)
        teile = pfad.split("?")[0].split("/")
        if teile[0] == "pulls" and len(teile) == 2:
            return json.dumps(self.prs.get(int(teile[1]), {"state": "open", "merged": False,
                                                           "head": {"ref": "ticket/9999-etwas"}}))
        if teile[0] == "pulls":
            return json.dumps(self.geschlossen if "page=1" in pfad else [])
        if pfad.startswith("actions/runs/") and pfad.split("?")[0].endswith("/jobs"):
            jobs = self.laeufe.get(int(teile[2]))
            if jobs is None:
                raise ww.GhFehler(404, "HTTP 404 Not Found")
            return json.dumps({"total_count": len(jobs), "jobs": jobs})
        if pfad.startswith("actions/runs?head_sha="):
            sha = pfad.split("head_sha=")[1].split("&")[0]
            return json.dumps({"workflow_runs": [{"id": self.laeufe_sha[sha], "conclusion": "failure"}]})
        if pfad.startswith("actions/jobs/") and pfad.endswith("/logs"):
            text = self.logs[int(teile[2])]
            if text is None:
                raise ww.GhFehler(410, "HTTP 410 Gone")
            return text
        raise AssertionError("unerwarteter gh-Aufruf: " + pfad)

    # --- git, Orca -------------------------------------------------------------------------------------------
    def git(self, *args):
        self.git_log.append(args)
        return "\n".join("%s\x1f%s" % c for c in self.commits.get(args[-1], []))

    def wache(self):
        return list(self.wachen)


_STAND = {}


@pytest.fixture(autouse=True)
def ablage(tmp_path, monkeypatch):
    _STAND.update(tmp=tmp_path, mp=monkeypatch, n=0)
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / "a0" / name)


def neue_welt():
    """Neue Welt mit frischer, leerer Ablage (ein Test hat mehrere unabhaengige Faelle)."""
    _STAND["n"] += 1
    ordner = _STAND["tmp"] / ("a%d" % _STAND["n"])
    _STAND["mp"].setattr(wa.ablage_zustand, "pfad", lambda name: ordner / name)
    return Welt()


def takt(welt, jetzt, nur_pruefen=False, ab=None, bis=None):
    return ws.auswerten(ws.Lauf(ws.Mergify(welt.transport, KEY), welt.gh, welt.git, welt.wache, jetzt,
                                nur_pruefen, ab, bis))


def speichern(b, jetzt):
    """Der Starter: Bericht, Faelle, Schliessen und Marke atomar."""
    wa.lauf_schreiben(ws.ROUTINE, "bericht", "Bericht", b["melden"], bool(b["melden"]), gestartet=jetzt,
                      beendet=jetzt, schliessen=b.get("schliessen") or None, marke_bis=b.get("marke_bis"))


def abgelegt():
    return {json.loads(z["text"])["kennung"]: (json.loads(z["text"]), bool(z["offen"]))
            for z in wa.faelle_lesen(ws.ROUTINE)}


def neu(b):
    """Neue Faelle wie der Starter: Schluessel noch nicht in der Ablage."""
    bekannt = set(abgelegt())
    return [f for f in b["melden"] if f["kennung"] not in bekannt]


def beispiel1(w, rechner=("ks-pc-2", "ks-pc-2", "ks-pc")):
    """Fall 2026-12-02: #3358, #3364, #3363 fliegen mit demselben Test raus, alle wieder in der Schlange."""
    d = datetime.datetime(2026, 12, 1, 23, 36, 41, tzinfo=UTC)
    w.austritt(3358, d, rechner=rechner[0])
    w.austritt(3364, d + 41 * MIN, rechner=rechner[1])
    w.austritt(3363, d + 62 * MIN, rechner=rechner[2])
    w.warten((3358, JETZT - 35 * MIN), (3363, JETZT - 34 * MIN), (3364, JETZT - 33 * MIN))
    w.merge(3351, JETZT - 10 * MIN)
    w.commits["tests/test_absender_vormerkung_schwer.py"] = [
        ("0a49dfb15c", "Ticket #3119: W4-Test sucht Git-Bash, Uebergabe #3127"), ("ae657c2114", "Ticket #3119: W4.1")]
    return w


# =====================================================================================================
def test_e1_01_austritt_ein_fall():
    """(1) A einzel, Ablage scheitert, B tritt aus -> naechster Lauf legt beide als Gruppe an, Marke rueckt mit der
    Ablage; Beispiele 2, 9, 13, 15 (ein Austritt = ein Fall)."""
    w = neue_welt()
    w.austritt(3358, JETZT - 20 * MIN, rechner="ks-pc-2")
    b1 = takt(w, JETZT)
    assert [f["grund"] for f in b1["melden"]] == ["einzel"]
    kennung_a = b1["melden"][0]["kennung"]
    assert kennung_a.startswith("austritt:3358:") and "marke_bis" in b1
    assert wa.marke_lesen() is None          # Ablage "scheitert": nichts gespeichert, Marke unveraendert
    t2 = JETZT + 30 * MIN
    w.austritt(3363, JETZT + 10 * MIN, rechner="ks-pc")
    b2 = takt(w, t2)
    assert {f["grund"] for f in b2["melden"]} == {"gemeinsame-ursache"} and len(b2["melden"]) == 2
    assert kennung_a in {f["kennung"] for f in b2["melden"]}
    speichern(b2, t2)
    assert ws.dt(wa.marke_lesen()) == t2 and b2["marke_bis"] == ws.zt(t2)

    # Beispiel 2: Einzelfall mit Herkunft aus dem Zweig, kein Kommentar
    w = neue_welt()
    w.pr(3349, ref="ticket/3349-irgendwas")
    w.austritt(3349, JETZT - 20 * MIN, tests=("tests/test_nur_hier.py::test_x",))
    f = takt(w, JETZT)["melden"][0]
    assert f["grund"] == "einzel" and f["pr"] == [3349] and f["ticket"] == 3349 and "Ticket #3349" in f["detail"]
    assert f["gruppe"] == [] and not any("kommentar" in k.lower() or "meldeziel" in k for k in f)
    # Beispiel 9: Log abgelaufen -> nicht gruppiert, Ticket des PR als Angabe
    w = neue_welt()
    w.austritt(3350, JETZT - 20 * MIN, log="abgelaufen")
    w.austritt(3351, JETZT - 10 * MIN, log="abgelaufen")
    for f in takt(w, JETZT)["melden"]:
        assert f["grund"] == "einzel" and f["tests"] == [] and f["gruppe"] == []
        assert "Testname nicht lesbar (Log abgelaufen)" in f["detail"] and f["ticket"] == 9999
    # Beispiel 13: Austritt vor dem Fensterbeginn (received_at) -> nichts
    w = neue_welt()
    w.austritt(3352, JETZT - 7 * H)
    assert takt(w, JETZT)["melden"] == []
    # Beispiel 15: Austritt zwischen zwei Takten, PR steht inzwischen wieder in der Schlange -> wird gemeldet
    w = neue_welt()
    w.austritt(3364, JETZT - 20 * MIN)
    w.warten((3364, JETZT - 5 * MIN))
    assert [f["nr"] for f in takt(w, JETZT)["melden"]] == [3364]
    # Lauf nicht zuordenbar (kein Lauf-Link, kein Entwurfs-PR) und die Entwurfs-PR-Suche als Ersatzweg
    w = neue_welt()
    w.austritt(4001, JETZT - 20 * MIN, link=False)
    f = takt(w, JETZT)["melden"][0]
    assert f["grund"] == "einzel" and "Lauf nicht zuordenbar" in f["detail"]
    w = neue_welt()
    w.austritt(4002, JETZT - 20 * MIN, link=False, entwurf=True)
    f = takt(w, JETZT)["melden"][0]
    assert f["tests"] == [TEST] and f["lauf_url"].startswith(ws.REPO_URL + "/actions/runs/")


def test_e1_02_umgruppierung_selber_schluessel():
    """(2) A als einzel abgelegt, B tritt spaeter aus -> A ist derselbe Fall mit Art gemeinsame-ursache, nur B ist neu."""
    w = neue_welt()
    w.austritt(3358, JETZT - 40 * MIN, rechner="ks-pc")
    b1 = takt(w, JETZT)
    speichern(b1, JETZT)
    kennung_a = b1["melden"][0]["kennung"]
    assert abgelegt()[kennung_a][0]["grund"] == "einzel"
    w.austritt(3363, JETZT + 5 * MIN, rechner="ks-pc-2")
    t2 = JETZT + 30 * MIN
    b2 = takt(w, t2)
    nur_neu = neu(b2)
    assert len(nur_neu) == 1 and nur_neu[0]["nr"] == 3363
    a2 = next(f for f in b2["melden"] if f["kennung"] == kennung_a)
    assert a2["grund"] == "gemeinsame-ursache" and a2["pr"] == [3358, 3363] and a2["meldung"] == {}
    (zeile,) = nur_neu[0]["meldung"].values()
    assert zeile.startswith("Gruppe aus zwei PRs") and "#3358, #3363" in zeile
    assert a2["gruppe"] == nur_neu[0]["gruppe"] and len(a2["gruppe"]) == 1


def test_e1_03_kein_zweiter_fall():
    """(3) ein Austritt = ein Fall; Beispiele 7, 14 (kein Kommentar), 17 (verlorene Ablage), 32 (Doppelmelde-Schutz)."""
    w = beispiel1(Welt())
    b1 = takt(w, JETZT)
    assert len(b1["melden"]) == 3 and all(f["kennung"].startswith("austritt:") for f in b1["melden"])
    assert all("dequeued" not in json.dumps(f) for f in b1["melden"])
    assert len({f["kennung"] for f in b1["melden"]}) == 3
    speichern(b1, JETZT)
    # naechster Takt: nichts Neues, auch mit frischer Ablage-Verbindung (jeder Aufruf oeffnet neu)
    t2 = JETZT + 30 * MIN
    b2 = takt(w, t2)
    assert neu(b2) == [] and {f["kennung"] for f in b2["melden"]} == {f["kennung"] for f in b1["melden"]}
    speichern(b2, t2)
    # #3364 fliegt nach neuer Einreihung erneut raus: neues Ereignis -> neuer Fall
    w.austritt(3364, t2 + 10 * MIN)
    # Testwelt-Berichtigung (Plan W2 Schritt 3, S2): die Schlange bliebe sonst 70 Minuten nicht-leer ohne Merge, und der
    # Takt meldete zu Recht einen Stau S2; ein Merge in der Zwischenzeit haelt die Welt wirklichkeitsnah
    w.merge(3351, t2 + 20 * MIN)
    t3 = t2 + 30 * MIN
    b3 = takt(w, t3)
    (neuer,) = neu(b3)
    assert neuer["nr"] == 3364 and neuer["kennung"] not in {f["kennung"] for f in b1["melden"]}
    assert "#3364 erneut" in next(iter(neuer["meldung"].values()))
    # Beispiel 32: A im Takt 1, Takt 2 ohne A im Fenster, Takt 3 sieht A wieder -> A nicht neu; e2 desselben PR -> neu
    w = neue_welt()
    w.austritt(3358, JETZT - 20 * MIN, id=555)
    b = takt(w, JETZT)
    speichern(b, JETZT)
    leer = Welt()
    b = takt(leer, JETZT + 30 * MIN)
    speichern(b, JETZT + 30 * MIN)
    assert neu(takt(w, JETZT + 60 * MIN)) == []
    w.austritt(3358, JETZT + 40 * MIN, id=556)
    assert [f["kennung"] for f in neu(takt(w, JETZT + 60 * MIN))] == ["austritt:3358:556"]
    # Abbruch zwischen Skript und Ablage: B nicht in faelle -> naechster Lauf gibt B erneut aus
    w.austritt(3359, JETZT + 45 * MIN, id=557)
    assert "austritt:3359:557" in {f["kennung"] for f in takt(w, JETZT + 60 * MIN)["melden"]}
    assert "austritt:3359:557" in {f["kennung"] for f in takt(w, JETZT + 61 * MIN)["melden"]}


def test_e1_03a_verlorene_ablage(tmp_path, monkeypatch):
    """Beispiel 17: Ablage verloren -> naechster Takt meldet die Faelle im Fenster einmal erneut, danach nicht mehr."""
    w = beispiel1(Welt())
    speichern(takt(w, JETZT), JETZT)
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / "neu" / name)
    b = takt(w, JETZT + 30 * MIN)
    assert len(neu(b)) == 3
    speichern(b, JETZT + 30 * MIN)
    # Testwelt-Berichtigung: sonst meldet der Takt 03:00 zu Recht den Stau S2 (W2 Schritt 3)
    w.merge(3351, JETZT + 45 * MIN)
    assert neu(takt(w, JETZT + 60 * MIN)) == []


def test_e1_04_beispiel1_eine_gruppenzeile():
    """(4) Beispiel 1: drei Faelle gemeinsame-ursache, ein Gruppen-Schluessel, eine Meldungszeile; Beispiele 11, 18."""
    w = beispiel1(Welt())
    b = takt(w, JETZT)
    faelle = b["melden"]
    assert len(faelle) == 3 and {f["grund"] for f in faelle} == {"gemeinsame-ursache"}
    assert {f["nr"] for f in faelle} == {3358, 3363, 3364}
    assert all(f["pr"] == [3358, 3363, 3364] and f["ticket"] == 3119 for f in faelle)
    assert len({tuple(f["gruppe"]) for f in faelle}) == 1 and len(faelle[0]["gruppe"]) == 1
    assert len({json.dumps(f["meldung"], sort_keys=True) for f in faelle}) == 1
    zeile = faelle[0]["meldung"][faelle[0]["gruppe"][0]]
    assert zeile.startswith("Gruppe aus drei PRs zu " + TEST) and "#3358, #3363, #3364" in zeile
    assert "main oder Umgebung aller Rechner" in zeile and "(ks-pc, ks-pc-2)" in zeile
    assert faelle[0]["gruppe"][0].startswith(TEST + "|2026-12-01T23:36:41")
    for f in faelle:
        assert "ks-pc-2" in f["detail"] and "#3358 (ks-pc-2)" in f["detail"] and "#3363 (ks-pc)" in f["detail"]
        assert "#3364 (ks-pc-2)" in f["detail"] and "Herkunft des Tests: Ticket #3119" in f["detail"]
        assert "main oder Umgebung aller Rechner" in f["detail"]
        assert f["runner"] != ["ks-pc-4"] and "ks-pc-4" not in f["detail"]      # Gate-Rechner ist nicht der Testrechner
        assert f["lauf_url"].startswith(ws.REPO_URL + "/actions/runs/") and f["links"]
    assert b["geraeumt"] == [] and b["uebersprungen"] == [] and b["zaehlung"]["laenge"] == 3
    # Beispiel 18: gleiche Rechner -> "alle auf Rechner X"
    w = beispiel1(Welt(), rechner=("ks-pc", "ks-pc", "ks-pc"))
    zeile = next(iter(takt(w, JETZT)["melden"][0]["meldung"].values()))
    assert "alle auf Rechner ks-pc" in zeile and "mehreren" not in zeile
    # Beispiel 11: Herkunft nicht ableitbar -> "Herkunft unbekannt" mit dem Commit, ohne Ticket
    w = beispiel1(Welt())
    w.commits["tests/test_absender_vormerkung_schwer.py"] = [("abc1234", "Aufraeumen"), ("def5678", "Noch eins"),
                                                              ("0123456", "Und noch eins")]
    for f in takt(w, JETZT)["melden"]:
        assert f["ticket"] is None and "Herkunft unbekannt" in f["detail"] and "abc1234 Aufraeumen" in f["detail"]
    # Beispiel 14: die Rolle bleibt eng -- nichts ausser Lesen (nur GET-artige Aufrufe, kein Kommentar-Feld)
    assert all(not p.startswith("issues") for p in w.gh_log)


def test_e1_05_kette_6h_getrennt():
    """(5) Kette: Abstand ueber 6 Stunden -> zwei Einzelfaelle; Beispiel 19 ueber Lauf-Grenzen und '#3364 erneut'."""
    w = neue_welt()
    t0 = datetime.datetime(2026, 12, 3, 0, 5, tzinfo=UTC)
    w.austritt(3358, t0)
    w.austritt(3363, t0 + 7 * H)
    b = takt(w, t0 + 7 * H + 20 * MIN, ab=None)
    assert {f["grund"] for f in b["melden"]} == {"einzel"} and b["melden"][0]["gruppe"] == []
    # Beispiel 19
    w = neue_welt()
    w.austritt(3358, t0)
    w.austritt(3363, t0 + 20 * MIN)
    w.austritt(3364, t0 + 40 * MIN)
    takte = [datetime.datetime(2026, 12, 3, 0, 30, tzinfo=UTC), datetime.datetime(2026, 12, 3, 1, 0, tzinfo=UTC),
             datetime.datetime(2026, 12, 3, 1, 30, tzinfo=UTC)]
    # Takt 00:30 sieht nur die ersten zwei: der dritte Austritt liegt noch in der Zukunft
    dritter = w.events.pop()
    b = takt(w, takte[0])
    assert len(neu(b)) == 2 and {f["grund"] for f in b["melden"]} == {"gemeinsame-ursache"}
    assert next(iter(neu(b)[0]["meldung"].values())).startswith("Gruppe aus zwei PRs")
    speichern(b, takte[0])
    w.events.append(dritter)
    b = takt(w, takte[1])
    (dritter_fall,) = neu(b)
    assert dritter_fall["nr"] == 3364 and dritter_fall["grund"] == "gemeinsame-ursache"
    assert next(iter(dritter_fall["meldung"].values())).startswith("Nachtrag +PR #3364 zur Gruppe")
    assert len({f["pr"] and tuple(f["pr"]) for f in b["melden"]}) == 1
    speichern(b, takte[1])
    b = takt(w, takte[2])
    assert neu(b) == []
    speichern(b, takte[2])
    w.austritt(3364, datetime.datetime(2026, 12, 3, 2, 10, tzinfo=UTC))
    b = takt(w, datetime.datetime(2026, 12, 3, 2, 15, tzinfo=UTC))
    (erneut,) = neu(b)
    assert erneut["nr"] == 3364 and erneut["grund"] == "gemeinsame-ursache"
    assert next(iter(erneut["meldung"].values())).startswith("#3364 erneut")
    assert erneut["gruppe"] == b["melden"][0]["gruppe"]


def test_e1_06_marke_haengt_nicht():
    """(6) Marke nur vom echten, vollstaendigen Lauf; Fensterbeginn = Marke minus 30 Minuten; Erstlauf-Wiederherstellung."""
    w = neue_welt()
    w.austritt(3358, JETZT - 20 * MIN)
    b = takt(w, JETZT)
    assert b["marke_bis"] == ws.zt(JETZT)
    # Bericht abgelegt -> Marke = marke_bis, auch ohne neue Faelle
    speichern(b, JETZT)
    assert ws.dt(wa.marke_lesen()) == JETZT
    # Pruefzeitlauf verschiebt nichts: kein marke_bis, auch nicht mit --fenster
    pruef = takt(w, JETZT + 10 * MIN, nur_pruefen=True)
    assert "marke_bis" not in pruef and "marke_bis" not in takt(w, JETZT + 10 * MIN, True, ab=JETZT - H)
    speichern(pruef, JETZT + 10 * MIN)
    assert ws.dt(wa.marke_lesen()) == JETZT
    # naechster echter Lauf liest ab Marke minus 30 Minuten
    w.aufrufe.clear()
    b2 = takt(w, JETZT + 30 * MIN)
    (anfrage,) = w.logs_anfragen(ws.LEAVE)
    assert ws.dt(anfrage[1]["received_from"][0]) == JETZT - 30 * MIN
    assert b2["marke_bis"] == ws.zt(JETZT + 30 * MIN) and neu(b2) == []      # Lauf ohne neue Faelle setzt die Marke
    # mehrere Fehlerlaeufe hintereinander, dazwischen ein Austritt -> nach der Wiederherstellung gemeldet
    w.austritt(3359, JETZT + 50 * MIN)
    for k in (1, 2):
        w.antworten["merge-queue/status"] = (500, "kaputt")
        with pytest.raises(ws.MergifyFehler):
            takt(w, JETZT + (60 + 30 * k) * MIN)
    del w.antworten["merge-queue/status"]
    assert ws.dt(wa.marke_lesen()) == JETZT                                # Marke unveraendert
    assert [f["nr"] for f in neu(takt(w, JETZT + 150 * MIN))] == [3359]
    # Beispiel 32: Erstlauf findet Austritt, Ablage scheitert, Wiederherstellung nach 8 Stunden
    w = neue_welt()
    start = JETZT
    wa.start_schreiben(ws.ROUTINE, gestartet=start)
    wa.start_schreiben(ws.ROUTINE, gestartet=start + 8 * H)   # eigene Marke des laufenden Takts (der Starter schreibt sie)
    w.austritt(3358, start - 2 * H, id=777)
    spaet = start + 8 * H
    b = takt(w, spaet)
    assert "austritt:3358:777" in {f["kennung"] for f in b["melden"]}
    assert b["zaehlung"]["nachholfenster"] is True
    assert any(f["grund"] == "schlange-vollstaendigkeit-unbekannt" for f in b["melden"])
    # ungestoerter Erstlauf: kein frueherer Start, kein Nachhol-Lauf
    erst = takt(Welt(), JETZT)
    assert erst["zaehlung"]["nachholfenster"] is False and erst["melden"] == []


def test_e1_07_schliessregel():
    """(7) Konflikt/einzel schliessen nur bei gemergtem oder geschlossenem PR, Gruppe nach 6 Stunden; zwei Stufen;
    Beispiele 12, 33; Takt nach der Chef-Wache schliesst ueber `schliessen`."""
    w = neue_welt()
    t0 = JETZT
    w.austritt(4100, t0 - 10 * MIN, code="CONFLICT_WITH_BASE_BRANCH")
    w.austritt(4101, t0 - 9 * MIN, tests=("tests/test_e.py::test_e",))
    b = takt(w, t0)
    assert {f["nr"]: f["grund"] for f in b["melden"]} == {4100: "konflikt", 4101: "einzel"}
    assert "rebase" in next(f for f in b["melden"] if f["nr"] == 4100)["detail"]
    speichern(b, t0)
    # 7 Stunden spaeter: PR offen -> Fall bleibt offen und sichtbar
    # Testwelt-Berichtigung (W2 Schritt 4): ein Takt nach 7 Stunden Pause waere ein Nachhol-Lauf (Fall nr 0,
    # `schlange-vollstaendigkeit-unbekannt`); mit dem Takt nach 6 Stunden bleibt die Marke im Normalfenster
    speichern(takt(w, t0 + 6 * H), t0 + 6 * H)
    t1 = t0 + 7 * H
    b1 = takt(w, t1)
    assert {f["nr"] for f in b1["melden"]} == {4100, 4101} and not any(f.get("beendet") for f in b1["melden"])
    assert b1["schliessen"] == [] and b1["geraeumt"] == []
    speichern(b1, t1)
    # PR 4100 gemergt, 4101 geschlossen -> Stufe 1: beendet, noch nicht geschlossen
    w.pr(4100, state="closed", merged=True)
    w.pr(4101, state="closed")
    t2 = t1 + 30 * MIN
    b2 = takt(w, t2)
    for f in b2["melden"]:
        assert "beendet zwischen %s und %s" % (ws.zt(t1), ws.zt(t2)) in f["detail"] and f["beendet"]
    assert b2["schliessen"] == []
    speichern(b2, t2)
    # Wache VOR der Ablage des Ende-Textes schliesst nicht (Audit b)
    w.wachen = [t2 - 5 * MIN]
    b3 = takt(w, t2 + 30 * MIN)
    assert b3["schliessen"] == [] and len(b3["melden"]) == 2
    # erfolgreiche Wache danach: Fall in `schliessen`, nicht mehr in `melden`; Beispiel 36 (Takt direkt nach der Wache)
    w.wachen = [t2 + 10 * MIN]
    b4 = takt(w, t2 + 30 * MIN)
    assert sorted(b4["schliessen"]) == sorted(f["kennung"] for f in b2["melden"])
    assert b4["melden"] == [] and {g["nr"] for g in b4["geraeumt"]} == {4100, 4101}
    speichern(b4, t2 + 30 * MIN)
    assert not any(offen for _, offen in abgelegt().values())
    # Gruppen-Frist: genau 6 Stunden nach dem juengsten Austritt noch offen, mit mehr als 6 Stunden beendet
    w = neue_welt()
    g0 = datetime.datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    w.austritt(3358, g0 + 5 * MIN)
    w.austritt(3363, g0 + 10 * MIN)
    speichern(takt(w, g0 + 15 * MIN), g0 + 15 * MIN)
    letzter = g0 + 10 * MIN
    b = takt(w, letzter + 6 * H)
    assert not any(f.get("beendet") for f in b["melden"])
    speichern(b, letzter + 6 * H)
    b = takt(w, letzter + 6 * H + 31 * MIN)
    assert len(b["melden"]) == 2 and all(f.get("beendet") for f in b["melden"])
    assert all(f["grund"] == "gemeinsame-ursache" for f in b["melden"])
    # ein Fall, der von einzel zu gemeinsame-ursache wechselte, folgt der Gruppen-Frist
    w = neue_welt()
    w.austritt(3358, g0)
    speichern(takt(w, g0 + 5 * MIN), g0 + 5 * MIN)
    w.austritt(3363, g0 + 8 * MIN)
    speichern(takt(w, g0 + 10 * MIN), g0 + 10 * MIN)
    assert {a[0]["grund"] for a in abgelegt().values()} == {"gemeinsame-ursache"}
    # Testwelt-Berichtigung (W2 Schritt 4): Zwischentakt, sonst waere der Takt ein Nachhol-Lauf (Fall nr 0)
    speichern(takt(w, g0 + 6 * H), g0 + 6 * H)
    b = takt(w, g0 + 8 * MIN + 6 * H + 31 * MIN)
    assert all(f.get("beendet") for f in b["melden"])


def test_e1_07a_mehrere_gruppen_offen():
    """(7a) Ein Fall in zwei Gruppen endet erst, wenn beide ruhig sind; solange eine aktiv ist, bleibt er offen."""
    w = neue_welt()
    t0 = datetime.datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    w.austritt(5001, t0, tests=(TEST_B, TEST_C))                     # A in Y und Z
    speichern(takt(w, t0 + 5 * MIN), t0 + 5 * MIN)
    w.austritt(5002, t0 + 10 * MIN, tests=(TEST_B,))                 # B: Gruppe Y mit A
    speichern(takt(w, t0 + 15 * MIN), t0 + 15 * MIN)
    w.austritt(5003, t0 + 5 * H, tests=(TEST_C,))                    # C: Gruppe Z mit A
    t3 = t0 + 5 * H + 5 * MIN
    b = takt(w, t3)
    a = next(f for f in b["melden"] if f["nr"] == 5001)
    assert a["grund"] == "gemeinsame-ursache" and len(a["gruppe"]) == 2
    speichern(b, t3)
    # 6h20: Gruppe Y seit mehr als 6h ruhig, Z aktiv -> A bleibt offen und der Text wird aktualisiert
    b = takt(w, t0 + 6 * H + 20 * MIN)
    kennungen = {f["nr"]: f for f in b["melden"]}
    assert not kennungen[5001].get("beendet") and not kennungen[5003].get("beendet")
    assert kennungen[5002].get("beendet")                               # B steht nur in Y
    assert "Gruppe aus" in kennungen[5001]["detail"]
    speichern(b, t0 + 6 * H + 20 * MIN)
    # beide ruhig -> A endet
    b = takt(w, t0 + 11 * H + 10 * MIN)
    assert next(f for f in b["melden"] if f["nr"] == 5001).get("beendet")


def test_e1_07b_pr_state_unlesbar_laesst_fall():
    """(7b) PR-Antwort ohne gueltiges `state` belegt weder Merge noch Schliessen: Einzel- und Konfliktfall bleiben
    unveraendert offen, mit Hinweiszeile; `merged` oder `closed` beendet danach wie bisher."""
    for antwort in ({}, {"state": None}, {"state": "unbekannt"}, {"merged": False}):
        w = neue_welt()
        w.austritt(4001, JETZT - 20 * MIN)
        w.austritt(4002, JETZT - 10 * MIN, tests=(), code="CONFLICT_WITH_BASE_BRANCH")
        speichern(takt(w, JETZT), JETZT)
        vorher = {k: v[0] for k, v in abgelegt().items()}
        assert sorted(f["grund"] for f in vorher.values()) == ["einzel", "konflikt"]
        w.prs = {nr: dict(antwort, head={"ref": "ticket/9999-etwas"}) for nr in (4001, 4002)}
        w.wachen = [JETZT + 10 * MIN]
        b = takt(w, JETZT + 30 * MIN)
        assert {f["kennung"]: f for f in b["melden"]} == vorher, antwort
        assert b["schliessen"] == [] and b["geraeumt"] == []
        assert len([x for x in b["warnungen"] if x["hinweis"] and "Zustand nicht lesbar" in x["text"]]) == 2
    w.prs = {4001: {"merged": True}, 4002: {"state": "closed"}}
    b = takt(w, JETZT + 60 * MIN)
    assert len(b["melden"]) == 2 and all(f.get("beendet") for f in b["melden"])


def test_e1_07c_einzel_wird_gruppe_vor_beenden():
    """(7c) PR A (Einzelfall) ist geschlossen, PR B tritt vor dem naechsten Takt mit demselben Test aus: A wird
    Teil der gemeinsamen Ursache und nicht als Einzelfall beendet."""
    def einzelfall_dann_zweiter_austritt():
        w = neue_welt()
        w.austritt(4101, JETZT - 40 * MIN)
        b = takt(w, JETZT - 30 * MIN)
        assert [f["grund"] for f in b["melden"]] == ["einzel"]
        speichern(b, JETZT - 30 * MIN)
        w.pr(4101, state="closed")
        w.austritt(4102, JETZT - 10 * MIN)
        return w

    faelle = {f["nr"]: f for f in takt(einzelfall_dann_zweiter_austritt(), JETZT)["melden"]}
    assert sorted(faelle) == [4101, 4102] and {f["grund"] for f in faelle.values()} == {"gemeinsame-ursache"}
    assert not faelle[4101].get("beendet") and faelle[4101]["pr"] == [4101, 4102]
    assert faelle[4101]["gruppe"] == faelle[4102]["gruppe"]
    # Takt erst nach mehr als 6h Ruhe: die Gruppen-Schliessregel beendet A, und zwar als Gruppenfall
    b = takt(einzelfall_dann_zweiter_austritt(), JETZT + 8 * H)
    a = next(f for f in b["melden"] if f["nr"] == 4101)
    assert a["beendet"] and a["grund"] == "gemeinsame-ursache" and a["pr"] == [4101, 4102]


def test_e1_08_prueflauf_texte_unveraendert():
    """(8) Pruefzeitlauf: melden = die schon offenen Faelle unveraendert, neues nur als Hinweiszeile, keine Marke,
    nichts zu schliessen; der naechste echte Lauf meldet den Austritt als neuen Fall; Beispiele 20-22 (Schluessel)."""
    w = neue_welt()
    w.austritt(3358, JETZT - 20 * MIN)
    b0 = takt(w, JETZT)
    speichern(b0, JETZT)
    vorher = abgelegt()
    w.austritt(3359, JETZT + 10 * MIN, tests=("tests/test_neu.py::test_n",))
    t1 = JETZT + 30 * MIN
    p = takt(w, t1, nur_pruefen=True)
    assert p["melden"] == [vorher[b0["melden"][0]["kennung"]][0]]              # Text unveraendert, inkl. gemessen_utc
    assert p["geraeumt"] == [] and p["schliessen"] == [] and "marke_bis" not in p
    assert any(x["hinweis"] and "Prüflauf: würde neu melden" in x["text"] and "3359" in x["text"]
               for x in p["warnungen"])
    speichern(p, t1)                                                         # der Starter legt auch das ab
    assert {k: v[0] for k, v in abgelegt().items()} == {k: v[0] for k, v in vorher.items()}
    assert ws.dt(wa.marke_lesen()) == JETZT
    echt = takt(w, t1 + 30 * MIN)
    assert [f["nr"] for f in neu(echt)] == [3359] and echt["marke_bis"]
    # nichts Neues: schon offene Faelle bleiben auch ohne Messung in melden (kein Doppelmelden im naechsten echten Lauf)
    leer = takt(Welt(), t1, nur_pruefen=True)
    assert leer["melden"] == [vorher[b0["melden"][0]["kennung"]][0]]
    # --trocken ueber main: gleiche Regel, Ausgabe genau ein JSON-Objekt
    # (Schluessel-Pruefungen stehen in test_e1_13)


def test_e1_09_drei_austritte_ein_lauf():
    """(9) Drei neue Austritte desselben Tests von drei PRs im selben Lauf -> drei Faelle gemeinsame-ursache und eine
    Zeile, auch bei umgekehrter Reihenfolge; zweiter PR zu einem als einzel abgelegten Fall -> nur einer neu."""
    for reihenfolge in ((3358, 3364, 3363), (3363, 3364, 3358)):
        w = neue_welt()
        for i, pr in enumerate(reihenfolge):
            w.austritt(pr, JETZT - (60 - 10 * i) * MIN)
        b = takt(w, JETZT)
        assert len(b["melden"]) == 3 and {f["grund"] for f in b["melden"]} == {"gemeinsame-ursache"}
        assert all(f["pr"] == [3358, 3363, 3364] for f in b["melden"])
        assert len({json.dumps(f["meldung"], sort_keys=True) for f in b["melden"]}) == 1
        zeile = next(iter(b["melden"][0]["meldung"].values()))
        assert zeile.startswith("Gruppe aus drei PRs") and "#3358, #3363, #3364" in zeile
    w = neue_welt()
    w.austritt(3358, JETZT - 40 * MIN)
    speichern(takt(w, JETZT - 30 * MIN), JETZT - 30 * MIN)
    w.austritt(3363, JETZT - 10 * MIN)
    b = takt(w, JETZT)
    assert {f["grund"] for f in b["melden"]} == {"gemeinsame-ursache"} and [f["nr"] for f in neu(b)] == [3363]


def test_e1_09a_zwei_ketten_zwei_zeilen():
    """(9a) Zwei Ketten im selben Lauf -> zwei verschiedene `gruppe`; zwei neue PRs zu einer gemeldeten Gruppe ->
    eine Nachtrags-Zeile."""
    w = neue_welt()
    w.austritt(1001, JETZT - 50 * MIN, tests=(TEST_B,))
    w.austritt(1002, JETZT - 40 * MIN, tests=(TEST_B,))
    w.austritt(1003, JETZT - 30 * MIN, tests=(TEST_C,))
    w.austritt(1004, JETZT - 20 * MIN, tests=(TEST_C,))
    b = takt(w, JETZT)
    gruppen = {tuple(f["gruppe"]) for f in b["melden"]}
    assert len(gruppen) == 2 and all(len(g) == 1 for g in gruppen)
    zeilen = {f["gruppe"][0]: f["meldung"][f["gruppe"][0]] for f in b["melden"]}
    assert len(set(zeilen.values())) == 2
    # derselbe Test nach mehr als 6 Stunden Pause im selben Lauf (Nachhol-Fenster ueber den ersten Start)
    w = neue_welt()
    wa.start_schreiben(ws.ROUTINE, gestartet=JETZT - 12 * H)
    wa.start_schreiben(ws.ROUTINE, gestartet=JETZT)             # eigene Marke des laufenden Takts (Starter)
    w.austritt(1, JETZT - 11 * H)
    w.austritt(2, JETZT - 10 * H)
    w.austritt(3, JETZT - 2 * H)
    w.austritt(4, JETZT - 1 * H)
    b = takt(w, JETZT)
    faelle = [f for f in b["melden"] if f["grund"] == "gemeinsame-ursache"]
    assert len({f["gruppe"][0] for f in faelle}) == 2 and len(faelle) == 4
    assert len({f["meldung"][f["gruppe"][0]] for f in faelle}) == 2
    # zwei neue PRs zu einer schon gemeldeten Gruppe im selben Lauf -> eine Zeile
    w = neue_welt()
    w.austritt(1, JETZT - 60 * MIN)
    w.austritt(2, JETZT - 50 * MIN)
    speichern(takt(w, JETZT - 40 * MIN), JETZT - 40 * MIN)
    w.austritt(3, JETZT - 30 * MIN)
    w.austritt(4, JETZT - 20 * MIN)
    b = takt(w, JETZT)
    zeilen = {next(iter(f["meldung"].values())) for f in neu(b)}
    assert len(neu(b)) == 2 and len(zeilen) == 1
    assert zeilen.pop().startswith("Nachtrag +PR #3, #4 zur Gruppe " + TEST)


def test_e1_09b_gruppenzeile_kuerzung():
    """(9b) Kleine Gruppe: alle PR-Nummern in der Zeile (hoechstens 300 Zeichen); grosse Gruppe: nur dann gekuerzt."""
    w = beispiel1(Welt())
    zeile = next(iter(takt(w, JETZT)["melden"][0]["meldung"].values()))
    assert len(zeile) <= 300 and "…" not in zeile and "weitere" not in zeile
    w = neue_welt()
    lang = "tests/test_lang.py::test_" + "x" * 150
    for i in range(40):
        w.austritt(2000 + i, JETZT - (100 - i) * MIN, tests=(lang,))
    b = takt(w, JETZT)
    assert len(b["melden"]) == 40
    zeile = next(iter(b["melden"][0]["meldung"].values()))
    assert len(zeile) <= 300 and "weitere (Details in lage)" in zeile and "…" in zeile
    assert zeile.startswith("Gruppe aus 40 PRs zu ") and "#2000" in zeile
    assert b["melden"][0]["gruppe"][0].startswith(lang + "|")                # Kennung traegt den vollen Namen
    assert all(len(f["pr"]) == 40 for f in b["melden"])                       # Fall-Text/Feld nennt alle


def test_e1_09c_mehrere_tests_je_austritt():
    """(9c) A scheitert an X und Y, B an Y -> Gruppe Y mit A und B, A ohne Gruppe X; A in zwei Gruppen -> zwei Zeilen."""
    w = neue_welt()
    w.austritt(3001, JETZT - 40 * MIN, tests=(TEST_B, TEST_C))
    w.austritt(3002, JETZT - 30 * MIN, tests=(TEST_C,))
    b = takt(w, JETZT)
    assert {f["grund"] for f in b["melden"]} == {"gemeinsame-ursache"}
    a = next(f for f in b["melden"] if f["nr"] == 3001)
    assert a["tests"] == sorted([TEST_B, TEST_C]) and len(a["gruppe"]) == 1 and a["gruppe"][0].startswith(TEST_C)
    assert a["pr"] == [3001, 3002]
    w.austritt(3003, JETZT - 20 * MIN, tests=(TEST_B,))
    b = takt(w, JETZT)
    a = next(f for f in b["melden"] if f["nr"] == 3001)
    assert len(a["gruppe"]) == 2 and len(a["meldung"]) == 2                  # ein Fall in zwei Zeilen
    zweite = next(f for f in b["melden"] if f["nr"] == 3002)
    assert len(zweite["gruppe"]) == 1 and zweite["gruppe"][0] in a["gruppe"]      # 3002 steht nur in einer der zwei Gruppen
    assert {f["grund"] for f in b["melden"]} == {"gemeinsame-ursache"}


def test_e1_09d_gruppenzeile_vor_geraeumt():
    """(9d) Skript-Seite: viele Schliessungen und eine neue Gruppe im selben Takt -> `geraeumt`/`schliessen` mit allen,
    die Gruppenzeilen bleiben je hoechstens 300 Zeichen (die Reihenfolge im ERGEBNIS-Block prueft der Starter-Test)."""
    t0 = datetime.datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    w = neue_welt()   # Testfehler berichtigt: neue_welt() legt eine leere Ablage an, die alten Faelle gehoeren dorthin
    alt = [{"kennung": "austritt:%d:%d" % (6000 + i, i), "nr": 6000 + i, "grund": "einzel", "detail": "x",
            "pr": [6000 + i], "tests": [], "runner": [], "gruppe": [], "meldung": {},
            "austritt_utc": stamp(t0 - 10 * H), "beendet": "a bis b"} for i in range(25)]
    wa.lauf_schreiben(ws.ROUTINE, "bericht", "b", alt, True, gestartet=t0 - H, beendet=t0 - H)
    w.wachen = [t0 - 30 * MIN]
    w.austritt(1, t0 - 20 * MIN)
    w.austritt(2, t0 - 10 * MIN)
    b = takt(w, t0)
    assert len(b["geraeumt"]) == 25 and len(b["schliessen"]) == 25 and "Chef-Wache" not in json.dumps(b["warnungen"])
    assert {g["nr"] for g in b["geraeumt"]} == {6000 + i for i in range(25)}
    gruppenfaelle = [f for f in b["melden"] if f["gruppe"]]
    assert len(gruppenfaelle) == 2 and all(len(z) <= 300 for f in gruppenfaelle for z in f["meldung"].values())
    assert not any(f["kennung"] in b["schliessen"] for f in b["melden"])


def test_e1_09e_tests_aus_mehreren_laeufen():
    """(9e) Zwei fehlgeschlagene Checks aus zwei Laeufen -> Tests beider Laeufe, Gruppe ueber den zweiten Test;
    zwei Checks desselben Laufs fragen ihn nur einmal ab."""
    w = neue_welt()
    w.austritt(3001, JETZT - 40 * MIN, tests=(TEST_C, TEST_B))
    checks = w.events[-1]["metadata"]["unsuccessful_checks"]
    erster = next(iter(w.laeufe))
    w.laeufe[999001] = [{"id": 999002, "name": "ks-zweit", "conclusion": "failure", "runner_name": "ks-pc-3",
                         "html_url": "%s/actions/runs/999001/job/999002" % ws.REPO_URL}]
    w.logs[999002] = "".join("FAILED %s - AssertionError: x\n" % t for t in (TEST, TEST_B))
    checks.append({"name": "ks-zweit", "details_url": "%s/actions/runs/999001/job/999002" % ws.REPO_URL})
    checks.append({"name": "ks-dritt", "details_url": "%s/actions/runs/%d/job/1" % (ws.REPO_URL, erster)})
    w.austritt(3002, JETZT - 30 * MIN, tests=(TEST,))
    b = takt(w, JETZT)
    a = next(f for f in b["melden"] if f["nr"] == 3001)
    assert a["tests"] == sorted([TEST, TEST_B, TEST_C])                       # vereinigt, sortiert, ohne Doppelte
    assert a["grund"] == "gemeinsame-ursache" and a["pr"] == [3001, 3002]
    assert len(a["gruppe"]) == 1 and a["gruppe"][0].startswith(TEST + "|")
    assert "ks-pc-3" in a["runner"] and any("999001" in u for u in a["links"])
    assert len([p for p in w.gh_log if p.startswith("actions/runs/%d/jobs" % erster)]) == 1
    assert len(w.gh_log) == len(set(w.gh_log))                                # kein Log und kein Lauf doppelt


def test_e1_09f_verbundene_zeile_hoechstens_300():
    """(9f) Nachtrag und erneute Austritte derselben Gruppe stehen in einer Zeile; die Grenze gilt fuer die fertige
    Zeile, nicht je Teil."""
    lang = "tests/test_lang.py::test_" + "x" * 150
    for neue, erneute in ((1, 1), (40, 2), (40, 40)):
        w = neue_welt()
        alte = [1000 + i for i in range(max(erneute, 2))]
        for i, pr in enumerate(alte):
            w.austritt(pr, JETZT - (200 - i) * MIN, tests=(lang,))
        speichern(takt(w, JETZT - 100 * MIN), JETZT - 100 * MIN)
        for i in range(neue):
            w.austritt(2000 + i, JETZT - (90 - i) * MIN, tests=(lang,))
        for i, pr in enumerate(alte[:erneute]):
            w.austritt(pr, JETZT - (45 - i) * MIN, tests=(lang,))
        zeilen = {z for f in neu(takt(w, JETZT)) for z in f["meldung"].values()}
        assert len(zeilen) == 1
        zeile = zeilen.pop()
        assert len(zeile) <= 300, (neue, erneute, len(zeile))
        assert zeile.startswith("Nachtrag +PR #2000") and "erneut" in zeile and "#1000" in zeile
        assert ("weitere (Details in lage)" in zeile) == (neue > 1)


def test_e1_09g_rechner_je_test():
    """(9g) Ein Austritt scheitert an X auf Rechner A und an Y auf Rechner B; die Gruppe X nennt nur A, auch wenn
    ihr Mitglied aus der Ablage kommt."""
    w = neue_welt()
    w.austritt(3001, JETZT - 60 * MIN, tests=(TEST_B,), rechner="ks-a")
    lauf = next(iter(w.laeufe))
    w.laeufe[lauf].append({"id": 999002, "name": "ks-tests-teil 3", "conclusion": "failure", "runner_name": "ks-b"})
    w.logs[999002] = "FAILED %s - AssertionError: x\n" % TEST_C
    w.austritt(3002, JETZT - 50 * MIN, tests=(TEST_B,), rechner="ks-a")
    b = takt(w, JETZT - 40 * MIN)
    for f in b["melden"]:
        (zeile,) = f["meldung"].values()
        assert "alle auf Rechner ks-a" in zeile and "ks-b" not in zeile
    assert "ks-b" not in next(f for f in b["melden"] if f["nr"] == 3002)["detail"]
    assert "#3001 (ks-a)" in next(f for f in b["melden"] if f["nr"] == 3001)["detail"]
    speichern(b, JETZT - 40 * MIN)
    w.austritt(3003, JETZT - 30 * MIN, tests=(TEST_B,), rechner="ks-a")
    dritter = next(f for f in takt(w, JETZT)["melden"] if f["nr"] == 3003)
    assert "#3001 (ks-a)" in dritter["detail"] and "ks-b" not in dritter["detail"]


def test_e1_09h_herkunft_je_test():
    """(9h) Ein Austritt in zwei Gruppen verschiedener Tests: Falltext und jede Gruppenzeile nennen die Herkunft des
    jeweiligen Tests."""
    w = neue_welt()
    w.commits["tests/test_zweiter.py"] = [("aaa1111", "Ticket #101: zweiter")]
    w.commits["tests/test_dritter.py"] = [("bbb2222", "Ticket #202: dritter")]
    w.austritt(3001, JETZT - 40 * MIN, tests=(TEST_B, TEST_C))
    w.austritt(3002, JETZT - 30 * MIN, tests=(TEST_B,))
    w.austritt(3003, JETZT - 20 * MIN, tests=(TEST_C,))
    b = takt(w, JETZT)
    a = next(f for f in b["melden"] if f["nr"] == 3001)
    assert "Ticket #101" in a["detail"] and "Ticket #202" in a["detail"]
    zeilen = {k.split("|")[0]: z for k, z in a["meldung"].items()}
    assert "#101" in zeilen[TEST_B] and "#202" not in zeilen[TEST_B]
    assert "#202" in zeilen[TEST_C] and "#101" not in zeilen[TEST_C]
    gruppen = {t: next(s for s in a["detail"].split(" | ") if "zu %s (" % t in s) for t in (TEST_B, TEST_C)}
    assert "Ticket #101" in gruppen[TEST_B] and "Ticket #202" in gruppen[TEST_C]


def test_e1_10_fehlerlauf_schliesst_nicht(capsys):
    """(10) Skript-Seite: ein Lesefehler ist Exit 1 ohne Teilbericht und ohne Schliessen; Pruefzeitlauf und --fenster
    schliessen nichts; Beispiel 8 (Lesefehler gh/Mergify)."""
    t0 = JETZT
    w = neue_welt()   # Testfehler berichtigt: neue_welt() legt eine leere Ablage an, die alten Faelle gehoeren dorthin
    alt = [{"kennung": "austritt:1:1", "nr": 1, "grund": "einzel", "detail": "x", "pr": [1], "tests": [],
            "runner": [], "gruppe": [], "meldung": {}, "austritt_utc": stamp(t0 - 10 * H), "beendet": "a bis b"}]
    wa.lauf_schreiben(ws.ROUTINE, "bericht", "b", alt, True, gestartet=t0 - H, beendet=t0 - H)
    w.wachen = [t0 - 10 * MIN]
    # Pruefzeitlauf und --fenster: schliessen leer, aber `waere_geraeumt` nennt den Kandidaten
    p = takt(w, t0, nur_pruefen=True)
    assert p["schliessen"] == [] and p["geraeumt"] == [] and len(p["waere_geraeumt"]) == 1
    f = takt(w, t0, nur_pruefen=True, ab=t0 - 2 * H, bis=t0)
    assert f["schliessen"] == [] and "marke_bis" not in f
    assert takt(w, t0)["schliessen"] == ["austritt:1:1"]
    # Beispiel 8: gh antwortet nicht -> Exit 1, kein Teilbericht, kein Kommentar
    w.austritt(7, t0 - 20 * MIN)
    w.gh_fehler["pulls/7"] = (None, "`gh api` ohne Antwort nach 60 s")
    code = ws.main(["--json"], transport=w.transport, gh=w.gh, git=w.git, wache=w.wache, jetzt=t0,
                   umgebung={"MERGIFY_KEY": KEY})
    aus = capsys.readouterr()
    assert code == 1 and aus.out == "" and "gh-fehler" in aus.err and KEY not in aus.err
    # Mergify antwortet nicht (Zeitgrenze) -> mergify-fehler
    def kaputt(url, kopf, zeit):
        raise TimeoutError("timed out")
    code = ws.main(["--json"], transport=kaputt, gh=w.gh, git=w.git, wache=w.wache, jetzt=t0,
                   umgebung={"MERGIFY_KEY": KEY})
    aus = capsys.readouterr()
    assert code == 1 and aus.out == "" and "mergify-fehler" in aus.err
    # unlesbare Antwort
    w.antworten["merge-queue/status"] = (200, "<html>nicht json</html>")
    code = ws.main(["--json"], transport=w.transport, gh=w.gh, git=w.git, wache=w.wache, jetzt=t0,
                   umgebung={"MERGIFY_KEY": KEY})
    aus = capsys.readouterr()
    assert code == 1 and aus.out == "" and "mergify-fehler" in aus.err
    # ein Fehlerlauf aendert die Ablage nicht (das Skript schreibt nie)
    assert abgelegt()["austritt:1:1"][1] is True


def test_e1_11_konflikt_kriterium():
    """(11) Konflikt-Kriterium und Fallart je Austrittscode; Beispiel 12."""
    w = neue_welt()
    faelle = [(1, "CONFLICT_WITH_BASE_BRANCH", ""), (2, "CONFLICT_WITH_PULL_AHEAD", ""),
              (3, "PR_DEQUEUED", "has been dequeued. Queue conditions are not satisfied: `-conflict`"),
              (4, "PR_DEQUEUED", "has been dequeued manually"), (5, "PR_MANUALLY_DEQUEUED", ""),
              (6, "PULL_REQUEST_UPDATED", ""), (7, "CHECKS_TIMEOUT", ""), (8, "CHECKS_INTERRUPTED", "")]
    for i, (pr, code, grund) in enumerate(faelle):
        w.pr(pr, ref="ticket/%d-zweig" % (3100 + pr))
        w.austritt(pr, JETZT - (60 - i) * MIN, code=code, reason=grund)
    w.austritt(9, JETZT - 5 * MIN)                                           # CHECKS_FAILED: Test-Analyse
    b = takt(w, JETZT)
    art = {f["nr"]: f for f in b["melden"]}
    assert [art[n]["grund"] for n in (1, 2, 3)] == ["konflikt"] * 3
    assert all("rebase" in art[n]["detail"] for n in (1, 2, 3))
    for n, code in ((4, "PR_DEQUEUED"), (5, "PR_MANUALLY_DEQUEUED"), (6, "PULL_REQUEST_UPDATED"),
                    (7, "CHECKS_TIMEOUT"), (8, "CHECKS_INTERRUPTED")):
        assert art[n]["grund"] == "einzel" and "Austritt aus anderem Grund (%s)" % code in art[n]["detail"]
        assert art[n]["gruppe"] == [] and art[n]["tests"] == []
    assert art[9]["tests"] == [TEST]
    assert art[1]["ticket"] == 3101 and "Ticket #3101" in art[1]["detail"]    # Beispiel 12: Zweig-Ticket als Angabe
    assert "jobs" in "".join(w.gh_log) and not any("jobs" in p for p in w.gh_log if p.startswith("pulls"))
    # Konflikte und andere Gruende nie gruppiert, auch bei gleichem Test/PR-Mehrfach
    w.austritt(1, JETZT - 3 * MIN, code="CONFLICT_WITH_BASE_BRANCH")
    assert next(f for f in takt(w, JETZT)["melden"] if f["nr"] == 1 and f["grund"] != "x")["gruppe"] == []
    # Beispiel 12: schliesst, wenn der PR gemergt ist (Stufe 1 beendet)
    speichern(b, JETZT)
    w.pr(1, state="closed", merged=True)
    b2 = takt(w, JETZT + 30 * MIN)
    assert next(f for f in b2["melden"] if f["nr"] == 1 and f["kennung"].endswith(art[1]["kennung"][-4:]))["beendet"]


def test_e1_12_stau_s2():
    """(12) Stau S1 (Menge) und S2 (Zeit); Beispiele 3, 4, 5, 6, 7 (Stau), 10; Belege und Rueckfaelle."""
    # Beispiel 3: sechs -> ein Fall; genau fuenf -> keiner; Menge, nicht Summe
    w = neue_welt()
    w.warten(*[(100 + i, JETZT - 20 * MIN) for i in range(6)])
    w.merge(1, JETZT - 5 * MIN)
    b = takt(w, JETZT)
    (s1,) = [f for f in b["melden"] if f["grund"] == "stau"]
    assert s1["stau_art"] == "S1" and s1["pr"] == [100 + i for i in range(6)] and s1["nr"] == 0
    assert s1["kennung"] == "stau:S1:" + s1["beginn_utc"] and "Stau: mehr als 5 in der Schlange" in s1["detail"]
    w = neue_welt()
    w.warten(*[(100 + i, JETZT - 20 * MIN) for i in range(5)])
    w.merge(1, JETZT - 5 * MIN)
    assert [f for f in takt(w, JETZT)["melden"] if f["grund"] == "stau"] == []
    w = neue_welt()
    w.warten((1, JETZT - 20 * MIN), (2, JETZT - 20 * MIN), (3, JETZT - 20 * MIN), (4, JETZT - 20 * MIN))
    w.status["forming_batches"] = [{"pull_requests": [3, 4]}]
    w.status["batches"] = [{"queue_pull_request_number": 9999, "pull_requests": [{"number": 3}]}]   # Entwurfs-PR 9999
    assert takt(w, JETZT)["zaehlung"]["laenge"] == 4
    # Beispiel 4: 70 Minuten Schlange, letzter Merge vor 75 Minuten -> S2 mit Beginn = die spaetere Zeit; 59 -> keiner
    w = neue_welt()
    w.merge(4999, JETZT - 75 * MIN)
    w.enter(5001, JETZT - 70 * MIN)
    w.warten((5001, JETZT - 70 * MIN))
    b = takt(w, JETZT)
    (s2,) = [f for f in b["melden"] if f["grund"] == "stau"]
    assert s2["stau_art"] == "S2" and s2["beginn_utc"] == ws.zt(JETZT - 70 * MIN)
    assert s2["kennung"] == "stau:S2:" + ws.zt(JETZT - 70 * MIN) and "mehr als 60 Minuten" in s2["detail"]
    speichern(b, JETZT)
    # Beispiel 7: derselbe Stau im naechsten Takt -> keine zweite Meldung, derselbe Schluessel bleibt
    b2 = takt(w, JETZT + 30 * MIN)
    assert neu(b2) == [] and [f["kennung"] for f in b2["melden"]] == [s2["kennung"]]
    w = neue_welt()
    w.merge(4999, JETZT - 75 * MIN)
    w.enter(5001, JETZT - 59 * MIN)
    w.warten((5001, JETZT - 59 * MIN))
    assert takt(w, JETZT)["melden"] == []
    # Beispiel 4, zweiter Teil: aeltester Wartender tritt kurz vor dem Takt aus, Schlange nie leer -> Stau trotzdem
    w = neue_welt()
    w.merge(4999, JETZT - 120 * MIN)
    w.enter(6001, JETZT - 70 * MIN)
    w.enter(6002, JETZT - 20 * MIN)
    w.austritt(6001, JETZT - 1 * MIN, tests=("tests/test_x.py::test_x",))
    w.warten((6002, JETZT - 20 * MIN))
    b = takt(w, JETZT)
    s = [f for f in b["melden"] if f["grund"] == "stau"]
    assert len(s) == 1 and s[0]["beginn_utc"] == ws.zt(JETZT - 70 * MIN)
    # Beispiel 5: ruhige Nacht -> keine Meldung, 0 Faelle, Ereignisse von Enter/Leave werden nicht abgefragt
    w = neue_welt()
    w.merge(4999, JETZT - 8 * H)
    b = takt(w, JETZT)
    assert b["melden"] == [] and b["zaehlung"]["laenge"] == 0 and w.logs_anfragen(ws.ENTER) == []
    # Beispiel 6: erste Einreihung nach ruhiger Nacht -> kein Stau (S2 zaehlt ab der Einreihzeit)
    w = neue_welt()
    w.merge(4999, JETZT - 8 * H)
    w.enter(5001, JETZT - 5 * MIN)
    w.warten((5001, JETZT - 5 * MIN))
    assert takt(w, JETZT)["melden"] == []
    w = neue_welt()
    w.merge(4999, JETZT - 8 * H)
    w.enter(5001, JETZT - 70 * MIN)
    w.warten((5001, JETZT - 70 * MIN))
    assert [f["stau_art"] for f in takt(w, JETZT)["melden"]] == ["S2"]
    # Beispiel 10: ein Merge ist kein Rausflug, zaehlt aber als letzter Merge; ein Direktpush aendert nichts
    w = neue_welt()
    w.merge(4999, JETZT - 50 * MIN)
    w.enter(5001, JETZT - 70 * MIN)
    w.warten((5001, JETZT - 70 * MIN))
    b = takt(w, JETZT)
    assert b["melden"] == [] and b["zaehlung"]["austritte_im_fenster"] == 0
    # (12) Rueckfaelle fuer die Einreihzeit: waiting.queued_at, batch.started_at, Deckel, kein Beleg
    w = neue_welt()
    w.warten((5001, JETZT - 90 * MIN))
    assert [f["beginn_utc"] for f in takt(w, JETZT)["melden"]] == [ws.zt(JETZT - 90 * MIN)]
    w = neue_welt()
    w.status["batches"] = [{"started_at": stamp(JETZT - 80 * MIN), "pull_requests": [5001]}]
    assert [f["beginn_utc"] for f in takt(w, JETZT)["melden"]] == [ws.zt(JETZT - 80 * MIN)]
    w = neue_welt()
    w.warten((5001, JETZT - 7 * H))
    assert [f["beginn_utc"] for f in takt(w, JETZT)["melden"]] == [ws.zt(JETZT)]           # Deckel: erkennender Takt
    w = neue_welt()
    w.status["batches"] = [{"pull_requests": [5001]}]
    b = takt(w, JETZT)
    assert b["melden"] == [] and any("unbekannt" in x["text"] and x["hinweis"] for x in b["warnungen"])


def test_e1_13_user_agent(capsys):
    """(13) HTTP: eigener User-Agent, 403 von Cloudflare -> mergify-fehler, 403 APPLICATION_KEY_REFUSED ->
    schluessel-abgelehnt, mehrere event_type-Parameter; Beispiele 20, 21, 22 (Schluessel bleibt geheim)."""
    w = beispiel1(Welt())
    takt(w, JETZT)
    kopf = w.aufrufe[0][1]
    assert kopf["User-Agent"].startswith("ks-worker-schlange") and "urllib" not in kopf["User-Agent"].lower()
    assert kopf["Authorization"] == "Bearer " + KEY
    abfragen = w.logs_anfragen(ws.LEAVE)
    # Testfehler berichtigt: bei nicht-leerer Schlange liest der Takt zusaetzlich `enter`+`leave` gemeinsam
    assert abfragen and any(q["event_type"] == [ws.LEAVE] for _, q in abfragen)
    w.aufrufe.clear()
    w.antworten["merge-queue/status"] = (200, json.dumps({"batches": [], "waiting_pull_requests": []}))
    w.events.append({"id": 1, "type": ws.ENTER, "pull_request": 1, "received_at": stamp(JETZT - H),
                     "metadata": {"queued_at": stamp(JETZT - H)}})
    w.status["waiting_pull_requests"] = [{"number": 1, "queued_at": stamp(JETZT - H)}]
    w.antworten["merge-queue/status"] = (200, json.dumps(w.status))
    takt(w, JETZT)
    zwei = [q["event_type"] for _, q in w.logs_anfragen(ws.ENTER)]
    assert [ws.ENTER, ws.LEAVE] in zwei                                        # wiederholt, nicht kommagetrennt

    def lauf(antwort, env=None):
        w2 = Welt()
        w2.antworten["merge-queue/status"] = antwort
        env = {"MERGIFY_KEY": KEY} if env is None else env
        code = ws.main(["--json"], transport=w2.transport, gh=w2.gh, git=w2.git, wache=w2.wache, jetzt=JETZT,
                       umgebung=env)
        aus = capsys.readouterr()
        assert KEY not in aus.out + aus.err                                    # Beispiel 22
        return code, aus.out, aus.err

    code, out, err = lauf((403, json.dumps({"error_code": 1010, "title": "Access denied"})))
    assert code == 1 and out == "" and "mergify-fehler" in err and "403" in err and "1010" in err
    assert "schluessel-abgelehnt" not in err
    code, out, err = lauf((200, json.dumps({"enqueued": []})))                 # Status ohne die erwarteten Listen
    assert code == 1 and out == "" and "mergify-fehler" in err and "batches" in err
    code, out, err = lauf((403, json.dumps({"detail": {"error_code": "APPLICATION_KEY_REFUSED"}})))
    assert code == 1 and "schluessel-abgelehnt" in err and "403" in err and "APPLICATION_KEY_REFUSED" in err
    code, out, err = lauf((401, json.dumps({"error_code": "APPLICATION_KEY_EXPIRED"})))
    assert code == 1 and "schluessel-abgelehnt" in err and "401" in err and "APPLICATION_KEY_EXPIRED" in err
    # Beispiel 21: keine Wiederholung
    w3 = Welt()
    w3.antworten["merge-queue/status"] = (401, "APPLICATION_KEY_EXPIRED")
    ws.main(["--json"], transport=w3.transport, gh=w3.gh, git=w3.git, wache=w3.wache, jetzt=JETZT,
            umgebung={"MERGIFY_KEY": KEY})
    capsys.readouterr()
    assert len(w3.aufrufe) == 1 and w3.gh_log == []
    # Beispiel 20: Schluessel fehlt -> Exit 1, kein Aufruf
    w4 = Welt()
    code = ws.main(["--json"], transport=w4.transport, gh=w4.gh, git=w4.git, wache=w4.wache, jetzt=JETZT, umgebung={})
    aus = capsys.readouterr()
    assert code == 1 and aus.out == "" and "schluessel-fehlt" in aus.err and w4.aufrufe == [] and w4.gh_log == []
    # Beispiel 22: Schluessel in keiner Ausgabe, keinem Block, keiner Ablage-Zeile, keinem Fall-Text
    w5 = beispiel1(Welt())
    code = ws.main(["--json"], transport=w5.transport, gh=w5.gh, git=w5.git, wache=w5.wache, jetzt=JETZT,
                   umgebung={"MERGIFY_KEY": KEY})
    aus = capsys.readouterr()
    assert code == 0 and KEY not in aus.out + aus.err
    bericht = json.loads(aus.out)
    speichern(bericht, JETZT)
    assert KEY not in json.dumps(abgelegt()) and KEY not in json.dumps([f["detail"] for f in bericht["melden"]])
    assert KEY not in json.dumps(bericht) and len(bericht["melden"]) == 3
    # ein Transportfehler, dessen Text den Schluessel enthielte, wird geschwaerzt
    def leck(url, kopf, zeit):
        raise OSError("Verbindung mit %s abgelehnt" % kopf["Authorization"])
    code = ws.main(["--json"], transport=leck, gh=w5.gh, git=w5.git, wache=w5.wache, jetzt=JETZT,
                   umgebung={"MERGIFY_KEY": KEY})
    aus = capsys.readouterr()
    assert code == 1 and KEY not in aus.out + aus.err and "mergify-fehler" in aus.err
    # Pflichtfelder jedes Falls vorhanden
    pflicht = {"kennung", "nr", "grund", "detail", "ticket", "pr", "tests", "runner", "lauf_url", "links",
               "austritt_utc", "meldung", "gruppe", "gemessen_utc"}
    assert all(pflicht <= set(f) for f in bericht["melden"])
    assert {"melden", "geraeumt", "uebersprungen", "warnungen", "zaehlung", "schliessen", "marke_bis"} <= set(bericht)


def test_e1_14_s2_stau_ende_nach_ablagefehler():
    """(14) Ende erkannt, Ablage scheitert, neuer Stau beginnt -> naechster Takt beendet den alten Fall und meldet den
    neuen; S1 aus abgelegten Takten; Beispiel 35 (alle ausgereiht ohne Merge)."""
    t0 = datetime.datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    w = neue_welt()
    w.enter(5001, t0 - 90 * MIN)
    w.warten((5001, t0 - 90 * MIN))
    a = takt(w, t0)
    (alt,) = [f for f in a["melden"] if f["grund"] == "stau"]
    assert alt["beginn_utc"] == ws.zt(t0 - 90 * MIN)
    speichern(a, t0)
    # 5001 wird um 12:10 gemergt, 5002 reiht um 12:15 ein: Ende erkannt (Takt 12:30), Ablage scheitert
    w.merge(5001, t0 + 10 * MIN)
    w.enter(5002, t0 + 15 * MIN)
    w.warten((5002, t0 + 15 * MIN))
    b = takt(w, t0 + 30 * MIN)
    alt_ende = next(f for f in b["melden"] if f["kennung"] == alt["kennung"])
    assert alt_ende["beendet"] and ("beendet zwischen %s und %s" % (ws.zt(t0), ws.zt(t0 + 10 * MIN))) in alt_ende["detail"]
    # naechster erfolgreicher Takt: alter Fall beendet, neuer Stau mit neuem Beginn und neuem Schluessel
    c = takt(w, t0 + 2 * H)
    ende = next(f for f in c["melden"] if f["kennung"] == alt["kennung"])
    assert ende["beendet"]
    (neuer,) = [f for f in neu(c) if f["grund"] == "stau"]
    assert neuer["kennung"] == "stau:S2:" + ws.zt(t0 + 15 * MIN) and neuer["kennung"] != alt["kennung"]
    speichern(c, t0 + 2 * H)
    assert abgelegt()[alt["kennung"]][1] is True                        # nur beendet, noch nicht geschlossen
    # nach der Chef-Wache schliesst der naechste Takt den alten Fall ueber `schliessen`
    w.wachen = [t0 + 2 * H + 10 * MIN]
    d = takt(w, t0 + 2 * H + 30 * MIN)
    assert d["schliessen"] == [alt["kennung"]] and alt["kennung"] not in {f["kennung"] for f in d["melden"]}
    assert neuer["kennung"] in {f["kennung"] for f in d["melden"]} and neu(d) == []
    # Beispiel 35: alle PRs ausgereiht ohne Merge -> Zusatz "beendet", erst nach der Wache geschlossen
    w = neue_welt()
    w.enter(5001, t0 - 90 * MIN)
    w.warten((5001, t0 - 90 * MIN))
    a = takt(w, t0)
    speichern(a, t0)
    w.austritt(5001, t0 + 20 * MIN, code="PR_MANUALLY_DEQUEUED")
    w.status["waiting_pull_requests"] = []
    b = takt(w, t0 + 30 * MIN)
    st = next(f for f in b["melden"] if f["grund"] == "stau")
    assert st["beendet"] and "beendet zwischen" in st["detail"] and b["schliessen"] == []
    # S1: sechs -> Takt misst fuenf (Ablage scheitert) -> naechster Takt misst wieder sechs -> ein offener Fall
    w = neue_welt()
    w.warten(*[(100 + i, t0 - 20 * MIN) for i in range(6)])
    w.merge(1, t0 - 5 * MIN)
    a = takt(w, t0)
    (s1,) = [f for f in a["melden"] if f["grund"] == "stau"]
    speichern(a, t0)
    w.warten(*[(100 + i, t0 - 20 * MIN) for i in range(5)])
    b = takt(w, t0 + 30 * MIN)                                           # Ende gemessen, nicht abgelegt
    assert next(f for f in b["melden"] if f["kennung"] == s1["kennung"])["beendet"]
    w.warten(*[(100 + i, t0 - 20 * MIN) for i in range(6)])
    w.merge(1, t0 + 50 * MIN)   # Testwelt-Berichtigung: sonst meldet der Takt 13:00 zu Recht zusaetzlich S2 (W2 Schritt 3)
    c = takt(w, t0 + 60 * MIN)
    assert [f["kennung"] for f in c["melden"] if f["grund"] == "stau"] == [s1["kennung"]]
    assert neu(c) == [] and not any(f.get("beendet") for f in c["melden"])
    # Pruefzeitlauf zwischen zwei echten Laeufen: der Ende-Text nennt gemessen_utc des letzten echten Laufs
    p = takt(w, t0 + 70 * MIN, nur_pruefen=True)
    speichern(p, t0 + 70 * MIN)
    speichern(c, t0 + 60 * MIN)
    w.warten(*[(100 + i, t0 - 20 * MIN) for i in range(4)])
    e = takt(w, t0 + 90 * MIN)
    fall = next(f for f in e["melden"] if f["kennung"] == s1["kennung"])
    assert "beendet zwischen %s und %s" % (ws.zt(t0 + 60 * MIN), ws.zt(t0 + 90 * MIN)) in fall["detail"]


def test_e1_14b_stau_beginn_vor_rueckblick():
    """(14b) Beispiel 34: Stau ueber den Rueckblick-Deckel meldet nicht noch einmal (Schluessel aus dem Beginn des
    offenen Falls); Ende wird ab dem Beginn des Falls nachgelesen; Strecke nicht abrufbar -> Ende ungewiss."""
    tag = datetime.datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    w = neue_welt()
    w.enter(5001, tag)
    w.warten((5001, tag))
    schluessel = []
    for uhr in (7 * H, 7 * H + 30 * MIN, 8 * H):
        b = takt(w, tag + uhr)
        staus = [f for f in b["melden"] if f["grund"] == "stau"]
        assert len(staus) == 1
        schluessel.append(staus[0]["kennung"])
        if uhr > 7 * H:
            assert neu(b) == []
        speichern(b, tag + uhr)
    assert len(set(schluessel)) == 1 and schluessel[0] == "stau:S2:" + ws.zt(tag + 7 * H)
    # Stau-Beginn aelter als der Rueckblick, Ende und Wiederbeginn davor -> Ende ab Beginn nachgelesen
    for ungewiss in (False, True):
        w = neue_welt()
        alt_beginn = tag + 30 * MIN
        wa.lauf_schreiben(ws.ROUTINE, "bericht", "b", [
            {"kennung": "stau:S2:%s" % ws.zt(alt_beginn), "nr": 0, "grund": "stau", "stau_art": "S2",
             "beginn_utc": ws.zt(alt_beginn), "detail": "Stau: x", "pr": [5001], "tests": [], "runner": [],
             "gruppe": [], "meldung": {}, "austritt_utc": None, "gemessen_utc": ws.zt(alt_beginn)}],
            True, gestartet=alt_beginn, beendet=alt_beginn)
        w.merge(5001, tag + 1 * H)                         # Ende lange vor dem Rueckblick (8:00 - 6h = 2:00)
        w.enter(5002, tag + 70 * MIN)
        w.warten((5002, tag + 70 * MIN))
        if ungewiss:
            w.fehler_vor = (tag + 2 * H, 410, "Gone")
        b = takt(w, tag + 8 * H)
        alt_fall = next(f for f in b["melden"] if f["kennung"] == "stau:S2:%s" % ws.zt(alt_beginn))
        assert alt_fall["beendet"] and ("Ende ungewiss" in alt_fall["detail"]) is ungewiss
        if not ungewiss:
            assert ws.zt(tag + 1 * H) in alt_fall["detail"]
        (neuer,) = [f for f in b["melden"] if f["grund"] == "stau" and f["kennung"] != alt_fall["kennung"]]
        assert neuer["kennung"] == "stau:S2:" + ws.zt(tag + 8 * H)
        if not ungewiss:
            assert json.loads(wa.faelle_lesen(ws.ROUTINE)[0]["text"])["kennung"] == alt_fall["kennung"]


def test_e1_15_neue_gruppe_nach_pause():
    """(15) Derselbe Test bildet nach mehr als 6 Stunden Pause eine neue Gruppe: erste Meldung ist 'Gruppe aus ...',
    kein Nachtrag der alten; die alte Gruppe endet."""
    t0 = datetime.datetime(2026, 12, 8, 0, 0, tzinfo=UTC)
    w = neue_welt()
    w.austritt(1, t0 + 5 * MIN)
    w.austritt(2, t0 + 65 * MIN)
    b = takt(w, t0 + 70 * MIN)
    speichern(b, t0 + 70 * MIN)
    alt_gruppe = b["melden"][0]["gruppe"]
    w.austritt(3, t0 + 8 * H)
    w.austritt(4, t0 + 8 * H + 10 * MIN)
    spaeter = t0 + 8 * H + 30 * MIN
    for uhr in (t0 + 3 * H, t0 + 6 * H):                    # Takte dazwischen halten die Marke aktuell
        speichern(takt(w, uhr), uhr)
    b = takt(w, spaeter)
    nur_neu = neu(b)
    assert {f["nr"] for f in nur_neu} == {3, 4}
    for f in nur_neu:
        assert f["gruppe"] != alt_gruppe and len(f["gruppe"]) == 1
        zeile = f["meldung"][f["gruppe"][0]]
        assert zeile.startswith("Gruppe aus zwei PRs") and "Nachtrag" not in zeile and "#3, #4" in zeile
    alte = [f for f in b["melden"] if f["nr"] in (1, 2)]
    assert len(alte) == 2 and all(f.get("beendet") for f in alte)          # alte Kette ruhig (mehr als 6 Stunden)


def test_e1_16_nachhol_lauf(tmp_path):
    """(16) Nachhol-Lauf (Marke aelter als das Normalfenster): Teilfenster, genau ein Fall
    `schlange-vollstaendigkeit-unbekannt`; Stau-Faelle der Luecke enden als 'Ende ungewiss'."""
    w = neue_welt()
    marke_zeit = JETZT - 100 * datetime.timedelta(days=1)
    wa.lauf_schreiben(ws.ROUTINE, "bericht", "b", [], False, gestartet=marke_zeit, beendet=marke_zeit,
                      marke_bis=ws.zt(marke_zeit))
    w.austritt(3358, JETZT - 99 * datetime.timedelta(days=1), tests=("tests/test_alt.py::test_a",))   # aelteres Teilfenster
    b = takt(w, JETZT)
    anfragen = w.logs_anfragen(ws.LEAVE)
    assert len(anfragen) == 2
    for _, q in anfragen:
        assert ws.dt(q["received_to"][0]) - ws.dt(q["received_from"][0]) <= datetime.timedelta(days=92)
    assert [f["nr"] for f in b["melden"] if f["grund"] == "einzel"] == [3358]          # im aelteren Teilfenster gefunden
    luecke = [f for f in b["melden"] if f["grund"] == "schlange-vollstaendigkeit-unbekannt"]
    fenster_ab = ws.zt(marke_zeit - 30 * MIN)
    assert len(luecke) == 1 and luecke[0]["kennung"] == "schlange-vollstaendigkeit:" + fenster_ab
    assert luecke[0]["nr"] == 0 and fenster_ab in luecke[0]["detail"] and luecke[0]["gruppe"] == []
    assert any(x["hinweis"] and "Nachholfenster" in x["text"] for x in b["warnungen"])
    # Aufbewahrungs-Fehler im aelteren Teilfenster -> derselbe Fall, kein Dauerfehler
    w2 = Welt()
    w2.fehler_vor = (JETZT - 50 * datetime.timedelta(days=1), 410, "Gone")
    b2 = takt(w2, JETZT)
    assert [f["grund"] for f in b2["melden"]] == ["schlange-vollstaendigkeit-unbekannt"]
    assert b2["melden"][0]["kennung"] == "schlange-vollstaendigkeit:" + fenster_ab
    # wiederholt mit spaeterem Ende -> derselbe Fall, keine Doppelmeldung nach der Ablage
    speichern(b2, JETZT)
    b3 = takt(w2, JETZT + 10 * MIN)
    assert neu(b3) == []
    # zweite Luecke -> zweiter Fall (andere Kennung)
    spaeter = JETZT + 200 * datetime.timedelta(days=1)
    b4 = takt(Welt(), spaeter)
    (zweite,) = [f for f in neu(b4) if f["grund"] == "schlange-vollstaendigkeit-unbekannt"]
    assert zweite["kennung"] != b2["melden"][0]["kennung"]
    # Normal-Lauf (Fensterbeginn hoechstens 6 Stunden 30 Minuten) -> kein Fall
    speichern(b4, spaeter)
    normal = takt(Welt(), spaeter + 30 * MIN)
    assert [f for f in normal["melden"] if f["grund"] == "schlange-vollstaendigkeit-unbekannt" and f in neu(normal)] == []
    assert normal["zaehlung"]["nachholfenster"] is False
    # Nachhol-Lauf mit offenem S2-Fall der Luecke, Antwort erfolgreich leer -> "Ende ungewiss", neuer Stau neuer Fall
    wa_ende = spaeter + 30 * MIN
    w5 = Welt()
    alt_beginn = wa_ende - 10 * H
    speichern({"melden": [{"kennung": "stau:S2:%s" % ws.zt(alt_beginn), "nr": 0, "grund": "stau", "stau_art": "S2",
                           "beginn_utc": ws.zt(alt_beginn), "detail": "Stau: x", "pr": [1], "tests": [], "runner": [],
                           "gruppe": [], "meldung": {}, "austritt_utc": None, "gemessen_utc": ws.zt(alt_beginn)}],
               "marke_bis": ws.zt(alt_beginn)}, alt_beginn)
    w5.enter(1, wa_ende + 20 * H - 20 * H - 90 * MIN)
    w5.warten((1, wa_ende - 90 * MIN))
    spaet = wa_ende + 20 * H                          # Marke ist nun 20 Stunden alt -> Nachhol-Lauf
    w5.enter(2, spaet - 90 * MIN)
    w5.warten((2, spaet - 90 * MIN))
    b5 = takt(w5, spaet)
    alt5 = next(f for f in b5["melden"] if f["kennung"] == "stau:S2:%s" % ws.zt(alt_beginn))
    assert alt5["beendet"] and "Ende ungewiss" in alt5["detail"]
    (neu5,) = [f for f in neu(b5) if f["grund"] == "stau"]
    assert neu5["beginn_utc"] == ws.zt(spaet) and neu5["kennung"] != alt5["kennung"]
    # S1 vor und nach langer Luecke mit denselben sechs PRs -> alter Fall "Ende ungewiss", neuer Fall, neuer Schluessel
    w6 = Welt()
    start6 = spaet + 30 * MIN
    w6.warten(*[(100 + i, start6 - 20 * MIN) for i in range(6)])
    w6.merge(1, start6 - 5 * MIN)
    a6 = takt(w6, start6)
    (s1,) = [f for f in a6["melden"] if f["grund"] == "stau" and f["stau_art"] == "S1"]
    speichern(a6, start6)
    spaet6 = start6 + 20 * H
    w6.warten(*[(100 + i, spaet6 - 20 * MIN) for i in range(6)])
    w6.merge(1, spaet6 - 5 * MIN)
    b6 = takt(w6, spaet6)
    alt6 = next(f for f in b6["melden"] if f["kennung"] == s1["kennung"])
    assert alt6["beendet"] and "Ende ungewiss" in alt6["detail"]
    (neu6,) = [f for f in neu(b6) if f["grund"] == "stau"]
    assert neu6["kennung"] != s1["kennung"] and neu6["stau_art"] == "S1" and neu6["beginn_utc"] == ws.zt(spaet6)
