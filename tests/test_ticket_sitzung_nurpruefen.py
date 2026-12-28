# GL-5 Landung 3 (#2683): entfallen test_testliste_verschwundener_test_ohne_zeile_exit2_kein_pr_baum_weg, test_gitleaks_fund_redigiert_auch_landung_vor_testlauf - E10a: landen startet Testlisten-Vergleich und gitleaks nicht mehr, auf direkte Funktionsaufrufe und B3-Test umgestellt.
"""SYS-TICKETWERKZEUG-01 U5-1 bis U5-3 (`ticket_sitzung.py landen --nur-pruefen`).

Beispiel 9 und A6: ein Papier-Mangel im Ticket zeigt der Probelauf ohne PR, Exit 2,
nichts geschrieben. Dazu die Testlisten-Pruefung (U5-2: Vorfilter, Wegwerf-Baum,
Abmeldung, fail-closed) und die zweite Landung aus demselben Ordner (U5-3).

GL-5 Landung 3 (E10a, Hans 2026-11-24 "landen prueft lokal nichts mehr vorab"): `landen` startet Schrumpf,
Grossdatei, gitleaks, Testlisten-Waechter, Schwer-Pruefung und Testlisten-Vergleich nicht mehr; sie laufen als
GitHub-Pruefung `ks-vortest` (Tests: `tests/test_vortest_hook.py`). Die Funktionen `_formpruefungen`,
`_testliste_pruefen` und `_gitleaks_pruefen` bleiben (Fremd-Weg, Rueckbau geparkt) und werden hier direkt geprueft.

Aufbau: dieselbe Fake-Welt wie `test_schlank_w3_landen.py` (bare origin + Klon +
Ticket-Ordner, `gh` als Attrappe) und `issue_setzen`/`unter`/`offener_pr` aus
`test_ticketweg_e2.py`.

Was der Fake NICHT beweist (ehrlich): echtes GitHub-Verhalten (Schliessen durch
`Refs`, Branches nach dem Merge, echte Merge-Warteschlange). Die Testlisten-Probe
vergleicht zwei echte `pytest --collect-only`-Listen im lokalen Baum; der
GitHub-Schritt `ks-tests-pc.yml` bleibt unveraendert.
"""
import json
import shutil

import pytest

from test_schlank_w3_beispiele import git, WURZEL
import test_schlank_w3_landen as _landen
from test_ticketweg_e2 import issue_setzen, offener_pr, unter

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="landen --nur-pruefen laeuft in einer echten Git-Welt (bare origin, Klon, Fake-gh) und teils als echter Kindprozess von ticket_sitzung; geprueft wird der ganze Pruefblock vor der Schlange",
    zustaendig="#756",
)

welt = _landen.welt                                    # Fixture: gleicher Aufbau wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
tool, ticket, gh_state = _landen.tool, _landen.ticket, _landen.gh_state
origin_main_aendern = _landen.origin_main_aendern


# Die gitleaks-Attrappe (Systemgrenze Fremd-CLI, deterministisch, kein skip) setzt seit W8-E3 die
# gemeinsame autouse-Fixture `_gitleaks_attrappe_fuer_welten` in tests/conftest.py fuer jede `welt`.


def aufrufe(w, *anfang):
    return [c for c in gh_state(w)["calls"] if c[:len(anfang)] == list(anfang)]


def refs(w):
    return git(w["origin"], "for-each-ref", "--format=%(refname) %(objectname)").stdout


def worktrees(w):
    return git(w["klon"], "worktree", "list", "--porcelain").stdout


def uebergabe(ordner):
    return ordner / "Uebergabe.md"


def test_e9_altwelt_hat_hermetische_gueltige_audit_eingaben(welt, monkeypatch):
    """#3236 E9.4: auch eine alte Code-Testwelt bekommt gueltige E9-Eingaben.

    Nachbar test_probelauf_ohne_fetch_und_rebase_laesst_head_und_zaehler_stehen:
    dort wird nur die Landung beobachtet; hier sind Netzfreiheit und echter
    Inventar-/Mengenabgleich selbst ausdruecklich nachgewiesen.
    """
    import ticket_sitzung as ts
    import pruef_zeilen as pz

    ordner = ticket(welt, datei="code.py", inhalt="x = 1\n")
    gelesen = []
    echt = pz.audit_fund_abgleich

    def abgleich(kommentare, nr, text):
        inventar = pz.audit_inventar_lesen(kommentare[0]["body"], nr)
        assert inventar["abgeschlossen"]
        assert inventar["baum_vertrag"] == pz.AUDIT_BAUM_VERTRAG
        assert inventar["quellen"]["code-review"]["fund_ids"] == []
        gelesen.append(inventar)
        return echt(kommentare, nr, text)

    def kein_netz(*args):
        raise AssertionError("alte Vertragswelt darf keine Audit-Kommentare ueber gh lesen")

    monkeypatch.setattr(ts, "_gh", kein_netz)
    monkeypatch.setattr(pz, "audit_fund_abgleich", abgleich)
    kommentare = ts._audit_kommentare_lesen("42")
    assert ts._audit_funde_maengel(
        ordner, "42", "## Prüf-Funde\nkeine\n", kommentare) == []
    assert len(gelesen) == 1


