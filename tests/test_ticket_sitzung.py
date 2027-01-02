# GL-5 Landung 3 (#2683): entfallen 7 test_l2b_* (Papier-Vorab-Haltepunkte) - E10b: landen ruft _papier_pruefen nicht mehr, ersetzt durch _landen_ohne_papier_vorab-Tests.
"""Tests ticket_sitzung.py (SYS-SCHLANK-01 W3): start-Positionsargument, Dirty-Schutz, landen fehlt."""
import ast
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_schlank_w3_beispiele as _beispiele
import test_schlank_w3_landen as _landen
from _im_prozess import Vorlage, im_prozess
from _ort_hilfe import frisch, ohne_orte
from _pr_gh_fake import _pr_antwort, _pr_seiten  # noqa: F401  (prozessfrei geteilt mit test_worker_vorschlaege)
from test_schlank_w3_beispiele import SKRIPT, git, ts_argv
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


def _netz_repo_gh(attrappe, repo):
    # V7: B'7.3(e) bindet Issue-Abrufe an TICKET_REPO; alte E1Gh-Attrappe ohne Repo-Syntax weiterverwenden,
    # aber jeden Issue-Aufruf vor dem Abstreifen ausdruecklich auf die richtige Bindung pruefen.
    def gebunden(*args):
        if args[0] == "issue":
            assert args[-2:] == ("--repo", repo)
            args = args[:-2]
        return attrappe(*args)
    return gebunden


def test_netz_meldet_geschlossen_mit_marke_laut(monkeypatch, capsys, wartet_marke_frei):
    # T-E1-7: 143 Alttickets, nur Zahl und hoechstens zehn Nummern; keinerlei Schreiben.
    from test_wartet_marke import E1Gh, E1_AB, e1_ticket
    import wartet_marke as wm
    ts = _modul()
    gh = E1Gh([e1_ticket(nr, closed="2026-12-18T00:00:00Z") for nr in range(1, 144)])
    monkeypatch.setattr(wm, "NETZ_AB", E1_AB, raising=False)
    monkeypatch.setattr(ts, "_gh", _netz_repo_gh(gh, ts.TICKET_REPO))
    ts._wartet_abgleich()
    ausgabe = capsys.readouterr()
    assert "143" in ausgabe.err and "Altbestand" in ausgabe.err
    assert len(re.findall(r"#\d+", ausgabe.err)) == 10
    assert not gh.edits
    assert [a[:2] for a in gh.aufrufe] == [("api", "graphql"), ("issue", "list")]


@pytest.mark.parametrize("wieder_offen", [False, True])
def test_netz_nimmt_nachzuegler_ab_stichtag_ab_aelteres_nie(monkeypatch, capsys, wartet_marke_frei,
                                                        wieder_offen):
    # T-E1-8/9: kein Deckel bei elf Nachzueglern, frischer Zustand vor jedem Schreiben.
    from test_wartet_marke import E1Gh, E1_AB, e1_ticket
    import wartet_marke as wm
    ts = _modul()
    tickets = [e1_ticket(nr, labels=("laeuft",)) for nr in range(1, 12)]
    tickets.append(e1_ticket(99, closed="2026-12-18T00:00:00Z"))
    gh = E1Gh(tickets, wieder_offen=wieder_offen)
    monkeypatch.setattr(wm, "NETZ_AB", E1_AB, raising=False)
    monkeypatch.setattr(ts, "_gh", _netz_repo_gh(gh, ts.TICKET_REPO))
    ts._wartet_abgleich()
    ausgabe = capsys.readouterr().err
    assert len(gh.edits) == (0 if wieder_offen else 11)
    assert all(a[2] != "99" for a in gh.aufrufe if a[:2] == ("issue", "view"))
    for nr in range(1, 12):
        if not wieder_offen:
            assert f"#{nr} geschlossen, Marke laeuft abgenommen" in ausgabe
            ansichten = [a for a in gh.aufrufe if a[:3] == ("issue", "view", str(nr))]
            assert len(ansichten) == 2 and ansichten[-1][-1] == "labels"
    assert "Altbestand" in ausgabe and "#99" in ausgabe


@pytest.fixture
def r17_landen(umgebung, monkeypatch, capsys):
    """E8: echter cmd-Lese-/Formweg und Git; externe Nachbarn schon gruen.

    V4: PR-Transport und unabhaengige Formtore sind nicht Gegenstand dieses Tests.
    """
    import datetime as datum
    import docwacht_bauplan_waechter as dw
    import tempo_ableitung
    import welle_merge as wm
    from test_docwacht_r17_park_datum import HEUTE, _datei, _park

    ts = _modul()
    repo = umgebung["klon"]
    git(repo, "checkout", "-b", "ticket/42-r17")
    aufrufe = []
    fehler = []

    class Uhr(datum.date):
        @classmethod
        def today(cls):
            return HEUTE

    monkeypatch.setattr(dw, "datetime", SimpleNamespace(date=Uhr, timedelta=datum.timedelta))
    monkeypatch.setattr(dw, "_R17_MESSUNG", None)

    def abstand(heute=None):
        aufrufe.append(heute)
        assert heute == HEUTE
        if fehler:
            raise RuntimeError("Testmessfehler")
        return 15, "Testmessung"

    monkeypatch.setattr(tempo_ableitung, "abstand_grenze", abstand)
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: repo)
    monkeypatch.setattr(ts, "_ist_ks_bau_ordner", lambda *a: False)

    def lage(_wm, _ordner, _nr, stand):
        # #5625: die neuen Bauplaene dieser Welt brauchen einen Kontra-Kommentar.
        import pruef_zeilen as pz
        paare = [(p.relative_to(repo).as_posix(), pz.inhalt_hash(p.read_text(encoding="utf-8")))
                 for p in repo.rglob("BAUPLAN_*.md")]
        stand["kommentare"] = [{"url": "https://github.com/o/r/issues/42#issuecomment-1", "body":
            pz.baue_kommentar(station="kontra", pruef_kennung="k1", fingerabdruck="a" * 64,
                              plan_paare=paare, urteile=[("claude/m", "GO")], fundstelle="k.log",
                              einwaende=[], fuellstand="10 % · test")}] if paare else []
        return False, 0

    monkeypatch.setattr(ts, "_ticket_lage", lage)
    # #3236 E9.4: R17 prueft Park-Hinweise, nicht den Audit-Transport.
    # Nur die Netzgrenze ersetzen; der echte Fund-Abgleich bleibt aktiv.
    # #3236 Runde 12: Auch der R17-Fall ohne Plan baut neu.py. Die externe
    # Audit-Antwort muss daher den aktuellen Testbau belegen, nicht entfallen.
    monkeypatch.setattr(ts, "_audit_kommentare_lesen",
                        lambda nr: [_e9_testbau_kommentar(ts, repo, nr)])
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a: (
        "## Prüf-Funde\nkeine Funde\n", None))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **k: (0, "ok"))
    monkeypatch.setattr(ts, "_papiere_form", lambda *a: iter(()))
    monkeypatch.setattr(ts, "_offene_marken_maengel", lambda *a: [])
    monkeypatch.setattr(ts, "_landen_vermerke", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_ersatz_landen", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_papiere_landen", lambda *a: None)
    monkeypatch.setattr(ts, "_abschluss_baustein",
                        lambda nr, stand, *a: stand.update(abschluss_baustein="ohne Bau-Huelle"))
    monkeypatch.setattr(ts, "_landen_sichtung", lambda *a, **k: None)
    monkeypatch.setattr(ts, "_praxis_nach_landung", lambda *a: None)
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: None)
    monkeypatch.setattr(ts, "_halte_zeilen_text", lambda *a: "")
    monkeypatch.setattr(ts, "_offene_prs_nachziehen", lambda *a: 0)
    monkeypatch.setattr(ts, "_hauptordner", lambda *a: repo)
    monkeypatch.setattr(ts, "_issue_kommentar", lambda *a, **k: None)
    monkeypatch.setattr(ts, "_folge_uebersehen_schreiben", lambda *a: None)
    monkeypatch.setattr(ts, "_merge_nachlese", lambda *a: None)
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: SimpleNamespace(
        status="LANDED", message="gelandet", pr="17"))
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("kein Netz"))

    def vorbereiten(bauplan=True, messfehler=False):
        if bauplan:
            _datei(repo, _park("2027-03-18"), _park("2027-04-18"))
        else:
            (repo / "neu.py").write_text("x = 1\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "R17 Test")
        if messfehler:
            fehler.append(True)

    def laufen(nur_pruefen=False):
        # P-B'7b: R17-Wegwerf-Welt baut bei bauplan=False neu.py; begruendeter Ausweg,
        # damit weiterhin der Park-Hinweis (nicht das Werkzeug-Tor) geprueft wird.
        args = SimpleNamespace(nr="42", beispiele_hans_go=None, nur_pruefen=nur_pruefen, worktrees_dir=None,
                               tests=None, papier=False,
                               werkzeug_in_kalter_stern="Wegwerf-Welt prueft Park-Hinweise")
        rc = ts.cmd_landen(args)
        return rc, capsys.readouterr().out

    return SimpleNamespace(ts=ts, vorbereiten=vorbereiten, laufen=laufen, aufrufe=aufrufe)


@pytest.mark.parametrize("status,nur_pruefen,erwarteter_rc,schreibt", [
    ("LANDED", False, 0, True),
    ("NACHZUG_OFFEN", False, 4, True),
    ("LANDED", True, 0, False),
    ("INDETERMINATE", False, 3, False),
    ("BLOCKED", False, 2, False),
])
def test_fund_einordnungen_nur_nach_echter_landung(
        r17_landen, umgebung, monkeypatch, status, nur_pruefen, erwarteter_rc, schreibt,
        capsys):
    """W-AR-5: Inventar -> Abgleich -> cmd_landen -> Schreibgrenze.

    Nachbar: test_landen_nur_pruefen_zeigt_park_hinweis hat keine Funde;
    test_landen_schreibt_je_einwand_einen_wert treibt nur den Schreibbaustein.
    Nur dieser Test faengt den fehlenden/zu fruehen Aufruf in cmd_landen.
    Rueckverfolgung: Bauplan von Ticket #3639, W-AR-5, Beispiel 1:
    "wenn gelandet wird". V4: r17_landen ersetzt unabhaengige Formtore und
    PR-Transport; Fund-Abgleich und Landungs-Schutz bleiben echt.
    """
    import langfuse_bewertung as lb
    import welle_merge as wm

    welt = r17_landen
    repo = umgebung["klon"]
    welt.vorbereiten(bauplan=False)
    daten = _e9_inventar("testbau", ("cr-testbau-abcdef0-1",))
    daten.update(ticket="42", bereich=["."], baum=welt.ts._audit_baum(repo, ["."]))
    monkeypatch.setattr(welt.ts, "_audit_kommentare_lesen",
                        lambda nr: [{"body": _e9_kommentar(daten), "id": 123}])
    uebergabe = "## Prüf-Funde\ncode-review · cr-testbau-abcdef0-1 · A · behoben in abcdef0\n"
    monkeypatch.setattr(welt.ts, "_uebergabe_lesen", lambda *a: (uebergabe, None))
    monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: wm.PrLandung(
        status=status, message="Test-Landestatus", pr="17"))
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    aufrufe = []
    monkeypatch.setattr(lb, "schreibe_fund_einordnungen",
                        lambda funde, nr, ordner: aufrufe.append((funde, nr, ordner)))

    # P-B'7b: neu.py bleibt fuer den Testbau-/Inventar-Abgleich noetig; Ausweg der Testwelt.
    args = SimpleNamespace(nr="42", beispiele_hans_go=None, nur_pruefen=nur_pruefen, worktrees_dir=None,
                           tests=None, papier=False,
                           werkzeug_in_kalter_stern="W-AR-5-Wegwerf-Welt prueft Fund-Einordnungen")
    rc = welt.ts.cmd_landen(args)
    ausgabe = capsys.readouterr()

    assert rc == erwarteter_rc, ausgabe
    if schreibt:
        assert aufrufe == [([
            {"quelle": "code-review", "fund_id": "cr-testbau-abcdef0-1", "einordnung": "A",
             "inventar": daten, "quell_daten": daten["quellen"]["code-review"]}
        ], "42", repo)]
    else:
        assert aufrufe == []


def _b76_git(repo, *args):
    """Kleine lokale Git-Welt; bestehende 120-s-Haengergrenze, kein Netz."""
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())


@pytest.fixture
def b76_landen(r17_landen, umgebung, monkeypatch, capsys):
    """P-B'7b: echter Formblock/Git/Telemetrie, Netz und fremde Tore ersetzt.

    H/F/N pruefen Park-Hinweise, nicht die Antragsdateien. Kein echter gh-Aufruf.
    """
    ts, repo = r17_landen.ts, umgebung["klon"]
    # Die Sortierliste gehoert zur gelandeten Git-Welt, nicht zum Runner.
    regel_pfad = "config/ks_bau_sortierung.json"
    ziel = repo / regel_pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes((SKRIPTE.parent / regel_pfad).read_bytes())
    _b76_git(repo, "add", regel_pfad)
    _b76_git(repo, "commit", "-qm", "Sortierliste der Testwelt")
    _b76_git(repo, "push", "origin", "HEAD:main")
    kommentare, eingereiht, git_aufrufe = [], [], []
    echt_git = ts.git

    def git_spur(*args, **kw):
        git_aufrufe.append(args)
        return echt_git(*args, **kw)

    monkeypatch.setattr(ts, "git", git_spur)
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    monkeypatch.setattr(ts, "_audit_funde_maengel", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_landen_park_hinweis", lambda *a: [])
    monkeypatch.setattr(ts, "_zustand_landen", lambda *a: ["ZUSTAND: Test"])
    monkeypatch.setattr(ts, "_issue_kommentar", lambda nr, text, **kw: kommentare.append(text))
    monkeypatch.setattr(ts, "_pr_landen_mit_vortest", lambda *a, **k: (
        eingereiht.append((a, k)) or SimpleNamespace(status="LANDED", message="Test", pr="17")))

    def commit(dateien):
        for name, inhalt in dateien.items():
            p = repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(inhalt, encoding="utf-8")
        _b76_git(repo, "add", "-A")
        _b76_git(repo, "commit", "-qm", "Test-Antrag")

    def laufen(nur=False, grund=None, cli=False):
        if cli:
            try:
                rc = ts.main(["landen", "42", "--werkzeug-in-kalter-stern", grund])
            except SystemExit as exc:
                rc = exc.code
        else:
            args = SimpleNamespace(nr="42", beispiele_hans_go=None, nur_pruefen=nur, worktrees_dir=None,
                                   tests=None, papier=False)
            if grund is not None:
                args.werkzeug_in_kalter_stern = grund
            rc = ts.cmd_landen(args)
        aus = capsys.readouterr()
        return rc, aus.out + aus.err

    return SimpleNamespace(ts=ts, repo=repo, commit=commit, laufen=laufen,
                           kommentare=kommentare, eingereiht=eingereiht, git=git_aufrufe)


def test_t7_117_werkzeug_haelt_vor_rebase_und_einreihen(b76_landen):
    # Naechster H: nur dieser Test faengt den fehlenden Halt samt voller Liste.
    w = b76_landen
    namen = ["scripts/neu.py", "scripts/ä datei.py"]
    w.commit(dict.fromkeys(namen, "x = 1\n"))
    rc, text = w.laufen()
    assert rc == 2, text
    assert "2 Dateien" in text and all(n in text for n in namen)
    assert "Werkzeug gehört nach `ks-bau`" in text
    assert "aus dem Antrag nehmen" in text and "--werkzeug-in-kalter-stern" in text
    assert ("Unerwartet? Zuerst den Zweig mit `git rebase origin/main` "
            "auf den heutigen Stand setzen.") in text
    assert not w.eingereiht and not w.kommentare
    assert not any(a[0] == "rebase" for a in w.git)


def test_t7_118_ausweg_mit_grund_im_antrag(b76_landen, monkeypatch):
    # Fund 4/6/8: Grund vor dem Einreihen sichern, Telemetrie unveraendert.
    # U+2028 prueft Zeilentrenner im Dateinamen auch unter Windows.
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n", "scripts/zeile\u2028neu.py": "x = 2\n"})
    rc, text = w.laufen(grund="Rueckbau\u2028LANDE-TELEMETRIE: falsch\r\nbelegt", cli=True)
    assert rc == 0, text
    assert len(w.eingereiht) == len(w.kommentare) == 1
    antrag = w.eingereiht[0][1]["text"]
    assert "## Werkzeug in kalter-stern\n" in antrag
    assert "Grund: Rueckbau LANDE-TELEMETRIE: falsch belegt" in antrag.splitlines()
    assert "- scripts/neu.py" in antrag.splitlines()
    assert "- scripts/zeile neu.py" in antrag.splitlines()
    assert "WERKZEUG-IN-KALTER-STERN: 2 Dateien · Grund: Rueckbau" in text
    assert w.kommentare[0].splitlines()[-1] == "ZUSTAND: Test"
    assert len(w.kommentare[0].splitlines()) == 2
    assert "WERKZEUG-IN-KALTER-STERN" not in w.kommentare[0]

    # Git-Ausgabe als Systemgrenze: '<' ist unter Windows kein Dateiname.
    echt = w.ts.git

    def html_name(*a, **kw):
        ergebnis = echt(*a, **kw)
        if a[0] == "diff" and "--no-renames" in a:
            ergebnis.stdout = ergebnis.stdout.replace("scripts/neu.py", "scripts/<!--neu.py")
        return ergebnis

    monkeypatch.setattr(w.ts, "git", html_name)
    rc, text = w.laufen(grund="Rueckbau <!-- sichtbar")
    assert rc == 0, text
    antrag = w.eingereiht[-1][1]["text"]
    assert "Grund: Rueckbau &lt;!-- sichtbar" in antrag.splitlines()
    assert "- scripts/&lt;!--neu.py" in antrag.splitlines()
    assert "<!--" not in antrag.split("## Werkzeug in kalter-stern\n", 1)[1]


def test_t7_119_papier_und_werkstatt_ohne_werkzeug_meldung(b76_landen):
    # Naechster H: bereits einsortierte Werkstatt; T7-130 sortiert erst im Antrag.
    w = b76_landen
    regel_pfad = "config/ks_bau_sortierung.json"
    regeln = json.loads((w.repo / regel_pfad).read_text(encoding="utf-8"))
    name = "tests/test_ks_umzugs_probe_werkstatt.py"
    regeln["einzeln"].append({"pfad": name, "seite": "papier", "art": "werkstatt",
                              "grund": "Werkstatt-Test der Testwelt"})
    w.commit({regel_pfad: json.dumps(regeln)})
    _b76_git(w.repo, "push", "origin", "HEAD:main")
    w.commit({f"{_REL_VORHABEN}/test.md": "Papier\n", name: "# Werkstatt\n"})
    rc, text = w.laufen()
    assert rc == 0, text
    assert "Werkzeug" not in text and "WERKZEUG-IN-KALTER-STERN" not in text
    assert len(w.eingereiht) == 1


def test_b76_option_ohne_produkt_ohne_wirkung(b76_landen):
    w = b76_landen
    w.commit({f"{_REL_VORHABEN}/test.md": "Papier\n"})
    rc, text = w.laufen(grund="nicht gebraucht")
    assert rc == 0 and "Option ohne Wirkung" in text
    assert all("WERKZEUG-IN-KALTER-STERN" not in k for k in w.kommentare)


def test_t7_120_loeschung_frei_umbenennung_neuer_name(b76_landen):
    # Naechster H: echte Git-Loeschung/Umbenennung mit unveraendertem Inhalt.
    w = b76_landen
    w.commit({"scripts/alt.py": "x = 1\n"})
    _b76_git(w.repo, "push", "origin", "HEAD:main")
    _b76_git(w.repo, "rm", "scripts/alt.py")
    _b76_git(w.repo, "commit", "-qm", "Loeschung")
    rc, text = w.laufen()
    assert rc == 0 and "Werkzeug" not in text, text
    _b76_git(w.repo, "reset", "--hard", "origin/main")
    _b76_git(w.repo, "mv", "scripts/alt.py", "scripts/neu.py")
    _b76_git(w.repo, "commit", "-qm", "Umbenennung")
    w.eingereiht.clear()
    w.git.clear()
    rc, text = w.laufen()
    assert rc == 2 and "scripts/neu.py" in text, text
    assert "scripts/alt.py" not in text
    assert not w.eingereiht and not any(a[0] == "rebase" for a in w.git)


@pytest.mark.parametrize("grund", [None, "Rueckbau <!-- belegt"])
@pytest.mark.parametrize("fehler", ["sortierliste", "diff", "systemexit", "fetch"])
def test_t7_121_unlesbar_hinweis_landet_weiter(b76_landen, monkeypatch, fehler, grund):
    # Naechster F: reale Sortier-/Git-Grenze; kein verschluckter Fehler/Fehlhalt.
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n"})
    if fehler == "sortierliste":
        lesen = Path.read_text

        def kaputt(p, *a, **kw):
            if p.name == "ks_bau_sortierung.json":
                raise OSError("Test-Lesefehler →\nweitere\r\n\tUrsache")
            return lesen(p, *a, **kw)

        monkeypatch.setattr(Path, "read_text", kaputt)
    else:
        echt = w.ts.git
        einmal = []

        def kaputt(*a, **kw):
            # Nur die Dateiliste der Werkzeug-Pruefung (`--name-only`); die Ziel-Karten-Pruefung liest `--name-status`.
            trifft = (a[0] == "diff" and "--name-only" in a and "--no-renames" in a) if fehler != "fetch" else (
                a[0] == "fetch")
            if trifft and (not einmal or (grund is not None and fehler != "fetch")):
                einmal.append(True)
                if fehler == "systemexit":
                    raise SystemExit("Test-Gitfehler →\nweitere\r\n\tUrsache")
                raise OSError("Test-Gitfehler →\nweitere\r\n\tUrsache")
            return echt(*a, **kw)

        monkeypatch.setattr(w.ts, "git", kaputt)
    rc, text = w.laufen(grund=grund)
    if grund is not None:
        assert rc == 0, text
        assert len(w.eingereiht) == 1
        antrag = w.eingereiht[0][1]["text"]
        assert "## Werkzeug in kalter-stern\nGrund: Rueckbau &lt;!-- belegt" in antrag
        if fehler == "fetch":
            assert "- scripts/neu.py" in antrag
        else:
            ursache = "Test-Lesefehler" if fehler == "sortierliste" else "Test-Gitfehler"
            assert "Dateiliste nicht ermittelbar: " + ursache + " →" in antrag
            assert ("Dateiliste nicht ermittelbar: " + ursache + " → weitere Ursache") in antrag.splitlines()
            assert "Werkzeug-Prüfung nicht möglich:" in text
    elif fehler == "fetch":
        # Fund 3: lesbarer Produkt-Befund bleibt bei Abruf-Fehler bindend.
        assert rc == 2, text
        assert "gegen lokales origin/main, Abruf gescheitert: Test-Gitfehler" in text
        assert "scripts/neu.py" in text
        assert not w.eingereiht and not w.kommentare
        assert not any(a[0] == "rebase" for a in w.git)
    else:
        assert rc == 0, text
        assert "Werkzeug-Prüfung nicht möglich:" in text and "Test-" in text
        assert len(w.eingereiht) == 1
    text.encode("cp1252")


def test_t7_123_nur_pruefen_lokal_mangel_ohne_schreiben(b76_landen):
    # Naechster N: Werkzeug-Mangel bei veralteter lokaler Basis, ohne fetch.
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n"})
    vorher = _b76_git(w.repo, "rev-parse", "HEAD").stdout
    rc, text = w.laufen(nur=True)
    assert rc == 2 and "scripts/neu.py" in text, text
    assert "gegen lokales origin/main" in text
    rc, text = w.laufen(nur=True, grund="Rueckbau, fixes #4610")
    assert rc == 2 and "schliessende Ticket-Referenz" in text, text
    assert not w.eingereiht and not w.kommentare
    assert not any(a[0] in ("fetch", "rebase", "push", "commit") or
                   (a[0] == "config" and a[1] != "--get") for a in w.git)
    assert _b76_git(w.repo, "rev-parse", "HEAD").stdout == vorher
    assert not _b76_git(w.repo, "status", "--porcelain").stdout


def test_t7_124_fremd_ohne_pruefung_option_abgelehnt(b76_landen, monkeypatch):
    # Naechster H: Werkzeug-Pfad im echten Fremd-Formzweig, Ausweg unzulaessig.
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n"})
    ziel = SimpleNamespace(rolle="werkstueck", projekt="test", ordner=w.repo, steuer=w.repo)
    monkeypatch.setattr(w.ts, "_landeziel", lambda *a, **k: ziel)
    monkeypatch.setattr(w.ts, "_projekt_repo_erreichbar", lambda *a: None)
    monkeypatch.setattr(w.ts, "_bau_repo", lambda: "test/werkstatt")
    monkeypatch.setattr(w.ts, "_repo_von", lambda *a: "test/produkt")
    monkeypatch.setattr(w.ts, "_gitleaks_pruefen", lambda *a, **k: iter(()))
    monkeypatch.setattr(w.ts, "_nach_landen", lambda *a: 0)
    monkeypatch.setattr(w.ts, "_fremd_tests", lambda *a: None)
    rc, text = w.laufen()
    assert rc == 0 and "Werkzeug" not in text, text
    assert len(w.eingereiht) == 1
    w.eingereiht.clear()
    rc, text = w.laufen(grund="Fremd-Ausweg", cli=True)
    assert rc == 2, text
    assert not w.eingereiht


def test_t7_129_frisch_gelandetes_produkt_keine_falsche_sperre(b76_landen, tmp_path):
    # Naechster H: nur dieser Fall faengt den Halt gegen veraltetes origin/main.
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n"})
    produkt = _b76_git(w.repo, "rev-parse", "HEAD").stdout.strip()
    lokal_alt = _b76_git(w.repo, "rev-parse", "origin/main").stdout.strip()
    # Zweiter lokaler Klon spielt echtes remote-main vor, ohne lokale Ref nachzuziehen.
    remote = tmp_path / "anderer"
    _b76_git(tmp_path, "clone", str(w.repo), str(remote))
    _b76_git(remote, "remote", "set-url", "origin", str(w.repo.parent / "origin.git"))
    _b76_git(remote, "push", "origin", "HEAD:main")
    assert _b76_git(w.repo, "rev-parse", "origin/main").stdout.strip() == lokal_alt
    w.commit({f"{_REL_VORHABEN}/test.md": "nur Papier\n"})
    rc, text = w.laufen()
    assert rc == 0 and "Werkzeug" not in text, text
    assert len(w.eingereiht) == 1
    assert _b76_git(w.repo, "rev-parse", "origin/main").stdout.strip() == produkt


def test_t7_130_neue_werkstatt_mit_sortiereintrag_ohne_halt(b76_landen):
    # Fund 7; T7-119 hat nur eine bereits einsortierte Werkstatt-Datei.
    w = b76_landen
    regel_pfad = "config/ks_bau_sortierung.json"
    regeln = json.loads((w.ts.SKRIPTE.parent / regel_pfad).read_text(encoding="utf-8"))
    name = "tests/test_neu_werkstatt.py"
    regeln["einzeln"].append({"pfad": name, "seite": "papier", "grund": "Werkstatt-Test"})
    w.commit({name: "# Werkstatt\n", regel_pfad: json.dumps(regeln)})
    rc, text = w.laufen()
    assert rc == 0 and "Werkzeug" not in text, text
    assert len(w.eingereiht) == 1
    assert "## Werkzeug in kalter-stern" not in w.eingereiht[0][1]["text"]


def test_t7_131_gleicher_inhalt_anderer_commit_plus_papier(b76_landen, tmp_path):
    # Fund 6; T7-129 hat denselben SHA, hier ist nur der Dateiinhalt gleich.
    w = b76_landen
    remote = tmp_path / "anderer"
    _b76_git(tmp_path, "clone", str(w.repo.parent / "origin.git"), str(remote))
    w.commit({"scripts/neu.py": "x = 1\n"})
    produkt = _b76_git(w.repo, "rev-parse", "HEAD").stdout.strip()
    p = remote / "scripts/neu.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x = 1\n", encoding="utf-8")
    _b76_git(remote, "add", "-A")
    _b76_git(remote, "commit", "-qm", "Anderer Commit, gleicher Inhalt")
    assert _b76_git(remote, "rev-parse", "HEAD").stdout.strip() != produkt
    _b76_git(remote, "push", "origin", "HEAD:main")
    w.commit({f"{_REL_VORHABEN}/test.md": "nur Papier\n"})
    rc, text = w.laufen()
    assert rc == 0 and "Werkzeug" not in text, text
    assert len(w.eingereiht) == 1
    assert "## Werkzeug in kalter-stern" not in w.eingereiht[0][1]["text"]


