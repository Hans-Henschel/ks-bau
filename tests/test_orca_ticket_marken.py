"""W-FD-4: echte Abgleich-Logik, nur gh/Orca und Ablage an Systemgrenzen ersetzt.

T-E2-1..15: Grenzen und Rueckverfolgung siehe Bauplan #5005, Ebene A E2a/E2b.
Keine echte Gleichzeitigkeit/Netz-Zeit: Wettlaeufe werden an CLI-Grenzen verschachtelt.
"""
import json
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from scripts import ticket_sitzung as ts


class MarkenWelt:
    def __init__(self, tmp_path, monkeypatch):
        # Ablage-Ziel kommt aus der abschirmenden conftest-Fixture.
        self.pfad = tmp_path / "817"
        self.pfad.mkdir()
        self.labels = {817: set(), 1448: {"laeuft"}}
        self.state = "OPEN"
        self.werkstuecke = lambda nr: []
        self.calls = []
        self.host_aus = False
        self.fremd = []
        self.lokal = [self.eintrag()]
        self.lesungen = 0
        self.beim_lesen = None
        self.beim_edit = None

    def eintrag(self):
        return {"id": "a", "path": str(self.pfad), "branch": "ticket/817-test", "hostId": "local"}

    def orca(self, *args, zeit=None):
        self.calls.append(("orca", *args))
        assert args[:2] == ("worktree", "list"), "Keine Sitzungsabfragen erlaubt"
        if len(args) > 2:
            if self.host_aus:
                raise ot.OrcaAusfall("offline")
            return {"truncated": False, "worktrees": self.fremd,
                    "hostScope": {"omittedHostIds": []}}
        self.lesungen += 1
        if self.beim_lesen:
            self.beim_lesen(self)
        return {"truncated": False, "worktrees": self.lokal,
                "hostScope": {"omittedHostIds": ["mini"], "omittedHostSelectors": [
                    {"hostId": "mini", "selector": "--environment hans-mini"}]}}

    def gh(self, *args):
        self.calls.append(("gh", *args))
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": nr, "labels": [{"name": n} for n in labels]}
                               for nr, labels in self.labels.items()])
        nr = int(args[2])
        if args[1] == "edit":
            if "--add-label" in args:
                self.labels[nr].add("laeuft")
            else:
                self.labels[nr].discard("laeuft")
            if self.beim_edit:
                self.beim_edit(self, args)
            return ""
        assert args[1] == "view"
        feld = args[-1]
        return json.dumps({"labels": [{"name": n} for n in self.labels[nr]]}
                          if feld == "labels" else {"state": self.state})

    def edits(self):
        return [c for c in self.calls if c[:3] == ("gh", "issue", "edit")]


@pytest.mark.parametrize("marke", [False, True])
@pytest.mark.parametrize("fremd", [False, True])
def test_T_E2_24_ordner_und_zweig_ticket_bleiben_uneindeutig(welt, marke, fremd):
    """Beide Eigentuemer bleiben geschuetzt; T-E2-22 prueft nur den Ordner-Eigentuemer."""
    welt.labels = {817: {"laeuft"} if marke else set(), 1448: {"laeuft"} if marke else set()}
    welt.lokal[0]["branch"] = "ticket/1448-fremd"
    if fremd:
        welt.fremd, welt.lokal = welt.lokal, []
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.edits()
    for nr in (817, 1448):
        assert any(f"#{nr}: Ordner mit fremdem Zweig" in z for z in zeilen)


def test_T_E2_25_spiegel_ist_keine_board_warnung(welt, monkeypatch, capsys):
    """T-E2-21 prueft Ausfall-Merker, nicht erfolgreiche Spiegel-Listen."""
    original = welt.orca
    def orca(*args, zeit=None):
        daten = original(*args, zeit=zeit)
        if len(args) > 2:
            daten["hostScope"]["omittedHostIds"] = ["haupt"]
        return daten
    monkeypatch.setattr(welt, "orca", orca)
    ot.marken_abgleich(welt, False, kurz=True)
    assert "Spiegel-Sicht" not in capsys.readouterr().err
    welt.host_aus = True
    _, warnungen = ot.marken_abgleich(welt, False, kurz=True)
    assert warnungen  # echte Ausfaelle bleiben laut