# --- Beispiel 9 / A6: Probelauf zeigt den Papier-Mangel, ohne PR ---------------------------

def test_beispiel9_papier_mangel_exit2_ohne_pr_schreibt_nichts(welt):
    w = welt
    ordner = ticket(w)
    uebergabe(ordner).unlink()
    exclude = w["klon"] / ".git" / "info" / "exclude"
    exclude_vorher = exclude.read_text(encoding="utf-8")
    refs_vorher, head_vorher, trees_vorher = refs(w), git(ordner, "rev-parse", "HEAD").stdout, worktrees(w)

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "Uebergabe fehlt" in p.stdout + p.stderr
    assert str(uebergabe(ordner)) in p.stdout + p.stderr
    assert not uebergabe(ordner).exists()                     # nichts angelegt
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert not aufrufe(w, "pr", "create") and not aufrufe(w, "pr", "edit")
    assert not aufrufe(w, "pr", "comment") and not aufrufe(w, "issue", "comment")
    assert exclude.read_text(encoding="utf-8") == exclude_vorher
    assert git(ordner, "config", "branch.ticket/42-probe.ks-rebase", check=False).stdout.strip() == ""
    assert git(ordner, "rev-parse", "HEAD").stdout == head_vorher
    assert refs(w) == refs_vorher
    assert worktrees(w) == trees_vorher


def test_probelauf_startet_keine_integritaet_und_sammelt_den_uebergabe_mangel(welt):
    w = welt
    ordner = ticket(w)
    uebergabe(ordner).unlink()
    (ordner / "integrity_check.py").write_text("import sys\nprint(' Summe: 0 WARN, 1 FAIL')\nsys.exit(1)\n", encoding="utf-8")
    git(ordner, "add", "integrity_check.py")
    git(ordner, "commit", "-m", "Integritaet rot")

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "Uebergabe fehlt" in p.stdout
    assert "Integritaets-Pruefung" not in p.stdout       # E11-Folge: rot gemachter integrity_check.py bleibt ungestartet
    assert "Mangel gefunden: 1" in p.stderr
    assert gh_state(w)["prs"] == []


WARTET = [{"body": "Wartet auf Hans: Ziel-Abnahme", "createdAt": "2026-10-30T10:00:00Z"}]


def test_landung_wartet_auf_hans_zeigt_auswege_nicht_nicht_lesbar(welt):
    w = welt
    ticket(w)
    issue_setzen(w, comments=WARTET)

    p = tool(w, "landen", "42")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "wartet laut Text auf Hans" in p.stderr
    assert "Ausweg 1" in p.stderr and "Ausweg 2" in p.stderr
    assert "Ticket #42 nicht lesbar" not in p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert not aufrufe(w, "pr", "create")


def test_probelauf_wartet_auf_hans_zeigt_auswege_und_zaehlt_weitere_maengel(welt):
    w = welt
    ordner = ticket(w)
    issue_setzen(w, comments=WARTET)
    uebergabe(ordner).unlink()

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "Ausweg 1" in p.stderr and "Ausweg 2" in p.stderr
    assert "Ticket #42 nicht lesbar" not in p.stdout + p.stderr
    assert "Uebergabe fehlt" in p.stdout
    assert "Mangel gefunden: 2" in p.stderr
    assert gh_state(w)["prs"] == []


def test_probelauf_ohne_fetch_und_rebase_laesst_head_und_zaehler_stehen(welt):
    w = welt
    ordner = ticket(w)
    origin_main_aendern(w, "c.txt", "c\n")                     # main ist weiter; kein Rebase im Probelauf
    head_vorher = git(ordner, "rev-parse", "HEAD").stdout
    origin_vorher = git(ordner, "rev-parse", "origin/main").stdout

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 0, p.stdout + p.stderr
    assert "keine Maengel; keine Landungszusage, der Rebase fehlt" in p.stdout
    assert git(ordner, "rev-parse", "HEAD").stdout == head_vorher
    assert git(ordner, "rev-parse", "origin/main").stdout == origin_vorher
    assert git(ordner, "config", "branch.ticket/42-probe.ks-rebase", check=False).stdout.strip() == ""
    assert gh_state(w)["prs"] == []


def test_probelauf_laesst_offenen_pr_unveraendert(welt):
    w = welt
    ordner = ticket(w)
    offener_pr(w, body="Refs #42\n\nalter Text\n")
    uebergabe(ordner).unlink()
    vorher = gh_state(w)["prs"]

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 2, p.stdout + p.stderr
    assert gh_state(w)["prs"] == vorher
    assert not aufrufe(w, "pr", "create") and not aufrufe(w, "pr", "edit")
    assert not aufrufe(w, "pr", "comment") and not aufrufe(w, "issue", "comment")


def test_probelauf_und_beispiele_hans_go_schliessen_sich_aus(welt):
    w = welt
    ticket(w)
    # W-FD-4: start liest Marken/Zustand; nur der abgewiesene landen-Aufruf muss gh-frei bleiben.
    vorher = w["state"].read_bytes() if w["state"].exists() else None

    p = tool(w, "landen", "42", "--nur-pruefen", "--beispiele-hans-go", "Hans 2026-10-31: Ja")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "schliessen sich aus" in p.stderr
    assert (w["state"].read_bytes() if w["state"].exists() else None) == vorher  # kein gh-Aufruf hinzugefuegt


