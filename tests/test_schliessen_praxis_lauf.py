"""#3236 E11: echter Abschluss-/Landeweg, nur externe Naehte ersetzt.

Naechste Tests: test_orca_ticket (Abschluss ohne Praxis-Beleg) und
test_praxis_lauf (roter Lauf ohne anschliessendes ende). Hier wird die Luecke
zwischen beiden geprueft. V5: Lastprobe bleibt dem Router vor Landung vorbehalten.
"""
import builtins
import json
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from scripts import praxis_lauf as pl
from test_orca_ticket import Fake, run
from test_praxis_lauf import cli_welt
from test_ticket_sitzung import _modul
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
# Beim Import gelesen: die Fixture `welt` wechselt das Arbeitsverzeichnis in ein Wegwerf-Ticket.
_PAPIER_BASIS = Path(_ort_wurzeln.papier_basis())

COMMIT = "a" * 40
MERGE = "b" * 40

# Bei Kindprozessen genuegt die Marke je Datei (Quarantaene-Regel (d)); der Datei-
# Umfang zaehlt, weil die Kindprozesse in zwei Einzeltests stecken und der Rest nur
# Fakten/Nahte der echten Ablaeufe prueft.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft den echten Abschluss-/Landeweg: Beispiel 2 braucht einen "
                         "echten roten Kindprozess, ein Test den echten Aufrufweg in einem "
                         "frischen Interpreter",
    zustaendig="#3236",
)


def kommentar(status="GRUEN", zeit="2026-12-04T12:00:00Z", art="code"):
    return {"body": f"PRAXIS-LAUF {status} commit={COMMIT} datum=2026-12-04 art={art}",
            "createdAt": zeit}


@pytest.fixture(autouse=True)
def abnahme_git(monkeypatch):
    """W17-1 wie main: leere, lesbare Abnahme-Historie an der Git-Grenze.

    Beide Pruefungen koennen denselben Klon lesen. Deshalb die Abnahme-Aufrufe
    VOR den Praxis-Zaehlern/Fehler-Attrappen abzweigen, nicht deren Zahl lockern.
    Auch lokal erzeugte Fake-Unterklassen nutzen diese eine Naht. Die echten
    Abnahme-/Praxis-Urteile bleiben unveraendert; nur fetch/log sind Attrappen.
    """
    antwort = {"log": "", "fehler": None, "calls": []}
    original = Fake.__getattribute__

    def git(*args, **kw):
        assert args == ("fetch", "origin", "main") or args[:2] == ("log", "origin/main"), args
        antwort["calls"].append((args, Path(kw["cwd"])))
        if args[0] == antwort["fehler"]:
            raise ot.Abbruch("Abnahme-" + args[0] + " ausgefallen")
        return SimpleNamespace(stdout=antwort["log"] if args[0] == "log" else "", returncode=0)

    def getrennte_git_naht(self, name):
        if name == "git":
            caller = sys._getframe(1)
            if (caller.f_code.co_name == "abnahme_fund"
                    or (caller.f_code.co_name == "<lambda>"
                        and caller.f_back.f_code.co_name == "_juengste_sichtbare")):
                return git
        return original(self, name)

    monkeypatch.setattr(Fake, "__getattribute__", getrennte_git_naht)
    return antwort


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Fake(tmp_path, monkeypatch)
    w.kommentare = [kommentar()]
    w.prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
              "mergedAt": "2026-12-04T10:00:00Z"}]
    original = w.gh
    git = w.git

    def git_objekte(*args, **kw):
        # Die Fake-Welt kennt beide Commit-Objekte; ein kaputtes merge-base allein
        # belegt keinen fehlenden Commit (#5826 cr-5).
        if args[:2] == ("cat-file", "-e"):
            w.calls.append(("git", *args))
            return SimpleNamespace(stdout="", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", git_objekte)

    def gh(*args):
        if args[:2] == ("issue", "comment") and "--body" in args:
            w.kommentare.append({"body": args[args.index("--body") + 1], "createdAt": "2026-12-28T12:00:00Z"})
        if args[:2] == ("issue", "view") and "comments" in args:
            w.calls.append(("gh", *args))
            return json.dumps({"comments": w.kommentare})
        if args[:2] == ("pr", "list"):
            w.calls.append(("gh", *args))
            return json.dumps(w.prs)
        return original(*args)

    monkeypatch.setattr(w, "gh", gh)
    return w


def landung(nr="2118", zeit="2026-12-04T11:00:00Z"):
    return {"body": f"LANDE-TELEMETRIE Ticket #{nr}: gelandet", "createdAt": zeit}


def _ausfall_naehte(welt, monkeypatch, fehler):
    """Nur Import/gh/git-Grenze faellt aus, keine Praxis-/Raeum-Logik ersetzt."""
    aktiv = {"an": True}
    gh, git, importieren = welt.gh, welt.git, builtins.__import__

    def gh_fehler(*args):
        if aktiv["an"] and fehler == "gh" and args[:2] == ("pr", "list"):
            raise ot.Abbruch("Praxis-gh ausgefallen")
        return gh(*args)

    def git_fehler(*args, **kw):
        if aktiv["an"] and fehler == "fetch" and args == ("fetch", "origin", "main"):
            raise ot.Abbruch("Praxis-fetch ausgefallen")
        return git(*args, **kw)

    def import_fehler(name, *args, **kw):
        if aktiv["an"] and fehler == "import" and name == "praxis_lauf":
            raise ImportError("Praxis-Import ausgefallen")
        return importieren(name, *args, **kw)

    monkeypatch.setattr(welt, "gh", gh_fehler)
    monkeypatch.setattr(welt, "git", git_fehler)
    monkeypatch.setattr(builtins, "__import__", import_fehler)
    return aktiv


# Kleinst-Nachbesserung #5826: muss; Dateien scripts/orca_ticket.py und diese Testdatei.
# Abhaengigkeiten: _praxis_merge_freigabe/_ohne_pr_freigabe -> praxis_lage -> ende;
# _ordnerlose_zweige_pruefen -> ohne_ordner_beenden; neue Abhaengigkeiten: leer.
# Gefangene Fehler vor Verify RED: fehlendes/null mergeCommit wird zum Fund;
# Fetch-Ausfall verdeckt lokales Nein; veraltete Remote-Refs erfinden einen Fund.
# Wurzel-Fix: Belegstaerke an der gh/git-Grenze unterscheiden, kein neuer Rueckfall.
# Nachbesserung #5826: Dateien scripts/orca_ticket.py und diese Testdatei;
# Abhaengigkeiten: Praxis-Urteil -> Abschluss/Vorschau -> gh/git/Import-Naehte.
# Neue Abhaengigkeiten: leer. Gefangene Fehler vor Verify RED: ein alter
# Vermerk deckt einen anderen Ausfall; Import-Syntaxfehler umgeht den Ausfallweg.
@pytest.mark.parametrize("gleicher_grund", [False, True])
def test_wieder_geoeffnet_neuer_ausfall_neuer_vermerk(welt, monkeypatch, capsys, gleicher_grund):
    aktiv = _ausfall_naehte(welt, monkeypatch, "gh")
    assert run(welt, "--hans-wort", "ja") == 0
    erster = _ausfall_vermerke(welt)[0]["body"]
    welt.state = "OPEN"  # GitHub-Naht: Hans hat das Ticket wieder geoeffnet.
    aktiv["an"] = gleicher_grund
    if not gleicher_grund:
        _ausfall_naehte(welt, monkeypatch, "fetch")
    welt.calls.clear()
    welt.effects.clear()
    assert run(welt, "--hans-wort", "ja") == 0
    vermerke = _ausfall_vermerke(welt)
    assert len(vermerke) == (1 if gleicher_grund else 2)
    assert vermerke[0]["body"] == erster
    if not gleicher_grund:
        assert "Praxis-fetch ausgefallen" in vermerke[1]["body"]
        schreiben = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "comment"))
        gegenlesen = next(i for i, c in enumerate(welt.calls) if i > schreiben
                         and c[:3] == ("gh", "issue", "view") and "comments" in c)
        schliessen = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "close"))
        assert schreiben < gegenlesen < schliessen
    assert welt.state == "CLOSED" and welt.target.exists() and welt.branch and welt.entry
    assert "Räumen ausgesetzt" in capsys.readouterr().out


@pytest.mark.parametrize("modul", ["praxis_lauf", "welle_merge", "ticket_sitzung"])
@pytest.mark.parametrize("fehler", [SyntaxError, NameError])
def test_kaputtes_modul_ist_ausfall(welt, tmp_path, monkeypatch, capsys, modul, fehler):
    if modul != "praxis_lauf":
        from test_wksbau6_b7_u3 import _FakeTor
        w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    else:
        w = welt
    importieren = builtins.__import__
    getroffen = []

    def kaputt(name, *args, **kw):
        # Nur die Import-Grenze der Praxis-Pruefung faellt aus, nicht fremde
        # Vorpruefungen des echten Abschlussweges.
        if name == modul and sys._getframe(1).f_code.co_name in {
                "<lambda>", "_praxis_pruefung", "_leer_fall", "_papier_merge_marke",
                "_papier_seite_pruefen", "_praxis_import"}:
            getroffen.append(name)
            raise fehler("kaputtes Praxis-Modul " + name)
        return importieren(name, *args, **kw)

    monkeypatch.setattr(builtins, "__import__", kaputt)
    assert run(w, "--hans-wort", "ja") == 0
    assert getroffen and w.state == "CLOSED"
    kommentare = w.kommentare if w is welt else w.praxis
    assert len(ot._praxis_ausfall_marken(kommentare, "2118")) == 1
    assert w.target.exists() and w.branch and w.entry
    assert "Räumen ausgesetzt" in capsys.readouterr().out


# Ursachen-Umbau: betroffene Abhaengigkeiten sind praxis_lage -> _praxis_pruefung,
# _beenden/ohne_ordner_beenden und deren gh/git/Orca-Naehte; neue Abhaengigkeiten: leer.
# Gefangener Fehler vor Verify RED: eine ausgefallene Papier-Quelle verdeckt den
# lesbaren Code-Merge-Fund; ein Code-PR-Ausfall erfindet im LEER-Fall eine Code-Marke.
_FUNDE = ["keine_marke", "rot", "kontingent", "alt", "papier_fehlt", "papier_alt",
          "papier_zweig", "leer_code_zweig", "code_fehlt", "merge", "unbekannt"]
_AUSFAELLE = ["import", "code_prs", "papier_prs", "papier_fetch", "code_fetch"]
# Alt hat keine Papier-Seite und keinen LEER-Vertrag; daher entfallen dort diese
# Fund-Arten und Papier-Ausfaelle. Ohne erfolgreichen Code-fetch ist ein fehlendes
# Objekt nicht belegt; ein lokales Nein bleibt Fund. Ohne PR-Liste fehlt der Merge.
_FUND_PAARE = [(weg, fund, fehler) for weg in ("alt", "ks-bau") for fund in _FUNDE
              for fehler in _AUSFAELLE
              if not (weg == "alt" and (fund in {"papier_fehlt", "papier_alt", "papier_zweig",
                                                "leer_code_zweig", "code_fehlt"}
                                       or fehler in {"papier_prs", "papier_fetch"}))
              if not (fund in {"merge", "unbekannt"} and fehler == "code_prs")
              if not (fund == "unbekannt" and fehler == "code_fetch")
              # Papier-PR ist der einzige Beleg fuer die fehlende/alte Papier-Marke.
              if not (fund in {"papier_fehlt", "papier_alt"} and fehler == "papier_prs")
              # Code-PR belegt hier, dass LEER nicht greift und art=code noetig ist.
              if not (fund == "code_fehlt" and fehler == "code_prs")
              # Ohne Fetch derselben Seite ist der Zweig-Vergleich gegen den
              # frischen origin/main nicht belegbar, also kein lesbarer Fund.
              if not (fund == "papier_zweig" and fehler == "papier_fetch")
              if not (fund == "leer_code_zweig" and fehler == "code_fetch")]
_FUND_PAARE += [("alt", "ohne_pr_zweig", "code_fetch"),
                ("ks-bau", "projekt_zweig", "papier_prs")]
# Merge-Nachbesserung: muss; scripts/orca_ticket.py, diese Parameterfaelle und
# vergleich288.py; Abhaengigkeiten: _leer_fall -> Projekt-/Papier-Teile ->
# praxis_lage -> ende/Raeum-Vorpruefung; neue Abhaengigkeiten: leer.
# Verify RED: bisher wird die Projekt-PR-/Marken-Quelle gar nicht gelesen;
# ein ungelandeter Projekt-Zweig neben Papier-Ausfall wird dadurch uebersehen.


def _teil_ausfall(w, monkeypatch, fehler, code_cwd=None, papier_cwd=None):
    gh, git, importieren = w.gh, w.git, builtins.__import__
    anfragen = dict.fromkeys(_AUSFAELLE, 0)

    def gh_fehler(*args):
        if args[:2] == ("pr", "list"):
            repo = args[args.index("--repo") + 1] if "--repo" in args else None
            if repo is not None and not repo.endswith(("/kalter-stern", "/ks-bau")):
                return gh(*args)  # Projekt-Quelle ist ein eigener Teil, keine Code-Wiederholung.
            papier = repo is not None and repo.endswith("/kalter-stern")
            anfragen["papier_prs" if papier else "code_prs"] += 1
            if fehler == ("papier_prs" if papier else "code_prs"):
                raise ot.Abbruch(fehler + " ausgefallen")
        return gh(*args)

    def git_fehler(*args, **kw):
        if args == ("fetch", "origin", "main"):
            cwd = Path(kw.get("cwd", ot.ROOT))
            if code_cwd is not None and cwd not in (code_cwd, papier_cwd):
                return git(*args, **kw)  # Eigenstaendiger Projekt-fetch.
            papier = papier_cwd is not None and cwd == papier_cwd
            anfragen["papier_fetch" if papier else "code_fetch"] += 1
            if fehler == ("papier_fetch" if papier else "code_fetch"):
                raise ot.Abbruch(fehler + " ausgefallen")
        return git(*args, **kw)

    def import_fehler(name, *args, **kw):
        if name == "praxis_lauf":
            anfragen["import"] += 1
        if fehler == "import" and name == "praxis_lauf":
            raise ImportError("import ausgefallen")
        return importieren(name, *args, **kw)

    monkeypatch.setattr(w, "gh", gh_fehler)
    monkeypatch.setattr(w, "git", git_fehler)
    monkeypatch.setattr(builtins, "__import__", import_fehler)
    return anfragen


@pytest.mark.parametrize("weg,fund,fehler", _FUND_PAARE)
def test_jeder_fund_gewinnt_gegen_jeden_ausfall(welt, monkeypatch, capsys, weg, fund, fehler):
    if weg == "ks-bau":
        from test_wksbau6_b7_u3 import _FakeTor
        if fund == "projekt_zweig":
            from test_praxis_tor_fremd_5938 import _Welt
            w = _Welt(welt.target.parent / "projekt", monkeypatch)
            # Die Projekt-Marke reicht zur Auswahl; kein Werkstueck im Abschluss-Fake.
            (w.werk / ".git").unlink()
            w.werk.rmdir()
            w.projekt_lokal_rc = 1
        else:
            w = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
            w.praxis = [kommentar()]
        code = ot.code_seite(w, w.target)
    else:
        w, code = welt, None
    kommentare = w.praxis if code else w.kommentare
    erwartet = {"keine_marke": "keine Marke", "rot": "Marke rot", "kontingent": "Kontingent",
                "alt": "aelter als letzte Landung", "papier_fehlt": "keine Marke art=papier",
                "papier_alt": "aelter als der Merge", "papier_zweig": "Papier-Zweig",
                "leer_code_zweig": "traegt", "code_fehlt": "keine Marke art=code",
                "merge": "aelter als Merge", "unbekannt": "unbekannt",
                "ohne_pr_zweig": "Code-Zweig", "projekt_zweig": "Projekt"}[fund]
    if fund == "ohne_pr_zweig":
        w.prs = []
    if fund == "keine_marke":
        kommentare.clear()
    elif fund in {"rot", "kontingent"}:
        kommentare[:] = [kommentar("ROT" if fund == "rot" else "NICHT-PRUEFBAR")]
    elif fund == "alt":
        kommentare.append(landung(zeit="2026-12-05T00:00:00Z"))
    elif fund in {"papier_fehlt", "papier_alt"}:
        w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                         "mergedAt": "2026-12-05T00:00:00Z"}]
        if fund == "papier_alt":
            kommentare.append(kommentar(art="papier"))
    elif fund == "code_fehlt":
        kommentare[:] = [kommentar(art="papier")]
    elif fund == "leer_code_zweig":
        w.code_prs = []
        w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                         "mergedAt": "2026-12-03T00:00:00Z"}]
        w.landung("Landestand: code=LEER papier=GELANDET")
        w.vor_main = "1"
    git = w.git

    def fund_git(*args, **kw):
        if fund == "ohne_pr_zweig" and args[:2] == ("merge-base", "--is-ancestor") and w.zweig in args:
            return SimpleNamespace(stdout="", returncode=1)
        if fund == "papier_zweig" and Path(kw.get("cwd", ot.ROOT)) == w.papier_haupt:
            if args[:2] == ("branch", "--list"):
                return SimpleNamespace(stdout=w.zweig, returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor"):
                return SimpleNamespace(stdout="", returncode=1)
        if fund in {"merge", "unbekannt"} and args[:2] == ("merge-base", "--is-ancestor") and MERGE in args:
            return SimpleNamespace(stdout="", returncode=1 if fund == "merge" else 128)
        if fund == "unbekannt" and args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=128)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", fund_git)
    anfragen = _teil_ausfall(w, monkeypatch, fehler, w.target if code else None, w.papier_haupt if code else None)
    lage = ot.praxis_lage(w, "2118", code=code)
    # V7: #5826 E1, Hans 2026-12-29: reine Marken-Funde sind Hinweise;
    # der unabhaengige Ausfall schliesst mit Vermerk, aber ohne Raeumen.
    markenfund = fund in {"keine_marke", "rot", "kontingent", "alt", "papier_fehlt",
                         "papier_alt", "code_fehlt"} or (fund in {"merge", "ohne_pr_zweig"} and fehler == "code_fetch")
    # V7 E1-Nachtrag Punkt 2: nicht in der Marke ist kein Landungs-Fund;
    # ohne frischen Fetch ist der zusaetzliche main-Vergleich nur Ausfall.
    assert not lage.frei and lage.ausfall is markenfund, lage.grund
    assert erwartet in lage.grund
    assert all(zahl <= 1 for zahl in anfragen.values()), anfragen
    if anfragen[fehler]:
        assert ("nicht belegbar" if markenfund else "zusaetzlicher Ausfall") in lage.grund and fehler in lage.grund
    # Der Fund kann die ausgefallene Quelle unnoetig machen; wird sie gelesen,
    # muss der zusaetzliche Ausfall in der Meldung stehen, nicht das Urteil ersetzen.
    # Die unabhaengige Ordner-Vorpruefung hat selbst frisch gefetcht und
    # sperrt den Ohne-PR-Zweig bereits vor dem hier ausgefallenen Praxis-fetch.
    abschluss_hart = fund == "ohne_pr_zweig"
    assert run(w, "--hans-wort", "ja") == (0 if markenfund and not abschluss_hart else 1)
    if markenfund and not abschluss_hart:
        assert w.state == "CLOSED" and w.target.exists() and w.entry and w.branch
        assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
    else:
        assert w.state == "OPEN" and w.effects == [] and w.target.exists()
    capsys.readouterr()


@pytest.mark.parametrize("fehler", _AUSFAELLE + ["projekt_prs", "ticket_marken"])
@pytest.mark.parametrize("landestand", [False, True])
@pytest.mark.parametrize("alte_code_marke", [False, True])
def test_leer_fall_mit_ausfall_bleibt_ausfall(welt, monkeypatch, fehler, landestand, alte_code_marke):
    from test_wksbau6_b7_u3 import _FakeTor
    if fehler in {"projekt_prs", "ticket_marken"}:
        from test_praxis_tor_fremd_5938 import _Welt
        w = _Welt(welt.target.parent / "projekt", monkeypatch)
        (w.werk / ".git").unlink()
        w.werk.rmdir()
    else:
        w = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
    w.praxis = [kommentar(art="papier")]
    w.code_prs = []
    if landestand:
        w.landung("Landestand: code=LEER papier=GELANDET")
        w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                         "mergedAt": "2026-12-03T00:00:00Z"}]
    if alte_code_marke:
        w.praxis.insert(0, kommentar("ROT", zeit="2026-12-02T00:00:00Z"))
    git = w.git

    def leere_papier_seite(*args, **kw):
        if args == ("rev-list", "--count", "origin/main..HEAD") and Path(kw.get("cwd", ot.ROOT)) == w.papier:
            return SimpleNamespace(stdout="0\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", leere_papier_seite)
    code = ot.code_seite(w, w.target)
    assert ot.praxis_lage(w, "2118", code=code).frei
    if fehler in {"projekt_prs", "ticket_marken"}:
        w.kaputt = "projekt-prs" if fehler == "projekt_prs" else "marken"
    else:
        _teil_ausfall(w, monkeypatch, fehler, w.target, w.papier_haupt)
    lage = ot.praxis_lage(w, "2118", code=code)
    assert not lage.frei and lage.ausfall, lage.grund
    assert "keine Marke art=code" not in lage.grund
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and w.target.exists() and w.papier.exists()
    assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
    if fehler in {"projekt_prs", "ticket_marken"}:
        assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
        w.effects.clear()
        assert run(w, "--hans-wort", "ja") == 0
        assert w.target.exists() and w.papier.exists() and w.entry and w.branch
        assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
        assert not any(c[:3] == ("orca", "worktree", "rm")
                       or c[:3] == ("git", "branch", "-D") for c in w.effects)


def test_ausfall_schliesst_auch_ohne_orca_eintrag(welt, monkeypatch, capsys):
    _ausfall_naehte(welt, monkeypatch, "gh")
    welt.entry = False
    assert run(welt, "--hans-wort", "ja") == 0
    assert "Ticket zu, Räumen ausgesetzt" in capsys.readouterr().out
    assert welt.state == "CLOSED" and welt.target.exists() and welt.branch
    assert len(_ausfall_vermerke(welt)) == 1
    assert not any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)


# R5: notwendigkeit muss. Dateien: orca_ticket.py, diese Tests, vergleich288.py,
# 11c_8/11c_ticket_sitzung und Audit-Regel; neue Abhaengigkeiten: leer.
# Wurzel: unbekannte Kommentar-Lage ist kein Beleg fuer fehlende Landung/Antraege.
# Vor Verify RED: _leer_fall erfindet bei ganz/teilweise unlesbaren Kommentaren
# einen harten Papier-/Projekt-Fund; beenden rekonstruiert KindArbeitet und
# verliert Identitaet, kern und sitzung. Die Tests treiben Urteil/ende bzw.
# den echten Sammel-Wrapper; nur Quellen bzw. dessen werfender Auftrag sind ersetzt.
@pytest.mark.parametrize("quelle", ["ganz", "einzeln"])
def test_e1_r5_unlesbare_kommentare_schliessen_mit_vermerk(tmp_path, monkeypatch, capsys, quelle):
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = []
    w.praxis = [kommentar(art="papier")]
    gh = w.gh

    def ausfall(*args):
        caller = sys._getframe(1)
        if caller.f_code.co_name == "markiert":  # ende_kommentare ist ein Transport-Wrapper.
            caller = caller.f_back
        if (args[:2] == ("issue", "view") and "comments" in args
                and caller.f_code.co_name == "kommentare_lesen"):
            if quelle == "ganz":
                raise ot.Abbruch("Kommentare ausgefallen")
            # Ein unlesbarer Kommentar koennte eine Landung enthalten;
            # die daneben lesbare Marke beweist deren Abwesenheit nicht.
            return json.dumps({"comments": w.praxis + [{"body": None}]})
        return gh(*args)

    monkeypatch.setattr(w, "gh", ausfall)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert not lage.frei and lage.ausfall, lage.grund
    assert "kein gemergter Papier-/Projekt-Antrag" not in lage.grund
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and w.target.exists() and w.papier.exists() and w.branch and w.entry
    assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
    assert not any(c[:3] == ("orca", "worktree", "rm") or c[:3] == ("git", "branch", "-D")
                   or c[:2] == ("git", "restore") for c in w.effects)
    schreiben = next(i for i, c in enumerate(w.calls) if c[:3] == ("gh", "issue", "comment"))
    schliessen = next(i for i, c in enumerate(w.calls) if c[:3] == ("gh", "issue", "close"))
    assert schreiben < schliessen
    assert "Räumen ausgesetzt" in capsys.readouterr().out


