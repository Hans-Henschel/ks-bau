"""5000-E1: bedingte Warte-Abrufe an der gh-Systemgrenze.

T1–T5: E1 Punkt 1–2; T6: nicht langsamer; T7: E1 Punkt 2;
T11b: E1 Punkt 3; T3b: Beispiel 3; T8: E1 Punkt 5/E3;
T9–T11: E1 Punkt 1 (T11: Beispiel 11).
Grenzen: kein Netz, keine Aussage zum GitHub-Limit, API-Laufzeiten oder echten
Logtransport. Zeit und gh sind injiziert; die echten Schleifen laufen.
"""
import json
from subprocess import CompletedProcess

import pytest

KOPF = "kopf"
URL = "repos/{owner}/{repo}/commits/kopf/check-runs?check_name=ks-vortest"
ZEIT = "2026-12-20T10:00:00Z"


@pytest.fixture
def wm():
    from scripts import welle_merge
    return welle_merge


def _antwort(daten=None, etag='W/"e1"', *, rc=0, fehler="", kopfname="Etag"):
    if rc:
        return CompletedProcess([], rc, "HTTP/2.0 304 Not Modified\r\n\r\n", fehler)
    kopf = "HTTP/2.0 200 OK\r\n"
    if etag is not None:
        kopf += f"{kopfname}: {etag}\r\n"
    return CompletedProcess([], 0, kopf + "\r\n" + json.dumps(daten), "")


def _unveraendert():
    return _antwort(rc=1, fehler="gh: HTTP 304")


def _gh_folge(wm, monkeypatch, *antworten):
    folge = iter(antworten)
    aufrufe = []

    def gh(args, cwd):
        aufrufe.append(list(args))
        return next(folge)
    monkeypatch.setattr(wm, "_gh", gh)
    return aufrufe


def _vortest(status="in_progress", conclusion=None):
    return {"check_runs": [{"id": 1, "name": "ks-vortest", "status": status,
                             "conclusion": conclusion, "started_at": ZEIT}]}


def _mergify(raus=False):
    return {"check_runs": [{"id": 2, "name": "Mergify Merge Queue",
                             "status": "completed" if raus else "in_progress",
                             "conclusion": "neutral" if raus else None,
                             "started_at": ZEIT, "completed_at": ZEIT if raus else None,
                             "output": {"title": "Dequeued test" if raus else "Waiting"}}]}


def _welt(wm, monkeypatch, tmp_path, *, vortest, mergify=None, laeufe=None,
          ende=20, events=False, pr_fehler=False):
    """Fehlergrenze: 20 Schlafaufrufe belegen einen nicht endenden Testlauf.

    Kein Produktlimit und keine Stoppuhr; endliche Folgen scheitern vorher laut.
    """
    (tmp_path / ".mergify.yml").write_text(
        "queue_rules:\n  - name: default\n    queue_conditions:\n"
        "      - check-success = ks-vortest\n", encoding="utf-8")
    vi = iter(vortest)
    mi = iter(mergify or [])
    li = iter(laeufe or [])
    calls, waits = [], []
    runde = [0]

    def gh(args, cwd):
        assert cwd == str(tmp_path)
        calls.append(list(args))
        if args[:2] == ["variable", "get"]:
            return CompletedProcess(args, 0, "an", "")
        if args[:2] == ["pr", "view"]:
            runde[0] += 1
            if pr_fehler and runde[0] == 1:
                return CompletedProcess(args, 1, "", "network error")
            daten = {"state": "MERGED" if runde[0] >= ende else "OPEN",
                     "headRefOid": KOPF, "mergeable": "MERGEABLE",
                     "labels": [{"name": "dequeued"}] if events and runde[0] >= 2 else [],
                     "comments": [{"body": wm.MERGIFY_EINREIHEN, "createdAt": ZEIT,
                                   "author": {"login": "hans"}}]}
            return CompletedProcess(args, 0, json.dumps(daten), "")
        if args[0] == "api":
            if "check_name=ks-vortest" in args[-1]:
                out = next(vi)
            elif "check_name=Mergify" in args[-1]:
                out = next(mi)
            elif "/runs?" in args[-1]:
                out = next(li)
            elif "/events" in args[-1]:
                return CompletedProcess(args, 0, json.dumps([[{
                    "event": "labeled", "label": {"name": "dequeued"},
                    "created_at": "2026-12-19T10:00:00Z"}]]), "")
            else:
                pytest.fail(f"unerwarteter Endpunkt: {args}")
            # Unbedingter Alt-Weg liest denselben Zustand ohne HTTP-Kopf.
            if "-i" not in args and out.returncode == 0:
                return CompletedProcess(args, 0, out.stdout.split("\r\n\r\n", 1)[1], "")
            return out
        if args[:2] == ["run", "rerun"]:
            return CompletedProcess(args, 0, "", "")
        pytest.fail(f"unerwarteter gh-Aufruf: {args}")

    def schlafen(s):
        waits.append(s)
        assert len(waits) <= 20, "Testlauf endet nicht"

    monkeypatch.setattr(wm, "_gh", gh)
    monkeypatch.setattr(wm, "labels_setzen", lambda *a, **k: "")
    return calls, waits, schlafen