# --- U5-2: Testlisten-Pruefung (Funktion bleibt; `landen` startet sie seit GL-5 Landung 3 nicht mehr) -----

def test_landen_startet_keinen_testlisten_vergleich_und_legt_keinen_baum_an(welt):
    w = welt
    ordner = ticket(w)
    _test_entfernen(ordner, "Test ersetzt")                    # verschwundener Test ohne Abmeldung
    trees_vorher = worktrees(w)

    p = tool(w, "landen", "42", "--nur-pruefen")

    assert p.returncode == 0, p.stdout + p.stderr              # frueher Exit 2: der Vergleich laeuft in der Warteschlange
    assert "Testlisten-Pruefung" not in p.stdout + p.stderr
    assert "verschwunden ohne Abmeldung" not in p.stdout + p.stderr
    assert worktrees(w) == trees_vorher                       # kein Wegwerf-Baum entstanden
    assert gh_state(w)["prs"] == []


def test_testliste_filter_trifft_nicht_meldung_und_kein_baum(welt, monkeypatch, capsys):
    w = welt
    ordner = ticket(w)                                         # nur b.txt, keine Testaenderung
    trees_vorher = worktrees(w)
    ts = _inproc(w, monkeypatch)

    assert ts._testliste_pruefen(ordner) is None

    assert "Testlisten-Pruefung uebersprungen: Zweig entfernt, benennt und verschiebt keine Tests" in capsys.readouterr().out
    assert worktrees(w) == trees_vorher                       # kein Wegwerf-Baum entstanden


def _test_entfernen(ordner, commit_text):
    (ordner / "tests" / "test_welt_stamm.py").write_text(
        "def test_neu():\n    pass\n", encoding="utf-8")
    git(ordner, "add", "tests/test_welt_stamm.py")
    if isinstance(commit_text, tuple):
        git(ordner, "commit", *commit_text)
    else:
        git(ordner, "commit", "-m", commit_text)


def test_testliste_verschwundener_test_ohne_zeile_ist_mangel_baum_weg(welt, monkeypatch, capsys):
    w = welt
    ordner = ticket(w)
    _test_entfernen(ordner, "Test ersetzt")
    trees_vorher = worktrees(w)
    ts = _inproc(w, monkeypatch)

    mangel = ts._testliste_pruefen(ordner)

    assert mangel and "Testlisten-Pruefung" in mangel
    assert "verschwunden ohne Abmeldung" in capsys.readouterr().out
    assert worktrees(w) == trees_vorher                       # Baum auch im roten Fall weg


def test_testliste_mit_gueltiger_abmeldung_ist_gruen(welt, monkeypatch, capsys):
    w = welt
    ordner = ticket(w)
    _test_entfernen(ordner, ("-m", "Test ersetzt", "-m",
                             "Test-entfernt: tests/test_welt_stamm.py::test_ok | Probe"))
    trees_vorher = worktrees(w)
    ts = _inproc(w, monkeypatch)

    assert ts._testliste_pruefen(ordner) is None

    assert "Testlisten-Vergleich gruen" in capsys.readouterr().out
    assert worktrees(w) == trees_vorher


# --- U5-3: zweite Landung aus demselben Ordner ----------------------------------------------

def _erste_landung_und_zweig_loeschen(w, ordner, marke=None):
    if marke:
        issue_setzen(w, labels=[{"name": "wartet-auf-hans"}])
    else:
        issue_setzen(w, subIssues=unter("OPEN"))
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert len(gh_state(w)["prs"]) == 1
    git(w["origin"], "branch", "-D", "ticket/42-probe")


def _neuer_commit(ordner, name="c.txt"):
    (ordner / name).write_text("neu\n", encoding="utf-8")
    git(ordner, "add", name)
    git(ordner, "commit", "-m", "zweite Arbeit")


def test_zweite_landung_mit_neuem_commit_zwei_prs_beide_refs(welt):
    w = welt
    ordner = ticket(w)
    _erste_landung_und_zweig_loeschen(w, ordner)
    _neuer_commit(ordner)

    p = tool(w, "landen", "42")

    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert len(s["prs"]) == 2
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert s["prs"][1]["body"].startswith("Refs #42\n")


def test_zweite_landung_mit_marke_zwei_prs_beide_refs(welt):
    w = welt
    ordner = ticket(w)
    _erste_landung_und_zweig_loeschen(w, ordner, marke=True)
    _neuer_commit(ordner)

    p = tool(w, "landen", "42")

    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert len(s["prs"]) == 2
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert s["prs"][1]["body"].startswith("Refs #42\n")


# --- U5-5 / U5-6: Formblock und letzter Pflicht-Testlauf -----------------------

def _commit_datei(ordner, pfad, text):
    ziel = ordner / pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8")
    git(ordner, "add", pfad)
    git(ordner, "commit", "-m", "Probe " + pfad)


