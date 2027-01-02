"""#6506 (W-AUFTRITT-2): das Code-Repo gilt unter `ks-bau` und unter `bothends`.

Faengt: alter Name als einziger erlaubter Name, stille leere PR-Suche, mehrfache Namensabfrage je Prozess.
Faengt nicht: echtes GitHub-Verhalten nach dem Umbenennen (Messung in W-AUFTRITT-3).
Ersetzt sind nur die Systemgrenzen gh, git und Orca.
"""
import datetime
import json
from types import SimpleNamespace

import pytest
from scripts import annahme_zeile as az
from scripts import code_bild as cb
from scripts import ks_ort_abgleich as ab
from scripts import orca_ticket as ot
from scripts import schlank_messung as sm
from scripts import weck_warten as ww

ts = ot.Naht().legacy          # dieselbe ticket_sitzung wie in orca_ticket
wurzeln = ot.wurzeln
ALT, NEU = "Hans-Henschel/ks-bau", "Hans-Henschel/bothends"
BEIDE = (ALT, NEU)


def _vergessen():
    for modul in (wurzeln, sm.wurzeln, ww.wurzeln):
        getattr(modul, "_REPO_GEMERKT", {}).clear()


@pytest.fixture(autouse=True)
def namen_vergessen():
    _vergessen()
    yield
    _vergessen()


def _klon(tmp_path):
    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    return klon


def _git_origin(adresse):
    return lambda pfad, *args: (0, adresse)


def test_loesch_schutz_greift_unter_bothends(tmp_path):
    klon = _klon(tmp_path)
    git = _git_origin("https://github.com/%s.git" % NEU)
    assert wurzeln.ist_werkzeug_klon(klon, git)
    with pytest.raises(wurzeln.WurzelFehler, match="Loesch-Schutz"):
        wurzeln.loesch_schutz(klon, env={}, git=git)
    assert not wurzeln.ist_werkzeug_klon(klon, _git_origin("https://github.com/Hans-Henschel/anderes.git"))


@pytest.mark.parametrize("repo", BEIDE)
def test_herkunft_nimmt_beide_namen(repo, tmp_path, monkeypatch, capsys):
    for adresse in ("https://github.com/%s.git" % repo, "git@github.com:%s.git" % repo):
        assert ts._weg_herkunft(adresse) == "ks-bau"
        for erwartet in BEIDE:
            ot._herkunft_pruefen(_Git(adresse), "haupt", erwartet)
    for fremd in ("https://github.com/anderer/%s.git" % repo.split("/")[1],
                  "https://fremd.example/%s.git" % repo, "https://github.com/%s-x.git" % repo):
        with pytest.raises(ot.Abbruch, match="Herkunft nicht"):
            ot._herkunft_pruefen(_Git(fremd), "haupt", ALT)
    assert ts._weg_herkunft("https://github.com/Hans-Henschel/anderes.git") is None
    assert wurzeln.repo_passt(repo.upper(), ALT)
    assert not wurzeln.repo_passt("anderer/" + repo.split("/")[1], ALT)

    # einordnung: der origin-Vergleich laesst beide Namen bis zum Status durch.
    kopf, posts = "a" * 40, []

    def gh(*args):
        if args[:2] == ("pr", "view"):
            return json.dumps({"headRefOid": kopf, "headRefName": "ticket/6506-x", "body": "",
                               "state": "OPEN", "isCrossRepository": False})
        posts.append(args)
        return ""

    def git(*args, **kwargs):
        aus = {("rev-parse", "--show-toplevel"): str(tmp_path), ("rev-parse", "HEAD"): kopf,
               ("remote", "get-url", "origin"): "https://github.com/%s.git" % repo}
        return SimpleNamespace(stdout=aus.get(args, ""), returncode=0)

    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(ts, "git", git)
    monkeypatch.setattr(ts, "_uncommittet", lambda ordner: [])
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: [])
    monkeypatch.setattr(ts, "_audit_funde_maengel", lambda *a: [])
    rc = ts.cmd_einordnung(SimpleNamespace(nr="6506", pr="1", ordner=str(tmp_path)))
    assert rc == 0, capsys.readouterr().err
    assert len(posts) == 1

    # installierte Kopie: die Vorgabe gilt unter beiden Namen, eine gesetzte Adresse bleibt exakt.
    kopie = tmp_path / "kopie"
    (kopie / ".git").mkdir(parents=True)

    def git_lauf(args, ordner, **kwargs):
        aus = {"--show-toplevel": str(kopie), "--get-all": "https://github.com/%s.git" % repo,
               "--quiet": "refs/heads/main", "--verify": "a" * 40}
        return SimpleNamespace(returncode=0, stdout=next(w for k, w in aus.items() if k in args))

    monkeypatch.setattr(ab.og, "git_lauf", git_lauf)
    plan = ab.Plan()
    assert ab.installierte_pruefen(plan, str(kopie))[0] == "passt"
    plan.install_url = "https://github.com/anderer/eigenes.git"
    assert ab.installierte_pruefen(plan, str(kopie))[0] == "abweichung"