def test_b76_leerer_grund_exit_2_vor_jedem_schreiben(b76_landen):
    w = b76_landen
    w.commit({"scripts/neu.py": "x = 1\n"})
    rc, text = w.laufen(grund=" \r\n\t ", cli=True)
    assert rc == 2 and "nicht leer" in text
    assert not w.eingereiht and not w.kommentare and not w.git


@pytest.fixture
def u6c_landen(b76_landen, tmp_path, monkeypatch):
    """Echter Landeweg und zwei lokale Repos; kein Netz, keine fremden Tore."""
    w = b76_landen
    namen = ["docs/worker/u6c-a.md", "docs/worker/u6c-neu.md",
             "docs/worker/u6c-fehlt.md", "docs/worker/u6c-loesch.md",
             "docs/worker/u6c-zeitplan.md"]
    regel_pfad = "config/ks_bau_sortierung.json"
    regeln = json.loads((w.repo / regel_pfad).read_text(encoding="utf-8"))
    regeln["einzeln"].extend(
        {"pfad": n, "seite": "papier", "art": "umzug_offen" if i < 4 else "werkstatt",
         "grund": "U6c-Testwelt"} for i, n in enumerate(namen))
    w.commit({regel_pfad: json.dumps(regeln), **dict.fromkeys(namen, "alt\n")})
    _b76_git(w.repo, "push", "origin", "HEAD:main")
    werkzeug = tmp_path / "werkzeug"
    _b76_git(tmp_path, "clone", str(w.repo), str(werkzeug))
    # Gegenprobe: Arbeitsbaumdatei allein zaehlt nicht als origin/main-Bestand.
    (werkzeug / namen[2]).unlink()
    _b76_git(werkzeug, "add", "-A")
    _b76_git(werkzeug, "commit", "-qm", "Werkzeug ohne fehlt")
    _b76_git(werkzeug, "update-ref", "refs/remotes/origin/main", "HEAD")
    (werkzeug / namen[2]).write_text("nur Arbeitsbaum\n", encoding="utf-8")
    # Die neue Datei existiert in ks-bau, nicht in der Antragsbasis.
    (w.repo / namen[1]).unlink()
    _b76_git(w.repo, "add", "-A")
    _b76_git(w.repo, "commit", "-qm", "Antragsbasis ohne neu")
    _b76_git(w.repo, "push", "origin", "HEAD:main")
    monkeypatch.setattr(w.ts, "SKRIPTE", werkzeug / "scripts")
    return w, namen


@pytest.mark.parametrize("nur,papier", [(False, False), (True, False), (True, True)])
def test_u6c_landen_umzug_hinweis_ohne_halt(u6c_landen, monkeypatch, capsys, nur, papier):
    # Verhalten 1/2/4: fehlender Hinweis und versehentlicher Landungs-Halt.
    w, namen = u6c_landen
    w.commit(dict.fromkeys(namen[:2], "neu\n"))
    if papier:
        monkeypatch.setattr(w.ts, "_ist_ks_bau_ordner", lambda *a: True)
        monkeypatch.setattr(w.ts, "papier_ordner_von", lambda *a: w.repo)
        monkeypatch.setattr(w.ts, "_seitenstand", lambda *a, **k: "OFFEN")
        rc = w.ts.cmd_landen(SimpleNamespace(nr="42", beispiele_hans_go=None,
                                             nur_pruefen=nur, tests=None, papier=True,
                                             worktrees_dir=str(w.repo.parent / "steuer-ordner")))
        aus = capsys.readouterr()
        text = aus.out + aus.err
    else:
        rc, text = w.laufen(nur=nur)
    assert rc == 0, text
    assert "Die Datei gibt es auch in `ks-bau`" in text
    assert all("- " + n in text.splitlines() for n in namen[:2])
    assert "text_ort: werkzeug" in text and "wirkt nur die Fassung dort" in text
    assert "auch dort landen" in text and "@@{NAME}" in text
    ordner = w.repo.as_posix()
    assert ('`python scripts/worker_werte.py gleichlauf --werkstatt "%s" '
            '--werte "%s/config/worker_werte_werkstatt.json" --stand HEAD`' % (ordner, ordner)) in text
    assert "im `ks-bau`-Ordner" in text
    assert "docs/tech/scripts/11ze_worker_werte.md" in text
    assert "nicht geprüft" not in text
    assert len(w.eingereiht) == (0 if nur else 1)
    hinweis = text.split("Die Datei gibt es auch", 1)[1]
    assert hinweis.splitlines()[3:5] == ["- " + n for n in namen[:2]]


def test_u6c_landen_andere_und_loeschung_ohne_hinweis(u6c_landen):
    # Verhalten 3: weder werkstatt noch fehlender Baum-Pfad noch reine Loeschung.
    w, namen = u6c_landen
    (w.repo / namen[3]).unlink()
    w.commit(dict.fromkeys([namen[2], namen[4]], "neu\n"))
    rc, text = w.laufen(nur=True)
    assert rc == 0, text
    assert "Die Datei gibt es auch" not in text and "Umzug-Hinweis" not in text


@pytest.mark.parametrize("fehler", ["diff", "ls-tree", "sortierung"])
def test_u6c_landen_nicht_pruefbar_haelt_nicht(u6c_landen, monkeypatch, fehler):
    # Verhalten 4: Git-/Lesefehler duerfen weder Mangel noch Exit aendern.
    w, namen = u6c_landen
    w.commit({namen[0]: "neu\n"})
    if fehler == "sortierung":
        (w.repo / "config/ks_bau_sortierung.json").write_bytes(b"\xff")
        _b76_git(w.repo, "add", "-A")
        _b76_git(w.repo, "commit", "-qm", "unlesbare Sortierliste")
    else:
        echt = w.ts.git

        def kaputt(*a, **kw):
            # Nur die Abfragen des Hinweises: die Lande-Sperre kontra (#5625) haelt bei eigenem Git-Fehler an.
            if a[0] == fehler and ("origin/main" in a if fehler == "ls-tree" else "--diff-filter=ACMRT" in a):
                return SimpleNamespace(returncode=1, stdout="", stderr="U6c-Gitfehler")
            return echt(*a, **kw)

        monkeypatch.setattr(w.ts, "git", kaputt)
    rc, text = w.laufen(nur=True)
    assert rc == 0, text
    zeilen = [z for z in text.splitlines() if "Umzug-Hinweis nicht geprüft:" in z]
    assert len(zeilen) == 1, text
    assert "U6c-Gitfehler" in zeilen[0] if fehler != "sortierung" else "codec" in zeilen[0]
    assert "0 Maengel" in text or "keine Maengel" in text


def test_landen_zeigt_park_hinweis_exit_unveraendert(r17_landen, monkeypatch):
    welt = r17_landen
    welt.vorbereiten()
    rc, text = welt.laufen()
    assert "R17" in text and "Vorschlag 2027-01-02" in text
    assert "R16" not in text and "R10" not in text
    assert len(welt.aufrufe) == 1
    monkeypatch.setattr(welt.ts, "_landen_park_hinweis", lambda *a, **k: [])
    ohne_rc, ohne_text = welt.laufen()
    assert rc == ohne_rc == 0
    assert "R17" not in ohne_text


def test_landen_park_messfehler_eine_zeile(r17_landen, monkeypatch):
    welt = r17_landen
    welt.vorbereiten(messfehler=True)
    rc, text = welt.laufen()
    assert text.count("Park-Datum nicht geprüft: Testmessfehler (ungemessen)") == 1
    assert len(welt.aufrufe) == 1
    monkeypatch.setattr(welt.ts, "_landen_park_hinweis", lambda *a, **k: [])
    assert rc == welt.laufen()[0] == 0


def test_landen_ohne_bauplan_kein_abstand_abruf(r17_landen):
    welt = r17_landen
    welt.vorbereiten(bauplan=False)
    rc, text = welt.laufen()
    assert rc == 0
    assert welt.aufrufe == []
    assert "R17" not in text and "Park-Datum" not in text


def test_landen_nur_pruefen_zeigt_park_hinweis(r17_landen):
    welt = r17_landen
    welt.vorbereiten()
    rc, text = welt.laufen(nur_pruefen=True)
    assert rc == 0
    assert "R17" in text and "Vorschlag 2027-01-02" in text
    assert len(welt.aufrufe) == 1

# Git-Welt `umgebung` (bare origin + Klon auf main, Sperrtafel) aus der Vorlage
# (SYS-TESTBAU-01 W-TESTBAU-LEICHT-1, Richtlinie V2): einmal je Test-Prozess mit dem
# Aufbau der Beispiel-Datei gebaut (`umgebung` aus test_schlank_w3_beispiele, dort
# unveraendert; hier ihre Funktion), je Test als Ordner-Kopie. Umgebogen werden
# origin-url und core.hooksPath in klon/.git/config.
VORLAGE_UMGEBUNG = Vorlage("w3_umgebung", _beispiele.umgebung.__wrapped__,
                           ["klon/.git/config"], 2)


@pytest.fixture(autouse=True)
def _sichtung_ohne_fremdmodell(monkeypatch):
    # Lande-Integration darf weder Backend noch echtes Modell ansprechen.
    import go_sichtung_lauf
    monkeypatch.setattr(go_sichtung_lauf, "sichten", lambda nr: None)


@pytest.fixture(autouse=True)
def _gegenprobe_protokoll_in_tmp(monkeypatch, tmp_path):
    # SYS-ANGEBOT-03: `lage --angebote` protokolliert jedes Urteil; nie in den echten `_runtime`-Ordner.
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "angebote_gegenprobe.log"))


@pytest.fixture(autouse=True)
def orca_zustand(monkeypatch):
    """E7.12f (ii): Orca-Zustand fuer `lage --angebote` ersetzen.

    Vorgabe: keine Ticket-Worktrees und nichts arbeitet - das Angebot bleibt wie bisher, ohne
    echten Orca-/Git-Aufruf. Tests setzen `ordner`, `arbeitet` (Pfad -> Liste oder Ausnahme),
    `worktree_fehler` und lesen `gefragt`."""
    import orca_ticket
    zustand = {"ordner": [], "arbeitet": {}, "worktree_fehler": None, "gefragt": []}

    def worktrees(naht, zeit=None, lesend=False):
        if zustand["worktree_fehler"] is not None:
            raise orca_ticket.Abbruch(zustand["worktree_fehler"])
        return [orca_ticket.Ziel(Path(p), z) for p, z in zustand["ordner"]]

    def arbeitende_sitzungen(naht, ordner, zeit=None):
        zustand["gefragt"].append(str(ordner))
        wert = zustand["arbeitet"].get(str(ordner))
        if isinstance(wert, BaseException):
            raise wert
        return list(wert or [])

    monkeypatch.setattr(orca_ticket, "worktrees", worktrees)
    monkeypatch.setattr(orca_ticket, "arbeitende_sitzungen", arbeitende_sitzungen)
    return zustand


@pytest.mark.parametrize("nur_pruefen", [False, True])
@pytest.mark.parametrize("fehler", [None, "backend", "programm"])
def test_e4b_lande_reihe_sichtung_nach_vermerken_nie_im_probelauf(
        monkeypatch, tmp_path, capsys, nur_pruefen, fehler):
    import go_sichtung_lauf as gs
    import befunde
    ts = _modul()
    _auditfreie_issue_http(monkeypatch, ts)
    events = []
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    monkeypatch.setattr(befunde, "AUSFALL", tmp_path / "ausfall.md")

    def sichten(nr):
        events.append("sichtung")
        assert nr == "1510"
        if fehler == "backend":
            raise gs.lb.spuren_backend.SpurenBackendFehler("Backend nicht erreichbar")
        if fehler == "programm":
            raise RuntimeError("Programmierfehler sichtbar")

    monkeypatch.setattr(gs, "sichten", sichten)
    # #3236 E9.4: diese Testwelt hat keinen Audit-Lauf; neues Pflichtfeld
    # ausfuellen, die vorhandenen Sichtungs-/Reihenfolge-Assertions bleiben.
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a: (
        "## Prüf-Funde\nentfällt, weil auditfreier Stand-Nachzug der Testwelt\n", None))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **kw: (0, "ok"))
    monkeypatch.setattr(ts, "_gitleaks_pruefen", lambda *a, **kw: iter(()))
    monkeypatch.setattr(ts, "git", lambda *a, **kw: SimpleNamespace(
        # #3236: codefreie Fake-Git-Welt; diff/ls-files liefern keine Quellen.
        returncode=0, stdout="" if a[0] in ("status", "diff", "ls-files")
        else str(tmp_path), stderr=""))
    monkeypatch.setattr(ts, "_konfig", lambda *a: "")
    monkeypatch.setattr(ts, "_landen_vermerke", lambda *a, **kw: events.append("vermerke") or [])
    monkeypatch.setattr(ts, "_fremd_tests", lambda *a: events.append("tests") or None)
    monkeypatch.setattr(ts, "_fremd_testbefehl", lambda *a: (["fake"], None))
    # Seit #3546: Feld `pruefung` hat mit _fremd_pruefart einen neuen Ersatzpunkt.
    monkeypatch.setattr(ts, "_fremd_pruefart", lambda *a: ("lokal", None))
    args = SimpleNamespace(beispiele_hans_go=None)
    stand = {"fremd": True, "lage_rc": 0, "kommentare": []}   # #3187: gelesen von `_ticket_lage`
    assert list(ts._pruefreihe(args, tmp_path, "ticket/1510-x", "1510", tmp_path,
                              stand, nur_pruefen=nur_pruefen)) == [ts.FORM_ENDE]
    assert events == (["vermerke"] if nur_pruefen else ["vermerke", "tests", "sichtung"])
    if fehler and not nur_pruefen:
        err = capsys.readouterr().err
        assert "[landen] Sichtung:" in err and "Landung laeuft weiter" in err
        assert "Traceback" in err


def test_e4b_sichtung_schreiben_false_liest_nichts(monkeypatch, tmp_path):
    import go_sichtung_lauf as gs
    monkeypatch.setattr(gs, "sichten", lambda *a: pytest.fail("kein Lesen im Probelauf"))
    assert _modul()._landen_sichtung("1510", tmp_path, schreiben=False) is None


@pytest.mark.parametrize("unsauber", [False, True])
@pytest.mark.parametrize("teil_ausfall", [False, True])
def test_e4b_rebase_vor_sichtung_akte_commit_und_alter_stand(
        umgebung, monkeypatch, tmp_path, unsauber, teil_ausfall):
    # Echter divergierter Git-Graph: alter Hinweis-Commit wird beim Rebase ersetzt.
    # V1: Git ist hier selbst der Pruefgegenstand, kein ersetzbarer CLI-Wrapper.
    import go_sichtung_lauf as gs
    import befunde
    ts = _modul()
    repo = umgebung["klon"]
    _auditfreie_issue_http(monkeypatch, ts)
    monkeypatch.setattr(befunde, "REPO", repo)
    monkeypatch.setattr(befunde, "AUSFALL", repo / f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md")
    git(repo, "checkout", "-b", "ticket/1510-x")
    (repo / "hinweis.md").write_text("alter Stand", encoding="utf-8")
    git(repo, "add", "hinweis.md")
    git(repo, "commit", "-m", "Hinweis-Stand")
    alt = git(repo, "rev-parse", "HEAD").stdout.strip()
    git(repo, "checkout", "main")
    (repo / "main-neu.txt").write_text("neues main", encoding="utf-8")
    git(repo, "add", "main-neu.txt")
    git(repo, "commit", "-m", "main weiter")
    git(repo, "push", "origin", "main")
    git(repo, "checkout", "ticket/1510-x")
    events = []
    echtes_git = ts.git

    def beobachtet(*a, **kw):
        if a[0] == "rebase":
            assert not git(repo, "status", "--porcelain").stdout.strip() or unsauber
            events.append("rebase")
        return echtes_git(*a, **kw)

    monkeypatch.setattr(ts, "git", beobachtet)
    # #3236 E9.4: dieselbe auditfreie Testwelt wie im Sichtungs-Reihentest.
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a: (
        "## Prüf-Funde\nentfällt, weil auditfreier Stand-Nachzug der Testwelt\n", None))
    monkeypatch.setattr(ts, "_integritaet_pruefen", lambda *a: (True, "ok"))     # ohne Produktions-Aufrufer (E11-Folge)
    monkeypatch.setattr(ts, "_papier_pruefen", lambda *a: ("ok", "ok"))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **kw: (0, "ok"))
    for name in ("_formpruefungen", "_papiere_form"):
        monkeypatch.setattr(ts, name, lambda *a, **kw: iter(()))

    def vermerke(*a, **kw):
        if unsauber:
            (repo / "hinweis.md").write_text("uncommittet", encoding="utf-8")
        return []

    monkeypatch.setattr(ts, "_landen_vermerke", vermerke)
    monkeypatch.setattr(ts, "_testliste_pruefen", lambda *a: None)
    monkeypatch.setattr(ts, "_betroffene_tests", lambda *a: ["tests/test_x.py"])
    monkeypatch.setattr(ts, "_tests_laufen", lambda *a: events.append("tests") or SimpleNamespace(gruen=True))
    monkeypatch.setattr(ts, "_landen_tests_wert", lambda *a: True)
    monkeypatch.setattr(ts, "_halt_labels", lambda *a: pytest.fail("kein Konflikt-Label bei unsauberem Baum"))
    akte = f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md"

    def sichten(nr):
        events.append("sichtung")
        assert git(repo, "rev-parse", "HEAD").stdout.strip() != alt
        assert not git(repo, "status", "--porcelain").stdout.strip()
        archiv = tmp_path / "alter-stand.tar"
        git(repo, "archive", "--format=tar", "--output=" + str(archiv), alt)
        with tarfile.open(archiv) as baum:
            assert baum.extractfile("hinweis.md").read() == b"alter Stand"
            assert "main-neu.txt" not in baum.getnames()
        pfad = repo / akte
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text("Ausfall der Sichtung\n", encoding="utf-8")
        if teil_ausfall:
            raise RuntimeError("nach Teilbefund")

    monkeypatch.setattr(gs, "sichten", sichten)
    args = SimpleNamespace(beispiele_hans_go=None, tests=None, worktrees_dir=None)
    stand = {"fremd": False, "lage_rc": 0, "kommentare": []}   # #3187: gelesen von `_ticket_lage`
    result = list(ts._pruefreihe(args, repo, "ticket/1510-x", "1510", repo, stand))
    if unsauber:
        assert events == ["rebase"]
        assert "unsauberem Arbeitsbaum" in result[-1]
        assert "Konflikte" not in result[-1]
        assert not ts._konfig(repo, "ticket/1510-x", "ks-konflikt")
    else:
        assert result == [ts.FORM_ENDE]
        assert events == ["rebase", "sichtung"]
        assert not git(repo, "status", "--porcelain").stdout.strip()
        assert git(repo, "log", "-1", "--format=%s").stdout.strip() == (
            "Ticket #1510: Pruefer-Ausfaelle der Sichtung, Refs #1510")
        assert git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.strip() == akte


@pytest.mark.parametrize("fremd", [False, True])
@pytest.mark.parametrize("vorher", [None, "unstaged", "staged", "untracked"])
def test_e4b_echter_ausfall_schreiber_sichert_nur_eigene_akte(
        umgebung, monkeypatch, tmp_path, capsys, fremd, vorher):
    # V1: Zwei echte Git-Repos pruefen die Grenze Werkstueck/Bau-System.
    import befunde
    import go_sichtung_lauf as gs
    ts = _modul()
    bau = umgebung["klon"]
    akte = bau / f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md"
    akte.parent.mkdir(parents=True, exist_ok=True)
    # Eigene Testdaten statt Kopie der echten Akte: eine kleine Sammel-Akte mit dem Bild-Katalog und
    # dem Tabellenkopf der Reihe, den der Schreiber braucht (Fall bleibt gleich).
    akte.write_text("# MEMO - Laeufe ohne verwertbares Ergebnis\n\n## Wie eintragen\n\n"
                    "Neue Eintraege liegen als Einzeldateien im Ordner `ausfaelle/` neben dieser Akte.\n\n"
                    "## Die bekannten Fehlerbilder\n\n"
                    "**A · Abbruch mitten in der Arbeit.** Probe-Bild.\n\n"
                    "## Die Reihe\n\n"
                    "| Datum | Set | Modell | Bild | Ausfallgrund wörtlich / Beleg |\n"
                    "|---|---|---|---|---|\n",
                    encoding="utf-8")
    git(bau, "add", ".")
    git(bau, "commit", "-m", "Akten-Basis")
    basis = git(bau, "rev-parse", "HEAD").stdout.strip()
    werk = tmp_path / "fremd"
    if fremd:
        werk.mkdir()
        git(werk, "init")
    else:
        werk = bau
    monkeypatch.setattr(befunde, "REPO", bau)
    monkeypatch.setattr(befunde, "AUSFALL", akte)
    # CLI-Validierung und Schreiben bleiben echt (Ticket #2019: die Zeile steht in einer neuen Einzeldatei).
    if vorher == "untracked":
        git(bau, "rm", "--cached", "--", str(akte))
        git(bau, "commit", "-m", "Akte unversioniert")
        basis = git(bau, "rev-parse", "HEAD").stdout.strip()
    elif vorher:
        akte.write_text(akte.read_text(encoding="utf-8") + "\nFremde Bearbeitung\n", encoding="utf-8")
        if vorher == "staged":
            git(bau, "add", "--", str(akte))
    original = akte.read_bytes()
    status = git(bau, "status", "--porcelain").stdout
    aufrufe = []

    def sichten(nr):
        aufrufe.append(nr)
        gs.ausfall_ablegen(nr, "test-modell", "test-lauf", "Test-Ausfall")
        raise RuntimeError("nach echtem Teilbefund")

    monkeypatch.setattr(gs, "sichten", sichten)
    ts._landen_sichtung("1510", werk)
    if vorher:
        assert not aufrufe
        assert akte.read_bytes() == original
        assert git(bau, "rev-parse", "HEAD").stdout.strip() == basis
        assert git(bau, "status", "--porcelain").stdout == status
        assert "bereits uncommittet" in capsys.readouterr().err
    else:
        assert aufrufe == ["1510"]
        einzel = list((akte.parent / "ausfaelle").glob("*.md"))
        assert len(einzel) == 1 and b"go_sichtung pruefung_id=test-lauf" in einzel[0].read_bytes()
        assert akte.read_bytes() == original  # Hauptdatei bleibt unberuehrt
        assert not git(bau, "status", "--porcelain").stdout.strip()
        assert git(bau, "log", "-1", "--format=%s").stdout.strip() == (
            "Ticket #1510: Pruefer-Ausfaelle der Sichtung, Refs #1510")
        geaendert = git(bau, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.split()
        assert geaendert == [f"{_REL_BEFUNDE}/ausfaelle/" + einzel[0].name]
    if fremd:
        assert not (werk / "docs").exists()
        assert not git(werk, "status", "--porcelain").stdout.strip()


@pytest.fixture
def umgebung(tmp_path, tmp_path_factory):
    return VORLAGE_UMGEBUNG.kopie(tmp_path_factory, tmp_path)


def _werkzeug_im_prozess(u, *argumente):
    """Wie `werkzeug` (test_schlank_w3_beispiele), aber im Test-Prozess (V1)."""
    env = dict(os.environ, KS_TAFEL_ROOT=str(u["tafel"]), PYTHONIOENCODING="utf-8")
    return im_prozess(SKRIPT, argumente, cwd=u["klon"], env=env, vorbereiten=_landen._gh_naht)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ticket_sitzung start/weg/landen ueber echte git-Worktrees, Zweige und Fake-gh; der Ablauf zwischen Ordnern und Zweigen ist der Pruefgegenstand",
    zustaendig="SYS-SCHLANK-01",
)


@pytest.fixture
def ts_welt(umgebung, monkeypatch):
    """(git-Welt, frisch geladenes `ticket_sitzung`) fuer Tests der aktiven Unterbefehle. E7.11d: der
    Legacy-`auf` ist abgehaengt; diese Tests bauen ihren Zustand selbst (`start`) und pruefen Marke/Board."""
    u = umgebung
    monkeypatch.chdir(u["klon"])
    return u, _modul()


def test_start_mit_positionsargument_kurz(umgebung):
    # Huellen-Test (V1): `start` als eigener Prozess ueber den Vorspann der Beispiel-Datei
    # (wie `werkzeug` dort, hier mit stdin=DEVNULL nach H6).
    u = umgebung
    env = dict(os.environ, KS_TAFEL_ROOT=str(u["tafel"]), PYTHONIOENCODING="utf-8")
    p = subprocess.run(ts_argv("start", "7", "mein-ding", "--worktrees-dir", str(u["wt"])),
                       cwd=str(u["klon"]), env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=120, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    assert git(u["wt"] / "7", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "ticket/7-mein-ding"


def test_landen_ohne_ordner_bricht_laut_ab(umgebung):
    u = umgebung
    p = _werkzeug_im_prozess(u, "landen", "99", "--worktrees-dir", str(u["wt"]))
    assert p.returncode != 0
    assert "Ordner fehlt" in p.stderr


# E7.11d Nacharbeit 2 (#2678): Faelle aktiver Funktionen aus dem Archiv
# (`<Archiv>/tests/test_ticket_sitzung_auf_weg_auszug.py`) zurueckgeholt, angepasst ohne `auf`/`weg`.
@pytest.mark.parametrize("titel,erwartet", [
    ("Äpfel & Öl", "aepfel-oel"),
    ("  --  ", "ticket"),
    ("a" * 50, "a" * 30),
    ("eins zwei drei vier fuenf sechs sieben", "eins-zwei-drei-vier-fuenf"),
])
def test_kurzname(titel, erwartet):
    assert _modul().kurzname(titel) == erwartet


def test_standard_basis_aus_gefundenem_hauptordner(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(SKRIPTE))
    import wurzeln

    hauptordner = tmp_path / "Bau_System"
    # Begruendung (V7, #3544 2.2-B2): die Vorgabe kommt aus wurzeln.systemorte(); die Naht der
    # gefundenen Lage heisst dort _BAU_SYSTEM_MAIN_ROOT. Zusicherung unveraendert.
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    monkeypatch.setattr(wurzeln, "_BAU_SYSTEM_MAIN_ROOT", str(hauptordner))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    spec = importlib.util.spec_from_file_location("ticket_sitzung_standard_test", SKRIPTE / "ticket_sitzung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)

    assert modul.basis(SimpleNamespace(worktrees_dir=None)) == tmp_path / "Bau_System.worktrees"


def test_fetch_einmal_vor_pruefung_und_anlage(umgebung, monkeypatch):
    """`start` holt genau einmal `fetch --prune`, bevor `worktree add` laeuft (der aktive Anlage-Kern)."""
    u = umgebung
    monkeypatch.chdir(u["klon"])
    ts = _modul()
    folge = []
    echt = ts.git

    def protokoll(*args, **kwargs):
        folge.append(args[:2])
        return echt(*args, **kwargs)

    def gh(*args):
        folge.append(args[:2])
        assert folge[0] == ("fetch", "--prune")
        assert ("rev-parse", "--verify") in folge
        return json.dumps({"number": 42, "title": "T", "body": "", "state": "OPEN", "url": "u/issues/42"})

    monkeypatch.setattr(ts, "git", protokoll)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "42", "t", "--worktrees-dir", str(u["wt"])]) == 0
    assert folge[0] == ("fetch", "--prune")
    assert folge.count(("fetch", "--prune")) == 1
    assert folge.index(("fetch", "--prune")) < folge.index(("worktree", "add"))


def test_start_nutzt_den_anlage_kern(ts_welt, monkeypatch):
    """`start` geht ueber `anlegen` (eine Quelle fuer Fetch/Pruefungen/Worktree-Anlage)."""
    u, ts = ts_welt
    aufrufe = []
    echt = ts.anlegen
    monkeypatch.setattr(ts, "anlegen", lambda *a, **k: (aufrufe.append(a[1]), echt(*a, **k))[1])
    gh = FakeGh(ts)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "6", "sechs", "--worktrees-dir", str(u["wt"])]) == 0
    assert aufrufe == ["6"]


@pytest.mark.parametrize("anfang, erwartet", [
    ("Mini:", None), ("Planer:", "planer"),
    ("Chef:", None), ("Manager:", "manager"),
    ("Ticket-Sitzung:", "ticket"),
])
def test_rolle_alt_und_neu_ticket_sitzung(tmp_path, anfang, erwartet):
    """E1e: Alt-Wert entfernt, Gegentest T2/T12: Bestandsdateien liefern keine Rolle."""
    ts = _modul()
    (tmp_path / "Auftrag.md").write_text("## Rolle\n%s Test\n" % anfang, encoding="utf-8")
    assert ts._rolle_lesen(tmp_path) == erwartet