def _inproc(w, monkeypatch):
    from test_ticket_sitzung_l5 import _modul
    ts = _modul()
    monkeypatch.chdir(w["klon"])
    for k, v in w["env"].items():
        monkeypatch.setenv(k, v)
    # H6: Produkt laeuft ohne Stoppuhr; im Test alle Fremdprozesse wie Nachbar-Helfer absichern.
    run = ts.subprocess.run

    def begrenzt(*a, **kw):
        kw.setdefault("timeout", 300)     # Quelle: tool()-Helfer, Hänger ergibt roten Test
        if "input" not in kw:
            kw.setdefault("stdin", ts.subprocess.DEVNULL)
        return run(*a, **kw)

    monkeypatch.setattr(ts.subprocess, "run", begrenzt)
    # P-B'7b: Wie tool(): Produkt-Attrappen sind hier Testdaten fuer andere
    # Landetore, keine versehentliche Werkzeug-Lieferung nach kalter-stern.
    main = ts.main

    def mit_werkzeug_grund(argv):
        if argv[0] == "landen":
            argv = [*argv, "--werkzeug-in-kalter-stern",
                    "Bestands-Pruefwelt prueft Landetore mit Produkt-Attrappen"]
        return main(argv)

    monkeypatch.setattr(ts, "main", mit_werkzeug_grund)
    return ts


def test_ohne_testlauf_probelauf_mit_auswahl_landung_faehrt_ihn(welt):
    # V1: echte CLI-Gegenprobe mit rotem Test, der lokal nicht ausgefuehrt wird.
    w = welt
    ordner = ticket(w)
    _commit_datei(ordner, "tests/test_rot.py", "def test_rot():\n    assert False\n")
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in p.stdout
    assert "Pflicht-Testlauf:" not in p.stdout
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Pflicht-Testlauf:" not in p.stdout
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in p.stdout


def test_ohne_testlauf_tests_schalter_ist_verboten(welt):
    ticket(welt)
    # W-FD-4: start liest Marken/Zustand; nur der abgewiesene landen-Aufruf muss gh-frei bleiben.
    vorher = welt["state"].read_bytes() if welt["state"].exists() else None
    p = tool(welt, "landen", "42", "--nur-pruefen", "--tests", "tests/test_welt_stamm.py")
    assert p.returncode == 2 and "schliessen sich aus" in p.stderr
    assert (welt["state"].read_bytes() if welt["state"].exists() else None) == vorher  # kein gh-Aufruf hinzugefuegt


def test_landen_startet_keinen_schrumpf_fenster_gitleaks_pruefer(welt, monkeypatch, capsys):
    # GL-5 Landung 3, Beispiel B3: Schrumpf-, Fenster- und gitleaks-Befund im PR; `landen --nur-pruefen` startet
    # keinen Prozess dieser drei Pruefer und endet ohne Formmangel (die Befunde zeigt `ks-vortest` am PR).
    w = welt
    _commit_datei(w["klon"], "probe.py", "pass\n" * 200)
    git(w["klon"], "push", "origin", "main")
    ordner = ticket(w)
    _commit_datei(ordner, "probe.py", "pass\n" * 80)                                   # Schrumpf-Verstoss
    _commit_datei(ordner, "neu.py", "import subprocess\nsubprocess.run(['x'])\n")      # Fenster-Verstoss
    w["env"]["KS_FAKE_LEAK_EXIT"] = "3"                                                 # gitleaks-Attrappe meldet einen Fund
    ts = _inproc(w, monkeypatch)

    def verboten(name):
        def aufruf(*a, **kw):
            raise AssertionError("`landen` ruft %s nicht mehr (GL-5 Landung 3, E10a)" % name)
        return aufruf

    for name in ("_formpruefungen", "_testliste_pruefen", "_gitleaks_pruefen"):
        monkeypatch.setattr(ts, name, verboten(name))
    gesucht = []
    echt_which = ts.shutil.which
    monkeypatch.setattr(ts.shutil, "which", lambda programm, *a, **kw: gesucht.append(programm) or echt_which(programm, *a, **kw))
    rc = ts.main(["landen", "42", "--nur-pruefen", "--worktrees-dir", str(w["wt"])])
    aus = capsys.readouterr()
    assert rc == 0, aus.out + aus.err
    text = aus.out + aus.err
    assert "gitleaks Fund" not in text and "Schrumpf-Pruefung" not in text and "Fenster" not in text
    assert "gitleaks" not in gesucht                    # nicht einmal gesucht, geschweige denn gestartet
    assert gh_state(w)["prs"] == []


def test_fremd_formblock_faehrt_weiter_gitleaks(welt):
    # Gegenstueck zu B3: die Fremd-Reihe ist unveraendert (Beispiele und gitleaks); Tests dazu in
    # tests/test_ticket_sitzung_fremd.py. Hier nur der Quelltext-Beleg, dass `landen` fuer das Bau-System
    # `_gitleaks_pruefen` nicht mehr ruft, der Fremd-Formblock aber schon.
    quelle = (WURZEL / "scripts" / "ticket_sitzung.py").read_text(encoding="utf-8")
    fremd = quelle[quelle.index("    def fremd_formblock():"):quelle.index("    def formblock():")]
    formblock = quelle[quelle.index("    def formblock():"):quelle.index("    yield from formblock()")]
    formblock = "\n".join(z for z in formblock.splitlines() if not z.strip().startswith("#"))   # Kommentare zaehlen nicht
    assert "_gitleaks_pruefen(" in fremd and "pflicht=True" in fremd
    assert "_gitleaks_pruefen" not in formblock and "_formpruefungen" not in formblock


