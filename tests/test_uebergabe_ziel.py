"""Tests fuer scripts/uebergabe_ziel.py (Ticket #4028, Plan BAUPLAN_4028.md).

Kein Netz, kein echtes gh/orca: beide Programme sind ueber die Naehte KS_GH_BIN/KS_ORCA_BIN
durch Aufzeichner ersetzt (Bauart wie tests/test_herzschlag.py). Geprueft wird `ziel_lage`
je Zustand, die Zeitgrenzen und dass bei fehlendem Ticket-Ordner kein orca-Aufruf faellt.

Rueckverfolgung (Test-ID | BAUPLAN_4028.md | Satz):
- test_zustand_je_lage | Empfehlung | "`ziel_lage(nr)` (`offen_mit_sitzung | offen_ohne_sitzung | geschlossen_ohne_sitzung | geschlossen_mit_sitzung | unbekannt`)"
- test_ordner_fehlt_kein_orca_aufruf | IST | "Ohne Ordner/Sitzung nur Protokollzeile `keine_sitzung` (`ordner_fehlt`|`keine_sitzung`)"
- test_fehler_ist_unbekannt_nie_exception | "Laut melden" konkret | "unbekannt: Warnung „Ziel nicht prüfbar“"
- test_haengender_aufruf_endet_an_der_grenze | Zeitgrenzen | "je Aufruf 4 s ... darüber Warnung „nicht prüfbar“"
- test_beide_aufrufe_laufen_parallel | Zeitgrenzen | "Die beiden Aufrufe laufen möglichst parallel."
- test_grenzwerte_wie_im_plan | Zeitgrenzen | "je Aufruf 4 s ...; Gesamtbudget des Wächters 8 s"
- test_nur_lesende_aufrufe | Harte Regeln des Auftrags | "nur gh-Lesen erlaubt"
"""
import json
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import uebergabe_ziel as uz  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ziel_lage startet gh/orca als Kindprozess (Aufzeichner-Programme); "
                         "Zeitgrenze und Parallelitaet sind nur mit echten Prozessen messbar",
    zustaendig="ticket-4028",
)

GH_FAKE = """\
import json, os, sys, time
# Je Aufruf eine eigene Datei: parallele Aufrufe (gh und orca, mehrere Ziele) haengen sonst in einer
# gemeinsamen Datei an und zerreissen sich unter Last gegenseitig die Zeilen (Rot-Tor-Befund #4028).
with open(os.path.join(os.environ["FAKE_MARKER"], "%d.jsonl" % os.getpid()), "a", encoding="utf-8") as f:
    f.write(json.dumps(["gh"] + sys.argv[1:]) + "\\n")
modus = os.environ.get("FAKE_GH_MODUS", "OPEN")
if os.environ.get("FAKE_GH_SCHLAF"):
    time.sleep(float(os.environ["FAKE_GH_SCHLAF"]))
if modus == "FEHLER":
    sys.stderr.write("gh: kaputt\\n")
    sys.exit(1)
if modus == "MUELL":
    sys.stdout.write("kein json")
else:
    sys.stdout.write(json.dumps({"state": modus}))
"""

ORCA_FAKE = """\
import json, os, sys, time
# Je Aufruf eine eigene Datei: parallele Aufrufe (gh und orca, mehrere Ziele) haengen sonst in einer
# gemeinsamen Datei an und zerreissen sich unter Last gegenseitig die Zeilen (Rot-Tor-Befund #4028).
with open(os.path.join(os.environ["FAKE_MARKER"], "%d.jsonl" % os.getpid()), "a", encoding="utf-8") as f:
    f.write(json.dumps(["orca"] + sys.argv[1:]) + "\\n")
if os.environ.get("FAKE_ORCA_SCHLAF"):
    time.sleep(float(os.environ["FAKE_ORCA_SCHLAF"]))
if os.environ.get("FAKE_ORCA_FEHLER"):
    sys.stderr.write("orca: kaputt\\n")
    sys.exit(1)
sys.stdout.write(open(os.environ["FAKE_ORCA_AGENTEN"], encoding="utf-8").read())
"""