def test_rollen_abschnitt_braucht_keine_rollen_datei():
    """W-WIEDEREINSTIEG-1: der Rollen-Abschnitt ist Text; keine Stelle liest `.opencode/agent/ks-steuer.md`."""
    wurzel = SKRIPTE.parent
    treffer = [str(p) for ordner in (wurzel / "scripts", wurzel / ".github") if ordner.is_dir()
               for p in ordner.rglob("*") if p.is_file() and p.suffix in (".py", ".yml", ".yaml", ".json", ".sh")
               and p.name != "ticket_sitzung.py"
               and "ks-steuer" in p.read_text(encoding="utf-8", errors="ignore")]
    assert treffer == []
    zeilen = [z for z in (wurzel / "scripts" / "ticket_sitzung.py").read_text(encoding="utf-8").splitlines()
              if "ks-steuer" in z]
    assert zeilen and all("Lies `.opencode/agent/ks-steuer.md` und `gh issue view %s --comments`." in z
                          or 'LESEPFLICHT = "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-steuer.md"' in z
                          for z in zeilen)


SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"


# Nachfolger von test_landen_gesperrt_fuer_ks_bau_ordner (B′2.4-Sperre): B′4.4 ersetzt die Sperre
# durch die Rollenwahl `_landeziel` (Ticket #4607; Verhalten in tests/test_wksbau6_b4_landung.py).
def test_landen_rolle_fuer_ks_bau_ordner(tmp_path, monkeypatch):
    """B'2.4/28 -> B'4 L1: echte Repo-Identitaet waehlt Code statt der alten Sperre.
    V7: Der Plan ersetzt ausdruecklich die B'2.4-Sperre; die Identitaetspruefung bleibt echt.
    """
    ts = _modul()
    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    def git(pfad, *args):
        return subprocess.run(["git", *args], cwd=str(pfad), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120, check=True,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    # Zeitgrenze 120 s: vorhandener Git-Helfer tests/test_schlank_w3_beispiele.py, H6.
    git(klon, "init", "-b", "main")
    git(klon, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "seed")
    ordner = tmp_path / "9102"
    git(klon, "worktree", "add", "-b", "ticket/9102-x", str(ordner))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path))
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("Rollenwahl liest kein gh"))
    assert ts._ist_ks_bau_ordner(ordner) is True
    for nur_pruefen in (False, True):
        args = SimpleNamespace(nr="9102", beispiele_hans_go=None, nur_pruefen=nur_pruefen,
                               tests=None, papier=False)
        ziel = ts._landeziel(args, "9102", ordner, {"projekt": None})
        assert (ziel.rolle, ziel.ordner, ziel.steuer, ziel.projekt) == ("code", ordner, ordner, "ks-bau")
    assert not (klon / ".git" / "FETCH_HEAD").exists()
    assert not (klon / ".git" / "rebase-merge").exists()
    fremd = tmp_path / "anderes"
    fremd.mkdir()
    git(fremd, "init", "-b", "main")
    assert ts._ist_ks_bau_ordner(fremd) is False
    assert ts._ist_ks_bau_ordner(tmp_path / "fehlt") is False
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "kein-klon"))
    assert ts._ist_ks_bau_ordner(ordner) is False


def _auditfreie_issue_http(monkeypatch, ts):
    """#3236 E9.4: nur HTTP ersetzen, Pagination und Formpruefung bleiben echt.

    Die alten Sichtungs-Tests hatten vor E9 keinen Issue-Leseweg. Ihre leere
    Testhistorie darf nicht vom echten Ticket oder API-Kontingent abhaengen.
    """
    def gh(*args):
        # #3236 E9.4 Runde 6: Header fuer dokumentierte Limit-Wartevorgaben;
        # Pagination und exakter HTTP-Endpunkt bleiben weiterhin Pflicht.
        assert args == ("api", "repos/%s/issues/1510/comments" % ts.TICKET_REPO,
                        "--paginate", "--slurp", "--include")
        return "[[]]"

    monkeypatch.setattr(ts, "_gh", gh)


def _modul():
    spec = importlib.util.spec_from_file_location("ticket_sitzung_auf_test", SKRIPTE / "ticket_sitzung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class FakeGh:
    """Ersetzt ts._gh: kein Netz. `fehler` -> laut Abbruch wie das echte _gh."""

    def __init__(self, ts, issue=None, create_url=None, fehler=None):
        self.ts, self.issue, self.create_url, self.fehler, self.aufrufe = ts, issue, create_url, fehler, []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if self.fehler:
            sys.exit("ABBRUCH: `gh %s` fehlgeschlagen: %s Nichts angelegt." % (" ".join(args[:2]), self.fehler))
        if args[:2] == ("issue", "view"):
            return json.dumps(self.issue)
        if args[:2] == ("issue", "create"):
            return self.create_url + "\n"
        if args[:2] == ("issue", "edit"):
            return ""
        if args[:2] == ("api", "graphql"):       # Board-Abgleich (#970): leeres Project, nichts zu setzen
            return board_leer(args)
        raise AssertionError(args)


def board_leer(args):
    """Antwort auf die Board-Abfragen des Abgleichs: Feld ohne Abweichung, keine Items. Kein Netz."""
    abfrage = next(a for a in args if a.startswith("query="))
    if "items(" in abfrage:
        return json.dumps({"data": {"organization": {"projectV2": {"items": {
            "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}})
    return json.dumps({"data": {"organization": {"projectV2": {"id": "P", "field": {
        "id": "F", "name": "Status", "options": []}}}}})


# --- Pflicht-Pruefung vor jeder Landung (W-TS-2) -----------------------------------------------

welt = _landen.welt
gh_state = _landen.gh_state
origin_main_aendern, landen_git = _landen.origin_main_aendern, _landen.git


def _e9_testbau_kommentar(ts, ordner, nr):
    """#3236: HTTP-Testantwort eines abgeschlossenen, fundfreien Test-Audits.

    Andere Tore sind hier der Pruefgegenstand; das echte Audit-Tor bleibt an.
    Nur die externe Inventar-Antwort wird passend zur Git-Testwelt geliefert.
    """
    daten = _e9_inventar("testbau", ())
    daten.update(ticket=str(nr), bereich=["."],
                 baum=ts._audit_baum(ordner, ["."]))
    return {"body": _e9_kommentar(daten), "id": 123}


def tool(w, *argumente, echt=False):
    # #3236 Runde 12: Die alten Landetests bauen auch Nicht-Markdown-Dateien.
    # Ihre bisherige auditfrei-Behauptung war falsch. Vor dem Landetest wird
    # jetzt ein fundfreier Audit-Beleg an der HTTP-Grenze bereitgestellt.
    # Keine Audit-Pruefung wird ersetzt; gezielte E9-Gegentests nutzen nicht tool().
    if argumente[0] == "landen":
        # P-B'7b: Bestand baut Pruefer-/Produkt-Attrappen. Expliziter Ausweg nur
        # dieser Wegwerf-Welt; alle bisherigen Assertions/Tore bleiben unveraendert.
        argumente = (*argumente, "--werkzeug-in-kalter-stern",
                     "Bestands-Landewelt prueft Landeweg mit Produkt-Attrappen")
        ordner = w["wt"] / argumente[1]
        pfad = ordner / "Uebergabe.md"
        text = pfad.read_text(encoding="utf-8")
        ausnahme = "entfällt, weil auditfreier Stand-Nachzug der Testwelt"
        if ausnahme in text:
            pfad.write_text(text.replace(ausnahme, "keine Funde"), encoding="utf-8")
        # Die gecachte Start-Fixture kann noch ohne angelegte Fake-GH-Datei
        # kommen; das sind exakt dessen drei initialen Listen.
        if w["state"].exists():
            stand = gh_state(w)
        else:
            stand = {"prs": [], "calls": [], "merges": []}
        stand["ticket_kommentare"] = [
            _e9_testbau_kommentar(_modul(), ordner, argumente[1])]
        w["state"].write_text(json.dumps(stand), encoding="utf-8")
    return _landen.tool(w, *argumente, echt=echt)


def ticket(*args, **kwargs):
    """#3236 E9.4: Ausgangspapier der bestehenden, auditfreien Testwelt migrieren.

    Nur die Fixture wird befuellt, bevor der Test beginnt. Absichtliche
    Papierfehler im Test und alle bisherigen Assertions bleiben wirksam.
    """
    ordner = _landen.ticket(*args, **kwargs)
    pfad = ordner / "Uebergabe.md"
    text = pfad.read_text(encoding="utf-8")
    text = text.replace("## Prüf-Funde\nkeine\n",
                        "## Prüf-Funde\nentfällt, weil auditfreier Stand-Nachzug der Testwelt\n", 1)
    pfad.write_text(text, encoding="utf-8")
    return ordner

_INTEGRITAET_GRUEN = "print(' Summe: 0 WARN, 0 FAIL')\n"
_INTEGRITAET_ROT = ("print('\\U0001F534 scripts/kaputt.py: Syntaxfehler Zeile 3')\n"
                    "print(' Summe: 0 WARN, 1 FAIL')\nraise SystemExit(1)\n")


@pytest.fixture
def pw(request):
    return request.getfixturevalue("welt")


def _integritaet(ordner, quelltext=_INTEGRITAET_GRUEN):
    """Checker und Platzhalter im Ticket committen: `landen` bricht an ungetrackten Dateien ab."""
    (ordner / "integrity_check.py").write_text(quelltext, encoding="utf-8")
    _w11b_pruefer(ordner)
    landen_git(ordner, "add", "integrity_check.py", "scripts")
    landen_git(ordner, "commit", "-m", "Pruefer im Ticket")


def _w11b_pruefer(ordner):
    """W11b: Platzhalter der zwei Vorab-Pruefer (Befund-Schutz, Docs-Erkennung `nur_docs=false`: kein
    Abbau-Lauf). Ihre echte Wirkung steht in tests/test_t2304_w11b_beispiele.py."""
    (ordner / "scripts").mkdir(exist_ok=True)
    (ordner / "scripts" / "befunde_schutz.py").write_text("print('befunde_schutz=entfaellt')\n", encoding="utf-8")
    (ordner / "scripts" / "ci_nur_docs.py").write_text("print('nur_docs=false')\n", encoding="utf-8")


def _test_dateien(ordner, test_ok):
    # Kein Listen-Eintrag noetig: test_foo laeuft automatisch (testgate_klassen.bau_auswahl,
    # Stamm-Testdatei kommt aus main der Welt-Fixture).
    (ordner / "scripts").mkdir(exist_ok=True)
    (ordner / "tests").mkdir(exist_ok=True)
    (ordner / "scripts" / "foo.py").write_text("X = 1\n", encoding="utf-8")
    (ordner / "tests" / "test_foo.py").write_text(
        "def test_f():\n    assert %s\n" % test_ok, encoding="utf-8")
    landen_git(ordner, "add", ".")
    landen_git(ordner, "commit", "-m", "foo")


def _keine_antraege(w):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "merges": []}
    return s["prs"] == [] and s["merges"] == []


def test_ts2_beispiel1_roter_test_kein_antrag_main_unveraendert(pw):
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "False")
    _integritaet(ordner)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in p.stdout
    assert "Pflicht-Testlauf:" not in p.stdout
    assert "nach Konfliktloesung" not in p.stdout
    assert gh_state(w)["merges"] == [1]


def test_ts2_beispiel2_gruen_und_sauber_erreicht_die_landung(pw):
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [1] and s["prs"][0]["body"].startswith("Refs #42\n")
    ausgabe = p.stdout
    assert "Pflicht-Testlauf:" not in ausgabe
    assert "Integritaets-Pruefung" not in ausgabe        # E11-Folge: die Integritaet laeuft im Vortest, nicht in `landen`
    assert ausgabe.index("Vortest läuft als GitHub-Prüfung ks-vortest") < ausgabe.index("[landen]")


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
@pytest.mark.parametrize("status, erwartet", [("LANDED", 0), ("NACHZUG_OFFEN", 4)])
def test_e710e_beispiel13_landen_refs_ohne_abschluss(tmp_path, monkeypatch, capsys,
                                                   stellung, status, erwartet):
    """Beispiel 13: echter cmd_landen samt PR-Text, nie Abschluss/Option.

    V4-Abweichung: Form-/Rebase-/Telemetrie-Nachbarn sind hier bereits gruen;
    geprueft wird die Abschluss-Verdrahtung, nicht deren unabhaengige Tore.
    GitHub/Dateisystem-Grenzen werden ersetzt; kein echtes Ticket wird geschlossen.
    """
    ts = _modul()
    import welle_merge as wm
    # B'2 E10 / V7: hermetischer Nicht-ks-bau-Fall; kein Zugriff auf den echten Klon.
    # Abschluss-/Refs-Erwartungen unveraendert, die neue Repo-Sperre prueft Test 28 mit echtem Git.
    (tmp_path / "ablage").mkdir()
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    texte = []
    geschlossen = []

    def verboten(*args, **kwargs):
        pytest.fail("Landen darf Abschluss weder lesen noch anbieten/protokollieren")

    monkeypatch.setattr(ts.halte_tafel, "stellung", lambda nr, key: (
        verboten() if key == "abschluss" else (stellung, "Tafel", [])))
    for name in ("_abschluss_lesen", "_abschluss_fuer_landung", "_abschluss_stellung",
                 "_abschluss_protokoll", "_abschluss_option"):
        monkeypatch.setattr(ts, name, verboten)
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: tmp_path)
    monkeypatch.setattr(ts, "_landeordner_pruefen", lambda *a: "ticket/42-test")
    monkeypatch.setattr(ts, "_ticket_lage", lambda *a: (True, 0))

    def pruefreihe(args, ordner, zweig, nr, steuer, stand, **kwargs):
        stand.update(konflikt=False, zaehler=0, uebergabe="## Was und warum\nFERTIG\n",
                     abschluss_baustein="ohne Bau-Huelle")
        yield ts.FORM_ENDE

    monkeypatch.setattr(ts, "_pruefreihe", pruefreihe)
    monkeypatch.setattr(ts, "_papiere_landen", lambda *a: None)
    monkeypatch.setattr(ts, "_landestand_mangel", lambda *a: (None, False))
    monkeypatch.setattr(ts, "_abschluss_baustein", lambda *a: None)
    monkeypatch.setattr(ts, "git", lambda *a, **kw: SimpleNamespace(stdout="test-commit"))
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: None)
    monkeypatch.setattr(ts, "_halte_zeilen_text", lambda *a: "Offene Halte-Zeilen: 0\n")
    monkeypatch.setattr(ts, "_offene_prs_nachziehen", lambda *a: 0)
    monkeypatch.setattr(ts, "_hauptordner", lambda *a: tmp_path)
    monkeypatch.setattr(ts, "_issue_kommentar", lambda nr, text, **kw: texte.append(text))
    monkeypatch.setattr(ts, "_folge_uebersehen_schreiben", lambda *a: None)
    monkeypatch.setattr(ts, "_merge_nachlese", lambda *a: None)
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    monkeypatch.setattr(ts, "_gh", lambda *a: geschlossen.append(a))

    def landen(*a, **kw):
        texte.append(kw["text"])
        return SimpleNamespace(status=status, message="gelandet", pr="17")

    monkeypatch.setattr(wm, "pr_landen", landen)
    # SYS-FIXDIENST-01 (#4768): Der Aufrufer prueft den Kern-Schalter des Hauptordners vor pr_landen;
    # hier ist der Hauptordner ein Schein-Ordner (tmp_path, kein Repository) und pr_landen ersetzt.
    # Nur diese Eingangs-Pruefung wird ersetzt; Prüfung selbst in tests/test_welle_merge_kern_schalter.py
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *_: "")
    monkeypatch.setattr(wm, "pruefweg_dateien", lambda *_: [])   # liest echtes Git; tmp_path ist kein Repo
    args = SimpleNamespace(nr="42", beispiele_hans_go=None, nur_pruefen=False, worktrees_dir=None,
                           tests=None, papier=False)
    assert ts.cmd_landen(args) == erwartet
    assert texte[0].startswith("Refs #42\n")
    ausgabe = capsys.readouterr()
    alles = ausgabe.out + ausgabe.err + "\n".join(texte)
    assert "Closes" not in alles
    assert "Ticket schließen" not in alles and "Ticket schliessen" not in alles
    assert "Halt-Protokoll" not in alles
    assert geschlossen == []  # kein issue close / archive aus der Sitzung


@pytest.mark.parametrize("referenz", ["Closes #42", "CLOSES: #42", "fixes owner/repo#42",
                                     "Resolved #42"])
def test_e710e_m13_schliesswort_in_uebergabe_blockiert(pw, referenz):
    """M13: auch unterhalb des Refs-Kopfs darf kein GitHub-Schliesswort landen."""
    w = pw
    ordner = ticket(w)
    _integritaet(ordner)
    pfad = ordner / "Uebergabe.md"
    pfad.write_text(pfad.read_text(encoding="utf-8") + "\n" + referenz + "\n", encoding="utf-8")
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "schliessende Ticket-Referenz" in p.stdout + p.stderr
    assert _keine_antraege(w)


@pytest.mark.parametrize("referenz", ["fixes #42", "CLOSES: #42", "Resolved owner/repo#42",
                                     "Closes https://github.com/owner/repo/issues/42"])
def test_e710e_m13_commit_betreff_blockiert_vor_pr_und_merge(pw, referenz):
    """Echte Pruefreihe und echtes Git: Commit-Text darf Refs nicht unterlaufen."""
    w = pw
    ordner = ticket(w)
    _integritaet(ordner)
    landen_git(ordner, "commit", "--allow-empty", "-m", referenz)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert "PR-Text enthaelt eine schliessende Ticket-Referenz" in p.stderr
    assert "Traceback" not in p.stderr
    assert _keine_antraege(w)


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_e710e_beispiel13_echte_landung_ticket_bleibt_offen(pw, monkeypatch, stellung):
    """Lande-Teil von Beispiel 13: echte Tore/Git/Merge, GitHub als Zustands-Fake.

    FERTIG-Versand ist nicht Teil von ticket_sitzung.landen; dieser Test prueft
    ausdruecklich den Ticketzustand und den Text nach der tatsaechlichen Landung.
    Der Fake schliesst beim Merge schliessend referenzierte Tickets (unabhaengig
    vom Produkt-Regex), damit nicht nur die Abwesenheit eines close-Aufrufs zaehlt.
    """
    w = pw
    ordner = ticket(w)
    _integritaet(ordner)
    s = {"prs": [], "calls": [], "merges": [], "issues": {"42": {"state": "OPEN"}}}
    s["issues"]["1894"] = {"body": "Halte-Tafel: abschluss=" + stellung}
    w["state"].write_text(json.dumps(s), encoding="utf-8")
    anker = '    s["merges"].append(pr["number"])'
    assert _landen.FAKE.count(anker) == 1
    fake = _landen.FAKE.replace(anker, anker + '\n'
        '    import re\n'
        '    for nr in re.findall(r"(?i)\\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\\s+#(\\d+)", pr["body"]):\n'
        '        s["issues"][nr]["state"] = "CLOSED"\n')
    monkeypatch.setattr(_landen, "FAKE", fake)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    nachher = gh_state(w)
    assert nachher["merges"] == [1]
    assert nachher["issues"]["42"]["state"] == "OPEN"
    text = nachher["prs"][0]["body"]
    assert text.startswith("Refs #42\n")
    assert "Ticket schließen" not in p.stdout + p.stderr + text
    assert "Ticket schliessen" not in p.stdout + p.stderr + text
    assert not any(call[:2] == ["issue", "close"] for call in nachher["calls"])


@pytest.mark.parametrize("quelle", ["uebergabe", "commits", "halte"])
def test_e710e_pr_text_prueft_alle_inhalte(monkeypatch, tmp_path, quelle):
    ts = _modul()
    referenz = "fixes #42"
    monkeypatch.setattr(ts, "git", lambda *a, **kw: SimpleNamespace(
        stdout=referenz if quelle == "commits" else "- Arbeit"))
    monkeypatch.setattr(ts, "_halte_zeilen_text", lambda *a: (
        referenz if quelle == "halte" else "Offene Halte-Zeilen: 0\n"))
    uebergabe = "## Was und warum\n" + (referenz if quelle == "uebergabe" else "Arbeit")
    with pytest.raises(ValueError, match="schliessende Ticket-Referenz"):
        ts._pr_text(tmp_path, "42", uebergabe=uebergabe)


def test_e11_folge_landen_startet_die_integritaet_nicht(pw):
    """E10b-Rest (E11-Folge): auch ein roter `integrity_check.py` im Ticket-Baum haelt `landen` nicht an;
    die Integritaet laeuft als Hook `vortest-integritaet` im Vortest (Lauf 45490026372 lokal, 45504543941 hosted)."""
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner, _INTEGRITAET_ROT)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Integritaets-Pruefung" not in p.stdout + p.stderr and "kaputt.py" not in p.stdout + p.stderr
    assert gh_state(w)["merges"] == [1]


def test_e11_folge_landen_ohne_integritaet_im_ticket_baum_laeuft(pw):
    w = pw
    ticket(w)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "integrity_check.py fehlt" not in p.stderr
    assert gh_state(w)["merges"] == [1]


def test_ts2_beispiel4_nur_doku_geaendert_leerfall_sichtbar_und_landung_laeuft(pw):
    w = pw
    ordner = ticket(w, datei="doku.md", inhalt="text\n")
    _integritaet(ordner)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in p.stdout
    assert "Pflicht-Testlauf:" not in p.stdout
    assert "Integritaets-Pruefung" not in p.stdout
    assert gh_state(w)["merges"] == [1]


def test_ts2_unlesbare_ausnahme_liste_im_ticket_baum_bricht_laut_ab(pw):
    """Die Auswahl und deren Fehlerbehandlung liegen nun beim PR-Vortest."""
    w = pw
    ordner = ticket(w)
    _integritaet(ordner)
    (ordner / "scripts").mkdir(exist_ok=True)
    (ordner / "scripts" / "testgate_ausnahmen.txt").write_bytes(b"\xff\xfe\x00kaputt")
    landen_git(ordner, "add", "scripts/testgate_ausnahmen.txt")
    landen_git(ordner, "commit", "-m", "Ausnahme-Liste kaputt")
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Vortest läuft als GitHub-Prüfung ks-vortest" in p.stdout
    assert "Testauswahl leer" not in p.stdout
    assert gh_state(w)["merges"] == [1]


def test_ts2_konflikt_marke_faellt_erst_nach_gruener_pruefung(pw):
    w = pw
    ordner = ticket(w, datei="a.txt", inhalt="ticket\n")
    _integritaet(ordner)                                       # Formblock prueft schon vor dem Rebase
    (ordner / "tests").mkdir(exist_ok=True)
    (ordner / "tests" / "test_gruen.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    landen_git(ordner, "add", "tests")
    landen_git(ordner, "commit", "-m", "tests")
    origin_main_aendern(w, "a.txt", "main\n")
    assert tool(w, "landen", "42").returncode == 2               # Konflikt, Marke gesetzt
    (ordner / "a.txt").write_text("geloest\n", encoding="utf-8")
    landen_git(ordner, "add", "a.txt")
    assert landen_git(ordner, "rebase", "--continue", check=False).returncode == 0
    marke = "branch.ticket/42-probe.ks-konflikt"
    # Formmangel (seit E11-Folge nicht mehr die Integritaet): leerer Pflicht-Abschnitt der Uebergabe
    gut = (ordner / "Uebergabe.md").read_text(encoding="utf-8")
    (ordner / "Uebergabe.md").write_text(_vermerk_uebergabe(no_go=""), encoding="utf-8")
    p = tool(w, "landen", "42", "--tests", "tests/test_gruen.py")
    assert p.returncode == 2 and "NO-GO-Vermerke" in p.stdout + p.stderr, p.stdout + p.stderr
    assert landen_git(ordner, "config", marke).stdout.strip() == "1"
    assert gh_state(w)["merges"] == []
    (ordner / "Uebergabe.md").write_text(gut, encoding="utf-8")
    p = tool(w, "landen", "42", "--tests", "tests/test_gruen.py")
    assert p.returncode == 0, p.stdout + p.stderr
    assert landen_git(ordner, "config", marke, check=False).stdout.strip() == ""


def test_pr_text_uebernimmt_bilanz_abschnitte_der_vorlage_unveraendert(tmp_path, monkeypatch):
    """W-TS-9 T1 / Beispiel 2: Scope, Modelle je Rolle und Kontext-Füllstand der Vorlage
    erscheinen unverändert im PR-Text; Refs-Kopf und Commit-Liste werden nur ergänzt."""
    ts = _modul()
    vorlage = SKRIPTE.parent / ".github" / "pull_request_template.md"
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "pull_request_template.md").write_text(
        vorlage.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(ts, "git", lambda *a, **k: SimpleNamespace(stdout="- Ticket-Arbeit\n"))
    monkeypatch.setattr(ts.halte_tafel, "_gh", lambda args, zeit, eingabe=None: ("[[]]", None))  # kein echter gh-Zugriff
    roh = vorlage.read_text(encoding="utf-8")
    # E2b: Sitzungstext statt leerer Vorlage; unveraenderte Weitergabe bleibt geprueft.
    uebergabe = "".join(roh.splitlines(keepends=True)[1:])
    text = ts._pr_text(tmp_path, "42", uebergabe=uebergabe)
    assert text.startswith("Refs #42\n")
    # Konflikt-Checkbox bleibt bei den Landungsprüfungen (vor den Bilanz-Abschnitten)
    assert roh.index("## Offen bei Hans") < roh.index("- [ ] Konfliktlösung") < roh.index("## ⚠ SCOPE-ÄNDERUNG")
    assert "- Ticket-Arbeit" in text
    for kopf in ("## ⚠ SCOPE-ÄNDERUNG", "## Modelle je Rolle", "## Kontext-Füllstand"):
        assert kopf in roh, kopf                       # die Vorlage trägt sie
        start = roh.index(kopf)
        ende = roh.find("\n## ", start + 1)
        ende = len(roh) if ende == -1 else ende
        if ende == len(roh):
            ende = roh.find("\n<!--", start)
        block = roh[start:ende]
        assert block in text, kopf                     # und _pr_text gibt sie Zeichen für Zeichen weiter
    for rolle in ("Bau", "Kontra", "Treue", "Plan-Gegencheck", "Audit"):
        assert "- %s:" % rolle in text
    for wert in ("rein", "verworfen", "geparkt"):
        assert "- %s:" % wert in text


# --- Papier-Vorab-Lauf vor jeder Landung (SYS-SCHLANK-01 L2b) ------------------------------------

def _papier_im_ticket(ordner, datei=f"{_REL_VORHABEN}/bau-system/1500-t/MEMO_X.md", rdc=0, docwacht=None):
    """Legt ein geaendertes Papier plus Attrappen der zwei Pruefer in den Ticket-Ordner (kein Netz,
    kein echter Pruefer). rdc = Exit der Attrappe papier_check (None = Skript fehlt);
    docwacht = Ergebnis der Attrappe docwacht_tor (None = Skript fehlt)."""
    ziel = ordner / datei
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("# Papier\n", encoding="utf-8")
    _w11b_pruefer(ordner)
    if rdc is not None:
        (ordner / "scripts" / "papier_check.py").write_text(
            "import sys\na = sys.argv[1:]\n"
            "open('argv.txt', 'w', encoding='utf-8').write(' '.join(a) + '|' + open(a[a.index('--files-from') + 1], encoding='utf-8').read())\n"
            "print('ATTRAPPE-RDC')\nraise SystemExit(%d)\n" % rdc, encoding="utf-8")
    if docwacht is not None:
        (ordner / "scripts" / "docwacht_bauplan_waechter.py").write_text(
            "def docwacht_tor(pfade, moment, **kw):\n"
            "    assert moment == 'abschluss' and kw.get('schreiben') is False\n"
            "    return %r, ['[DOCWACHT] ATTRAPPE ' + ','.join(pfade)]\n" % docwacht, encoding="utf-8")
    landen_git(ordner, "add", ".")
    landen_git(ordner, "commit", "-m", "papier")


def _kontra_vermerk(w, datei, text):
    """Kontra-Kommentar am Ticket 42 im gh-Fake, passend zur Fassung `text` des Plans `datei`."""
    import pruef_zeilen as pz
    body = pz.baue_kommentar(
        station="kontra", pruef_kennung="k1", fingerabdruck="a" * 64,
        plan_paare=[(datei, pz.inhalt_hash(text))], urteile=[("claude/m", "GO")],
        fundstelle="k.log", einwaende=[], fuellstand="10 % · test")
    s = (json.loads(w["state"].read_text(encoding="utf-8")) if w["state"].exists()
         else {"prs": [], "calls": [], "merges": []})
    s.setdefault("issues", {}).setdefault("42", {})["comments"] = [
        {"url": "https://github.com/o/r/issues/42#issuecomment-1", "body": body}]
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def _landen_ohne_papier_vorab(w, ordner, **papier):
    """Papier mit absichtlich roten Attrappen im Ticket; `landen` startet sie seit GL-5 Landung 3 (E10b, Hans
    2026-11-24 "landen prueft lokal nichts mehr vorab") nicht: Exit 0, kein Papier-Abbruch, keine Antraege verloren."""
    _integritaet(ordner)
    _papier_im_ticket(ordner, **papier)
    if "BAUPLAN_" in papier.get("datei", ""):
        _kontra_vermerk(w, papier["datei"], "# Papier\n")     # #5625: neuer Bauplan braucht Kontra
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    aus = p.stdout + p.stderr
    assert "Papier-Pruefung" not in aus and "Docwacht" not in aus and "papier_check --gate" not in aus
    assert "Befund-Schutz" not in aus and "Abbau-Waechter" not in aus
    assert not (ordner / "argv.txt").exists(), "papier_check wurde gestartet"
    assert gh_state(w)["merges"] == [1]
    return p


def test_l2b_papier_befund_haelt_landen_nicht_mehr_an(pw):
    # Befund der Attrappe papier_check (Exit 2) und Docwacht-Halt: beide bleiben ungestartet; GitHub prueft sie.
    ordner = ticket(pw)
    _landen_ohne_papier_vorab(pw, ordner, rdc=2, docwacht="halt",
                              datei=f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md")


def test_l2b_werkzeugfehler_und_fehlender_pruefer_halten_landen_nicht_mehr_an(pw):
    ordner = ticket(pw)
    _landen_ohne_papier_vorab(pw, ordner, rdc=None, docwacht=None)


def test_l2b_gruen_landet_ohne_die_pruefer_zu_starten(pw):
    ordner = ticket(pw)
    p = _landen_ohne_papier_vorab(pw, ordner, rdc=0, docwacht="weiter",
                                  datei=f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md")
    assert "Integritaets-Pruefung" not in p.stdout and "[landen]" in p.stdout


def test_l2b_ohne_papier_gibt_es_keine_papier_zeilen(pw):
    w = pw
    ordner = ticket(w)
    _integritaet(ordner)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Papier-Pruefung" not in p.stdout and "Befund-Schutz (Exit" not in p.stdout


def test_l2b_papier_vorab_ist_aus_dem_formblock(pw):
    # Quelltext-Beleg: `landen` ruft `_papier_pruefen` nicht mehr (die Funktion bleibt, Rueckbau geparkt).
    quelle = (SKRIPTE / "ticket_sitzung.py").read_text(encoding="utf-8")
    formblock = quelle[quelle.index("    def formblock():"):quelle.index("    yield from formblock()")]
    code = "\n".join(z for z in formblock.splitlines() if not z.strip().startswith("#"))
    assert "_papier_pruefen" not in code and "_integritaet_pruefen" not in code


# --- Beispiel-Vergleich vor der Landung (SYS-SCHLANK-01 L5): Code-Tests ----------------------------

def _repo_mit_basis(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    landen_git(r, "init", "-b", "main")
    (r / "a.txt").write_text("a\n", encoding="utf-8")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "basis")
    return r, landen_git(r, "rev-parse", "HEAD").stdout.strip()


def test_l5_manifest_alle_commits_alle_status_nur_bauplan_md(tmp_path):
    ts = _modul()
    r, basis = _repo_mit_basis(tmp_path)
    (r / "docs").mkdir()
    for rel in ("BAUPLAN_A.md", "BAUPLAN_B.md", "MEMO_C.md", "BAUPLAN_D.txt", "BAUPLAN_Übung.md"):
        (r / "docs" / rel).write_text("x\n", encoding="utf-8")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "alle neu")
    (r / "docs/BAUPLAN_A.md").write_text("a2\n", encoding="utf-8")        # geaendert ...
    landen_git(r, "commit", "-am", "A geaendert")
    (r / "docs/BAUPLAN_A.md").write_text("x\n", encoding="utf-8")         # ... und zurueckgesetzt
    landen_git(r, "commit", "-am", "A zurueck")
    landen_git(r, "rm", "-q", "docs/BAUPLAN_B.md")                        # geloescht
    landen_git(r, "commit", "-m", "B weg")
    assert ts._beispiele_manifest(r, basis) == ["docs/BAUPLAN_A.md", "docs/BAUPLAN_B.md",
                                               "docs/BAUPLAN_Übung.md"]
    assert ts._beispiele_manifest(r, landen_git(r, "rev-parse", "HEAD").stdout.strip()) == []


@pytest.mark.parametrize("geaendert", [False, True])
def test_abbau10_verschiebung_papier_und_manifest(tmp_path, monkeypatch, geaendert):
    """Echte Git-Renames: nur Inhaltsaenderung oeffnet die Papier-Pruefer."""
    ts = _modul()
    r, _ = _repo_mit_basis(tmp_path)
    alt = f"{_REL_VORHABEN}/BAUPLAN_Uebung.md"
    neu = f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_Uebung.md"
    (r / alt).parent.mkdir(parents=True)
    (r / alt).write_text("# Plan\n" + "unveraenderte Zeile\n" * 20, encoding="utf-8")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "Plan vor Basis")
    basis = landen_git(r, "rev-parse", "HEAD").stdout.strip()
    landen_git(r, "update-ref", "refs/remotes/origin/main", basis)
    (r / neu).parent.mkdir(parents=True)
    landen_git(r, "mv", alt, neu)
    if geaendert:
        with (r / neu).open("a", encoding="utf-8") as f:
            f.write("\nErgaenzung\n")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "Verschiebung")
    (r / "scripts").mkdir()
    for name in ("docwacht_bauplan_waechter.py", "papier_check.py", "befunde_schutz.py", "ci_nur_docs.py"):
        (r / "scripts" / name).touch()
    aufrufe = []

    def pruefen(cmd, ordner):
        aufrufe.append(cmd)
        return (0, "nur_docs=false") if any("ci_nur_docs" in str(c) for c in cmd) else (0, "")

    monkeypatch.setattr(ts, "_papier_lauf", pruefen)
    status, text = ts._papier_pruefen(r)
    assert status == "ok", text
    assert ts._beispiele_manifest(r, basis) == ([neu] if geaendert else [])
    # W11b: Befund-Schutz und Docs-Erkennung laufen immer; Docwacht und papier_check nur bei Aenderung.
    papier = [a for a in aufrufe if not any("befunde_schutz" in str(c) or "ci_nur_docs" in str(c) for c in a)]
    assert len(aufrufe) - len(papier) == 2
    assert len(papier) == (2 if geaendert else 0)
    if geaendert:
        assert neu in papier[0]
    assert ts._beispiele_verschiebungen(r, basis) == {alt: (neu, not geaendert)}


def test_beispiele_verschiebungen_zweig_umzug_kette_loeschung(tmp_path, monkeypatch):
    """T7: anders als Abbau10 liegt der Plan NICHT schon an der Basis."""
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    ts = _modul()
    r, basis = _repo_mit_basis(tmp_path)
    landen_git(r, "update-ref", "refs/remotes/origin/main", basis)
    a, b, c = "docs/BAUPLAN_K.md", "docs/eins/BAUPLAN_K.md", "docs/zwei/BAUPLAN_K.md"
    weg = "docs/BAUPLAN_L.md"
    (r / a).parent.mkdir(parents=True)
    for rel, text in ((a, "# Kette\n" + "unveraenderte Zeile\n" * 20),
                      (weg, "# Wirklich geloescht\n" + "andere Zeile\n" * 20)):
        (r / rel).write_text(text, encoding="utf-8")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "Plaene im Zweig angelegt")
    (r / b).parent.mkdir(parents=True)
    landen_git(r, "mv", a, b)
    landen_git(r, "commit", "-m", "a nach b")
    assert ts._beispiele_verschiebungen(r, basis) == {a: (b, False)}
    assert ts._beispiele_manifest(r, basis) == [weg, b]
    (r / c).parent.mkdir(parents=True)
    landen_git(r, "mv", b, c)
    landen_git(r, "commit", "-m", "b nach c")
    landen_git(r, "rm", weg)
    landen_git(r, "commit", "-m", "echte Loeschung")
    assert ts._beispiele_verschiebungen(r, basis) == {a: (c, False), b: (c, False)}
    assert ts._beispiele_manifest(r, basis) == [weg, c]


@pytest.mark.parametrize("ziel", ["docs/MEMO_K.md", "docs/BAUPLAN_K.txt"])
def test_beispiele_verschiebungen_ziel_kein_bauplan_bleibt_im_manifest(tmp_path, monkeypatch, capsys, ziel):
    # Anders als T7: Umbenennung verlaesst die BAUPLAN_*.md-Pruefmenge.
    import gate_vorflug as gv

    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    ts = _modul()
    r, basis = _repo_mit_basis(tmp_path)
    landen_git(r, "update-ref", "refs/remotes/origin/main", basis)
    monkeypatch.setattr(ts, "_hauptordner", lambda o: str(o))
    monkeypatch.setattr(ts, "_beispiele_sitzung_pruefen", lambda *a: (False, []))
    alt = "docs/BAUPLAN_K.md"
    test_rel = "tests/test_gebunden.py"
    (r / test_rel).parent.mkdir(parents=True)
    test_text = "def test_beispiel():\n    assert True\n"
    (r / test_rel).write_text(test_text, encoding="utf-8")
    test_ziffer = gv._beispiel_ziffer(test_text)
    plan = ("# Plan\n\n### Beispiele zur Abnahme\n\n1. Das Beispiel bleibt erhalten.\n\n"
            f"**Test:** {test_rel} · Prüfziffer {test_ziffer}\n")
    ziffer = gv.beispiel_bloecke(plan, str(r))[0]["abnahme_ziffer"]
    plan += ("**Abnahme:** Sitzung 2026-12-17 · Halte-Tafel beispiele=aus · Zeile 1 · "
             f"Prüfziffer {ziffer}\n")
    (r / alt).parent.mkdir(parents=True)
    (r / alt).write_text(plan, encoding="utf-8")
    landen_git(r, "add", ".")
    landen_git(r, "commit", "-m", "Plan im Zweig")
    rc, text = ts._beispiele_pruefen(r, None, "4766", schreiben=False)
    assert rc == 0, capsys.readouterr().out + text
    landen_git(r, "mv", alt, ziel)
    landen_git(r, "commit", "-m", "Plan verlaesst Pruefmenge")
    assert ts._beispiele_manifest(r, basis) == [alt]
    assert alt not in ts._beispiele_verschiebungen(r, basis)
    rc, text = ts._beispiele_pruefen(r, None, "4766", schreiben=False)
    assert rc == 2, text
    assert "fehlt" in capsys.readouterr().out + text


def test_l5_manifest_unlesbare_basis_ist_valueerror(tmp_path):
    ts = _modul()
    r, _ = _repo_mit_basis(tmp_path)
    with pytest.raises(ValueError):
        ts._beispiele_manifest(r, "0" * 40)


def test_l5_werkzeugfehler_ohne_origin_main_exit2_kein_rueckfall(tmp_path):
    ts = _modul()
    r, _ = _repo_mit_basis(tmp_path)                      # kein origin/main
    rc, text = ts._beispiele_pruefen(r, None, "42")
    assert rc == 2 and text.startswith("Werkzeugfehler") and "origin/main" in text


def test_l5_werkzeugfehler_in_der_engine_exit2_kein_rueckfall(tmp_path, monkeypatch):
    ts = _modul()
    r, basis = _repo_mit_basis(tmp_path)
    landen_git(r, "update-ref", "refs/remotes/origin/main", basis)
    import beispiel_vergleich as bv

    def kaputt(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(bv, "_beispiel_vergleich", kaputt)
    monkeypatch.setattr(ts, "_hauptordner", lambda o: str(o))
    rc, text = ts._beispiele_pruefen(r, None, "42")
    assert rc == 2 and "Werkzeugfehler" in text and "boom" in text


def test_l5_kommentar_fehler_ergibt_false_und_exit2_in_der_pruefung(tmp_path, monkeypatch, capsys):
    ts = _modul()
    r, basis = _repo_mit_basis(tmp_path)
    landen_git(r, "update-ref", "refs/remotes/origin/main", basis)
    import beispiel_vergleich as bv

    def gh(*args):
        sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen: kein Netz")
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._issue_kommentar("42", "x") is False
    assert "nicht geschrieben" in capsys.readouterr().err

    def engine(args, wt, main, manifest, basis_sha, execute, *, notiz=None, verschiebungen=None):
        return 0 if notiz("Wortlaut") else 2             # wie die echte Funktion: False -> Exit 2
    monkeypatch.setattr(bv, "_beispiel_vergleich", engine)
    monkeypatch.setattr(ts, "_hauptordner", lambda o: str(o))
    rc, text = ts._beispiele_pruefen(r, "Wortlaut", "42")
    assert rc == 2 and "Befund" in text


def test_l5_leerer_beispiele_hans_go_bricht_ab_vor_allem_anderen(umgebung, capsys):
    ts = _modul()
    for leer in ("", "   "):
        rc = ts.main(["landen", "42", "--beispiele-hans-go", leer, "--worktrees-dir", str(umgebung["wt"])])
        assert rc == 2
        assert "--beispiele-hans-go braucht" in capsys.readouterr().err


# --- lage (SYS-ORCHESTRATOR-01 U1, Abnahme A1/A2): nur lesend, gh gefaelscht ---------------

class LageGh:
    """Ersetzt ts._gh fuer `lage`: Antworten je Ticket, PR-Liste, Ticket-Liste. Merkt sich alle Aufrufe."""

    def __init__(self, tickets=None, liste=None, prs=None, fehler=None, alle=None):
        self.tickets, self.liste, self.prs, self.fehler = tickets or {}, liste or [], prs or [], fehler
        self.alle = alle                      # feste Antwort fuer `issue list --state all` (sonst aus tickets abgeleitet)
        self.seiten = None                    # feste Antwort fuer `api graphql` (Seitenliste), sonst aus prs geschnitten
        self.aufrufe = []

    def _alle_aus_tickets(self):
        """`issue list --state all` wie gh: parent aus den subIssues der Eltern, sonst wie `issue view`."""
        eltern = {k["number"]: t["number"] for t in self.tickets.values()
                  for k in (t.get("subIssues") or {}).get("nodes", [])}
        return [{"number": t["number"], "title": t["title"], "state": t["state"], "labels": t["labels"],
                 "parent": {"number": eltern[t["number"]], "state": "OPEN"} if t["number"] in eltern else None,
                 "blockedBy": t.get("blockedBy")} for t in self.tickets.values()]

    def __call__(self, *args):
        self.aufrufe.append(args)
        if self.fehler:
            sys.exit("ABBRUCH: `gh %s` fehlgeschlagen: %s" % (" ".join(args[:2]), self.fehler))
        if args[:2] == ("issue", "list") and "all" in args:
            return json.dumps(self.alle if self.alle is not None else self._alle_aus_tickets())
        if args[:2] == ("issue", "list"):
            return json.dumps(self.liste)
        if args[:2] == ("api", "graphql"):
            return json.dumps(_pr_antwort(self, args))
        if args[:2] == ("repo", "view"):
            return json.dumps({"nameWithOwner": "test/repo"})
        if args[:2] == ("issue", "view"):
            return json.dumps(self.tickets[args[2]])
        raise AssertionError(args)


class LageZweiGh(LageGh):
    """T7-132/133: zwei getrennte API-Welten, auch bei gleicher PR-Nummer."""

    def __init__(self, cwd_repo, je_repo, defekt=None):
        super().__init__(tickets={"1": _tk(1, kinder=[(2, "CLOSED")]), "2": _tk(2, state="CLOSED")})
        self.cwd_repo, self.je_repo, self.defekt = cwd_repo, je_repo, defekt

    def __call__(self, *args):
        if args[:2] == ("repo", "view"):
            self.aufrufe.append(args)
            # #6506: mit Repo-Angabe (Namensabfrage) antwortet gh zu diesem Repo, sonst zum CWD.
            return json.dumps({"nameWithOwner": self.cwd_repo if args[2] == "--json" else args[2]})
        if args[:2] == ("api", "graphql"):
            self.aufrufe.append(args)
            owner = next((a[6:] for a in args if a.startswith("owner=")), "{owner}")
            name = next((a[5:] for a in args if a.startswith("name=")), "{repo}")
            suche = next((a for a in args if a.startswith(("q=repo:", "alle=repo:"))), None)
            repo = suche.split("repo:", 1)[1].split()[0] if suche else (
                self.cwd_repo if owner == "{owner}" else owner + "/" + name)
            if self.defekt and repo == self.defekt[0]:
                if self.defekt[1] == "api":
                    sys.exit("ABBRUCH: API nicht lesbar " + repo)
                return json.dumps({"data": {"repository": None}})
            self.prs = self.je_repo[repo]
            return json.dumps(_pr_antwort(self, args))
        return super().__call__(*args)


@pytest.mark.parametrize("cwd_seite", [0, 1])
@pytest.mark.parametrize("papier,code", [("MERGED", "OPEN"), ("OPEN", "MERGED"), ("MERGED", "CLOSED")])
def test_t7_132_lage_beide_repos(monkeypatch, capsys, tmp_path, papier, code, cwd_seite):
    """Teil 1; naechster A: neu Repo-Identitaet, Baum UND Angebote statt lokaler Auswahl.
    Grenze: API/Orca gefaelscht, keine echte Zustellung oder Index-Race."""
    ts = _modul()
    repos = [ts.TICKET_REPO, ts._repo_von(ts.TICKET_REPO, ts.WERKZEUG_PROJEKT)]
    je_repo = {r: [{"number": 7, "state": s, "headRefName": "ticket/1-x"}]
               for r, s in zip(repos, (papier, code))}
    gh = LageZweiGh(repos[cwd_seite], je_repo)
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    erwartet = "weiter" if "OPEN" in (papier, code) else "schließen"
    assert rc == 0 and err == ""
    assert "PR: kalter-stern %s #7; ks-bau %s #7" % (papier, code) in out
    assert "Vorschlag: %s |" % erwartet in out
    assert "PR: kalter-stern kein PR; ks-bau kein PR" in out
    monkeypatch.setattr(ts, "_gh", gh)
    prs = ts._lage_prs_der_tickets([1])
    assert {(p["repo"], p["number"]) for p in prs} == {(r, 7) for r in repos}
    # Geschlossene Kinder duerfen einen offenen Antrag der anderen Seite nicht ueberstimmen.
    eintraege = []
    ts._lage_baum_gesammelt("1", eintraege)
    assert eintraege[0]["vorschlag"] == erwartet
    gh.tickets["100"] = _tk(100, kinder=[(1, "OPEN")])
    gh.tickets["1"]["comments"] = [{"body": STAND_SAUBER}]
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh, "100")
    assert rc == 0
    assert ("schließen" in out) == (erwartet == "schließen")
    for args in gh.aufrufe:
        if args[:2] == ("api", "graphql") and any(a.startswith("owner=") for a in args):
            assert "owner={owner}" not in args and "name={repo}" not in args
    # Gleichstand nur fuer Darstellung: Papier vor Code, nach der repo-lokalen Auswahl.
    gleich = [dict(p, state="OPEN", number=99 if p["repo"] == repos[1] else 7) for p in prs]
    assert ts._pr_waehlen(gleich, "1") == (7, "OPEN")
    assert ts._pr_waehlen(gleich + [dict(gleich[0], number=8)], "1") == (8, "OPEN")


@pytest.mark.parametrize("seite", [0, 1])
@pytest.mark.parametrize("fehler", ["api", "form"])
@pytest.mark.parametrize("angebote", [False, True])
def test_t7_133_lage_seitenfehler(monkeypatch, capsys, tmp_path, seite, fehler, angebote):
    """Teil 1; naechster B: neu Fehler jeder Seite, keine Teilausgabe/Angebote.
    Grenze: API-Attrappe, keine Netz-/Orca-Probe."""
    ts = _modul()
    repos = [ts.TICKET_REPO, ts._repo_von(ts.TICKET_REPO, ts.WERKZEUG_PROJEKT)]
    gh = LageZweiGh(repos[0], {r: [{"number": 7, "state": "MERGED", "headRefName": "ticket/1-x"}]
                              for r in repos}, (repos[seite], fehler))
    if angebote:
        rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh, "1")
    else:
        rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "ABBRUCH" in err