@pytest.mark.parametrize("art", [ot.Abbruch, ot.KindArbeitet])
def test_e1_r5_sammel_ausnahme_bleibt_erhalten(welt, monkeypatch, art):
    sitzung = {"orcaSessionId": "kind", "state": "working"}
    kern = "Kind arbeitet wieder; Raeumen abgebrochen"
    fehler = (art("Vorspann: " + kern, kern=kern, sitzung=sitzung)
              if art is ot.KindArbeitet else art(kern))
    hinweis = "Hinweis: Praxis-Marke rot"

    def auftrag(*args, hinweise_ausgegeben, **kw):
        hinweise_ausgegeben.add(hinweis)
        raise fehler

    # Geprueft wird der Wrapper, nicht ein nachgebauter Sitzungs-Schutz.
    monkeypatch.setattr(ot, "_beenden_mit_ruecknahme", auftrag)
    b = SimpleNamespace(ziel=SimpleNamespace(nr="2118"))
    with pytest.raises(art) as exc:
        ot.beenden(welt, b, "ja", sammel=True)
    assert exc.value is fehler
    assert str(exc.value).count(hinweis) == 1
    if art is ot.KindArbeitet:
        assert exc.value.sitzung is sitzung
        assert exc.value.kern == kern + "\n" + hinweis
        assert "Vorspann" not in exc.value.kern
    assert welt.effects == []


# E1n: muss; nur die vier beauftragten Testdateien werden angepasst.
# Abhaengigkeiten: Fake-Git -> Abnahme-/Praxis-Lesung -> praxis_lage/ende;
# neue Abhaengigkeiten, Grenzen und gh-Aufrufe: leer. Wurzel ist die
# gemeinsame Test-Naht, nicht das Urteil oder eine gelockerte Aufrufzahl.
# Fehler vor Verify RED: der Abnahme-fetch zaehlt als zweiter Praxis-fetch
# und kann einen Praxis-Quellenausfall erfinden. Der Abschlussweg bleibt echt.
def test_e1n_abnahme_und_praxis_quellen_getrennt(welt, monkeypatch, abnahme_git):
    quellen = _teil_ausfall(welt, monkeypatch, "")
    lage = ot.praxis_lage(welt, "2118")
    assert lage.frei and not lage.ausfall, lage.grund
    assert quellen["code_fetch"] == 1, quellen
    assert all(zahl <= 1 for zahl in quellen.values()), quellen
    assert welt.state == "OPEN" and welt.effects == []
    assert [args[0] for args, _ in abnahme_git["calls"]] == ["fetch", "log"]
    assert all(cwd == Path(welt.grundkopie_pfad("ks-bau")) for _, cwd in abnahme_git["calls"])


# Naechster vorhandener Test: test_abnahme_sicht::test_ende_sperrt_in_allen_varianten
# prueft die Abnahme-Sperre, aber nicht ihre Kreuzung mit Marken-Hinweisen;
# test_ausfall_ist_laut prueft das Ausfall-Urteil, nicht Vermerk+Schliessen ohne Raeumen.
# Gefangener Fehler: ein weicher Marken-Hinweis verdeckt Abnahme-Fund/Ausfall.
@pytest.mark.parametrize("markenlage", ["fehlt", "rot", "nicht-pruefbar"])
@pytest.mark.parametrize("abnahme", ["fund", "log", "fetch"])
def test_e1n_abnahme_bleibt_hart_oder_ausfall_ohne_raeumen(
        welt, monkeypatch, capsys, abnahme_git, markenlage, abnahme):
    welt.kommentare = ([] if markenlage == "fehlt" else
                       [kommentar("ROT" if markenlage == "rot" else "NICHT-PRUEFBAR")])
    if abnahme == "fund":
        # Git-Huelle wie git log von main; Parser und Abnahme-Urteil bleiben echt.
        abnahme_git["log"] = (f"@{MERGE} 2026-12-03T00:00:00+00:00 "
                              "Merge pull request #56 from test/ticket/2118-cockpit\n"
                              "tools/cockpit/a.py\n")
    else:
        abnahme_git["fehler"] = abnahme
    assert run(welt, "--hans-wort", "ja") == (1 if abnahme == "fund" else 0)
    text = capsys.readouterr()
    if abnahme == "fund":
        assert "Abnahme fehlt" in text.err and "ABNAHME COCKPIT #2118 stand=ks-bau#56" in text.err
        assert welt.state == "OPEN" and welt.effects == []
        assert not _ausfall_vermerke(welt)
    else:
        assert "Räumen ausgesetzt" in text.out and welt.state == "CLOSED"
        vermerke = _ausfall_vermerke(welt)
        assert len(vermerke) == 1 and "Abnahme-" + abnahme + " ausgefallen" in vermerke[0]["body"]
        schreiben = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "comment"))
        gegenlesen = next(i for i, c in enumerate(welt.calls) if i > schreiben
                         and c[:3] == ("gh", "issue", "view") and "comments" in c)
        schliessen = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "close"))
        assert schreiben < gegenlesen < schliessen
    assert welt.target.exists() and welt.entry and welt.branch
    assert not any(c[:3] in (("orca", "worktree", "rm"), ("git", "branch", "-D"))
                   or c[:2] == ("git", "restore") for c in welt.calls)
    assert [args[0] for args, _ in abnahme_git["calls"]] == ["fetch", "log"]


def _ausfall_vermerke(welt):
    return [k for k in welt.kommentare if isinstance(k["body"], str)
            and k["body"].startswith("<!-- ks-praxis-ausfall #2118 ")]


@pytest.mark.parametrize("fehler", ["import", "gh", "fetch"])
def test_ausfall_schliesst_mit_vermerk_und_raeumt_nicht(welt, monkeypatch, capsys, fehler):
    # W13-D4: fehlende Trennung Ausfall/Fund sperrt das Schliessen oder raeumt trotzdem.
    _ausfall_naehte(welt, monkeypatch, fehler)
    monkeypatch.setenv(ot.SESSION_VAR, "ausfall-test")
    welt.st = "aus"
    assert run(welt, "--hans-wort", "ja") == 0
    assert "Ticket zu, Räumen ausgesetzt:" in capsys.readouterr().out
    assert welt.state == "CLOSED" and welt.target.exists() and welt.entry and welt.branch
    vermerke = _ausfall_vermerke(welt)
    assert len(vermerke) == 1
    body = vermerke[0]["body"]
    assert body.splitlines()[0].endswith(" -->") and "praxis_lauf.py 2118" in body
    # main markiert ende-Kommentare gegen das Aufwecken der eigenen Sitzung.
    assert body.endswith("<!-- ks-sitzung ende-2118 -->")
    note_effekt = next(i for i, c in enumerate(welt.effects) if c[:3] == ("gh", "issue", "comment") and body in c)
    protokoll = next(i for i, c in enumerate(welt.effects) if c[0] == "protokoll")
    close_effekt = next(i for i, c in enumerate(welt.effects) if c[:3] == ("gh", "issue", "close"))
    assert note_effekt < protokoll < close_effekt
    schreiben = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "comment") and body in c)
    gegenlesen = next(i for i, c in enumerate(welt.calls) if i > schreiben and c[:3] == ("gh", "issue", "view") and "comments" in c)
    schliessen = next(i for i, c in enumerate(welt.calls) if c[:3] == ("gh", "issue", "close"))
    assert schreiben < gegenlesen < schliessen
    assert not any(c[:3] == ("orca", "worktree", "rm") or c[:3] == ("git", "branch", "-D") for c in welt.effects)
    assert not any(c[:3] == ("gh", "issue", "reopen") or c[:2] == ("git", "restore") for c in welt.calls)


@pytest.mark.parametrize("fehler", ["schreiben", "gegenlesen"])
def test_ausfall_ohne_belegten_vermerk_schliesst_nicht(welt, monkeypatch, capsys, fehler):
    # W13-D4: Kommentar-Anforderung allein ist kein belegter Vermerk.
    _ausfall_naehte(welt, monkeypatch, "gh")
    gh = welt.gh

    def defekter_vermerk(*args):
        if args[:2] == ("issue", "comment") and "--body" in args:
            welt.calls.append(("gh", *args))
            if fehler == "schreiben":
                raise ot.Abbruch("Vermerk-Schreiben ausgefallen")
            return ""  # GitHub bestaetigt Schreiben, aber Kennung fehlt beim frischen Lesen.
        return gh(*args)

    monkeypatch.setattr(welt, "gh", defekter_vermerk)
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Praxis-Ausfall-Vermerk nicht belegt" in capsys.readouterr().err
    assert any(c[:3] == ("gh", "issue", "comment") for c in welt.calls)
    assert welt.state == "OPEN" and welt.target.exists() and welt.entry and welt.branch
    assert not any(c[:3] == ("gh", "issue", "close") or c[:3] == ("orca", "worktree", "rm") for c in welt.calls)


@pytest.mark.parametrize("fehler", ["import", "gh", "fetch"])
@pytest.mark.parametrize("fund", ["fehlt", "rot", "kontingent", "alt", "andere_art_rot",
                                  "rot_kaputter_kommentar", "alt_kaputte_landung"])
def test_ausfall_verdeckt_lesbaren_fund_nicht(welt, monkeypatch, capsys, fehler, fund):
    # V7: #5826 E1, Hans 2026-12-29: Ausfall und Marken-Hinweis bleiben beide sichtbar.
    if fund == "andere_art_rot":
        # Neueste Marke je Art gilt fuer ks-bau; der Alt-Weg nutzt die neueste insgesamt.
        from test_wksbau6_b7_u3 import _FakeTor

        welt = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
    _ausfall_naehte(welt, monkeypatch, fehler)
    welt.kommentare = {
        "fehlt": [], "rot": [kommentar("ROT")],
        "kontingent": [kommentar("NICHT-PRUEFBAR")],
        "alt": [kommentar(), landung(zeit="2026-12-04T13:00:00Z")],
        "andere_art_rot": [kommentar("ROT", art="papier"), kommentar(zeit="2026-12-04T13:00:00Z")],
        "rot_kaputter_kommentar": [kommentar("ROT"), {"body": None}],
        "alt_kaputte_landung": [kommentar(), landung(zeit="2026-12-04T13:00:00Z"), landung(zeit="defekt")],
    }[fund]
    if fund == "andere_art_rot":
        welt.praxis = welt.kommentare
        # W13-D4: Papier-Fund am echten Tor belegen, nicht nur in der entfernten
        # Ausfall-Kopie: die Papier-Landung verlangt ihre eigene Marke.
        welt.praxis.insert(0, dict(landung(), body=landung()["body"] + "\nSeite papier"))
    # V7: #5826 E1, Hans 2026-12-29: Marken-Hinweis plus Ausfall schliesst ohne Raeumen.
    if fund == "rot_kaputter_kommentar":
        # Unlesbare Kommentar-Liste verhindert weiterhin den belegten Ausfall-Vermerk.
        assert run(welt, "--hans-wort", "ja") == 1
        assert welt.state == "OPEN" and welt.effects == [] and welt.target.exists()
        assert "Vermerk nicht belegt" in capsys.readouterr().err
        return
    assert run(welt, "--hans-wort", "ja") == 0
    assert welt.state == "CLOSED" and welt.target.exists() and welt.entry and welt.branch
    assert not any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)
    kommentare = welt.praxis if fund == "andere_art_rot" else welt.kommentare
    assert len(ot._praxis_ausfall_marken(kommentare, "2118")) == 1
    if fund == "andere_art_rot":
        assert "Marke rot" in capsys.readouterr().out


@pytest.mark.parametrize("fehler", ["import", "gh", "fetch"])
@pytest.mark.parametrize("art", ["code", "papier"])
def test_alt_ticket_ueberholte_rote_marke_haelt_nicht(welt, monkeypatch, fehler, art):
    # Faengt: Fund-Gegencheck verschaerft den Alt-Normalweg durch alte andere Art.
    andere_art = "papier" if art == "code" else "code"
    welt.kommentare = [kommentar("ROT", art=andere_art),
                       landung(zeit="2026-12-04T12:30:00Z"),
                       kommentar(zeit="2026-12-04T13:00:00Z", art=art)]
    frei, grund = ot.praxis_freigabe(welt, "2118")
    assert frei, grund
    _ausfall_naehte(welt, monkeypatch, fehler)
    lage = ot.praxis_lage(welt, "2118")
    assert not lage.frei and lage.ausfall, lage.grund
    assert "ausgefallen" in lage.grund and "Marke rot" not in lage.grund
    assert welt.effects == []


@pytest.mark.parametrize("fehler", [None, "import", "gh", "gh_raeumen"])
def test_verworfen_mit_altem_ausfall_vermerk_raeumt(tmp_path, monkeypatch, capsys, fehler):
    # Faengt: Raeum-Tor verliert verworfen/ohne_ordner aus dem Verwerfen-Tor.
    from test_orca_ticket_4467_beispiele import NR, Welt, verworfen

    echt = subprocess.run

    def begrenzt(*args, **kw):
        # H6: 30 s wie Nachbar-Fixture w; nur Test-Haenger rot, kein Produkt-Limit.
        kw.setdefault("timeout", 30)
        return echt(*args, **kw)

    monkeypatch.setattr(subprocess, "run", begrenzt)
    w = Welt(tmp_path / "verworfen", monkeypatch)
    w.kommentare = [{"body": f"<!-- ks-praxis-ausfall #{NR} " + "c" * 32 + " -->",
                     "createdAt": "2026-12-04T12:00:00Z"}]
    if fehler == "gh_raeumen":
        gh = w.gh

        def gh_nach_schliessen(*args):
            if w.state == "CLOSED" and args[:2] == ("pr", "list"):
                raise ot.Abbruch("Praxis-gh nach Schliessen ausgefallen")
            return gh(*args)

        monkeypatch.setattr(w, "gh", gh_nach_schliessen)
    elif fehler is not None:
        # Kein fetch-Fall: das belegte Verwerfen ohne Landung erreicht keinen Praxis-fetch.
        _ausfall_naehte(w, monkeypatch, fehler)
    rc, text = verworfen(w, capsys)
    if fehler is not None:
        # V7 #5826 cr-4: auch der Ausfall nach eigenem Schliessen rollt Verwerfen zurueck.
        assert rc == 1, text
        assert w.state == "OPEN"
        assert w.target.exists() and w.entry and w.lokale_zweige()
        assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
        assert not w.git_aufrufe("restore")
        assert not any(c[:2] == ("branch", "-D") for c in w.git_log)
        if fehler == "gh_raeumen":
            assert "Räumen ausgesetzt" in text
        else:
            assert w.effects == []
    else:
        assert rc == 0, text
        assert w.state == "CLOSED" and not w.target.exists() and not w.entry
        assert not w.lokale_zweige()
        assert w.remote_kopf() == w.kopf
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-praxis-ausfall ")]) == 1


# Betroffene Stellen: Naht.handgriffe_offen -> halte_tafel._quellzeilen,
# beenden -> praxis_raeum_vorpruefung -> wegwerf-Kommentar und Ausfall-Vermerk;
# Dokumentation: docs/tech/scripts/11c_8_orca_ticket.md. Neue Abhaengigkeiten: leer.
# Verify RED: unbekannte Einzelnummer verschwindet vor der Wirkung still;
# wegwerf nennt Hans-Wort statt der weiter sperrenden Praxis-Pruefung.
# Wurzel-Fix: Nummern vor dem Filter pruefen, Rueckweg aus der Sperre ableiten.
@pytest.mark.parametrize("sammel", [False, True, "wegwerf"])
def test_zweiter_lauf_raeumt_nach_ausfall_nicht(welt, monkeypatch, capsys, sammel):
    # W13-D4: das geschlossene Ticket umgeht beim Einzel-/Sammel-Nachzug nicht den Vermerk.
    aktiv = _ausfall_naehte(welt, monkeypatch, "gh")
    assert run(welt, "--hans-wort", "ja") == 0
    vorher = list(welt.effects)
    argv = ["ende", "--alle-pruefen", "--tickets", "2118", "--sammel-wort", "ja"] if sammel else ["ende", "--ticket", "2118", "--hans-wort", "ja"]
    # Sammel-Raeumen ist mit abschluss=aus freigegeben, nicht durch einen Test-Bypass.
    welt.st = "aus"
    if sammel == "wegwerf":
        monkeypatch.setattr(ot, "raeum_liste_lesen", lambda: [
            {"id": "O1", "mechanik": "orca-worktree-rm", "stellung": "raeumen",
             "wurzel": str(welt.target.parent)}])
        gh = welt.gh

        def gh_wegwerf(*args):
            if args[:2] == ("issue", "list"):
                return json.dumps([{"number": 2118}])
            if args[:3] == ("issue", "view", ot.WEGWERF_KOMMENTAR_TICKET):
                return json.dumps({"comments": []})
            if args[:3] == ("issue", "comment", ot.WEGWERF_KOMMENTAR_TICKET):
                return ""
            return gh(*args)

        monkeypatch.setattr(welt, "gh", gh_wegwerf)
        teil = ot.wegwerf(welt, ausfuehren=True)
        rueckweg = teil["kommentar_entwurf"].splitlines()[0].split("Rueckweg: ", 1)[1]
        assert "Räumen ausgesetzt" in teil["uebersprungen"][0]["detail"]
        assert "Praxis" in rueckweg and "Hans-Wort" not in rueckweg
        assert rueckweg == teil["uebersprungen"][0]["detail"].split("Räumen ausgesetzt: ", 1)[1]
    else:
        assert ot.main(argv, naht=welt) == 0
    # V7 #5826 cr-3: Nachzug wirkt, Raeumen und neue Kommentare bleiben gesperrt.
    assert welt.effects[len(vorher):] == [("marke", "2118"), ("board",)]
    assert welt.target.exists() and welt.entry and welt.branch
    assert len(_ausfall_vermerke(welt)) == 1
    assert "Räumen ausgesetzt" in capsys.readouterr().out
    aktiv["an"] = False
    assert ot.main(argv, naht=welt) == 0
    assert not welt.target.exists() and not welt.entry and not welt.branch
    assert len(_ausfall_vermerke(welt)) == 1


# Nachbesserung: betroffen sind scripts/orca_ticket.py (Praxis-/Abschluss-Tor),
# diese Datei, tests/test_orca_ticket.py und docs/tech/scripts/11c_8_orca_ticket.md.
# Abhaengigkeiten: gh/git/Orca-Systemgrenzen und halte_tafel; neue: leer.
# Verify RED: gemeinsamer Klon belegt keinen leeren Ticket-Ordner; ein Praxis-
# Ausfall darf lesbar ungelandete lokale/Klon/origin-Zweige nicht verdecken.
# Nachbesserung: nur orca_ticket.py, diese Datei und _runtime/5826/vergleich288.py;
# Abhaengigkeit code_seite -> _leer_fall -> Praxis-Urteil; neue: leer.
# Verify RED: code_seite(w) darf einen unsauberen Klon nicht als LEER freigeben.
# Wurzel-Fix: Vorgabevertrag an code_seite, kein Umgehungsschalter.
@pytest.mark.parametrize("unsauberer_klon", [False, True])
def test_ordnerlos_ohne_belegte_zweigfreiheit_haelt(tmp_path, monkeypatch, unsauberer_klon):
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    code = ot.code_seite(w)
    if unsauberer_klon:
        w.landung("Landestand: code=LEER papier=GELANDET")
        w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                         "mergedAt": "2026-12-03T00:00:00Z"}]
        git = w.git

        def klon_status(*args, **kw):
            if args == ("status", "--porcelain", "--untracked-files=all") and Path(kw["cwd"]) == code.cwd:
                return SimpleNamespace(stdout="?? neu.txt\n", returncode=0)
            return git(*args, **kw)

        monkeypatch.setattr(w, "git", klon_status)
    frei, grund = ot.praxis_freigabe(w, "2118", code=code, ohne_ordner=True, ohne_zweig=False)
    assert not frei and ("nicht sauber" if unsauberer_klon else "nicht als leer belegt") in grund
    assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("ort", ["lokal", "klon", "origin_papier", "origin_code"])
@pytest.mark.parametrize("ausfall", ["gh", "fetch", "ls-remote", "ls-remote-unlesbar", "vergleich"])
@pytest.mark.parametrize("markenlage", ["gruen", "fehlt", "rot", "nicht-pruefbar", "landung",
                                        "merge", "unbekannt", "nicht-main"])
