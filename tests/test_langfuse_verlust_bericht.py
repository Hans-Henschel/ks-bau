"""Tests fuer scripts/langfuse_verlust_bericht.py (W-LANGFUSE-LAST-1, S2) — nur Attrappen, kein Netz."""
import json
from collections import Counter
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import langfuse_verlust_bericht as lvb  # noqa: E402
import spuren_backend  # noqa: E402

T0 = datetime(2026, 10, 24, 10, 0, 0, tzinfo=timezone.utc)
STEP = lvb.STEP_S


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _huelle(welle="W-X", set_id="ticket-9001", anlass="pruefung", kennung=None, start=T0, ende=None):
    md = {"welle_id": welle, "set_id": set_id, "anlass": anlass}
    if kennung:
        md["pruefung_id"] = kennung
    return {"id": "o%d" % id(md), "traceId": "t%d" % id(md), "startTime": _iso(start),
            "endTime": _iso(ende or start + timedelta(seconds=30)), "metadata": md, "isRootObservation": True}


def _mitschrift(welle="W-X", kennung="aaaaaaaaaaaa", set_id="ticket-9001", zeit=T0, zeilen=("GO", "GO")):
    return {"datei": "x.log", "welle": welle, "kennung": kennung, "set_id": set_id, "zeit": zeit,
            "zeilen": list(zeilen)}


def _zaehler_ok(fehler=0.0):
    """Lueckenlose Zaehler ueber 10 Minuten um T0; optional send_failed-Delta."""
    t = T0.timestamp()
    punkte = [t - 900 + i * STEP for i in range(31)]
    sent = [(p, float(i)) for i, p in enumerate(punkte)]
    up = [(p, 1000.0 + i * STEP) for i, p in enumerate(punkte)]
    z = {"accepted": lvb.segmentiere(sent, up), "sent": lvb.segmentiere(sent, up),
         "refused": None, "enqueue_failed": None,
         "send_failed": lvb.segmentiere([(p, fehler if i > 14 else 0.0) for i, p in enumerate(punkte)], up) if fehler else None}
    summen = {n: (sum(d for _a, _b, d, art in iv) if iv else 0.0) for n, iv in z.items()}
    return {"intervalle": z, "summen": summen, "luecken": [], "resets": []}


# ---------------------------------------------------------------- Zaehler
def test_segmentiere_reset_durch_fallenden_zaehler():
    z = [(0.0, 10.0), (60.0, 20.0), (120.0, 3.0), (180.0, 8.0)]
    iv = lvb.segmentiere(z, [])
    assert [i[3] for i in iv] == ["normal", "reset", "normal"]
    assert sum(i[2] for i in iv) == 10 + 3 + 5


def test_segmentiere_reset_durch_uptime_trotz_steigendem_zaehler():
    z = [(0.0, 10.0), (60.0, 50.0)]
    up = [(0.0, 5000.0), (60.0, 20.0)]
    iv = lvb.segmentiere(z, up)
    assert iv[0][3] == "reset" and iv[0][2] == 50.0


def test_segmentiere_luecke_liefert_kein_delta():
    z = [(0.0, 10.0), (600.0, 99.0)]
    iv = lvb.segmentiere(z, [])
    assert iv == [(0.0, 600.0, 0.0, "luecke")]


def test_prom_bereich_zerlegt_lange_fenster(monkeypatch):
    aufrufe = []

    def fake(pfad, params):
        aufrufe.append(params)
        return {"status": "success", "data": {"result": [{"metric": {}, "values": [[params["start"], "1"]]}]}}

    monkeypatch.setattr(lvb, "_prom_get", fake)
    lvb.prom_bereich("x", T0, T0 + timedelta(seconds=STEP * lvb.PROM_MAX_PUNKTE * 2 + 5))
    assert len(aufrufe) >= 3


def test_zaehler_lesen_ohne_otelcol_job_ist_nicht_messbar(monkeypatch):
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    z = lvb.zaehler_lesen(T0, T0 + timedelta(hours=1))
    assert "fehler" in z and "otelcol" in z["fehler"]


def test_zaehler_lesen_prometheus_aus(monkeypatch):
    def aus(p, q):
        raise lvb.QuelleFehler("Prometheus nicht lesbar (URLError)")

    monkeypatch.setattr(lvb, "_prom_get", aus)
    assert "nicht lesbar" in lvb.zaehler_lesen(T0, T0 + timedelta(hours=1))["fehler"]


def test_fehler_im_zeitraum_fehlt_bei_fehlendem_zaehler():
    assert lvb.fehler_im_zeitraum({"fehler": "x"}, 0, 1) == ("fehlt", 0)


def test_fehler_im_zeitraum_zaehlt_sendefehler():
    status, n = lvb.fehler_im_zeitraum(_zaehler_ok(fehler=3.0), T0.timestamp() - 100, T0.timestamp())
    assert status == "ok" and n > 0


# ---------------------------------------------------------------- Klassifikation
def test_klasse_gefunden():
    hs = [lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa")), lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa"))]
    r = lvb.klassifiziere([_mitschrift()], hs, _zaehler_ok())
    assert r[0]["klasse"] == "gefunden"


def test_ziffern_kennung_als_zahl_aus_langfuse_wird_text():
    """Langfuse liefert eine rein numerische Kennung als JSON-Zahl (Messung 2026-10-24) — kein falscher Verlust."""
    roh = _huelle(kennung="x")
    roh["metadata"]["pruefung_id"] = 208372316606
    roh2 = _huelle(kennung="x")
    roh2["metadata"]["pruefung_id"] = 123456789
    assert lvb.als_huelle(roh)["pruefung_id"] == "208372316606"
    assert lvb.als_huelle(roh2)["pruefung_id"] == "000123456789"
    hs = [lvb.als_huelle(roh), lvb.als_huelle(roh)]
    r = lvb.klassifiziere([_mitschrift(kennung="208372316606")], hs, _zaehler_ok())
    assert r[0]["klasse"] == "gefunden"
    roh3 = _huelle(kennung="x")
    roh3["metadata"]["pruefung_id"] = 208372316606.0
    assert lvb.als_huelle(roh3)["pruefung_id"] == "208372316606"


def test_klasse_a_bei_geschwister_huelle_ohne_eigene():
    geschwister = lvb.als_huelle(_huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(minutes=2)))
    r = lvb.klassifiziere([_mitschrift()], [geschwister], _zaehler_ok())
    assert r[0]["klasse"] == "a"


def test_klasse_a_bei_nur_einer_von_zwei_huellen():
    hs = [lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa")),
          lvb.als_huelle(_huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(minutes=2)))]
    r = lvb.klassifiziere([_mitschrift()], hs, _zaehler_ok())
    assert r[0]["klasse"] == "a"