def test_T_E2_27_fremdlisten_geben_zeitgrenze_weiter(welt, monkeypatch):
    """T-E2-6 prueft nur fertige Fehler, nicht die Grenze aller frischen Nachlesungen."""
    original, aufrufe = welt.orca, []

    def orca(*args, zeit=None):
        aufrufe.append((args, zeit))
        return original(*args, zeit=zeit)

    monkeypatch.setattr(welt, "orca", orca)
    ot.marken_abgleich(welt, True)
    lokal = [zeit for args, zeit in aufrufe if len(args) == 2]
    fremd = [zeit for args, zeit in aufrufe if len(args) > 2]
    assert lokal and all(zeit is None for zeit in lokal)
    assert len(fremd) >= 3  # Erstlesung, Setz-Nachlesung, Abnahme vor/nach.
    assert fremd == [20] * len(fremd)


def test_T_E2_27_schweigender_rechner_echte_naht(welt, tmp_path, monkeypatch):
    """Echte Naht.orca/prozess, nur das CLI-Programm ist ersetzt; keine Netzaufrufe.

    V1/V4: der Kindprozess ist hier das Pruefobjekt (schweigendes CLI).
    V3: Produktgrenze im Test 0.3 s; 60 s Schlaf stellt Schweigen dar, keine Synchronisation.
    Test-Sicherheitsnetz bei fehlendem zeit verhindert einen endlosen Verify-RED-Lauf;
    explizite Weitergabe und der echte OrcaAusfall-Text werden unabhaengig geprueft.
    """
    import sys
    import ablage_zustand
    programm, spur = tmp_path / "orca_fake.py", tmp_path / "fremd.txt"
    lokal = {"ok": True, "result": {"truncated": False, "worktrees": [],
        "hostScope": {"omittedHostIds": ["mini"], "omittedHostSelectors": [
            {"hostId": "mini", "selector": "--environment hans-mini"}]}}}
    programm.write_text(
        "import pathlib, sys, time\n"
        "if '--environment' in sys.argv:\n"
        f"    pathlib.Path({str(spur)!r}).open('a').write('aufruf\\n')\n"
        "    time.sleep(60)\n"
        f"else: print({json.dumps(lokal)!r})\n", encoding="utf-8")
    naht = ot.Naht()
    naht.orca_befehl = (sys.executable, str(programm))
    naht.gh, naht.werkstuecke = welt.gh, welt.werkstuecke
    welt.labels = {1448: {"laeuft"}}
    original, grenzen = naht.prozess, []

    def prozess(argv, cwd, erlaubt=(0,), zeit=None):
        if "--environment" in argv:
            grenzen.append(zeit)
            if zeit is None:  # Nur Test-Sicherheitsnetz fuer den kaputten Altstand.
                zeit = 0.3
        return original(argv, cwd, erlaubt, zeit=zeit)

    monkeypatch.setattr(naht, "prozess", prozess)
    monkeypatch.setattr(ot, "MARKEN_FREMD_ZEIT_S", 0.3, raising=False)
    zeilen, warnungen = ot.marken_abgleich(naht, True)
    assert any("#1448: unklar (Host" in z for z in zeilen)
    assert any("hans-mini" in z and "Zeitgrenze 0.3 s" in z for z in warnungen)
    assert ablage_zustand.lies(ot.MARKEN_AUSFALL_DATEI).get("hans-mini")
    assert welt.labels[1448] == {"laeuft"} and not welt.edits()
    assert spur.read_text(encoding="utf-8").splitlines() == ["aufruf"]
    ot.marken_abgleich(naht, True)
    assert grenzen == [0.3]
    assert spur.read_text(encoding="utf-8").splitlines() == ["aufruf"]
    assert not welt.edits()


def _t5325_marken_klone(welt, monkeypatch):
    original = welt.orca
    klon = {"id": "klon", "hostId": "local", "path": "C:/ks/Bau_System", "branch": "main"}
    welt.fremd = [dict(klon)]

    def orca(*args, zeit=None):
        if args[-1] == "razer":
            welt.calls.append(("orca", *args))
            return {"truncated": False, "worktrees": [dict(klon)],
                    "hostScope": {"omittedHostIds": []}}
        daten = original(*args, zeit=zeit)
        if len(args) == 2:
            daten["hostScope"]["omittedHostIds"].append("razer-id")
            daten["hostScope"]["omittedHostSelectors"].append(
                {"hostId": "razer-id", "selector": "--environment razer"})
        return daten

    monkeypatch.setattr(welt, "orca", orca)


