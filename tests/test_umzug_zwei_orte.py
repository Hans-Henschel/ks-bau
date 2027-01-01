"""Ticket-Ordner, Papier-Ordner und Grundkopien am alten und am neuen Ort.

Testgrenze: faengt falsche Ableitung, Verwechslung alt/neu und stilles Umschalten; faengt nicht das
Verhalten der Orca-App, andere Rechner und alte Programm-Fassungen. Alles in tmp_path mit gesetztem
KS_SYSTEM_ORT.
"""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import set_schalter
from tests.test_wurzeln_ticket_papier import git, repo

# Die Skripte importieren `wurzeln` unter diesem Namen; dieselbe Modul-Instanz pruefen.
import herzschlag as hz
import orca_ticket as ot
import ticket_sitzung as ts
import wurzeln as w


@pytest.fixture
def welt(tmp_path, monkeypatch):
    for namen in (w.ENV_PAPIER_ROOT, w.ENV_STATE_ROOT, w.ENV_WORKSPACE_ROOT, w.ENV_ARBEITSORDNER_DACH,
                  w.ENV_FREMD_ORDNER, w.ENV_SYSTEM_ORT):
        for name in namen:
            monkeypatch.delenv(name, raising=False)
    ort = tmp_path.resolve()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    alt_dach = ort / "Bau_System.worktrees"
    ablage = ort / "Bau_System.fremd"
    alt_dach.mkdir()
    ablage.mkdir()
    return SimpleNamespace(ort=ort, dach=alt_dach, ablage=ablage)


def schalter(welt, projekt, inhalt="neu"):
    datei = welt.ort / "_betrieb" / "umzug" / (projekt + ".json")
    datei.parent.mkdir(parents=True, exist_ok=True)
    if inhalt in ("neu", "alt"):
        inhalt = json.dumps({"version": 1, "projekt": projekt, "neue_ordner": inhalt})
    datei.write_text(inhalt, encoding="utf-8")
    return datei


def ordner(*teile):
    pfad = Path(*teile)
    pfad.mkdir(parents=True, exist_ok=True)
    return pfad


def gleich(a, b):
    return ot.norm(a) == ot.norm(b)


def args(worktrees_dir=None):
    return SimpleNamespace(worktrees_dir=worktrees_dir)


@pytest.mark.parametrize("inhalt", [
    "kein json", "[]",
    '{"version": 2, "projekt": "ks-bau", "neue_ordner": "neu"}',
    '{"version": true, "projekt": "ks-bau", "neue_ordner": "neu"}',
    '{"version": 1, "projekt": "kalter-stern", "neue_ordner": "neu"}',
    '{"version": 1, "projekt": "ks-bau", "neue_ordner": "vielleicht"}',
])
def test_schalter_eintrag_fehlt_gueltig_kaputt(welt, inhalt):
    assert w.umzug_aktiv("ks-bau") is False
    schalter(welt, "ks-bau", "neu")
    assert w.umzug_aktiv("ks-bau") is True
    assert w.umzug_aktiv("kalter-stern") is False
    schalter(welt, "ks-bau", "alt")                      # nicht zwischengespeichert
    assert w.umzug_aktiv("ks-bau") is False
    datei = schalter(welt, "ks-bau", inhalt)
    with pytest.raises(w.WurzelFehler) as fehler:
        w.umzug_aktiv("ks-bau")
    assert datei.name in str(fehler.value)