@pytest.mark.parametrize("modus", ["fehlt", "programmfehler", "bericht_defekt"])
def test_gitleaks_nicht_geprueft_ist_laut_kein_mangel(welt, monkeypatch, capsys, modus, gitleaks_attrappe_ordner):
    # `_gitleaks_pruefen` (Fremd-Weg, Bau-System-Reihe der Vorgaenger) direkt: laut "nicht geprueft", kein Mangel.
    w = welt
    ordner = ticket(w)
    ts = _inproc(w, monkeypatch)
    if modus == "fehlt":
        monkeypatch.setattr(ts.shutil, "which", lambda name: None)
    elif modus == "programmfehler":
        monkeypatch.setenv("KS_FAKE_LEAK_EXIT", "1")
    else:
        monkeypatch.setenv("KS_FAKE_LEAK_EXIT", "3")
        fake = gitleaks_attrappe_ordner / "gitleaks.py"
        fake.write_text(fake.read_text(encoding="utf-8").replace("json.dumps([", "json.dumps({'falsch': [").replace(
            "'DARF_NICHT_ERSCHEINEN'}]))", "'DARF_NICHT_ERSCHEINEN'}]}))"), encoding="utf-8")
    stand = {}
    maengel = list(ts._gitleaks_pruefen(ordner, "origin/main..HEAD", stand))
    aus = capsys.readouterr()
    assert maengel == []
    assert "NICHT GEPRUEFT: gitleaks" in aus.out
    assert stand["nicht_geprueft"] == ["gitleaks"]
    assert "DARF_NICHT_ERSCHEINEN" not in aus.out + aus.err


def test_gitleaks_fund_redigiert(welt, monkeypatch):
    w = welt
    ordner = ticket(w)
    w["env"]["KS_FAKE_LEAK_EXIT"] = "3"
    ts = _inproc(w, monkeypatch)
    maengel = list(ts._gitleaks_pruefen(ordner, "origin/main..HEAD", {}))
    assert maengel == ["gitleaks Fund: probe.txt:7 (generic-api-key)"]
    assert "DARF_NICHT_ERSCHEINEN" not in " ".join(maengel)


def _grossdatei_config(ordner):
    _commit_datei(ordner, ".pre-commit-config.yaml",
                  "repos:\n- repo: lokal\n  hooks:\n  - id: check-added-large-files\n"
                  "    args: [--maxkb=500]\n    exclude: ^erlaubt[.]bin$\n")


def test_grossdatei_grenze_und_ausnahme_aus_config(welt, monkeypatch, capsys):
    w = welt
    ordner = ticket(w)
    _grossdatei_config(ordner)
    for name, groesse in (("grenze.bin", 500 * 1024), ("erlaubt.bin", 501 * 1024),
                          ("zu gross.bin", 500 * 1024 + 1)):
        _commit_datei(ordner, name, "x" * groesse)
    ts = _inproc(w, monkeypatch)
    maengel = list(ts._formpruefungen(ordner, {}))
    assert maengel == ["Grossdatei: zu gross.bin ueber 500 KB"]
    assert "Grenze 500 KB" in capsys.readouterr().out


def test_grossdatei_falscher_exclude_ist_laut_nicht_geprueft_kein_traceback(welt, monkeypatch, capsys):
    # Audit #756: ein ungueltiger exclude-Ausdruck wirft re.error und darf die
    # Pruefreihe nicht abreissen - laut "nicht geprueft", Maengel bleiben sichtbar.
    w = welt
    ordner = ticket(w)
    _commit_datei(ordner, ".pre-commit-config.yaml",
                  "repos:\n- repo: lokal\n  hooks:\n  - id: check-added-large-files\n"
                  "    args: [--maxkb=500]\n    exclude: '['\n")
    ts = _inproc(w, monkeypatch)
    stand = {}
    maengel = list(ts._formpruefungen(ordner, stand))
    aus = capsys.readouterr()
    assert maengel == []
    assert "NICHT GEPRUEFT: Grossdatei - Konfiguration/yaml nicht lesbar (error)" in aus.out
    assert "Grossdatei" in stand["nicht_geprueft"]
    assert "Traceback" not in aus.out + aus.err


def test_waechter_befund_aus_echtem_skript(welt, monkeypatch):
    w = welt
    ordner = ticket(w)
    # Der echte Waechter verankert REPO_ROOT an seinem Ort. Keine Attrappe seiner Pruefung.
    shutil.copy(WURZEL / "scripts/testgate_klassen.py", ordner / "scripts/testgate_klassen.py")
    git(ordner, "add", "scripts/testgate_klassen.py")
    git(ordner, "commit", "-m", "Waechter")
    ts = _inproc(w, monkeypatch)
    maengel = list(ts._formpruefungen(ordner, {}))
    assert any("Testlisten-Waechter nicht bestanden" in m for m in maengel), maengel