def test_t5325_marken_gleicher_klon_pfad_auf_zwei_rechnern(welt, monkeypatch):
    """Faengt Abgleich-Abbruch bei identischen Hauptklonen statt nur getrennten Listen."""
    _t5325_marken_klone(welt, monkeypatch)
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert not warnungen
    assert "#817: laeuft gesetzt" in zeilen
    assert welt.labels[817] == {"laeuft"}
    assert welt.labels[1448] == set()


def test_t5325_marken_gleicher_ticket_pfad_je_rechner_bewertet(welt):
    """Faengt Pfad-Lookup statt Bestandspruefung je Eintrag (lokal vorhanden/fremd defekt)."""
    welt.labels = {817: {"laeuft"}}
    welt.fremd = [dict(welt.eintrag(), prunable=True)]
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert zeilen == ["#817: Eintrag ohne Ordner (Host hans-mini)"]
    assert not warnungen and not welt.edits()
    assert welt.labels[817] == {"laeuft"}
    # Auch ein fremder Zweig darf nicht auf den lokalen Eintrag mit gleichem Pfad abfaerben.
    welt.fremd[0].update(prunable=False, branch="main")
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert zeilen == ["#817: Ordner mit fremdem Zweig (Host hans-mini: main)"]
    assert not warnungen and not welt.edits()


def test_t5325_board_ohne_warnung_bei_gleichem_klon_pfad(welt, monkeypatch, capsys):
    """Faengt die echte Board-Fehlerhuelle und verlorene Marken-Setzung bei Pfad-Kollision."""
    from contextlib import nullcontext
    _t5325_marken_klone(welt, monkeypatch)
    welt.legacy = SimpleNamespace(_board_abgleich=lambda: None)
    welt.gebunden = lambda *a: nullcontext()
    warnung = ot.Naht.board(welt)
    assert "Laeuft-Nachzug nicht gelaufen" not in warnung
    assert warnung == ""
    assert "#817: laeuft gesetzt" in capsys.readouterr().out
    assert welt.labels[817] == {"laeuft"}
    assert welt.edits()


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return MarkenWelt(tmp_path, monkeypatch)


@pytest.mark.parametrize("hosts", [("hans-mini",), ("hans-mini", "razer")])
def test_T_E2_16_sammelzeile_zaehlt_unklare_tickets(welt, monkeypatch, hosts):
    welt.host_aus = True
    welt.labels[2000] = set()
    original = welt.orca

    def orca(*args, zeit=None):
        daten = original(*args, zeit=zeit)
        if len(args) == 2:
            daten["hostScope"] = {
                "omittedHostIds": list(hosts),
                "omittedHostSelectors": [{"hostId": h, "selector": "--environment " + h}
                                         for h in hosts],
            }
        return daten

    monkeypatch.setattr(welt, "orca", orca)
    zeilen, warnungen = ot.marken_abgleich(welt, False)
    sammel = [z for z in zeilen if "Tickets unklar" in z]
    assert sammel == [h + " nicht erreichbar, 2 Tickets unklar" for h in hosts]
    assert any("#1448: unklar" in z for z in zeilen)
    assert any("#2000: unklar" in z for z in zeilen)
    assert not any("#817: unklar" in z for z in zeilen)
    assert warnungen and not welt.edits()


def test_T_E2_17_board_kurz_mit_korrektur_und_sammelzeile(welt, capsys):
    from contextlib import nullcontext
    welt.host_aus = True
    welt.labels[2000] = set()  # Unklar ohne Marke: nur in der Sammelzahl.
    welt.labels[3000] = {"laeuft"}
    pfad = welt.pfad.parent / "3000"
    pfad.mkdir()
    welt.lokal.append({"path": str(pfad), "branch": "ticket/3000-test"})
    welt.labels[4000] = set()
    welt.lokal.append({"path": str(welt.pfad.parent / "4000"),
                       "branch": "ticket/4000-test"})  # Defekt bleibt laut.
    welt.legacy = SimpleNamespace(_board_abgleich=lambda: None)
    welt.gebunden = lambda *a: nullcontext()
    warnung = ot.Naht.board(welt)  # Echten Nachzug fahren, nicht die Ausgabe nachbauen.
    ausgabe = capsys.readouterr().out
    assert "#817: laeuft gesetzt" in ausgabe
    assert "hans-mini nicht erreichbar, 2 Tickets unklar" in ausgabe
    assert "#1448: unklar" in ausgabe
    assert "#4000: Eintrag ohne Ordner" in ausgabe
    assert "#2000" not in ausgabe
    assert ": ok" not in ausgabe
    assert "#3000" not in ausgabe
    assert welt.labels[817] == {"laeuft"}
    assert len(welt.edits()) == 1
    assert "unvollstaendig" in warnung


