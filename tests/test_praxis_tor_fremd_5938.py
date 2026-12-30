"""#5938: fehlender Landestand wird bewiesen, nicht als LEER erfunden.

V4: vorhandene _FakeTor-Systemgrenzen erweitert; der Tor-Entscheid bleibt echt.
V5: Lastprobe hier nicht lokal: Auftrag verlangt getrennte gezielte Laeufe;
die volle Reihe und Last bleiben bei CI/Auditor.
Faengt: Freigabe/Sperre, Repo und cwd je Seite. Faengt nicht: echtes gh,
Netz, Git-Objektdatenbank oder Raeumen.
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from test_wksbau6_b7_u3 import _FakeTor, _pr, CODE_REPO, PAPIER_REPO
import ticket_sitzung as ts

PROJEKT_REPO = PAPIER_REPO.rsplit("/", 1)[0] + "/spiel"


class _Welt(_FakeTor):
    def __init__(self, tmp_path, monkeypatch, *, projekt=True):
        super().__init__(tmp_path, monkeypatch)
        self.code_prs = []
        self.tor_status = ""
        self.papier_prs = [] if projekt else [_pr(self.zweig)]
        self.projekt_prs = [_pr(self.zweig)]
        self.marken = ["projekt:spiel"] if projekt else []
        self.kaputt = None
        self.head_vor = "0"
        self.papier_head = "0"
        self.marken_rc = {}
        self.marken_rc_papier = {}
        self.projekt_lokal = True
        self.projekt_lokal_rc = 0
        self.projekt_fern = None
        self.projekt_fern_rc = 0
        self.projekt_status = ""
        self.projekt_head = "0"
        self.praxis = [{"body": "PRAXIS-LAUF GRUEN commit=" + sha * 40 +
                        " datum=2026-12-04 art=" + art,
                        "createdAt": "2026-12-04T00:00:00Z"}
                       for art, sha in (("code", "a"), ("papier", "c"))]
        if projekt:
            self.werk.mkdir()
            (self.werk / ".git").write_text("gitdir: fake\n", encoding="utf-8")
            self.landung("PR/Landung: https://example.invalid/spiel/pull/1")

    def projekt(self, issue):
        return ts._issue_projekt(issue)

    def grundkopie_pfad(self, projekt):
        return self.haupt if projekt == "spiel" else super().grundkopie_pfad(projekt)

    def gh(self, *args):
        if args[:2] == ("issue", "view") and "labels" in args:
            self.calls.append(("gh", *args))
            return "unlesbar" if self.kaputt == "marken" else json.dumps(
                {"labels": [{"name": m} for m in self.marken]})
        if args[:2] == ("pr", "list") and args[args.index("--repo") + 1] == PROJEKT_REPO:
            self.calls.append(("gh", *args))
            return "unlesbar" if self.kaputt == "projekt-prs" else json.dumps(self.projekt_prs)
        return super().gh(*args)

    def git(self, *args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        if cwd in (self.target, self.papier_haupt):
            marken_rc = self.marken_rc if cwd == self.target else self.marken_rc_papier
            if args == ("rev-parse", "--git-dir", "origin/main^{commit}"):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout=str(cwd / ".git"), returncode=0)
            if args[:2] == ("cat-file", "-e"):
                assert args in [("cat-file", "-e", sha + "^{commit}")
                                for sha, rc in marken_rc.items() if rc == 128], args
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="", returncode=128)
            if args[:2] == ("merge-base", "--is-ancestor") and args[2] in ("a" * 40, "c" * 40):
                assert args[3] == "origin/main", args
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="", returncode=marken_rc.get(args[2], 0))
        if cwd == self.papier and args == ("rev-list", "--count", "origin/main..HEAD"):
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout=self.papier_head, returncode=0)
        if cwd == self.target:
            if args == ("rev-list", "--count", "origin/main..HEAD"):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout=self.head_vor, returncode=0)
        if cwd not in (self.haupt, self.werk):
            return super().git(*args, **kw)
        self.protokoll_git.append((args, dict(kw)))
        rc, out = 0, ""
        if args == ("fetch", "origin", "main"):
            pass
        elif args == ("rev-parse", "--git-dir", "origin/main^{commit}"):
            out = str(cwd / ".git")
        elif args[:2] == ("cat-file", "-e"):
            assert self.projekt_fern_rc == 128, args
            assert args == ("cat-file", "-e", self.projekt_fern + "^{commit}"), args
            rc = 128
        elif args[:2] == ("branch", "--list"):
            out = self.zweig if self.projekt_lokal else ""
        elif args[:2] == ("ls-remote", "--heads"):
            if self.kaputt == "projekt-ls-remote":
                raise ot.Abbruch("Projekt spiel: ls-remote unlesbar")
            if self.projekt_fern:
                out = f"{self.projekt_fern}\trefs/heads/{self.zweig}\n"
        elif args[:2] == ("merge-base", "--is-ancestor"):
            assert args[3] == "origin/main"
            rc = self.projekt_fern_rc if args[2] == self.projekt_fern else self.projekt_lokal_rc
            if rc not in kw["erlaubt"]:
                raise ot.Abbruch(f"Projekt spiel: Commit {args[2]} unbekannt")
        elif args == ("rev-list", "--count", "origin/main..HEAD"):
            assert cwd == self.werk
            out = self.projekt_head
        elif args == ("status", "--porcelain", "--untracked-files=all"):
            assert cwd == self.werk
            out = self.projekt_status
        else:
            pytest.fail(f"Unerwarteter Projekt-Aufruf: {args}")
        return SimpleNamespace(stdout=out, returncode=rc)


def _tor(w, **kw):
    return ot.praxis_freigabe(w, "2118", code=ot.CodeSeite(CODE_REPO, w.target), **kw)


def _frei(w, **kw):
    frei, text = _tor(w, **kw)
    assert frei is True, text
    assert w.effects == []
    return text


@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("quelle", ["marke", "werkstueck", "beide"])
def test_fremd_landung_ohne_landestand_gibt_frei(tmp_path, monkeypatch, lesend, quelle):
    w = _Welt(tmp_path, monkeypatch)
    if quelle == "marke":
        (w.werk / ".git").unlink()
        w.werk.rmdir()
    elif quelle == "werkstueck":
        w.marken = []
    text = _frei(w, lesend=lesend)
    assert "Landestand meldet code=LEER" not in text
    prs = [c[c.index("--repo") + 1] for c in w.calls if c[:3] == ("gh", "pr", "list")]
    assert set(prs) == {CODE_REPO, PAPIER_REPO, PROJEKT_REPO}
    assert prs.count(PROJEKT_REPO) == 1
    assert any(a[:2] == ("branch", "--list") and k["cwd"] == w.haupt for a, k in w.protokoll_git)
    fetch = [k["cwd"] for a, k in w.protokoll_git if a[0] == "fetch"]
    assert fetch == [] if lesend else set(fetch) == {w.target, w.haupt, w.papier_haupt,
                                                w.grundkopie_pfad("ks-bau")}   # W17-1: Abnahme holt die ks-bau-Seite


def test_papier_landung_ohne_landestand_gibt_frei(tmp_path, monkeypatch):
    w = _Welt(tmp_path, monkeypatch, projekt=False)
    _frei(w)  # auch nur gemergter Papier-Antrag, ganz ohne Telemetrie
    w.landung("PR/Landung: https://example.invalid/papier/pull/1")
    _frei(w)
    assert not any(c[:3] == ("gh", "pr", "list") and PROJEKT_REPO in c for c in w.calls)


@pytest.mark.parametrize("fall", ["code-lokal", "code-origin", "head", "code-unsauber",
                                  "papier-zweig", "projekt-lokal", "projekt-origin",
                                  "projekt-unsauber", "projekt-head", "code-offen"])
@pytest.mark.parametrize("markenlage", ["gruen", "fehlt", "rot", "nicht-pruefbar", "landung",
                                        "merge", "unbekannt", "nicht-main"])
def test_ungelandete_arbeit_sperrt(tmp_path, monkeypatch, fall, markenlage):
    # #5826 E1: Kreuzreihe Marken-Lage x harter Landungsfund. Die harten
    # Erwartungen unten bleiben wortgleich. Faengt nicht echte gh-Antworten.
    w = _Welt(tmp_path, monkeypatch)
    if markenlage == "fehlt":
        w.praxis = [k for k in w.praxis if not k["body"].startswith("PRAXIS-LAUF")]
    elif markenlage in ("rot", "nicht-pruefbar"):
        w.praxis = [dict(k, body=k["body"].replace("GRUEN", "ROT" if markenlage == "rot" else "NICHT-PRUEFBAR")) for k in w.praxis]
    elif markenlage == "landung":
        w.landung("Landestand: code=LEER papier=GELANDET", zeit="2026-12-05T00:00:00Z")
    elif markenlage == "merge":
        w.projekt_prs[0]["mergedAt"] = "2026-12-05T00:00:00Z"
    elif markenlage in ("unbekannt", "nicht-main"):
        w.marken_rc["c" * 40] = 128 if markenlage == "unbekannt" else 1
        w.marken_rc_papier["c" * 40] = w.marken_rc["c" * 40]
    _frei(w)
    if fall == "code-lokal":
        w.vor_main = "1"
    elif fall == "code-origin":
        w.zweig_im_ordner, w.fern_sha = False, "d" * 40
    elif fall == "head":
        w.zweig_im_ordner, w.head_vor = False, "1"
    elif fall == "code-unsauber":
        w.tor_status = " M code.py"
    elif fall == "papier-zweig":
        w.p_ancestor = 1
    elif fall == "projekt-lokal":
        w.projekt_lokal_rc = 1
    elif fall == "projekt-origin":
        w.projekt_lokal, w.projekt_fern, w.projekt_fern_rc = False, "d" * 40, 1
    elif fall == "projekt-unsauber":
        w.projekt_status = " M datei.py"
    elif fall == "projekt-head":
        w.projekt_head = "1"
    else:
        # Neuester Landestand muss OFFEN sein, auch neben der alten Marken-Landung.
        w.landung("Landestand: code=OFFEN papier=GELANDET", zeit="2026-12-06T00:00:00Z")
    frei, text = _tor(w)
    assert frei is False, text
    assert "praxis_lauf.py 2118" in text
    assert w.effects == []
    # Eintritt am Abschluss-Verbraucher: der Befund ist der Datenvertrag seiner
    # vorangehenden Ordner-Pruefung; die zu pruefende Praxis-Logik bleibt echt.
    b = ot.Befund(ot.Ziel(w.target, w.zweig, repo=w.klon), "raeumbar", "OPEN", "an", "Test-Tafel")
    with pytest.raises(ot.Abbruch, match="nichts geschlossen, nichts geraeumt"):
        ot.beenden(w, b, "ja")
    assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("fall", ["projekt-prs", "projekt-ls-remote", "marken", "grundkopie",
                                  "unbekannter-commit", "keine-merges"])
def test_fehlende_auskunft_sperrt(tmp_path, monkeypatch, fall):
    w = _Welt(tmp_path, monkeypatch)
    _frei(w)
    w.kaputt = fall
    if fall == "grundkopie":
        w.haupt.rmdir()
    elif fall == "unbekannter-commit":
        w.projekt_lokal, w.projekt_fern, w.projekt_fern_rc = False, "d" * 40, 128
    elif fall == "keine-merges":
        w.projekt_prs = []
    frei, text = _tor(w)
    assert frei is False, text
    assert "praxis_lauf.py 2118" in text
    assert w.effects == []


@pytest.mark.parametrize("fall", ["projekt-lokal", "projekt-origin", "projekt-unsauber", "grundkopie"])
def test_ohne_lande_kommentar_sperrt_offene_projekt_arbeit(tmp_path, monkeypatch, fall):
    ohne = _Welt(tmp_path / "ohne-projekt", monkeypatch, projekt=False)
    ohne.papier_prs = []
    assert _frei(ohne) == "Praxis-Lauf: gruen, auf keiner Seite etwas gelandet oder begonnen"

    w = _Welt(tmp_path / "mit-projekt", monkeypatch)
    w.praxis = [p for p in w.praxis if "LANDE-TELEMETRIE" not in p["body"]]
    assert w.papier_prs == []
    freigabe = _frei(w)
    if fall == "projekt-lokal":
        w.projekt_lokal_rc = 1
    elif fall == "projekt-origin":
        w.projekt_lokal, w.projekt_fern, w.projekt_fern_rc = False, "d" * 40, 1
    elif fall == "projekt-unsauber":
        w.projekt_status = " M datei.py"
    else:
        w.haupt.rmdir()
    frei, text = _tor(w)
    assert frei is False, text
    assert "Projekt" in text and "praxis_lauf.py 2118" in text
    assert w.effects == []
    assert "Projekt-Antrag gemergt" in freigabe
    assert "auf keiner Seite etwas gelandet" not in freigabe


@pytest.mark.parametrize("seite", ["code", "papier", "projekt"])
def test_abgeloester_kopf_sperrt_ohne_jede_landung(tmp_path, monkeypatch, seite):
    """Faengt: ungelandeten abgeloesten HEAD ohne Landung/Antrag je Seite.

    Faengt nicht: echtes gh, Netz oder echtes Git.
    """
    w = _Welt(tmp_path, monkeypatch)
    w.projekt_prs = []
    w.praxis = [p for p in w.praxis if "LANDE-TELEMETRIE" not in p["body"]]
    (w.werk / ".git").write_text("gitdir: fake\n", encoding="utf-8")
    (w.papier / ".git").write_text("gitdir: fake\n", encoding="utf-8")
    assert "auf keiner Seite etwas gelandet" in _frei(w)
    if seite == "code":
        w.zweig_im_ordner, w.head_vor = False, "1"
    elif seite == "papier":
        w.p_branch, w.papier_head = False, "1"
    else:
        w.projekt_lokal, w.projekt_head = False, "1"
    frei, text = _tor(w)
    assert frei is False, text
    assert seite in text.lower()
    assert w.effects == []


@pytest.mark.parametrize("art,sha", [("code", "a"), ("papier", "c")])
@pytest.mark.parametrize("rc", [1, 128])
def test_marken_commit_nicht_auf_main_sperrt(tmp_path, monkeypatch, art, sha, rc):
    w = _Welt(tmp_path, monkeypatch)
    _frei(w)
    w.marken_rc[sha * 40] = rc
    w.marken_rc_papier[sha * 40] = rc
    frei, text = _tor(w)
    # V7: #5826 E1, Hans 2026-12-29: unbekannte/fremde Marke meldet statt zu halten.
    assert frei is True and "Hinweis" in text, text
    assert sha * 12 in text and "origin/main" in text and "praxis_lauf.py 2118" in text
    assert art in text


@pytest.mark.parametrize("rc", [1, 128])
def test_papier_marken_commit_nur_in_papier_haupt_gibt_frei(tmp_path, monkeypatch, rc):
    """Faengt: fehlende Repo-Trennung; gueltiger Papier-Beleg erlaubt Schliessen.

    Faengt nicht: echtes Git, gh oder Raeumen.
    """
    w = _Welt(tmp_path, monkeypatch)
    w.marken_rc["c" * 40] = rc
    w.marken_rc_papier = {"c" * 40: rc}
    assert "Hinweis" in _frei(w)
    w.marken_rc_papier["c" * 40] = 0
    w.protokoll_git.clear()
    # V7/G4 E1m: vor E1 hielt LEER ohne Landestand am Code-Ort an;
    # der Papier-Beleg ersetzt den Halt, nicht die Meldung des Code-Mangels.
    text = _frei(w)
    assert "Hinweis" in text and "im Code-Repo nicht auf origin/main belegt" in text
    assert "im Papier-Repo belegt" in text
    assert ("Commit unbekannt" in text) == (rc == 128)
    assert [k["cwd"] for a, k in w.protokoll_git
            if a == ("merge-base", "--is-ancestor", "c" * 40, "origin/main")] == [w.target, w.papier_haupt]


def test_marke_aelter_als_fremd_merge_sperrt(tmp_path, monkeypatch):
    w = _Welt(tmp_path, monkeypatch)
    _frei(w)
    w.projekt_prs[0]["mergedAt"] = "2026-12-05T00:00:00Z"
    frei, text = _tor(w)
    # V7: #5826 E1, Hans 2026-12-29: Marken-Alter bleibt sichtbar, sperrt aber nicht.
    assert frei is True and "Hinweis" in text, text
    assert PROJEKT_REPO in text and "aelter" in text and "praxis_lauf.py 2118" in text


@pytest.mark.parametrize("fall", ["nur-code", "commit-1", "commit-128", "papier-rot"])
@pytest.mark.parametrize("mit_landung", [False, True])
def test_projekt_merge_ohne_lande_kommentar_verlangt_marken_beleg(tmp_path, monkeypatch, fall, mit_landung):
    w = _Welt(tmp_path, monkeypatch)
    if not mit_landung:
        w.praxis = [p for p in w.praxis if "LANDE-TELEMETRIE" not in p["body"]]
    _frei(w)
    if fall == "nur-code":
        w.praxis = [p for p in w.praxis if "art=papier" not in p["body"]]
    elif fall.startswith("commit-"):
        w.marken_rc["c" * 40] = int(fall.split("-")[1])
        w.marken_rc_papier["c" * 40] = w.marken_rc["c" * 40]
    else:
        # Eine spaetere gruene Code-Marke darf die rote Papier-Marke nicht verdecken.
        w.praxis = [dict(p, body=p["body"].replace("GRUEN", "ROT"))
                    if "art=papier" in p["body"] else p for p in w.praxis]
        w.praxis.append({"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40 +
                        " datum=2026-12-05 art=code", "createdAt": "2026-12-05T00:00:00Z"})
    frei, text = _tor(w)
    # V7: #5826 E1, Hans 2026-12-29: Papier-Marken sind Hinweise; Landungsbelege bleiben hart.
    assert frei is True and "Hinweis" in text, text
    assert "papier" in text.lower() and "praxis_lauf.py 2118" in text
    assert w.effects == []


@pytest.mark.parametrize("rc", [1, 128])
@pytest.mark.parametrize("mit_landung", [False, True])
def test_projekt_merge_mit_marken_beleg_nur_in_papier_haupt(tmp_path, monkeypatch, rc, mit_landung):
    """Faengt: ignorierten Papier-Beleg mit/ohne Lande-Kommentar.

    Faengt nicht: echtes Git, gh oder Raeumen.
    """
    w = _Welt(tmp_path, monkeypatch)
    if not mit_landung:
        w.praxis = [p for p in w.praxis if "LANDE-TELEMETRIE" not in p["body"]]
    w.marken_rc["c" * 40] = rc
    w.marken_rc_papier = {"c" * 40: rc}
    assert "Hinweis" in _frei(w)
    w.marken_rc_papier["c" * 40] = 0
    w.protokoll_git.clear()
    # V7/G4 E1m: Der alte Halt am Code-Ort bleibt mit seinem Mangel sichtbar,
    # auch bei Projekt-Landung ohne ausdruecklichen LEER-Landestand.
    text = _frei(w)
    assert "Hinweis" in text and "im Code-Repo nicht auf origin/main belegt" in text
    assert "im Papier-Repo belegt" in text
    assert ("Commit unbekannt" in text) == (rc == 128)
    assert [k["cwd"] for a, k in w.protokoll_git
            if a == ("merge-base", "--is-ancestor", "c" * 40, "origin/main")] == [w.target, w.papier_haupt]


def test_projekt_rest_ohne_git_verknuepfung_gibt_frei(tmp_path, monkeypatch):
    w = _Welt(tmp_path, monkeypatch)
    _frei(w)
    (w.werk / ".git").unlink()
    w.protokoll_git.clear()
    _frei(w)
    assert not any(Path(k["cwd"]) == w.werk for _, k in w.protokoll_git)
    w.projekt_lokal_rc = 1
    frei, text = _tor(w)
    assert frei is False, text
    # V7: Der bestehende Meldungsvertrag nennt das Repo zwischen "Projekt" und "-Zweig".
    assert f"Projekt {PROJEKT_REPO}-Zweig {w.zweig}" in text
    assert w.effects == []


def test_kopf_der_grundkopie_sperrt_nicht(tmp_path, monkeypatch):
    w = _Welt(tmp_path, monkeypatch, projekt=False)
    grundkopie = w.grundkopie_pfad
    monkeypatch.setattr(w, "grundkopie_pfad", lambda p: w.target if p == ts.WERKZEUG_PROJEKT else grundkopie(p))
    assert w.target == w.grundkopie_pfad(ts.WERKZEUG_PROJEKT)
    _frei(w, ohne_ordner=True)
    w.head_vor = "1"
    w.protokoll_git.clear()
    _frei(w, ohne_ordner=True)
    assert not any(a == ("rev-list", "--count", "origin/main..HEAD") and k["cwd"] == w.target
                   for a, k in w.protokoll_git)
    w.vor_main = "1"
    frei, text = _tor(w, ohne_ordner=True)
    assert frei is False, text
    assert "Code-Seite" in text and w.zweig in text
    w.vor_main, w.zweig_im_ordner, w.fern_sha = "0", False, "d" * 40
    assert _tor(w, ohne_ordner=True)[0] is False  # origin-Ticket-Zweig bleibt ebenso beweispflichtig
    assert w.effects == []


@pytest.mark.parametrize("weg,fall", [("fremd", "head"), ("fremd", "unsauber"),
                                     ("papier", "head"), ("papier", "unsauber"),
                                     ("papier", "rest")])
def test_papier_ordner_mit_abgeloestem_kopf_sperrt(tmp_path, monkeypatch, weg, fall):
    """#5938: ohne Code-Antrag gilt Papier-HEAD/Status auch nach einer Landung.

    Faengt: abgeloesten Papier-HEAD, offene Dateien, halb geraeumten Papier-Rest.
    Faengt nicht: echtes gh, Netz, Git-Objektdatenbank oder echtes Raeumen.
    """
    w = _Welt(tmp_path, monkeypatch, projekt=weg == "fremd")
    git_datei = w.papier / ".git"
    git_datei.write_text("gitdir: fake\n", encoding="utf-8")
    _frei(w)
    if fall == "rest":
        git_datei.unlink()
        w.protokoll_git.clear()
        _frei(w)
        assert not any(Path(k["cwd"]) == w.papier for _, k in w.protokoll_git)
        return
    if fall == "head":
        # Kein Papier-Ticket-Zweig: nur der abgeloeste HEAD traegt den Commit.
        w.p_branch = False
        w.papier_head = "1"
    else:
        w.p_status = " M papier.md"
    frei, text = _tor(w)
    assert frei is False, text
    assert "Papier" in text and "praxis_lauf.py 2118" in text
    if weg == "papier":
        assert "Papier-Seite leer" not in text
    assert w.effects == []


@pytest.mark.parametrize("fall", ["rest-gemergt", "rest-ohne-papier-merge", "falscher-zweig", "falsches-repo"])
def test_papier_rest_gibt_mit_echtem_ordner_vertrag_frei(tmp_path, monkeypatch, fall):
    """Faengt: Rest-Ausnahme vor dem Ordner-Vertrag; Vertragsfehler bleiben zu.

    Faengt nicht: echtes gh, Netz, echtes Git oder Raeumen.
    V4: Vertragstreue Attrappe an der Ordner-Naht statt zweier echter Git-Repos;
    die Reihenfolge im echten Praxis-Tor und Abbruch-Verarbeitung bleiben echt.
    """
    w = _Welt(tmp_path, monkeypatch)
    w.papier_prs = [_pr(w.zweig)]
    git_datei = w.papier / ".git"
    git_datei.write_text("gitdir: fake\n", encoding="utf-8")
    vertrag_aufrufe = []
    verletzung = None

    def papier_mit_vertrag(nr, code_ordner=None):
        assert nr == "2118" and code_ordner == w.target
        vertrag_aufrufe.append(code_ordner)
        if not git_datei.exists():
            raise ot.Abbruch("Papier-Ordner ohne .git: kein Ticket-Arbeitsordner")
        if verletzung is not None:
            raise ot.Abbruch("Papier-Ordner: " + verletzung)
        return w.papier

    monkeypatch.setattr(w, "papier_vorhanden", papier_mit_vertrag)
    _frei(w)
    assert vertrag_aufrufe  # vorhandenes .git bleibt an den Vertrag gebunden
    vertrag_aufrufe.clear()
    if fall.startswith("rest-"):
        git_datei.unlink()
        # Die Attrappe bildet den echten Abbruch am halb geraeumten Rest ab.
        with pytest.raises(ot.Abbruch):
            papier_mit_vertrag("2118", w.target)
        vertrag_aufrufe.clear()
        if fall == "rest-ohne-papier-merge":
            w.papier_prs = []  # Projekt-Merge bleibt: nur die Papier-Ausnahme ist unzulaessig.
    else:
        verletzung = fall
    w.protokoll_git.clear()
    frei, text = _tor(w)
    assert frei is (fall == "rest-gemergt"), text
    assert w.effects == []
    if fall == "rest-gemergt":
        assert vertrag_aufrufe == []
        assert not any(Path(k["cwd"]) == w.papier for _, k in w.protokoll_git)
    else:
        assert vertrag_aufrufe
        assert "praxis_lauf.py 2118" in text


@pytest.mark.parametrize("stand", ["LEER", "OFFEN"])
def test_neueste_zeile_mit_landestand_entscheidet(tmp_path, monkeypatch, stand):
    w = _Welt(tmp_path, monkeypatch)
    _frei(w)
    w.landung("Landestand: code=" + stand + " papier=GELANDET", zeit="2026-12-03T01:00:00Z")
    w.landung("PR/Landung: https://example.invalid/spiel/pull/2", zeit="2026-12-03T02:00:00Z")
    frei, text = _tor(w)
    assert frei is (stand == "LEER"), text
    if stand == "LEER":
        w.projekt_status = " M datei.py"
        assert _tor(w)[0] is False  # Projekt-Beweis gilt auch mit ausdruecklicher LEER-Zeile