def test_t7_133_lage_fremdes_repo_bleibt_einzeln(monkeypatch, capsys):
    """Absicherung Teil 1; naechster B: fremdes CWD fragt kein zweites Repo.
    Grenze: API gefaelscht; echte Repo-Erkennung nicht belegt."""
    gh = LageZweiGh("test/fremd", {"test/fremd": []})
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and "PR: kein PR" in out
    assert sum(a[:2] == ("api", "graphql") for a in gh.aufrufe) == 2


def _tk(nr, titel="T", state="OPEN", kinder=(), body="", comments=(), labels=(), gesamt=None):
    nodes = [{"number": k, "state": s} for k, s in kinder]
    return {"number": nr, "title": titel, "state": state, "body": body,
            "comments": [{"body": c} for c in comments], "labels": [{"name": n} for n in labels],
            "subIssues": {"nodes": nodes, "totalCount": len(nodes) if gesamt is None else gesamt}}


def _lage(monkeypatch, capsys, gh, *argv):
    ts = _modul()
    monkeypatch.setattr(ts, "_gh", gh)
    rc = ts.main(["lage", *argv])
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_lage_a1_nur_wurzeln_eine_zeile_je_ticket(monkeypatch, capsys):
    liste = [
        {"number": 674, "title": "Wurzel", "labels": [{"name": "a"}, {"name": "b"}], "parent": None,
         "subIssuesSummary": {"total": 3, "completed": 1, "percentCompleted": 33}},
        {"number": 691, "title": "Kind", "labels": [], "parent": {"number": 674},
         "subIssuesSummary": {"total": 0, "completed": 0, "percentCompleted": 0}},
        {"number": 700, "title": "Einzel", "labels": [], "parent": None, "subIssuesSummary": None},
    ]
    gh = LageGh(liste=liste)
    rc, out, err = _lage(monkeypatch, capsys, gh)
    assert rc == 0 and err == ""
    assert "#674 Wurzel | Marken: a, b | Unter-Tickets: 3 (offen 2)" in out
    assert "#700 Einzel | Marken: - | Unter-Tickets: 0 (offen 0)" in out
    assert "691" not in out
    assert len(gh.aufrufe) == 1 and gh.aufrufe[0][:2] == ("issue", "list")
    assert "1000" in gh.aufrufe[0]


def test_lage_a2_baum_bis_zum_blatt_mit_tiefe(monkeypatch, capsys):
    gh = LageGh(
        tickets={"1": _tk(1, "Wurzel", kinder=[(2, "OPEN")]), "2": _tk(2, "Mitte", kinder=[(3, "OPEN")]),
                 "3": _tk(3, "Blatt")},
        prs=[{"number": 50, "state": "OPEN", "headRefName": "ticket/3-blatt"}])
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == ""
    z = out.splitlines()
    assert z[0].startswith("#1 Wurzel | offen | PR: kein PR") and z[0].endswith("Vorschlag: weiter | Blockiert von: -")
    assert z[1].startswith("  #2 Mitte") and z[2].startswith("    #3 Blatt")
    assert "PR: OPEN #50" in z[2] and z[2].endswith("Vorschlag: weiter | Blockiert von: -")
    assert z[-1] == "Tiefe: 3 Ebenen."
    arten = [a[:2] for a in gh.aufrufe]
    assert arten.count(("issue", "view")) == 3 and arten.count(("api", "graphql")) == 3 and ("pr", "list") not in arten
    assert "--limit" not in next(a for a in gh.aufrufe if a[:2] == ("api", "graphql"))


def test_lage_ruft_nur_lesende_gh_befehle_auf(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1, kinder=[(2, "CLOSED")]), "2": _tk(2, state="CLOSED")}, liste=[])
    _lage(monkeypatch, capsys, gh, "1")
    _lage(monkeypatch, capsys, gh)
    assert {a[:2] for a in gh.aufrufe} == {("issue", "view"), ("api", "graphql"), ("issue", "list"), ("repo", "view")}
    for a in gh.aufrufe:                  # lesend: kein Verb ausser GraphQL-`query`, nie `mutation`
        if a[:2] == ("api", "graphql"):
            abfrage = next(x for x in a if x.startswith("query="))
            assert abfrage.startswith("query=query") and "mutation" not in abfrage


def _vorschlag(**kw):
    a = dict(zustand="OPEN", marken=[], pr=None, unter_offen=0, unter_gesamt=0)
    a.update(kw)
    return _modul().lage_vorschlag(**a)


@pytest.mark.parametrize("kw,erwartet", [
    (dict(zustand="CLOSED", marken=["wartet-auf-hans"], pr=(1, "OPEN"), unter_offen=1, unter_gesamt=1), None),
    (dict(marken=["wartet-auf-hans"], pr=(1, "MERGED")), "weiter"),
    (dict(marken=["wartet-auf-hans"], unter_gesamt=2), "weiter"),
    (dict(pr=(1, "OPEN")), "weiter"),
    (dict(unter_offen=1, unter_gesamt=2, pr=(1, "MERGED")), "weiter"),
    (dict(unter_gesamt=2), "schließen"),
    (dict(pr=(1, "MERGED")), "schließen"),
    (dict(marken=["geparkt"]), "geparkt"),
    (dict(marken=["geparkt"], pr=(1, "OPEN")), "weiter"),
    (dict(marken=["geparkt", "wartet-auf-hans"]), "weiter"),
    (dict(marken=["geparkt"], unter_offen=1, unter_gesamt=2), "weiter"),
    (dict(marken=["geparkt"], unter_gesamt=2), "schließen"),
    (dict(marken=["geparkt"], pr=(1, "MERGED")), "schließen"),
    (dict(marken=["geparkt"], pr=(1, "CLOSED")), "geparkt"),
    (dict(zustand="CLOSED", marken=["geparkt"]), None),
    (dict(pr=(1, "CLOSED")), "öffnen"),
    (dict(), "öffnen"),
    # E7.11m: `laeuft` -> weiter, erst nach "geparkt" und unmittelbar vor "oeffnen"
    (dict(marken=["laeuft"]), "weiter"),
    (dict(marken=["laeuft"], pr=(1, "CLOSED")), "weiter"),
    (dict(marken=["laeuft", "geparkt"]), "geparkt"),
    (dict(marken=["laeuft"], unter_gesamt=2), "schließen"),
    (dict(marken=["laeuft"], pr=(1, "MERGED")), "schließen"),
    (dict(zustand="CLOSED", marken=["laeuft"]), None),
])
def test_lage_vorschlag_regeln(kw, erwartet):
    assert _vorschlag(**kw) == erwartet


def test_lage_vorschlag_kennt_keinen_text_pfad_mehr():
    """#1083: nur die Marke zaehlt; der Parameter `wartet` (Text-Fund) ist entfallen."""
    import inspect
    assert "wartet" not in inspect.signature(_modul().lage_vorschlag).parameters
    assert _vorschlag(pr=(1, "MERGED")) == "schließen"


def test_lage_geschlossenes_ticket_zeigt_zu_und_wartet_text(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1, state="CLOSED"),
                         "2": _tk(2, body="## Wartet auf Hans\nFreigabe X\n")})
    rc, out, _ = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and "| zu |" in out and out.splitlines()[0].endswith("Vorschlag: zu | Blockiert von: -")
    rc, out, _ = _lage(monkeypatch, capsys, gh, "2")
    # #1083: die Spalte folgt der Marke; Zeile offen ohne Marke ist nur eine Abweichung, kein "weiter"
    assert "Wartet: - (Abweichung: Zeile offen, Marke fehlt: Freigabe X)" in out and "Vorschlag: öffnen" in out


@pytest.mark.parametrize("tk,erwartet,vorschlag", [
    (dict(labels=["wartet-auf-hans"], comments=["x", "Wartet auf Hans: Go fuer B?", "Stand: weiter"]),
     "Wartet: ja: Go fuer B? |", "weiter"),
    (dict(labels=["wartet-auf-hans"]), "Wartet: ja: Zeile fehlt |", "weiter"),
    (dict(labels=["wartet-auf-hans"], comments=["Wartet auf Hans: Nichts."]),
     "Wartet: ja: Nichts. (Abweichung: Zeile sagt Nichts, Marke da) |", "weiter"),
    (dict(comments=["Wartet auf Hans: Nichts."]), "Wartet: - |", "öffnen"),
    (dict(), "Wartet: - |", "öffnen"),
    (dict(body="## Wartet auf Hans (zwei Fragen)\nFrage 1\n", comments=["**Wartet auf Hans:** Nichts"]),
     "Wartet: - (Abschnitt offen, jüngster Kommentar Nichts) |", "öffnen"),
])
def test_lage_wartet_spalte_folgt_der_marke(monkeypatch, capsys, tk, erwartet, vorschlag):
    gh = LageGh(tickets={"5": _tk(5, **tk)})
    rc, out, _ = _lage(monkeypatch, capsys, gh, "5")
    assert rc == 0 and erwartet in out, out
    assert ("Vorschlag: %s |" % vorschlag) in out


