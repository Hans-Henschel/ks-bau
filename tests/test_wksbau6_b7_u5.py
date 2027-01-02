"""W-KSBAU-6 B′7.5a (Ticket #5532, U5): Fern-Weg (`--rechner`) fuer `ks-bau`-Tickets, Zaehler-Stand.

Abhaengigkeiten: scripts/orca_ticket.py (fern_lauf, fern_starten, fern_beenden, starten, fern_beenden_vor_ort,
fern_ersatz), tests/test_wksbau6_b7.py (_FernNaht, _FernNahtTerminalFehler, _Ende), tests/test_orca_ticket.py
(FakeAuf, FakeB2Auf). Testgrenzen: faengt Befehls- und Meldungstext des Fern-Wegs gegen Fakes; faengt NICHT einen
echten zweiten Rechner, PowerShell und `ssh`, den Stand des Ziel-Klons, das Beenden und Parken beider Ordner am Ziel,
die Eltern-Zuordnung eines `ks-bau`-Ordners ueber Rechner hinweg, inhaltliche Fehler einer Zusammenfuehrung ohne Test.
"""
import json
from types import SimpleNamespace
from pathlib import Path

import pytest

import scripts.orca_ticket as ot
from test_orca_ticket import FakeB2Auf
from test_wksbau6_b7 import _Ende, _FernNaht, _FernNahtTerminalFehler

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Startet selbst keinen Prozess; die Fakes kommen aus test_orca_ticket.py, das Kindprozesse startet",
    zustaendig="ticket-4610 (W-KSBAU-6 B′7.5)",
)


# _FernNaht beantwortet auch hier die neue Planer-Lesung vor der Fern-Anlage.
@pytest.fixture(autouse=True)
def _repo_name_nicht_gemerkt():
    """#6506: gemerkte Repo-Namen gelten je Test."""
    ot.wurzeln._REPO_GEMERKT.clear()
    yield
    ot.wurzeln._REPO_GEMERKT.clear()


class _FernAufEndeFehler(_FernNaht):
    """Terminal-Anlage gelingt; die erste Lesung liefert den laut gemeldeten Abbruch des Ziel-Klons und
    `KS_AUF_ENDE 1` (T7-87). Ein Launch wuerde gegen die Absicherung verstossen und wird gezählt."""

    def __init__(self):
        super().__init__()
        self.launches = []

    def orca(self, *args, zeit=None):
        if args[:2] == ("terminal", "create"):
            self.befehle.append(args[args.index("--command") + 1])
            return {"terminal": {"handle": "t-test"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": [
                "ABBRUCH: ks-bau-Klon fehlt oder ist unbrauchbar (kein Git-Ordner auf main): C:/ziel/ks-bau/_haupt",
                "Handgriff: gh repo clone Hans-Henschel/ks-bau \"C:/ziel/ks-bau/_haupt\"",
                "KS_AUF_ENDE 1"],
                "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        if args[:2] == ("agent", "launch"):
            self.launches.append(args)
            raise ot.Abbruch("Launch im Fehlerfall unzulaessig")
        return super().orca(*args, zeit=zeit)


# ------------------------------------------------------------------ T7-4 (Umschreibung)

def test_fern_weg_laeuft_bei_ks_bau_an_den_ziel_rechner(tmp_path, monkeypatch):
    """T7-4 (umgeschrieben, B′7.5a; frueher `test_fern_weg_bricht_bei_ks_bau_laut_ab`): ohne Schalter erzeugen
    `auf --rechner` und `ende --rechner` einen Fern-Befehl; `auf` traegt `$env:KS_TICKET_WEG = 'ks-bau'; ` vor dem
    Aufruf (ohne lokalen Ordner zum Ticket), `ende` traegt den Schalter nicht. Begründung der Umkehr: die Sperre
    (T7-4 alt) sicherte den geparkten Bau E7-7 als Ersatz; der Bau ist jetzt da. Gefangen: eine stehen gebliebene
    Sperre. Alter Stand: rot (Sperr-Abbruch)."""
    # `auf`: der ganze Start-Weg bricht nicht ab und reached `fern_starten` mit dem ks-bau-Klon am Start-Rechner.
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)          # nach dem Fake: Vorgabe `ks-bau` gilt
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)   # Fern-Ablauf: Sitzungsliste der Fakes unvollstaendig
    echt_starten = ot.fern_starten
    aufgerufen = {}

    # #5444 V-3a-2: unbenutztes lokaler_klon entfernt; Ziel-Klon bleibt belegt.
    def fern_starten_ersatz(naht, args, sitzung, rolle, klon=None):
        aufgerufen["klon"] = klon
        return "#2700: fern"

    monkeypatch.setattr(ot, "fern_starten", fern_starten_ersatz)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    assert aufgerufen == {"klon": "C:/fern/klon"}

    # Der Fern-Befehl selbst: `auf` traegt die Zuweisung des geprueften Schalters.
    starten = _FernNaht()
    args = ot.argparse.Namespace(rechner="razer", nr="9601", rolle=None)
    with pytest.raises(_Ende):
        echt_starten(starten, args, "sess-x", "ticket", klon="C:/fern/klon")
    zuweisung = "$env:KS_TICKET_WEG = 'ks-bau'; "
    assert len(starten.befehle) == 1 and zuweisung in starten.befehle[0]
    assert starten.befehle[0].index(zuweisung) < starten.befehle[0].index("python scripts/orca_ticket.py")

    # `ende`: Fern-Befehl ohne Schalter (der Zielrechner erkennt den Weg am Ticket-Ordner).
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    beenden = _FernNaht()
    args = ot.argparse.Namespace(rechner="razer", ticket="2700", hans_wort="schliessen", pruefen=False)
    with pytest.raises(_Ende):
        ot.fern_beenden(beenden, args)
    assert len(beenden.befehle) == 1 and "KS_TICKET_WEG" not in beenden.befehle[0]
    assert "python -c" in beenden.befehle[0]


