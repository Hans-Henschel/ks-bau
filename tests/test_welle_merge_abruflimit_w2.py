"""SYS-FIXDIENST-01 Welle 2 E1+E2 — die Warteschlangen-Beobachtung wartet am
GitHub-Abruflimit (statt `tot` nach 3 Fehlschlaegen) und reiht bei unbekanntem
Stand nicht aus, meldet keine falsche „eingereiht"-Meldung.

Bauplan: docs/vorhaben/bau-system/4767-sys-fixdienst-01/
BAUPLAN_SYS-FIXDIENST-01_W2_warteschlange-limit.md (§E1, §E2).

Zeit ist injiziert (`schlafen`/`uhr`), es wird nie echt geschlafen. gh wird auf
der Modul-`_gh`-Ebene ersetzt (wie `_schlange_gh` in tests/test_schlank_w2b.py),
damit die echten `_gh_json`, `_mergify_lauf`, `_dequeued_zeiten`,
`_vortest_zustand` und `_pr_einreihen` laufen. Hilfen `_pr`/`_lauf` sind lokale
Kopien (Import aus test_schlank_w2b.py ist nicht geprueft, Bauplan §E1)."""
import json
import subprocess
from contextlib import nullcontext

import pytest

import ticket_sitzung as ts
from scripts import welle_merge as wm

KOPF = "kopf"
LIMIT_REST = "gh: API rate limit exceeded for user ID 1 (HTTP 403)"
LIMIT_GRAPHQL = "GraphQL: API rate limit already exceeded for user ID 1 (HTTP 403)"
ANDERER_FEHLER = "HTTP 502: Bad Gateway"
MERGIFY_URL = "check_name=Mergify%20Merge%20Queue"

_EINREIH_ZEIT = "2026-10-28T00:23:13Z"
_ABBRUCH_ZEIT = "2026-10-28T00:24:00Z"
_MERGIFY_ZEIT = "2026-10-28T00:24:05Z"