def test_lage_geparktes_ticket_zeigt_vorschlag_geparkt(monkeypatch, capsys):
    gh = LageGh(tickets={"5": _tk(5, labels=["geparkt"])})
    rc, out, _ = _lage(monkeypatch, capsys, gh, "5")
    assert rc == 0 and "Vorschlag: geparkt |" in out


def test_lage_pr_auswahl_offen_vor_gemergt_vor_geschlossen_dann_hoechste_nummer():
    ts = _modul()

    def pr(n, s, kopf="ticket/5-x"):
        return {"number": n, "state": s, "headRefName": kopf}

    assert ts._pr_waehlen([pr(9, "MERGED"), pr(3, "OPEN"), pr(11, "CLOSED")], "5") == (3, "OPEN")
    assert ts._pr_waehlen([pr(9, "MERGED"), pr(4, "OPEN"), pr(7, "OPEN")], "5") == (7, "OPEN")
    assert ts._pr_waehlen([pr(2, "CLOSED"), pr(8, "MERGED"), pr(12, "CLOSED")], "5") == (8, "MERGED")
    assert ts._pr_waehlen([pr(2, "CLOSED"), pr(12, "CLOSED")], "5") == (12, "CLOSED")
    assert ts._pr_waehlen([pr(2, "OPEN", "ticket/50-x"), pr(3, "OPEN", "welle/a/5")], "5") is None


def test_lage_limit_warnung_bei_genau_dem_limit(monkeypatch, capsys):
    ts = _modul()
    liste = [{"number": i, "title": "t", "labels": [], "parent": None, "subIssuesSummary": None}
             for i in range(ts.LAGE_TICKET_LIMIT)]
    rc, out, err = _lage(monkeypatch, capsys, LageGh(liste=liste))
    assert rc == 0 and "WARNUNG" in err and "LAGE_TICKET_LIMIT" in err


def _pr_n(n, kopf="x"):
    return {"number": n, "state": "CLOSED", "headRefName": kopf}


def test_lage_liest_mehr_als_2000_prs_ohne_warnung(monkeypatch, capsys):
    prs = [_pr_n(i) for i in range(1, 2303)]
    prs[2] = _pr_n(3, "ticket/5-x")                 # alter PR (Nummer 3), jenseits der frueheren Grenze
    gh = LageGh(tickets={"5": _tk(5)}, prs=prs)
    rc, out, err = _lage(monkeypatch, capsys, gh, "5")
    assert rc == 0 and err == "" and "WARNUNG" not in err and "#3" in out
    assert len([a for a in gh.aufrufe if a[:2] == ("api", "graphql")]) == 3


def _lage_mit_seiten(monkeypatch, capsys, seiten):
    gh = LageGh(tickets={"1": _tk(1)})
    gh.seiten = seiten
    return _lage(monkeypatch, capsys, gh, "1")


def test_lage_pr_total_count_wechselt_bricht_ab(monkeypatch, capsys):
    seiten = _pr_seiten([_pr_n(i, "ticket/1-x") for i in range(1, 251)])
    seiten[1]["data"]["search"]["issueCount"] = 251
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, seiten)
    assert rc == 2 and out == "" and "issueCount" in err and "250" in err and "251" in err


def test_lage_pr_doppelte_nummer_bricht_ab(monkeypatch, capsys):
    prs = [_pr_n(i, "ticket/1-x") for i in range(1, 251)]
    prs[150] = _pr_n(7, "ticket/1-x")                # Knotenzahl gleich issueCount, aber Nummer 7 doppelt
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, _pr_seiten(prs))
    assert rc == 2 and out == "" and "doppelte" in err


def test_lage_pr_liste_unvollstaendig_bricht_ab(monkeypatch, capsys):
    seiten = _pr_seiten([_pr_n(i, "ticket/1-x") for i in range(1, 251)], total=260)
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, seiten)
    assert rc == 2 and out == "" and "unvollstaendig" in err and "260" in err


def test_lage_pr_letzte_seite_hat_naechste_seite_bricht_ab(monkeypatch, capsys):
    seiten = _pr_seiten([_pr_n(i, "ticket/1-x") for i in range(1, 151)])
    seiten[-1]["data"]["search"]["pageInfo"]["hasNextPage"] = True
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, seiten)
    assert rc == 2 and out == "" and "hasNextPage" in err


def test_lage_pr_antwort_form_bricht_ab(monkeypatch, capsys):
    seiten = _pr_seiten([{"number": 1, "state": "OPEN"}])        # headRefName fehlt
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, seiten)
    assert rc == 2 and out == "" and "nicht lesbar" in err


def test_lage_total_count_groesser_als_nodes_warnt_laut(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1, kinder=[(2, "OPEN")], gesamt=5), "2": _tk(2)})
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and "WARNUNG" in err and "5 Unter-Tickets" in err and "nur 1" in err


@pytest.mark.parametrize("nr", [None, "1"])
def test_lage_gh_fehler_exit_2_ohne_teilausgabe(monkeypatch, capsys, nr):
    rc, out, err = _lage(monkeypatch, capsys, LageGh(fehler="Netz weg"), *([nr] if nr else []))
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:") and "Netz weg" in err


def test_lage_unbrauchbare_antwort_exit_2_ohne_teilausgabe(monkeypatch, capsys):
    ts = _modul()
    # Kind #2 liefert ein anderes Ticket: harter Abbruch mitten im Baum, die Wurzelzeile erscheint nicht
    monkeypatch.setattr(ts, "_gh", LageGh(tickets={"1": _tk(1, kinder=[(2, "OPEN")]), "2": {"number": 99}}))
    assert ts.main(["lage", "1"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and out.err.startswith("ABBRUCH:")
    monkeypatch.setattr(ts, "_gh", lambda *a: "kein json")
    assert ts.main(["lage"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "ungueltiges JSON" in out.err
    assert ts.main(["lage", "abc"]) == 2 and capsys.readouterr().out == ""


def test_lage_titel_ausserhalb_cp1252_stuerzt_nicht_ab(tmp_path):
    shim = tmp_path / "lauf.py"
    shim.write_text(
        "import sys, json, importlib.util\n"
        "s = importlib.util.spec_from_file_location('ts', %r)\n"
        "m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
        "m._gh = lambda *a: json.dumps([{'number': 1, 'title': 'Pfeil \\u2192 \\u2713', 'labels': [],"
        " 'parent': None, 'subIssuesSummary': None}])\n"
        "sys.exit(m.main(['lage']))\n" % str(SKRIPTE / "ticket_sitzung.py"), encoding="utf-8")
    p = subprocess.run([sys.executable, str(shim)], capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert p.returncode == 0, p.stderr
    assert "Pfeil → ✓".encode("utf-8") in p.stdout


def _listeneintrag(**kw):
    t = {"number": 1, "title": "t", "labels": [], "parent": None, "subIssuesSummary": None}
    t.update(kw)
    return t


@pytest.mark.parametrize("feld,wert", [
    ("subIssuesSummary", [1]), ("subIssuesSummary", {"total": "x"}), ("subIssuesSummary", {}),
    ("subIssuesSummary", {"total": 1}), ("subIssuesSummary", {"completed": 1}), ("labels", "x"), ("labels", [1]),
    ("parent", "x"), ("number", "1"), ("title", 5),
])
def test_lage_falsch_geformte_liste_exit_2(monkeypatch, capsys, feld, wert):
    rc, out, err = _lage(monkeypatch, capsys, LageGh(liste=[_listeneintrag(), _listeneintrag(**{feld: wert})]))
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")


@pytest.mark.parametrize("feld,wert", [
    ("subIssues", ["x"]), ("subIssues", {}), ("subIssues", {"nodes": []}), ("subIssues", {"totalCount": 0}),
    ("subIssues", {"nodes": "x"}), ("subIssues", {"nodes": ["x"]}),
    ("subIssues", {"nodes": [{"number": 2, "state": "?"}]}), ("subIssues", {"totalCount": "x"}),
    ("comments", "x"), ("comments", ["x"]), ("comments", [{"body": 5}]), ("labels", "x"), ("labels", [{"name": 1}]),
    ("body", 5), ("state", "WEIRD"), ("number", "1"), ("title", None),
])
def test_lage_falsch_geformtes_ticket_exit_2(monkeypatch, capsys, feld, wert):
    t = _tk(1)
    t[feld] = wert
    rc, out, err = _lage(monkeypatch, capsys, LageGh(tickets={"1": t}), "1")
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")


@pytest.mark.parametrize("prs", [
    ["x"], [{"number": "1", "state": "OPEN", "headRefName": "ticket/1-x"}], [{"number": 1, "state": "OPEN"}],
    [{"number": 1, "state": 3, "headRefName": "ticket/1-x"}],
])
def test_lage_falsch_geformte_pr_liste_exit_2(monkeypatch, capsys, prs):
    # Direktliste nur mit sortierbaren Eintraegen (Fake sortiert nach Nummer); das Kaputte kommt an der Such-Grenze.
    gh = LageGh(tickets={"1": _tk(1)}, prs=[p for p in prs if isinstance(p, dict) and isinstance(p.get("number"), int)])
    gh.seiten = _pr_seiten(prs)  # kaputte API-Antwort gezielt an der Such-Grenze einspeisen
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")


def test_lage_pr_antwort_keine_seitenliste_exit_2(monkeypatch, capsys):
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, {"number": 1})
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")


def test_lage_unvollstaendiger_baum_schlaegt_nie_schliessen_vor(monkeypatch, capsys):
    # gelieferte Kinder alle zu, totalCount groesser: unsichtbare Unter-Tickets koennen offen sein -> weiter
    gh = LageGh(tickets={"1": _tk(1, kinder=[(2, "CLOSED")], gesamt=3), "2": _tk(2, state="CLOSED")})
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and "WARNUNG" in err
    assert out.splitlines()[0].endswith("Vorschlag: weiter | Blockiert von: -")


# --- Marke `laeuft` (W-TS-10 E4): `start` setzt sie; blockedBy in `lage` -------------------------------------
# E7.11d (#2678): Der Legacy-`auf` und `weg` sind abgehaengt; ihre Marken-Faelle liegen im Archiv
# (`<Archiv>/tests/test_ticket_sitzung_auf_weg_auszug.py`). Hier bleibt der aktive `start`-Weg.

def _marken_aufrufe(gh):
    return [a for a in gh.aufrufe if a[:2] == ("issue", "edit")]


def test_laeuft_start_setzt_die_marke(ts_welt, monkeypatch):
    u, ts = ts_welt
    gh = FakeGh(ts)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "6", "sechs", "--worktrees-dir", str(u["wt"])]) == 0
    assert _marken_aufrufe(gh) == [("issue", "edit", "6", "--add-label", "laeuft")]


def test_laeuft_gescheiterter_aufruf_warnt_ohne_abbruch(ts_welt, monkeypatch, capsys):
    u, ts = ts_welt

    def gh(*args):
        if args[:2] == ("issue", "edit"):
            sys.exit("ABBRUCH: `gh issue edit` fehlgeschlagen: Netz weg Die Marke blieb unveraendert.")
        if args[:2] == ("api", "graphql"):
            return board_leer(args)
        raise AssertionError(args)

    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "7", "x", "--worktrees-dir", str(u["wt"])]) == 0
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "#7" in err and "laeuft" in err and "Netz weg" in err and "Ordner steht" in err
    assert (u["wt"] / "7").is_dir()


def test_laeuft_echtes_gh_issue_edit_hat_eigenen_folge_satz(monkeypatch):
    ts = _modul()
    monkeypatch.setattr(ts.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "kaputt"))
    with pytest.raises(SystemExit) as ex:
        ts._gh("issue", "edit", "7", "--add-label", "laeuft")
    assert "Ticket unveraendert" in str(ex.value) and "Nichts angelegt" not in str(ex.value)


def test_laeuft_permission_error_warnt_ohne_abbruch(ts_welt, monkeypatch, capsys):
    u, ts = ts_welt

    def laufen(cmd, **kwargs):
        if cmd[0] == "gh" and cmd[1:3] == ["issue", "edit"]:
            raise PermissionError("gh nicht erlaubt")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(ts.subprocess, "run", laufen)
    ts._laeuft_marke("7", True)
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "#7" in err and "laeuft" in err and "gh nicht erlaubt" in err
    assert "Ordner steht" in err


def test_laeuft_abbruch_vor_anlage_setzt_nichts(ts_welt, monkeypatch):
    u, ts = ts_welt
    (u["wt"] / "42").mkdir(parents=True)
    (u["wt"] / "42" / "fremd.txt").write_text("x", encoding="utf-8")
    gh = FakeGh(ts)
    monkeypatch.setattr(ts, "_gh", gh)
    with pytest.raises(SystemExit):
        ts.main(["start", "42", "t", "--worktrees-dir", str(u["wt"])])
    assert _marken_aufrufe(gh) == []


def _mit_blockern(t, nodes, gesamt=None):
    t["blockedBy"] = {"nodes": [{"id": "x", "number": n, "state": s, "title": "b", "url": "u"} for n, s in nodes],
                      "totalCount": len(nodes) if gesamt is None else gesamt}
    return t


def test_lage_liste_zeigt_nur_offene_blocker(monkeypatch, capsys):
    liste = [_mit_blockern(_listeneintrag(number=1), [(573, "OPEN"), (9, "CLOSED"), (574, "OPEN")]),
             _mit_blockern(_listeneintrag(number=2), [(9, "CLOSED")]),
             _listeneintrag(number=3), _listeneintrag(number=4, blockedBy=None)]
    gh = LageGh(liste=liste)
    rc, out, err = _lage(monkeypatch, capsys, gh)
    z = out.splitlines()
    assert rc == 0 and err == ""
    assert z[0].endswith(" | Blockiert von: #573, #574")
    assert all(x.endswith(" | Blockiert von: -") for x in z[1:4])
    assert "blockedBy" in gh.aufrufe[0][-1]


def test_lage_baum_zeigt_nur_offene_blocker(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _mit_blockern(_tk(1, kinder=[(2, "OPEN")]), [(573, "OPEN")]),
                         "2": _mit_blockern(_tk(2), [(9, "CLOSED")])})
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    z = out.splitlines()
    assert rc == 0 and err == ""
    assert z[0].endswith("Vorschlag: weiter | Blockiert von: #573") and z[1].endswith("| Blockiert von: -")
    assert "blockedBy" in next(a for a in gh.aufrufe if a[:2] == ("issue", "view"))[-1]


def test_lage_blocker_total_count_groesser_als_nodes_warnt_laut(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _mit_blockern(_tk(1), [(573, "OPEN")], gesamt=4)})
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and "WARNUNG" in err and "4 Blocker" in err and "nur 1" in err
    assert "Blockiert von: #573" in out


@pytest.mark.parametrize("wert", [
    ["x"], {}, {"nodes": []}, {"totalCount": 0}, {"nodes": "x", "totalCount": 0}, {"nodes": ["x"], "totalCount": 1},
    {"nodes": [{"number": 2, "state": "?"}], "totalCount": 1}, {"nodes": [], "totalCount": "x"},
])
def test_lage_falsch_geformtes_blocked_by_exit_2(monkeypatch, capsys, wert):
    t = _tk(1)
    t["blockedBy"] = wert
    rc, out, err = _lage(monkeypatch, capsys, LageGh(tickets={"1": t}), "1")
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")
    rc, out, err = _lage(monkeypatch, capsys, LageGh(liste=[_listeneintrag(blockedBy=wert)]))
    assert rc == 2 and out == "" and err.startswith("ABBRUCH:")


# --- Wert neuer Tickets (W-TS-10 T5, B5): Dringlichkeit beim Anlegen, Zaehlung in lage ----------

def test_b5_lage_zaehlt_ohne_wert_je_ebene(monkeypatch, capsys):
    def t(nr, parent, *marken):
        return {"number": nr, "title": "T", "labels": [{"name": m} for m in marken],
                "parent": {"number": parent} if parent else None, "subIssuesSummary": None}
    liste = [t(1, None, "dringlichkeit:d1"), t(2, None), t(3, None, "notwendigkeit:muss"),   # Wurzeln: 2 ohne
             t(4, 1, "notwendigkeit:soll"), t(5, 1), t(6, 1, "dringlichkeit:d2")]            # Unter: 2 ohne
    rc, out, err = _lage(monkeypatch, capsys, LageGh(liste=liste))
    assert rc == 0 and err == ""
    assert out.splitlines()[-1] == "3 Wurzel-Tickets offen, 2 ohne Dringlichkeit; 3 Unter-Tickets, 2 ohne notwendigkeit."


# --- Board-Abgleich (#970): nach den schreibenden Unterbefehlen, nie nach lage, Fehler nur Warnung ----------

def _board_aufrufe(gh):
    return [a for a in gh.aufrufe if a[:2] == ("api", "graphql")]


def test_board_abgleich_laeuft_nicht_nach_lage(monkeypatch, capsys):
    gh = LageGh(liste=[])
    rc, out, err = _lage(monkeypatch, capsys, gh)
    assert rc == 0
    assert not _board_aufrufe(gh)


def test_board_abgleich_fehler_ist_nur_warnung_exit_0(ts_welt, board_abgleich_frei, monkeypatch, capsys):
    u, ts = ts_welt

    def gh(*args):
        if args[:2] == ("api", "graphql"):
            sys.exit("ABBRUCH: `gh api` fehlgeschlagen: Netz weg Nichts angelegt.")
        return ""

    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "7", "x", "--worktrees-dir", str(u["wt"])]) == 0
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "Board-Abgleich" in err and "Netz weg" in err
    assert (u["wt"] / "7").is_dir()


@pytest.mark.parametrize("antwort", ["kein json", "[]", '{"errors": [{"message": "x"}]}', '{"data": null}',
                                     '{"data": {"organization": null}}'])
def test_board_abgleich_unbrauchbare_antwort_ist_nur_warnung(ts_welt, board_abgleich_frei, monkeypatch, capsys,
                                                             antwort):
    u, ts = ts_welt
    monkeypatch.setattr(ts, "_gh", lambda *a: antwort)
    ts._board_abgleich()
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "Board-Abgleich" in err


def test_board_abgleich_meldet_gesetzte_und_fehlende_option(ts_welt, board_abgleich_frei, monkeypatch, capsys):
    u, ts = ts_welt
    gesetzt = []

    def gh(*args):
        abfrage = next(a for a in args if a.startswith("query="))
        if "updateProjectV2ItemFieldValue" in abfrage:
            gesetzt.append(args)
            return json.dumps({"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "I1"}}}})
        if "items(" in abfrage:
            knoten = [{"id": "I1", "isArchived": False, "fieldValueByName": None,
                       "content": {"__typename": "Issue", "number": 1, "state": "OPEN",
                                   "labels": {"pageInfo": {"hasNextPage": False}, "nodes": [{"name": "laeuft"}]},
                                   "blockedBy": {"pageInfo": {"hasNextPage": False}, "nodes": []}}},
                      {"id": "I2", "isArchived": False, "fieldValueByName": None,
                       "content": {"__typename": "Issue", "number": 2, "state": "OPEN",
                                   "labels": {"pageInfo": {"hasNextPage": False}, "nodes": [{"name": "geparkt"}]},
                                   "blockedBy": {"pageInfo": {"hasNextPage": False}, "nodes": []}}}]
            return json.dumps({"data": {"organization": {"projectV2": {"items": {
                "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": knoten}}}}})
        return json.dumps({"data": {"organization": {"projectV2": {"id": "P", "field": {"id": "F", "options": [
            {"id": "a", "name": "Offen"}, {"id": "b", "name": "Läuft"}]}}}}})

    monkeypatch.setattr(ts, "_gh", gh)
    ts._board_abgleich()
    cap = capsys.readouterr()
    assert len(gesetzt) == 1
    assert "1 Status-Felder nachgezogen" in cap.out
    assert "WARNUNG" in cap.err and "'Geparkt' fehlt" in cap.err


def test_board_abgleich_gesperrt_ruft_gh_nie_und_meldet_laut(ts_welt, monkeypatch, capsys):
    """Testsperre aus tests/conftest.py (autouse): der Abgleich warnt laut und ruft gh nicht."""
    u, ts = ts_welt
    gh = FakeGh(ts)
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts.main(["start", "43", "x", "--worktrees-dir", str(u["wt"])]) == 0
    assert _board_aufrufe(gh) == []
    assert "gesperrt" in capsys.readouterr().err


# --- W1a: landen schreibt `landen_tests_gruen` und ruft den Abschluss-Baustein
#     (W-Dauerbewertung W1a-E1/E2) ----------------------------------------------------

def _w1a_naht(monkeypatch, posts, baustein_aufrufe, leser_ok=True):
    """Attrappen an den geteilten Nachbarmodulen (im-Prozess: `ticket_sitzung` laedt
    frisch, `pruefvorgang_zaehler`/`spuren_backend` teilt der Test-Prozess): Tor
    an, Bau-Huelle fest, Schreibweg merkt die POST-Bodies, Abschluss-Baustein
    abgefangen. `leser_ok=False` wirft am Leser (Backend aus). Kein Netz, kein
    echtes Langfuse."""
    sys.path.insert(0, str(SKRIPTE))
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)

    def baustein(welle_id, limit=None, bau_modelle=None, bewertete_huellen=frozenset()):
        baustein_aufrufe.append(welle_id)
        z = pz.PruefvorgangZaehlung(welle_id=str(welle_id))
        # W1a R5 (Audit 1): die Attrappe liefert den belastbaren Stand „alle drei
        # Werte geschrieben“ — die Ausgabensuche ist weg, der Stand am Objekt ist.
        z.wellen_werte_bewertung = SimpleNamespace(
            geschrieben=3, uebersprungen=0, abgeschnitten=False, fehler=(), ausfaelle=(),
            ohne_bau_huelle=False)
        z.wellen_werte_anlass = ""
        return z
    monkeypatch.setattr(pz, "drucke_abschluss_baustein", baustein)

    if not leser_ok:
        def kaputt(welle_id, limit=None):
            raise sb.SpurenBackendFehler(
                "Langfuse nicht erreichbar bei /api/public/v2/observations (URLError)")
        monkeypatch.setattr(sb, "laeufe_der_welle", kaputt)
        return
    huelle = {"id": "obs-bau", "trace_id": "tr-bau",
              "start_time": "2026-11-08T18:00:00+00:00",
              "extra": {"metadata": {"welle_id": "ticket-42", "anlass": "bau",
                                     "model": "m-1"}},
              "feedback_stats": None}
    monkeypatch.setattr(sb, "laeufe_der_welle",
                        lambda welle_id, limit=None: ([huelle], False))
    monkeypatch.setattr(sb, "score_haengen", lambda huelle, **kw: posts.append(kw))


def test_w1a_roter_testlauf_schreibt_null_vor_dem_abbruch(pw, monkeypatch):
    """Kein lokaler Testlauf und kein erfundener Score, Abschluss bleibt aktiv."""
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "False")
    _integritaet(ordner)
    posts, baustein_aufrufe = [], []
    _w1a_naht(monkeypatch, posts, baustein_aufrufe)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert posts == []
    assert "landen_tests_gruen nicht geschrieben: Vortest läuft am PR" in p.stdout
    assert baustein_aufrufe == ["ticket-42"]


def test_w1a_gruener_testlauf_schreibt_eins_baustein_ruft_mit_ticket_welle(pw, monkeypatch):
    """Abschluss-Baustein und Telemetrie bleiben, ohne lokalen Test-Score."""
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    posts, baustein_aufrufe = [], []
    _w1a_naht(monkeypatch, posts, baustein_aufrufe)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert posts == []
    assert baustein_aufrufe == ["ticket-42"]
    s = gh_state(w)
    assert s["merges"] == [1]
    kommentar = next(a for a in s["calls"] if a[:2] == ["issue", "comment"])
    body = kommentar[kommentar.index("--body") + 1]
    assert body.startswith("LANDE-TELEMETRIE Ticket #42: Vortest: GitHub-Prüfung ks-vortest")
    assert "PR #1." in body
    assert "Werte: Abschluss-Baustein geschrieben, landen_tests_gruen nicht geschrieben (Vortest läuft am PR)." in body
    assert "[landen] Kommentar am Ticket #42 nicht geschrieben" in p.stderr


def test_w1a_backend_aus_laut_und_landen_laeuft_weiter(pw, monkeypatch):
    """Ohne erreichbares Spuren-Backend bleibt die Landung und ihr Hinweis erhalten."""
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    posts, baustein_aufrufe = [], []
    _w1a_naht(monkeypatch, posts, baustein_aufrufe, leser_ok=False)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert posts == []
    assert "landen_tests_gruen nicht geschrieben" in p.stderr
    kommentar = next(a for a in gh_state(w)["calls"] if a[:2] == ["issue", "comment"])
    body = kommentar[kommentar.index("--body") + 1]
    assert "landen_tests_gruen nicht geschrieben" in body
    assert "Vortest: GitHub-Prüfung ks-vortest" in body
    assert gh_state(w)["merges"] == [1]


@pytest.mark.parametrize("ausgabe,erwartet", [
    ("1 failed, 9 passed in 1.23s", 10),
    ("9 passed in 0.5s", 9),
    ("11 passed, 1 skipped, 1 xfailed in 1s", 13),
    ("no tests ran in 0.1s", 0),
    ("1 error in 0.1s", 1),
    ("", None),
    ("_____ test_x fails _____\nkeine Summenzeile", None),
])
def test_w1a_testanzahl_aus_der_summenzeile(ausgabe, erwartet):
    """Die Testanzahl kommt aus der pytest-Summenzeile; fehlt sie, None (laut
    „Testanzahl unbekannt", nie still eine 0)."""
    ts = _modul()
    assert ts._tests_anzahl(ausgabe) == erwartet


def test_w1a_tests_laufen_liefert_ergebnis_und_dauer(tmp_path):
    """`_tests_laufen` gibt ein `TestErgebnis` zurück (gruen/anzahl/dauer), nicht
    nur wahr/falsch; die eigentliche Aufzählung läuft zu diesem Test einmal
    wirklich."""
    ts = _modul()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_eins.py").write_text(
        "def test_eins():\n    assert True\n", encoding="utf-8")
    ergebnis = ts._tests_laufen(tmp_path, ["tests/test_eins.py"])
    assert ergebnis.gruen is True
    assert ergebnis.anzahl == 1
    assert ergebnis.dauer_s > 0


def test_w1a_kommentar_scheitert_laut_ohne_abbruch(monkeypatch, capsys):
    """Fehlschlag des LANDE-TELEMETRIE-Kommentars gibt False und laut Zeile — kein
    Abbruch der Landung (gleiche Naht wie der Beispiel-Vermerk)."""
    ts = _modul()

    def gh(*args):
        sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen: 502")
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._issue_kommentar("42", "zeile", kopf="", name="landen") is False
    assert "[landen] Kommentar am Ticket #42 nicht geschrieben" in capsys.readouterr().err


# --- W1a R5 (Audit-Nachbesserungen): Stand aus der Zaehlung statt aus dem Text,
#     Import des Bausteins im Fehlerfang -----------------------------------------------