def test_collector_fehler_allein_ohne_geschwister_ist_nicht_a():
    """S0-Regel: Zaehler gelten fuer alle Sets; ohne Geschwister-Huelle der Welle kein a."""
    r = lvb.klassifiziere([_mitschrift()], [], _zaehler_ok(fehler=2.0))
    assert r[0]["klasse"] == "b" and not r[0]["belegt"]


def test_klasse_a_belegt_nur_mit_zaehlerfehlern():
    geschwister = lvb.als_huelle(_huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(minutes=2)))
    ohne = lvb.klassifiziere([_mitschrift()], [geschwister], _zaehler_ok())
    mit = lvb.klassifiziere([_mitschrift()], [geschwister], _zaehler_ok(fehler=2.0))
    assert ohne[0]["klasse"] == "a" and not ohne[0]["belegt"]
    assert mit[0]["klasse"] == "a" and mit[0]["belegt"] and "BELEGT" in mit[0]["grund"]


def test_offene_geschwister_huelle_ohne_ende_zaehlt_als_ueberlappung():
    roh = _huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(hours=1))
    roh["endTime"] = None
    r = lvb.klassifiziere([_mitschrift()], [lvb.als_huelle(roh)], _zaehler_ok(), T0)
    assert r[0]["klasse"] == "a"
    # offene Huelle zaehlt hoechstens HUELLEN_VORLAUF_S ab Start (Messung: laengste Pruef-Huelle 5828 s)
    alt = _huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(hours=3))
    alt["endTime"] = None
    r2 = lvb.klassifiziere([_mitschrift()], [lvb.als_huelle(alt)], _zaehler_ok(), T0)
    assert r2[0]["klasse"] == "b"


def test_geschwister_art_steht_im_grund_auch_bau_huellen():
    bau = lvb.als_huelle(_huelle(anlass="bau", kennung=None, start=T0 - timedelta(minutes=2)))
    r = lvb.klassifiziere([_mitschrift()], [bau], _zaehler_ok(), T0)
    assert r[0]["klasse"] == "a" and "bau 1" in r[0]["grund"]


def test_huellen_vorlauf_deckt_die_gemessene_laengste_huelle():
    assert lvb.HUELLEN_VORLAUF_S >= 5828


def test_geschwister_huelle_die_vorher_endete_zaehlt_nicht():
    alt = lvb.als_huelle(_huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(hours=3),
                                 ende=T0 - timedelta(hours=2)))
    r = lvb.klassifiziere([_mitschrift()], [alt], _zaehler_ok())
    assert r[0]["klasse"] == "b"


def test_geschwister_huelle_mit_start_vor_fenster_aber_ueberlappend_zaehlt():
    lang = lvb.als_huelle(_huelle(kennung="bbbbbbbbbbbb", start=T0 - timedelta(minutes=11),
                                  ende=T0 - timedelta(minutes=5)))
    r = lvb.klassifiziere([_mitschrift()], [lang], _zaehler_ok())
    assert r[0]["klasse"] == "a"


def test_klasse_b_ohne_geschwister_bei_gesundem_zaehler():
    r = lvb.klassifiziere([_mitschrift()], [], _zaehler_ok())
    assert r[0]["klasse"] == "b"


def test_ohne_zaehler_und_ohne_geschwister_ist_unklar_nicht_b():
    r = lvb.klassifiziere([_mitschrift()], [], {"fehler": "Zaehler weg"})
    assert r[0]["klasse"] == "unklar" and "Zaehler fehlt" in r[0]["grund"]


def test_klare_test_mitschrift_ist_b_auch_ohne_zaehler():
    for welle in ("W-LANGSTACK-ZUORDNUNG-1", "TEST-e4"):
        r = lvb.klassifiziere([_mitschrift(welle=welle)], [], {"fehler": "Zaehler weg"})
        assert r[0]["klasse"] == "b" and "Test" in r[0]["grund"]


def test_teilabdeckung_ist_zaehler_fehlt_teilweise():
    z = _zaehler_ok()
    t = T0.timestamp()
    status, _n = lvb.fehler_im_zeitraum(z, t - 3000, t)          # Fenster beginnt vor den Messpunkten
    assert status == "teilweise"
    gekuerzt = dict(z, intervalle=dict(z["intervalle"], sent=[iv for iv in z["intervalle"]["sent"] if iv[0] >= t - 300]))
    r = lvb.klassifiziere([_mitschrift()], [], gekuerzt)
    assert r[0]["klasse"] == "unklar" and "teilweise" in r[0]["grund"]


def test_luecke_im_fenster_ist_teilweise():
    z = _zaehler_ok()
    z["luecken"] = [(T0.timestamp() - 400, T0.timestamp() - 200)]
    assert lvb.fehler_im_zeitraum(z, T0.timestamp() - 600, T0.timestamp())[0] == "teilweise"


def test_klasse_unklar_wenn_zaehler_fehlt_und_welle_sonst_sendet():
    spaet = lvb.als_huelle(_huelle(kennung="cccccccccccc", start=T0 + timedelta(hours=2)))
    r = lvb.klassifiziere([_mitschrift()], [spaet], {"fehler": "Zaehler weg"})
    assert r[0]["klasse"] == "unklar"