def test_T_E2_1_lesend_beide_richtungen(welt):
    zeilen, _ = ot.marken_abgleich(welt, False)
    assert any("Ordner ohne laeuft: #817" in z for z in zeilen)
    assert any("laeuft ohne Ordner: #1448" in z for z in zeilen)
    assert not welt.edits()


@pytest.mark.parametrize("fall,exitcode", [("voll", 0), ("unklar", 3), ("ausfall", 1), ("abbruch", 1)])
def test_T_E2_1_cli_exit_vertrag(welt, monkeypatch, capsys, fall, exitcode):
    if fall == "unklar":
        welt.host_aus = True
    if fall in ("ausfall", "abbruch"):
        def kaputt(*args):
            raise (ot.OrcaAusfall("Probe") if fall == "ausfall" else ot.Abbruch("Probe"))
        monkeypatch.setattr(welt, "orca", kaputt)
    assert ot.main(["marken"], naht=welt) == exitcode
    assert not welt.edits()
    if fall == "ausfall":
        assert "Orca nicht erreichbar" in capsys.readouterr().err


def test_T_E2_2_unklar_kein_ohne_ordner(welt):
    welt.host_aus = True
    zeilen, warnungen = ot.marken_abgleich(welt, False)
    assert warnungen
    assert any("#1448" in z and "unklar (Host" in z for z in zeilen)
    assert not any("laeuft ohne Ordner" in z for z in zeilen)


def test_T_E2_3_setzen_gegenlesen_idempotent(welt):
    welt.labels = {817: set()}
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] == {"laeuft"}
    assert any("#817" in z and "gesetzt" in z for z in zeilen)
    assert ("gh", "issue", "view", "817", "--json", "labels") in welt.calls
    zahl = len(welt.edits())
    ot.marken_abgleich(welt, True)
    assert len(welt.edits()) == zahl


def test_T_E2_4_abnehmen_alle_gelesen(welt):
    welt.labels = {1448: {"laeuft"}}
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.labels[1448]
    assert welt.lesungen == 3  # Vergleich, unmittelbar vorher, nachher
    assert any("#1448" in z and "abgenommen" in z for z in zeilen)


def test_T_E2_5_unklar_schreibt_nichts(welt):
    # Deckt auch T-E2-30 ab: eine bereits vorhandene Marke bei Unklarheit nicht abnehmen.
    welt.labels = {1448: {"laeuft"}}
    welt.host_aus = True
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.edits()
    assert any("unklar (Host" in z for z in zeilen)


def test_T_E2_6_merker_60_min(welt, monkeypatch):
    zeit = [10000.0]
    monkeypatch.setattr(ot.time, "time", lambda: zeit[0])
    welt.host_aus = True
    ot.marken_abgleich(welt, False)
    ot.marken_abgleich(welt, False)
    fremd = lambda: [c for c in welt.calls if c[:4] == ("orca", "worktree", "list", "--environment")]
    assert len(fremd()) == 1
    zeit[0] += 3600
    ot.marken_abgleich(welt, False)
    assert len(fremd()) == 2


def test_T_E2_7_board_reihenfolge_und_warnung(monkeypatch):
    from contextlib import nullcontext
    spur = []
    naht = object.__new__(ot.Naht)
    naht.legacy = SimpleNamespace(_board_abgleich=lambda: spur.append("board"))
    naht.gebunden = lambda *a: nullcontext()
    def abgleich(n, wirken, *, kurz):
        assert wirken and kurz and n is naht
        spur.append("marken")
        return ["gesetzt"], []
    monkeypatch.setattr(ot, "marken_abgleich", abgleich)
    naht.board()
    assert spur == ["marken", "board"]
    def fehler(*a, **k):
        raise ot.Abbruch("Probe")
    monkeypatch.setattr(ot, "marken_abgleich", fehler)
    assert "Probe" in naht.board()
    assert spur[-1] == "board"


