# -*- coding: utf-8 -*-
"""W-SCHLANK-W3B-E3b5b-1 — die Quarantaene-Liste: abgenommene Beispiele als Tests.

Quelle: Bauplan `BAUPLAN_SYS-SCHLANK-01_W3b.md`,
Abschnitt "Karte der Welle" (Beispiele zur Abnahme, Hans 2026-10-25, Pruefziffer
35837c822b1c). Hier geprueft: Beispiele 2, 3, 5, 6, 7, 9 und 8 (soweit ohne
Pull-Request-Automatik pruefbar). Nicht hier: Beispiel 1 und 4 (Verhalten der
eintragenden Sitzung bzw. Reparatur der Ursache (regel_pannenhilfe) — andere Rolle) und
Beispiel 10 (Pflicht-Schaltungs-Etappe E3b.4).

Aufbau:
  * Beispiele 2, 3, 7, 8 und 9/Job-Optionen fahren ein Kind-pytest in einem
    Wegwerf-Baum (`tmp_path`). Der Kind-Baum bekommt einen duennen conftest, der
    GENAU die Hook-Funktion aus `tests/conftest.py` laedt und ihre Listen-Konstante
    auf die Wegwerf-Liste zeigt (Naht an der Systemgrenze "Listendatei", V4) —
    derselbe Parser, derselbe Hook, dieselbe Fristregel wie im Betrieb.
  * Beispiele 5, 6 und die Randtag-Regel laufen im Prozess gegen
    `scripts/testgate_klassen.py` (Listen-Waechter) auf Wegwerf-Baeumen.

Wert/Quelle/Konsequenz der Zeitgrenze: `KIND_ZEITGRENZE_S = 300` — Quelle:
groesster gemessener Kind-Lauf dieses Pakets war 2,4 s (Praxistest E3b.5b-0,
`-n 2`); Konsequenz: ein haengendes Kind endet rot nach 5 min, nicht nie (H6).

Richtlinie `regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md` H1-H6: nur `tmp_path` (H5), jeder Kindprozess
mit `timeout` und `stdin=subprocess.DEVNULL` (H6), keine feste Wartezeit (H2),
kein Assert auf Zufall/Uhrzeit (H3) — die Fristen sind selbst gesetzte Werte
relativ zu `date.today()`.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TESTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import testgate_klassen as tk  # noqa: E402

KIND_ZEITGRENZE_S = 300
STAMM = "tests/test_stamm.py"
INFRA = sorted(tk.INFRA_AUSNAHME)

TESTDATEIEN = {
    "test_q_rot.py": (
        "def test_rot():\n"
        "    assert 1 == 2\n"
        "\n"
        "\n"
        "def test_zweiter_rot():\n"
        "    assert 'a' == 'b'\n"
    ),
    "test_q_gruen.py": "def test_gruen():\n    assert True\n",
}

#: Duenner Kind-conftest: laedt die ECHTE Hook-Funktion aus `tests/conftest.py`
#: (kein zweiter Parser) und zeigt nur ihre Listendatei auf die Wegwerf-Liste.
KIND_CONFTEST = '''\
import importlib.util
import os
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "ks_w3_echte_conftest", str(Path(os.environ["KS_W3_ECHTE_CONFTEST"])))
_modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_modul)
_modul.QUARANTAENE_DATEI = Path(os.environ["KS_W3_LISTE"])
pytest_collection_modifyitems = _modul.pytest_collection_modifyitems
'''


# --------------------------------------------------------------------------- #
# Helfer
# --------------------------------------------------------------------------- #

def _datum(tage: int) -> str:
    """Frist als `JJJJ-MM-TT`, relativ zu heute (H3: kein fester Kalendertag)."""
    return (date.today() + timedelta(days=tage)).isoformat()


def _testzeile(kennung: str, *, bis: str, zustaendig: str = "ticket-9001") -> str:
    return ("%s | wackelt unter Last (1 von 3 rot) | gruen nach Neustart | %s | bis %s"
            % (kennung, zustaendig, bis))


def _kind_baum(tmp_path: Path, liste: list[str], *, unterordner=()) -> Path:
    """Wegwerf-Wurzel mit conftest, pytest.ini, zwei Testdateien und der Liste."""
    arbeit = tmp_path / "kind"
    arbeit.mkdir()
    (arbeit / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (arbeit / "conftest.py").write_text(KIND_CONFTEST, encoding="utf-8")
    for name, quelle in TESTDATEIEN.items():
        ziel = arbeit / name
        if name in unterordner:
            ziel = arbeit / "unter" / name
            ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(quelle, encoding="utf-8")
    (tmp_path / "quarantaene.txt").write_text(
        "".join(z + "\n" for z in liste), encoding="utf-8")
    return arbeit


def _kind_pytest(tmp_path: Path, *, liste: list[str], argumente, optionen=(),
                 unterordner=()):
    """Kind-pytest; liefert (returncode, ausgabe)."""
    arbeit = _kind_baum(tmp_path, liste, unterordner=unterordner)
    ausgabe = tmp_path / "kind.out"
    env = dict(os.environ)
    env["KS_W3_ECHTE_CONFTEST"] = str(TESTS / "conftest.py")
    env["KS_W3_LISTE"] = str(tmp_path / "quarantaene.txt")
    befehl = [sys.executable, "-X", "utf8", "-m", "pytest", *map(str, argumente),
              "-p", "no:cacheprovider", "-q", "-ra",
              "--rootdir", str(arbeit), "-c", str(arbeit / "pytest.ini"), *optionen]
    with open(ausgabe, "wb") as fh:      # Datei statt Rohr: kein Enkel haelt ein Rohr
        proc = subprocess.run(befehl, cwd=str(arbeit), env=env,
                              stdin=subprocess.DEVNULL, stdout=fh,
                              stderr=subprocess.STDOUT, timeout=KIND_ZEITGRENZE_S)
    return proc.returncode, ausgabe.read_text(encoding="utf-8", errors="replace")


def _echtes_conftest():
    """`tests/conftest.py` als Modul laden (nur fuer den Hook-Test unten)."""
    import importlib.util
    name = "_ks_w3_echtes_conftest"
    spec = importlib.util.spec_from_file_location(name, TESTS / "conftest.py")
    if spec is None or spec.loader is None:
        raise ImportError("kein Loader fuer %s" % (TESTS / "conftest.py"))
    modul = importlib.util.module_from_spec(spec)
    sys.modules[name] = modul
    try:
        spec.loader.exec_module(modul)
    finally:
        sys.modules.pop(name, None)
    return modul


def _baum(root: Path, *, aus=None, dateien=()) -> Path:
    """Baum mit der Ausnahme-Liste und Testdateien anlegen (wie test_testgate_listenwaechter).

    Seit W-TESTGATE-KLASSEN-1 laeuft jede Testdatei ausser Ausnahme/Infra;
    eine Bau-Auswahl-Datei gibt es nicht mehr. Die Ausnahme-Liste liegt immer im
    Baum (leer, wenn `aus` fehlt): sie macht ihn zum Listen-Baum."""
    root.mkdir(parents=True, exist_ok=True)
    (root / tk.AUSNAHMEN_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / tk.AUSNAHMEN_REL).write_text("".join(z + "\n" for z in (aus or [])), encoding="utf-8")
    for rel in list(dateien):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    return root


def _arten(erg: dict) -> set:
    return {(b["art"], b["pfad"]) for b in erg["befunde"]}


def _delta(a: Path, k: Path, entries=()) -> dict:
    return tk.delta_befunde(list(entries), a, k)


# --------------------------------------------------------------------------- #
# Beispiel 2 — gelisteter roter Test: Lauf gruen, "erwartet rot"
# --------------------------------------------------------------------------- #

def test_beispiel_2_quarantaene_test_rot_lauf_gruen(tmp_path):
    """Beispiel 2: steht der Test in der Liste und wird rot, ist der Lauf gruen und
    der Test steht als XFAIL (erwartet rot) in der Zusammenfassung."""
    rc, text = _kind_pytest(
        tmp_path,
        liste=[_testzeile("test_q_rot.py::test_rot", bis=_datum(7))],
        argumente=["test_q_rot.py::test_rot"])
    print(text[-1500:])
    assert rc == 0, "Lauf nicht gruen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "XFAIL" in text and "test_rot" in text, text[-2500:]
    assert "xfailed" in text, text[-1500:]


def test_beispiel_2_testzeile_mit_backslash_pfad_wirkt(tmp_path):
    """Audit-R2 (Befund 2): eine Test-Zeile mit `\\` im Pfad setzt denselben xfail
    wie die Schreibweise mit `/` — Listen-Kennung und `item.nodeid` werden auf
    dieselbe POSIX-Form gebracht."""
    kennung = "unter\\test_q_rot.py::test_rot"
    rc, text = _kind_pytest(
        tmp_path,
        liste=[_testzeile(kennung, bis=_datum(7))],
        argumente=["unter/test_q_rot.py::test_rot"],
        unterordner={"test_q_rot.py"})
    print(text[-1500:])
    assert rc == 0, "Lauf nicht gruen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "XFAIL" in text and "test_rot" in text, text[-2500:]

    # Der gemeinsame Parser gibt die Kennung bereits POSIX-normalisiert heraus;
    # der Hook bringt beim Abgleich zusaetzlich seine Schluessel auf diese Form.
    aus = tk._parse_ausnahmen(_testzeile(kennung, bis=_datum(7)) + "\n")
    assert set(aus.tests) == {"unter/test_q_rot.py::test_rot"}, aus.tests


class _ListenStub:
    """Waechter-Ersatz, der die Test-Zeile mit ROHEN Schluesseln liefert."""

    ListenFehler = Exception

    def __init__(self, zeile):
        self.zeile = zeile

    def lies_quarantaene(self, pfad, heute):
        return ({self.zeile.kennung: self.zeile}, [], [])


class _FakeItem:
    def __init__(self, nodeid):
        self.nodeid = nodeid
        self.marker = None

    def add_marker(self, marker):
        self.marker = marker

    def get_closest_marker(self, name):
        """Dieses Test-Item traegt keine vorab gesetzten Marken."""
        return None


def test_hook_normalisiert_listen_schluessel_selbst(monkeypatch):
    """Audit-R2 (Befund 2): der Hook normalisiert die Schluessel aus der Liste
    selbst (nicht nur `item.nodeid`) — rot ohne die Zeile `aktiv = {...}` in
    `pytest_collection_modifyitems`."""
    monkeypatch.setenv("KS_NUR_LOKAL", "1")  # Runner-Zweig auch lokal mitpruefen.
    modul = _echtes_conftest()
    roh = "unter\\test_q_rot.py::test_rot"
    zeile = tk.TestZeile(kennung=roh, datei="unter\\test_q_rot.py",
                         grund="wackelt", wieder="gruen",
                         zustaendig="ticket-9001",
                         bis=date.today() + timedelta(days=1))
    monkeypatch.setattr(modul, "_waechter_modul", lambda: _ListenStub(zeile))
    item = _FakeItem("unter/test_q_rot.py::test_rot")
    modul.pytest_collection_modifyitems(None, None, [item])
    assert item.marker is not None, "Hook hat die Backslash-Kennung nicht getroffen"


# --------------------------------------------------------------------------- #
# Beispiel 3 — gelisteter gruener Test: Lauf gruen, "unerwartet gruen"
# --------------------------------------------------------------------------- #

def test_beispiel_3_quarantaene_test_gruen_lauf_gruen(tmp_path):
    """Beispiel 3: laeuft der gelistete Test gruen, bleibt der Lauf gruen und der
    Test steht als XPASS (unerwartet gruen) in der Zusammenfassung."""
    rc, text = _kind_pytest(
        tmp_path,
        liste=[_testzeile("test_q_gruen.py::test_gruen", bis=_datum(7))],
        argumente=["test_q_gruen.py::test_gruen"])
    print(text[-1500:])
    assert rc == 0, "Lauf nicht gruen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "XPASS" in text and "test_gruen" in text, text[-2500:]
    assert "xpassed" in text, text[-1500:]


# --------------------------------------------------------------------------- #
# Beispiel 5 — ganze Tor-Datei in die Ausnahme-Liste: Befund, Lauf rot
# --------------------------------------------------------------------------- #

def test_beispiel_5_ganze_datei_aus_dem_tor_ist_befund(tmp_path):
    """Beispiel 5: verschiebt jemand eine Testdatei, die im Tor lief, als GANZE
    Datei in die Ausnahme-Liste, meldet der Waechter b2 — auch mit Grund und
    Wiedereinstieg (Regel R-Datei)."""
    datei = "tests/test_im_tor.py"
    a = _baum(tmp_path / "a", dateien=[STAMM, datei] + INFRA)
    k = _baum(tmp_path / "k", aus=["%s | rot seit heute | wieder rein, wenn gruen" % datei],
              dateien=[STAMM, datei] + INFRA)
    erg = _delta(a, k, [("A", tk.AUSNAHMEN_REL, None)])
    assert ("b2", datei) in _arten(erg), erg["befunde"]
    text = [b["text"] for b in erg["befunde"] if b["art"] == "b2"][0]
    assert "Regel R-Datei" in text and "Test-Zeile" in text, text


def test_beispiel_5_umbenennen_und_ausnehmen_ist_befund(tmp_path):
    """Beispiel 5 (Audit-R1): die Tor-Datei wird umbenannt (git mv) und der NEUE
    Pfad als ganze Datei in die Ausnahme-Liste gesetzt — gleiche Wirkung wie am
    gleichen Pfad, also Befund b2 (Regel R-Datei). Ein schon vorher ausgenommener
    Eintrag, der nur mit umbenannt wird, ist dagegen kein Befund."""
    alt, neu = "tests/test_im_tor.py", "tests/test_umbenannt.py"
    a = _baum(tmp_path / "a", dateien=[STAMM, alt] + INFRA)
    k = _baum(tmp_path / "k", aus=["%s | rot seit heute | wieder rein, wenn gruen" % neu],
              dateien=[STAMM, neu] + INFRA)
    erg = _delta(a, k, [("R", alt, neu)])
    assert ("b2", neu) in _arten(erg), erg["befunde"]
    text = [b["text"] for b in erg["befunde"] if b["art"] == "b2"][0]
    assert "Regel R-Datei" in text, text

    # Gegenprobe: alt stand schon in A in der Ausnahme-Liste (nicht im Tor) -> kein b2
    a2 = _baum(tmp_path / "a2", aus=["%s | rot seit gestern | wieder rein, wenn gruen" % alt],
               dateien=[STAMM, alt] + INFRA)
    k2 = _baum(tmp_path / "k2", aus=["%s | rot seit gestern | wieder rein, wenn gruen" % neu],
               dateien=[STAMM, neu] + INFRA)
    erg2 = _delta(a2, k2, [("R", alt, neu)])
    assert not [b for b in erg2["befunde"] if b["art"] == "b2"], erg2["befunde"]


# --------------------------------------------------------------------------- #
# Beispiel 6 — Test-Zeile ohne Zustaendigen/Datum: Befund, Lauf rot
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("zeile,fehlt", [
    ("tests/test_im_tor.py::test_a | wackelt | gruen |  | bis %s" % _datum(7), "zustaendig"),
    ("tests/test_im_tor.py::test_a | wackelt | gruen | ticket-9001 | ", "bis"),
    ("tests/test_im_tor.py::test_a |  | gruen | ticket-9001 | bis %s" % _datum(7), "Grund"),
    ("tests/test_im_tor.py::test_a | wackelt |  | ticket-9001 | bis %s" % _datum(7),
     "wieder rein, wenn"),
])
def test_beispiel_6_testzeile_ohne_pflichtspalte_ist_befund(zeile, fehlt, tmp_path):
    """Beispiel 6: eine Test-Zeile ohne Zustaendigen, ohne Datum oder ohne Grund/
    Wiedereinstieg ist ein Befund — und eine Datei-Zeile braucht weiter nur Grund
    und Wiedereinstieg."""
    aus = tk._parse_ausnahmen(zeile + "\n")
    assert not aus.tests, "ungueltige Zeile wurde als gueltig gelesen: %r" % zeile
    assert aus.defekt and fehlt in aus.defekt[0][1], (fehlt, aus.defekt)

    datei = "tests/test_im_tor.py"
    a = _baum(tmp_path / "a", dateien=[STAMM, datei] + INFRA)
    k = _baum(tmp_path / "k", aus=[zeile],
              dateien=[STAMM, datei] + INFRA)
    erg = _delta(a, k, [("M", tk.AUSNAHMEN_REL, None)])
    assert ("d", datei + "::test_a") in _arten(erg), erg["befunde"]
    # Datei-Zeile: Grund + Wiedereinstieg genuegen (wie heute)
    k2 = _baum(tmp_path / "k2", aus=["%s | rot | gruen" % datei],
               dateien=[STAMM, datei] + INFRA)
    assert ("d", datei) not in _arten(_delta(a, k2))


def test_beispiel_6_unlesbare_datumszelle_ist_befund_kein_absturz(tmp_path):
    """Beispiel 6 (Probelauf-Pflicht i): eine nicht lesbare Datumszelle meldet der
    Waechter als Befund — sie ist kein INTERNALERROR (Prototyp E3b.5b-0)."""
    datei = "tests/test_im_tor.py"
    a = _baum(tmp_path / "a", dateien=[STAMM, datei] + INFRA)
    k = _baum(tmp_path / "k", aus=["%s::test_a | wackelt | gruen | ticket-9001 | bis 2026-13-99" % datei],
              dateien=[STAMM, datei] + INFRA)
    erg = _delta(a, k, [("M", tk.AUSNAHMEN_REL, None)])
    assert ("d", datei + "::test_a") in _arten(erg), erg["befunde"]
    assert "Datumszelle nicht lesbar" in erg["befunde"][0]["text"]


def test_beispiel_6_testzeile_ausser_tor_ist_befund(tmp_path):
    """Beispiel 6 (Nachtrag des Baus): eine Test-Zeile gilt nur fuer Tests, die
    laufen — laeuft ihre Datei nicht (hier: Infra, also nicht in
    `bau_auswahl`), ist das Befund e."""
    datei = INFRA[0]
    a = _baum(tmp_path / "a", aus=[], dateien=[STAMM, datei] + INFRA)
    k = _baum(tmp_path / "k", aus=[_testzeile("%s::test_a" % datei, bis=_datum(7))],
              dateien=[STAMM, datei] + INFRA)
    erg = _delta(a, k, [("M", tk.AUSNAHMEN_REL, None)])
    assert ("e", datei + "::test_a") in _arten(erg), erg["befunde"]


def test_beispiel_6_gueltige_testzeile_gehoert_nicht_zur_partition(tmp_path):
    """Eine gueltige Test-Zeile ist KEINE zweite Kategorie: die Partition bleibt
    sauber (kein doppelt, kein verwaist) und die Datei laeuft."""
    datei = "tests/test_im_tor.py"
    k = _baum(tmp_path / "k", aus=[_testzeile("%s::test_a" % datei, bis=_datum(7))],
              dateien=[STAMM, datei] + INFRA)
    b = tk.bestand_befunde(k, tk.lies_listen(k))
    assert datei in b["laufen"] and b["doppelt"] == []
    assert b["verwaist"] == [] and b["ausnahme_defekt"] == []
    assert b["testzeilen"] == []


# --------------------------------------------------------------------------- #
# Beispiel 7 — Frist: Randtag zaehlt, danach zaehlt der Test wieder voll
# --------------------------------------------------------------------------- #

def test_beispiel_7_randtag_ist_noch_quarantaene(tmp_path):
    """Randtag-Regel: am Datum selbst (heute == bis) laeuft die Quarantaene noch;
    einen Tag spaeter ist sie abgelaufen (C2)."""
    datei = "tests/test_im_tor.py"
    pfad = tmp_path / "liste.txt"
    kennung = "%s::test_a" % datei
    pfad.write_text(_testzeile(kennung, bis=_datum(0)) + "\n", encoding="utf-8")

    aktiv, abgelaufen, defekt = tk.lies_quarantaene(pfad, date.today())
    assert set(aktiv) == {kennung} and not abgelaufen and not defekt

    morgen = date.today() + timedelta(days=1)
    aktiv, abgelaufen, defekt = tk.lies_quarantaene(pfad, morgen)
    assert not aktiv and [z.kennung for z in abgelaufen] == [kennung]


def test_beispiel_7_nach_frist_zaehlt_der_test_wieder_voll(tmp_path):
    """Beispiel 7: ist das Datum ueberschritten, zaehlt der Test wieder voll — rot
    macht den Lauf rot, und die Zusammenfassung nennt Test, Zustaendigen, Datum."""
    gestern = _datum(-1)
    rc, text = _kind_pytest(
        tmp_path,
        liste=[_testzeile("test_q_rot.py::test_rot", bis=gestern),
               _testzeile("test_q_gruen.py::test_gruen", bis=gestern)],
        argumente=["test_q_rot.py", "test_q_gruen.py"])
    print(text[-2500:])
    assert rc == 1, "Lauf haette rot sein muessen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "FAILED test_q_rot.py::test_rot" in text, text[-2500:]
    assert "XFAIL" not in text and "XPASS" not in text, text[-2500:]
    assert "Quarantaene abgelaufen: test_q_rot.py::test_rot" in text, text[-2500:]
    assert "ticket-9001" in text and gestern in text, text[-2500:]


# --------------------------------------------------------------------------- #
# Beispiel 8 — Zeile im selben Pull-Request geloescht: wieder blockierend
# --------------------------------------------------------------------------- #

def test_beispiel_8_zeile_geloescht_test_blockiert_wieder(tmp_path):
    """Beispiel 8 (ohne PR-Automatik): nach dem Loeschen der Zeile macht derselbe
    rote Test den Lauf wieder rot — der PR kann nur gruen landen, wenn der Test
    gruen ist."""
    rc, text = _kind_pytest(tmp_path, liste=["# keine Quarantaene"],
                            argumente=["test_q_rot.py::test_rot"])
    print(text[-1500:])
    assert rc == 1, "Lauf haette rot sein muessen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "FAILED test_q_rot.py::test_rot" in text, text[-2500:]


# --------------------------------------------------------------------------- #
# Beispiel 9 — eine Liste fuer alle Orte + Zusammenspiel mit den Job-Optionen
# --------------------------------------------------------------------------- #

def test_beispiel_9_eine_liste_fuer_alle_orte():
    """Beispiel 9: der Hook in `tests/conftest.py` liest die eine Liste und wirkt in
    jedem Lauf; es gibt keinen zweiten Eintrag in `LEICHT_AUSSCHLUSS`."""
    quelle = (TESTS / "conftest.py").read_text(encoding="utf-8")
    assert "def pytest_collection_modifyitems" in quelle, "Hook fehlt in tests/conftest.py"
    assert '"scripts" / "testgate_ausnahmen.txt"' in quelle, (
        "der Hook liest nicht scripts/testgate_ausnahmen.txt")
    import testgate
    assert not [p for p in testgate.LEICHT_AUSSCHLUSS if "::" in p], (
        "LEICHT_AUSSCHLUSS fuehrt eine Test-Kennung — Quarantaene dort ist ein zweiter Ort")


def test_beispiel_9_quarantaene_wirkt_mit_den_job_optionen(tmp_path):
    """Beispiel 9 (Betriebsform): derselbe Lauf wie im Job — `@argfile`, `-n 5`,
    `--timeout`, `--junitxml`, `--basetemp` — traegt die Quarantaene (XFAIL) und
    bleibt gruen; das JUnit-XML kennt den Test als uebersprungen/xfail."""
    argfile = tmp_path / "args.txt"
    argfile.write_text("test_q_rot.py::test_rot\n", encoding="utf-8")
    junit = tmp_path / "junit.xml"
    rc, text = _kind_pytest(
        tmp_path,
        liste=[_testzeile("test_q_rot.py::test_rot", bis=_datum(7))],
        argumente=["@%s" % argfile],
        optionen=["-n", "5", "--dist=load", "--timeout=900", "--timeout-method=thread",
                  "--basetemp=%s" % (tmp_path / "bt"), "--junitxml=%s" % junit])
    print(text[-2000:])
    assert rc == 0, "Lauf nicht gruen (rc=%s):\n%s" % (rc, text[-2500:])
    assert "XFAIL" in text and "test_rot" in text, text[-2500:]
    assert junit.is_file(), "kein junit.xml geschrieben"
    xml = junit.read_text(encoding="utf-8", errors="replace")
    assert "test_rot" in xml and 'type="pytest.xfail"' in xml, xml[:2000]