def _rc(args, rc=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(list(args), rc, stdout, stderr)


def _mit_http_kopf(args, out):
    if "-i" in args and out.returncode == 0:
        return _rc(args, 0, 'HTTP/2.0 200 OK\r\nEtag: "e1"\r\n\r\n' + out.stdout)
    return out


def _folge(*schritte):
    """Funktion ohne Argumente: gibt die Schritte der Reihe nach und wiederholt
    danach den letzten endlos (Letzter-gilt-Regel wie `_schlange_gh`)."""
    schritte = list(schritte)
    index = -1

    def naechster():
        nonlocal index
        index = min(index + 1, len(schritte) - 1)
        return schritte[index]
    return naechster


def _kommentar(body, zeit, autor="hans"):
    return {"author": {"login": autor}, "body": body, "createdAt": zeit}


_EINREIH = _kommentar(wm.MERGIFY_EINREIHEN, _EINREIH_ZEIT)
_ABBRUCH = _kommentar(f"{wm.MERGIFY_ABBRUCH}: {wm.MERGIFY_ABBRUCH_PUSH}",
                      _ABBRUCH_ZEIT, autor="mergify")


def _pr(**werte):
    d = {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": KOPF,
         "labels": [], "comments": [_EINREIH]}
    d.update(werte)
    return d


def _lauf(status="in_progress", schluss=None, titel="In merge queue", zeit=_EINREIH_ZEIT):
    return {"id": 1, "name": wm.MERGIFY_CHECK_RUN, "status": status, "conclusion": schluss,
            "output": {"title": titel, "summary": ""}, "started_at": zeit,
            "completed_at": zeit if status == "completed" else None}


def _vortest_lauf(zeit=_EINREIH_ZEIT):
    return {"id": 2, "name": wm.VORTEST_CHECK, "status": "completed",
            "conclusion": "success", "started_at": zeit}


def _schlange_gh(monkeypatch, aufrufe=None, *, pr_view=None, mergify=None,
                 vortest=None, events=None, kommentar=None):
    """gh-Attrappe auf Modul-`_gh`-Ebene: `pr view` aus `pr_view`, Check-Runs
    `Mergify Merge Queue` aus `mergify`, Check-Runs `ks-vortest` aus `vortest`,
    Ereignis-Liste aus `events`, `pr comment` aus `kommentar` (None = leere
    JSON-Antwort bzw. rc 0). Jede Quelle ist eine `_folge`-Fabrik."""
    merker = aufrufe if aufrufe is not None else []

    def gh(args, cwd):
        merker.append(list(args))
        if args[:2] == ["pr", "view"]:
            return (pr_view or _folge(_rc(args, 0, json.dumps(_pr()))))()
        if args[0] == "api" and MERGIFY_URL in args[-1]:
            out = (mergify or _folge(_rc(args, 0, json.dumps({"check_runs": []}))))()
            return _mit_http_kopf(args, out)
        if args[0] == "api" and f"check_name={wm.VORTEST_CHECK}" in args[-1]:
            out = (vortest or _folge(_rc(args, 0, json.dumps({"check_runs": []}))))()
            return _mit_http_kopf(args, out)
        if args[0] == "api" and "/events" in args[-1]:
            return (events or _folge(_rc(args, 0, json.dumps([[]]))))()
        if args[:2] == ["pr", "comment"]:
            return (kommentar or _folge(_rc(args, 0)))()
        raise AssertionError(f"unerwarteter gh-Aufruf {args}")

    monkeypatch.setattr(wm, "_gh", gh)
    return merker


def _schlafen_zaehler(grenze=20):
    schlaefe = []

    def schlafen(s):
        schlaefe.append(s)
        assert len(schlaefe) <= grenze, "Warteschlangen-Warten endet nicht"
    return schlaefe, schlafen


def _warteschlange(monkeypatch, repo, **kw):
    """Startet `_warteschlange_abwarten` mit takt=0 und Zaehl-Schlaf; liefert
    (Ergebnis, gh-Aufrufe, Schlaefe)."""
    aufrufe = []
    _schlange_gh(monkeypatch, aufrufe, **kw)
    schlaefe, schlafen = _schlafen_zaehler()
    ende = wm._warteschlange_abwarten(repo, "1", KOPF, takt=0.0,
                                      schlafen=schlafen, uhr=lambda: 0.0)
    return ende, aufrufe, schlaefe


def _landungs_welt(monkeypatch, tmp_path, aufrufe=None):
    """gh/git-Welt fuer `ts._pr_landen_mit_vortest` bis zur Warteschlange:
    `pr_landen` pusht (is-ancestor rc 1 am Kopf), liest den offenen PR #1; alle
    gh-Aufrufe (inkl. `_vortest_ausreihen`) landen in der Liste."""
    merker = aufrufe if aufrufe is not None else []

    def gh(args, cwd):
        merker.append(list(args))
        return _rc(args, 0, "{}")

    monkeypatch.setattr(wm, "_gh", gh)
    # SYS-FIXDIENST-01 (#4768): Schein-Hauptordner (tmp_path, kein Repository); nur die Eingangs-Pruefung
    # des Aufrufers ersetzen; Prüfung selbst in tests/test_welle_merge_kern_schalter.py
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *_: "")
    monkeypatch.setattr(wm, "_current_branch", lambda *a: "main")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *a, **k: nullcontext())
    monkeypatch.setattr(wm, "_oid", lambda *a: "origin")
    monkeypatch.setattr(
        wm, "_git",
        lambda args, **kw: _rc(args, 1 if "--is-ancestor" in args and KOPF in args else 0))
    monkeypatch.setattr(wm, "_gh_pr_lesen",
                        lambda *a: {"number": 1, "state": "OPEN", "isDraft": False})
    return merker


_KS_VORTEST_YML = ("queue_rules:\n  - name: default\n    queue_conditions:\n"
                   "      - check-success = ks-vortest\n")


# ---------------------------------------------------------------- E1