def test_schrumpf_im_formblock_ohne_index_aenderung(welt, monkeypatch):
    w = welt
    _commit_datei(w["klon"], "probe.py", "pass\n" * 200)
    git(w["klon"], "push", "origin", "main")
    ordner = ticket(w)
    _commit_datei(ordner, "probe.py", "pass\n" * 80)
    vorher = git(ordner, "ls-files", "--stage").stdout
    ts = _inproc(w, monkeypatch)
    maengel = list(ts._formpruefungen(ordner, {}))
    assert any("Schrumpf-Pruefung nicht bestanden" in m and "200 auf 80" in m for m in maengel)
    assert git(ordner, "ls-files", "--stage").stdout == vorher


def test_landung_formblock_sammelt_vor_fetch_rebase_und_tests(welt, monkeypatch, capsys):
    w = welt
    # Die Check-Konfiguration liegt auf main: der Ticket-Diff bleibt Papier,
    # damit der Werkzeug-Halt keinen eigenen Fetch vor dem Formblock braucht.
    _grossdatei_config(w["klon"])
    git(w["klon"], "push", "origin", "main")
    ordner = ticket(w)
    _commit_datei(ordner, "gross.bin", "x" * (500 * 1024 + 1))          # seit GL-5 Landung 3 kein Mangel in `landen`
    uebergabe(ordner).write_text("## Was und warum\nleer\n", encoding="utf-8")
    origin_main_aendern(w, "c.txt", "main weiter\n")
    vorher = (git(ordner, "rev-parse", "HEAD").stdout, refs(w),
              git(ordner, "rev-parse", "origin/main").stdout)
    ts = _inproc(w, monkeypatch)
    echt_git = ts.git
    befehle = []

    def beobachtet(*a, **kw):
        befehle.append(a)
        return echt_git(*a, **kw)

    monkeypatch.setattr(ts, "git", beobachtet)
    ausgaben = []
    for extra in (["--nur-pruefen"], []):
        rc = ts.main(["landen", "42", "--worktrees-dir", str(w["wt"]), *extra])
        aus = capsys.readouterr()
        assert rc == 2, aus.out + aus.err
        text = aus.out + aus.err
        assert "leere Pflicht-Abschnitte" in text and "Grossdatei" not in text
        ausgaben.append([z for z in text.splitlines() if z.startswith(("ABBRUCH: Uebergabe", "Grossdatei:"))])
        assert "Pflicht-Testlauf:" not in text
    assert ausgaben[0] == ausgaben[1]
    assert not any(a[0] in ("fetch", "rebase") for a in befehle)
    assert vorher == (git(ordner, "rev-parse", "HEAD").stdout, refs(w),
                      git(ordner, "rev-parse", "origin/main").stdout)
    assert git(ordner, "config", "branch.ticket/42-probe.ks-rebase", check=False).stdout == ""
    assert gh_state(w)["prs"] == []


@pytest.mark.parametrize("nochmal_rebase", [False, True])
def test_reihenfolge_konflikt_folgelauf_formblock_nur_bei_neuem_rebase_doppelt(
        welt, monkeypatch, capsys, nochmal_rebase):
    w = welt
    ordner = ticket(w, datei="a.txt", inhalt="ticket\n")
    # Reine Papier-Datei: geprueft wird die Formblock-/Rebase-Reihenfolge,
    # nicht die Testauswahl; Produkt-Dateien wuerden vorab selbst fetchen.
    _commit_datei(ordner, "papier_gruen.txt", "gruen\n")
    origin_main_aendern(w, "a.txt", "main\n")
    ts = _inproc(w, monkeypatch)
    argv = ["landen", "42", "--worktrees-dir", str(w["wt"])]
    assert ts.main(argv) == 2
    assert git(ordner, "config", "branch.ticket/42-probe.ks-konflikt").stdout.strip() == "1"
    aus = capsys.readouterr()
    assert "Rebase auf origin/main hat Konflikte" in aus.err and "Pflicht-Testlauf:" not in aus.out
    (ordner / "a.txt").write_text("geloest\n", encoding="utf-8")
    git(ordner, "add", "a.txt")
    git(ordner, "rebase", "--continue")
    if nochmal_rebase:
        origin_main_aendern(w, "c.txt", "weiter\n")
    ereignisse = []
    echt_git = ts.git
    echt_form = ts._beispiele_pruefen              # Sitzungs-Formblock (Beispiel-Vergleich, einmal je Formblock)
    echt_tests = ts._tests_laufen

    def git_spur(*a, **kw):
        if a[0] in ("fetch", "rebase"):
            ereignisse.append(a[0])
        return echt_git(*a, **kw)

    def form_spur(*a, **kw):
        ereignisse.append("form")
        return echt_form(*a, **kw)

    def test_spur(*a):
        ereignisse.append("tests")
        return echt_tests(*a)

    monkeypatch.setattr(ts, "git", git_spur)
    monkeypatch.setattr(ts, "_beispiele_pruefen", form_spur)
    monkeypatch.setattr(ts, "_tests_laufen", test_spur)
    rc = ts.main(argv)
    aus = capsys.readouterr()
    assert rc == 0, aus.out + aus.err
    assert ereignisse == (["form", "fetch", "rebase", "form"] if nochmal_rebase
                           else ["form", "fetch"])
    assert "Testlisten-Pruefung" not in aus.out                         # seit GL-5 Landung 3 kein Vergleich in `landen`
    assert aus.out.index("Vortest läuft als GitHub-Prüfung ks-vortest") < aus.out.index("[landen]")
    assert git(ordner, "config", "branch.ticket/42-probe.ks-konflikt", check=False).stdout == ""