@pytest.mark.parametrize("fall,commits,bau,runs,gruende,erwartet", [
    ("bewertet", 2, 0, 0, [], "keine Bau-Hülle für ticket-42 gefunden, obwohl der Zweig 2"),
    ("bewertet", 0, 0, 0, [], None),
    ("bewertet", 2, 1, 1, [], None),
    ("bewertet", None, 0, 0, [], "Commit-Zahl nicht bestimmbar"),
    ("aus", 2, 0, 0, [], "Mitschrift aus und keine Bau-Hülle für ticket-42 gefunden"),
    ("aus", 2, 0, 3, [], "Mitschrift aus und keine Bau-Hülle für ticket-42 gefunden"),
    ("aus", 2, 1, 3, [], None),
    ("ausfall", 2, 0, 0, [], None),
    ("aus", 2, 0, 0, ["Abfrage fehlerhaft"], None),
    ("aus", 0, 0, 0, [], None),
    ("aus", None, 0, 0, [], "Commit-Zahl nicht bestimmbar"),
])
def test_abschluss_ohne_bau_huelle(monkeypatch, capsys, fall, commits, bau, runs,
                                  gruende, erwartet):
    ts = _modul()
    import pruefvorgang_zaehler as pz
    import langfuse_bewertung as lb
    z = pz.PruefvorgangZaehlung(welle_id="ticket-42", bau_huellen=bau,
                                runs_gesamt=runs, gruende=gruende)
    if fall == "bewertet":
        z.wellen_werte_bewertung = lb.WellenBewertung(welle_id="ticket-42")
        z.wellen_werte_bewertung.ohne_bau_huelle = bau == 0
        z.wellen_werte_anlass = ""
    else:
        z.wellen_werte_anlass = (pz.WELLEN_WERTE_ANLASS_AUS if fall == "aus" else
                                 pz.WELLEN_WERTE_ANLASS_AUSFALL)

    def baustein(welle_id, bewertete_huellen):
        assert welle_id == "ticket-42"
        if fall == "ausfall":
            print("[pruefvorgang_zaehler] Bewertung nicht geschrieben: Test-Ausfall", file=sys.stderr)
        return z

    gesehen = []
    monkeypatch.setattr(pz, "drucke_abschluss_baustein", baustein)
    monkeypatch.setattr(ts, "_commits_vor_main", lambda zweig: gesehen.append(zweig) or commits)
    stand = {}
    ts._abschluss_baustein("42", stand, "ticket/42-test")
    err = capsys.readouterr().err
    if erwartet is None:
        assert "[landen] Abschluss-Baustein:" not in err
    else:
        assert erwartet in err
        assert gesehen == ["ticket/42-test"]
        if commits == 2:
            assert "2 Commit(s) vor main" in err
            assert ("Bau-Läufe nicht mitgeschrieben" if fall == "aus" else
                    "Läufe unter anderer Kennung?") in err
    if fall == "ausfall":
        assert "Bewertung nicht geschrieben: Test-Ausfall" in err
    if bau or gruende or fall == "ausfall":
        assert gesehen == []
    assert "abschluss_baustein" in stand

def _r5_naht(monkeypatch):
    """Naht ohne Netz: der ECHTE Abschluss-Baustein laeuft, die Zaehlung ist eine
    reine `PruefvorgangZaehlung` und die Bewertung eine reine `WellenBewertung`;
    `KS_SPUREN_AN` wirkt wie an. Rueckgabe (pz, lb, bewertung) — an `bewertung`
    drehen die Tests den Schreibstand."""
    sys.path.insert(0, str(SKRIPTE))
    import pruefvorgang_zaehler as pz
    import langfuse_bewertung as lb
    monkeypatch.setattr(pz, "zaehle_audit_pruefvorgaenge",
                        lambda welle_id, limit=None: pz.PruefvorgangZaehlung(welle_id=str(welle_id)))
    bewertung = lb.WellenBewertung(welle_id="ticket-42")
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    monkeypatch.setattr(lb, "werte_fuer_welle",
                        lambda welle_id, **kw: bewertung)
    return pz, lb, bewertung


def test_w1a_r5_stand_geschrieben_trotz_summenwoert_uebersprungen(monkeypatch, capsys):
    """R5 (Audit 1): die reguläre Summenzeile „Geschriebene Werte: 3, übersprungene
    Werte: 0“ zählt als VOLLSTÄNDIG — der Stand kommt aus den gezählten Zahlen am
    Rückgabewert (`wellen_werte_*`), nicht aus dem Wort „übersprungen“ im Text."""
    pz, lb, bewertung = _r5_naht(monkeypatch)
    bewertung.geschrieben = 3
    bewertung.zeilen.append("Geschriebene Werte: 3, übersprungene Werte: 0")
    ts = _modul()
    stand = {}
    ts._abschluss_baustein(42, stand)
    assert "übersprungene Werte: 0" in capsys.readouterr().out
    assert stand["abschluss_baustein"] == "geschrieben"


def test_w1a_r5_stand_unvollstaendig_bei_zaehler_ueber_null(monkeypatch):
    """R5 (Audit 1): übersprungene Werte > 0 sind unvollständig — die gezählte
    Zahl entscheidet, nicht der Ausgabetext."""
    pz, lb, bewertung = _r5_naht(monkeypatch)
    bewertung.geschrieben = 2
    bewertung.uebersprungen = 1
    bewertung.zeilen.append("Geschriebene Werte: 2, übersprungene Werte: 1")
    ts = _modul()
    stand = {}
    ts._abschluss_baustein(42, stand)
    assert stand["abschluss_baustein"] == (
        "unvollständig (1 übersprungene(r) Wert(e) ohne ausgewiesenen Grund)")


def test_w1a_r5_tracing_aus_anlass_am_rueckgabewert_und_laut(monkeypatch, capsys):
    """R5 (Audit 1): ohne `KS_SPUREN_AN` setzt der echte Baustein den Anlass
    `tracing_aus` (E6a-Zeile bleibt), `ticket_sitzung` leitet denselben Stand ab."""
    pz, lb, bewertung = _r5_naht(monkeypatch)
    monkeypatch.setattr(pz, "_spuren_an", lambda: False)
    ergebnis = pz.drucke_abschluss_baustein("ticket-42")
    assert ergebnis.wellen_werte_anlass == pz.WELLEN_WERTE_ANLASS_AUS
    assert ergebnis.wellen_werte_bewertung is None
    assert "Mitschrift aus (KS_SPUREN_AN nicht an)" in capsys.readouterr().out
    ts = _modul()
    stand = {}
    ts._abschluss_baustein(42, stand)
    assert stand["abschluss_baustein"] == "nicht geschrieben (Tracing aus)"


def test_w1a_r5_bewertung_ausfall_anlass_grund_laut(monkeypatch, capsys):
    """R5 (Audit 1+3): scheitert die Bewertung, fail-open der echte Baustein mit
    Anlass `ausfall` und Grund — `ticket_sitzung` meldet das laut, steht nicht
    still, die Landung laeuft weiter."""
    pz, lb, bewertung = _r5_naht(monkeypatch)
    import spuren_backend as sb

    def plat(welle_id, **kw):
        raise sb.SpurenBackendFehler("Langfuse nicht erreichbar")
    monkeypatch.setattr(lb, "werte_fuer_welle", plat)
    ergebnis = pz.drucke_abschluss_baustein("ticket-42")     # fail-open: keine Ausnahme
    assert ergebnis.wellen_werte_anlass == pz.WELLEN_WERTE_ANLASS_AUSFALL
    assert ergebnis.wellen_werte_bewertung is None
    assert "Langfuse nicht erreichbar" in ergebnis.wellen_werte_ausfall_grund
    err = capsys.readouterr().err
    assert "[pruefvorgang_zaehler] Bewertung nicht geschrieben:" in err
    ts = _modul()
    stand = {}
    ts._abschluss_baustein(42, stand)
    assert stand["abschluss_baustein"].startswith("nicht geschrieben (")
    assert "Langfuse nicht erreichbar" in stand["abschluss_baustein"]


def test_w1a_r5_importfehler_bricht_die_landung_nicht_ab(monkeypatch, capsys):
    """R5 (Audit 3): der Import des Bausteins steht IM Fehlerfang — fehlt das
    Modul, ist der Baustein eine laute Zeile und die Landung laeuft weiter."""
    ts = _modul()
    monkeypatch.setitem(sys.modules, "pruefvorgang_zaehler", None)
    stand = {}
    ts._abschluss_baustein(42, stand)                        # wirft nichts
    err = capsys.readouterr().err
    assert "Abschluss-Baustein nicht ausgefuehrt (Import):" in err
    assert stand["abschluss_baustein"].startswith("nicht geschrieben (Import:")


# --- W1a Runde 6 (Audit Runde 2): Baustein immer, Kind-Codepage und Zeilenenden -----

def test_w1a_r6_baustein_laeuft_auch_bei_tracing_aus(monkeypatch, capsys):
    """Runde 6 (Audit 1): ohne `KS_SPUREN_AN` ruft `landen` den Baustein trotzdem
    auf - Zaehlung und "Modelle je Rolle" kommen, nur der Schreibteil ist aus;
    der Stand sagt sichtbar "nicht geschrieben (Tracing aus)"."""
    pz, lb, bewertung = _r5_naht(monkeypatch)
    monkeypatch.setattr(pz, "_spuren_an", lambda: False)
    baustein_orig = pz.drucke_abschluss_baustein
    aufrufe = []

    def spion(welle_id, limit=None, bau_modelle=None, bewertete_huellen=frozenset()):
        aufrufe.append(welle_id)
        return baustein_orig(welle_id, limit=limit, bau_modelle=bau_modelle,
                    bewertete_huellen=bewertete_huellen)
    monkeypatch.setattr(pz, "drucke_abschluss_baustein", spion)
    ts = _modul()
    stand = {}
    ts._abschluss_baustein(42, stand)
    assert aufrufe == ["ticket-42"]                  # der fruehe Abbruch ist weg
    out = capsys.readouterr().out
    assert "Mitschrift aus (KS_SPUREN_AN nicht an)" in out
    assert stand["abschluss_baustein"] == "nicht geschrieben (Tracing aus)"


def test_w1a_r6_tests_laufen_umlaute_und_zeilenenden(monkeypatch, tmp_path):
    """Runde 6 (Audit 3): das pytest-Kind bekommt `PYTHONIOENCODING=utf-8`
    (sonst zerlegt Windows die Umlaute), und die Kind-Ausgabe wird roh
    durchgereicht (kein `\\r\\r\\n` aus der Zeilenuebersetzung). Der Strom unten
    uebersetzt `\\n` fest nach `\\r\\n` - genau die Bedingung, unter der ein
    Text-Write verdoppelt."""
    ts = _modul()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_umlaut.py").write_text(
        'def test_umlaut():\n    print("Grüße")\n    assert False\n', encoding="utf-8")
    roh = io.BytesIO()
    strom = io.TextIOWrapper(roh, encoding="utf-8", newline="\r\n", write_through=True)
    monkeypatch.setattr(sys, "stdout", strom)
    ergebnis = ts._tests_laufen(tmp_path, ["tests/test_umlaut.py"])
    strom.flush()
    ausgabe = roh.getvalue().decode("utf-8")
    assert ergebnis.gruen is False
    assert "Grüße" in ausgabe
    assert "\r\r\n" not in ausgabe


def test_w1a_r8_pytest_mitlaufend_ohne_last_und_schlafen():
    baum = ast.parse((SKRIPTE / "ticket_sitzung.py").read_text(encoding="utf-8-sig"))
    funktion = next(n for n in ast.walk(baum)
                    if isinstance(n, ast.FunctionDef) and n.name == "_pytest_mitlaufend")
    verboten = {"sleep", "startauskunft", "ressourcen_lesen", "vorstart_befund", "ci_testweg"}
    for n in ast.walk(funktion):
        if isinstance(n, ast.Call):
            name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
            assert name not in verboten


# --- W1b-E1: NO-GO-Vermerke und "Folge von" (Ticket #1501) -------------------------

def _vermerk_uebergabe(no_go="keine NO-GO", folge="keins"):
    """Uebergabe-Text mit allen neun Pflicht-Abschnitten; die zwei W1b-Abschnitte gefuellt."""
    ts = _modul()
    teile = []
    for kopf in ts.UEBERGABE_PFLICHT_ABSCHNITTE:
        if kopf == ts.NO_GO_UEBERSCHRIFT:
            inhalt = no_go
        elif kopf == ts.FOLGE_UEBERSCHRIFT:
            inhalt = folge
        elif kopf == "Prüf-Funde":
            # #3236 E9.4: NO-GO-Vermerke testen eine andere Spur als Inventare.
            inhalt = "entfällt, weil auditfreier Stand-Nachzug der Testwelt"
        else:
            inhalt = "keine"
        teile.append("## %s\n%s\n\n" % (kopf, inhalt))
    return "".join(teile)


def _vermerk_naht(monkeypatch):
    """Langfuse-Naht: Mitschrift an, Wellen-Lesen leer, `fund_schreiben` als Spion. Rueckgabe: Aufrufe."""
    import langfuse_bewertung as lb
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: ([], False))
    aufrufe = []
    monkeypatch.setattr(lb, "fund_schreiben",
                        lambda *a: aufrufe.append(a) or ("obs-%s-%d" % (a[0], a[1]), "ok"))
    monkeypatch.setattr(lb, "paar_signal", lambda pid: "kein Wert (Test-Backend)")
    return aufrufe


@pytest.mark.parametrize("paar_fehler", [False, True])
def test_paar_signal_nur_nach_stimmte_und_fehler_fail_soft(monkeypatch, capsys, paar_fehler):
    ts = _modul()
    import langfuse_bewertung as lb
    aufrufe = _vermerk_naht(monkeypatch)
    paare = []

    def paar(pid):
        # fund muss bereits erfolgreich gewesen sein.
        assert aufrufe[-1] == (pid, 0, "bestaetigt", "Grund")
        paare.append(pid)
        if paar_fehler:
            raise lb.spuren_backend.SpurenBackendFehler("HTTP 500\nBackend aus")
        return "go_paar_signal=uebersehen geschrieben"

    monkeypatch.setattr(lb, "paar_signal", paar)
    bewertet = ts._vermerke_schreiben([
        ("abc123", 0, "stimmte", "Grund"),
        ("abc124", 1, "stimmte-nicht", "nein"),
        ("abc125", 0, "beobachtung", "offen"),
    ], schreiben=True)
    assert bewertet == {"obs-abc123-0", "obs-abc124-1"}   # beobachtung schreibt nichts
    assert paare == ["abc123"]
    assert aufrufe == [("abc123", 0, "bestaetigt", "Grund"),
                       ("abc124", 1, "verworfen", "nein")]
    ausgabe = capsys.readouterr()
    if paar_fehler:
        assert ausgabe.err == "[landen] paar_signal abc123 nicht geschrieben: HTTP 500 Backend aus\n"
    else:
        assert ausgabe.err == ""
        assert "go_paar_signal=uebersehen geschrieben" in ausgabe.out


def test_paar_signal_nicht_nach_fehlgeschlagenem_fund(monkeypatch, capsys):
    ts = _modul()
    import langfuse_bewertung as lb
    _vermerk_naht(monkeypatch)
    paare = []

    def fund(*args):
        raise lb.spuren_backend.SpurenBackendFehler("HTTP 500")

    monkeypatch.setattr(lb, "fund_schreiben", fund)
    monkeypatch.setattr(lb, "paar_signal", lambda pid: paare.append(pid))
    assert ts._vermerke_schreiben([("abc123", 0, "stimmte", "")], schreiben=True) == set()
    assert paare == []
    assert "NO-GO-Vermerk abc123 Platz 0 nicht geschrieben: HTTP 500" in capsys.readouterr().err


def test_w1b_e1_zwei_vermerke_schreiben_zwei_fund_werte(monkeypatch, capsys):
    """A4: zwei Vermerkzeilen erzeugen zwei `fund_bestaetigt`-Werte (stimmte -> 1,
    stimmte-nicht -> 0, Grund = Rest der Zeile)."""
    ts = _modul()
    aufrufe = _vermerk_naht(monkeypatch)
    ts._landen_vermerke(
        "42", _vermerk_uebergabe("abc123 0 stimmte\nabc124   1   stimmte-nicht  Grund text"))
    assert aufrufe == [("abc123", 0, "bestaetigt", ""),
                       ("abc124", 1, "verworfen", "Grund text")]
    assert "Folge von: keins" in capsys.readouterr().out


def test_w1b_e1_leerer_nogo_abschnitt_bricht_mit_namen_ab(tmp_path, monkeypatch):
    """A4: ein leerer Abschnitt `NO-GO-Vermerke` bricht das Landen mit seinem Namen ab."""
    ts = _modul()
    monkeypatch.setattr(ts, "_exclude_pfad", lambda o: tmp_path / "exclude")
    (tmp_path / "Uebergabe.md").write_text(_vermerk_uebergabe(no_go=""), encoding="utf-8")
    text, meldung = ts._uebergabe_lesen(tmp_path)
    assert text is None and "NO-GO-Vermerke" in meldung and "Folge von" not in meldung


def test_w1b_e1_leerer_folge_abschnitt_bricht_mit_namen_ab(tmp_path, monkeypatch):
    ts = _modul()
    monkeypatch.setattr(ts, "_exclude_pfad", lambda o: tmp_path / "exclude")
    (tmp_path / "Uebergabe.md").write_text(_vermerk_uebergabe(folge=""), encoding="utf-8")
    text, meldung = ts._uebergabe_lesen(tmp_path)
    assert text is None and "Folge von" in meldung and "NO-GO-Vermerke" not in meldung


def test_w1b_e1_keine_nogo_schreibt_keinen_wert(monkeypatch, capsys):
    ts = _modul()
    aufrufe = _vermerk_naht(monkeypatch)
    ts._landen_vermerke("42", _vermerk_uebergabe("keine NO-GO", "keins"))
    assert aufrufe == []
    assert "Folge von: keins" in capsys.readouterr().out


def test_w1b_e1_beobachtung_ohne_wert(monkeypatch, capsys):
    ts = _modul()
    aufrufe = _vermerk_naht(monkeypatch)
    ts._landen_vermerke("42", _vermerk_uebergabe("abc123 1 beobachtung nur gesehen"))
    assert aufrufe == []
    assert "beobachtung, kein Wert" in capsys.readouterr().out


def test_w1b_e1_unlesbare_zeile_laut_ohne_abbruch(monkeypatch, capsys):
    """Falsches Format/Platz/Wort: laute Zeile mit Zeilentext, die lesbare Zeile laeuft."""
    ts = _modul()
    aufrufe = _vermerk_naht(monkeypatch)
    ts._landen_vermerke(
        "42", _vermerk_uebergabe("abc123 1 stimmte\nabc124 2 stimmte\nabc125 0 quatsch"))
    assert aufrufe == [("abc123", 1, "bestaetigt", "")]
    err = capsys.readouterr().err
    assert "abc124 2 stimmte" in err and "abc125 0 quatsch" in err
    assert err.count("NO-GO-Vermerk nicht lesbar") == 2


@pytest.mark.parametrize("zeilen, erwartet", [
    (["PR #12 uebersehen"], [("PR", 12, "uebersehen")]),
    (["Ticket #7 umfeld"], [("Ticket", 7, "umfeld")]),
    (["keins"], []),
    (["  PR   #12   UEBERSEHEN  "], [("PR", 12, "uebersehen")]),
    (["Ticket #3 umfeld", "PR #4 uebersehen"],
     [("Ticket", 3, "umfeld"), ("PR", 4, "uebersehen")]),
])
def test_w1b_e1_folge_von_parser(zeilen, erwartet):
    ts = _modul()
    assert ts._folge_von_lesen(zeilen) == (erwartet, [])


def test_w1b_e1_folge_von_zeile_wird_ausgegeben(monkeypatch, capsys):
    ts = _modul()
    _vermerk_naht(monkeypatch)
    ts._landen_vermerke("42", _vermerk_uebergabe("keine NO-GO", "Ticket #7 umfeld"))
    out = capsys.readouterr().out
    assert "Folge von: Ticket #7 umfeld" in out


def test_w1b_e1_fehlender_vermerk_als_einfuege_zeile(monkeypatch, capsys):
    """Ein NO-GO-Lauf aus (gefaelschtem) Langfuse ohne Vermerk ergibt eine fertige
    Einfuege-Zeile; er blockiert nicht (Router-Wahl B5 Nr. 2)."""
    ts = _modul()
    import langfuse_bewertung as lb
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    huelle = {"id": "h1", "start_time": "2026-11-11T10:00:00Z",
              "extra": {"metadata": {"welle_id": "ticket-42", "pruefung_id": "abc999",
                                     "pruef_platz": 1}},
              "feedback_stats": {sb.URTEIL_NAME: {"n": 1, "values": {"NO-GO": 1}}}}
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: ([huelle], False))
    monkeypatch.setattr(lb, "fund_schreiben", lambda *a: ("obs", "ok"))
    ts._landen_vermerke("42", _vermerk_uebergabe("keine NO-GO", "keins"))
    err = capsys.readouterr().err
    assert ("FEHLENDER NO-GO-VERMERK Ticket #42: abc999 1 "
            "stimmte|stimmte-nicht|beobachtung <Grund>") in err


def _huelle_nogo(pruefung_id, platz):
    import spuren_backend as sb
    return {"id": "h-%s" % pruefung_id, "start_time": "2026-11-11T10:00:00Z",
            "extra": {"metadata": {"welle_id": "ticket-42", "pruefung_id": pruefung_id,
                                   "pruef_platz": platz}},
            "feedback_stats": {sb.URTEIL_NAME: {"n": 1, "values": {"NO-GO": 1}}}}


def test_w1b_e1_zaehlzeile_bei_null_huellen_mit_zusatz(monkeypatch, capsys):
    ts = _modul()
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: ([], False))
    ts._fehlende_vermerke("42", [])
    err = capsys.readouterr().err
    assert ("NO-GO-Abgleich ticket-42: 0 Laeufe, 0 NO-GO, 0 ohne Vermerk, 0 ohne Kennung - keine Laeufe "
            "unter dieser welle_id; liefen Pruefungen mit eigener --welle-id, fehlen sie hier") in err


def test_w1b_e1_zaehlzeile_zwei_nogo_einer_ohne_vermerk(monkeypatch, capsys):
    ts = _modul()
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    huellen = [_huelle_nogo("abc111", 0), _huelle_nogo("abc222", 1)]
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: (huellen, False))
    ts._fehlende_vermerke("42", [("abc111", 0, "stimmte", "")])
    err = capsys.readouterr().err
    assert "NO-GO-Abgleich ticket-42: 2 Laeufe, 2 NO-GO, 1 ohne Vermerk, 0 ohne Kennung" in err
    assert "keine Laeufe unter" not in err


def test_w1b_e1_zaehlzeile_nogo_ohne_kennung(monkeypatch, capsys):
    ts = _modul()
    import pruefvorgang_zaehler as pz
    import spuren_backend as sb
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    h = _huelle_nogo("x", 0)
    del h["extra"]["metadata"]["pruefung_id"]
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda welle_id: ([h], False))
    ts._fehlende_vermerke("42", [])
    err = capsys.readouterr().err
    assert "1 NO-GO, 0 ohne Vermerk, 1 ohne Kennung" in err


def test_w1b_e1_probelauf_schreibt_keinen_wert(monkeypatch, capsys):
    ts = _modul()
    aufrufe = _vermerk_naht(monkeypatch)
    ts._landen_vermerke("42", _vermerk_uebergabe("abc123 0 stimmte"), schreiben=False)
    assert aufrufe == []
    assert "Probelauf, kein Wert geschrieben" in capsys.readouterr().out


# --- W2-E2: "Folge von ... uebersehen" -> fehler_uebersehen (Ticket #1505) ----------

def _uebersehen_naht(monkeypatch, zweig="ticket/1400-frueher",
                     merged_at="2026-11-05T12:00:00Z"):
    """Wie `_vermerk_naht`, dazu `lb.fehler_uebersehen` als Spion und gh gefaelscht (kein Netz)."""
    import langfuse_bewertung as lb
    import welle_merge as wm
    _vermerk_naht(monkeypatch)
    aufrufe = []

    def spion(*a, **kw):
        aufrufe.append(a + ((kw,) if kw else ()))
        return lb.UebersehenErgebnis(welle_id="ticket-%s" % a[0], pruefung_id="pid000000001",
                                     geschrieben=[("pid000000001", 0), ("pid000000001", 1)])
    monkeypatch.setattr(lb, "fehler_uebersehen", spion)
    gh = []

    def gh_json(args, cwd):
        gh.append(args)
        if not zweig:
            return None, "gh pr view gescheitert"
        if args[1] == "list":
            return [{"number": 1700, "mergedAt": "2026-11-05T12:00:00Z"},
                    {"number": 1600, "mergedAt": "2026-11-01T12:00:00Z"}], ""
        return {"headRefName": zweig, "mergedAt": merged_at}, ""
    monkeypatch.setattr(wm, "_gh_json", gh_json)
    return aufrufe, gh


def _lesen_und_schreiben(ts, uebergabe, schreiben=True):
    """Formpruefung (Lesen) und danach der Schreib-Aufruf wie in `cmd_landen` nach der Landung."""
    folge = ts._landen_vermerke("1505", uebergabe, schreiben=schreiben)
    ts._folge_uebersehen_schreiben("1505", folge)
    return folge


def test_w2e2_pr_uebersehen_ruft_mit_abgebildeter_ticketnummer(monkeypatch, capsys):
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="PR #1700 uebersehen"))
    assert aufrufe == [("1400", "PR", 1700, "1505",
                        {"bis": datetime(2026, 11, 5, 12, tzinfo=timezone.utc),
                         "ab": datetime(2026, 11, 1, 12, tzinfo=timezone.utc)})]
    assert gh == [["pr", "view", "1700", "--json", "headRefName,mergedAt"],
                  ["pr", "list", "--head", "ticket/1400-frueher", "--state", "merged", "--json",
                   "number,mergedAt", "--limit", "100"]]
    assert "fehler_uebersehen an 2 GO-Plaetze von ticket-1400 (Pruefung pid000000001)" \
        in capsys.readouterr().out


def test_w2e2_pr_nicht_gemergt_laut_ohne_aufruf(monkeypatch, capsys):
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch, merged_at=None)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="PR #1700 uebersehen"))
    assert aufrufe == [] and len(gh) == 1
    assert "PR #1700 nicht auf ein Ticket abbildbar (PR nicht gemergt)" \
        in capsys.readouterr().err


def test_w2e2_pr_ohne_audit_im_fenster_laut(monkeypatch, capsys):
    ts = _modul()
    import langfuse_bewertung as lb
    _uebersehen_naht(monkeypatch)
    monkeypatch.setattr(lb, "fehler_uebersehen", lambda *a, **kw: lb.UebersehenErgebnis(
        welle_id="ticket-1400"))
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="PR #1700 uebersehen"))
    cap = capsys.readouterr()
    assert ("keine Audit-Pruefung zu PR #1700 (ticket-1400) vor dessen Landung gefunden"
            in cap.err)
    assert "fehler_uebersehen an " not in cap.out


def test_w2e2_ticket_uebersehen_braucht_kein_gh(monkeypatch):
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    assert aufrufe == [("1400", "Ticket", 1400, "1505")] and gh == []


def test_w2e2_umfeld_schreibt_nichts(monkeypatch, capsys):
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="PR #1700 umfeld"))
    assert aufrufe == [] and gh == []
    assert "umfeld: kein Wert" in capsys.readouterr().out


def test_w2e2_probelauf_schreibt_nichts(monkeypatch, capsys):
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch)
    folge = ts._landen_vermerke("1505", _vermerk_uebergabe(folge="PR #1700 uebersehen"),
                                schreiben=False)
    assert folge == [("PR", 1700, "uebersehen")]
    assert aufrufe == [] and gh == []


