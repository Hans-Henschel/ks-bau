"""schlank_messung.py (SYS-SCHLANK-01 E4.2): ohne Netz - gh/git durch Attrappen ersetzt."""
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from scripts import schlank_messung as sm
from _ort_hilfe import EIGEN_LABEL  # noqa: E402


class CiGhAttrappe:
    """Echte REST-Feldnamen (Doku-Beleg im Bau-Bericht); alle IO nur tmp_path."""
    def __init__(self, runs, jobs, befunde, *, gekuerzt=False):
        self.runs, self.jobs, self.befunde = runs, jobs, befunde
        self.gekuerzt, self.aufrufe = gekuerzt, []

    def __call__(self, args):
        self.aufrufe.append(args)
        if args[:2] == ["run", "download"]:
            nr = int(args[2])
            (Path(args[args.index("--dir") + 1]) / "ks-weg-befund.json").write_text(
                json.dumps(self.befunde[nr]), encoding="utf-8")
            return ""
        endpoint = args[1]
        seite = int(endpoint.split("page=")[-1])
        if "/workflows/" in endpoint:
            # Mehrere kleine Seiten pruefen Fortschritt statt stiller Ein-Seiten-Zahl.
            werte = self.runs[seite - 1:seite] if not self.gekuerzt else []
            return json.dumps({"total_count": len(self.runs), "workflow_runs": werte})
        nr = int(endpoint.split("/runs/")[1].split("/")[0])
        if "/jobs?" in endpoint:
            assert "filter=all" in endpoint
            return json.dumps({"total_count": len(self.jobs[nr]), "jobs": self.jobs[nr]})
        assert "/artifacts?" in endpoint
        artefakte = [{"id": nr, "name": "ks-weg-befund", "expired": False}] if nr in self.befunde else []
        return json.dumps({"total_count": len(artefakte), "artifacts": artefakte})


def _ci_probe():
    runs, jobs, befunde = [], {}, {}
    for nr, weg in enumerate(("lokal", "kombi", "github", "lokal"), 1):
        runs.append({"id": nr, "run_attempt": 2, "event": "workflow_dispatch" if nr == 4 else "pull_request",
                     "run_started_at": f"2026-11-0{nr}T10:00:00Z"})
        jobs[nr] = []
        for teil in range(1, 6):
            eigen = weg == "lokal" or (weg == "kombi" and teil < 3)
            jobs[nr].append({"id": nr * 100 + teil, "name": f"ks-tests-teil {teil}", "run_attempt": 2,
                "labels": [EIGEN_LABEL] if eigen else ["windows-latest"],
                "runner_name": "ks-pc-2" if eigen else "GitHub Actions 123",
                "started_at": f"2026-11-0{nr}T10:01:00Z", "completed_at": f"2026-11-0{nr}T10:03:01Z"})
        jobs[nr].append({"id": nr * 100 + 90, "name": "alter Versuch", "run_attempt": 1,
            "labels": ["windows-latest"], "runner_name": "GitHub Actions 123",
            "started_at": "2026-11-01T11:00:00Z", "completed_at": "2026-11-01T11:02:00Z"})
        if nr != 3:
            befunde[nr] = dict(format=1, lauf=str(nr), versuch=2, ereignis=runs[-1]["event"],
                zweig="mergify/merge-queue/main/x", schalter="lokal", weg=weg,
                auto_wunsch="unbekannt" if nr == 1 else "kombi", last_zustand="unbekannt" if nr == 1 else "gelesen",
                last_prozent=None if nr == 1 else 85, last_grund="Quelle aus" if nr == 1 else "",
                stand_fehler="Kette kaputt" if nr == 1 else "", teile=5, teile_schwer=3 if weg == "kombi" else 0,
                buendel=2 if nr == 1 else 5, buendel_grund="queue-info")
    return runs, jobs, befunde


def test_ci_wege_jobs_alle_versuche_befunde_und_wechsel():
    gh = CiGhAttrappe(*_ci_probe())
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R", gh=gh)
    assert not e["gekuerzt"]
    assert [r["weg"] for r in e["laeufe"]] == ["lokal", "kombi", "github", "lokal"]
    assert [r["rohminuten"] for r in e["laeufe"]] == [2, 11, 17, 2]  # alle Versuche, ceil je Job
    assert all(r["wand_sekunden"] == 181 for r in e["laeufe"])  # nicht Ende des alten Versuchs
    assert e["wege"]["kombi"]["usd"] == pytest.approx(.11)
    assert e["wege"]["lokal"]["unbekannt"] == 1 and e["wege"]["lokal"]["stand_fehler"] == 1
    assert e["wege"]["lokal"]["buendel_mittel"] == 3.5
    assert e["wege"]["github"]["befund_fehlt"] == 1 and e["befund_fehlt"] == 1
    assert e["wunsch_gegen_weg"]["unbekannt"]["lokal"] == 1
    assert e["wunsch_gegen_weg"]["kombi"]["kombi"] == 1
    assert e["handlaeufe"] == 1 and e["wegwechsel"] == {"anzahl": 2, "paare": 2, "anteil": 1}
    assert e["pr_je_lauf"] == {"mittel": 4, "median": 5, "ohne_wert": 1}
    assert "Befund fehlt" in sm.text_ci_wege(e)


@pytest.mark.parametrize("zahl", [0, 1])
def test_ci_wege_keine_paare_keine_division(zahl):
    runs, jobs, befunde = _ci_probe()
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[:zahl], jobs, befunde))
    assert e["wegwechsel"] == {"anzahl": 0, "paare": 0, "anteil": None}
    assert "Wegwechsel: 0 von 0 Paaren, Anteil nicht berechenbar" in sm.text_ci_wege(e)


def test_ci_wege_widerspruch_oder_keine_teile_unklar():
    runs, jobs, befunde = _ci_probe()
    jobs[1][0]["runner_name"] = "GitHub Actions 1"
    jobs[2] = [dict(jobs[2][0], name="ks-tests-vorlauf")]
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[:2], jobs, befunde))
    assert [r["weg"] for r in e["laeufe"]] == ["unklar", "unklar"]


def test_ci_wege_seiten_gekürzt_exit3(monkeypatch, capsys):
    monkeypatch.setattr(sm, "_gh", CiGhAttrappe(*_ci_probe(), gekuerzt=True))
    assert sm.main(["--ci-wege", "--repo", "O/R", "--json"]) == 3
    e = json.loads(capsys.readouterr().out)["ci_wege"]
    assert e["gekuerzt"] and "unvollstaendig" in e["meldungen"][0]


def test_ci_wege_falscher_versuch_befund_fehlt():
    runs, jobs, befunde = _ci_probe()
    befunde[1]["versuch"] = 1
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[:1], jobs, befunde))
    assert e["befund_fehlt"] == 1 and e["wege"]["lokal"]["unbekannt"] == 0


