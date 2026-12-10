"""W-LANGFUSE-LESER-1 E4: Weiche scripts/spuren_backend.py — HTTP komplett gemockt.

Kein Netz, kein echter Schluessel: `_anfrage` wird ersetzt bzw. urllib gefaked;
die Schluessel-Variablen tragen nur Platzhalter.
"""
import json
from datetime import datetime
import sys
import urllib.error
from pathlib import Path

import pytest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import spuren_backend as sb  # noqa: E402


@pytest.fixture(autouse=True)
def _sauber(monkeypatch):
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:3100")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-platzhalter")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-platzhalter")


def _beob(nr, welle="W-1", name=sb.HUELLE_NAME, pid="p1"):
    return {"id": "obs-%d" % nr, "traceId": "tr-%d" % nr, "name": name,
            "startTime": "2026-10-22T10:0%d:00Z" % nr,
            "metadata": {"welle_id": welle, "pruefung_id": pid}}


def pruefe_metrics_anfrage(params):
    """Echte Anfrage-Form von v2/metrics (Live-Beleg 2026-10-22): genau ein
    Parameter `query` (JSON), `config.row_limit` <= 1000 (sonst HTTP 400 too_big),
    Pflicht-`orderBy`, Zeitfenster als ISO-Zeitstempel. Wer in die alte Form
    faellt (row_limit 10000), laesst jeden Test rot werden."""
    assert set(params) == {"query"}
    abfrage = json.loads(params["query"])
    limit = abfrage["config"]["row_limit"]
    assert isinstance(limit, int) and 0 < limit <= 1000
    assert abfrage["orderBy"] and abfrage["view"] == "scores-categorical"
    assert abfrage["dimensions"] and all("field" in d for d in abfrage["dimensions"])
    assert datetime.fromisoformat(abfrage["fromTimestamp"]) <         datetime.fromisoformat(abfrage["toTimestamp"])
    return abfrage


class Server:
    """Ersatz fuer sb._anfrage: spielt Antworten je Pfad, merkt sich Aufrufe."""

    def __init__(self, seiten=None, metrics=None, fehler=None):
        # Alte Ein-Filter-Fixtures behalten dieselben Antworten; set_id ist leer.
        # Explizite Zuordnung erlaubt unterschiedliche Treffer je Metadaten-Schluessel.
        if isinstance(seiten, dict):
            self.seiten = {k: list(v) for k, v in seiten.items()}
        else:
            self.seiten = {sb.MERKMAL_WELLE: list(seiten or []),
                           sb.MERKMAL_PRUEFUNG: list(seiten or []),
                           sb.MERKMAL_SET: [{"data": [], "meta": {}}]}
        self.metrics = metrics if metrics is not None else {"data": []}
        self.fehler = fehler
        self.aufrufe = []

    def __call__(self, methode, pfad, params=None, body=None):
        self.aufrufe.append((methode, pfad, params, body))
        if self.fehler:
            raise self.fehler
        if pfad.endswith("/metrics"):
            abfrage = pruefe_metrics_anfrage(params)
            return self.metrics(abfrage) if callable(self.metrics) else self.metrics
        if pfad.endswith("/observations"):
            schluessel = json.loads(params["filter"])[0]["key"]
            return self.seiten[schluessel].pop(0)
        return {"id": "score-1"}


def _installiere(monkeypatch, **kw):
    server = Server(**kw)
    monkeypatch.setattr(sb, "_anfrage", server)
    return server


# --- Modus -------------------------------------------------------------------
def test_standard_modus_ist_langfuse():
    assert sb.modus() == "langfuse"


def test_modus_langsmith_ist_entfernt_und_meldet_laut(monkeypatch):
    server = _installiere(monkeypatch)
    for wert in ("langsmith", "LangSmith"):
        monkeypatch.setenv("KS_SPUREN_BACKEND", wert)
        for betrieb in (
                sb.modus,
                lambda: sb.laeufe_der_welle("W-1"),
                lambda: sb.huellen_zu_pruefung("p1", 10),
                lambda: sb.urteil_anhaengen({"id": "o", "trace_id": "t"}, "GO"),
                lambda: sb.score_haengen({"id": "o", "trace_id": "t"},
                                         "x", 1, "BOOLEAN", "k")):
            with pytest.raises(sb.SpurenBackendFehler) as fehler:
                betrieb()
            text = str(fehler.value)
            assert "Modus entfernt" in text and "KS_SPUREN_BACKEND" in text
            for wert_teil in ("platzhalter", "Basic", "pk-", "sk-"):
                assert wert_teil not in text
    assert server.aufrufe == []