def test_w2e2_formpruefung_liest_schreibt_aber_nicht(monkeypatch, capsys):
    """Einwand Audit R2: `_landen_vermerke` (Formpruefung, vor Testlauf/Landung) schreibt nichts."""
    ts = _modul()
    aufrufe, gh = _uebersehen_naht(monkeypatch)
    folge = ts._landen_vermerke("1505", _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    assert folge == [("Ticket", 1400, "uebersehen")]
    assert aufrufe == [] and gh == []
    assert "Folge von: Ticket #1400 uebersehen" in capsys.readouterr().out


def _folge_ticket(w, monkeypatch):
    """Ticket 42 mit `Folge von: Ticket #1400 uebersehen`; `lb.fehler_uebersehen` als Spion."""
    import langfuse_bewertung as lb
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    _nachlese_spion(monkeypatch)
    pfad = ordner / "Uebergabe.md"
    text = pfad.read_text(encoding="utf-8")
    text = re.sub(r"(## Folge von\n)[^\n]*", r"\1Ticket #1400 uebersehen", text)
    pfad.write_text(text, encoding="utf-8")
    aufrufe = []
    monkeypatch.setattr(lb, "fehler_uebersehen", lambda *a: aufrufe.append(a) or
                        lb.UebersehenErgebnis(welle_id="ticket-1400", geschrieben=[("p", 1), ("p", 2)],
                                              pruefung_id="pid000000001"))
    return aufrufe


def test_w2e2_landung_gelingt_fehler_uebersehen_geschrieben(pw, monkeypatch):
    w = pw
    aufrufe = _folge_ticket(w, monkeypatch)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert aufrufe == [("1400", "Ticket", 1400, "42")]


def test_w2e2_landung_scheitert_kein_fehler_uebersehen(pw, monkeypatch):
    """Audit R2 (1): scheitert die Landung, bleibt die Belastung der frueheren Pruefer aus."""
    w = pw
    aufrufe = _folge_ticket(w, monkeypatch)
    _landen.mergify_setzen(w, "ROT")
    p = tool(w, "landen", "42")
    assert p.returncode != 0, p.stdout + p.stderr
    assert gh_state(w)["merges"] == []
    assert aufrufe == []


def test_w2e2_nur_pruefen_kein_fehler_uebersehen(pw, monkeypatch):
    w = pw
    aufrufe = _folge_ticket(w, monkeypatch)
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert "Folge von: Ticket #1400 uebersehen" in p.stdout, p.stdout + p.stderr
    assert aufrufe == []


def test_w2e2_langfuse_ausfall_und_kein_audit_laut(monkeypatch, capsys):
    ts = _modul()
    import langfuse_bewertung as lb
    import spuren_backend as sb
    _uebersehen_naht(monkeypatch)

    def kaputt(*a):
        raise sb.SpurenBackendFehler("Langfuse aus")
    monkeypatch.setattr(lb, "fehler_uebersehen", kaputt)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    assert "Langfuse nicht erreichbar fuer ticket-1400: Langfuse aus" in capsys.readouterr().err
    monkeypatch.setattr(lb, "fehler_uebersehen",
                        lambda *a: lb.UebersehenErgebnis(welle_id="ticket-1400"))
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    assert "keine Audit-Pruefung zu ticket-1400 in Langfuse gefunden" in capsys.readouterr().err


def test_w2e2_abgeschnitten_laut_nicht_geschrieben(monkeypatch, capsys):
    ts = _modul()
    import langfuse_bewertung as lb
    _uebersehen_naht(monkeypatch)
    monkeypatch.setattr(lb, "fehler_uebersehen", lambda *a: lb.UebersehenErgebnis(
        welle_id="ticket-1400", abgeschnitten=True))
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    cap = capsys.readouterr()
    assert ("fehler_uebersehen ticket-1400 nicht geschrieben: Huellen-Liste abgeschnitten "
            "(Grenze 1000), Ziel ungewiss") in cap.err
    assert "fehler_uebersehen an " not in cap.out and "keine Audit-Pruefung" not in cap.err


def test_w2e2_mitschrift_aus_schreibt_nichts_laut(monkeypatch, capsys):
    ts = _modul()
    import pruefvorgang_zaehler as pz
    aufrufe, _gh = _uebersehen_naht(monkeypatch)
    monkeypatch.setattr(pz, "_spuren_an", lambda: False)
    _lesen_und_schreiben(ts, _vermerk_uebergabe(folge="Ticket #1400 uebersehen"))
    assert aufrufe == []
    assert "KS_SPUREN_AN nicht an" in capsys.readouterr().err


# --- W2-E1: landen ruft die Nachlese (merge_tests_gruen) fail-soft ------------------

def _nachlese_spion(monkeypatch, wirft=None):
    """Tor offen, Abschluss-Baustein und Bau-Huelle wie bei W1a gefaelscht, `lb.nachlese` als Spion."""
    import langfuse_bewertung as lb
    posts, baustein = [], []
    _w1a_naht(monkeypatch, posts, baustein)
    aufrufe = []

    def spion(ordner=None):
        aufrufe.append(ordner)
        if wirft:
            raise wirft
        return lb.NachleseErgebnis(gelesen=3, geschrieben=1, gruen=1)
    monkeypatch.setattr(lb, "nachlese", spion)
    return aufrufe


def test_w2e1_landen_ruft_nachlese_nach_der_landung(pw, monkeypatch):
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    aufrufe = _nachlese_spion(monkeypatch)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["merges"] == [1]
    assert len(aufrufe) == 1
    assert "[landen] Nachlese Merge-Tests: gelesen 3 · schon vorhanden 0 · aus Merker 0 · neu geschrieben 1 (gruen 1 / rot 0)" in p.stdout


def test_w2e1_nur_pruefen_ruft_nachlese_nicht(pw, monkeypatch):
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    aufrufe = _nachlese_spion(monkeypatch)
    p = tool(w, "landen", "42", "--nur-pruefen")
    assert p.returncode in (0, 2), p.stdout + p.stderr
    assert aufrufe == []
    assert gh_state(w)["merges"] == []


def test_w2e1_ausnahme_in_nachlese_bricht_landen_nicht_ab(pw, monkeypatch):
    w = pw
    ordner = ticket(w)
    _test_dateien(ordner, "True")
    _integritaet(ordner)
    aufrufe = _nachlese_spion(monkeypatch, wirft=RuntimeError("gh weg"))
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["merges"] == [1] and len(aufrufe) == 1
    assert "[landen] merge_tests_gruen: Nachlese nicht ausgefuehrt (RuntimeError): gh weg" in p.stderr


def test_w2e1_tor_aus_und_einzelfehler_laut(monkeypatch, capsys):
    import langfuse_bewertung as lb
    import pruefvorgang_zaehler as pz
    ts = _modul()
    aufrufe = []
    monkeypatch.setattr(lb, "nachlese", lambda **kw: aufrufe.append(kw) or lb.NachleseErgebnis(
        fehler=["Lauf 5: gh run view gescheitert"], warnungen=["Liste voll: 1000 Laeufe"]))
    monkeypatch.setattr(pz, "_spuren_an", lambda: False)
    assert ts._merge_nachlese() is None and aufrufe == []
    assert "Nachlese uebersprungen" in capsys.readouterr().err
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    assert ts._merge_nachlese() is not None and len(aufrufe) == 1
    ausgabe = capsys.readouterr()
    assert "Nachlese Merge-Tests" in ausgabe.out
    assert "[landen] merge_tests_gruen: Lauf 5: gh run view gescheitert" in ausgabe.err
    assert "[landen] merge_tests_gruen: Warnung: Liste voll: 1000 Laeufe" in ausgabe.err


# --- lage <nr> --angebote (SYS-ANGEBOT-01 E2, Abnahme-Beispiele 1-5): gh gefaelscht, Merk-Datei in tmp ----------

def _angebote(monkeypatch, capsys, tmp_path, gh, nr="100", *extra):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "wt"))
    return _lage(monkeypatch, capsys, gh, nr, "--angebote", *extra)


def _pr_gemergt(nr):
    return {"number": 900 + nr, "state": "MERGED", "headRefName": "ticket/%d-x" % nr}


def _eltern(kinder, **kw):
    return _tk(100, "Eltern", kinder=kinder, **kw)


# SYS-ANGEBOT-03 (#2097): "schließen" kommt nur nach bestandener Gegenprobe - ein sauberer Abschluss-Stand am Ticket.
STAND_SAUBER = "## Stand 2026-11-13 (ticket-1)\nFertig: Test grün.\nWartet auf Hans: Nichts\n"


def test_angebote_bsp1_letztes_kind_gelandet_bietet_schliessen_an(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, "A", comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, err) == (0, "")
    assert out == "Angebot fällig (schließen): #11\n"


def test_angebote_gegenprobe_schreibt_je_urteil_eine_protokollzeile(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN"), (12, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER]),
                         "12": _tk(12, comments=["Stopp (5): nicht gelandet.\n"])}, prs=[_pr_gemergt(11), _pr_gemergt(12)])
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (schließen): #11\n"
    zeilen = (tmp_path / "angebote_gegenprobe.log").read_text(encoding="utf-8").splitlines()
    assert [z.split(" · ")[1:5] for z in zeilen] == [["#100", "#11", "durch", "-"], ["#100", "#12", "gesperrt", "S5"]]
    assert all(len(z.split(" · ")[5]) <= 120 for z in zeilen)


def test_angebote_bsp2_zwei_kinder_gebuendelt_in_einer_zeile(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(12, "OPEN"), (13, "OPEN")]), "12": _tk(12, comments=[STAND_SAUBER]),
                         "13": _tk(13, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(12), _pr_gemergt(13)])
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (schließen): #12, #13\n"


def test_angebote_bsp3_oeffnen_nur_ohne_blocker(monkeypatch, capsys, tmp_path):
    frei = _tk(21, "E")
    blockiert = _tk(22, "G")
    blockiert["blockedBy"] = {"nodes": [{"number": 9, "state": "OPEN"}], "totalCount": 1}
    gh = LageGh(tickets={"100": _eltern([(21, "OPEN"), (22, "OPEN")]), "21": frei, "22": blockiert})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (öffnen): #21\n"            # #22 ("Blockiert von: #9") kommt nicht vor
    nur_blockiert = LageGh(tickets={"100": _eltern([(22, "OPEN")]), "22": blockiert})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path / "zwei", nur_blockiert)
    assert rc == 0 and out == ""


def test_angebote_bsp3b_geschlossen_mit_ordner_bietet_abraeumen_an(monkeypatch, capsys, tmp_path):
    (tmp_path / "wt" / "31").mkdir(parents=True)                             # #31 hat noch seinen Ordner, #32 nicht
    gh = LageGh(tickets={"100": _eltern([(31, "CLOSED"), (32, "CLOSED")], comments=[STAND_SAUBER]), "31": _tk(31, state="CLOSED"),
                         "32": _tk(32, state="CLOSED")})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (schließen): #100\nAngebot fällig (abräumen): #31\n"


def test_angebote_oeffnen_nicht_wenn_ordner_schon_steht(monkeypatch, capsys, tmp_path):
    (tmp_path / "wt" / "41").mkdir(parents=True)                             # #41 laeuft schon, #42 nicht
    gh = LageGh(tickets={"100": _eltern([(41, "OPEN"), (42, "OPEN")]), "41": _tk(41), "42": _tk(42)})
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (öffnen): #42\n"


def test_angebote_oeffnen_nicht_bei_marke_laeuft_auch_ohne_ordner(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(61, "OPEN"), (62, "OPEN")]), "61": _tk(61, labels=["laeuft"]),
                         "62": _tk(62)})                                         # kein Ordner fuer #61 (anderer Ort)
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "Angebot fällig (öffnen): #62\n"


def test_angebote_marke_dauer_bekommt_nie_ein_angebot(monkeypatch, capsys, tmp_path):
    (tmp_path / "wt" / "52").mkdir(parents=True)
    gh = LageGh(tickets={"100": _eltern([(51, "OPEN"), (52, "CLOSED"), (53, "OPEN")]),
                         "51": _tk(51, labels=["dauer"]), "52": _tk(52, state="CLOSED", labels=["dauer"]),
                         "53": _tk(53, labels=["dauer"])}, prs=[_pr_gemergt(53)])
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == ""                                             # weder öffnen (51) noch abräumen (52) noch schließen (53)


def test_angebote_bsp4_gleicher_stand_kommt_einmal_auch_in_neuer_sitzung(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    _, erst, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert erst != ""
    merk = tmp_path / "merk" / "angebote_merk_100.json"
    assert json.loads(merk.read_text(encoding="utf-8")) == {"fingerabdruck": "100|11/schließen"}
    rc, zweit, _ = _angebote(monkeypatch, capsys, tmp_path, gh)               # frisch geladenes Modul = neue Sitzung
    assert rc == 0 and zweit == ""
    # Stand aendert sich (#12 wird frei): neues Angebot, beide in einer Zeile je Art
    gh2 = LageGh(tickets={"100": _eltern([(11, "OPEN"), (12, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER]),
                         "12": _tk(12)}, prs=[_pr_gemergt(11)])
    rc, dritt, _ = _angebote(monkeypatch, capsys, tmp_path, gh2)
    assert rc == 0 and dritt == "Angebot fällig (schließen): #11\nAngebot fällig (öffnen): #12\n"


def test_angebote_nichts_faellig_keine_ausgabe_leerer_stand_wird_gemerkt(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, kinder=[(12, "OPEN")]), "12": _tk(12)},
                prs=[{"number": 5, "state": "OPEN", "headRefName": "ticket/12-x"}])
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert (rc, out, err) == (0, "", "")
    merk = tmp_path / "merk" / "angebote_merk_100.json"
    assert json.loads(merk.read_text(encoding="utf-8")) == {"fingerabdruck": "100|"}


def test_angebote_gleiches_angebot_nach_leerem_zwischenstand_kommt_wieder(monkeypatch, capsys, tmp_path):
    faellig = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    leer = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11)},
                  prs=[{"number": 5, "state": "OPEN", "headRefName": "ticket/11-x"}])
    assert _angebote(monkeypatch, capsys, tmp_path, faellig)[1] != ""
    assert _angebote(monkeypatch, capsys, tmp_path, leer)[1] == ""
    rc, wieder, _ = _angebote(monkeypatch, capsys, tmp_path, faellig)
    assert rc == 0 and wieder == "Angebot fällig (schließen): #11\n"


def test_angebote_nachmerken_merkt_erst_wenn_der_aufrufer_es_ausfuehrt(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "wt"))
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    ts = _modul()
    monkeypatch.setattr(ts, "_gh", gh)
    nachmerken = []
    text, grund = ts._lage_text("100", angebote=True, nachmerken=nachmerken)
    assert grund is None and text == "Angebot fällig (schließen): #11" and len(nachmerken) == 1
    merk = tmp_path / "merk" / "angebote_merk_100.json"
    assert not merk.exists()                                                  # Text im Puffer: noch nicht zugestellt
    nachmerken[0]()
    assert json.loads(merk.read_text(encoding="utf-8")) == {"fingerabdruck": "100|11/schließen"}


def test_angebote_cli_merkt_erst_nach_flush(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "wt"))
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    ts = _modul()
    monkeypatch.setattr(ts, "_gh", gh)
    ereignisse = []

    class Ausgabe:
        def write(self, t):
            ereignisse.append("write")
            return len(t)

        def flush(self):
            ereignisse.append("flush")

    monkeypatch.setattr(ts, "_angebote_merken_laut", lambda pfad, finger: ereignisse.append("merken"))
    monkeypatch.setattr(ts.sys, "stdout", Ausgabe())
    ts.cmd_lage(SimpleNamespace(nr="100", angebote=True))
    assert ereignisse[-2:] == ["flush", "merken"] and "write" in ereignisse[:-2]


def test_angebote_bsp5_lage_ohne_flag_bleibt_vollstaendig_und_schreibt_nichts(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    rc, out, err = _lage(monkeypatch, capsys, gh, "100")
    z = out.splitlines()
    assert rc == 0 and err == "" and len(z) == 3 and z[-1] == "Tiefe: 2 Ebenen."
    assert z[1].endswith("Vorschlag: schließen | Blockiert von: -")
    assert not (tmp_path / "merk").exists()                                  # nichts geschrieben


def test_angebote_ohne_nummer_und_gh_fehler_enden_laut_mit_exit_2(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    rc, out, err = _lage(monkeypatch, capsys, LageGh(), "--angebote")
    assert rc == 2 and out == "" and "braucht eine Ticket-Nummer" in err
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, LageGh(fehler="Netz weg"))
    assert rc == 2 and out == "" and "Netz weg" in err
    assert not (tmp_path / "merk").exists()                                  # gemerkt wird nur nach erfolgreicher Ausgabe


def test_angebote_kaputte_merk_datei_bricht_laut_ab(monkeypatch, capsys, tmp_path):
    (tmp_path / "merk").mkdir()
    (tmp_path / "merk" / "angebote_merk_100.json").write_text("{kaputt", encoding="utf-8")
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])}, prs=[_pr_gemergt(11)])
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 2 and out == "" and "Merk-Datei" in err


# --- SYS-ANGEBOT-02 E1: Sammel-Abruf (ein issue list, ein GraphQL-PR-Abruf, kein issue view) -----------------------------

def _vier_ebenen():
    return {"1": _tk(1, kinder=[(2, "OPEN")]), "2": _tk(2, kinder=[(3, "OPEN")]),
            "3": _tk(3, kinder=[(4, "OPEN")]), "4": _tk(4)}


def test_angebote_sammel_gleicher_text_wie_einzelabruf(monkeypatch):
    ts = _modul()
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN"), (12, "CLOSED")]), "11": _tk(11), "12": _tk(12, state="CLOSED")},
                prs=[_pr_gemergt(11)])
    monkeypatch.setattr(ts, "_gh", gh)
    einzel, sammel = [], []
    ts._lage_baum("100", einzel)
    ts._lage_baum_gesammelt("100", sammel)
    assert sammel == einzel and ts._angebote_text(ts._angebote_sammeln(sammel, "/nichts")) == \
        ts._angebote_text(ts._angebote_sammeln(einzel, "/nichts"))


def test_angebote_sammel_vier_ebenen_je_ein_list_abruf_kein_view(monkeypatch, capsys, tmp_path):
    gh = LageGh(tickets=_vier_ebenen())
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh, "1")
    assert rc == 0
    arten = [a[:2] for a in gh.aufrufe]
    assert arten.count(("issue", "list")) == 1 and arten.count(("api", "graphql")) == 2 and ("issue", "view") not in arten
    assert ("pr", "list") not in arten and not any("--search" in a for a in gh.aufrufe)


def test_angebote_sammel_limit_erreicht_bricht_ab(monkeypatch, capsys, tmp_path):
    limit = _modul().LAGE_ALLE_LIMIT
    alle = [{"number": n, "title": "T", "state": "OPEN", "labels": [], "parent": None, "blockedBy": None}
            for n in range(1, limit + 1)]
    gh = LageGh(alle=alle)
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh, "1")
    assert rc == 2 and out == "" and "LAGE_ALLE_LIMIT" in err and not (tmp_path / "merk").exists()


def test_angebote_sammel_ticket_fehlt_oder_parent_form_bricht_ab(monkeypatch, capsys, tmp_path):
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, LageGh(tickets={"2": _tk(2)}), "1")
    assert rc == 2 and "#1 nicht" in err
    alle = [{"number": 1, "title": "T", "state": "OPEN", "labels": [], "parent": 7, "blockedBy": None}]
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path / "x", LageGh(alle=alle), "1")
    assert rc == 2 and "parent" in err


def test_angebote_sammel_findet_alten_pr_mit_gezielter_suche(monkeypatch, capsys, tmp_path):
    prs = [{"number": 5000 + i, "state": "CLOSED", "headRefName": "ticket/x%d" % i} for i in range(1, 1200)]
    prs.append({"number": 3, "state": "MERGED", "headRefName": "ticket/11-alt"})   # alter PR, jenseits jeder Kappe
    prs.sort(key=lambda p: p["number"])
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11)}, prs=prs)
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh, "100")
    assert rc == 0 and "WARNUNG" not in err and not any("--search" in a for a in gh.aufrufe)
    ts = _modul()
    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._pr_waehlen(ts._lage_prs_der_tickets([11]), "11") == (3, "MERGED")


def test_lage_ohne_angebote_bleibt_beim_einzelabruf(monkeypatch, capsys):
    gh = LageGh(tickets=_vier_ebenen())
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    arten = [a[:2] for a in gh.aufrufe]
    assert rc == 0 and arten.count(("issue", "view")) == 4 and ("issue", "list") not in arten


# SYS-PR-ABFRAGE-SCHLANK-01: T1-T11, echter CLI-Ablauf, nur gh als Systemgrenze ersetzt.
def test_pr_t1_bestandswachstum_aendert_weder_aufrufe_noch_zeilen(monkeypatch, capsys):
    ergebnisse = []
    for zusaetzlich in (0, 5000):
        gh = LageGh(tickets={"100": _tk(100, kinder=[(11, "OPEN")]), "11": _tk(11)},
                    prs=[_pr_n(3, "ticket/11-alt")] + [_pr_n(n + 500, "ticket/999-fremd")
                                                              for n in range(zusaetzlich)])
        rc, out, err = _lage(monkeypatch, capsys, gh, "100")
        assert rc == 0 and err == "" and "PR: CLOSED #3" in out
        assert sum(a[:2] == ("repo", "view") for a in gh.aufrufe) == 1
        assert sum(a[:2] == ("api", "graphql") for a in gh.aufrufe) == 3
        ergebnisse.append((out, len(gh.aufrufe)))
    assert ergebnisse[0] == ergebnisse[1]


@pytest.mark.parametrize("seiten,text", [
    (_pr_seiten([], total=1001), "1000"),
    (_pr_seiten([_pr_n(1, "ticket/99-x")]), "fremden Zweig"),
    (_pr_seiten([{"number": 1}]), "nicht lesbar"),
    ([{"errors": [{"message": "HTTP 504"}], "data": {"search": {}}}], "GraphQL errors"),
])
def test_pr_t4b_t5_und_graphql_fehler(monkeypatch, capsys, seiten, text):
    rc, out, err = _lage_mit_seiten(monkeypatch, capsys, seiten)
    assert rc == 2 and out == "" and text in err


# Ersetzt test_pr_t6_alte_registerluecke_oder_negative_luecke[False|True] (Fenster-Logik) durch die Front-Logik.
@pytest.mark.parametrize("negativ", [False, True])
def test_pr_t6_registerluecke_mitten_oder_negative_luecke(monkeypatch, capsys, negativ):
    # PR #8 liegt UNTER der Front (#9): fehlt sie im Register, ist die Luecke nicht "nur oben" -> laut Exit 2.
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(8, "ticket/1-alt"), _pr_n(9, "ticket/999-x")])
    if negativ:
        gh.register_plus = 1
    else:
        gh.fehlend = {8}
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "Gegenzaehlung" in err and "Vollabruf" in err and "#9" in err


def test_pr_t7_index_steht_zurueck_pr_ueber_front_zaehlt_direkt(monkeypatch, capsys):
    # Index steht 2 h zurueck: #20 und #21 fehlen im Register (Front #19), #21 gehoert zum gefragten Ticket.
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(8, "ticket/1-alt"), _pr_n(19, "ticket/999-x"),
                                            _pr_n(20, "ticket/999-neu"), _pr_n(21, "ticket/1-neu")])
    gh.fehlend = {20, 21}
    gh.zustand = {21: dict(_pr_n(21, "ticket/1-neu"), state="OPEN")}
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and "PR: OPEN #21" in out


def test_pr_t7d_index_waechst_zwischen_front_und_ticket_suche(monkeypatch, capsys):
    # Front #7; #8 (gefragtes Ticket) und #9 fehlen beim Lesen der Direktliste, danach wird indexiert.
    # Die Ticket-Suche kommt erst NACH der Gegenzaehlung und sieht #8 schon: Treffer ueber der Front zaehlen
    # nicht, die Direktliste gilt -> #8 erscheint genau einmal, Exit 0 (alte Reihenfolge: "kein PR").
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(7, "ticket/999-front"), _pr_n(8, "ticket/1-neu"),
                                            _pr_n(9, "ticket/999-neu")])
    gh.fehlend = {8, 9}
    gh.nach_direkt = lambda: gh.fehlend.clear()
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and out.count("PR: CLOSED #8") == 1
    arten = [("q" if any(x.startswith("q=") for x in a) else "alle" if any(x.startswith("alle=") for x in a) else "-")
             for a in gh.aufrufe if a[:2] == ("api", "graphql")]
    assert arten.index("alle") < arten.index("q")


def test_pr_t7f_total_count_wechselt_auf_folgeseite_bricht_ab(monkeypatch, capsys):
    # Front #1; 101 PRs ueber der Front -> zwei Direktseiten; waehrend des Lesens entsteht eine PR (totalCount waechst).
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(1, "ticket/1-alt")] + [_pr_n(n, "ticket/999-neu") for n in range(2, 103)])
    gh.fehlend = set(range(2, 103))
    gh.nach_direkt = lambda: gh.prs.append(_pr_n(500, "ticket/999-spaet"))
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "PR-Liste wechselte" in err


def test_pr_t7g_treffer_bei_leerer_gegenzaehlung_bricht_ab(monkeypatch, capsys):
    # Repo ohne PR bei der Gegenzaehlung; danach entsteht #1 und die Suche findet sie -> Widerspruch, laut.
    gh = LageGh(tickets={"1": _tk(1)})
    gh.nach_direkt = lambda: gh.prs.append(_pr_n(1, "ticket/1-neu"))
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "leerer Gegenzaehlung" in err


def test_pr_t7h_pr_nach_direktliste_von_der_suche_gefunden_bleibt(monkeypatch, capsys):
    # Front #7; #8 (gefragtes Ticket) entsteht NACH der Direktliste und ist bei der Ticket-Suche schon indexiert:
    # der Suchtreffer ueber der Front bleibt, Zustand kommt aus dem Direktabruf -> Zeile zeigt #8, Exit 0.
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(7, "ticket/999-front")])
    gh.nach_direkt = lambda: gh.prs.append(_pr_n(8, "ticket/1-spaet"))
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and out.count("PR: CLOSED #8") == 1


def test_pr_t7e_front_nummer_fehlt_in_direktliste_bricht_ab(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(8, "ticket/1-neu"), _pr_n(5, "ticket/1-alt")])
    gh.front_nr = 7   # Index kennt #7, die Direktliste nicht: kleinere Nummer ohne Front-Treffer
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "Index-Front #7 fehlt" in err


def test_pr_t7b_leeres_register_bricht_laut_ab(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(8, "ticket/1-neu")])
    gh.fehlend = {8}
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "Index-Front fehlt" in err


def test_pr_t7c_seitenzahl_haengt_nur_vom_rueckstand_ab(monkeypatch, capsys):
    # 0 vs 5000 aeltere PRs unter der Front, gleicher Rueckstand (150 PRs ueber der Front = 2 Seiten) -> gleiche Aufrufe.
    ergebnisse = []
    for aelter in (0, 5000):
        neu = [_pr_n(10000 + n, "ticket/999-neu") for n in range(150)] + [_pr_n(10200, "ticket/1-neu")]
        gh = LageGh(tickets={"1": _tk(1)}, prs=[_pr_n(n + 1, "ticket/999-alt") for n in range(aelter)]
                    + [_pr_n(9000, "ticket/999-front")] + neu)
        gh.fehlend = {p["number"] for p in neu}
        gh.zustand = {10200: dict(_pr_n(10200, "ticket/1-neu"), state="OPEN")}
        rc, out, err = _lage(monkeypatch, capsys, gh, "1")
        assert rc == 0 and err == "" and "PR: OPEN #10200" in out
        assert gh.direkt_seiten == 2
        ergebnisse.append(len(gh.aufrufe))
    assert ergebnisse[0] == ergebnisse[1]


def test_pr_t8_ticket_bloecke_und_zustandsbloecke(monkeypatch, capsys):
    tickets = {str(n): _tk(n) for n in range(1, 32)}
    tickets["1"] = _tk(1, kinder=[(n, "OPEN") for n in range(2, 32)])
    gh = LageGh(tickets=tickets, prs=[_pr_n(n, "ticket/31-alt") for n in range(1, 102)])
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and "PR: CLOSED #101" in out
    assert len(out.splitlines()) == 32
    suchen = [a for a in gh.aufrufe if any(x.startswith("q=") for x in a)]
    assert [next(x for x in a if x.startswith("q=")).count("head:") for a in suchen] == [30, 1]
    zustaende = [a for a in gh.aufrufe if any("query=" in x and "p1:pullRequest(" in x for x in a)
                or any("query=" in x and "p101:pullRequest(" in x for x in a)]
    assert [next(x for x in a if x.startswith("query=")).count(":pullRequest(") for a in zustaende] == [100, 1]


@pytest.mark.parametrize("offen", [False, True])
def test_pr_t9_angebote_suchen_nur_offene_knoten(monkeypatch, capsys, tmp_path, offen):
    gh = LageGh(tickets={"100": _tk(100, state="OPEN" if offen else "CLOSED", kinder=[(11, "CLOSED")]),
                         "11": _tk(11, state="CLOSED")})
    rc, _, _ = _angebote(monkeypatch, capsys, tmp_path, gh, "100")
    assert rc == 0
    suchen = [x for a in gh.aufrufe for x in a if x.startswith("q=")]
    assert suchen == (["q=repo:test/repo is:pr head:ticket/100-"] if offen else [])
    if not offen:
        assert not any(a[:2] == ("api", "graphql") for a in gh.aufrufe)


@pytest.mark.parametrize("antwort", [None, _pr_n(8, "ticket/99-fremd"), _pr_n(8, "ticket/11-anderes-ticket"),
                                    dict(_pr_n(8, "ticket/1-alt"), state=[])])
def test_pr_t11_direktabruf_fehlt_oder_falsches_ticket(monkeypatch, capsys, antwort):
    gh = LageGh(tickets={"1": _tk(1), "11": _tk(11)}, prs=[_pr_n(8, "ticket/1-alt")])
    gh.zustand = {8: antwort}
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 2 and out == "" and "Direktabruf" in err


def test_pr_direktliste_wird_bis_zur_front_paginiert(monkeypatch, capsys):
    gh = LageGh(tickets={"1": _tk(1)},
                prs=[_pr_n(n, "ticket/999-neu") for n in range(1001, 1102)] + [_pr_n(900, "ticket/1-alt")])
    gh.fehlend = set(range(1001, 1102))
    gh.zustand = {}
    rc, out, err = _lage(monkeypatch, capsys, gh, "1")
    assert rc == 0 and err == "" and "PR: CLOSED #900" in out
    liste = [a for a in gh.aufrufe if any(x.startswith("alle=") for x in a)]
    assert len(liste) == 2 and "endCursor=100" in liste[1]


# --- E7.12f (ii): Schliessen-Angebot prueft den Orca-Zustand (Beispiele 44 und 45) ---------------------