@pytest.mark.parametrize("rc,stdout,stderr,etag,erwartet,zaehler", [
    (0, "HTTP/2.0 304 Not Modified\r\n\r\n", "", True, ([1], False, ""), [0, 1]),
    (0, "HTTP/2.0 304 Not Modified\r\n\r\n", "", False,
     (None, False, "304 ohne bedingte Abfrage"), [0, 0]),
    (0, None, "gh: HTTP 304", True, ([2], True, ""), [1, 0]),
    (2, "HTTP/2.0 304 Not Modified\r\n\r\n", "network error", True, None, [0, 0]),
    (1, "HTTP/2.0 304 Not Modified\r\n\r\n", "", True, ([1], False, ""), [0, 1]),
    (0, "warning\nHTTP/2.0 304 Not Modified\n\n", "", True, None, [0, 0]),
    (0, "HTTP/2.0 200 OK\n\nHTTP/2.0 304", "", True, None, [1, 0]),
])
def test_bedingt_304_mit_rc0_statuszeile(
        wm, monkeypatch, rc, stdout, stderr, etag, erwartet, zaehler):
    """N7: rc-0-304 ist Fehler statt Cache-Treffer; echte gh-Version nicht belegt."""
    out = CompletedProcess([], rc, _antwort([2]).stdout if stdout is None else stdout, stderr)
    _gh_folge(wm, monkeypatch, out)
    abrufe = wm._Abrufe(wm._gh, "Test")
    merker = {URL: ('"e1"', [1])} if etag else {}
    ergebnis = wm._gh_bedingt(URL, merker, abrufe)
    if erwartet is None:
        assert ergebnis[0] is None and not ergebnis[1] and ergebnis[2]
    else:
        assert ergebnis == erwartet
    assert abrufe.bedingt["Vortest-Check-Run"] == zaehler


@pytest.mark.parametrize("phase", ["vorpruefung", "warteschlange"])
def test_vorpruefung_laufliste_304_rc0_laeuft_weiter(
        wm, monkeypatch, tmp_path, capsys, phase):
    """N8: rc-0-304 bricht Lauf-Liste ab / zaehlt als Fehlabfrage; keine echte API."""
    gleich = CompletedProcess([], 0, "HTTP/2.0 304 Not Modified\r\n\r\n", "")
    if phase == "vorpruefung":
        lauf = {"workflow_runs": [{"id": 42, "status": "queued", "conclusion": None}]}
        fertig = {"workflow_runs": [{"id": 42, "status": "completed", "conclusion": "skipped"}]}
        calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
            vortest=[_antwort({"check_runs": []})] + [_unveraendert()] * 3 +
                    [_antwort(_vortest("completed", "success"))],
            laeufe=[_antwort(lauf), gleich, gleich, _antwort(fertig, '"e2"')])
        assert wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                      schlafen=schlafen, uhr=lambda: sum(waits)) == ""
        runs = [a for a in calls if a[0] == "api" and "/runs?" in a[-1]]
        assert len(runs) == 4
        assert all(a[-2] == 'If-None-Match: W/"e1"' for a in runs[1:])
        assert ["run", "rerun", "42"] in calls
        assert waits == [15] * 4
        assert "Vortest-Lauf 2 voll / 2 unverändert" in capsys.readouterr().out
    else:
        calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
            vortest=[_antwort(_vortest("completed", "success")), _unveraendert()],
            mergify=[_antwort(_mergify()), gleich], ende=3)
        ergebnis = wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                                             schlafen=schlafen, uhr=lambda: sum(waits))
        assert ergebnis[0] == "merged"
        assert waits == [15, 15]
        log = capsys.readouterr().out
        assert "Mergify-Check-Run 1 voll / 1 unverändert" in log
        assert "Fehlabfrage" not in log


