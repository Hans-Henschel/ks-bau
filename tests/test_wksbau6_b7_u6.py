"""U6: fuenf Verlust-/Abschluss-Sperren; echte Kontrollfluesse, Fakes nur an Prozess-Naht.
Faengt Entscheidungen, Meldungen, Aufruf-Folge; nicht echtes Orca, zweiten Rechner,
GitHub-Antworten oder force-with-lease. V6: -n 8 laut gemessenem Bau-Brief.
"""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from start_hilfe import verborgen_kwargs
from test_orca_ticket import FakeAuf, FakeB2Auf
from test_wksbau6_b7_u3 import (
    _FakeAufRuhe, _FakeEnde, _FakeTor, _bare, _ende, _g, _klonen, _pr,
    CODE_REPO, PAPIER_REPO,
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Wegwerf-Git (bare Repos, 25 echte Commits, Fall #5280) belegt Zweig-Suche und Aufsetzen; ein Fake wuerde sie nur behaupten",
    zustaendig="ticket-4610 (W-KSBAU-6 B′7.5)",
)


def _marke(art, farbe="GRUEN", tag=6):
    return {"body": f"PRAXIS-LAUF {farbe} commit={'a' * 40} datum=2026-12-0{tag} art={art}",
            "createdAt": f"2026-12-0{tag}T00:00:00Z"}


def _landung(art, tag=3):
    return {"body": f"LANDE-TELEMETRIE Ticket #2118: test\nSeite {art}\nLandestand: code=GELANDET papier=GELANDET",
            "createdAt": f"2026-12-0{tag}T00:00:00Z"}


@pytest.mark.parametrize("code_farbe", [None, "ROT", "GRUEN", "kein-antrag"])
def test_leer_fall_mit_gemergtem_code_antrag_prueft_die_code_marke(tmp_path, monkeypatch, capsys, code_farbe):
    """T7-89: spaetere LEER-Zeile darf einen gemergten Code-Antrag nicht am Code-Beleg vorbeischleusen."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier_prs = [_pr(w.zweig)]
    w.landung("Landestand: code=LEER papier=GELANDET")
    w.praxis = [p for p in w.praxis if p["body"].startswith("LANDE-")] + [_marke("papier", tag=7)]
    if code_farbe == "kein-antrag":
        w.code_prs = []
    elif code_farbe:
        w.praxis.append(_marke("code", code_farbe))
    # V7: #5826 E1, Hans 2026-12-29: fehlende/rote Code-Marke ist Hinweis.
    assert _ende(w, "--hans-wort", "ja") == 0
    if code_farbe in (None, "ROT"):
        assert ("Marke rot" if code_farbe == "ROT" else "keine Marke art=code") in capsys.readouterr().out
    assert w.state == "CLOSED"
    prs = [c for c in w.calls if c[:3] == ("gh", "pr", "list")]
    assert any("--repo" in c and c[c.index("--repo") + 1] == CODE_REPO for c in prs)


class _Ordnerlos(_FakeEnde):
    def __init__(self, tmp_path, monkeypatch, *, weg="alt", herkunft="ks-bau"):
        super().__init__(tmp_path, monkeypatch)
        self.state = "OPEN"
        self.papier.rmdir()
        self.p_reg = self.p_branch = self.klon_wt = self.entry = self.branch = False
        self.skript_herkunft = herkunft
        self.kommentare = ([f"<!-- ks-ruht #2118 ticket/2118-x@{'d' * 40} -->\nRuhen"]
                          if weg == "alt" else [])
        if weg == "ks-bau":
            self.marken = ["projekt:ks-bau"]
            self.branch = True

    def git(self, *args, **kw):
        if args == ("remote", "get-url", "origin") and Path(kw.get("cwd", ot.ROOT)) == ot.ROOT:
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout=f"https://github.com/o/{self.skript_herkunft}.git", returncode=0)
        if args == ("remote", "get-url", "origin") and Path(kw.get("cwd", ot.ROOT)) == self.papier_haupt:
            self.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout=f"https://github.com/{PAPIER_REPO}.git", returncode=0)
        return super().git(*args, **kw)

    def gh(self, *args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": m} for m in self.marken]})
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"}
                                           for b in self.kommentare]})
        return super().gh(*args)


@pytest.mark.parametrize(
    "lage",
    [
        "ks-bau", "alt-ohne-vermerk", "alt-mit-code", "alt-mit-marke",
        "alt-mit-telemetrie", "unklar-aus-ks-bau",
        "alt-vermerk-klon-unlesbar", "ohne-vermerk-klon-unlesbar",
    ],
)
def test_verworfen_ohne_ordner_bricht_bei_ks_bau_ab(tmp_path, monkeypatch, capsys, lage):
    """T7-90: ks-bau geht in den Mehrseiten-Kern (B'5.5), nie ins Alt-Verwerfen; unklarer Weg ohne Alt-Beleg
    bricht ohne fetch/Sichern/Schliessen ab; Alt ohne Vermerk oder mit Alt-Vermerk bei unlesbarem Klon bleibt
    erreichbar."""
    weg = "ks-bau" if lage == "ks-bau" else ("alt" if lage == "alt-vermerk-klon-unlesbar" else None)
    w = _Ordnerlos(tmp_path, monkeypatch, weg=weg,
                   herkunft="ks-bau" if lage == "unklar-aus-ks-bau" else "kalter-stern")
    # V7 B'5.5: Sperre entfaellt; Schutzabsicht bleibt: ks-bau erreicht nie Alt-Verwerfen.
    def kern(*a, **kw):
        raise ot.Abbruch("KS-BAU-KERN ERREICHT")
    monkeypatch.setattr(ot, "verwerfen_ks_bau", kern)
    # Ein Papier-Zweig ohne Vermerk ist heute nicht eindeutig. Nur ohne Code/Marke darf der Alt-Weg weiterlaufen.
    original_git = w.git

    def git(*args, **kw):
        if lage in ("alt-vermerk-klon-unlesbar", "ohne-vermerk-klon-unlesbar") and Path(kw.get("cwd", ot.ROOT)) == w.klon:
            raise ot.Abbruch("Klon nicht lesbar")
        if args[:2] == ("branch", "--list") and Path(kw.get("cwd", ot.ROOT)) != w.klon:
            return SimpleNamespace(stdout=w.zweig, returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    if lage == "alt-mit-code":
        w.branch = True
    if lage == "alt-mit-marke":
        w.marken = ["projekt:ks-bau"]
    if lage == "alt-mit-telemetrie":
        w.kommentare = [_landung("code")["body"]]
    if lage in ("alt-ohne-vermerk", "alt-vermerk-klon-unlesbar"):
        # Am ersten Alt-Schritt stoppen: kein eigener Ersatz der Weg-Erkennung/Sperre.
        def fetch_stop(*args, **kw):
            if args[:2] == ("fetch", "origin"):
                raise ot.Abbruch("ALT-WEG ERREICHT")
            return git(*args, **kw)
        monkeypatch.setattr(w, "git", fetch_stop)
        with pytest.raises(ot.Abbruch, match="ALT-WEG ERREICHT"):
            ot._verworfen_ohne_ordner(w, "2118", "ja")
        if lage == "alt-vermerk-klon-unlesbar":
            err = capsys.readouterr().err
            assert "HINWEIS:" in err and "unlesbar" in err and "Alt-Weg" in err
    else:
        with pytest.raises(ot.Abbruch) as exc:
            ot._verworfen_ohne_ordner(w, "2118", "ja")
        if lage == "ks-bau":
            assert str(exc.value) == "KS-BAU-KERN ERREICHT"
        elif lage == "alt-mit-telemetrie":
            assert "nicht eindeutig" in str(exc.value)
        elif lage == "ohne-vermerk-klon-unlesbar":
            assert "nicht bestimmbar" in str(exc.value)
            assert "HINWEIS:" not in capsys.readouterr().err
        assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)
    assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("titel,schalter", [(False, False), (False, True), (True, True)])
def test_auf_alt_ticket_aus_ks_bau_baum_legt_nichts_an(tmp_path, monkeypatch, capsys, titel, schalter):
    """T7-91: Alt aus ks-bau sperrt vor Ticket-/Ordner-Anlage, auch --titel mit Schalter alt."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    w = FakeAuf(tmp_path, monkeypatch)
    w.herkunft[ot.ROOT] = "https://github.com/o/ks-bau.git"
    if schalter:
        monkeypatch.setenv("KS_TICKET_WEG", "alt")
    else:
        w.ruhe_vermerk = True
    # --titel braucht den expliziten Alt-Schalter; ohne ihn pruefen wir das bestehende Alt-Ticket.
    args = ["auf", "--titel", "Alt Bau", "--eigenstaendig"] if titel and schalter else ["auf", "2700"]
    assert ot.main(args, naht=w) == 1
    text = capsys.readouterr().err
    assert str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py") in text
    assert "auf" in text and ("Alt Bau" in text if titel and schalter else "2700" in text)
    assert "$env:KS_TICKET_WEG = 'alt'; " in text
    assert w.log == [] and w.effects == []


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("verworfen", [False, True])
@pytest.mark.parametrize("zustand", ["OPEN", "CLOSED"])
def test_ende_ohne_ordner_alt_aus_ks_bau_baum_bricht_ab(tmp_path, monkeypatch, weg, verworfen, zustand):
    """T7-92: OPEN/CLOSED und --verworfen sperren vor PR-Frage, ohne Wirkung; --pruefen meldet Tor."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=weg)
    w.state = zustand
    w.p_reg = True  # #6049: nur ein noch registrierter Papier-Worktree verlangt den Alt-Verweis.
    with pytest.raises(ot.Abbruch) as exc:
        ot.ohne_ordner_beenden(w, "2118", "ja", False, verworfen=verworfen, ordnerlos_erlaubt=True)
    text = str(exc.value)
    assert str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py") in text
    assert "ende --ticket 2118" in text
    assert w.effects == [] and w.state == zustand
    assert not any(c[:3] == ("gh", "pr", "list") for c in w.calls)
    antwort = ot.ohne_ordner_beenden(w, "2118", None, True, ordnerlos_erlaubt=True)
    assert "ende --ticket 2118" in antwort and "nichts geaendert" in antwort


@pytest.mark.parametrize("weg", ["alt", None])
def test_ruhen_ohne_ordner_alt_aus_ks_bau_baum_bricht_ab(tmp_path, monkeypatch, weg):
    """T7-93: Alt/None aus ks-bau darf weder Ruhe-Vermerk schreiben noch laeuft abnehmen."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=weg)
    w.marken = ["laeuft"]
    # V7 (#6533): Weg `alt` bricht nicht mehr mit dem Ersatz-Aufruf ab, sondern setzt in kalter-stern fort;
    # der Lauf endet hier am ersten fetch, vor jeder Wirkung.
    if weg == "alt":
        original_git, original_gh = w.git, w.gh

        def git(*args, **kw):
            if args[:2] == ("fetch", "origin"):
                assert Path(kw["cwd"]) == w.papier_haupt
                raise ot.Abbruch("ALT-WEG ERREICHT")
            return original_git(*args, **kw)

        def gh(*args):
            if args[:2] == ("issue", "view") and "state,labels,comments" in args:
                return json.dumps({"state": "OPEN", "labels": [{"name": m} for m in w.marken],
                                   "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"}
                                                for b in w.kommentare]})
            return original_gh(*args)

        monkeypatch.setattr(w, "git", git)
        monkeypatch.setattr(w, "gh", gh)
        with pytest.raises(ot.Abbruch, match="ALT-WEG ERREICHT"):
            ot.ruhen_ohne_ordner(w, "2118", "ja", ordnerlos_erlaubt=True)
        assert w.effects == [] and w.marken == ["laeuft"]
        return
    with pytest.raises(ot.Abbruch) as exc:
        ot.ruhen_ohne_ordner(w, "2118", "ja", ordnerlos_erlaubt=True)
    assert "ruhen --ticket 2118" in str(exc.value)
    assert str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py") in str(exc.value)
    assert w.effects == [] and w.marken == ["laeuft"]
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