def test_warteschlange_checkrun_limit_dreimal_dann_weiter(monkeypatch, tmp_path):
    """E1.a: Limit beim Check-Run-Abruf beendet die Beobachtung nicht."""
    mergify = _folge(_rc([], 1, "", LIMIT_REST), _rc([], 1, "", LIMIT_REST),
                     _rc([], 1, "", LIMIT_REST),
                     _rc([], 0, json.dumps({"check_runs": [_lauf()]})))
    pr_view = _folge(_rc([], 0, json.dumps(_pr())),
                     _rc([], 0, json.dumps(_pr(state="MERGED"))))
    ende, aufrufe, schlaefe = _warteschlange(monkeypatch, str(tmp_path),
                                             pr_view=pr_view, mergify=mergify)
    assert ende[0] == "merged", ende
    assert schlaefe.count(wm.KS_LIMIT_TAKT_SECONDS) == 3, schlaefe
    assert [s for s in schlaefe if s != wm.KS_LIMIT_TAKT_SECONDS] == [0.0], schlaefe
    assert sum(1 for a in aufrufe if a[0] == "api" and MERGIFY_URL in a[-1]) == 4, aufrufe


def test_warteschlange_events_limit_wartet(monkeypatch, tmp_path):
    """E1.b: Limit beim Events-Abruf beendet die Beobachtung nicht."""
    neu = [{"event": "labeled", "label": {"name": "dequeued"},
            "created_at": _ABBRUCH_ZEIT}]
    events = _folge(_rc([], 1, "", LIMIT_REST), _rc([], 1, "", LIMIT_REST),
                    _rc([], 1, "", LIMIT_REST), _rc([], 0, json.dumps([neu])))
    pr_view = _folge(_rc([], 0, json.dumps(_pr(labels=[{"name": "dequeued"}]))))
    mergify = _folge(_rc([], 0, json.dumps({"check_runs": [_lauf()]})))
    ende, _, schlaefe = _warteschlange(monkeypatch, str(tmp_path),
                                       pr_view=pr_view, mergify=mergify, events=events)
    assert ende[0] == "raus" and f"Label {wm.MERGIFY_AUSTRITT_LABEL}" in ende[1], ende
    assert schlaefe == [wm.KS_LIMIT_TAKT_SECONDS] * 3, schlaefe


def test_warteschlange_prview_graphql_limit_wartet(monkeypatch, tmp_path):
    """E1.c: GraphQL-Limit bei `pr view` beendet die Beobachtung nicht."""
    pr_view = _folge(_rc([], 1, "", LIMIT_GRAPHQL), _rc([], 1, "", LIMIT_GRAPHQL),
                     _rc([], 1, "", LIMIT_GRAPHQL),
                     _rc([], 0, json.dumps(_pr(state="MERGED"))))
    ende, _, schlaefe = _warteschlange(monkeypatch, str(tmp_path), pr_view=pr_view)
    assert ende[0] == "merged", ende
    assert schlaefe == [wm.KS_LIMIT_TAKT_SECONDS] * 3, schlaefe


def test_warteschlange_vortest_zustand_limit_wartet(monkeypatch, tmp_path):
    """E1.d: Limit bei `_vortest_zustand` in der Beobachtung wartet."""
    (tmp_path / ".mergify.yml").write_text(_KS_VORTEST_YML, encoding="utf-8")
    vortest = _folge(_rc([], 1, "", LIMIT_REST),
                     _rc([], 0, json.dumps({"check_runs": [_vortest_lauf()]})))
    pr_view = _folge(_rc([], 0, json.dumps(_pr())),
                     _rc([], 0, json.dumps(_pr(state="MERGED"))))
    ende, aufrufe, schlaefe = _warteschlange(monkeypatch, str(tmp_path),
                                             pr_view=pr_view, vortest=vortest)
    assert ende[0] == "merged", ende
    assert schlaefe.count(wm.KS_LIMIT_TAKT_SECONDS) == 1, schlaefe
    assert [s for s in schlaefe if s != wm.KS_LIMIT_TAKT_SECONDS] == [0.0], schlaefe
    vortest_aufrufe = [a for a in aufrufe if a[0] == "api"
                       and f"check_name={wm.VORTEST_CHECK}" in a[-1]]
    assert len(vortest_aufrufe) == 2, aufrufe        # 1 Limit + 1 Erfolg