def test_ordnerlos_ausfall_haelt_bei_ungelandetem_zweig(tmp_path, monkeypatch, ort, ausfall, markenlage):
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    _ordnerlos(w, monkeypatch)
    w.target.rename(tmp_path / "unbeteiligter-code")
    w.papier.rename(tmp_path / "unbeteiligtes-papier")
    w.p_reg = w.klon_wt = w.p_branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    # #5826 E1: auch lokale/Klon-/origin-Belege bleiben neben jeder Marken-Lage
    # unabhaengig. Bei ausgefallener PR-Liste ist das Marken-Merge-Alter nicht lesbar.
    if markenlage == "fehlt":
        w.praxis = []
    elif markenlage in ("rot", "nicht-pruefbar"):
        w.praxis = [kommentar("ROT" if markenlage == "rot" else "NICHT-PRUEFBAR")]
    elif markenlage == "landung":
        w.landung("Landestand: code=GELANDET papier=GELANDET", zeit="2026-12-05T00:00:00Z")
    elif markenlage == "merge":
        w.praxis = [kommentar(zeit="2026-12-01T00:00:00Z")]
    git, gh = w.git, w.gh
    aktiv = {"an": False}
    sha = "e" * 40

    def gh_ausfall(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": "projekt:ks-bau"}]})
        if args[:2] == ("pr", "list"):
            aktiv["an"] = True
            raise ot.Abbruch("Praxis-gh ausgefallen")
        return gh(*args)

    def git_zweig(*args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        code = cwd == w.klon
        passend = code == (ort in ("klon", "origin_code"))
        if args[:2] == ("merge-base", "--is-ancestor") and COMMIT in args and markenlage in ("unbekannt", "nicht-main"):
            return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" else 1)
        if args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" and args[2] == COMMIT + "^{commit}" else 0)
        if args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout=w.zweig + "\n" if passend and not ort.startswith("origin") else "", returncode=0)
        if aktiv["an"] and passend:
            if ausfall == "fetch" and args[0] == "fetch":
                raise ot.Abbruch("Zweig-fetch ausgefallen")
            if args[:2] == ("ls-remote", "--heads"):
                if ausfall == "ls-remote":
                    raise ot.Abbruch("Zweig-ls-remote ausgefallen")
                if ausfall == "ls-remote-unlesbar":
                    return SimpleNamespace(stdout="unlesbar", returncode=0)
                return SimpleNamespace(stdout=f"{sha} refs/heads/{w.zweig}\n" if ort.startswith("origin") else "", returncode=0)
            if args[:2] == ("for-each-ref", "--format=%(objectname) %(refname)"):
                return SimpleNamespace(stdout=f"{sha} refs/remotes/origin/{w.zweig}\n" if ort.startswith("origin") else "", returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor") and (w.zweig in args or sha in args):
                if ausfall == "vergleich":
                    raise ot.Abbruch("Zweig-Vergleich unlesbar")
                return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", git_zweig)
    monkeypatch.setattr(w, "gh", gh_ausfall)
    # V7: ohne Fetch ist origin/main alt; lokale Remote-Refs koennen auch nach
    # Fetch veraltet sein (kein prune). Ihr Nein ist daher nie ein harter Fund.
    if ausfall in ("vergleich", "fetch") or (ort.startswith("origin") and ausfall in ("ls-remote", "ls-remote-unlesbar")):
        text = ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert "Räumen ausgesetzt" in text
        assert {"vergleich": "Zweig-Vergleich unlesbar", "fetch": "Zweig-fetch ausgefallen",
                "ls-remote": "Zweig-ls-remote ausgefallen", "ls-remote-unlesbar": "nicht lesbar"}[ausfall] in text
        assert w.state == "CLOSED"
    else:
        with pytest.raises(ot.Abbruch, match="ungelandet"):
            ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert w.state == "OPEN" and w.effects == []
    assert w.branch and not any(c[:3] == ("git", "branch", "-D") for c in w.calls)


# Betroffene Stellen und Abhaengigkeiten: _praxis_pruefung -> Papier-/Vorfahren-
# Helfer sowie ordnerloses ende; Vorschau und Wirklauf teilen die Code-Ortswahl.
# Verbraucher: main, fern_beenden_vor_ort, _beenden; gh/git/Orca bleiben Grenzen.
# Texte: 11c_8 und erzeugte Wegweiser; neue Abhaengigkeiten und Konfiguration: leer.
# Gefangener Fehler vor Verify RED: fehlende Quellen werden zu erfundenen Funden
# und verhindern das Schliessen mit belegtem Ausfall-Vermerk (cr-1/3/4/5).
# Nachbesserung: nur diese Datei und scripts/orca_ticket.py; Abhaengigkeiten:
# Merge-Leser -> Praxis-Urteil -> Abschluss; Code-Ortswahl -> LEER -> Vorschau.
# Neue Abhaengigkeiten: leer. Verify RED faengt unlesbare Merge-Zeiten, die
# freigeben, sowie sachfremden Klon-Status/HEAD als Ticket-Fund. Wurzel-Fix:
# gemeinsame UTC-Lesung und explizite Trennung von Ordner- und Zweig-Belegen.
# R14: muss; betroffen: scripts/orca_ticket.py, diese Datei und
# docs/tech/scripts/11c_8_orca_ticket.md. Abhaengigkeiten: _leer_fall und
# _praxis_pruefung -> praxis_lage -> ende/Raeum-Vermerk; ruhe_zweig_suchen
# sperrt auf bei lokalem Restzweig. Neue Abhaengigkeiten: leer.
# Verify RED: Papier-Gruen verdeckt Code-Rot/Fehlt/Alt bei PR-Ausfall;
# unbekannte Listen erfinden LEER-Funde; Rueckweg verlangt unnoetiges auf
# und nennt ruhen nicht. Wurzel: Belegstaerke vor Urteil, nicht Fehler umdeuten.
@pytest.mark.parametrize("fall", [
    f"mergezeit-{weg}-{zeit}-{beleg}"
    for weg in ("alt", "code")
    for zeit in ("fehlt", "null", "leer", "muell", "ohneZ", "gemischt")
    for beleg in ("enthalten", "fund")
] + ["r14-code-rot", "r14-code-fehlt", "r14-code-alt", "r14-leer",
     "r14-ohne-landung-rot", "r14-ordnerlos-papier", "r14-ordnerlos-code",
     "r14-kein-papier", "r14-rueckweg", "r14-handgriff"]
  + ["cr-1", "cr-1-papier-head", "cr-2", "cr-3", "cr-4", "cr-5-repo", "cr-5-main", "code-ohne-pr-kommentarluecke",
                                "merge-fehlt", "merge-null", "merge-oid-ungueltig",
                                "fetch-merge-ja", "fetch-merge-objekt-fehlt",
                                "fetch-ohne-pr-ja", "fetch-ohne-pr-objekt-fehlt"])
def test_unbelegter_fund_bleibt_ausfall(welt, monkeypatch, tmp_path, fall):
    if fall.startswith("r14-"):
        from test_wksbau6_b7_u3 import _FakeTor
        w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
        w.code_prs = []
        if fall not in {"r14-ordnerlos-papier", "r14-ordnerlos-code", "r14-kein-papier", "r14-rueckweg"}:
            w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                             "mergedAt": "2026-12-04T12:00:00Z"}]
        code = ot.code_seite(w, w.target)
        code_landung = dict(landung(zeit="2026-12-04T10:00:00Z"),
                            body=landung()["body"] + "\nSeite code")
        papier_landung = dict(landung(zeit="2026-12-04T12:00:00Z"),
                              body=landung()["body"] + "\nSeite papier")
        papier_gruen = kommentar(zeit="2026-12-04T13:00:00Z", art="papier")
        w.praxis = [code_landung]
        if fall != "r14-code-fehlt":
            w.praxis.append(kommentar(
                "ROT" if fall in {"r14-code-rot", "r14-ohne-landung-rot"} else "GRUEN",
                zeit="2026-12-04T09:00:00Z" if fall == "r14-code-alt" else "2026-12-04T11:00:00Z"))
        if fall != "r14-kein-papier":
            w.praxis.extend([papier_landung, papier_gruen])
        if fall in {"r14-leer", "r14-ohne-landung-rot"}:
            w.praxis.pop(0)
        if fall == "r14-leer":
            w.landung("Landestand: code=LEER papier=GELANDET", zeit="2026-12-04T12:00:00Z")
        if fall.startswith("r14-ordnerlos-"):
            w.praxis = [kommentar(art=fall.rsplit("-", 1)[1])]
        if fall == "r14-rueckweg":
            w.praxis = [kommentar()]
        if fall == "r14-handgriff":
            w.praxis = [papier_gruen]
            w.landung("Landestand: code=LEER papier=GELANDET", zeit="2026-12-04T12:00:00Z")
            w.vor_main = "1"
        fehler = ("" if fall == "r14-handgriff" else
                  "papier_prs" if fall.startswith("r14-ordnerlos-") else "code_prs")
        _teil_ausfall(w, monkeypatch, fehler, w.target, w.papier_haupt)
        ordnerlos = fall.startswith("r14-ordnerlos-")
        lage = ot.praxis_lage(w, "2118", code=code, ohne_ordner=ordnerlos, ohne_zweig=ordnerlos)
        if fall == "r14-handgriff":
            assert not lage.frei and not lage.ausfall and "traegt 1 Commit" in lage.grund, lage.grund
            assert lage.grund.count(f"kein gemergter Code-Antrag in {code.repo}; ") == 1
        elif fall.startswith("r14-code-"):
            erwartet = {"r14-code-rot": "Marke rot", "r14-code-fehlt": "keine Marke art=code",
                        "r14-code-alt": "aelter als letzte Landung"}[fall]
            # V7: #5826 E1, Hans 2026-12-29: Marken-Hinweis verdeckt den Ausfall nicht.
            assert not lage.frei and lage.ausfall and erwartet in lage.grund, lage.grund
            assert run(w, "--hans-wort", "ja") == 0
            assert w.state == "CLOSED" and w.target.exists() and w.entry and w.branch
            assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
            assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
        else:
            assert not lage.frei and lage.ausfall, lage.grund
            assert "keine Marke art=code" not in lage.grund
            assert "keine Marke art=papier" not in lage.grund
            assert "nicht als leer belegt" not in lage.grund
            if fall == "r14-rueckweg":
                ot._praxis_ausfall_ablegen(w, "2118", lage.grund, ohne_ordner=True)
                body = w.praxis[-1]["body"]
                sperre = ot.praxis_raeum_vorpruefung(w, "2118", code=code,
                                                  ohne_ordner=True, frueher=("ks-bau", False))
                for text in (body, sperre):
                    assert text.index("ende erneut") < text.index("gh issue reopen 2118")
                    assert text.index("gh issue reopen 2118") < text.index("orca_ticket.py ruhen --ticket 2118")
                    assert text.index("orca_ticket.py ruhen --ticket 2118") < text.index("orca_ticket.py auf 2118")
                # Echter Start-Schutz liest den lokalen Rest und verlangt ruhen;
                # kein auf/ruhen/ende gegen echte Tickets oder Programme.
                with pytest.raises(ot.Abbruch, match="erst .*orca_ticket.py ruhen"):
                    ot.ruhe_zweig_suchen(w, "2118", lambda _: "", cwd=w.target)
        return
    if fall.startswith("mergezeit-"):
        _, weg, zeit, beleg = fall.split("-")
        if weg == "code":
            from test_wksbau6_b7_u3 import _FakeTor
            w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
            prs = w.code_prs
            code = ot.code_seite(w, w.target)
            befund = ot.pruefen(w, ot.Ziel(w.target, w.zweig, repo=w.klon), "ja", False)
        else:
            w, prs, code = welt, welt.prs, None
        lesbar = dict(prs[0], mergedAt="2026-12-03T00:00:00Z")
        if zeit == "fehlt":
            prs[0].pop("mergedAt")
        else:
            prs[0]["mergedAt"] = {"null": None, "leer": "", "muell": "unlesbar",
                                  "ohneZ": "2026-12-05T00:00:00+00:00",
                                  "gemischt": "2026-12-01T00:00:00Z"}[zeit]
        if zeit == "gemischt":
            prs.append(dict(lesbar, mergedAt="ungueltig"))
        prs.append(lesbar)  # juengster lesbarer Merge bleibt trotz Ausfall pruefbar
        git = w.git

        def merge_beleg(*args, **kw):
            if args[:2] == ("merge-base", "--is-ancestor") and args[2:4] == (MERGE, COMMIT):
                return SimpleNamespace(stdout="", returncode=1 if beleg == "fund" else 0)
            return git(*args, **kw)

        monkeypatch.setattr(w, "git", merge_beleg)
        lage = ot.praxis_lage(w, "2118", code=code)
        assert not lage.frei, lage.grund
        if beleg == "fund":
            # V7: #5826 E1, Hans 2026-12-29: alte Marke ist Hinweis, Zeitfehler Ausfall.
            assert lage.ausfall and "Marke aelter als Merge" in lage.grund, lage.grund
        if lage.ausfall:
            assert lage.ausfall and "Merge-Zeit" in lage.grund, lage.grund
            if weg == "code":
                assert "Räumen ausgesetzt" in ot.beenden(w, befund, "ja")
            else:
                assert run(w, "--hans-wort", "ja") == 0
            assert w.state == "CLOSED" and w.target.exists() and w.branch and w.entry
            kommentare = w.praxis if weg == "code" else w.kommentare
            assert len(ot._praxis_ausfall_marken(kommentare, "2118")) == 1
        return
    # V7: fehlendes/null mergeCommit ist wie ein ungueltiger oid unlesbare
    # gh-Antwort (Altstand fc161816fa), kein belegter fachlicher Fund.
    if fall.startswith("merge-"):
        if fall == "merge-fehlt":
            del welt.prs[0]["mergeCommit"]
        else:
            welt.prs[0]["mergeCommit"] = None if fall == "merge-null" else {"oid": "ungueltig"}
    if fall.startswith("fetch-"):
        if fall.startswith("fetch-ohne-pr"):
            welt.prs = []
        fetch_git = welt.git

        def fetch_luecke(*args, **kw):
            if args == ("fetch", "origin", "main"):
                raise ot.Abbruch("Code-fetch ausgefallen")
            if args[:2] == ("merge-base", "--is-ancestor"):
                welt.calls.append(("git", *args))
                return SimpleNamespace(stdout="", returncode=128 if fall.endswith("objekt-fehlt") else 0)
            if args[:2] == ("cat-file", "-e"):
                return SimpleNamespace(stdout="", returncode=128 if fall.endswith("objekt-fehlt") else 0)
            return fetch_git(*args, **kw)

        monkeypatch.setattr(welt, "git", fetch_luecke)
    if fall == "cr-1":
        test_ordnerlos_ausfall_haelt_bei_ungelandetem_zweig(tmp_path, monkeypatch, "origin_papier", "fetch", "gruen")
        return
    if fall == "cr-2":
        _ordnerlos(welt, monkeypatch)
        git = welt.git

        def fetch_warnung(*args, **kw):
            if args[0] == "fetch":
                return SimpleNamespace(stdout="", stderr="warning: redirecting to https://example.invalid/repo", returncode=0)
            return git(*args, **kw)

        monkeypatch.setattr(welt, "git", fetch_warnung)
        ot.ohne_ordner_beenden(welt, "2118", "ja", False)
        assert welt.state == "CLOSED"
        return
    if fall in ("cr-1-papier-head", "cr-3", "cr-4", "code-ohne-pr-kommentarluecke"):
        from test_wksbau6_b7_u3 import _FakeTor
        w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
        if fall == "code-ohne-pr-kommentarluecke":
            w.code_prs = []
            w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                              "mergedAt": "2026-12-03T00:00:00Z"}]
            w.praxis = [kommentar(), kommentar(art="papier"), kommentar(zeit="unlesbar")]
        elif fall == "cr-3":
            w.code_prs = []
            w.landung("Landestand: code=LEER papier=GELANDET")
            w.praxis[-1]["createdAt"] = "unlesbar"
            w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                              "mergedAt": "2026-12-03T00:00:00Z"}]
            w.praxis.insert(0, kommentar(art="papier"))
        elif fall == "cr-4":
            _teil_ausfall(w, monkeypatch, "papier_prs", w.target, w.papier_haupt)
        else:
            w.code_prs = []
            w.praxis = [kommentar(art="papier")]
        # Der Papier-Ordner war beim separaten harten Raeum-Schutz sauber.
        # Erst die Praxis-Lesung sieht die Notiz: sie darf ohne PR-Liste keinen
        # eigenen LEER-Fund erfinden; die harte Schutzpruefung bleibt unveraendert.
        befund = ot.pruefen(w, ot.Ziel(w.target, w.zweig, repo=w.klon), "ja", False)
        git = w.git

        def papier_status(*args, **kw):
            # Code-Commit existiert nicht im Papier-/Skript-Repo. Eine
            # Kommentarluecke darf diese sachfremde Pruefung nicht ausloesen.
            if fall == "code-ohne-pr-kommentarluecke" and args[:2] == ("cat-file", "-e") and "cwd" not in kw:
                return SimpleNamespace(stdout="", returncode=128)
            if fall == "code-ohne-pr-kommentarluecke" and args[:2] == ("merge-base", "--is-ancestor") and "cwd" not in kw:
                return SimpleNamespace(stdout="", returncode=128)
            if fall == "cr-1-papier-head":
                papier = Path(kw.get("cwd", ot.ROOT)) in (w.papier, w.papier_haupt)
                if papier and args == ("fetch", "origin", "main"):
                    raise ot.Abbruch("Papier-fetch ausgefallen")
                if papier and args == ("rev-list", "--count", "origin/main..HEAD"):
                    return SimpleNamespace(stdout="1\n", returncode=0)
            if fall == "cr-4" and args == ("status", "--porcelain", "--untracked-files=all") and Path(kw.get("cwd", ot.ROOT)) == w.papier:
                return SimpleNamespace(stdout="?? notiz.txt\n", returncode=0)
            return git(*args, **kw)

        monkeypatch.setattr(w, "git", papier_status)
    else:
        w = welt
        if fall == "cr-5-main":
            w.prs = []  # diese Vorfahrenfrage beteiligt origin/main
        git = w.git

        def kaputtes_repo(*args, **kw):
            if fall not in ("cr-5-main", "cr-5-repo"):
                return git(*args, **kw)
            if args[:2] == ("merge-base", "--is-ancestor"):
                return SimpleNamespace(stdout="", returncode=128 if fall == "cr-5-repo" or "origin/main" in args else 0)
            if args[:2] == ("cat-file", "-e"):
                return SimpleNamespace(stdout="", returncode=128)
            if args[:2] == ("rev-parse", "--git-dir"):
                # V7: #5826 E1, Hans 2026-12-29: Ersatzbeleg beteiligt auch origin/main.
                assert args in (("rev-parse", "--git-dir"), ("rev-parse", "--git-dir", "origin/main^{commit}"))
                raise ot.Abbruch("Repo unlesbar" if fall == "cr-5-repo" else "origin/main unaufloesbar")
            return git(*args, **kw)

        monkeypatch.setattr(w, "git", kaputtes_repo)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target) if fall in ("cr-1-papier-head", "cr-3", "cr-4", "code-ohne-pr-kommentarluecke") else None)
    assert lage.ausfall and not lage.frei, lage.grund
    if fall.startswith("fetch-"):
        assert any(c[:3] == ("git", "merge-base", "--is-ancestor")
                   and "origin/main" not in c for c in w.calls), w.calls
    if fall in ("cr-1-papier-head", "cr-3", "cr-4", "code-ohne-pr-kommentarluecke"):
        assert "Räumen ausgesetzt" in ot.beenden(w, befund, "ja")
    else:
        assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and w.target.exists() and w.branch and w.entry
    vermerke = _ausfall_vermerke(w) if w is welt else ot._praxis_ausfall_marken(w.praxis, "2118")
    assert len(vermerke) == 1
    assert not any(c[:3] in (("git", "branch", "-D"), ("orca", "worktree", "rm")) for c in w.calls)


