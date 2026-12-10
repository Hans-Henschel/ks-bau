"""E3/E5: echte Parser, ausschließlich Attrappen an der Prozess-/GitHub-Grenze."""
from datetime import date, datetime, timezone
import json
import os
import re
import time
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

import pytest
import cockpit_erzeuger as ce
import cockpit_quellen as cq
import halte_tafel as ht
import start_hilfe


def test_halte_beide_echten_zeilenformen(monkeypatch):
    # Echte Zeilen aus dem produktiven _eintrag, der auch `offen` formatiert.
    # _alter ist eine Uhr-Grenze; wir setzen keinen echten GitHub-Aufruf ab.
    monkeypatch.setattr(ht, "_alter", lambda zeit: "3 Tage alt")
    hand = ht._eintrag(2818, {"art": "handgriff", "k": {
        "createdAt": "2026-11-26T12:00:00Z", "url": "https://example.test/1",
        "body": "## Handgriff\nHandgriff: Start · Dienst\nVorbereitet: python x · y\nWarum nur Hans: Konto · Rechte"}})
    prot = ht._eintrag(2818, {"art": "protokoll", "schluessel": "h4", "stellung": "an", "k": {
        "createdAt": "2026-11-26T12:00:00Z", "url": "https://example.test/2",
        "body": "Frage: A · B\nWahl: C · D\nRückholweg: E · F"}})
    d = cq.halte_parse("Offen in der Abhak-Ansicht: 2\n" + hand + "\n" + prot)
    ce.schema_pruefen("halte", d)
    assert d["nicht_lesbar"] == [] and d["offen_gesamt"] == 2
    assert d["handgriffe"][0]["alter_tage"] == 3
    assert d["handgriffe"][0]["text"] == "Start · Dienst"
    assert d["handgriffe"][0]["befehl"] == "python x · y"
    assert d["protokolle"][0]["frage"] == "A · B"
    assert d["protokolle"][0]["wahl"] == "C · D"


def test_halte_unbekanntes_alter_und_formaenderung(monkeypatch):
    text = ("Offen in der Abhak-Ansicht: 1\n"
        "- #7 · Handgriff: Start · Befehl: `x` · Warum nur Hans: Konto · Alter unbekannt · [Link](https://example.test)")
    monkeypatch.setattr(cq, "aufruf", lambda args: text)
    d = cq.halte()
    assert d["handgriffe"][0]["alter_tage"] is None
    ce.schema_pruefen("halte", d)
    d = cq.halte_parse(text + "\nneue Form")
    assert d["nicht_lesbar"] == ["neue Form"]
    with pytest.raises(ValueError):
        ce.schema_pruefen("halte", d)
    with pytest.raises(ValueError):
        cq.halte_parse("anderer Kopf")


def test_wartende_naeherung(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        if Path(args[1]).name == "wartet_liste.py":
            return json.dumps([{"nr": 7, "titel": "Titel", "frage": "Frage", "stand_notiz": None}])
        assert args[args.index("--limit") + 1] == "1000"
        return json.dumps([{"number": 7, "updatedAt": "2026-11-26T12:00:00Z",
                            "labels": [{"name": "wartet-auf-hans"}], "url": "https://example.test/7"}])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.wartende(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("wartende", d)
    assert len(aufrufe) == 2 and d["anzahl"] == 1 and d["aelteste_tage"] == 3
    assert d["eintraege"][0]["alter_tage"] == 3
    assert d["eintraege"][0]["stand_notiz"] is None


def test_wartende_limit_laut(monkeypatch):
    def run(args):
        if Path(args[1]).name == "wartet_liste.py":
            return "[]"
        return json.dumps([{}] * cq.TICKET_LIMIT)

    monkeypatch.setattr(cq, "aufruf", run)
    with pytest.raises(ValueError, match="V17"):
        cq.wartende()


def test_wiedervorlagen_art_und_alle_parks(monkeypatch):
    roh = {"stichtag": "2026-11-29", "quellen": [{"status": "gelesen"}],
        "parks": [{"quelle": "github_ticket"}, {"quelle": "bauplan"}, {"quelle": "park_register"}], "eintraege": [
            {"art": "review_faellig", "quelle": "github_ticket", "id": "#7", "review": "2026-11-25",
              "tage_ueber": 4, "ausloeser": "prüfen", "datei": "ticket/7", "zeile": 0},
            {"art": "review_faellig", "quelle": "bauplan", "id": "E1", "review": "2026-11-29",
              "tage_ueber": 0, "ausloeser": "bauen", "datei": "plan.md", "zeile": 15},
            {"art": "messweg_fehlt"}]}

    def run(args):
        assert args[-2:] == ["--json", "--alle"]
        return json.dumps(roh)

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", d)
    assert d["faellig"] == 2 and d["gesamt"] == 3 and d["messweg_fehlt"] == 1
    assert d["nach_quelle"] == {"bauplan": 1, "ticket": 1, "register": 0}
    assert d["parks_nach_quelle"] == {"bauplan": 1, "ticket": 1, "register": 1}
    assert d["eintraege"][1]["datei"] == "plan.md" and d["eintraege"][1]["zeile"] == 15
    assert d["nach_art"]["review_faellig"] == 2 and d["quellen_gelesen"] == 1
    assert d["laengste_ueberfaelligkeit_tage"] == 4
    roh["quellen"][0]["status"] = "unlesbar"
    with pytest.raises(ValueError, match="nicht lesbar"):
        cq.wiedervorlagen()


def test_wiedervorlagen_faellig_ohne_ausloeser_bleibt_gueltig(monkeypatch):
    """Echter Fremdskript-Fachpfad: fehlender Abschnitt liefert null, nicht str."""
    import park_wiedervorlage as pw
    quellen, parks = [], []
    eintraege = pw._github_tickets(lambda: [{"number": 7, "url": "https://example.test/7",
        "body": "## Review-Datum\n2026-11-25\n"}], date(2026, 11, 29), quellen, parks)
    assert any(e["art"] == "review_faellig" and e["ausloeser"] is None for e in eintraege)
    roh = {"stichtag": "2026-11-29", "quellen": quellen, "parks": parks, "eintraege": eintraege}
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(roh))
    daten = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", daten)
    assert daten["faellig"] == 1 and daten["gesamt"] == 1
    assert daten["eintraege"][0]["ausloeser"] == "Quelle fehlt: Auslöser"
    assert daten["nach_art"]["ausloeser_fehlt"] == 1


def test_quarantaene_datei_test_und_git(tmp_path, monkeypatch):
    pfad = tmp_path / "liste.txt"
    pfad.write_text("# Kopf\n\na.py | Grund | nach Fix\nb.py::Klasse::test_a | wackelt | nach Messung | Hans | 2026-12-01\n", encoding="utf-8")

    def run(args):
        assert args == ["git", "log", "-1", "--format=%cI", "--", "scripts/testgate_ausnahmen.txt"]
        return "2026-11-29T12:00:00+01:00\n"

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tests_quarantaene(pfad=pfad)
    ce.schema_pruefen("tests_quarantaene", d)
    assert len(d["datei_zeilen"]) + len(d["test_zeilen"]) == 2
    assert d["test_zeilen"][0]["test"] == "Klasse::test_a"
    assert d["test_zeilen"][0]["pfad"] == "b.py"
    assert cq.quarantaene_parse("", None)["liste_geaendert"] is None


@pytest.mark.parametrize("frist", ["2026-12-06", "bis 2026-12-06"])
def test_quarantaene_frist_wie_besitzer(frist):
    d = cq.quarantaene_parse(
        f"b.py::Klasse::test_a | wackelt | nach Messung | Hans | {frist}", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["datei_zeilen"] == []
    assert d["test_zeilen"] == [{"pfad": "b.py", "test": "Klasse::test_a",
        "grund": "wackelt", "wieder_rein_wenn": "nach Messung",
        "zustaendig": "Hans", "bis": "2026-12-06"}]


@pytest.mark.parametrize("defekt", [
    "x | unvollständig", "x::test | Grund | Ausweg | Hans",
    "x::test | Grund | Ausweg | Hans | irgendwann",
    "x::test | Grund | Ausweg | | bis 2026-12-06",
    "x | Grund | Ausweg | unbekannt",
])
def test_quarantaene_defekte_zeile_nur_hinweis(defekt, capsys):
    d = cq.quarantaene_parse(
        "a.py|Grund|nach Fix\n" + defekt
        + "\nb.py::test_b|wackelt|nach Messung|Hans|bis 2026-12-06", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["datei_zeilen"] == [
        {"pfad": "a.py", "grund": "Grund", "wieder_rein_wenn": "nach Fix"}]
    assert len(d["test_zeilen"]) == 1
    assert d["test_zeilen"][0]["pfad"] == "b.py"
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ""
    assert ausgabe.err.count("Quarantäne Hinweis:") == 1
    assert defekt in ausgabe.err
    assert d["defekte_anzahl"] == 1
    assert d["defekte_zeilen"] == [2]
    assert len(d["hinweise"]) == 1
    assert d["hinweise"][0].startswith("Quarantäne Zeile 2:")


def test_quarantaene_defekte_zeilennummern_inklusive_doppelter_eintraege():
    d = cq.quarantaene_parse(
        "# Kopf\n\na.py|Grund|Ausweg\na.py|Grund|Ausweg\n"
        "b.py::test|Grund|Ausweg|Hans|2026-12-06\n"
        "b.py::test|Grund|Ausweg|Hans|2026-12-06\nkaputt", None)
    ce.schema_pruefen("tests_quarantaene", d)
    assert d["defekte_anzahl"] == 3
    assert d["defekte_zeilen"] == [4, 6, 7]
    assert len(d["hinweise"]) == 3
    assert len(d["datei_zeilen"]) == len(d["test_zeilen"]) == 1


@pytest.mark.parametrize("text", ["kaputt", "# Kopf\nkaputt\nx::test|Grund|Ausweg|Hans|irgendwann"])
def test_quarantaene_nur_defekt_ungueltig(text):
    d = cq.quarantaene_parse(text, None)
    with pytest.raises(ValueError, match="keine lesbare Zeile"):
        ce.schema_pruefen("tests_quarantaene", d)


def test_quarantaene_diagnose_in_huelle(tmp_path, monkeypatch):
    d = cq.quarantaene_parse("# Kopf\na.py|Grund|Ausweg\nkaputt", None)

    def run(args, **kwargs):
        kwargs["stdout"].write(json.dumps(d).encode("utf-8"))
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", run)
    h = ce.sammeln_quelle("tests_quarantaene", ["attrappe"], tmp_path)
    assert h["zustand"] == "ok"
    assert h["defekte_anzahl"] == 1 and h["defekte_zeilen"] == [3]
    assert h["hinweise"] == d["hinweise"]
    d = cq.quarantaene_parse("# Kopf\nkaputt", None)
    h = ce.sammeln_quelle("tests_quarantaene", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"
    assert h["defekte_zeilen"] == [2]
    assert h["daten"]["datei_zeilen"][0]["pfad"] == "a.py"


def test_quarantaene_bestand_zeilenzahl(monkeypatch):
    pfad = cq.ROOT / "scripts/testgate_ausnahmen.txt"
    monkeypatch.setattr(cq, "aufruf", lambda args: "")
    d = cq.tests_quarantaene(pfad=pfad)
    anzahl = sum(bool(z.strip()) and not z.lstrip().startswith("#") for z in pfad.read_text(encoding="utf-8").splitlines())
    assert len(d["datei_zeilen"]) + len(d["test_zeilen"]) == anzahl
    ce.schema_pruefen("tests_quarantaene", d)
    from testgate_klassen import _parse_ausnahmen
    besitzer = _parse_ausnahmen(pfad.read_text(encoding="utf-8"))
    assert not besitzer.defekt
    assert {e["pfad"] for e in d["datei_zeilen"]} == set(besitzer.gueltig)
    assert {e["pfad"] + "::" + e["test"]: e["bis"] for e in d["test_zeilen"]} == {
        k: e.bis.isoformat() for k, e in besitzer.tests.items()}


def test_ci_zaehlung_und_aussagekraeftiger_lauf(monkeypatch):
    def run(args):
        assert args[:5] == ["gh", "run", "list", "--workflow", "ks-tests-pc.yml"]
        assert args[args.index("--limit") + 1] == "10"
        return json.dumps([{"createdAt": f"2026-11-{tag}T12:00:00Z", "conclusion": ergebnis,
            "status": status, "displayTitle": str(tag), "url": f"https://example.test/{tag}"}
            for tag, ergebnis, status in [(29, "", "in_progress"), (28, "skipped", "completed"),
                (27, "failure", "completed"), (26, "success", "completed")]])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tests_ci()
    ce.schema_pruefen("tests_ci", d)
    assert d["zaehlung"] == {"success": 1, "failure": 1, "skipped": 1, "sonstige": 1}
    assert d["letzter_aussagekraeftiger"]["titel"] == "27"
    assert cq.ci_parse([])["letzter_aussagekraeftiger"] is None


def test_routinen_ablage_json_nicht_textzerlegung(monkeypatch):
    d = {"gesamt_ampel": "gelb", "handlung": [{"art": "fall", "text": "Fall"}],
         "ausgeblieben": [], "verspaetet": [], "laeuft": [], "offen_chats": [], "routinen": [],
         "faelle": [{"routine": "aufraeumen", "text": {"grund": "A · B", "detail": "C: D"}, "seit": "2026-11-29"}]}

    def run(args):
        assert args[-2:] == ["lage", "--json"]
        return json.dumps(d)

    monkeypatch.setattr(cq, "aufruf", run)
    daten = cq.routinen()
    ce.schema_pruefen("routinen", daten)
    assert daten["faelle"][0]["text"] == "grund: A · B · detail: C: D"


def test_quellen_main_attrappen(capsys):
    assert cq.main(["test"]) == 0
    assert json.loads(capsys.readouterr().out) == {"anzahl": 1}
    assert cq.main(["test", "--fall", "muell"]) == 0
    assert capsys.readouterr().out == "kein JSON\n"
    assert cq.main(["test", "--fall", "fehlt"]) == 2
    assert "fehlt" in capsys.readouterr().err


def test_lesegrenze_fehler_und_stderr(monkeypatch, capsys):
    def run(args, **kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["timeout"] == cq.ZEITGRENZE_S
        return subprocess.CompletedProcess(args, 1, "", "Quelle nicht lesbar\n")

    monkeypatch.setattr(cq.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        cq.aufruf(["attrappe"])
    assert "Quelle nicht lesbar" in capsys.readouterr().err


def test_invalid_daten_werden_ungueltig_nicht_exit(monkeypatch, capsys):
    def kaputt():
        raise ValueError("V17: Limit erreicht")

    monkeypatch.setitem(cq.LESER, "wartende", kaputt)
    assert cq.main(["wartende"]) == 0
    ausgabe = capsys.readouterr()
    assert "V17" in ausgabe.err
    with pytest.raises(ValueError):
        ce.schema_pruefen("wartende", json.loads(ausgabe.out))


@pytest.mark.parametrize("windows", [True, False])
def test_leseprozess_ohne_fenster(monkeypatch, windows):
    monkeypatch.setattr(start_hilfe, "_NT", windows)
    aufrufe = []

    def starten(args, **kwargs):
        aufrufe.append(kwargs)
        return subprocess.CompletedProcess(args, 0, "Daten", "")

    monkeypatch.setattr(cq.subprocess, "run", starten)
    assert cq.aufruf(["attrappe"]) == "Daten"
    assert aufrufe[0]["timeout"] == cq.ZEITGRENZE_S
    assert aufrufe[0]["stdin"] == subprocess.DEVNULL
    if windows:
        assert aufrufe[0]["creationflags"] == start_hilfe.CREATE_NO_WINDOW
    else:
        assert "creationflags" not in aufrufe[0]


ZEIT = "2026-11-29T12:00:00+00:00"
NEUE_QUELLEN = ("system", "leistung", "graph", "tickets", "vergessen", "modelle", "hooks_skripte")


@pytest.fixture(autouse=True)
def cockpit_ausgabeort(tmp_path, monkeypatch):
    # H5: auch Mess-Merkzettel und Rotations-Kopie nur im Wegwerf-Ort.
    monkeypatch.setattr(ce, "ausgabeort", lambda: tmp_path)


@pytest.fixture
def prometheus(monkeypatch):
    aufrufe = []

    def get(url, **kwargs):
        aufrufe.append(url)
        if "/api/v1/targets?" in url:
            return 200, json.dumps({"status": "success", "data": {"activeTargets": [{
                "labels": {"job": "windows"}, "health": "up", "scrapeInterval": "15s",
                "lastScrapeDuration": 0.93, "lastError": ""}]}}).encode()
        if "/api/v1/query?" not in url:
            if ":3100/" in url:
                raise URLError("Dienst unten")
            return 200, b"healthy"
        params = parse_qs(urlparse(url).query)
        assert params["time"] == [ZEIT]
        query = params["query"][0]
        reihen = []
        if query == "ks:host_cpu_prozent":
            reihen = [{"metric": {}, "value": [0, "12.5"]}]
        elif query == "ks:gruppe_cpu_kerne":
            reihen = [{"metric": {"gruppe": "python"}, "value": [0, "2"]}]
        elif query == "ks:gruppe_ram_bytes":
            reihen = [{"metric": {"gruppe": "python"}, "value": [0, str(2 * 1024**3)]}]
        elif query == cq.LEISTUNG_QUERIES["wartende_starts"]:
            reihen = [{"metric": {}, "value": [0, "0"]}]
        elif query.startswith("max by (stelle)"):
            reihen = [{"metric": {"stelle": "bau"}, "value": [0, "15"]}]
        return 200, json.dumps({"status": "success", "data": {"resultType": "vector", "result": reihen}}).encode()

    monkeypatch.setattr(cq, "http_get", get)
    return aufrufe


def test_system_und_leistung_fehlende_reihe_kein_nullwert(prometheus):
    s, l = cq.system(zeit=ZEIT), cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("system", s)
    ce.schema_pruefen("leistung", l)
    assert s["cpu_prozent"] == 12.5 and s["speicher_commit_prozent"] is None
    assert s["top_cpu"] == [{"gruppe": "python", "kerne": 2.0}]
    assert s["top_ram"] == [{"gruppe": "python", "gb": 2.0}]
    assert s["dienste"][-1]["lage"] == "unten"
    assert l["wartende_starts"] == 0 and l["testlaeufe_aktiv"] is None
    assert l["aeltester_wartender_s"] == 15 and l["stelle"] is None
    assert l["ziele"][-1] == {"dienst": "Langfuse", "oben": False}
    assert l["tor"]["liefert"] is False


@pytest.mark.parametrize("quelle", ["system", "leistung"])
def test_prometheus_tot_nur_eigene_quelle_letzte_gute_zahl(tmp_path, monkeypatch, prometheus, quelle):
    # Echter Leser -> main -> Sammler -> Dateihülle, nur die Prozessgrenze ersetzt.
    def run(args, **kwargs):
        assert args[-2:] == ["--zeit", ZEIT]
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main([quelle, "--zeit", ZEIT])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(ce, "quellprozess", run)
    uhr = iter([ZEIT, "2026-11-29T12:01:00+00:00"]).__next__
    gut = ce.sammeln_quelle(quelle, ["attrappe"], tmp_path, uhr=uhr)
    assert gut["zustand"] == "ok" and gut["erzeugt_um"] == ZEIT

    def kaputt(url, **kwargs):
        raise URLError("Prometheus antwortet nicht")

    monkeypatch.setattr(cq, "http_get", kaputt)
    schlecht = ce.sammeln_quelle(quelle, ["attrappe"], tmp_path, uhr=lambda: ZEIT)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]


@pytest.mark.parametrize("body", [
    {"status": "error", "data": {}},
    {"status": "success", "data": {"resultType": "scalar", "result": [0, "1"]}},
    {"status": "success", "data": {"resultType": "vector", "result": [{"metric": {}, "value": [0, "NaN"]}]}},
])
def test_prometheus_schemafehler_laut(monkeypatch, body):
    monkeypatch.setattr(cq, "http_get", lambda url: (200, json.dumps(body).encode()))
    with pytest.raises(ValueError):
        cq.system(zeit=ZEIT)


def quittung(root, name, **extra):
    ordner = root / "_runtime/graph_laeufe"
    ordner.mkdir(parents=True, exist_ok=True)
    d = {"welle_id": "ticket-7", "run_id": name, "started_at": ZEIT,
         "angelegt_at": ZEIT, "pid": 123, "log": None, **extra}
    (ordner / (name + ".json")).write_text(json.dumps(d), encoding="utf-8")


def test_graph_alle_ordner_und_eigene_endmarke(tmp_path, monkeypatch):
    import prozess_kennung as pk
    main, trees = tmp_path / "Main", tmp_path / "trees"
    quittung(main, "a")
    quittung(trees / "1", "b", welle_id="fremd", ende={"run_id": "b", "exit_code": 1})
    quittung(trees / "2", "c", welle_id="anderer", ende={"run_id": "falsch", "exit_code": 0})
    monkeypatch.setattr(pk, "_marker_target_status", lambda pid, start, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["worktrees"] == 2 and d["quittungen"] == 3
    nach_welle = {r["welle"]: r for r in d["laeufe"]}
    assert nach_welle["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert nach_welle["ticket-7"]["ticket"] == 7
    assert nach_welle["fremd"]["stand"] == "fehler"
    assert nach_welle["anderer"]["stand"] == "ohne_ende_ungeprueft"
    monkeypatch.setattr(pk, "_marker_target_status", lambda pid, start, **kw: "confirmed_same")
    assert all(r["stand"] == "laeuft" for r in cq.graph(hauptordner=main, arbeitsordner=trees)["laeufe"])


def test_graph_pid_erbe_kein_lauf_und_kaputte_quittung(tmp_path, monkeypatch):
    import prozess_kennung as pk
    main, trees = tmp_path / "Main", tmp_path / "trees"
    quittung(trees / "1", "a")
    monkeypatch.setattr(pk, "_marker_target_status", lambda *args, **kw: "unsafe")
    assert cq.graph(hauptordner=main, arbeitsordner=trees)["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    (trees / "1/_runtime/graph_laeufe/a.json").write_text("kaputt", encoding="utf-8")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"] == [] and d["quittungen"] == 1
    assert "a.json" in d["nicht_lesbar"][0]


def kommentar(n):
    return {"id": f"IC_{n}", "createdAt": f"2026-11-29T12:{n // 60:02}:{n % 60:02}Z",
            "author": {"login": "Hans"}, "body": "K" * 600}


def ticket(n, kommentare):
    return {"number": n, "title": "Titel", "labels": [{"name": "laeuft"}, {"name": "geparkt"}],
            "updatedAt": ZEIT, "url": f"https://example.test/{n}", "body": "T" * 1600, "comments": kommentare}


def rest_ticket(t):
    return {"number": t["number"], "title": t["title"], "labels": t["labels"],
             "updated_at": t["updatedAt"], "html_url": t["url"], "body": t["body"]}


def graphql_seiten(tickets, *, total=None):
    """Echte GraphQL-Connection-Form; Gesamtzahl vor gekürzten Kommentar-Nodes."""
    nodes = []
    for t in tickets:
        nodes.append({**t, 'labels': {'totalCount': len(t['labels']), 'nodes': t['labels']},
                      'comments': {'totalCount': len(t['comments']), 'nodes': t['comments'][-3:]}})
    gesamt = len(nodes) if total is None else total
    gruppen = [nodes[i:i + cq.TICKET_SEITE] for i in range(0, len(nodes), cq.TICKET_SEITE)] or [[]]
    return [{'data': {'repository': {'issues': {'totalCount': gesamt, 'nodes': ns,
             'pageInfo': {'hasNextPage': i < len(gruppen) - 1, 'endCursor': str(i)}}}}}
            for i, ns in enumerate(gruppen)]


def test_tickets_graphql_276_liefert_drei_juengste_ohne_nachlese(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        assert args[:5] == ['gh', 'api', 'graphql', '--paginate', '--slurp']
        assert 'comments(last: 3)' in args[-1] and 'totalCount' in args[-1]
        return json.dumps(graphql_seiten([ticket(7, [kommentar(n) for n in range(276)])]))

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    ce.schema_pruefen("tickets", d)
    assert len(aufrufe) == 1 and d["offen"] == d["laeuft"] == d["geparkt"] == 1
    t = d["zuletzt"][0]
    assert len(t["text"]) == 1500
    assert [k["id"] for k in t["kommentare"]] == ["IC_275", "IC_274", "IC_273"]
    assert all(len(k["text"]) == 500 for k in t["kommentare"])


@pytest.mark.parametrize('fall', ['labels', 'ticket_fehlt', 'seite_fehlt', 'kommentare'])
def test_tickets_graphql_unvollstaendig_laut(monkeypatch, fall):
    seiten = graphql_seiten([ticket(7, [kommentar(1)])])
    connection = seiten[0]['data']['repository']['issues']
    if fall == 'labels':
        connection['nodes'][0]['labels']['totalCount'] = 51
    elif fall == 'ticket_fehlt':
        connection['totalCount'] = 2
    elif fall == 'seite_fehlt':
        connection['pageInfo']['hasNextPage'] = True
    else:
        connection['nodes'][0]['comments']['totalCount'] = 276
    def run(args):
        return json.dumps(seiten)
    monkeypatch.setattr(cq, "aufruf", run)
    with pytest.raises(ValueError, match='E210'):
        cq.ticket_liste()


def test_tickets_graphql_mehrere_seiten_und_geloeschter_autor(monkeypatch):
    daten = [ticket(n, []) for n in range(51)]
    k = dict(kommentar(1), author=None)
    daten[-1]['comments'] = [k]
    roh = json.dumps(graphql_seiten(daten))
    aufrufe = []
    def gh(args):
        aufrufe.append(args)
        return roh
    monkeypatch.setattr(cq, 'aufruf', gh)
    result = cq.tickets()
    assert result['offen'] == 51 and len(aufrufe) == 1
    assert result['zuletzt'][-1]['kommentare'][0]['autor'] == '[gelöscht]'
    assert len(graphql_seiten(daten)) == 2
    ce.schema_pruefen('tickets', result)


def test_tickets_limit_und_reissleine(monkeypatch, capsys):
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([], total=cq.TICKET_LIMIT)))
    with pytest.raises(ValueError, match="V17"):
        cq.tickets()
    # Produktwert bleibt 5 MB: gezielte echte große Antwort, kein neuer Grenzwert.
    t = ticket(7, [kommentar(1)])
    t["labels"] = []
    t["body"] = "X" * (cq.TICKET_BYTES + 1)
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([t])))
    d = cq.tickets()
    assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"
    assert "Reißleine" not in capsys.readouterr().err


def test_tickets_dateigroesse_reissleine_bleibt_bis_kleine_vollprobe(tmp_path, monkeypatch, capsys):
    # Echte Produktgrenze, keine neue Testzahl als Schwellwert: V17 bleibt frei.
    gross = [ticket(n, []) for n in range(900)]
    for t in gross:
        t["body"] = "😀" * cq.TEXT_ZEICHEN
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten(gross)))
    cq.tickets(epoch=lambda: 1000)
    messung = json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))
    assert messung["datei_bytes"] > cq.TICKET_BYTES and messung["reissleine"]
    assert "Reißleine" in capsys.readouterr().err
    t = ticket(7, [])
    t["labels"] = []
    aufrufe = []

    def reduziert(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            assert args[2:6] == ["--method", "GET", "--paginate", "--slurp"]
            aktiv = ticket(8, [])
            return json.dumps([[rest_ticket(t)], [rest_ticket(aktiv)]])
        assert args == ["gh", "issue", "view", "8", "--json", "number,comments"]
        assert 0 < kwargs["timeout"] <= cq.ZEITGRENZE_S
        return json.dumps({"number": 8, "comments": [kommentar(2)]})

    monkeypatch.setattr(cq, "aufruf", reduziert)
    d = cq.tickets(epoch=lambda: 1001)
    assert len(aufrufe) == 2
    assert d["zuletzt"][0]["kommentare"] == []
    assert "nicht abgefragt" in d["zuletzt"][0]["kommentare_hinweis"]
    assert d["kommentare_eingeschraenkt"] is True
    ce.schema_pruefen("tickets", d)
    assert d["zuletzt"][1]["kommentare"][0]["id"] == "IC_2"
    assert "kommentare_hinweis" not in d["zuletzt"][1]
    assert json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))["reissleine"]
    # Selbst der ausdrückliche Schalter unterläuft den 24-h-Abstand nicht.
    cq.tickets(epoch=lambda: 1002, vollprobe=True)
    assert len(aufrufe) == 4
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([ticket(7, [kommentar(1)])])))
    d = cq.tickets(epoch=lambda: 1000 + cq.VOLLPROBE_ABSTAND_S)
    assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"
    assert "kommentare_eingeschraenkt" not in d
    assert not json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))["reissleine"]