class _Git:
    def __init__(self, adresse):
        self.adresse = adresse

    def git(self, *args, **kwargs):
        return SimpleNamespace(stdout=self.adresse)


class _Orca:
    def __init__(self, *namen):
        self.repos = [{"id": n, "path": "D:/test/" + n,
                       "gitRemoteIdentity": {"canonicalKey": "github.com/Hans-Henschel/" + n}} for n in namen]

    def orca(self, *args, **kwargs):
        assert args[:2] == ("repo", "list"), args
        return {"repos": self.repos}


@pytest.mark.parametrize("name", ["ks-bau", "bothends"])
def test_fernstart_findet_klon_unter_beiden_namen(name, monkeypatch):
    monkeypatch.setattr(ot, "lade_rechner", lambda: {})
    assert ot.fern_code_klon(_Orca(name), "ziel", "6506", []) == ("D:/test/" + name, "ks-bau")
    ordner = [{"path": "D:/t.worktrees/6506", "repoId": name, "hostId": "local",
               "branch": "refs/heads/ticket/6506-x"}]
    assert ot.fern_code_klon(_Orca(name), "ziel", "6506", ordner) == ("D:/test/" + name, "ks-bau")
    with pytest.raises(ot.Abbruch, match="nicht eindeutig"):
        ot.fern_code_klon(_Orca("ks-bau", "bothends"), "ziel", "6506", [])
    with pytest.raises(ot.Abbruch, match="fehlt oder ist in Orca nicht angemeldet"):
        ot.fern_code_klon(_Orca("anderes"), "ziel", "6506", [])


class _Gh:
    """gh-Grenze: Namensabfrage und PR-Liste; `ansicht` ist die Antwort auf `repo view`."""

    def __init__(self, ansicht=None):
        self.ansicht = json.dumps({"nameWithOwner": NEU}) if ansicht is None else ansicht
        self.aufrufe = []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ("repo", "view"):
            if isinstance(self.ansicht, Exception):
                raise self.ansicht
            return self.ansicht
        if args[:2] == ("issue", "view"):
            return json.dumps({"createdAt": "2027-01-01T00:00:00Z", "body": "", "comments": [], "title": "t"})
        assert args[:2] == ("pr", "list"), args
        return "[]"

    def ansichten(self):
        return [a for a in self.aufrufe if a[:2] == ("repo", "view")]

    def suchen(self):
        return [a for a in self.aufrufe if a[:2] == ("pr", "list")]


def _aufrufer(gh, monkeypatch, tmp_path):
    """{Name: (Aufruf, Fehlerart)} der fuenf PR-Sucher, alle ueber dieselbe gh-Attrappe."""
    naht = ot.Naht()
    monkeypatch.setattr(naht, "gh", gh)
    monkeypatch.setattr(az, "gh", lambda args: json.loads(gh(*args)))
    monkeypatch.setattr(ww, "_gh", lambda args: json.loads(gh(*args)))
    monkeypatch.setattr(cb, "gh_json", lambda root, *args: json.loads(gh(*args)))
    return {
        "orca": (lambda: ot._gemergte_ticket_prs(naht, 6506, ALT), ot.Abbruch),
        "annahme": (lambda: az.prs_holen(ALT, [6506], suchkopf=False), az.QuellenFehler),
        "weck": (lambda: ww._pr_liste(ALT, 6506, "--search", "head:ticket/6506-"), ValueError),
        "code_bild": (lambda: cb.marken_quellen(tmp_path, SimpleNamespace(nr=6506, plan=None), []),
                      cb.ZiehFehler),
        "schlank": (lambda: sm._pr_liste(lambda args: gh(*args), "merged:x", 5, "main", ALT), sm.MessFehler),
    }