def test_T_E2_8_ruhen_frisch_und_unklar_naechster_lauf(welt):
    # W7 nach W2/W5: eine andere Sitzung hatte die Marke dazwischen gesetzt.
    welt.labels = {817: {"laeuft"}}
    welt.lokal = []
    welt.host_aus = True
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] and not welt.edits()
    assert any("unklar" in z for z in zeilen)
    # Merker bleibt absichtlich gueltig; eine andere erreichbare Welt fuer die Vollsicht.
    import ablage_zustand
    ablage_zustand.aendere(ot.MARKEN_AUSFALL_DATEI, lambda d: {})
    welt.host_aus = False
    vorher = welt.lesungen
    ot.marken_abgleich(welt, True)
    assert not welt.labels[817]
    assert welt.lesungen - vorher == 3


def test_T_E2_9_ordner_nach_setzen_weg(welt):
    welt.labels = {817: set()}
    def edit(w, args):
        if "--add-label" in args:
            w.lokal = []
    welt.beim_edit = edit
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.labels[817]
    assert any("abgenommen" in z for z in zeilen)


def test_T_E2_9_pingpong_nur_in_diesem_lauf(welt):
    welt.labels = {817: set()}
    def edit(w, args):
        w.lokal = [] if "--add-label" in args else [w.eintrag()]
    welt.beim_edit = edit
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert any("Ping-Pong" in z for z in zeilen)
    assert len(welt.edits()) == 4  # Setzen/Ab/Zusetzen/Ab: Setzen zweimal rueckgaengig
    welt.beim_edit = None
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] == {"laeuft"}
    assert not any("Ping-Pong" in z for z in zeilen)


@pytest.mark.parametrize("unklar", [False, True])
def test_T_E2_30_ordner_vor_setzen_weg_schreibt_nichts(welt, unklar):
    """Nachbar T-E2-9 entfernt erst nach dem Edit; hier veraltet schon die Setzgrundlage."""
    welt.labels = {817: set()}
    welt.host_aus = unklar
    def lesen(w):
        if w.lesungen == 2:
            w.lokal = []
    welt.beim_lesen = lesen
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert not welt.edits() and not welt.labels[817]
    if unklar:
        assert warnungen and any("#817: unklar (Host" in z for z in zeilen)
    else:
        assert not warnungen
        assert any("#817: Ordnerlage inzwischen geaendert" in z for z in zeilen)


@pytest.mark.parametrize("vorher,nachher", [
    ("steht", "leer"), ("steht", "unklar"),
    ("leer", None), ("unklar", None),
])
def test_T_E2_31_wiederherstellung_ist_keine_eigene_setzung(welt, vorher, nachher):
    """T-E2-11 deckt stabile Wiederherstellung ab; hier aendert sich deren Vor-/Nachsicht."""
    welt.labels = {817: {"laeuft"}}
    welt.lokal = []

    def lesen(w):
        if w.lesungen == 3:
            w.lokal = [w.eintrag()]
        if w.lesungen == 4:
            w.lokal = [w.eintrag()] if vorher == "steht" else []
            w.host_aus = vorher == "unklar"

    def edit(w, args):
        if "--add-label" in args:
            w.lokal = [w.eintrag()] if nachher == "steht" else []
            w.host_aus = nachher == "unklar"

    welt.beim_lesen, welt.beim_edit = lesen, edit
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    richtungen = ["--add-label" in edit for edit in welt.edits()]
    erwartet = [False] if vorher != "steht" else (
        [False, True, False] if nachher == "leer" else [False, True])
    assert richtungen == erwartet
    assert welt.labels[817] == ({"laeuft"} if vorher == "steht" and nachher != "leer" else set())
    assert any("#817: laeuft wieder gesetzt" in z for z in zeilen) == (vorher == "steht")
    assert not any("eigene Setzung zurueckgenommen" in z for z in zeilen)
    unklar = "unklar" in (vorher, nachher)
    assert bool(warnungen) == unklar
    assert any("#817: unklar (Host" in z for z in zeilen) == unklar