@pytest.mark.parametrize("fehler", [True, False])
def test_vorpruefung_taktzeile_und_schlusszeile_tragen_zaehler(
        wm, monkeypatch, tmp_path, capsys, fehler):
    """N9neu / E1 Punkt 5: laufender Stand fehlt/falsch; kein echter Logtransport."""
    antworten = ([CompletedProcess([], 1, "", "network error")] if fehler else
                 [_antwort(_vortest()), _antwort(_vortest("completed", "success"))])
    _, waits, schlafen = _welt(wm, monkeypatch, tmp_path, vortest=antworten)
    grund = wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                    schlafen=schlafen, uhr=lambda: sum(waits))
    assert bool(grund) == fehler
    assert waits == ([] if fehler else [15])
    zeilen = capsys.readouterr().out.splitlines()
    schluss_anfang = "[pr-landen] Vortest kopf: Abrufe seit Start:"
    zahlen = [z for z in zeilen if z.startswith(schluss_anfang)]
    assert len(zahlen) == 1
    assert f"Vortest-Check-Run {0 if fehler else 2} voll / 0 unverändert" in zahlen[0]
    takte = [z for z in zeilen if "; Takt " in z]
    assert len(takte) == (1 if fehler else 2)
    for stand, zeile in zip([0] if fehler else [1, 2], takte, strict=True):
        assert "; Abrufe seit Start:" in zeile
        assert f"Vortest-Check-Run {stand} voll / 0 unverändert" in zeile
        assert not zeile.startswith(schluss_anfang)


@pytest.mark.parametrize("phase,ende", [
    ("warteschlange", "normal"),
    ("warteschlange", "ausnahme"),
    ("vorpruefung", "normal"),
    ("vorpruefung", "ausnahme"),
    ("vorpruefung", "keine-pflicht"),
    ("vorpruefung", "aus"),
    ("vorpruefung", "unlesbar"),
    ("vorpruefung", "label-fehler"),
])
def test_schlusszeile_traegt_wartedauer(
        wm, monkeypatch, tmp_path, capsys, phase, ende):
    """N10 / E3: Dauer fehlt/falsch/fehlplatziert; keine echte Uhr oder Prozess-Kill.

    Naechster Test: test_schlusszeile_auch_bei_ausnahme_im_takt prueft nur Summen.
    Die Uhr startet bewusst nicht bei null; nur Schlafen erhoeht die Testzeit.
    """
    _, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=[_antwort(_vortest()), _unveraendert(),
                 _antwort(_vortest("completed", "success"))],
        mergify=[_antwort(_mergify()), _unveraendert()], ende=3)
    if ende == "keine-pflicht":
        (tmp_path / ".mergify.yml").write_text("queue_rules: []\n", encoding="utf-8")
    if ende == "label-fehler":
        monkeypatch.setattr(wm, "labels_setzen", lambda *a, **k: "label error")
    gh = wm._gh
    check_abrufe = 0
    ausnahme = RuntimeError("Abbruch im zweiten Takt")

    def antwort(args, cwd):
        nonlocal check_abrufe
        if args[:2] == ["variable", "get"] and ende in ("aus", "unlesbar"):
            return CompletedProcess(args, int(ende == "unlesbar"), "aus", "network error")
        if args[0] == "api" and "check_name=ks-vortest" in args[-1]:
            check_abrufe += 1
            if ende == "ausnahme" and check_abrufe == 2:
                raise ausnahme
        return gh(args, cwd)

    monkeypatch.setattr(wm, "_gh", antwort)

    def laufen():
        if phase == "warteschlange":
            return wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                schlafen=schlafen, uhr=lambda: 100 + sum(waits))
        return wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
            schlafen=schlafen, uhr=lambda: 100 + sum(waits))

    if ende == "ausnahme":
        with pytest.raises(RuntimeError) as exc:
            laufen()
        assert exc.value is ausnahme
    else:
        ergebnis = laufen()
        if phase == "warteschlange":
            assert ergebnis == ("merged", "PR #1 ist MERGED")
        else:
            assert bool(ergebnis) == (ende in ("unlesbar", "label-fehler"))
    zeilen = capsys.readouterr().out.splitlines()
    if ende not in ("normal", "ausnahme"):
        assert waits == []
        assert not any("Wartedauer" in z or "Abrufe seit Start:" in z for z in zeilen)
        return
    assert waits == ([15] if ende == "ausnahme" else [15, 15])
    kontext = "Warteschlange PR #1 (kopf)" if phase == "warteschlange" else "Vortest kopf"
    dauer = f"[pr-landen] {kontext}: Wartedauer {15 if ende == 'ausnahme' else 30} s"
    assert [z for z in zeilen if "Wartedauer" in z] == [dauer]
    assert zeilen[-2] == dauer
    schluss_anfang = f"[pr-landen] {kontext}: Abrufe seit Start:"
    assert zeilen[-1].startswith(schluss_anfang)
    assert sum(z.startswith(schluss_anfang) for z in zeilen) == 1