@pytest.mark.parametrize("herkunft", ["ks-bau", "kalter-stern"])
def test_ruhen_ohne_ordner_alt_vermerk_klon_unlesbar_hinweis_nur_auf_alt_weg(tmp_path, monkeypatch, capsys, herkunft):
    """T7-93 (Audit 0262bff60129 gc-r0-s1-v0-1): HINWEIS 'ruhen laeuft auf dem Alt-Weg' nur wenn der Alt-Weg wirklich laeuft."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg="alt", herkunft=herkunft)
    original_git, original_gh = w.git, w.gh

    def git(*args, **kw):
        if Path(kw.get("cwd", ot.ROOT)) == w.klon:
            raise ot.Abbruch("Klon nicht lesbar")
        if args[:2] == ("fetch", "origin"):
            raise ot.Abbruch("ALT-WEG ERREICHT")
        return original_git(*args, **kw)

    def gh(*args):
        if args[:2] == ("issue", "view") and "state,labels,comments" in args:
            return json.dumps({
                "state": "OPEN",
                "labels": [{"name": m} for m in w.marken],
                "comments": [{"body": b, "createdAt": "2026-12-16T10:00:00Z"} for b in w.kommentare],
            })
        return original_gh(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "gh", gh)
    with pytest.raises(ot.Abbruch) as exc:
        ot.ruhen_ohne_ordner(w, "2118", "ja", ordnerlos_erlaubt=True)
    err = capsys.readouterr().err
    if herkunft == "ks-bau":
        assert "ruhen --ticket 2118" in str(exc.value)
        assert str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py") in str(exc.value)
        assert "ruhen laeuft auf dem Alt-Weg" not in err and "HINWEIS:" not in err
        assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)
    else:
        assert "ALT-WEG ERREICHT" in str(exc.value)
        assert "HINWEIS:" in err and "ruhen laeuft auf dem Alt-Weg" in err
    assert w.effects == []


@pytest.mark.parametrize("zustand,alt_vermerk", [("OPEN", True), ("CLOSED", False)])
@pytest.mark.parametrize("verworfen", [False, True])
def test_ende_ohne_ordner_alt_aus_ks_bau_baum_unklar_bleibt_gesperrt(
        tmp_path, monkeypatch, zustand, alt_vermerk, verworfen):
    """T7-92/cr-1: auch ein Erkennungs-Abbruch darf nie zur Wirkung im falschen Repo fuehren."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg="alt" if alt_vermerk else None)
    w.state = zustand
    original_git = w.git

    def git(*args, **kw):
        if alt_vermerk and Path(kw.get("cwd", ot.ROOT)) == w.klon:
            raise ot.Abbruch("Klon nicht lesbar")
        if not alt_vermerk and args[:2] == ("branch", "--list") and Path(kw.get("cwd", ot.ROOT)) != w.klon:
            return SimpleNamespace(stdout=w.zweig, returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    for lesend in (False, True):
        if lesend:
            text = ot.ohne_ordner_beenden(w, "2118", "ja", True, verworfen=verworfen, ordnerlos_erlaubt=True)
            assert "Tor gesperrt" in text
        else:
            with pytest.raises(ot.Abbruch) as exc:
                ot.ohne_ordner_beenden(w, "2118", "ja", False, verworfen=verworfen, ordnerlos_erlaubt=True)
            text = str(exc.value)
        assert ("ende --ticket 2118" if alt_vermerk else "nicht eindeutig") in text
        assert w.state == zustand and w.effects == []
        assert not any(c[:3] == ("gh", "pr", "list") for c in w.calls)


@pytest.mark.parametrize("herkunft", ["ks-bau", "kalter-stern"])
@pytest.mark.parametrize("beleg", ["marke", "telemetrie", "ruhe"])
@pytest.mark.parametrize("gruen", [False, True])
def test_ende_ohne_ordner_geraeumtes_ks_bau_ticket_braucht_code_marke(
        tmp_path, monkeypatch, herkunft, beleg, gruen):
    """T7-92/cr-2: kein Zweig/Ordner, aber ks-bau-Beleg: Code-Tor in beiden Baeumen."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier.rmdir()
    w.target.rmdir()
    w.p_reg = w.p_branch = w.klon_wt = w.entry = w.branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"] if beleg == "marke" else []
    # V7: Papier ist gruen; nur die fehlende Code-Marke muss sperren, nicht schon eine generell fehlende Marke.
    w.praxis = [_marke("papier")] + ([_marke("code")] if gruen else [])
    if beleg == "telemetrie":
        w.praxis.append(_landung("code"))
    elif beleg == "ruhe":
        w.praxis.append({"body": "<!-- ks-ruht #2118 ks-bau:kein-zweig -->", "createdAt": "2026-12-03T00:00:00Z"})
    original_git, original_gh = w.git, w.gh

    def git(*args, **kw):
        if args == ("remote", "get-url", "origin") and Path(kw.get("cwd", ot.ROOT)) == ot.ROOT:
            return SimpleNamespace(stdout=f"https://github.com/o/{herkunft}.git", returncode=0)
        return original_git(*args, **kw)

    def gh(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": m} for m in w.marken]})
        return original_gh(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "gh", gh)
    if gruen:
        text = ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert w.state == "CLOSED" and "zu" in text
    else:
        # V7: #5826 E1, Hans 2026-12-29: Marke meldet auch auf dem ordnerlosen Weg.
        ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert w.state == "CLOSED"
        assert "keine Marke art=code" in next(c[-1] for c in w.effects if c[:3] == ("gh", "issue", "close"))
    assert any(c[:3] == ("gh", "pr", "list") and c[-2:] == ("--repo", CODE_REPO) for c in w.calls)


@pytest.mark.parametrize("beleg", ["marke", "telemetrie", "ruhe", "fremd-telemetrie", "keiner"])
@pytest.mark.parametrize("befehl", ["ruhen", "verworfen"])
def test_ruhen_ohne_ordner_ks_bau_belege_bleiben_zugeordnet(tmp_path, monkeypatch, beleg, befehl):
    """T7-93 (ruhen), T7-90 (verworfen)/cr-2: auch ohne Zweig bleiben Zwei-Seiten-Belege wirksam."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=None, herkunft="kalter-stern")
    w.marken = ["projekt:ks-bau"] if beleg == "marke" else []
    if beleg in ("telemetrie", "fremd-telemetrie"):
        w.kommentare = [_landung("code")["body"].replace("#2118:", "#9999:" if beleg == "fremd-telemetrie" else "#2118:")]
    if beleg == "ruhe":
        w.kommentare = ["<!-- ks-ruht #2118 ks-bau:kein-zweig -->"]
    erwartet = beleg not in ("keiner", "fremd-telemetrie")
    if befehl == "ruhen":
        assert ot._ruhe_ks_bau_ordnerlos(w, "2118") is erwartet
    else:
        # V7 B'5.5: eigener Kern statt Sperre, niemals Alt-Verwerfen fuer Code-Belege.
        def kern(*a, **kw):
            raise ot.Abbruch("KS-BAU-KERN ERREICHT")
        monkeypatch.setattr(ot, "verwerfen_ks_bau", kern)
        original_git = w.git

        def git(*args, **kw):
            if args[:2] == ("fetch", "origin"):
                raise ot.Abbruch("ALT-WEG ERREICHT")
            return original_git(*args, **kw)

        monkeypatch.setattr(w, "git", git)
        with pytest.raises(ot.Abbruch) as exc:
            ot._verworfen_ohne_ordner(w, "2118", "ja")
        assert str(exc.value) == ("KS-BAU-KERN ERREICHT" if erwartet else "ALT-WEG ERREICHT")
    assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("fern", ["leer", "code", "unlesbar"])
def test_verworfen_ohne_ordner_ohne_klon_prueft_code_origin(tmp_path, monkeypatch, fern):
    """T7-90/cr-5: ohne Klon kein Alt-Beleg ohne frische lesbare Code-Fernsicht."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=None, herkunft="kalter-stern")
    w.klon.rmdir()
    original_git = w.git
    fern_aufrufe = []

    def git(*args, **kw):
        if args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout=w.zweig, returncode=0)
        if args[:2] == ("ls-remote", "--heads") and args[2].startswith("https://github.com/"):
            fern_aufrufe.append(args)
            if fern == "unlesbar":
                raise ot.Abbruch("Code-origin nicht lesbar")
            return SimpleNamespace(stdout=f"{'d' * 40}\trefs/heads/{w.zweig}\n" if fern == "code" else "", returncode=0)
        if args[:2] == ("fetch", "origin"):
            raise ot.Abbruch("ALT-WEG ERREICHT")
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    with pytest.raises(ot.Abbruch) as exc:
        ot._verworfen_ohne_ordner(w, "2118", "ja")
    assert ("ALT-WEG ERREICHT" in str(exc.value)) is (fern == "leer")
    assert fern_aufrufe == [("ls-remote", "--heads", f"https://github.com/{CODE_REPO}.git", "ticket/2118-*")]
    assert w.effects == [] and w.state == "OPEN"


@pytest.mark.parametrize("herkunft", ["kalter-stern", "ks-bau"])
@pytest.mark.parametrize("befehl", ["ende", "ende-pruefen", "ruhen", "verworfen"])
def test_ordnerlos_weg_unlesbare_marken_bricht_ab(tmp_path, monkeypatch, herkunft, befehl):
    """T7-92/T7-93/T7-90 (Audit 8b8145886679 cr-1): unlesbare Marken zaehlen nie als 'nicht gesetzt'."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=None, herkunft=herkunft)
    original_gh = w.gh

    def gh(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            raise ot.Abbruch("gh labels timeout")
        return original_gh(*args)

    monkeypatch.setattr(w, "gh", gh)
    if befehl == "ende":
        with pytest.raises(ot.Abbruch, match="Ticket-Marken unlesbar; nichts geaendert"):
            ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
    elif befehl == "ende-pruefen":
        text = ot.ohne_ordner_beenden(w, "2118", None, True, ordnerlos_erlaubt=True)
        assert "Ticket-Marken unlesbar; nichts geaendert" in text and "Praxis-Tor entfaellt" not in text
    elif befehl == "ruhen":
        with pytest.raises(ot.Abbruch, match="Ticket-Marken unlesbar; nichts geaendert"):
            ot.ruhen_ohne_ordner(w, "2118", "ja", ordnerlos_erlaubt=True)
    else:
        with pytest.raises(ot.Abbruch, match="Ticket-Marken unlesbar; nichts geaendert"):
            ot._verworfen_ohne_ordner(w, "2118", "ja")
    assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "auf"])
