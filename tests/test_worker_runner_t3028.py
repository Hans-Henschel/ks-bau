"""#3028 Welle 1: Beispiele 23–31, 33, 36; echte Wegwerf-SQLite, Fakes nur an CLI-Grenzen.

Uhr explizit, kein Netz/Schlafen/Kindprozess; Laufzeit wird im Bau-Bericht gemessen.
Abhängigkeiten: runner -> Ablage/Starter/Tafel, Auftragskopf und echter Zeitplan.
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import worker_ablage as wa
import worker_runner as wr
import worker_start as ws
from _ort_hilfe import EIGEN_LABEL  # noqa: E402

JETZT = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]


def stamp(minuten=0):
    return wa.utc_text(JETZT - timedelta(minutes=minuten))


def runner(nr=1, name="herz", status="online", busy=False, labels=(EIGEN_LABEL, "ks-herzschlag")):
    return {"id": nr, "name": name, "status": status, "busy": busy,
            "labels": [{"name": label} for label in labels]}


def lauf(nr=1, minuten=11, status="queued", **kw):
    return dict({"id": nr, "status": status, "created_at": stamp(minuten), "updated_at": stamp(minuten),
                 "run_started_at": stamp(minuten), "run_attempt": 1, "html_url": "https://runs/%d" % nr,
                 "head_branch": "main", "pull_requests": []}, **kw)


class Github:
    def __init__(self, *, runners=None, herz=(), queue=(), jobs=(), org=()):
        self.runners = [runner()] if runners is None else runners
        self.herz, self.queue, self.jobs, self.org = list(herz), list(queue), list(jobs), list(org)
        self.aufrufe = []

    def __call__(self, *argv):
        self.aufrufe.append(argv)
        assert argv[0] == "api" and argv[2:] == ("--method", "GET")
        assert "status=" not in argv[1]  # Beispiel 24/31: serverseitiger Filter wäre fälschlich leer.
        url = urlsplit(argv[1])
        page = int(parse_qs(url.query)["page"][0])
        assert parse_qs(url.query)["per_page"] == ["100"]
        if "orgs/" in url.path:
            feld, alle = "runners", self.org
        elif url.path.endswith("/runners"):
            feld, alle = "runners", self.runners
        elif "ks-herzschlag.yml" in url.path:
            feld, alle = "workflow_runs", self.herz
        elif "ks-tests-pc.yml" in url.path:
            feld, alle = "workflow_runs", self.queue
        else:
            assert url.path.endswith("/jobs")
            feld, alle = "jobs", self.jobs
        return json.dumps({"total_count": len(alle), feld: alle[(page - 1) * 100:page * 100]})


@pytest.fixture(autouse=True)
def ablage(tmp_path, monkeypatch):
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / name)


def speichern(daten, jetzt=JETZT):
    wa.lauf_schreiben("runner", "bericht", "Bericht", daten["melden"], bool(daten["melden"]),
                     gestartet=jetzt, beendet=jetzt)


def orca_mit(status="completed", *, start=None):
    def orca(argv):
        if argv == ["automations", "list", "--json"]:
            return 0, json.dumps({"ok": True, "result": {"automations": [
                {"id": "wache-id", "name": "KS-Worker-chef-wache"}]}}), ""
        assert argv == ["automations", "runs", "--id", "wache-id", "--limit", "10", "--json"]
        return 0, json.dumps({"ok": True, "result": {"runs": [{"status": status,
            "startedAt": (start or JETZT + timedelta(minutes=20)).timestamp() * 1000}]}}), ""
    return orca


@pytest.mark.parametrize("runners,wort", [([runner(status="offline")], "offline"), ([], "nicht registriert")])
def test_23_offline_ohne_wartezeit(runners, wort):
    daten = wr.auswerten(gh=Github(runners=runners), jetzt=JETZT)
    assert len(daten["melden"]) == 1
    fall = daten["melden"][0]
    assert fall["grund"] == "herzschlag-runner-offline" and fall["nr"] == 0
    assert wort in fall["text"] and "hängt nicht am Runner" in fall["text"]
    speichern(daten)
    assert json.loads(wa.faelle_lesen("runner")[0]["text"]) == fall


def test_24_stau_elf_minuten_busy_laufzeit_und_links():
    gh = Github(runners=[runner(busy=True)], herz=[lauf(2, 11), lauf(3, 17, "in_progress")])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    fall = daten["melden"][0]
    assert fall["grund"] == "herzschlag-stau"
    assert fall["wartende"] == 1 and fall["alter_s"] == 660
    assert fall["laufend"][0]["minuten"] == 17
    assert fall["lauf_links"] == ["https://runs/2"] and "True" in fall["text"]
    ws.pruefe_ergebnis(daten)


@pytest.mark.parametrize("minuten", [0, 9, 10])
def test_25_keine_meldung_bis_einschliesslich_zehn(minuten):
    assert wr.auswerten(gh=Github(herz=[lauf(minuten=minuten)]), jetzt=JETZT)["melden"] == []


def test_26_wiederholung_und_27_neue_episode():
    gh = Github(runners=[runner(status="offline")])
    erster = wr.auswerten(gh=gh, jetzt=JETZT)
    speichern(erster)
    zweiter = wr.auswerten(gh=gh, jetzt=JETZT + timedelta(minutes=10))
    bekannte = {wa.fall_schluessel(f) for f in erster["melden"]}
    assert ws.neue_faelle(zweiter["melden"], bekannte) == []
    assert wa.fall_schluessel(zweiter["melden"][0]) == wa.fall_schluessel(erster["melden"][0])
    speichern(zweiter)
    ende = wr.auswerten(gh=Github(), jetzt=JETZT + timedelta(minutes=20))
    assert ende["melden"][0]["beendet"] == wa.utc_text(JETZT + timedelta(minutes=20))
    speichern(ende)
    neu = wr.auswerten(gh=gh, orca=orca_mit("skipped_precheck"), jetzt=JETZT + timedelta(minutes=30))
    assert len(neu["melden"]) == 2  # Alte Episode bleibt beendet-offen, neuer Beginn eigener Schlüssel.
    assert len(ws.neue_faelle(neu["melden"], bekannte)) == 1


def test_kein_gemeldet_marker_vor_starter_ablage():
    gh = Github(runners=[])
    a = wr.auswerten(gh=gh, jetzt=JETZT)
    assert wa.faelle_lesen("runner") == []
    b = wr.auswerten(gh=gh, jetzt=JETZT + timedelta(minutes=10))
    assert wa.fall_schluessel(a["melden"][0]) == wa.fall_schluessel(b["melden"][0])
    assert b["melden"][0]["letzte_messung_utc"] == wa.utc_text(JETZT + timedelta(minutes=10))


def test_ereignis_zwischen_skript_und_starter_abgebrochen_auch_nach_ende_nachreichen():
    erster = wr.auswerten(gh=Github(runners=[]), jetzt=JETZT)  # Kein Starter-Upsert.
    naechster = wr.auswerten(gh=Github(), jetzt=JETZT + timedelta(minutes=10))
    assert len(naechster["melden"]) == 1
    assert wa.fall_schluessel(naechster["melden"][0]) == wa.fall_schluessel(erster["melden"][0])
    assert naechster["melden"][0]["beendet"] == wa.utc_text(JETZT + timedelta(minutes=10))
    speichern(naechster)
    wieder = wr.auswerten(gh=Github(), orca=orca_mit("skipped_precheck"),
                          jetzt=JETZT + timedelta(minutes=20))
    assert len(wieder["melden"]) == 1


@pytest.mark.parametrize("status", [403, 404, "kaputt"])
def test_29_runner_api_fehler_ohne_teilbericht(monkeypatch, capsys, status):
    def gh(*argv):
        if status == "kaputt":
            return "kein JSON"
        raise WorkerFehler("HTTP %s" % status)
    from worker_ablage import WorkerFehler
    monkeypatch.setattr(wr, "gh_standard", gh)
    # Default-Argument der Kernfunktion wird über echte main-Naht explizit weitergereicht.
    original = wr.auswerten
    monkeypatch.setattr(wr, "auswerten", lambda **kw: original(gh=gh, jetzt=JETZT, **kw))
    assert wr.main(["--json"]) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "runner-api-abgelehnt" in aus.err
    assert not Path(wa.ablage_zustand.pfad("worker.sqlite")).exists()


def schlangen_gh(*, minuten=12, frei=False, branch="mergify/merge-queue/hash", org_frei=False):
    queue = [lauf(17, 15, head_branch=branch, pull_requests=[{"number": 4711}])]
    jobs = [{"status": "queued", "created_at": stamp(minuten), "labels": [EIGEN_LABEL, "ks-gate"]}]
    gate = runner(2, "ks-pc-gate", busy=not frei, labels=(EIGEN_LABEL, "ks-gate"))
    org = [runner(3, "ks-pc-2", status="online" if org_frei else "offline",
                  labels=(EIGEN_LABEL, "ks-gate"))]
    return Github(runners=[runner(), gate], queue=queue, jobs=jobs, org=org)


def test_31_schlange_befund_mit_beiden_rechnern_und_pr():
    gh = schlangen_gh()
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    fall = daten["melden"][0]
    assert fall["grund"] == "schlange-wartet-auf-runner" and fall["nr"] == 4711
    assert fall["alter_s"] == 720 and fall["lauf_url"] == "https://runs/17"
    assert fall["rechner"] == [{"name": "ks-pc-gate", "status": "online", "busy": True},
                               {"name": "ks-pc-2", "status": "offline", "busy": False}]
    assert daten["zaehler"]["job_labels"] == [[EIGEN_LABEL, "ks-gate"]]
    assert daten["zaehler"]["github_aufrufe"] == 5


@pytest.mark.parametrize("optionen", [{"minuten": 9}, {"minuten": 10}, {"frei": True},
                                      {"org_frei": True}, {"branch": "ticket/eigen"}])
def test_31_keine_falschmeldung(optionen):
    assert wr.auswerten(gh=schlangen_gh(**optionen), jetzt=JETZT)["melden"] == []


def test_31_kein_passender_rechner():
    gh = schlangen_gh()
    gh.runners, gh.org = [runner()], []
    fall = wr.auswerten(gh=gh, jetzt=JETZT)["melden"][0]
    assert "kein Rechner mit diesen Labels" in fall["text"]


def test_org_recht_fehlt_keine_falsche_entwarnung():
    basis = schlangen_gh()
    def gh(*argv):
        if "orgs/" in argv[1]:
            raise wa.WorkerFehler("HTTP 403")
        return basis(*argv)
    with pytest.raises(wa.WorkerFehler, match="runner-api-abgelehnt"):
        wr.auswerten(gh=gh, jetzt=JETZT)
    assert wa.faelle_lesen("runner") == []


@pytest.mark.parametrize("status,geschlossen", [("completed", True), ("skipped_precheck", False), ("failed", False)])
def test_33_36_zweistufig_schliessen(status, geschlossen):
    start = wr.auswerten(gh=Github(runners=[]), jetzt=JETZT)
    speichern(start)
    ende_zeit = JETZT + timedelta(minutes=10)
    ende = wr.auswerten(gh=Github(), jetzt=ende_zeit)
    speichern(ende, ende_zeit)
    assert wa.faelle_lesen("runner")[0]["offen"] == 1
    assert ende["melden"][0]["beendet"] == wa.utc_text(ende_zeit)
    assert "beendet " in ende["melden"][0]["text"]
    result = wr.auswerten(gh=Github(), orca=orca_mit(status), jetzt=JETZT + timedelta(minutes=30))
    speichern(result, JETZT + timedelta(minutes=30))
    assert bool(wa.faelle_lesen("runner")[0]["offen"]) is not geschlossen
    assert bool(result["melden"]) is not geschlossen
    assert bool(wa.lage_lesen()["faelle"]) is not geschlossen


def beendet_vorbereiten():
    speichern(wr.auswerten(gh=Github(runners=[]), jetzt=JETZT))
    speichern(wr.auswerten(gh=Github(), jetzt=JETZT + timedelta(minutes=10)))


def test_alte_wache_schliesst_nicht():
    beendet_vorbereiten()
    result = wr.auswerten(gh=Github(), orca=orca_mit(start=JETZT), jetzt=JETZT + timedelta(minutes=30))
    assert len(result["melden"]) == 1 and wa.faelle_lesen("runner")[0]["offen"] == 1


def test_audit_b_wache_zwischen_messung_und_ablage_schliesst_nicht():
    speichern(wr.auswerten(gh=Github(runners=[]), jetzt=JETZT))
    letzte = JETZT + timedelta(minutes=5)
    speichern(wr.auswerten(gh=Github(runners=[]), jetzt=letzte), letzte)
    messzeit = JETZT + timedelta(minutes=10)
    ende = wr.auswerten(gh=Github(), jetzt=messzeit)
    assert "beendet zwischen %s und %s" % (wa.utc_text(letzte), wa.utc_text(messzeit)) in ende["melden"][0]["text"]
    ablagezeit = JETZT + timedelta(minutes=15)
    speichern(ende, ablagezeit)  # Starter hat den Text erst nach der Wache abgelegt.
    gespeichert = json.loads(wa.faelle_lesen("runner")[0]["text"])
    assert gespeichert["beendet_abgelegt_utc"] == wa.utc_text(ablagezeit)
    for wache in (JETZT + timedelta(minutes=12), ablagezeit):
        result = wr.auswerten(gh=Github(), orca=orca_mit(start=wache),
                              jetzt=JETZT + timedelta(minutes=20))
        assert len(result["melden"]) == 1
        assert wa.faelle_lesen("runner")[0]["offen"] == 1
        speichern(result, JETZT + timedelta(minutes=20))
        assert json.loads(wa.faelle_lesen("runner")[0]["text"])["beendet_abgelegt_utc"] == wa.utc_text(ablagezeit)
    result = wr.auswerten(gh=Github(), orca=orca_mit(start=JETZT + timedelta(minutes=16)),
                          jetzt=JETZT + timedelta(minutes=30))
    assert result["melden"] == []
    assert wa.faelle_lesen("runner")[0]["offen"] == 0


def test_orca_unlesbar_hinweis_kein_verlust():
    beendet_vorbereiten()
    result = wr.auswerten(gh=Github(), orca=lambda argv: (1, "", "nicht erreichbar"),
                          jetzt=JETZT + timedelta(minutes=30))
    assert result["warnungen"][0]["hinweis"] is True
    assert "Chef-Wache nicht lesbar" in result["warnungen"][0]["text"]
    assert len(result["melden"]) == 1 and wa.faelle_lesen("runner")[0]["offen"] == 1


@pytest.mark.parametrize("modus", ["trocken", "nur-pruefen"])
def test_trocken_keine_schreiboperation_auch_nicht_schliessen(monkeypatch, modus):
    beendet_vorbereiten()
    vorher = wa.faelle_lesen("runner")
    original = wr.auswerten
    monkeypatch.setattr(wr, "auswerten", lambda **kw: original(gh=Github(), orca=orca_mit(),
        jetzt=JETZT + timedelta(minutes=30), **kw))
    assert wr.main(["--" + modus]) == 0
    assert wa.faelle_lesen("runner") == vorher


def test_trocken_erzeugt_keine_ablage():
    daten = wr.auswerten(gh=Github(runners=[]), jetzt=JETZT, nur_pruefen=True)
    assert len(daten["melden"]) == 1
    assert not Path(wa.ablage_zustand.pfad("worker.sqlite")).exists()


def test_fehlerlauf_schliesst_und_beendet_nichts():
    beendet_vorbereiten()
    vorher = wa.faelle_lesen("runner"), wr.episoden_lesen()
    def gh(*argv):
        raise wa.WorkerFehler("HTTP 403")
    with pytest.raises(wa.WorkerFehler):
        wr.auswerten(gh=gh, orca=orca_mit(), jetzt=JETZT + timedelta(minutes=30))
    assert (wa.faelle_lesen("runner"), wr.episoden_lesen()) == vorher


def test_schliessfehler_laut_und_transaktion_zurueck(monkeypatch):
    beendet_vorbereiten()
    vorher = wr.episoden_lesen()
    def kaputt(*a, **kw):
        raise wa.WorkerFehler("Schließen fehlgeschlagen")
    monkeypatch.setattr(wa, "fall_erledigt", kaputt)
    with pytest.raises(wa.WorkerFehler, match="Schließen fehlgeschlagen"):
        wr.auswerten(gh=Github(), orca=orca_mit(), jetzt=JETZT + timedelta(minutes=30))
    assert wa.faelle_lesen("runner")[0]["offen"] == 1 and wr.episoden_lesen() == vorher


def test_geschlossener_schluessel_wird_nie_wieder_ausgegeben():
    gh = Github(runners=[])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    speichern(daten)
    wa.fall_erledigt("runner", daten["melden"][0])
    assert wr.auswerten(gh=gh, jetzt=JETZT + timedelta(minutes=10))["melden"] == []
    assert wa.faelle_lesen("runner")[0]["offen"] == 0


def test_paginierung_runner_und_jobs_alle_seiten():
    gh = schlangen_gh()
    gh.runners = [runner(nr=n, name=str(n), labels=("unpassend",)) for n in range(100)] + [runner(100)]
    gh.jobs = [{"status": "completed"} for _ in range(100)] + gh.jobs
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    assert len(daten["melden"]) == 1
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/runners"] == 2
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/runs/17/jobs"] == 2


def test_fenster_nur_created_trotz_jungem_updated_auf_seitenende():
    alt = [lauf(n, 2000, "completed") for n in range(99)]
    gh = Github(herz=[*alt, lauf(100, 2000, "completed", updated_at=stamp(5)),
                      lauf(101, 2001, run_attempt=2, run_started_at=stamp(11), updated_at=stamp(2))])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    assert daten["melden"] == []  # Alter Re-run auf Folgeseite: bekannte Grenze.
    assert daten["zaehler"]["reruns"] == 0
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/workflows/ks-herzschlag.yml/runs"] == 1


def test_audit_a_rerun_am_alten_seitenende_aendert_abbruch_nicht():
    gh = Github(herz=[*[lauf(n, 2000, "completed") for n in range(99)],
                      lauf(100, 2000, "completed", run_attempt=2, updated_at=stamp(2)),
                      lauf(101, 2001, run_attempt=2, run_started_at=stamp(11), updated_at=stamp(1))])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/workflows/ks-herzschlag.yml/runs"] == 1
    assert daten["zaehler"]["reruns"] == 1
    assert daten["melden"] == []


def test_wartealter_auch_beim_rerun_nach_created():
    r = lauf(minuten=2000, run_attempt=2, run_started_at=None, updated_at=stamp(11))
    assert wr.auswerten(gh=Github(herz=[r]), jetzt=JETZT)["melden"][0]["alter_s"] == 2000 * 60


def test_junges_created_altes_updated_bricht_nicht_ab():
    gh = Github(herz=[*[lauf(n, 5, "completed", updated_at=stamp(2000)) for n in range(100)],
                      lauf(101, 11)])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/workflows/ks-herzschlag.yml/runs"] == 2
    assert daten["melden"][0]["alter_s"] == 660


def test_20_seiten_unvollstaendig_kein_episodenende():
    speichern(wr.auswerten(gh=Github(runners=[]), jetzt=JETZT))
    vorher = wr.episoden_lesen()
    gh = Github(herz=[lauf(n, 1, "completed") for n in range(2001)])
    with pytest.raises(wa.WorkerFehler, match="runner-liste-unvollstaendig"):
        wr.auswerten(gh=gh, jetzt=JETZT)
    assert len(gh.aufrufe) == 21  # Runner plus exakt 20 Seiten; kein 21. Workflow-Aufruf.
    assert wr.episoden_lesen() == vorher


def test_sortierungsannahme_wird_geprueft():
    with pytest.raises(wa.WorkerFehler, match="nicht absteigend"):
        wr.auswerten(gh=Github(herz=[lauf(1, 20), lauf(2, 10)]), jetzt=JETZT)


def test_fenster_ende_erspart_aeltere_seiten():
    gh = Github(herz=[lauf(n, 1500 + n, "completed") for n in range(200)])
    daten = wr.auswerten(gh=gh, jetzt=JETZT)
    assert daten["zaehler"]["seiten"][wr.REPO + "actions/workflows/ks-herzschlag.yml/runs"] == 1


# ---------------------------------------------------------------- #3028 W3-E12: Mutations-Trend als externer Eintrag
#
# Fakes nur an den Grenzen: `gh` (Läufe-Liste, Filter werden geprüft) und `mutation_trend(lauf_id=…)`.
# Gefangene Fehler: Abfrage ab `seit` statt ab dem ältesten nicht endgültigen Termin; `total_count` 1000/1001 als
# vollständig gewertet; fehlende Zeile je Fall; `ok` der Vorwoche als jüngster Stand; Urteil trotz Lesefehler;
# wiederholter Artefakt-Abruf je Lauf-Id; Lesefehler beendet offene Mutations-Episoden.
MT_FLOW = "ks-mutation-trend.yml"
MT_EINTRAG = {"name": "mutation-trend", "workflow": MT_FLOW, "cron": "41 1 * * 0", "zone": "UTC",
              "toleranz_min": 720, "seit": "2026-12-06", "aktiv": True}
MT_JETZT = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)   # 10:19 nach Soll+Toleranz des 2026-12-06 (13:41Z am 06.12.)


@pytest.fixture(autouse=True)
def _ohne_echten_zeitplan(monkeypatch):
    # Die bestehenden Tests sollen nicht vom echten Zeitplan im Hauptordner abhängen.
    monkeypatch.setattr(wr, "externe_lesen", lambda jetzt: [])


def mlauf(nr, created, status="completed", conclusion="success"):
    return {"id": nr, "status": status, "conclusion": conclusion, "created_at": created, "updated_at": created,
            "event": "schedule", "html_url": "https://runs/%d" % nr}


class WorkerFehlerGh(wa.WorkerFehler):
    pass


class MtGithub(Github):
    """Wie Github, dazu die Läufe-Liste des Mutations-Workflows; prüft `event=schedule` und merkt `created`."""

    def __init__(self, laeufe=(), total=None, fehler=None, **kw):
        super().__init__(**kw)
        self.mt_laeufe, self.total, self.fehler, self.created = list(laeufe), total, fehler, []

    def __call__(self, *argv):
        if MT_FLOW not in argv[1]:
            return super().__call__(*argv)
        self.aufrufe.append(argv)
        if self.fehler:
            raise self.fehler
        q = parse_qs(urlsplit(argv[1]).query)
        assert q["event"] == ["schedule"] and q["created"][0].startswith(">=")
        self.created.append(q["created"][0][2:])
        sicht = [x for x in self.mt_laeufe if x["created_at"] >= q["created"][0][2:]]
        return json.dumps({"total_count": len(sicht) if self.total is None else self.total, "workflow_runs": sicht})


OK_ARTEFAKT = {"ziele": [{"ziel": "z1", "eintraege": [{"datum": "2026-12-06T04:00:00Z", "status": "ok"}]}]}
AUS_ARTEFAKT = {"ziele": [{"ziel": "z1", "eintraege": [{"datum": "2026-12-06T09:30:00Z", "status": "job_ausgefallen"}]}]}


class Artefakte:
    def __init__(self, ergebnis=None):
        self.ergebnis, self.aufrufe = ergebnis or {}, []

    def __call__(self, lauf_id):
        self.aufrufe.append(lauf_id)
        wert = self.ergebnis.get(lauf_id, OK_ARTEFAKT)
        if isinstance(wert, Exception):
            raise wert
        return wert


def mt_auswerten(gh, artefakt=None, jetzt=MT_JETZT, **kw):
    return wr.auswerten(gh=gh, jetzt=jetzt, externe=[MT_EINTRAG],
                        artefakt=artefakt or Artefakte(), **kw)


def mt_zeilen():
    return [(z["termin"], z["zustand"], z["lauf_id"], z["urteil"]) for z in wa.workflow_pruefung_lesen(MT_FLOW)]


def mt_zeile_setzen(termin, zustand, lauf_id, urteil, wann="2026-12-13T12:00:00+00:00"):
    with wa._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO runner_workflow_pruefung VALUES (?,?,?,?,?,?)",
                   (MT_FLOW, termin, zustand, lauf_id, urteil, wann))


def mt_gruende(daten):
    return sorted((f["nr"], f["grund"]) for f in daten["melden"] if f["grund"].startswith("mutation-trend-"))


def test_e12_abfrage_beginnt_beim_aeltesten_nicht_endgueltigen_termin():
    mt_zeile_setzen(20261206, "ok", 100, "ok")
    mt_zeile_setzen(20261213, "ok", 101, "ok")
    jetzt = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)   # 06.12.: Fenster zu, endgültig; 13.12.: Fenster bis 20.12. offen
    gh = MtGithub([mlauf(101, "2026-12-13T02:00:00Z")])
    art = Artefakte()
    daten = mt_auswerten(gh, art, jetzt)
    assert gh.created == ["2026-12-13T01:41:00Z"]      # nicht ab `seit` (2026-12-06)
    assert art.aufrufe == [] and mt_gruende(daten) == []
    assert mt_zeilen()[0][:2] == (20261206, "ok") and mt_zeilen()[1][:3] == (20261213, "ok", 101)


@pytest.mark.parametrize("total", [1000, 1001])
def test_e12_total_count_1001_lesefehler_tabelle_unberuehrt(total):
    mt_zeile_setzen(20261206, "ausgeblieben", None, None)
    vorher = mt_zeilen()
    daten = mt_auswerten(MtGithub([mlauf(1, "2026-12-06T09:26:00Z")], total=total))
    assert mt_gruende(daten) == [(0, "mutation-trend-lesefehler")]      # nie „nichts ausgeblieben“, nie `ok`
    assert "Treffer oder mehr" in daten["melden"][0]["text"]
    assert any(w.get("hinweis") for w in daten["warnungen"])
    assert mt_zeilen() == vorher


@pytest.mark.parametrize("laeufe, artefakt, zustand, lauf_id, urteil, grund", [
    ([], {}, "ausgeblieben", None, None, "mutation-trend-ausgeblieben"),
    ([mlauf(7, "2026-12-06T09:26:00Z", "in_progress", None)], {}, "läuft", 7, None, None),
    ([mlauf(7, "2026-12-06T09:26:00Z", conclusion="failure")], {}, "fehlgeschlagen", 7, None, "mutation-trend-fehlgeschlagen"),
    ([mlauf(7, "2026-12-06T09:26:00Z", conclusion="cancelled")], {}, "fehlgeschlagen", 7, None, "mutation-trend-fehlgeschlagen"),
    ([mlauf(7, "2026-12-06T09:26:00Z", conclusion="timed_out")], {}, "fehlgeschlagen", 7, None, "mutation-trend-fehlgeschlagen"),
    ([mlauf(7, "2026-12-06T09:26:00Z")], {}, "ok", 7, "ok", None),
    ([mlauf(7, "2026-12-06T09:26:00Z")], {7: AUS_ARTEFAKT}, "fehlgeschlagen", 7, "mess_job_ausgefallen",
     "mutation-trend-mess-job-ausgefallen"),
    ([mlauf(7, "2026-12-06T09:26:00Z")], {7: OSError("kein frisches Artefakt für Lauf 7")}, "artefakt-fehler", 7, None,
     "mutation-trend-artefakt-nicht-lesbar"),
])
def test_e12_je_fall_a_bis_d_genau_eine_zeile_mit_zustand(laeufe, artefakt, zustand, lauf_id, urteil, grund):
    daten = mt_auswerten(MtGithub(laeufe), Artefakte(artefakt))
    assert mt_zeilen() == [(20261206, zustand, lauf_id, urteil)]
    assert mt_gruende(daten) == ([] if grund is None else [(20261206, grund)])


def test_e12_laufender_lauf_laeuft_dann_endgueltiger_zustand():
    art = Artefakte()
    mt_auswerten(MtGithub([mlauf(7, "2026-12-06T09:26:00Z", "in_progress", None)]), art)
    assert mt_zeilen() == [(20261206, "läuft", 7, None)] and art.aufrufe == []     # kein `ok` während des Laufs
    mt_auswerten(MtGithub([mlauf(7, "2026-12-06T09:26:00Z")]), art, MT_JETZT + timedelta(minutes=10))
    assert mt_zeilen() == [(20261206, "ok", 7, "ok")] and art.aufrufe == [7]
    mt_auswerten(MtGithub([mlauf(7, "2026-12-06T09:26:00Z")]), art, MT_JETZT + timedelta(minutes=20))
    assert art.aufrufe == [7]                                                      # je Lauf-Id genau einmal


def test_e12_lesefehler_laesst_tabelle_und_offene_episoden_unberuehrt():
    erster = mt_auswerten(MtGithub([]))
    assert mt_gruende(erster) == [(20261206, "mutation-trend-ausgeblieben")]
    speichern(erster, MT_JETZT)
    vorher, episoden = mt_zeilen(), wr.episoden_lesen()
    zweiter = mt_auswerten(MtGithub(fehler=WorkerFehlerGh("gh nicht lesbar")), jetzt=MT_JETZT + timedelta(minutes=10))
    assert (0, "mutation-trend-lesefehler") in mt_gruende(zweiter)
    assert not any(f.get("beendet") for f in zweiter["melden"] if f["grund"] == "mutation-trend-ausgeblieben")
    assert mt_zeilen() == vorher
    assert [e for e in wr.episoden_lesen() if e["art"].startswith("mutation-trend-ausgeblieben")] == \
        [e for e in episoden if e["art"].startswith("mutation-trend-ausgeblieben")]
    assert all(e["ende_utc"] is None for e in wr.episoden_lesen() if e["art"].startswith("mutation-trend-ausgeblieben"))
    speichern(zweiter, MT_JETZT + timedelta(minutes=10))
    dritter = mt_auswerten(MtGithub([]), jetzt=MT_JETZT + timedelta(minutes=20))
    assert any(f["grund"] == "mutation-trend-lesefehler" and f.get("beendet") for f in dritter["melden"])


def test_e12_wochenwechsel_zwei_faelle_und_spaeterer_erfolg_beendet_beide():
    jetzt = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    erster = mt_auswerten(MtGithub([]), jetzt=jetzt)
    assert mt_gruende(erster) == [(20261206, "mutation-trend-ausgeblieben"), (20261213, "mutation-trend-ausgeblieben")]
    speichern(erster, jetzt)
    spaeter = jetzt + timedelta(hours=2)
    zweiter = mt_auswerten(MtGithub([mlauf(9, "2026-12-13T05:00:00Z")]), jetzt=spaeter)
    beendet = sorted(f["nr"] for f in zweiter["melden"] if f.get("beendet"))
    assert beendet == [20261206, 20261213]
    assert all("beendet zwischen" in f["text"] for f in zweiter["melden"])
    assert any("Lauf 9" in f["text"] for f in zweiter["melden"])                 # Lauf-Id im Ende-Text


def test_e12_ohne_externe_bleibt_alles_wie_bisher():
    gh = Github()
    daten = wr.auswerten(gh=gh, jetzt=MT_JETZT)
    assert daten["melden"] == [] and wa.workflow_pruefung_lesen(MT_FLOW) == []
    assert not any(MT_FLOW in a[1] for a in gh.aufrufe)