@pytest.mark.parametrize("aenderung", [
    {"auto_wunsch": "lokal"},  # Formwiderspruch: Zustand bleibt unbekannt.
    {"auto_wunsch": "falscher_wunsch"},
    {"auto_wunsch": "unbekannt", "last_zustand": "gelesen", "last_prozent": 50},
    {"last_zustand": "falscher_zustand"},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": None},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": 120},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": -1},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": float("nan")},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": float("inf")},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": True},
    {"auto_wunsch": "github", "last_zustand": "gelesen", "last_prozent": "50"},
    {"last_prozent": 50},  # Unbekannt erfordert null.
])
def test_ci_wege_formwiderspruch_oder_ungueltige_last_befund_fehlt(aenderung):
    runs, jobs, befunde = _ci_probe()
    befunde[1].update(aenderung)
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[:1], jobs, befunde))
    assert e["befund_fehlt"] == 1 and e["wege"]["lokal"]["befund_fehlt"] == 1
    assert e["laeufe"][0]["befund"] is None
    assert "unlesbar" in e["laeufe"][0]["befund_grund"]
    assert all(n == 0 for wege in e["wunsch_gegen_weg"].values() for n in wege.values())


def test_ci_wege_neubefund_50_github_gezaehlt():
    runs, jobs, befunde = _ci_probe()
    # Lauf 3 hat bereits fuenf hosted Teile; nur der neue Befund wird ergaenzt.
    befunde[3] = dict(befunde[2], lauf="3", weg="github", auto_wunsch="github",
                      last_prozent=50, teile_schwer=0)
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[2:3], jobs, befunde))
    assert e["befund_fehlt"] == 0 and e["wege"]["github"]["befund_fehlt"] == 0
    assert e["wunsch_gegen_weg"]["github"]["github"] == 1
    assert e["laeufe"][0]["befund"]["last_prozent"] == 50


@pytest.mark.parametrize("last", [0, 100])
def test_ci_wege_gueltige_lastgrenzen_ohne_neubewertung(last):
    runs, jobs, befunde = _ci_probe()
    befunde[2]["last_prozent"] = last
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R",
                          gh=CiGhAttrappe(runs[1:2], jobs, befunde))
    assert e["befund_fehlt"] == 0
    assert e["wunsch_gegen_weg"]["kombi"]["kombi"] == 1


def test_ci_wege_default_repo_download_ohne_api_platzhalter():
    quelle = CiGhAttrappe(*_ci_probe())
    def gh(args):
        if args[:2] == ["run", "download"]:
            assert "--repo" not in args  # gh api expandiert Platzhalter, gh run nicht.
        return quelle(args)
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), gh=gh)
    assert not e["gekuerzt"] and e["befund_fehlt"] == 1


def test_ci_wege_unvollstaendige_artefaktseiten_exit3():
    quelle = CiGhAttrappe(*_ci_probe())
    def gh(args):
        if args[0] == "api" and "/artifacts?" in args[1]:
            return json.dumps({"total_count": 1, "artifacts": []})
        return quelle(args)
    e = sm.messen_ci_wege(date(2026, 11, 1), date(2026, 11, 8), "O/R", gh=gh)
    assert e["gekuerzt"] and e["befund_fehlt"] == 4

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess.run/git); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Kennungs-Werte und Texte anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)


def pr(nr, gemergt, kopf, labels=()):
    return {"number": nr, "mergedAt": gemergt, "headRefName": kopf,
            "labels": [{"name": n} for n in labels]}


def event(nr, zeit, label, art="labeled"):
    return {"id": nr, "event": art, "created_at": zeit, "label": {"name": label}}


def http_events(events, weitere_seite=False):
    link = '\r\nLink: <https://api.github.com/next>; rel="next"' if weitere_seite else ""
    return "HTTP/2.0 200 OK%s\r\nContent-Type: application/json\r\n\r\n%s" % (link, json.dumps(events))


NAMENS_ANTWORT = json.dumps({"nameWithOwner": "Hans-Henschel/ks-bau"})


@pytest.fixture(autouse=True)
def _repo_name_nicht_gemerkt():
    sm.wurzeln._REPO_GEMERKT.clear()
    yield
    sm.wurzeln._REPO_GEMERKT.clear()


def leer_gh(args):
    """Jede Antwort ausser der Namensabfrage (#6506) ist leer."""
    return NAMENS_ANTWORT if args[:2] == ["repo", "view"] else ""


class GhAttrappe:
    """Antwortet auf `pr list --search merged:A..B` aus einer festen PR-Liste; --limit wird gekappt wie bei gh.

    `alle` ist die Menge aller PR-Zustaende fuer `--search updated:...` (Vorgabe: die gemergten PRs).
    """

    def __init__(self, prs, offen=(), events=None, alle=None):
        self.prs, self.offen, self.aufrufe = list(prs), list(offen), []
        self.events = events if events is not None else {}
        self.alle = list(prs) if alle is None else list(alle)

    @staticmethod
    def _stand(p):
        return (p.get("updatedAt") or p.get("mergedAt") or "")[:10]

    def _alle_zu(self, suche):
        rest = suche[len("updated:"):]
        if ".." in rest:
            a, b = rest.split("..")
            return [p for p in self.alle if a <= self._stand(p) <= b]
        op, tag = rest[0], rest[1:]
        return [p for p in self.alle if (self._stand(p) > tag if op == ">" else self._stand(p) >= tag)]

    def __call__(self, args):
        if args[:2] == ["repo", "view"]:                      # #6506: Namensabfrage vor der Suche
            return NAMENS_ANTWORT
        self.aufrufe.append(args)
        if args[0] == "api":
            assert args[args.index("--method") + 1] == "GET"
            assert "--include" in args and "--paginate" not in args
            nr = int(args[1].split("/issues/")[1].split("/")[0])
            antwort = self.events.get(nr, [])
            if isinstance(antwort, Exception):
                raise antwort
            return antwort if isinstance(antwort, str) else http_events(antwort)
        if "open" in args:
            return json.dumps(self.offen)
        limit = int(args[args.index("--limit") + 1])
        suche = args[args.index("--search") + 1]
        if suche.startswith("updated:"):
            return json.dumps(self._alle_zu(suche)[:limit])
        a, b = suche[len("merged:"):].split("..")
        treffer = [p for p in self.prs if not p["mergedAt"] or a <= p["mergedAt"][:10] <= b]
        return json.dumps(treffer[:limit])


def lesen_fest(tabelle):
    def lesen(set_id):
        return tabelle.get(set_id, {"set": set_id, "stellung": "alt", "quelle": "fehlt", "gesetzt": None})
    return lesen


def schlank_seit(tag):
    return {"stellung": "schlank", "quelle": "set", "gesetzt": tag}


# Woche 2026-W42 = 12.-18.10., W43 = 19.-25.10.
PRS = [
    pr(1, "2026-10-12T08:00:00Z", "ticket/7-a", ["weg:schlank", "rebase:1"]),
    pr(2, "2026-10-13T09:00:00Z", "welle/ticket-9001/W-X", []),
    pr(3, "2026-10-18T23:30:00Z", "welle/ticket-9002/W-Y", ["weg:alt", "rebase:3"]),
    pr(4, "2026-10-19T00:10:00Z", "ticket/8-b", ["weg:schlank", "rebase:2", "wartet-auf-hans", "grund:konflikt"]),
    pr(5, "2026-10-20T10:00:00Z", "dependabot/pip/x", []),
    pr(6, "2026-10-21T10:00:00Z", "welle/ticket-9001/W-Z", ["weg:alt"]),
]


