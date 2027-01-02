"""#6080: echte Fern-Aufrufer bis zur ersetzten Orca-Prozessgrenze.

V5: ohne -n gemaess Bauauftrag; kein echtes Orca/PowerShell/zweiter Rechner.
Gefangener Fehler vor RED: terminal create startet kalter-stern statt ks-bau.
Schemas: klon_pfad und TicketOrdnerSuche.ist_fern_ticket (bestehende Konsumenten).
"""
import base64
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts import orca_ticket as ot


class GrenzeErreicht(BaseException):
    pass


class FernNaht:
    def __init__(self):
        self.repos = [
            {"id": "alt", "path": "D:/test/alt", "gitRemoteIdentity":
             {"canonicalKey": ot.KS_KENNUNG}},
            {"id": "bau", "path": "D:/test/bau", "gitRemoteIdentity":
             {"canonicalKey": "github.com/Hans-Henschel/ks-bau"}},
        ]
        self.eintraege = [self.ordner("bau", "D:/test/alt.worktrees/6080")]
        self.calls, self.git_calls = [], []
        self.herkunft = "ks-bau"
        self.liste_lesbar = True

    @staticmethod
    def ordner(repo, pfad):
        return {"id": repo + "::" + pfad, "repoId": repo, "path": pfad,
                "branch": "refs/heads/ticket/6080-test", "hostId": "local"}

    def orca(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("repo", "list"):
            return {"repos": self.repos}
        if args[:2] == ("worktree", "list"):
            if not self.liste_lesbar:
                raise ot.Abbruch("Liste nicht lesbar")
            return {"worktrees": self.eintraege, "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:2] == ("terminal", "create"), args
        raise GrenzeErreicht()

    def git(self, *args, **kwargs):
        self.git_calls.append((args, kwargs))
        if args == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/" + self.herkunft + ".git")
        assert args == ("merge-base", "HEAD", "origin/main")
        return SimpleNamespace(stdout=("a" if Path(kwargs.get("cwd", ot.ROOT)) == ot.ROOT else "b") * 40)

    def grundkopie_pfad(self, projekt):
        return "D:/caller/" + projekt


@pytest.fixture
def fern(monkeypatch):
    monkeypatch.setattr(ot, "lade_rechner", lambda: {"ziel": {"klon": "D:/test/alt"}})
    monkeypatch.setattr(ot, "eltern_selektor", lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("kein Starter")))
    monkeypatch.setattr(ot, "planer_zuordnen", lambda *a, **k: [])
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    return FernNaht()


def lauf(fern, befehl="ende", *, pruefen=True):
    args = SimpleNamespace(rechner="ziel", ticket="6080", nr="6080", hans_wort="ja", pruefen=pruefen,
                           rolle=None, agent=None, model=None, selbst=False, abbrechen=False,
                           geprueft=False, trotzdem=False, selbst_lauf=None, zeichen=None)
    if befehl == "neustart":
        return ot.fern_neustart(fern, args, "test-session")
    return {"ende": ot.fern_beenden, "ruhen": ot.fern_ruhen}[befehl](fern, args)


def terminal(fern, index=0):
    return [c for c in fern.calls if c[:2] == ("terminal", "create")][index]


def code(fern, index=0):
    cmd = terminal(fern, index)[-1]
    return base64.b64decode(re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", cmd)[1]).decode()


@pytest.fixture
def ordnerlos(fern, monkeypatch):
    """Orca liefert im ersten Lauf den echten Ordner-fehlt-Drahtbeleg.

    V4: Weg-Erkennung/Ortsfreigabe sind hier Eingaben; geprueft wird deren
    Weitergabe durch die echten Fern-Aufrufer bis zum zweiten terminal create.
    """
    fern.eintraege = []
    orca = fern.orca
    freigaben = []

    def antwort(*args, **kwargs):
        if args[:2] == ("terminal", "create"):
            if any(c[:2] == ("terminal", "create") for c in fern.calls):
                return orca(*args, **kwargs)
            fern.calls.append(args)
            return {"terminal": {"handle": "test-terminal"}}
        if args[:2] == ("terminal", "read"):
            fern.calls.append(args)
            return {"terminal": {"tail": [
                'KS_ENDE_FEHLER ' + json.dumps("Abbruch: am Rechner ziel kein Ordner zu #6080; nichts geaendert"),
                'KS_ENDE_ZUSTAND ' + json.dumps({"ordnerlos": [], "zweige": [], "ordner": []}),
                'KS_ENDE_EXIT 1'], "nextCursor": 1, "status": "exited"}}
        if args[:2] == ("terminal", "close"):
            fern.calls.append(args)
            return {}
        return orca(*args, **kwargs)

    monkeypatch.setattr(fern, "orca", antwort)
    monkeypatch.setattr(fern, "gh", lambda *a: json.dumps({"state": "OPEN"}), raising=False)
    monkeypatch.setattr(ot, "ordnerlos_pruefen", lambda *a, **k: freigaben.append((a, k)))
    return freigaben


@pytest.mark.parametrize("weg,herkunft", [("alt", "ks-bau"), (None, "ks-bau"), (None, "kalter-stern"),
                                          ("ks-bau", "ks-bau"), ("unklar", "ks-bau")])
def test_6080_ruhen_ordnerlos_waehlt_nach_weg(fern, ordnerlos, monkeypatch, capsys, weg, herkunft):
    # Fehler: ein unklarer Weg wird nicht erkannt und startet ein zweites Terminal.
    fern.herkunft = herkunft
    erkannt = []
    fehler = ot.Abbruch("Weg unklar")

    def erkenne(naht, nr):
        assert len(ordnerlos) == 1  # Weg erst nach Ortsfreigabe lesen.
        assert naht is fern and nr == "6080"
        erkannt.append(weg)
        if weg == "unklar":
            raise fehler
        return weg

    monkeypatch.setattr(ot, "_ordnerlos_weg", erkenne)
    # Wie die echte Naht: ohne Weg fragt ruhen den Papier-Ort ab (#6533).
    monkeypatch.setattr(fern, "papier_soll", lambda nr: Path("D:/test/papier") / nr, raising=False)
    if weg == "unklar":
        with pytest.raises(ot.Abbruch) as exc:
            lauf(fern, "ruhen")
        assert exc.value is fehler
        assert sum(c[:2] == ("terminal", "create") for c in fern.calls) == 1
    elif weg is None and herkunft == "ks-bau":
        # V7 (#6533): ohne erkannten Weg Abbruch am Aufrufer statt zweitem Terminal.
        # Aus dem kalter-stern-Skript (Vertrag 6) laeuft der zweite Lauf wie bisher (else-Zweig).
        with pytest.raises(ot.Abbruch, match="kalter-stern-Hauptordner"):
            lauf(fern, "ruhen")
        assert sum(c[:2] == ("terminal", "create") for c in fern.calls) == 1
    else:
        with pytest.raises(GrenzeErreicht):
            lauf(fern, "ruhen")
        # V7 (#6533): ruhen nimmt in beiden Laeufen den ks-bau-Code, auch bei Weg alt.
        erwartet = "bau"
        t = terminal(fern, 1)
        assert t[t.index("--worktree") + 1] == "path:D:/test/" + erwartet
        assert "Set-Location -LiteralPath 'D:/test/" + erwartet + "'" in t[-1]
        assert "_ks_klon = 'D:/test/" + erwartet + "'" in code(fern, 1)
        # V7: Vertrag prueft Einstieg und Freigabe, nicht die genaue Aufruf-Schreibweise.
        assert "fern_ruhen_vor_ort(" in code(fern, 1)
        assert "ordnerlos_erlaubt=True" in code(fern, 1)
        # V7 (#6533): ohne Alt-Code-Wahl kein kalter-stern-Hinweis; die Alt-Zusage prueft neustart unten.
        assert "kalter-stern" not in capsys.readouterr().err
    assert erkannt == [weg]
    assert "ordnerlos_erlaubt=False" in code(fern)
    assert "path:D:/test/bau" in terminal(fern)


@pytest.mark.parametrize("weg", ["alt", None])
def test_6080_ende_ordnerlos_bleibt_bei_ks_bau(fern, ordnerlos, monkeypatch, capsys, weg):
    # Absicherung: kein Alt-Routing fuer ende; #6049 schliesst Alt-Tickets selbst.
    erkannt = []
    monkeypatch.setattr(ot, "_ordnerlos_weg", lambda *a: erkannt.append(weg) or weg)
    with pytest.raises(GrenzeErreicht):
        lauf(fern, "ende")
    assert len(ordnerlos) == 1
    # V7: ende muss ks-bau waehlen; zusaetzliche lesende Weg-Pruefungen sind kein Vertragsbruch.
    t = terminal(fern, 1)
    assert t[t.index("--worktree") + 1] == "path:D:/test/bau"
    assert "Set-Location -LiteralPath 'D:/test/bau'" in t[-1]
    assert "_ks_klon = 'D:/test/bau'" in code(fern, 1)
    # V7: Einstieg/Freigabe statt woertlichem Aufruftext; Klon-Zusicherung bleibt oben.
    assert "fern_beenden_vor_ort(" in code(fern, 1)
    assert "ordnerlos_erlaubt=True" in code(fern, 1)
    assert "ordnerlos_erlaubt=False" in code(fern)
    assert "kalter-stern" not in capsys.readouterr().err


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_fern_weg_nutzt_ks_bau_klon(fern, befehl):
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    t = terminal(fern)
    assert t[t.index("--worktree") + 1] == "path:D:/test/bau"
    assert "Set-Location -LiteralPath 'D:/test/bau'" in t[-1]
    assert "_ks_klon = 'D:/test/bau'" in code(fern)
    assert "cwd=_ks_klon" in code(fern)
    # V7: Listen muessen gelesen werden; ihre genaue Zahl ist kein Vertragsbestandteil.
    assert any(c[:2] == ("worktree", "list") for c in fern.calls)
    assert any(c[:2] == ("repo", "list") for c in fern.calls)


@pytest.mark.parametrize("schalter,alt,lesbar,erwartet", [
    ("ks-bau", False, True, "bau"), ("alt", False, True, "alt"),
    ("ks-bau", True, True, "alt"), ("ks-bau", False, False, "bau"),
    ("alt", False, False, "alt")])
def test_6080_auf_startet_im_ks_bau_klon(fern, monkeypatch, schalter, alt, lesbar, erwartet):
    monkeypatch.setenv("KS_TICKET_WEG", schalter)
    fern.liste_lesbar = lesbar
    if alt:
        fern.eintraege[0]["repoId"] = "alt"
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    with pytest.raises(GrenzeErreicht):
        ot.fern_starten(fern, args, "test-session", "ticket")
    assert terminal(fern)[terminal(fern).index("--worktree") + 1] == "path:D:/test/" + erwartet
    assert "Set-Location -LiteralPath 'D:/test/" + erwartet + "'" in terminal(fern)[-1]


@pytest.mark.parametrize("herkunft,alt", [("ks-bau", False), ("kalter-stern", False),
                                           ("ks-bau", True), ("kalter-stern", True)])
@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_vergleichs_commit_aus_code_repo(fern, herkunft, alt, befehl):
    fern.herkunft = herkunft
    if alt:
        fern.eintraege[0]["repoId"] = "alt"
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    # V7 (#6466): Ende nutzt ks-bau-Code.
    # V7 (#6533): ruhen ebenso; die Alt-Zusage bleibt vollstaendig an neustart geprueft.
    repo = "kalter-stern" if alt and befehl == "neustart" else "ks-bau"
    erwartet = ot.ROOT if herkunft == repo else Path(fern.grundkopie_pfad(repo))
    gelesen = [kw.get("cwd", ot.ROOT) for args, kw in fern.git_calls if args[0] == "merge-base"]
    assert gelesen == [erwartet]
    assert repr(("a" if herkunft == repo else "b") * 40) in code(fern)


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_alt_ordner_bleibt_bei_kalter_stern(fern, capsys, befehl):
    fern.eintraege[0]["repoId"] = "alt"
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    # V7 (#6466): Ende wechselt den Code.
    # V7 (#6533): ruhen ebenso; die Alt-Repo-Zusage bleibt an neustart geprueft.
    repo = "alt" if befehl == "neustart" else "bau"
    assert "path:D:/test/" + repo in terminal(fern)
    assert ("kalter-stern" in capsys.readouterr().err) == (befehl == "neustart")


@pytest.mark.parametrize("laufwerk", ["D", "E"])
@pytest.mark.parametrize("prunable", [False, True])
@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_alt_ordner_unter_anderem_dach(fern, capsys, laufwerk, prunable, befehl):
    # V7 (#6466): Ende-Code aus ks-bau an jedem Dach.
    # V7 (#6533): ruhen ebenso; neustart weiterhin kalter-stern.
    fern.eintraege = [dict(fern.ordner("alt", laufwerk + ":/test/anderes.worktrees/6080"),
                           prunable=prunable)]
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    t = terminal(fern)
    repo = "alt" if befehl == "neustart" else "bau"
    assert t[t.index("--worktree") + 1] == "path:D:/test/" + repo
    assert "Set-Location -LiteralPath 'D:/test/" + repo + "'" in t[-1]
    assert "_ks_klon = 'D:/test/" + repo + "'" in code(fern)
    assert ("kalter-stern" in capsys.readouterr().err) == (befehl == "neustart")


def test_6080_papier_ordner_ist_kein_alt_ordner(fern, capsys):
    fern.eintraege.append(fern.ordner("alt", "D:/ablage/kalter-stern/6080"))
    with pytest.raises(GrenzeErreicht):
        lauf(fern)
    assert "path:D:/test/bau" in terminal(fern)
    assert "kalter-stern" not in capsys.readouterr().err


@pytest.mark.parametrize("fehler", ["fehlt", "mehrdeutig"])
def test_6080_ohne_ks_bau_klon_kein_rueckfall(fern, fehler):
    if fehler == "fehlt":
        fern.repos.pop()
        fern.eintraege = []  # #6080: fehlender Klon ohne zusaetzlich unbekannte Ordner-Herkunft.
    else:
        fern.repos.append(dict(fern.repos[-1], path="D:/test/bau2"))
    # #6080: 0 Treffer hat jetzt eine eigene Ursache; Mehrdeutigkeit bleibt gesperrt.
    meldung = "fehlt oder ist in Orca nicht angemeldet" if fehler == "fehlt" else "nicht eindeutig"
    with pytest.raises(ot.Abbruch, match=meldung):
        lauf(fern)
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)


@pytest.mark.parametrize("befehl,weg,erwartet", [
    # V7 (#6533): ruhen bei Weg alt nimmt ks-bau-Code.
    ("ende", "alt", "bau"), ("ruhen", "ks-bau", "bau"), ("ruhen", "alt", "bau")])
def test_6080_ordnerlos_mit_verwaistem_eintrag(fern, ordnerlos, monkeypatch, capsys, befehl, weg, erwartet):
    # Fehler: der verwaiste Alt-Eintrag ueberstimmt den Weg im zweiten Lauf.
    fern.eintraege = [fern.ordner("alt", "D:/test/alt.worktrees/6080")]
    monkeypatch.setattr(ot, "_ordnerlos_weg", lambda *a: weg)
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    assert "path:D:/test/" + erwartet in terminal(fern, 1)
    assert "Set-Location -LiteralPath 'D:/test/" + erwartet + "'" in terminal(fern, 1)[-1]
    hinweise = [z for z in capsys.readouterr().err.splitlines() if "Code aus" in z]
    # V7 (#6466): Ende laeuft schon im Erstlauf aus ks-bau, ohne Alt-Code-Hinweis.
    # V7 (#6533): ruhen ebenso, in beiden Laeufen.
    assert hinweise == []


def test_6080_ruhen_ordnerlos_alt_bei_unlesbarem_klon(fern, ordnerlos, monkeypatch, capsys):
    # V4: unlesbare Weg-Erkennung und belegter Alt-Vermerk sind Eingaben an der Git/gh-Grenze.
    def unlesbar(*a):
        raise ot.Abbruch("Weg nicht bestimmbar: ks-bau-Klon unlesbar")

    monkeypatch.setattr(ot, "_ordnerlos_weg", unlesbar)
    monkeypatch.setattr(ot, "_weg_schon_alt", lambda *a: True)
    with pytest.raises(GrenzeErreicht):
        lauf(fern, "ruhen")
    # V7 (#6533): auch der eindeutige Alt-Befund laeuft aus ks-bau; der Weg-Hinweis bleibt.
    assert "path:D:/test/bau" in terminal(fern, 1)
    assert "Set-Location -LiteralPath 'D:/test/bau'" in terminal(fern, 1)[-1]
    text = capsys.readouterr().err
    assert "Alt-Vermerk eindeutig alt" in text
    assert text.count("Code aus") == 0


@pytest.mark.parametrize("befehl", ["ende", "auf"])
@pytest.mark.parametrize("branch", [None, "", "refs/heads/main", "refs/heads/ticket/6081-test", 42],
                         ids=["fehlt", "leer", "main", "andere-nummer", "unlesbar"])
def test_6080_ordner_ohne_passenden_zweig_sperrt(fern, monkeypatch, befehl, branch):
    # Fehler vor RED: Pfad vorhanden, aber fehlender/fremder Zweig wird still uebergangen.
    # Naechster Test test_6080_host_unbelegt_sperrt hat immer einen passenden Zweig.
    # V4: lokaler Weg ohne Beleg ist Eingabe; die Ziel-Liste wird echt ausgewertet.
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a: None)
    if branch is None:
        fern.eintraege[0].pop("branch")
    else:
        fern.eintraege[0]["branch"] = branch
    with pytest.raises(ot.Abbruch) as exc:
        if befehl == "auf":
            args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
            ot.fern_starten(fern, args, "test-session", "ticket")
        else:
            lauf(fern, befehl)
    text = str(exc.value)
    assert fern.eintraege[0]["path"] in text
    assert "Zweig" in text and "Rebase" in text and "am Ziel" in text
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)