def test_vergessen_ablage_und_nullable_werte(monkeypatch):
    monkeypatch.setattr(cq, "worker_faelle", lambda: [
        {"routine": "vorschlaege"}, {"routine": "aufraeumen"}, {"routine": "aufraeumen"}])
    monkeypatch.setattr(cq, "wiedervorlagen", lambda: {"faellig": 4})
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps([{"number": 7, "title": "Idee", "createdAt": "2026-11-19T12:00:00Z", "url": "https://example.test/7"}]))
    d = cq.vergessen(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("vergessen", d)
    assert (d["worker_vorschlaege"], d["aufraeum_faelle"], d["geparkte_tickets"], d["faellige_wiedervorlagen"]) == (1, 2, 1, 4)
    assert d["alte_handgriffe"] is None and d["ideen_offen"] == 1
    assert d["aelteste_idee_tage"] == 10 and d["ideen"][0]["alter_tage"] == 10
    assert d["ideen"][0]["titel"] == "Idee"
    monkeypatch.setattr(cq, "worker_faelle", lambda: None)
    d = cq.vergessen()
    assert d["worker_vorschlaege"] is None and d["aufraeum_faelle"] is None
    assert any("Worker-Ablage fehlt" in h for h in d["hinweise"])


@pytest.mark.parametrize("fehler", [
    subprocess.CalledProcessError(1, ["park_wiedervorlage.py"]),
    subprocess.TimeoutExpired(["park_wiedervorlage.py"], cq.ZEITGRENZE_S),  # V2
    OSError("Quelle nicht startbar"), ValueError("Quell-Datei nicht lesbar"),
    KeyError("quellen"), TypeError("Quellenliste ungültig"),
])
def test_vergessen_wiedervorlagen_ausfall_isoliert(monkeypatch, fehler):
    monkeypatch.setattr(cq, "worker_faelle", lambda: [
        {"routine": "vorschlaege"}, {"routine": "aufraeumen"}])
    ticket = {"number": 7, "title": "Idee", "createdAt": "2026-11-19T12:00:00Z",
              "url": "https://example.test/7"}
    def lesen(args):
        if any(str(a).endswith("park_wiedervorlage.py") for a in args):
            raise fehler
        return json.dumps([ticket])
    monkeypatch.setattr(cq, "aufruf", lesen)
    d = cq.vergessen(jetzt=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    ce.schema_pruefen("vergessen", d)
    assert d["faellige_wiedervorlagen"] is None
    assert (d["worker_vorschlaege"], d["aufraeum_faelle"], d["geparkte_tickets"], d["ideen_offen"]) == (1, 1, 1, 1)
    assert d["ideen"] == [{"nr": 7, "titel": "Idee", "angelegt": ticket["createdAt"],
                           "alter_tage": 10, "url": ticket["url"]}]
    assert d["aelteste_idee_tage"] == 10
    assert any(h.startswith("Quelle Wiedervorlagen ausgefallen:") for h in d["hinweise"])


@pytest.mark.parametrize("haengt", [False, True])
def test_sammler_wiedervorlagen_abgeschlossen_vor_vergessen(tmp_path, haengt):
    # V1-Abweichung: echter Prozess-/Timeout-Pfad ist das Prüfziel. V2 im
    # Test auf 2 s injiziert; kein sofort geworfener Timeout statt Hänger.
    code = f'''import sys, json, threading
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, {str(cq.ROOT / 'scripts')!r})
import cockpit_quellen as q
q.worker_faelle = lambda: [{{"routine":"vorschlaege"}},{{"routine":"aufraeumen"}}]
q.ticket_liste = lambda **kw: ([{{"number":7,"title":"Idee","createdAt":"2026-11-19T12:00:00Z","url":"https://example.test/7"}}], 0)
def park():
    raise AssertionError('Sammler darf Wiedervorlagen nicht doppelt abfragen')
q.wiedervorlagen = park
if sys.argv[1] == 'wiedervorlagen':
    if {haengt!r}:
        threading.Event().wait()
    raise SystemExit(1)
raise SystemExit(q.main(sys.argv[1:]))
'''
    ce.sammeln(tmp_path, {q: [sys.executable, '-c', code, q]
        for q in ('vergessen', 'wiedervorlagen')}, zeitgrenze=2)
    pfad = tmp_path / 'assets/daten'
    w = json.loads((pfad / 'wiedervorlagen.json').read_text(encoding='utf-8'))
    v = json.loads((pfad / 'vergessen.json').read_text(encoding='utf-8'))
    assert w['zustand'] == 'ausgefallen'
    assert w['fehler']['art'] == ('zeitgrenze' if haengt else 'exit')
    assert v['zustand'] == 'ok'
    assert v['daten']['faellige_wiedervorlagen'] is None
    assert [v['daten'][k] for k in ('worker_vorschlaege', 'aufraeum_faelle', 'geparkte_tickets', 'ideen_offen')] == [1, 1, 1, 1]
    assert any('Quelle Wiedervorlagen ausgefallen' in h for h in v['daten']['hinweise'])
    assert datetime.fromisoformat(v['versuch_um']) >= datetime.fromisoformat(w['erzeugt_um'] or w['versuch_um'])


def test_vergessen_abgeschlossene_gute_huelle(monkeypatch, tmp_path):
    monkeypatch.setattr(cq, 'worker_faelle', lambda: [])
    monkeypatch.setattr(cq, 'ticket_liste', lambda **kw: ([], 0))
    def keine_doppelte_abfrage():
        pytest.fail('Abgeschlossene Hülle muss ohne neue Park-Abfrage gelesen werden')
    monkeypatch.setattr(cq, 'wiedervorlagen', keine_doppelte_abfrage)
    pfad = tmp_path / 'wiedervorlagen.json'
    pfad.write_text(json.dumps({'schema': 1, 'quelle': 'wiedervorlagen', 'zustand': 'ok',
                               'daten': {'faellig': 17}}), encoding='utf-8')
    assert cq.vergessen(wiedervorlagen_datei=pfad)['faellige_wiedervorlagen'] == 17


def test_modelle_echte_referenz_mit_kandidaten_attrappe(monkeypatch):
    monkeypatch.setattr(cq, "modell_kandidaten", lambda: ([{}], [{}, {}]))
    d = cq.modelle()
    ce.schema_pruefen("modelle", d)
    a, _ = cq.modell_tabellen((cq.ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md").read_text(encoding="utf-8"))
    assert d["basismodelle"] == len(a)
    freigaben = {r["basismodell"]: r["freigabe"].split(",") for r in a if r["freigabe"] not in ("", "—")}
    assert d["mit_freigabe"] == len(d["matrix"]) == len(freigaben)
    assert {r["modell"]: r["rollen"] for r in d["matrix"]} == freigaben
    neon = next(r for r in d["matrix"] if r["modell"] == "Gemini 4 Neon")
    # Ticket #3126 (V7): Neon traegt nach Hans-Wort 2026-12-04/07 bau,pruefung,recon,routing.
    assert neon["rollen"] == ["bau", "pruefung", "recon", "routing"]
    assert d["abrufnamen"] == sum(d["je_programm"].values()) == sum(d["je_zugang"].values())
    assert d["bauer_kandidaten"] == 1 and d["pruefer_kandidaten"] == 2
    assert any(r["modell"] == "GPT-6.1 Sol" for r in d["matrix"])
    with pytest.raises(ValueError):
        cq.modell_tabellen("keine Tabellen")


def test_modell_kandidaten_keine_echte_rotationsmigration(tmp_path, monkeypatch):
    original = tmp_path / "original.json"
    original.write_bytes(b'{"achse":"alt"}')
    aufrufe = []

    def kandidaten(rolle, *, kandidaten_fn, melder, rotation_pfad):
        assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "1"
        assert Path(rotation_pfad) != original
        assert Path(rotation_pfad).read_bytes() == original.read_bytes()
        aufrufe.append(rolle)
        return [{}]

    monkeypatch.setitem(sys.modules, "eskalation", SimpleNamespace(kandidaten=kandidaten))
    monkeypatch.setitem(sys.modules, "model_registry", SimpleNamespace(alle_kandidaten=lambda **kw: [{}]))
    monkeypatch.setitem(sys.modules, "pruefer_rotation", SimpleNamespace(speicher_pfad=lambda: str(original)))
    monkeypatch.setattr(ce, "ausgabeort", lambda: tmp_path)
    monkeypatch.setenv("KS_MODELLE_OHNE_ABLAGE", "vorher")
    assert cq.modell_kandidaten() == ([{}], [{}])
    assert aufrufe == ["bauer", "pruefer"]
    assert original.read_bytes() == b'{"achse":"alt"}'
    assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "vorher"

    def kaputte_registry(*, melder):
        melder("REGISTRY-AUSFALL: keine Antwort; Bestands-Rueckfall")
        return [{}]

    monkeypatch.setitem(sys.modules, "model_registry", SimpleNamespace(alle_kandidaten=kaputte_registry))
    with pytest.raises(ValueError, match="keine Ersatzliste"):
        cq.modell_kandidaten()
    assert cq.os.environ["KS_MODELLE_OHNE_ABLAGE"] == "vorher"


def test_hooks_und_skriptindex_zaehlung_und_fehlende_huelle(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/eins.sh"'}]}]}}), encoding="utf-8")
    (tmp_path / "scripts/hooks/eins.sh").write_text("#!/bin/sh", encoding="utf-8")
    (tmp_path / "scripts/eins.py").write_text("", encoding="utf-8")
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Eins — `scripts/eins.py`\nText: `docs/tech/scripts/eins.md`\nSchema: `docs/tech/scripts/<nr>_<skript>.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/eins.md").write_text("# Zweck\n`python scripts/eins.py`\n`eins.py`", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    assert d["hook_eintraege"] == d["huellen"] == d["skripte_gesamt"] == 1
    assert d["skripte"] == [{"name": "eins.py", "zweck": "Zweck"}]
    assert d["hooks"][0]["zweck"] == "Zweck nicht dokumentiert"
    (tmp_path / "scripts/ohne_katalog.py").write_text("", encoding="utf-8")
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Eins — `scripts/eins.py`\nText: `docs/tech/scripts/eins.md`\n", encoding="utf-8")
    d = cq.hooks_skripte()
    assert d["skripte_gesamt"] == 2
    assert d["skripte"] == [{"name": "eins.py", "zweck": "Zweck"},
                            {"name": "ohne_katalog.py", "zweck": "Zweck nicht dokumentiert"}]
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Cockpit\n- `python scripts/eins.py lage`: beiläufige neue Erwähnung\n"
        "Text: `docs/tech/scripts/eins.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/eins.md").write_text(
        "# Standard-Checks\n- `python scripts/eins.py lage`: eigentlicher Zweck\n", encoding="utf-8")
    assert cq.hooks_skripte()["skripte"][0]["zweck"] == "eigentlicher Zweck"
    (tmp_path / "scripts/hooks/eins.sh").rename(tmp_path / "scripts/hooks/anderer.sh")
    with pytest.raises(ValueError, match="Hülle fehlt"):
        cq.hooks_skripte()


@pytest.mark.parametrize("quelle", NEUE_QUELLEN)
def test_neue_leser_ausfall_ist_laut(monkeypatch, capsys, quelle):
    def kaputt():
        raise OSError("Quelle nicht erreichbar")

    monkeypatch.setitem(cq.LESER, quelle, kaputt)
    assert cq.main([quelle]) == 1
    assert "Quelle nicht erreichbar" in capsys.readouterr().err


def test_alle_dreizehn_quellen_haben_leser():
    assert set(ce.QUELLEN) <= cq.LESER.keys()
    assert "herzschlag" in ce.QUELLEN and ce.QUELLEN.count("herzschlag") == 1


def test_ticket_timeout_merkt_reissleine_im_eigenen_ausgabeort(tmp_path, monkeypatch):
    def haengt(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", haengt)
    h = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "zeitgrenze"
    messung = json.loads((tmp_path / "tickets_messung.json").read_text(encoding="utf-8"))
    assert messung["reissleine"] is True and isinstance(messung["vollprobe_um"], float)
    assert h["kommentare_eingeschraenkt"] is True


def test_leistung_lokale_tests_und_historische_tor_endmarke(monkeypatch):
    queries = []

    def prom(query, zeit):
        queries.append(query)
        if query == 'count(windows_process_info{ks_rolle="tests"})':
            return [{"metric": {}, "value": [0, "3"]}]
        if query == "min by (job) (up)":
            return [{"metric": {"job": job}, "value": [0, wert]}
                    for job, wert in (("otelcol", "0"), ("prometheus", "1"), ("windows", "1"))]
        if query == "ks_tor_ende_zeitpunkt_sekunden":
            return [{"metric": {}, "value": [0, "1"]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [{"name": name, "lage": "oben"}
                                             for name in ("Prometheus", "Grafana", "Langfuse")])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["testlaeufe_aktiv"] == 3
    assert "ks:testlauf_aktiv" not in queries
    assert d["ziele"] == [{"dienst": name, "oben": oben} for name, oben in (
        ("otelcol", False), ("prometheus", True), ("windows", True), ("Grafana", True), ("Langfuse", True))]
    assert "sum(ks_testbaum_aktiv)" not in queries
    assert d["tor"]["liefert"] is False and "historische" in d["tor"]["hinweis"]


def test_health_timeout_unter_quellbudget(monkeypatch):
    grenzen = []

    def haengt(url, *, timeout):
        grenzen.append(timeout)
        raise TimeoutError("hängt")

    monkeypatch.setattr(cq, "http_get", haengt)
    d = cq.dienste()
    assert all(e["lage"] == "unten" for e in d)
    assert sum(grenzen) < cq.ZEITGRENZE_S


@pytest.mark.parametrize("checkpoint_zeit,next_knoten,fehler,erwartet", [
    ("2026-11-29T12:00:01+00:00", ["bau"], None, "wartet_am_halt"),
    ("2026-11-29T11:59:59+00:00", ["bau"], None, "fehler"),
    ("2026-11-29T12:00:03+00:00", ["bau"], None, "fehler"),
    ("2026-11-29T12:00:01+00:00", [], None, "fehler"),
    ("2026-11-29T12:00:01+00:00", ["bau"], "nicht lesbar", "ohne_ende_ungeprueft"),
])
def test_graph_exit_2_checkpoint_zuordnung_nur_auf_kopie(
        tmp_path, monkeypatch, checkpoint_zeit, next_knoten, fehler, erwartet):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "halt", ende={"run_id": "halt", "exit_code": 2,
                               "finished_at": "2026-11-29T12:00:02+00:00"})
    db = main / "_runtime/graph_checkpoints.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")
    vorher = db.read_bytes()
    compiled = []

    def build(pfad):
        assert Path(pfad).is_relative_to(tmp_path) and Path(pfad) != db
        conn = sqlite3.connect(pfad)
        conn.execute("INSERT INTO beweis VALUES ('nur Kopie')")
        conn.commit()
        g = SimpleNamespace(checkpointer=SimpleNamespace(conn=conn))
        compiled.append(g)
        return g

    gp = SimpleNamespace(REPO_ROOT=main, build_graph=build)
    gp.checkpoint_stand = lambda *args: {"fehler": None, "vorhanden": True, "ts": checkpoint_zeit}

    def steuere(pfad, welle):
        gp.build_graph(pfad)
        return {"fehler": fehler, "next": next_knoten}

    gp.faden_steuere_stand = steuere
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == erwartet
    assert db.read_bytes() == vorher
    assert gp.REPO_ROOT == main and gp.build_graph is build
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        compiled[0].checkpointer.conn.execute("SELECT 1")


def test_graph_exit_2_ohne_checkpoint_bleibt_ungeprueft(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "halt", ende={"run_id": "halt", "exit_code": 2,
                               "finished_at": "2026-11-29T12:00:02+00:00"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    assert "Checkpoint-Datei fehlt" in d["laeufe"][0]["text"]


@pytest.mark.parametrize("exit_code", [0, 2])
def test_graph_kaputte_sqlite_nur_dieser_lauf_ungeprueft(tmp_path, monkeypatch, exit_code):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "kaputt", ende={"run_id": "kaputt", "exit_code": exit_code,
                                  "finished_at": "2026-11-29T12:00:02+00:00"})
    (main / "_runtime/graph_checkpoints.sqlite").write_bytes(b"not a database")
    quittung(trees / "1", "anderer", welle_id="anderer",
             ende={"run_id": "anderer", "exit_code": 1})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    nach_welle = {e["welle"]: e for e in d["laeufe"]}
    assert nach_welle["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert "not a database" in nach_welle["ticket-7"]["text"]
    assert nach_welle["anderer"]["stand"] == "fehler"


@pytest.mark.parametrize("eigen,ende,next_knoten,werte,erwartet", [
    (True, False, ["bau"], {}, "fehler"),
    (True, True, [], {}, "beendet"),
    (True, False, ["audit"], {"teil": {"ende_vor": "audit"}}, "beendet"),
    (True, False, ["bau"], {"teil": {"ende_vor": "audit"}}, "fehler"),
    (False, False, ["bau"], {}, "beendet"),
])
def test_graph_exit_0_echter_checkpointpfad(tmp_path, monkeypatch, eigen, ende, next_knoten, werte, erwartet):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "ok", ende={"run_id": "ok", "exit_code": 0,
                              "finished_at": "2026-11-29T12:00:02+00:00"})
    with sqlite3.connect(main / "_runtime/graph_checkpoints.sqlite") as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")
    gp = SimpleNamespace(REPO_ROOT=main, build_graph=lambda pfad: None,
        checkpoint_stand=lambda *args: {"fehler": None, "vorhanden": eigen,
            "ts": "2026-11-29T12:00:01+00:00", "ende": ende},
        faden_steuere_stand=lambda *args: {"fehler": None, "next": next_knoten, "werte": werte})
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *args, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == erwartet


def test_ticket_reissleine_aktive_kommentare_seriell_in_huelle(tmp_path, monkeypatch):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})
    liste = [ticket(n, []) for n in range(60)]
    liste.append({**ticket(99, []), "labels": []})
    aufrufe = []

    def run(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            assert args[2:6] == ["--method", "GET", "--paginate", "--slurp"]
            return json.dumps([[rest_ticket(t) for t in liste], [{"pull_request": {}}]])
        assert args[:3] == ["gh", "issue", "view"]
        assert 0 < kwargs["timeout"] <= cq.ZEITGRENZE_S
        return json.dumps({"number": int(args[3]), "comments": [kommentar(1)]})

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    assert len(aufrufe) == 61
    assert [a[3] for a in aufrufe[1:]] == [str(n) for n in range(60)]
    assert all(t["kommentare"][0]["id"] == "IC_1" and "kommentare_hinweis" not in t
               for t in d["zuletzt"][:-1])
    assert d["zuletzt"][-1]["kommentare"] == [] and d["zuletzt"][-1]["kommentare_hinweis"]
    ce.schema_pruefen("tickets", d)
    # Warnung überlebt die Prozessgrenze und steht in der echten Quellenhülle.
    def quellprozess(args, **kwargs):
        kwargs["stdout"].write(json.dumps(d).encode())
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", quellprozess)
    huelle = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    gespeichert = json.loads((tmp_path / "assets/daten/tickets.json").read_text(encoding="utf-8"))
    assert gespeichert == huelle and huelle["zustand"] == "ok"
    assert huelle["kommentare_eingeschraenkt"] is True
    assert huelle["daten"]["zuletzt"][-1]["kommentare_hinweis"]
    del d["zuletzt"][-1]["kommentare_hinweis"]
    with pytest.raises(ValueError, match="sichtbaren Hinweis"):
        ce.schema_pruefen("tickets", d)


@pytest.mark.parametrize("alt", ["kein JSON", "[]", '{"schema":1}', json.dumps({
    "schema": 1, "quelle": "test", "erzeugt_um": ZEIT, "versuch_um": ZEIT,
    "zustand": "ok", "fehler": None, "dauer_s": 1.0, "daten": {"anzahl": "falsch"}})])
def test_kaputte_alte_huelle_begrenzt_ausfall_und_index_wird_erneuert(tmp_path, monkeypatch, alt):
    daten = tmp_path / "assets/daten"
    daten.mkdir(parents=True)
    (daten / "test.json").write_text(alt, encoding="utf-8")

    def quellprozess(args, **kwargs):
        kwargs["stdout"].write(b'{"liste_geaendert":null,"datei_zeilen":[],"test_zeilen":[]}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", quellprozess)
    index = ce.sammeln(tmp_path, {"test": ["kaputt"], "tests_quarantaene": ["gut"]}, uhr=lambda: ZEIT)
    kaputt = json.loads((daten / "test.json").read_text(encoding="utf-8"))
    gut = json.loads((daten / "tests_quarantaene.json").read_text(encoding="utf-8"))
    assert kaputt["zustand"] == "ausgefallen" and kaputt["fehler"]["art"] == "ungueltig"
    assert "Alte Hülle" in kaputt["fehler"]["text"]
    assert kaputt["daten"] is None and kaputt["erzeugt_um"] is None
    assert gut["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text(encoding="utf-8")) == index
    assert index["sammler_lauf_um"] == ZEIT
    # Nach lautem Ausfall ist die neue Hülle lesbar; der nächste Lauf erholt sich.
    monkeypatch.setattr(ce, "quellprozess", lambda args, **kw: (
        kw["stdout"].write(b'{"anzahl":1}'), subprocess.CompletedProcess(args, 0))[1])
    assert ce.sammeln_quelle("test", ["gut"], tmp_path)["zustand"] == "ok"


def test_zweck_aus_index_eigentuemer_und_zweck_zeile_nie_beilaeufig(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text('{"hooks":{}}', encoding="utf-8")
    for name in ("gegencheck", "build", "halte_tafel", "ticket_sitzung", "ohne_zweck"):
        (tmp_path / f"scripts/{name}.py").touch()
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## Gegencheck — `scripts/gegencheck.py`\nText: `docs/tech/scripts/8_gegencheck.md`\n"
        "## Bau — `scripts/build.py`\nText: `docs/tech/scripts/9_build.md`\n"
        "## Tafel — `scripts/halte_tafel.py`\nText: `docs/tech/scripts/tafel.md`\n"
        "## Sitzung — `scripts/ticket_sitzung.py`\nText: `docs/tech/scripts/sitzung.md`\n"
        "## Ohne — `scripts/ohne_zweck.py`\nText: `docs/tech/scripts/ohne.md`\n", encoding="utf-8")
    for blatt, text in {
        "8_gegencheck": "\n- **Zweck:** prüft den Bau\n- **Aufruf:** `python scripts/gegencheck.py`\n",
        "9_build": "\n- **Zweck:** baut\nBeiläufig `halte_tafel.py` und `ticket_sitzung.py`\n"
                   "### Teilfunktion — `scripts/ticket_sitzung.py landen`\n- **Zweck:** nur Messung\n",
        "tafel": "- **Zweck:** zeigt Halte\n",
        "sitzung": "- **Zweck:** verwaltet Ticket-Ordner\n",
        "ohne": "Nur beiläufig `gegencheck.py`\n",
    }.items():
        (tmp_path / f"docs/tech/scripts/{blatt}.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    zwecke = {s["name"]: s["zweck"] for s in d["skripte"]}
    assert zwecke == {"gegencheck.py": "prüft den Bau", "build.py": "baut",
                      "halte_tafel.py": "zeigt Halte", "ticket_sitzung.py": "verwaltet Ticket-Ordner",
                      "ohne_zweck.py": "Zweck nicht dokumentiert"}
    ohne = next(s for s in d["skripte"] if s["name"] == "ohne_zweck.py")
    ohne["zweck"] = None
    with pytest.raises(ValueError, match="str erwartet"):
        ce.schema_pruefen("hooks_skripte", d)


def test_eingeschraenkter_fehler_letzte_gute_zahl_und_automatischer_ausweg(tmp_path, monkeypatch):
    # Wirklicher Leser -> main -> Sammler; nur Fremd-CLI-/Prozessgrenze ersetzt.
    def erfolgreich(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([ticket(7, [kommentar(1)])]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(ticket(7, []))]])
        if args[2] == "view":
            return json.dumps({"number": 7, "comments": [kommentar(1)]})
        return json.dumps([ticket(7, [kommentar(1)])])

    monkeypatch.setattr(cq, "aufruf", erfolgreich)

    def prozess(args, **kwargs):
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main(["tickets"])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    gut = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    monkeypatch.setattr(cq, "tickets", __import__("functools").partial(cq.tickets, epoch=lambda: 1001))

    def kaputt(args):
        raise subprocess.CalledProcessError(1, args, stderr="HTTP 502")

    monkeypatch.setattr(cq, "aufruf", kaputt)
    # main ruft den registrierten Leser: gleiche kontrollierte Uhr auch dort.
    monkeypatch.setitem(cq.LESER, "tickets", cq.tickets)
    schlecht = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]
    assert schlecht["kommentare_eingeschraenkt"] is True
    assert json.loads((tmp_path / "tickets_messung.json").read_text())["vollprobe_um"] == 1000
    monkeypatch.setattr(cq, "aufruf", erfolgreich)
    repariert = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert repariert["zustand"] == "ok" and repariert["daten"]["offen"] == 1
    assert repariert["kommentare_eingeschraenkt"] is True
    # Nach 24 h echte neue Vollmessung, ohne Handarbeit am Merkzettel.
    d = cq.tickets(epoch=lambda: 1000 + cq.VOLLPROBE_ABSTAND_S)
    assert "kommentare_eingeschraenkt" not in d
    assert not json.loads((tmp_path / "tickets_messung.json").read_text())["reissleine"]


def test_vollprobe_weiter_zu_lang_und_timeout_verzoegert_nicht_erneut(tmp_path, monkeypatch):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(graphql_seiten([ticket(7, [])])))
    zeiten = iter([0, 0, cq.ZEITGRENZE_S + 1, cq.ZEITGRENZE_S + 1, cq.ZEITGRENZE_S + 1])
    jetzt = 1000 + cq.VOLLPROBE_ABSTAND_S
    cq.tickets(epoch=lambda: jetzt, uhr=lambda: next(zeiten))
    assert json.loads((tmp_path / "tickets_messung.json").read_text())["reissleine"]

    def timeout(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", timeout)
    ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    messung = json.loads((tmp_path / "tickets_messung.json").read_text())
    assert messung["vollprobe_um"] == jetzt  # kein Verschieben nach eingeschränktem Fehler


@pytest.mark.parametrize("marke", ["wartet-auf-hans", "halte-offen", "laeuft"])
def test_reissleine_jede_aktive_marke_und_restbudget(tmp_path, monkeypatch, marke):
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True, "vollprobe_um": 1000})
    t = {**ticket(7, []), "labels": [{"name": marke}]}
    aufrufe = []

    def run(args, **kwargs):
        aufrufe.append(args)
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        assert args == ["gh", "issue", "view", "7", "--json", "number,comments"]
        assert kwargs["timeout"] == 110  # V2 minus gemessene zehn Sekunden
        return json.dumps({"number": 7, "comments": [kommentar(n) for n in range(101)]})

    monkeypatch.setattr(cq, "aufruf", run)
    zeiten = iter([0, 0, 10, 15, 15, 15])
    d = cq.tickets(epoch=lambda: 1001, uhr=zeiten.__next__)
    ce.schema_pruefen("tickets", d)
    assert len(aufrufe) == 2
    assert [k["id"] for k in d["zuletzt"][0]["kommentare"]] == ["IC_100", "IC_99", "IC_98"]


def test_reissleine_aktive_ansicht_fehler_letzte_gute_zahl(tmp_path, monkeypatch):
    t = ticket(7, [kommentar(1)])

    def run(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([t]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        if args[2] == "view":
            raise subprocess.CalledProcessError(1, args, stderr="HTTP 502")
        return json.dumps([t])

    def prozess(args, **kwargs):
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
            rc = cq.main(["tickets"])
        kwargs["stdout"].write(aus.getvalue().encode())
        return subprocess.CompletedProcess(args, rc)

    monkeypatch.setattr(cq, "aufruf", run)
    monkeypatch.setattr(ce, "quellprozess", prozess)
    gut = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})
    schlecht = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert schlecht["zustand"] == "ausgefallen" and schlecht["fehler"]["art"] == "exit"
    assert schlecht["daten"] == gut["daten"] and schlecht["erzeugt_um"] == gut["erzeugt_um"]
    assert schlecht["kommentare_eingeschraenkt"] is True


@pytest.mark.parametrize("inhalt", ["{", "{}", "[]", '{"reissleine":1}',
    '{"reissleine":true,"vollprobe_um":"falsch"}'])
def test_kaputter_ticket_merkzettel_nur_tickets_und_index(tmp_path, monkeypatch, inhalt):
    (tmp_path / "tickets_messung.json").write_text(inhalt, encoding="utf-8")
    aufrufe = []

    def prozess(args, **kwargs):
        aufrufe.append(args)
        if args == ["tickets"]:
            kwargs["stdout"].write(json.dumps({"offen": 0, "wartend": 0, "laeuft": 0,
                "geparkt": 0, "zuletzt": [], "marken_zaehlung": {},
                "kommentare_eingeschraenkt": True}).encode())
        else:
            assert args == ["andere"]
            kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    index = ce.sammeln(tmp_path, {"tickets": ["tickets"], "test": ["andere"]}, uhr=lambda: ZEIT)
    daten = tmp_path / "assets/daten"
    assert json.loads((daten / "tickets.json").read_text())["zustand"] == "ausgefallen"
    assert json.loads((daten / "tickets.json").read_text())["fehler"]["art"] == "ungueltig"
    assert json.loads((daten / "test.json").read_text())["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text()) == index
    assert aufrufe == [["andere"]]  # noch kein Abruf mit beschädigtem Steuerzustand
    h = json.loads((daten / "tickets.json").read_text())
    assert "neu angelegt" in h["fehler"]["text"]
    assert h["kommentare_eingeschraenkt"] is True
    messung = ce.ticket_messung_lesen(tmp_path / "tickets_messung.json")
    assert messung["reissleine"] is True and isinstance(messung["vollprobe_um"], float)
    assert ce.sammeln_quelle("tickets", ["tickets"], tmp_path)["zustand"] == "ok"


def test_merkzettel_waehrend_timeout_beschaedigt_bleibt_lokal(tmp_path, monkeypatch):
    def prozess(args, **kwargs):
        (tmp_path / "tickets_messung.json").write_text("{}", encoding="utf-8")
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ce, "quellprozess", prozess)
    h = ce.sammeln_quelle("tickets", ["attrappe"], tmp_path)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"
    assert "Merkzettel" in h["fehler"]["text"]


def test_zweck_je_unterabschnitt_und_hook_kopf(tmp_path, monkeypatch):
    for ordner in (".claude", "scripts/hooks", "docs/tech/scripts"):
        (tmp_path / ordner).mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": "python scripts/hooks/eins.py"},
        {"command": "bash scripts/hooks/zwei.sh"},
        {"command": "bash scripts/hooks/zwei.sh", "statusMessage": "Helfer wartet auf Einlass"}]}]}}), encoding="utf-8")
    (tmp_path / "scripts/hooks/eins.py").write_text('"""Prüft den Ausgang."""\nprint(1)', encoding="utf-8")
    (tmp_path / "scripts/hooks/zwei.sh").write_text('#!/bin/sh\n# Meldet den Stand.\nexec true', encoding="utf-8")
    namen = ["ci_teststufe", "ci_nur_docs", "ci_testliste_vergleich", "ci_tests_vergessen", "park_wiedervorlage"]
    for name in namen:
        (tmp_path / f"scripts/{name}.py").touch()
    (tmp_path / "docs/tech/SCRIPTS.md").write_text(
        "## CI — " + " + ".join(f"`scripts/{n}.py`" for n in namen[:4])
        + "\nText: `docs/tech/scripts/ci.md`\n", encoding="utf-8")
    (tmp_path / "docs/tech/scripts/ci.md").write_text("\n".join(
        f"### Teil — `scripts/{name}.py`\n- **Zweck:** Eigener Zweck {name}\nBeiläufig `fremd.py`."
        for name in namen), encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    d = cq.hooks_skripte()
    ce.schema_pruefen("hooks_skripte", d)
    assert {s["name"]: s["zweck"] for s in d["skripte"]} == {
        f"{name}.py": f"Eigener Zweck {name}" for name in namen}
    assert [h["zweck"] for h in d["hooks"]] == ["Prüft den Ausgang.", "Meldet den Stand.", "Meldet den Stand."]


def test_ideen_echter_listenweg_und_limit(monkeypatch):
    aufrufe = []

    def run(args):
        aufrufe.append(args)
        assert args[:3] == ["gh", "issue", "list"]
        assert args[args.index("--limit") + 1] == "1000"
        assert args[args.index("--state") + 1] == "open"
        return json.dumps([{"number": n, "title": f"Idee {n}", "createdAt": "2026-11-19T12:00:00Z", "url": f"https://example.test/{n}"} for n in (1, 2)] if args[-1] == "idee" else [])

    monkeypatch.setattr(cq, "worker_faelle", lambda: [])
    monkeypatch.setattr(cq, "wiedervorlagen", lambda: {"faellig": 0})
    monkeypatch.setattr(cq, "aufruf", run)
    assert cq.vergessen()["ideen_offen"] == 2
    assert [a[-1] for a in aufrufe] == ["geparkt", "idee"]
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps([{}] * cq.TICKET_LIMIT))
    with pytest.raises(ValueError, match="V17"):
        cq.vergessen()