# ------------------------------------------------------------------ T7-85

@pytest.mark.parametrize("schalter", [None, "alt"])
@pytest.mark.parametrize("befehl,funktion", [
    ("ende", ot.fern_beenden_vor_ort), ("ruhen", ot.fern_ruhen_vor_ort), ("neustart", ot.fern_neustart_vor_ort)])
def test_fern_ende_ruhen_neustart_reichen_keinen_schalter(monkeypatch, schalter, befehl, funktion):
    """T7-85: je Befehl (`ende`, `ruhen`, `neustart`), bei Schalter leer (Vorgabe `ks-bau`) und `alt`: weder
    Fern-Befehl noch Ersatz-Text nennen `KS_TICKET_WEG`, und es kommt kein Sperr-Abbruch (Park P-B′3b) mehr.
    Gefangen: Schalter des startenden Rechners am Ziel, verbliebene Sperre. Alter Stand: rot. Mutante
    „Zuweisung in `fern_lauf()` bleibt“: rot."""
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)
    if schalter is None:
        monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    else:
        monkeypatch.setenv("KS_TICKET_WEG", schalter)
    naht = _FernNahtTerminalFehler()
    with pytest.raises(ot.Abbruch) as fehler:
        ot.fern_lauf(naht, "razer", "9506", (funktion,),
                     f"{funktion.__name__}(Naht(), '9506', 'schliessen', 'razer')", "razer", befehl=befehl)
    text = str(fehler.value)
    assert len(naht.befehle) == 1, text
    fern_befehl = naht.befehle[0]
    assert "KS_TICKET_WEG" not in fern_befehl, fern_befehl
    assert "KS_TICKET_WEG" not in text, text
    assert "mit dem Schalter wie der Fern-Befehl" not in text, text
    assert "P-B′3b" not in text and "Fern-Weg (--rechner) ist fuer" not in text, text   # kein Sperr-Abbruch
    assert "python scripts/orca_ticket.py %s" % befehl in text, text                    # Ersatz-Text bleibt


# ------------------------------------------------------------------ T7-86