@pytest.mark.parametrize("host", [None, "fremd"])
def test_6080_host_unbelegt_sperrt(fern, host):
    if host is None:
        fern.eintraege[0].pop("hostId")
    else:
        fern.eintraege[0]["hostId"] = host
    with pytest.raises(ot.Abbruch, match="Herkunft"):
        lauf(fern)
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)


@pytest.mark.parametrize("weg,erwartet", [("alt", "alt"), (None, "bau"), ("unklar", "bau")])
def test_6080_auf_ruhendes_alt_ticket(fern, monkeypatch, capsys, weg, erwartet):
    # Fehler: ohne Ordner wird der Alt-Vermerk nicht gelesen und ks-bau startet.
    fern.eintraege = []
    gelesen = []

    def erkenne(naht, nr):
        gelesen.append(nr)
        if weg == "unklar":
            raise ot.Abbruch("Weg nicht eindeutig")
        return weg

    monkeypatch.setattr(ot, "weg_erkennen", erkenne)
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    with pytest.raises(GrenzeErreicht):
        ot.fern_starten(fern, args, "test-session", "ticket")
    assert gelesen == ["6080"]
    assert "path:D:/test/" + erwartet in terminal(fern)
    assert "Set-Location -LiteralPath 'D:/test/" + erwartet + "'" in terminal(fern)[-1]
    assert capsys.readouterr().err.count("Code aus") == (erwartet == "alt")