@pytest.mark.parametrize("exporter,erwartet", [(1, 0), (0, None), (None, None)])
def test_keine_testprozesse_null_nur_bei_fehlendem_exporter(monkeypatch, exporter, erwartet):
    queries = []

    def prom(query, zeit):
        assert zeit == ZEIT
        queries.append(query)
        if query == 'min(up{job="windows"})' and exporter is not None:
            return [{"metric": {}, "value": [0, str(exporter)]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["testlaeufe_aktiv"] == erwartet
    assert 'count(windows_process_info{ks_rolle="tests"})' in queries
    assert 'min(up{job="windows"})' in queries


@pytest.mark.parametrize("eingeschraenkt", [False, True])
def test_ticket_body_null_ist_leerer_text(tmp_path, monkeypatch, eingeschraenkt):
    t = {**ticket(7, []), "body": None}
    if eingeschraenkt:
        ce.json_schreiben(tmp_path / "tickets_messung.json", {"reissleine": True})

    def run(args, **kwargs):
        if args[:3] == ['gh', 'api', 'graphql']:
            return json.dumps(graphql_seiten([t]))
        if args[1] == "api":
            return json.dumps([[rest_ticket(t)]])
        if args[2] == "view":
            return json.dumps({"number": 7, "comments": [kommentar(1)]})
        return json.dumps([t])

    monkeypatch.setattr(cq, "aufruf", run)
    d = cq.tickets()
    ce.schema_pruefen("tickets", d)
    assert d["zuletzt"][0]["text"] == ""
    if eingeschraenkt:
        assert d["zuletzt"][0]["kommentare"][0]["id"] == "IC_1"


@pytest.mark.parametrize("historisches_ende", [
    {"run_id": "historisch", "exit_code": 0},
    {"run_id": "historisch"},
    "Formfehler in überholter Endmarke",
])
def test_graph_alle_lebenden_laeufe_und_nur_juengster_checkpoint(tmp_path, monkeypatch, historisches_ende):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    # Dieselbe Welle: ein älterer lebender Lauf im Hauptordner und im
    # Arbeitsordner, daneben überholte fehlerhafte Endmarke und neues Ende.
    quittung(main, "lebt_main", pid=10)
    root = trees / "1"
    quittung(root, "historisch", ende=historisches_ende)
    quittung(root, "lebt_alt", pid=11, started_at="2026-11-29T12:01:00+00:00")
    quittung(root, "neu", started_at="2026-11-29T12:02:00+00:00",
             ende={"run_id": "neu", "exit_code": 0,
                   "finished_at": "2026-11-29T12:03:00+00:00"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status",
                        lambda pid, *a, **kw: "confirmed_same" if pid in (10, 11) else "dead")
    geprueft = []

    def checkpoint(q, ordner):
        geprueft.append((q["run_id"], ordner))
        assert q["ende"]["finished_at"]  # historisch fehlt dieses Feld absichtlich
        return "beendet", "Graph-Ende"

    monkeypatch.setattr(cq, "graph_halt", checkpoint)
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["quittungen"] == 4 and d["worktrees"] == 1
    assert sorted(e["stand"] for e in d["laeufe"]) == ["beendet", "laeuft", "laeuft"]
    assert all(e["welle"] == "ticket-7" for e in d["laeufe"])
    assert all(e["juengster_start"] == "2026-11-29T12:02:00+00:00" for e in d["laeufe"])
    assert geprueft == [("neu", root)]


def test_katalog_listeneintrag_ohne_python_praefix(tmp_path, monkeypatch):
    katalog = tmp_path / "SCRIPTS.md"
    katalog.write_text("# Bibliotheken\n- `scripts/worker_ablage.py`: Bibliothek, kein CLI\n"
                       "- `python scripts/anderer.py lage`: zeigt Lage\n", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    assert cq.katalog_zwecke(katalog) == {
        "worker_ablage.py": "Bibliothek, kein CLI", "anderer.py": "zeigt Lage"}


def test_katalog_unverlinkte_blaetter_und_zweck_absatz(tmp_path, monkeypatch):
    katalog = tmp_path / "docs/tech/SCRIPTS.md"
    blaetter = katalog.parent / "scripts"
    blaetter.mkdir(parents=True)
    katalog.write_text("# Index\n", encoding="utf-8")
    (blaetter / "burst.md").write_text(
        "### Burst — `scripts/ks_burst.py`\n- **Zweck:** Schaltet Burst\n", encoding="utf-8")
    (blaetter / "koordination.md").write_text(
        "# Start — `scripts/startkoordination.py`\n## Zweck und Verbraucher\n\n"
        "Gemeinsame Reihe für `helfer`.\nKinder fragen nicht erneut.\n\n"
        "## Befehle\nNur beiläufig `fremd.py`\n", encoding="utf-8")
    (blaetter / "bibliotheken.md").write_text(
        "# Bibliotheken\n- `scripts/worker_ablage.py`: Liest die Ablage\n", encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    assert cq.katalog_zwecke(katalog) == {
        "ks_burst.py": "Schaltet Burst",
        "startkoordination.py": "Gemeinsame Reihe für `helfer`. Kinder fragen nicht erneut.",
        "worker_ablage.py": "Liest die Ablage"}


@pytest.mark.parametrize("fehler", [RuntimeError("Faden defekt"), KeyError("next"), TypeError("Formfehler")])
def test_graph_checkpoint_laufzeitfehler_nur_betroffener_lauf(tmp_path, monkeypatch, fehler):
    import graph_starter
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "defekt", ende={"run_id": "defekt", "exit_code": 0,
                                   "finished_at": "2026-11-29T12:00:02+00:00"})
    quittung(trees / "1", "gut", welle_id="andere", ende={"run_id": "gut", "exit_code": 1})
    with sqlite3.connect(main / "_runtime/graph_checkpoints.sqlite") as conn:
        conn.execute("CREATE TABLE beweis (wert TEXT)")

    def kaputt(*args):
        raise fehler

    gp = SimpleNamespace(REPO_ROOT=main, build_graph=lambda pfad: None, checkpoint_stand=kaputt)
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    stand = {r["welle"]: r for r in d["laeufe"]}
    assert stand["ticket-7"]["stand"] == "ohne_ende_ungeprueft"
    assert type(fehler).__name__ in stand["ticket-7"]["text"]
    assert stand["andere"]["stand"] == "fehler"
    assert gp.REPO_ROOT == main


@pytest.mark.parametrize("inhalt", ["kaputt", "{}", '[]', json.dumps({"welle_id": "x", "started_at": "kaputt"})])
def test_graph_unzuordenbare_datei_behaelt_andere_laeufe(tmp_path, monkeypatch, capsys, inhalt):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "gut")
    quittung(trees / "1", "defekt")
    (trees / "1/_runtime/graph_laeufe/defekt.json").write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "confirmed_same")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert len(d["laeufe"]) == 1 and d["laeufe"][0]["stand"] == "laeuft"
    assert d["quittungen"] == 2
    assert len(d["nicht_lesbar"]) == 1 and "defekt.json" in d["nicht_lesbar"][0]
    assert "defekt.json" in capsys.readouterr().err


def test_graph_unlesbarer_ordner_behaelt_andere_laeufe(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    quittung(main, "gut")
    quittung(trees / "1", "defekt")
    original = Path.iterdir

    def lesen(pfad):
        if pfad == trees / "1/_runtime/graph_laeufe":
            raise PermissionError("Ordner gesperrt")
        return original(pfad)

    monkeypatch.setattr(Path, "iterdir", lesen)
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "confirmed_same")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert len(d["laeufe"]) == 1 and d["laeufe"][0]["stand"] == "laeuft"
    assert "Ordner gesperrt" in d["nicht_lesbar"][0]
    # Auch ein nicht lesbares Arbeitsordner-Verzeichnis verdeckt Main nicht.
    def basis_kaputt(pfad):
        if pfad == trees:
            raise FileNotFoundError("Arbeitsordner verschwunden")
        return original(pfad)

    monkeypatch.setattr(Path, "iterdir", basis_kaputt)
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    assert len(d["laeufe"]) == 1 and "verschwunden" in d["nicht_lesbar"][0]


def test_graph_zuordenbare_formfehler_werden_ungeprueft(tmp_path, monkeypatch):
    import prozess_kennung
    main, trees = tmp_path / "main", tmp_path / "trees"
    trees.mkdir()
    quittung(main, "kaputt", ende={"run_id": "kaputt"})
    monkeypatch.setattr(prozess_kennung, "_marker_target_status", lambda *a, **kw: "dead")
    d = cq.graph(hauptordner=main, arbeitsordner=trees)
    ce.schema_pruefen("graph", d)
    assert d["laeufe"][0]["stand"] == "ohne_ende_ungeprueft"
    assert "exit_code" in d["laeufe"][0]["text"]


@pytest.mark.parametrize("wartend,stelle", [(0, None), (2, "bau")])
def test_leistung_stelle_nur_mit_wartendem_start(monkeypatch, wartend, stelle):
    def prom(query, zeit):
        if query == cq.LEISTUNG_QUERIES["wartende_starts"]:
            return [{"metric": {}, "value": [0, str(wartend)]}]
        if query.startswith("max by (stelle)"):
            return [{"metric": {"stelle": "bau"}, "value": [0, "0"]}]
        return []

    monkeypatch.setattr(cq, "prom_query", prom)
    monkeypatch.setattr(cq, "dienste", lambda: [])
    d = cq.leistung(zeit=ZEIT)
    ce.schema_pruefen("leistung", d)
    assert d["stelle"] == stelle and d["wartende_starts"] == wartend


@pytest.mark.parametrize("fehler,art", [(ValueError("JSON defekt"), "ungueltig"),
    (subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 502"), "exit")])
def test_ticket_vollabruf_fehler_nur_eigene_huelle(tmp_path, monkeypatch, fehler, art):
    # Audit-Randpunkt: kein Wegfangen als Erfolg; vorhandene Prozessgrenze
    # schreibt die Fehlerhülle, unabhängige Quellen und Index bleiben nutzbar.
    def kaputt(*args, **kwargs):
        raise fehler

    monkeypatch.setattr(cq, "aufruf", kaputt)

    def prozess(args, **kwargs):
        if args == ["tickets"]:
            with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as aus:
                rc = cq.main(["tickets"])
            kwargs["stdout"].write(aus.getvalue().encode())
            return subprocess.CompletedProcess(args, rc)
        kwargs["stdout"].write(b'{"anzahl":1}')
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ce, "quellprozess", prozess)
    ce.sammeln(tmp_path, {"tickets": ["tickets"], "test": ["gut"]})
    daten = tmp_path / "assets/daten"
    h = json.loads((daten / "tickets.json").read_text(encoding="utf-8"))
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == art
    assert json.loads((daten / "test.json").read_text(encoding="utf-8"))["zustand"] == "ok"
    assert json.loads((daten / "index.json").read_text(encoding="utf-8"))["quellen"] == ["tickets", "test"]


def _graph_fassade(tmp_path, monkeypatch, beim_stand=None):
    """graph_checkpoint_ende gegen Attrappen des Graph-Lesers; liefert (q, ziel)."""
    import graph_starter
    ziel = tmp_path / "ziel"
    db = tmp_path / "cp.sqlite"
    with closing(sqlite3.connect(db)) as con:
        con.execute("create table t(x)")
    monkeypatch.setattr(ce, "ausgabeort", lambda: ziel)

    def stand(kopie, welle):
        if beim_stand:
            beim_stand(Path(kopie))
        return {"fehler": None, "vorhanden": False, "ende": True}

    gp = SimpleNamespace(REPO_ROOT=None, build_graph=lambda p: None, checkpoint_stand=stand,
                         faden_steuere_stand=lambda k, w: {"fehler": None, "next": [], "werte": None})
    monkeypatch.setattr(graph_starter, "_gp", lambda: gp)
    return {"checkpoint_db": str(db), "welle_id": "w", "started_at": 0,
            "ende": {"finished_at": 1, "exit_code": 0}}, ziel


def test_arbeitsordner_ueberlappender_lauf_raeumt_lebenden_nicht(tmp_path, monkeypatch):
    # Fehler (Audit): geteilter fester Ordner - der zweite Lauf loeschte die aktive Kopie des ersten.
    spaeter = {}

    def zweiter_lauf(kopie):
        spaeter["kopie_vor"] = kopie.is_file()
        # zweiter Lauf startet, waehrend der erste (PID lebt = dieser Prozess) seinen Ordner haelt, auch bei hohem Alter
        alt = time.time() - 10 * cq.VERWAIST_ALTER_S
        os.utime(kopie.parent, (alt, alt))
        with cq.arbeitsordner(ziel, "graph") as zweiter:
            spaeter["zweiter"] = zweiter
        spaeter["kopie_nach"] = kopie.is_file()

    q, ziel = _graph_fassade(tmp_path, monkeypatch, zweiter_lauf)
    assert cq.graph_checkpoint_ende(q, tmp_path)[0] == "beendet"
    assert spaeter["kopie_vor"] and spaeter["kopie_nach"]
    assert not list((ziel / cq.ARBEIT_WURZEL).iterdir())


def _toter_ordner(ziel, alter_s, name="graph-999999-abc123"):
    ordner = ziel / cq.ARBEIT_WURZEL / name
    ordner.mkdir(parents=True)
    (ordner / "checkpoint.sqlite").write_bytes(b"rest")
    zeit = time.time() - alter_s
    os.utime(ordner, (zeit, zeit))
    return ordner


def test_arbeitsordner_verwaister_alter_ordner_toter_pid_wird_geraeumt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    alt = _toter_ordner(tmp_path, 2 * cq.VERWAIST_ALTER_S)
    fremd = tmp_path / cq.ARBEIT_WURZEL / "kein-muster"
    fremd.mkdir()
    with cq.arbeitsordner(tmp_path, "graph"):
        assert not alt.exists()
        assert fremd.is_dir()


def test_arbeitsordner_junger_ordner_toter_pid_bleibt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    jung = _toter_ordner(tmp_path, 5)
    with cq.arbeitsordner(tmp_path, "graph"):
        assert jung.is_dir()


def test_arbeitsordner_alter_ordner_lebender_pid_bleibt(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: True)
    alt = _toter_ordner(tmp_path, 10 * cq.VERWAIST_ALTER_S)
    with cq.arbeitsordner(tmp_path, "graph"):
        assert alt.is_dir()


def test_pid_lebt_eigener_prozess_lebt_unbenutzte_pid_nicht():
    assert cq._pid_lebt(os.getpid())
    assert not cq._pid_lebt(4194000)


class _Kern:
    """Attrappe der kernel32-Aufrufe: handle (0 = OpenProcess scheitert), Exit-Code, GetExitCodeProcess-Erfolg."""

    def __init__(self, handle=1, code=259, ok=True):
        self.handle, self.code, self.ok = handle, code, ok

    def OpenProcess(self, *args):  # noqa: N802 - Win32-Name
        return self.handle

    def GetExitCodeProcess(self, handle, ref):  # noqa: N802
        ref._obj.value = self.code
        return self.ok

    def CloseHandle(self, handle):  # noqa: N802
        return 1


@pytest.mark.parametrize("kern, fehler, lebt", [
    (_Kern(handle=0), 87, False),               # ERROR_INVALID_PARAMETER: Prozess existiert nicht
    (_Kern(handle=0), 5, True),                 # Zugriff verweigert: existiert
    (_Kern(handle=0), 1234, True),              # anderer Fehler: unbekannt -> lebend
    (_Kern(code=0), 0, False),                  # nachgewiesen beendet
    (_Kern(code=259), 0, True),                 # STILL_ACTIVE
    (_Kern(ok=False), 0, True),                 # GetExitCodeProcess scheitert: unbekannt -> lebend
])
def test_pid_lebt_windows_nur_nachgewiesenes_ende_ist_tot(kern, fehler, lebt):
    assert cq._pid_lebt_windows(4242, kern, lambda: fehler) is lebt


def test_arbeitsordner_ordner_verschwindet_vor_stat_kein_abbruch(tmp_path, monkeypatch):
    # Fehler (Audit R2): paralleler Raeumer entfernt den Ordner zwischen Pruefung und stat -> FileNotFoundError
    monkeypatch.setattr(cq, "_pid_lebt", lambda pid: False)
    weg = _toter_ordner(tmp_path, 2 * cq.VERWAIST_ALTER_S)
    echt = Path.stat
    aufrufe = []

    def stat(self, *a, **k):
        if self == weg:
            aufrufe.append(1)
            if len(aufrufe) > 1:  # 1. Aufruf = is_dir (Ordner noch da), danach verschwunden
                raise FileNotFoundError(2, "weg", str(self))
        return echt(self, *a, **k)

    monkeypatch.setattr(Path, "stat", stat)
    with cq.arbeitsordner(tmp_path, "graph") as eigen:
        assert eigen.is_dir()


# ---------------------------------------------------------------- E18: Quelle `herzschlag`
#
# Attrappen nur an der Prozessgrenze: `herzschlag._lauf` (gh und orca) und die Protokolldatei im
# Wegwerf-Ordner (KS_ABLAGE_ORDNER). Kein Schreibaufruf, kein echtes gh/orca.
import herzschlag as hz  # noqa: E402

HERZ_JETZT = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
HERZ_URL = "https://github.com/Hans-Henschel/kalter-stern/issues/{t}#issuecomment-{k}"


def _iso(sekunden_vorher, jetzt=HERZ_JETZT):
    return datetime.fromtimestamp(jetzt.timestamp() - sekunden_vorher, timezone.utc).isoformat()


def herz_zeile(ergebnis="gesendet", *, vor_s=60, ticket="2818", kommentar="7000", sitzung="S-1", verzug=10.0):
    zeit = _iso(vor_s)
    return {"zeit": zeit, "empfangen": zeit, "zugestellt": zeit if ergebnis == "gesendet" else None,
            "ticket": ticket, "kommentar_id": kommentar, "erstellt": zeit, "autor": "x", "orca_bin": "orca",
            "orca_quelle": "PATH", "ergebnis": ergebnis, "grund": None,
            "sitzung": sitzung if ergebnis in ("gesendet", "eigen", "unzugestellt") else None,
            "verzug_s": verzug if ergebnis == "gesendet" else None}


def herz_nachricht(zeile, *, an=None, vor_s=50, delivered=True, read=1, url=None):
    erstellt = _iso(vor_s)
    url = url or HERZ_URL.format(t=zeile["ticket"], k=zeile["kommentar_id"])
    return {"id": "m", "to_handle": an or "orca_session_id:" + zeile["sitzung"], "created_at": erstellt,
            "delivered_at": erstellt if delivered else None, "read": read,
            "body": "Neuer Kommentar an ticket-%s: Vorschau - %s\nAutomatisch vom Herzschlag" % (zeile["ticket"], url)}


class HerzWelt:
    """gh-/orca-Attrappe an `herzschlag._lauf`; zählt jeden Aufruf (0 Schreibaufrufe)."""

    def __init__(self, tmp_path, monkeypatch):
        self.aufrufe = []
        self.runner = [{"name": "ks-herzschlag", "status": "online", "busy": True,
                        "labels": [{"name": "self-hosted"}, {"name": "ks-herzschlag"}]}]
        self.wartend = []
        self.postfach = []
        self.gh_fehler = None
        self.orca_fehler = None
        ablage = tmp_path / "ablage_zustand"  # nur dieser Ordner ist für Tests erlaubt (conftest)
        ablage.mkdir()
        self.protokoll = ablage / "herzschlag.jsonl"
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ablage))
        monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
        monkeypatch.setenv("KS_ORCA_BIN", "orca-attrappe")
        monkeypatch.setattr(hz, "_jetzt", lambda: HERZ_JETZT)
        monkeypatch.setattr(hz, "_lauf", self.lauf)

    def zeilen(self, *zeilen, ende="\n"):
        text = "".join(json.dumps(z) + "\n" for z in zeilen)
        self.protokoll.write_text(text.rstrip("\n") + ende if zeilen else "", encoding="utf-8", newline="")

    def lauf(self, befehl, sekunden, was):
        self.aufrufe.append((list(befehl), sekunden, was))
        if befehl[0] == "gh-attrappe":
            if self.gh_fehler:
                raise hz.HerzschlagFehler(self.gh_fehler)
            if befehl[1] == "api":
                return SimpleNamespace(stdout=json.dumps({"total_count": len(self.runner), "runners": self.runner}))
            assert befehl[1:3] == ["run", "list"], befehl
            return SimpleNamespace(stdout=json.dumps(self.wartend))
        assert befehl[0] == "orca-attrappe" and befehl[1:3] == ["orchestration", "inbox"], befehl
        if self.orca_fehler:
            raise hz.HerzschlagFehler(self.orca_fehler)
        return SimpleNamespace(stdout=json.dumps({"id": "x", "ok": True, "result": {"messages": self.postfach}}))

    def schreibend(self):
        """Alle Aufrufe, die etwas senden oder schreiben würden (muss immer leer sein)."""
        funde = []
        for b, _, _ in self.aufrufe:
            api_nicht_get = b[1:2] == ["api"] and "--method" in b and b[b.index("--method") + 1] != "GET"
            if api_nicht_get or {"send", "reply", "comment", "issue", "check"} & set(b):
                funde.append(b)
        return funde


@pytest.fixture
def herz(tmp_path, monkeypatch):
    return HerzWelt(tmp_path, monkeypatch)


def herz_lesen(herz):
    daten = cq.herzschlag()
    ce.schema_pruefen("herzschlag", daten)
    assert herz.schreibend() == []
    return daten


def test_herzschlag_runner_status_busy_und_label_filter(herz):
    herz.runner = [{"name": "anderer", "status": "offline", "busy": False, "labels": [{"name": "x"}]},
                   *herz.runner]
    herz.zeilen(herz_zeile())
    d = herz_lesen(herz)
    assert d["runner"] == [{"name": "ks-herzschlag", "status": "online", "busy": True}]


@pytest.mark.parametrize("status,erwartet", [("online", "online"), ("offline", "offline"),
                                             ("unbekannt", "unbekannt"), ("irgendwas", "unbekannt"), (None, "unbekannt")])
def test_herzschlag_runner_status_ausserhalb_online_offline_wird_unbekannt(herz, status, erwartet):
    herz.runner[0]["status"] = status
    herz.zeilen(herz_zeile())
    assert herz_lesen(herz)["runner"][0]["status"] == erwartet


def test_herzschlag_zwei_runner_mit_label_beide_einzeln_ohne_label_keiner(herz):
    herz.runner.append({"name": "zweiter", "status": "offline", "busy": False, "labels": [{"name": "KS-Herzschlag"}]})
    herz.zeilen(herz_zeile())
    d = herz_lesen(herz)
    assert [(r["name"], r["status"]) for r in d["runner"]] == [("ks-herzschlag", "online"), ("zweiter", "offline")]
    herz.runner = [{"name": "x", "status": "online", "busy": False, "labels": [{"name": "andere"}]}]
    assert herz_lesen(herz)["runner"] == []


def test_herzschlag_runner_liest_alle_seiten_und_endet_laut_bei_unvollstaendiger_liste(herz, monkeypatch):
    viele = [{"name": "r%d" % i, "status": "online", "busy": False, "labels": [{"name": "x"}]} for i in range(150)]
    viele.append({"name": "ks-herzschlag", "status": "online", "busy": False, "labels": [{"name": "ks-herzschlag"}]})
    seiten = []

    def lauf(befehl, sekunden, was):
        if befehl[1] == "api":
            nummer = int(befehl[2].rsplit("page=", 1)[1])
            seiten.append(nummer)
            return SimpleNamespace(stdout=json.dumps({"total_count": len(viele), "runners": viele[(nummer - 1) * 100:nummer * 100]}))
        return SimpleNamespace(stdout="[]")

    monkeypatch.setattr(hz, "_lauf", lauf)
    herz.zeilen(herz_zeile())
    d = herz_lesen(herz)
    assert seiten == [1, 2] and [r["name"] for r in d["runner"]] == ["ks-herzschlag"]
    viele_kurz = viele[:100]  # total_count 151, aber zweite Seite leer: unvollständig, laut
    monkeypatch.setattr(hz, "_lauf", lambda b, s, w: SimpleNamespace(stdout=json.dumps(
        {"total_count": 151, "runners": viele_kurz if b[2].endswith("page=1") else []})) if b[1] == "api" else SimpleNamespace(stdout="[]"))
    with pytest.raises(OSError, match="runner-liste-unvollstaendig"):
        cq.herzschlag()


def test_herzschlag_wartende_zahl_aeltester_ab_hinweis_und_leerfall(herz):
    herz.zeilen(herz_zeile())
    d = herz_lesen(herz)
    assert d["wartende"] == {"anzahl": 0, "gekuerzt": False, "aeltester_s": None, "ab_hinweis": 0}
    herz.wartend = [{"databaseId": i, "createdAt": _iso(s), "status": "queued", "url": "u"}
                    for i, s in enumerate((60, 12 * 3600 + 60, 11 * 3600 + 3540))]
    w = herz_lesen(herz)["wartende"]
    assert (w["anzahl"], w["gekuerzt"], w["ab_hinweis"]) == (3, False, 1)
    assert w["aeltester_s"] == 12 * 3600 + 60
    gh = [b for b, _, _ in herz.aufrufe if b[1:3] == ["run", "list"]][-1]
    assert gh[gh.index("--limit") + 1] == "100" and "queued" in gh and "ks-herzschlag" in gh


@pytest.mark.parametrize("alter_s,gekuerzt", [(60, True), (13 * 3600, True)])
def test_herzschlag_d3_hundert_wartende_sind_gekuerzt_ohne_zusatzaufruf(herz, alter_s, gekuerzt):
    herz.wartend = [{"databaseId": i, "createdAt": _iso(60), "status": "queued", "url": "u"} for i in range(99)]
    herz.wartend.append({"databaseId": 99, "createdAt": _iso(alter_s), "status": "queued", "url": "u"})
    herz.zeilen(herz_zeile())
    w = herz_lesen(herz)["wartende"]
    assert w["anzahl"] == 100 and w["gekuerzt"] is gekuerzt and w["aeltester_s"] == alter_s
    gh = [b for b, _, _ in herz.aufrufe if b[0] == "gh-attrappe"]
    assert len(gh) == 2  # eine Runner-Seite und eine Lauf-Liste, keine Nachladung


def test_herzschlag_d3_neunundneunzig_junge_sind_nicht_gekuerzt(herz):
    herz.wartend = [{"databaseId": i, "createdAt": _iso(60), "status": "queued", "url": "u"} for i in range(99)]
    herz.zeilen(herz_zeile())
    w = herz_lesen(herz)["wartende"]
    assert w["anzahl"] == 99 and w["gekuerzt"] is False and w["ab_hinweis"] == 0


def test_herzschlag_gh_aufrufe_nur_lesend_mit_zeitgrenze_30_s(herz):
    herz.zeilen(herz_zeile())
    herz_lesen(herz)
    gh = [(b, s) for b, s, _ in herz.aufrufe if b[0] == "gh-attrappe"]
    assert all(s == hz.GH_SEKUNDEN == 30 for _, s in gh)
    api = [b for b, _ in gh if b[1] == "api"][0]
    assert "--method" in api and api[api.index("--method") + 1] == "GET"
    assert "actions/runners" in api[2]


def test_herzschlag_d2_datei_fehlt_laesst_protokollwerte_weg_und_runner_bleiben(herz):
    d = herz_lesen(herz)
    p = d["protokoll"]
    assert p["vorhanden"] is False and p["pfad"] == str(herz.protokoll)
    for feld in ("zeilen", "unlesbar", "letzter_eintrag", "letzte_zustellung", "zaehlung_24h",
                 "verspaetet_24h", "endzeile_unvollstaendig_seit_s"):
        assert p[feld] is None, feld
    assert d["empfang"] is None and d["runner"] and d["wartende"]["anzahl"] == 0
    assert not [b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]


def test_herzschlag_d2_vorhandene_leere_datei_ist_noch_keine_zeilen_nicht_fehlt(herz):
    herz.zeilen()
    p = herz_lesen(herz)["protokoll"]
    assert p["vorhanden"] is True and p["zeilen"] == 0 and p["unlesbar"] == 0
    assert p["letzter_eintrag"] is None and p["letzte_zustellung"] is None
    assert p["zaehlung_24h"] == {k: 0 for k in ("gesendet", "eigen", "gefiltert", "keine_sitzung",
                                                "unzugestellt", "fehler", "sonstige")}


def test_herzschlag_d4a_letzte_zeile_ohne_zeilenende_still_jung_nicht_gezaehlt(herz):
    herz.zeilen(herz_zeile(vor_s=300), herz_zeile(vor_s=30, kommentar="7001"), ende="")
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 10, jetzt - 10))
    # Die echte Uhr des Dateisystems ist nicht HERZ_JETZT: die Endzeilen-Grenze rechnet mit hz._jetzt().
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 1 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] is None
    # Beim nächsten Lauf ist die Zeile mit \n abgeschlossen und normal lesbar.
    herz.protokoll.write_bytes(herz.protokoll.read_bytes() + b"\n")
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 2 and p["unlesbar"] == 0