def test_ohne_ort_einstellung_und_mit_abweichender_variable_nur_alter_ort(welt, monkeypatch):
    ordner(welt.ort, "ks-bau", "7")
    ordner(welt.ort, "kalter-stern", "7")
    fremd_basis = ordner(welt.ort, "probe", "basis")
    ordner(fremd_basis, "7")
    assert w.ticket_orte("ks-bau", "7", str(fremd_basis))[1] is None
    assert w.ticket_orte("kalter-stern", "7", str(fremd_basis))[1] is None
    assert w.ticket_orte("ks-bau", "7", str(welt.dach / "Bau_System"))[1] is None       # Unterordner: kein neuer Ort
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(fremd_basis))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(fremd_basis))
    assert gleich(ts._code_ordner(args(), "7"), fremd_basis / "7")
    assert gleich(ts.papier_pfad("7"), fremd_basis / "kalter-stern" / "7")
    monkeypatch.delenv("KS_TICKET_WORKTREES")
    monkeypatch.delenv("KS_SYSTEM_ORT")
    assert w.neues_dach("ks-bau") is None
    assert w.ticket_orte("ks-bau", "7", str(welt.dach))[1] is None
    assert w.umzug_aktiv("ks-bau") is False


def test_papier_an_beiden_orten_gefunden_doppelt_bricht_ab(welt):
    alt = welt.ablage / "kalter-stern" / "7"
    neu = welt.ort / "kalter-stern" / "7"
    assert gleich(ts.papier_pfad("7"), alt)
    schalter(welt, "kalter-stern")
    assert gleich(ts.papier_pfad("7"), neu)
    ordner(neu)
    schalter(welt, "kalter-stern", "alt")               # Rueckweg: Suche haengt nicht am Schalter
    assert gleich(ts.papier_pfad("7"), neu)
    ordner(alt)
    with pytest.raises(w.WurzelFehler) as fehler:
        ts.papier_pfad("7")
    text = str(fehler.value).replace("\\", "/")
    assert alt.as_posix() in text and neu.as_posix() in text
    assert ts.rolle_von_pfad("7", alt) == ts.rolle_von_pfad("7", neu) == "papier"
    assert ts.rolle_von_pfad("7", welt.ort / "ks-bau" / "7") == "werkstueck"


def test_ticket_ordner_suche_alt_neu_und_landebefehl(welt, monkeypatch):
    alt, neu = welt.dach / "7", welt.ort / "ks-bau" / "7"
    assert gleich(ts._landeordner_suchen(args(), "7"), alt)
    ordner(neu)
    assert gleich(ts._landeordner_suchen(args(), "7"), neu)
    assert ts._befehl(args(), "landen", "7") == "landen 7"
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(welt.dach))
    befehl = ts._befehl(args(), "landen", "7")
    assert gleich(befehl.split('"')[1], welt.ort / "ks-bau")
    assert gleich(ts._code_ordner(args(str(welt.dach)), "7"), alt)     # ausdruecklich: keine zweite Suche
    eintraege = [{"nr": "7", "marken": [], "ebene": 2, "vorschlag": "-", "blocker": "-",
                  "zustand": "CLOSED"}]
    assert ts._angebote_sammeln(eintraege, welt.dach) == {ts.ANGEBOT_ABRAEUMEN: ["7"]}
    assert ts._angebote_sammeln(eintraege, welt.dach, allein=True) == {}
    ordner(alt)
    with pytest.raises(w.WurzelFehler):
        ts._landeordner_suchen(args(), "7")
    assert ts.main(["landen", "7"]) == 2


def test_grundkopie_nach_umbenennen_gefunden(welt):
    alt_haupt, neu_haupt = welt.ort / "Bau_System", welt.ort / "kalter-stern" / "_haupt"
    alt_klon, neu_klon = welt.ablage / "ks-bau" / "_haupt", welt.ort / "ks-bau" / "_haupt"
    assert gleich(w.hauptordner_ort(), alt_haupt)
    assert gleich(ts.grundkopie_von("ks-bau"), alt_klon)
    ordner(neu_haupt, ".git")                            # Grundkopie zaehlt nur als Klon
    ordner(neu_klon, ".git")
    assert gleich(w.hauptordner_ort(), neu_haupt)
    assert gleich(ts.grundkopie_von("kalter-stern"), neu_haupt)
    assert gleich(ts.grundkopie_von("ks-bau"), neu_klon)
    orte = w.systemorte()
    assert gleich(orte.arbeitsordner_dach, welt.dach)
    assert gleich(orte.fremd_ordner, welt.ablage)
    assert gleich(ts.grundkopie_von("anderes"), welt.ablage / "anderes" / "_haupt")