def test_ende_ohne_ordner_alt_aufruf_nennt_fehlende_schalter(tmp_path, monkeypatch, befehl):
    """T7-92/cr-4 (auch T7-93): Ersatz-Aufruf nennt Pflichtwort und ausgelassene Schalter."""
    # V7 (#6533): ruhen bricht aus ks-bau nur noch ohne erkannten Weg (`None`) mit dem Ersatz-Aufruf ab.
    w = _Ordnerlos(tmp_path, monkeypatch, **({"weg": None} if befehl == "ruhen" else {}))
    if befehl == "ende":
        w.p_reg = True  # #6049: der Ersatzaufruf bleibt bei vorhandenem Papier-Worktree erforderlich.
        with pytest.raises(ot.Abbruch) as exc:
            ot.ohne_ordner_beenden(w, "2118", "ja", False, verworfen=True, ordnerlos_erlaubt=True)
        text = str(exc.value)
        assert "--verworfen" in text
    elif befehl == "ruhen":
        with pytest.raises(ot.Abbruch) as exc:
            ot.ruhen_ohne_ordner(w, "2118", "ja", ordnerlos_erlaubt=True)
        text = str(exc.value)
    else:
        text = ot._alt_aufruf(w, "auf", "2118")
    if befehl != "auf":
        assert "--hans-wort" in text
    assert "übrige Schalter wie im abgebrochenen Aufruf anhängen" in text
    assert w.effects == []


# #6049 Verify RED: bisher verweist ein ordnerloses Alt-Ticket statt im Papier-Repo zu schliessen.
# Abhaengigkeiten: echte Ende-/Praxis-/Restzweig-Funktionen; nur Git/gh/Orca sind Prozess-Naehte.
_WORKTREES_6049 = ot.worktrees


class _Alt6049(_Ordnerlos):
    def __init__(self, tmp_path, monkeypatch, **kw):
        super().__init__(tmp_path, monkeypatch, **kw)
        # FakeKsBauEnde ersetzt worktrees; hier muss dessen echter Quellen-Aufruf geprueft werden.
        monkeypatch.setattr(ot, "worktrees", _WORKTREES_6049)
        self.papier_origin = f"https://github.com/{PAPIER_REPO}.git"
        self.fern_papier = False
        self.praxis_kommentare = []
        self.prs = []
        self.code_prs = []
        self.spaeterer_zweig = None

    def _zweig_einblenden(self, grenze):
        if self.spaeterer_zweig is not None and self.spaeterer_zweig[0] == grenze:
            _, quelle = self.spaeterer_zweig
            self.p_branch = quelle == "lokal"
            self.fern_papier = quelle == "origin"
            self.spaeterer_zweig = None

    def orca(self, *args, **kw):
        if args == ("worktree", "list"):
            self._zweig_einblenden("orca")
        return super().orca(*args, **kw)

    def git(self, *args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        if cwd == self.papier_haupt:
            if args[:2] == ("fetch", "origin"):
                self._zweig_einblenden("fetch")
            if args == ("remote", "get-url", "origin"):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout=self.papier_origin, returncode=0)
            if args[:2] == ("ls-remote", "--heads"):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout=(f"{'d' * 40}\trefs/heads/{self.zweig}\n"
                                              if self.fern_papier else ""), returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor"):
                self.protokoll_git.append((args, dict(kw)))
                return SimpleNamespace(stdout="", returncode=self.p_ancestor)
        return super().git(*args, **kw)

    def gh(self, *args):
        if args[:2] == ("pr", "list"):
            self.calls.append(("gh", *args))
            return json.dumps(self.code_prs if "--repo" in args and args[args.index("--repo") + 1] == CODE_REPO else self.prs)
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [*self.praxis_kommentare,
                                           *({"body": b, "createdAt": "2026-12-16T10:00:00Z"}
                                             for b in self.kommentare)]})
        return super().gh(*args)