def test_warteschlange_anderer_fehler_zaehlt_weiter(monkeypatch, tmp_path):
    """E1.e: Nicht-Limit-Fehler zählen weiter gegen KS_GATE_FEHLABFRAGEN."""
    pr_view = _folge(_rc([], 1, "", ANDERER_FEHLER), _rc([], 1, "", ANDERER_FEHLER),
                     _rc([], 1, "", ANDERER_FEHLER))
    ende, _, schlaefe = _warteschlange(monkeypatch, str(tmp_path), pr_view=pr_view)
    assert ende[0] == "unbekannt", ende
    assert not [s for s in schlaefe if s], schlaefe   # nur Takt-Schlaefe (0), nie 60
    assert len(schlaefe) == 2, schlaefe


def test_warteschlange_neu_einreihen_limit_wartet(monkeypatch, tmp_path):
    """E1.f: Neu-Einreihen am Limit ergibt nicht tot."""
    pr_view = _folge(
        _rc([], 0, json.dumps(_pr(comments=[_EINREIH, _ABBRUCH]))),
        _rc([], 0, json.dumps(_pr(state="MERGED"))))
    mergify = _folge(_rc([], 0, json.dumps({"check_runs": [_lauf(zeit=_MERGIFY_ZEIT)]})))
    kommentar = _folge(_rc([], 1, "", LIMIT_GRAPHQL), _rc([], 1, "", LIMIT_GRAPHQL),
                       _rc([], 1, "", LIMIT_GRAPHQL), _rc([], 0))
    ende, aufrufe, schlaefe = _warteschlange(monkeypatch, str(tmp_path),
                                             pr_view=pr_view, mergify=mergify,
                                             kommentar=kommentar)
    assert ende[0] == "merged", ende
    assert schlaefe.count(wm.KS_LIMIT_TAKT_SECONDS) == 3, schlaefe
    kommentare = [a for a in aufrufe if a[:2] == ["pr", "comment"]]
    assert len(kommentare) == 4, aufrufe             # 3 Limit + 1 Erfolg
    assert [a[-1] for a in kommentare] == [wm.MERGIFY_EINREIHEN] * 4


def test_wrapper_reicht_gh_an_einreihen(monkeypatch, tmp_path):
    """E1.g: `einreihen_nach_vortest` reicht gh weiter."""
    _landungs_welt(monkeypatch, tmp_path)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_pr_nachzug_unter_g",
                        lambda *a, **k: wm.PrLandung("LANDED", "stub"))
    wartend_mark = object()

    def fake_abwarten(*a, **k):
        # Ruft `wm._pr_einreihen` in der Aufruf-Form des Neu-Einreihens in der
        # Beobachtung (`_warteschlange_abwarten`): 4 Positionsargumente, letztes
        # = wartender gh-Aufrufer. Der echte Beobachtungs-Weg mit wartendem
        # `pr comment` ist E1.f; hier geht es nur um die Durchreichung.
        wm._pr_einreihen(a[0], a[1], a[2], wartend_mark)
        return "merged", "PR #1 ist MERGED"

    monkeypatch.setattr(wm, "_warteschlange_abwarten", fake_abwarten)
    erfasst = []

    def einreihen_erfasst(repo_, nummer, kopf, gh=None):
        erfasst.append(gh)
        return ""

    monkeypatch.setattr(wm, "_pr_einreihen", einreihen_erfasst)
    res = ts._pr_landen_mit_vortest(wm, str(tmp_path), str(tmp_path), "ticket/x",
                                    KOPF, titel="Titel")
    assert res.status == "LANDED", res
    assert len(erfasst) == 2, erfasst                # erstes Einreihen + Neu-Einreihen
    assert erfasst[-1] is wartend_mark, erfasst