@pytest.mark.parametrize("rc,stderr,stdout,etag,gleich", [
    (1, "warning: notice\ngh: HTTP 304", "", True, True),
    (1, "warning: notice", "HTTP/2 304 Not Modified\r\n\r\n", True, True),
    (1, "warning: notice\nHTTP/2 304 Not Modified", "", True, True),
    (1, "warning: notice", "", True, False),
    (1, "mentions HTTP 304", "", True, False),
    (0, "warning: notice\ngh: HTTP 304", None, True, False),
    (2, "warning: notice\ngh: HTTP 304", "", True, False),
    (1, "warning: notice\ngh: HTTP 304", "", False, True),
    (1, "warning: notice", "HTTP/2 200 OK\n\nHTTP/2 304", True, False),
])
def test_bedingt_304_mit_warnzeile_vor_statuszeile(
        wm, monkeypatch, rc, stderr, stdout, etag, gleich):
    """N1: Warnung verdeckt 304 in Parser und Zaehler; kein echtes gh."""
    out = CompletedProcess([], rc, _antwort([2]).stdout if stdout is None else stdout, stderr)
    _gh_folge(wm, monkeypatch, out)
    abrufe = wm._Abrufe(wm._gh, "Test")
    merker = {URL: ('"e1"', [1])} if etag else {}
    daten, geaendert, grund = wm._gh_bedingt(URL, merker, abrufe)
    if gleich and etag:
        assert (daten, geaendert, grund) == ([1], False, "")
    elif gleich:
        assert (daten, geaendert, grund) == (None, False, "304 ohne bedingte Abfrage")
    elif rc == 0:
        assert (daten, geaendert, grund) == ([2], True, "")
    else:
        assert daten is None and not geaendert and grund
    assert abrufe.bedingt["Vortest-Check-Run"] == [int(rc == 0), int(gleich and etag)]


@pytest.mark.parametrize("phase", ["warteschlange", "vorpruefung"])
@pytest.mark.parametrize("fehler", [RuntimeError, KeyboardInterrupt, None])
def test_schlusszeile_auch_bei_ausnahme_im_takt(
        wm, monkeypatch, tmp_path, capsys, phase, fehler):
    """N2: Bilanz fehlt bei Ausnahme im zweiten Takt; kein harter Prozess-Kill."""
    calls, waits, normal_schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=[_antwort(_vortest()), _unveraendert(),
                 _antwort(_vortest("completed", "success"))],
        mergify=[_antwort(_mergify()), _unveraendert()], ende=3)
    ausnahme = fehler("Abbruch im zweiten Takt") if fehler else None

    def schlafen(s):
        normal_schlafen(s)
        if len(waits) == 2 and ausnahme is not None:
            raise ausnahme

    def laufen():
        if phase == "warteschlange":
            return wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                                               schlafen=schlafen, uhr=lambda: sum(waits))
        return wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                        schlafen=schlafen, uhr=lambda: sum(waits))

    if fehler:
        with pytest.raises(fehler) as exc:
            laufen()
        assert exc.value is ausnahme
    else:
        ergebnis = laufen()
        assert ergebnis == ("merged", "PR #1 ist MERGED") if phase == "warteschlange" else ergebnis == ""
    kontext = "Warteschlange PR #1 (kopf)" if phase == "warteschlange" else "Vortest kopf"
    schluss = [z for z in capsys.readouterr().out.splitlines()
               if z.startswith(f"[pr-landen] {kontext}: Abrufe seit Start:")]
    assert len(schluss) == 1
    voll = 2 if not fehler and phase == "vorpruefung" else 1
    assert f"Vortest-Check-Run {voll} voll / 1 unverändert" in schluss[0]
    assert f"Mergify-Check-Run {int(phase == 'warteschlange')} voll / {int(phase == 'warteschlange')} unverändert" in schluss[0]
    assert schluss[0].endswith(f"pr view {sum(c[:2] == ['pr', 'view'] for c in calls)}")