def _ende6049(w, lesend=False, verworfen=False):
    return ot.ohne_ordner_beenden(w, "2118", "ja", lesend, verworfen=verworfen,
                                  ordnerlos_erlaubt=True)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("zustand", ["OPEN", "CLOSED"])
@pytest.mark.parametrize("lesend", [False, True])
def test_6049_ende_alt_aus_ks_bau_schliesst(tmp_path, monkeypatch, weg, zustand, lesend):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.p_branch = weg == "alt"  # Weg `alt` braucht neben dem Ruhe-Vermerk einen (gelandeten) Papier-Zweig, sonst ist er `None`.
    w.state = zustand
    antwort = _ende6049(w, lesend)
    assert "Tor gesperrt" not in antwort and "Alt-Ticket aus" not in antwort
    assert w.state == (zustand if lesend else "CLOSED")
    assert w.p_branch is (weg == "alt" and lesend)  # wirkend wird der gelandete Papier-Zweig geraeumt
    if lesend:
        assert w.effects == []
        assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)
    else:
        for c in w.calls:
            if c[:2] == ("gh", "issue") and c[2] in ("comment", "close", "reopen"):
                for flag in ("--body", "--comment"):
                    if flag in c:
                        assert c[c.index(flag) + 1].count("<!-- ks-sitzung ende-2118 -->") == 1
    # Erste worktrees-Quelle und alle impliziten Git-Aufrufe muessen auf Papier zeigen.
    assert any(a[:2] == ("worktree", "list") and k.get("cwd") == w.papier_haupt
               for a, k in w.protokoll_git)
    assert all("cwd" in k for a, k in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("mit_pr", [False, True])
def test_6049_alt_fragt_antraege_im_papier_repo(tmp_path, monkeypatch, weg, lesend, mit_pr):
    from welle_merge import TICKET_REPO
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.praxis_kommentare = [_marke("papier")]
    w.prs = [_pr(w.zweig)] if mit_pr else []
    _ende6049(w, lesend)
    prs = [c for c in w.calls if c[:3] == ("gh", "pr", "list")]
    # Vertrag 10: Code-Antraege ausschliessen; das Praxis-Tor bleibt ausschliesslich auf Papier.
    assert {c[c.index("--repo") + 1] for c in prs} == {TICKET_REPO, CODE_REPO}
    assert any(a[0] == "merge-base" and k.get("cwd") == w.papier_haupt for a, k in w.protokoll_git)
    assert not any(a[0] == "merge-base" and k.get("cwd") == w.klon for a, k in w.protokoll_git)
    assert all("cwd" in k for a, k in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("quelle", ["lokal", "origin"])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("beleg", [1, 128])
def test_6049_ungelandeter_papier_zweig_sperrt(tmp_path, monkeypatch, weg, quelle, lesend, beleg):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.p_branch = quelle == "lokal"
    w.fern_papier = quelle == "origin"
    w.p_ancestor = beleg  # 128: origin-Spitze lokal unbekannt ist ebenfalls kein Beleg.
    if weg is None:
        # #6049: Ohne Vermerk waere ein schon vorhandener Papier-Zweig mehrdeutig
        # (T7-90/T7-56). Hier erscheint er erst nach der echten Weg-Erkennung:
        # auch dann muss die spaetere lokale/origin-Pruefung ihn vor jeder Wirkung sperren.
        w.p_branch = w.fern_papier = False
        w.spaeterer_zweig = ("orca", quelle)
    if lesend:
        text = _ende6049(w, True)
        # Ohne Fetch kein Fund: origin/main kann lokal veraltet sein (Audit 0cb245279862).
        assert ot._PRAXIS_FETCH_VORSCHAU in text and w.zweig in text and "ungelandet" not in text
        assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)
    else:
        with pytest.raises(ot.Abbruch, match="ungelandet|nicht belegbar|Exit 128"):
            _ende6049(w)
    assert w.state == "OPEN" and w.effects == []
    assert any(a[0] == "merge-base" and k.get("cwd") == w.papier_haupt for a, k in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
def test_6049_papier_worktree_verweist_weiter(tmp_path, monkeypatch, weg, lesend):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.p_reg = True
    if lesend:
        text = _ende6049(w, True)
        assert "Tor gesperrt" in text
    else:
        with pytest.raises(ot.Abbruch) as exc:
            _ende6049(w)
        text = str(exc.value)
    assert "ende --ticket 2118" in text and str(w.papier_haupt / "scripts" / "orca_ticket.py") in text
    assert w.effects == [] and w.state == "OPEN"
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


# Runde 3 Verify RED (Test-Knoten): detached-Papier-Worktree wird bisher uebersehen.
@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
def test_6049_papier_worktree_ohne_zweig_verweist_weiter(tmp_path, monkeypatch, weg, lesend):
    """Sperrt mit dem Pfad statt mit dem Alt-Aufruf: der Lauf aus kalter-stern uebersaehe diesen Worktree (Audit 3a8c8ffbf144)."""
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    original_git = w.git

    def git(*args, **kw):
        if args == ("worktree", "list", "--porcelain", "-z") and Path(kw.get("cwd", ot.ROOT)) == w.papier_haupt:
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout=f"worktree {w.papier_haupt.parent / '2118'}\0HEAD {'d' * 40}\0detached\0\0",
                                   returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    if lesend:
        text = _ende6049(w, True)
        assert "Tor gesperrt" in text
    else:
        with pytest.raises(ot.Abbruch) as exc:
            _ende6049(w)
        text = str(exc.value)
    assert str(w.papier_haupt.parent / "2118") in text and "ohne Ticket-Zweig" in text
    assert str(w.papier_haupt / "scripts" / "orca_ticket.py") not in text
    assert w.effects == [] and w.state == "OPEN"
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("origin", ["https://github.com/o/anderes.git", "https://github.com/o/kalter-stern.git",
                                    f"https://example.org/{PAPIER_REPO}.git", ""])
def test_6049_fremde_herkunft_sperrt(tmp_path, monkeypatch, weg, lesend, origin):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.papier_origin = origin
    if lesend:
        assert "Tor gesperrt" in _ende6049(w, True)
    else:
        with pytest.raises(ot.Abbruch):
            _ende6049(w)
    assert w.state == "OPEN" and w.effects == []
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
def test_6049_verworfen_alt_sichert_im_papier_repo(tmp_path, monkeypatch, weg):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.p_branch = True
    w.p_ancestor = 1
    if weg is None:
        # #6049: Weg None verlangt anfangs Zweigfreiheit; erst der Fetch des
        # Alt-Verwerfen-Ablaufs findet den Zweig (keine Umgehung der Weg-Erkennung).
        w.p_branch = False
        w.spaeterer_zweig = ("fetch", "lokal")
    original_git = w.git

    def git(*args, **kw):
        if args == ("ls-remote", "origin", "refs/heads/" + w.zweig):
            # #6049: Systemgrenze der Sicherung: origin hat noch keinen Zweig.
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="", returncode=0)
        if args[0] == "push":
            w.protokoll_git.append((args, dict(kw)))
            raise ot.Abbruch("SICHERUNG ERREICHT")
        if args[:2] == ("rev-parse", "--verify") or args == ("rev-parse", w.zweig):
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="d" * 40, returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    with pytest.raises(ot.Abbruch, match="SICHERUNG ERREICHT"):
        _ende6049(w, verworfen=True)
    assert any(a[0] == "push" and k.get("cwd") == w.papier_haupt for a, k in w.protokoll_git)
    assert all("cwd" in k for a, k in w.protokoll_git)
    assert w.state == "OPEN" and w.effects == []


# Runde 2 Verify RED (Ausfuehrung im Test-Knoten): falsche Orca-Repo-Kennung,
# fehlende Code-origin-Lesung ohne Klon und uebersehener gemergter Code-Antrag.
@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("rest_repo", ["papier-repo-test", "code-repo-test"])
def test_6049_orca_rest_gehoert_zum_papier_repo(tmp_path, monkeypatch, weg, lesend, rest_repo):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.target.rmdir()  # Nur der Fake-Rest bleibt; es gibt keinen Plattenordner.
    w.entry = True
    original_orca = w.orca
    repo_fragen = []

    def repo_id(pfad=None, *, anlegen=False):
        repo_fragen.append((pfad, anlegen))
        return "papier-repo-test" if pfad == w.papier_haupt else "code-repo-test"

    def orca(*args, **kw):
        if args == ("worktree", "rm", "--worktree", "id:repo-id::" + str(w.target)):
            w.calls.append(("orca", *args))
            w.effects.append(("orca", *args))
            w.entry = False
            return {}
        daten = original_orca(*args, **kw)
        if args == ("worktree", "list"):
            for e in daten["worktrees"]:
                e.update(hostId="local", repoId=rest_repo)
        return daten

    monkeypatch.setattr(w, "repo_id", repo_id, raising=False)
    monkeypatch.setattr(w, "orca", orca)
    # Ein ausdruecklicher Pfad und anlegen bleiben auch in der Huelle unveraendert.
    assert ot._AltEndeNaht(w).repo_id(w.klon, anlegen=True) == "code-repo-test"
    assert repo_fragen.pop() == (w.klon, True)
    if rest_repo == "code-repo-test":
        with pytest.raises(ot.Abbruch, match="Host, Repo oder Pfad"):
            _ende6049(w, lesend)
        assert w.state == "OPEN" and w.effects == [] and w.entry
    else:
        _ende6049(w, lesend)
        assert w.state == ("OPEN" if lesend else "CLOSED")
        assert w.entry is lesend
        if lesend:
            assert w.effects == []
        else:
            assert any(c[:3] == ("orca", "worktree", "rm") for c in w.effects)
    assert repo_fragen and all(p == w.papier_haupt and not a for p, a in repo_fragen)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("befund", ["treffer", "abbruch", "oserror", "valueerror", "keyerror", "typeerror"])
def test_6049_code_origin_ohne_klon_sperrt(tmp_path, monkeypatch, weg, lesend, befund):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.klon.rmdir()
    original_git = w.git
    fern_fragen = []
    fehler = {"abbruch": ot.Abbruch, "oserror": OSError, "valueerror": ValueError,
              "keyerror": KeyError, "typeerror": TypeError}

    def git(*args, **kw):
        if args[:3] == ("ls-remote", "--heads", f"https://github.com/{CODE_REPO}.git"):
            w.protokoll_git.append((args, dict(kw)))
            fern_fragen.append(args)
            if befund != "treffer":
                raise fehler[befund]("Code-origin Testantwort unlesbar")
            return SimpleNamespace(stdout=f"{'d' * 40}\trefs/heads/{w.zweig}\n", stderr="", returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    if lesend:
        text = _ende6049(w, True)
        assert "Tor gesperrt" in text
    else:
        with pytest.raises(ot.Abbruch) as exc:
            _ende6049(w)
        text = str(exc.value)
    assert ("Code-origin" if befund == "treffer" else "Testantwort unlesbar") in text
    assert fern_fragen == [("ls-remote", "--heads", f"https://github.com/{CODE_REPO}.git", "ticket/2118-*")]
    assert w.state == "OPEN" and w.effects == []
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


@pytest.mark.parametrize("weg", ["alt", None])
@pytest.mark.parametrize("lesend", [False, True])
@pytest.mark.parametrize("befund", ["treffer", "json", "objekt", "schluessel", "typ", "abbruch", "oserror"])
@pytest.mark.parametrize("verworfen", [False, True])
def test_6049_gemergter_code_antrag_sperrt(tmp_path, monkeypatch, weg, lesend, befund, verworfen):
    w = _Alt6049(tmp_path, monkeypatch, weg=weg)
    w.p_branch = weg == "alt"  # Weg `alt` braucht neben dem Ruhe-Vermerk einen (gelandeten) Papier-Zweig, sonst ist er `None`.
    original_gh = w.gh

    def gh(*args):
        if args[:2] == ("pr", "list") and args[-2:] == ("--repo", CODE_REPO):
            w.calls.append(("gh", *args))
            if befund in ("abbruch", "oserror"):
                raise (ot.Abbruch if befund == "abbruch" else OSError)("Code-Antrag Testantwort unlesbar")
            return {"treffer": json.dumps([_pr(w.zweig)]), "json": "{",
                    "objekt": "{}", "schluessel": "[{}]", "typ": "[null]"}[befund]
        return original_gh(*args)

    monkeypatch.setattr(w, "gh", gh)
    if lesend:
        text = _ende6049(w, True, verworfen=verworfen)
        assert "Tor gesperrt" in text
    else:
        with pytest.raises(ot.Abbruch) as exc:
            _ende6049(w, verworfen=verworfen)
        text = str(exc.value)
    if befund == "treffer":
        assert "projekt:ks-bau" in text and "fehlt" in text
        # V7 B'5.5: Verwerfen ist nicht mehr gesperrt; fehlende Weg-Marke bleibt Schutz.
        if weg == "alt":
            assert "Ruhe-Vermerk" in text and "widersprechen" in text and "von Hand klaeren" in text
        else:
            assert "Marke setzen" in text and "derselbe Befehl" in text and "Code-Weg" in text
        if weg == "alt":
            assert "Marke setzen" not in text and "derselbe Befehl" not in text
    assert any(c[:3] == ("gh", "pr", "list") and c[-2:] == ("--repo", CODE_REPO) for c in w.calls)
    assert w.state == "OPEN" and w.effects == []
    assert not any(a[0] == "fetch" for a, _ in w.protokoll_git)


class _Auf(_FakeAufRuhe):
    """Repo-getrennte Fern-/Lokal-Zweige; Anlage/Kopf aus vorhandenen Auf-Fakes."""
    def __init__(self, tmp_path, monkeypatch, vermerk, code=True, papier=True):
        super().__init__(tmp_path, monkeypatch)
        self.ruhe_vermerk = vermerk
        self.fern = {self.klon: code, self.haupt: papier}
        self.lokal = set()
        self.belegt = True
        self.auf_git = []
        self.angelegte_zweige = {}          # (Repo, Name) -> Kopf aus `git branch <name> <sha>`

    def weg_kommentare(self, nr):
        return super().weg_kommentare(nr) if self.ruhe_vermerk else []

    def gh(self, *args):
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            return json.dumps({"labels": [{"name": "projekt:ks-bau"}] if self.belegt else [],
                               "comments": self.weg_kommentare(args[2])})
        return super().gh(*args)

    def git(self, *args, cwd=ot.ROOT, **kw):
        p = Path(cwd)
        self.auf_git.append((args, p))
        if args[0] == "branch" and len(args) == 3 and not args[1].startswith("-"):
            self.angelegte_zweige[(p, args[1])] = args[2]
            return SimpleNamespace(stdout="", returncode=0)
        if args[:3] == ("rev-parse", "--verify", "--quiet"):
            sha = self.angelegte_zweige.get((p, args[3].removeprefix("refs/heads/")), "")
            return SimpleNamespace(stdout=sha, returncode=0 if sha else 1)
        if args[:2] == ("branch", "--list"):
            return SimpleNamespace(stdout=self.zweig if p in self.lokal else "", returncode=0)
        if args[:3] == ("ls-remote", "--heads", "origin"):
            return SimpleNamespace(stdout=(f"{'c' * 40}\trefs/heads/{self.zweig}\n" if self.fern.get(p) else ""), returncode=0)
        return super().git(*args, cwd=cwd, **kw)


def _auf_pruefen(w, code, papier):
    assert ot.main(["auf", "2700"], naht=w) == 0
    create, = [c for c in w.log if c[:3] == ("orca", "worktree", "create")]
    assert create[create.index("--branch") + 1] == w.zweig
    assert create[create.index("--base-branch") + 1] == ("origin/" + w.zweig if code else "origin/main")
    assert "-2" not in create[create.index("--branch") + 1]
    assert [a[:2] for a in w.papier_add] == ([(w.zweig, "origin/" + w.zweig)] if papier else [])
    if code:
        assert (("rev-parse", "HEAD"), w.basis() / "2700") in w.auf_git
    if papier:
        assert (("rev-parse", "HEAD"), Path(w.papier_soll("2700"))) in w.auf_git
        assert w.unterlaeufe == []


@pytest.mark.parametrize("vermerk", [False, True])
def test_auf_nur_papier_zweig_setzt_papier_auf_und_sagt_es(tmp_path, monkeypatch, capsys, vermerk):
    """T7-95: gesichertes Papier nicht verlieren, Code-Neustart ab main sichtbar machen."""
    w = _Auf(tmp_path, monkeypatch, vermerk, code=False)
    _auf_pruefen(w, False, True)
    text = capsys.readouterr().out
    assert "HINWEIS:" in text and w.zweig in text and "Code-Ordner ab origin/main" in text


@pytest.mark.parametrize("vermerk", [False, True])
def test_auf_nur_code_zweig_setzt_code_auf(tmp_path, monkeypatch, vermerk):
    """T7-96: gesicherter Code wird auch ohne Ruhe-Vermerk statt main aufgesetzt."""
    _auf_pruefen(_Auf(tmp_path, monkeypatch, vermerk, papier=False), True, False)


@pytest.mark.parametrize("vermerk", [False, True])
def test_auf_fall_5280_beide_zweige_ohne_vermerk(tmp_path, monkeypatch, vermerk):
    """T7-97: Fall 5280, beide Koepfe auf origin, kein neuer -2-Zweig/kein Papier-Abbruch."""
    _auf_pruefen(_Auf(tmp_path, monkeypatch, vermerk), True, True)


def _commits_auf_origin(repo, zweig, seite, anzahl=25):
    """Legt `anzahl` echte Commits mit Datei-Inhalt auf `origin/<zweig>` an und loescht lokal + Tracking-Ref."""
    daten = []
    for i in range(1, anzahl + 1):
        inhalt = f"{seite}-commit-{i}\n".encode("utf-8")
        vorfahr = "from refs/heads/main^0\n" if i == 1 else ""
        daten.append(
            f"commit refs/heads/{zweig}\n"
            f"committer t <t@t> {1700000000 + i} +0000\n"
            f"data {len(f'c{i}')}\nc{i}\n"
            f"{vorfahr}"
            f"M 100644 inline stand.txt\n"
            f"data {len(inhalt)}\n".encode("utf-8") + inhalt + b"\n"
        )
    p = subprocess.run(
        ["git", "fast-import", "--quiet"],
        cwd=str(repo), input=b"".join(daten), capture_output=True, timeout=30,
        check=False, **verborgen_kwargs(),
    )
    assert p.returncode == 0, p.stderr.decode("utf-8", errors="replace")
    _g(repo, "push", "origin", zweig)
    sha = _g(repo, "rev-parse", f"refs/heads/{zweig}").strip()
    _g(repo, "branch", "-D", zweig)
    _g(repo, "update-ref", "-d", f"refs/remotes/origin/{zweig}")
    return sha


class _AufEchtGit(FakeB2Auf):
    """T7-97 (Audit Einwand 2): zwei echte bare-Repos + Klone, 25 echte Commits auf origin, echtes `git worktree add`."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        shutil.rmtree(self.klon)
        shutil.rmtree(self.haupt)
        self.ks_bare = _bare(tmp_path, "ks-bau")
        self.alt_bare = _bare(tmp_path, "kalter-stern")
        self.klon = _klonen(self.ks_bare, self.ablage / "ks-bau" / "_haupt")
        self.haupt = _klonen(self.alt_bare, tmp_path / "papier-haupt")
        self.code_sha = _commits_auf_origin(self.klon, self.zweig, "code", 25)
        self.papier_sha = _commits_auf_origin(self.haupt, self.zweig, "papier", 25)

    def gh(self, *args):
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            return json.dumps({"labels": [{"name": "projekt:ks-bau"}], "comments": []})
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": []})
        return super().gh(*args)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        p = Path(cwd)
        if p == ot.ROOT:
            if args == ("remote", "get-url", "origin"):
                return SimpleNamespace(stdout="https://github.com/o/kalter-stern.git\n", returncode=0)
            if args[:2] == ("worktree", "list"):
                return SimpleNamespace(stdout="", returncode=0)
            return super().git(*args, cwd=cwd, erlaubt=erlaubt, **kw)
        if args[:2] == ("rev-parse", "--path-format=absolute") and "--git-path" in args and "index" in args:
            return super().git(*args, cwd=cwd, erlaubt=erlaubt, **kw)
        res = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
            cwd=str(p), capture_output=True, text=True, timeout=30,
            stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs(),
        )
        if res.returncode not in erlaubt:
            raise ot.Abbruch(f"git {' '.join(args)} Exit {res.returncode}: {res.stderr.strip()}")
        if args[:3] == ("worktree", "add", "-b") and p == self.haupt:
            pfad = Path(args[4])
            self.kinder[pfad] = {
                "id": "kind::" + str(pfad), "path": str(pfad), "branch": "refs/heads/" + args[3],
                "repoId": self.repo_id(self.haupt), "childWorktreeIds": [], "parentWorktreeId": None,
            }
        return SimpleNamespace(stdout=res.stdout, stderr=res.stderr, returncode=res.returncode)

    def orca(self, *args):
        if args[:2] == ("worktree", "create"):
            self.log.append(("orca", *args))
            ordner = self.basis_dir / args[args.index("--name") + 1]
            ordner.parent.mkdir(parents=True, exist_ok=True)
            branch = args[args.index("--branch") + 1]
            basis = args[args.index("--base-branch") + 1]
            # Wie gemessen: ein lokaler Zweig auf dem Basis-Commit wird ausgecheckt, sonst neu angelegt.
            steht = _g(self.klon, "for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}").strip()
            if steht == _g(self.klon, "rev-parse", basis).strip():
                _g(self.klon, "worktree", "add", str(ordner), branch)
            else:
                _g(self.klon, "worktree", "add", "-b", branch, str(ordner), basis)
            self.ziele.append((ordner, branch))
            selektor = None if "--no-parent" in args else args[args.index("--parent-worktree") + 1]
            self.kind_eltern = selektor[3:] if selektor is not None and selektor.startswith("id:") else None
            return {"worktree": {"path": str(ordner)}}
        return super().orca(*args)


def test_auf_fall_5280_beide_zweige_ohne_vermerk_mit_echten_commits(tmp_path, monkeypatch):
    """T7-97 (Audit 8b8145886679 Einwand 2): Beispiel 1 mit echten 25 Commits auf beiden origin-Repos."""
    w = _AufEchtGit(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    code_ordner = w.basis_dir / "2700"
    papier_ordner = Path(w.papier_soll("2700"))
    for ordner, repo, sha, seite in (
        (code_ordner, w.klon, w.code_sha, "code"),
        (papier_ordner, w.haupt, w.papier_sha, "papier"),
    ):
        assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == w.zweig
        assert _g(ordner, "rev-list", "--count", "origin/main..HEAD").strip() == "25"
        assert _g(ordner, "rev-parse", "HEAD").strip() == sha
        assert _g(ordner, "rev-parse", f"origin/{w.zweig}").strip() == sha
        assert (ordner / "stand.txt").read_text(encoding="utf-8") == f"{seite}-commit-25\n"
        assert "-2" not in _g(repo, "branch", "-a")


@pytest.mark.parametrize("vermerk", [False, True])
@pytest.mark.parametrize("seite", ["code", "papier"])
def test_auf_lokaler_zweig_ohne_ordner_bricht_ab(tmp_path, monkeypatch, capsys, vermerk, seite):
    """T7-98: lokale ungesicherte Commits sperren vor fetch/repo_id/create, statt Orca-Zahl-Suffix."""
    w = _Auf(tmp_path, monkeypatch, vermerk)
    w.lokal.add(w.klon if seite == "code" else w.haupt)
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "ruhen --ticket 2700" in capsys.readouterr().err
    assert not any(c[:3] == ("orca", "worktree", "create") for c in w.log)
    assert w.papier_add == []
    assert not any(anlegen for _, anlegen in w.repo_aufrufe)
    assert not any(args == ("fetch", "origin") for args, _ in w.auf_git)


def test_auf_nur_papier_zweig_ohne_beleg_bleibt_nicht_eindeutig(tmp_path, monkeypatch, capsys):
    """T7-99: Papier allein ohne Marke/Vermerk bleibt unklar, wird nicht ks-bau zugeordnet."""
    w = _Auf(tmp_path, monkeypatch, False, code=False)
    w.belegt = False
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "nicht eindeutig" in capsys.readouterr().err
    assert w.log == [] and w.papier_add == []


@pytest.mark.parametrize("farbe", [None, "ROT"])
def test_ende_rote_papier_marke_bleibt_trotz_spaeterem_gruenem_code_lauf(tmp_path, monkeypatch, capsys, farbe):
    """T7-100: gruener Code nach Papier-Landung ersetzt keinen gruenen Papier-Nachweis."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.praxis = [_landung("code"), _landung("papier", 4)]
    if farbe:
        w.praxis.append(_marke("papier", farbe, 5))
    w.praxis.append(_marke("code", tag=7))
    # V7: #5826 E1, Hans 2026-12-29: Papier-Marke meldet statt zu halten.
    assert _ende(w, "--hans-wort", "ja") == 0
    text = capsys.readouterr().out
    assert "--art papier" in text and ("Marke rot" if farbe else "keine Marke art=papier") in text
    assert w.state == "CLOSED" and not w.target.exists() and not w.papier.exists()


@pytest.mark.parametrize("ohne_ordner", [True, False])
def test_praxis_papier_marke_fehlt_handgriff_mit_und_ohne_ordner(tmp_path, monkeypatch, ohne_ordner):
    """T7-100 / Audit 3427661fcc22 cr-2: vor dem Papier-Lauf fehlende Ordner wieder aufsetzen."""
    w = _FakeTor(tmp_path, monkeypatch)
    code = ot.code_seite(w, w.target)
    w.papier_prs = [_pr(w.zweig)]
    w.praxis = [_marke("code", tag=7)]
    if ohne_ordner:
        w.papier.rmdir()
        w.target.rmdir()
    frei, text = ot.praxis_freigabe(w, "2118", ohne_ordner=ohne_ordner, code=code)
    handgriff = ("im Ticket-Ordner: python scripts/praxis_lauf.py 2118"
                 " (bei Papier: im Ticket-Ordner: python scripts/praxis_lauf.py 2118 --art papier)")
    if ohne_ordner:
        handgriff = "Ticket-Ordner fehlt: zuerst python scripts/orca_ticket.py auf 2118, dann " + handgriff
    # V7: #5826 E1, Hans 2026-12-29: Handgriff bleibt, Marke ist nur Hinweis.
    assert frei is True
    # V7: #5826 E1, Hans 2026-12-29: Landungsgrund nicht durch Marken-Hinweis ersetzen.
    assert text == "Praxis-Lauf: Landungsbelege geprueft\nHinweis: Praxis-Lauf: keine Marke art=papier fuer die Papier-Seite; " + handgriff
    assert w.effects == [] and w.state == "OPEN"


def test_praxis_alt_marke_fehlt_ohne_ordner_handgriff_bleibt_alt(tmp_path, monkeypatch):
    """T7-100 / Audit 47018528167a cr-1: Alt-Tor bleibt zu, ohne ks-bau-Neustart im Handgriff."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.praxis = []
    w.code_prs = w.papier_prs = [_pr(w.zweig)]
    w.papier.rmdir()
    w.target.rmdir()
    frei, text = ot.praxis_freigabe(w, "2118", code=None, ohne_ordner=True)
    # V7: #5826 E1, Hans 2026-12-29: Alt-Weg meldet statt zu halten; Handgriff bleibt alt.
    assert frei is True
    assert "orca_ticket.py auf" not in text
    # V7: #5826 E1, Hans 2026-12-29: Landungsgrund bleibt neben dem Hinweis erhalten.
    assert text == ("Praxis-Lauf: Landungsbelege geprueft\nHinweis: Praxis-Lauf: keine Marke; "
                    "im Ticket-Ordner: python scripts/praxis_lauf.py 2118"
                    " (bei Papier: im Ticket-Ordner: python scripts/praxis_lauf.py 2118 --art papier)")
    assert any(c[:3] == ("gh", "pr", "list") for c in w.calls)
    assert w.effects == [] and w.state == "OPEN"


@pytest.mark.parametrize("papier", [False, True])
def test_ende_ohne_papier_landung_verlangt_keine_papier_marke(tmp_path, monkeypatch, papier):
    """T7-101: #5032 ohne Papier bleibt frei; #5532 mit gruener Papier-Marke ebenfalls."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.praxis = [_landung("code")]
    if papier:
        w.praxis += [_landung("papier", 4), _marke("papier", tag=5)]
    w.praxis.append(_marke("code", tag=7))
    assert _ende(w, "--hans-wort", "ja") == 0
    assert w.state == "CLOSED"


@pytest.mark.parametrize(
    "fall,herkunft",
    [
        ("rein", "kalter-stern"),
        ("rein", "ks-bau"),
        ("code-pr", "kalter-stern"),
        ("papier-pr", "kalter-stern"),
        ("landung", "kalter-stern"),
        ("rote-marke", "kalter-stern"),
        ("code-zweig", "kalter-stern"),
    ],
)
def test_ende_nie_begonnenes_ks_bau_ticket_schliesst_ohne_praxis_marke(tmp_path, monkeypatch, fall, herkunft):
    """T7-101 (Audit 8b8145886679 cr-3): Ausnahme #4324 fuer nie begonnene ks-bau-Tickets."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier.rmdir()
    w.target.rmdir()
    w.p_reg = w.p_branch = w.klon_wt = w.entry = w.branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    w.praxis = []
    w.code_prs = []
    w.papier_prs = []
    if fall == "code-pr":
        w.code_prs = [_pr(w.zweig)]
    elif fall == "papier-pr":
        w.papier_prs = [_pr(w.zweig)]
    elif fall == "landung":
        w.praxis = [_landung("code")]
    elif fall == "rote-marke":
        w.praxis = [_marke("code", "ROT")]
    elif fall == "code-zweig":
        w.branch = True
    original_git, original_gh = w.git, w.gh

    def git(*args, **kw):
        if args == ("remote", "get-url", "origin") and Path(kw.get("cwd", ot.ROOT)) == ot.ROOT:
            return SimpleNamespace(stdout=f"https://github.com/o/{herkunft}.git", returncode=0)
        # Die nun unabhaengige LEER-Pruefung liest auch den gemeinsamen Klon.
        if args == ("status", "--porcelain", "--untracked-files=all") and Path(kw["cwd"]) == w.klon:
            return SimpleNamespace(stdout="", returncode=0)
        if args[:2] == ("rev-list", "--count") and Path(kw["cwd"]) == w.klon:
            return SimpleNamespace(stdout="1" if fall == "code-zweig" else "0", returncode=0)
        return original_git(*args, **kw)

    def gh(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": m} for m in w.marken]})
        return original_gh(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "gh", gh)
    erkennen_aufrufe = []
    original_erkennen = ot.weg_erkennen

    def spy_erkennen(*a, **k):
        erkennen_aufrufe.append(a)
        return original_erkennen(*a, **k)

    monkeypatch.setattr(ot, "weg_erkennen", spy_erkennen)
    if fall == "rein":
        pruef = ot.ohne_ordner_beenden(w, "2118", None, True, ordnerlos_erlaubt=True)
        assert "Praxis-Tor entfaellt" in pruef and CODE_REPO in pruef and PAPIER_REPO in pruef
        assert len(erkennen_aufrufe) == 1
        assert w.state == "OPEN" and w.effects == []
        erkennen_aufrufe.clear()
        text = ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert "Praxis-Tor entfaellt" in text and CODE_REPO in text and PAPIER_REPO in text
        assert len(erkennen_aufrufe) == 1
        assert w.state == "CLOSED"
        # Vorgabe des neuen Parameters bleibt False: direkter Aufruf ohne ihn sperrt weiter.
        frei_direkt, _ = ot.praxis_freigabe(w, "2118", ohne_ordner=True, code=ot.code_seite(w))
        assert frei_direkt is False
    elif fall in ("code-pr", "papier-pr", "rote-marke"):
        # V7: #5826 E1, Hans 2026-12-29: fehlende/rote Marke meldet und schliesst.
        text = ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert w.state == "CLOSED", text
        assert "Hinweis:" in next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))
    else:
        with pytest.raises(ot.Abbruch):
            ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        assert w.state == "OPEN" and w.effects == []


@pytest.mark.parametrize("origin", ["zweig", "unlesbar", "warnung", "exit", "leer"])
@pytest.mark.parametrize("lesend", [False, True])
def test_ende_ohne_klon_prueft_code_origin(tmp_path, monkeypatch, origin, lesend):
    """T7-101 / cr-2: fehlender Klon ist kein Beweis fuer einen leeren Code-origin."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier.rmdir()
    w.target.rmdir()
    shutil.rmtree(w.klon)
    w.p_reg = w.p_branch = w.klon_wt = w.entry = w.branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    w.praxis = w.code_prs = w.papier_prs = []
    original_git, original_gh = w.git, w.gh
    fern_aufrufe = []

    def git(*args, **kw):
        if args[:3] == ("ls-remote", "--heads", f"https://github.com/{CODE_REPO}.git"):
            fern_aufrufe.append(args)
            if origin == "unlesbar":
                raise ot.Abbruch("Code-origin nicht lesbar")
            return SimpleNamespace(stdout=(f"{'c' * 40}\trefs/heads/{w.zweig}\n" if origin == "zweig" else ""),
                                   stderr="warning: unvollstaendig" if origin == "warnung" else "",
                                   returncode=128 if origin == "exit" else 0)
        return original_git(*args, **kw)

    def gh(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": m} for m in w.marken]})
        return original_gh(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "gh", gh)
    if origin == "leer" or lesend:
        text = ot.ohne_ordner_beenden(w, "2118", None if lesend else "ja", lesend, ordnerlos_erlaubt=True)
        assert ("Praxis-Tor entfaellt" in text) == (origin == "leer")
    else:
        with pytest.raises(ot.Abbruch) as exc:
            ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        text = str(exc.value)
    assert len(fern_aufrufe) == 1
    if origin == "zweig":
        assert w.zweig in text and "Code-origin" in text
    assert w.state == ("CLOSED" if origin == "leer" and not lesend else "OPEN")
    if origin != "leer" or lesend:
        assert w.effects == []


def test_alt_ohne_klon_bekommt_keine_neue_fern_abfrage(tmp_path, monkeypatch):
    """T7-101 / cr-2: die zusaetzliche Code-origin-Lesung gilt nie fuer unbelegte Alt-Tickets."""
    w = _Ordnerlos(tmp_path, monkeypatch, weg=None, herkunft="kalter-stern")
    shutil.rmtree(w.klon)
    original_git = w.git

    def git(*args, **kw):
        assert not (args[:2] == ("ls-remote", "--heads") and "https://github.com/" in args[2])
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot._ordnerlos_weg_befund(w, "2118") == (None, True)
    assert w.effects == []


@pytest.mark.parametrize("seite", ["code", "papier", "lokal"])
def test_auf_titel_suchfehler_nennt_angelegtes_ticket(tmp_path, monkeypatch, capsys, seite):
    """T7-98 / cr-1: auch vor fetch entstandene Suchfehler nennen das bereits angelegte Ticket."""
    w = _Auf(tmp_path, monkeypatch, False, code=False, papier=False)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    original_git = w.git

    def git(*args, cwd=ot.ROOT, **kw):
        if args[:2] == ("branch", "--list") and Path(cwd) == w.klon and seite == "lokal":
            return SimpleNamespace(stdout=w.zweig, returncode=0)
        if args[:3] == ("ls-remote", "--heads", "origin") and Path(cwd) == (w.klon if seite == "code" else w.haupt):
            raise ot.Abbruch("Suchfehler auf origin")
        return original_git(*args, cwd=cwd, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "--titel", "Neues Ticket", "--eigenstaendig"], naht=w) == 1
    text = capsys.readouterr().err
    assert "Ticket #2701 angelegt" in text and "Ordner nicht" in text
    assert text.count("Ticket #2701 angelegt") == 1
    assert not any(c[:3] == ("orca", "worktree", "create") for c in w.log)
    assert w.papier_add == [] and not any(anlegen for _, anlegen in w.repo_aufrufe)
    assert not any(args == ("fetch", "origin") for args, _ in w.auf_git)


@pytest.mark.parametrize("unklar", [False, True])
@pytest.mark.parametrize("lesend", [False, True])
def test_ende_alt_ersatzaufruf_bleibt_lesend_oder_hat_platzhalter(tmp_path, monkeypatch, unklar, lesend):
    """T7-92 / cr-4: --pruefen bleibt lesend; ein wirkender Ersatz hat kein ausfuehrbares Hans-Wort."""
    w = _Ordnerlos(tmp_path, monkeypatch)
    original_git = w.git

    def git(*args, **kw):
        if unklar and Path(kw.get("cwd", ot.ROOT)) == w.klon:
            raise ot.Abbruch("Klon nicht lesbar")
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    if not unklar:
        w.p_reg = True  # #6049: eindeutige Alt-Tickets verweisen nur mit Papier-Worktree weiter.
    if lesend:
        text = ot.ohne_ordner_beenden(w, "2118", None, True, ordnerlos_erlaubt=True)
        assert "--pruefen" in text and "--hans-wort" not in text
    else:
        with pytest.raises(ot.Abbruch) as exc:
            ot.ohne_ordner_beenden(w, "2118", "ja", False, ordnerlos_erlaubt=True)
        text = str(exc.value)
        assert "--hans-wort <WORT>" in text
        assert "'<WORT>'" not in text and '"<WORT>"' not in text
    assert w.effects == [] and w.state == "OPEN"


def test_auf_alt_titel_ersatzaufruf_quotet_powershell(tmp_path, monkeypatch, capsys):
    """T7-91 / cr-3: PowerShell darf Dollar, Semikolon und beide Anfuehrungszeichen nicht auswerten."""
    w = FakeAuf(tmp_path, monkeypatch)
    w.herkunft[ot.ROOT] = "https://github.com/o/ks-bau.git"
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    titel = 'Preis $5; "neu" und Hans\' Bau'
    assert ot.main(["auf", "--titel", titel, "--eigenstaendig"], naht=w) == 1
    text = capsys.readouterr().err
    skript = str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py")
    assert "python '" + skript.replace("'", "''") + "' auf" in text
    assert "--titel 'Preis $5; \"neu\" und Hans'' Bau'" in text
    assert w.log == [] and w.effects == []


@pytest.mark.parametrize("fall", ["titel", "weglos", "ks-bau"])
def test_auf_aus_ks_bau_baum_erlaubt_neues_und_ks_bau_ticket(tmp_path, monkeypatch, capsys, fall):
    """T7-91 (Audit 0262bff60129 gc-r0-s1-v0-2): Positivfaelle aus ks-bau-Baum bei leerem Schalter."""
    w = _Auf(tmp_path, monkeypatch, vermerk=False, code=(fall == "ks-bau"), papier=False)
    w.belegt = fall == "ks-bau"
    w.herkunft[ot.ROOT] = "https://github.com/o/ks-bau.git"
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    args = ["auf", "--titel", "Neues ks-bau Ticket", "--eigenstaendig"] if fall == "titel" else ["auf", "2700"]
    assert ot.main(args, naht=w) == 0
    aus = capsys.readouterr()
    sperre = str(w.grundkopie_pfad("kalter-stern") / "scripts" / "orca_ticket.py")
    assert sperre not in aus.err and sperre not in aus.out
    assert "KS_TICKET_WEG" not in aus.err and "ABBRUCH" not in aus.err
    creates = [c for c in w.log if c[:3] == ("orca", "worktree", "create")]
    assert len(creates) == 1
    assert creates[0][creates[0].index("--repo") + 1] == "id:repo-ks-bau"


@pytest.mark.parametrize("fall", ["fehlt", "rot", "alt", "unlesbar", "gruen"])
def test_ende_papier_antrag_ohne_telemetrie_braucht_gruene_papier_marke(tmp_path, monkeypatch, capsys, fall):
    """T7-102, V7 W13-D4: Funde stoppen; unlesbares mergedAt erlaubt nur Schliessen mit belegtem Vermerk."""
    w = _FakeTor(tmp_path, monkeypatch)
    w.papier_prs = [dict(_pr(w.zweig), mergedAt="unlesbar" if fall == "unlesbar" else "2026-12-05T00:00:00Z")]
    w.praxis = [_landung("code")]
    if fall != "fehlt":
        w.praxis.append(_marke("papier", "ROT" if fall == "rot" else "GRUEN", 4 if fall == "alt" else 6))
    w.praxis.append(_marke("code", tag=7))
    # V7: #5826 E1, Hans 2026-12-29: Marken-Hinweise schliessen, Ausfall nur mit Vermerk.
    assert _ende(w, "--hans-wort", "ja") == 0
    ausgabe = capsys.readouterr()
    if fall == "unlesbar":
        # Ausfall ist keine gruene Freigabe: die sonst echten Raeumwirkungen bleiben verboten.
        assert "Ticket zu, Räumen ausgesetzt:" in ausgabe.out
        assert w.state == "CLOSED" and w.target.exists() and w.papier.exists()
        assert w.entry and w.branch
        assert len([k for k in w.praxis if k["body"].startswith("<!-- ks-praxis-ausfall #2118 ")]) == 1
    elif fall != "gruen":
        assert "Hinweis:" in ausgabe.out and "--art papier" in ausgabe.out
        assert w.state == "CLOSED"
        assert "Hinweis:" in next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "close"))
    else:
        assert w.state == "CLOSED"