def test_T_E2_9_nach_setzen_unklar_marke_bleibt(welt):
    # Runde 6 / T-E2-30: eigene Setzung ruecknehmen statt falsche Marke bei Unklarheit liegen lassen.
    welt.labels = {817: set()}
    def edit(w, args):
        w.lokal = []
        w.host_aus = True
    welt.beim_edit = edit
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert not welt.labels[817]
    assert len(welt.edits()) == 2
    assert "--remove-label" in welt.edits()[-1]
    assert warnungen and any("unklar (Host" in z for z in zeilen)
    assert any("#817" in z and "eigene Setzung" in z and "abgenommen" in z for z in zeilen)


def test_T_E2_10_geschlossen_nach_setzen(welt):
    welt.labels = {817: set()}
    welt.beim_edit = lambda w, args: setattr(w, "state", "CLOSED")
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.labels[817]
    assert any("geschlossen" in z for z in zeilen)


@pytest.mark.parametrize("unklar", [False, True])
def test_T_E2_11_ordner_nach_abnehmen_wiederherstellen(welt, unklar):
    welt.labels = {817: {"laeuft"}}
    welt.lokal = []
    def lesen(w):
        if w.lesungen == 3:
            w.lokal = [w.eintrag()]
    welt.beim_lesen = lesen
    welt.host_aus = unklar
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] == {"laeuft"}
    if unklar:
        assert not welt.edits()
    else:
        assert len(welt.edits()) == 2
        assert any("wieder" in z for z in zeilen)


@pytest.mark.parametrize("wiederherstellen", [False, True])
def test_T_E2_12_beide_setzwege_geschlossen(welt, wiederherstellen):
    welt.labels = {817: {"laeuft"} if wiederherstellen else set()}
    if wiederherstellen:
        welt.lokal = []
        def lesen(w):
            if w.lesungen == 3:
                w.lokal = [w.eintrag()]
        welt.beim_lesen = lesen
    welt.beim_edit = lambda w, args: setattr(w, "state", "CLOSED")
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.labels[817]
    assert any("geschlossen" in z for z in zeilen)


@pytest.mark.parametrize("fremd", [False, True])
@pytest.mark.parametrize("marke", [False, True])
def test_T_E2_13_eintrag_ohne_ordner(welt, fremd, marke):
    welt.labels = {817: {"laeuft"} if marke else set()}
    if fremd:
        welt.lokal = []
        welt.fremd = [{**welt.eintrag(), "prunable": True}]
    else:
        welt.pfad.rmdir()
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert not welt.edits()
    assert any("Eintrag ohne Ordner (Host" in z for z in zeilen)


@pytest.mark.parametrize("state", ["CLOSED", "OPEN"])
def test_T_E2_14_ein_setzpfad_prueft_zustand(welt, monkeypatch, capsys, state):
    welt.labels = {817: set()}
    welt.state = state
    monkeypatch.setattr(ts, "_gh", welt.gh)
    ts._laeuft_marke(817, True)
    assert bool(welt.labels[817]) == (state == "OPEN")
    assert any(c[-2:] == ("--json", "state") for c in welt.calls)
    if state == "CLOSED":
        assert "geschlossen" in capsys.readouterr().err


@pytest.mark.parametrize("marke", [False, True])
@pytest.mark.parametrize("fremd", [False, True])
def test_T_E2_18_ordner_ohne_branch(welt, marke, fremd):
    """Rebase: fehlender Branch darf einen vorhandenen Steuer-Ordner nicht verstecken."""
    welt.labels = {817: {"laeuft"} if marke else set()}
    eintrag = {**welt.eintrag(), "branch": None}
    welt.lokal = [] if fremd else [eintrag]
    welt.fremd = [eintrag] if fremd else []
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] == {"laeuft"}
    assert not any("abgenommen" in z for z in zeilen)