def test_grundkopie_leerer_rest_und_zwei_klone(welt):
    paare = [(welt.ablage / "ks-bau" / "_haupt", welt.ort / "ks-bau" / "_haupt",
              lambda: ts.grundkopie_von("ks-bau")),
             (welt.ort / "Bau_System", welt.ort / "kalter-stern" / "_haupt", w.hauptordner_ort)]
    for alt, neu, suchen in paare:
        ordner(neu, ".git")
        ordner(alt)                                       # leerer Rest am alten Pfad
        assert gleich(suchen(), neu)
        ordner(alt, ".git")                               # zwei echte Klone: es gilt der alte
        assert gleich(suchen(), alt)


def test_nicht_lesbarer_ort_ist_kein_fehlender_ort(welt, monkeypatch):
    faelle = [(welt.ort / "ks-bau" / "7", lambda: w.ticket_ordner("ks-bau", "7", str(welt.dach))),
              (welt.ort / "_betrieb" / "umzug" / "ks-bau.json", lambda: w.umzug_aktiv("ks-bau"))]
    for gesperrt, suchen in faelle:
        with monkeypatch.context() as mp:
            sperren(mp, [gesperrt])
            with pytest.raises(w.WurzelFehler) as fehler:
                suchen()
        assert gesperrt.name in str(fehler.value)
    # Grundkopie: kein Fehler, es gilt der alte Pfad.
    ordner(welt.ort, "ks-bau", "_haupt", ".git")
    with monkeypatch.context() as mp:
        sperren(mp, [welt.ort / "ks-bau" / "_haupt" / ".git"])
        assert gleich(ts.grundkopie_von("ks-bau"), welt.ablage / "ks-bau" / "_haupt")


def test_ruhen_und_ende_ohne_papier_ordner_lesen_keinen_schalter(welt):
    haupt = repo(welt.ort / "Bau_System")
    klon = repo(welt.ablage / "ks-bau" / "_haupt")
    for r in (haupt, klon):
        git(r, "remote", "add", "origin", str(r))
    alt, neu = welt.ablage / "kalter-stern" / "7", welt.ort / "kalter-stern" / "7"
    naht = ot.Naht()
    for inhalt in ("kaputt", "neu"):                      # kaputter wie umgestellter Schalter
        schalter(welt, "kalter-stern", inhalt)
        assert gleich(naht.papier_soll("7"), alt)
        papier = ot._ruhe_seiten(naht, "7", None)[0]
        assert papier.ordner is None and gleich(papier.soll, alt)
        assert ts.weg_von("7") is None
    # Git fuehrt den Ordner am neuen Ort noch, auf der Platte fehlt er.
    git(haupt, "worktree", "add", "-b", "ticket/7-x", str(neu))
    shutil.rmtree(neu)
    for inhalt in ("kaputt", "alt"):
        schalter(welt, "kalter-stern", inhalt)
        assert gleich(naht.papier_soll("7"), neu)
        papier = ot._ruhe_seiten(naht, "7", ot.Ziel(neu, "ticket/7-x"))[0]
        assert papier.ordner is None and gleich(papier.soll, neu)


@pytest.mark.schwer(warum_nicht_leichter="ruhen und ende sind nur an echten Git-Baeumen belegt",
                    zustaendig="W-KSBAU-6")