@pytest.mark.parametrize("lage", ["keine-pflicht", "aus", "unlesbar", "label-fehler", "success"])
def test_vorpruefung_ohne_schleife_keine_abrufzeile(
        wm, monkeypatch, tmp_path, capsys, lage):
    """N3: Null-Bilanz ohne Schleife; echter Logtransport nicht belegt."""
    calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=[_antwort(_vortest("completed", "success"))])
    if lage == "keine-pflicht":
        (tmp_path / ".mergify.yml").write_text("queue_rules: []\n", encoding="utf-8")
    if lage in ("aus", "unlesbar"):
        gh = wm._gh

        def schalter(args, cwd):
            if args[:2] == ["variable", "get"]:
                return CompletedProcess(args, int(lage == "unlesbar"), "aus", "network error")
            return gh(args, cwd)
        monkeypatch.setattr(wm, "_gh", schalter)
    if lage == "label-fehler":
        monkeypatch.setattr(wm, "labels_setzen", lambda *a, **k: "label error")
    grund = wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                    schlafen=schlafen, uhr=lambda: sum(waits))
    assert bool(grund) == (lage in ("unlesbar", "label-fehler"))
    zeilen = capsys.readouterr().out.splitlines()
    schluss = [z for z in zeilen if z.startswith("[pr-landen] Vortest kopf: Abrufe seit Start:")]
    assert len(schluss) == int(lage == "success")
    assert sum(c[0] == "api" for c in calls) == int(lage == "success")
    if lage != "success":
        assert not any("Abrufe seit Start:" in z for z in zeilen)


def test_wksbau6_welt_check_run_stub_wirft_unerwartet(monkeypatch, tmp_path):
    """N4: verirrter Abruf wird verschluckt; Bedarf zeigt erst Bestandslauf."""
    from _wksbau6_b4_welt import Welt

    welt = Welt(monkeypatch, tmp_path)
    with pytest.raises(AssertionError, match="unerwarteter gh-Aufruf"):
        welt.wm._gh_bedingt(URL, {}, cwd=str(welt.code))
    welt.check_runs_erwartet = True
    assert welt.wm._gh_bedingt(URL, {}, cwd=str(welt.papier)) == ({"check_runs": []}, True, "")
    assert welt.bedingt_calls == [(URL, str(welt.code)), (URL, str(welt.papier))]


def test_abrufzaehler_mergify_explizit_unbekannte_art_getrennt(wm, monkeypatch, capsys):
    """N6: fremde URL verfaelscht Mergify; keine Haeufigkeits-Prognose."""
    calls = _gh_folge(wm, monkeypatch, _antwort({}), _antwort({}), _unveraendert())
    abrufe = wm._Abrufe(wm._gh, "Test")
    basis = ("Abrufe seit Start: Vortest-Check-Run 0 voll / 0 unverändert · "
             "Mergify-Check-Run 0 voll / 0 unverändert · Vortest-Lauf 0 voll / 0 unverändert · "
             "Ereignis-Liste 0 · pr view 0")
    assert str(abrufe) == basis
    wm._gh_bedingt("repos/{owner}/{repo}/commits/kopf/check-runs?check_name=Mergify%20Merge%20Queue",
                   {}, abrufe)
    assert str(abrufe) == basis.replace("Mergify-Check-Run 0 voll", "Mergify-Check-Run 1 voll")
    fremd = "repos/{owner}/{repo}/pulls/1/files"
    merker = {}
    wm._gh_bedingt(fremd, merker, abrufe)
    wm._gh_bedingt(fremd, merker, abrufe)
    assert abrufe.bedingt["Mergify-Check-Run"] == [1, 0]
    assert str(abrufe).endswith(" · Unbekannte Art 1 voll / 1 unverändert")
    assert "-H" in calls[-1]
    abrufe.schluss(None)
    assert capsys.readouterr().out == f"[pr-landen] Test: {abrufe}\n"