@pytest.mark.parametrize("wer", ["orca", "annahme", "weck", "code_bild", "schlank"])
def test_pr_suche_nutzt_aktuellen_namen(wer, monkeypatch, tmp_path):
    gh = _Gh()
    lauf, _ = _aufrufer(gh, monkeypatch, tmp_path)[wer]
    lauf()
    lauf()
    assert len(gh.ansichten()) == 1
    assert len(gh.suchen()) == 2
    for suche in gh.suchen():
        assert suche[suche.index("--repo") + 1] == NEU


def test_pr_suche_ohne_repo_angabe_und_fremdes_repo(monkeypatch):
    gh = _Gh()
    naht = ot.Naht()
    monkeypatch.setattr(naht, "gh", gh)
    ot._gemergte_ticket_prs(naht, 6506)
    assert gh.ansichten() == [("repo", "view", "--json", "nameWithOwner")]
    assert gh.suchen()[0][-2:] == ("--repo", NEU)
    ot._gemergte_ticket_prs(naht, 6506, "Hans-Henschel/kalter-stern")
    assert len(gh.ansichten()) == 1
    assert gh.suchen()[1][-2:] == ("--repo", "Hans-Henschel/kalter-stern")


@pytest.mark.parametrize("wer", ["orca", "annahme", "weck", "code_bild", "schlank"])
@pytest.mark.parametrize("ansicht", ["", "{}", '{"nameWithOwner": ""}', '{"nameWithOwner": "ohne-eigentuemer"}', "[]"])
def test_name_nicht_abfragbar_bricht_laut_ab(wer, ansicht, monkeypatch, tmp_path):
    gh = _Gh(ansicht)
    lauf, fehler = _aufrufer(gh, monkeypatch, tmp_path)[wer]
    # Bei "" lesen diese Attrappen schon selbst und scheitern vor der Namensabfrage.
    erwartet = json.JSONDecodeError if ansicht == "" and wer in ("annahme", "code_bild") else fehler
    with pytest.raises(erwartet):
        lauf()
    assert not gh.suchen()
    gh.ansicht = json.dumps({"nameWithOwner": NEU})     # ein Fehler wird nicht gemerkt
    lauf()
    assert len(gh.ansichten()) == 2 and len(gh.suchen()) == 1


def test_herzschlag_takt_fragt_namen_neu(monkeypatch):
    """Faengt: ein langer Prozess behaelt den alten Namen ueber Takte, oder fragt je Takt mehrfach."""
    gh = _Gh(json.dumps({"nameWithOwner": ALT}))
    monkeypatch.setattr(ww, "_gh", lambda args: json.loads(gh(*args)))
    monkeypatch.setattr(ww, "_faellig", {})
    monkeypatch.setattr(ww, "_lesen_ab", 0.0)
    eintrag = {"wartend": "867", "art": "ticket", "repo": ALT, "nr": 6506, "eingetragen": ww._jetzt().isoformat(),
               "frist_bis": (ww._jetzt() + datetime.timedelta(hours=1)).isoformat(),
               "geweckt": None, "ausgang": None, "erkannt": None, "letzter_fehler": None}
    assert ww.ablage_zustand.aendere(ww.LISTE_NAME, lambda alt: {"e": eintrag})

    for takt, name in enumerate((ALT, NEU), start=1):
        gh.ansicht = json.dumps({"nameWithOwner": name})
        vorher = len(gh.suchen())
        ww._faellig.clear()  # die 300-s-Pause ist im Test vorbei
        ww.takt(gesperrt=lambda: False)
        assert len(gh.ansichten()) == takt
        suchen = gh.suchen()[vorher:]
        assert [s[s.index("--repo") + 1] for s in suchen] == [name, name]
    assert ww._lies()["e"]["letzter_fehler"] is None


def test_gh_fehler_geht_durch(monkeypatch, tmp_path):
    gh = _Gh(ot.Abbruch("gh repo view: Exit 1"))
    lauf, _ = _aufrufer(gh, monkeypatch, tmp_path)["orca"]
    with pytest.raises(ot.Abbruch, match="Exit 1"):
        lauf()
    assert not gh.suchen()