def test_fern_auf_bricht_ab_wenn_lokaler_weg_vom_schalter_abweicht(tmp_path, monkeypatch, capsys):
    """T7-86: beide Richtungen (lokaler `ks-bau`-Ordner bei Schalter `alt`; lokaler Alt-Ordner bei Schalter leer):
    Abbruch vor jeder Wirkung, die Meldung nennt den Aufruf mit `KS_TICKET_WEG=<Beleg>`; bei Gleichstand laeuft der
    Start und der Befehl traegt diesen Wert. Gefangen: zweites Ticket im falschen Repo am Ziel. Alter Stand: rot.
    Mutante „nur bei `ks-bau` abbrechen“: rot."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    monkeypatch.setattr(ot, "eltern_selektor",
                        lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("kein Eltern-Beleg")))
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {})
    echt, befehle, aufgerufen = ot.fern_starten, [], []

    # #5444 V-3a-2: kein toter lokaler_klon-Parameter; Ziel-Klon und Weg bleiben geprueft.
    def fern_starten_ersatz(naht, args, sitzung, rolle, klon=None):
        aufgerufen.append(klon)
        ziel = _FernNaht()
        with pytest.raises(_Ende):
            echt(ziel, args, sitzung, rolle, klon="C:/fern/klon")
        befehle.append(ziel.befehle[0])
        return "#%s: fern" % args.nr

    monkeypatch.setattr(ot, "fern_starten", fern_starten_ersatz)
    ks_ordner = tmp_path / "arbeit" / "2700"
    ks_ordner.mkdir(parents=True)
    alt_ordner = tmp_path / "alt" / "2700"
    alt_ordner.mkdir(parents=True)

    # Richtung 1: lokaler ks-bau-Beleg, Schalter `alt` -> Abbruch vor jeder Wirkung.
    w.ziele = [(ks_ordner, "ticket/2700-x")]
    w.herkunft[ks_ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    text = capsys.readouterr().err
    assert "2700" in text and str(ks_ordner) in text and "`ks-bau`" in text and "`alt`" in text, text
    assert "nichts geaendert" in text, text
    assert "$env:KS_TICKET_WEG = 'ks-bau'; python scripts/orca_ticket.py auf 2700 --rechner razer" in text, text
    assert "KS_TICKET_WEG=ks-bau" in text, text
    assert befehle == [] and aufgerufen == [] and w.log == []   # keine Wirkung, kein Start

    # Richtung 2: lokaler Alt-Beleg, Schalter leer (Vorgabe `ks-bau`) -> Abbruch vor jeder Wirkung.
    w.ziele = [(alt_ordner, "ticket/2700-x")]
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    text = capsys.readouterr().err
    assert "`alt`" in text and "`ks-bau`" in text and "nichts geaendert" in text, text
    assert "$env:KS_TICKET_WEG = 'alt'; python scripts/orca_ticket.py auf 2700 --rechner razer" in text, text
    assert "KS_TICKET_WEG=alt" in text, text
    assert befehle == [] and aufgerufen == [] and w.log == []

    # Gleichstand (Richtung 1 zurueck): ks-bau-Beleg und Schalter `ks-bau` -> Start laeuft, Befehl traegt den Wert.
    w.ziele = [(ks_ordner, "ticket/2700-x")]
    w.herkunft[ks_ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    assert "$env:KS_TICKET_WEG = 'ks-bau'; " in befehle[-1], befehle[-1]
    assert aufgerufen[-1] == "C:/fern/klon"

    # Gleichstand (Richtung 2): Alt-Beleg und Schalter `alt` -> Start laeuft, Befehl traegt den Wert.
    w.ziele = [(alt_ordner, "ticket/2700-x")]
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    assert "$env:KS_TICKET_WEG = 'alt'; " in befehle[-1], befehle[-1]
    assert aufgerufen[-1] == "C:/fern/klon"


# ------------------------------------------------------------------ T7-87

def test_fern_auf_zeigt_ursache_und_klon_befehl_des_ziels(monkeypatch):
    """T7-87 (Absicherung, gruener Vorgaengerstand): das Ziel-Klon fehlt (`ks_bau_klon()` bricht am Ziel laut ab,
    `KS_AUF_ENDE 1`): die Meldung am Start enthaelt Ursache und Klon-Befehl, kein Chat wird gestartet. Gefangen:
    eine verschluckte Ursache."""
    monkeypatch.setattr(ot, "eltern_selektor",
                        lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("kein Eltern-Beleg")))
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {})
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    naht = _FernAufEndeFehler()
    args = ot.argparse.Namespace(rechner="razer", nr="9602", rolle=None)
    with pytest.raises(ot.Abbruch) as fehler:
        ot.fern_starten(naht, args, "sess-x", "ticket", klon="C:/fern/klon")
    text = str(fehler.value)
    assert "ABBRUCH: ks-bau-Klon fehlt oder ist unbrauchbar" in text, text          # Ursache des Ziels
    assert 'gh repo clone Hans-Henschel/ks-bau "C:/ziel/ks-bau/_haupt"' in text, text  # Klon-Befehl
    assert naht.launches == []                                                     # kein Chat gestartet


# ------------------------------------------------------------------ T7-88

def test_fern_ende_pruefen_nutzt_das_ks_bau_tor(tmp_path, monkeypatch):
    """T7-88: offenes `ks-bau`-Ticket, `ende --rechner ... --pruefen`: `praxis_freigabe()` bekommt die Code-Seite
    (wie in `_beenden()`, der Quelltext laeuft im Ziel-Klon), das Alt-Ticket bleibt ohne `code=`. Gefangen: das
    falsche Prüf-Tor am Ziel. Alter Stand: rot. Mutante „ohne `code=`“: rot."""
    klon = tmp_path / "ks-bau-klon"
    (klon / ".git").mkdir(parents=True)
    ordner = tmp_path / "ziel-ordner" / "2118"
    ordner.mkdir(parents=True)
    papier = tmp_path / "papier-haupt"
    papier.mkdir()
    aufrufe = {"code": [], "gh": []}
    # V7 W13-D4: Spy folgt dem benannten Urteil; keine Tor-Logik ersetzt.
    echt_lage = ot.praxis_lage

    def praxis_lage_spur(naht, nr, **kwargs):
        aufrufe["code"].append(kwargs.get("code"))
        return echt_lage(naht, nr, **kwargs)

    monkeypatch.setattr(ot, "praxis_lage", praxis_lage_spur)

    class Naht88:
        sitzungen_im = ot.Naht.sitzungen_im

        def grundkopie_pfad(self, projekt):
            return klon if projekt == "ks-bau" else papier

        def papier_soll(self, nr):
            return papier / str(nr)

        def papier_vorhanden(self, nr, code_ordner=None):
            return None

        def werkstuecke(self, nr):
            return []

        def stellung(self, nr):
            return "an", "Test-Tafel"

        def gh(self, *args):
            if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
                return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
            aufrufe["gh"].append(args)
            if args[:2] == ("pr", "list"):
                repo = args[args.index("--repo") + 1] if "--repo" in args else None
                if repo == "Hans-Henschel/ks-bau":
                    pr = {"headRefName": "ticket/2118-x", "mergeCommit": {"oid": "a" * 40},
                          "mergedAt": "2026-12-01T10:00:00Z"}
                    return json.dumps([pr])
                return "[]"
            if args[:2] == ("issue", "view") and "state" in args:
                return '{"state": "OPEN"}'
            if args[:2] == ("issue", "view"):
                return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                                                 + " datum=2026-12-02 art=code",
                                                 "createdAt": "2026-12-02T00:00:00Z"}]})
            raise AssertionError(args)

        def git(self, *args, cwd=None, erlaubt=(0,), **kwargs):
            p = Path(cwd) if cwd is not None else None
            if args[:4] == ("worktree", "list", "--porcelain", "-z"):
                if p is None or p == klon:      # p = None: lokale Registrierung (Alt-Fall ohne Ziel-Klon)
                    roh = "worktree %s\0HEAD test\0branch refs/heads/ticket/2118-test\0\0" % ordner
                    return SimpleNamespace(stdout=roh, returncode=0)
                return SimpleNamespace(stdout="", returncode=0)
            if args[:2] == ("merge-base", "--is-ancestor"):
                return SimpleNamespace(stdout="", returncode=0)
            if args[0] == "status":
                return SimpleNamespace(stdout="", returncode=0)
            if args[:2] == ("ls-files", "--others"):
                return SimpleNamespace(stdout="", returncode=0)
            if args[:2] == ("branch", "--list"):
                return SimpleNamespace(stdout="", returncode=0)
            if args[:3] == ("ls-remote", "--heads", "origin"):
                return SimpleNamespace(stdout="", returncode=0)
            if args[:2] == ("remote", "get-url", "origin"):
                return SimpleNamespace(stdout="https://github.com/Hans-Henschel/ks-bau.git", returncode=0)
            if args[0] == "log":                       # W17-1: keine sichtbare Landung
                return SimpleNamespace(stdout="", returncode=0)
            raise AssertionError(args)

        def orca(self, *args):
            if args[:2] == ("worktree", "list"):
                return {"worktrees": [{"id": "r::" + str(ordner), "path": str(ordner),
                                       "repoId": "repo-klon", "hostId": "local",
                                       "branch": "refs/heads/ticket/2118-test",
                                       "childWorktreeIds": [], "parentWorktreeId": None}],
                        "truncated": False, "hostScope": {"omittedHostIds": []}}
            if args[:2] == ("agent", "list"):
                return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
            if args[:2] == ("repo", "list"):
                return {"repos": []}
            raise AssertionError(args)

    naht = Naht88()
    text = ot.fern_beenden_vor_ort(naht, "2118", "schliessen", True, ort="razer")
    assert "nur geprueft" in text, text
    assert len(aufrufe["code"]) == 1 and aufrufe["code"][0] is not None, aufrufe        # Code-Seite uebergeben
    assert aufrufe["code"][0].cwd == Path(ordner), aufrufe
    assert ("pr", "list", "--state", "merged", "--search", "head:ticket/2118-", "--limit", "30",
            "--json", "headRefName,mergeCommit,mergedAt", "--repo", "Hans-Henschel/ks-bau") in aufrufe["gh"], aufrufe["gh"]
    assert not any("--repo" == a[0] and a[1] != "Hans-Henschel/ks-bau" for a in aufrufe["gh"]), aufrufe["gh"]
    # Alt-Ticket unveraendert: kein registrierter Ziel-Klon -> keine Code-Seite.
    aufrufe["code"].clear()
    (klon / ".git").rmdir()
    ot.fern_beenden_vor_ort(naht, "2118", "schliessen", True, ort="razer")
    assert len(aufrufe["code"]) == 1 and aufrufe["code"][0] is None, aufrufe
