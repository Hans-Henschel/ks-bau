"""SYS-SCHLANK-01 W2 Teil B — Warten auf die Mergify-Warteschlange vor dem Merge
(E2.5) und die W6-Folgen (Einreihen, Austritt, Zweig-Schloss) im PR-Weg.
Die Sammel-Landung je Vorhaben (E2.3), die Umleitung der main-Schreiber
(push-github, delete-branch) und die Trockenlauf-Texte von `merge`/`vorhaben-landen`
sind mit W-ABBAU-4C entfallen (lokaler Schreibweg und Vorhabens-Weg entfernt).

Aufbau wie Teil A (tests/test_schlank_w2_landung.py, Fixture `welt` von dort):
bare `origin`, Hauptordner-Klon, Sets als Worktrees, Fake-gh ueber KS_GH_BIN.
Kein Netz, kein echtes GitHub. Der Fake beweist NICHT: echte Laufzeiten und
Texte von GitHub Actions/`gh pr checks`, Branch-Schutz (E2.6), GitHubs
Merge-Algorithmus, `merge=union` (Beispiel 29; seit #2304 zurueckgebaut).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

import welle_merge  # noqa: E402
from test_schlank_w2_landung import welt_aufbauen, _git, _rc, _status_sb  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Sammel-Landung je Vorhaben in einer echten Git-Welt (welt_aufbauen: bare origin, Worktrees, Fake-gh); Git bleibt echt, ersetzt sind nur Systemgrenzen (testbau.md V4)",
    zustaendig="SYS-SCHLANK-01",
)


@pytest.fixture()
def welt(tmp_path, monkeypatch, request):
    return welt_aufbauen(tmp_path, monkeypatch, request)


def _gh_state_setzen(w, **werte):
    st = w.gh_state()
    st.update(werte)
    w.state.write_text(json.dumps(st), encoding="utf-8")


def _einreih_aufrufe(w):
    """W6 E5b: Landungs-Auftraege des Werkzeugs = Einreih-Kommentare
    (`gh pr comment <nr> --body "@mergifyio queue"`). Ein `gh pr merge` des
    Werkzeugs darf es nie mehr geben (kein stiller Rueckfall)."""
    aufrufe = w.gh_state()["calls"]
    assert not [c for c in aufrufe if c[:2] == ["pr", "merge"]], "gh pr merge aufgerufen"
    return [c for c in aufrufe if c[:2] == ["pr", "comment"] and "@mergifyio queue" in c]


# --- Warten ohne Frist (E2.5/E3b.4a, seit W6 B3 nur auf Mergify) ----------------
# Am PR wird auf keine Pruefung gewartet (W6 B3, sofort einreihen); der alte
# Warte-Code ist mit W6-W5 entfernt. `pr_landen` selbst pruefen die
# `test_w6_*`-Tests am Dateiende, das Warten auf Mergify die
# `_warteschlange_abwarten`-Tests im Abschnitt W6 E5b/E6.

def _landen(welt, wt, wid="W-A"):
    return welle_merge.pr_landen(str(wt), str(welt.haupt), f"ticket/9001-x/{wid}",
                                 _git(wt, "rev-parse", "HEAD"), titel=wid)


def _api_aufrufe(w, teil):
    return [c for c in w.gh_state()["calls"] if c[:1] == ["api"] and teil in c[-1]]


def test_keine_frist_konstante_im_code():
    # Abnahme 1: keine Frist mehr in scripts/ (Quelle, nicht Byte-Cache).
    treffer = [p for p in SCRIPTS.rglob("*.py")
               if "KS_GATE_FRIST_SECONDS" in p.read_text(encoding="utf-8", errors="replace")]
    assert treffer == []
    assert not hasattr(welle_merge, "KS_GATE_FRIST_SECONDS")


# --- Workflow-Vertrag (E2.5, seit E3.4 2026-10-20 aktualisiert) ----------------


# --- W6 E5b/E6: Einreihen in die Mergify-Warteschlange statt `gh pr merge` ---
# Der Fake (tests/test_schlank_w2_landung.py, `mergify_einreihen`) antwortet
# sofort auf `@mergifyio queue`; die Zeichen-Formen (Check-Run-Titel, Label,
# Bot-Autor, Ereignis-Daten) stammen aus E5.0 (_runtime/
# W-SCHLANK-W6-E5-0_sub_bericht.md). Er beweist NICHT: Mergifys echte
# Reihenfolge und Laufzeiten, die Pruefung am kombinierten Stand im
# Entwurfs-PR, das Autor-Format von `gh pr view --json comments` fuer Bots.

def _warte_ohne_schlaf(monkeypatch, *, nach=None, grenze=20):
    """Takt 0 fuer das Warten auf Mergify (H2): `nach(n)` nach dem n-ten Schlaf."""
    zaehler = []
    echt = welle_merge._warteschlange_abwarten

    def schlafen(_s):
        zaehler.append(_s)
        assert len(zaehler) <= grenze, "Warteschlangen-Warten endet nicht"
        if nach is not None:
            nach(len(zaehler))

    def warten(repo, nummer, kopf, **kw):
        return echt(repo, nummer, kopf, takt=0.0, schlafen=schlafen, uhr=lambda: 0.0, **kw)

    monkeypatch.setattr(welle_merge, "_warteschlange_abwarten", warten)
    return zaehler


def test_e5_beispiel_1_saubere_landung_reiht_ein_statt_merge(welt, monkeypatch):
    # Beispiel 1: Einreihen statt `gh pr merge`, Warten auf Mergifys Merge,
    # Nachzug unter G, LANDED mit is-ancestor gegen origin/main.
    welt.marke("pr")
    schlaefe = _warte_ohne_schlaf(monkeypatch, grenze=0)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    spitze = _git(wt, "rev-parse", "HEAD")
    r = _landen(welt, wt)
    assert r.status == "LANDED" and "is-ancestor" in r.message, r.message
    assert r.merge_gestartet and schlaefe == []
    st = welt.gh_state()
    assert len(_einreih_aufrufe(welt)) == 1                 # kein `gh pr merge` (Helfer prueft)
    assert _einreih_aufrufe(welt)[0][:3] == ["pr", "comment", "1"]
    assert [q["kopf"] for q in st["queued"]] == [spitze] and st["merges"] == [1]
    assert _rc(welt.haupt, "merge-base", "--is-ancestor", spitze, "origin/main") == 0
    assert _status_sb(welt.haupt) == "## main...origin/main"


def test_e6_beispiel_2_konflikt_in_der_warteschlange_blockt_rebase_noetig(welt, monkeypatch):
    # Beispiel 2: main bewegt sich nach dem Push (anderer PR landet zuerst) ->
    # Mergify nimmt den PR wegen Konflikt heraus -> BLOCKED „rebase noetig …
    # main unberuehrt"; der Ticket-Weg liest daraus den Grund `konflikt`
    # (scripts/ticket_sitzung.py `_grund_aus_meldung`, Labels unbedingt).
    welt.marke("pr")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    a = welt.set_ordner("W-A", {"akte.txt": "A\nzwei\ndrei\nvier\nfuenf\n"})
    b = welt.set_ordner("W-B", {"akte.txt": "B\nzwei\ndrei\nvier\nfuenf\n"})
    echt = welle_merge._gh

    def gh(args, cwd):
        if args[:2] == ["pr", "comment"] and not welt.gh_state().get("b_gelandet"):
            # Vor Mergifys Antwort landet W-B auf main (Konflikt zu W-A).
            _git(b, "push", "origin", "HEAD:refs/heads/main")
            _gh_state_setzen(welt, b_gelandet=True)
        return echt(args, cwd)

    monkeypatch.setattr(welle_merge, "_gh", gh)
    spitze = _git(a, "rev-parse", "HEAD")
    r = _landen(welt, a)
    assert r.status == "BLOCKED", r.message
    assert r.message.startswith("rebase noetig: Mergify meldet Konflikt")
    assert r.message.endswith("main unberuehrt") and r.merge_gestartet
    assert _git(welt.bare, "rev-parse", "main") == _git(b, "rev-parse", "HEAD")
    assert _rc(welt.bare, "merge-base", "--is-ancestor", spitze, "refs/heads/main") != 0
    st = welt.gh_state()
    assert st["merges"] == [] and st["prs"][0]["state"] == "OPEN"
    import ticket_sitzung
    assert ticket_sitzung._grund_aus_meldung(r.message) == "konflikt"


def test_e6_beispiel_3_roter_check_vorne_blockt_hinterer_landet(welt, monkeypatch):
    # Beispiel 3 (so weit der Fake reicht, nacheinander statt gleichzeitig):
    # der vordere PR faellt in der Warteschlange mit rotem ks-tests heraus und
    # meldet BLOCKED mit dem Pruefungsnamen; der hintere landet ohne ihn.
    welt.marke("pr")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    a = welt.set_ordner("W-A", {"akte.txt": "EINS-A\nzwei\ndrei\nvier\nfuenf\n"})
    b = welt.set_ordner("W-B", {"neu_b.txt": "b\n"})
    _gh_state_setzen(welt, mergify_je_zweig={"ticket/9001-x/W-A": "ROT"})
    main_vorher = _git(welt.bare, "rev-parse", "main")
    ra = _landen(welt, a)
    assert ra.status == "BLOCKED", ra.message
    assert "ks-tests rot in der Warteschlange (Dequeued — checks failed)" in ra.message
    assert ra.message.endswith("main unberuehrt")
    assert _git(welt.bare, "rev-parse", "main") == main_vorher
    rb = _landen(welt, b, "W-B")
    assert rb.status == "LANDED", rb.message
    origin_main = _git(welt.haupt, "rev-parse", "origin/main")
    assert _rc(welt.haupt, "merge-base", "--is-ancestor", _git(b, "rev-parse", "HEAD"),
               origin_main) == 0
    assert _rc(welt.haupt, "merge-base", "--is-ancestor", _git(a, "rev-parse", "HEAD"),
               origin_main) != 0
    assert welt.gh_state()["merges"] == [2]


def test_e5b_beispiel_9_mergify_schweigt_set_fuehrt_ohne_warteschlange_zusammen(
        welt, monkeypatch, capsys):
    # Beispiel 9: Mergify antwortet nicht; die Lebenszeichen-Zeile nennt Dauer
    # und Rueckweg. W6 B3: der Rueckweg ist Mergify-Status pruefen / neu
    # einreihen; an der Schlange vorbei nur, wenn Hans „Restrict updates"
    # lockert. Fuehrt trotzdem jemand ausserhalb des Werkzeugs zusammen, sieht
    # das wartende Werkzeug MERGED, zieht nach und meldet LANDED.
    welt.marke("pr")
    _gh_state_setzen(welt, mergify="STILL")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    spitze = _git(wt, "rev-parse", "HEAD")

    def nach(n):
        if n == 2:      # jemand ausserhalb des Werkzeugs fuehrt zusammen
            assert welle_merge._gh(["pr", "merge", "1", "--merge"], str(wt)).returncode == 0

    schlaefe = _warte_ohne_schlaf(monkeypatch, nach=nach)
    r = _landen(welt, wt)
    assert r.status == "LANDED" and "is-ancestor" in r.message, r.message
    assert len(schlaefe) == 2
    aus = capsys.readouterr().out
    assert "Mergify ohne Rueckmeldung seit" in aus
    # W6 B3: neuer Rueckweg-Text, der alte („ohne Warteschlange durch das Set …
    # Halt 5") steht nicht mehr da.
    assert "Mergify-Status pruefen" in aus and "neu einreihen" in aus
    assert "Restrict updates" in aus and "Hans" in aus
    assert "Zusammenfuehren ohne Warteschlange durch das Set" not in aus
    assert "Halt 5" not in aus
    assert _rc(welt.haupt, "merge-base", "--is-ancestor", spitze, "origin/main") == 0
    assert _status_sb(welt.haupt) == "## main...origin/main"
    # Genau ein `pr merge` im Protokoll — der des Sets (im Test), keiner des Werkzeugs.
    assert len([c for c in welt.gh_state()["calls"] if c[:2] == ["pr", "merge"]]) == 1


def test_e5b_mergify_lehnt_einreihen_ab_blockt(welt, monkeypatch):
    # Uebergangs-Frage (a): Bot-Kommentar „Cannot use the command" -> BLOCKED laut.
    welt.marke("pr")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    _gh_state_setzen(welt, mergify="ABLEHNEN")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    main_vorher = _git(welt.bare, "rev-parse", "main")
    r = _landen(welt, wt)
    assert r.status == "BLOCKED", r.message
    assert "Mergify lehnt Einreihen ab: Cannot use the command" in r.message
    assert _git(welt.bare, "rev-parse", "main") == main_vorher


def test_e5b_einreih_kommentar_scheitert_blockt_laut(welt, monkeypatch):
    welt.marke("pr")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    _gh_state_setzen(welt, kommentar_fehler=True)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    r = _landen(welt, wt)
    assert r.status == "BLOCKED" and r.message.startswith("Einreihen gescheitert"), r.message
    assert r.merge_gestartet and "main unberuehrt" in r.message
    assert welt.gh_state()["merges"] == []


# --- Einheit `_warteschlange_abwarten` (gh als Attrappe, Formen aus E5.0) ----

_EINREIH = {"author": {"login": "hans"}, "body": "@mergifyio queue",
            "createdAt": "2026-10-28T00:23:05Z"}


def _pr(**werte):
    d = {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": "neu", "labels": [],
         "comments": [_EINREIH]}
    d.update(werte)
    return d


def _lauf(status="in_progress", schluss=None, titel="In merge queue", zusammen="",
          zeit="2026-10-28T00:23:13Z"):
    return {"id": 1, "name": "Mergify Merge Queue", "status": status, "conclusion": schluss,
            "output": {"title": titel, "summary": zusammen}, "started_at": zeit,
            "completed_at": zeit if status == "completed" else None}


def _schlange_gh(monkeypatch, takte, laeufe=None, ereignisse=None, kommentar_rc=0):
    """Je Takt eine `pr view`-Antwort aus `takte` (letzte wiederholt; "FEHLER" =
    gescheiterte Abfrage); Check-Run(s) `laeufe` (Liste oder je Takt eine Liste
    ueber eine Funktion n -> Liste), Ereignis-Liste `ereignisse`; `pr comment`
    (EINREIH-FIX-2 Neu-Einreihen) antwortet mit `kommentar_rc`."""
    aufrufe = []

    def gh(args, cwd):
        aufrufe.append(args)
        n = len([a for a in aufrufe if a[:2] == ["pr", "view"]]) - 1
        if args[:2] == ["pr", "view"]:
            t = takte[min(n, len(takte) - 1)]
            if t == "FEHLER":
                return subprocess.CompletedProcess(args, 1, "", "HTTP 502: Bad Gateway")
            return subprocess.CompletedProcess(args, 0, json.dumps(t), "")
        if args[:1] == ["api"] and "/check-runs" in args[-1]:
            liste = (laeufe(n) if callable(laeufe) else laeufe) or []
            return subprocess.CompletedProcess(args, 0,
                ('HTTP/2.0 200 OK\r\nEtag: "e1"\r\n\r\n' if "-i" in args else "")
                + json.dumps({"total_count": len(liste), "check_runs": liste}), "")
        if args[:2] == ["pr", "comment"]:
            return subprocess.CompletedProcess(args, kommentar_rc, "",
                                               "HTTP 403: Forbidden" if kommentar_rc else "")
        if args[:1] == ["api"] and "/events" in args[-1]:
            return subprocess.CompletedProcess(args, 0, json.dumps([ereignisse or []]), "")
        raise AssertionError(f"unerwarteter gh-Aufruf {args}")

    monkeypatch.setattr(welle_merge, "_gh", gh)
    return aufrufe


def _schlange(monkeypatch, takte, *, grenze=10, **kw):
    aufrufe = _schlange_gh(monkeypatch, takte, **kw)
    schlaefe = []

    def schlafen(s):
        schlaefe.append(s)
        assert len(schlaefe) <= grenze, "Warteschlangen-Warten endet nicht"

    ende = welle_merge._warteschlange_abwarten("repo", "7", "neu", takt=0,
                                               schlafen=schlafen, uhr=lambda: 0.0)
    return ende, aufrufe, schlaefe


def test_e5b_merged_geht_jedem_austritts_zeichen_vor(monkeypatch):
    dequeued = [{"name": "dequeued"}]
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(state="MERGED", mergeable="CONFLICTING", labels=dequeued)],
        laeufe=[_lauf("completed", "neutral", "Dequeued — checks failed")])
    assert ende == "merged", grund
    assert [a[:2] for a in aufrufe] == [["pr", "view"]]       # nichts weiter gelesen


def test_e6_altes_label_dequeued_gilt_nicht_als_austritt(monkeypatch):
    # E5.0 (v): Label `dequeued` aelter als der eigene Einreih-Kommentar ist veraltet.
    alt = [{"event": "labeled", "label": {"name": "dequeued"},
            "created_at": "2026-10-25T17:25:13Z"}]
    (ende, grund), aufrufe, schlaefe = _schlange(
        monkeypatch, [_pr(labels=[{"name": "dequeued"}]), _pr(state="MERGED")],
        laeufe=[_lauf()], ereignisse=alt)
    assert ende == "merged", grund
    assert len(schlaefe) == 1
    assert [a for a in aufrufe if a[:1] == ["api"] and "/events" in a[-1]]


def test_e6_neues_label_dequeued_ist_austritt(monkeypatch):
    neu = [{"event": "labeled", "label": {"name": "dequeued"},
            "created_at": "2026-10-28T00:24:00Z"}]
    (ende, grund), _, _ = _schlange(
        monkeypatch, [_pr(labels=[{"name": "dequeued"}])], laeufe=[_lauf()], ereignisse=neu)
    assert ende == "raus" and "Label dequeued 2026-10-28T00:24:00Z" in grund


def test_e6_alter_dequeued_check_run_gilt_nicht_neutral_bereit_auch_nicht(monkeypatch):
    # Ein „Dequeued"-Lauf vor dem Einreih-Kommentar und ein neutrales „Merge queue
    # is ready" sind kein Austritt.
    for lauf in (_lauf("completed", "neutral", "Dequeued — checks failed",
                       zeit="2026-10-28T00:20:14Z"),
                 _lauf("completed", "neutral", "Merge queue is ready",
                       zeit="2026-10-28T00:18:58Z")):
        (ende, grund), _, schlaefe = _schlange(
            monkeypatch, [_pr(), _pr(state="MERGED")], laeufe=[lauf])
        assert ende == "merged" and len(schlaefe) == 1, grund


def test_e5b_github_nicht_erreichbar_in_der_warteschlange(monkeypatch):
    (ende, grund), _, schlaefe = _schlange(monkeypatch, ["FEHLER"])
    # SYS-FIXDIENST-01 W2 (E2.e, Abweichung vom alten `tot`): der Zustandsname
    # aendert sich zu `unbekannt` — der PR bleibt in der Schlange, kein
    # Ausreihen; Pruefschaerfe gleich (Praefix, Rueckweg-Hinweis, 2 Takt-Schlaefe).
    assert ende == "unbekannt" and grund.startswith("GitHub nicht erreichbar: 3 Abfragen")
    assert "kann spaeter ohne Nachzug landen" in grund and len(schlaefe) == 2
    assert "ist eingereiht" not in grund


def _einreihen_mit_kommentar(monkeypatch, laeufe):
    """`_pr_einreihen` gegen gestellte Check-Runs; liefert die `pr comment`-Aufrufe."""
    _schlange_gh(monkeypatch, [_pr()], laeufe=laeufe)
    lesend = welle_merge._gh
    kommentare = []

    def gh(args, cwd):
        if args[:2] == ["pr", "comment"]:
            kommentare.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        return lesend(args, cwd)

    monkeypatch.setattr(welle_merge, "_gh", gh)
    assert welle_merge._pr_einreihen("repo", "7", "neu") == ""
    return kommentare


def test_e5b_schon_eingereiht_kein_zweiter_kommentar(monkeypatch, capsys):
    """Name aus Testlisten-Gruenden bleibt (Abmeldung wuerde gesperrte Testgate-Dateien
    beruehren); Erwartung seit EINREIH-FIX-1 NEU: auch bei offenem Check-Run wird
    kommentiert."""
    # alt: „schon eingereiht -> kein zweiter Kommentar"; neu (EINREIH-FIX-1):
    # Befehl wird IMMER gepostet (Mergify ignoriert einen zweiten).
    kommentare = _einreihen_mit_kommentar(monkeypatch, [_lauf()])
    assert [k[-1] for k in kommentare] == [welle_merge.MERGIFY_EINREIHEN]
    assert "schon eingereiht" not in capsys.readouterr().out


def test_e5b_check_run_under_evaluation_ohne_einreihung_wird_trotzdem_kommentiert(
        monkeypatch):
    # PR #537: Mergify legt beim Oeffnen selbst einen offenen Check-Run an
    # („Your merge queue conditions are under evaluation"), der PR ist nicht
    # eingereiht -> der Befehl MUSS trotzdem gepostet werden.
    lauf = _lauf("in_progress", None, "Your merge queue conditions are under evaluation")
    kommentare = _einreihen_mit_kommentar(monkeypatch, [lauf])
    assert [k[-1] for k in kommentare] == [welle_merge.MERGIFY_EINREIHEN]


def test_e6_alter_offener_lauf_nach_austritt_wird_neu_eingereiht(welt, monkeypatch):
    # Audit R1 (gpt): ein Lauf einer frueheren Einreihung bleibt nach dem
    # Konflikt-Austritt `in_progress` stehen (I9/I10). Ist der Konflikt weg
    # (main geaendert), muss die Wieder-Landung auf DEMSELBEN Kopf neu
    # einreihen und landen, statt auf den alten Lauf zu warten.
    welt.marke("pr")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    spitze = _git(wt, "rev-parse", "HEAD")
    _gh_state_setzen(welt, mergify="KONFLIKT")
    r1 = _landen(welt, wt)
    assert r1.status == "BLOCKED" and r1.message.startswith("rebase noetig"), r1.message
    st = welt.gh_state()
    laeufe = st["prs"][0]["mergify_laeufe"]
    assert laeufe[-1]["status"] == "in_progress"            # alter Lauf steht noch
    st["prs"][0]["konflikt"] = False                         # Konflikt verschwunden
    st["mergify"] = "MERGE"
    welt.state.write_text(json.dumps(st), encoding="utf-8")
    r2 = _landen(welt, wt)
    assert r2.status == "LANDED", r2.message
    assert len(_einreih_aufrufe(welt)) == 2                  # neu eingereiht
    assert [q["kopf"] for q in welt.gh_state()["queued"]] == [spitze, spitze]
    assert _rc(welt.haupt, "merge-base", "--is-ancestor", spitze, "origin/main") == 0


def test_e6_alter_offener_lauf_ist_kein_bezug_und_keine_rueckmeldung(monkeypatch, capsys):
    # Einheit: offener Lauf aelter als der Einreih-Kommentar, danach ein
    # dequeued-Ereignis -> nicht frisch; die Zeile meldet „ohne Rueckmeldung".
    alt = _lauf(zeit="2026-10-25T17:24:39Z", titel="Waiting for queue conditions")
    ev = [{"event": "labeled", "label": {"name": "dequeued"},
           "created_at": "2026-10-25T17:25:13Z"}]
    (ende, grund), _, schlaefe = _schlange(
        monkeypatch, [_pr(), _pr(state="MERGED")], laeufe=[alt], ereignisse=ev)
    assert ende == "merged" and len(schlaefe) == 1, grund
    assert "Mergify ohne Rueckmeldung" in capsys.readouterr().out
    # `_pr_einreihen`: derselbe veraltete Lauf -> neuer Einreih-Kommentar.
    aufrufe = _schlange_gh(monkeypatch, [_pr()], laeufe=[alt], ereignisse=ev)
    lesend = welle_merge._gh

    def gh(args, cwd):
        if args[:2] == ["pr", "comment"]:
            aufrufe.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        return lesend(args, cwd)

    monkeypatch.setattr(welle_merge, "_gh", gh)
    assert welle_merge._pr_einreihen("repo", "7", "neu") == ""
    assert [a[:2] for a in aufrufe if a[:2] == ["pr", "comment"]] == [["pr", "comment"]]


# --- W-SCHLANK-W6-EINREIH-FIX-2 E2: Mergify verwirft die Einreihung ----------
# Formen aus den Belegfaellen #568/#596/#589 (Plan PLAN_SYS-SCHLANK-01_W6-
# EINREIH-FIX-2 §1.2): Bot `mergify[bot]`, „🛑 The queue request has been
# cancelled: new commits were pushed", danach Check-Run „Merge queue is ready"
# (completed/neutral) am neuen Kopf 1–3 s spaeter.

def _bot(text, zeit):
    return {"author": {"login": "mergify[bot]"}, "body": text, "createdAt": zeit}


_ABBRUCH = _bot("🛑 The queue request has been cancelled: new commits were pushed",
                "2026-10-28T00:23:20Z")
_NEU_EINREIH = {"author": {"login": "hans"}, "body": "@mergifyio queue",
                "createdAt": "2026-10-28T00:23:40Z"}
_BEREIT = _lauf("completed", "neutral", "Merge queue is ready", zeit="2026-10-28T00:23:21Z")


def _kommentar_aufrufe(aufrufe):
    return [a for a in aufrufe if a[:2] == ["pr", "comment"]]


def test_einreih_fix2_fall1_abbruch_einmal_neu_eingereiht_dann_merged(monkeypatch, capsys):
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(comments=[_EINREIH, _ABBRUCH, _NEU_EINREIH]),
                      _pr(state="MERGED")], laeufe=[_BEREIT])
    assert ende == "merged", grund
    assert [a[-1] for a in _kommentar_aufrufe(aufrufe)] == [welle_merge.MERGIFY_EINREIHEN]
    assert "reihe einmal neu ein" in capsys.readouterr().out


def test_einreih_fix2_fall1b_neuer_kommentar_noch_unsichtbar_zaehlt_nicht_doppelt(
        monkeypatch):
    # Der eigene neue Einreih-Kommentar ist im naechsten Takt noch nicht sichtbar:
    # derselbe Abbruch darf nicht als zweiter gelten.
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(state="MERGED")], laeufe=[_BEREIT])
    assert ende == "merged", grund
    assert len(_kommentar_aufrufe(aufrufe)) == 1


def test_einreih_fix2_fall2_zweiter_abbruch_raus_erneut(monkeypatch):
    zweiter = _bot(_ABBRUCH["body"], "2026-10-28T00:23:45Z")
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(comments=[_EINREIH, _ABBRUCH, _NEU_EINREIH, zweiter])],
        laeufe=[_BEREIT])
    assert ende == "raus" and "erneut" in grund, grund
    assert "PR #7 bleibt offen" in grund and "main unberuehrt" in grund
    assert len(_kommentar_aufrufe(aufrufe)) == 1


def test_einreih_fix2_fall3_alter_abbruch_vor_eigenem_einreihen_zaehlt_nicht(monkeypatch):
    alt = _bot(_ABBRUCH["body"], "2026-10-28T00:20:00Z")
    (ende, grund), aufrufe, schlaefe = _schlange(
        monkeypatch, [_pr(comments=[alt, _EINREIH]), _pr(state="MERGED")], laeufe=[_lauf()])
    assert ende == "merged" and len(schlaefe) == 1, grund
    assert _kommentar_aufrufe(aufrufe) == []


def test_einreih_fix2_fall4_fremder_kopf_stand_ueberschrieben(monkeypatch):
    aufrufe = _schlange_gh(monkeypatch, [_pr(headRefOid="fremd",
                                             comments=[_EINREIH, _ABBRUCH])],
                           laeufe=[_BEREIT])
    monkeypatch.setattr(welle_merge, "_ls_remote_begrenzt", lambda repo, zweig:
                        subprocess.CompletedProcess([], 0, "fremd\trefs/heads/x\n", ""))
    ende, grund = welle_merge._warteschlange_abwarten(
        "repo", "7", "neu", zweig="ticket/9001-x/W-A", takt=0,
        schlafen=lambda s: pytest.fail("darf nicht warten"), uhr=lambda: 0.0)
    assert ende == "tot" and grund.startswith("Stand ueberschrieben"), grund
    assert _kommentar_aufrufe(aufrufe) == []


def test_einreih_fix2_fall5_neu_einreihen_scheitert_tot(monkeypatch):
    (ende, grund), aufrufe, schlaefe = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, _ABBRUCH])], laeufe=[_BEREIT],
        kommentar_rc=1)
    assert ende == "tot" and grund.startswith("Einreihen gescheitert"), grund
    assert len(_kommentar_aufrufe(aufrufe)) == 1 and schlaefe == []


def test_einreih_fix2_fall6_anderer_abbruch_grund_raus_ohne_neu_einreihen(monkeypatch):
    anders = _bot("🛑 The queue request has been cancelled: another command took over",
                  "2026-10-28T00:23:20Z")
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, anders])], laeufe=[_BEREIT])
    assert ende == "raus" and "another command took over" in grund, grund
    assert "erneut" not in grund
    assert _kommentar_aufrufe(aufrufe) == []


def test_einreih_fix2_fall7_erst_nach_check_run_am_kopf_neu_einreihen(monkeypatch, capsys):
    # Takt 1: am Kopf noch kein Mergify-Lauf seit dem Abbruch -> kein Kommentar;
    # Takt 2: „Merge queue is ready" nach dem Abbruch -> genau ein Kommentar.
    reihenfolge = []
    (ende, grund), aufrufe, _ = _schlange(
        monkeypatch, [_pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(comments=[_EINREIH, _ABBRUCH]),
                      _pr(comments=[_EINREIH, _ABBRUCH, _NEU_EINREIH]),
                      _pr(state="MERGED")],
        laeufe=lambda n: [] if n == 0 else [_BEREIT])
    assert ende == "merged", grund
    for a in aufrufe:
        if a[:2] in (["pr", "view"], ["pr", "comment"]):
            reihenfolge.append(a[1])
    assert reihenfolge == ["view", "view", "comment", "view", "view"]
    assert "warte, bis Mergify den Kopf" in capsys.readouterr().out


def test_einreih_fix2_pr_landen_nennt_main_unberuehrt_nur_einmal(welt, monkeypatch):
    # Beispiel 23 ueber `pr_landen`: der Grund traegt PR-Zustand und main schon.
    welt.marke("pr")
    text = ("Mergify verwirft die Einreihung erneut (x) — nach einmaligem Neu-Einreihen "
            "abgebrochen, PR #1 bleibt offen, main unberuehrt; Rueckweg: …")
    monkeypatch.setattr(welle_merge, "_warteschlange_abwarten",
                        lambda *a, **kw: ("raus", text))
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    r = _landen(welt, wt)
    assert r.status == "BLOCKED" and r.message == text, r.message
    assert r.message.count("main unberuehrt") == 1 and r.merge_gestartet


# --- W6 B1–B4: strikte Warteschlange (Beispiele 11–16, Hans 2026-10-29) ------
# Am PR laeuft keine Pruefung; `pr_landen` reiht sofort ein, ohne das Ruleset zu
# lesen (W6-W5; Beispiele 17–21 in tests/test_w6_w5_beispiele.py). Jede Pruefung
# laeuft genau einmal im Mergify-Pruefzweig `mergify/merge-queue/*` (.mergify.yml,
# Job-`if:` der Workflows). Beispiel 15 (GitHub lehnt „Merge" unter G2 ab) ist
# ohne GitHub nicht abbildbar (Hans' Schritt G2 / Nachweis N) — bewusst kein Test.

@pytest.mark.parametrize("stand", ["IN_PROGRESS", "FEHLT", "FAILURE", "SKIPPED"])
def test_w6_beispiel_11_einreihen_ohne_pruef_warten(welt, monkeypatch, stand):
    # Beispiel 11: Pruefungen am PR laufen, fehlen, sind rot oder uebersprungen —
    # es wird trotzdem sofort genau einmal eingereiht, ohne Pruef-Warten.
    welt.marke("pr")
    _gh_state_setzen(welt, schutz=["gitleaks", "ks-gate", "ks-tests"],
                     ks_gate=stand, gitleaks=stand, ks_tests=stand)
    schlaefe = _warte_ohne_schlaf(monkeypatch, grenze=0)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    spitze = _git(wt, "rev-parse", "HEAD")
    r = _landen(welt, wt)
    assert r.status == "LANDED", r.message
    assert schlaefe == []
    assert len(_einreih_aufrufe(welt)) == 1
    assert [q["kopf"] for q in welt.gh_state()["queued"]] == [spitze]
    # Kein Ruleset-Lesen (W6-W5, Beispiele 17–19), keine Workflow-/Runner-Abfrage.
    assert _api_aufrufe(welt, "rules/branches/main") == []
    assert _api_aufrufe(welt, "actions/workflows") == []
    assert _api_aufrufe(welt, "actions/runners") == []
    # Kein Lesen der Pruefungen am PR (statusCheckRollup), BEVOR eingereiht wird: erst beim
    # Warten in der Schlange liest B'4.1 (L8) den Rollup im laufenden `pr view` mit.
    aufrufe = welt.gh_state()["calls"]
    einreihen = next(i for i, c in enumerate(aufrufe)
                     if c[:2] == ["pr", "comment"] and "@mergifyio queue" in c)
    assert not [c for c in aufrufe[:einreihen]
                if c[:2] == ["pr", "view"] and "statusCheckRollup" in c[-1]]


def test_w6_w5_toter_warte_code_entfernt():
    # W6-W5 (c): der alte Warte-Code am PR und das Ruleset-Lesen sind aus dem
    # Landewerkzeug entfernt (Muster test_keine_frist_konstante_im_code).
    for name in ("_ks_gate_abwarten", "_branch_schutz_pflicht",
                 "KS_PFLICHT_PRUEFUNGEN", "KS_SKIPPED_ERFUELLT"):
        assert not hasattr(welle_merge, name), name


def test_w6_beispiel_14_austritt_per_check_run_ohne_label(welt, monkeypatch):
    # Beispiel 14 (Teil schuldiger PR): Mergify nimmt ihn mit rotem Check heraus.
    # Das Label `dequeued` kommt laut M0 erst ~33 s spaeter — hier fehlt es ganz:
    # der Check-Run „Dequeued — checks failed" allein fuehrt zu BLOCKED mit Grund.
    welt.marke("pr")
    _gh_state_setzen(welt, mergify_je_zweig={"ticket/9001-x/W-A": "ROT"},
                     mergify_rot="ks-gate")
    _warte_ohne_schlaf(monkeypatch, grenze=0)
    echt = welle_merge._gh

    def ohne_label(args, cwd):
        antwort = echt(args, cwd)
        if args[:2] == ["pr", "view"] and "labels" in args[-1] and antwort.returncode == 0:
            daten = json.loads(antwort.stdout)
            daten["labels"] = []
            return subprocess.CompletedProcess(antwort.args, 0, json.dumps(daten), "")
        assert not (args[:1] == ["api"] and "/events" in args[-1]), "Label-Weg genutzt"
        return antwort

    monkeypatch.setattr(welle_merge, "_gh", ohne_label)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS-A\nzwei\ndrei\nvier\nfuenf\n"})
    main_vorher = _git(welt.bare, "rev-parse", "main")
    r = _landen(welt, wt)
    assert r.status == "BLOCKED", r.message
    assert "ks-gate rot in der Warteschlange (Dequeued — checks failed)" in r.message
    assert r.message.endswith("main unberuehrt") and r.merge_gestartet
    assert _git(welt.bare, "rev-parse", "main") == main_vorher
    assert welt.gh_state()["prs"][0]["state"] == "OPEN"          # PR bleibt offen (M0)
    import ticket_sitzung
    assert ticket_sitzung._grund_aus_meldung(r.message) != "konflikt"


def test_w6_austritt_einheit_check_run_neutral_ohne_label(monkeypatch):
    # Einheit: Check-Run completed/neutral, Titel „Dequeued — checks failed", neuer als
    # der Einreih-Kommentar, KEIN Label -> 'raus' mit Pruefungsname; keine Ereignis-Liste.
    lauf = _lauf("completed", "neutral", "Dequeued — checks failed",
                 zusammen="### Left the queue · `ks-papier` fails with this pull request",
                 zeit="2026-10-28T00:24:00Z")
    (ende, grund), aufrufe, schlaefe = _schlange(monkeypatch, [_pr()], laeufe=[lauf])
    assert ende == "raus" and schlaefe == []
    assert grund == "ks-papier rot in der Warteschlange (Dequeued — checks failed)"
    assert not [a for a in aufrufe if a[:1] == ["api"] and "/events" in a[-1]]


def test_w6_rueckweg_text_bei_mergify_schweigen(monkeypatch, capsys):
    # Neuer Rueckweg: Mergify-Status pruefen / neu einreihen; an der Schlange vorbei
    # nur, wenn Hans „Restrict updates" lockert. MERGED (egal von wem) bleibt 'merged'.
    (ende, grund), _, schlaefe = _schlange(monkeypatch, [_pr(), _pr(state="MERGED")])
    assert ende == "merged" and len(schlaefe) == 1, grund
    aus = capsys.readouterr().out
    zeile = next(z for z in aus.splitlines() if "Mergify ohne Rueckmeldung" in z)
    assert "Mergify-Status pruefen" in zeile and "Mergify Merge Queue" in zeile
    assert "neu einreihen (@mergifyio queue)" in zeile
    assert "Restrict updates" in zeile and "Hans" in zeile
    assert "Zusammenfuehren ohne Warteschlange" not in zeile and "Halt 5" not in zeile


# --- W-SCHLANK-W6-DOPPELPR E2: Zweig-Schloss und Erkennen „schon gelandet" ----
# Abnahmebeispiele 24–27 mit echten Prozessen: tests/test_w6_doppelpr_beispiele.py.
# Hier die Ausgaenge einzeln, im Prozess. Das Schloss selbst ist echt (V4); ersetzt
# werden nur Uhr/Schlaf (V3), `gh` (Fake) und gezielt einzelne Git-Antworten.

_ZWEIG = "ticket/9001-x/W-A"
_WARTEZEILE = "wird gerade von einem anderen Lauf gelandet"


def _nie_warten(_s):
    pytest.fail("Zweig-Schloss war besetzt")


def _schloss_naht(monkeypatch, uhr=lambda: 0.0):
    """Uhr und Schlaf des echten Schlosses (Naht V3); liefert die Schlaefe."""
    schlaefe = []
    echt = welle_merge._zweig_schloss
    monkeypatch.setattr(welle_merge, "_zweig_schloss", lambda repo, zweig: echt(
        repo, zweig, schlafen=schlaefe.append, uhr=uhr))
    return schlaefe


def _git_naht(monkeypatch, antwort=lambda args: None, nach=lambda args: None):
    """Git-Protokoll; `antwort` stellt einzelne Antworten, `nach` laeuft danach."""
    aufrufe = []
    echt = welle_merge._git

    def git(args, cwd=None):
        aufrufe.append(list(args))
        gestellt = antwort(args)
        ergebnis = gestellt if gestellt is not None else echt(args, cwd)
        nach(args)
        return ergebnis

    monkeypatch.setattr(welle_merge, "_git", git)
    return aufrufe


def _nach_aussen(aufrufe):
    return {wort for a in aufrufe for wort in a if wort in ("push", "ls-remote")}


def _pr_aufrufe(w, befehl):
    return [c for c in w.gh_state()["calls"] if c[:2] == ["pr", befehl]]


def _fremd_pr(w, zustand):
    _gh_state_setzen(w, prs=[{"number": 1, "state": zustand, "isDraft": False,
                              "headRefName": _ZWEIG, "mergeable": "UNKNOWN"}])


def _schon_gelandet(welt):
    """Erster Lauf landet, der Zweig ist weg, der Hauptordner steht zurueck."""
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    assert _landen(welt, wt).status == "LANDED"
    _git(welt.bare, "branch", "-D", _ZWEIG)
    _git(welt.haupt, "reset", "--hard", "HEAD^1")
    return wt


def test_doppelpr_fall1_schloss_frei_kein_warten(welt, monkeypatch, capsys):
    welt.marke("pr")
    schlaefe = _schloss_naht(monkeypatch)
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    r = _landen(welt, wt)
    assert r.status == "LANDED", r.message
    assert schlaefe == [] and _WARTEZEILE not in capsys.readouterr().out
    assert len(_pr_aufrufe(welt, "create")) == 1


def test_doppelpr_fall2_besetzt_dann_frei_wartezeile_einmal_kein_zweiter_pr(
        welt, monkeypatch, capsys):
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    _fremd_pr(welt, "OPEN")                     # PR des ersten Laufs ist lesbar
    fehlversuche = [True, True]
    echt = welle_merge._os_lock_try

    def sperrversuch(fh):
        if "ks_zweig_" in fh.name and fehlversuche:
            fehlversuche.pop()
            return False
        return echt(fh)

    monkeypatch.setattr(welle_merge, "_os_lock_try", sperrversuch)
    uhrzeiten = iter([0.0, welle_merge.KS_GATE_LEBENSZEICHEN_SECONDS + 1.0])
    jetzt = {"t": 0.0}

    def uhr():
        jetzt["t"] = next(uhrzeiten, jetzt["t"])
        return jetzt["t"]

    schlaefe = _schloss_naht(monkeypatch, uhr=uhr)
    r = _landen(welt, wt)
    assert r.status == "LANDED" and r.pr == "1", r.message
    assert schlaefe == [welle_merge.ZWEIG_LOCK_VERSUCH_SECONDS] * 2
    zeilen = capsys.readouterr().out.splitlines()
    assert len([z for z in zeilen if _WARTEZEILE in z]) == 1
    assert len([z for z in zeilen if "auf den anderen Lauf" in z]) == 1
    assert _pr_aufrufe(welt, "create") == []


@pytest.mark.parametrize("schritt", ["push", "create"])
def test_doppelpr_fall3_blocked_im_block_gibt_schloss_frei(welt, monkeypatch, schritt):
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    if schritt == "push":
        _git_naht(monkeypatch, antwort=lambda args: (
            subprocess.CompletedProcess(args, 1, "", "abgewiesen") if "push" in args else None))
    else:
        echt_gh = welle_merge._gh
        monkeypatch.setattr(welle_merge, "_gh", lambda args, cwd: (
            subprocess.CompletedProcess(args, 1, "", "HTTP 422")
            if args[:2] == ["pr", "create"] else echt_gh(args, cwd)))
    r = _landen(welt, wt)
    assert r.status == "BLOCKED", r.message
    with welle_merge._zweig_schloss(str(wt), _ZWEIG, schlafen=_nie_warten):
        pass


def test_doppelpr_fall4_common_dir_fehlt_blockt_vor_dem_push(welt, monkeypatch):
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    aufrufe = _git_naht(monkeypatch)
    monkeypatch.setattr(welle_merge, "_git_common_dir", lambda ref: None)
    r = _landen(welt, wt)
    assert r.status == "BLOCKED" and r.message.startswith("Zweig-Schloss nicht anlegbar"), r.message
    assert r.message.endswith("main unberuehrt")
    assert _nach_aussen(aufrufe) == set() and welt.gh_state()["calls"] == []


def test_doppelpr_fall4b_schloss_datei_nicht_oeffenbar_blockt(welt, monkeypatch):
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    with welle_merge._zweig_schloss(str(wt), _ZWEIG, schlafen=_nie_warten) as pfad:
        pass
    Path(pfad).unlink()
    Path(pfad).mkdir()                      # echter OSError beim Oeffnen
    aufrufe = _git_naht(monkeypatch)
    r = _landen(welt, wt)
    assert r.status == "BLOCKED" and r.message.startswith("Zweig-Schloss nicht anlegbar"), r.message
    assert _nach_aussen(aufrufe) == set() and welt.gh_state()["calls"] == []


def test_doppelpr_fall5_verschiedene_zweige_warten_nicht_aufeinander(welt):
    wt = str(welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"}))
    with welle_merge._zweig_schloss(wt, "welle/a/X", schlafen=_nie_warten) as pfad_a:
        with welle_merge._zweig_schloss(wt, "welle/b/X", schlafen=_nie_warten) as pfad_b:
            assert pfad_a != pfad_b


def test_doppelpr_fall6_zweig_mit_schraegstrich_gueltige_datei_im_common_dir(welt):
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    with welle_merge._zweig_schloss(str(wt), _ZWEIG, schlafen=_nie_warten) as pfad:
        datei = Path(pfad)
        assert datei.is_file() and datei.parent.resolve() == (welt.haupt / ".git").resolve()
    assert datei.name.startswith("ks_zweig_") and datei.name.endswith(".lock")
    assert len(datei.name) == len("ks_zweig_.lock") + 16
    # Worktree und Hauptordner treffen dieselbe Datei.
    with welle_merge._zweig_schloss(str(welt.haupt), _ZWEIG, schlafen=_nie_warten) as vom_haupt:
        assert Path(vom_haupt).resolve() == datei.resolve()


def test_doppelpr_fall7_schon_gelandet_nichts_nach_aussen(welt, monkeypatch, capsys):
    wt = _schon_gelandet(welt)
    creates, kommentare = len(_pr_aufrufe(welt, "create")), len(_pr_aufrufe(welt, "comment"))
    capsys.readouterr()
    aufrufe = _git_naht(monkeypatch)
    r = _landen(welt, wt)
    assert r.status == "LANDED" and r.merge_gestartet and r.pr == "1", r.message
    assert _nach_aussen(aufrufe) == set()
    assert len(_pr_aufrufe(welt, "create")) == creates
    assert len(_pr_aufrufe(welt, "comment")) == kommentare
    aus = capsys.readouterr().out
    assert "ist schon auf origin/main — kein neuer PR" in aus
    assert "der Push dieses Laufs" not in aus
    assert _git(welt.haupt, "rev-parse", "HEAD") == _git(welt.bare, "rev-parse", "main")
    assert _rc(welt.bare, "show-ref", "--verify", "--quiet", f"refs/heads/{_ZWEIG}") == 1


def test_doppelpr_fall7b_ohne_lesbaren_pr_meldung_ohne_nummer(welt, monkeypatch):
    wt = _schon_gelandet(welt)
    monkeypatch.setattr(welle_merge, "_gh_pr_lesen", lambda cwd, auswahl: None)
    r = _landen(welt, wt)
    assert r.status == "LANDED" and r.pr == "", r.message
    assert r.message.startswith("Stand ") and "PR #" not in r.message


def test_doppelpr_fall8_schon_gelandet_g_nicht_erhaeltlich_nachzug_offen(welt):
    wt = _schon_gelandet(welt)
    haupt_vorher = _git(welt.haupt, "rev-parse", "HEAD")

    def sperre():
        # Beim G-Erwerb ist das Zweig-Schloss schon frei (nie beide zugleich).
        with welle_merge._zweig_schloss(str(wt), _ZWEIG, schlafen=_nie_warten):
            pass
        raise TimeoutError("G belegt")

    r = welle_merge.pr_landen(str(wt), str(welt.haupt), _ZWEIG, _git(wt, "rev-parse", "HEAD"),
                              titel="W-A", sperre=sperre)
    assert r.status == "NACHZUG_OFFEN" and r.merge_gestartet, r.message
    assert "G belegt" in r.message and "is-ancestor" in r.message
    assert _git(welt.haupt, "rev-parse", "HEAD") == haupt_vorher


def test_doppelpr_fall9_merge_base_scheitert_blockt_nichts_gepusht(welt, monkeypatch):
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    commit = _git(wt, "rev-parse", "HEAD")
    aufrufe = _git_naht(monkeypatch, antwort=lambda args: (
        subprocess.CompletedProcess(args, 128, "", "fatal: kaputt")
        if "--is-ancestor" in args and commit in args else None))
    r = _landen(welt, wt)
    assert r.status == "BLOCKED" and "fatal: kaputt" in r.message, r.message
    assert _nach_aussen(aufrufe) == set() and welt.gh_state()["calls"] == []


def test_doppelpr_fall10_merged_gelesen_und_vorfahre_kein_neuer_pr(welt, monkeypatch, capsys):
    # Der Merge faellt zwischen fetch und das Lesen des PR: der Push ist erfolgt.
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    _fremd_pr(welt, "OPEN")

    def nach(args):
        if "push" in args:
            assert welle_merge._gh(["pr", "merge", "1", "--merge"], str(wt)).returncode == 0

    _git_naht(monkeypatch, nach=nach)
    r = _landen(welt, wt)
    assert r.status == "LANDED" and r.pr == "1", r.message
    assert _pr_aufrufe(welt, "create") == [] and _pr_aufrufe(welt, "comment") == []
    assert ("kein neuer PR; der Push dieses Laufs war vorher erfolgt, der Zweig liegt "
            "ohne PR auf origin") in capsys.readouterr().out


def test_doppelpr_fall11_merged_gelesen_kein_vorfahre_alter_pr_neu_anlegen(welt):
    # Alter PR gleichen Zweignamens: wie heute `gh pr create`.
    welt.marke("pr")
    wt = welt.set_ordner("W-A", {"akte.txt": "EINS\nzwei\ndrei\nvier\nfuenf\n"})
    _fremd_pr(welt, "MERGED")
    r = _landen(welt, wt)
    assert r.status == "LANDED" and r.pr == "2", r.message
    assert len(_pr_aufrufe(welt, "create")) == 1