@pytest.mark.parametrize("befehl", ["ruhen", "ende", "sammel"])
def test_raeumen_bricht_bei_losem_rest_am_anderen_ort_ab(welt, monkeypatch, capsys, befehl):
    from scripts import orca_ticket as sot
    from tests.test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
    from tests.test_orca_ticket_ruhen import handgriffe_abfangen, ruhen_lauf
    from tests.test_wksbau6_b7_u3 import KWelt
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(welt.ablage))
    code, papier = welt.dach / NR, welt.ablage / "kalter-stern" / NR
    rest = ordner(welt.ort, "ks-bau", NR)
    handgriffe_abfangen(monkeypatch)
    welt_git = KWelt(welt.ort / "welt", monkeypatch)
    for repo_dir, quelle, ziel in ((welt_git.klon, welt_git.code, code),
                                   (welt_git.haupt, welt_git.target, papier)):
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _git(repo_dir, "worktree", "move", str(quelle), str(ziel))
    welt_git.code, welt_git.target = code, papier
    monkeypatch.setattr(welt_git, "werkstuecke", ts._werkstuecke)
    if befehl == "ruhen":
        rc, text = ruhen_lauf(welt_git, capsys)
        assert rc != 0, text
    else:
        landen(welt_git, monkeypatch)
        argv = (["ende", "--ticket", NR, "--hans-wort", "ja"] if befehl == "ende"
                else ["ende", "--alle-pruefen"])
        rc = sot.main(argv, naht=welt_git)
        erfasst = capsys.readouterr()
        text = erfasst.out + erfasst.err
        assert rc == (1 if befehl == "ende" else 0), text
    assert str(code) in text and str(rest) in text, text
    assert code.is_dir() and papier.is_dir() and rest.is_dir()
    assert _git(welt_git.klon, "branch", "--list", ZWEIG)


def test_kennung_aus_neuem_ordner_nicht_aus_haupt_oder_papier(welt):
    assert set_schalter.ticket_kennung_aus_cwd(str(ordner(welt.ort, "ks-bau", "7"))) == "ticket-7"
    assert set_schalter.ticket_kennung_aus_cwd(str(ordner(welt.ort, "ks-bau", "_haupt"))) is None
    assert set_schalter.ticket_kennung_aus_cwd(str(ordner(welt.ort, "kalter-stern", "7"))) is None


def test_werkstuecke_neues_papier_ja_code_ordner_nie(welt):
    ordner(welt.ort, "ks-bau", "7")
    neu = ordner(welt.ort, "kalter-stern", "7")
    fremd = ordner(welt.ablage, "spiel", "7")
    funde = ts._werkstuecke("7")
    assert sorted(ot.norm(p) for p in funde) == sorted(ot.norm(p) for p in (neu, fremd))


def test_unter_ticket_kind_am_anderen_ort_bleibt_stehen(welt):
    steuer = {"repoId": "a", "path": str(welt.dach / "7"), "branch": "refs/heads/ticket/7-x"}
    kind = {"repoId": "b", "path": str(welt.ort / "ks-bau" / "8"), "branch": "refs/heads/ticket/8-y"}
    basis = lambda: welt.dach
    assert ot.unter_ticket_kind(kind, steuer, welt.ablage, basis) is True
    assert ot.unter_ticket_kind(steuer, kind, welt.ablage, basis) is True
    papier = dict(kind, path=str(welt.ort / "kalter-stern" / "8"))
    assert ot.unter_ticket_kind(papier, steuer, welt.ablage, basis) is False
    unter_ablage = dict(kind, path=str(welt.ablage / "kalter-stern" / "8"))
    assert ot.unter_ticket_kind(unter_ablage, steuer, welt.ablage, basis) is False
    fremde_basis = lambda: welt.ort / "probe"
    assert ot.unter_ticket_kind(kind, steuer, welt.ablage, fremde_basis) is False