MIT_SITZUNG = [{"orcaSessionId": "ses-1", "state": "working", "updatedAt": 1795975977908}]


class Welt:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.mp = monkeypatch
        self.marker = tmp_path / "aufrufe"
        self.marker.mkdir()
        self.agenten_datei = tmp_path / "agenten.json"
        self.worktrees = tmp_path / "worktrees"
        self.worktrees.mkdir()
        gh = tmp_path / "fake_gh.py"
        gh.write_text(GH_FAKE, encoding="utf-8")
        orca = tmp_path / "fake_orca.py"
        orca.write_text(ORCA_FAKE, encoding="utf-8")
        for name, wert in {
            "KS_GH_BIN": json.dumps([sys.executable, str(gh)]),
            "KS_ORCA_BIN": json.dumps([sys.executable, str(orca)]),
            "KS_WORKTREES_ROOT": str(self.worktrees),
            "FAKE_MARKER": str(self.marker),
            "FAKE_ORCA_AGENTEN": str(self.agenten_datei),
        }.items():
            monkeypatch.setenv(name, wert)
        for name in ("KS_SYSTEM_ORT", "FAKE_GH_MODUS", "FAKE_GH_SCHLAF",
                     "FAKE_ORCA_SCHLAF", "FAKE_ORCA_FEHLER"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv("KS_UEBERGABE_AUFRUF_S", raising=False)
        monkeypatch.delenv("KS_UEBERGABE_GESAMT_S", raising=False)
        self.agenten([])

    def agenten(self, liste):
        self.agenten_datei.write_text(json.dumps({"result": {"agents": liste}}), encoding="utf-8")

    def ordner(self, nr):
        (self.worktrees / str(nr)).mkdir(exist_ok=True)

    def aufrufe(self):
        return [json.loads(z) for datei in sorted(self.marker.glob("*.jsonl"))
                for z in datei.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


# Abweichung (Begruendung): Zustands-Tests pruefen die Zuordnung, nicht die Zeitgrenze. Ein
# Python-Kindprozess braucht auf ausgelasteten Rechnern mehrere Sekunden zum Start; die
# Produktionsgrenzen (4 s/8 s) werden in den Zeit-Tests unten und im Hook-Test geprueft.
LOCKER = {"aufruf_s": 60.0, "gesamt_s": 120.0}


@pytest.mark.parametrize("gh,ordner,agenten,erwartet", [
    ("OPEN", True, MIT_SITZUNG, "offen_mit_sitzung"),
    ("OPEN", True, [], "offen_ohne_sitzung"),
    ("OPEN", False, [], "offen_ohne_sitzung"),
    ("CLOSED", True, [], "geschlossen_ohne_sitzung"),
    ("CLOSED", False, [], "geschlossen_ohne_sitzung"),
    ("CLOSED", True, MIT_SITZUNG, "geschlossen_mit_sitzung"),
])
def test_zustand_je_lage(welt, gh, ordner, agenten, erwartet):
    welt.mp.setenv("FAKE_GH_MODUS", gh)
    if ordner:
        welt.ordner(2678)
    welt.agenten(agenten)
    assert uz.ziel_lage("2678", **LOCKER) == erwartet


def test_ordner_fehlt_kein_orca_aufruf(welt):
    welt.mp.setenv("FAKE_GH_MODUS", "CLOSED")
    assert uz.ziel_lage("2678", **LOCKER) == "geschlossen_ohne_sitzung"
    quellen = [a[0] for a in welt.aufrufe()]
    assert quellen == ["gh"]


def test_gh_fragt_das_richtige_repo_und_die_nummer(welt):
    welt.ordner(2678)
    uz.ziel_lage("2678", **LOCKER)
    gh = [a for a in welt.aufrufe() if a[0] == "gh"]
    assert gh == [["gh", "issue", "view", "2678", "--repo", "Hans-Henschel/kalter-stern",
                   "--json", "state"]]
    orca = [a for a in welt.aufrufe() if a[0] == "orca"]
    assert orca[0][1:3] == ["agent", "list"]
    assert orca[0][3:5] == ["--worktree", "path:" + str(welt.worktrees / "2678")]


def test_nur_lesende_aufrufe(welt):
    welt.ordner(2678)
    uz.ziel_lage("2678", **LOCKER)
    for a in welt.aufrufe():
        assert "comment" not in a and "send" not in a and "edit" not in a


@pytest.mark.parametrize("stoerung", ["gh_fehler", "gh_muell", "orca_fehler", "orca_muell"])
def test_fehler_ist_unbekannt_nie_exception(welt, stoerung):
    welt.ordner(2678)
    if stoerung == "gh_fehler":
        welt.mp.setenv("FAKE_GH_MODUS", "FEHLER")
    elif stoerung == "gh_muell":
        welt.mp.setenv("FAKE_GH_MODUS", "MUELL")
    elif stoerung == "orca_fehler":
        welt.mp.setenv("FAKE_ORCA_FEHLER", "1")
    else:
        welt.agenten_datei.write_text("kein json", encoding="utf-8")
    zustand, grund = uz.pruefe("2678", **LOCKER)
    assert zustand == "unbekannt"
    assert grund


def test_programm_fehlt_ist_unbekannt(welt):
    welt.mp.setenv("KS_GH_BIN", str(welt.tmp / "gibt-es-nicht.exe"))
    assert uz.ziel_lage("2678") == "unbekannt"


def test_haengender_aufruf_endet_an_der_grenze(welt):
    welt.ordner(2678)
    welt.mp.setenv("FAKE_GH_SCHLAF", "30")
    start = time.monotonic()
    zustand, grund = uz.pruefe("2678", aufruf_s=0.8, gesamt_s=3.0)
    dauer = time.monotonic() - start
    assert zustand == "unbekannt"
    assert dauer < 3.0, dauer


def test_beide_aufrufe_laufen_parallel(welt):
    welt.ordner(2678)
    welt.agenten(MIT_SITZUNG)
    welt.mp.setenv("FAKE_GH_SCHLAF", "3")
    welt.mp.setenv("FAKE_ORCA_SCHLAF", "3")
    start = time.monotonic()
    assert uz.ziel_lage("2678", **LOCKER) == "offen_mit_sitzung"
    # Seriell waeren es >= 6 s plus Startkosten; parallel knapp ueber 3 s.
    assert time.monotonic() - start < 5.8


def test_grenzwerte_wie_im_plan():
    # Wert 4 s je Aufruf / 8 s gesamt: Plan "Zeitgrenzen"; settings-timeout 10 s liegt darueber.
    assert uz.ZEIT_AUFRUF_S == 4.0
    assert uz.ZEIT_GESAMT_S == 8.0


def test_frist_naht_default_und_ueberschreibung(welt):
    # Ohne Naht gelten 4 s/8 s (Produktionswerte, Plan "Zeitgrenzen").
    assert (uz.aufruf_frist_s(), uz.gesamt_frist_s()) == (4.0, 8.0)
    welt.mp.setenv("KS_UEBERGABE_AUFRUF_S", "30")
    welt.mp.setenv("KS_UEBERGABE_GESAMT_S", "50.5")
    assert (uz.aufruf_frist_s(), uz.gesamt_frist_s()) == (30.0, 50.5)


@pytest.mark.parametrize("wert", ["", "abc", "0", "-3", "inf", "nan"])
def test_frist_naht_unsinn_faellt_auf_produktionswert(welt, wert):
    welt.mp.setenv("KS_UEBERGABE_AUFRUF_S", wert)
    welt.mp.setenv("KS_UEBERGABE_GESAMT_S", wert)
    assert (uz.aufruf_frist_s(), uz.gesamt_frist_s()) == (4.0, 8.0)