def messen(prs=PRS, **kw):
    kw.setdefault("lesen", lesen_fest({"ticket-9001": schlank_seit("2026-10-20"), "ticket-9002": {
        "set": "ticket-9002", "stellung": "alt", "quelle": "set", "gesetzt": "2026-10-01"}}))
    kw.setdefault("heute", date(2026, 10, 22))
    kw.setdefault("gh", GhAttrappe(prs))
    kw.setdefault("git", lambda args, cwd=None: "")
    return sm.messen(date(2026, 10, 12), date(2026, 10, 22), wurzel=kw.pop("wurzel", sm.WURZEL), **kw)


def test_wochen_gruppierung_und_leere_woche_sichtbar():
    e = messen()
    assert [w["woche"] for w in e["wochen"]] == ["2026-W42", "2026-W43"]
    assert [w["landungen"] for w in e["wochen"]] == [3, 3]
    assert e["gesamt"]["landungen"] == 6
    # Sonntag 23:30 UTC gehoert noch zu W42, Montag 00:10 UTC schon zu W43
    assert e["wochen"][0]["zweig"]["welle"] == 2 and e["wochen"][1]["zweig"]["ticket"] == 1
    leer = sm.auswerten({}, date(2026, 10, 12), date(2026, 10, 26), sm.Stellungen([], lesen_fest({})), [])
    assert [w["landungen"] for w in leer] == [0, 0, 0]


def test_anteil_ticket_gegen_welle():
    e = messen()
    w42, w43 = e["wochen"]
    assert w42["zweig"] == {"ticket": 1, "welle": 2, "sonstige": 0}
    assert w42["anteil_ticket"] == pytest.approx(1 / 3, abs=1e-4)
    assert w43["zweig"] == {"ticket": 1, "welle": 1, "sonstige": 1}
    assert e["gesamt"]["anteil_ticket"] == pytest.approx(2 / 6, abs=1e-4)


def test_kuerzung_bei_limit_wird_aufgeteilt_nicht_verschluckt():
    viele = [pr(i, "2026-10-%02dT10:00:00Z" % (12 + i % 4), "welle/ticket-9003/W%d" % i) for i in range(10)]
    gh = GhAttrappe(viele)
    e = messen(viele, gh=gh, limit=4)
    assert e["gesamt"]["landungen"] == 10                      # Fenster halbiert, nichts fehlt
    assert e["gekuerzt"] is False
    assert len([a for a in gh.aufrufe if "open" not in a]) > 1


def test_kuerzung_am_einzeltag_wird_laut_gemeldet():
    viele = [pr(i, "2026-10-12T10:00:00Z", "welle/ticket-9003/W%d" % i) for i in range(6)]
    e = messen(viele, limit=4)
    assert e["gekuerzt"] is True
    assert any(m.startswith("GEKUERZT: Tag 2026-10-12") for m in e["meldungen"])
    assert "ERGEBNIS GEKUERZT" in sm.text(e)               # Exit 3: test_main_json_und_exit_gekuerzt


def test_gegenprobe_marke_und_stellung_am_landetag():
    e = messen()
    w42, w43 = e["wochen"]
    assert w42["marke"] == {"schlank": 1, "alt": 1, "ohne": 1, "beide": 0}
    assert w43["marke"] == {"schlank": 1, "alt": 1, "ohne": 1, "beide": 0}
    # ticket-9001 ist seit 20.10. schlank: PR 2 (13.10.) damals noch alt, PR 6 (21.10.) schlank
    assert w42["stellung"] == {"schlank": 1, "alt": 2, "unbekannt": 0}
    assert w43["stellung"] == {"schlank": 2, "alt": 0, "unbekannt": 1}     # ticket + ticket-9001 schlank, dependabot unbekannt
    # PR 6 traegt weg:alt, obwohl ticket-9001 schlank ist -> Widerspruch gezaehlt
    assert w43["marke_widerspricht_stellung"] == 1
    assert w43["anteil_schlank_nach_stellung"] == pytest.approx(2 / 3, abs=1e-4)


def test_fehlende_marke_wird_nicht_als_alt_gezaehlt():
    e = messen([pr(1, "2026-10-12T08:00:00Z", "welle/ticket-9003/W1")])
    assert e["gesamt"]["marke"] == {"schlank": 0, "alt": 0, "ohne": 1, "beide": 0}
    assert any("weg:alt" in m and "NICHT" in m for m in e["meldungen"])
    assert "ohne Marke 1" in sm.text(e)


def test_kaputte_stellung_wird_unbekannt_und_gemeldet():
    def kaputt(set_id):
        return {"set": set_id, "stellung": "alt", "quelle": "kaputt", "gesetzt": None}
    e = messen([pr(1, "2026-10-12T08:00:00Z", "welle/ticket-9003/W1")], lesen=kaputt)
    assert e["gesamt"]["stellung"]["unbekannt"] == 1
    assert any("nicht lesbar" in m and "ticket-9003" in m for m in e["meldungen"])


def test_rebase_und_halt_zaehlung():
    e = messen()
    w42, w43 = e["wochen"]
    assert (w42["rebase_summe"], w42["rebase_wiederholungen"], w42["prs_mit_rebase"]) == (4, 2, 2)
    assert (w43["rebase_summe"], w43["rebase_wiederholungen"]) == (2, 1)
    assert (w42["halte"], w43["halte"]) == (None, None)
    assert w43["halte_grund"] is None
    assert any("Marke wird vor der Landung entfernt" in m for m in e["meldungen"])
    assert any("E2.1" in m and "keine GitHub-Spur" in m for m in e["meldungen"])


def test_halt_ohne_grund_und_offene_halte():
    p = pr(1, "2026-10-12T08:00:00Z", "ticket/1-x", ["wartet-auf-hans"])
    offen = [{"number": 9, "labels": [{"name": "wartet-auf-hans"}, {"name": "grund:sperre"}], "createdAt": "x"}]
    events = {1: [event(1, "2026-10-12T07:00:00Z", "wartet-auf-hans")]}
    e = messen([p], gh=GhAttrappe([p], offen, events), halte_per_events=True)
    assert e["gesamt"]["halte_grund"] == {"ohne-grund": 1}
    assert e["halte_offen_jetzt"] == {"anzahl": 1, "grund": {"sperre": 1}}


def test_offene_halte_gh_fehler_wird_gemeldet():
    gh = GhAttrappe(PRS)

    def mit_fehler(args):
        if "open" in args:
            raise sm.MessFehler("boom")
        return gh(args)
    e = messen(gh=mit_fehler)
    assert e["halte_offen_jetzt"] is None
    assert any(m.startswith("FEHLT: offene Halte") for m in e["meldungen"])


def test_felder_fehlen_werden_gemeldet_nicht_verschluckt():
    e = messen([{"number": 1, "mergedAt": None, "headRefName": "x", "labels": []},
                pr(2, "2026-10-12T08:00:00Z", "", ["rebase:abc"])])
    assert e["gesamt"]["landungen"] == 1 and e["gesamt"]["zweig"]["sonstige"] == 1
    texte = " ".join(e["meldungen"])
    assert "ohne mergedAt" in texte and "ohne headRefName" in texte and "rebase:abc" in texte