def test_eltern_ordner_an_beiden_orten(welt):
    neu = {"id": "n", "path": str(welt.ort / "ks-bau" / "5"), "repoId": "r", "hostId": "local",
           "branch": "refs/heads/ticket/5-x"}
    alt = dict(neu, id="a", path=str(welt.dach / "5"))
    assert ot.github_eltern_ordner(5, [], welt.dach) is None
    ordner(neu["path"])
    assert ot.github_eltern_ordner(5, [neu], welt.dach) == "id:n"
    with pytest.raises(ot.Abbruch):                                  # steht ohne Orca-Eintrag
        ot.github_eltern_ordner(5, [], welt.dach)
    # V7: neues Verhalten laut Plan B'8 (P-B'8-6): der Rest ohne Ordner zaehlt nicht gegen den lebenden Eintrag.
    assert ot.github_eltern_ordner(5, [alt, neu], welt.dach) == "id:n"
    ordner(alt["path"])
    with pytest.raises(ot.Abbruch) as fehler:
        ot.github_eltern_ordner(5, [alt, neu], welt.dach)
    assert "beiden Orten" in str(fehler.value)
    Path(neu["path"]).rmdir()
    assert ot.github_eltern_ordner(5, [alt], welt.dach) == "id:a"


def test_eltern_rest_ohne_lebenden_eintrag_bricht_ab(welt):
    for pfad in (welt.dach / "5", welt.ort / "ks-bau" / "5"):        # alter und neuer Ort, je ohne Ordner
        rest = {"id": "x", "path": str(pfad), "repoId": "r", "hostId": "local",
                "branch": "refs/heads/ticket/5-x"}
        with pytest.raises(ot.Abbruch) as fehler:
            ot.github_eltern_ordner(5, [rest], welt.dach)
        assert str(pfad) in str(fehler.value)


def test_start_orts_vergleich_neu_und_bestand(welt):
    alt, neu = welt.dach / "7", welt.ort / "ks-bau" / "7"
    assert gleich(ot.soll_ordner("7", "ks-bau", welt.dach), alt)
    schalter(welt, "ks-bau")
    assert gleich(ot.soll_ordner("7", "ks-bau", welt.dach), neu)
    assert gleich(ot.soll_ordner("7", "alt", welt.dach), alt)
    assert ot.ort_falsch(neu, "7", welt.dach, neu) is False
    assert ot.ort_falsch(alt, "7", welt.dach, neu) is True          # neu angelegt: nur der Soll-Ort
    assert ot.ort_falsch(alt, "7", welt.dach, None) is False        # Bestand: beide Orte
    assert ot.ort_falsch(neu, "7", welt.dach, None) is False
    assert ot.ort_falsch(welt.ort / "woanders" / "7", "7", welt.dach, None) is True
    schalter(welt, "ks-bau", "kaputt")
    with pytest.raises(ot.Abbruch):
        ot.soll_ordner("7", "ks-bau", welt.dach)


def test_umbenannte_grundkopie_ohne_ort_einstellung(welt, monkeypatch):
    monkeypatch.delenv("KS_SYSTEM_ORT")
    monkeypatch.setattr(w, "_BAU_SYSTEM_MAIN_ROOT", (welt.ort / "kalter-stern" / "_haupt").as_posix())
    orte = w.systemorte()
    assert gleich(orte.system_ort, welt.ort)
    assert gleich(orte.arbeitsordner_dach, welt.dach)
    assert gleich(orte.fremd_ordner, welt.ablage)
    assert gleich(orte.hauptordner, welt.ort / "kalter-stern" / "_haupt")
    # Ein Klon unter der Ablage heisst nur gleich: dort bleibt die Ableitung wie bisher.
    klon = (welt.ablage / "kalter-stern" / "_haupt").as_posix()
    monkeypatch.setattr(w, "_BAU_SYSTEM_MAIN_ROOT", klon)
    assert gleich(w.systemorte().arbeitsordner_dach, klon + ".worktrees")


def auf_welt_am_ort(welt, monkeypatch, name="aufwelt"):
    """`auf`-Attrappe aus tests/test_orca_ticket.py, Code- und Papier-Daecher unter dem Ort."""
    from tests.test_orca_ticket import FakeB2Auf
    fake = FakeB2Auf(ordner(welt.ort, name), monkeypatch)
    fake.basis_dir = welt.dach
    fake.ablage = welt.ablage
    fake.klon = welt.ablage / "ks-bau" / "_haupt"
    ordner(fake.klon, ".git")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(welt.ablage))
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    return fake