@pytest.mark.parametrize("halt", ["test_rot", "konflikt"])
def test_hans_go_kein_kommentar_vor_gruenem_testlauf(welt, monkeypatch, capsys, halt):
    import test_ticket_sitzung_l5 as l5
    w = welt
    l5._ersetzter_block(w)
    ordner = w["wt"] / "42"
    _commit_datei(ordner, "tests/test_gruen.py", "def test_gruen():\n    assert False\n")
    _commit_datei(ordner, "a.txt", "ticket\n")
    origin_main_aendern(w, "a.txt", "main\n")
    ts = _inproc(w, monkeypatch)
    kommentare = []
    testlaeufe = []
    echte_tests = ts._tests_laufen

    def tests_spur(*args):
        ok = echte_tests(*args)
        testlaeufe.append(ok)
        return ok

    monkeypatch.setattr(ts, "_tests_laufen", tests_spur)

    def kommentar(*args):
        # W1a: seit dem Bau schreibt `landen` nach der Landung zusaetzlich die
        # LANDE-TELEMETRIE-Zeile ueber `_gh`; die Reihenfolge-Bedingung dieses Tests
        # gilt dem Hans-Go-Vermerk (Praefix "BEISPIEL-VERGLEICH HANS-ABNAHME: ").
        if args[3:4] == ("--body",) and str(args[4]).startswith("BEISPIEL-VERGLEICH HANS-ABNAHME: "):
            aus = capsys.readouterr()
            assert "Vortest läuft als GitHub-Prüfung ks-vortest" in aus.out
            assert not testlaeufe
            kommentare.append(args)
        return ""

    monkeypatch.setattr(ts, "_gh", kommentar)
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)      # Board-Abgleich (#970) ist hier nicht Gegenstand
    argv = ["landen", "42", "--worktrees-dir", str(w["wt"]), "--beispiele-hans-go", l5.HANS]
    assert ts.main(argv) == 2
    capsys.readouterr()
    assert kommentare == []
    (ordner / "a.txt").write_text("geloest\n", encoding="utf-8")
    git(ordner, "add", "a.txt")
    git(ordner, "rebase", "--continue")
    rc = ts.main(argv)
    aus = capsys.readouterr()
    assert rc == 0, aus.out + aus.err
    assert len(kommentare) == 1 and kommentare[0][:3] == ("issue", "comment", "42")


def test_zweite_landung_ohne_neuen_commit_kein_zweiter_pr(welt):
    w = welt
    ordner = ticket(w)
    _erste_landung_und_zweig_loeschen(w, ordner)

    p = tool(w, "landen", "42")

    assert p.returncode == 0, p.stdout + p.stderr
    assert "schon auf origin/main" in p.stdout
    assert len(gh_state(w)["prs"]) == 1


# --- GL-5c: Kern-Test laeuft nicht mehr lokal ----------------

@pytest.mark.parametrize("extra", [["--nur-pruefen"], []])
def test_kerntest_agents_geaendert_und_rot_ist_mangel_kein_pr(welt, monkeypatch, capsys, extra):
    w = welt
    ordner = ticket(w)
    _commit_datei(ordner, "AGENTS.md", "# Kern\naenderung\n")
    ts = _inproc(w, monkeypatch)
    gefahren = []
    monkeypatch.setattr(ts, "_tests_laufen", lambda o, t: gefahren.append(list(t)) or False)
    rc = ts.main(["landen", "42", "--worktrees-dir", str(w["wt"]), *extra])
    aus = capsys.readouterr()
    assert rc == 0, aus.out + aus.err
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in aus.out
    assert gefahren == []


def test_kerntest_agents_unveraendert_laeuft_nicht(welt, monkeypatch, capsys):
    w = welt
    ticket(w)
    ts = _inproc(w, monkeypatch)
    gefahren = []
    monkeypatch.setattr(ts, "_tests_laufen", lambda *a: gefahren.append(a))
    rc = ts.main(["landen", "42", "--worktrees-dir", str(w["wt"]), "--nur-pruefen"])
    assert rc == 0
    assert not gefahren
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in capsys.readouterr().out


def test_kerntest_agents_geaendert_und_gruen_ist_kein_mangel(welt, monkeypatch, capsys):
    w = welt
    ordner = ticket(w)
    _commit_datei(ordner, "AGENTS.md", "# Kern\naenderung\n")
    ts = _inproc(w, monkeypatch)
    gefahren = []
    monkeypatch.setattr(ts, "_tests_laufen", lambda *a: gefahren.append(a))
    rc = ts.main(["landen", "42", "--worktrees-dir", str(w["wt"]), "--nur-pruefen"])
    assert rc == 0
    assert not gefahren
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in capsys.readouterr().out


# --- Ticket #3043: "gelandet" nur mit belegtem Landestand ----------------------------------

def _leeres_ticket(w):
    p = tool(w, "start", "42", "--kurz", "probe")
    assert p.returncode == 0, p.stderr
    return w["wt"] / "42"