@pytest.mark.parametrize("verbraucher", ["wirken", "main", "fern"])
@pytest.mark.parametrize("klon_zustand", ["sauber", "unsauber", "head-voraus", "zweig-voraus"])
@pytest.mark.parametrize("urteil", [ot.REST_URTEIL, ot.VERKNUEPFUNG_URTEIL])
def test_raeum_vorpruefung_rest_nutzt_grundkopie(tmp_path, monkeypatch, capsys, urteil, verbraucher, klon_zustand):
    # Fehler: Praxis bewertet den schon halb geraeumten Code-Ordner als Fund.
    # Echte Vorpruefung im Abschlussweg; die Rest-Herstellung ist nicht freigegeben.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    w.state = "CLOSED"
    w.praxis.append({"body": "<!-- ks-praxis-ausfall #2118 " + "c" * 32 + " -->",
                     "createdAt": "2026-12-28T12:00:00Z"})
    git = w.git
    status_orte, zaehl_bezuege = [], []

    def git_rest(*args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        if cwd == w.klon and args[:2] == ("rev-list", "--count"):
            zaehl_bezuege.append(args[2])
            voraus = (klon_zustand == "head-voraus" and args[2] == "origin/main..HEAD"
                      or klon_zustand == "zweig-voraus" and args[2] == f"origin/main..{w.zweig}")
            return SimpleNamespace(stdout="1" if voraus else "0", returncode=0)
        if args == ("status", "--porcelain", "--untracked-files=all"):
            status_orte.append(cwd)
            if cwd == w.target and urteil == ot.VERKNUEPFUNG_URTEIL:
                raise ot.Abbruch(".git fehlt")
            return SimpleNamespace(stdout=" D datei.py\n" if cwd == w.target else
                                   "?? fremde-notiz.txt\n" if cwd == w.klon and klon_zustand == "unsauber" else "", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", git_rest)
    ziel = ot.Ziel(w.target, w.zweig, repo=w.klon)
    b = ot.Befund(ziel, urteil, "CLOSED", "an", "test", [("unbekannt", 1, False)])
    if verbraucher == "wirken":
        text = ot.beenden(w, b, None)
        if klon_zustand != "zweig-voraus":
            assert ("Rest-Zustand erkannt" if urteil == ot.REST_URTEIL else "Verknüpfung fehlt") in text
    else:
        # V4: nur der bereits gepruefte Rest-Befund wird vorgegeben; die zu
        # pruefende Praxis-Ortswahl und ihre Git-Lesungen bleiben echt.
        monkeypatch.setattr(ot, "pruefen", lambda *a, **kw: b)
        if verbraucher == "main":
            assert ot.main(["ende", "--alle-pruefen"], naht=w) == 0
        else:
            ot.fern_beenden_vor_ort(w, "2118", None, True)
        text = capsys.readouterr().out
        if verbraucher == "main" and klon_zustand != "zweig-voraus":
            assert "--tickets 2118" in text
    if klon_zustand == "zweig-voraus":
        # Vorschau belegt ohne Fetch keinen Fund; der wirkende Weg bleibt hart.
        assert ("Räumen ausgesetzt" if verbraucher == "wirken" else "Ohne Fetch nicht belegbar") in text, text
    else:
        assert "Räumen ausgesetzt" not in text, text
    assert w.klon not in status_orte and w.target not in status_orte
    assert "origin/main..HEAD" not in zaehl_bezuege
    assert f"origin/main..{w.zweig}" in zaehl_bezuege
    # V7: der neue negative Zweigfall fuehrt im Wirklauf den bestehenden
    # Stand-Nachzug aus, aber keine Raeumwirkung; die Freigabefaelle bleiben leer.
    erwartet = [("marke", "2118"), ("board",)] if klon_zustand == "zweig-voraus" and verbraucher == "wirken" else []
    assert w.target.exists() and w.branch and w.entry and w.effects == erwartet


@pytest.mark.parametrize("mit_rest", [False, True])
@pytest.mark.parametrize("fehlende_marke", [False, True])
def test_ordnerlos_ausfall_schliesst_und_raeumt_nichts(welt, monkeypatch, mit_rest, fehlende_marke):
    # W13-D4: ordnerlos bleiben ein vorhandener Zweig und ein Orca-Rest stehen.
    _ordnerlos(welt, monkeypatch)
    if mit_rest:
        welt.target.rmdir()  # eigener leerer Wegwerf-Ordner: jetzt nur noch Orca-Rest
        welt.entry = True
        monkeypatch.setattr(welt, "repo_id", lambda: "repo-id", raising=False)
        orca = welt.orca

        def lokaler_rest(*args, **kw):
            daten = orca(*args, **kw)
            if args[:2] == ("worktree", "list"):
                for e in daten["worktrees"]:
                    e["hostId"] = "local"
            return daten

        monkeypatch.setattr(welt, "orca", lokaler_rest)
    _ausfall_naehte(welt, monkeypatch, "gh")
    if fehlende_marke:
        welt.kommentare, welt.prs = [], []
        lage = ot.praxis_lage(welt, "2118", ohne_ordner=True)
        # V7: #5826 E1, Hans 2026-12-29: Listen-Ausfall ist auch ordnerlos ein Ausfall.
        assert lage.ausfall and not lage.frei
        assert "keine Marke" in lage.grund and "Praxis-gh ausgefallen" in lage.grund
    text = ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert "Ticket zu, Räumen ausgesetzt:" in text
    assert welt.state == "CLOSED" and welt.branch and welt.entry == mit_rest
    assert len(_ausfall_vermerke(welt)) == 1
    body = _ausfall_vermerke(welt)[0]["body"]
    assert body.index("gh issue reopen 2118") < body.index("orca_ticket.py auf 2118") < body.index("im Ticket-Ordner:")
    assert not any(c[:3] == ("git", "branch", "-D") or c[:3] == ("orca", "worktree", "rm") for c in welt.calls)
    vorher = list(welt.effects)
    sperre = ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert "Räumen ausgesetzt:" in sperre
    assert sperre.index("gh issue reopen 2118") < sperre.index("orca_ticket.py auf 2118")
    # V7 #5826 cr-3: auch ordnerlos bei jedem ausgesetzten Nachzug Marke/Board richten.
    assert welt.effects[len(vorher):] == [("marke", "2118"), ("board",)] and welt.branch


@pytest.mark.parametrize("geschlossen", [False, True])
@pytest.mark.parametrize("fall", ["gh", "ohne_pr", "leer_code", "papier_zweig", "papier_head", "ordnerlos"])
def test_ausfall_vorschau_bleibt_lesend(welt, monkeypatch, capsys, geschlossen, fall):
    # cr-1/cr-3: ein alter origin/main ist ohne Fetch kein Fund und keine
    # Zusage, mit Ausfall-Vermerk schliessen zu koennen.
    if fall in {"leer_code", "papier_zweig", "papier_head"}:
        from test_wksbau6_b7_u3 import _FakeTor, _pr
        welt = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
        if fall == "leer_code":
            welt.code_prs = []
            welt.papier_prs = [_pr(welt.zweig)]
            welt.landung("Landestand: code=LEER papier=GELANDET")
        elif fall == "papier_head":
            welt.code_prs = []
    if fall == "gh":
        _ausfall_naehte(welt, monkeypatch, "gh")
    elif fall == "ohne_pr":
        welt.prs = []
    elif fall == "ordnerlos":
        _ordnerlos(welt, monkeypatch)
    git = welt.git
    anfragen = []

    def lokal_alt(*args, **kw):
        anfragen.append((args, kw))
        papier = Path(kw.get("cwd", ot.ROOT)) in {
            getattr(welt, "papier_haupt", None), getattr(welt, "papier", None)}
        if fall == "ordnerlos" and args[:2] == ("merge-base", "--is-ancestor"):
            return SimpleNamespace(stdout="", returncode=128)
        if fall == "ordnerlos" and args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=128)
        if args[:2] == ("merge-base", "--is-ancestor") and "origin/main" in args:
            if fall == "ohne_pr" or (fall == "papier_zweig" and papier):
                return SimpleNamespace(stdout="", returncode=1)
        if args[0] == "rev-list" and ((fall == "leer_code" and not papier)
                                          or (fall == "papier_head" and papier)):
            return SimpleNamespace(stdout="1\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", lokal_alt)
    if geschlossen:
        welt.state = "CLOSED"
        kommentare = welt.kommentare if fall in {"gh", "ohne_pr", "ordnerlos"} else welt.praxis
        kommentare.append({"body": "<!-- ks-praxis-ausfall #2118 " + "c" * 32 + " -->",
                           "createdAt": "2026-12-28T12:00:00Z"})
    if fall in {"leer_code", "papier_zweig", "papier_head"}:
        text = ot.praxis_vorschau(welt, "2118", welt.state, code=ot.code_seite(welt, welt.target))
    elif fall == "ordnerlos":
        text = ot.ohne_ordner_beenden(welt, "2118", None, True)
    else:
        assert run(welt, "--pruefen") == 0
        text = capsys.readouterr().out
    if fall == "gh":
        assert ("Räumen ausgesetzt:" if geschlossen else "Schließen ginge mit Vermerk, Räumen wäre ausgesetzt:") in text
    else:
        assert "Ohne Fetch nicht belegbar" in text, text
        assert "Schließen ginge mit Vermerk" not in text and "Räumen ausgesetzt" not in text
    assert welt.effects == [] and welt.target.exists()
    if fall != "ordnerlos":
        assert welt.entry and welt.branch
    assert not any(a[0][0] == "fetch" for a in anfragen)


def test_geschlossene_kommentare_unlesbar_raeumt_nicht(welt, monkeypatch):
    welt.state = "CLOSED"
    gh = welt.gh

    def unlesbar(*args):
        if args[:2] == ("issue", "view") and "comments" in args:
            return "kein JSON"
        return gh(*args)

    monkeypatch.setattr(welt, "gh", unlesbar)
    assert run(welt, "--hans-wort", "ja") == 0
    # V7 #5826 cr-3: unlesbare Kommentare sperren Raeumen, nicht den Abschluss-Nachzug.
    assert welt.effects == [("marke", "2118"), ("board",)]
    assert welt.target.exists() and welt.entry and welt.branch


@pytest.mark.parametrize("seite", ["papier", "code", "papier_ausfall_code_fund"])
def test_ausfall_verdeckt_ungelandete_papier_seite_nicht(tmp_path, monkeypatch, capsys, seite):
    # Fehler: gh-Ausfall ueberspringt die harten Landungsbelege beider Seiten.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    git, gh = w.git, w.gh
    ausfall = {"erreicht": False}
    sha = "e" * 40

    def gh_ausfall(*args):
        if args[:2] == ("pr", "list"):
            ausfall["erreicht"] = True
            raise ot.Abbruch("Praxis-gh ausgefallen")
        return gh(*args)

    monkeypatch.setattr(w, "gh", gh_ausfall)

    def git_seiten(*args, **kw):
        papier = Path(kw.get("cwd", ot.ROOT)) == w.papier_haupt
        if ausfall["erreicht"]:
            if seite == "papier_ausfall_code_fund" and papier and args[0] == "fetch":
                raise ot.Abbruch("Papier-fetch ausgefallen")
            fund = papier if seite == "papier" else not papier
            if fund and args[:2] == ("ls-remote", "--heads"):
                return SimpleNamespace(stdout=f"{sha} refs/heads/{w.zweig}\n", returncode=0)
            if fund and args[:2] == ("merge-base", "--is-ancestor") and sha in args:
                return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", git_seiten)
    assert run(w, "--hans-wort", "ja") == 1
    assert "ungelandet" in capsys.readouterr().err
    assert w.state == "OPEN" and w.target.exists() and w.papier.exists()
    assert w.effects == []


def test_ordnerlos_nach_ausfall_wieder_raeumbar(welt, monkeypatch):
    # Fehler: beim zweiten Lauf fehlt ohne_ordner, #4324 wird nie mehr erreicht.
    _ordnerlos(welt, monkeypatch)
    welt.kommentare, welt.prs, welt.branch = [], [], False
    gh = welt.gh
    aktiv = {"lesungen": 0}

    def einmal_unlesbar(*args):
        if args[:2] == ("issue", "view") and "comments" in args:
            aktiv["lesungen"] += 1
            # Erste Lesung: Weg-Erkennung; zweite: die eigentliche Praxis-Pruefung.
            if aktiv["lesungen"] == 2:
                raise ot.Abbruch("Kommentar-Lesen ausgefallen")
        return gh(*args)

    monkeypatch.setattr(welt, "gh", einmal_unlesbar)
    assert "Räumen ausgesetzt" in ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert welt.state == "CLOSED" and len(_ausfall_vermerke(welt)) == 1
    text = ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert "Räumen ausgesetzt" not in text
    assert "Nur Abschluss-Nachzug" in text
    assert len(_ausfall_vermerke(welt)) == 1


@pytest.mark.parametrize("ordnerlos", [False, True])
def test_ausfall_zieht_marke_und_board_nach(welt, monkeypatch, capsys, ordnerlos):
    # Fehler: Ausfall-Returns ueberspringen Marken-Abnahme und Board, auch im Nachzug.
    if ordnerlos:
        _ordnerlos(welt, monkeypatch)
    _ausfall_naehte(welt, monkeypatch, "gh")
    monkeypatch.setattr(welt, "board", lambda: welt.effects.append(("board",)) or "Board nicht erreichbar")

    def ende(lesend=False):
        if ordnerlos:
            return ot.ohne_ordner_beenden(welt, "2118", "ja", lesend)
        assert run(welt, *( ["--pruefen"] if lesend else ["--hans-wort", "ja"])) == 0
        return capsys.readouterr().out

    for _ in range(2):
        vorher = len(welt.effects)
        text = ende()
        assert "Räumen ausgesetzt" in text and "Board nicht erreichbar" in text
        assert ("marke", "2118") in welt.effects[vorher:]
        assert ("board",) in welt.effects[vorher:]
    vorher = list(welt.effects)
    ende(lesend=True)
    assert welt.effects == vorher
    assert welt.branch and len(_ausfall_vermerke(welt)) == 1


@pytest.mark.parametrize("ohne_pr,unbekannt,weg", [
    (False, COMMIT, "alt"), (False, MERGE, "alt"), (True, COMMIT, "alt"),
    (False, COMMIT, "ks-bau"), (False, MERGE, "ks-bau"),
])
@pytest.mark.parametrize("lesend", [False, True, "sammel"])
def test_unbekannter_marken_commit_ist_fund(welt, monkeypatch, capsys, ohne_pr, unbekannt, weg, lesend):
    # #5826 E1: fehlender Merge bleibt hart, fehlender Marken-Commit meldet nur.
    if weg == "ks-bau":
        from test_wksbau6_b7_u3 import _FakeTor
        welt = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
    if ohne_pr:
        welt.prs = []
    git = welt.git

    def unbekannter_commit(*args, **kw):
        if args == ("fetch", "origin", "main"):
            welt.calls.append(("git", *args))
        if args[:2] == ("cat-file", "-e"):
            welt.calls.append(("git", *args))
            return SimpleNamespace(stdout="", returncode=128 if args[2] == unbekannt + "^{commit}" else 0)
        if args[:2] == ("merge-base", "--is-ancestor") and unbekannt in args:
            welt.calls.append(("git", *args))
            return SimpleNamespace(stdout="", returncode=128)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", unbekannter_commit)
    if lesend:
        if lesend == "sammel":
            welt.state = "CLOSED"
            marke = {"body": "<!-- ks-praxis-ausfall #2118 " + "c" * 32 + " -->",
                     "createdAt": "2026-12-28T12:00:00Z"}
            if weg == "ks-bau":
                # V7: Sammel-Raeumen erlaubt keine Werkstuecke. Fuer diese Vorschau
                # eine leere Papier-Seite aufbauen, nicht deren Schutz abschwaechen.
                welt.papier.rmdir()
                welt.p_reg = welt.p_branch = False
                welt.praxis.append(marke)
            else:
                welt.kommentare.append(marke)
            assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
        else:
            assert run(welt, "--pruefen") == 0
        text = capsys.readouterr().out
        # V7/G3 R4: Diese Marken-/Merge-Vergleiche las schon ebc4a0cb.
        # Ohne lokale Objekte bleibt die Vorschau ungeprueft (Ausfall), nicht frei;
        # erst nach Fetch ist ein unbekannter Marken-Commit ein blosser Hinweis.
        assert "Ohne Fetch nicht belegbar" in text and "wirkende Lauf holt zuerst" in text
        assert "Praxis-Lauf nicht belegbar" in text and "praxis_lauf.py" in text
        assert "Räumen ausgesetzt" not in text
        if lesend == "sammel":
            assert "--tickets 2118" in text, text
        assert welt.effects == [] and welt.target.exists()
        assert ("git", "fetch", "origin", "main") not in welt.calls
    else:
        # V7: #5826 E1, Hans 2026-12-29: nur der Merge-Commit bleibt hart.
        assert run(welt, "--hans-wort", "ja") == (0 if unbekannt == COMMIT else 1)
        ausgabe = capsys.readouterr()
        if unbekannt == COMMIT:
            assert "unbekannt" in ausgabe.out and "Hinweis" in ausgabe.out
            assert welt.state == "CLOSED" and not welt.target.exists()
        else:
            assert "unbekannt" in ausgabe.err
            assert welt.state == "OPEN" and welt.effects == [] and welt.target.exists()
        assert ("git", "fetch", "origin", "main") in welt.calls


@pytest.mark.parametrize("stellung,explizit", [("aus", False), ("aus", True),
                                              ("semi", False), ("semi", True), ("semi", "einzel"),
                                              ("semi", "protokoll_unbekannt"),
                                              ("semi", "handgriff_unbekannt"),
                                              ("semi", "erledigt")])
@pytest.mark.parametrize("ordnerlos", [False, True])
def test_ausgesetztes_raeumen_wirkt_handgriffe(welt, monkeypatch, capsys, explizit, ordnerlos, stellung):
    # Fehler: frueher Return verschluckt explizite Entscheide vor Lesen 1.
    if ordnerlos:
        _ordnerlos(welt, monkeypatch)
    _ausfall_naehte(welt, monkeypatch, "gh")
    welt.st = "aus"
    assert run(welt, "--hans-wort", "ja") == 0
    welt.st = stellung
    welt.effects.clear()
    welt.calls.clear()

    def vorab(nr, entscheid=None):
        welt.calls.append(("handgriffe_vorab", entscheid))
        assert entscheid.get("abschluss_stellung") != "semi", "semi-Zeile wartet auf Abhaken"
        return ot.Naht.handgriffe_offen(welt, nr, entscheid)

    import halte_tafel

    zeilen = ([{"id": "123", "body": '## Halt-Protokoll 2026-12-28 (ticket-2118) — abschluss · semi\nFrage: Abschluss',
                "url": "test", "createdAt": "2026-12-28T12:00:00Z"},
               {"id": "griff", "body": '## Handgriff-Vorbereitung 2026-12-28 (ticket-2118)\nHandgriff: pruefen',
                "url": "griff", "createdAt": "2026-12-28T12:00:00Z"}]
              if stellung == "semi" or explizit == "einzel" else [])
    if explizit in {"protokoll_unbekannt", "handgriff_unbekannt", "erledigt"}:
        zeilen[:] = [z for z in zeilen if z["id"] != "griff"]
        if explizit == "erledigt":
            zeilen.append({"id": "quittung", "body": "## Halt-Abhaken 2026-12-28 (ticket-2118) — Zeile 123 · abgehakt\nGrund: erledigt",
                           "url": "quittung"})
    if explizit == "einzel":
        # Die nicht genannte zweite Protokoll-Zeile bleibt auch bei Einzelwahl offen.
        zeilen.append({**zeilen[0], "id": "124"})
        if ordnerlos:
            zeilen[:] = [z for z in zeilen if z["id"] != "griff"]

    def kommentare_lesen(nr, *args, **kw):
        # Schon VOR diesem Lauf wartende semi-Zeile: echte offene_zeilen-Lesung.
        return zeilen, None

    def gh_tafel(args, *a, **kw):
        assert args[:2] == ["issue", "comment"]
        if explizit == "einzel":
            assert any(f"Zeile {kid}" in kw["eingabe"] for kid in ("123", "griff"))
            assert "Zeile 124" not in kw["eingabe"]
        else:
            assert "Zeile griff" in kw["eingabe"] and "Zeile 123" not in kw["eingabe"]
        zeilen.append({"id": "abgehakt", "body": kw["eingabe"], "url": "nachzug"})
        return "", None

    monkeypatch.setattr(halte_tafel, "_kommentare_lesen", kommentare_lesen)
    monkeypatch.setattr(halte_tafel, "_gh", gh_tafel)
    monkeypatch.setattr(halte_tafel, "marke_nach_abhaken", lambda nr: 0)
    monkeypatch.setattr(halte_tafel, "_hat_marke", lambda nr: False)
    if explizit == "einzel":
        monkeypatch.setattr(halte_tafel, "_ticket_zustand", lambda nr: "OPEN")
        monkeypatch.setattr(halte_tafel, "ziel_zeile_anlegen", lambda nr, zeile, ziel: "ziel-link")
    monkeypatch.setattr(welt, "tafel", halte_tafel, raising=False)
    monkeypatch.setattr(welt, "gebunden", nullcontext, raising=False)

    def wirken(nr, plan):
        welt.effects.append(("handgriffe", nr, plan))
        return ot.Naht.handgriffe_wirken(welt, nr, plan)

    monkeypatch.setattr(welt, "handgriffe_offen", vorab)
    monkeypatch.setattr(welt, "handgriffe_wirken", wirken)
    wirken_echt = ot.handgriffe_wirken

    def ohne_semi_zwang(naht, nr, plan, erzwingen=False):
        assert erzwingen == (stellung == "aus")
        return wirken_echt(naht, nr, plan, erzwingen=erzwingen)

    monkeypatch.setattr(ot, "handgriffe_wirken", ohne_semi_zwang)
    sitzungen = welt.sitzungen_im

    def lesen(*args, **kw):
        welt.calls.append(("sitzungen_im",))
        return sitzungen(*args, **kw)

    monkeypatch.setattr(welt, "sitzungen_im", lesen)
    orca = welt.orca

    def orca_lesen(*args, **kw):
        if args[:2] == ("agent", "list"):
            welt.calls.append(("sitzungen_im",))
        return orca(*args, **kw)

    monkeypatch.setattr(welt, "orca", orca_lesen)
    args = (["--handgriffe", "mit", "--handgriffe-grund", "erledigt"] if stellung == "semi"
            else ["--protokolle", "weiter:9000"]) if explizit else []
    if explizit == "einzel":
        args = ["--protokoll", "123=weiter:9000"]
        if not ordnerlos:
            args += ["--handgriffe", "mit", "--handgriffe-grund", "erledigt"]
    if explizit in {"protokoll_unbekannt", "handgriff_unbekannt", "erledigt"}:
        nummer = "123" if explizit == "erledigt" else "125"
        schalter = "--handgriff" if explizit == "handgriff_unbekannt" else "--protokoll"
        args = [schalter, f"{nummer}=weiter:9000"]
        rc = run(welt, "--hans-wort", "ja", *args)
        text = capsys.readouterr()
        if explizit == "erledigt":
            offen, grund = halte_tafel.offene_zeilen("2118", ("protokoll",))
            assert grund is None and offen == []
            assert rc == 0 and "Räumen ausgesetzt" in text.out
        else:
            assert rc == 1 and nummer in text.err
            assert welt.effects == []
        assert welt.target.exists() and welt.branch and len(_ausfall_vermerke(welt)) == 1
        return
    assert run(welt, "--hans-wort", "ja", *args) == 0
    assert "Räumen ausgesetzt" in capsys.readouterr().out
    assert any(c[0] == "handgriffe" for c in welt.effects) == bool(explizit)
    assert any(c[0] == "protokoll" for c in welt.effects) == (explizit and stellung != "semi")
    if explizit:
        lesen = next(i for i, c in enumerate(welt.calls) if c[0] == "sitzungen_im")
        vor = next(i for i, c in enumerate(welt.calls) if c[0] == "handgriffe_vorab")
        assert lesen < vor
        plan = next(c[2] for c in welt.effects if c[0] == "handgriffe")
        if explizit == "einzel":
            assert plan["zeilen"]["123"] == "weiter:9000" and "124" not in plan["zeilen"]
        elif stellung == "semi":
            # entscheid_lesen() nennt die pauschale Handgriff-Wahl `alle`.
            assert plan["alle"] == "mit" and plan["grund"] == "erledigt"
        else:
            assert plan["protokolle"] == "weiter:9000"
    assert welt.target.exists() and welt.entry == (not ordnerlos) and welt.branch
    assert len(_ausfall_vermerke(welt)) == 1
    assert ("marke", "2118") in welt.effects and ("board",) in welt.effects
    if stellung == "semi" or explizit == "einzel":
        offen, grund = halte_tafel.offene_zeilen("2118", ("protokoll",))
        assert grund is None and len(offen) == 1 and offen[0]["stellung"] == "semi"


@pytest.mark.parametrize("fall", ["papier_landung", "code", "papier_merge", "papier_merge_import", "leer"])
def test_ausfall_verdeckt_fehlende_marke_einer_seite_nicht(tmp_path, monkeypatch, capsys, fall):
    # Fehler: nur eine gruene Seite verdeckt bei Ausfall die fehlende Marke der anderen.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    if fall in ("code", "leer"):
        w.praxis = [kommentar(art="papier")]
    if fall == "papier_landung":
        w.praxis.append(dict(landung(), body=landung()["body"] + "\nSeite papier"))
    if fall == "leer":
        w.code_prs = []
        w.landung("Landestand: code=LEER papier=GELANDET")
    if fall in ("papier_merge", "papier_merge_import", "leer"):
        w.papier_prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
                         "mergedAt": "2026-12-04T10:00:00Z"}]
    if fall == "papier_merge_import":
        _ausfall_naehte(w, monkeypatch, "import")
    gh, git = w.gh, w.git

    def gh_fehler(*args):
        if fall == "papier_landung" and args[:2] == ("pr", "list"):
            raise ot.Abbruch("Praxis-gh ausgefallen")
        return gh(*args)

    def git_fehler(*args, **kw):
        if (fall in ("code", "leer") and args == ("fetch", "origin", "main")
                and Path(kw.get("cwd", ot.ROOT)) == w.papier_haupt):
            raise ot.Abbruch("Papier-fetch ausgefallen")
        return git(*args, **kw)

    monkeypatch.setattr(w, "gh", gh_fehler)
    monkeypatch.setattr(w, "git", git_fehler)
    if fall == "leer":
        assert run(w, "--hans-wort", "ja") == 0
        assert w.state == "CLOSED" and "Räumen ausgesetzt" in capsys.readouterr().out
        assert w.target.exists() and w.papier.exists()
        assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
    else:
        # V7: #5826 E1, Hans 2026-12-29: fehlende Seiten-Marke meldet statt zu halten.
        assert run(w, "--hans-wort", "ja") == 0
        art = "code" if fall == "code" else "papier"
        assert f"keine Marke art={art}" in capsys.readouterr().out
        assert w.state == "CLOSED"
        if fall != "papier_merge":
            assert w.target.exists() and w.papier.exists()
            assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)


@pytest.mark.parametrize("defekt_zuerst", [False, True])
def test_unlesbare_merge_zeit_verdeckt_alte_papier_marke_nicht(tmp_path, monkeypatch, capsys, defekt_zuerst):
    # Fehler: defekte Merge-Zeit verdeckt den belegten neueren Papier-Merge.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    w.praxis.append(kommentar(art="papier"))
    prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE}, "mergedAt": zeit}
           for zeit in ("kaputt", "2026-12-05T00:00:00Z")]
    w.papier_prs = prs if defekt_zuerst else list(reversed(prs))
    # V7: #5826 E1, Hans 2026-12-29: alte Marke meldet, defekte Merge-Zeit bleibt Ausfall.
    assert run(w, "--hans-wort", "ja") == 0
    assert "aelter als der Merge" in capsys.readouterr().out
    assert w.state == "CLOSED" and w.target.exists() and w.papier.exists()
    assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)


def test_ausfall_nachzug_alt_klon_unlesbar(tmp_path, monkeypatch):
    # cr-4: die erkannte Alt-Ausnahme muss bis in die Raeum-Vorpruefung reichen.
    # Naechster Test: U6 test_verworfen_ohne_ordner_bricht_bei_ks_bau_ab;
    # dieser faengt nicht den zweiten Weg-Nachschlag am CLOSED-Ticket mit Ausfall-Vermerk.
    from test_wksbau6_b7_u6 import _Ordnerlos
    w = _Ordnerlos(tmp_path, monkeypatch, weg="alt", herkunft="kalter-stern")
    w.state = "CLOSED"
    w.kommentare.append("<!-- ks-praxis-ausfall #2118 " + "c" * 32 + " -->")
    git, gh = w.git, w.gh
    rest = {"zweig": True}

    def git_alt(*args, **kw):
        # V7 W17-1: die Abnahme-Historie (fetch/log) bleibt hier lesbar und leer; unlesbar ist der Weg-Nachschlag.
        # Die unlesbare Historie selbst prueft test_abnahme_sicht.py::test_ausfall_ist_laut.
        if args[0] in ("fetch", "log") and Path(kw.get("cwd", ot.ROOT)) == w.klon:
            return SimpleNamespace(stdout="", returncode=0)
        if Path(kw.get("cwd", ot.ROOT)) == w.klon:
            raise ot.Abbruch("Klon nicht lesbar")
        if args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout=w.zweig if rest["zweig"] else "", returncode=0)
        if args[:2] == ("branch", "-D"):
            rest["zweig"] = False
            w.effects.append(("alt-zweig-weg",))
            return SimpleNamespace(stdout="", returncode=0)
        return git(*args, **kw)

    def gh_alt(*args):
        if args[:2] == ("pr", "list"):
            return "[]"  # #4324, alter Weg: kein Ordner und kein gemergter PR
        return gh(*args)

    monkeypatch.setattr(w, "git", git_alt)
    monkeypatch.setattr(w, "gh", gh_alt)
    text = ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert "Räumen ausgesetzt" not in text and "Ticket-Weg nicht belegbar" not in text
    assert not rest["zweig"] and ("alt-zweig-weg",) in w.effects
    assert ("marke", "2118") in w.effects and ("board",) in w.effects


def test_vorschau_ohne_ticket_meldet_kein_schliessen(welt, monkeypatch, capsys):
    # Fehler: nicht zugeordneter Ordner wird als schliessbares Ticket ausgegeben.
    welt.ziele = [(welt.target, "feature/ohne-ticket")]
    gh = welt.gh
    lesungen = []

    def kein_ticket(*args):
        if args[:2] == ("issue", "view"):
            lesungen.append(args)
            if args[2] is None:
                raise ot.Abbruch("kein Ticket")
        return gh(*args)

    monkeypatch.setattr(welt, "gh", kein_ticket)
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    text = capsys.readouterr().out
    assert "Schließen ginge" not in text and "nicht zugeordnet" in text
    assert lesungen == []
    assert welt.effects == [] and welt.target.exists()


def test_landung_vor_marke_und_andere_ticketnummer(welt):
    welt.kommentare = [landung(), kommentar(), landung("21180", "2026-12-04T13:00:00Z")]
    assert ot.praxis_freigabe(welt, "2118")[0]


@pytest.mark.parametrize("ohne_pr", [True, False])
def test_landung_nach_marke_verweigert_ohne_close(welt, capsys, ohne_pr):
    welt.kommentare = [kommentar(), landung(zeit="2026-12-04T13:00:00Z")]
    if ohne_pr:
        welt.prs = []
    # V7: #5826 E1, Hans 2026-12-29: Alter der Marke ist nur Hinweis.
    assert run(welt, "--hans-wort", "ja") == 0
    assert "aelter als letzte Landung" in capsys.readouterr().out
    assert welt.state == "CLOSED"
    assert any(c[:3] == ("gh", "issue", "close") for c in welt.calls)
    # Unabhaengige Quellen laufen trotz Hinweis.
    assert any(c[:3] == ("gh", "pr", "list") for c in welt.calls)


@pytest.mark.parametrize("zeit", [None, "kaputt"])
def test_landung_zeit_unbelegbar(welt, zeit):
    eintrag = landung()
    if zeit is None:
        del eintrag["createdAt"]
    else:
        eintrag["createdAt"] = zeit
    welt.kommentare.append(eintrag)
    frei, grund = ot.praxis_freigabe(welt, "2118")
    assert not frei and "nicht belegbar" in grund


@pytest.mark.parametrize("marke_zuerst", [True, False])
def test_gleiche_zeit_index_entscheidet(welt, marke_zuerst):
    l = landung(zeit="2026-12-04T12:00:00Z")
    welt.kommentare = [kommentar(), l] if marke_zuerst else [l, kommentar()]
    # V7: #5826 E1, Hans 2026-12-29: Index entscheidet nur noch ueber den Hinweis.
    lage = ot.praxis_lage(welt, "2118")
    assert lage.frei and bool(lage.hinweise) is marke_zuerst


def test_gruen_merge_vorfahre_gibt_frei(welt):
    assert ot.praxis_freigabe(welt, "2118")[0]
    assert ("git", "fetch", "origin", "main") in welt.calls
    assert ("git", "merge-base", "--is-ancestor", MERGE, COMMIT) in welt.calls
    assert run(welt, "--hans-wort", "ja") == 0
    assert welt.state == "CLOSED" and not welt.target.exists()


@pytest.mark.parametrize("fall,grund", [
    ("fehlt", "keine Marke"), ("rot", "Marke rot"),
    ("anderer_stand", "Marke aelter als Merge"), ("neu_rot", "Marke rot"),
])
def test_verweigert_vor_jeder_wirkung(welt, capsys, fall, grund):
    if fall == "fehlt":
        welt.kommentare = []
    elif fall == "rot":
        welt.kommentare = [kommentar("ROT", art="papier")]
    elif fall == "neu_rot":
        # Absichtlich nicht in Antwort-Reihenfolge: createdAt entscheidet.
        welt.kommentare = [kommentar("ROT", "2026-12-04T13:00:00Z"), kommentar()]
    else:
        # Nur die Praxis-Vorfahrenpruefung rot, nicht die Landepruefung.
        original = welt.git

        def git(*args, **kwargs):
            if args == ("merge-base", "--is-ancestor", MERGE, COMMIT):
                return SimpleNamespace(returncode=1, stdout="")
            return original(*args, **kwargs)

        welt.git = git
    welt.st = "aus"
    # V7: #5826 E1, Hans 2026-12-29: Hinweis ersetzt ausschliesslich das Marken-Tor.
    # Der Git-Fake verweigert nur den Markenbeleg, nicht den direkten main-Beleg.
    assert run(welt, "--hans-wort", "ja") == 0
    text = capsys.readouterr()
    assert grund in text.out + text.err
    assert "im Ticket-Ordner: python scripts/praxis_lauf.py 2118" in text.out + text.err
    if fall == "rot":
        assert "--art papier" in text.out
    assert welt.state == "CLOSED" and not welt.target.exists()