ARBEITET_11 = {"orcaSessionId": "kind-11", "state": "working"}


def _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, zustand, eltern="100"):
    (tmp_path / "wt" / "11").mkdir(parents=True, exist_ok=True)
    zustand["ordner"] = [(str(tmp_path / "wt" / "11"), "ticket/11-x")]
    return _angebote(monkeypatch, capsys, tmp_path, gh, eltern)


def test_angebote_orca_arbeitet_zeigt_kind_arbeitet_wieder(monkeypatch, capsys, tmp_path, orca_zustand):
    """Beispiel 44: statt des Angebots steht eine Zeile Kind arbeitet wieder, einmal je Stand."""
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["arbeitet"][str(tmp_path / "wt" / "11")] = [ARBEITET_11]
    rc, out, err = _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)
    assert rc == 0 and err == ""
    assert out == "Kind arbeitet wieder: #11 (Orca-Zustand working); kein Schließen-Angebot\n"
    assert orca_zustand["gefragt"] == [str(tmp_path / "wt" / "11")]
    # einmal je Stand: derselbe Stand kommt nicht noch einmal
    rc, zweit, _ = _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)
    assert rc == 0 and zweit == ""


def test_angebote_orca_ruht_angebot_kommt_wieder(monkeypatch, capsys, tmp_path, orca_zustand):
    """Beispiel 44 Schluss: ruht das Kind, kommt die Zeile Angebot faellig (schliessen) wieder."""
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["arbeitet"][str(tmp_path / "wt" / "11")] = [ARBEITET_11]
    assert _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)[1].startswith(
        "Kind arbeitet wieder")
    orca_zustand["arbeitet"][str(tmp_path / "wt" / "11")] = []
    rc, out, err = _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)
    assert rc == 0 and err == "" and out == "Angebot fällig (schließen): #11\n"


def test_angebote_orca_fehler_kein_angebot_und_kein_merker(monkeypatch, capsys, tmp_path, orca_zustand):
    """Beispiel 45: Orca antwortet nicht - laute Zeile, kein Angebot, nichts gemerkt."""
    import orca_ticket
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["arbeitet"][str(tmp_path / "wt" / "11")] = orca_ticket.OrcaAusfall("Zeitgrenze 2.0 s")
    rc, out, err = _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)
    assert rc == 0 and err == ""
    assert out.startswith("Angebote: Orca-Zustand für #11 nicht gelesen (") and "Zeitgrenze" in out
    assert "Angebot fällig" not in out
    assert not (tmp_path / "merk").exists()


def test_angebote_orca_zielordner_nicht_bestimmbar(monkeypatch, capsys, tmp_path, orca_zustand):
    """Beispiel 45: `git worktree list` scheitert - kein Angebot, laute Zeile, kein Merker."""
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["worktree_fehler"] = "git: Exit 128"
    rc, out, err = _schliessen_mit_orca(monkeypatch, capsys, tmp_path, gh, orca_zustand)
    assert rc == 0 and err == ""
    assert out.startswith("Angebote: Zielordner für #11 nicht bestimmbar (git: Exit 128)")
    assert "Angebot fällig" not in out and not (tmp_path / "merk").exists()


def test_angebote_orca_mehrere_treffer_nicht_bestimmbar(monkeypatch, capsys, tmp_path, orca_zustand):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["ordner"] = [(str(tmp_path / "wt" / "11"), "ticket/11-x"),
                               (str(tmp_path / "wt" / "11b"), "ticket/11-y")]
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and "nicht bestimmbar" in out and "2 Worktrees" in out
    assert "Angebot fällig" not in out


def test_angebote_orca_zielordner_ausserhalb_basis_wird_geprueft(monkeypatch, capsys, tmp_path, orca_zustand):
    """Beispiel 45: liegt der Ordner nicht unter <basis>/<nr>, prueft das Angebot genau diesen Ordner."""
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    anderer = tmp_path / "ganz" / "anders"
    orca_zustand["ordner"] = [(str(anderer), "ticket/11-x")]
    orca_zustand["arbeitet"][str(anderer)] = [ARBEITET_11]
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out.startswith("Kind arbeitet wieder: #11")
    assert orca_zustand["gefragt"] == [str(anderer)]


def test_angebote_orca_kein_treffer_angebot_bleibt(monkeypatch, capsys, tmp_path, orca_zustand):
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]), "11": _tk(11, comments=[STAND_SAUBER])},
                prs=[_pr_gemergt(11)])
    orca_zustand["ordner"] = []
    rc, out, err = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and err == "" and out == "Angebot fällig (schließen): #11\n"
    assert orca_zustand["gefragt"] == []


def test_angebote_orca_wurzel_wird_nicht_geprueft(monkeypatch, orca_zustand):
    """Die Wurzel (Ebene 1) wird nicht geprueft - ihr Ordner ist der des Aufrufers."""
    ts = _modul()
    angebote, fehler = ts._angebote_orca_zustand("100", {"schließen": ["100"]})
    assert angebote == {"schließen": ["100"]} and fehler == [] and orca_zustand["gefragt"] == []


def test_angebote_orca_kommt_nach_der_gegenprobe(monkeypatch, capsys, tmp_path, orca_zustand):
    """Der neue Schritt laeuft nach der Gegenprobe: gesperrte Kandidaten erreichen Orca nicht."""
    (tmp_path / "wt" / "11").mkdir(parents=True)
    gh = LageGh(tickets={"100": _eltern([(11, "OPEN")]),
                         "11": _tk(11, comments=["Stopp (5): nicht gelandet.\n"])},
                prs=[_pr_gemergt(11)])
    orca_zustand["ordner"] = [(str(tmp_path / "wt" / "11"), "ticket/11-x")]
    orca_zustand["arbeitet"][str(tmp_path / "wt" / "11")] = [ARBEITET_11]
    rc, out, _ = _angebote(monkeypatch, capsys, tmp_path, gh)
    assert rc == 0 and out == "" and orca_zustand["gefragt"] == []


def test_ort_einstellung_traegt_ticket_dach_ablage_und_protokoll(monkeypatch, tmp_path):
    """Faengt: Ticket-Dach, Fremd-Ablage oder Zu-Hans-Protokoll bleiben trotz `KS_SYSTEM_ORT` an der
    gefundenen Lage des Hauptordners."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/ticket_sitzung.py")
    assert modul.basis(SimpleNamespace(worktrees_dir=None)) == (tmp_path / "Bau_System.worktrees").resolve()
    assert modul._ablage() == (tmp_path / "Bau_System.fremd").resolve()
    import zu_hans
    gesehen = []
    monkeypatch.delenv(zu_hans.SPERR_VARIABLE, raising=False)
    # V7 (B′7.3 (e)): der Ersatz nimmt den neuen Parameter `repo` an (der Aufrufer setzt ihn jetzt); Zusicherung gleich.
    monkeypatch.setattr(zu_hans, "taeglich", lambda protokoll, repo=None: gesehen.append(protokoll) or [])
    modul._zu_hans_abgleich()
    assert [Path(p) for p in gesehen] == [tmp_path / "Bau_System" / zu_hans.PROTOKOLL_NAME]
    # Die spezifischen Variablen gewinnen weiter, auch wenn der Ordner noch nicht existiert.
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "eigen"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    modul = frisch(monkeypatch, "scripts/ticket_sitzung.py")
    assert modul.basis(SimpleNamespace(worktrees_dir=None)) == (tmp_path / "eigen").resolve()
    assert modul._ablage() == (tmp_path / "fremd").resolve()


def test_ort_zu_hans_abgleich_laeuft_ohne_angelegtes_dach_und_ablage(monkeypatch, tmp_path, capsys):
    """Faengt: der Zu-Hans-Lauf faellt mit WARNUNG aus, weil die Aufloesung des Hauptordners auch
    noch nicht angelegte Ziele (Ticket-Dach, Fremd-Ablage) auf Existenz prueft."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "fehlt_dach"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fehlt_ablage"))
    modul = frisch(monkeypatch, "scripts/ticket_sitzung.py")
    import zu_hans
    gesehen = []
    monkeypatch.delenv(zu_hans.SPERR_VARIABLE, raising=False)
    # V7 (B′7.3 (e)): der Ersatz nimmt den neuen Parameter `repo` an (der Aufrufer setzt ihn jetzt); Zusicherung gleich.
    monkeypatch.setattr(zu_hans, "taeglich", lambda protokoll, repo=None: gesehen.append(protokoll) or [])
    modul._zu_hans_abgleich()
    assert capsys.readouterr().err == ""
    assert [Path(p) for p in gesehen] == [tmp_path / "Bau_System" / zu_hans.PROTOKOLL_NAME]


def test_archiv_vorhaben_pfad_kommt_aus_wurzeln(monkeypatch):
    """Faengt: das Vorhaben-Archiv behaelt ein eigenes Ordner-Literal neben `wurzeln`."""
    monkeypatch.syspath_prepend(str(SKRIPTE))
    import wurzeln
    monkeypatch.setattr(wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    monkeypatch.setattr(wurzeln, "REL_VORHABEN", "docs/probe_vorhaben")
    modul = frisch(monkeypatch, "scripts/ticket_sitzung.py")
    assert modul.ARCHIV_VORHABEN_REL == "_probe_archiv/probe_vorhaben"


def test_ort_unbrauchbar_bricht_erst_beim_gebrauch_mit_exit_2(monkeypatch, tmp_path, capsys):
    """Faengt: `systemorte()` laeuft beim Import (Traceback) oder der Fehler beim Gebrauch bleibt ungefangen."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", "relativ/kein_ort")
    modul = frisch(monkeypatch, "scripts/ticket_sitzung.py")
    monkeypatch.setattr(modul, "cmd_start", lambda args: modul.basis(args))
    assert modul.main(["start", "1"]) == 2
    assert "KS_SYSTEM_ORT" in capsys.readouterr().err

# #4834 (E1d): Parameter-IDs der Rollen-Tests tragen seit E1d die neuen Werte manager/planer statt chef/mini
# (alte IDs per Commit-Zeile Test-entfernt abgemeldet; die Faelle selbst bestehen weiter).
def _e9_inventar(lauf="lauf1", funde=("lauf1-f1",), status="erfolgreich"):
    """#3236 E9.4: Quell-Inventar, nicht aus Router-Einordnungen abgeleitet."""
    q = {"status": status, "bericht": "bericht.md", "fund_ids": list(funde)}
    if status == "ausfall":
        q.update(grund="Adapter-Ausfall", akte="Schreibversuch fehlgeschlagen: OSError")
    return {"schema": 1, "ticket": "3392", "lauf": lauf, "basis": "a" * 40,
            "kopf": "b" * 40, "baum": "c" * 64, "bereich": ["scripts", "tests"],
            "baum_vertrag": "E9-TICKET-PATCH-v4",
            "abgeschlossen": True, "quellen": {"code-review": q}}


def _e9_kommentar(daten):
    import pruef_zeilen as pz
    return pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck="d" * 64,
        plan_paare=[("plan.md", "e" * 64)], urteile=[("fremd/modell", "GO")],
        fundstelle="bericht.md", einwaende=["keine"],
        antwort=[pz.audit_inventar_text(daten)])


def test_e9_fundmenge_alle_laeufe_auch_verschwundener_fund():
    """#3236 E9.4 F1: ein leerer neuer Lauf darf einen alten Fund nicht heilen."""
    import pruef_zeilen as pz
    kommentare = [{"body": _e9_kommentar(_e9_inventar())},
                  {"body": _e9_kommentar(_e9_inventar("lauf2", ()))}]
    maengel, _ = pz.audit_fund_abgleich(kommentare, "3392", "")
    assert any("fehlende Einordnung" in m and "lauf1-f1" in m for m in maengel)
    assert not pz.audit_fund_abgleich(
        kommentare, "3392", "code-review · lauf1-f1 · D · behoben in abcdef0")[0]
    kommentare.append({"body": _e9_kommentar(_e9_inventar("lauf3", ("lauf3-f1",)))})
    assert any("lauf3-f1" in m for m in pz.audit_fund_abgleich(
        kommentare, "3392", "code-review · lauf1-f1 · D · behoben in abcdef0")[0])


@pytest.mark.parametrize("zeile,erwartet", [
    ("code-review · lauf1-f1 · A · offen", "A ohne"),
    ("code-review · lauf1-f1 · B · später", "Parkbeleg"),
    ("code-review · fremd · C · Messlage", "unbekannter"),
    ("code-review · lauf1-f1 · X · Grund", "unlesbare"),
    ("code-review · lauf1-f1 · D · ", "unlesbare"),
    ("code-review · lauf1-f1 · C · gemessen\ncode-review · lauf1-f1 · D · Grund", "doppelte"),
])
def test_e9_fundzeilen_fehler(zeile, erwartet):
    """#3236 E9.4 F2: bloesse Zeilenanzahl genuegt nicht."""
    import pruef_zeilen as pz
    fehler, _ = pz.audit_fund_abgleich(
        [{"body": _e9_kommentar(_e9_inventar())}], "3392", zeile)
    assert any(erwartet in f for f in fehler)


@pytest.mark.parametrize("klasse,beleg", [
    ("A", "behoben in Commit abcdef0; Prüfbeleg pytest"),
    ("B", "Park #123; Grund g; Nutzen n; Risiko r; Trigger t; Review 2027-01-15"),
    ("C", "ungemessen, Wirkweg im Bericht"),
    ("D", "verworfen: nicht im geprüften Bereich, Beleg bericht.md"),
])
def test_e9_vier_einordnungen(klasse, beleg):
    """#3236 E9.4: alle vier vereinbarten Klassen sind erreichbar."""
    import pruef_zeilen as pz
    assert not pz.audit_fund_abgleich([{"body": _e9_kommentar(_e9_inventar())}],
        "3392", "code-review · lauf1-f1 · %s · %s" % (klasse, beleg))[0]


def test_e9_ausfall_loescht_keine_historischen_funde():
    """#3236 E9.4: Ausfall ist weder null Funde noch Einordnung D."""
    import pruef_zeilen as pz
    neu = _e9_inventar("lauf2", (), "ausfall")
    kommentare = [{"body": _e9_kommentar(_e9_inventar())},
                  {"body": _e9_kommentar(neu)}]
    assert pz.audit_fund_abgleich(kommentare, "3392", "")[0]
    assert not pz.audit_fund_abgleich(
        kommentare, "3392", "code-review · lauf1-f1 · D · behoben in abcdef0")[0]
    assert not pz.audit_fund_abgleich([{"body": _e9_kommentar(neu)}], "3392", "")[0]


def test_e9_nachtrag_erhaelt_inventar_und_routerantwort():
    """#3236 E9.4: Antwort-/Quellnachtrag darf gesicherte IDs nie entfernen."""
    import copy
    import pruef_zeilen as pz
    alt = _e9_inventar()
    alt["abgeschlossen"] = False
    body = _e9_kommentar(alt)
    body = pz.ersetze_antwort(body, ["Router: D mit Beleg"])
    assert pz.audit_inventar_lesen(body) == alt
    neu = copy.deepcopy(alt)
    neu["quellen"]["pi/fremd"] = {
        "status": "erfolgreich", "bericht": "audit.md", "fund_ids": ["lauf1-fremd1"]}
    neu["abgeschlossen"] = True
    body = pz.audit_inventar_ergaenzen(body, neu)
    assert "Router: D mit Beleg" in body
    assert pz.audit_inventar_lesen(body) == neu
    with pytest.raises(pz.PruefZeilenFehler, match="abgeschlossenen"):
        pz.audit_inventar_ergaenzen(body, alt)


def test_e9_kaputtes_inventar_und_fremdes_ticket_sperren():
    """#3236 E9.4: ein spaeterer leerer Lauf heilt keine kaputten Pflichtdaten."""
    import pruef_zeilen as pz
    body = _e9_kommentar(_e9_inventar())
    with pytest.raises(pz.PruefZeilenFehler, match="Ticket"):
        pz.audit_fund_abgleich([{"body": body}], "999", "")
    kaputt = body.replace('"basis": "' + "a" * 40 + '"', '"basis": ""')
    with pytest.raises(pz.PruefZeilenFehler, match="basis"):
        pz.audit_fund_abgleich([{"body": kaputt},
            {"body": _e9_kommentar(_e9_inventar("lauf2", ()))}], "3392", "")


@pytest.mark.parametrize("nur_pruefen", [False, True])
def test_e9_pruefreihe_liests_alle_seiten_vor_fetch(tmp_path, monkeypatch, nur_pruefen):
    """#3236 E9.4 F2: echter Formblock, alter Fund erst auf weiterer API-Seite."""
    from types import SimpleNamespace
    import itertools
    import ticket_sitzung as ts
    inventar = _e9_inventar()
    seiten = [[{"body": "normaler Kommentar"}],
              [{"body": _e9_kommentar(inventar)}]]
    gh_rufe, git_rufe = [], []

    def gh(*args, **kwargs):
        gh_rufe.append(args)
        assert "--paginate" in args and "--slurp" in args
        return json.dumps(seiten)

    def git_fake(*args, **kwargs):
        git_rufe.append(args)
        assert args[0] != "fetch"
        if args[0] == "merge-base":     # #5625: ohne Basis hielte die Lande-Sperre
            return SimpleNamespace(returncode=0, stdout="a" * 40, stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="kein Manifest")

    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(ts, "git", git_fake)
    monkeypatch.setattr(ts, "_uebergabe_lesen",
                        lambda *a: ("## Prüf-Funde\ncode-review · lauf1-f1 · C · Messlage\n", None))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **k: (0, ""))
    monkeypatch.setattr(ts, "_papiere_form", lambda *a: iter(()))
    monkeypatch.setattr(ts, "_offene_marken_maengel", lambda *a: [])
    # Nur die Git-Systemgrenze; der Inventar-/Einordnungs-Abgleich bleibt echt.
    monkeypatch.setattr(ts, "_audit_baum", lambda *a: "c" * 64)
    # V4-Abweichung: Regel-Papier braucht echte Git-Lesungen; der Git-Fake
    # liefert rc=1 und dieser Test prueft die Seiten-/Einordnungs-Verdrahtung.
    monkeypatch.setattr(ts, "_audit_regel_papier", lambda *a, **k: [])
    # Ebenso die Ziel-Karten-Freigabe: ohne lesbare Basis haelt sie an; eigene Faelle in test_landen_zielkarte.py.
    monkeypatch.setattr(ts, "_karten_freigabe", lambda *a: iter(()))
    # #5625: Plan-Lesung und Lande-Sperre sind hier nicht Gegenstand (wie die Marken-Pruefung).
    monkeypatch.setattr(ts, "_beispiele_manifest", lambda *a: [])
    monkeypatch.setattr(ts, "_station_maengel", lambda *a: ([], []))
    args = SimpleNamespace(beispiele_hans_go=None, tafel_gilt=False, nr="3392", worktrees_dir=None)
    stand = {"fremd": False, "lage_rc": 0}
    mangel = list(itertools.takewhile(lambda z: z is not ts.FORM_ENDE,
        ts._pruefreihe(args, tmp_path, "ticket/3392-x", "3392", tmp_path,
                      stand, nur_pruefen=nur_pruefen)))
    assert mangel == [], mangel
    assert len(gh_rufe) == 1
    # Neue Runde ohne F1 ersetzt weder alte Sollmenge noch API-Seiten.
    seiten.append([{"body": _e9_kommentar(_e9_inventar("lauf2", ()))}])
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a: ("## Prüf-Funde\nkeine Funde\n", None))
    mangel = list(itertools.takewhile(lambda z: z is not ts.FORM_ENDE,
        ts._pruefreihe(args, tmp_path, "ticket/3392-x", "3392", tmp_path,
                      dict(stand), nur_pruefen=nur_pruefen)))
    assert any("lauf1-f1" in z for z in mangel)
    assert all(r[0] != "fetch" for r in git_rufe)


def test_ohne_uebergabe_nur_ein_mangel(tmp_path):
    """#3392 r19: fehlt die Uebergabe (None), ist das schon als "Uebergabe fehlt" gemeldet.
    Faengt: zweiter Mangel "Pruef-Funde: Pflichtabschnitt fehlt" (landen --nur-pruefen zaehlt 2 statt 1,
    Praxis-Lauf `praxis_lauf.py` erwartet genau einen). Absicherung: vorhandene, abschnittslose Uebergabe
    meldet den Pflichtabschnitt weiter."""
    import ticket_sitzung as ts
    assert ts._audit_funde_maengel(tmp_path, "3392", None, []) == []
    assert ts._audit_funde_maengel(tmp_path, "3392", "", []) == ["Prüf-Funde: Pflichtabschnitt fehlt"]
    assert ts._audit_funde_maengel(tmp_path, "3392", "## Anderes\nx\n", []) == [
        "Prüf-Funde: Pflichtabschnitt fehlt"]


def test_gh_include_slurp_mehrere_seiten_kopf_entfernt(monkeypatch):
    """#3236 E9: gh api --paginate --slurp --include setzt den Kopf der Seite 2+ hinter "\n,".
    Faengt: Kopf bleibt im JSON stehen (json.loads: Expecting value); Header der letzten Seite bleiben lesbar."""
    from types import SimpleNamespace
    import ticket_sitzung as ts
    kopf = "HTTP/2.0 200 OK\nContent-Type: application/json; charset=utf-8\nX-Ratelimit-Remaining: %s\n\n"
    # Echte Form (_runtime/b6_probe_inc.txt): "[" Kopf1 Seite1 "\n," Kopf2 Seite2 "\n," Kopf3 Seite3 "]"
    roh = ("[" + kopf % 11 + '[{"body":"HTTP/1.1 im Text: a"}]\n,'
           + kopf % 7 + '[{"body":"b"}]\n,' + kopf % 3 + '[{"body":"c"}]]')
    monkeypatch.setattr(ts.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=roh, stderr=""))
    seiten = json.loads(ts._gh("api", "repos/x/issues/1/comments", "--paginate", "--slurp", "--include"))
    assert [s[0]["body"] for s in seiten] == ["HTTP/1.1 im Text: a", "b", "c"]
    # Fehlerweg: Header der LETZTEN Seite stehen in GitHubAbfrageFehler.header.
    monkeypatch.setattr(ts.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=roh, stderr="rate limit"))
    with pytest.raises(ts.GitHubAbfrageFehler) as exc:
        ts._gh("api", "repos/x/issues/1/comments", "--paginate", "--slurp", "--include")
    assert exc.value.header["x-ratelimit-remaining"] == "3"


def test_e9_api_ausfall_ist_keine_leere_sollmenge(monkeypatch):
    """#3236 E9.4 F2: Lesefehler statt Erfolg ohne Funde."""
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    def kaputt(*args, **kwargs):
        raise SystemExit("API nicht erreichbar")
    monkeypatch.setattr(ts, "_gh", kaputt)
    with pytest.raises(pz.PruefZeilenFehler, match="kein Null-Fund"):
        ts._audit_kommentare_lesen("3392")


def test_e9_bau_aktualitaet_getrennt_von_papiernachtrag(tmp_path):
    """#3236 E9.4: Quellaenderung sperrt, reiner Papiernachtrag nicht."""
    import ticket_sitzung as ts
    import subprocess
    repo = tmp_path / "werk"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test",
            "-c", "user.email=t@example.invalid", *args], check=True,
            capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **verborgen_kwargs())
    git("init")
    (repo / "code.py").write_text("a = 1\n", encoding="utf-8")
    (repo / "notiz.md").write_text("Papier\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "basis")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    inventar = _e9_inventar("lauf1", ())
    inventar["bereich"] = ["."]
    inventar["baum"] = ts._audit_baum(repo, ["."])
    kommentare = [{"body": _e9_kommentar(inventar)}]
    uebergabe = "## Prüf-Funde\nkeine Funde\n"
    assert not ts._audit_funde_maengel(repo, "3392", uebergabe, kommentare)
    (repo / "notiz.md").write_text("Papiernachtrag\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "nur Papier")
    assert not ts._audit_funde_maengel(repo, "3392", uebergabe, kommentare)
    (repo / "code.py").write_text("a = 2\n", encoding="utf-8")
    assert any("Baum" in m for m in ts._audit_funde_maengel(
        repo, "3392", uebergabe, kommentare))


def test_e9_bau_snapshot_unabhaengig_von_staging_und_commit(tmp_path):
    """#3236 E9.4: gleicher Bau darf durch git add/commit nicht veralten.

    Fehler vorab: HEAD-Blobliste plus Diff hasht denselben Inhalt vor und
    nach dessen Commit verschieden. Der Papiernachtrag-Test deckt nur einen
    unveraenderten, bereits committierten Code-Baum ab.
    """
    import subprocess
    import ticket_sitzung as ts
    repo = tmp_path / "werk"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=Test",
             "-c", "user.email=t@example.invalid", *args],
            check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **verborgen_kwargs())

    git("init")
    (repo / "code.py").write_text("a = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "basis")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "code.py").write_text("a = 2\n", encoding="utf-8")
    geprueft = ts._audit_baum(repo, ["."])
    git("add", ".")
    assert ts._audit_baum(repo, ["."]) == geprueft
    git("commit", "-m", "gepruefter Bau")
    assert ts._audit_baum(repo, ["."]) == geprueft


def test_e9_bau_snapshot_erfasst_unversionierte_quellen(tmp_path):
    """#3236 E9.4: eine neue Quelldatei darf das Aktualitaetstor nicht umgehen.

    Fehler vorab: ls-tree HEAD und git diff HEAD erfassen keine unversionierte
    Datei. Der vorhandene Aktualitaetstest aendert nur eine versionierte Datei.
    """
    import subprocess
    import ticket_sitzung as ts
    repo = tmp_path / "werk"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=Test",
             "-c", "user.email=t@example.invalid", *args],
            check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **verborgen_kwargs())

    git("init")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "code.py").write_text("a = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "basis")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    geprueft = ts._audit_baum(repo, ["scripts"])
    (repo / "ausserhalb.py").write_text("nicht im Quellbereich\n", encoding="utf-8")
    (repo / "scripts" / "notiz.md").write_text("Papier\n", encoding="utf-8")
    assert ts._audit_baum(repo, ["scripts"]) == geprueft
    neu = repo / "scripts" / "neu.py"
    neu.write_text("b = 2\n", encoding="utf-8")
    assert ts._audit_baum(repo, ["scripts"]) != geprueft
    neu.unlink()  # eigene, unversionierte Wegwerf-Datei im tmp_path
    assert ts._audit_baum(repo, ["scripts"]) == geprueft


def test_5261_pruefreihe_zeigt_papier_hinweis(tmp_path, monkeypatch, capsys):
    """#5261: _pruefreihe() gibt die sichtbare Papier-Zeile aus und meldet keinen Mangel."""
    import itertools
    import ticket_sitzung as ts
    import pruef_zeilen as pz
    import audit_code_review as cr
    from types import SimpleNamespace
    repo = tmp_path / "werk"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=Test",
             "-c", "user.email=t@example.invalid", *args],
            check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **verborgen_kwargs())

    git("init")
    (repo / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (repo / "code.py").write_text("x = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "basis")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "code.py").write_text("x = 2\n", encoding="utf-8")
    git("commit", "-am", "bau")
    daten = cr.kontext(repo, "5261", "lauf1", ["plan.md"], plan_wurzel=repo)
    daten["quellen"] = {"code-review": dict(
        status="erfolgreich", bericht="cr.md", fund_ids=[])}
    daten["abgeschlossen"] = True
    kommentar = {"body": pz.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=[("pruefer", "GO")],
        fundstelle="cr.md", einwaende=[], antwort=[pz.audit_inventar_text(daten)])}
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (repo / "docs").mkdir()
    (repo / "docs" / "notiz.md").write_text("# Papier\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "Papier")
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [kommentar])
    monkeypatch.setattr(ts, "_uebergabe_lesen",
                        lambda *a: ("## Prüf-Funde\nkeine Funde\n", None))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **k: (0, ""))
    monkeypatch.setattr(ts, "_papiere_form", lambda *a: iter(()))
    monkeypatch.setattr(ts, "_offene_marken_maengel", lambda *a: [])
    monkeypatch.setattr(ts, "_landen_park_hinweis", lambda *a: [])
    monkeypatch.setattr(ts, "_beispiele_manifest", lambda *a: [])
    args = SimpleNamespace(beispiele_hans_go=None, tafel_gilt=False, nr="5261", worktrees_dir=None)
    stand = {"fremd": False, "lage_rc": 0}
    mangel = list(itertools.takewhile(
        lambda z: z is not ts.FORM_ENDE,
        ts._pruefreihe(args, repo, "ticket/5261-x", "5261", repo, stand,
                       nur_pruefen=True)))
    assert mangel == [], mangel
    out = capsys.readouterr().out
    assert "Papier-Nachzug ohne Code im Patch" in out
    assert "docs/notiz.md" in out
    assert "Papier mit neuem Inhalt" in out