def test_unbekannter_modus_ist_lauter_fehler(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_BACKEND", "beide")
    with pytest.raises(sb.SpurenBackendFehler, match="KS_SPUREN_BACKEND"):
        sb.modus()


def test_unbekannter_modus_blockt_alle_operationen(monkeypatch):
    server = _installiere(monkeypatch, seiten=[{"data": []}])
    monkeypatch.setenv("KS_SPUREN_BACKEND", "beide")
    with pytest.raises(sb.SpurenBackendFehler):
        sb.laeufe_der_welle("W-1")
    with pytest.raises(sb.SpurenBackendFehler):
        sb.huellen_zu_pruefung("p1", 10)
    with pytest.raises(sb.SpurenBackendFehler):
        sb.urteil_anhaengen({"id": "o", "trace_id": "t"}, "GO")
    assert server.aufrufe == []                 # kein stiller Rueckfall


# --- Zugang ------------------------------------------------------------------
@pytest.mark.parametrize("name", ["LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
                                  "LANGFUSE_SECRET_KEY"])
def test_fehlender_schluessel_nennt_nur_den_namen(monkeypatch, name):
    monkeypatch.delenv(name, raising=False)
    with pytest.raises(sb.SpurenBackendFehler) as exc:
        sb.laeufe_der_welle("W-1")
    text = str(exc.value)
    assert name in text
    assert "platzhalter" not in text


def test_basis_url_ohne_schema_ist_fehler(monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "127.0.0.1:3100")
    with pytest.raises(sb.SpurenBackendFehler, match="LANGFUSE_BASE_URL"):
        sb.laeufe_der_welle("W-1")


def test_http_fehler_ohne_schluesselwert_im_text(monkeypatch):
    def werfe(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
    monkeypatch.setattr(sb.urllib.request, "urlopen", werfe)
    with pytest.raises(sb.SpurenBackendFehler) as exc:
        sb._anfrage("GET", "/api/public/v2/observations")
    text = str(exc.value)
    assert "401" in text
    assert "platzhalter" not in text and "Basic" not in text


def test_netzfehler_ist_laut(monkeypatch):
    def werfe(req, timeout=None):
        raise urllib.error.URLError("refused")
    monkeypatch.setattr(sb.urllib.request, "urlopen", werfe)
    with pytest.raises(sb.SpurenBackendFehler, match="nicht erreichbar"):
        sb._anfrage("GET", "/x")


def test_anfrage_sendet_basic_auth_und_timeout(monkeypatch):
    gesehen = {}

    class Antwort:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"data": []}'

    def urlopen(req, timeout=None):
        gesehen["auth"] = req.get_header("Authorization")
        gesehen["timeout"] = timeout
        gesehen["url"] = req.full_url
        return Antwort()

    monkeypatch.setattr(sb.urllib.request, "urlopen", urlopen)
    assert sb._anfrage("GET", "/p", {"a": "1"}) == {"data": []}
    assert gesehen["auth"].startswith("Basic ")
    assert gesehen["timeout"] == sb.HTTP_TIMEOUT_S
    assert gesehen["url"] == "http://127.0.0.1:3100/p?a=1"


# --- Laeufe der Welle: Filter, Paginierung, Abbildung ------------------------
def test_laeufe_der_welle_filter_und_abbildung(monkeypatch):
    server = _installiere(monkeypatch, seiten=[{"data": [_beob(1)], "meta": {}}])
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1")
    assert abgeschnitten is False
    assert laeufe == [{"id": "obs-1", "trace_id": "tr-1",
                       "start_time": "2026-10-22T10:01:00Z",
                       "extra": {"metadata": {"welle_id": "W-1", "pruefung_id": "p1"}},
                       "feedback_stats": None}]
    methode, pfad, params, _ = server.aufrufe[0]
    assert (methode, pfad) == ("GET", "/api/public/v2/observations")
    assert params["limit"] == sb.SEITE_LIMIT == 1000
    assert json.loads(params["filter"]) == [
        {"type": "stringObject", "column": "metadata", "key": "welle_id",
         "operator": "=", "value": "W-1"}]
    assert "cursor" not in params


def test_cursor_paginierung_folgt_bis_zum_ende(monkeypatch):
    server = _installiere(monkeypatch, seiten=[
        {"data": [_beob(1)], "meta": {"cursor": "c2"}},
        {"data": [_beob(2)], "meta": {"cursor": "c3"}},
        {"data": [_beob(3)], "meta": {}}])
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1")
    assert [l["id"] for l in laeufe] == ["obs-1", "obs-2", "obs-3"]
    assert abgeschnitten is False
    obs = [a for a in server.aufrufe if a[1].endswith("/observations")]
    assert [a[2].get("cursor") for a in obs] == [None, "c2", "c3", None]


def test_nur_huellen_werden_gezaehlt(monkeypatch):
    _installiere(monkeypatch, seiten=[{"data": [_beob(1), _beob(2, name="kind")],
                                       "meta": {}}])
    laeufe, _ = sb.laeufe_der_welle("W-1")
    assert [l["id"] for l in laeufe] == ["obs-1"]


def test_limit_erreicht_meldet_abgeschnitten(monkeypatch):
    _installiere(monkeypatch, seiten=[{"data": [_beob(1), _beob(2), _beob(3)],
                                       "meta": {"cursor": "c"}}])
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1", limit=2)
    assert len(laeufe) == 2 and abgeschnitten is True


def test_max_seiten_mit_offenem_cursor_meldet_abgeschnitten(monkeypatch):
    seiten = [{"data": [_beob(1)], "meta": {"cursor": "c"}}
              for _ in range(sb.MAX_SEITEN)]
    _installiere(monkeypatch, seiten=seiten)
    _, abgeschnitten = sb.laeufe_der_welle("W-1")
    assert abgeschnitten is True


@pytest.mark.parametrize("grenze", ["seiten", "menge"])
def test_huellen_zu_pruefung_vollstaendig_verweigert_teilliste(monkeypatch, grenze):
    monkeypatch.setattr(sb, "MAX_SEITEN", 1)
    _installiere(monkeypatch, seiten=[
        {"data": [_beob(1)], "meta": {"cursor": "weiter"}}])
    limit = 1 if grenze == "menge" else 50
    with pytest.raises(sb.SpurenBackendFehler, match="p1 abgeschnitten"):
        sb.huellen_zu_pruefung("p1", limit, vollstaendig=True)


def test_huellen_zu_pruefung_vollstaendig_folgt_cursor(monkeypatch):
    server = _installiere(monkeypatch, seiten=[
        {"data": [_beob(1)], "meta": {"cursor": "weiter"}},
        {"data": [_beob(2)], "meta": {}}])
    huellen = sb.huellen_zu_pruefung("p1", 50, vollstaendig=True)
    assert [h["id"] for h in huellen] == ["obs-1", "obs-2"]
    assert [a[2].get("cursor") for a in server.aufrufe] == [None, "weiter"]


def test_huellen_zu_pruefung_begrenzte_suche_bleibt_moeglich(monkeypatch):
    monkeypatch.setattr(sb, "MAX_SEITEN", 1)
    _installiere(monkeypatch, seiten=[
        {"data": [_beob(1)], "meta": {"cursor": "weiter"}}])
    assert [h["id"] for h in sb.huellen_zu_pruefung("p1", 50)] == ["obs-1"]


def test_antwort_ohne_data_liste_ist_laut(monkeypatch):
    _installiere(monkeypatch, seiten=[{"meta": {}}])
    with pytest.raises(sb.SpurenBackendFehler, match="data"):
        sb.laeufe_der_welle("W-1")


# --- Urteile lesen ueber metrics ---------------------------------------------
def test_urteile_ueber_metrics_werden_feedback_stats(monkeypatch):
    server = _installiere(
        monkeypatch,
        seiten=[{"data": [_beob(1), _beob(2)], "meta": {}}],
        metrics={"data": [
            {"name": "pruef_urteil", "stringValue": "GO", "observationId": "obs-1"},
            {"name": "pruef_urteil", "stringValue": "NO-GO", "observationId": "obs-1"},
            {"name": "anderer", "stringValue": "X", "observationId": "obs-2"}]})
    laeufe, _ = sb.laeufe_der_welle("W-1")
    assert laeufe[0]["feedback_stats"] == {
        "pruef_urteil": {"n": 2, "values": {"GO": 1, "NO-GO": 1}}}
    assert laeufe[1]["feedback_stats"] is None
    _, pfad, params, _ = server.aufrufe[-1]
    assert pfad == "/api/public/v2/metrics"
    abfrage = json.loads(params["query"])
    assert abfrage["view"] == "scores-categorical"
    assert abfrage["filters"][0]["value"] == "pruef_urteil"
    assert abfrage["orderBy"]
    assert abfrage["config"]["row_limit"] == sb.METRICS_ROW_LIMIT == 1000


def test_metrics_count_count_wird_summiert(monkeypatch):
    _installiere(
        monkeypatch, seiten=[{"data": [_beob(1)], "meta": {}}],
        metrics={"data": [{"name": "pruef_urteil", "stringValue": "GO",
                           "observationId": "obs-1", "count_count": 3}]})
    laeufe, _ = sb.laeufe_der_welle("W-1")
    assert laeufe[0]["feedback_stats"]["pruef_urteil"] == {"n": 3, "values": {"GO": 3}}


def test_alte_form_row_limit_10000_wird_von_der_attrappe_abgelehnt():
    abfrage = {"view": "scores-categorical", "dimensions": [{"field": "name"}],
               "orderBy": [{}], "config": {"row_limit": 10000},
               "fromTimestamp": "2026-10-21T00:00:00+00:00",
               "toTimestamp": "2026-10-23T00:00:00+00:00"}
    with pytest.raises(AssertionError):
        pruefe_metrics_anfrage({"query": json.dumps(abfrage)})


def test_metrics_row_limit_erreicht_ist_laut(monkeypatch):
    zeilen = [{"name": "pruef_urteil", "stringValue": "GO", "observationId": "obs-1"}
              ] * sb.METRICS_ROW_LIMIT
    _installiere(monkeypatch, seiten=[{"data": [_beob(1)], "meta": {}}],
                 metrics={"data": zeilen})
    with pytest.raises(sb.SpurenBackendFehler, match="row_limit"):
        sb.laeufe_der_welle("W-1")


def test_ohne_huellen_keine_metrics_abfrage(monkeypatch):
    server = _installiere(monkeypatch, seiten=[{"data": [], "meta": {}}])
    assert sb.laeufe_der_welle("W-1") == ([], False)
    assert all(not a[1].endswith("/metrics") for a in server.aufrufe)


# --- Huellen zu pruefung_id ----------------------------------------------------
def test_huellen_zu_pruefung_filtert_auf_pruefung_id(monkeypatch):
    server = _installiere(monkeypatch, seiten=[{"data": [_beob(1)], "meta": {}}])
    huellen = sb.huellen_zu_pruefung("p1", 50)
    assert [h["id"] for h in huellen] == ["obs-1"]
    assert json.loads(server.aufrufe[0][2]["filter"])[0]["key"] == "pruefung_id"
    assert all(not a[1].endswith("/metrics") for a in server.aufrufe)


# --- Urteil schreiben ----------------------------------------------------------
def _seiten_nach_merkmal(erste, zweite):
    return {sb.MERKMAL_WELLE: [{"data": erste, "meta": {}}],
            sb.MERKMAL_SET: [{"data": zweite, "meta": {}}]}


def test_set_id_findet_treffer_und_filter_reihenfolge(monkeypatch):
    beob = _beob(1, welle="W5a")
    beob["metadata"]["set_id"] = "ticket-1507"
    server = _installiere(monkeypatch, seiten=_seiten_nach_merkmal([], [beob]))
    laeufe, abgeschnitten = sb.laeufe_der_welle("ticket-1507")
    assert [l["id"] for l in laeufe] == ["obs-1"]
    assert not abgeschnitten
    obs = [a for a in server.aufrufe if a[1].endswith("/observations")]
    assert [json.loads(a[2]["filter"]) for a in obs] == [
        [{"type": "stringObject", "column": "metadata", "key": key,
          "operator": "=", "value": "ticket-1507"}]
        for key in ("welle_id", "set_id")]


def test_duplikat_einmal_erste_abfrage_hat_vorrang(monkeypatch):
    zweite = _beob(1, welle="andere")
    _installiere(monkeypatch, seiten=_seiten_nach_merkmal(
        [_beob(2), _beob(1)], [zweite, _beob(3)]))
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1")
    assert [l["id"] for l in laeufe] == ["obs-2", "obs-1", "obs-3"]
    assert laeufe[1]["extra"]["metadata"]["welle_id"] == "W-1"
    assert not abgeschnitten


@pytest.mark.parametrize("schluessel", [sb.MERKMAL_WELLE, sb.MERKMAL_SET])
def test_set_id_reicht_abgeschnitten_je_teilabfrage_weiter(monkeypatch, schluessel):
    seiten = _seiten_nach_merkmal([], [])
    seiten[schluessel] = [{"data": [_beob(1), _beob(2)], "meta": {}}]
    _installiere(monkeypatch, seiten=seiten)
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1", limit=2)
    assert len(laeufe) == 2 and abgeschnitten


def test_set_id_vereinigung_auf_limit_gekuerzt(monkeypatch):
    _installiere(monkeypatch, seiten=_seiten_nach_merkmal(
        [_beob(1), _beob(2)], [_beob(3), _beob(4)]))
    laeufe, abgeschnitten = sb.laeufe_der_welle("W-1", limit=3)
    assert [l["id"] for l in laeufe] == ["obs-1", "obs-2", "obs-3"]
    assert abgeschnitten


def _trace_filter(abfrage):
    return next(f for f in abfrage["filters"] if f["column"] == "traceId")


def test_metrics_trace_filter_eindeutig_auch_bei_duplikat(monkeypatch):
    huellen = [sb._als_lauf(_beob(1)), sb._als_lauf(_beob(2))]
    huellen[1]["trace_id"] = huellen[0]["trace_id"]
    server = _installiere(monkeypatch)
    sb._urteile_haengen(huellen)
    assert _trace_filter(json.loads(server.aufrufe[0][2]["query"])) == {
        "column": "traceId", "operator": "any of", "type": "stringOptions",
        "value": ["tr-1"]}


def test_metrics_paeckchen_250_huellen_alle_urteile(monkeypatch):
    huellen = []
    for nr in range(250):
        beob = _beob(1)
        beob.update(id="obs-%d" % nr, traceId="tr-%d" % nr)
        huellen.append(sb._als_lauf(beob))

    def metrics(abfrage):
        return {"data": [{"name": sb.URTEIL_NAME, "stringValue": "GO",
                          "observationId": trace.replace("tr-", "obs-"),
                          "count_count": 2}
                         for trace in _trace_filter(abfrage)["value"]]}

    server = _installiere(monkeypatch, metrics=metrics)
    sb._urteile_haengen(huellen)
    bloecke = [_trace_filter(json.loads(a[2]["query"]))["value"] for a in server.aufrufe]
    assert [len(b) for b in bloecke] == [100, 100, 50]
    assert [t for b in bloecke for t in b] == [l["trace_id"] for l in huellen]
    assert all(l["feedback_stats"] == {sb.URTEIL_NAME: {"n": 2, "values": {"GO": 2}}}
               for l in huellen)


def test_metrics_fremde_urteile_ueber_1000_bleiben_draussen(monkeypatch):
    eigene = {"name": sb.URTEIL_NAME, "stringValue": "GO", "observationId": "obs-1"}

    def metrics(abfrage):
        filter_ = [f for f in abfrage["filters"] if f["column"] == "traceId"]
        if not filter_:
            return {"data": [dict(eigene, observationId="fremd")] * 1001}
        assert filter_ == [{"column": "traceId", "operator": "any of",
                            "type": "stringOptions", "value": ["tr-1"]}]
        return {"data": [eigene]}

    _installiere(monkeypatch, seiten=[{"data": [_beob(1)], "meta": {}}], metrics=metrics)
    laeufe, _ = sb.laeufe_der_welle("W-1")
    assert laeufe[0]["feedback_stats"] == {sb.URTEIL_NAME: {"n": 1, "values": {"GO": 1}}}


def test_metrics_paeckchen_row_limit_auch_im_zweiten_laut(monkeypatch):
    huellen = [dict(sb._als_lauf(_beob(1)), id="o%d" % n, trace_id="t%d" % n)
               for n in range(101)]

    def metrics(abfrage):
        return {"data": [] if "t0" in _trace_filter(abfrage)["value"] else
                [{"name": sb.URTEIL_NAME}] * sb.METRICS_ROW_LIMIT}

    _installiere(monkeypatch, metrics=metrics)
    with pytest.raises(sb.SpurenBackendFehler, match="Paeckchen 2 von 2: row_limit 1000"):
        sb._urteile_haengen(huellen)
    assert all(l["feedback_stats"] is None for l in huellen)


@pytest.mark.parametrize("wert", [None, ""])
def test_metrics_ohne_trace_id_ist_laut(monkeypatch, wert):
    server = _installiere(monkeypatch)
    lauf = dict(sb._als_lauf(_beob(1)), trace_id=wert)
    with pytest.raises(sb.SpurenBackendFehler, match="ohne trace_id"):
        sb._urteile_haengen([lauf])
    assert server.aufrufe == []


def test_urteil_anhaengen_schreibt_kategorischen_score(monkeypatch):
    server = _installiere(monkeypatch)
    sb.urteil_anhaengen({"id": "obs-1", "trace_id": "tr-1"}, "NO-GO",
                        kommentar="Grund", ist_go=False)
    methode, pfad, _, body = server.aufrufe[0]
    assert (methode, pfad) == ("POST", "/api/public/scores")
    assert body == {"traceId": "tr-1", "observationId": "obs-1",
                    "name": "pruef_urteil", "value": "NO-GO",
                    "dataType": "CATEGORICAL", "comment": "Grund"}


def test_score_haengen_categorical_mit_fester_kennung(monkeypatch):
    server = _installiere(monkeypatch)
    sb.score_haengen({"id": "obs-1", "trace_id": "tr-1"},
                     name="go_paar_signal", wert="uebersehen", datentyp="CATEGORICAL",
                     score_id="pruefung-0-go_paar_signal")
    assert server.aufrufe == [("POST", "/api/public/scores", None, {
        "id": "pruefung-0-go_paar_signal", "traceId": "tr-1", "observationId": "obs-1",
        "name": "go_paar_signal", "value": "uebersehen", "dataType": "CATEGORICAL"})]


@pytest.mark.parametrize("wert", [1, 0, None, True, [], "", "   "])
def test_score_haengen_categorical_ungueltiger_wert_laut(monkeypatch, wert):
    server = _installiere(monkeypatch)
    with pytest.raises(sb.SpurenBackendFehler, match="nicht-leeren String"):
        sb.score_haengen({"id": "obs-1", "trace_id": "tr-1"}, name="go_paar_signal",
                         wert=wert, datentyp="CATEGORICAL", score_id="feste-kennung")
    assert server.aufrufe == []


def test_urteil_ohne_kommentar_hat_kein_comment_feld(monkeypatch):
    server = _installiere(monkeypatch)
    sb.urteil_anhaengen({"id": "o", "trace_id": "t"}, "GO", ist_go=True)
    assert "comment" not in server.aufrufe[0][3]


def test_urteil_schreiben_fehler_wird_nicht_verschluckt(monkeypatch):
    _installiere(monkeypatch, fehler=sb.SpurenBackendFehler("HTTP 500"))
    with pytest.raises(sb.SpurenBackendFehler, match="500"):
        sb.urteil_anhaengen({"id": "o", "trace_id": "t"}, "GO")