def wirkungen(fake):
    return [e for e in fake.log if e[0] in ("ticket", "marke", "auftrag")
            or e[1:3] in (("worktree", "create"), ("agent", "launch"))]


@pytest.mark.parametrize("fall", ["registriert_alt", "registriert_neu", "rest_alt", "rest_neu"])
def test_auf_bei_ordner_an_beiden_orten_bricht_ab(welt, monkeypatch, capsys, fall):
    from scripts import orca_ticket as sot
    fake = auf_welt_am_ort(welt, monkeypatch)
    art, seite = fall.split("_")
    if art == "registriert":                    # ein Ordner bei Git gefuehrt, am anderen Ort ein loser Rest
        alt, neu = ordner(welt.dach, "2700"), ordner(welt.ort, "ks-bau", "2700")
        eigener = alt if seite == "alt" else neu
        fake.ziele = [(eigener, fake.zweig)]
        fake.herkunft[eigener] = "https://github.com/o/ks-bau.git"
        assert sot.main(["auf", "2700"], naht=fake) == 1
        err = capsys.readouterr().err
        assert str(alt) in err and str(neu) in err
        assert wirkungen(fake) == []
        return
    if seite == "alt":                          # Rest am alten Ort, der Schalter legt neu an
        schalter(welt, "ks-bau")
        rest = ordner(welt.dach, "2701")
    else:
        rest = ordner(welt.ort, "ks-bau", "2701")
    assert sot.main(["auf", "--titel", "Neu", "--eigenstaendig"], naht=fake) == 1
    err = capsys.readouterr().err
    assert str(rest) in err and "Ticket #2701 angelegt, Ordner nicht" in err
    assert not [e for e in wirkungen(fake) if e[0] != "ticket"]
    assert rest.is_dir() and not (welt.ort / "ks-bau" / "2701" / "Auftrag.md").exists()


def landen(welt_git, mp):
    """Beide Seiten gelandet: Zweig in main, Praxis-Marke und gemergter Antrag je Repo."""
    from tests.test_orca_ticket_4467_beispiele import ZWEIG, _git
    for pfad in (welt_git.target, welt_git.code):
        _git(pfad, "push", "-q", "origin", "HEAD:main")
    koepfe = {"code": welt_git.code_kopf, "papier": welt_git.kopf}
    for art, kopf in koepfe.items():
        welt_git.kommentare.append({"body": "PRAXIS-LAUF GRUEN commit=%s datum=2026-12-04 art=%s"
                                    % (kopf, art), "createdAt": "2099-01-02T00:00:00Z"})
    gh_alt = welt_git.gh

    def gh(*args):
        if args[:2] != ("pr", "list"):
            return gh_alt(*args)
        code_seite = "--repo" in args and args[args.index("--repo") + 1].endswith("/ks-bau")
        return json.dumps([{"headRefName": ZWEIG, "mergedAt": "2099-01-01T00:00:00Z",
                            "mergeCommit": {"oid": koepfe["code" if code_seite else "papier"]}}])

    mp.setattr(welt_git, "gh", gh)


@pytest.mark.schwer(warum_nicht_leichter="ruhen und ende sind nur an echten Git-Baeumen belegt",
                    zustaendig="W-KSBAU-6")