def test_bedingt_304_nutzt_gemerkte_daten(wm, monkeypatch):
    """T1: fehlender Anfrage-ETag, Fehler oder Datenverlust bei 304."""
    calls = _gh_folge(wm, monkeypatch, _antwort({"stand": 1}), _unveraendert())
    merker = {}
    assert wm._gh_bedingt(URL, merker) == ({"stand": 1}, True, "")
    assert wm._gh_bedingt(URL, merker) == ({"stand": 1}, False, "")
    assert calls == [["api", "-i", URL],
                     ["api", "-i", "-H", 'If-None-Match: W/"e1"', URL]]


def test_bedingt_200_neuer_etag_neuer_zustand(wm, monkeypatch):
    """T2: alter ETag/Stand bleibt trotz geaenderter Antwort erhalten."""
    calls = _gh_folge(wm, monkeypatch, _antwort({"stand": 1}),
                      _antwort({"stand": 2}, '"e2"'), _unveraendert())
    merker = {}
    wm._gh_bedingt(URL, merker)
    assert wm._gh_bedingt(URL, merker) == ({"stand": 2}, True, "")
    assert wm._gh_bedingt(URL, merker) == ({"stand": 2}, False, "")
    assert calls[-1][-2] == 'If-None-Match: "e2"'


def test_bedingt_304_ohne_etag_laut(wm, monkeypatch):
    """T3: unangeforderte 304 darf keine leeren Daten als Erfolg liefern."""
    _gh_folge(wm, monkeypatch, _unveraendert())
    assert wm._gh_bedingt(URL, {}) == (None, False, "304 ohne bedingte Abfrage")


def test_bedingt_limit_wartet_mit_etag(wm, monkeypatch):
    """T4: bedingte Abfrage umgeht die Limit-Huelle aus #4767."""
    calls = _gh_folge(wm, monkeypatch, _antwort({"stand": 1}),
                      CompletedProcess([], 1, "", "API rate limit exceeded"),
                      _unveraendert())
    waits = []
    wartend = wm._gh_wartend(waits.append, lambda: 0.0)
    merker = {}
    wm._gh_bedingt(URL, merker, wartend)
    assert wm._gh_bedingt(URL, merker, wartend) == ({"stand": 1}, False, "")
    assert waits == [60]
    assert calls[1] == calls[2]
    assert calls[1][-2] == 'If-None-Match: W/"e1"'


@pytest.mark.parametrize("kopf", ["ETAG", "eTaG"])
def test_kopf_koerper_trennung_crlf(wm, monkeypatch, kopf):
    """T5: CRLF oder gemischte Kopfschreibung zerstoert JSON/ETag."""
    calls = _gh_folge(wm, monkeypatch, _antwort([1], kopfname=kopf), _unveraendert(),
                      CompletedProcess([], 0, '[1]', ""))
    merker = {}
    assert wm._gh_bedingt(URL, merker) == ([1], True, "")
    assert wm._gh_bedingt(URL, merker) == ([1], False, "")
    daten, geaendert, grund = wm._gh_bedingt("andere-url", merker)
    assert daten is None and not geaendert and grund
    assert calls[1][-2] == 'If-None-Match: W/"e1"'