def test_scripts_zeilen_und_kern_byte(tmp_path):
    (tmp_path / "scripts" / "unter").mkdir(parents=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "scripts" / "a.py").write_bytes(b"x\ny\n")
    (tmp_path / "scripts" / "unter" / "b.py").write_bytes(b"1\n2\n3\n")
    (tmp_path / "AGENTS.md").write_bytes("äb".encode("utf-8"))
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "scripts" / "n.txt").write_text("nicht gezaehlt\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    s = sm.scripts_zeilen(tmp_path)
    assert (s["dateien"], s["zeilen"], s["fehlend"]) == (2, 5, [])      # nur .py, Unterordner eingeschlossen
    assert sm.kern_byte(tmp_path)["bytes"] == 3                          # Bytes, nicht Zeichen
    assert sm.kern_byte(tmp_path / "leer")["bytes"] is None


def test_ausgangswert_first_parent_neben_pr_zaehlung():
    prs = [pr(1, "2026-10-05T00:00:00Z", "welle/a/b"), pr(2, "2026-10-18T10:00:00Z", "ticket/1-x"),
           pr(3, "2026-10-19T10:00:00Z", "welle/a/c")]
    ts = lambda tag: int(__import__("datetime").datetime.fromisoformat(tag + "+00:00").timestamp())
    log = "\n".join(["h1 %d p1 p2" % ts("2026-10-05T00:00:00"), "h2 %d p3" % ts("2026-10-18T10:00:00"),
                     "h3 %d p4 p5" % ts("2026-10-19T10:00:00"), "h4 %d p6 p7" % ts("2026-10-04T23:59:59")])
    git_aufrufe = []

    def git(args, cwd=None):
        git_aufrufe.append(args)
        return log
    e = messen(prs, ausgang=True, git=git)
    a = e["ausgang"]
    assert a["ziel_karte"] == 426
    assert a["bauplan_messung"]["first_parent"] == 465
    assert a["bauplan_messung"]["abgrenzung"] == "unbelegt"
    assert a["bauplan_messung"]["nur_groessenordnung"] is True
    assert a["git_fehler"] is None
    vierzehn, inkl = list(a["zeitraeume"].values())
    assert vierzehn["prs"] == 2 and inkl["prs"] == 3
    assert vierzehn["first_parent"] == {"gesamt": 2, "merge_commits": 1, "einzel_commits": 1, "ref": "origin/main"}
    assert inkl["first_parent"]["gesamt"] == 3 and inkl["first_parent"]["merge_commits"] == 2
    t = sm.text(e)
    # Alle drei Zahlen nebeneinander (Befund 1): Ziel 426 · Bauplan 465 · eigene Messung 2/3.
    assert "Ziel-Karte 426 Landungen" in t and "Bauplan-Messung 465 First-Parent-Commits (05.10.-19.10.)" in t
    assert "eigene Messung 2/3 First-Parent-Commits" in t
    assert "Abgrenzung ist unbelegt" in t and "Groessenordnung" in t
    # Keine Vergleichbarkeits-Behauptung ohne den Unbelegt-Satz (Befund 1):
    assert "Nur die First-Parent-Zahl ist mit der Ziel-Zahl 426 vergleichbar." not in t


def test_ausgangswert_drei_zahlen_nicht_messbar_bleibt_stehend():
    def git(args, cwd=None):
        if args[0] == "log":
            raise sm.MessFehler("origin/main fehlt")
        return ""
    t = sm.text(messen([], ausgang=True, git=git))
    assert "eigene Messung nicht messbar/nicht messbar First-Parent-Commits" in t
    assert "Bauplan-Messung 465" in t and "Abgrenzung ist unbelegt" in t


def test_ausgangswert_git_fehler_wird_gemeldet():
    def git(args, cwd=None):
        if args[0] == "log":
            raise sm.MessFehler("origin/main fehlt")
        return ""
    e = messen([], ausgang=True, git=git)
    assert "Fehler: origin/main fehlt" in sm.text(e)
    assert e["git_fehler"] == "origin/main fehlt"          # haelt den Exit-Vertrag: Exit 2, kein stiller 0-Lauf


def test_ausgang_git_fehler_exit_2_mit_grund(monkeypatch, capsys):
    monkeypatch.setattr(sm, "_gh", GhAttrappe([]))

    def git(args, cwd=None):
        if args[0] == "log":
            raise sm.MessFehler("origin/main fehlt")
        return ""
    monkeypatch.setattr(sm, "_git", git)
    args = ["--von", "2026-10-12", "--bis", "2026-10-22", "--ausgang"]
    assert sm.main(args + ["--json"]) == 2
    ausgabe = capsys.readouterr()
    assert "origin/main fehlt" in ausgabe.err
    e = json.loads(ausgabe.out)
    erste = list(e["ausgang"]["zeitraeume"].values())[0]["first_parent"]
    assert "fehler" in erste and "origin/main fehlt" in erste["fehler"]
    assert e["git_fehler"] == "origin/main fehlt"
    assert sm.main(args) == 2


def test_text_nennt_quelle_zu_jeder_zahl():
    t = sm.text(messen())
    assert "aus 6 gemergten PRs" in t and "--limit 1000" in t
    assert "scripts/-Zeilen" in t and "Kern-Byte" in t and "Marke rebase:<n>" in t
    assert "aus der Arbeitskopie, nicht origin/main" in t
    assert "gh headRefName" in t and "gh labels" in t
    assert ("Quellen: Zweig/Anteil aus gh headRefName; Marken aus gh labels; Stellung aus headRefName + "
            "historische_weg_stellung (Standard: Set unbekannt ohne historischen Beleg; injizierte Lesung moeglich).") in t
    assert callable(sm.historische_weg_stellung) and "set_schalter.lies_weg" not in t


def test_gh_fehler_im_hauptabruf_endet_laut(capsys, monkeypatch):
    def gh(args, cwd=None):
        raise sm.MessFehler("gh pr list fehlgeschlagen (Exit 1): nicht eingeloggt")
    monkeypatch.setattr(sm, "_gh", gh)
    assert sm.main(["--wochen", "1"], heute=date(2026, 10, 22)) == 2
    assert "nicht eingeloggt" in capsys.readouterr().err


def test_main_json_und_exit_gekuerzt(capsys, monkeypatch):
    viele = [pr(i, "2026-10-20T10:00:00Z", "welle/a/b%d" % i) for i in range(5)]
    monkeypatch.setattr(sm, "_gh", GhAttrappe(viele))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    assert sm.main(["--von", "2026-10-20", "--bis", "2026-10-20", "--limit", "3", "--json"],
                   heute=date(2026, 10, 22)) == 3
    daten = json.loads(capsys.readouterr().out)
    assert daten["gekuerzt"] is True and daten["fenster"]["limit"] == 3
    assert set(daten) >= {"wochen", "gesamt", "scripts", "kern", "meldungen", "halte_offen_jetzt"}


def test_main_standardfenster_ist_wochengenau(monkeypatch, capsys):
    monkeypatch.setattr(sm, "_gh", GhAttrappe([]))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    assert sm.main(["--wochen", "2", "--json"], heute=date(2026, 10, 22)) == 0
    f = json.loads(capsys.readouterr().out)["fenster"]
    assert (f["von"], f["bis"]) == ("2026-10-12", "2026-10-22")


def test_standard_text_und_json_keine_falsche_null(monkeypatch, capsys):
    gh = GhAttrappe(PRS)
    monkeypatch.setattr(sm, "_gh", gh)
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-12", "--bis", "2026-10-22"]
    assert sm.main(args) == 0
    t = capsys.readouterr().out
    halt_zeilen = [z for z in t.splitlines() if "Halte:" in z]
    assert len(halt_zeilen) >= 3
    assert all("nicht messbar (Marke wird vor der Landung entfernt)" in z for z in halt_zeilen)
    assert not any("Halte: 0" in z for z in halt_zeilen)
    assert sm.main(args + ["--json"]) == 0
    e = json.loads(capsys.readouterr().out)
    assert e["halte_messung"]["modus"] == "standard"
    assert e["halte_messung"]["abrufe"] == 0
    for w in e["wochen"] + [e["gesamt"]]:
        assert w["halte"] is None and w["halte_grund"] is None
        assert w["halte_nicht_messbar"] == "Marke wird vor der Landung entfernt"
    assert not any(a[0] == "api" for a in gh.aufrufe)


def test_events_zwei_prs_ereignisdatum_und_grund_statt_landedatum(monkeypatch, capsys):
    prs = [pr(1, "2026-10-20T10:00:00Z", "ticket/1-a"),
           pr(2, "2026-10-21T10:00:00Z", "ticket/2-b", ["wartet-auf-hans", "grund:falsch"])]
    events = {1: [event(1, "2026-10-18T23:59:59Z", "wartet-auf-hans"),
                  event(2, "2026-10-19T00:00:00Z", "grund:konflikt"),
                  event(3, "2026-10-19T01:00:00Z", "wartet-auf-hans", "unlabeled"),
                  event(4, "2026-10-19T01:00:01Z", "grund:konflikt", "unlabeled")],
              2: [event(5, "2026-10-11T23:59:59Z", "wartet-auf-hans"),
                  event(6, "2026-10-12T00:00:00Z", "wartet-auf-hans", "unlabeled")]}
    gh = GhAttrappe(prs, events=events)
    monkeypatch.setattr(sm, "_gh", gh)
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-12", "--bis", "2026-10-22", "--halte-per-events", "--repo", "O/R"]
    assert sm.main(args + ["--json"]) == 0
    e = json.loads(capsys.readouterr().out)
    assert [w["halte"] for w in e["wochen"]] == [1, 0]
    assert [w["landungen"] for w in e["wochen"]] == [0, 2]
    assert e["wochen"][0]["halte_grund"] == {"konflikt": 1}
    assert e["gesamt"]["halte"] == 1 and e["gesamt"]["halte_grund"] == {"konflikt": 1}
    assert e["halte_messung"]["modus"] == "events"
    assert e["halte_messung"]["abrufe"] == 2
    assert all("created_at" in w["halte_quelle"] for w in e["wochen"])
    api = [a for a in gh.aufrufe if a[0] == "api"]
    assert len(api) == 2 and all(a[1].startswith("repos/O/R/issues/") for a in api)
    assert all("per_page=100" in a[1] for a in api)
    assert sm.main(args) == 0
    t = capsys.readouterr().out
    assert "Halte-Messweg: events" in t and "Halte: 1 {'konflikt': 1}" in t
    assert "Halte offen jetzt" in t and "gh api GET" in t


@pytest.mark.parametrize("antwort", [
    sm.MessFehler("boom"),
    http_events([event(1, "2026-10-12T10:00:00Z", "wartet-auf-hans")], weitere_seite=True),
    "HTTP/2.0 200 OK\n\n[{",
    http_events([{"id": 1, "event": "labeled", "label": {"name": "wartet-auf-hans"}}]),
    http_events([event(1, "2026-10-12T10:00:00", "wartet-auf-hans")]),
    "[]",  # ohne Header keine belegte Vollstaendigkeit
])
def test_events_fehlende_oder_teilspur_macht_alle_wochen_unmessbar(antwort):
    gh = GhAttrappe(PRS[:2], events={1: antwort})
    e = messen(PRS[:2], gh=gh, halte_per_events=True)
    assert len([a for a in gh.aufrufe if a[0] == "api"]) == 2
    assert e["gekuerzt"] is True
    assert e["halte_messung"]["grund"] == "nicht messbar für 1 von 2 PRs"
    assert "nicht messbar für 1 von 2 PRs" in sm.text(e)
    assert all(w["halte"] is None and w["halte_grund"] is None for w in e["wochen"] + [e["gesamt"]])


def test_events_abrufbudget_limit_nicht_je_woche_neu():
    # Fuenf PRs auf fuenf Tage, damit PR-Suche vollstaendig ist, aber nur zwei Event-GETs erlaubt sind.
    prs = [pr(n, "2026-10-%02dT10:00:00Z" % (12 + n), "ticket/%d-a" % n) for n in range(1, 6)]
    gh = GhAttrappe(prs)
    e = messen(prs, gh=gh, limit=2, halte_per_events=True)
    assert e["gesamt"]["landungen"] == 5
    assert len([a for a in gh.aufrufe if a[0] == "api"]) == 2
    assert e["halte_messung"]["grund"] == "nicht messbar für 3 von 5 PRs"
    assert e["gesamt"]["halte"] is None and e["gekuerzt"] is True
    assert "Abrufbudget --limit 2" in sm.text(e)


def test_events_gekuerzte_pr_quelle_niemals_null():
    prs = [pr(n, "2026-10-12T10:00:00Z", "ticket/%d-a" % n) for n in range(1, 5)]
    e = messen(prs, gh=GhAttrappe(prs), limit=2, halte_per_events=True)
    assert e["halte_messung"]["abrufe"] == 2
    assert e["gesamt"]["halte"] is None
    assert "PR-Quelle gekuerzt" in sm.text(e)


def offener_pr(nr, zeit, kopf="ticket/9-a"):
    """PR, der beim Lauf noch offen ist: kein mergedAt, nur updatedAt."""
    return {"number": nr, "state": "OPEN", "mergedAt": None, "headRefName": kopf,
            "labels": [{"name": "wartet-auf-hans"}], "updatedAt": zeit}


def test_halt_auf_offenem_pr_wird_gezaehlt():
    p = offener_pr(9, "2026-10-19T08:00:00Z")
    events = {9: [event(1, "2026-10-15T10:00:00Z", "wartet-auf-hans")]}
    e = messen([], gh=GhAttrappe([], alle=[p], events=events), halte_per_events=True)
    assert [w["halte"] for w in e["wochen"]] == [1, 0]      # 15.10. = W42
    assert e["gesamt"]["halte"] == 1
    assert e["halte_messung"]["prs"] == 1
    assert all("alle" in w["halte_quelle"] or "offen" in w["halte_quelle"] for w in e["wochen"])
    assert "Halte: 1" in sm.text(e)


def test_halt_auf_ungemergt_geschlossenem_pr_wird_gezaehlt():
    p = {"number": 11, "state": "CLOSED", "mergedAt": None, "headRefName": "welle/ticket-9001/W-Z",
         "labels": [], "updatedAt": "2026-10-20T09:00:00Z"}
    events = {11: [event(1, "2026-10-20T08:00:00Z", "wartet-auf-hans"),
                   event(2, "2026-10-20T08:30:00Z", "grund:konflikt")]}
    e = messen([], gh=GhAttrappe([], alle=[p], events=events), halte_per_events=True)
    assert [w["halte"] for w in e["wochen"]] == [0, 1]      # 20.10. = W43
    assert e["wochen"][1]["halte_grund"] == {"konflikt": 1}
    assert e["gesamt"]["halte"] == 1


def test_gekuerzte_halte_pr_quelle_macht_alle_wochen_unmessbar():
    prs = [pr(1, "2026-10-12T10:00:00Z", "ticket/1-a")]
    viele = [dict(offener_pr(n, "2026-10-12T09:00:00Z"), number=n) for n in range(2, 6)]
    gh = GhAttrappe(prs, alle=list(prs) + viele, events={1: []})
    e = messen(prs, gh=gh, limit=3, halte_per_events=True)
    assert e["gesamt"]["halte"] is None
    assert "PR-Quelle gekuerzt" in e["halte_messung"]["grund"]
    assert any(m.startswith("GEKUERZT: Halte-PR-Quelle gekuerzt") for m in e["meldungen"])
    assert all(w["halte"] is None for w in e["wochen"])


def test_alle_zustaende_nicht_abfragbar_ist_nicht_messbar_und_nie_null():
    basis = GhAttrappe(PRS)

    def gh(args):
        suche = args[args.index("--search") + 1] if "--search" in args else ""
        if suche.startswith("updated:"):
            raise sm.MessFehler("Zustand nicht abfragbar (HTTP 502)")
        return basis(args)

    e = messen(gh=gh, halte_per_events=True)
    assert all(w["halte"] is None for w in e["wochen"] + [e["gesamt"]])
    assert e["halte_messung"]["grund"] and "nicht abfragbar" in json.dumps(e["halte_messung"])
    assert any(m.startswith("FEHLT: PR-Liste aller Zustaende") for m in e["meldungen"])
    assert not any(a[0] == "api" for a in basis.aufrufe)
    assert e["gekuerzt"] is True
    t = sm.text(e)
    assert "Halte: nicht messbar" in t and "Halte: 0" not in t


def test_events_mehrere_halte_grund_entfernt_und_utc_grenze():
    prs = [pr(1, "2026-10-21T10:00:00Z", "ticket/1-a")]
    events = [event(1, "2026-10-11T23:59:58Z", "grund:konflikt"),
              event(2, "2026-10-12T00:59:59+01:00", "wartet-auf-hans"),  # noch vor Fenster
              event(3, "2026-10-12T10:00:00Z", "wartet-auf-hans", "unlabeled"),
              event(4, "2026-10-12T10:00:00Z", "grund:konflikt", "unlabeled"),
              event(5, "2026-10-18T23:59:59Z", "wartet-auf-hans"),
              event(6, "2026-10-19T01:00:00Z", "wartet-auf-hans", "unlabeled"),
              event(7, "2026-10-19T10:00:00Z", "grund:sperre"),
              event(8, "2026-10-20T00:00:00Z", "wartet-auf-hans")]
    e = messen(prs, gh=GhAttrappe(prs, events={1: list(reversed(events))}), halte_per_events=True)
    assert [w["halte"] for w in e["wochen"]] == [1, 1]
    assert e["gesamt"]["halte_grund"] == {"ohne-grund": 1, "sperre": 1}


def test_events_leeres_fenster_belegte_null_und_fehler_exit(monkeypatch, capsys):
    e = messen([], halte_per_events=True)
    assert e["gesamt"]["halte"] == 0 and e["halte_messung"]["abrufe"] == 0
    monkeypatch.setattr(sm, "_gh", GhAttrappe(PRS[:2], events={1: sm.MessFehler("boom")}))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    assert sm.main(["--von", "2026-10-12", "--bis", "2026-10-22", "--halte-per-events", "--json"]) == 3
    e = json.loads(capsys.readouterr().out)
    assert e["gesamt"]["halte"] is None
    assert e["halte_messung"]["grund"] == "nicht messbar für 1 von 2 PRs"


ABRISS_ANTWORTEN = ["", " \n\t", "[{", '{"message":"HTTP 502"}', "null",
                     sm.MessFehler("HTTP 502 Bad Gateway")]


def antwort_oder_fehler(antwort):
    if isinstance(antwort, Exception):
        raise antwort
    return antwort


@pytest.mark.parametrize("antwort", ABRISS_ANTWORTEN)
def test_landungs_abriss_ist_nicht_messbar_auch_in_gesamt_und_ausgang(antwort):
    basis = GhAttrappe([])

    def gh(args):
        if "merged" in args:
            return antwort_oder_fehler(antwort)
        return basis(args)

    e = messen(gh=gh, ausgang=True, halte_per_events=True)
    assert e["gekuerzt"] is True and e["fenster"]["prs_geholt"] is None
    for w in e["wochen"] + [e["gesamt"]]:
        assert w["landungen"] is None and w["landungen_nicht_messbar"]
        assert w["marke_widerspricht_stellung"] is None
        assert w["rebase_summe"] is None and w["rebase_wiederholungen"] is None
        assert w["prs_mit_rebase"] is None and w["rebase_unlesbare_marken"] is None
        assert w["anteil_ticket"] is None and w["anteil_schlank_nach_stellung"] is None
        for gruppe in ("zweig", "marke", "stellung"):
            assert all(v is None for v in w[gruppe].values())
        assert w["halte"] is None
    for fenster in e["ausgang"]["zeitraeume"].values():
        assert fenster["prs"] is None and fenster["nicht_messbar"]
    t = sm.text(e)
    assert t.count("Landungen gesamt: nicht messbar") == 2
    assert "Landungen 0" not in t and "aus 0 gemergten PRs" not in t
    assert any("Landungen nicht messbar" in m for m in e["meldungen"])


def test_tatsaechliches_json_leer_belegt_null_fuer_alle_listen():
    e = messen([], halte_per_events=True, ausgang=True)
    assert e["gekuerzt"] is False and e["fenster"]["prs_geholt"] == 0
    for w in e["wochen"] + [e["gesamt"]]:
        assert w["landungen"] == 0 and w["landungen_nicht_messbar"] is None
        assert (w["rebase_summe"], w["rebase_wiederholungen"], w["prs_mit_rebase"]) == (0, 0, 0)
        assert w["halte"] == 0 and w["halte_nicht_messbar"] is None
    assert e["halte_offen_jetzt"] == {"anzahl": 0, "grund": {}}
    assert all(v["prs"] == 0 for v in e["ausgang"]["zeitraeume"].values())
    assert "Landungen gesamt:   0" in sm.text(e)


@pytest.mark.parametrize("antwort", ABRISS_ANTWORTEN)
def test_offen_snapshot_abriss_niemals_null_andere_kennzahlen_bleiben(antwort):
    basis = GhAttrappe(PRS)

    def gh(args):
        if "open" in args:
            return antwort_oder_fehler(antwort)
        return basis(args)

    e = messen(gh=gh, halte_per_events=True)
    assert e["halte_offen_jetzt"] is None and e["gekuerzt"] is True
    assert e["gesamt"]["landungen"] == 6 and e["gesamt"]["halte"] == 0
    assert e["gesamt"]["rebase_summe"] == 6
    assert any(m.startswith("FEHLT: offene Halte nicht lesbar (") for m in e["meldungen"])
    zeile = next(z for z in sm.text(e).splitlines() if z.startswith("Halte offen jetzt"))
    assert "nicht messbar" in zeile and "0 offene PRs" not in zeile


@pytest.mark.parametrize("antwort", ABRISS_ANTWORTEN)
@pytest.mark.parametrize("teilquelle", ["updated:2026-10-12..2026-10-22", "updated:>2026-10-22"])
def test_leere_oder_kaputte_halte_pr_quelle_entwertet_wochen(antwort, teilquelle):
    basis = GhAttrappe(PRS)

    def gh(args):
        if "--search" in args and args[args.index("--search") + 1] == teilquelle:
            return antwort_oder_fehler(antwort)
        return basis(args)

    e = messen(gh=gh, halte_per_events=True)
    for w in e["wochen"] + [e["gesamt"]]:
        assert w["halte"] is None and w["halte_grund"] is None and w["halte_nicht_messbar"]
    assert e["gesamt"]["landungen"] == 6 and e["gesamt"]["rebase_summe"] == 6
    assert e["gekuerzt"] is True
    assert "Halte: 0" not in sm.text(e)


@pytest.mark.parametrize("marken,anzahl", [
    (["rebase:abc"], 1), (["rebase:-1"], 1), (["rebase:2", "rebase:abc"], 1),
    (["rebase:abc", "rebase:-3"], 2), (["rebase:"], 1),
])
def test_unlesbare_rebase_marken_entwerten_nur_betroffene_rebase_zahlen(marken, anzahl):
    gueltig = [pr(1, "2026-10-12T08:00:00Z", "ticket/1-a", ["weg:schlank"]),
               pr(2, "2026-10-13T09:00:00Z", "ticket/2-b", ["rebase:3"]),
               pr(3, "2026-10-20T09:00:00Z", "ticket/3-c", ["rebase:2"])]
    kaputt = [dict(gueltig[0], labels=[{"name": n} for n in ["weg:schlank", *marken]]), *gueltig[1:]]
    vergleich = messen(gueltig, halte_per_events=True)
    e = messen(kaputt, halte_per_events=True)
    assert e["gekuerzt"] is True
    for w in [e["wochen"][0], e["gesamt"]]:
        assert w["rebase_summe"] is None
        assert w["rebase_wiederholungen"] is None and w["prs_mit_rebase"] is None
        assert w["rebase_unlesbare_marken"] == anzahl
        assert "%d unlesbare" % anzahl in w["rebase_nicht_messbar"]
    assert e["wochen"][1] == vergleich["wochen"][1]
    for w, v in zip(e["wochen"] + [e["gesamt"]], vergleich["wochen"] + [vergleich["gesamt"]]):
        assert {k: x for k, x in w.items() if "rebase" not in k} == {
            k: x for k, x in v.items() if "rebase" not in k}
    t = sm.text(e)
    assert t.count("Rebase:             nicht messbar") == 1
    assert "%d unlesbare rebase:<n>-Marken" % anzahl in t
    assert "zaehlt 0" not in " ".join(e["meldungen"])


def test_unlesbare_rebase_marken_mehrere_prs_und_wochen_werden_gezaehlt():
    prs = [pr(1, "2026-10-12T08:00:00Z", "ticket/1-a", ["rebase:abc", "rebase:-1"]),
           pr(2, "2026-10-13T09:00:00Z", "ticket/2-b", ["rebase:xyz"]),
           pr(3, "2026-10-20T09:00:00Z", "ticket/3-c", ["rebase:-2"])]
    e = messen(prs)
    assert [w["rebase_unlesbare_marken"] for w in e["wochen"]] == [3, 1]
    assert e["gesamt"]["rebase_unlesbare_marken"] == 4
    assert e["gesamt"]["rebase_summe"] is None
    assert "4 unlesbare" in sm.text(e)


@pytest.mark.parametrize("json_ausgabe", [False, True])
def test_main_landungs_abriss_liefert_wochen_und_bisherigen_fehlerexit(monkeypatch, capsys, json_ausgabe):
    monkeypatch.setattr(sm, "_gh", leer_gh)
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-12", "--bis", "2026-10-22"] + (["--json"] if json_ausgabe else [])
    assert sm.main(args) == 2
    ausgabe = capsys.readouterr()
    assert "kein JSON" in ausgabe.err
    if json_ausgabe:
        e = json.loads(ausgabe.out)
        assert e["gesamt"]["landungen"] is None
        assert all(w["landungen"] is None for w in e["wochen"])
    else:
        assert "Landungen gesamt: nicht messbar" in ausgabe.out


def test_main_rebase_unbekannt_exit_3_und_json_null(monkeypatch, capsys):
    monkeypatch.setattr(sm, "_gh", GhAttrappe([
        pr(1, "2026-10-12T08:00:00Z", "ticket/1-a", ["rebase:abc"])]))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    assert sm.main(["--von", "2026-10-12", "--bis", "2026-10-22", "--json"]) == 3
    e = json.loads(capsys.readouterr().out)
    assert e["gesamt"]["rebase_summe"] is None and e["gesamt"]["rebase_unlesbare_marken"] == 1
    assert e["gesamt"]["landungen"] == 1


@pytest.mark.parametrize("von,bis,anzahl", [
    ("2026-10-15", "2026-10-18", 1),  # Anfang angeschnitten: 13. fehlt, 16. zaehlt
    ("2026-10-12", "2026-10-15", 1),  # Ende angeschnitten: 13. zaehlt, 16. fehlt
    ("2026-10-14", "2026-10-22", 1),  # --von mitten in der Woche, zweite Woche ebenfalls partiell
])
def test_main_teilwochen_zeigen_nur_gezaehlte_spanne(monkeypatch, capsys, von, bis, anzahl):
    prs = [pr(1, "2026-10-13T10:00:00Z", "ticket/1-a"),
           pr(2, "2026-10-16T10:00:00Z", "ticket/2-b")]
    basis = GhAttrappe(prs)

    def gh(args):
        # Auch bei breiter Suchantwort muss mergedAt selbst auf das Fenster begrenzen.
        return json.dumps(prs) if "merged" in args else basis(args)

    monkeypatch.setattr(sm, "_gh", gh)
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", von] if von == "2026-10-14" else ["--von", von, "--bis", bis]
    heute = date(2026, 10, 22) if von == "2026-10-14" else date(2026, 10, 17)
    assert sm.main(args + ["--json"], heute=heute) == 0
    e = json.loads(capsys.readouterr().out)
    assert e["fenster"]["bis"] == bis
    w = e["wochen"][0]
    ende = min(bis, "2026-10-18")
    assert (w["von"], w["bis"], w["teilwoche"]) == (von, ende, True)
    assert w["landungen"] == anzahl and e["gesamt"]["landungen"] == anzahl
    assert w["laufend"] == (date.fromisoformat(ende) >= heute)
    assert sm.main(args, heute=heute) == 0
    t = capsys.readouterr().out
    assert "2026-W42 (%s..%s, Teilwoche)" % (von, ende) in t
    assert "aus %d gemergten PRs im Zeitraum %s..%s" % (anzahl, von, ende) in t
    assert "gemergten PRs der Woche" not in t
    assert "2026-W42 (2026-10-12..2026-10-18)" not in t
    if bis == "2026-10-15":
        assert " - laufend" not in t  # Kalenderwoche laeuft noch, gezaehltes Fenster nicht.


def test_volle_woche_bleibt_voll_und_laufende_woche_wird_teilwoche():
    e = messen()
    w42, w43 = e["wochen"]
    assert (w42["von"], w42["bis"], w42["teilwoche"]) == ("2026-10-12", "2026-10-18", False)
    assert (w43["von"], w43["bis"], w43["teilwoche"]) == ("2026-10-19", "2026-10-22", True)
    t = sm.text(e)
    assert "2026-W42 (2026-10-12..2026-10-18)\n" in t
    assert "2026-W43 (2026-10-19..2026-10-22, Teilwoche) - laufend" in t


def test_teilwoche_auch_bei_landungs_abriss_sichtbar():
    e = sm.messen(date(2026, 10, 15), date(2026, 10, 18), gh=leer_gh,
                  git=lambda args, cwd=None: "", lesen=lesen_fest({}), heute=date(2026, 10, 22))
    t = sm.text(e)
    assert "2026-W42 (2026-10-15..2026-10-18, Teilwoche)" in t
    assert "Landungen gesamt: nicht messbar" in t


def test_scripts_zeilen_unlesbare_datei_ist_untergrenze_in_der_zeile(tmp_path, monkeypatch):
    lesbar = tmp_path / "scripts" / "a.py"
    unlesbar = tmp_path / "scripts" / "b.py"
    lesbar.parent.mkdir()
    lesbar.write_bytes(b"x\ny\n")
    unlesbar.write_bytes(b"z\n")
    original = sm.Path.read_bytes

    def read_bytes(pfad):
        if pfad == unlesbar:
            raise PermissionError("Test: Datei nicht lesbar")
        return original(pfad)

    monkeypatch.setattr(sm.Path, "read_bytes", read_bytes)
    e = messen([], wurzel=tmp_path, git=lambda args, cwd=None: "scripts/a.py\nscripts/b.py\n")
    assert e["scripts"]["zeilen"] == 2 and e["scripts"]["fehlend"] == ["scripts/b.py"]
    assert e["gekuerzt"] is True                            # unvollstaendig => Exit 3 (kein stiller 0-Lauf)
    zeile = next(z for z in sm.text(e).splitlines() if z.startswith("scripts/-Zeilen:"))
    assert "scripts/-Zeilen: 2" in zeile
    assert "Untergrenze — 1 Datei(en) unlesbar" in zeile


def test_main_unlesbare_scripts_datei_exit_3(monkeypatch, capsys):
    monkeypatch.setattr(sm, "_gh", GhAttrappe([]))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "scripts/schlank_messung.py\n")
    original = sm.Path.read_bytes

    def read_bytes(pfad):
        if str(pfad).replace("\\", "/").endswith("schlank_messung.py"):
            raise PermissionError("Test: Datei nicht lesbar")
        return original(pfad)

    monkeypatch.setattr(sm.Path, "read_bytes", read_bytes)
    args = ["--von", "2026-10-12", "--bis", "2026-10-22"]
    assert sm.main(args) == 3
    assert "Untergrenze — 1 Datei(en) unlesbar" in capsys.readouterr().out