def test_closed_raeumt_ohne_marke(welt):
    welt.state = "CLOSED"
    welt.kommentare = []
    assert run(welt, "--hans-wort", "ja") == 0
    assert not welt.target.exists()
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.calls)
    assert not any(c[:3] == ("gh", "pr", "list") for c in welt.calls)


@pytest.mark.parametrize("fehler", ["gh", "json", "fetch", "unbekannter_commit"])
def test_lesefehler_sind_keine_freigabe(welt, monkeypatch, fehler):
    gh, git = welt.gh, welt.git

    def gh_fehler(*args):
        if args[:2] == ("issue", "view"):
            if fehler == "gh":
                raise ot.Abbruch("GitHub nicht lesbar")
            if fehler == "json":
                return "kein JSON"
        return gh(*args)

    def git_fehler(*args, **kwargs):
        if fehler == "fetch" and args[0] == "fetch":
            raise ot.Abbruch("fetch nicht lesbar")
        if fehler == "unbekannter_commit" and args[0] == "merge-base":
            return SimpleNamespace(returncode=128, stdout="")
        return git(*args, **kwargs)

    monkeypatch.setattr(welt, "gh", gh_fehler)
    monkeypatch.setattr(welt, "git", git_fehler)
    frei, grund = ot.praxis_freigabe(welt, "2118")
    assert not frei and "nicht belegbar" in grund
    assert welt.effects == []


def test_juengster_passender_merge_und_ungueltige_marke(welt):
    welt.kommentare.append({"body": "PRAXIS-LAUF GRUEN kaputt"})
    welt.prs.extend([
        {"headRefName": "ticket/21180-fremd", "mergedAt": "2026-12-05T00:00:00Z"},
        {"headRefName": "ticket/2118-alt", "mergedAt": "2026-12-03T00:00:00Z",
         "mergeCommit": {"oid": "c" * 40}},
    ])
    assert ot.praxis_freigabe(welt, "2118")[0]
    assert ("git", "merge-base", "--is-ancestor", MERGE, COMMIT) in welt.calls


@pytest.mark.parametrize("zweig,enthalten,main_rc,frei", [
    (False, None, 0, True), (True, 0, 0, True), (True, 1, 0, True),
    (True, 1, 1, False),
])
def test_ohne_pr_nur_mit_belegtem_zweig(welt, capsys, zweig, enthalten, main_rc, frei):
    # V7 E1-Nachtrag Punkt 2: Zweig ausserhalb der Marke, aber auf main,
    # wird Hinweis; der zusaetzliche Fall ohne main-Beleg bleibt hart.
    # Audit-Einwand: leere PR-Liste darf nicht blind freigeben.
    welt.prs = []
    welt.branch = zweig
    original = welt.git

    def git(*args, **kwargs):
        if args[:2] == ("merge-base", "--is-ancestor") and args[2:] == (welt.zweig, "origin/main"):
            # Die Ordner-Vorpruefung ist hier sauber; erst die Praxis-Quelle
            # sieht den zusaetzlichen Fund, damit dieser Test das Tor erreicht.
            im_tor = any(c[:3] == ("gh", "pr", "list") for c in welt.calls)
            return SimpleNamespace(returncode=main_rc if im_tor else 0, stdout="")
        if enthalten is not None and args[:2] == ("merge-base", "--is-ancestor") \
                and args[3] == COMMIT:
            welt.calls.append(("git", *args))
            return SimpleNamespace(returncode=enthalten, stdout="")
        return original(*args, **kwargs)

    welt.git = git
    muster = ("git", "branch", "--list", "ticket/2118-*", "--format=%(refname:short)")
    welt.st = "aus"
    rc = run(welt, "--hans-wort", "ja")
    assert muster in welt.calls
    # Fake-Welt antwortet auf die Marken-Stand-Pruefung mit Exit 0 (Marke auf origin/main);
    # sie laeuft nach dem fetch und vor der Zweig-Suche.
    auf_main = ("git", "merge-base", "--is-ancestor", COMMIT, "origin/main")
    assert welt.calls.index(("git", "fetch", "origin", "main")) \
        < welt.calls.index(auf_main) < welt.calls.index(muster)
    vorfahre = ("git", "merge-base", "--is-ancestor", welt.zweig, COMMIT)
    assert (vorfahre in welt.calls) == zweig
    if frei:
        assert rc == 0 and welt.state == "CLOSED"
    else:
        assert rc == 1 and welt.state == "OPEN" and welt.effects == []
        err = capsys.readouterr().err
        assert f"Zweig {welt.zweig} nicht im Marken-Stand" in err
        assert "im Ticket-Ordner: python scripts/praxis_lauf.py 2118" in err
        assert not any(c[:3] == ("gh", "issue", "close") for c in welt.calls)


@pytest.mark.parametrize("rc_main,grund", [
    (1, "Marken-Stand aaaaaaaaaaaa nicht auf origin/main"),
    (128, "Praxis-Lauf nicht belegbar"),
])
def test_ohne_pr_ohne_zweig_marke_nicht_auf_main_verweigert(welt, capsys, rc_main, grund):
    # #5826 E1: ohne PR/Zweig ist nur die Marke unbekannt/fremd, nicht die Landung.
    welt.prs = []
    welt.branch = False
    original = welt.git

    def git(*args, **kwargs):
        if args == ("merge-base", "--is-ancestor", COMMIT, "origin/main"):
            welt.calls.append(("git", *args))
            return SimpleNamespace(returncode=rc_main, stdout="")
        return original(*args, **kwargs)

    welt.git = git
    welt.st = "aus"
    # V7: #5826 E1, Hans 2026-12-29: Marken-Stand auf main ist nur Hinweis.
    rc = run(welt, "--hans-wort", "ja")
    ausgabe = capsys.readouterr()
    assert rc == 0 and welt.state == "CLOSED"
    # V7: #5826 E1, Hans 2026-12-29: nur belegbar unbekannte Marken sind
    # Hinweise. Exit 128 bei vorhandenen Objekten ist ein echter Git-Ausfall.
    if rc_main == 1:
        assert not welt.target.exists()
        assert "Hinweis" in ausgabe.out and "praxis_lauf.py" in ausgabe.out
        assert grund in ausgabe.out
        assert "Räumen ausgesetzt" not in ausgabe.out and not _ausfall_vermerke(welt)
    else:
        assert welt.target.exists() and welt.branch is False and welt.entry
        assert "Exit 128" in ausgabe.out and "Räumen ausgesetzt" in ausgabe.out
        assert len(_ausfall_vermerke(welt)) == 1
    assert ("git", "merge-base", "--is-ancestor", COMMIT, "origin/main") in welt.calls


def test_aeltere_gruene_marke_vor_neuem_merge_verweigert(welt, capsys):
    # #5826 E1: der neue Merge fehlt im alten Marken-Stand; der direkte main-Beleg
    # entscheidet ueber die Landung, das Marken-Alter bleibt sichtbar.
    welt.kommentare = [kommentar(zeit="2026-12-01T12:00:00Z")]
    welt.prs = [{"headRefName": welt.zweig, "mergeCommit": {"oid": MERGE},
                 "mergedAt": "2026-12-04T10:00:00Z"}]
    original = welt.git

    def git(*args, **kwargs):
        if args == ("merge-base", "--is-ancestor", MERGE, COMMIT):
            welt.calls.append(("git", *args))
            return SimpleNamespace(returncode=1, stdout="")
        return original(*args, **kwargs)

    welt.git = git
    welt.st = "aus"
    # V7: #5826 E1, Hans 2026-12-29: alter Marken-Stand meldet, main belegt die Landung.
    assert run(welt, "--hans-wort", "ja") == 0
    assert "Marke aelter als Merge" in capsys.readouterr().out
    assert ("git", "merge-base", "--is-ancestor", MERGE, COMMIT) in welt.calls
    assert welt.state == "CLOSED" and not welt.target.exists()
    assert any(c[:3] == ("gh", "issue", "close") for c in welt.calls)


def test_lesend_meldet_tor_ohne_fetch(welt, capsys):
    welt.kommentare = []
    assert run(welt, "--pruefen") == 0
    assert "keine Marke" in capsys.readouterr().out
    assert welt.effects == []
    assert not any(c[:2] == ("git", "fetch") for c in welt.calls)


@pytest.mark.parametrize("lesend", [False, True])
def test_ohne_registrierten_ordner_tor_vor_protokoll(welt, monkeypatch, lesend):
    welt.entry = False
    welt.ziele = []
    welt.st = "aus"
    welt.kommentare = []
    original = welt.orca

    def orca(*args, **kwargs):
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        return original(*args, **kwargs)

    monkeypatch.setattr(welt, "orca", orca)
    # V7: E5 sperrt am Ziel ohne Ordner auch die Vorschau, bis der Aufrufer
    # vollstaendige Fernsicht belegt hat. Das Praxis-Tor bleibt dahinter erhalten.
    with pytest.raises(ot.Abbruch, match="kein Ordner zu #2118; nichts geaendert"):
        ot.fern_beenden_vor_ort(welt, "2118", "ja", lesend)
    assert welt.effects == []
    if lesend:
        assert "keine Marke" in ot.fern_beenden_vor_ort(
            welt, "2118", "ja", True, ordnerlos_erlaubt=True)
    else:
        # V7: #5826 E1, Hans 2026-12-29: fehlende Marke schliesst mit Hinweis.
        ot.fern_beenden_vor_ort(welt, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert welt.state == "CLOSED"
        schliessen = next(c for c in welt.effects if c[:3] == ("gh", "issue", "close"))
        assert "keine Marke" in schliessen[-1]
    if lesend:
        assert welt.effects == []


@pytest.mark.parametrize("status,fremd,probe,dateien,erwartet", [
    ("LANDED", False, False, "eins.md\0zwei.md\0", "papier"),
    ("LANDED", False, False, "eins.md\0code.py\0", "code"),
    ("LANDED", False, False, "", "code"),
    ("NACHZUG_OFFEN", False, False, "eins.md\0", None),
    ("BLOCKED", False, False, "code.py\0", None),
    ("LANDED", True, False, "eins.md\0", "papier"),
    ("LANDED", False, True, "eins.md\0", None),
])
@pytest.mark.parametrize("praxis_exit", [0, 1, 2])
def test_landen_dispatch_nur_landed(tmp_path, monkeypatch, capsys,
                                  status, fremd, probe, dateien, erwartet, praxis_exit):
    ts = _modul()
    # B'4: Bestandsvertrag Alt-/Fremd-Weg; kein Zugriff auf den echten ks-bau-Klon.
    monkeypatch.setattr(ts, "_ist_ks_bau_ordner", lambda o: False)

    aufrufe = []
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: tmp_path)
    monkeypatch.setattr(ts, "_landeordner_pruefen", lambda *a: "ticket/42-test")

    def lage(wm, ordner, nr, stand):
        stand["projekt"] = "fremd" if fremd else None
        return False, 0

    monkeypatch.setattr(ts, "_ticket_lage", lage)

    def reihe(args, ordner, zweig, nr, steuer, stand, **kw):
        stand.update(konflikt=False, zaehler=0, uebergabe="Text",
                     abschluss_baustein="ohne Bau-Huelle")
        yield ts.FORM_ENDE

    monkeypatch.setattr(ts, "_pruefreihe", reihe)
    for name in ("_papiere_landen", "_abschluss_baustein", "_issue_kommentar",
                 "_folge_uebersehen_schreiben", "_merge_nachlese", "_halt_labels",
                 "_board_abgleich", "_ersatz_kommentare"):
        monkeypatch.setattr(ts, name, lambda *a, **k: None)
    monkeypatch.setattr(ts, "_ersatz_landen", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_zustand_landen", lambda *a: [])
    monkeypatch.setattr(ts, "_landestand_mangel", lambda *a: (None, False))
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: None)
    monkeypatch.setattr(ts, "_pr_text", lambda *a: "Refs #42")
    monkeypatch.setattr(ts, "_offene_prs_nachziehen", lambda *a: 0)
    monkeypatch.setattr(ts, "_hauptordner", lambda *a: tmp_path)
    monkeypatch.setattr(ts, "_fremd_orte", lambda *a: (tmp_path, tmp_path))
    monkeypatch.setattr(ts, "_projekt_repo_erreichbar", lambda *a: None)
    monkeypatch.setattr(ts, "_bau_repo", lambda: "test/bau")
    monkeypatch.setattr(ts, "_repo_von", lambda *a: "test/fremd")
    monkeypatch.setattr(ts, "_nach_landen", lambda *a: 0)

    def git(*args, **kw):
        aufrufe.append(("git", args, kw))
        return SimpleNamespace(stdout=dateien if args[0] == "diff" else COMMIT)

    monkeypatch.setattr(ts, "git", git)

    def landen(*a, **kw):
        aufrufe.append(("merge",))
        return SimpleNamespace(status=status, message="Stand", pr="17")

    monkeypatch.setattr(ts, "_pr_landen_mit_vortest", landen)
    import welle_merge
    monkeypatch.setattr(welle_merge, "pruefweg_dateien", lambda *a: [])   # liest echtes Git; tmp_path ist kein Repo

    def prozess(argv, **kw):
        aufrufe.append(("praxis", argv, kw))
        return SimpleNamespace(returncode=praxis_exit)

    monkeypatch.setattr(ts.subprocess, "run", prozess)
    args = SimpleNamespace(nr="42", beispiele_hans_go=None, nur_pruefen=probe,
                           tests=None, papier=False)
    rc = ts.cmd_landen(args)
    assert rc == (0 if probe or status == "LANDED" else 4 if status == "NACHZUG_OFFEN" else 2)
    kinder = [a for a in aufrufe if a[0] == "praxis"]
    assert len(kinder) == int(erwartet is not None)
    if erwartet is not None:
        _, argv, kw = kinder[0]
        assert argv[-3:] == ["42", "--art", erwartet]
        assert Path(argv[-4]) == tmp_path / "scripts/praxis_lauf.py"
        assert kw == {"cwd": str(tmp_path), "stdin": subprocess.DEVNULL,
                      **ts.verborgen_kwargs()}
        assert aufrufe.index(("merge",)) < aufrufe.index(kinder[0])
        ausgabe = capsys.readouterr().out
        assert f"art={erwartet}" in ausgabe
        assert {0: "Praxis-Lauf GRUEN", 1: "Praxis-Lauf ROT", 2: "Praxis-Lauf ABBRUCH"}[praxis_exit] in ausgabe


@pytest.mark.parametrize("rc", [1, 2, "oserror"])
def test_praxis_nach_landung_fehler_meldung(tmp_path, monkeypatch, capsys, rc):
    ts = _modul()

    def prozess(*args, **kwargs):
        if rc == "oserror":
            raise OSError("Start fehlgeschlagen")
        return SimpleNamespace(returncode=rc)

    monkeypatch.setattr(ts.subprocess, "run", prozess)
    ts._praxis_nach_landung(tmp_path, 42, "papier")
    ausgabe = capsys.readouterr().out
    if rc == 1:
        assert "Praxis-Lauf ROT (Exit 1)" in ausgabe
        # V7: E1 hebt nur den Marken-Halt auf; landen schliesst weiterhin nicht.
        assert "Ticket bleibt offen" in ausgabe
        assert "`ende` meldet die rote Marke nur noch und haelt deshalb nicht an" in ausgabe
        assert "Lauf nachholen" in ausgabe
        assert "Befund-Akte durch praxis_lauf.py" not in ausgabe
        assert "ob Marke und Befund-Akte geschrieben wurden" in ausgabe
        assert "python scripts/praxis_lauf.py 42 --art papier" in ausgabe
        assert "Praxis-Lauf ABBRUCH" not in ausgabe
    else:
        assert "Praxis-Lauf ABBRUCH (Exit 2)" in ausgabe
        assert "keine Marke, keine Akte geschrieben" in ausgabe
        assert "python scripts/praxis_lauf.py 42 --art papier" in ausgabe
        assert "Praxis-Lauf ROT" not in ausgabe


@pytest.mark.parametrize("name,branch,rc", [
    ("3393-2", "ticket/3393-test", 0),
    ("33930-2", "ticket/3393-test", 2),
    ("3393-2", "ticket/9999-test", 2),
])
def test_praxis_ticket_ordner_wiederholungs_suffix(tmp_path, monkeypatch, name, branch, rc):
    # E10 muss auch aus dem tatsaechlichen Orca-Wiederholungsordner laufen.
    _klon, _basis = cli_welt(tmp_path, monkeypatch)
    ticket = tmp_path / name
    ticket.mkdir()
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return branch
        return COMMIT

    monkeypatch.setattr(pl, "_git", git)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [pl.Schritt("Papier", [], abwahl="Test")])
    assert pl.main(["3393", "--art", "papier", "--kein-kommentar", "--kein-befund"]) == rc


@pytest.mark.schwer(
    warum_nicht_leichter="Nur ein frischer Interpreter mit scripts/ als Suchpfad zeigt den echten "
                         "Aufrufweg `python scripts/orca_ticket.py` samt Geschwister-Import.",
    zustaendig="#3236",
)
def test_praxis_freigabe_ohne_marke_aus_frischem_prozess():
    """Echter Aufrufweg: nur `scripts/` im Suchpfad (wie `python scripts/orca_ticket.py`); ohne
    Marke kommt die Tor-Meldung, kein Traceback durch den Geschwister-Import (E11 Runde 2)."""
    code = ("import json, sys; sys.path[0] = sys.argv[1]; import orca_ticket as o; "
            "naht = type('Naht', (), {'gh': lambda self, *a: json.dumps({'comments': []})})(); "
            "print(json.dumps(o.praxis_freigabe(naht, sys.argv[2])))")
    # H6 / #5826 E1 R11: gemessen 1,00 s Kindprozess-Aufruf (pytest --durations=1).
    # 30 s = 30-fache Reserve fuer Last; ein haengender Prozess wird rot, kein Produkt-Limit.
    p = subprocess.run([sys.executable, "-B", "-c", code, str(ot.ROOT / "scripts"), "2118"],
                       capture_output=True, text=True, encoding="utf-8", check=False, timeout=30,
                       stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    frei, grund = json.loads(p.stdout)
    assert not frei
    # V7: #5826 E1, Hans 2026-12-29: mangelhafte PR-Liste bleibt Ausfall,
    # die fehlende Marke steht daneben als Hinweis, ohne unvollstaendige Naht freizugeben.
    assert "Hinweis: Praxis-Lauf: keine Marke; im Ticket-Ordner: python scripts/praxis_lauf.py 2118" in grund
    assert "--art papier" in grund


def _ordnerlos(welt, monkeypatch):
    """Ordnerloses Ticket wie #3072: kein Ordner, kein Eintrag, `ende` ueber den echten Weg."""
    welt.entry = False
    welt.ziele = []
    welt.st = "aus"
    original = welt.orca

    def orca(*args, **kwargs):
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        return original(*args, **kwargs)

    monkeypatch.setattr(welt, "orca", orca)


# Nachbesserung: betroffen sind scripts/orca_ticket.py, diese Datei und
# docs/tech/SCRIPTS.md; Abhaengigkeiten: Praxis-Tor und gh/git/Orca-Naehte;
# neue Abhaengigkeiten: leer. Gefangener Fehler vor Verify RED: warning: auf
# stderr bei Exit 0 sperrt ordnerloses Schliessen trotz gruener Praxis-Marke.
@pytest.mark.parametrize("befehl", ["merge-base", "ls-remote"])
def test_ordnerlos_harmlose_git_warnung_haelt_nicht(tmp_path, monkeypatch, befehl):
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path / "ks-bau", monkeypatch)
    _ordnerlos(w, monkeypatch)
    w.target.rename(tmp_path / "unbeteiligter-code")
    w.papier.rename(tmp_path / "unbeteiligtes-papier")
    w.p_reg = w.klon_wt = w.p_branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    git, gh = w.git, w.gh
    warnungen = []

    def gh_marke(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": "projekt:ks-bau"}]})
        return gh(*args)

    def git_warnung(*args, **kw):
        antwort = git(*args, **kw)
        if args[0] == befehl:
            assert antwort.returncode == 0
            warnungen.append(args)
            return SimpleNamespace(stdout=antwort.stdout, returncode=0,
                                   stderr="warning: redirecting to https://example.invalid/repo\n")
        return antwort

    monkeypatch.setattr(w, "gh", gh_marke)
    monkeypatch.setattr(w, "git", git_warnung)
    text = ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert warnungen
    assert w.state == "CLOSED" and not w.branch and not w.entry
    # Die ks-bau-Fake-Naht protokolliert das Loeschen im Klon als `klon`.
    assert ("klon", "branch", "-D", w.zweig) in w.effects
    assert not ot._praxis_ausfall_marken(w.praxis, "2118")
    assert "Räumen ausgesetzt" not in text


def test_4324_ordnerlos_ohne_pr_ohne_marke_schliesst(welt, monkeypatch):
    # Faengt: ordnerloses Ticket ohne gemergten PR und ohne Marke blieb unschliessbar.
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = []
    welt.prs = []
    welt.branch = False
    text = ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert "Praxis-Tor entfaellt" in text
    assert welt.state == "CLOSED"
    # #5586: ende ergaenzt auch ordnerlos exakt die Endmarke; das Hans-Wort davor bleibt unveraendert.
    # V7: E1-Nachtrag Punkt 4: entfallenes Tor erzeugt keinen Marken-Hinweis.
    schliessen = next(c for c in welt.effects if c[:3] == ("gh", "issue", "close"))
    assert schliessen[-1] == "ja\n\n<!-- ks-sitzung ende-2118 -->"
    assert schliessen[-1].endswith("\n\n<!-- ks-sitzung ende-2118 -->")


def test_4324_ordnerlos_mit_pr_ohne_marke_sperrt(welt, monkeypatch):
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = []  # welt.prs enthaelt einen gemergten Ticket-PR
    # V7: #5826 E1, Hans 2026-12-29: fehlende Marke meldet und schliesst.
    ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert welt.state == "CLOSED"
    assert "keine Marke" in next(c[-1] for c in welt.effects if c[:3] == ("gh", "issue", "close"))


def test_4324_ordnerlos_rote_marke_ohne_pr_sperrt(welt, monkeypatch):
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = [kommentar("ROT")]
    welt.prs = []
    # V7: #5826 E1, Hans 2026-12-29: rote Marke meldet und schliesst.
    ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert welt.state == "CLOSED"
    assert "Marke rot" in next(c[-1] for c in welt.effects if c[:3] == ("gh", "issue", "close"))


def test_4324_ordner_weg_ohne_marke_sperrt_weiter(welt):
    # #5826 E1: auch ohne `ohne_ordner` belegt Git die gelandeten Zweige direkt.
    welt.kommentare = []
    welt.prs = []
    frei, grund = ot.praxis_freigabe(welt, "2118")
    # V7: #5826 E1, Hans 2026-12-29: direkt belegte Landung gibt auch ohne Marke frei.
    assert frei and "keine Marke" in grund
    # Unabhaengige Quellen laufen trotz Hinweis; diese reine Pruefung wirkt nicht.
    assert any(c[:3] == ("gh", "pr", "list") for c in welt.calls)


def test_praxis_nach_landung_exit3_behauptet_keine_akte_aussage(tmp_path, monkeypatch, capsys):
    """#4204 Audit R2: Exit 3 = Auftraggeber beendet; ein Befund-Kanal kann gestartet sein."""
    ts = _modul()
    monkeypatch.setattr(ts.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=3))
    ts._praxis_nach_landung(tmp_path, 42, "papier")
    ausgabe = capsys.readouterr().out
    assert "Praxis-Lauf ABGEBROCHEN (Auftraggeber beendet) — keine Marke" in ausgabe
    # Text bewusst geaendert (Audit R3): Raeumen und Akte qualifiziert, nicht pauschal.
    assert "ob Arbeitskopie geraeumt und ob eine Befund-Akte entstand, steht in der Ausgabe oben" in ausgabe
    assert "keine Akte geschrieben" not in ausgabe
    assert "python scripts/praxis_lauf.py 42 --art papier" in ausgabe


# #5826 E1: Dateien: scripts/orca_ticket.py, diese Testdatei, angegebene
# Alt-Tests/Sperren-Zeile/Praxis-Dokumentation. Abhaengigkeiten: _PraxisTeile ->
# PraxisLage -> Abschluss/Raeum-Vorpruefung/Vorschau -> Fern-/Sammel-Lauf.
# Neue Abhaengigkeiten/Grenzen/gh-Aufrufe: leer. notwendigkeit: muss.
# Fehler vor Verify RED: Marken-Rot sperrt trotz gelandeter Arbeit; eine fehlende
# Marke darf umgekehrt keinen direkten Landungsbeleg gegen origin/main umgehen.
@pytest.mark.parametrize("markenlage", ["fehlt", "rot", "nicht-pruefbar", "landung",
                                        "merge", "unbekannt", "nicht-main"])