def test_vorpruefung_unveraendert_nach_herausziehen(monkeypatch, tmp_path):
    """E1.h: Welle-1-Verhalten der Vorpruefung unveraendert — nach dem
    Herausziehen von `_gh_wartend` wartet sie am Limit weiter im 60-s-Takt."""
    (tmp_path / ".mergify.yml").write_text(_KS_VORTEST_YML, encoding="utf-8")
    labels = []

    def labels_merken(repo, nummer, **kw):
        # wie tests/test_gl5_vortest_vorpruefung.py: geprueft werden die
        # Label-Argumente (add/entfernen), nicht der durchgereichte gh-Aufrufer.
        kw.pop("gh", None)
        labels.append(kw)
        return ""

    monkeypatch.setattr(wm, "labels_setzen", labels_merken)
    schalter = _folge(_rc([], 1, "", LIMIT_REST), _rc([], 0, "an"))
    vortest = _folge(_rc([], 0, json.dumps({"check_runs": [_vortest_lauf()]})))

    def gh(args, cwd):
        if args[:2] == ["variable", "get"]:
            return schalter()
        if args[0] == "api" and f"check_name={wm.VORTEST_CHECK}" in args[-1]:
            return _mit_http_kopf(args, vortest())
        raise AssertionError(f"unerwarteter gh-Aufruf {args}")

    monkeypatch.setattr(wm, "_gh", gh)
    schlaefe, schlafen = _schlafen_zaehler()
    grund = wm._vortest_vorpruefung(str(tmp_path), "1", KOPF,
                                    schlafen=schlafen, uhr=lambda: 0.0)
    assert grund == "", grund
    assert schlaefe == [wm.KS_LIMIT_TAKT_SECONDS], schlaefe
    assert labels == [{"entfernen": [wm.NOTWEG_LABEL]}], labels


# ---------------------------------------------------------------- E2

_UNBEKANNTER_GRUND = (
    "GitHub nicht erreichbar: 3 Abfragen in Folge gescheitert (zuletzt: "
    "gh pr view gescheitert: HTTP 502) — PR #1 war zuletzt eingereiht und ist "
    "nicht ausgereiht worden (Stand seitdem unbekannt); kann spaeter ohne "
    "Nachzug landen (dann Hauptordner nachziehen, NACHZUG_OFFEN-Fall)")


def test_reparatur_r2_beobachtung_unbekannt_wird_am_aufrufer_gemerkt(monkeypatch, tmp_path):
    """Reparatur nach Audit W2 Runde 2: `pr_landen` bleibt unveraendert
    (W-ABBAU-3, Beispiel 2 — der erste Bau, Commit a7b03d9e91, brach
    `tests/test_beispiele_w_abbau_3.py::test_b2_welle_merge_unveraendert`);
    `_pr_landen_mit_vortest` umhuellt statt dessen `wm._warteschlange_abwarten`
    und reicht `unbekannt` nicht roh an `pr_landen` durch: der Stand wird am
    Aufrufer gemerkt, `pr_landen` bekommt den Grund als `tot` (alter Pfad).
    Gefangener Fehler auf dem alten Stand (a7b03d9e91): `pr_landen` enthielt den
    `unbekannt`-Zweig (Definition veraendert, Abnahme-Bruch) und der Aufrufer
    kappte nicht — `pr_landen` sah `unbekannt` roh."""
    _landungs_welt(monkeypatch, tmp_path)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    gesehen = {}

    def fake_pr_landen(repo_, hauptordner_, zweig_, commit_, **kw):
        ende, grund = wm._warteschlange_abwarten(repo_, "1", commit_)
        gesehen["ende"] = ende
        return wm.PrLandung("BLOCKED", grund, "1", merge_gestartet=True, kopf=commit_)

    monkeypatch.setattr(wm, "pr_landen", fake_pr_landen)
    monkeypatch.setattr(wm, "_warteschlange_abwarten",
                        lambda *a, **k: ("unbekannt", _UNBEKANNTER_GRUND))
    res = ts._pr_landen_mit_vortest(wm, str(tmp_path), str(tmp_path), "ticket/x",
                                    KOPF, titel="Titel")
    assert gesehen["ende"] == "tot", gesehen
    assert res.status == "BLOCKED" and res.merge_gestartet is True, res
    assert res.stand_unbekannt is True, res