def test_bedingt_gleiche_schlafzahl_wie_vorher(wm, monkeypatch, tmp_path):
    """T6: echter Warte-Ablauf erkennt Aenderung erst einen Takt spaeter.

    Alt-Vergleich: dieselben 10 Zustaende als volle Antworten, Aenderung in
    Takt 6; beide Wege muessen im sechsten Takt nach 5 Schlaefen enden.
    """
    ergebnisse = []
    for bedingt in (False, True):
        v = [_antwort(_vortest("completed", "success"))] * 10
        m = [_antwort(_mergify())] * 5 + [_antwort(_mergify(True), '"e2"')] * 5
        if bedingt:
            v[1:] = [_unveraendert()] * 9
            m[1:5] = [_unveraendert()] * 4
        calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path, vortest=v, mergify=m)
        ergebnis = wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                                             schlafen=schlafen, uhr=lambda waits=waits: sum(waits))
        assert ergebnis[0] == "raus"
        assert waits == [15] * 5
        assert len([a for a in calls if a[:2] == ["pr", "view"]]) == 6
        ergebnisse.append(ergebnis)
    assert ergebnisse[0] == ergebnisse[1]


def test_vorpruefung_bedingt(wm, monkeypatch, tmp_path, capsys):
    """T7: Vorpruefung fragt den laufenden Vortest weiter unbedingt ab."""
    calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path, vortest=[
        _antwort(_vortest()), _unveraendert(), _antwort(_vortest("completed", "success"))])
    assert wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                  schlafen=schlafen, uhr=lambda: sum(waits)) == ""
    assert waits == [15, 15]
    checks = [a for a in calls if a[0] == "api"]
    assert checks[1][-2] == 'If-None-Match: W/"e1"'
    assert "Vortest-Check-Run 2 voll / 1 unverändert" in capsys.readouterr().out


def test_vorpruefung_laufliste_bedingt(wm, monkeypatch, tmp_path, capsys):
    """T11b: Lauf-Liste unbedingt oder falsche id beim Neustart."""
    lauf = {"workflow_runs": [{"id": 42, "status": "queued", "conclusion": None}]}
    fertig = {"workflow_runs": [{"id": 42, "status": "completed", "conclusion": "skipped"}]}
    calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=[_antwort({"check_runs": []})] + [_unveraendert()] * 3 +
                [_antwort(_vortest("completed", "success"))],
        laeufe=[_antwort(lauf), _unveraendert(), _unveraendert(), _antwort(fertig, '"e2"')])
    assert wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                  schlafen=schlafen, uhr=lambda: sum(waits)) == ""
    runs = [a for a in calls if a[0] == "api" and "/runs?" in a[-1]]
    assert len(runs) == 4
    assert runs[0][-1] == ("repos/{owner}/{repo}/actions/workflows/ks-vortest.yml/runs"
                           "?head_sha=kopf&per_page=1&exclude_pull_requests=true")
    assert all(a[-2] == 'If-None-Match: W/"e1"' for a in runs[1:])
    assert ["run", "rerun", "42"] in calls
    assert not any(a[:2] == ["run", "list"] for a in calls)
    assert waits == [15] * 4
    assert "Vortest-Lauf 2 voll / 2 unverändert" in capsys.readouterr().out


@pytest.mark.parametrize("phase", ["a-check", "a-liste", "b", "c"])
def test_304_ohne_etag_je_phase_und_endpunkt(wm, monkeypatch, tmp_path, phase, capsys):
    """T3b a/b/c: falscher Fehlerweg, Grenzfehler oder fehlender Reset."""
    v = [_unveraendert()] * 4
    if phase == "a-liste":
        v = [_antwort({"check_runs": []})]
    calls, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=v if phase != "b" else [_antwort(_vortest("completed", "success"))] * 3,
        mergify=[_unveraendert()] * 3 if phase == "b" else [_antwort(_mergify())] * 4,
        laeufe=[_unveraendert()], ende=5, pr_fehler=phase == "c")
    if phase.startswith("a"):
        grund = wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                       schlafen=schlafen, uhr=lambda: sum(waits))
        assert "304 ohne bedingte Abfrage" in grund
        assert waits == []
        assert len([a for a in calls if a[0] == "api"]) == (2 if phase == "a-liste" else 1)
    else:
        ende, grund = wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                                               schlafen=schlafen,
                                               # C erreicht die bestehende Log-Schwelle;
                                               # keine echte Zeit und kein Produktwert geaendert.
                                               uhr=lambda: sum(waits) * (12 if phase == "c" else 1))
        assert ende == ("unbekannt" if phase == "b" else "merged")
        assert waits == [15] * (2 if phase == "b" else 4)
        if phase == "b":
            assert "304 ohne bedingte Abfrage" in grund
            assert len([a for a in calls if "check_name=Mergify" in a[-1]]) == 3
        else:
            text = capsys.readouterr().out
            assert "Vortest nicht lesbar: 304 ohne bedingte Abfrage" in text
            assert "(2/3 in Folge)" not in text