@pytest.mark.parametrize("harter_fund", [False, True])
@pytest.mark.parametrize("weg", ["alt", "ks-bau", "ordnerlos", "papier", "fremd"])
def test_e1_markenhinweis_vor_wirkung_und_zweig_bleibt_hart(welt, monkeypatch, capsys,
                                                         markenlage, harter_fund, weg):
    # V7: #5826 E1, Hans 2026-12-29: Marke meldet, Landungsbeleg bleibt hart.
    # Faengt: alle Marken-Lagen je Abschlussweg, Ausgabe vor erster Wirkung und
    # bleibender Kommentar; faengt nicht: echte GitHub-Antworten.
    code = None
    if weg == "ks-bau":
        from test_wksbau6_b7_u3 import _FakeTor
        welt = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
        code = ot.code_seite(welt, welt.target)
    elif weg in ("papier", "fremd"):
        from test_praxis_tor_fremd_5938 import _Welt
        welt = _Welt(welt.target.parent / weg, monkeypatch, projekt=weg == "fremd")
        if weg == "fremd":
            # Projekt wird am Ticket benannt; kein zusaetzliches Werkstueck im Abschluss-Fake.
            (welt.werk / ".git").unlink()
            welt.werk.rmdir()
        code = ot.code_seite(welt, welt.target)
    else:
        welt.prs = []
        if weg == "ordnerlos":
            _ordnerlos(welt, monkeypatch)
    art = "papier" if weg in ("papier", "fremd") else "code"
    kommentare = [kommentar(art=art)]
    if markenlage == "fehlt":
        kommentare = []
    elif markenlage in ("rot", "nicht-pruefbar"):
        kommentare = [kommentar("ROT" if markenlage == "rot" else "NICHT-PRUEFBAR", art=art)]
    elif markenlage == "landung":
        kommentare.append(landung(zeit="2026-12-04T13:00:00Z"))
    elif markenlage == "merge":
        prs = [{"headRefName": welt.zweig, "mergeCommit": {"oid": MERGE},
                "mergedAt": "2026-12-04T13:00:00Z"}]
        if weg == "papier":
            welt.papier_prs = prs
        elif weg == "fremd":
            welt.projekt_prs = prs
        elif code:
            welt.code_prs = prs
        else:
            welt.prs = prs
    if code:
        welt.praxis = kommentare
        if harter_fund:
            if weg == "fremd":
                welt.projekt_lokal_rc = 1
            else:
                welt.p_ancestor = 1
    else:
        welt.kommentare = kommentare
    git, gh, protokoll = welt.git, welt.gh, welt.protokoll

    def git_beleg(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor"):
            if args[2] == welt.zweig and args[3] == "origin/main":
                return SimpleNamespace(stdout="", returncode=int(harter_fund))
            if COMMIT in args and markenlage in ("unbekannt", "nicht-main"):
                return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" else 1)
            if args[2:] == (MERGE, COMMIT) and markenlage == "merge":
                return SimpleNamespace(stdout="", returncode=1)
        if args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" and args[2] == COMMIT + "^{commit}" else 0)
        return git(*args, **kw)

    ausgabe = []

    entfaellt = weg == "ordnerlos" and markenlage == "fehlt" and not harter_fund
    # V7 E1-Nachtrag Punkt 4: #4324 ohne PR/Marke hat gar kein Praxis-Tor.
    def vor_wirkung():
        text = capsys.readouterr()
        ausgabe.append(text.out + text.err)
        if entfaellt:
            assert "keine Marke" not in "".join(ausgabe)
        else:
            assert "Hinweis" in "".join(ausgabe) and "praxis_lauf.py" in "".join(ausgabe)

    def gh_beleg(*args):
        if args[:2] in (("issue", "close"), ("issue", "comment")):
            vor_wirkung()
        return gh(*args)

    def protokoll_beleg(*args):
        vor_wirkung()
        return protokoll(*args)

    welt.st = "aus"  # Protokoll ist eine echte erste Wirkung, nicht bloss ein unbenutzter Spy.
    monkeypatch.setattr(welt, "git", git_beleg)
    monkeypatch.setattr(welt, "gh", gh_beleg)
    monkeypatch.setattr(welt, "protokoll", protokoll_beleg)
    if harter_fund:
        assert run(welt, "--hans-wort", "ja") == 1
        assert welt.state == "OPEN" and welt.effects == []
    else:
        assert run(welt, "--pruefen") == 0
        vorschau = capsys.readouterr().out
        assert welt.effects == [] and welt.state == "OPEN"
        assert run(welt, "--hans-wort", "ja") == 0
        assert welt.state == "CLOSED"
        schliessen = next(e for e in welt.effects if e[:3] == ("gh", "issue", "close"))
        if entfaellt:
            assert "keine Marke" not in vorschau and "keine Marke" not in schliessen[-1]
        else:
            # V7/G3 R4: Pflichtlesungen bleiben ohne lokale Objekte Ausfall,
            # Zusatzlesungen und nach Fetch belegte Marken-Maengel nur Hinweis.
            pflicht_luecke = ((markenlage == "unbekannt" and weg != "ks-bau")
                              or (markenlage == "nicht-main" and weg in ("papier", "fremd")))
            if pflicht_luecke:
                assert "Ohne Fetch nicht belegbar" in vorschau and "Praxis-Lauf nicht belegbar" in vorschau
            else:
                assert "Hinweis" in vorschau
            assert "praxis_lauf.py" in vorschau
            assert "Hinweis" in schliessen[-1] and "praxis_lauf.py" in schliessen[-1]
        assert "gruen" not in schliessen[-1].lower()
        rest = capsys.readouterr()
        voll = "".join(ausgabe) + rest.out + rest.err
        hinweise = [z for z in voll.splitlines() if z.startswith("Hinweis:")]
        assert bool(hinweise) is not entfaellt and len(hinweise) == len(set(hinweise)), voll
        assert all("praxis_lauf.py" in z and "gruen" not in z.lower() for z in hinweise)


@pytest.mark.parametrize("markenlage", ["fehlt", "rot", "nicht-pruefbar", "landung",
                                        "merge", "unbekannt", "nicht-main"])
def test_e1_vermerk_raeumt_nach_ausfall_auch_mit_hinweis(welt, monkeypatch, capsys, markenlage):
    # Fehler vor Verify RED: nach einem Ausfall verweigert eine fehlende/rote/alte
    # Marke das Raeumen trotz wieder lesbarer Landungsbelege.
    # Naechster: test_zweiter_lauf_raeumt_nach_ausfall_nicht deckt nur den
    # fortbestehenden Ausfall ab; faengt nicht: echtes gh/Orca oder Dateireste.
    aktiv = _ausfall_naehte(welt, monkeypatch, "gh")
    assert run(welt, "--hans-wort", "ja") == 0
    assert welt.state == "CLOSED" and welt.target.exists() and len(_ausfall_vermerke(welt)) == 1
    aktiv["an"] = False
    vermerke = _ausfall_vermerke(welt)
    welt.kommentare = vermerke + ([] if markenlage == "fehlt" else [kommentar(
        "ROT" if markenlage == "rot" else "NICHT-PRUEFBAR" if markenlage == "nicht-pruefbar" else "GRUEN")])
    if markenlage == "landung":
        welt.kommentare.append(landung(zeit="2026-12-05T00:00:00Z"))
    git = welt.git

    def objekte(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor"):
            if markenlage == "merge" and args[2:] == (MERGE, COMMIT):
                return SimpleNamespace(stdout="", returncode=1)
            if COMMIT in args and markenlage in ("unbekannt", "nicht-main"):
                return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" else 1)
        if args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" and args[2] == COMMIT + "^{commit}" else 0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", objekte)
    welt.effects.clear()
    capsys.readouterr()
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    vorschau = capsys.readouterr().out
    assert "Hinweis" in vorschau and "--tickets 2118" in vorschau
    assert welt.effects == [] and welt.target.exists()
    assert run(welt, "--hans-wort", "ja") == 0
    text = capsys.readouterr().out
    assert "Hinweis" in text and "Räumen ausgesetzt" not in text
    assert not welt.target.exists() and not welt.branch and not welt.entry
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.effects)
    assert len(_ausfall_vermerke(welt)) == 1


def test_e1_ordnerlos_zweig_ausfall_dupliziert_hinweis_nicht(welt, monkeypatch, capsys):
    # Fehler vor Verify RED: ein spaeterer Zweig-Ausfall wird an die letzte
    # Hinweis-Zeile angehaengt und gibt denselben Hinweis am Ende nochmals aus.
    # Naechster: test_ordnerlos_ausfall_schliesst_und_raeumt_nichts prueft nicht die
    # Kombination von Praxis- und nachfolgendem Zweig-Ausfall. Keine echten APIs.
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = [kommentar("ROT")]
    _ausfall_naehte(welt, monkeypatch, "gh")
    git = welt.git

    def zweig_fetch(*args, **kw):
        if args == ("fetch", "origin"):
            raise ot.Abbruch("Praxis-fetch ausgefallen")
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", zweig_fetch)
    text = ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    ausgabe = capsys.readouterr().out + text
    assert ausgabe.count("Hinweis: Praxis-Lauf: Marke rot") == 1, ausgabe
    assert "Praxis-gh ausgefallen" in ausgabe and "Praxis-fetch ausgefallen" in ausgabe
    assert welt.state == "CLOSED" and welt.branch and not welt.entry
    assert len(_ausfall_vermerke(welt)) == 1
    assert not any(c[:3] == ("git", "branch", "-D") for c in welt.effects)
    assert "Marke rot" in _ausfall_vermerke(welt)[0]["body"]


# Nachbesserung E1: muss; betroffen sind orca_ticket.py, diese Datei, 11c_8,
# test_praxis_tor_fremd_5938.py und vergleich288.py. Abhaengigkeiten:
# _praxis_pruefung -> Merge-/Ohne-PR-/Seiten-Pruefung -> Urteil -> ende.
# Neue Abhaengigkeiten, gh-Aufrufe und Grenzen: leer. Wurzel-Fix: fehlender
# Markenbeleg verlangt vollstaendige Zweigbelege, keine zweite Pruef-Kopie.
# Verify RED: gemergtes a verdeckt origin-b; gruene alte Marke sperrt gelandeten
# Zweig; Hinweis erfindet Landung; entfallenes Tor meldet; Vorschau fordert Fetch.
@pytest.mark.parametrize("weg,mit_pr", [("alt", True), ("alt", False), ("ks-bau", True)])
@pytest.mark.parametrize("markenlage", ["fehlt", "rot", "nicht-pruefbar", "landung",
                                        "merge", "unbekannt", "nicht-main"])
@pytest.mark.parametrize("rest", ["origin", "lokal", "unlesbar", "gelandet", "gruen"])
def test_e1_nachtrag_alle_code_zweige(welt, monkeypatch, weg, mit_pr, markenlage, rest):
    if weg == "ks-bau":
        from test_wksbau6_b7_u3 import _FakeTor
        w = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
        kommentare = w.praxis
        code_cwd = w.target
    else:
        w, kommentare, code_cwd = welt, welt.kommentare, None
        if not mit_pr:
            w.prs = []
    kommentare[:] = [] if markenlage == "fehlt" else [kommentar(
        "ROT" if markenlage == "rot" else "NICHT-PRUEFBAR" if markenlage == "nicht-pruefbar" else "GRUEN")]
    if markenlage == "landung":
        kommentare.append(landung(zeit="2026-12-05T00:00:00Z"))
    if rest == "gruen":
        kommentare[:] = [kommentar()]
    git = w.git
    sha, zweig_b = "e" * 40, "ticket/2118-b"

    def zweige(*args, **kw):
        if code_cwd is None or Path(kw.get("cwd", ot.ROOT)) == code_cwd:
            if args[:2] == ("branch", "--list") and args[2] == "ticket/2118-*":
                return SimpleNamespace(stdout=w.zweig + ("\n" + zweig_b if rest == "lokal" else ""), returncode=0)
            if args[:2] == ("ls-remote", "--heads"):
                if rest == "unlesbar":
                    raise ot.Abbruch("origin-b unlesbar")
                return SimpleNamespace(stdout=f"{sha} refs/heads/{zweig_b}\n", returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor"):
                if args[2] in (sha, zweig_b):
                    return SimpleNamespace(stdout="", returncode=0 if rest == "gelandet" else 1)
                if rest != "gruen":
                    if COMMIT in args and markenlage in ("unbekannt", "nicht-main"):
                        return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" else 1)
                    if markenlage == "merge" and args[2:] in ((MERGE, COMMIT), (w.zweig, COMMIT)):
                        return SimpleNamespace(stdout="", returncode=1)
            if args[:2] == ("cat-file", "-e"):
                return SimpleNamespace(stdout="", returncode=128 if markenlage == "unbekannt" and args[2] == COMMIT + "^{commit}" else 0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", zweige)
    rc = run(w, "--hans-wort", "ja")
    if rest in ("origin", "lokal"):
        assert rc == 1 and w.state == "OPEN" and w.effects == []
        assert w.target.exists() and w.branch and w.entry
    elif rest == "unlesbar":
        assert rc == 0 and w.state == "CLOSED" and w.target.exists()
        assert w.branch and w.entry
        assert len(ot._praxis_ausfall_marken(kommentare, "2118")) == 1
    else:
        assert rc == 0 and w.state == "CLOSED"
        assert not w.target.exists()


@pytest.mark.parametrize("fall", ["zweig-main", "zweig-offen", "grund", "leer",
                                   "4324", "verworfen", "verworfen-landung", "vorschau"])
def test_e1_nachtrag_hinweis_und_vorschau(welt, monkeypatch, capsys, fall):
    git = welt.git
    if fall in ("zweig-main", "zweig-offen", "grund", "verworfen", "verworfen-landung", "4324"):
        welt.prs = []
    if fall in ("grund", "4324", "verworfen", "verworfen-landung"):
        welt.kommentare = [landung()] if fall == "verworfen-landung" else []
    if fall == "4324":
        _ordnerlos(welt, monkeypatch)
        welt.branch = False
    if fall == "leer":
        from test_praxis_tor_fremd_5938 import _Welt
        w = _Welt(welt.target.parent / "leer", monkeypatch, projekt=False)
        w.papier_prs = []
        w.praxis = []
        lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
        # V7/G4 E1m: mit Ticket-Ordner war fehlende Marke vor E1 ein Halt;
        # deshalb jetzt Hinweis statt der bisherigen stillen Tor-Ausnahme.
        assert lage.frei and "auf keiner Seite etwas gelandet oder begonnen" in lage.grund
        assert lage.hinweise and "keine Marke" in "\n".join(lage.hinweise)
        assert "belegt" not in lage.grund and "gruen" not in lage.grund
        return

    def beleg(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor"):
            if fall in ("zweig-main", "zweig-offen") and args[2] == welt.zweig:
                return SimpleNamespace(stdout="", returncode=int(args[3] == COMMIT or fall == "zweig-offen"))
            if fall == "vorschau" and args[2:] == (COMMIT, "origin/main"):
                return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", beleg)
    if fall in ("verworfen", "verworfen-landung"):
        lage = ot.praxis_lage(welt, "2118", verworfen=True, ohne_ordner=True)
        if fall == "verworfen":
            assert lage.frei and "entfaellt" in lage.grund and not lage.hinweise
        else:
            # V7/G1 R7: Schon vor E1 galt #4324 ohne Marke auch mit Landung
            # beim Verwerfen; weder neuer Hinweis noch neue Git-Pflicht.
            assert lage.frei and lage.tor_entfallen and not lage.hinweise
            assert lage.grund == "Praxis-Tor entfaellt: kein Ticket-Ordner, kein gemergter Ticket-PR (#4324)"
            assert "belegt" not in lage.grund and "gruen" not in lage.grund
        return
    if fall == "grund":
        lage = ot.praxis_lage(welt, "2118")
        assert lage.frei and "Ticket-Zweige auf origin/main" in lage.grund
        assert "Praxis-Landung belegt" not in lage.grund
        return
    if fall in ("zweig-main", "zweig-offen"):
        assert run(welt, "--hans-wort", "ja") == (1 if fall == "zweig-offen" else 0)
        assert welt.state == ("OPEN" if fall == "zweig-offen" else "CLOSED")
        if fall == "zweig-main":
            text = capsys.readouterr().out
            assert "Hinweis" in text and "Marken-Stand" in text
            assert "gruen" not in text
        else:
            assert welt.effects == [] and welt.target.exists()
        return
    assert run(welt, "--pruefen" if fall == "vorschau" else "--hans-wort", *([] if fall == "vorschau" else ["ja"])) == 0
    text = capsys.readouterr().out
    if fall == "vorschau":
        # V7 R3 Punkt 2: auch die Vorschau meldet den unbelegten Marken-Stand;
        # Merge ist weiter enthalten, kein Fetch und keine Wirkung.
        assert "Marke lokal nicht pruefbar" in text and "Hinweis" in text
        assert "gruen" not in text and welt.effects == []
        assert not any(c[:2] == ("git", "fetch") for c in welt.calls)
    else:
        assert "keine Marke" not in text
        assert all("keine Marke" not in c[-1] for c in welt.effects if c[:3] == ("gh", "issue", "close"))


# Pruefrunde 2: notwendigkeit muss. Dateien: orca_ticket.py, 11c_8 und die
# beauftragten Alt-Testdateien; Abhaengigkeiten: Marken-/Merge-/LEER-Teile ->
# PraxisLage -> ende/wegwerf/Fern-Ergebnis. Neue Abhaengigkeiten/Grenzen: leer.
# Vor Verify RED: unlesbare Marke gibt Raeumen frei; entfallenes Tor verschluckt
# Rot; kaputte Merge-/PR-Daten verdecken origin-b; Hinweis zerstoert JSON.
@pytest.mark.parametrize("fehler", [ot.Abbruch, ValueError, ot.PraxisFetchNoetig])
@pytest.mark.parametrize("lesend", [False, True])
def test_e1_r2_markenfehler_ist_ausfall(welt, monkeypatch, fehler, lesend):
    git = welt.git

    def kaputt(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor") and args[2:] == (MERGE, COMMIT):
            raise fehler("Markenvergleich ausgefallen")
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", kaputt)
    lage = ot.praxis_lage(welt, "2118", lesend=lesend)
    # V7/G3 R4: MERGE -> Marke war bereits vor E1 Pflichtlesung. Auch ein
    # PraxisFetchNoetig bleibt hier Ausfall; nur neue Meldelesungen sind weich.
    assert lage.ausfall and not lage.frei, lage.grund
    assert "Markenvergleich ausgefallen" in lage.grund
    if not lesend:
        assert run(welt, "--hans-wort", "ja") == 0
        assert welt.state == "CLOSED" and welt.target.exists() and welt.branch and welt.entry
        assert "Markenvergleich ausgefallen" in _ausfall_vermerke(welt)[0]["body"]


@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR"])
@pytest.mark.parametrize("weg", ["leer", "ordnerlos", "verworfen"])
@pytest.mark.parametrize("papier_ausfall", [False, True])
def test_e1_r2_vorhandene_marke_bleibt(welt, monkeypatch, capsys, status, weg, papier_ausfall):
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
    w.praxis = [kommentar(status)]
    w.code_prs = []
    w.papier_prs = []
    code = ot.code_seite(w, w.target)
    if papier_ausfall:
        _teil_ausfall(w, monkeypatch, "papier_fetch", w.target, w.papier_haupt)
    lage = ot.praxis_lage(w, "2118", code=code, ohne_ordner=weg == "ordnerlos",
                         ohne_zweig=weg == "ordnerlos", verworfen=weg == "verworfen")
    assert lage.hinweise and ("Marke rot" if status == "ROT" else "nicht pruefbar") in lage.grund
    assert "keine Marke" not in lage.grund
    if papier_ausfall and weg == "verworfen":
        # V7 (#6092 Runde 8): ohne Papier-Marke und Papier-Antrag holt das Verwerfen-Tor Papier nicht mehr;
        # das echte Verwerfen holt jede Seite vor dem ersten Push selbst und bricht dort ab.
        assert lage.frei and not lage.ausfall, lage.grund
    elif papier_ausfall:
        assert lage.ausfall and "Tor entfaellt" not in lage.grund
    # Der echte Abschluss muss denselben Hinweis vor seiner ersten Wirkung zeigen.
    gh = w.gh

    def vor_wirkung(*args):
        if args[:2] in (("issue", "close"), ("issue", "comment")):
            assert "Hinweis:" in capsys.readouterr().out or gesehen
            gesehen.append(True)
        return gh(*args)

    gesehen = []
    monkeypatch.setattr(w, "gh", vor_wirkung)
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and gesehen
    assert "Hinweis:" in next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))
    if papier_ausfall:
        assert "Hinweis:" in next(k["body"] for k in w.praxis if "ks-praxis-ausfall" in k["body"])


@pytest.mark.parametrize("weg", ["alt", "ks-bau"])
@pytest.mark.parametrize("ausfall", ["zeit", "commit", "code_prs", "leer_ruecksprung"])
@pytest.mark.parametrize("markenlage", ["fehlt", "rot"])
@pytest.mark.parametrize("offen", [False, True])
def test_e1_r2_code_zweige_trotz_ausfall(welt, monkeypatch, weg, ausfall, markenlage, offen):
    if weg == "ks-bau":
        from test_wksbau6_b7_u3 import _FakeTor
        w = _FakeTor(welt.target.parent / "ks-bau", monkeypatch)
        w.praxis = [] if markenlage == "fehlt" else [kommentar("ROT")]
        code_cwd = w.target
        if ausfall == "leer_ruecksprung":
            w.landung("Landestand: code=GELANDET papier=GELANDET")
    else:
        w, code_cwd = welt, None
        w.kommentare = [] if markenlage == "fehlt" else [kommentar("ROT")]
    gh, git = w.gh, w.git
    quellen = {"prs": 0, "fetch": 0, "lokal": 0, "origin": 0}
    sha = "e" * 40

    def antraege(*args):
        if args[:2] == ("pr", "list") and ("--repo" not in args or args[args.index("--repo") + 1].endswith("/ks-bau")):
            quellen["prs"] += 1
            if ausfall in ("code_prs", "leer_ruecksprung"):
                raise ot.Abbruch("Code-Antraege ausgefallen")
            pr = {"headRefName": w.zweig, "mergeCommit": {"oid": MERGE}, "mergedAt": "2026-12-04T10:00:00Z"}
            pr["mergedAt" if ausfall == "zeit" else "mergeCommit"] = None
            return json.dumps([pr])
        return gh(*args)

    def zweige(*args, **kw):
        if code_cwd is None or Path(kw.get("cwd", ot.ROOT)) == code_cwd:
            if args == ("fetch", "origin", "main"):
                quellen["fetch"] += 1
            if args[:2] == ("branch", "--list") and args[2] == "ticket/2118-*":
                quellen["lokal"] += 1
                return SimpleNamespace(stdout=w.zweig, returncode=0)
            if args[:2] == ("ls-remote", "--heads"):
                quellen["origin"] += 1
                return SimpleNamespace(stdout=f"{sha} refs/heads/ticket/2118-b\n", returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor") and args[2] == sha:
                return SimpleNamespace(stdout="", returncode=int(offen))
        return git(*args, **kw)

    monkeypatch.setattr(w, "gh", antraege)
    monkeypatch.setattr(w, "git", zweige)
    assert run(w, "--hans-wort", "ja") == int(offen)
    assert quellen == dict.fromkeys(quellen, 1), quellen
    if offen:
        assert w.state == "OPEN" and w.effects == []
    else:
        assert w.state == "CLOSED" and w.target.exists() and w.branch and w.entry
        kommentare = w.praxis if weg == "ks-bau" else w.kommentare
        assert len(ot._praxis_ausfall_marken(kommentare, "2118")) == 1


def test_e1_gemischter_ausfall_ist_keine_fetch_vorschau(tmp_path, monkeypatch, capsys):
    # Fehler vor Verify RED: ein spaeterer Fetch-Bedarf verdeckt einen echten
    # Papier-PR-Ausfall und listet das Ticket faelschlich als raeumbar.
    # Naechster: test_ausfall_vorschau_bleibt_lesend prueft die einzelnen Ausfaelle,
    # nicht ihre Mischung. Faengt nicht: echte GitHub-/Git-Antworten.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.praxis = [kommentar(art="papier")]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.vor_main = "1"
    _teil_ausfall(w, monkeypatch, "papier_prs", w.target, w.papier_haupt)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target), lesend=True)
    assert lage.ausfall and not lage.frei and not lage.fetch_noetig, lage.grund
    assert "papier_prs ausgefallen" in lage.grund
    assert run(w, "--pruefen") == 0
    text = capsys.readouterr().out
    assert "papier_prs ausgefallen" in text and "Räumen wäre ausgesetzt" in text
    assert "Ohne Fetch nicht belegbar; der wirkende Lauf" not in text
    w.state = "CLOSED"
    w.praxis.append({"body": "<!-- ks-praxis-ausfall #2118 " + "d" * 32 + " -->",
                     "createdAt": "2026-12-28T00:00:00Z"})
    assert ot.main(["ende", "--alle-pruefen"], naht=w) == 0
    text = capsys.readouterr().out
    assert "papier_prs ausgefallen" in text and "--tickets 2118" not in text
    assert w.effects == [] and w.target.exists() and w.papier.exists()


# R4, notwendigkeit: muss. Vor Verify RED: unbeteiligte Marken aktivieren die
# Pflichtliste; nie begonnene und verworfene Tickets lesen neue Git-Quellen;
# eine reine E1-Meldelesung sperrt bei Ausfall. Wurzel: explizite Belegpflicht
# im Sammler statt Ableitung aus beliebigem Hinweis. Abhaengigkeiten:
# _PraxisTeile -> _praxis_pruefung -> ende; neue Abhaengigkeiten/Grenzen: leer.
@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR", "GRUEN"])
@pytest.mark.parametrize("beteiligt", [False, True])
def test_e1_r4_unbeteiligte_papiermarke(tmp_path, monkeypatch, status, beteiligt):
    # Faengt unbeteiligte Papier-Marke und false Pflichtliste; nicht echte gh/git.
    # Naechster: test_e1_r3_pflichtseiten_vor_schliessen hat keine gueltige Code-Marke.
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    fremd = "c" * 40
    w.praxis = [dict(kommentar(status, "2026-12-01T00:00:00Z", "papier"),
                     body=kommentar(status, art="papier")["body"].replace(COMMIT, fremd)), kommentar()]
    w.papier_prs = [_pr(w.zweig)] if beteiligt else []
    git = w.git

    def objekte(*args, **kw):
        if args[:2] == ("branch", "--list") and Path(kw.get("cwd", ot.ROOT)) == w.target:
            return SimpleNamespace(stdout="ticket/2118-b", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] in (fremd, "ticket/2118-b"):
            return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", objekte)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert lage.frei is not beteiligt, lage.grund
    if not beteiligt:
        assert not lage.hinweise and fremd[:12] not in lage.grund
    else:
        assert "Code-Zweig ticket/2118-b" in lage.grund


@pytest.mark.parametrize("quelle", ["fetch", "vergleich"])
@pytest.mark.parametrize("weg", ["merge", "ohne-pr"])
def test_e1_r4_zusatzlesung_meldet_nur(welt, monkeypatch, quelle, weg):
    # Faengt G3: neue Marken-main-Lesung sperrt den alten Merge-Weg; nicht Netz.
    # Naechster: test_e1_r2_markenfehler_ist_ausfall prueft MERGE -> Marke (alte Pflicht).
    if weg == "ohne-pr":
        welt.prs = []
    git = welt.git

    def kaputt(*args, **kw):
        if ((quelle == "vergleich" and args == ("merge-base", "--is-ancestor", COMMIT, "origin/main"))
                or (quelle == "fetch" and args == ("fetch", "origin", "main"))):
            raise ot.Abbruch("gezielter Quellen-Ausfall")
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", kaputt)
    lage = ot.praxis_lage(welt, "2118")
    # Fetch las auch der alte Merge-Weg: bleibt Ausfall, nicht Zusatzlesung.
    pflicht = weg == "ohne-pr" or quelle == "fetch"
    assert lage.ausfall is pflicht and lage.frei is not pflicht, lage.grund
    if not pflicht:
        assert "Marken-Stand nicht lesbar" in lage.grund


@pytest.mark.parametrize("status", ["GRUEN", "ROT", "NICHT-PRUEFBAR"])
def test_e1_r4_verworfen_vor_markenstand(welt, monkeypatch, status):
    # Faengt neue Git-Abhaengigkeit vor Alt-Verwerfen-Ausnahme; nicht gh/Orca.
    # Naechster: test_e1_r2_vorhandene_marke_bleibt prueft ks-bau, nicht Alt-Ausnahme.
    welt.prs = []
    welt.kommentare = [kommentar(status)]
    gelesen = []
    git = welt.git

    def sperre(*args, **kw):
        gelesen.append(args)
        if args[0] in ("fetch", "merge-base"):
            raise ot.Abbruch("hier darf kein Git laufen")
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", sperre)
    lage = ot.praxis_lage(welt, "2118", verworfen=True)
    assert lage.frei and lage.tor_entfallen and not gelesen, lage.grund
    assert bool(lage.hinweise) is (status != "GRUEN")


@pytest.mark.parametrize("status", ["GRUEN", "ROT"])
def test_e1_r4_nie_begonnen_vor_git(tmp_path, monkeypatch, status):
    # Faengt neue Git-/Projekt-/Papier-Lesungen hinter #4324; nicht echte Dienste.
    # Naechster: test_e1_r3_nie_begonnen_mit_marke_ignoriert_klonstatus prueft nur Status.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = w.papier_prs = []
    w.praxis = [kommentar(status)]
    gelesen = []
    git = w.git

    def sperre(*args, **kw):
        gelesen.append(args)
        if args[0] == "fetch":
            raise ot.Abbruch("neue Seitenquelle ausgefallen")
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", sperre)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target), ohne_ordner=True, ohne_zweig=True)
    if status == "GRUEN":
        assert lage.frei and lage.tor_entfallen and not gelesen, lage.grund
    else:
        assert gelesen and lage.ausfall and lage.hinweise


@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR", "GRUEN"])
def test_e1_r4_unbeteiligte_codemarke_auf_papier(tmp_path, monkeypatch, status):
    # Vor Verify RED: die zentrale Schleife liest eine unbeteiligte Code-Marke
    # trotz belegtem LEER und gruener Papier-Marke. Faengt nicht echte Git-Objekte.
    # Naechster: test_e1_r3_leer_landestand_meldet_markenstand prueft benoetigte Marken.
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.praxis += [kommentar(status), dict(kommentar(art="papier"),
                 body=kommentar(art="papier")["body"].replace(COMMIT, "c" * 40))]
    git = w.git
    gelesen = []

    def objekte(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor") and COMMIT in args:
            gelesen.append(args)
            return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", objekte)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert lage.frei and not lage.hinweise and not gelesen, lage.grund


def test_e1_r4_zusatzhinweis_aktiviert_keine_pflichtliste(welt, monkeypatch):
    # Vor Verify RED: ein neuer main-Hinweis aktiviert Zweig-/Projekt-Pruefungen,
    # obwohl der alte Merge-Beleg frei gab. Faengt nicht den wirkenden Git-Fetch.
    # Naechster: test_e1_r4_zusatzlesung_meldet_nur prueft Ausfall statt lesbaren Hinweis.
    git = welt.git

    def zweiter(*args, **kw):
        if args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout="ticket/2118-b", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] in (COMMIT, "ticket/2118-b"):
            return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", zweiter)
    lage = ot.praxis_lage(welt, "2118")
    assert lage.frei and not lage.ausfall and lage.hinweise, lage.grund
    assert "nicht auf origin/main belegt" in lage.grund
    assert "Code-Zweig ticket/2118-b" not in lage.grund


def test_e1_r4_schliesstor_dokumentiert_g1_g3():
    # Vor Verify RED: Schliess-Tor behauptet gar keinen Hinweis beim Entfallen,
    # obwohl der Verwerfen-Abschnitt Rot meldet. Faengt nicht Laufzeitverhalten.
    # Naechster: test_e1_r4_verworfen_vor_markenstand prueft Verhalten, nicht Anleitung.
    doc = (Path(__file__).resolve().parents[1] / "docs/tech/scripts/11c_8_orca_ticket.md").read_text(encoding="utf-8")
    absatz = next(z for z in doc.splitlines() if z.startswith("- **Schließ-Tor"))
    # V7/G4 E1m: Nur zuvor freie Wege schweigen; der stehende Ticket-Ordner
    # muss die fehlende Marke melden. Die Doku darf nicht pauschal ausnehmen.
    assert "Ohne Hinweis bleibt nur, was schon vor E1 frei war (Ausnahme #4324)." in absatz
    assert "fehlende Marke beim nie begonnenen ks-bau-Ticket mit Ticket-Ordner" in absatz
    assert "Hinweis in Ausgabe und Schließ-Kommentar" in absatz
    assert all(f"(G{nr}" in absatz for nr in (1, 2, 3, 4))
    assert "entsteht kein Marken-Hinweis" not in absatz


# R4 Rest d/c, notwendigkeit: muss. Gefangene Fehler vor Verify RED:
# Neueste unbeteiligte Marke verlor ihren alten Halt-Ersatz; LEER ohne Stand
# verlor die alte Code-Marken-Lesung. Gegenkontrollen sichern G1/G3 am HEAD.
@pytest.mark.parametrize("status", ["ROT", "NICHT-PRUEFBAR"])
@pytest.mark.parametrize("neueste", [False, True])
@pytest.mark.parametrize("zweig_offen", [False, True])
def test_e1_r4_neueste_marke_ersetzt_alten_halt(tmp_path, monkeypatch, status, neueste, zweig_offen):
    # Faengt verlorene Pflichtliste bei neuester Papier-Marke und falsche bei
    # aelterer unbeteiligter Marke; nicht echte Git-/GitHub-Antworten.
    # Naechster: test_e1_r4_unbeteiligte_papiermarke prueft nur aeltere Marken.
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path, monkeypatch)
    fremd = "c" * 40
    p = kommentar(status,
                  "2026-12-03T12:00:00Z" if neueste else "2026-12-01T00:00:00Z", "papier")
    p["body"] = p["body"].replace(COMMIT, fremd)
    w.praxis = [p, kommentar(zeit="2026-12-02T12:00:00Z" if neueste else "2026-12-04T12:00:00Z")]
    git = w.git

    def objekte(*args, **kw):
        if args[:2] == ("branch", "--list") and Path(kw.get("cwd", ot.ROOT)) == w.target:
            return SimpleNamespace(stdout="ticket/2118-b" if zweig_offen else "", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] in (fremd, "ticket/2118-b"):
            return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", objekte)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert lage.frei is not (neueste and zweig_offen), lage.grund
    assert bool(lage.hinweise) is neueste, lage.grund
    if neueste and zweig_offen:
        assert "Code-Zweig ticket/2118-b" in lage.grund
    if neueste:
        assert ("Marke rot" if status == "ROT" else "nicht pruefbar") in lage.grund