def test_herzschlag_d4c_liegengebliebene_endzeile_wird_sichtbar_ohne_unlesbar_zu_zaehlen(herz):
    herz.protokoll.write_bytes(json.dumps(herz_zeile(vor_s=300)).encode("utf-8") + b'\n{"zeit": "halb')
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 300, jetzt - 300))
    p = herz_lesen(herz)["protokoll"]
    assert p["endzeile_unvollstaendig_seit_s"] == pytest.approx(300, abs=0.5)
    assert p["unlesbar"] == 0 and p["zeilen"] == 1
    os.utime(herz.protokoll, (jetzt - 119, jetzt - 119))  # jünger als 120 s: still wie d4a
    assert herz_lesen(herz)["protokoll"]["endzeile_unvollstaendig_seit_s"] is None
    os.utime(herz.protokoll, (jetzt - 121, jetzt - 121))  # gerade älter als 120 s: sichtbar
    assert herz_lesen(herz)["protokoll"]["endzeile_unvollstaendig_seit_s"] == pytest.approx(121, abs=0.5)


def test_herzschlag_d4b_beschaedigte_zeile_mit_zeilenende_zaehlt_eins_zustand_ok_zahlen_gueltig(herz):
    herz.protokoll.write_text(
        json.dumps(herz_zeile(vor_s=500)) + "\n" + '{"zeit": "kaputt\n' + json.dumps(herz_zeile(vor_s=100, kommentar="7001")) + "\n"
        + json.dumps(herz_zeile("eigen", vor_s=50)) + "\n", encoding="utf-8", newline="")
    for _ in range(2):  # im ersten und im zweiten Lauf (dauerhafte Beschädigung)
        p = herz_lesen(herz)["protokoll"]
        assert p["unlesbar"] == 1 and p["zeilen"] == 3 and p["endzeile_unvollstaendig_seit_s"] is None
        assert p["zaehlung_24h"]["gesendet"] == 2 and p["zaehlung_24h"]["eigen"] == 1
        assert p["letzter_eintrag"] == _iso(50)
    # Der Bestand bricht an derselben Datei laut ab (Befund an #3119); die Quelle nicht.
    with pytest.raises(hz.HerzschlagFehler):
        hz._protokoll_lesen()