@pytest.mark.parametrize("befehl", ["ruhen", "ende"])
@pytest.mark.parametrize("lage", ["alt", "neu"])
def test_ruhen_ende_und_auf_an_beiden_orten(welt, monkeypatch, capsys, lage, befehl):
    from scripts import orca_ticket as sot
    from tests.test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
    from tests.test_orca_ticket_ruhen import handgriffe_abfangen, ruhen_lauf
    from tests.test_wksbau6_b7_u3 import KWelt
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(welt.ablage))
    orte = {"alt": (welt.dach / NR, welt.ablage / "kalter-stern" / NR),
            "neu": (welt.ort / "ks-bau" / NR, welt.ort / "kalter-stern" / NR)}
    code, papier = orte[lage]
    anderer = orte["neu" if lage == "alt" else "alt"]
    nachbarn = [ordner(p.parent, "9999") for p in anderer]

    with monkeypatch.context() as mp:
        handgriffe_abfangen(mp)
        welt_git = KWelt(welt.ort / "welt", mp)
        for repo_dir, quelle, ziel in ((welt_git.klon, welt_git.code, code),
                                       (welt_git.haupt, welt_git.target, papier)):
            ziel.parent.mkdir(parents=True, exist_ok=True)
            _git(repo_dir, "worktree", "move", str(quelle), str(ziel))
        welt_git.code, welt_git.target = code, papier
        mp.setattr(welt_git, "werkstuecke", ts._werkstuecke)        # echte Platten-Suche beider Orte
        if befehl == "ruhen":
            rc, text = ruhen_lauf(welt_git, capsys)
        else:
            landen(welt_git, mp)
            rc = sot.main(["ende", "--ticket", NR, "--hans-wort", "ja"], naht=welt_git)
            erfasst = capsys.readouterr()
            text = erfasst.out + erfasst.err
    assert rc == 0, text
    assert not code.exists() and not papier.exists()
    assert all(p.is_dir() for p in nachbarn)
    assert not _git(welt_git.klon, "branch", "--list", ZWEIG)

    schalter(welt, "ks-bau")
    schalter(welt, "kalter-stern")
    fake = auf_welt_am_ort(welt, monkeypatch)
    fake.issue = dict(fake.issue, number=NR)
    fake.zweig = "ticket/%s-neuer-bau-test" % NR
    fake.create_ort = welt.ort / "ks-bau" / NR
    assert sot.main(["auf", NR], naht=fake) == 0, capsys.readouterr().err
    assert (welt.ort / "ks-bau" / NR / "Auftrag.md").is_file()
    assert (welt.ort / "kalter-stern" / NR).is_dir()
    assert not (welt.dach / NR).exists() and not (welt.ablage / "kalter-stern" / NR).exists()
    assert all(p.is_dir() for p in nachbarn)


@pytest.mark.parametrize("klon_teile", [("Bau_System",), ("kalter-stern", "_haupt")])
def test_fern_ticket_und_klon_filter_beide_formen(welt, klon_teile):
    klon = str(welt.ort.joinpath(*klon_teile))

    def eintrag(pfad):
        return {"branch": "refs/heads/ticket/7-x", "path": str(pfad), "hostId": "local"}

    ist = ot.TicketOrdnerSuche.ist_fern_ticket
    assert ist(eintrag(welt.ort / "ks-bau" / "7"), 7, klon)
    assert ist(eintrag(Path(klon + ".worktrees") / "7"), 7, klon)
    assert ist(eintrag(welt.dach / "7"), 7, klon)
    assert not ist(eintrag(welt.ort / "ks-bau" / "tief" / "7"), 7, klon)
    assert not ist(eintrag(welt.ort / "kalter-stern" / "7"), 7, klon)
    identitaet = {"canonicalKey": ot.KS_KENNUNG}
    repos = [{"id": "1", "path": klon, "gitRemoteIdentity": identitaet},
             {"id": "2", "path": str(welt.ort / "kalter-stern" / "7"), "gitRemoteIdentity": identitaet}]
    naht = SimpleNamespace(orca=lambda *a, **k: {"repos": repos})
    assert ot.klon_pfad(naht, "probe-rechner-ohne-daten") == klon


def sperren(monkeypatch, gesperrt):
    """Zugriffsfehler an der Betriebssystem-Grenze: `lstat` und `stat` scheitern fuer die Pfade und darunter."""
    def form(pfad):
        return os.path.normcase(os.path.normpath(str(pfad)))

    ziele = [form(p) for p in gesperrt]
    for name in ("lstat", "stat"):
        def zugriff(pfad, *a, echt=getattr(os, name), **k):
            if any(form(pfad) == z or form(pfad).startswith(z + os.sep) for z in ziele):
                raise PermissionError(13, "verweigert", str(pfad))
            return echt(pfad, *a, **k)
        monkeypatch.setattr(os, name, zugriff)