# R6 E1i, notwendigkeit: muss. Betroffen: scripts/orca_ticket.py, diese Datei,
# docs/tech/scripts/11c_8_orca_ticket.md, _runtime/5826/vergleich288.py.
# Abhaengigkeiten: Marken-Stand -> Praxis-Urteil -> ende/Schliess-Kommentar;
# gemeinsame Papier-Grundkopie/Fetch-Quelle; neue Abhaengigkeiten: leer.
# Verify RED: gueltige Papier-Marke nur in kalter-stern erzeugt falschen Hinweis
# und aendert Gruen-Meldung sowie Schliess-Kommentar. Wurzel: Repo des Belegs.
# Kosten: hoechstens ein Papier-fetch je Lauf (bestehende Quelle), lesend keiner;
# kein neuer gh-Aufruf/Timeout. Vergleich: acht Prozesse laut Auftrag.
def _e1i_papier_welt(tmp_path, monkeypatch, code_lage, papier_lage, *, leer=False, offen=False):
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier_prs = [_pr(w.zweig)]
    if leer:
        w.code_prs = []  # Absichtlich kein Landestand: alte Pflichtlesung.
    p = kommentar(art="papier")
    p["body"] = p["body"].replace(COMMIT, "c" * 40)
    w.praxis += [p]
    git = w.git
    gelesen = []

    def objekte(*args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        papier = cwd == w.papier_haupt
        if args == ("fetch", "origin", "main"):
            gelesen.append((cwd, args))
        if args[:2] == ("merge-base", "--is-ancestor") and args[2] == "c" * 40:
            gelesen.append((cwd, args))
            lage = papier_lage if papier else code_lage
            if lage == "ausfall":
                raise ot.Abbruch("Papier-Marken-Suche nicht lesbar")
            return SimpleNamespace(stdout="", returncode=lage)
        if args[:2] == ("cat-file", "-e") and args[2].startswith("c" * 40):
            return SimpleNamespace(stdout="", returncode=128 if (papier_lage if papier else code_lage) == 128 else 0)
        if offen and cwd == w.target and args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout="ticket/2118-zusatz", returncode=0)
        if offen and cwd == w.target and args == ("rev-list", "--count", "origin/main..ticket/2118-zusatz"):
            return SimpleNamespace(stdout="1\n", returncode=0)
        if offen and args == ("merge-base", "--is-ancestor", "ticket/2118-zusatz", "origin/main"):
            return SimpleNamespace(stdout="", returncode=1)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", objekte)
    return w, gelesen


@pytest.mark.parametrize("code_lage", [1, 128, "ausfall"])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("weg", ["merge", "leer-stand", "leer-ohne-stand"])
def test_e1i_papier_nur_im_papier_repo_ohne_hinweis(tmp_path, monkeypatch, capsys, code_lage, lesend, weg):
    # Faengt falschen Hinweis samt veraenderter Meldung/Schliess-Kommentar.
    # Faengt nicht echte GitHub-Antworten. Naechster: test_e1_r3_leer_landestand_meldet_markenstand
    # hat in beiden Repos denselben fehlenden Beleg, keine gueltige Papier-Marke.
    w, gelesen = _e1i_papier_welt(tmp_path, monkeypatch, code_lage, 0, leer=weg != "merge")
    if weg == "leer-stand":
        w.landung("Landestand: code=LEER papier=GELANDET")
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target), lesend=lesend)
    # Ohne Landestand bleibt die alte Code-Lesung bei Ausfall hart (G3).
    if weg == "leer-ohne-stand" and (lesend or code_lage == "ausfall"):
        assert not lage.frei and lage.ausfall, lage.grund
        return
    assert lage.frei and not lage.ausfall, lage.grund
    # V7/G4 E1m: Nur LEER ohne Landestand hielt vor E1 am Code-Ort an.
    # Der zusaetzliche Papier-Beleg gibt frei, darf den alten Mangel aber nicht
    # mehr verschweigen. Alle zuvor freien Wege behalten Hinweisfreiheit.
    g4 = weg == "leer-ohne-stand"
    if g4:
        assert len(lage.hinweise) == 1
        assert "im Code-Repo nicht auf origin/main belegt" in lage.hinweise[0]
        assert "im Papier-Repo belegt" in lage.hinweise[0]
        assert ("Commit unbekannt" in lage.hinweise[0]) == (code_lage == 128)
        assert "gruen" not in lage.grund
    else:
        assert lage.hinweise == []
        erwartet = (f"Praxis-Lauf: gruen {COMMIT[:12]}, Merge {MERGE[:12]} enthalten" if weg == "merge" else
                    "Praxis-Lauf: gruen cccccccccccc, Code-Seite nachweislich leer, Papier-/Projekt-Antrag gemergt")
        assert lage.grund == erwartet
    fetches = [c for c in gelesen if c[1] == ("fetch", "origin", "main")]
    assert len(fetches) == (0 if lesend else 2) and len(fetches) == len(set(fetches))
    assert any(c[0] == w.papier_haupt and c[1][0] == "merge-base" for c in gelesen)
    if not lesend:
        assert run(w, "--hans-wort", "ja") == 0
        text = capsys.readouterr().out
        assert ("Hinweis:" in text) == g4 and "#2118: Ticket zu" in text
        schluss = next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))
        if g4:
            assert lage.hinweise[0] in text and lage.hinweise[0] in schluss
        else:
            assert schluss == "ja\n\n<!-- ks-sitzung ende-2118 -->"


def test_e1i_papier_im_code_repo_keine_zweite_suche(tmp_path, monkeypatch):
    # Faengt unnoetige Suche/Fehlhinweise trotz Beleg im heutigen Steuer-Repo;
    # faengt nicht Netz. Naechster: test_e1i_papier_nur_im_papier_repo_ohne_hinweis
    # hat gerade keinen Code-Beleg und muss die zweite Quelle lesen.
    w, gelesen = _e1i_papier_welt(tmp_path, monkeypatch, 0, "ausfall")
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert lage.frei and not lage.ausfall and lage.hinweise == [], lage.grund
    assert not any(cwd == w.papier_haupt and args[0] == "merge-base" for cwd, args in gelesen)


@pytest.mark.parametrize("papier_lage", [1, 128, "ausfall"])
def test_e1i_papier_nirgends_belegt_meldet_vor_wirkung(tmp_path, monkeypatch, capsys, papier_lage):
    # Faengt verlorenen Hinweis bzw. neuen Ausfall aus der Zusatzquelle;
    # faengt nicht Netz/GitHub. Naechster: test_e1_r4_zusatzlesung_meldet_nur
    # prueft nur die Code-Quelle, nicht den zweiten Papier-Suchort.
    w, _ = _e1i_papier_welt(tmp_path, monkeypatch, 128, papier_lage)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert lage.frei and not lage.ausfall and lage.hinweise, lage.grund
    erwartet = "nicht lesbar" if papier_lage == "ausfall" else "nicht auf origin/main belegt"
    assert erwartet in lage.grund
    gh = w.gh
    gesehen = []

    def vor_wirkung(*args):
        if args[:2] in (("issue", "comment"), ("issue", "close")):
            gesehen.append(capsys.readouterr().out)
            assert erwartet in "".join(gesehen)
        return gh(*args)

    monkeypatch.setattr(w, "gh", vor_wirkung)
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED"
    assert erwartet in next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))


@pytest.mark.parametrize("code_lage", [1, 128, "ausfall"])
def test_e1i_papier_belegt_alte_pflicht_bleibt(tmp_path, monkeypatch, capsys, code_lage):
    # Faengt verschwundene Pflichtliste bei nun gueltigem Papier-Beleg sowie
    # weich gewordene Pflichtlesung. Faengt nicht Netz. Naechster:
    # test_e1_r4_leer_code_markenlesung_bleibt_pflicht prueft keine Papier-Marke.
    w, _ = _e1i_papier_welt(tmp_path, monkeypatch, code_lage, 0, leer=True, offen=True)
    urteil = ot._PraxisTeile.urteil
    pflicht = []

    def protokoll(teile, grund):
        pflicht.append((teile.ersetzt_halt, bool(teile.fehler)))
        return urteil(teile, grund)

    monkeypatch.setattr(ot._PraxisTeile, "urteil", protokoll)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert pflicht == [(code_lage != "ausfall", code_lage == "ausfall")]
    assert not lage.frei and "Code-Seite: Zweig ticket/2118-zusatz" in lage.grund
    assert lage.ausfall is False  # Der harte Fund hat Vorrang.
    if code_lage == "ausfall":
        assert "zusaetzlicher Ausfall" in lage.grund
    assert run(w, "--hans-wort", "ja") == 1
    assert w.state == "OPEN" and w.effects == []
    assert "Code-Seite: Zweig ticket/2118-zusatz" in capsys.readouterr().err


@pytest.mark.parametrize("landestand", [False, True])
@pytest.mark.parametrize("quelle", ["nicht-main", "unbekannt", "ausfall"])
@pytest.mark.parametrize("lesend", [False, True])
def test_e1_r4_leer_code_markenlesung_bleibt_pflicht(tmp_path, monkeypatch, landestand, quelle, lesend):
    # Faengt verlorene alte LEER-Lesung samt Ausfall; mit Landestand faengt
    # die Gegenprobe eine neu erfundene Pflicht. Nicht echte Git-Objekte/Netz.
    # Naechster: test_e1_r4_unbeteiligte_codemarke_auf_papier hat immer Landestand.
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = [_pr(w.zweig)]
    if landestand:
        w.landung("Landestand: code=LEER papier=GELANDET")
    w.praxis += [kommentar(), dict(kommentar(art="papier"),
                 body=kommentar(art="papier")["body"].replace(COMMIT, "c" * 40))]
    git = w.git
    gelesen = []

    def objekte(*args, **kw):
        if args == ("merge-base", "--is-ancestor", COMMIT, "origin/main"):
            gelesen.append(args)
            if quelle == "ausfall":
                raise ot.Abbruch("Code-Marken-Lesung ausgefallen")
            return SimpleNamespace(stdout="", returncode=1 if quelle == "nicht-main" else 128)
        if args[:2] == ("cat-file", "-e") and args[2].startswith(COMMIT):
            return SimpleNamespace(stdout="", returncode=128 if quelle == "unbekannt" else 0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", objekte)
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target), lesend=lesend)
    ausfall = not landestand and (lesend or quelle == "ausfall")
    assert lage.ausfall is ausfall and lage.frei is not ausfall, lage.grund
    assert bool(gelesen) is not landestand
    if not landestand:
        assert "code-Marken-Stand" in lage.grund or "code-Marken-Commit" in lage.grund


# R3 Wurzel-Fix, notwendigkeit: muss. Vor Aenderung betroffene Dateien:
# scripts/orca_ticket.py, diese Datei, docs/tech/scripts/11c_8_orca_ticket.md,
# _runtime/5826/vergleich288.py. Abhaengigkeiten: _PraxisTeile -> Seiten-/Marken-
# Pruefung -> praxis_lage -> ende/Vorschau/Raeumwege; neue Abhaengigkeiten: leer.
# Verify RED: Merge-/Alt-Weg uebersehen Projekt-Zweige; LEER mit Landestand
# verschweigt Marken-Commit; nie begonnener ordnerloser Weg prueft fremden Klon.
# Wurzel statt Pflaster: ein Register vervollstaendigt unabhaengige Seiten,
# statt neue Sonderaufrufe je Rueckweg zu verteilen. Keine neuen Grenzen.
_R3_WEGE = ["alt-pr", "alt-ohne-pr", "ks-bau-pr", "leer-stand",
            "leer-ohne-stand", "ordnerlos", "liste-ausfall"]
_R3_SEITEN = ["code-lokal", "code-origin", "papier-lokal", "papier-origin",
              "projekt-lokal", "projekt-origin"]


# Alt-Code ist bereits die Papier-Seite (kalter-stern); ein zweites Papier-
# Repo daneben gehoert zum ks-bau-Weg, kein moegliches Alt-Paar. Deshalb
# diese vier Weg/Seiten-Paare explizit ausnehmen, nicht skip/xfail.
_R3_PAARE = [(weg, seite) for weg in _R3_WEGE for seite in _R3_SEITEN
             if not (weg.startswith("alt") and seite.startswith("papier"))]