def test_herzschlag_beschaedigung_arten_nichtobjekt_und_zeile_ohne_lesbare_zeit(herz):
    herz.protokoll.write_text("[1, 2]\n" + json.dumps({"ergebnis": "gesendet"}) + "\n"
                              + json.dumps({"zeit": "gestern", "ergebnis": "gesendet"}) + "\n\n"
                              + json.dumps(herz_zeile()) + "\n", encoding="utf-8", newline="")
    p = herz_lesen(herz)["protokoll"]
    assert p["unlesbar"] == 3 and p["zeilen"] == 1


def test_herzschlag_protokoll_nur_aus_beschaedigten_zeilen_zaehlt_sie_und_hat_null_lesbare(herz):
    herz.protokoll.write_bytes(b"{kaputt\n[1]\n")
    p = herz_lesen(herz)["protokoll"]
    assert p["vorhanden"] is True and p["zeilen"] == 0 and p["unlesbar"] == 2 and p["letzter_eintrag"] is None


def test_herzschlag_protokoll_nur_aus_alter_unvollstaendiger_endzeile_wird_sichtbar(herz):
    herz.protokoll.write_bytes(b'{"zeit": "halb')
    jetzt = HERZ_JETZT.timestamp()
    os.utime(herz.protokoll, (jetzt - 400, jetzt - 400))
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 0 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] == pytest.approx(400, abs=0.5)


