"""GL-12 (#2986) - abgenommene Beispiele B1 bis B6 als Tests, vor dem Bau geschrieben (test-first).

Plan: BAUPLAN_SYS-PCLAST-01_GL-12.md, Abschnitt
"Beispiele zur Abnahme". Einen Test je Beispiel; die Tests sind schreibgeschuetzt, der Bau macht sie
gruen, ohne sie zu aendern. Vor dem Bau duerfen sie rot sein (die Schnittstellen aus E1 bis E5 fehlen noch).

Zuordnung (Nummer im Plan, Kennung, Test):
  1  B1   test_b1_zweitquelle_greift_bei_luecke
  2  B2   test_b2_beide_quellen_gesund_der_hoehere_gilt
  3  B3   test_b3_beide_quellen_fehlen_e_c_gekippt
  4  B3b  test_b3b_burst_ohne_kette
  5  B3c  test_b3c_prometheus_niedrig_psutil_hoch
  6  B4   test_b4_tor_haelt_bei_volllast_trotz_prometheus_luecke
  7  B5   test_b5_doppel_ausfall_tor_wartet_und_meldet_laut
  8  B6   test_b6_regression_tor

Schnittstellen laut Plan (E1 bis E5): `lastsicht.host_cpu_lesen` (immer beide Quellen, der hoehere gilt),
`ci_testweg.last_lesen`/`waehle` (Entscheid bei Doppel-Ausfall), `startkoordination.messen` (setzt
`_LETZTE_MESSQUELLE`), `startkoordination.entscheiden`/`_zyklus`/`anfragen` (bei `messwert is None` Grund
`grenze`, Fehler-Art `messung` in `fehler.jsonl`).

Testbau-Regeln H1-H7 (regel_testbau_harte_regeln_h1_h7): kein echtes psutil-Messen, kein Netz, kein eigener Kindprozess (das Tor liest nur lesend die eigene
Elternkette, `sk._ident()`/`psutil.Process`), kein Schlafen (die Uhr des Tors ist eingespritzt, H2), Konstanten nur ueber monkeypatch (H4), Schreiben nur in
tmp_path ueber KS_START_DIR (H5), keine Asserts auf Zeitstempel oder Prozessnummern (H3).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testweg as ctw
import lastsicht

from scripts import startkoordination as sk


class Quellen:
    """Die beiden Lastquellen als Attrappen (kein Netz, kein echtes psutil).

    ``prom``: None = Antwort ohne Reihe host_cpu_prozent, "tot" = Prometheus unerreichbar, Zahl = Wert.
    ``psutil``: Zahl, eine Ausnahme oder eine Liste von beidem (je Aufruf der naechste, der letzte bleibt).
    """

    def __init__(self):
        self.prom = None
        self.psutil = None

    def ressourcen_lesen(self, **kwargs):
        if self.prom == "tot":
            return {"zustand": "unbekannt", "werte": {},
                    "grund": "URLError: Prometheus unerreichbar", "exporter_probe_alter_sekunden": None}
        werte = {} if self.prom is None else {"host_cpu_prozent": float(self.prom)}
        return {"zustand": "gelesen", "werte": werte, "exporter_probe_alter_sekunden": None}

    def cpu_percent(self, interval=None):
        wert = self.psutil
        if isinstance(wert, list):
            wert = wert.pop(0) if len(wert) > 1 else wert[0]
        if isinstance(wert, BaseException):
            raise wert
        return wert


@pytest.fixture
def quellen(monkeypatch):
    q = Quellen()
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", q.ressourcen_lesen)
    monkeypatch.setattr(psutil, "cpu_percent", q.cpu_percent)
    return q


@pytest.fixture
def ausgabe(tmp_path, monkeypatch):
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    monkeypatch.setenv("KS_HOSTED_SPERRE", "frei")
    return out


def _werte(pfad):
    return dict(z.split("=", 1) for z in Path(pfad).read_text(encoding="utf-8").splitlines() if "=" in z)


def _last_lesen_cli(ausgabe, capsys):
    assert ctw.main(["last-lesen", "--prometheus-url", "http://127.0.0.1:9", "--ausgabe", str(ausgabe)]) == 0
    return capsys.readouterr().out, _werte(ausgabe)


def _auto(werte, *, budget="", stand=None, sperre="frei", schalter="auto", **kwargs):
    return ctw.waehle(schalter, "", budget, None if stand is None else str(stand),
                      last_zustand=werte["last_zustand"], last_prozent=werte["last_prozent"],
                      last_grund=werte.get("last_grund"), sperre=sperre, **kwargs)


def _stand(pfad, inhalt):
    pfad.write_text(inhalt, encoding="utf-8")
    return pfad


# --------------------------------------------------------------------------- #
# Testweg (E1 bis E3)
# --------------------------------------------------------------------------- #

def test_b1_zweitquelle_greift_bei_luecke(quellen, ausgabe, capsys):
    quellen.prom = None
    quellen.psutil = 100.0
    text, werte = _last_lesen_cli(ausgabe, capsys)
    assert "Last: 100,0 % (gelesen, psutil; Prometheus: Wert fehlt (host_cpu_prozent))" in text
    assert werte["last_zustand"] == "gelesen" and float(werte["last_prozent"]) == 100.0
    wahl = _auto(werte)
    assert wahl["weg"] == "github" and wahl["teile"] == 5


def test_b2_beide_quellen_gesund_der_hoehere_gilt(quellen, ausgabe, capsys):
    quellen.prom, quellen.psutil = 30.0, 35.0
    text, werte = _last_lesen_cli(ausgabe, capsys)
    assert "Last: 35,0 % (gelesen, psutil)" in text
    wahl = _auto(werte)
    assert wahl["weg"] == "lokal" and wahl["teile"] == 2

    ausgabe.write_text("", encoding="utf-8")
    quellen.prom, quellen.psutil = 50.0, 35.0
    text, werte = _last_lesen_cli(ausgabe, capsys)
    assert "Last: 50,0 % (gelesen)" in text and "psutil;" not in text
    wahl = _auto(werte)
    assert wahl["weg"] == "github" and wahl["teile"] == 5


@pytest.mark.parametrize("budget,stand,sperre,weg,warnt", [
    ("", None, "frei", "github", False),                  # kein Budget, Sperre frei
    ("10", "2.00\n", "frei", "github", False),            # Budget frei
    ("10", "9.50\n", "frei", "lokal", True),              # Stand ab 90 % des Budgets
    ("", None, "gesperrt: abgelehnt", "lokal", True),     # Sperre gesetzt
    ("", None, "unbekannt", "lokal", True),               # Sperrstand unbekannt
])
def test_b3_beide_quellen_fehlen_e_c_gekippt(quellen, ausgabe, capsys, tmp_path, budget, stand, sperre, weg, warnt):
    quellen.prom = "tot"
    quellen.psutil = psutil.AccessDenied(msg="psutil kaputt")
    text, werte = _last_lesen_cli(ausgabe, capsys)
    assert text.startswith("Last: unbekannt (") and werte["last_zustand"] == "unbekannt"
    stand_pfad = None if stand is None else _stand(tmp_path / "stand.txt", stand)
    wahl = _auto(werte, budget=budget, stand=stand_pfad, sperre=sperre)
    assert wahl["weg"] == weg and wahl["teile"] == (5 if weg == "github" else 2)
    assert bool(wahl["warnung"]) == warnt
    if weg == "github":
        assert "Last unbekannt, als hohe Last behandelt" in wahl["grund"]


@pytest.mark.parametrize("anzahl,budget,stand,sperre,weg,warnt", [
    (0, "", None, "frei", "github", True),                # Zaehlwert 0 warnt immer (ci_testweg.py:294)
    (1, "", None, "frei", "github", False),
    (1, "10", "9.50\n", "frei", "lokal", True),
    (1, "", None, "unbekannt", "lokal", True),
    (0, "", None, "unbekannt", "lokal", True),
    (2, "", None, "frei", "github", False),               # Kette ab 2: github, unabhaengig von der Last
])
def test_b3b_burst_ohne_kette(quellen, ausgabe, capsys, tmp_path, anzahl, budget, stand, sperre, weg, warnt):
    quellen.prom = "tot"
    quellen.psutil = psutil.AccessDenied(msg="psutil kaputt")
    _, werte = _last_lesen_cli(ausgabe, capsys)

    def git(args, **kwargs):
        text = "a" * 40 if args[1] == "merge-base" else "\n".join(f"Merge of #{n + 1}" for n in range(anzahl))
        return SimpleNamespace(returncode=0, stdout=text, stderr="")

    stand_pfad = None if stand is None else _stand(tmp_path / "stand.txt", stand)
    wahl = _auto(werte, budget=budget, stand=stand_pfad, sperre=sperre, schalter="burst",
                 zweig="mergify/merge-queue/abc", git=git)
    assert wahl["weg"] == weg and wahl["teile"] == (5 if weg == "github" else 2)
    if anzahl < 2:      # Zaehlwert 0 warnt immer; ab 2 (Kette) gilt die Warnung des Falls nicht
        assert bool(wahl["warnung"]) == warnt


# --------------------------------------------------------------------------- #
# Tor (E4, E5)
# --------------------------------------------------------------------------- #

@pytest.fixture
def welt(tmp_path, monkeypatch, quellen):
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR", raising=False)
    monkeypatch.delenv("RUNNER_NAME", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    zeit = [1000.0]

    def schlafen(sekunden):
        zeit[0] += sekunden

    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: zeit[0], sleep=schlafen))
    return tmp_path


def _wartender(verz, nr, stelle):
    eigen = {"nr": nr, "stelle": stelle, "set": f"b-{nr}", "zustand": "wartet",
             "eintritt": sk.time.time(), **sk._ident(), "rang": sk._rang(stelle),
             "vorgriff": sk._vorgriff(stelle), "vorrang": ""}
    sk._atomar(sk._nr_pfad(verz, nr), json.dumps(eigen))
    return eigen


def _zeilen(pfad):
    if not pfad.exists():
        return []
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def _zyklus(verz, eigen, messer=None):
    return sk._zyklus(verz, eigen["nr"], eigen, 80.0, 75.0, sk.messen if messer is None else messer, {})


def test_b3c_prometheus_niedrig_psutil_hoch(welt, quellen, ausgabe, capsys):
    quellen.prom, quellen.psutil = 58.9, 100.0
    eigen = _wartender(welt, 1, "gegencheck")                      # Rang 4
    assert _zyklus(welt, eigen) == (1, "grenze", 100.0)
    assert sk._LETZTE_MESSQUELLE == "psutil"
    assert not [z for z in _zeilen(welt / "ereignisse.jsonl") if z.get("ereignis", "einlass") == "einlass"]
    # derselbe Fall im Testweg: Prometheus 30 %, psutil 100 % -> github
    quellen.prom = 30.0
    _, werte = _last_lesen_cli(ausgabe, capsys)
    wahl = _auto(werte)
    assert wahl["weg"] == "github" and wahl["teile"] == 5


def test_b4_tor_haelt_bei_volllast_trotz_prometheus_luecke(welt, quellen):
    quellen.prom, quellen.psutil = None, 100.0
    wartende = [_wartender(welt, n, "gegencheck") for n in range(1, 6)]
    assert _zyklus(welt, wartende[0]) == (1, "grenze", 100.0)
    for platz, eigen in enumerate(wartende[1:], start=2):
        def keine_messung():
            pytest.fail("nur der Vorderste misst")
        assert _zyklus(welt, eigen, keine_messung) == (platz, "nicht_vorne", None)
    assert not [z for z in _zeilen(welt / "ereignisse.jsonl") if z.get("grund") == "messung_unbekannt"]


def test_b5_doppel_ausfall_tor_wartet_und_meldet_laut(welt, quellen, monkeypatch):
    quellen.prom = None
    fehler_psutil = psutil.AccessDenied(msg="psutil kaputt")      # str(exc) traegt den Text (psutil.Error("..") nicht)
    quellen.psutil = [fehler_psutil, fehler_psutil, 50.0]          # Zyklus 1 und 2: Doppel-Ausfall, Zyklus 3: 50 %
    gegencheck = _wartender(welt, 1, "gegencheck")
    ci = _wartender(welt, 2, "ci")
    # Reihenfolge nach Rang: der Helfer (Rang 2) meldet sich als Dritter an und steht vorne.
    geprueft = []

    def nie():
        pytest.fail("nur der Vorderste misst")

    def messer():
        if not geprueft:                                            # waehrend die erste Messung laeuft
            assert _zyklus(welt, gegencheck, nie) == (2, "nicht_vorne", None)
            assert _zyklus(welt, ci, nie) == (3, "nicht_vorne", None)
            geprueft.append(True)
        return sk.messen()

    ticket = sk.anfragen("helfer", "b5", messer=messer, zyklus=0.1)
    assert geprueft and ticket.grund == "frei"                     # Zyklus 3: eine Quelle liefert 50 %
    fehler = [z for z in _zeilen(welt / "fehler.jsonl") if z.get("art") == "messung"]
    assert len(fehler) == 1                                         # eine Zeile je anfragen-Aufruf, nicht je Zyklus
    # beide Gruende im Format von E2/E5: "Prometheus: <Grund>; psutil: <Grund>"
    assert "Prometheus: Wert fehlt (host_cpu_prozent)" in fehler[0]["text"]   # Ausfallgrund der Prometheus-Stufe
    assert "psutil" in fehler[0]["text"] and "psutil kaputt" in fehler[0]["text"]  # eingespritzter psutil-Fehlertext
    einlass = [z for z in _zeilen(welt / "ereignisse.jsonl") if z.get("ereignis", "einlass") == "einlass"]
    assert einlass[-1]["warte_gruende"] == {"grenze": 2}   # zwei Ausfall-Zyklen
    assert einlass[-1]["messquelle"] == "psutil"
    sk.freigeben(ticket)
    # Vorrang und Beobachtungsmodus laufen auch bei Doppel-Ausfall weiter (unveraendert)
    quellen.psutil = psutil.AccessDenied(msg="psutil kaputt")
    monkeypatch.setenv("KS_START_VORRANG", "Test")
    assert sk.anfragen("build", "vorrang", messer=sk.messen).grund == "vorrang"
    monkeypatch.delenv("KS_START_VORRANG")
    beobachtet = sk.anfragen("build", "beobachtung", schwelle=None, messer=sk.messen)
    assert beobachtet.grund == "messung_unbekannt"                  # Bestand startkoordination.py:783-784: schwelle=None, Wert None


@pytest.mark.parametrize("prom,erwartet", [(50.0, "frei"), (85.0, "grenze")])
def test_b6_regression_tor(welt, quellen, prom, erwartet):
    quellen.prom, quellen.psutil = prom, 40.0                      # Prometheus ist der hoehere Wert
    eigen = _wartender(welt, 1, "build")
    ergebnis = _zyklus(welt, eigen)
    if erwartet == "frei":
        assert ergebnis.grund == "frei"
    else:
        assert ergebnis == (1, "grenze", 85.0)
    assert sk.GRUENDE_EINLASS == ("beobachtung", "frei", "messung_unbekannt", "aus", "fehler")
    assert sk.GRUENDE_WARTEN == ("nicht_vorne", "grenze", "einschwingen")