def test_unbekannter_stand_reiht_nicht_aus(monkeypatch, tmp_path, capsys):
    """E2.a: unbekannter Stand sendet kein dequeue."""
    (tmp_path / ".mergify.yml").write_text(_KS_VORTEST_YML, encoding="utf-8")
    aufrufe = _landungs_welt(monkeypatch, tmp_path)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_warteschlange_abwarten",
                        lambda *a, **k: ("unbekannt", _UNBEKANNTER_GRUND))
    res = ts._pr_landen_mit_vortest(wm, str(tmp_path), str(tmp_path), "ticket/x",
                                    KOPF, titel="Titel")
    assert res.status == "BLOCKED" and res.merge_gestartet is True, res
    assert res.stand_unbekannt is True, res
    assert not any(a[:2] == ["pr", "comment"] and a[-1] == wm.MERGIFY_AUSREIHEN
                   for a in aufrufe), aufrufe
    assert "nicht ausgereiht" in res.message and "Stand unbekannt" in res.message, res
    assert "main unberuehrt" not in res.message, res
    assert "bleibt in der Schlange, Stand unbekannt" in capsys.readouterr().err


def test_warteschlange_drei_fehler_gibt_unbekannt(monkeypatch, tmp_path):
    """E2.b: drei andere Fehler ergeben unbekannt statt tot."""
    pr_view = _folge(_rc([], 1, "", ANDERER_FEHLER), _rc([], 1, "", ANDERER_FEHLER),
                     _rc([], 1, "", ANDERER_FEHLER))
    ende, _, _ = _warteschlange(monkeypatch, str(tmp_path), pr_view=pr_view)
    assert ende[0] == "unbekannt", ende
    assert ende[1].startswith("GitHub nicht erreichbar: 3 Abfragen"), ende
    assert "kann spaeter ohne Nachzug landen" in ende[1], ende
    assert "ist eingereiht" not in ende[1], ende
    assert "nicht ausgereiht" in ende[1], ende


def test_roter_vortest_reiht_weiter_aus(monkeypatch, tmp_path):
    """E2.c: roter Vortest reiht weiter aus."""
    (tmp_path / ".mergify.yml").write_text(_KS_VORTEST_YML, encoding="utf-8")
    aufrufe = _landungs_welt(monkeypatch, tmp_path)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_gh_json", lambda *a: (_pr(), ""))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("failure", ""))
    res = ts._pr_landen_mit_vortest(wm, str(tmp_path), str(tmp_path), "ticket/x",
                                    KOPF, titel="Titel")
    assert res.status == "BLOCKED" and res.merge_gestartet is True, res
    assert res.stand_unbekannt is False, res
    assert "ks-vortest rot nach dem Einreihen am Kopf kopf" in res.message, res
    assert any(a[:2] == ["pr", "comment"] and a[-1] == wm.MERGIFY_AUSREIHEN
               for a in aufrufe), aufrufe


@pytest.mark.parametrize("ende,grund", [
    ("raus", "Mergify hat den PR aus der Warteschlange genommen (Label dequeued)"),
    ("tot", "Stand ueberschrieben: origin/ticket/x steht auf bbb123abc, "
            "eingereihter Stand aaa123abc"),
])
def test_raus_und_tot_reihen_wie_bisher(monkeypatch, tmp_path, ende, grund):
    """E2.d: raus und tot reihen wie bisher aus."""
    (tmp_path / ".mergify.yml").write_text(_KS_VORTEST_YML, encoding="utf-8")
    aufrufe = _landungs_welt(monkeypatch, tmp_path)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_warteschlange_abwarten", lambda *a, **k: (ende, grund))
    res = ts._pr_landen_mit_vortest(wm, str(tmp_path), str(tmp_path), "ticket/x",
                                    KOPF, titel="Titel")
    assert res.status == "BLOCKED" and res.merge_gestartet is True, res
    assert res.stand_unbekannt is False, res
    assert any(a[:2] == ["pr", "comment"] and a[-1] == wm.MERGIFY_AUSREIHEN
               for a in aufrufe), aufrufe
