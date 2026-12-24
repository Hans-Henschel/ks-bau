"""W-KSBAU-6 Etappe B'4: ausfuehrbare Beispiele zur Abnahme (Plan `BAUPLAN_SYS-KSBAU-01_W-KSBAU-6.md`,
Abschnitt "B'4", Block "Beispiele zur Abnahme", Beispiele 1 bis 6).

Eine Datei nur fuer diese Welle. Entwurf vor dem Bau: die Tests nutzen die im Plan festgelegten Namen
(`bv._beispiel_vergleich(..., test_ordner=)`, `ts.papier_ordner_von`, `welle_merge._warteschlange_abwarten`
mit Pflicht-Check-Auswertung, die Zeile `Landestand: code=... papier=...`) und duerfen bis zum Bau rot sein.
Kein Netz, kein echtes `gh`: `cmd_landen` laeuft mit Attrappen an den Nahtstellen (Muster `tests/test_rot_tor.py`),
der Beispiel-Vergleich mit zwei Wegwerf-Repos (Muster `tests/test_beispiel_vergleich_fremdrepo.py`).

Nicht ausfuehrbar, bleibt Text und wird nach dem Bau von Hand geprueft: die echte Mergify-Warteschlange und
die echten GitHub-Antworten bei rotem Pflicht-Check (Beispiel 5 hier nur am Fake), Dauer der Landung,
der Konflikt eines echten Papier-Zweigs (Beispiel 3 hier als fehlschlagender `git rebase` der Attrappe bzw.
BLOCKED-Antwort, je nachdem, wo der Code den Konflikt erkennt), die Probe B'4.6 im Wegwerf-Ticket.

Gegenposition des Routers zu drei Pruefer-Punkten (nicht geaendert; der Vergleichstest zu Beispiel 1 deckt die
Aufloesung des Teststands der Test-Datei im Ticket-Ordner erst zusammen mit Plan-Test 38 ab, B'4.3): Beispiel 5 prueft die Warte-Logik und die
Weitergabe durch `landen` getrennt, weil das Zusammenspiel von `pr_landen` mit der echten Warteschlange nur die
Probe B'4.6 (d) von Hand pruefen kann; `_schlusszeilen` liest nur stdout, weil Plan L4 und B'4.5 die
Landestand-Zeile als letzte Zeile auf stdout festlegen (davor der Befehl, der Hinweis steht auf stderr).
"""

import argparse
import importlib
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 (zwei Wurzeln) braucht zwei echte Wegwerf-Git-Repos und git als Kindprozess; die Beispiel-Pruefziffer rechnet ueber echte Dateien",
    zustaendig="W-KSBAU-6 B'4",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from scripts.start_hilfe import verborgen_kwargs  # noqa: E402
from _wksbau6_b4_welt import (  # noqa: E402
    NR, PAPIER, TICKET_REPO, ZWEIG, Welt)




# ---------------------------------------------------------------- Wegwerf-Git (Beispiel 1, Vergleich)

def _git(root, *args):
    r = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=NUL",
         "-c", "user.name=Example Fixture", "-c", "user.email=fixture@invalid", *args],
        cwd=str(root), capture_output=True, stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr.decode("utf-8", errors="replace")
    return r.stdout.decode("utf-8").strip()


def _schreibe(pfad, text):
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(pfad).write_bytes(text.encode("utf-8"))


def _repo(root, zweig):
    root.mkdir(parents=True)
    _git(root, "init", "--initial-branch", zweig)
    _schreibe(root / "README.md", "start\n")
    _git(root, "add", "--", "README.md")
    _git(root, "commit", "-m", "Start")


