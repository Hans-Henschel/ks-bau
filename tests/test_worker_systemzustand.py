# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W6-E1: Tests fuer scripts/worker_systemzustand.py (Beispiele 1-12 des Plans).

Kein Netz, kein Docker, kein Modell, kein Kindprozess: die vier Nahtstellen der Klasse `Aussen`
(`_prozess`, `_http`, `gh`, `plattenplatz`) und `jetzt` werden in `FakeAussen` ersetzt; alles darueber
(Kommandozeilen, Parser, Regeln, Schluessel) laeuft echt. Die Standard-Welt ist aus aufgezeichneten,
gekuerzten Antworten gebaut (tests/fixtures/worker_systemzustand/, aufgenommen am 2026-11-14)."""
import datetime
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402
import worker_systemzustand as wz  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402

FIX = _REPO / "tests" / "fixtures" / "worker_systemzustand"
UTC = datetime.timezone.utc
JETZT = datetime.datetime(2026, 11, 14, 21, 0, tzinfo=UTC)
FENSTER_S = 26 * 3600
ANZAHL = FENSTER_S // 15           # Messungen je Ziel im Fenster (Intervall 15 s)
NAMEN = list(wz.ERWARTETE_BEHAELTER)
REDIS = "ks-langfuse-redis-1"
SCHLUESSEL_REDIS = ("0", "dienst-aus", "docker:ks-langfuse-redis-1|beendet")
GH_403 = ("ABBRUCH: `gh api` fehlgeschlagen: gh: This API operation needs the \"admin:org\" scope. (HTTP 403) "
          "Nichts angelegt.")
GH_504 = "ABBRUCH: `gh api` fehlgeschlagen: gh: Gateway Timeout (HTTP 504) Nichts angelegt."


def _fix(name):
    return (FIX / name).read_text(encoding="utf-8")


def ts(dt):
    return int(dt.timestamp())


def minuten_raster(jetzt, stunden=26.0):
    ende = ts(jetzt) // 60 * 60
    return ende - round(stunden * 3600) // 60 * 60, ende


def werte(jetzt, nullen=(), fehlend=(), stunden=26.0):
    """query_range-Werte je Minute: "0" in den Zeitraeumen `nullen` (von, bis, beide eingeschlossen), Punkte in
    `fehlend` (Zeitraeume) gar nicht vorhanden (PC aus)."""
    start, ende = minuten_raster(jetzt, stunden)
    erg = []
    for t in range(start, ende + 1, 60):
        if any(ts(a) <= t <= ts(b) for a, b in fehlend):
            continue
        erg.append([t, "0" if any(ts(a) <= t <= ts(b) for a, b in nullen) else "1"])
    return erg


def dt(text):
    return datetime.datetime.fromisoformat(text).replace(tzinfo=UTC)


def _z(zeit):
    """Zeit in der festen Form der PowerShell-Abfrage `JJJJ-MM-TTThh:mm:ssZ`."""
    return zeit.strftime("%Y-%m-%dT%H:%M:%SZ")


class Welt:
    """Was die Aussenwelt gerade antwortet; Standard = alles gesund."""

    def __init__(self, jetzt=JETZT):
        self.jetzt = jetzt
        self.docker = [json.loads(z) for z in _fix("docker_ps.jsonl").splitlines()]
        self.docker_fehler = None
        self.prozess_fehler = None           # (Programm, Ausnahme) fuer docker oder sc.exe
        self.start = {n: "2026-11-10T08:00:00.123456789Z" for n in NAMEN}
        self.http = {url: (200, 0.05) for _d, url, _b in wz.ADRESSEN}
        self.konfig = json.loads(_fix("prom_config.yaml"))["data"]
        self.prom_aus = False
        self.prom_http_fehler = set()       # Pfade, die HTTP 500 liefern
        self.prom_roh = None                # feste Roh-`data` fuer alle Abfragen (kaputte Antworten)
        self.anzahl = {j: float(ANZAHL) for j in ("prometheus", "otelcol", "windows")}
        self.oben = dict(self.anzahl)
        self.q99 = {"prometheus": 0.2, "otelcol": 0.1, "windows": 1.9}
        self.range = {j: werte(jetzt) for j in self.anzahl}
        self.frei = {"C:": 0.43, "X:": 0.27}
        self.lokal_frei = {"C:": 0.43, "X:": 0.27}
        self.sc = _fix("sc_query.txt")
        self.sc_fehler = None
        self.runner_repo = _fix("runners_repo.json")
        self.runner_org = json.dumps({"total_count": 5, "runners": [
            {"name": "ks-org-%d" % i, "status": "online", "busy": False} for i in range(1, 6)]})
        self.gh_fehler = {}        # "repos"/"orgs" -> SystemExit-Text
        # W6b: PowerShell-Antwort zu den Windows-Aufgaben (Standard: PO-Sicherung vor 20 min mit 0, Anmeldung vor 5 h)
        self.anmeldung = jetzt - datetime.timedelta(hours=5)
        self.aufgaben = {"PO-Ablage-Sicherung": self.po_eintrag()}
        self.ps_roh = None                   # feste Roh-Ausgabe (kaputte Antworten)
        self.ps_exit = 0
        self.ps_fehler = None                # Ausnahme beim Prozessstart

    def po_eintrag(self, **felder):
        e = {"name": "PO-Ablage-Sicherung", "status": "ok", "zustand": "Ready", "aktiv": True, "batterie_sperre": True,
             "letzte": _z(self.jetzt - datetime.timedelta(minutes=20)), "ergebnis": 0, "fehler": None}
        e.update(felder)
        return e

    def po(self, **felder):
        self.aufgaben["PO-Ablage-Sicherung"] = self.po_eintrag(**felder)

    def ps_ausgabe(self):
        if self.ps_roh is not None:
            return self.ps_roh
        return json.dumps({"anmeldung": None if self.anmeldung is None else _z(self.anmeldung),
                           "aufgaben": list(self.aufgaben.values())})

    def behaelter(self, name, **felder):
        for d in self.docker:
            if d["Names"] == name:
                d.update(felder)

    def entferne_behaelter(self, name):
        self.docker = [d for d in self.docker if d["Names"] != name]

    def sc_zustand(self, runner, code, wort):
        bloecke = self.sc.replace("\r\n", "\n").split("\n\n")
        for i, b in enumerate(bloecke):
            if b.strip().splitlines()[0].endswith("." + runner):
                bloecke[i] = b.replace("4  RUNNING", "%d  %s" % (code, wort))
        self.sc = "\n\n".join(bloecke)

    def laufwerk_gb(self):
        return {"C:": 2_000_000_000_000, "X:": 8_000_000_000_000}


class FakeAussen(wz.Aussen):
    def __init__(self, welt):
        self.welt = welt
        self.aufrufe = []

    def jetzt(self):
        return self.welt.jetzt

    def cockpit_daten(self):
        # Bestehende Routine-Welt: gesunder Dateieingang ohne echte Ablage.
        return {"ausgabeort": True, "index": {"sammler_lauf_um": self.welt.jetzt.isoformat()},
                "quellen": {"test": {"erzeugt_um": self.welt.jetzt.isoformat()}}}

    # -- Nahtstellen --------------------------------------------------------
    def _prozess(self, argv, zeit):
        self.aufrufe.append(("prozess", list(argv)))
        w = self.welt
        if argv[0] == "schtasks":
            return subprocess.CompletedProcess(argv, 0, "vorhanden", "")
        if w.prozess_fehler is not None and argv[0] == w.prozess_fehler[0]:
            raise w.prozess_fehler[1]
        if argv[0] == "powershell.exe":
            if w.ps_fehler is not None:
                raise w.ps_fehler
            return subprocess.CompletedProcess(argv, w.ps_exit, w.ps_ausgabe(), "Fehlertext" if w.ps_exit else "")
        if argv[0] == "docker":
            if w.docker_fehler is not None:
                raise w.docker_fehler
            if argv[1] == "ps":
                return subprocess.CompletedProcess(argv, 0, "\n".join(json.dumps(d) for d in w.docker) + "\n", "")
            namen = [n for n in argv[4:]]
            return subprocess.CompletedProcess(argv, 0, "".join("/%s|%s\n" % (n, w.start[n]) for n in namen), "")
        if w.sc_fehler is not None:
            raise w.sc_fehler
        return subprocess.CompletedProcess(argv, 0, w.sc, "")

    def _http(self, methode, url, zeit, body=False):
        self.aufrufe.append(("http", methode, url))
        if methode != "GET":
            raise ValueError(methode)
        w = self.welt
        if url.startswith(wz.PROMETHEUS_URL) and "/api/v1/" in url:
            return self._prom(url) if not w.prom_aus else self._verweigert()
        antwort = w.http[url]
        if isinstance(antwort, BaseException):
            raise antwort
        return antwort[0], b"", antwort[1]

    @staticmethod
    def _verweigert():
        raise ConnectionRefusedError(10061, "Verbindung verweigert")

    def _prom(self, url):
        teile = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(teile.query)
        w = self.welt
        pfad = teile.path.rsplit("/api/v1/", 1)[1]

        def antwort(data):
            return 200, json.dumps({"status": "success", "data": data}).encode(), 0.01

        def metrik(k, schluessel="job"):
            wert, _, inst = k.partition("@")          # "otelcol@a" = Job otelcol, instance a
            return {schluessel: wert, **({"instance": inst} if inst else {})}

        def vektor(feld, schluessel="job"):
            if w.prom_roh is not None:
                return antwort(w.prom_roh)
            return antwort({"resultType": "vector", "result": [
                {"metric": metrik(k, schluessel), "value": [0, str(v)]} for k, v in feld.items()]})
        if pfad in w.prom_http_fehler:
            return 500, b"", 0.01
        if pfad == "status/config":
            return antwort(w.konfig)
        frage = q["query"][0]
        if pfad == "query_range":
            assert frage == "min_over_time(up[1m])" and q["step"] == ["60"]
            if w.prom_roh is not None:
                return antwort(w.prom_roh)
            return antwort({"resultType": "matrix", "result": [
                {"metric": metrik(j), "values": v} for j, v in w.range.items()]})
        if frage.startswith("count_over_time(up"):
            return vektor(w.anzahl)
        if frage.startswith("sum_over_time(up"):
            return vektor(w.oben)
        if frage.startswith("quantile_over_time(0.99"):
            return vektor(w.q99)
        gb = w.laufwerk_gb()
        if "disk_free_bytes" in frage:
            return vektor({lw: w.frei[lw] * gb[lw] for lw in w.frei}, "volume")
        if "disk_size_bytes" in frage:
            return vektor({lw: gb[lw] for lw in w.frei}, "volume")
        raise AssertionError("unbekannte Abfrage " + frage)

    def gh(self, *args):
        self.aufrufe.append(("gh", args))
        if len(args) != 2 or args[0] != "api":
            raise ValueError(args)
        art = "repos" if args[1].startswith("repos/") else "orgs"
        if art in self.welt.gh_fehler:
            raise SystemExit(self.welt.gh_fehler[art])
        return self.welt.runner_repo if art == "repos" else self.welt.runner_org

    def plattenplatz(self, laufwerk):
        self.aufrufe.append(("platz", laufwerk))
        gesamt = self.welt.laufwerk_gb()[laufwerk]
        return gesamt, round(gesamt * self.welt.lokal_frei[laufwerk])


def lauf(welt, **kw):
    """Die Attrappen-Welt liefert die Platten C: und X:; die echte Liste folgt dem System-Ort des
    Test-Rechners (#3544). Deshalb gilt sie hier fest je Lauf, unabhaengig von `monkeypatch.undo()`
    der Tests und auch fuer Aufrufer aus anderen Testdateien."""
    a = FakeAussen(welt)
    echt = wz.LAUFWERKE
    wz.LAUFWERKE = ("C:", PROBE_LAUFWERK)
    try:
        return wz.lauf(a, **kw), a
    finally:
        wz.LAUFWERKE = echt


def melden(b, grund=None):
    return [m for m in b["melden"] if grund is None or m["grund"] == grund]


def details(b, grund=None):
    return [m["detail"] for m in melden(b, grund)]


def warnungen(b):
    return [w["text"] for w in b["warnungen"]]


def test_1_alles_gesund_und_starter_nimmt_es_an():
    b, _ = lauf(Welt())
    assert b["melden"] == [] and b["uebersprungen"] == [] and b["geraeumt"] == []
    assert b["zaehlung"]["dienste_gestoert"] == 0 and b["zaehlung"]["dienste_ok"] > 0
    assert b["routine"] == "systemzustand" and b["fenster"]["stunden"] == 26.0
    assert warnungen(b) == []
    ws.pruefe_ergebnis(b)                        # Vertrag des Starters
    json.dumps(b)
    assert ws.neue_faelle(b["melden"], set()) == []     # keine neue Stoerung = keine Marke


def test_2_behaelter_gestoppt_und_zustandswechsel():
    w = Welt()
    w.behaelter(REDIS, State="exited", HealthStatus="none", Status="Exited (0) 2 minutes ago")
    b, _ = lauf(w)
    assert [(str(m["nr"]), m["grund"], m["detail"]) for m in b["melden"]] == [SCHLUESSEL_REDIS]
    assert "beendet" in b["melden"][0]["text"] and "Exited (0)" in b["melden"][0]["text"]
    w2 = Welt()
    w2.behaelter(REDIS, State="running", HealthStatus="unhealthy", Status="Up 5 minutes (unhealthy)")
    b2, _ = lauf(w2)
    assert details(b2) == ["docker:ks-langfuse-redis-1|unhealthy"]
    assert ws.neue_faelle(b2["melden"], {SCHLUESSEL_REDIS}) == b2["melden"]       # Zustandswechsel = neu


def test_2b_health_aus_status_text_wenn_feld_fehlt_und_andere_zustaende():
    w = Welt()
    w.behaelter(REDIS, State="running", Status="Up 1 hour (unhealthy)")
    del [d for d in w.docker if d["Names"] == REDIS][0]["HealthStatus"]
    assert details(lauf(w)[0]) == ["docker:ks-langfuse-redis-1|unhealthy"]
    w = Welt()
    w.behaelter(REDIS, State="restarting", Status="Restarting (1) 5 seconds ago")
    w.behaelter("ks-langfuse-minio-1", State="paused", Status="Up 1 hour (Paused)")
    assert sorted(details(lauf(w)[0])) == ["docker:ks-langfuse-minio-1|pausiert", "docker:ks-langfuse-redis-1|startet-neu"]


def test_3_behaelter_fehlt_ganz_und_zusatz_behaelter_ist_warnung():
    w = Welt()
    w.entferne_behaelter(REDIS)
    b, _ = lauf(w)
    assert [(m["grund"], m["detail"]) for m in b["melden"]] == [("dienst-fehlt", "docker:ks-langfuse-redis-1")]
    w = Welt()
    extra = dict(w.docker[0], Names="ks-langfuse-neu-1")
    w.docker.append(extra)
    b, _ = lauf(w)
    assert b["melden"] == [] and any("ks-langfuse-neu-1" in t for t in warnungen(b))


def test_4_adresse_antwortet_nicht_oder_falsch():
    w = Welt()
    w.http["http://127.0.0.1:3100/api/public/health"] = ConnectionRefusedError(10061, "x")
    w.http["http://127.0.0.1:3000/api/health"] = (503, 0.1)
    b, _ = lauf(w)
    assert [(m["grund"], m["detail"]) for m in b["melden"]] == [("antwortet-nicht", "langfuse-web"),
                                                                ("antwort-fehler", "grafana|503")]
    assert "Verbindung verweigert" in b["melden"][0]["text"]
    w.http["http://127.0.0.1:3000/api/health"] = TimeoutError()
    b, _ = lauf(w)
    assert "Zeitgrenze" in b["melden"][1]["text"] and b["melden"][1]["detail"] == "grafana"


def test_4b_behaelter_aus_dann_keine_doppelte_meldung_derselben_ursache():
    w = Welt()
    w.behaelter("ks-langfuse-langfuse-web-1", State="exited", HealthStatus="none", Status="Exited (1) now")
    w.http["http://127.0.0.1:3100/api/public/health"] = ConnectionRefusedError()
    b, _ = lauf(w)
    assert details(b) == ["docker:ks-langfuse-langfuse-web-1|beendet"]
    assert {"nr": 0, "grund": "folge-von-dienst-aus", "detail": "langfuse-web", "zeit": ""} in b["uebersprungen"]


def test_5_langsam_aber_da():
    w = Welt()
    w.http["http://127.0.0.1:9090/-/ready"] = (200, 3.1)
    b, _ = lauf(w)
    assert [(m["grund"], m["detail"], m["wert"]) for m in b["melden"]] == [("langsam", "prometheus", 3.1)]
    assert "3.1 s" in b["melden"][0]["text"]
    w.http["http://127.0.0.1:9090/-/ready"] = (200, 1.9)
    assert lauf(w)[0]["melden"] == []


def test_6_ausfall_im_verlauf_nachbildung_otelcol():
    w = Welt()
    ausfall = (dt("2026-11-14T13:05"), dt("2026-11-14T16:40"))      # 216 Minuten = 3,6 Stunden
    w.range["otelcol"] = werte(w.jetzt, nullen=[ausfall])
    w.oben["otelcol"] = w.anzahl["otelcol"] - 216 * 4
    b, _ = lauf(w)
    (m,) = melden(b)
    assert (m["nr"], m["grund"], m["detail"]) == (0, "ausfall-im-verlauf", "otelcol|bis 2026-11-14T16:40")
    assert m["abschnitte"] == [{"von": "2026-11-14T13:05", "bis": "2026-11-14T16:40", "minuten": 216}]
    assert m["summe_sekunden"] == 216 * 60 and m["einzelne_aussetzer"] == 0
    assert "16:40" in m["text"] and "216 Minuten" in m["text"]


def test_6_unter_der_schwelle_nur_zaehlung_und_zweiter_ausfall_ist_neu():
    w = Welt()
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T13:00"), dt("2026-11-14T13:05"))])
    w.oben["otelcol"] = w.anzahl["otelcol"] - 6 * 4                # 6 Minuten
    b, _ = lauf(w)
    assert b["melden"] == [] and b["zaehlung"]["ausfall_unter_schwelle"] == 1
    erster = (dt("2026-11-14T13:05"), dt("2026-11-14T16:40"))
    zweiter = (dt("2026-11-14T19:00"), dt("2026-11-14T19:30"))
    w.range["otelcol"] = werte(w.jetzt, nullen=[erster, zweiter])
    w.oben["otelcol"] = w.anzahl["otelcol"] - (216 + 31) * 4
    b, _ = lauf(w)
    assert details(b) == ["otelcol|bis 2026-11-14T16:40", "otelcol|bis 2026-11-14T19:30"]
    bekannt = {("0", "ausfall-im-verlauf", "otelcol|bis 2026-11-14T16:40")}
    assert [m["detail"] for m in ws.neue_faelle(b["melden"], bekannt)] == ["otelcol|bis 2026-11-14T19:30"]


def test_6_hoechstens_die_drei_juengsten_abschnitte():
    w = Welt()
    zeiten = [(dt("2026-11-14T%02d:00" % h), dt("2026-11-14T%02d:09" % h)) for h in (8, 10, 12, 14, 16)]
    w.range["otelcol"] = werte(w.jetzt, nullen=zeiten)
    w.oben["otelcol"] = w.anzahl["otelcol"] - 50 * 4
    b, _ = lauf(w)
    assert details(b) == ["otelcol|bis 2026-11-14T%02d:09" % h for h in (12, 14, 16)]
    assert all(m["weitere_abschnitte"] == 2 for m in b["melden"])


def test_6_fenster_ohne_messpunkte_ist_kein_ausfall():
    w = Welt()
    w.range["otelcol"] = []
    w.anzahl.pop("otelcol")
    w.oben.pop("otelcol")
    b, _ = lauf(w)
    assert b["melden"] == []
    assert any("otelcol: nicht messbar: keine Messpunkte" in t for t in warnungen(b))
    w = Welt()                     # PC zwischendurch aus: fehlende Punkte sind keine Nullen und trennen Abschnitte
    aus = (dt("2026-11-14T10:00"), dt("2026-11-14T12:00"))
    w.range["windows"] = werte(w.jetzt, fehlend=[aus])
    w.anzahl["windows"] -= 121 * 4
    w.oben["windows"] = w.anzahl["windows"]
    assert lauf(w)[0]["melden"] == []
    assert wz.abschnitte_aus_werten([[0, "0"], [60, "0"], [180, "0"], [240, "0"]])[0]["minuten"] == 2
    assert len(wz.abschnitte_aus_werten([[0, "0"], [60, "0"], [180, "0"], [240, "0"]])) == 2


def test_6a_viele_kurze_aussetzer_ein_fall_der_bleibt_und_wiederkehrt():
    def tag(n):
        w = Welt()
        einzeln = [(dt("2026-11-14T08:00") + datetime.timedelta(minutes=5 * i),) * 2 for i in range(n)]
        w.range["windows"] = werte(w.jetzt, nullen=einzeln)
        w.oben["windows"] = w.anzahl["windows"] - n * 4          # n Minuten voll ausgefallen (4 Messungen je Minute)
        return lauf(w)[0]
    t1 = tag(12)
    (m,) = melden(t1)
    assert (m["grund"], m["detail"], m["abschnitte"], m["einzelne_aussetzer"]) == \
        ("ausfall-im-verlauf", "windows|aussetzer", [], 12)
    assert m["summe_sekunden"] == 720
    bekannt = {ws._fall_schluessel(f) for f in t1["melden"]}
    t2 = tag(11)
    assert details(t2) == ["windows|aussetzer"] and ws.neue_faelle(t2["melden"], bekannt) == []
    t3 = tag(9)
    assert t3["melden"] == []                       # 540 s unter der Schwelle
    assert len(ws.neue_faelle(tag(12)["melden"], set())) == 1     # nach einem Lauf ohne Fall ist er wieder neu


def test_6b_ausfall_laenger_als_das_fenster_dann_wiederherstellung():
    def lauf_am(jetzt, nullen):
        w = Welt(jetzt)
        w.range["otelcol"] = werte(jetzt, nullen=nullen)
        w.oben["otelcol"] = max(0.0, w.anzahl["otelcol"] - sum(1 for t, v in w.range["otelcol"] if v == "0") * 4)
        return lauf(w)[0]
    seit_40h = [(dt("2026-11-13T00:00"), dt("2026-11-17T07:10"))]
    tag1 = lauf_am(dt("2026-11-14T16:00"), [(dt("2026-11-13T00:00"), dt("2026-11-14T16:00"))])
    assert details(tag1) == ["otelcol|laufend"] and tag1["melden"][0]["abschnitte"][0]["minuten"] == 26 * 60 + 1
    bekannt = {ws._fall_schluessel(f) for f in tag1["melden"]}
    tag2 = lauf_am(dt("2026-11-15T16:00"), [(dt("2026-11-13T00:00"), dt("2026-11-15T16:00"))])
    assert details(tag2) == ["otelcol|laufend"] and ws.neue_faelle(tag2["melden"], bekannt) == []
    tag3 = lauf_am(dt("2026-11-17T12:11"), seit_40h)
    assert details(tag3) == ["otelcol|bis 2026-11-17T07:10"]
    assert len(ws.neue_faelle(tag3["melden"], bekannt)) == 1        # einmal "geaendert, Ausfall beendet"
    bekannt3 = {ws._fall_schluessel(f) for f in tag3["melden"]}
    tag4 = lauf_am(dt("2026-11-18T06:30"), seit_40h)                # Ende noch im Fenster, gleiches Gitter
    assert details(tag4) == ["otelcol|bis 2026-11-17T07:10"] and ws.neue_faelle(tag4["melden"], bekannt3) == []
    neu = lauf_am(dt("2026-11-18T06:30"), seit_40h + [(dt("2026-11-18T03:00"), dt("2026-11-18T04:20"))])
    assert [m["detail"] for m in ws.neue_faelle(neu["melden"], bekannt3)] == ["otelcol|bis 2026-11-18T04:20"]


def test_7_messung_am_zeitlimit_wird_aus_prometheus_gelesen():
    w = Welt()
    w.q99["windows"] = 10.0
    b, _ = lauf(w)
    (m,) = melden(b)
    assert (m["grund"], m["detail"], m["wert"], m["grenze"]) == ("messung-am-limit", "windows", 10.0, 10.0)
    assert "10.0 s" in m["text"] and "10 s" in m["text"]
    w.q99["windows"] = 7.9
    assert lauf(w)[0]["melden"] == []
    w.konfig = {"yaml": w.konfig["yaml"].replace("scrape_timeout: 10s", "scrape_timeout: 20s")}
    w.q99["windows"] = 10.0                          # 10 s von 20 s erlaubten: kein Fall, weil das Limit aus Prometheus kommt
    assert lauf(w)[0]["melden"] == []
    w.q99["windows"] = 16.0
    assert details(lauf(w)[0]) == ["windows"]


def test_8_platte_knapp_stufen_und_lokaler_rueckfall():
    w = Welt()
    w.frei["X:"] = 0.12
    (m,) = melden(lauf(w)[0])
    assert (m["grund"], m["detail"], m["stufe"], m["quelle"], m["wert"]) == ("platte", "X:|hinweis", "hinweis", "prometheus", 12.0)
    w.frei["X:"] = 0.04
    b, _ = lauf(w)
    assert details(b) == ["X:|dringend"]
    assert len(ws.neue_faelle(b["melden"], {("0", "platte", "X:|hinweis")})) == 1      # neu, auch wenn "hinweis" bekannt war
    w.frei["X:"] = 0.27
    assert lauf(w)[0]["melden"] == []
    w = Welt()
    w.prom_aus = True
    w.lokal_frei["X:"] = 0.12
    b, a = lauf(w)
    (m,) = melden(b, "platte")
    assert m["quelle"] == "lokal" and m["detail"] == "X:|hinweis"
    assert ("platz", "X:") in a.aufrufe
    assert any("Prometheus: nicht messbar" in t for t in warnungen(b))


def test_9_runner_widerspruch_und_zustandswechsel():
    w = Welt()
    w.runner_repo = json.dumps({"runners": [{"name": n, "status": "offline" if n == "ks-pc-3" else "online"}
                                            for n in ("ks-pc", "ks-pc-2", "ks-pc-3", "ks-pc-4", "ks-pc-gate")]})
    (m,) = melden(lauf(w)[0])
    assert (m["grund"], m["detail"]) == ("runner", "ks-pc-3|github-offline")
    assert "Dienst läuft, GitHub sieht ihn offline" in m["text"]
    w2 = Welt()
    w2.sc_zustand("ks-pc-3", 1, "STOPPED")
    (m2,) = melden(lauf(w2)[0])
    assert m2["detail"] == "ks-pc-3|dienst-gestoppt"
    w.sc_zustand("ks-pc-3", 1, "STOPPED")
    (m3,) = melden(lauf(w)[0])
    assert m3["detail"] == "ks-pc-3|beides"
    assert ws.neue_faelle([m2], {("0", "runner", "ks-pc-3|github-offline")}) == [m2]       # Wechsel = neu
    w4 = Welt()
    w4.sc_zustand("ks-org-2", 1, "STOPPED")                    # Organisations-Runner: lokaler Dienst zaehlt
    assert details(lauf(w4)[0]) == ["ks-org-2|dienst-gestoppt"]


def test_10_nicht_messbar_ist_nie_null():
    w = Welt()
    w.gh_fehler["orgs"] = GH_403
    b, _ = lauf(w)
    assert b["melden"] == []
    assert ("Organisations-Runner: nicht messbar (403, Recht admin:org fehlt); lokal laufen 5 von 5 Diensten `ks-org-*`"
            in warnungen(b))
    assert b["zaehlung"]["nicht_messbar"] == 1
    w = Welt()
    w.gh_fehler.update(repos=GH_504, orgs=GH_403)               # beide SystemExit einzeln gefangen
    b, a = lauf(w)
    assert any("Repo-Runner: nicht messbar (504)" in t for t in warnungen(b))
    assert any("Organisations-Runner: nicht messbar (403" in t for t in warnungen(b))
    assert len([x for x in a.aufrufe if x[0] == "gh"]) == 2
    w = Welt()
    w.docker_fehler = FileNotFoundError("docker")
    w.sc_fehler = subprocess.TimeoutExpired("sc", 10)
    b, _ = lauf(w)
    assert "Docker: nicht messbar (docker nicht ausführbar)" in warnungen(b)
    assert "Windows-Dienste: nicht messbar (Zeitgrenze 10 s)" in warnungen(b)
    assert b["zaehlung"]["dienste_ok"] > 0          # die anderen Pruefungen liefen weiter
    assert not any(m["grund"] in ("dienst-aus", "dienst-fehlt") for m in b["melden"])


def test_10b_prometheus_aus_ist_warnung_und_kein_fall_ausser_p2():
    w = Welt()
    w.prom_aus = True
    w.http["http://127.0.0.1:9090/-/ready"] = ConnectionRefusedError()
    b, _ = lauf(w)
    assert details(b) == ["prometheus"]                              # P2 meldet den Ausfall selbst
    assert any(t.startswith("Prometheus: nicht messbar") for t in warnungen(b))
    assert not any(m["grund"] in ("ausfall-im-verlauf", "messung-am-limit") for m in b["melden"])


def test_11_schon_gemeldete_stoerung_wird_nicht_erneut_gemeldet():
    w = Welt()
    w.behaelter(REDIS, State="exited", HealthStatus="none", Status="Exited (0) now")
    b, _ = lauf(w)
    merkmal = '<!-- worker-faelle: systemzustand [[0,"dienst-aus","docker:ks-langfuse-redis-1|beendet"]] -->'
    bericht = "systemzustand · Lauf 2026-11-13 · vorheriger Lauf keiner · Modell x\n\ntext\n\n" + merkmal

    aussen = ws.Aussen(_REPO)
    aussen.bericht_ablegen("systemzustand", "bericht", bericht, [], False)
    _vorher, bekannte = ws.letzter_bericht(aussen, "systemzustand")
    assert bekannte == {SCHLUESSEL_REDIS}
    assert ws.neue_faelle(b["melden"], bekannte) == []                       # keine Marke
    w.behaelter("ks-langfuse-minio-1", State="exited", HealthStatus="none", Status="Exited (137) now")
    b2, _ = lauf(w)
    assert [m["detail"] for m in ws.neue_faelle(b2["melden"], bekannte)] == ["docker:ks-langfuse-minio-1|beendet"]
    assert ws.faelle_merkmal("systemzustand", b2["melden"]).startswith("<!-- worker-faelle: systemzustand [[0,")


def test_12_nur_lesen_alle_aufrufe_aufgezeichnet():
    w = Welt()
    w.behaelter(REDIS, State="exited", HealthStatus="none", Status="x")
    w.gh_fehler["orgs"] = GH_403
    w.frei["X:"] = 0.04
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T13:05"), dt("2026-11-14T16:40"))])
    w.oben["otelcol"] = w.anzahl["otelcol"] - 216 * 4
    _b, a = lauf(w)
    w2 = Welt()
    w2.prom_aus = True
    a2 = FakeAussen(w2)
    wz.lauf(a2)
    verboten = {"start", "stop", "restart", "rm", "kill", "POST", "run", "exec", "create", "delete", "remove", "-X"}
    gesehen = {"docker": set(), "sc": set(), "schtasks": set(), "powershell": set(), "http": set(), "gh": set()}
    for art, *rest in a.aufrufe + a2.aufrufe:
        if art == "prozess":
            argv = rest[0]
            wz.nur_lesen(argv)                        # dieselbe Schranke wie im echten Aufruf
            assert not verboten & set(argv)
            if argv[0] == "powershell.exe":      # W6b: genau der feste, lesende Aufruf
                gesehen["powershell"].add(argv[4] == wz.abfrage_text([a["name"] for a in wz.WINDOWS_AUFGABEN]))
            elif argv[0] == "schtasks":
                gesehen["schtasks"].add(tuple(argv[1:]))
            else:
                gesehen["docker" if argv[0] == "docker" else "sc"].add(argv[1])
        elif art == "http":
            gesehen["http"].add(rest[0])
        elif art == "gh":
            assert rest[0][0] == "api" and len(rest[0]) == 2 and rest[0][1].startswith(("repos/", "orgs/"))
            gesehen["gh"].add(rest[0][0])
    assert gesehen == {"docker": {"ps", "inspect"}, "sc": {"query"},
        "schtasks": {("/query", "/tn", "KS_cockpit_glance")},
        "powershell": {True}, "http": {"GET"}, "gh": {"api"}}


@pytest.mark.parametrize("argv", [["docker", "stop", "x"], ["docker", "rm", "x"], ["docker", "restart", "x"],
                                  ["docker", "kill", "x"], ["docker", "start", "x"], ["sc.exe", "stop", "x"],
                                  ["sc", "start", "x"], ["powershell", "Restart-Service"], ["docker"]])
def test_12_schranke_lehnt_alles_ausser_lesen_ab(argv):
    with pytest.raises(ValueError):
        wz.nur_lesen(argv)


def test_12_echte_aussen_klasse_lehnt_schreibende_aufrufe_ab():
    a = wz.Aussen()
    with pytest.raises(ValueError):
        a._http("POST", "http://127.0.0.1:9090/-/reload", 1)
    for args in (("issue", "comment", "1"), ("api", "-X"), ("api", "repos/x", "-X", "POST"), ("api", "-f")):
        with pytest.raises(ValueError):
            a.gh(*args)


def test_aufgezeichnete_antworten_haben_die_erwartete_gestalt():
    assert len([z for z in _fix("docker_ps.jsonl").splitlines() if z.strip()]) == 6
    b = FakeAussen(Welt()).docker_behaelter()
    assert sorted(b) == sorted(NAMEN) and b["ks-langfuse-langfuse-web-1"]["health"] == "none" \
        and b["ks-langfuse-redis-1"]["health"] == "healthy"
    dienste = wz.dienste_aus_sc(_fix("sc_query.txt"))
    assert len(dienste) == 10 and all(c == 4 for c, _w in dienste.values())
    zeit = wz._zeit_parsen("2026-11-14T14:00:14.390156955Z")
    assert zeit == datetime.datetime(2026, 11, 14, 14, 0, 14, 390156, tzinfo=UTC)
    assert wz._zeit_parsen("0001-01-01T00:00:00Z") is None
    konfig = wz.konfig_lesen(json.loads(_fix("prom_config.yaml"))["data"])
    assert konfig["windows"] == {"intervall": 15.0, "timeout": 10.0} and set(konfig) == {"prometheus", "otelcol", "windows"}
    assert wz.dauer_s("1m30s") == 90 and wz.dauer_s("500ms") == 0.5 and wz.dauer_s("kaputt") is None
    for name in ("prom_down.json", "prom_count.json", "prom_q99.json", "prom_disk_free.json", "prom_disk_size.json"):
        assert json.loads(_fix(name))["status"] == "success"
    rg = json.loads(_fix("prom_query_range.json"))["data"]["result"]
    otel = [r for r in rg if r["metric"]["job"] == "otelcol"][0]
    ab = wz.abschnitte_aus_werten(otel["values"])
    assert len(ab) == 1 and ab[0]["minuten"] == 126
    laeufer = json.loads(_fix("runners_repo.json"))["runners"]
    assert sorted(r["name"] for r in laeufer) == ["ks-pc", "ks-pc-2", "ks-pc-3", "ks-pc-4", "ks-pc-gate"]


def test_neu_gestartet_im_fenster_ist_information_kein_fall():
    w = Welt()
    w.start["ks-langfuse-langfuse-web-1"] = "2026-11-14T14:00:14.390156955Z"
    b, _ = lauf(w)
    assert b["melden"] == []
    assert b["uebersprungen"] == [{"nr": 0, "grund": "neu-gestartet", "detail": "docker:ks-langfuse-langfuse-web-1",
                                   "zeit": "2026-11-14T14:00"}]


def test_fenster_ungueltig_und_klartext_und_exit_codes(capsys, monkeypatch):
    for stunden in (0, -1, 500):
        with pytest.raises(ValueError):
            lauf(Welt(), stunden=stunden)
    b, _ = lauf(Welt())
    text = wz.klartext(b)
    assert text.startswith("Systemzustand (Fenster 26 h") and "STÖRUNG" not in text
    monkeypatch.setattr(wz, "Aussen", lambda: FakeAussen(Welt()))
    assert wz.main(["--json", "--nur-pruefen"]) == 0
    assert json.loads(capsys.readouterr().out)["nur_pruefen"] is True
    assert wz.main(["--stunden", "0"]) == 1
    monkeypatch.setattr(wz, "lauf", lambda *a, **k: 1 / 0)
    assert wz.main([]) == 1
    assert "unerwartete Ausnahme ZeroDivisionError" in capsys.readouterr().err


def test_http_get_unterscheidet_zeitgrenze_verweigert_und_code():
    class A(wz.Aussen):
        def __init__(self, antwort):
            self.antwort = antwort

        def _http(self, methode, url, zeit, body=False):
            if isinstance(self.antwort, BaseException):
                raise self.antwort
            return self.antwort
    assert A((503, b"", 0.2)).http_get("u")[:3] == (503, 0.2, "")
    assert A(TimeoutError()).http_get("u")[:3] == (None, None, "Zeitgrenze 5 s")
    import urllib.error
    assert A(urllib.error.URLError(ConnectionRefusedError())).http_get("u")[2] == "Verbindung verweigert"
    assert A(urllib.error.URLError(TimeoutError())).http_get("u")[2] == "Zeitgrenze 5 s"
    assert A(OSError("kaputt")).http_get("u")[0] is None


# --------------------------------------------------------------------------- #
# Audit R1: fehlende oder leere Werte duerfen nie als gesund oder 0 durchrutschen
# --------------------------------------------------------------------------- #
def test_audit_platte_stufe_aus_ungerundetem_wert():
    w = Welt()
    w.frei["X:"] = 0.1496                      # 14,96 % -> Anzeige 15,0 %, aber unter der Grenze: Hinweis
    assert details(lauf(w)[0]) == ["X:|hinweis"]
    w.frei["X:"] = 0.0496                      # 4,96 % -> dringend, nicht nur Hinweis
    assert details(lauf(w)[0]) == ["X:|dringend"]
    w.frei["X:"] = 0.1500
    assert lauf(w)[0]["melden"] == []


def test_audit_fehlende_summe_oder_anzahl_ist_nicht_messbar_kein_vollausfall():
    w = Welt()
    w.oben.pop("otelcol")
    b, _ = lauf(w)
    assert b["melden"] == []
    assert any(t.startswith("otelcol: nicht messbar") and "Summe" in t for t in warnungen(b))
    w = Welt()
    w.anzahl.pop("windows")
    b, _ = lauf(w)
    assert b["melden"] == [] and any(t.startswith("windows: nicht messbar") and "Anzahl" in t for t in warnungen(b))


def test_audit_leere_oder_unvollstaendige_scrape_dauer_ist_nicht_messbar():
    w = Welt()
    w.q99 = {}
    b, _ = lauf(w)
    assert sum(1 for t in warnungen(b) if t.startswith("Scrape-Dauer ")) == 3
    w = Welt()
    w.q99.pop("windows")
    b, _ = lauf(w)
    assert [t for t in warnungen(b) if t.startswith("Scrape-Dauer")] == \
        ["Scrape-Dauer windows: nicht messbar (kein Wert in der Prometheus-Antwort)"]


def test_audit_spaeterer_erfolg_beendet_laufend():
    w = Welt()
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T20:48"), dt("2026-11-14T20:59"))])   # um 21:00 wieder 1
    w.oben["otelcol"] = w.anzahl["otelcol"] - 12 * 4
    assert details(lauf(w)[0]) == ["otelcol|bis 2026-11-14T20:59"]
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T20:48"), dt("2026-11-14T21:00"))])   # noch aus
    assert details(lauf(w)[0]) == ["otelcol|laufend"]


def test_audit_unlesbare_sc_ausgabe_ist_nicht_messbar_nicht_alles_ok():
    w = Welt()
    w.sc += "\n\nSERVICE_NAME: actions.runner.x.ks-pc-9\nZUSTAND: ???\n"
    b, _ = lauf(w)
    assert any(t.startswith("Windows-Dienste: nicht messbar") and "fehlt der Zustand" in t for t in warnungen(b))
    w = Welt()
    w.sc = "kaputt\n"
    b, _ = lauf(w)
    assert any(t.startswith("Windows-Dienste: nicht messbar") and "keine Runner-Dienste" in t for t in warnungen(b))
    assert b["melden"] == []


def test_audit_fehlende_startzeit_und_unbekannter_runner_sind_sichtbar():
    w = Welt()
    del w.start[REDIS]
    w.start[REDIS] = "kaputt"                  # nicht parsbar -> Startzeit fehlt
    b, _ = lauf(w)
    assert any("Startzeit von ks-langfuse-redis-1 nicht messbar" in t for t in warnungen(b))
    w = Welt()
    w.runner_repo = json.dumps({"runners": [{"name": "ks-pc", "status": "online"}]})
    b, _ = lauf(w)
    assert any("ks-pc-2: lokaler Dienst vorhanden, bei GitHub (repo) nicht gelistet" in t for t in warnungen(b))


# --------------------------------------------------------------------------- #
# Audit R2: jede externe Antwort leer, kaputt, NaN oder mit Ausnahme -> nie gesund, nie Abbruch
# --------------------------------------------------------------------------- #
def test_r2_summe_ueber_schwelle_ohne_zeitreihe_ist_eigener_fall():
    w = Welt()
    w.range.pop("otelcol")
    w.oben["otelcol"] = w.anzahl["otelcol"] - 300 * 4        # 300 Minuten ausgefallen
    b, _ = lauf(w)
    (m,) = melden(b)
    assert (m["grund"], m["detail"], m["summe_sekunden"], m["zeitspannen"], m["abschnitte"]) == \
        ("ausfall-im-verlauf", "otelcol|ohne-zeitspanne", 300 * 60, "nicht messbar", [])
    assert "einzelne_aussetzer" not in m
    assert any("otelcol: Zeitspannen nicht messbar" in t for t in warnungen(b))
    w2 = Welt()
    w2.oben["otelcol"] = w2.anzahl["otelcol"] - 300 * 4
    w2.prom_http_fehler.add("query_range")                    # ganze Zeitreihen-Abfrage scheitert
    b2, _ = lauf(w2)
    assert details(b2) == ["otelcol|ohne-zeitspanne"]
    assert any(t.startswith("Ausfall-Zeitspannen: nicht messbar") for t in warnungen(b2))


@pytest.mark.parametrize("feld,wert", [("anzahl", float("nan")), ("oben", float("inf")), ("q99", float("nan")),
                                       ("q99", float("inf"))])
def test_r2_nan_und_inf_sind_nicht_messbar_nie_gesund(feld, wert):
    w = Welt()
    getattr(w, feld)["windows"] = wert
    b, _ = lauf(w)
    assert b["melden"] == []
    assert any(t.startswith("windows: nicht messbar") or t.startswith("Scrape-Dauer windows: nicht messbar")
               for t in warnungen(b))


def test_r2_platte_nan_oder_unbrauchbar_ist_nicht_messbar():
    for frei in (float("nan"), -0.1, 1.5):
        w = Welt()
        w.frei["X:"] = frei
        b, _ = lauf(w)
        assert [m for m in b["melden"] if m["grund"] == "platte"] == []
        assert any(t.startswith("Platte X: nicht messbar") for t in warnungen(b))
    w = Welt()
    w.prom_aus = True
    w.lokal_frei["X:"] = float("nan")                         # lokal unbrauchbar
    b, a = lauf(w)
    assert any("Platte X:" in t and "nicht messbar" in t for t in warnungen(b))


@pytest.mark.parametrize("programm,fehler", [("docker", PermissionError("verweigert")),
                                              ("docker", subprocess.SubprocessError("kaputt")),
                                              ("docker", OSError(22, "ungueltig")),
                                              ("sc.exe", PermissionError("verweigert")),
                                              ("sc.exe", OSError(22, "ungueltig"))])
def test_r2_prozessstart_fehler_nur_diese_pruefung(programm, fehler):
    w = Welt()
    w.prozess_fehler = (programm, fehler)
    b, _ = lauf(w)
    erwartet = "Docker: nicht messbar (docker nicht startbar" if programm == "docker" else \
        "Windows-Dienste: nicht messbar (sc nicht startbar"
    assert any(t.startswith(erwartet) for t in warnungen(b))
    assert b["zaehlung"]["dienste_ok"] > 0                    # Rest lief weiter
    assert not any(m["grund"] in ("dienst-aus", "dienst-fehlt") for m in b["melden"])


def test_r2_erfolgreich_aber_leer_ist_nicht_messbar():
    w = Welt()
    w.anzahl, w.oben, w.range, w.q99 = {}, {}, {}, {}
    b, _ = lauf(w)
    assert b["melden"] == []
    assert any(t.startswith("Verlauf nicht messbar") for t in warnungen(b))
    w = Welt()
    w.konfig = {"yaml": "global:\n  scrape_interval: 15s\n"}
    b, _ = lauf(w)
    assert any("Konfiguration nennt keine Scrape-Ziele" in t for t in warnungen(b))
    assert not any(m["grund"] == "ausfall-im-verlauf" for m in b["melden"])


def test_r2_kaputte_prometheus_antworten_sind_nicht_messbar():
    for roh in ({"result": "kein-array"}, {"result": [{"metric": {}, "value": [0, "1"]}]},
                {"result": [{"metric": {"job": "x"}}]}, "nur-text"):
        w = Welt()
        w.prom_roh = roh
        b, _ = lauf(w)
        assert [m for m in b["melden"] if m["grund"] in ("ausfall-im-verlauf", "messung-am-limit", "platte")] == []
        assert any("nicht messbar" in t for t in warnungen(b))
    w = Welt()
    w.range["otelcol"] = [[0, "NaN"]]                          # unlesbarer Punkt in der Zeitreihe
    b, _ = lauf(w)
    assert any(t.startswith("Ausfall-Zeitspannen: nicht messbar") for t in warnungen(b))


def test_r2_http_exception_stoert_nur_diese_adresse():
    import http.client
    w = Welt()
    w.http["http://127.0.0.1:3000/api/health"] = http.client.IncompleteRead(b"")
    b, _ = lauf(w)
    assert [(m["grund"], m["detail"]) for m in b["melden"]] == [("antwortet-nicht", "grafana")]
    assert "IncompleteRead" in b["melden"][0]["text"]


def test_r2_mehrere_instanzen_je_job_werden_nicht_ueberschrieben():
    w = Welt()
    w.anzahl = {"prometheus": float(ANZAHL), "windows": float(ANZAHL), "otelcol@a": float(ANZAHL), "otelcol@b": float(ANZAHL)}
    w.oben = dict(w.anzahl)
    w.oben["otelcol@b"] -= 216 * 4
    w.range = {"prometheus": werte(w.jetzt), "windows": werte(w.jetzt), "otelcol@a": werte(w.jetzt),
               "otelcol@b": werte(w.jetzt, nullen=[(dt("2026-11-14T13:05"), dt("2026-11-14T16:40"))])}
    w.q99 = {"prometheus": 0.2, "windows": 1.9, "otelcol@a": 0.1, "otelcol@b": 0.1}
    b, _ = lauf(w)
    assert details(b) == ["otelcol@b|bis 2026-11-14T16:40"]
    assert warnungen(b) == []                                  # kein "nicht messbar" fuer den gemessenen Job otelcol
    w.q99["otelcol@b"] = 9.0                                   # timeout kommt vom Job `otelcol`
    assert [m["detail"] for m in melden(lauf(w)[0], "messung-am-limit")] == ["otelcol@b"]
    b2, _ = lauf(w)
    assert not any("Scrape-Dauer otelcol" in t or t.startswith("otelcol:") for t in warnungen(b2))
    w.anzahl.pop("otelcol@a"); w.anzahl.pop("otelcol@b"); w.oben.pop("otelcol@a"); w.oben.pop("otelcol@b")
    w.range.pop("otelcol@a"); w.range.pop("otelcol@b"); w.q99.pop("otelcol@a"); w.q99.pop("otelcol@b")
    b3, _ = lauf(w)                                            # gar keine Serie des Jobs: dann (und nur dann) warnen
    assert any(t.startswith("otelcol: nicht messbar") for t in warnungen(b3))
    assert any(t.startswith("Scrape-Dauer otelcol: nicht messbar") for t in warnungen(b3))


def test_r2_runner_antworten_kaputt_oder_ohne_status():
    w = Welt()
    w.runner_repo = json.dumps({"runners": [{"name": "ks-pc", "status": "online"}, {"name": "ks-pc-2"}]})
    b, _ = lauf(w)
    assert b["melden"] == []
    assert any(t.startswith("Runner ks-pc-2: nicht messbar") for t in warnungen(b))
    for roh in (json.dumps({"runners": "x"}), json.dumps({"runners": ["x"]}), json.dumps([1]), "kein json",
                json.dumps({"runners": [{"status": "online"}]})):
        w = Welt()
        w.runner_repo = roh
        b, _ = lauf(w)
        assert any(t.startswith("Repo-Runner: nicht messbar") for t in warnungen(b)), roh
    class GhKaputt(FakeAussen):
        def gh(self, *args):
            if args[1].startswith("orgs/"):
                raise OSError("kaputt")
            return super().gh(*args)
    b = wz.lauf(GhKaputt(Welt()))                              # OSError statt SystemExit: nur dieser Aufruf
    assert any(x["text"].startswith("Organisations-Runner: nicht messbar (gh nicht startbar") for x in b["warnungen"])
    assert b["zaehlung"]["dienste_ok"] > 0


# --------------------------------------------------------------------------- #
# Audit R3
# --------------------------------------------------------------------------- #
def test_r3_luecke_nach_dem_letzten_nullpunkt_ist_nicht_laufend():
    w = Welt()
    nullen = [(dt("2026-11-14T20:40"), dt("2026-11-14T20:58"))]
    w.range["otelcol"] = werte(w.jetzt, nullen=nullen, fehlend=[(dt("2026-11-14T20:59"), dt("2026-11-14T21:00"))])
    w.oben["otelcol"] = w.anzahl["otelcol"] - 19 * 4
    assert details(lauf(w)[0]) == ["otelcol|bis 2026-11-14T20:58"]          # PC aus = Trenner, nicht laufend
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T20:40"), dt("2026-11-14T21:00"))])
    assert details(lauf(w)[0]) == ["otelcol|laufend"]
    w.range["otelcol"] = werte(w.jetzt, nullen=[(dt("2026-11-14T20:40"), dt("2026-11-14T20:59"))],
                               fehlend=[(dt("2026-11-14T21:00"), dt("2026-11-14T21:00"))])
    assert details(lauf(w)[0]) == ["otelcol|laufend"]                       # juengster vorhandener Punkt ist 0


def test_r3_ungueltige_docker_startzeit_ist_nicht_messbar_kein_abbruch():
    w = Welt()
    w.start[REDIS] = "2026-13-45T99:99:99Z"
    b, _ = lauf(w)
    assert any(t.startswith("Docker: Startzeiten nicht messbar") and "Startzeit unlesbar" in t for t in warnungen(b))
    assert b["melden"] == [] and b["zaehlung"]["dienste_ok"] > 0
    with pytest.raises(wz.NichtMessbar):
        wz._zeit_parsen("2026-13-45T99:99:99Z")


def test_r3_riesige_zahlen_und_zeitstempel_sind_nicht_messbar():
    assert wz.zahl(10 ** 400) is None and wz.zahl("1e999") is None and wz.zahl(None) is None
    w = Welt()
    w.range["otelcol"] = [[1e18, "1"]]
    b, _ = lauf(w)
    assert any(t.startswith("Ausfall-Zeitspannen: nicht messbar") for t in warnungen(b))


@pytest.mark.parametrize("name", ["pruefe_docker", "pruefe_adressen", "pruefe_verlauf", "pruefe_platten", "pruefe_runner"])
def test_r3_unerwartete_ausnahme_in_einer_pruefung_ist_nur_diese_nicht_messbar(name, monkeypatch):
    def kaputt(*a, **k):
        raise RuntimeError("boese")
    monkeypatch.setattr(wz, name, kaputt)
    b, _ = lauf(Welt())
    assert any("nicht messbar (unerwartete Ausnahme RuntimeError: boese)" in t for t in warnungen(b))
    assert b["zaehlung"]["nicht_messbar"] >= 1
    if name != "pruefe_platten":
        assert b["zaehlung"]["dienste_ok"] > 0                  # die uebrigen Pruefungen liefen


# --------------------------------------------------------------------------- #
# Audit R4
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("anzahl,oben", [(100.0, 150.0), (-5.0, -5.0), (100.0, -1.0)])
def test_r4_unplausible_zaehlerstaende_sind_nicht_messbar_nicht_gesund(anzahl, oben):
    w = Welt()
    w.anzahl["otelcol"], w.oben["otelcol"] = anzahl, oben
    b, _ = lauf(w)
    assert b["melden"] == [] and b["zaehlung"]["ausfall_unter_schwelle"] == 0
    assert any(t.startswith("otelcol: nicht messbar (Zählerstände unplausibel") for t in warnungen(b))


def test_r4_leere_zeitreihe_bei_summe_ueber_schwelle_ist_ohne_zeitspanne():
    w = Welt()
    w.range["otelcol"] = []
    w.oben["otelcol"] = w.anzahl["otelcol"] - 300 * 4
    b, _ = lauf(w)
    (m,) = melden(b)
    assert m["detail"] == "otelcol|ohne-zeitspanne" and m["zeitspannen"] == "nicht messbar"
    assert any("otelcol: Zeitspannen nicht messbar" in t for t in warnungen(b))


# --------------------------------------------------------------------------- #
# W6b: Windows-Aufgaben (P6) - Beispiele 1-6 des Plans BAUPLAN_SYS-WORKER-01_W6b
# --------------------------------------------------------------------------- #
PO = "PO-Ablage-Sicherung"


def aufgaben_melden(b):
    return melden(b, "windows-aufgabe")


def aufgaben_infos(b):
    return [(u["detail"], u["zeit"]) for u in b["uebersprungen"] if u["grund"] == "windows-aufgabe"]


def aufgaben_warnungen(b):
    return [t for t in warnungen(b) if t.startswith("Windows-Aufgaben")]


def basis_ok(monkeypatch):
    """dienste_ok des Standard-Laufs ohne Aufgabenliste (Vergleichswert fuer 'eine Aufgabe mehr in Ordnung')."""
    monkeypatch.setattr(wz, "WINDOWS_AUFGABEN", ())
    return lauf(Welt())[0]["zaehlung"]["dienste_ok"]


def test_w6b_1_lief_vor_20_minuten_mit_0_nichts_gemeldet_eine_aufgabe_mehr_in_ordnung(monkeypatch):
    mit = lauf(Welt())[0]
    assert aufgaben_melden(mit) == [] and aufgaben_infos(mit) == [] and aufgaben_warnungen(mit) == []
    ws.pruefe_ergebnis(mit)
    assert mit["zaehlung"]["dienste_ok"] == basis_ok(monkeypatch) + 1


@pytest.mark.parametrize("code", [0x41300, 0x41302, 0x41308])
def test_w6b_kein_fehler_codes_bleiben_ohne_urteil(code):
    w = Welt()
    w.po(ergebnis=code)
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and aufgaben_warnungen(b) == []


def test_w6b_2_ergebnis_2_ist_stoerung_mit_hinweis_und_schluessel():
    w = Welt()
    w.po(ergebnis=2)
    b, _ = lauf(w)
    [m] = aufgaben_melden(b)
    assert m["text"] == ("PO-Ablage-Sicherung: letzter Lauf endete mit Fehler 2 (0x2); bekannte Ursache: Sicherung misslungen, "
                         "Ziel fehlt oder Kopie fehlerhaft; wiederholt sich der Fehler nicht, erledigt sich die Meldung von selbst")
    assert (m["nr"], m["grund"], m["detail"]) == (0, "windows-aufgabe", "PO-Ablage-Sicherung|ergebnis:2")
    ws.pruefe_ergebnis(b)
    assert b["zaehlung"]["dienste_gestoert"] >= 1
    assert ws.neue_faelle([m], set()) == [m]


def test_w6b_3_ergebnis_3_ist_stoerung_gleicher_code_keine_neue_marke_anderer_code_schon():
    w = Welt()
    w.po(ergebnis=3)
    [m3] = aufgaben_melden(lauf(w)[0])
    assert "Ablage belegt; einmalig harmlos, dauerhaft heißt: keine Sicherung" in m3["text"]
    assert m3["detail"] == "PO-Ablage-Sicherung|ergebnis:3"
    bekannte = {("0", "windows-aufgabe", "PO-Ablage-Sicherung|ergebnis:3")}
    assert ws.neue_faelle([m3], bekannte) == []                      # Folgetag, wieder 3: keine Marke
    w.po(ergebnis=2)
    [m2] = aufgaben_melden(lauf(w)[0])
    assert ws.neue_faelle([m2], bekannte) == [m2]                    # Wechsel auf 2: neuer Schluessel
    w.po(ergebnis=4)
    [m4] = aufgaben_melden(lauf(w)[0])
    assert "Ablage in Wartung" in m4["text"] and m4["detail"] == "PO-Ablage-Sicherung|ergebnis:4"
    assert len({m2["detail"], m3["detail"], m4["detail"]}) == 3


@pytest.mark.parametrize("ergebnis,erwartet", [(0xC000013A, "3221225786 (0xC000013A)"), (4294967288, "4294967288 (0xFFFFFFF8)")])
def test_w6b_unbekannter_fehlercode_ist_stoerung_mit_hex_und_dezimal(ergebnis, erwartet):
    w = Welt()
    w.po(ergebnis=ergebnis)
    [m] = aufgaben_melden(lauf(w)[0])
    assert erwartet in m["text"] and "bekannte Ursache" not in m["text"]
    assert m["detail"] == "PO-Ablage-Sicherung|ergebnis:%d" % ergebnis


@pytest.mark.parametrize("anmeldung_min", [5, 300, None])
def test_w6b_4_fehlt_und_deaktiviert_unabhaengig_von_der_anmeldedauer(anmeldung_min):
    for felder, art, wort in (({"status": "fehlt", "zustand": None, "aktiv": None, "batterie_sperre": None, "letzte": None,
                                "ergebnis": None}, "fehlt", "fehlt"),
                              ({"aktiv": False, "zustand": "Disabled", "ergebnis": 0x41302}, "deaktiviert", "deaktiviert")):
        w = Welt()
        w.anmeldung = None if anmeldung_min is None else w.jetzt - datetime.timedelta(minutes=anmeldung_min)
        w.po(**felder)
        b, _ = lauf(w)
        [m] = aufgaben_melden(b)
        assert m["detail"] == "PO-Ablage-Sicherung|" + art and wort in m["text"]
        assert aufgaben_warnungen(b) == []


def test_w6b_deaktiviert_gilt_auch_bei_aktiv_false_ohne_state_disabled():
    w = Welt()
    w.po(aktiv=False, zustand="Ready")
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|deaktiviert"]


def test_w6b_5_veraltet_nach_30_stunden_bei_5_stunden_anmeldung_mit_batterie_hinweis():
    w = Welt()
    w.po(letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    b, _ = lauf(w)
    [m] = aufgaben_melden(b)
    assert m["detail"] == "PO-Ablage-Sicherung|veraltet"
    assert "30.0 Stunden" in m["text"] and "seit 5.0 Stunden angemeldet" in m["text"] and "Batterie-Sperre" in m["text"]
    w.po(letzte=_z(w.jetzt - datetime.timedelta(hours=30)), batterie_sperre=False)
    assert "Batterie" not in aufgaben_melden(lauf(w)[0])[0]["text"]


def test_w6b_5b_veraltet_aber_erst_20_minuten_angemeldet_nur_information():
    w = Welt()
    w.anmeldung = w.jetzt - datetime.timedelta(minutes=20)
    w.po(letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    b, _ = lauf(w)
    assert aufgaben_melden(b) == []
    assert [d for d, _z_ in aufgaben_infos(b)] == ["PO-Ablage-Sicherung|alter-nicht-bewertet"]
    w.anmeldung = w.jetzt - datetime.timedelta(minutes=wz.ANMELDE_WARTEZEIT_MIN)       # genau 60 min: bewertet
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|veraltet"]


def test_w6b_alter_knapp_unter_der_schwelle_meldet_nichts():
    w = Welt()
    w.po(letzte=_z(w.jetzt - datetime.timedelta(hours=23, minutes=50)))
    assert aufgaben_melden(lauf(w)[0]) == []


def test_w6b_anmeldezeit_fehlt_alter_nicht_messbar_sonst_normal():
    w = Welt()
    w.anmeldung = None
    w.po(letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and any("Anmeldezeit nicht lesbar" in t for t in aufgaben_warnungen(b))
    assert b["zaehlung"]["nicht_messbar"] == 1
    w.po()                                                         # frische Laufzeit: Anmeldezeit wird nicht gebraucht
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and aufgaben_warnungen(b) == []


def test_w6b_laeuft_gerade_ergebnis_nicht_bewertet_aber_alter_regel_gilt():
    w = Welt()
    w.po(ergebnis=0x41301, zustand="Running")
    assert aufgaben_melden(lauf(w)[0]) == []
    w.po(ergebnis=0x41301, zustand="Running", letzte=_z(w.jetzt - datetime.timedelta(hours=30)))     # haengt seit 30 h
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|veraltet"]
    w.po(ergebnis=0x41325)
    assert aufgaben_melden(lauf(w)[0]) == []


def test_w6b_noch_nie_gelaufen_vor_und_nach_der_wartezeit():
    w = Welt()
    w.po(ergebnis=0x41303, letzte=None)
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|nie-gelaufen"]
    w.anmeldung = w.jetzt - datetime.timedelta(minutes=20)
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and [d for d, _z_ in aufgaben_infos(b)] == ["PO-Ablage-Sicherung|nie-gelaufen-nicht-bewertet"]
    w.anmeldung = None
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and any("noch nie gelaufen" in t for t in aufgaben_warnungen(b))


def test_w6b_vom_benutzer_beendet_ist_information_keine_stoerung():
    w = Welt()
    w.po(ergebnis=0x41306)
    b, _ = lauf(w)
    assert aufgaben_melden(b) == [] and [d for d, _z_ in aufgaben_infos(b)] == ["PO-Ablage-Sicherung|vom-benutzer-beendet"]


@pytest.mark.parametrize("code", [0x41304, 0x41305, 0x41307])
def test_w6b_ohne_gueltigen_zeitplan_ist_stoerung(code):
    w = Welt()
    w.po(ergebnis=code)
    [m] = aufgaben_melden(lauf(w)[0])
    assert m["detail"] == "PO-Ablage-Sicherung|ohne-zeitplan" and "läuft nie wieder" in m["text"]


def test_w6b_rangfolge_eine_stoerung_je_aufgabe():
    w = Welt()
    w.po(aktiv=False, zustand="Disabled", ergebnis=2, letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|deaktiviert"]
    w.po(ergebnis=2, letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|ergebnis:2"]
    w.po(ergebnis=0x41304, letzte=_z(w.jetzt - datetime.timedelta(hours=30)))
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|ohne-zeitplan"]


def test_w6b_unplausible_eintraege_sind_nicht_messbar_nie_stoerung_und_nie_in_ordnung(monkeypatch):
    ok = basis_ok(monkeypatch)
    monkeypatch.undo()
    for felder in ({"ergebnis": "0"}, {"ergebnis": None}, {"aktiv": "ja"}, {"zustand": None}, {"letzte": "gestern"},
                   {"letzte": None}, {"letzte": _z(JETZT + datetime.timedelta(hours=3))}, {"status": "fehler", "fehler": "Zugriff verweigert"}):
        w = Welt()
        w.po(**felder)
        b, _ = lauf(w)
        assert aufgaben_melden(b) == [], felder
        assert len(aufgaben_warnungen(b)) == 1, felder
        assert b["zaehlung"]["dienste_ok"] == ok and b["zaehlung"]["nicht_messbar"] == 1, felder


def test_w6b_6_powershell_nicht_messbar_weder_in_ordnung_noch_gestoert(monkeypatch):
    ok = basis_ok(monkeypatch)
    monkeypatch.undo()
    faelle = {
        "nicht auffindbar": lambda w: setattr(w, "ps_fehler", FileNotFoundError("powershell")),
        "Zeitgrenze": lambda w: setattr(w, "ps_fehler", subprocess.TimeoutExpired("powershell.exe", 30)),
        "Prozessstart": lambda w: setattr(w, "ps_fehler", PermissionError("verweigert")),
        "Exit ungleich 0": lambda w: (setattr(w, "ps_exit", 1), setattr(w, "ps_roh", "")),
        "kein JSON": lambda w: setattr(w, "ps_roh", "Unsinn <html>"),
        "JSON ohne Aufgaben": lambda w: setattr(w, "ps_roh", '{"anmeldung": null}'),
        "falscher Typ": lambda w: setattr(w, "ps_roh", '[1, 2]'),
        "leere Ausgabe": lambda w: setattr(w, "ps_roh", ""),
        "andere Aufgabe": lambda w: setattr(w, "ps_roh", '{"anmeldung": null, "aufgaben": [{"name": "X", "status": "ok"}]}'),
        "kaputte Anmeldezeit": lambda w: setattr(w, "ps_roh", '{"anmeldung": "vorhin", "aufgaben": []}'),
        "Status unbekannt": lambda w: w.po(status="vielleicht"),
    }
    for name, setze in faelle.items():
        w = Welt()
        setze(w)
        b, _ = lauf(w)
        assert aufgaben_melden(b) == [], name
        assert len(aufgaben_warnungen(b)) == 1 and b["zaehlung"]["nicht_messbar"] == 1, name
        assert b["zaehlung"]["dienste_ok"] == ok, name                       # weder 'in Ordnung' ...
        assert b["zaehlung"]["dienste_gestoert"] == lauf(Welt())[0]["zaehlung"]["dienste_gestoert"], name   # ... noch 'gestoert'
    w = Welt()
    w.ps_fehler = subprocess.TimeoutExpired("powershell.exe", 30)
    assert "Windows-Aufgaben: nicht messbar (Zeitgrenze 30 s)" in warnungen(lauf(w)[0])
    w = Welt()
    w.ps_fehler = FileNotFoundError("x")
    assert "Windows-Aufgaben: nicht messbar (powershell nicht ausführbar)" in warnungen(lauf(w)[0])


def test_w6b_ausnahme_in_p6_macht_nur_p6_nicht_messbar(monkeypatch):
    def kaputt(aussen, e, jetzt):
        raise KeyError("x")
    monkeypatch.setattr(wz, "pruefe_aufgaben", kaputt)
    b, _ = lauf(Welt())
    assert any(t.startswith("Windows-Aufgaben: nicht messbar (unerwartete Ausnahme KeyError") for t in warnungen(b))
    assert b["zaehlung"]["dienste_ok"] > 0                                  # die anderen Pruefungen liefen weiter


def test_w6b_fehlt_wird_an_der_fehlerkennung_als_teilstring_erkannt():
    import fnmatch
    text = wz.abfrage_text([PO])
    assert "-like '*CmdletizationQuery_NotFound*'" in text                  # Teilstring-Vergleich, nicht der deutsche Fehlertext
    assert fnmatch.fnmatchcase("CmdletizationQuery_NotFound_TaskName,Get-ScheduledTask", "*CmdletizationQuery_NotFound*")   # gemessene Kennung
    assert '"' not in text and ";" in text and "Start-" not in text and "Stop-" not in text
    w = Welt()
    w.ps_roh = json.dumps({"anmeldung": _z(w.anmeldung), "aufgaben": [
        {"name": PO, "status": "fehlt", "zustand": None, "aktiv": None, "batterie_sperre": None, "letzte": None,
         "ergebnis": None, "fehler": None}]})
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|fehlt"]


def test_w6b_einzelnes_objekt_statt_liste_wird_gelesen():
    w = Welt()
    w.ps_roh = json.dumps({"anmeldung": _z(w.anmeldung), "aufgaben": w.po_eintrag(ergebnis=2)})
    assert details(lauf(w)[0], "windows-aufgabe") == ["PO-Ablage-Sicherung|ergebnis:2"]


# -- Schreibgrenze ----------------------------------------------------------
def _ps(text=None):
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", text if text is not None else wz.abfrage_text([PO])]


def test_nur_lesen_listenform_und_ablehnung():
    argv = ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', wz.AUFGABEN_LISTE_PS]
    wz.nur_lesen(argv)
    wz.nur_lesen(wz._ps_argv([a['name'] for a in wz.WINDOWS_AUFGABEN]))
    assert [a['name'] for a in wz.WINDOWS_AUFGABEN] == ['PO-Ablage-Sicherung']
    assert '.Triggers' in argv[-1] and '.Repetition.Interval' in argv[-1]
    # Jede einzelne Zeichenposition im festen Text veraendern: keine Variante darf passieren.
    for i, zeichen in enumerate(argv[-1]):
        fremd = list(argv)
        fremd[-1] = argv[-1][:i] + ('X' if zeichen != 'X' else 'Y') + argv[-1][i+1:]
        with pytest.raises(ValueError, match='abgelehnt'):
            wz.nur_lesen(fremd)
    for fremd in (argv + ['extra'], argv[:3] + ['-EncodedCommand', argv[-1]],
                  argv[:4] + [argv[-1] + '; Start-ScheduledTask KS_wartezeit'],
                  ['powershell.exe', '-Command', argv[-1]],
                  wz._ps_argv(['KS_wartezeit'])):
        with pytest.raises(ValueError, match='abgelehnt'):
            wz.nur_lesen(fremd)


def test_w6b_nur_lesen_laesst_genau_den_einen_powershell_aufruf_durch():
    wz.nur_lesen(_ps())
    wz.nur_lesen(["PowerShell", "-NoProfile", "-NonInteractive", "-Command", wz.abfrage_text([PO])])   # Gross-/Kleinschreibung egal
    wz.nur_lesen(["C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 wz.abfrage_text([PO])])


@pytest.mark.parametrize("argv", [
    _ps("Get-Process"),
    _ps("Start-ScheduledTask -TaskName x"),
    _ps("Stop-ScheduledTask -TaskName x"),
    _ps("Unregister-ScheduledTask -TaskName x -Confirm:$false"),
    _ps("Disable-ScheduledTask -TaskName x"),
    _ps(wz.abfrage_text([PO]) + ";Start-ScheduledTask -TaskName x"),          # angehaengter Text: nicht gleich
    _ps(wz.abfrage_text([PO, "Andere"])),                                     # andere Namensliste: nicht gleich
    _ps(wz.abfrage_text([PO]).replace("Get-ScheduledTask ", "Start-ScheduledTask ")),
    ["powershell.exe", "-Command", wz.abfrage_text([PO])],                    # andere Argumente
    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", wz.abfrage_text([PO]), "-X"],
    ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", wz.abfrage_text([PO])],
    ["pwsh", "-NoProfile", "-NonInteractive", "-Command", wz.abfrage_text([PO])],
    ["schtasks", "/run", "/tn", PO],
    ["schtasks.exe", "/query", "/tn", PO],
    ["schtasks", "/change", "/tn", PO, "/disable"],
    ["schtasks", "/delete", "/tn", PO],
    ["schtasks", "/create"],
    ["powershell.exe"],
])
def test_w6b_nur_lesen_lehnt_alles_andere_ab(argv):
    with pytest.raises(ValueError):
        wz.nur_lesen(argv)


@pytest.mark.parametrize("name", ['PO"; Start-ScheduledTask x; "', "PO$(calc)", "a;b", "a`b", "Ordner\\Aufgabe", "Äpfel", "", "x" * 81,
                                  "a'b", "a|b", "a\nb"])
def test_w6b_aufgabenname_ausserhalb_des_musters_bricht_den_aufbau_ab(name):
    with pytest.raises(ValueError):
        wz.abfrage_text([name])
    with pytest.raises(ValueError):
        wz.Aussen().windows_aufgaben([name])


def test_w6b_name_der_po_aufgabe_erfuellt_das_muster():
    assert wz.AUFGABEN_NAME_MUSTER.fullmatch(PO)
    assert [a["name"] for a in wz.WINDOWS_AUFGABEN] == [PO] and wz.WINDOWS_AUFGABEN[0]["harmlos"] == ()
    assert wz.abfrage_text([a["name"] for a in wz.WINDOWS_AUFGABEN]).count("'PO-Ablage-Sicherung'") == 1


def test_w6b_echte_aussen_klasse_lehnt_fremde_namen_vor_dem_prozess_ab(monkeypatch):
    class Zaehlt(wz.Aussen):
        def _prozess(self, argv, zeit):
            raise AssertionError("darf nicht erreicht werden")
    with pytest.raises(ValueError):
        Zaehlt().windows_aufgaben(["Andere-Aufgabe"])          # Name gueltig, aber nicht in WINDOWS_AUFGABEN: nur_lesen lehnt ab
    monkeypatch.setattr(wz, "WINDOWS_AUFGABEN", ({"name": "Andere-Aufgabe", "max_alter_h": 24, "harmlos": (), "hinweise": {}},))
    a = Zaehlt()
    with pytest.raises(AssertionError):
        a.windows_aufgaben(["Andere-Aufgabe"])                 # jetzt erlaubt: erst dann wuerde der Prozess erreicht


@pytest.mark.skipif(sys.platform != "win32", reason="nur Windows hat die Aufgabenplanung und PowerShell 5.1")
def test_w6b_echte_abfrage_erfundener_name_ist_fehlt_nicht_nicht_messbar(monkeypatch):
    """Nur lesend gegen die echte Aufgabenplanung (ca. 2 s): ein nicht vorhandener Name wird als `fehlt` erkannt (Beispiel 4)."""
    erfunden = "Erfundene-Aufgabe-W6b-Test"
    monkeypatch.setattr(wz, "WINDOWS_AUFGABEN", ({"name": erfunden, "max_alter_h": 24, "harmlos": (), "hinweise": {}},))
    e = wz.Ergebnis(26.0, JETZT, False)
    assert wz.pruefe_aufgaben(wz.Aussen(), e, JETZT) is True               # nur diese Pruefung, kein Docker/HTTP/gh
    assert [m["detail"] for m in e.melden] == [erfunden + "|fehlt"]
    assert e.warnungen == []


@pytest.mark.parametrize("aufgabe,alter,ausfall,index,ordner,anmeldung,stoerung,nicht_messbar", [
    (True, 23, False, True, True, 120, False, False),
    (True, 25, False, True, True, 120, True, False),
    (True, 25, True, True, True, 120, True, False),
    (True, None, True, True, True, 120, True, False),
    (True, 25, True, False, True, 120, True, False),
    (True, 25, True, False, False, 120, True, False),
    (False, 25, True, False, False, 120, False, True),
    (False, 25, True, False, True, 120, False, True),
    (False, 25, True, True, True, 120, True, False),
    (False, 23, False, True, True, 120, False, False),
    (True, 25, True, True, True, 30, False, False),
    (True, 25, True, True, True, None, False, True),
    (True, 24, False, True, True, 120, False, False),
])
def test_e16_frische_echter_dateileser(tmp_path, monkeypatch, aufgabe, alter, ausfall,
                                      index, ordner, anmeldung, stoerung, nicht_messbar):
    from cockpit_erzeuger import QUELLEN

    ziel = tmp_path / "cockpit"
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ziel))
    monkeypatch.delenv("KS_ABLAGE_ORDNER", raising=False)
    if ordner:
        (ziel / "assets/daten").mkdir(parents=True)
    if index:
        # Frischer Index entwarnt alte Hüllen nie (P-Meldung 5c).
        (ziel / "assets/daten/index.json").write_text(json.dumps({
            "sammler_lauf_um": (JETZT if aufgabe else JETZT-datetime.timedelta(hours=alter)).isoformat(),
            "quellen": ["test"]}), encoding="utf-8")
        for q in (*QUELLEN, "test"):
            (ziel / f"assets/daten/{q}.json").write_text(json.dumps({
                "erzeugt_um": None if alter is None else (JETZT-datetime.timedelta(hours=alter)).isoformat(),
                "zustand": "ausgefallen" if ausfall else "ok", "fehler": {"seit": "alt"}}), encoding="utf-8")
    a = wz.Aussen()
    def prozess(argv, zeit):
        assert argv == ["schtasks", "/query", "/tn", "KS_cockpit_takt"]
        return subprocess.CompletedProcess(argv, 0 if aufgabe else 1, "", "")
    monkeypatch.setattr(a, "_prozess", prozess)
    monkeypatch.setattr(a, "windows_aufgaben", lambda namen: (
        None if anmeldung is None else JETZT-datetime.timedelta(minutes=anmeldung), {}))
    e = wz.Ergebnis(26, JETZT, True)
    wz.pruefe_cockpit_frische(a, e, JETZT)
    assert bool(e.melden) == stoerung
    assert bool(e.zaehlung["nicht_messbar"]) == nicht_messbar
    if stoerung:
        assert len(e.melden) == 1 and e.melden[0]["grund"] == "cockpit-daten"
        if not ordner:
            assert "Ausgabeort fehlt" in e.melden[0]["text"]
        elif not index:
            assert "index.json fehlt" in e.melden[0]["text"]


@pytest.mark.parametrize("aufgabe,antwort,gestoert,ok", [(False, False, False, 0),
    (True, False, True, 0), (True, True, False, 1)])
def test_e16_glance_kopplung_und_http(tmp_path, monkeypatch, aufgabe, antwort, gestoert, ok):
    monkeypatch.setattr(wz, "ADRESSEN", (("cockpit-glance", "http://127.0.0.1:8080", None),))
    a = wz.Aussen()
    aufrufe = []
    def prozess(argv, zeit):
        assert argv == ["schtasks", "/query", "/tn", "KS_cockpit_glance"]
        wz.nur_lesen(argv)
        return subprocess.CompletedProcess(argv, 0 if aufgabe else 1, "", "")
    def http(*args):
        aufrufe.append(args)
        if not antwort:
            raise ConnectionRefusedError("Probe")
        return 200, b"", 0.1
    monkeypatch.setattr(a, "_prozess", prozess)
    monkeypatch.setattr(a, "_http", http)
    e = wz.Ergebnis(26, JETZT, True)
    wz.pruefe_adressen(a, e, set())
    assert bool(e.melden) == gestoert and e.zaehlung["dienste_ok"] == ok
    assert bool(aufrufe) == aufgabe
    if gestoert:
        assert (e.melden[0]["grund"], e.melden[0]["detail"]) == ("antwortet-nicht", "cockpit-glance")
    if not aufgabe:
        assert e.zaehlung["nicht_messbar"] == 1


def test_e16_lauf_meldet_einmal_alle_alter_aelteste_zuerst(monkeypatch):
    a = FakeAussen(Welt())
    monkeypatch.setattr(a, "cockpit_daten", lambda: {"ausgabeort": True,
        "index": {"sammler_lauf_um": JETZT.isoformat()}, "quellen": {
            q: {"erzeugt_um": (JETZT-datetime.timedelta(hours=h)).isoformat()}
            for q, h in [("frisch", 23), ("alt", 25), ("aeltest", 30)]}})
    b = wz.lauf(a)
    faelle = [m for m in b["melden"] if m["grund"] == "cockpit-daten"]
    assert len(faelle) == 1 and faelle[0]["detail"] == "quellen"
    assert faelle[0]["text"] == "aeltest: 30.0 Stunden alt; alt: 25.0 Stunden alt; frisch: 23.0 Stunden alt"


@pytest.mark.parametrize("alter", [23, 25, None])
def test_e16_teilindex_entwarnt_andere_quellen_nicht(tmp_path, monkeypatch, alter):
    """Ein frischer Einzelquellen-Handlauf darf alte Hüllen nicht verdecken."""
    from cockpit_erzeuger import QUELLEN

    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path))
    daten = tmp_path / "assets/daten"
    daten.mkdir(parents=True)
    # Schema des echten sammeln(): quellen enthält nur die beauftragten Quellen.
    (daten / "index.json").write_text(json.dumps({
        "sammler_lauf_um": JETZT.isoformat(), "quellen": ["system"]}), encoding="utf-8")
    for q in QUELLEN:
        stunden = alter if q == "halte" else 23
        (daten / f"{q}.json").write_text(json.dumps({
            "erzeugt_um": None if stunden is None else (
                JETZT - datetime.timedelta(hours=stunden)).isoformat(),
            "zustand": "ausgefallen" if q == "halte" else "ok",
            "fehler": {"seit": "alt"} if q == "halte" else None}), encoding="utf-8")
    a = wz.Aussen()

    def keine_aufgabe(name):
        pytest.fail("Index mit sammler_lauf_um belegt Betrieb ohne Aufgabenabfrage")

    monkeypatch.setattr(a, "cockpit_aufgabe", keine_aufgabe)
    monkeypatch.setattr(a, "windows_aufgaben", lambda namen: (
        JETZT - datetime.timedelta(minutes=120), {}))
    e = wz.Ergebnis(26, JETZT, True)
    wz.pruefe_cockpit_frische(a, e, JETZT)
    assert e.zaehlung["nicht_messbar"] == 0
    assert e.zaehlung["dienste_ok"] == (1 if alter == 23 else 0)
    if alter == 23:
        assert e.melden == []
    else:
        assert len(e.melden) == 1
        assert (e.melden[0]["grund"], e.melden[0]["detail"]) == ("cockpit-daten", "quellen")
        assert e.melden[0]["text"].startswith(
            "halte: Alter unbekannt" if alter is None else "halte: 25.0 Stunden alt")


@pytest.mark.parametrize("defekt", ["fehlt", "json", "schema", "zeit"])
@pytest.mark.parametrize("alter", [23, 25])
def test_e16_defekte_huelle_verdeckt_lesbare_quellen_nicht(tmp_path, monkeypatch, defekt, alter):
    """E16 Runde 3: Teil-Lesefehler separat melden, Frische weiter prüfen."""
    from cockpit_erzeuger import QUELLEN

    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path))
    daten = tmp_path / "assets/daten"
    daten.mkdir(parents=True)
    (daten / "index.json").write_text(json.dumps({
        "sammler_lauf_um": JETZT.isoformat(), "quellen": ["system"]}), encoding="utf-8")
    for q in QUELLEN:
        if q == "system":
            if defekt != "fehlt":
                inhalt = {"json": "{", "schema": "{}",
                          "zeit": '{"erzeugt_um": "kaputt"}'}[defekt]
                (daten / f"{q}.json").write_text(inhalt, encoding="utf-8")
            continue
        stunden = alter if q == "halte" else 23
        (daten / f"{q}.json").write_text(json.dumps({
            "erzeugt_um": (JETZT - datetime.timedelta(hours=stunden)).isoformat(),
            "zustand": "ok", "fehler": None}), encoding="utf-8")
    a = wz.Aussen()
    monkeypatch.setattr(a, "cockpit_aufgabe", lambda name: pytest.fail("Index belegt Betrieb"))
    monkeypatch.setattr(a, "windows_aufgaben", lambda namen: (
        JETZT - datetime.timedelta(minutes=120), {}))
    e = wz.Ergebnis(26, JETZT, True)
    wz.pruefe_cockpit_frische(a, e, JETZT)
    assert e.zaehlung["nicht_messbar"] == 1
    assert any("cockpit-daten system: Hülle nicht" in w["text"] for w in e.warnungen)
    assert e.zaehlung["dienste_ok"] == 0
    if alter == 25:
        assert len(e.melden) == 1
        assert (e.melden[0]["grund"], e.melden[0]["detail"]) == ("cockpit-daten", "quellen")
        assert e.melden[0]["text"].startswith("halte: 25.0 Stunden alt")
    else:
        assert e.melden == []


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_laufwerke_folgen_system_ort(tmp_path, monkeypatch):
    """Faengt: die Platten-Pruefung misst weiter ein fest eingebautes System-Laufwerk."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/worker_systemzustand.py")
    lw = tmp_path.drive.upper()
    # Erwartung fest gepinnt statt aus der Produktions-Konstante gebaut (Audit Runde 3, #4205):
    # C: und Laufwerk des Orts (hier das Temp-Verzeichnis) bleiben die Basis; das Zusatz-Laufwerk G:
    # (Hans 2026-12-12, #4205) bleibt ueberwacht, solange die alte Platte steckt. Die Zeile ist als
    # C24-Restzeile in RESTZEILEN_2_3_C34 (tests/test_ks_bau_lauf_messung.py) ausgewiesen.
    zusatz = "G:"
    assert modul.LAUFWERKE == tuple(x for x in dict.fromkeys(("C:", lw, zusatz)) if x)