@pytest.mark.parametrize("anzahl", [0, 2, 3])
def test_offen_snapshot_nur_mit_beleg_gekuerzt_und_exit(monkeypatch, capsys, anzahl):
    # Genau --limit (2) offene Halte OHNE Beleg ist vollstaendig (Exit 0); der Beleg (Anfrage
    # limit+1 voll) gilt erst ab 3 Treffern (Befund 2).
    offen = [{"number": n, "labels": [{"name": "wartet-auf-hans"}]} for n in range(anzahl)]
    monkeypatch.setattr(sm, "_gh", GhAttrappe([], offen=offen))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-15", "--bis", "2026-10-18", "--limit", "2"]
    exitcode = 3 if anzahl > 2 else 0
    assert sm.main(args) == exitcode
    zeile = next(z for z in capsys.readouterr().out.splitlines() if z.startswith("Halte offen jetzt"))
    assert "%d offene PRs" % anzahl in zeile
    assert ("Beleg fuer mehr als --limit 2" in zeile) == (exitcode == 3)
    assert sm.main(args + ["--json"]) == exitcode
    e = json.loads(capsys.readouterr().out)
    assert e["halte_offen_jetzt"]["anzahl"] == anzahl
    assert e["gekuerzt"] == (exitcode == 3)

def test_genau_limit_treffer_am_einzeltag_ist_vollstaendig_exit_0(monkeypatch, capsys):
    # Befund 2: genau --limit Treffer eines Tages OHNE Beleg fuer mehr = vollstaendige Zahl, Exit 0.
    viele = [pr(i, "2026-10-20T10:00:00Z", "welle/a/b%d" % i) for i in range(4)]
    monkeypatch.setattr(sm, "_gh", GhAttrappe(viele))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-20", "--bis", "2026-10-20", "--limit", "4", "--json"]
    assert sm.main(args, heute=date(2026, 10, 22)) == 0
    e = json.loads(capsys.readouterr().out)
    assert e["gekuerzt"] is False and e["gesamt"]["landungen"] == 4
    assert not any(m.startswith("GEKUERZT") for m in e["meldungen"])
    e2 = messen(viele, limit=4)
    assert e2["gekuerzt"] is False and e2["anteile_gekuerzt"] is False