def test_abrufzaehler_je_art_und_schlusszeile(wm, monkeypatch, tmp_path, capsys):
    """T8: gedrosselte Logzeilen statt Abrufe gezaehlt, Ende ohne Bilanz."""
    _, waits, schlafen = _welt(wm, monkeypatch, tmp_path,
        vortest=[_antwort(_vortest("completed", "success")), _unveraendert(), _unveraendert()],
        mergify=[_antwort(_mergify()), _unveraendert(), _antwort(_mergify(True), '"e2"')],
        events=True)
    assert wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                                      schlafen=schlafen, uhr=lambda: sum(waits))[0] == "raus"
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[-1].endswith(
        "Abrufe seit Start: Vortest-Check-Run 1 voll / 2 unverändert · "
        "Mergify-Check-Run 2 voll / 1 unverändert · Vortest-Lauf 0 voll / 0 unverändert · "
        "Ereignis-Liste 2 · pr view 3")
    assert sum("Ereignis-Liste gelesen" in z for z in zeilen) == 0


@pytest.mark.parametrize("zustand", ["MERGED", "CLOSED", "CONFLICTING", "FEHLER"])
def test_abrufzaehler_fruehe_enden(wm, monkeypatch, tmp_path, capsys, zustand):
    """T8-Ergaenzung: frueher Return darf die Schluss-Zeile nicht umgehen."""
    calls = []

    def gh(args, cwd):
        calls.append(args)
        if zustand == "FEHLER":
            return CompletedProcess(args, 1, "", "network error")
        daten = {"state": zustand if zustand != "CONFLICTING" else "OPEN",
                 "headRefOid": KOPF, "mergeable": zustand}
        return CompletedProcess(args, 0, json.dumps(daten), "")
    monkeypatch.setattr(wm, "_gh", gh)
    waits = []
    wm._warteschlange_abwarten(str(tmp_path), "1", KOPF,
                               schlafen=waits.append, uhr=lambda: sum(waits))
    text = capsys.readouterr().out.splitlines()[-1]
    assert "Abrufe seit Start:" in text
    assert text.endswith(f"pr view {len(calls)}")


def test_bedingt_200_ohne_etag_naechster_unbedingt(wm, monkeypatch):
    """T9: fehlender ETag wird Fehler oder Header mit None."""
    calls = _gh_folge(wm, monkeypatch, _antwort([1], None), _antwort([2], None))
    merker = {}
    assert wm._gh_bedingt(URL, merker) == ([1], True, "")
    assert wm._gh_bedingt(URL, merker) == ([2], True, "")
    assert all(a == ["api", "-i", URL] for a in calls)


def test_bedingt_etag_faellt_weg(wm, monkeypatch):
    """T10: alter ETag ueberlebt eine volle Antwort ohne ETag."""
    calls = _gh_folge(wm, monkeypatch, _antwort([1]), _antwort([2], None), _unveraendert())
    merker = {}
    wm._gh_bedingt(URL, merker)
    assert wm._gh_bedingt(URL, merker) == ([2], True, "")
    assert wm._gh_bedingt(URL, merker) == (None, False, "304 ohne bedingte Abfrage")
    assert calls[2] == ["api", "-i", URL]


@pytest.mark.parametrize("rc,fehler", [(1, "network error"), (1, "mentions HTTP 304"),
                                       (124, "gh: HTTP 304"), (1, "gh: HTTP 3040")])
def test_bedingt_anderer_fehler_wie_heute(wm, monkeypatch, rc, fehler):
    """T11: zufaellige 304-Erwaehnung/falscher Exit wird als 304 behandelt."""
    _gh_folge(wm, monkeypatch, CompletedProcess([], rc, "", fehler),
               CompletedProcess([], rc, "", fehler))
    erwartet, grund = wm._gh_json(["api", URL], ".")
    assert erwartet is None
    assert wm._gh_bedingt(URL, {}) == (None, False, grund)