def test_6080_fehlender_klon_nennt_befehle(fern, monkeypatch):
    # Fehler vor RED: auf meldet nur 0 Treffer statt Ursache und Handgriffen.
    # Naechster Test: test_fern_auf_zeigt_ursache_und_klon_befehl_des_ziels
    # prueft erst einen Fehler des bereits gestarteten Ziel-Codes.
    # V4 #6080: lokaler Weg ohne Beleg als Eingabe, Ziel-Repo-Liste bleibt echt ausgewertet.
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a: None)
    fern.repos.pop()
    fern.eintraege = []
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_starten(fern, args, "test-session", "ticket")
    text = str(exc.value)
    assert "ks-bau-Klon fehlt oder ist in Orca nicht angemeldet" in text
    assert 'gh repo clone Hans-Henschel/ks-bau "<Ablage>/ks-bau/_haupt"' in text
    assert 'orca repo add --path "<Ablage>/ks-bau/_haupt"' in text
    assert not any(c[:2] in (("terminal", "create"), ("repo", "add"),
                            ("agent", "launch")) for c in fern.calls)


def test_6080_fehlender_klon_trotz_ticket_ordner(fern):
    # Fehler vor RED: unbekannte repoId verdeckt beide Handgriffe bei fehlendem Klon.
    # Naechster Test test_6080_fehlender_klon_nennt_befehle hat keinen Ticket-Ordner.
    fern.repos.pop()
    fern.eintraege[0]["repoId"] = "nicht-gelistet"
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_starten(fern, SimpleNamespace(rechner="ziel", nr="6080", rolle=None),
                        "test-session", "ticket")
    text = str(exc.value)
    assert "Herkunft" in text
    assert 'gh repo clone Hans-Henschel/ks-bau "<Ablage>/ks-bau/_haupt"' in text
    assert 'orca repo add --path "<Ablage>/ks-bau/_haupt"' in text
    assert "Ersatz:" not in text
    assert not any(c[:2] in (("terminal", "create"), ("repo", "add"),
                            ("agent", "launch")) for c in fern.calls)