def test_einzeilige_mitschrift_mit_einer_huelle_ist_gefunden():
    hs = [lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa"))]
    r = lvb.klassifiziere([_mitschrift(zeilen=("GO",))], hs, _zaehler_ok())
    assert r[0]["klasse"] == "gefunden"


def test_urteil_abgleich_meldet_abweichung():
    h = lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa"))
    h["feedback_stats"] = {spuren_backend.URTEIL_NAME: {"n": 1, "values": {"GO": 1}}}
    kl = [dict(_mitschrift(zeilen=("GO", "NO-GO")), klasse="gefunden")]
    assert len(lvb.urteil_abgleich(kl, [h])) == 1


# ---------------------------------------------------------------- Bau
def test_bau_zuordnung_mit_toleranz():
    ende = T0 + timedelta(seconds=100)
    huelle = lvb.als_huelle(_huelle(anlass="bau", start=T0, ende=ende))
    ok = {"ts": ende + timedelta(seconds=lvb.BAU_TOLERANZ_S / 2), "welle": "W-X", "set_id": "ticket-9001"}
    zu_weit = {"ts": ende + timedelta(seconds=lvb.BAU_TOLERANZ_S * 4), "welle": "W-X", "set_id": "ticket-9001"}
    zug, ohne = lvb.bau_zuordnen([ok, zu_weit], [huelle])
    assert zug == 1 and ohne == [zu_weit]


def test_bau_zuordnung_vergleicht_cli_und_model():
    ende = T0 + timedelta(seconds=100)
    h1 = _huelle(anlass="bau", start=T0, ende=ende)
    h1["metadata"].update(cli="claude", model="m-eins")
    h2 = _huelle(anlass="bau", start=T0, ende=ende)
    h2["metadata"].update(cli="claude", model="m-zwei")
    hs = [lvb.als_huelle(h1), lvb.als_huelle(h2)]
    e1 = {"ts": ende, "welle": "W-X", "set_id": "ticket-9001", "cli": "claude", "model": "m-eins"}
    e2 = {"ts": ende, "welle": "W-X", "set_id": "ticket-9001", "cli": "claude", "model": "m-zwei"}
    e3 = {"ts": ende, "welle": "W-X", "set_id": "ticket-9001", "cli": "claude", "model": "m-drei"}
    assert lvb.bau_zuordnen([e1, e2], hs)[0] == 2
    zug, ohne = lvb.bau_zuordnen([e1, e3], hs)
    assert zug == 1 and ohne == [e3]


def test_bau_huelle_wird_nur_einmal_vergeben():
    ende = T0 + timedelta(seconds=100)
    huelle = lvb.als_huelle(_huelle(anlass="bau", start=T0, ende=ende))
    e = {"ts": ende, "welle": "W-X", "set_id": "ticket-9001"}
    zug, ohne = lvb.bau_zuordnen([e, dict(e)], [huelle])
    assert zug == 1 and len(ohne) == 1


# ---------------------------------------------------------------- Graph
def _checkpoint_db(pfad, eintraege):
    con = sqlite3.connect(str(pfad))
    con.execute("create table checkpoints (thread_id text, checkpoint_id text, metadata blob)")
    for tid, cid, meta in eintraege:
        con.execute("insert into checkpoints values (?,?,?)", (tid, cid, json.dumps(meta).encode()))
    con.commit()
    con.close()


def _uuid6(t):
    n = int((t - datetime(1582, 10, 15, tzinfo=timezone.utc)).total_seconds() * 1e7)
    h = "%08x%04x%04x" % (n >> 28, (n >> 12) & 0xFFFF, 0x6000 | (n & 0xFFF))
    return "%s-%s-%s-8000-000000000000" % (h[:8], h[8:12], h[12:16])


def test_graph_laeufe_zaehlen_input_checkpoints(tmp_path):
    ordner = tmp_path / "Bau_System_ticket-9001" / "_runtime"
    ordner.mkdir(parents=True)
    _checkpoint_db(ordner / "graph_checkpoints.sqlite", [
        ("W-X", _uuid6(T0), {"source": "input", "step": -1}),
        ("W-X", _uuid6(T0 + timedelta(seconds=5)), {"source": "loop", "step": 0}),
        ("W-Y", _uuid6(T0 - timedelta(days=3)), {"source": "input", "step": -1}),
    ])
    r = lvb.graph_laeufe_lokal([(tmp_path / "Bau_System_ticket-9001", "ticket-9001")], T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert r["zaehler"] == {("ticket-9001", "W-X"): 1}


def test_graph_wurzel_ohne_lauf_ende(monkeypatch):
    mit = _huelle(welle="W-A")
    ohne = _huelle(welle="W-B")
    ende = {"traceId": mit["traceId"]}

    def fake(methode, pfad, params=None, body=None):
        name = params["name"]
        return {"data": [mit, ohne] if name == "LangGraph" else [ende], "meta": {}}

    monkeypatch.setattr(spuren_backend, "_anfrage", fake)
    r = lvb.graph_gegenseite(T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert [w["welle"] for w in r["ohne_ende"]] == ["W-B"]


def test_graph_gegenseite_langfuse_aus(monkeypatch):
    def aus(*a, **k):
        raise spuren_backend.SpurenBackendFehler("Langfuse nicht erreichbar bei /x (URLError)")

    monkeypatch.setattr(spuren_backend, "_anfrage", aus)
    assert "nicht erreichbar" in lvb.graph_gegenseite(T0, T0 + timedelta(hours=1))["fehler"]


# ---------------------------------------------------------------- Dateien
def test_mitschriften_und_bau_berichte_lesen(tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    rt = wt / "_runtime"
    (rt / "bau_berichte").mkdir(parents=True)
    log = rt / "W-X_gegencheck_aaaaaaaaaaaa.log"
    log.write_text("=== Gegencheck-Befund ===\n  [claude/opus] Verdikt: GO\n  [opencode/x] LAUF-FEHLER (IO)\n", encoding="utf-8")
    os.utime(log, (T0.timestamp(), T0.timestamp()))
    (rt / "bau_berichte" / "W-X.jsonl").write_text(
        json.dumps({"ts": T0.isoformat(), "welle_id": "W-X", "set_id": "ticket-9001", "cli": "c", "model": "m"}) + "\n", encoding="utf-8")
    ms = lvb.mitschriften_lesen([(wt, "ticket-9001")], T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert ms[0]["kennung"] == "aaaaaaaaaaaa" and ms[0]["zeilen"] == ["GO", "LAUF-FEHLER"]
    bb = lvb.bau_berichte_lesen([(wt, "ticket-9001")], T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert len(bb) == 1 and bb[0]["welle"] == "W-X"


# ---------------------------------------------------------------- K108
def test_k108_ok_und_verletzt(tmp_path):
    ok = tmp_path / "ok.yaml"
    ok.write_text("service:\n  pipelines:\n    traces/l:\n      processors: [batch, attributes/ks]\n      exporters: [otlphttp/langfuse]\n", encoding="utf-8")
    assert lvb.k108_pruefen(ok).startswith("ok")
    schlecht = tmp_path / "schlecht.yaml"
    schlecht.write_text("service:\n  pipelines:\n    traces/l:\n      processors: [filter/x, batch]\n      exporters: [otlphttp/langfuse]\n", encoding="utf-8")
    assert lvb.k108_pruefen(schlecht).startswith("VERLETZT")
    assert lvb.k108_pruefen(tmp_path / "gibtsnicht.yaml").startswith("nicht pruefbar")


def test_echte_collector_konfig_hat_keine_auswahl():
    ergebnis = lvb.k108_pruefen()
    assert ergebnis.startswith("ok") and "filter/auto_freigabe" in ergebnis, ergebnis


_BEDINGUNG = ('span.name == "claude_code.tool.blocked_on_user" and span.attributes["decision"] == "accept" '
              'and span.attributes["source"] == "config"')


def _k108(tmp_path, name="filter/auto_freigabe", block=None):
    """Konfiguration mit genau einem Prozessor `name` in der Langfuse-Strecke."""
    block = {"error_mode": "ignore", "trace_conditions": [_BEDINGUNG]} if block is None else block
    pfad = tmp_path / "k108.yaml"
    pfad.write_text(json.dumps({"processors": {name: block}, "service": {"pipelines": {"traces/l": {
        "processors": [name, "batch"], "exporters": ["otlphttp/langfuse"]}}}}), encoding="utf-8")  # JSON ist YAML
    return lvb.k108_pruefen(pfad)


def test_k108_exakte_ausnahme_ist_ok_und_wird_genannt(tmp_path):
    ergebnis = _k108(tmp_path)
    assert ergebnis.startswith("ok") and "Ausnahme filter/auto_freigabe" in ergebnis, ergebnis


@pytest.mark.parametrize("name, block", [
    pytest.param("filter/auto_freigabe", {"error_mode": "ignore", "trace_conditions": [
        _BEDINGUNG.replace(' and span.attributes["source"] == "config"', "")]}, id="verbreitert"),
    pytest.param("filter/auto_freigabe", {"error_mode": "ignore", "trace_conditions": [
        _BEDINGUNG, 'span.name == "claude_code.tool.execution"']}, id="zweite-bedingung"),
    pytest.param("filter/auto_freigabe", {"error_mode": "ignore", "trace_conditions": [_BEDINGUNG],
                                          "metric_conditions": ["true"]}, id="zusatzschluessel"),
    pytest.param("filter/fremd", None, id="fremder-filter"),
    pytest.param("probabilistic_sampler", {"sampling_percentage": 50}, id="sampler"),
    pytest.param("tail_sampling", {"policies": []}, id="tail-sampler"),
])
def test_k108_jede_abweichung_bleibt_verletzt(tmp_path, name, block):
    ergebnis = _k108(tmp_path, name, block)
    assert ergebnis == "VERLETZT: traces/l: %s" % name, ergebnis


@pytest.mark.parametrize("prozessoren", [
    pytest.param(["attributes/force", "filter/auto_freigabe", "batch"], id="zweite-stelle"),
    pytest.param(["filter/auto_freigabe", "attributes/force", "filter/auto_freigabe"], id="doppelt"),
])
def test_k108_ausnahme_nur_einmal_und_als_erster_prozessor(tmp_path, prozessoren):
    pfad = tmp_path / "k108.yaml"
    block = {"error_mode": "ignore", "trace_conditions": [_BEDINGUNG]}
    pfad.write_text(json.dumps({"processors": {"filter/auto_freigabe": block}, "service": {"pipelines": {"traces/l": {
        "processors": prozessoren, "exporters": ["otlphttp/langfuse"]}}}}), encoding="utf-8")
    ergebnis = lvb.k108_pruefen(pfad)
    assert ergebnis == ("VERLETZT: traces/l: filter/auto_freigabe (Ausnahme gilt nur als erster Prozessor "
                        "und genau einmal)"), ergebnis


# ---------------------------------------------------------------- absichtlich verworfene Menge
def _bericht_mit_zaehlern(monkeypatch, tmp_path, verworfen, ab_punkt=0, angenommen=(0, 100), gesendet=(0, 60),
                          uptime=None):
    """Bericht aus Prometheus-Attrappe; `verworfen` = Messwerte des Filter-Zaehlers ([] = Serie nie angelegt),
    die erst am Messpunkt `ab_punkt` beginnen; None als Wert = Messpunkt fehlt."""
    t = T0.timestamp()
    abfragen = []

    def prom(pfad, params):
        q = params["query"]
        abfragen.append(q)
        start = 0
        if "filter_spans" in q:
            werte, start = verworfen, ab_punkt
        elif q.startswith("otelcol_process_uptime"):
            werte = uptime or [1000 + i * STEP for i in range(len(angenommen))]
        elif "accepted" in q:
            werte = angenommen
        elif "sent_spans" in q:
            werte = gesendet
        else:
            werte = []
        punkte = [[t + i * STEP, str(v)] for i, v in enumerate(werte, start) if v is not None]
        serien = [{"metric": {}, "values": punkte}] if punkte else []
        return {"status": "success", "data": {"result": serien}}

    monkeypatch.setattr(lvb, "_prom_get", prom)
    z = lvb.zaehler_lesen(T0, T0 + timedelta(minutes=5), vorlauf_s=0)
    d = _leer_lauf(monkeypatch, tmp_path)
    d["zaehler"] = z
    return d, abfragen


def test_verworfene_menge_steht_im_satz_und_in_der_tabelle(monkeypatch, tmp_path):
    d, abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [2, 42])
    assert "nahm 100 Spuren an und gab 60 an Langfuse weiter" in lvb._zusammenfassung(d)[1]
    _pruefe_verworfen(d, "mindestens 40", "mindestens 40")
    # Am eigenen Collector v0.158.0 gemessen: Textformat mit `_`, Prometheus 3 (UTF-8-Abfrage) mit `.`
    (abfrage,) = {q for q in abfragen if "filter_spans" in q}
    muster = re.search(r'__name__=~"([^"]+)"', abfrage).group(1)
    for gemessen in ("otelcol_processor_filter_spans.filtered", "otelcol_processor_filter_spans_filtered"):
        assert re.fullmatch(muster, gemessen), gemessen
    assert 'filter="filter/auto_freigabe"' in abfrage


def _pruefe_verworfen(d, satz, zelle):
    assert "absichtlich verworfen %s (filter/auto_freigabe)" % satz in lvb._zusammenfassung(d)[1], lvb._zusammenfassung(d)[1]
    assert "| verworfen_auto_freigabe | %s |" % zelle in lvb.bericht_text(d)


def _pruefe_uebrige(d, angenommen, gesendet):
    z = d["zaehler"]
    assert "fehler" not in z, z
    assert z["summen"]["accepted"] == angenommen and z["summen"]["sent"] == gesendet
    assert lvb.fehler_im_zeitraum(z, T0.timestamp(), T0.timestamp() + STEP) == ("ok", 0)


def test_fehlender_filter_zaehler_ist_nicht_messbar_statt_null(monkeypatch, tmp_path):
    d, _abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [])
    text = "nicht messbar (Zähler ohne Messpunkt im Fenster)"
    _pruefe_verworfen(d, text, "absichtlich verworfen " + text)


def test_junge_filter_serie_mit_einem_punkt_laesst_uebrige_zaehler_stehen(monkeypatch, tmp_path):
    d, _abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [40], ab_punkt=1)
    _pruefe_uebrige(d, 100, 60)
    _pruefe_verworfen(d, "mindestens 0", "mindestens 0")


def test_filter_abfrage_scheitert_laesst_uebrige_zaehler_stehen(monkeypatch, tmp_path):
    echt = lvb.prom_bereich

    def nur_filter_kaputt(abfrage, *a, **k):
        if "filter_spans" in abfrage:
            raise lvb.QuelleFehler("Prometheus nicht lesbar (URLError)")
        return echt(abfrage, *a, **k)

    monkeypatch.setattr(lvb, "prom_bereich", nur_filter_kaputt)
    d, _abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [2, 42])
    assert d["zaehler"]["summen"]["accepted"] == 100 and d["zaehler"]["summen"]["sent"] == 60
    assert d["zaehler"]["verworfen"] == "nicht messbar (Prometheus nicht lesbar (URLError))"


def test_filter_serie_ab_spaeterem_punkt_heisst_mindestens_null(monkeypatch, tmp_path):
    d, _abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [40, 40], ab_punkt=1, angenommen=[0, 100, 100],
                                         gesendet=[0, 60, 60])
    _pruefe_verworfen(d, "mindestens 0", "mindestens 0")


def test_filter_punkte_nur_im_vorlauf_sind_nicht_messbar(monkeypatch, tmp_path):
    # Punkte bei T0-120 s und T0-60 s: im Vorlauf gelesen, im Berichtsfenster liegt keiner
    d, _abfragen = _bericht_mit_zaehlern(monkeypatch, tmp_path, [2, 42], ab_punkt=-2)
    text = "nicht messbar (Zähler ohne Messpunkt im Fenster)"
    _pruefe_verworfen(d, text, "absichtlich verworfen " + text)


# ---------------------------------------------------------------- ClickHouse / Platte
def test_clickhouse_fehler_wird_nicht_messbar(monkeypatch):
    def aus(sql):
        raise lvb.QuelleFehler("docker nicht ausfuehrbar (OSError)")

    monkeypatch.setattr(lvb, "_clickhouse", aus)
    w = lvb.clickhouse_werte(T0 - timedelta(hours=1), T0)
    assert all(str(v).startswith(lvb.NICHT_MESSBAR) for v in w.values())


def test_clickhouse_ram_ist_spitze_im_fenster_aus_dem_log(monkeypatch):
    gesehen = []

    def ch(sql):
        gesehen.append(sql)
        if "asynchronous_metric_log" in sql:
            return "100\t2557517824"
        if "system.metric_log" in sql:
            return "0\t0"                                   # leere Tabelle: nie als 0 melden
        return "7"

    monkeypatch.setattr(lvb, "_clickhouse", ch)
    w = lvb.clickhouse_werte(T0 - timedelta(hours=1), T0)
    assert w["ram_spitze"] == 2557517824
    assert str(w["ram_tracking_spitze"]).startswith(lvb.NICHT_MESSBAR) and "leer" in w["ram_tracking_spitze"]
    assert any("toDateTime(%d)" % T0.timestamp() in q for q in gesehen)
    assert not any("asynchronous_metrics " in q or "asynchronous_metrics\n" in q for q in gesehen)


def test_groesse_bytes_und_volumen_nur_ks_langfuse(monkeypatch):
    assert lvb.groesse_bytes("1.542GB") == 1542000000 and lvb.groesse_bytes("20.85kB") == 20850 and lvb.groesse_bytes("0B") == 0
    antwort = json.dumps({"Volumes": [
        {"Name": "ks-langfuse_langfuse_minio_data", "Size": "1.5GB"},
        {"Name": "ks-langfuse_langfuse_clickhouse_data", "Size": "1.4GB"},
        {"Name": "ks-langfuse-probe4_langfuse_minio_data", "Size": "20kB"}]})
    monkeypatch.setattr(lvb, "_docker_df", lambda: antwort)
    v = lvb.volumen_werte()
    assert sorted(v["werte"]) == ["ks-langfuse_langfuse_clickhouse_data", "ks-langfuse_langfuse_minio_data"]
    monkeypatch.setattr(lvb, "_docker_df", lambda: json.dumps({"Volumes": []}))
    assert "fehler" in lvb.volumen_werte()


def test_platten_zuwachs_legt_stand_an_und_rechnet_clickhouse_und_minio(tmp_path):
    stand = tmp_path / "stand.json"
    vol1 = {"werte": {"ks-langfuse_langfuse_minio_data": 5000, "ks-langfuse_langfuse_clickhouse_data": 3000}}
    erst = lvb.platten_zuwachs({"platte_bytes": 1000}, vol1, stand, T0)
    assert stand.is_file() and all("angelegt" in z[2] for z in erst)
    vol2 = {"werte": {"ks-langfuse_langfuse_minio_data": 5700, "ks-langfuse_langfuse_clickhouse_data": 3100}}
    zweit = {z[0]: z for z in lvb.platten_zuwachs({"platte_bytes": 1500}, vol2, stand, T0 + timedelta(hours=2))}
    assert "+500" in zweit["ClickHouse system.parts"][2] and "2.0 h" in zweit["ClickHouse system.parts"][2]
    assert "+700" in zweit["ks-langfuse_langfuse_minio_data"][2]
    assert "+800" in zweit["Summe Volumes ks-langfuse_*"][2]
    assert zweit["ks-langfuse_langfuse_minio_data"][3] == "docker system df -v"


def test_platten_zuwachs_ohne_quelle_oder_stand_ist_nicht_messbar(tmp_path):
    zeilen = lvb.platten_zuwachs({"platte_bytes": "x"}, {"fehler": "docker weg"}, tmp_path / "s.json", T0)
    assert zeilen and all(lvb.NICHT_MESSBAR in str(z[1]) + str(z[2]) for z in zeilen)
    ohne_stand = lvb.platten_zuwachs({"platte_bytes": 1}, {"werte": {"ks-langfuse_a": 1}}, None, T0)
    assert all(z[2].startswith(lvb.NICHT_MESSBAR) for z in ohne_stand)


def test_sets_je_stunde():
    hs = [lvb.als_huelle(_huelle(set_id="ticket-9001", start=T0)), lvb.als_huelle(_huelle(set_id="ticket-9002", start=T0 + timedelta(minutes=5))),
          lvb.als_huelle(_huelle(set_id="ticket-9001", start=T0 + timedelta(hours=1)))]
    r = lvb.sets_je_stunde(hs, T0 - timedelta(hours=1), T0 + timedelta(hours=3))
    assert sorted(r.values()) == [1, 2]


# ---------------------------------------------------------------- Gesamtlauf
def test_gesamtlauf_schreibt_bericht_mit_zusammenfassung_zuerst(monkeypatch, tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    (wt / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(lvb, "worktrees", lambda *a: [(wt, "ticket-9001")])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "42")
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    d = lvb.sammle(T0 - timedelta(hours=24), T0, tmp_path / "stand.json", jetzt=T0)
    text = lvb.bericht_text(d)
    assert text.index("## Zusammenfassung") < text.index("## Z-A")
    assert "nicht messbar" in text
    pfad = lvb.schreibe_bericht(text, T0, tmp_path / "out")
    assert pfad.name == "langfuse_verlust_bericht_2026-10-24.md" and pfad.is_file()
    assert lvb.schreibe_bericht(text, T0, tmp_path / "out") != pfad


def test_gesamtlauf_langfuse_aus_meldet_nicht_messbar_statt_null(monkeypatch, tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    (wt / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(lvb, "worktrees", lambda *a: [(wt, "ticket-9001")])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1")

    def aus(*a, **k):
        raise spuren_backend.SpurenBackendFehler("Langfuse nicht erreichbar bei /x (URLError)")

    monkeypatch.setattr(spuren_backend, "_anfrage", aus)
    d = lvb.sammle(T0 - timedelta(hours=24), T0, None, jetzt=T0)
    text = lvb.bericht_text(d)
    assert d["huellen_fehler"] and "nicht messbar" in text


# ---------------------------------------------------------------- nie still 0
def test_zaehler_serie_unter_zwei_punkten_ist_nicht_messbar(monkeypatch):
    def prom(pfad, params):
        t = T0.timestamp()
        werte = [[t, "1"]] if "sent" in params["query"] else [[t, "1"], [t + 60, "2"]]
        return {"status": "success", "data": {"result": [{"metric": {}, "values": werte}]}}

    monkeypatch.setattr(lvb, "_prom_get", prom)
    z = lvb.zaehler_lesen(T0, T0 + timedelta(minutes=5))
    assert "fehler" in z and "Messpunkt" in z["fehler"]


def test_graph_ohne_checkpoint_datei_ist_nicht_messbar(tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    (wt / "_runtime").mkdir(parents=True)
    r = lvb.graph_laeufe_lokal([(wt, "ticket-9001")], T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert "fehler" in r and "Checkpoint" in r["fehler"]


def _leer_lauf(monkeypatch, tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    (wt / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(lvb, "worktrees", lambda *a: [(wt, "ticket-9001")])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1")
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    return lvb.sammle(T0 - timedelta(hours=24), T0, None, jetzt=T0)


def test_nur_sitzungs_huellen_gelten_als_leere_quelle(monkeypatch, tmp_path):
    """Nachtraege verdecken keinen Totalausfall der laufenden Aufzeichnung.

    Nachbar test_ohne_mitschriften_checkpoints_baulogs_steht_nicht_messbar_statt_null
    hat ueberhaupt keine Huellen. Kein Nachweis einer geaenderten Langfuse-API.
    """
    _leer_lauf(monkeypatch, tmp_path)
    monkeypatch.setattr(lvb, 'beobachtungen', lambda *a: ([_huelle(anlass='sitzung')], False))
    with pytest.raises(lvb.QuelleFehler, match='Quelle leer'):
        lvb.huellen_lesen(T0 - timedelta(hours=24), T0)
    d = lvb.sammle(T0 - timedelta(hours=24), T0, None, jetzt=T0)
    assert 'Quelle leer' in d['huellen_fehler']
    assert 'nicht messbar: Quelle leer' in lvb.bericht_text(d)
    assert 'Aktive Sets je Stunde: nicht messbar' in lvb.bericht_text(d)


def test_ohne_mitschriften_checkpoints_baulogs_steht_nicht_messbar_statt_null(monkeypatch, tmp_path):
    d = _leer_lauf(monkeypatch, tmp_path)
    text = lvb.bericht_text(d)
    zus = "\n".join(lvb._zusammenfassung(d))
    assert d["mitschriften_fehler"] and d["bau_fehler"] and "fehler" in d["graph_lokal"]
    assert "Quelle leer" in d["huellen_fehler"]
    assert "Prüf-Mitschriften mit Langfuse ist nicht messbar" in zus
    assert "Bau-Berichte nicht messbar" in zus and "Graph-Läufe nicht messbar" in zus
    assert "Von 0 Prüf-Mitschriften" not in text
    assert "nicht messbar: Quelle leer" in text
    assert "Aktive Sets je Stunde: nicht messbar" in text


def test_wortlaut_vermutet_statt_nachweislich(monkeypatch, tmp_path):
    d = _leer_lauf(monkeypatch, tmp_path)
    d["mitschriften_fehler"] = None
    d["huellen_fehler"] = None
    d["klassifiziert"] = [dict(_mitschrift(), klasse="a", belegt=False, grund="x")]
    zus = "\n".join(lvb._zusammenfassung(d))
    assert "nachweislich" not in zus and "Verlust vermutet" in zus


# ---------------------------------------------------------------- Langfuse-Zeitlimit
def test_langfuse_get_setzt_timeout_nur_voruebergehend(monkeypatch):
    gesehen = []

    def anfrage(methode, pfad, params):
        gesehen.append(spuren_backend.HTTP_TIMEOUT_S)
        return {"data": []}

    monkeypatch.setattr(spuren_backend, "_anfrage", anfrage)
    monkeypatch.setattr(spuren_backend, "HTTP_TIMEOUT_S", 10)
    lvb._langfuse_get("/x", {})
    assert gesehen == [lvb.HTTP_TIMEOUT_S] and spuren_backend.HTTP_TIMEOUT_S == 10

    def kaputt(*a, **k):
        raise spuren_backend.SpurenBackendFehler("x")

    monkeypatch.setattr(spuren_backend, "_anfrage", kaputt)
    try:
        lvb._langfuse_get("/x", {})
    except spuren_backend.SpurenBackendFehler:
        pass
    assert spuren_backend.HTTP_TIMEOUT_S == 10


# ---------------------------------------------------------------- Abdeckung, Zeitpunkte, Erklaerungen, leere Quellen
def _huelle_roh(welle="W-X", set_id="ticket-9001", anlass="pruefung", kennung="aaaaaaaaaaaa", start=T0):
    return _huelle(welle=welle, set_id=set_id, anlass=anlass, kennung=kennung, start=start)


def test_bericht_hat_abdeckung_und_blindstelle_und_uebersprungene(monkeypatch, tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    rt = wt / "_runtime"
    (rt / "bau_berichte").mkdir(parents=True)
    (rt / "bau_berichte" / "W-X.jsonl").write_text("kaputt\n", encoding="utf-8")
    monkeypatch.setattr(lvb, "worktrees", lambda *a: [(wt, "ticket-9001")])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1\t1")
    monkeypatch.setattr(lvb, "_docker_df", lambda: json.dumps({"Volumes": [{"Name": "ks-langfuse_x", "Size": "1kB"}]}))
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    d = lvb.sammle(T0 - timedelta(hours=24), T0, None, jetzt=T0)
    text = lvb.bericht_text(d)
    assert "## Abdeckung" in text and "Blindstelle" in text and "Hülle → Sammel-Dienst" in text
    assert "Panel-, Smoke-" in text and "ausgewiesenen Strecken" in "\n".join(lvb._zusammenfassung(d))
    assert d["uebersprungen"]["bau_zeilen"] == 1 and "bau zeilen 1" in text


def test_z_a_listet_reset_und_luecken_zeitpunkte(monkeypatch):
    t = T0.timestamp()
    sent = [(t + i * STEP, float(i)) for i in range(5)] + [(t + 5 * STEP, 1.0)] + [(t + 6 * STEP + 600, 3.0)]
    up = [(p, 1000.0 + (p - t)) for p, _v in sent]

    def prom(pfad, params):
        q = params["query"]
        punkte = up if q.startswith("otelcol_process_uptime") else sent
        return {"status": "success", "data": {"result": [{"metric": {}, "values": [[a, str(b)] for a, b in punkte]}]}}

    monkeypatch.setattr(lvb, "_prom_get", prom)
    z = lvb.zaehler_lesen(T0, T0 + timedelta(hours=1), vorlauf_s=0)
    assert len(z["resets"]) == 1 and len(z["luecken"]) == 1
    assert lvb._zeit_text(z["resets"][0][0]).startswith("2026-10-24T10:0")


def test_e4_erklaerungen_test_vor_telemetrie_und_unerklaert():
    erste = T0
    assert "Test" in lvb.erklaere_checkpoint_ohne_wurzel("TEST-e4", [T0 - timedelta(days=1)], erste)
    assert "Test" in lvb.erklaere_checkpoint_ohne_wurzel("W-ECHT-E4", [T0], erste)
    assert "vor Telemetrie" in lvb.erklaere_checkpoint_ohne_wurzel("W-REAL", [T0 - timedelta(days=1)], erste)
    assert lvb.erklaere_checkpoint_ohne_wurzel("W-REAL", [T0 + timedelta(hours=1)], erste) == "UNERKLAERT"
    assert lvb.erklaere_wurzel_ohne_ende({"welle": "W-REAL"}).startswith("UNERKLAERT")
    assert "Test" in lvb.erklaere_wurzel_ohne_ende({"welle": "TEST-x"})


def test_leere_langfuse_antwort_ist_nicht_messbar_nicht_null(monkeypatch):
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    try:
        lvb.huellen_lesen(T0 - timedelta(hours=1), T0)
        assert False, "leere Huellen muessten QuelleFehler sein"
    except lvb.QuelleFehler as exc:
        assert "Quelle leer" in str(exc)
    assert "leer" in lvb.graph_gegenseite(T0 - timedelta(hours=1), T0)


def test_leere_wurzeln_bei_lokalen_laeufen_sind_nicht_messbar(monkeypatch, tmp_path):
    wt = tmp_path / "Bau_System_ticket-9001"
    ordner = wt / "_runtime"
    ordner.mkdir(parents=True)
    _checkpoint_db(ordner / "graph_checkpoints.sqlite", [("W-X", _uuid6(T0 - timedelta(hours=1)), {"source": "input", "step": -1})])
    monkeypatch.setattr(lvb, "worktrees", lambda *a: [(wt, "ticket-9001")])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1\t1")
    monkeypatch.setattr(lvb, "_docker_df", lambda: json.dumps({"Volumes": []}))
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    d = lvb.sammle(T0 - timedelta(hours=24), T0, None, jetzt=T0)
    assert "fehler" in d["graph_langfuse"] and "Quelle leer" in d["graph_langfuse"]["fehler"]
    assert "Graph-Läufe nicht messbar" in "\n".join(lvb._zusammenfassung(d))


def test_bericht_traegt_bekannte_grenzen_direkt_nach_der_zusammenfassung(monkeypatch, tmp_path):
    d = _leer_lauf(monkeypatch, tmp_path)
    text = lvb.bericht_text(d)
    assert len(lvb.BEKANNTE_GRENZEN) == 5
    assert "## " + lvb.BEKANNTE_GRENZEN_TITEL in text
    for punkt in lvb.BEKANNTE_GRENZEN:
        assert punkt in text
    assert text.index("## Zusammenfassung") < text.index(lvb.BEKANNTE_GRENZEN_TITEL) < text.index("## Abdeckung")


# ---------------------------------------------------------------- Ticket-Ordner (W1d)
class _GitAntwort:
    def __init__(self, pfade):
        self.returncode = 0
        self.stdout = "".join("worktree %s\nHEAD abc\n\n" % p for p in pfade)


def _ticket_attrappe(monkeypatch, tmp_path, git_pfade):
    """Biegt _REPO_ROOT auf tmp_path/Bau_System und faelscht `git worktree list`."""
    haupt = tmp_path / "Bau_System"
    haupt.mkdir()
    monkeypatch.setattr(lvb, "_REPO_ROOT", haupt)
    monkeypatch.setattr(lvb.lastsicht, "run", lambda *a, **k: _GitAntwort([haupt] + list(git_pfade)))
    return haupt, tmp_path / "Bau_System.worktrees"


def test_worktrees_nimmt_ticket_ordner_als_ticket_kennung(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    (dach / "1234").mkdir(parents=True)
    haupt, _ = _ticket_attrappe(monkeypatch, tmp_path, [dach / "1234"])
    wts = lvb.worktrees()
    assert (dach / "1234", "ticket-1234") in wts and (haupt, None) in wts
    assert lvb.ticket_ordner_meldungen() == []


def test_ticket_ordner_unlesbar_oder_unerkannt_wird_laut_gemeldet(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    (dach / "1234").mkdir(parents=True)
    (dach / "abc").mkdir()
    (dach / "9999x").mkdir()
    (dach / "7777").mkdir()  # liegt da, git fuehrt ihn aber nicht
    _ticket_attrappe(monkeypatch, tmp_path, [dach / "1234", dach / "abc", dach / "5555"])
    wts = lvb.worktrees()
    assert [s for _p, s in wts if s] == ["ticket-1234"]
    melde = dict(lvb.ticket_ordner_meldungen())
    assert "keine Ticketnummer" in melde[str(dach / "abc")]
    assert "Ordner fehlt" in melde[str(dach / "5555")]
    assert "nicht als Worktree" in melde[str(dach / "7777")]
    assert "nicht als Worktree" in melde[str(dach / "9999x")]


def test_bericht_hat_abschnitt_ticket_ordner_mit_zaehlungen(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    wt = dach / "1234"
    rt = wt / "_runtime"
    (rt / "bau_berichte").mkdir(parents=True)
    (dach / "abc").mkdir()
    log = rt / "W-X_gegencheck_aaaaaaaaaaaa.log"
    log.write_text("  [claude/opus] Verdikt: GO\n", encoding="utf-8")
    os.utime(log, (T0.timestamp(), T0.timestamp()))
    (rt / "bau_berichte" / "W-X.jsonl").write_text(
        json.dumps({"ts": T0.isoformat(), "welle_id": "W-X", "cli": "c", "model": "m"}) + "\n", encoding="utf-8")
    _checkpoint_db(rt / "graph_checkpoints.sqlite", [("W-X", _uuid6(T0), {"source": "input", "step": -1})])
    _ticket_attrappe(monkeypatch, tmp_path, [wt, dach / "abc"])
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1")
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    d = lvb.sammle(T0 - timedelta(hours=1), T0 + timedelta(hours=1), None, jetzt=T0)
    assert d["ticket_ordner"][0][:1] + d["ticket_ordner"][0][2:] == ("ticket-1234", 1, 1, 1)
    text = lvb.bericht_text(d)
    abschnitt = text[text.index("## Ticket-Ordner"):]
    assert "| ticket-1234 | 1 | 1 | 1 |" in abschnitt
    assert "Nicht gezählt (laut gemeldet)" in abschnitt and "keine Ticketnummer" in abschnitt


def test_bericht_ohne_ticket_ordner_sagt_es_in_einer_zeile(monkeypatch, tmp_path):
    _ticket_attrappe(monkeypatch, tmp_path, [])
    d = _leer_lauf(monkeypatch, tmp_path)
    d["ticket_ordner"], d["ticket_ordner_meldungen"] = [], []
    abschnitt = lvb.bericht_text(d)
    abschnitt = abschnitt[abschnitt.index("## Ticket-Ordner"):]
    assert "Keine Ticket-Ordner" in abschnitt.split("\n## ")[0]


def test_worktrees_aus_einem_ticket_ordner_heraus_findet_das_dach(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    (dach / "1503").mkdir(parents=True)
    (dach / "1504").mkdir()
    haupt = tmp_path / "Bau_System"
    haupt.mkdir()
    monkeypatch.setattr(lvb, "_REPO_ROOT", dach / "1503")
    monkeypatch.setattr(lvb.lastsicht, "run", lambda *a, **k: _GitAntwort([haupt, dach / "1503", dach / "1504"]))
    wts = lvb.worktrees()
    assert (dach / "1503", "ticket-1503") in wts and (dach / "1504", "ticket-1504") in wts and (haupt, None) in wts
    assert lvb.ticket_ordner_meldungen() == []


def test_ticket_kennung_passt_zu_huellen_mit_unbekannt_aber_nicht_zu_fremden_sets():
    assert lvb.passt_set("ticket-1192", "unbekannt") and lvb.passt_set("unbekannt", "ticket-1192")
    assert lvb.passt_set("ticket-1192", None) and lvb.passt_set("ticket-1192", "ticket-1192")
    assert not lvb.passt_set("ticket-1192", "ticket-1193")
    assert not lvb.passt_set("ticket-1192", "set-x")
    assert not lvb.passt_set("set-x", "unbekannt")


def test_mitschrift_aus_ticket_ordner_ist_gefunden_bei_huellen_mit_set_unbekannt():
    hs = [lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa", set_id="unbekannt")) for _ in range(2)]
    r = lvb.klassifiziere([_mitschrift(set_id="ticket-1192")], hs, _zaehler_ok())
    assert r[0]["klasse"] == "gefunden"
    fremd = [lvb.als_huelle(_huelle(kennung="aaaaaaaaaaaa", set_id="ticket-1193")) for _ in range(2)]
    assert lvb.klassifiziere([_mitschrift(set_id="ticket-1192")], fremd, _zaehler_ok())[0]["klasse"] != "gefunden"


def test_graph_wurzeln_mit_set_unbekannt_decken_ticket_laeufe():
    zaehler = Counter({("ticket-1192", "W-X"): 2, ("ticket-1193", "W-X"): 1})
    wurzeln = [{"set_id": "unbekannt", "welle": "W-X"}] * 2 + [{"set_id": "ticket-1193", "welle": "W-X"}]
    wz, md = lvb.graph_wurzeln_zuordnen(zaehler, wurzeln)
    assert md == []
    assert wz[("ticket-1192", "W-X")] == 2 and wz[("ticket-1193", "W-X")] == 1
    assert not any(k not in zaehler for k in wz)


def test_git_ausfall_ist_eine_eigene_laute_meldung(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    (dach / "1234").mkdir(parents=True)
    (tmp_path / "Bau_System").mkdir()
    monkeypatch.setattr(lvb, "_REPO_ROOT", tmp_path / "Bau_System")

    def kaputt(*a, **k):
        raise OSError("kein git")

    monkeypatch.setattr(lvb.lastsicht, "run", kaputt)
    melde = lvb.ticket_ordner_meldungen()
    assert len(melde) == 1 and "git" in melde[0][1] and "nicht ermittelbar" in melde[0][1]
    assert lvb.worktrees() == [(tmp_path / "Bau_System", None)]


def test_graph_mehrdeutige_zuordnung_wird_nicht_geraten():
    zaehler = Counter({("ticket-1192", "W-X"): 1, ("ticket-1193", "W-X"): 1})
    wz, md = lvb.graph_wurzeln_zuordnen(zaehler, [{"set_id": "unbekannt", "welle": "W-X"}])
    assert wz[("ticket-1192", "W-X")] == 0 and wz[("ticket-1193", "W-X")] == 0 and wz[("unbekannt", "W-X")] == 1
    assert md == [{"welle": "W-X", "kennungen": ["ticket-1192", "ticket-1193"], "wurzeln": 1, "fehlbestand": 2}]


def test_bericht_weist_mehrdeutig_laut_aus(monkeypatch, tmp_path):
    gl = {"zaehler": Counter({("ticket-1192", "W-X"): 1, ("ticket-1193", "W-X"): 1}), "dateien": 2,
          "zeiten": {("ticket-1192", "W-X"): [T0], ("ticket-1193", "W-X"): [T0]}}
    gg = {"wurzeln": [{"set_id": "unbekannt", "welle": "W-X", "start": T0, "start_time": "x", "trace_id": "t"}],
          "ohne_ende": [], "abgeschnitten": False}
    monkeypatch.setattr(lvb, "graph_laeufe_lokal", lambda *a, **k: gl)
    monkeypatch.setattr(lvb, "graph_gegenseite", lambda *a, **k: gg)
    d = _leer_lauf(monkeypatch, tmp_path)
    assert len(d["graph_mehrdeutig"]) == 1 and d["graph_fehlt"] == 1 and d["graph_erklaerungen"]["fehlt"] == []
    text = lvb.bericht_text(d)
    assert "Mehrdeutig (nicht zugeordnet" in text and "ticket-1192, ticket-1193" in text
    assert "mehrdeutiger Graph-Zuordnung" in text


def test_git_ausfall_im_ticket_ordner_start_zaehlt_den_start_ordner(monkeypatch, tmp_path):
    dach = tmp_path / "Bau_System.worktrees"
    (dach / "1503" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(lvb, "_REPO_ROOT", dach / "1503")

    def kaputt(*a, **k):
        raise OSError("kein git")

    monkeypatch.setattr(lvb.lastsicht, "run", kaputt)
    git = lvb._git_pfade()
    assert lvb.worktrees(git) == [(dach / "1503", "ticket-1503")]
    melde = lvb.ticket_ordner_meldungen(git)
    assert len(melde) == 1 and "nur der Start-Ordner" in melde[0][1]
    monkeypatch.setattr(lvb, "_prom_get", lambda p, q: {"status": "success", "data": {"result": []}})
    monkeypatch.setattr(lvb, "_clickhouse", lambda sql: "1")
    monkeypatch.setattr(spuren_backend, "_anfrage", lambda *a, **k: {"data": [], "meta": {}})
    d = lvb.sammle(T0 - timedelta(hours=1), T0 + timedelta(hours=1), None, jetzt=T0)
    assert [z[0] for z in d["ticket_ordner"]] == ["ticket-1503"]
    text = lvb.bericht_text(d)
    assert "| ticket-1503 |" in text and "git-Ausfall" in text