def test_echter_kuerzungsbeleg_am_einzeltag_exit_3(monkeypatch, capsys):
    # Befund 2: volle Anfragezahl (limit+1) zurueck = Beleg fuer weitere Treffer => gekuerzt, Exit 3.
    viele = [pr(i, "2026-10-20T10:00:00Z", "welle/a/b%d" % i) for i in range(5)]
    monkeypatch.setattr(sm, "_gh", GhAttrappe(viele))
    monkeypatch.setattr(sm, "_git", lambda args, cwd=None: "")
    args = ["--von", "2026-10-20", "--bis", "2026-10-20", "--limit", "4", "--json"]
    assert sm.main(args, heute=date(2026, 10, 22)) == 3
    e = json.loads(capsys.readouterr().out)
    assert e["gekuerzt"] is True and e["gesamt"]["landungen"] == 5
    assert any(m.startswith("GEKUERZT: Tag 2026-10-20") and "Anfrage voll" in m
               for m in e["meldungen"])


def test_gekuerzte_pr_quelle_anteile_nicht_belastbar_nicht_untengrenze():
    # Befund 4: bei gekuerzter PR-Quelle sind Anteile nicht belastbar (koennen ueber- wie
    # unterschreiten), also NICHT als Untergrenze ausgewiesen.
    viele = [pr(i, "2026-10-20T10:00:00Z", "welle/a/b%d" % i) for i in range(6)]
    e = messen(viele, limit=4)
    assert e["gekuerzt"] is True and e["anteile_gekuerzt"] is True
    t = sm.text(e)
    anteilzeilen = [z for z in t.splitlines() if "-> Anteil" in z]
    assert anteilzeilen
    for z in anteilzeilen:
        # "-" = kein Nenner (leere Woche); sonst ausdruecklich nicht belastbar (Befund 4).
        assert ("(nicht belastbar: Stichprobe gekuerzt)" in z
                or "Anteil ticket -" in z or "Anteil schlank nach Stellung -" in z), z
        assert "Untergrenze" not in z, z
    assert "0 % (nicht belastbar: Stichprobe gekuerzt)" in t
    assert "Anteile sind bei gekuerzter PR-Quelle dagegen nicht belastbar" in t


def test_unkuerzte_quelle_anteile_bleiben_sauber():
    e = messen()
    assert e["anteile_gekuerzt"] is False
    t = sm.text(e)
    assert "nicht belastbar" not in t