@pytest.mark.parametrize("zweig", ["fern_starten", "werkzeugfehler"])
@pytest.mark.parametrize("schalter,sperre", [("alt", False), ("ks-bau", False), ("ks-bau", True)])
def test_6080_auf_ohne_orca_behaelt_ersatz(fern, monkeypatch, zweig, schalter, sperre):
    # Fehler vor RED: Klon-Wahl bei Orca-Ausfall verliert den Handlauf-Ersatz.
    # Naechster Test test_6080_unklare_herkunft_sperrt prueft keinen Ersatz und keinen Ausfall.
    monkeypatch.setenv("KS_TICKET_WEG", schalter)
    orca = fern.orca

    def antwort(*args, **kwargs):
        if args[:2] == ("repo", "list") and not sperre:
            raise ot.OrcaAusfall("Ziel antwortet nicht")
        return orca(*args, **kwargs)

    monkeypatch.setattr(fern, "orca", antwort)
    if sperre:
        fern.eintraege[0]["repoId"] = "nicht-gelistet"
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    with pytest.raises(ot.Abbruch) as exc:
        if zweig == "fern_starten":
            ot.fern_starten(fern, args, "test-session", "ticket")
        else:
            # V4: nur vorgelagerte lokale Systemgrenzen ersetzen; Klon-Wahl bleibt echt.
            import ticket_sitzung as ts
            monkeypatch.setenv(ot.SESSION_VAR, "test-session")
            monkeypatch.setattr(fern, "rolle", lambda *a: "planer", raising=False)
            monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [])
            monkeypatch.setattr(ts, "ks_bau_klon", lambda: Path("D:/caller/ks-bau"))
            monkeypatch.setattr(ts, "ticket_projekt_pruefen", lambda *a: None)

            def werkzeugfehler(*a):
                raise ot.Abbruch("Werkzeug nicht verfuegbar")

            monkeypatch.setattr(ot, "werkzeug_installiert", werkzeugfehler)
            args.ohne_start, args.titel, args.projekt, args.agent = False, None, None, "claude"
            ot.starten(fern, args)
    text = str(exc.value)
    assert ("Ersatz:" in text) is (not sperre)
    if sperre:
        assert "Herkunft" in text
        assert "python scripts/orca_ticket.py auf" not in text
    else:
        assert "Ziel antwortet nicht" in text
        assert "python scripts/orca_ticket.py auf 6080" in text
        assert "--ohne-start" in text
        assert ("im Klon D:/test/alt" if schalter == "alt" else
                "im Klon <Ablage>/ks-bau/_haupt") in text
    if zweig == "werkzeugfehler":
        assert "Werkzeug nicht verfuegbar" in text
        # #6080: Auch bei gescheiterter Ersatz-Klon-Wahl darf die Starter-Warnung nicht verschwinden.
        assert "Starter-Ticket nicht eingetragen" in text
    assert not any(c[:2] in (("terminal", "create"), ("repo", "add"),
                            ("agent", "launch")) for c in fern.calls)


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
def test_6080_falscher_ort_am_ziel_sperrt(fern, monkeypatch, capsys, befehl):
    # Fehler vor RED: Ziel-Code fuehrt den Einstieg trotz falsch abgeleitetem Ort aus.
    # Naechster Test test_6080_fern_weg_nutzt_ks_bau_klon liest nur den Transport.
    import sys
    import types
    import subprocess

    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    modul = types.ModuleType("orca_ticket")
    modul.__dict__.update(vars(ot))
    wirkungen = []
    modul.Naht = lambda: SimpleNamespace(grundkopie_pfad=lambda projekt: "D:/test/falsch/_haupt")
    for name in ("fern_beenden_vor_ort", "fern_ruhen_vor_ort", "fern_neustart_vor_ort"):
        monkeypatch.setattr(modul, name, lambda *a, **k: wirkungen.append("Einstieg"))
    monkeypatch.setitem(sys.modules, "orca_ticket", modul)
    monkeypatch.setattr(sys, "path", list(sys.path))

    def git(argv, **kwargs):
        assert argv[0] == "git"
        return SimpleNamespace(stdout="", returncode=0)

    monkeypatch.setattr(subprocess, "run", git)
    with pytest.raises(SystemExit) as exc:
        exec(code(fern), {})
    assert exc.value.code == 1
    assert wirkungen == []
    text = capsys.readouterr().out
    assert "KS_SYSTEM_ORT" in text
    assert "D:/test/falsch/_haupt" in text
    assert "D:/test/bau" in text


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
@pytest.mark.parametrize("ort_falsch", [True, False])
def test_6080_falscher_ort_ohne_ersatz_befehl(fern, monkeypatch, befehl, ort_falsch):
    # Fehler vor RED: Aufrufer empfiehlt nach Orts-Sperre denselben Klon von Hand;
    # ausserdem behauptet das Ziel nach belegtem Vorspulen noch "nichts geaendert".
    # Naechster Test: test_6080_falscher_ort_am_ziel_sperrt prueft nur den Ziel-Abbruch.
    import io
    import sys
    import subprocess
    import types
    from contextlib import redirect_stdout

    modul = types.ModuleType("orca_ticket")
    modul.__dict__.update(vars(ot))
    modul.Naht = lambda: SimpleNamespace(grundkopie_pfad=lambda projekt:
                                        "D:/test/falsch/_haupt" if ort_falsch else "D:/test/bau")

    def einstieg(*args, **kwargs):
        raise RuntimeError("Testfehler")

    for name in ("fern_beenden_vor_ort", "fern_ruhen_vor_ort", "fern_neustart_vor_ort"):
        monkeypatch.setattr(modul, name, einstieg)
    monkeypatch.setitem(sys.modules, "orca_ticket", modul)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(ot, "lade_rechner", lambda: {"ziel": {"vorspulen": True}})
    monkeypatch.setattr(fern, "rolle", lambda pfad: "manager", raising=False)
    monkeypatch.setattr(fern, "gh", lambda *a: json.dumps({"state": "OPEN"}), raising=False)
    git_calls = []

    def git(argv, **kwargs):
        git_calls.append(argv)
        if argv[1:3] == ["merge-base", "--is-ancestor"] and len(git_calls) == 1:
            raise subprocess.CalledProcessError(1, argv)
        return SimpleNamespace(stdout="", returncode=0)

    monkeypatch.setattr(subprocess, "run", git)
    orca = fern.orca

    def antwort(*args, **kwargs):
        if args[:2] == ("terminal", "create"):
            fern.calls.append(args)
            return {"terminal": {"handle": "test-terminal"}}
        if args[:2] == ("terminal", "read"):
            ausgabe = io.StringIO()
            with redirect_stdout(ausgabe), pytest.raises(SystemExit) as exc:
                exec(code(fern), {})
            assert exc.value.code == 1
            return {"terminal": {"tail": ausgabe.getvalue().splitlines() + ["KS_ENDE_EXIT 1"],
                                 "nextCursor": 1, "status": "exited"}}
        if args[:2] == ("terminal", "close"):
            fern.calls.append(args)
            return {}
        return orca(*args, **kwargs)

    monkeypatch.setattr(fern, "orca", antwort)
    with pytest.raises(ot.Abbruch) as exc:
        lauf(fern, befehl, pruefen=False)
    text = str(exc.value)
    assert "Klon vorgespult" in text
    assert ("Ersatz:" in text) is (not ort_falsch)
    if ort_falsch:
        assert "Ticket, Ordner und Zweige unveraendert" in text
        assert "KS_SYSTEM_ORT am Ziel berichtigen, dann denselben Befehl wiederholen" in text
        assert "D:/test/falsch/_haupt" in text and "D:/test/bau" in text
        assert "nichts geaendert" not in text
        assert "python scripts/orca_ticket.py" not in text
    else:
        assert "Testfehler" in text
        assert f"python scripts/orca_ticket.py {befehl}" in text