def test_herzschlag_zeilenende_crlf_wie_windows_schreibt_ist_normal_lesbar(herz):
    herz.protokoll.write_bytes((json.dumps(herz_zeile()) + "\r\n").encode("utf-8"))
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 1 and p["unlesbar"] == 0 and p["endzeile_unvollstaendig_seit_s"] is None


def test_herzschlag_zaehlung_24h_je_ergebnis_verspaetet_letzte_zustellung_und_fenstergrenze(herz):
    zeilen = [herz_zeile("gesendet", vor_s=25 * 3600), herz_zeile("eigen", vor_s=24 * 3600 + 1),
              herz_zeile("gesendet", vor_s=3600, verzug=121.0, ticket="11"),
              herz_zeile("gesendet", vor_s=1800, verzug=120.0, ticket="12"),
              herz_zeile("eigen", vor_s=1700), herz_zeile("gefiltert", vor_s=1600),
              herz_zeile("keine_sitzung", vor_s=1500), herz_zeile("unzugestellt", vor_s=1400),
              herz_zeile("fehler", vor_s=1300), herz_zeile("vormerkung_fehler", vor_s=1200),
              herz_zeile("neu_erfunden", vor_s=1100)]
    herz.zeilen(*zeilen)
    p = herz_lesen(herz)["protokoll"]
    assert p["zeilen"] == 11
    assert p["zaehlung_24h"] == {"gesendet": 2, "eigen": 1, "gefiltert": 1, "keine_sitzung": 1,
                                 "unzugestellt": 1, "fehler": 1, "sonstige": 2}
    assert p["verspaetet_24h"] == 1  # nur verzug_s > 120; 120,0 zählt nicht
    assert p["letzte_zustellung"] == {"zeit": _iso(1800), "ticket": "12", "verzug_s": 120.0}
    assert p["letzter_eintrag"] == _iso(1100)


def test_herzschlag_letzter_eintrag_30_h_alt_bleibt_ohne_urteil_im_datenwert(herz):
    herz.zeilen(herz_zeile(vor_s=30 * 3600))
    p = herz_lesen(herz)["protokoll"]
    assert p["letzter_eintrag"] == _iso(30 * 3600) and p["zaehlung_24h"]["gesendet"] == 0


def test_herzschlag_keine_zahl_ausser_den_drei_zeitfenstern_im_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("ZAEHL_FENSTER_S = "):quelle.index("LESER = {")]
    assert cq.ZAEHL_FENSTER_S == 24 * 3600 and cq.FEHLER_FENSTER_S == 3 * 3600
    # 120 s kommt aus herzschlag.VERSPAETUNG_S (Import statt Abschrift), 12 h aus WARTEND_HINWEIS_S.
    assert "hz.VERSPAETUNG_S" in teil and "hz.WARTEND_HINWEIS_S" in teil and "hz.QUEUE_LIMIT" in teil
    assert not re.search(r"\b(120|43200|12 \* 3600)\b", teil)


def empfang_lage(herz, anzahl=5, **kw):
    zeilen = [herz_zeile(vor_s=3000 - 100 * i, ticket=str(100 + i), kommentar=str(9000 + i), sitzung="S-%d" % i, **kw)
              for i in range(anzahl)]
    herz.zeilen(*zeilen)
    return zeilen


def test_herzschlag_d8_1_alle_fuenf_angekommen_gelesen_nicht_rot(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert (e["geprueft"], e["angekommen"], e["gelesen"], e["ungelesen"]) == (5, 5, 5, 0)
    assert e["nicht_zugestellt_im_postfach"] == [] and e["nicht_im_postfach"] == 0
    orca = [b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]
    assert len(orca) == 1 and orca[0][1:] == ["orchestration", "inbox", "--limit", "1000", "--full", "--json"]
    assert [s for b, s, _ in herz.aufrufe if b[0] == "orca-attrappe"] == [8]


def test_herzschlag_d8_stichprobe_sind_die_juengsten_fuenf_gesendet_zeilen_der_24_h(herz):
    zeilen = empfang_lage(herz, anzahl=8)
    herz.postfach = [herz_nachricht(z) for z in zeilen[3:]]
    e = herz_lesen(herz)["empfang"]
    assert e["geprueft"] == 5 and e["angekommen"] == 5  # die drei ältesten werden nicht gefragt
    herz.zeilen(herz_zeile(vor_s=25 * 3600), herz_zeile("eigen", vor_s=60))
    e = herz_lesen(herz)["empfang"]
    assert e["geprueft"] == 0 and e["nicht_pruefbar"] == {"anzahl": 0, "grund": None}
    assert len([b for b, _, _ in herz.aufrufe if b[0] == "orca-attrappe"]) == 1  # kein zweiter Aufruf (d2d)


def test_herzschlag_d8_2g_aehnliche_id_praefix_ist_kein_treffer(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    z = zeilen[4]
    herz.postfach.append(herz_nachricht(z, url=HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"]) + "9"))
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (4, 1)


def test_herzschlag_d8_2h_id_nur_im_vorschautext_ist_kein_treffer(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    z = zeilen[4]
    fremd = herz_nachricht(z, url=HERZ_URL.format(t="999", k="1"))
    fremd["body"] = fremd["body"].replace("Vorschau", "Vorschau #issuecomment-" + z["kommentar_id"] + " " + HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"]))
    fremd["body"] += "\n" + HERZ_URL.format(t=z["ticket"], k=z["kommentar_id"])  # auch eine spätere Zeile zählt nicht
    herz.postfach.append(fremd)
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (4, 1)


def test_herzschlag_d8_2i_zwei_treffer_die_fruehere_nicht_vor_empfangen_gilt(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    z = zeilen[0]
    alt = herz_nachricht(z, vor_s=5000, delivered=True)          # vor `empfangen`: zählt nicht
    spaet = herz_nachricht(z, vor_s=300, delivered=False)        # früheste gültige, ohne Zustellmarke, alt genug
    spaeter = herz_nachricht(z, vor_s=10, delivered=True)
    herz.postfach = [spaeter, alt, spaet]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_zugestellt_im_postfach"] == [{"ticket": "100", "kommentar_id": "9000"}]


def test_herzschlag_d8_2j_gleiche_url_andere_sitzung_ist_nie_angekommen(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    herz.postfach = [herz_nachricht(zeilen[0], an="orca_session_id:ANDERE")]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_im_postfach"] == 1 and e["nicht_zugestellt_im_postfach"] == []


def test_herzschlag_d8_2j_neue_sendung_an_richtige_sitzung_fehlt_alte_ist_vor_empfangen(herz):
    zeilen = empfang_lage(herz, anzahl=1)
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=9000)]  # an die richtige Sitzung, aber vor `empfangen`
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 0 and e["nicht_im_postfach"] == 1


def test_herzschlag_d8_2k_nur_run_adresse_ist_grau_an_lauf_adressiert(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]] + [herz_nachricht(zeilen[4], an="run:abc")]
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["an_lauf_adressiert"], e["nicht_im_postfach"]) == (4, 1, 0)


def test_herzschlag_d8_2_und_2b_nicht_im_postfach_ist_grau_mit_zahl_egal_ob_fenster_deckt(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen[:4]]
    e = herz_lesen(herz)["empfang"]
    assert (e["geprueft"], e["angekommen"], e["nicht_im_postfach"]) == (5, 4, 1)
    assert e["nicht_zugestellt_im_postfach"] == [] and e["nicht_zugestellt"]["anzahl"] == 0
    # 2b: das Fenster deckt die Sendung nicht (genau --limit fremde, jüngere Zeilen); gleiche Anzeige.
    fremd = herz_nachricht(dict(zeilen[0], ticket="1", kommentar_id="1"), vor_s=5)
    herz.postfach = [fremd] * cq.EMPFANG_LIMIT
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["nicht_im_postfach"]) == (0, 5)


def test_herzschlag_d8_2e_im_postfach_ohne_zustellmarke_alt_rot_jung_neutral(herz):
    zeilen = empfang_lage(herz, anzahl=2)
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=300, delivered=False), herz_nachricht(zeilen[1], vor_s=30, delivered=False)]
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_zugestellt_im_postfach"] == [{"ticket": "100", "kommentar_id": "9000"}]
    assert e["offen_jung"] == 1 and e["angekommen"] == 0
    herz.postfach = [herz_nachricht(zeilen[0], vor_s=120, delivered=False), herz_nachricht(zeilen[1], vor_s=121, delivered=False)]
    e = herz_lesen(herz)["empfang"]
    assert [x["ticket"] for x in e["nicht_zugestellt_im_postfach"]] == ["101"] and e["offen_jung"] == 1  # 120 s ist noch jung


def test_herzschlag_d8_2f_ungelesen_ist_grau_und_zaehlt_als_angekommen(herz):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z, read=0 if i == 4 else 1) for i, z in enumerate(zeilen)]
    e = herz_lesen(herz)["empfang"]
    assert (e["angekommen"], e["gelesen"], e["ungelesen"]) == (5, 4, 1)


