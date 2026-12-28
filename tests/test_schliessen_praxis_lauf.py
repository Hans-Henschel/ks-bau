"""#3236 E11: echter Abschluss-/Landeweg, nur externe Naehte ersetzt.

Naechste Tests: test_orca_ticket (Abschluss ohne Praxis-Beleg) und
test_praxis_lauf (roter Lauf ohne anschliessendes ende). Hier wird die Luecke
zwischen beiden geprueft. V5: Lastprobe bleibt dem Router vor Landung vorbehalten.
"""
import json
import subprocess
import sys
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


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Fake(tmp_path, monkeypatch)
    w.kommentare = [kommentar()]
    w.prs = [{"headRefName": w.zweig, "mergeCommit": {"oid": MERGE},
              "mergedAt": "2026-12-04T10:00:00Z"}]
    original = w.gh

    def gh(*args):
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


def test_landung_vor_marke_und_andere_ticketnummer(welt):
    welt.kommentare = [landung(), kommentar(), landung("21180", "2026-12-04T13:00:00Z")]
    assert ot.praxis_freigabe(welt, "2118")[0]


@pytest.mark.parametrize("ohne_pr", [True, False])
def test_landung_nach_marke_verweigert_ohne_close(welt, capsys, ohne_pr):
    welt.kommentare = [kommentar(), landung(zeit="2026-12-04T13:00:00Z")]
    if ohne_pr:
        welt.prs = []
    assert run(welt, "--hans-wort", "ja") == 1
    assert "aelter als letzte Landung" in capsys.readouterr().err
    assert welt.state == "OPEN" and welt.effects == []
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.calls)
    assert not any(c[:3] == ("gh", "pr", "list") for c in welt.calls)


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
    assert ot.praxis_freigabe(welt, "2118")[0] is not marke_zuerst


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
            if args[:3] == ("merge-base", "--is-ancestor", MERGE):
                return SimpleNamespace(returncode=1, stdout="")
            return original(*args, **kwargs)

        welt.git = git
    welt.st = "aus"  # auch das Protokoll darf nicht geschrieben werden
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert grund in err and "nichts geschlossen, nichts geraeumt" in err
    assert "im Ticket-Ordner: python scripts/praxis_lauf.py 2118" in err
    if fall == "rot":
        assert "--art papier" in err
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.exists()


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


@pytest.mark.parametrize("zweig,enthalten,frei", [
    (False, None, True), (True, 0, True), (True, 1, False),
])
def test_ohne_pr_nur_mit_belegtem_zweig(welt, capsys, zweig, enthalten, frei):
    # Audit-Einwand: leere PR-Liste darf nicht blind freigeben.
    welt.prs = []
    welt.branch = zweig
    original = welt.git

    def git(*args, **kwargs):
        # Nur die Pruefung gegen den Marken-Commit steuern, nicht die Landepruefung.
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
    # Audit-Einwand R4: kein PR + kein Zweig darf eine unbekannte/fremde Marke nicht freigeben.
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
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert grund in err and "nichts geschlossen, nichts geraeumt" in err
    assert "im Ticket-Ordner: python scripts/praxis_lauf.py 2118" in err
    if rc_main == 128:
        assert "Exit 128" in err
    assert ("git", "merge-base", "--is-ancestor", COMMIT, "origin/main") in welt.calls
    assert welt.state == "OPEN" and welt.target.exists() and welt.effects == []
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.calls)


def test_aeltere_gruene_marke_vor_neuem_merge_verweigert(welt, capsys):
    # Gegenposition zu Einwand 2: Startfehler in landen hinterlaesst nur die alte gruene
    # Marke; der neue Merge liegt nicht in ihrem Commit -> ende verweigert.
    welt.kommentare = [kommentar(zeit="2026-12-01T12:00:00Z")]
    welt.prs = [{"headRefName": welt.zweig, "mergeCommit": {"oid": MERGE},
                 "mergedAt": "2026-12-04T10:00:00Z"}]
    original = welt.git

    def git(*args, **kwargs):
        if args[:3] == ("merge-base", "--is-ancestor", MERGE):
            welt.calls.append(("git", *args))
            return SimpleNamespace(returncode=1, stdout="")
        return original(*args, **kwargs)

    welt.git = git
    welt.st = "aus"
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Marke aelter als Merge" in capsys.readouterr().err
    assert ("git", "merge-base", "--is-ancestor", MERGE, COMMIT) in welt.calls
    assert welt.state == "OPEN" and welt.target.exists() and welt.effects == []
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.calls)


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
        with pytest.raises(ot.Abbruch, match="nichts geschlossen, nichts geraeumt"):
            ot.fern_beenden_vor_ort(welt, "2118", "ja", False, ordnerlos_erlaubt=True)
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
        assert "`ende` verweigert ohne gruene Marke" in ausgabe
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
    p = subprocess.run([sys.executable, "-B", "-c", code, str(ot.ROOT / "scripts"), "2118"],
                       capture_output=True, text=True, encoding="utf-8", check=False,
                       stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    frei, grund = json.loads(p.stdout)
    assert not frei
    assert grund.startswith("Praxis-Lauf: keine Marke; im Ticket-Ordner: "
                            "python scripts/praxis_lauf.py 2118")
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
    assert ("gh", "issue", "close", "2118", "--comment",
            "ja\n\n<!-- ks-sitzung ende-2118 -->") in welt.effects


def test_4324_ordnerlos_mit_pr_ohne_marke_sperrt(welt, monkeypatch):
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = []  # welt.prs enthaelt einen gemergten Ticket-PR
    with pytest.raises(ot.Abbruch, match="keine Marke"):
        ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert welt.state == "OPEN" and welt.effects == []


def test_4324_ordnerlos_rote_marke_ohne_pr_sperrt(welt, monkeypatch):
    _ordnerlos(welt, monkeypatch)
    welt.kommentare = [kommentar("ROT")]
    welt.prs = []
    with pytest.raises(ot.Abbruch, match="Marke rot"):
        ot.ohne_ordner_beenden(welt, "2118", "ja", False)
    assert welt.state == "OPEN" and welt.effects == []


def test_4324_ordner_weg_ohne_marke_sperrt_weiter(welt):
    # Ohne `ohne_ordner` bleibt das Tor auch ohne PR und ohne Marke zu.
    welt.kommentare = []
    welt.prs = []
    frei, grund = ot.praxis_freigabe(welt, "2118")
    assert not frei and "keine Marke" in grund
    assert not any(c[:3] == ("gh", "pr", "list") for c in welt.calls)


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