@pytest.mark.parametrize("befehl", ["ende", "ruhen", "neustart"])
@pytest.mark.parametrize("alt", ["fehlt", "mehrdeutig"])
def test_6080_ks_bau_ticket_ohne_alt_klon(fern, monkeypatch, befehl, alt):
    # Fehler vor RED: unnoetige Alt-Klon-Aufloesung sperrt reine ks-bau-Tickets.
    monkeypatch.setattr(ot, "lade_rechner", lambda: {"ziel": {}})
    if alt == "fehlt":
        fern.repos.pop(0)
    else:
        fern.repos.append(dict(fern.repos[0], path="D:/test/alt2"))
    with pytest.raises(GrenzeErreicht):
        lauf(fern, befehl)
    assert "path:D:/test/bau" in terminal(fern)
    assert "_ks_klon = 'D:/test/bau'" in code(fern)


@pytest.mark.parametrize("einstieg", ["starten", "fern_starten"])
@pytest.mark.parametrize("schalter", ["alt", "ks-bau"])
def test_6080_auf_ohne_orca_ohne_klon_daten(fern, monkeypatch, einstieg, schalter):
    # Fehler vor RED: fruehe Dach-Abfrage verliert Ersatz und Starter-Warnung.
    import ticket_sitzung as ts
    monkeypatch.setattr(ot, "lade_rechner", lambda: {"ziel": {}})
    monkeypatch.setenv("KS_TICKET_WEG", schalter)

    def ausfall(*a, **k):
        raise ot.OrcaAusfall("Ziel antwortet nicht")

    monkeypatch.setattr(fern, "orca", ausfall)
    args = SimpleNamespace(rechner="ziel", nr="6080", rolle=None)
    if einstieg == "starten":
        monkeypatch.setenv(ot.SESSION_VAR, "test-session")
        monkeypatch.setattr(fern, "rolle", lambda *a: "planer", raising=False)
        monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [])
        monkeypatch.setattr(ts, "ks_bau_klon", lambda: Path("D:/caller/ks-bau"))
        monkeypatch.setattr(ts, "ticket_projekt_pruefen", lambda *a: None)
        args.ohne_start, args.titel, args.projekt, args.agent = False, None, None, "claude"
    with pytest.raises(ot.Abbruch) as exc:
        if einstieg == "starten":
            ot.starten(fern, args)
        else:
            ot.fern_starten(fern, args, "test-session", "ticket")
    text = str(exc.value)
    assert "Ziel antwortet nicht" in text
    assert "Starter-Ticket nicht eingetragen" in text
    assert "Ersatz:" in text and "python scripts/orca_ticket.py auf 6080" in text
    assert "--ohne-start" in text
    assert ("<kalter-stern-Hauptordner>" if schalter == "alt" else "<Ablage>/ks-bau/_haupt") in text
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)


@pytest.mark.parametrize("fehler", ["unbekannt", "beide"])
def test_6080_unklare_herkunft_sperrt(fern, fehler):
    if fehler == "unbekannt":
        fern.eintraege[0]["repoId"] = "nicht-gelistet"
    else:
        # V7: Vertrag 3 verlangt direkten .worktrees-Elternordner; Sperr-Assert bleibt gleich.
        fern.eintraege.append(fern.ordner("alt", "D:/test/anderes.worktrees/6080"))
    with pytest.raises(ot.Abbruch, match="Herkunft"):
        lauf(fern)
    assert not any(c[:2] == ("terminal", "create") for c in fern.calls)