@pytest.mark.parametrize("weg,seite", _R3_PAARE)
@pytest.mark.parametrize("markenlage", ["fehlt", "rot"])
def test_e1_r3_pflichtseiten_vor_schliessen(tmp_path, monkeypatch, capsys, weg, seite, markenlage):
    # Faengt: fehlende Seite hinter einem anderen Rueckweg, auch nur auf origin.
    # Faengt nicht: echte GitHub-Antworten. Ordnerlos kann ein Zweig ohne
    # Ordner im gemeinsamen Klon bzw. auf origin stehen (Alt-Ausnahmen oben).
    # Naechster: test_e1_nachtrag_alle_code_zweige prueft nur Code, nicht die
    # unabhaengige Papier-/Projekt-Seite auf jedem Rueckweg.
    from test_praxis_tor_fremd_5938 import _Welt
    from test_wksbau6_b7_u3 import _pr
    w = _Welt(tmp_path, monkeypatch)
    (w.werk / ".git").unlink()
    w.werk.rmdir()
    w.praxis = [] if markenlage == "fehlt" else [kommentar("ROT")]
    w.code_prs = [_pr(w.zweig)] if weg in ("alt-pr", "ks-bau-pr") else []
    w.papier_prs = [_pr(w.zweig)] if weg == "leer-stand" else []
    if weg == "leer-stand":
        w.landung("Landestand: code=LEER papier=GELANDET")
    if weg.startswith("alt"):
        w.herkunft[ot.norm(w.target)] = "https://github.com/owner/kalter-stern.git"
        w.ziel = ot.Ziel(w.target, w.zweig)
        w.papier.rename(tmp_path / "unbeteiligtes-papier")
        w.p_reg = w.p_branch = False
    if weg == "ordnerlos":
        _ordnerlos(w, monkeypatch)
        w.target.rename(tmp_path / "unbeteiligter-code")
        w.papier.rename(tmp_path / "unbeteiligtes-papier")
        w.p_reg = w.klon_wt = w.p_branch = False
        w.papier_prs = [_pr(w.zweig)]
        w.landung("Landestand: code=LEER papier=GELANDET")
    gh, git = w.gh, w.git
    aktiv = {"an": False}
    quellen = []
    sha = "e" * 40

    def gh_seiten(*args):
        if args[:2] == ("pr", "list"):
            quellen.append(("gh", args))
            aktiv["an"] = True
            if "--repo" not in args:  # Alt-Weg: gh loest im eigenen Repo auf.
                w.calls.append(("gh", *args))
                return json.dumps(w.code_prs)
            if weg == "liste-ausfall" and args[args.index("--repo") + 1].endswith("/ks-bau"):
                raise ot.Abbruch("Code-Antragsliste ausgefallen")
        if aktiv["an"] and args[:2] == ("issue", "view") and "labels" in args:
            quellen.append(("gh", args))
        return gh(*args)

    def git_seiten(*args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        art = ("projekt" if cwd == w.haupt else "papier" if cwd in (w.papier_haupt, w.papier)
               else "code")
        # Vorpruefung bleibt gelandet; der unabhaengige Praxis-Lauf sieht
        # danach den zusaetzlichen Zweig, wie von einem anderen Rechner.
        if aktiv["an"] and args[:2] in (("branch", "--list"), ("ls-remote", "--heads"), ("fetch", "origin")):
            quellen.append((cwd, args))
        if cwd == w.klon and args == ("status", "--porcelain", "--untracked-files=all"):
            return SimpleNamespace(stdout="", returncode=0)
        if aktiv["an"] and art == seite.split("-")[0]:
            if args[:2] == ("branch", "--list"):
                return SimpleNamespace(stdout=w.zweig if seite.endswith("lokal") else "", returncode=0)
            if args[:2] == ("ls-remote", "--heads"):
                return SimpleNamespace(stdout=f"{sha} refs/heads/{w.zweig}\n" if seite.endswith("origin") else "", returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor") and args[2] in (w.zweig, sha):
                return SimpleNamespace(stdout="", returncode=1)
            if args[:2] == ("rev-list", "--count") and args[2].endswith(w.zweig):
                return SimpleNamespace(stdout="1\n", returncode=0)
        if cwd == w.klon and args[:2] == ("rev-list", "--count"):
            return SimpleNamespace(stdout="0\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "gh", gh_seiten)
    monkeypatch.setattr(w, "git", git_seiten)
    assert run(w, "--hans-wort", "ja") == 1
    assert w.state == "OPEN" and w.effects == [] and w.branch
    assert (weg == "ordnerlos" or (w.entry and w.target.exists()))
    assert not any(c[:3] == ("orca", "worktree", "rm") for c in w.calls)
    # Papier im Handgriff ist kein Fund-Beleg; pruefe Seite UND Zweignamen.
    err = capsys.readouterr().err
    fund_seite = {"code": "Code", "papier": "Papier", "projekt": "Projekt Hans-Henschel/spiel"}[seite.split("-")[0]]
    if fund_seite == "Code" and "Code-Seite: Zweig" in err:
        assert f"Code-Seite: Zweig {w.zweig}" in err
    elif fund_seite == "Code" and "Landestand meldet code=LEER" in err:
        assert f"der Zweig {w.zweig} auf origin" in err
    else:
        assert f"{fund_seite}-Zweig {w.zweig}" in err
    assert len(quellen) == len(set(quellen)), quellen


@pytest.mark.parametrize("art", ["code", "papier"])
@pytest.mark.parametrize("rc", [1, 128])
def test_e1_r3_leer_landestand_meldet_markenstand(tmp_path, monkeypatch, capsys, art, rc):
    # Faengt: LEER mit lesbarem Landestand umgeht Marken-Stand auf origin/main.
    # Faengt nicht: echte Git-Objekte/GitHub. Naechster:
    # test_e1_r2_vorhandene_marke_bleibt prueft Status, nicht fremden Commit.
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.praxis.append(kommentar(art=art))
    git, gh = w.git, w.gh
    gesehen = []

    def git_marke(*args, **kw):
        if args == ("merge-base", "--is-ancestor", COMMIT, "origin/main"):
            return SimpleNamespace(stdout="", returncode=rc)
        if args[:2] == ("cat-file", "-e"):
            return SimpleNamespace(stdout="", returncode=rc if args[2] == COMMIT + "^{commit}" else 0)
        return git(*args, **kw)

    def gh_marke(*args):
        if args[:2] in (("issue", "comment"), ("issue", "close")):
            gesehen.append(capsys.readouterr().out)
            assert "nicht auf origin/main belegt" in "".join(gesehen)
        return gh(*args)

    monkeypatch.setattr(w, "git", git_marke)
    monkeypatch.setattr(w, "gh", gh_marke)
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED"
    assert "nicht auf origin/main belegt" in next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))


@pytest.mark.parametrize("status", ["GRUEN", "ROT", None])
def test_e1_r3_nie_begonnen_mit_marke_ignoriert_klonstatus(tmp_path, monkeypatch, status):
    # Faengt cr-2: fremde unversionierte Datei im gemeinsamen Klon sperrt nie
    # begonnene Tickets mit Marke. Faengt nicht: echten Klon/Orca. Naechster:
    # test_ordnerlos_ohne_belegte_zweigfreiheit_haelt prueft gerade Landestand,
    # hier fehlen Landung und jeder Antrag/Zweig ausdruecklich.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    _ordnerlos(w, monkeypatch)
    w.target.rename(tmp_path / "unbeteiligter-code")
    w.papier.rename(tmp_path / "unbeteiligtes-papier")
    w.p_reg = w.p_branch = w.klon_wt = w.branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    w.praxis = [kommentar(status)] if status else []
    git = w.git
    status_aufrufe = []

    def klon_status(*args, **kw):
        if args == ("status", "--porcelain", "--untracked-files=all") and Path(kw.get("cwd", ot.ROOT)) == w.klon:
            status_aufrufe.append(args)
            return SimpleNamespace(stdout="?? fremde-arbeit.txt\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", klon_status)
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and status_aufrufe == []


# R7 E1k, notwendigkeit: muss. Vor Verify RED: ein fremdes Landestand-Zitat
# macht alte Pflichtlesungen weich und erlaubt Raeumen trotz Git-Ausfall;
# Alt-ordnerlos/Verwerfen verliert #4324 und die alte Gruen-Meldung;
# ein weich zwischengespeicherter Ausfall zaehlt beim harten Verbraucher nicht.
# Betroffen: scripts/orca_ticket.py, scripts/praxis_lauf.py, diese Datei und
# _runtime/5826/vergleich288.py. Abhaengigkeiten: Landestand -> _leer_fall und
# markenstand_pruefen -> PraxisLage -> ende; _PraxisTeile -> Seiten-Lesungen.
# Neue Abhaengigkeiten/Grenzen: leer. Acht Vergleichsprozesse laut Auftrag,
# keine neue gh-Lesung, kein Timeout. Wurzel: gemeinsame Belegquelle und Sammler.
@pytest.mark.parametrize("zitat", ["LEER", "GELANDET"])
@pytest.mark.parametrize("art", ["code", "papier"])
def test_e1k_landestand_zitat_ist_keine_telemetrie(tmp_path, monkeypatch, capsys, zitat, art):
    from test_wksbau6_b7_u3 import _FakeTor, _pr
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = []
    w.papier_prs = [_pr(w.zweig)]
    w.landung("")  # Echte Telemetrie ohne Landestand-Zeile.
    w.praxis += [{"body": f"Fremder Kommentar zitiert:\nLandestand: code={zitat} papier=GELANDET",
                  "createdAt": "2026-12-04T11:30:00Z"},
                 kommentar(), kommentar(art="papier")]
    git = w.git
    gelesen = []

    def kaputt(*args, **kw):
        if args == ("merge-base", "--is-ancestor", COMMIT, "origin/main"):
            # Die Marken erhalten eigene Commits, damit beide Pflichtarten
            # einzeln erreicht werden, nicht nur der Papier-Suchort.
            if art == "code":
                gelesen.append(args)
                raise ot.Abbruch("Code-Marken-Vergleich ausgefallen")
        if args == ("merge-base", "--is-ancestor", "c" * 40, "origin/main") and art == "papier":
            gelesen.append(args)
            raise ot.Abbruch("Papier-Marken-Vergleich ausgefallen")
        return git(*args, **kw)

    w.praxis[-1]["body"] = w.praxis[-1]["body"].replace(COMMIT, "c" * 40)
    monkeypatch.setattr(w, "git", kaputt)
    assert run(w, "--hans-wort", "ja") == 0
    assert gelesen and w.state == "CLOSED"
    assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
    assert w.target.exists() and w.papier.exists() and w.branch and w.entry
    assert "Räumen ausgesetzt" in capsys.readouterr().out
    assert not any(e[:3] == ("git", "worktree", "remove")
                   or e[:3] == ("git", "branch", "-D") for e in w.effects)


@pytest.mark.parametrize("marke", [False, True])
@pytest.mark.parametrize("lesend", [False, True])
def test_e1k_alt_ordnerlos_verworfen_wie_vor_e1(welt, monkeypatch, marke, lesend):
    welt.prs = []
    welt.kommentare = [landung(), kommentar()] if marke else [landung()]
    git = welt.git
    gelesen = []

    def kaputt(*args, **kw):
        gelesen.append(args)
        if not marke:
            raise ot.Abbruch("alte Ausnahme braucht kein Git")
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", kaputt)
    lage = ot.praxis_lage(welt, "2118", ohne_ordner=True, verworfen=True, lesend=lesend)
    assert lage.frei and not lage.ausfall and not lage.hinweise, lage.grund
    if marke:
        assert lage.grund == f"Praxis-Lauf: gruen {COMMIT[:12]}, Landungsbeleg; Restzweig verworfen"
    else:
        assert lage.tor_entfallen and not gelesen
        assert lage.grund == "Praxis-Tor entfaellt: kein Ticket-Ordner, kein gemergter Ticket-PR (#4324)"


@pytest.mark.parametrize("quelle", ["Code-fetch", "Papier-fetch", "Papier-Grundkopie"])
def test_e1k_weicher_quellenausfall_wird_hart_ohne_neulesung(quelle):
    teile = ot._PraxisTeile()
    versuche = []

    def ausgefallen():
        versuche.append(quelle)
        raise ot.Abbruch("Quelle nicht lesbar")

    # Derselbe Register-Vertrag wie die Marken-Zusatzlesung; danach fordert
    # ein Landungs-Verbraucher dieselbe Quelle hart ueber einmal() an.
    teile.quellen[quelle] = teile.hinweis_lesen(quelle, ausgefallen, "Lauf wiederholen")
    assert teile.urteil("Landungsbeleg").frei and not teile.fehler
    assert teile.einmal(quelle, ausgefallen) is ot._PRAXIS_UNLESBAR
    assert teile.einmal(quelle, ausgefallen) is ot._PRAXIS_UNLESBAR
    lage = teile.urteil("Landungsbeleg")
    assert versuche == [quelle]
    assert not lage.frei and lage.ausfall and not lage.fetch_noetig
    assert len(teile.fehler) == 1 and quelle in teile.fehler[0]
    assert lage.hinweise


# E1m R8, notwendigkeit: muss. Vor Verify RED: fehlende Marke am stehenden
# Ticket-Ordner verschwindet; neu gelesener Status macht Kommentar-Ausfall hart.
# Dateien: orca_ticket.py, diese Datei, vergleich288.py und 11c_8-Doku.
# Abhaengigkeiten: _leer_fall/Marken-Stand -> PraxisLage -> ende/Schliess-Kommentar.
# Neue Abhaengigkeiten, gh-Aufrufe und Grenzen: leer. Wurzel: alter Lese-Anlass
# statt Klon-Dateien als Ticket-Beleg; kein Rueckfall und kein Umgehungsschalter.
def test_e1m_fehlende_marke_mit_ordner_vor_erster_wirkung(tmp_path, monkeypatch, capsys):
    # Faengt: G4-Schweigen bei nie begonnenem Ticket MIT Ordner in Ausgabe und
    # Kommentar; faengt nicht: echtes GitHub/Orca. Naechster: Nachtrag-Fall leer
    # prueft nur PraxisLage, nicht den ersten wirkenden Konsumenten.
    from test_praxis_tor_fremd_5938 import _Welt
    w = _Welt(tmp_path, monkeypatch, projekt=False)
    w.papier_prs = []
    w.praxis = []
    w.st = "aus"
    gh, protokoll = w.gh, w.protokoll
    gesehen = []

    def vor_wirkung():
        text = capsys.readouterr()
        gesehen.append(text.out + text.err)
        assert "Hinweis: Praxis-Lauf: keine Marke" in "".join(gesehen)

    def gh_beleg(*args):
        if args[:2] in (("issue", "comment"), ("issue", "close")):
            vor_wirkung()
        return gh(*args)

    def protokoll_beleg(*args):
        vor_wirkung()
        return protokoll(*args)

    monkeypatch.setattr(w, "gh", gh_beleg)
    monkeypatch.setattr(w, "protokoll", protokoll_beleg)
    assert run(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED" and not w.target.exists()
    assert gesehen and any(e[0] == "protokoll" for e in w.effects)
    kommentar_text = next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))
    assert "Hinweis: Praxis-Lauf: keine Marke" in kommentar_text


@pytest.mark.parametrize("quelle", ["ganz", "einzeln"])
@pytest.mark.parametrize("ordnerlos", [False, True])
def test_e1m_unlesbare_kommentare_status_bleibt_ausfall(tmp_path, monkeypatch, capsys,
                                                     quelle, ordnerlos):
    # Faengt: nur fuer LEER neu gelesener Status verdeckt alten Kommentar-Ausfall,
    # auch im gemeinsamen Klon. Faengt nicht: echte GitHub-Antworten oder andere
    # harte Funde. Naechster: R5 unlesbare_kommentare hat einen sauberen Ordner.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    w.praxis = []
    if ordnerlos:
        _ordnerlos(w, monkeypatch)
        w.target.rename(tmp_path / "unbeteiligter-code")
        w.papier.rename(tmp_path / "unbeteiligtes-papier")
        w.p_reg = w.p_branch = w.klon_wt = w.branch = False
        w.zweig_im_ordner = False
        w.marken = ["projekt:ks-bau"]
    code = ot.code_seite(w) if ordnerlos else ot.code_seite(w, w.target)
    gh, git = w.gh, w.git

    def kommentare(*args):
        caller = sys._getframe(1)
        if caller.f_code.co_name == "markiert":
            caller = caller.f_back
        if (args[:2] == ("issue", "view") and "comments" in args
                and caller.f_code.co_name == "kommentare_lesen"):
            if quelle == "ganz":
                raise ot.Abbruch("Kommentare ausgefallen")
            return json.dumps({"comments": [{"body": None}]})
        return gh(*args)

    def status(*args, **kw):
        if args == ("status", "--porcelain", "--untracked-files=all") and Path(kw.get("cwd", ot.ROOT)) == code.cwd:
            return SimpleNamespace(stdout="?? fremde-arbeit.txt\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "gh", kommentare)
    monkeypatch.setattr(w, "git", status)
    lage = ot.praxis_lage(w, "2118", code=code, ohne_ordner=ordnerlos, ohne_zweig=ordnerlos)
    assert not lage.frei and lage.ausfall and "nicht sauber" not in lage.grund, lage.grund
    assert ("Kommentare ausgefallen" if quelle == "ganz" else "Issue-Kommentar ohne lesbaren Text") in lage.grund
    if ordnerlos:
        assert run(w, "--hans-wort", "ja") == 0
        assert w.state == "CLOSED"
        assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
        assert "Räumen ausgesetzt" in capsys.readouterr().out
        assert not any(e[:3] == ("orca", "worktree", "rm") for e in w.effects)


# E1o R9, notwendigkeit: muss. Vor Verify RED: Rest-Urteile verschweigen die
# fehlende Marke und aendern den gruenen Text; unlesbare Kommentare plus Marke
# machen fremden Klon-Status hart; unbekannter Merge wird als unbekannte Marke
# gemeldet. Zusatzfund der erweiterten Kreuzreihe: eigener Ordner, keine Marke,
# lesbare Landung plus einzelner Kommentar-Ausfall wird durch neuen Status hart.
# Dateien: scripts/orca_ticket.py, diese Datei, vergleich288.py und 11c_8-Doku.
# Abhaengigkeiten: _leer_fall/_praxis_merge_freigabe -> PraxisLage -> ende/Nachzug;
# neue Abhaengigkeiten/Grenzen/gh-Aufrufe: leer. Wurzel: Lese-Anlass und Objektbeleg.
@pytest.mark.parametrize("urteil", [ot.REST_URTEIL, ot.VERKNUEPFUNG_URTEIL])
@pytest.mark.parametrize("mit_marke", [False, True])
def test_e1o_rest_marke_vor_raeumgrenze(tmp_path, monkeypatch, capsys, urteil, mit_marke):
    # Naechster: test_raeum_vorpruefung_rest_nutzt_grundkopie hat immer eine
    # Marke, prueft weder Meldungs-Wortlaut noch den ersten wirkenden Eintritt.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    w.state = "CLOSED"
    w.praxis = ([kommentar(art="papier")] if mit_marke else []) + [
        {"body": "<!-- ks-praxis-ausfall #2118 " + "c" * 32 + " -->",
         "createdAt": "2026-12-28T12:00:00Z"}]
    b = ot.Befund(ot.Ziel(w.target, w.zweig, repo=w.klon), urteil, "CLOSED", "an", "test")
    code = ot.praxis_code_seite(w, b)
    assert code.cwd == w.klon and not code.ticket_ordner
    lage = ot.praxis_lage(w, "2118", code=code)
    assert lage.frei and not lage.ausfall and not lage.tor_entfallen, lage.grund
    if mit_marke:
        assert lage.grund == "Praxis-Lauf: gruen, auf keiner Seite etwas gelandet oder begonnen"
        assert not lage.hinweise
    else:
        assert any("Hinweis: Praxis-Lauf: keine Marke" in h for h in lage.hinweise)
    erreicht = []

    def raeumgrenze(*args, **kw):
        text = capsys.readouterr()
        erreicht.append(text.out + text.err)
        if mit_marke:
            assert "Hinweis:" not in erreicht[-1]
        else:
            assert "Hinweis: Praxis-Lauf: keine Marke" in erreicht[-1]
        # V4: nur die nachgelagerte Rest-Reparatur ist hier die Grenze. Die
        # echte Praxis-Freigabe und ihr Konsument laufen; Restaurierung/RM
        # prueft test_raeum_vorpruefung_rest_nutzt_grundkopie separat. Kein Netz.
        raise ot.Abbruch("Wegwerf-Raeumgrenze erreicht")

    monkeypatch.setattr(ot, "rest_frisch_lesen" if urteil == ot.REST_URTEIL
                        else "verknuepfung_herstellen", raeumgrenze)
    with pytest.raises(ot.Abbruch, match="Wegwerf-Raeumgrenze erreicht"):
        ot.beenden(w, b, "ja")
    assert erreicht and w.target.exists() and w.effects == []


@pytest.mark.parametrize("eigener_ordner", [False, True])
@pytest.mark.parametrize("mit_landung", [False, True])
def test_e1o_marke_kommentarluecke_status_am_richtigen_ort(tmp_path, monkeypatch, capsys,
                                                        eigener_ordner, mit_landung):
    # Naechster: test_e1m_unlesbare_kommentare_status_bleibt_ausfall hat keine
    # gelesene Marke; gerade diese eroeffnet den falschen Klon-Status-Fund.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    w.praxis = [kommentar(art="papier")]
    if mit_landung:
        w.landung("Landestand: code=LEER papier=GELANDET")
    gh = w.gh

    def kommentarluecke(*args):
        caller = sys._getframe(1)
        if caller.f_code.co_name == "markiert":
            caller = caller.f_back
        if (args[:2] == ("issue", "view") and "comments" in args
                and caller.f_code.co_name == "kommentare_lesen"):
            return json.dumps({"comments": w.praxis + [{"body": None}]})
        return gh(*args)

    monkeypatch.setattr(w, "gh", kommentarluecke)
    if not eigener_ordner:
        _ordnerlos(w, monkeypatch)
        w.target.rename(tmp_path / "unbeteiligter-code")
        w.papier.rename(tmp_path / "unbeteiligtes-papier")
        w.p_reg = w.p_branch = w.klon_wt = w.branch = False
        w.zweig_im_ordner = False
        w.marken = ["projekt:ks-bau"]
    code = ot.code_seite(w, w.target) if eigener_ordner else ot.code_seite(w)
    git = w.git

    def unsauber(*args, **kw):
        if args == ("status", "--porcelain", "--untracked-files=all") and Path(kw.get("cwd", ot.ROOT)) == code.cwd:
            return SimpleNamespace(stdout="?? fremde-arbeit.txt\n", returncode=0)
        return git(*args, **kw)

    monkeypatch.setattr(w, "git", unsauber)
    lage = ot.praxis_lage(w, "2118", code=code, ohne_ordner=not eigener_ordner,
                         ohne_zweig=not eigener_ordner)
    assert not lage.frei
    if eigener_ordner or mit_landung:
        assert not lage.ausfall and "nicht sauber" in lage.grund, lage.grund
    else:
        assert lage.ausfall and "nicht sauber" not in lage.grund, lage.grund
        assert run(w, "--hans-wort", "ja") == 0
        assert w.state == "CLOSED" and len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1
        assert "Räumen ausgesetzt" in capsys.readouterr().out
        assert not any(e[:3] == ("orca", "worktree", "rm") for e in w.effects)


@pytest.mark.parametrize("stand", [None, "LEER", "GELANDET"])
def test_e1o_kommentarluecke_ohne_marke_neuer_status_nur_ausfall(tmp_path, monkeypatch, stand):
    # Naechster: test_e1m_unlesbare_kommentare_status_bleibt_ausfall prueft
    # keine daneben lesbare Landung bzw. fremdes Landestand-Zitat.
    from test_orca_ticket import _ohne_landung_welt
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    from test_wksbau6_b7_u3 import _pr
    w.papier_prs = [_pr(w.zweig)]
    w.praxis = [landung()]
    gh = w.gh

    def kommentarluecke(*args):
        caller = sys._getframe(1)
        if caller.f_code.co_name == "markiert":
            caller = caller.f_back
        if (args[:2] == ("issue", "view") and "comments" in args
                and caller.f_code.co_name == "kommentare_lesen"):
            return json.dumps({"comments": w.praxis + [{"body": None}]})
        return gh(*args)

    monkeypatch.setattr(w, "gh", kommentarluecke)
    if stand:
        w.praxis.append({"body": f"Fremder Kommentar zitiert:\nLandestand: code={stand} papier=GELANDET",
                         "createdAt": "2026-12-04T12:00:00Z"})
    w.neu_fehler = "schmutzig"
    lage = ot.praxis_lage(w, "2118", code=ot.code_seite(w, w.target))
    assert not lage.frei and lage.ausfall and "nicht sauber" not in lage.grund, lage.grund
    assert "Issue-Kommentar ohne lesbaren Text" in lage.grund
    # V4: wie bei Rest-Urteilen ist der bestehende Raeum-Befund vorgegeben;
    # der zu pruefende Praxis-Konsument beenden() bleibt echt. Die allgemeine
    # Status-Vorpruefung ist nicht der hier gepruefte neue Praxis-Lese-Anlass.
    b = ot.Befund(ot.Ziel(w.target, w.zweig, repo=w.klon), "raeumbar", "OPEN", "an", "test")
    assert "Räumen ausgesetzt" in ot.beenden(w, b, "ja")
    assert w.state == "CLOSED" and w.target.exists() and w.papier.exists()
    assert len(ot._praxis_ausfall_marken(w.praxis, "2118")) == 1


@pytest.mark.parametrize("merge_lage", ["nicht-main", "unbekannt"])
@pytest.mark.parametrize("marke_fehlt", [False, True])
def test_e1o_merge_fund_wortlaut_und_markenobjekt(welt, monkeypatch, merge_lage, marke_fehlt):
    # Naechster: test_jeder_fund_gewinnt_gegen_jeden_ausfall beweist den Halt,
    # nicht den exakten Merge-Text oder einen faelschlich benannten Marken-Commit.
    git = welt.git

    def objekte(*args, **kw):
        if args[:2] == ("merge-base", "--is-ancestor"):
            if args[2:] == (MERGE, COMMIT):
                return SimpleNamespace(stdout="", returncode=128 if merge_lage == "unbekannt" or marke_fehlt else 1)
            if args[2:] == (MERGE, "origin/main"):
                return SimpleNamespace(stdout="", returncode=128 if merge_lage == "unbekannt" else 1)
            if args[2:] == (COMMIT, "origin/main"):
                return SimpleNamespace(stdout="", returncode=128 if marke_fehlt else 0)
        if args[:2] == ("cat-file", "-e"):
            fehlt = (args[2] == MERGE + "^{commit}" and merge_lage == "unbekannt"
                     or args[2] == COMMIT + "^{commit}" and marke_fehlt)
            return SimpleNamespace(stdout="", returncode=128 if fehlt else 0)
        return git(*args, **kw)

    monkeypatch.setattr(welt, "git", objekte)
    lage = ot.praxis_lage(welt, "2118")
    erwartet = (f"Praxis-Lauf: Merge-Commit unbekannt ({MERGE[:12]});" if merge_lage == "unbekannt"
                else f"Praxis-Lauf: Merge {MERGE[:12]} nicht auf origin/main;")
    assert not lage.frei and not lage.ausfall and erwartet in lage.ohne_hinweise
    assert (f"Marken-Commit unbekannt ({COMMIT[:12]})" in "\n".join(lage.hinweise)) is marke_fehlt
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.state == "OPEN" and welt.effects == []