@pytest.mark.parametrize("zweig", ["main", "ticket/1448-fremd"])
@pytest.mark.parametrize("marke", [False, True])
@pytest.mark.parametrize("fremd", [False, True])
@pytest.mark.parametrize("kurz", [False, True])
def test_T_E2_22_ordner_mit_fremdem_zweig(welt, zweig, marke, fremd, kurz):
    """Stehender Steuer-Ordner mit fremdem Zweig ist weder leer noch ein Setzauftrag."""
    welt.labels = {817: {"laeuft"} if marke else set()}
    eintrag = {**welt.eintrag(), "branch": zweig}
    if fremd:
        eintrag["path"] = "C:/fremd/817"
    welt.lokal = [] if fremd else [eintrag]
    welt.fremd = [eintrag] if fremd else []
    zeilen, _ = ot.marken_abgleich(welt, True, kurz=kurz)
    assert welt.labels[817] == ({"laeuft"} if marke else set())
    assert not welt.edits()
    assert any("#817" in z and "Ordner mit fremdem Zweig" in z and zweig in z for z in zeilen)


@pytest.mark.parametrize("phase", ["edit", "labels", "state", "liste"])
def test_T_E2_19_ticketfehler_isoliert_und_korrekturen_sichtbar(welt, monkeypatch, phase):
    welt.labels = {817: set(), 1448: {"laeuft"}, 2000: {"laeuft"}}
    original = welt.gh
    fehler_nr = "817" if phase == "state" else "1448"

    def gh(*args):
        if args[2:3] == (fehler_nr,) and (args[1] == phase or args[-1] == phase):
            raise ot.Abbruch("Probe " + phase)
        return original(*args)

    monkeypatch.setattr(welt, "gh", gh)
    if phase == "liste":
        def lesen(w):
            # Runde 6: zusaetzliche Vor-Setz-Lesung fuer #817; Fehler weiter VOR Abnahme von #1448.
            if w.lesungen == 4:
                raise ot.OrcaAusfall("Probe Liste")
        welt.beim_lesen = lesen
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert any("#817" in z and "gesetzt" in z for z in zeilen)
    assert any("#" + fehler_nr in z and "WARNUNG" in z for z in warnungen)
    assert not welt.labels[2000]  # einzelner Fehler beendet die uebrigen Tickets nicht
    if phase == "labels":
        assert any("#1448" in z and "abgenommen" in z for z in zeilen)


@pytest.mark.parametrize("phase", ["edit", "labels"])
def test_T_E2_19_zwei_fehler_hintereinander_stoppen(welt, monkeypatch, phase):
    welt.labels = {817: set(), 1448: {"laeuft"}, 2000: {"laeuft"}}
    original = welt.gh

    def gh(*args):
        if args[1] == phase or args[-1] == phase:
            raise ot.Abbruch("Probe")
        return original(*args)

    monkeypatch.setattr(welt, "gh", gh)
    zeilen, warnungen = ot.marken_abgleich(welt, True)
    assert welt.labels[2000] == {"laeuft"}
    assert any("hintereinander" in z for z in warnungen)
    assert sum("Probe" in z for z in warnungen) == 2
    if phase == "labels":
        assert any("#817" in z and "gesetzt" in z for z in zeilen)


@pytest.mark.parametrize("kurz", [False, True])
def test_T_E2_21_merker_nur_sammelzeile_im_nachzug(welt, capsys, kurz):
    welt.host_aus = True
    _, warnungen = ot.marken_abgleich(welt, True, kurz=True)
    assert warnungen  # erster Ausfall bleibt laut
    zeilen, warnungen = ot.marken_abgleich(welt, True, kurz=kurz)
    assert any("hans-mini nicht erreichbar" in z for z in zeilen)
    assert bool(warnungen) == (not kurz)
    from contextlib import nullcontext
    welt.legacy = SimpleNamespace(_board_abgleich=lambda: None)
    welt.gebunden = lambda *a: nullcontext()
    capsys.readouterr()
    assert ot.Naht.board(welt) == ""
    ausgabe = capsys.readouterr()
    assert "Tickets unklar" in ausgabe.out and "#1448" not in ausgabe.out
    assert "WARNUNG" not in ausgabe.out + ausgabe.err
    assert ot.main(["marken"], naht=welt) == 3  # explizite Messung bleibt unvollstaendig
    assert "WARNUNG" in capsys.readouterr().err


def test_T_E2_15_hostid_local_aus_fremder_umgebung(welt):
    welt.labels = {817: set()}
    welt.lokal = []
    welt.fremd = [{**welt.eintrag(), "path": "C:/fremd/817", "hostId": "local"}]
    zeilen, _ = ot.marken_abgleich(welt, True)
    assert welt.labels[817] == {"laeuft"}
    assert not any("Eintrag ohne Ordner" in z for z in zeilen)