@pytest.mark.parametrize("ergebnis", ["unzugestellt", "fehler"])
def test_herzschlag_d8_2c_nicht_zugestellt_in_3_h_ist_rot_unabhaengig_von_der_stichprobe(herz, ergebnis):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile(ergebnis, vor_s=3 * 3600 - 60, ticket="555"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 5
    assert e["nicht_zugestellt"] == {"anzahl": 1, "arten": {ergebnis: 1}, "juengstes_ticket": "555"}


def test_herzschlag_d8_2c_aelter_als_3_h_ist_nicht_mehr_rot_die_24_h_zaehlung_zeigt_es_weiter(herz):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile("unzugestellt", vor_s=3 * 3600 + 60, ticket="555"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    d = herz_lesen(herz)
    assert d["empfang"]["nicht_zugestellt"]["anzahl"] == 0 and d["protokoll"]["zaehlung_24h"]["unzugestellt"] == 1


def test_herzschlag_d8_2c2_mischfall_fuenf_angekommen_dazu_jungere_fehler_zeile_rot_mit_art_und_ticket(herz):
    zeilen = [herz_zeile(vor_s=7200 - 10 * i, ticket=str(100 + i), kommentar=str(9000 + i), sitzung="S-%d" % i) for i in range(5)]
    herz.zeilen(*zeilen, herz_zeile("fehler", vor_s=600, ticket="321"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["angekommen"] == 5 and e["nicht_zugestellt"] == {"anzahl": 1, "arten": {"fehler": 1}, "juengstes_ticket": "321"}


def test_herzschlag_d8_2c3_und_2c4_keine_sitzung_und_vormerkung_fehler_sind_neutral_mit_zaehlung(herz):
    zeilen = empfang_lage(herz)
    herz.zeilen(*zeilen, herz_zeile("keine_sitzung", vor_s=500), herz_zeile("vormerkung_fehler", vor_s=400),
                herz_zeile("gesendet", vor_s=399, ticket="100", kommentar="9000", sitzung="S-0"))
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_zugestellt"]["anzahl"] == 0 and e["ohne_sitzung_3h"] == 1 and e["vormerkung_gescheitert_3h"] == 1


def test_herzschlag_d8_4_orca_fehlt_ist_nicht_pruefbar_grau_quelle_ok_protokollzahlen_bleiben(herz):
    empfang_lage(herz)
    herz.orca_fehler = "orca orchestration inbox scheitert: FileNotFoundError: nicht vorhanden"
    d = herz_lesen(herz)
    assert d["empfang"]["geprueft"] == 0 and d["empfang"]["angekommen"] == 0
    assert d["empfang"]["nicht_pruefbar"] == {"anzahl": 5, "grund": herz.orca_fehler}
    assert d["protokoll"]["zeilen"] == 5 and d["protokoll"]["zaehlung_24h"]["gesendet"] == 5


@pytest.mark.parametrize("ausgabe", ["kein json", json.dumps({"ok": False}), json.dumps({"ok": True, "result": {}}),
                                     json.dumps({"ok": True, "result": {"messages": "x"}}), json.dumps([1])])
def test_herzschlag_d8_orca_ausgabe_unlesbar_ist_nicht_pruefbar_nie_ein_urteil(herz, monkeypatch, ausgabe):
    empfang_lage(herz)
    alt = hz._lauf
    monkeypatch.setattr(hz, "_lauf", lambda b, s, w: SimpleNamespace(stdout=ausgabe) if b[0] == "orca-attrappe" else alt(b, s, w))
    e = herz_lesen(herz)["empfang"]
    assert e["nicht_pruefbar"]["anzahl"] == 5 and "unlesbar" in e["nicht_pruefbar"]["grund"] and e["angekommen"] == 0


def test_herzschlag_d_gh_ausfall_ist_lauter_exit_1_ohne_erfundene_zahl(herz, capsys):
    herz.zeilen(herz_zeile())
    herz.gh_fehler = "gh run list endet mit 1: boom"
    assert cq.main(["herzschlag"]) == 1
    aus = capsys.readouterr()
    assert "FEHLER: gh" in aus.err and aus.out == ""


def test_herzschlag_d5_haengende_gh_attrappe_endet_nach_der_zeitgrenze_als_exit_1_art_exit(herz, capsys):
    herz.zeilen(herz_zeile())
    herz.gh_fehler = "gh run list ohne Antwort nach 30 s"
    assert cq.main(["herzschlag"]) == 1
    assert "ohne Antwort nach 30 s" in capsys.readouterr().err
    h = ce.sammeln_quelle("herzschlag", [sys.executable, "-c", "import sys; print('FEHLER: gh run list ohne Antwort nach 30 s', file=sys.stderr); sys.exit(1)"],
                          herz.protokoll.parent / "ausgabe")
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "exit" and h["daten"] is None
    assert "ohne Antwort nach 30 s" in h["fehler"]["text"]


@pytest.mark.schwer(warum_nicht_leichter="Startet eine echte schlafende gh-Attrappe als Kindprozess, damit die Zeitgrenze von herzschlag._lauf wirklich auslöst; eine Attrappe an _lauf prüft diese Grenze nicht.",
                    zustaendig="SYS-COCKPIT-01 #2818")
def test_herzschlag_d5_echter_haengender_gh_kindprozess_loest_die_30_s_grenze_aus(tmp_path, monkeypatch, capsys):
    attrappe = tmp_path / "gh_haengt.py"
    attrappe.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(attrappe)]))
    monkeypatch.setenv("KS_ORCA_BIN", "orca-nicht-vorhanden")
    (tmp_path / "ablage_zustand").mkdir()
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    monkeypatch.setattr(hz, "GH_SEKUNDEN", 1)  # Zeitgrenze nur für diesen Test verkürzt (Beweis der Auslösung, kein Wert der Quelle)
    beginn = time.monotonic()
    assert cq.main(["herzschlag"]) == 1
    assert time.monotonic() - beginn < 30
    assert "ohne Antwort nach 1 s" in capsys.readouterr().err


def test_herzschlag_main_gibt_gueltiges_json_nach_schema_aus(herz, capsys):
    zeilen = empfang_lage(herz)
    herz.postfach = [herz_nachricht(z) for z in zeilen]
    assert cq.main(["herzschlag"]) == 0
    ce.schema_pruefen("herzschlag", json.loads(capsys.readouterr().out))


def test_herzschlag_hat_keinen_schreibweg_im_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("ZAEHL_FENSTER_S = "):quelle.index("LESER = {")]
    code = " ".join(z for z in teil.splitlines() if not z.lstrip().startswith("#"))
    for verboten in ('"send"', '"reply"', '"POST"', '"issue"', '"comment"', ".write_text", ".write_bytes", "open("):
        assert verboten not in code, verboten


def test_herzschlag_importiert_die_unterstrich_funktionen_des_bestands_und_bricht_laut_wenn_eine_fehlt():
    for name in ("_protokoll_pfad", "_wartende_laeufe", "_sorte_nach_alter", "_bin_naht", "_orca_weg", "_epoch",
                 "_lauf", "_jetzt", "WARTEND_HINWEIS_S", "VERSPAETUNG_S", "QUEUE_LIMIT", "GH_SEKUNDEN",
                 "GH_BIN_ENV", "HerzschlagFehler"):
        assert hasattr(hz, name), name
    import worker_runner as wr
    assert hasattr(wr.Leser, "liste") and hasattr(wr, "labels") and wr.REPO.endswith("/")
    assert hz.VERSPAETUNG_S == 120 and hz.WARTEND_HINWEIS_S == 12 * 3600 and hz.QUEUE_LIMIT == 100



# ---------------------------------------------------------------- E20: Quelle `mutation_trend`
#
# Gefangener Fehler: die Quelle fehlt (kein Eintrag in LESER/QUELLEN/SCHEMATA), oder ein Holweg-/Verlaufsfehler
# wird still zu einer Zahl, statt als Ausfall mit Grund zu enden. Attrappen nur an `cq.aufruf` (gh) und am
# Verlauf als Artefakt-Datei; keine echten gh-Aufrufe, kein Schreibaufruf.
import mutation_trend as mt  # noqa: E402

MUT_ARTEFAKT = {"id": 15984807794, "name": "mutation-trend", "expired": False,
                "created_at": "2026-12-06T11:25:57Z", "expires_at": "2027-03-06T09:26:36Z",
                "workflow_run": {"id": 47633136908}}


def mut_zeile(ziel="z1", datum="2026-12-01T00:00:00Z", status="ok", quote=0.5, mutanten=100, dauer=60.0, commit="a" * 40):
    ok = status == "ok"
    getoetet = round(quote * mutanten) if ok else None
    return {"datum": datum, "commit": commit, "ziel": ziel, "mutanten": mutanten if ok else None,
            "getoetet": getoetet, "ueberlebt": mutanten - getoetet if ok else None,
            "zeitueberschreitung": 0 if ok else None, "fehler": 0 if ok else None,
            "quote": quote if ok else None, "dauer_s": dauer, "status": status}


class MutWelt:
    """gh-Attrappe an `cq.aufruf`; `verlauf` ist der Text der Datei im Artefakt (None = Datei fehlt)."""

    def __init__(self, monkeypatch):
        self.aufrufe = []
        self.artefakte = [dict(MUT_ARTEFAKT)]
        self.total = None
        self.liste_text = None
        self.fehler = None
        self.download_fehler = None
        self.verlauf = ""
        self.ordner = []
        monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
        monkeypatch.setattr(cq, "aufruf", self.aufruf)

    def zeilen(self, *zeilen, ende="\n"):
        self.verlauf = "".join(json.dumps(z) + ende for z in zeilen)

    def aufruf(self, args, *, timeout=cq.ZEITGRENZE_S):
        self.aufrufe.append((list(args), timeout))
        assert args[0] == "gh-attrappe", args
        if self.fehler:
            raise self.fehler
        if args[1] == "api":
            if self.liste_text is not None:
                return self.liste_text
            total = len(self.artefakte) if self.total is None else self.total
            return json.dumps({"total_count": total, "artefakte": None, "artifacts": self.artefakte})
        assert args[1:3] == ["run", "download"], args
        if self.download_fehler:
            raise self.download_fehler
        ziel = Path(args[args.index("-D") + 1])
        self.ordner.append(ziel)
        if self.verlauf is not None:
            (ziel / "verlauf.jsonl").write_text(self.verlauf, encoding="utf-8")
        return ""

    def schreibend(self):
        return [a for a, _ in self.aufrufe if a[1:2] == ["api"] and ("--method" in a or "-X" in a)
                or {"workflow", "delete", "comment", "issue"} & set(a)]


@pytest.fixture
def mut(monkeypatch):
    return MutWelt(monkeypatch)


def mut_lesen(mut):
    daten = cq.mutation_trend()
    ce.schema_pruefen("mutation_trend", daten)
    assert mut.schreibend() == []
    return daten


def test_mutation_trend_ist_quelle_mit_schema_und_leser():
    assert "mutation_trend" in ce.QUELLEN and "mutation_trend" in ce.SCHEMATA and "mutation_trend" in cq.LESER


def test_mutation_trend_gesund_struktur_felder_und_gh_aufrufe_nur_lesend_mit_30_s(mut):
    mut.zeilen(mut_zeile(datum="2026-12-01T00:00:00Z"), mut_zeile(datum="2026-12-08T00:00:00Z", quote=0.55, commit="b" * 40))
    d = mut_lesen(mut)
    assert d["artefakt"] == {"lauf": 47633136908, "id": 15984807794, "erstellt": "2026-12-06T11:25:57Z",
                             "laeuft_ab": "2027-03-06T09:26:36Z"}
    assert d["zeilen_gesamt"] == 2 and d["juengste_zeile"] == "2026-12-08T00:00:00Z"
    z = d["ziele"][0]
    assert (z["ziel"], z["im_fenster"], z["aelter"]) == ("z1", 2, 0)
    assert z["eintraege"][1]["commit"] == "b" * 10 and z["eintraege"][1]["delta_text"] == "+5.00 pp"
    assert z["eintraege"][0]["delta_text"] == "–" and z["eintraege"][0]["quote_text"] == "50.00 %"
    liste, laden = (a for a, _ in mut.aufrufe)
    assert "name=mutation-trend" in liste[2] and "per_page=100" in liste[2] and "actions/artifacts" in liste[2]
    assert laden[:5] == ["gh-attrappe", "run", "download", "47633136908", "-n"] and laden[5] == "mutation-trend"
    assert all(t == 30 for _, t in mut.aufrufe)


def test_mutation_trend_waehlt_juengstes_nicht_abgelaufenes_artefakt(mut):
    alt = dict(MUT_ARTEFAKT, id=1, created_at="2026-11-01T00:00:00Z", workflow_run={"id": 11})
    neu_abgelaufen = dict(MUT_ARTEFAKT, id=2, created_at="2026-12-07T00:00:00Z", expired=True, workflow_run={"id": 22})
    mut.artefakte = [alt, neu_abgelaufen, dict(MUT_ARTEFAKT)]
    mut.zeilen(mut_zeile())
    assert mut_lesen(mut)["artefakt"]["lauf"] == 47633136908


def test_mutation_trend_arbeitsordner_ist_nach_dem_lauf_geloescht(mut, tmp_path):
    mut.zeilen(mut_zeile())
    mut_lesen(mut)
    assert mut.ordner and not mut.ordner[0].exists()
    assert list((tmp_path / cq.ARBEIT_WURZEL).iterdir()) == []
    assert ".cockpit_arbeit" in str(mut.ordner[0]) and mut.ordner[0].name.startswith("mutation_trend-")


def md_zeilen(text):
    """Parst die Markdown-Tabellen von `tabelle` (nur im Test, nie in der Quelle): {ziel: ([zeilen], aelter)}."""
    erg, ziel = {}, None
    for z in text.splitlines():
        if z.startswith("## "):
            ziel = z[3:]
            erg[ziel] = ([], 0)
        elif z.startswith("| 2") and ziel:
            erg[ziel][0].append([c.strip() for c in z.strip("|").split("|")])
        elif " ältere Einträge im Verlauf" in z:
            erg[ziel] = (erg[ziel][0], int(z.split()[0]))
    return erg


def mut_zeilen_gemischt():
    z = []
    for i in range(33):
        z.append(mut_zeile("a_ziel", "2026-10-%02dT00:00:00Z" % (i % 28 + 1) if i < 28 else "2026-11-%02dT00:00:00Z" % (i - 27),
                           quote=0.2 + i / 100, mutanten=100 + i, dauer=60.4 + i))
    z.append(mut_zeile("b_ziel", "2026-12-01T00:00:00Z", "kein_bericht", dauer=None))
    z.append(mut_zeile("b_ziel", "2026-12-02T00:00:00Z", quote=0.1234))
    z.append(mut_zeile("b_ziel", "2026-12-03T00:00:00Z", quote=0.1534, dauer=3968.0))
    return z