@pytest.fixture
def zwei_repos(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    basis = tmp_path.resolve()
    code = basis / NR                      # Ticket-Ordner aus ks-bau (Werkzeug und Werkstueck)
    papier = basis / "kalter-stern" / NR   # Papier-Ordner neben dem Ticket-Ordner
    _repo(code, ZWEIG)
    _repo(papier, ZWEIG)
    return code, papier


def _plan_im_papier_ordner(papier, code):
    """Bauplan mit gueltig abgenommenem Block, `**Test:**` relativ zum CODE-Ordner (Test-Datei dort)."""
    import gate_vorflug as gv
    test_rel = "tests/test_neu_b4.py"
    _schreibe(code / test_rel, "def test_neu():\n    assert 1 == 1\n")
    _git(code, "add", "--", test_rel)
    _git(code, "commit", "-m", "Neuer Test im Code-Ordner")
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(test_rel, str(code))
    assert abweichung is None, abweichung
    entwurf = (
        "# Probe-Plan\n\n### Beispiele zur Abnahme\n\n"
        "1. **Gegeben** ein neuer Test im Ticket-Ordner, **wenn** der Vergleich laeuft, **dann** gruen.\n"
        "2. **Gegeben** ein geaenderter Test, **wenn** der Vergleich laeuft, **dann** Stopp.\n"
        f"**Test:** {test_rel} · Prüfziffer {ziffer}\n")
    block = gv.beispiel_bloecke(entwurf, str(code))[0]["abnahme_ziffer"]
    _schreibe(papier / PAPIER, entwurf + f"**Abnahme:** Hans 2026-12-17 · ja · Prüfziffer {block}\n")
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan mit Abnahme")
    return _git(papier, "rev-parse", "HEAD")


# ---------------------------------------------------------------- Beispiel 1 (Teil Vergleich)

def test_beispiel_1_vergleich_liest_plan_im_papier_ordner_und_test_im_ticket_ordner(zwei_repos, capsys):
    """Gegeben Plan nur im Papier-Ordner, Test-Datei nur im Ticket-Ordner. Wenn der Beispiel-Vergleich laeuft,
    dann Exit 0 ohne den Hinweis "kein Plan-Papier im Manifest". Fehler: Test-Datei im falschen Baum gesucht."""
    import beispiel_vergleich as bv
    code, papier = zwei_repos
    basis_sha = _plan_im_papier_ordner(papier, code)
    args = argparse.Namespace(beispiele_hans_go=None, set_id="ticket-9301", welle_id="W-KSBAU-6", execute=False)
    rc = bv._beispiel_vergleich(args, str(papier), str(papier), [PAPIER], basis_sha, False,
                                test_ordner=str(code), alte_notiz=lambda *a, **k: True)
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert rc == 0, text
    assert "kein Plan-Papier im Manifest" not in text


# ---------------------------------------------------------------- Attrappen fuer cmd_landen

@pytest.fixture
def welt_factory(monkeypatch, tmp_path):
    zaehler = []

    def bauen(**kw):
        zaehler.append(1)   # je Welt ein eigener Unterordner: mehrere Welten im selben Test kollidieren nicht
        return Welt(monkeypatch, tmp_path / ("welt%d" % len(zaehler)), **kw)
    return bauen


def _letzte_zeilen(text, n=3):
    return [z for z in text.splitlines() if z.strip()][-n:]


def _schlusszeilen(out, err=""):
    """Zeilen (ohne Leerzeilen) von stdout. Plan B'4.5: auf stdout steht der Befehl fuer die offene Seite direkt
    vor der Landestand-Zeile, diese ist die letzte Zeile; der Hinweis `zweite Seite offen` steht auf stderr davor."""
    return [z.rstrip() for z in out.splitlines() if z.strip()]


# ---------------------------------------------------------------- Beispiel 1 (Teil Antrag, Landestand, Verdrahtung)

def test_beispiel_1_code_lauf_antrag_in_ks_bau_mit_refs_und_landestand_als_schlusszeile(welt_factory, capsys):
    """Wenn `landen 9301` fuer den ks-bau-Ticket-Ordner laeuft (Code hat Commits, Papier hat Commits), dann
    entsteht der Antrag im ks-bau-Ordner, sein Text beginnt mit `Refs Hans-Henschel/kalter-stern#9301`, und die
    Ausgabe endet mit der Zeile `Landestand: code=GELANDET (PR ...) papier=OFFEN` und dem Befehl fuer Papier."""
    w = welt_factory(code="ungelandet", papier="ungelandet")
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    assert [l[0] for l in w.landungen] == [w.code]
    assert w.landungen[0][1] == "KS-BAU-HAUPT"
    assert w.landungen[0][2].startswith("Refs %s#%s" % (TICKET_REPO, NR)), w.landungen[0][2][:80]
    zeilen = _schlusszeilen(out, err)
    assert zeilen, "keine Zeile `Landestand:` in der Ausgabe: " + out + err
    # Satz 1: "die Ausgabe endet mit einer Zeile `Landestand: code=GELANDET (PR ...) papier=OFFEN` und dem Befehl
    # `landen 9301 --papier`" (die Reihenfolge nennt der Satz nicht); Satz 3 verlangt die Landestand-Zeile als letzte
    # Zeile. Plan L4/B'4.5: der Befehl steht direkt VOR der Landestand-Zeile, diese ist die letzte stdout-Zeile.
    assert re.match(r"^Landestand: code=GELANDET \(PR [^)]*\) papier=OFFEN\b", zeilen[-1]), zeilen[-2:]
    assert "landen %s --papier" % NR in zeilen[-2], zeilen[-3:]
    assert "zweite Seite offen" in err, err   # stderr, vor der Landestand-Zeile geschrieben (Plan L4)


def test_beispiel_1_code_lauf_liest_plan_im_papier_ordner_und_tests_im_ticket_ordner(welt_factory, capsys):
    """Die Verdrahtung: im Code-Lauf geht der Beispiel-Vergleich mit dem Papier-Ordner als Plan-Wurzel, dem
    Manifest aus dem Papier-Ordner und dem Ticket-Ordner als Test-Wurzel an den Vergleich (L6, L7)."""
    w = welt_factory(code="ungelandet", papier="ungelandet")
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    assert len(w.vergleiche) >= 1
    v = w.vergleiche[0]
    assert v["worktree"] == w.papier, v
    assert v["manifest"] == [PAPIER], v
    assert Path(v["kw"].get("test_ordner", "")) == w.code, v["kw"]


# ---------------------------------------------------------------- Beispiel 2

def test_beispiel_2_papier_vor_code_endet_vor_rebase_push_und_antrag(welt_factory, capsys):
    """Code hat Commits ohne gemergten Kopf (ungelandet): `landen 9301 --papier` endet mit Exit 2 vor Rebase,
    Push und Antrag mit dem Hinweis, dass zuerst `landen 9301` laufen muss; im Papier-Repo aendert sich nichts."""
    w = welt_factory(code="ungelandet", papier="ungelandet")
    baum = w.baum()
    rc, out, err = w.landen(capsys, papier=True)
    text = out + err
    assert rc == 2, text
    assert w.landungen == []
    assert w.reihen == [], "die Pruefreihe (mit fetch und rebase) darf nicht gelaufen sein"
    assert w.nicht_lesende_git_aufrufe("papier") == [] and w.nicht_lesende_git_aufrufe("code") == []
    assert w.baum() == baum, "im Papier-Repo (und im Code-Ordner) hat sich der Dateibaum geaendert"
    assert "landen %s" % NR in text and "zuerst" in text.lower(), text


def test_beispiel_2_papier_lauf_nennt_ungesicherte_datei_und_verlangt_zu_committen(welt_factory, capsys):
    """Im Ticket-Ordner liegt `M scripts/x.py` (Code leer bzw. gelandet, nur nicht eingecheckt): Exit 2 vor
    Rebase, Push und Antrag; die Meldung nennt die Datei und verlangt, erst zu committen."""
    for stand in ("leer", "gelandet"):
        w = welt_factory(code=stand, papier="ungelandet", code_dirty=["M scripts/x.py"])
        baum = w.baum()
        rc, out, err = w.landen(capsys, papier=True)
        text = out + err
        assert rc == 2, (stand, text)
        assert w.landungen == [] and w.reihen == []
        assert w.nicht_lesende_git_aufrufe("papier") == [] and w.baum() == baum
        assert "scripts/x.py" in text and "committ" in text.lower(), text


# ---------------------------------------------------------------- Beispiel 3

def test_beispiel_3_zweite_seite_scheitert_bleibt_sichtbar_und_ist_wiederholbar(welt_factory, capsys):
    """Code gelandet (gemergter Kopf), Papier-Zweig mit Konflikt mit main: `landen 9301 --papier` endet mit Exit 2
    und dem Hinweis "rebase noetig", die letzte Zeile lautet `Landestand: code=GELANDET papier=OFFEN`, der
    Code-Antrag entsteht nicht noch einmal; nach geloestem Konflikt landet derselbe Befehl das Papier.
    Der Test gilt unabhaengig davon, WO der Code den Konflikt erkennt (am `git rebase` der Pruefreihe oder erst in
    der Antrag-Landung); die Attrappe meldet ihn am `git rebase` im Papier-Ordner und, falls der Code erst
    landet, als BLOCKED der Antrag-Landung."""
    w = welt_factory(code="gelandet", papier="ungelandet", papier_ergebnis="BLOCKED")
    rc, out, err = w.landen(capsys, papier=True)
    text = out + err
    assert rc == 2, text
    assert w.code not in [l[0] for l in w.landungen], "der Code-Antrag darf nicht noch einmal entstehen"
    assert w.stand["papier"] != "gelandet", "das Papier darf bei einem Konflikt nicht als gelandet gelten"
    assert re.search(r"rebase n(oe|ö|o)tig", text, re.I), text
    zeilen = _schlusszeilen(out, err)
    assert zeilen, "keine Zeile `Landestand:` in der Ausgabe: " + text
    # Satz: "die letzte Zeile lautet `Landestand: code=GELANDET papier=OFFEN`": genau so, ohne PR-Angabe (der
    # Code ist in einem frueheren Lauf gelandet; die PR-Angabe steht nur bei einer im selben Lauf gelandeten Seite)
    assert zeilen[-1] == "Landestand: code=GELANDET papier=OFFEN", zeilen[-2:]
    # Konflikt geloest: derselbe Befehl landet das Papier, der Code-Antrag entsteht nicht noch einmal
    w.papier_ergebnis = "LANDED"
    rc2, out2, err2 = w.landen(capsys, papier=True)
    assert rc2 == 0, out2 + err2
    assert w.stand["papier"] == "gelandet"
    assert [l[0] for l in w.landungen if l[0] == w.papier], "das Papier wurde nicht gelandet"
    assert w.code not in [l[0] for l in w.landungen]


# ---------------------------------------------------------------- Beispiel 4

def test_beispiel_4_leere_code_seite_kein_leerer_antrag_und_papier_landet(welt_factory, capsys):
    """Nur Papier hat Commits: `landen` meldet "Seite code: nichts zu landen", legt keinen Antrag an, Exit 0;
    `landen --papier` landet danach das Papier."""
    w = welt_factory(code="leer", papier="ungelandet")
    rc, out, err = w.landen(capsys)
    text = out + err
    assert rc == 0, text
    assert w.landungen == []
    assert "Seite code: nichts zu landen" in text, text
    rc2, out2, err2 = w.landen(capsys, papier=True)
    assert rc2 == 0, out2 + err2
    assert [l[0] for l in w.landungen] == [w.papier]


def test_beispiel_4_beide_seiten_leer_exit_zwei_nichts_zu_landen(welt_factory, capsys):
    w = welt_factory(code="leer", papier="leer")
    rc, out, err = w.landen(capsys)
    assert rc == 2, out + err
    assert w.landungen == []
    # "wie heute": der Wortlaut aus `cmd_landen` (ABBRUCH: nichts zu landen - Zweig ... hat 0 eigene Commits ...)
    assert re.search(r"nichts zu landen - Zweig \S+ hat 0 eigene Commits vor origin/main", out + err), out + err


# ---------------------------------------------------------------- Beispiel 5 (am Fake)

def test_beispiel_5_roter_pflichtcheck_beendet_das_warten(tmp_path):
    """`ks-bau`-Form der `.mergify.yml` (`queue_conditions`: ks-gate, gitleaks, ks-tests); `ks-tests` am
    Antrag-Kopf endet mit Fehler, Mergify bleibt bei "Waiting": das Warten endet mit 'raus' und nennt den
    Check, ohne weiter zu schlafen. Alter Stand: wartet endlos (der Fake bricht nach drei Takten ab)."""
    wm = importlib.import_module("welle_merge")
    (tmp_path / ".mergify.yml").write_text(
        "queue_rules:\n  - name: default\n    queue_conditions:\n      - check-success = ks-gate\n"
        "      - check-success = gitleaks\n      - check-success = ks-tests\n    merge_conditions:\n"
        "      - check-success = ks-tests\n", encoding="utf-8")
    kopf = "a" * 40
    rollup = [{"name": "ks-gate", "conclusion": "SUCCESS", "status": "COMPLETED"},
              {"name": "gitleaks", "conclusion": "SUCCESS", "status": "COMPLETED"},
              {"name": "ks-tests", "conclusion": "FAILURE", "status": "COMPLETED"}]
    daten = {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": kopf, "labels": [], "comments": [],
             "statusCheckRollup": rollup}
    schlaefe = []

    def schlafen(sek):
        schlaefe.append(sek)
        assert len(schlaefe) <= 3, "wartet weiter trotz rotem Pflicht-Check ks-tests"

    mp = pytest.MonkeyPatch()
    try:
        def gh_json(args, cwd, gh=None):
            """Wie `gh pr view --json <Felder>`: nur angeforderte Felder kommen zurueck. Fordert der
            Produktionsaufruf `statusCheckRollup` nicht an, fehlt es (dann bleibt der Test rot).
            SYS-FIXDIENST-01 W2: nimmt den wartenden gh-Aufrufer als zusaetzliches
            Positions-Argument an, ignoriert ihn; Pruefung unveraendert."""
            a = list(args)
            felder = a[a.index("--json") + 1].split(",") if "--json" in a else []
            return {k: v for k, v in daten.items() if k in felder}, ""

        mp.setattr(wm, "_gh_json", gh_json)
        mp.setattr(wm, "_gh_bedingt", lambda *a, **k: ({"check_runs": []}, True, ""))
        # SYS-FIXDIENST-01 W2: nimmt den wartenden gh-Aufrufer als zusaetzliche
        # Positions-Argumente an, ignoriert sie; Pruefung unveraendert.
        mp.setattr(wm, "_mergify_lauf", lambda repo, kopf_, *_: (None, ""))
        ende, grund = wm._warteschlange_abwarten(str(tmp_path), "8", kopf, zweig="ticket/9301-x",
                                                 takt=0.0, schlafen=schlafen)
    finally:
        mp.undo()
    assert ende == "raus", (ende, grund)
    assert "Pflicht-Check ks-tests rot am Kopf %s" % kopf[:12] in grund, grund
    assert len(schlaefe) <= 1


def test_beispiel_5_landen_endet_mit_exit_zwei_und_meldung_antrag_bleibt_offen(welt_factory, capsys):
    """`landen` verarbeitet das Ende des Wartens bei rotem Pflicht-Check: Exit 2, die Meldung "Pflicht-Check
    ks-tests rot am Kopf ..." steht in der Ausgabe, der Antrag bleibt offen (BLOCKED, kein Merge). Die
    Antwort kommt hier vom Fake von `_pr_landen_mit_vortest`; das Zusammenspiel mit der echten Warteschlange
    prueft die Probe B'4.6 (d) von Hand."""
    w = welt_factory(code="ungelandet", papier="ungelandet")
    w.papier_ergebnis = "ROT"
    rc, out, err = w.landen(capsys)
    text = out + err
    assert rc == 2, text
    assert "Pflicht-Check ks-tests rot am Kopf" in text and "bleibt offen" in text, text


# ---------------------------------------------------------------- Beispiel 6

def test_beispiel_6_alt_ticket_bleibt_unberuehrt(welt_factory, capsys, monkeypatch):
    """Alt-Ticket (Ordner aus kalter-stern, es gibt keinen Papier-Ordner): ein Lauf, ein Antrag im selben Ordner
    wie vor B'4; weder Papier-Ordner noch ks-bau-Klon werden angefasst, keine Zeile `Landestand`."""
    w = welt_factory(ks_bau=False, code="ungelandet", papier="ungelandet")
    assert not w.papier.exists()
    baum = w.baum()
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    # "weder Papier-Ordner noch ks-bau angefasst": kein Aufruf ausserhalb des Ticket-Ordners (Git und gh), kein
    # neuer Pfad im Baum; ruft der Code `papier_ordner_von` (L6: Aufrufer 1 tut es auch im Alt-Weg), so
    # liefert sie den Ordner selbst zurueck.
    assert all(erg == arg for arg, erg in w.papier_aufrufe), w.papier_aufrufe
    assert set(w.gh_calls) <= {w.code}, w.gh_calls
    assert w.baum() == baum and not w.papier.exists()
    assert [l[0] for l in w.landungen] == [w.code]
    assert w.landungen[0][1] == "KALTER-STERN-HAUPT"
    assert "Landestand" not in out + err
    assert {c for a, c in w.git_calls if c is not None} <= {w.code}, "ein Git-Aufruf ausserhalb des Ticket-Ordners"