def _kein_pr_aufruf(w):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    assert s["merges"] == [] and not [c for c in s["calls"] if c[:2] == ["pr", "create"]]


@pytest.mark.parametrize("extra", [[], ["--nur-pruefen"]])
def test_3043_ungetrackte_datei_ohne_commit_bricht_ab_und_nennt_sie(welt, extra):
    w = welt
    ordner = _leeres_ticket(w)
    (ordner / "papier").mkdir()
    (ordner / "papier" / "M\u00fcller.md").write_text("neu\n", encoding="utf-8")

    p = tool(w, "landen", "42", *extra)

    assert p.returncode != 0, p.stdout + p.stderr
    assert "uncommittete Aenderungen" in p.stderr and ".gitignore" in p.stderr
    assert '?? "papier/M\\303\\274ller.md"' in p.stderr          # Datei genannt, ASCII
    assert "LANDED" not in p.stdout + p.stderr
    _kein_pr_aufruf(w)


def test_3043_ignorierte_datei_blockiert_nicht(welt):
    w = welt
    ordner = ticket(w)
    (ordner / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    git(ordner, "add", ".gitignore")
    git(ordner, "commit", "-m", "ignore")
    (ordner / "abfall.tmp").write_text("x\n", encoding="utf-8")
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "LANDED" in p.stdout


@pytest.mark.parametrize("main_weiter", [False, True])
def test_3043_leerer_zweig_ohne_gemergten_pr_ist_nicht_gelandet(welt, main_weiter):
    w = welt
    _leeres_ticket(w)
    if main_weiter:
        origin_main_aendern(w, "c.txt", "c\n")

    p = tool(w, "landen", "42")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "nichts zu landen" in p.stderr
    assert "LANDED" not in p.stdout + p.stderr
    _kein_pr_aufruf(w)


@pytest.mark.parametrize("main_weiter", [False, True])
def test_3043_erneutes_landen_nach_merge_bleibt_gelandet(welt, main_weiter):
    w = welt
    ordner = ticket(w)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    kopf = git(ordner, "rev-parse", "HEAD").stdout
    if main_weiter:
        origin_main_aendern(w, "c.txt", "c\n")

    for _ in range(2):                              # zweiter und dritter Lauf
        p = tool(w, "landen", "42")
        assert p.returncode == 0, p.stdout + p.stderr
        assert "LANDED" in p.stdout
        assert git(ordner, "rev-parse", "HEAD").stdout == kopf
    s = gh_state(w)
    assert len(s["prs"]) == 1 and s["merges"] == [1]


def test_3043_gemergter_pr_mit_anderem_kopf_belegt_nichts(welt):
    w = welt
    ordner = ticket(w)
    assert tool(w, "landen", "42").returncode == 0
    origin_main_aendern(w, "c.txt", "c\n")
    git(ordner, "fetch", "origin")
    git(ordner, "reset", "--hard", "origin/main")   # leerer Zweig, Kopf nicht der PR-Kopf

    p = tool(w, "landen", "42")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "nichts zu landen" in p.stderr and "kein gemergter PR mit Kopf" in p.stderr
    assert "LANDED" not in p.stdout + p.stderr


@pytest.mark.parametrize("extra", [[], ["--nur-pruefen"]])
def test_3043_uebergabe_ohne_exclude_eintrag_blockiert_nicht(welt, extra):
    w = welt
    ordner = ticket(w)                              # aelterer Ordner: Uebergabe ohne exclude-Zeile
    exclude = w["klon"] / ".git" / "info" / "exclude"
    ohne = [z for z in exclude.read_text(encoding="utf-8").splitlines() if z != "/Uebergabe.md"]
    exclude.write_text("\n".join(ohne) + "\n", encoding="utf-8")
    assert "?? Uebergabe.md" in git(ordner, "status", "--porcelain").stdout

    p = tool(w, "landen", "42", *extra)

    assert p.returncode == 0, p.stdout + p.stderr
    assert "uncommittete" not in p.stdout + p.stderr
    eingetragen = "/Uebergabe.md" in exclude.read_text(encoding="utf-8").splitlines()
    assert eingetragen is (not extra)               # der Probelauf schreibt info/exclude nie


def test_3043_pr_lesefehler_laesst_den_kopf_stehen(welt):
    w = welt
    ordner = ticket(w)
    assert tool(w, "landen", "42").returncode == 0
    kopf = git(ordner, "rev-parse", "HEAD").stdout
    origin_main_aendern(w, "c.txt", "c\n")

    def lesefehler(an):
        s = gh_state(w)
        s["pr_view_fehler"] = an
        w["state"].write_text(json.dumps(s), encoding="utf-8")

    lesefehler(True)
    p = tool(w, "landen", "42")

    assert p.returncode == 2, p.stdout + p.stderr
    assert "PR-Stand nicht lesbar" in p.stderr and "kein Rebase" in p.stderr
    assert "LANDED" not in p.stdout + p.stderr
    assert git(ordner, "rev-parse", "HEAD").stdout == kopf

    lesefehler(False)                               # gh antwortet wieder
    p = tool(w, "landen", "42")

    assert p.returncode == 0, p.stdout + p.stderr
    assert "LANDED" in p.stdout
    assert git(ordner, "rev-parse", "HEAD").stdout == kopf