def test_mutation_trend_struktur_gleich_der_ausgabe_von_tabelle_zeile_fuer_zeile(mut):
    zeilen = mut_zeilen_gemischt()
    mut.zeilen(*zeilen)
    d = mut_lesen(mut)
    erwartet = md_zeilen(mt.tabelle(mt.verlauf_lesen(_schreibe(mut))))
    assert [z["ziel"] for z in d["ziele"]] == sorted(erwartet)
    for z in d["ziele"]:
        tz, aelter = erwartet[z["ziel"]]
        assert z["aelter"] == aelter and z["im_fenster"] == len(z["eintraege"]) == len(tz) <= mt.FENSTER
        for e, t in zip(z["eintraege"], tz):
            zahlen = ["–" if e[k] is None else str(e[k]) for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler")]
            dauer = "–" if e["dauer_s"] is None else "%.0f" % e["dauer_s"]
            assert [e["datum"], "`%s`" % e["commit"], e["status"], *zahlen, e["quote_text"], e["delta_text"], dauer] == t


def _schreibe(mut):
    pfad = mut.ordner[0].parent.parent / "vergleich.jsonl"
    pfad.write_text(mut.verlauf, encoding="utf-8")
    return pfad


def test_mutation_trend_fenster_31_zeilen_zeigt_30_und_sagt_eine_aeltere(mut):
    mut.zeilen(*[mut_zeile(datum="2026-11-%02dT00:00:00Z" % (i + 1) if i < 30 else "2026-12-01T00:00:00Z") for i in range(31)])
    d = mut_lesen(mut)
    z = d["ziele"][0]
    assert (z["im_fenster"], z["aelter"], d["zeilen_gesamt"]) == (30, 1, 31) and mt.FENSTER == 30
    assert z["eintraege"][0]["datum"] == "2026-11-02T00:00:00Z"


def test_mutation_trend_delta_drei_ok_zeilen_und_verschachtelte_ziele(mut):
    mut.zeilen(mut_zeile("a", "2026-12-01T00:00:00Z", quote=0.5), mut_zeile("b", "2026-12-01T12:00:00Z", quote=0.9),
               mut_zeile("a", "2026-12-02T00:00:00Z", quote=0.55), mut_zeile("b", "2026-12-02T12:00:00Z", quote=0.8),
               mut_zeile("a", "2026-12-03T00:00:00Z", quote=0.54))
    ziele = {z["ziel"]: [e["delta_text"] for e in z["eintraege"]] for z in mut_lesen(mut)["ziele"]}
    assert ziele == {"a": ["–", "+5.00 pp", "-1.00 pp"], "b": ["–", "-10.00 pp"]}


def test_mutation_trend_fuenf_status_werte_nicht_ok_ist_strich_nie_null_und_delta_danach_strich(mut):
    z = [mut_zeile("a", "2026-12-0%dT00:00:00Z" % (i + 1), s, quote=0.5 + i / 100)
         for i, s in enumerate(("ok", "kein_bericht", "ok", "unlesbar", "budget_gesperrt", "job_ausgefallen"))]
    mut.zeilen(*z, mut_zeile("b", "2026-12-01T00:00:00Z"))
    d = mut_lesen(mut)
    a = d["ziele"][0]["eintraege"]
    assert [e["status"] for e in a] == ["ok", "kein_bericht", "ok", "unlesbar", "budget_gesperrt", "job_ausgefallen"]
    for e in a:
        if e["status"] != "ok":
            assert e["quote_text"] == "–" and e["delta_text"] == "–"
            assert [e[k] for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler")] == [None] * 5
    assert a[2]["delta_text"] == "–"  # Delta nach einer Nicht-ok-Zeile
    assert d["ziele"][1]["eintraege"][0]["quote_text"] == "50.00 %"


@pytest.mark.parametrize("inhalt", ["", "\n\n  \n"])
def test_mutation_trend_c1_c2_leerer_verlauf_ist_kein_ausfall(mut, inhalt):
    mut.verlauf = inhalt
    d = mut_lesen(mut)
    assert d["zeilen_gesamt"] == 0 and d["ziele"] == [] and d["juengste_zeile"] is None


def test_mutation_trend_c3_beschaedigte_zeile_2_nennt_die_zeilennummer(mut):
    mut.verlauf = json.dumps(mut_zeile()) + "\n{kaputt\n"
    with pytest.raises(OSError, match=r":2:"):
        cq.mutation_trend()


@pytest.mark.parametrize("zeile", [{"datum": "x"}, dict(mut_zeile(), status="neu")])
def test_mutation_trend_c4_falsche_felder_oder_unbekannter_status_ist_exit(mut, zeile, capsys):
    mut.verlauf = json.dumps(zeile) + "\n"
    with pytest.raises(OSError):
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 1 and "FEHLER" in capsys.readouterr().err


def test_mutation_trend_c5b_ungueltiges_datum_in_der_aeltesten_zeile_ausserhalb_des_fensters_ist_ungueltig(mut, capsys, tmp_path):
    """Audit R2: das Datum wird je Verlaufszeile vor dem Zuschnitt aufs Fenster geprüft, nicht nur in den 30 gezeigten."""
    mut.zeilen(mut_zeile(datum="gestern"), *[mut_zeile(datum="2026-11-%02dT00:00:00Z" % (i + 1)) for i in range(30)])
    with pytest.raises(ValueError):
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 0
    h = sammeln_mut(tmp_path, stdout=capsys.readouterr().out)
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig"


def test_mutation_trend_c5_datum_kein_iso_text_wird_vom_schema_abgewiesen(mut, capsys, tmp_path):
    mut.zeilen(mut_zeile(datum="gestern"))
    with pytest.raises(ValueError):  # seit Audit R2 schon in der Quelle (jede Zeile), nicht erst im Schema
        cq.mutation_trend()
    assert cq.main(["mutation_trend"]) == 0
    h = sammeln_mut(tmp_path, stdout=capsys.readouterr().out)  # der Sammler weist die Struktur als ungueltig ab
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "ungueltig" and h["daten"] is None


def sammeln_mut(tmp_path, stdout=None, exit_code=0, stderr=""):
    code = "import sys\n"
    if stdout is not None:
        code += "sys.stdout.buffer.write(%r)\n" % stdout.encode("utf-8")  # ASCII-sicherer Bytes-Literal, unabhaengig von der Konsolen-Codepage
    if stderr:
        code += "sys.stderr.buffer.write(%r)\n" % stderr.encode("utf-8")
    code += "sys.exit(%d)\n" % exit_code
    return ce.sammeln_quelle("mutation_trend", [sys.executable, "-c", code], tmp_path / "aus")


FALL_B = [
    ("b1_leere_liste", dict(artefakte=[], total=0), "exit", "kein Artefakt mutation-trend vorhanden"),
    ("b2_alle_abgelaufen", dict(artefakte=[dict(MUT_ARTEFAKT, expired=True), dict(MUT_ARTEFAKT, expired=True, id=3)]),
     "exit", "alle 2 Artefakte mutation-trend abgelaufen (jüngstes created_at 2026-12-06T11:25:57Z)"),
    ("b3_gh_exit_1", dict(fehler=subprocess.CalledProcessError(1, "gh")), "exit", "gh"),
    ("b4_kein_json", dict(liste_text="kein json"), "ungueltig", None),
    ("b5_zeitgrenze", dict(fehler=subprocess.TimeoutExpired("gh", 30)), "exit", "30"),
    ("b6_unvollstaendig", dict(total=5), "exit", "Liste unvollständig"),
    ("b7_abruf_exit_1", dict(download_fehler=subprocess.CalledProcessError(1, "gh run download")), "exit", "gh run download"),
    ("b8_ohne_verlauf", dict(verlauf=None), "exit", "verlauf.jsonl"),
]


@pytest.mark.parametrize("name,lage,art,text", FALL_B, ids=[f[0] for f in FALL_B])
def test_mutation_trend_b_fehlerfaelle_enden_als_ausfall_mit_grund_ohne_erfundene_zahl(mut, capsys, name, lage, art, text):
    mut.zeilen(mut_zeile())
    for k, v in lage.items():
        setattr(mut, k, v)
    erg = cq.main(["mutation_trend"])
    aus = capsys.readouterr()
    assert aus.out == "" or aus.out.strip().startswith('"')
    if art == "exit":
        assert erg == 1 and text in aus.err, (name, aus.err)
    else:
        assert erg == 0 and aus.out.strip().startswith('"')
    assert mut.schreibend() == []
    for ordner in mut.ordner:
        assert not ordner.exists()


def test_mutation_trend_b_ausfall_haelt_die_letzte_gute_zahl_und_b9_ohne_guten_lauf_keine_daten(mut, tmp_path):
    mut.zeilen(mut_zeile())
    gut = json.dumps(cq.mutation_trend())
    h = sammeln_mut(tmp_path, stdout=gut)
    assert h["zustand"] == "ok" and h["daten"]["zeilen_gesamt"] == 1
    h = sammeln_mut(tmp_path, exit_code=1, stderr="FEHLER: Liste unvollständig")
    assert h["zustand"] == "ausgefallen" and h["fehler"]["art"] == "exit" and "Liste unvollständig" in h["fehler"]["text"]
    assert h["daten"]["zeilen_gesamt"] == 1 and h["erzeugt_um"] is not None
    h = sammeln_mut(tmp_path / "neu", exit_code=1, stderr="FEHLER: kein Artefakt mutation-trend vorhanden")
    assert h["zustand"] == "ausgefallen" and h["daten"] is None and h["erzeugt_um"] is None


@pytest.mark.schwer(warum_nicht_leichter="Startet eine echte schlafende gh-Attrappe als Kindprozess, damit die Zeitgrenze von aufruf() wirklich auslöst; eine Attrappe an aufruf prüft diese Grenze nicht.",
                    zustaendig="SYS-COCKPIT-01 #2818")
def test_mutation_trend_b5_echter_haengender_gh_kindprozess_loest_die_zeitgrenze_aus(tmp_path, monkeypatch, capsys):
    attrappe = tmp_path / "gh_haengt.py"
    attrappe.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(attrappe)]))
    monkeypatch.setattr(cq, "MUTATION_GH_SEKUNDEN", 1)  # nur für diesen Test verkürzt (Beweis der Auslösung, kein Wert der Quelle)
    beginn = time.monotonic()
    assert cq.main(["mutation_trend"]) == 1
    assert time.monotonic() - beginn < 30 and "FEHLER" in capsys.readouterr().err


def test_mutation_trend_zeitgrenze_je_gh_aufruf_ist_30_s_und_unter_v2():
    assert cq.MUTATION_GH_SEKUNDEN == 30 and 2 * cq.MUTATION_GH_SEKUNDEN < cq.ZEITGRENZE_S


def test_mutation_trend_main_gibt_gueltiges_json_nach_schema_aus(mut, capsys):
    mut.zeilen(mut_zeile())
    assert cq.main(["mutation_trend"]) == 0
    ce.schema_pruefen("mutation_trend", json.loads(capsys.readouterr().out))


def test_mutation_trend_schema_zusatzpruefung_weist_widerspruechliche_zahlen_ab(mut):
    mut.zeilen(mut_zeile(), mut_zeile(datum="2026-12-02T00:00:00Z"))
    d = mut_lesen(mut)
    kaputt = json.loads(json.dumps(d))
    kaputt["zeilen_gesamt"] = 5
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["juengste_zeile"] = "2020-01-01T00:00:00Z"
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["ziele"][0]["im_fenster"] = 1
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)
    kaputt = json.loads(json.dumps(d))
    kaputt["ziele"][0]["eintraege"][0].update(status="kein_bericht")
    with pytest.raises(ValueError):
        ce.schema_pruefen("mutation_trend", kaputt)


def mut_quelltext():
    quelle = (cq.ROOT / "scripts/cockpit_quellen.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("MUTATION_GH_SEKUNDEN = "):quelle.index("LESER = {")]
    return " ".join(z for z in teil.splitlines() if not z.lstrip().startswith("#"))


def test_mutation_trend_hat_keinen_schreibweg_und_keine_schwelle_im_quelltext():
    code = mut_quelltext()
    for verboten in ('"send"', '"reply"', '"POST"', '"issue"', '"comment"', '"workflow"', '"delete"', ".write_text",
                     ".write_bytes", "open(", "--method", "-X"):
        assert verboten not in code, verboten
    assert not re.search(r"(quote|alter|delta)\w*\s*(<|>|<=|>=)\s*\d", code, re.I)


def test_mutation_trend_importiert_die_unterstrich_funktionen_des_bestands_und_bricht_laut_wenn_eine_fehlt():
    for name in ("verlauf_lesen", "_prozent", "_delta", "tabelle", "FENSTER", "VerlaufFehler"):
        assert hasattr(mt, name), name
    assert mt.FENSTER == 30
    import herzschlag as hz2
    assert hasattr(hz2, "_bin_naht") and hz2.GH_BIN_ENV == "KS_GH_BIN"


# ---------------------------------------------------------------- #3028 W3-E12: mutation_trend(lauf_id=...)
#
# Gefangener Fehler: mit `lauf_id` fragt der Leser die Repo-Artefaktliste (Abbruch "Liste unvollständig" bei mehr als
# 100 Einträgen) statt gezielt die Artefakte des einen Laufs, oder er nimmt ein Artefakt eines anderen Laufs.
# Attrappe nur an `cq.aufruf` (gh); kein echter gh-Aufruf.
class MutLaufWelt(MutWelt):
    """Wie MutWelt, dazu `actions/runs/<Id>/artifacts`; die Repo-Liste meldet 150 bei einem gelieferten Eintrag."""

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch)
        self.total = 150
        self.lauf_artefakte = {}

    def aufruf(self, args, *, timeout=cq.ZEITGRENZE_S):
        if args[1] == "api" and "/actions/runs/" in args[2]:
            self.aufrufe.append((list(args), timeout))
            lauf = args[2].split("/actions/runs/")[1].split("/")[0]
            arts = self.lauf_artefakte.get(lauf, [])
            return json.dumps({"total_count": len(arts), "artifacts": arts})
        return super().aufruf(args, timeout=timeout)


@pytest.fixture
def mutlauf(monkeypatch):
    return MutLaufWelt(monkeypatch)


def test_mutation_trend_mit_lauf_id_ueber_100_artefakte_ohne_abbruch(mutlauf):
    mutlauf.lauf_artefakte["47633136908"] = [dict(MUT_ARTEFAKT)]
    mutlauf.zeilen(mut_zeile())
    d = cq.mutation_trend(lauf_id=47633136908)
    assert d["artefakt"]["lauf"] == 47633136908
    pfade = [a[2] for a, _ in mutlauf.aufrufe if a[1] == "api"]
    assert len(pfade) == 1 and "actions/runs/47633136908/artifacts" in pfade[0] and "name=mutation-trend" in pfade[0]
    assert "actions/artifacts" not in pfade[0]
    lade = [a for a, _ in mutlauf.aufrufe if a[1] == "run"]
    assert lade[0][3] == "47633136908"
    assert mutlauf.schreibend() == []


def test_mutation_trend_ohne_lauf_id_bleibt_liste_unvollstaendig(mutlauf):
    mutlauf.zeilen(mut_zeile())
    with pytest.raises(OSError, match="Liste unvollständig"):
        cq.mutation_trend()


def test_mutation_trend_lauf_ohne_frisches_artefakt_oserror(mutlauf):
    mutlauf.lauf_artefakte["47633136908"] = [dict(MUT_ARTEFAKT, expired=True)]
    mutlauf.lauf_artefakte["99"] = []
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 47633136908"):
        cq.mutation_trend(lauf_id=47633136908)
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 99"):
        cq.mutation_trend(lauf_id=99)
    # Ein Artefakt eines anderen Laufs wird nie herangezogen.
    mutlauf.lauf_artefakte["7"] = [dict(MUT_ARTEFAKT, workflow_run={"id": 8})]
    with pytest.raises(OSError, match="kein frisches Artefakt für Lauf 7"):
        cq.mutation_trend(lauf_id=7)
    assert not [a for a, _ in mutlauf.aufrufe if a[1] == "run"]


def test_routinen_quelle_nimmt_externe_zeile_in_schema_und_anzahl_auf(monkeypatch, tmp_path):
    import worker_ablage as wa
    import worker_tafel as wt
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / name)
    with wa._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO runner_workflow_pruefung VALUES (?,?,?,?,?,?)",
                   ("ks-mutation-trend.yml", 20261206, "ok", 47633136908, "ok", "2026-12-07T10:00:00+00:00"))
    plan = {"chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}}, "toleranz_min": 120,
            "erneuern": "0 8 * * 1,3,5", "routinen": [],
            "externe": [{"name": "mutation-trend", "workflow": "ks-mutation-trend.yml", "cron": "41 1 * * 0",
                         "zone": "UTC", "toleranz_min": 720, "seit": "2026-12-06", "aktiv": True}]}
    daten = wt.lage_daten(plan, None, datetime(2026, 12, 8, 12, tzinfo=wt.ZoneInfo("Europe/Berlin")))

    def run(args):
        assert args[-2:] == ["lage", "--json"]
        return json.dumps(daten)

    monkeypatch.setattr(cq, "aufruf", run)
    ergebnis = cq.routinen()
    ce.schema_pruefen("routinen", ergebnis)
    assert ergebnis["anzahl_routinen"] == 1 and ergebnis["routinen"][0]["art"] == "extern"
    assert ergebnis["gesamt_ampel"] == "gruen"