@pytest.mark.parametrize("fall", ["nummer", "titel"])
def test_auf_unlesbarer_rest_am_anderen_ort_legt_nichts_an(welt, monkeypatch, capsys, fall):
    from scripts import orca_ticket as sot
    fake = auf_welt_am_ort(welt, monkeypatch)
    nr = "2700" if fall == "nummer" else "2701"
    rest = welt.ort / "ks-bau" / nr                      # anderer Ort: neu entstuende der Ordner am alten
    argv = ["auf", nr] if fall == "nummer" else ["auf", "--titel", "Neu", "--eigenstaendig"]
    with monkeypatch.context() as mp:
        sperren(mp, [rest])
        assert sot.main(argv, naht=fake) == 1
    err = capsys.readouterr().err.replace("\\", "/")
    assert "ABBRUCH:" in err and rest.as_posix() in err
    erlaubt = () if fall == "nummer" else ("ticket",)
    assert not [e for e in wirkungen(fake) if e[0] not in erlaubt]
    if fall == "titel":
        assert "Ticket #2701 angelegt, Ordner nicht" in err
    assert not (welt.dach / nr).exists()


def test_eigene_orte_fragen_keine_echte_grundkopie_ab(welt, monkeypatch):
    haupt = ordner(welt.ort, "probe", "haupt")
    dach = ordner(welt.ort, "probe", "dach")
    fremd = ordner(welt.ort, "probe", "fremd")
    sperren(monkeypatch, [welt.ort / "Bau_System" / ".git", welt.ort / "kalter-stern" / "_haupt" / ".git"])
    orte = w.systemorte(hauptordner=str(haupt), arbeitsordner_dach=str(dach), fremd_ordner=str(fremd))
    assert gleich(orte.hauptordner, haupt)
    assert gleich(w.hauptordner_ort(hauptordner=str(haupt)), haupt)
    monkeypatch.setenv("KS_MAIN_ROOT", str(haupt))
    assert gleich(w.hauptordner_ort(), haupt)
    assert gleich(w.systemorte().hauptordner, haupt)
    monkeypatch.delenv("KS_MAIN_ROOT")
    assert gleich(w.hauptordner_ort(), welt.ort / "Bau_System")     # ohne eigenen Wert: alter Pfad


def test_eigene_basis_im_ticket_ordner_liest_neuen_ort_nicht(welt, monkeypatch):
    ordner(welt.ort, "ks-bau", "7")                       # echte Ordner am neuen Ort
    ordner(welt.ort, "kalter-stern", "7")

    def echt(pfad):
        return os.path.normcase(os.path.realpath(pfad))

    for teile in (("7",), ("7", "_runtime", "probe", "haupt.worktrees"), ("8", "klon"), ("Repo",), ("Repo", "tiefer")):
        basis, ablage = ordner(welt.dach, *teile), ordner(welt.ablage, *teile)
        assert gleich(w.ticket_ordner("ks-bau", "7", str(basis)), basis / "7"), teile
        assert gleich(w.ticket_ordner("kalter-stern", "7", str(ablage)), ablage / "kalter-stern" / "7"), teile
        monkeypatch.setenv("KS_WORKTREES_ROOT", str(basis))
        assert [echt(d) for d in hz._ticket_daecher()] == [echt(basis)], teile
    assert w.ticket_orte("ks-bau", "7", str(welt.dach))[1] is not None          # nur das Dach selbst
    assert w.ticket_orte("kalter-stern", "7", str(welt.ablage))[1] is not None
    monkeypatch.setenv("KS_WORKTREES_ROOT", str(welt.dach))
    assert [echt(d) for d in hz._ticket_daecher()][1:] == [echt(welt.ort / "ks-bau")]
