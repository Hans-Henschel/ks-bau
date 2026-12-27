"""GL-47 (#5211) N4: Startbremse: belegte Sperre heisst warten; neue Startart sperrt Leser ab GL-47 nicht aus.

Geschrieben VOR dem Bau (rot zuerst). Plan: docs/vorhaben/bau-system/1321-sys-pclast-01/
BAUPLAN_SYS-PCLAST-01_GL-47.md, Tabelle N4. Symbole, die es erst nach dem Bau gibt
(``_SperreBelegt``, ``ALT_MASKE``, ``OHNE_MASKE``, ``CODE_STAND`` ...), werden erst im Test geholt,
damit die Datei auf dem heutigen Code sammelbar bleibt.

Rueckverfolgung (Test-ID | Plan | Satz woertlich):
- test_t01_belegt_anmeldung_wartet | N4 T1 | "Sperre zweimal `BELEGT`, dann erhalten; `anfragen("build", schwelle=80)`, Uhr gefälscht"
- test_t02_gestoert_startet_sofort | N4 T2 | "Sperre `GESTOERT`"
- test_t03_belegt_im_zyklus_behaelt_platz | N4 T3 | "Wartender mit Nummer; im Zyklus Sperre `BELEGT` ×2"
- test_t04_sofortstarts_warten_nicht | N4 T4 | "Belegt + `KS_START_KOORDINATION=aus` / `KS_START_VORRANG` / `schwelle=None`"
- test_t05_lebenszeichen | N4 T5 | "Lebenszeichen: gefälschte Uhr, Sperre belegt über 700 s (Anmeldung und Zyklus je ein Lauf)"
- (Werkstatt-Datei) test_t06_altcode_liest_maske_und_zaehler | N4 T6 | "Alt-Code `9470997073`, `cd466a9ff2`, `945e84479c`, `37d3dd1fdd`, `55fbb9544c` als Kindprozess"
- test_t07_altlast_umgebucht | N4 T7 | "`zaehler.json` mit `engine: {frei: 3}` und `wecker: {frei: 1190, fehler: 4}` (Altlast)"
- test_t08_maske_schreiben_lesen | N4 T8 | "Maske lesen/schreiben"
- test_t09_tabellen_konsistent | N4 T9 | "Tabellen-Konsistenz"
- test_t10_unbekannte_stelle_geduldet | N4 T10 | "Unbekannte Stelle `zukunft` in Nummern-Datei (mit `rang`, `vorgriff`), `zaehler.json`, `zaehler_rang.json`"
- test_t11_formfehler_bleiben_fehler | N4 T11 | "Formfehler bleiben Fehler"
- (Werkstatt-Datei) test_t12_altschreiber_zaehler_addieren | N4 T12 | "Alt-Schreiber `b861fd039b` ... nach der Umbuchung; danach neuer Code"
- test_t14_veraltete_messung_kein_einlass | N4 T14 | "**Veraltete Messung:** `_zyklus()` ..."
- test_t15_kein_falscher_neuversuch | N4 T15 | "Kein falscher Neuversuch"
- test_t16_herkunftsmarke_und_a7_filter | N4 T16 | "Herkunftsmarke und A7-Filter"
(T13 steht in tests/test_startkoordination.py: nur die Zeilen um :229, :602 und :781.)
T6 und T12 (Altcode als Kindprozess, brauchen `git show` und damit die Git-Historie) stehen in
tests/test_startkoordination_gl47_werkstatt.py, Werkstatt-Seite in config/ks_bau_sortierung.json;
die exportierte Produkt-Fassung hat keine Historie. T16 (Doku 11p) und T19 (Dashboard) lesen Dateien,
die die Sortierung mit exportiert (docs/tech/**, tools/monitoring/grafana/dashboards).

Testgrenzen: Gefaelschte Sperr-Rueckgaben fangen Warten, Platz und Neumessung, nicht das echte Verhalten
der Windows-Sperre unter Volllast. Die Altcode-Faelle (sechs Staende) stehen in der Werkstatt-Datei.

Rechnerlast/Zeit: Uhr und Schlaf gefaelscht, Zustand in Wegwerf-Ordnern; die Zeitgrenze
``TEST_SCHUTZ_SEKUNDEN`` (auch von der Werkstatt-Datei benutzt) ist nur Schutz gegen haengende Tests,
kein Produktwert.
Alle Laeufe: KS_START_DIR und KS_TOR_TEXTFILE_DIR zeigen auf tmp_path, nie auf %ProgramData%.
"""
import ast
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft den echten Startbremse-Code gegen echte Zaehler-, Sperr- und Ereignis-Dateien "
                         "in Wegwerf-Ordnern (Sperre und Uhr gefaelscht); ein Mock des Dateizustands "
                         "ersetzte genau die geprueften Eigenschaften",
    zustaendig="SYS-PCLAST-01 GL-47 #5211",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import startkoordination as sk  # noqa: E402

TEST_SCHUTZ_SEKUNDEN = 120  # Test-Schutz gegen haengende Kindprozesse, kein Produktwert
DOKU_11P = ROOT / "docs" / "tech" / "scripts" / "11p_startkoordination.md"

# A7-Filter, wortgleich zur Abnahme-Zeile GL47-A7 im Plan (Python-Code des `python -c`-Aufrufs).
A7_CODE = (
    "import json,sys;L=lambda p:[json.loads(l) for l in open(p,errors='replace') if l.startswith('{') "
    "and '\"gl47\"' in l];s=sys.argv[3];z=[x for x in L(sys.argv[1]) if x.get('zeit','')>=s];"
    "e=[x for x in L(sys.argv[2]) if x.get('zeit','')>=s and x.get('ereignis','einlass')=='einlass'];"
    "a=[x for x in z if x.get('stand')=='gl47' and 'Sperre nicht erhaeltlich' in x['text'] and "
    "(x.get('sperrgrund') is None or (x['sperrgrund']=='belegt' and x.get('warten') is True))];"
    "b=[x for x in z if x.get('stand')=='gl47' and 'nicht aus der festen Menge' in x['text']];"
    "n=sum(1 for x in e if x.get('stand')=='gl47');print(len(a),len(b),n);"
    "sys.exit(1 if a or b else (0 if n else 2))"
)
# Dieselbe Zeile wie sie im Plan steht (Shell-Form mit \" im Code).
A7_CODE_SHELL = A7_CODE.replace('"', '\\"')


class _Abbruch(Exception):
    """Endlicher Abbruch eines Testlaufs ueber die gefaelschte Uhr (kein OSError!)."""


# --- Hilfen: Umgebung, Uhr, Sperr-Attrappe ------------------------------------------------------
@pytest.fixture
def umg(tmp_path, monkeypatch):
    zustand = tmp_path / "zustand"
    export = tmp_path / "export"
    export.mkdir()
    monkeypatch.setenv("KS_START_DIR", str(zustand))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    for name in ("KS_START_KOORDINATION", "KS_START_VORRANG", "RUNNER_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sk, "_export_aus_gemeldet", False)
    # Das Produkt meldet eine unbekannte Startart je Prozess nur einmal (gewollt). Ohne frisches Gedaechtnis
    # haengt die erwartete Meldung davon ab, welche Tests vorher im selben Prozess liefen.
    monkeypatch.setattr(sk, "_UNBEKANNT_GEMELDET", set())
    return SimpleNamespace(zustand=zustand, export=export, tmp=tmp_path)


def _messer(wert=10.0):
    return lambda: wert


class _Uhr:
    """Gefaelschte Modul-Uhr ``sk.time``: laeuft nur durch Schlaf und Sperr-Attrappe weiter."""

    def __init__(self, monkeypatch, max_schlaf=2000):
        self.t = time.time()
        self.start = self.t
        self.schlaf = []
        self.max_schlaf = max_schlaf
        monkeypatch.setattr(sk, "time", SimpleNamespace(
            time=lambda: self.t, sleep=self._schlafen,
            monotonic=lambda: self.t, perf_counter=lambda: self.t))

    def _schlafen(self, sekunden):
        self.schlaf.append(sekunden)
        self.t += sekunden
        if len(self.schlaf) > self.max_schlaf:
            raise _Abbruch("Testlauf beendet: zu viele Zyklen")


class _Sperre:
    """Attrappe fuer ``tor_metrik._sperre_erwerben_mit_grund``.

    ``regel(sperre, ordner)`` liefert ``None`` (echte Sperre), ``"belegt"`` oder ``"gestoert"``.
    Eine belegte Sperre kostet in der gefaelschten Uhr 2,0 s (Wert ``SPERRE_WARTE_SEKUNDEN``)."""

    def __init__(self, monkeypatch, regel, uhr=None):
        self.echt = sk.tor_metrik._sperre_erwerben_mit_grund
        self.regel = regel
        self.uhr = uhr
        self.aufrufe = 0
        self.belegt = 0
        self.gestoert = 0
        monkeypatch.setattr(sk.tor_metrik, "_sperre_erwerben_mit_grund", self)

    def __call__(self, ordner, set_id, praefix="ks_tor"):
        self.aufrufe += 1
        urteil = self.regel(self, ordner)
        if urteil is None:
            return self.echt(ordner, set_id, praefix)
        if urteil == "belegt":
            self.belegt += 1
            if self.uhr is not None:
                self.uhr.t += sk.tor_metrik.SPERRE_WARTE_SEKUNDEN
            return None, sk.tor_metrik.SPERRE_BELEGT
        self.gestoert += 1
        return None, sk.tor_metrik.SPERRE_GESTOERT


def _nr_dateien(ordner):
    return sorted(p.name for p in Path(ordner).glob("nr_*.json"))


def _jsonl(pfad):
    pfad = Path(pfad)
    if not pfad.exists():
        return []
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def _fehler(umg):
    return _jsonl(umg.zustand / "fehler.jsonl")


def _ereignisse(umg, ereignis="einlass"):
    return [z for z in _jsonl(umg.zustand / "ereignisse.jsonl") if z.get("ereignis", "einlass") == ereignis]


def _sperr_zeilen(umg):
    return [z for z in _fehler(umg) if "Sperre nicht erhaeltlich" in z["text"]]


def _json(pfad):
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def _zaehl_summe(zaehler, schluessel, stelle):
    """Zaehler einer Stelle aus Schluessel und Zusatzschluessel zusammen (Ort ist Sache des Baus)."""
    summe = {}
    for name in (schluessel, schluessel + "_zusatz"):
        for grund, n in (zaehler.get(name, {}).get(stelle, {})).items():
            summe[grund] = summe.get(grund, 0) + n
    return summe


# --- T1 ---------------------------------------------------------------------------------------
def test_t01_belegt_anmeldung_wartet(umg, monkeypatch):
    """Beispiel 1: belegte Sperre bei der Anmeldung -> warten, Nummer ziehen, einlassen, kein Fehlerweg."""
    uhr = _Uhr(monkeypatch)
    sperre = _Sperre(monkeypatch, lambda s, o: "belegt" if s.aufrufe <= 2 else None, uhr)
    t = sk.anfragen("build", "t1", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "frei" and t.nr is not None, (t.grund, t.nr)
    assert sperre.belegt == 2 and sperre.aufrufe >= 3
    assert _sperr_zeilen(umg) == [], "belegte Sperre darf keine Zeile 'Sperre nicht erhaeltlich' erzeugen"
    assert not any(z["art"] == "sperre_ordner" for z in _fehler(umg))
    gewartet = sperre.belegt * sk.tor_metrik.SPERRE_WARTE_SEKUNDEN
    ereignis = _ereignisse(umg)[0]
    # eintritt ist der Zeitpunkt der Anmeldung: das Warten auf die Sperre steht in der Wartezeit
    assert ereignis["wartezeit_sekunden"] >= gewartet - 1e-6, ereignis
    assert t.wartezeit >= gewartet - 1e-6


# --- T2 ---------------------------------------------------------------------------------------
def test_t02_gestoert_startet_sofort(umg, monkeypatch):
    """Beispiel 2: gestoerte Sperre = Fail-open (Hans, #1321): sofort, Grund fehler, ein Aufruf."""
    uhr = _Uhr(monkeypatch)
    sperre = _Sperre(monkeypatch, lambda s, o: "gestoert", uhr)
    t = sk.anfragen("build", "t2", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "fehler" and t.nr is None
    assert sperre.aufrufe == 1, sperre.aufrufe
    assert uhr.schlaf == [], "gestoerte Sperre darf nicht warten"
    assert sk._fehler_summen(umg.zustand)["sperre_ordner"] == 1


def test_t02_gestoert_im_zyklus_startet_sofort(umg, monkeypatch):
    uhr = _Uhr(monkeypatch)
    sperre = _Sperre(monkeypatch, lambda s, o: "gestoert" if _nr_dateien(o) else None, uhr)
    t = sk.anfragen("build", "t2z", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "fehler" and t.nr is None
    assert uhr.schlaf == [], "gestoerte Sperre im Zyklus darf nicht warten"
    assert sk._fehler_summen(umg.zustand)["sperre_ordner"] == 1
    assert sperre.gestoert >= 1


# --- T3 ---------------------------------------------------------------------------------------
def test_t03_belegt_im_zyklus_behaelt_platz(umg, monkeypatch):
    """Wartender mit Nummer: belegte Sperre im Zyklus kostet den Platz nicht."""
    uhr = _Uhr(monkeypatch)
    dateien_bei_belegt = []

    def regel(s, ordner):
        if _nr_dateien(ordner) and s.belegt < 2:
            dateien_bei_belegt.append(_nr_dateien(ordner))
            return "belegt"
        return None

    sperre = _Sperre(monkeypatch, regel, uhr)
    t = sk.anfragen("build", "t3", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "frei" and t.nr is not None, (t.grund, t.nr)
    assert sperre.belegt == 2
    assert dateien_bei_belegt == [[f"nr_{t.nr:06d}.json"]] * 2, dateien_bei_belegt
    assert len(uhr.schlaf) >= 2, "je belegtem Zyklus wartet die Schleife einen Zyklus"
    assert _sperr_zeilen(umg) == [] and not any(z["art"] == "sperre_ordner" for z in _fehler(umg))
    ereignis = _ereignisse(umg)[0]
    assert set(ereignis["warte_gruende"]) <= set(sk.GRUENDE_WARTEN), ereignis["warte_gruende"]


# --- T4 ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("weg", ["aus", "vorrang", "beobachtung"])
def test_t04_sofortstarts_warten_nicht(umg, monkeypatch, capsys, weg):
    """Beispiel 3: Ausschalter, Vorrang, Beobachtung warten nicht auf eine belegte Sperre."""
    uhr = _Uhr(monkeypatch)
    sperre = _Sperre(monkeypatch, lambda s, o: "belegt", uhr)
    schwelle = 80.0
    if weg == "aus":
        monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    elif weg == "vorrang":
        monkeypatch.setenv("KS_START_VORRANG", "t4 Test")
    else:
        schwelle = None
    t = sk.anfragen("build", "t4", schwelle=schwelle, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == ("aus" if weg == "aus" else "fehler"), t.grund
    assert sperre.aufrufe == 1, f"genau ein Sperr-Aufruf, war {sperre.aufrufe}"
    assert uhr.schlaf == []
    assert "Sperre belegt" not in capsys.readouterr().err, "kein Lebenszeichen: es wird nicht gewartet"


# --- T5 ---------------------------------------------------------------------------------------
def _lebenszeichen_zeilen(err):
    return [z for z in err.splitlines() if "Sperre belegt" in z]


@pytest.mark.parametrize("ort", ["anmeldung", "zyklus"])
def test_t05_lebenszeichen(umg, monkeypatch, capsys, ort):
    """Sperre ueber 700 s belegt: je LEBENSZEICHEN_S eine Zeile aus anfragen(), nicht je Versuch."""
    assert sk.LEBENSZEICHEN_S == 300.0
    uhr = _Uhr(monkeypatch)
    ende = uhr.start + 700.0

    def regel(s, ordner):
        if ort == "zyklus" and not _nr_dateien(ordner):
            return None
        if uhr.t >= ende:
            raise _Abbruch("700 s erreicht")
        return "belegt"

    sperre = _Sperre(monkeypatch, regel, uhr)
    try:
        sk.anfragen("build", f"t5-{ort}", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    except _Abbruch:
        pass
    zeilen = _lebenszeichen_zeilen(capsys.readouterr().err)
    assert 2 <= len(zeilen) <= 3, (ort, len(zeilen), zeilen)
    assert all("seit" in z for z in zeilen), zeilen
    assert sperre.belegt >= 30, f"{ort}: viele Versuche, aber nicht eine Zeile je Versuch"
    assert _sperr_zeilen(umg) == []


def _fehlertexte(pfad):
    return " | ".join(z["text"] for z in _jsonl(Path(pfad) / "fehler.jsonl"))


# --- T7 ---------------------------------------------------------------------------------------
def test_t07_altlast_umgebucht(umg):
    umg.zustand.mkdir()
    (umg.zustand / "zaehler.json").write_text(json.dumps(
        {"naechste_nr": 5, "letzter_einlass": None,
         "einlass_total": {"engine": {"frei": 3}, "wecker": {"frei": 1190, "fehler": 4}}}), encoding="utf-8")
    for _ in range(2):  # zweiter Lauf: Umbuchung ist idempotent, nichts doppelt
        t = sk.anfragen("build", "t7", schwelle=None, messer=_messer(5.0))
        assert t.grund == "beobachtung", t.grund
        sk.freigeben(t, umg.zustand)
    zaehler = _json(umg.zustand / "zaehler.json")
    assert "engine" not in zaehler["einlass_total"] and "wecker" not in zaehler["einlass_total"], zaehler
    assert zaehler["einlass_total_zusatz"] == {"engine": {"frei": 3}, "wecker": {"frei": 1190, "fehler": 4}}
    assert zaehler["einlass_total"]["build"]["beobachtung"] == 2
    prom = (umg.export / sk.PROM_DATEI).read_text(encoding="ascii")
    zeilen = prom.splitlines()  # ganze Zeilen, sonst traefe "} 3" auch 30 oder 3000
    assert 'ks_start_einlass_total{stelle="engine",grund="frei"} 3' in zeilen
    assert 'ks_start_einlass_total{stelle="wecker",grund="frei"} 1190' in zeilen
    assert 'ks_start_einlass_total{stelle="wecker",grund="fehler"} 4' in zeilen
    assert not _fehler(umg)


# --- T8 ---------------------------------------------------------------------------------------
def test_t08_maske_schreiben_lesen(umg, monkeypatch):
    # (a) Vorrang-Weg: Nummern-Datei wird exklusiv angelegt und eingelassen
    monkeypatch.setenv("KS_START_VORRANG", "t8 Test")
    t_vorrang = sk.anfragen("engine", "t8", schwelle=80.0, messer=_messer(10.0))
    monkeypatch.delenv("KS_START_VORRANG")
    assert t_vorrang.grund == "vorrang" and t_vorrang.stelle == "engine"
    datei = _json(umg.zustand / f"nr_{t_vorrang.nr:06d}.json")
    assert datei["stelle"] == "build" and datei["stelle_echt"] == "engine", datei
    assert datei["rang"] == 5 and datei["vorgriff"] == sk._vorgriff("engine")
    # (b) regulaerer Weg: Anmeldung wartend, Einlass ersetzt die Datei atomar
    t = sk.anfragen("engine", "t8", schwelle=80.0, messer=_messer(10.0))
    assert t.grund == "frei" and t.stelle == "engine"
    datei = _json(umg.zustand / f"nr_{t.nr:06d}.json")
    assert datei["zustand"] == "eingelassen"
    assert datei["stelle"] == "build" and datei["stelle_echt"] == "engine", datei
    # Ereignisse, Rang und Vorgriff bleiben echt
    assert {z["stelle"] for z in _ereignisse(umg)} == {"engine"}
    # neuer Leser meldet beide Halter als engine
    assert sk.vorfahr_halter_stellen() == ("engine", "engine")
    # Vorrang-Zaehler von engine im Zusatzschluessel von zaehler_rang.json
    rang = _json(umg.zustand / "zaehler_rang.json")
    assert rang["einlass_rang_total_zusatz"] == {"engine": {"vorrang": 1}}, rang
    assert "engine" not in rang["einlass_rang_total"], rang
    zaehler = _json(umg.zustand / "zaehler.json")
    assert zaehler["einlass_total_zusatz"] == {"engine": {"frei": 1}}, zaehler
    assert "engine" not in zaehler["einlass_total"]
    sk.freigeben(t, umg.zustand)
    sk.freigeben(t_vorrang, umg.zustand)


# --- T9 ---------------------------------------------------------------------------------------
def test_t09_tabellen_konsistent():
    from startkoordination import (ALT_MASKE, KINDER_NICHT_BEFREIT, OHNE_MASKE, RANG_JE_STELLE,  # noqa: PLC0415
                                   STELLEN, STELLEN_BASIS, ZAEHLER_AUSGELAGERT)
    import lastwaechter  # noqa: PLC0415
    import pytest_lastriegel  # noqa: PLC0415
    assert STELLEN_BASIS == ("cli_adapter", "build", "gegencheck", "graph_pytest", "ci", "helfer", "landen")
    assert ZAEHLER_AUSGELAGERT == ("wecker", "engine")
    assert STELLEN == STELLEN_BASIS + ZAEHLER_AUSGELAGERT, "Reihenfolge wie heute"
    assert set(STELLEN) - set(STELLEN_BASIS) == set(ZAEHLER_AUSGELAGERT)
    assert set(ZAEHLER_AUSGELAGERT) == set(ALT_MASKE) | set(OHNE_MASKE)
    assert set(ALT_MASKE).isdisjoint(OHNE_MASKE), "eine Stelle steht in genau einer der zwei Mengen"
    assert ALT_MASKE.get("engine") == "build"
    assert "wecker" in OHNE_MASKE and "wecker" not in ALT_MASKE
    for stelle, grund in OHNE_MASKE.items():
        assert isinstance(grund, str) and grund.strip(), f"OHNE_MASKE[{stelle!r}] braucht einen Grund als Text"
    for maske, ziel in ALT_MASKE.items():
        assert ziel in STELLEN_BASIS, (maske, ziel)
        assert RANG_JE_STELLE[maske] == RANG_JE_STELLE[ziel], "gleicher Rang"
        for name, menge in (("KINDER_NICHT_BEFREIT", KINDER_NICHT_BEFREIT),
                            ("lastwaechter.KIND_KREIS", lastwaechter.KIND_KREIS),
                            ("pytest_lastriegel.KIND_VON", pytest_lastriegel.KIND_VON)):
            assert (maske in menge) == (ziel in menge), f"{maske} und {ziel} verhalten sich in {name} verschieden"


# --- T10 --------------------------------------------------------------------------------------
def test_t10_unbekannte_stelle_geduldet(umg, capsys):
    umg.zustand.mkdir()
    ich = sk._ident()
    (umg.zustand / "nr_000001.json").write_text(json.dumps(
        {"nr": 1, "pid": ich["pid"], "start": ich["start"], "zustand": "wartet", "stelle": "zukunft",
         "set": "s", "eintritt": time.time(), "rang": 3, "vorgriff": 10.0}), encoding="ascii")
    (umg.zustand / "zaehler.json").write_text(json.dumps(
        {"naechste_nr": 5, "letzter_einlass": None, "einlass_total": {"zukunft": {"frei": 7}}}), encoding="ascii")
    (umg.zustand / "zaehler_rang.json").write_text(json.dumps(
        {"einlass_rang_total": {"zukunft": {"vorrang": 2}}, "frische_einlaesse": [],
         "letzter_einlass_rang": {}}), encoding="ascii")
    # Reihe nach (rang, nr): die unbekannte Stelle mit Rang 3 steht vor build mit Rang 5 (I5)
    reihe = sk._reihe([{"nr": 1, "stelle": "build", "zustand": "wartet", "rang": 5},
                       {"nr": 2, "stelle": "zukunft", "zustand": "wartet", "rang": 3}])
    assert reihe == [2, 1]
    # Meldung genau einmal je Lesung desselben Ortes (drei Lesungen je Ort)
    capsys.readouterr()
    zeilen = {}
    for ort, lesen in (("nummern", lambda: sk._eintraege(umg.zustand)),
                       ("zaehler", lambda: sk._zaehler_lesen(umg.zustand)),
                       ("rang", lambda: sk._rang_lesen(umg.zustand))):
        for _ in range(3):
            lesen()
        zeilen[ort] = [z for z in capsys.readouterr().err.splitlines() if "zukunft" in z]
    assert len(zeilen["nummern"]) == 1, zeilen
    assert all(len(z) <= 1 for z in zeilen.values()), f"hoechstens eine Meldung je Ort: {zeilen}"
    assert sum(len(z) for z in zeilen.values()) >= 1
    # Anzeige und Einlass ohne Fehlerweg
    status = sk.status()
    assert "hinweis" not in status, status
    assert [w["stelle"] for w in status["wartend"]] == ["zukunft"]
    t = sk.anfragen("build", "t10", schwelle=None, messer=_messer(5.0))
    assert t.grund == "beobachtung", t.grund
    assert not _fehler(umg)
    assert (umg.zustand / "nr_000001.json").exists(), "unbekannter Platz bleibt erhalten"
    zaehler = _json(umg.zustand / "zaehler.json")
    assert _zaehl_summe(zaehler, "einlass_total", "zukunft") == {"frei": 7}, zaehler
    rang = _json(umg.zustand / "zaehler_rang.json")
    assert _zaehl_summe(rang, "einlass_rang_total", "zukunft") == {"vorrang": 2}, rang
    sk.freigeben(t, umg.zustand)


# --- T11 --------------------------------------------------------------------------------------
def _nr_form(**ueber):
    ich = sk._ident()
    return {"nr": 1, "pid": ich["pid"], "start": ich["start"], "zustand": "wartet", "stelle": "build",
            "set": "s", "eintritt": time.time(), **ueber}


NEUE_TEXTE = ("hat keine gueltige Form", "unbekannt und ohne rang/vorgriff")
FORMFEHLER = [
    ("nr_unbekannt_ohne_rang", "nr", {"stelle": "zukunft"}),
    ("nr_unbekannt_rang_1", "nr", {"stelle": "zukunft", "rang": 1, "vorgriff": 1.0}),  # Rang 1 = Hans, fragt nie an (erlaubt 2 bis 6)
    ("nr_stelle_muster", "nr", {"stelle": "Zukunft!", "rang": 5, "vorgriff": 1.0}),
    ("echt_kein_text", "nr", {"stelle_echt": 5}),
    ("echt_liste", "nr", {"stelle_echt": ["engine"]}),
    ("echt_muster", "nr", {"stelle_echt": "Engine-X"}),
    ("echt_zu_lang", "nr", {"stelle_echt": "a" * 25}),
    ("zaehler_muster", "zaehler", {"Zukunft!": {"frei": 1}}),
]


@pytest.mark.parametrize("name,ort,inhalt", FORMFEHLER, ids=[f[0] for f in FORMFEHLER])
def test_t11_formfehler_bleiben_fehler(umg, name, ort, inhalt):
    umg.zustand.mkdir()
    if ort == "nr":
        (umg.zustand / "nr_000001.json").write_text(json.dumps(_nr_form(**inhalt)), encoding="ascii")
    else:
        (umg.zustand / "zaehler.json").write_text(json.dumps(
            {"naechste_nr": 1, "letzter_einlass": None, "einlass_total": inhalt}), encoding="ascii")
    t = sk.anfragen("build", "t11", schwelle=None, messer=_messer(5.0))
    assert t.grund == "fehler" and t.nr is None, "Formfehler bleiben Fehler (Fail-open, Start laeuft)"
    summen = sk._fehler_summen(umg.zustand)
    assert summen["nummer_unlesbar" if ort == "nr" else "sperre_ordner"] == 1, summen
    texte = _fehlertexte(umg.zustand)
    assert "nicht aus der festen Menge" not in texte, f"alter Text beim neuen Formfehler: {texte}"
    assert any(neu in texte for neu in NEUE_TEXTE), f"neuer Text fehlt: {texte}"


# --- T14 --------------------------------------------------------------------------------------
def test_t14_veraltete_messung_kein_einlass(umg, monkeypatch):
    """Beispiel 7: erste Messung 10 %, zweiter Sperr-Abschnitt belegt, danach frei; Neumessung liefert 95 %."""
    uhr = _Uhr(monkeypatch)
    werte = iter([10.0, 95.0, 20.0])
    messungen = []

    def messer():
        messungen.append(1)
        return next(werte)

    dateien_bei_belegt = []

    def regel(s, ordner):
        if messungen and s.belegt < 1:
            dateien_bei_belegt.append(_nr_dateien(ordner))
            return "belegt"
        return None

    sperre = _Sperre(monkeypatch, regel, uhr)
    t = sk.anfragen("build", "t14", schwelle=80.0, messer=messer, zyklus=15.0)
    assert t.grund == "frei" and t.nr is not None, (t.grund, "Einlass auf die veraltete Messung oder Fehlerweg")
    assert t.cpu == 20.0, f"Einlass nur auf eine frische Messung, nicht auf 10 %: {t.cpu}"
    assert len(messungen) == 3, messungen
    assert sperre.belegt == 1 and len(dateien_bei_belegt[0]) == 1, "Nummern-Datei bleibt"
    assert len(uhr.schlaf) >= 2, "ein Zyklus Warten nach der belegten Sperre, einer nach 95 %"
    ereignis = _ereignisse(umg)[0]
    assert ereignis["warte_gruende"] == {"grenze": 1}, ereignis["warte_gruende"]
    assert _sperr_zeilen(umg) == []


def test_t14_zyklus_wirft_sperre_belegt(umg, monkeypatch):
    """``_zyklus()`` verwirft die Messung und wirft ``_SperreBelegt``; es laesst nicht ein."""
    umg.zustand.mkdir()
    ich = sk._ident()
    eigen = {"nr": 1, "stelle": "build", "set": "s", "zustand": "wartet", "eintritt": time.time(), **ich,
             "rang": 5, "vorgriff": sk._vorgriff("build"), "vorrang": ""}
    (umg.zustand / "nr_000001.json").write_text(json.dumps(eigen), encoding="ascii")
    messungen = []
    _Sperre(monkeypatch, lambda s, o: "belegt" if messungen else None)

    def messer():
        messungen.append(1)
        return 10.0

    with pytest.raises(OSError) as info:
        sk._zyklus(umg.zustand, 1, eigen, 80.0, 75.0, messer, {})
    assert type(info.value).__name__ == "_SperreBelegt", repr(info.value)
    assert len(messungen) == 1
    assert _json(umg.zustand / "nr_000001.json")["zustand"] == "wartet", "kein Einlass auf die alte Messung"
    assert not (umg.zustand / "ereignisse.jsonl").exists()


# --- T15 --------------------------------------------------------------------------------------
@pytest.mark.parametrize("ort", ["anmeldung", "zyklus"])
def test_t15_kein_falscher_neuversuch(umg, monkeypatch, ort):
    """Eine fremde OSError aus dem Koerper des ``with _gesperrt`` ist kein Neuversuch-Grund."""
    assert issubclass(sk._SperreBelegt, OSError)  # Symbol existiert erst nach GL-47
    uhr = _Uhr(monkeypatch)
    sperre = _Sperre(monkeypatch, lambda s, o: None, uhr)

    def boom(*a, **k):
        raise OSError("x")

    if ort == "anmeldung":
        monkeypatch.setattr(sk, "_zaehler_lesen", boom)
    else:
        echt = sk._reihe
        monkeypatch.setattr(sk, "_reihe", lambda e: boom() if _nr_dateien(umg.zustand) else echt(e))
    t = sk.anfragen("build", "t15", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "fehler" and t.nr is None
    assert uhr.schlaf == [], "kein Neuversuch, kein Wartezyklus"
    zeilen = [z for z in _fehler(umg) if z["art"] == "sperre_ordner"]
    assert len(zeilen) == 1 and zeilen[0]["text"].endswith("x"), zeilen
    assert sperre.aufrufe <= 3


def test_t15_kein_gesperrt_im_koerper_eines_gesperrt():
    """AST: kein Aufruf von ``_gesperrt(`` im Koerper eines ``with _gesperrt``."""
    baum = ast.parse(Path(sk.__file__).read_text(encoding="utf-8"))

    def ruft_gesperrt(knoten):
        return (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name)
                and knoten.func.id == "_gesperrt")

    mit_gesperrt = [w for w in ast.walk(baum) if isinstance(w, ast.With)
                    and any(ruft_gesperrt(i.context_expr) for i in w.items)]
    assert mit_gesperrt, "es muss with-Bloecke mit _gesperrt geben"
    for w in mit_gesperrt:
        for stmt in w.body:
            for kn in ast.walk(stmt):
                assert not ruft_gesperrt(kn), f"Zeile {kn.lineno}: _gesperrt im Koerper eines with _gesperrt"


# --- T16 --------------------------------------------------------------------------------------
Z_NEU = "2026-12-22T10:00:00Z"
Z_ALT = "2026-12-20T10:00:00Z"


def _f(text, zeit=Z_NEU, art="sperre_ordner", **kw):
    return {"zeit": zeit, "art": art, "text": text, **kw}


def _e(zeit=Z_NEU, ereignis="einlass", stand="gl47"):
    return {"zeit": zeit, "ereignis": ereignis, "stand": stand}


def _a7(tmp_path, monkeypatch, capsys, fehler, ereignisse, ab="2026-12-22"):
    fp, ep = tmp_path / "f.jsonl", tmp_path / "e.jsonl"
    fp.write_text("".join(json.dumps(z) + "\n" for z in fehler), encoding="ascii")
    ep.write_text("".join(json.dumps(z) + "\n" for z in ereignisse), encoding="ascii")
    return _a7_dateien(fp, ep, ab, monkeypatch, capsys)


def _a7_dateien(fp, ep, ab, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["-c", str(fp), str(ep), ab])
    capsys.readouterr()
    with pytest.raises(SystemExit) as ende:
        exec(compile(A7_CODE, "<a7>", "exec"), {"__name__": "__a7__"})
    zahlen = [int(x) for x in capsys.readouterr().out.split()]
    return ende.value.code, zahlen


SPERR = "Ordner/Sperre x: Sperre nicht erhaeltlich"


def test_t16_a7_filter_proben(tmp_path, monkeypatch, capsys):
    """Gegenprobe des A7-Filters an Proben (unabhaengig vom Bau): findet eingespeiste unerlaubte Zeilen."""
    erlaubt = [
        _f(SPERR, stand="gl47", sperrgrund="belegt", warten=False),       # Vorrang/Beobachtung/Freigabe
        _f(SPERR, stand="gl47", sperrgrund="gestoert", warten=True),
        _f(SPERR, stand="gl47", sperrgrund="gestoert", warten=False),
        _f("Freigabe Nummer 5: Sperre nicht erhaeltlich", stand="gl47", sperrgrund="belegt", warten=False),
        _f(SPERR),                                                          # Altzeile ohne stand
    ]
    fall = lambda f, e, ab="2026-12-22": _a7(tmp_path, monkeypatch, capsys, f, e, ab)  # noqa: E731
    assert fall([], []) == (2, [0, 0, 0])                                     # keine gl47-Zeile
    assert fall(erlaubt, [_e()]) == (0, [0, 0, 1])                            # erlaubt mit Einlass
    assert fall(erlaubt, []) == (2, [0, 0, 0])                                # erlaubt ohne Einlass = kein Nachweis
    assert fall(erlaubt, [_e(ereignis="freigabe")]) == (2, [0, 0, 0])         # Freigabe ist kein Einlass
    code, (a, b, n) = fall([_f(SPERR, stand="gl47", sperrgrund="belegt", warten=True)], [_e()])
    assert (code, a >= 1) == (1, True)                                        # belegt + warten=true
    code, (a, b, n) = fall([_f(SPERR, stand="gl47")], [_e()])
    assert (code, a >= 1) == (1, True)                                        # Sperr-Zeile ohne sperrgrund
    code, (a, b, n) = fall([_f("einlass_total: Stelle 'x' nicht aus der festen Menge", stand="gl47",
                               art="nummer_unlesbar")], [_e()])
    assert (code, b >= 1) == (1, True)                                        # alter Formfehler-Text
    # eine gl47-Zeile vor dem Zeitraum zaehlt nicht
    assert fall([], [_e(zeit=Z_ALT)]) == (2, [0, 0, 0])
    assert fall([_f(SPERR, zeit=Z_ALT, stand="gl47", sperrgrund="belegt", warten=True)],
                [_e()]) == (0, [0, 0, 1])


def test_t16_a7_filter_steht_in_der_doku():
    text = DOKU_11P.read_text(encoding="utf-8")
    assert A7_CODE in text or A7_CODE_SHELL in text, \
        "Die A7-Filterzeile (wortgleich zu Plan, GL47-A7) muss in docs/tech/scripts/11p_startkoordination.md stehen"


def test_t16_herkunftsmarke_und_a7_filter(umg, monkeypatch, capsys, tmp_path):
    """Jede Zeile traegt ``stand == "gl47"``; echte Laeufe erzeugen genau die erlaubten Sperr-Zeilen."""
    assert sk.CODE_STAND == "gl47"
    zustand = {"modus": "echt"}
    sperre = _Sperre(monkeypatch, lambda s, o: {"echt": None, "belegt": "belegt",
                                               "gestoert": "gestoert"}[zustand["modus"]])
    # 1. ein normaler Einlass (GL-47-Einlass fuer den Nachweis) und eine echte Freigabe
    normal = sk.anfragen("build", "t16", schwelle=80.0, messer=_messer(10.0), zyklus=0.01)
    assert normal.grund == "frei"
    # 2. Vorrang bei belegter Sperre, 3. Beobachtung bei belegter Sperre, 4. gestoert mit/ohne Warten
    zustand["modus"] = "belegt"
    with monkeypatch.context() as m:
        m.setenv("KS_START_VORRANG", "t16 Test")
        assert sk.anfragen("build", "t16v", schwelle=80.0, messer=_messer(10.0), zyklus=0.01).grund == "fehler"
    assert sk.anfragen("build", "t16b", schwelle=None, messer=_messer(10.0), zyklus=0.01).grund == "fehler"
    zustand["modus"] = "gestoert"
    assert sk.anfragen("build", "t16g1", schwelle=80.0, messer=_messer(10.0), zyklus=0.01).grund == "fehler"
    assert sk.anfragen("build", "t16g2", schwelle=None, messer=_messer(10.0), zyklus=0.01).grund == "fehler"
    # 5. Freigabe bei belegter Sperre (Park GL47-P1: wartet nicht)
    zustand["modus"] = "belegt"
    sk.freigeben(normal, umg.zustand)
    erlaubt_n = len(_sperr_zeilen(umg))
    # 6. mit Warten (belegt, dann frei): entsteht KEINE Zeile
    zustand["modus"] = "echt"
    sperre.regel = lambda s, o: "belegt" if s.belegt < sperre_belegt_vor + 2 else None
    sperre_belegt_vor = sperre.belegt
    gewartet = sk.anfragen("build", "t16w", schwelle=80.0, messer=_messer(10.0), zyklus=0.01)
    assert gewartet.grund == "frei"
    assert len(_sperr_zeilen(umg)) == erlaubt_n, "Warten erzeugt keine Zeile 'Sperre nicht erhaeltlich'"
    sk.freigeben(gewartet, umg.zustand)  # echte Freigabe: Ereignis "freigabe" mit Marke
    # --- Marke in allen Zeilen beider Logs
    fehler, ereignisse = _fehler(umg), _jsonl(umg.zustand / "ereignisse.jsonl")
    assert fehler and ereignisse
    assert all(z.get("stand") == "gl47" for z in fehler + ereignisse), \
        [z for z in fehler + ereignisse if z.get("stand") != "gl47"]
    assert {z["ereignis"] for z in ereignisse} >= {"einlass", "freigabe"}
    # --- Sperr-Zeilen tragen Grund und Warten
    sperr = {(z["sperrgrund"], z["warten"]) for z in _sperr_zeilen(umg)}
    assert sperr == {("belegt", False), ("gestoert", True), ("gestoert", False)}, sperr
    freigabe = [z for z in _sperr_zeilen(umg) if z["text"].startswith("Freigabe Nummer")]
    assert len(freigabe) == 1 and (freigabe[0]["sperrgrund"], freigabe[0]["warten"]) == ("belegt", False)
    # --- derselbe A7-Filter-Aufruf liefert fuer diese erlaubten Zeilen Exit 0 und "0 0 n"
    code, (a, b, n) = _a7_dateien(umg.zustand / "fehler.jsonl", umg.zustand / "ereignisse.jsonl",
                                  "2000-01-01", monkeypatch, capsys)
    assert (code, a, b) == (0, 0, 0) and n >= 1, (code, a, b, n)


# --- T17 (Audit cr-455444268de6-294421a-1) --------------------------------------------------------
@pytest.mark.parametrize("fall", ["schon_im_zusatz", "fremder_schreiber_im_haupt"])
def test_t17_unbekannte_stelle_bleibt_im_zusatz(umg, fall):
    """Regel: alles ausserhalb von STELLEN_BASIS gehoert in den Zusatzschluessel, nie zurueck in den
    Hauptzaehler (sonst wirft jeder Leser vor GL-47 'nicht aus der festen Menge')."""
    assert "zukunft" not in sk.STELLEN
    umg.zustand.mkdir()
    haupt, rang_haupt = ({}, {}) if fall == "schon_im_zusatz" else (
        {"zukunft": {"frei": 7}}, {"zukunft": {"vorrang": 2}})
    zaehler = {"naechste_nr": 5, "letzter_einlass": None, "einlass_total": haupt}
    rang = {"einlass_rang_total": rang_haupt, "frische_einlaesse": [], "letzter_einlass_rang": {}}
    if fall == "schon_im_zusatz":
        zaehler["einlass_total_zusatz"] = {"zukunft": {"frei": 7}}
        rang["einlass_rang_total_zusatz"] = {"zukunft": {"vorrang": 2}}
    (umg.zustand / "zaehler.json").write_text(json.dumps(zaehler), encoding="ascii")
    (umg.zustand / "zaehler_rang.json").write_text(json.dumps(rang), encoding="ascii")
    for i in range(2):
        t = sk.anfragen("build", f"t17-{i}", schwelle=None, messer=_messer(5.0))
        assert t.grund == "beobachtung", t.grund
        sk.freigeben(t, umg.zustand)
    nach, nach_rang = _json(umg.zustand / "zaehler.json"), _json(umg.zustand / "zaehler_rang.json")
    assert nach["einlass_total_zusatz"]["zukunft"] == {"frei": 7}, nach
    assert nach_rang["einlass_rang_total_zusatz"]["zukunft"] == {"vorrang": 2}, nach_rang
    assert "zukunft" not in nach["einlass_total"], f"unbekannte Stelle zurueck im Hauptzaehler: {nach}"
    assert "zukunft" not in nach_rang["einlass_rang_total"], f"zurueck im Rang-Hauptzaehler: {nach_rang}"
    assert set(nach["einlass_total"]) <= set(sk.STELLEN_BASIS), nach["einlass_total"]


# --- T18 (Audit cr-455444268de6-294421a-2) --------------------------------------------------------
@pytest.mark.parametrize("fall,erwartet", [("anmeldung_2x", 4.0), ("zyklus_1x", 2.0 + 15.0), ("ohne", None),
                                           ("gemischt", 4.0 + 2.0 + 15.0), ("nach_messung", 5.0 + 2.0 + 15.0)])
def test_t18_sperrwartezeit_im_ereignis(umg, monkeypatch, fall, erwartet):
    """Das Einlass-Ereignis traegt sperre_wartezeit_sekunden = belegte Anmeldung + belegte Zyklen samt
    Zyklus-Pause; ohne solches Warten fehlt das Feld. Gefaelschte Uhr, Sperrversuch kostet 2 s."""
    uhr = _Uhr(monkeypatch)
    messfn = _messer(10.0)
    if fall == "anmeldung_2x":
        regel = lambda s, o: "belegt" if s.aufrufe <= 2 else None  # noqa: E731
    elif fall == "zyklus_1x":
        regel = lambda s, o: "belegt" if _nr_dateien(o) and s.belegt < 1 else None  # noqa: E731
    elif fall == "gemischt":  # zweimal belegt bei der Anmeldung, einmal im Zyklus
        regel = lambda s, o: ("belegt" if s.aufrufe <= 2 or (_nr_dateien(o) and s.belegt < 3) else None)  # noqa: E731
    elif fall == "nach_messung":
        # Zweiter Sperr-Abschnitt belegt, nachdem die Messung 5 s gekostet hat: das Feld umfasst den ganzen
        # verworfenen Durchlauf (Messung 5 s + Sperrversuch 2 s + Pause 15 s). Ohne die Messzeit laege sie
        # im Rest, und wartezeit_auswertung.py wertete den Lauf als unplausibel.
        messungen = []

        def messer_5s():
            messungen.append(1)
            uhr.t += 5.0
            return 10.0

        messfn = messer_5s
        regel = lambda s, o: "belegt" if messungen and s.belegt < 1 else None  # noqa: E731
    else:
        regel = lambda s, o: None  # noqa: E731
    sperre = _Sperre(monkeypatch, regel, uhr)
    t = sk.anfragen("build", "t18", schwelle=80.0, messer=messfn, zyklus=15.0)
    assert t.grund == "frei" and t.nr is not None, (t.grund, t.nr)
    assert sperre.belegt == {None: 0, 4.0: 2, 17.0: 1, 21.0: 3, 22.0: 1}[erwartet]
    ereignis = _ereignisse(umg)[0]
    if erwartet is None:
        assert "sperre_wartezeit_sekunden" not in ereignis, ereignis
    else:
        assert ereignis["sperre_wartezeit_sekunden"] == pytest.approx(erwartet), ereignis
        assert ereignis["sperre_wartezeit_sekunden"] <= ereignis["wartezeit_sekunden"] + 1e-6


# --- T19 (Audit cr-455444268de6-294421a-3) --------------------------------------------------------
def _panels(knoten):
    for p in knoten:
        yield p
        yield from _panels(p.get("panels", []))


def test_t19_panel_ohne_ausgelagerte_stellen():
    """Jede increase/rate-Abfrage auf ks_start_einlass_total schliesst alle ZAEHLER_AUSGELAGERT-Stellen
    aus (Mischbetrieb: Alt-Ordner exportieren sie als 0, increase() sah Zaehler-Neustarts)."""
    import re  # noqa: PLC0415
    dash = _json(ROOT / "tools" / "monitoring" / "grafana" / "dashboards" / "ks_last_und_tor.json")
    gefunden = 0
    for panel in _panels(dash["panels"]):
        for ziel in panel.get("targets", []):
            expr = ziel.get("expr", "")
            if "ks_start_einlass_total" not in expr or not re.search(r"\b(increase|rate)\s*\(", expr):
                continue
            gefunden += 1
            filtern = re.findall(r'stelle\s*!~\s*"([^"]*)"', expr)
            ausgeschlossen = {s for f in filtern for s in f.split("|")}
            assert set(sk.ZAEHLER_AUSGELAGERT) <= ausgeschlossen, (panel.get("title"), expr)
            beschreibung = panel.get("description", "")
            assert all(s in beschreibung for s in sk.ZAEHLER_AUSGELAGERT), \
                f"Beschreibung nennt die Luecke nicht: {beschreibung}"
    assert gefunden >= 1, "keine increase/rate-Abfrage auf ks_start_einlass_total gefunden"


# --- T20 (Audit cr-e804eb12ce41-25b0d8f-2) --------------------------------------------------------
@pytest.mark.parametrize("weg", ["beobachtung", "vorrang"])
def test_t20_sofortstart_meldet_keine_wartezeit(umg, monkeypatch, weg):
    """Starts, die nicht warten duerfen, haben nie gewartet: Messung (2 s) bzw. freie Sperre vor dem
    Erwerb (1 s) zaehlen nicht als Wartezeit. eintritt = Anmeldezeit nur bei Starts, die warten duerfen."""
    uhr = _Uhr(monkeypatch)

    def messer():
        uhr.t += 2.0
        return 10.0

    def regel(sperre, ordner):
        if weg == "vorrang" and sperre.aufrufe == 1:
            uhr.t += 1.0  # freie Sperre vor dem Erwerb kostet 1 s
        return None

    _Sperre(monkeypatch, regel, uhr)
    if weg == "vorrang":
        monkeypatch.setenv("KS_START_VORRANG", "t20 Test")
        t = sk.anfragen("build", "t20", schwelle=80.0, messer=messer, zyklus=15.0)
    else:
        t = sk.anfragen("build", "t20", schwelle=None, messer=messer, zyklus=15.0)
    assert t.nr is not None and t.grund != "fehler", (t.grund, t.nr)
    assert t.wartezeit == pytest.approx(0.0), t.wartezeit
    assert _ereignisse(umg)[0]["wartezeit_sekunden"] == pytest.approx(0.0), _ereignisse(umg)[0]


# --- T21 (Audit cr-e804eb12ce41-25b0d8f-3) --------------------------------------------------------
@pytest.mark.parametrize("fall", ["anmeldung", "zyklus"])
def test_t21_fehler_nach_sperrwarten_behaelt_wartezeit(umg, monkeypatch, fall):
    """Sperre mehrfach belegt, dann gestoert: Grund fehler, Ticket.wartezeit enthaelt die ganze Wartezeit;
    im Zyklus-Fall traegt das Fehler-Ereignis zusaetzlich sperre_wartezeit_sekunden."""
    uhr = _Uhr(monkeypatch)
    if fall == "anmeldung":
        regel = lambda s, o: "belegt" if s.aufrufe <= 2 else "gestoert"  # noqa: E731
        erwartet = 2 * sk.tor_metrik.SPERRE_WARTE_SEKUNDEN
    else:
        def regel(s, o):  # erst ein belegter Zyklus, dann genau eine Stoerung, danach wieder echte Sperre
            if _nr_dateien(o) and s.belegt < 1:
                return "belegt"
            if s.belegt >= 1 and s.gestoert < 1:
                return "gestoert"
            return None
        erwartet = sk.tor_metrik.SPERRE_WARTE_SEKUNDEN + 15.0
    _Sperre(monkeypatch, regel, uhr)
    t = sk.anfragen("build", "t21", schwelle=80.0, messer=_messer(10.0), zyklus=15.0)
    assert t.grund == "fehler" and t.nr is None, (t.grund, t.nr)
    assert t.wartezeit == pytest.approx(erwartet), t.wartezeit
    if fall == "anmeldung":
        assert _ereignisse(umg) == [], "der Fehlerweg schreibt wie heute kein Ereignis (Sperre gestoert)"
    else:
        ereignis = _ereignisse(umg)[0]
        assert ereignis["grund"] == "fehler"
        assert ereignis["wartezeit_sekunden"] == pytest.approx(erwartet), ereignis
        assert ereignis["sperre_wartezeit_sekunden"] == pytest.approx(erwartet), ereignis


# --- T22 (Audit cr-e804eb12ce41-25b0d8f-4) --------------------------------------------------------
def test_t22_panel_zeigt_sperr_wartezeit():
    """Tabelle 'Wartezeit und Laufzeit je Stelle': wie rangfolge/last/einschwingen/rest eine Abfrage auf
    ks_wartezeit_grund_sekunden mit grund=sperre, eine benannte Spalte, und jede Time-Spalte ausgeblendet."""
    dash = _json(ROOT / "tools" / "monitoring" / "grafana" / "dashboards" / "ks_last_und_tor.json")
    panel = next(p for p in _panels(dash["panels"]) if p.get("title", "").startswith("Wartezeit und Laufzeit je Stelle"))
    ziele = {z["expr"]: z for z in panel["targets"]}
    gesucht = 'max by (stelle) (ks_wartezeit_grund_sekunden{grund="sperre"})'
    assert gesucht in ziele, "keine Abfrage auf den Grund sperre"
    ziel = ziele[gesucht]
    assert ziel["format"] == "table" and ziel["instant"] is True
    organize = next(t for t in panel["transformations"] if t["id"] == "organize")["options"]
    spalte = organize["renameByName"].get(f"Value #{ziel['refId']}")
    assert spalte and "Sperre" in spalte, organize["renameByName"]
    ausgeblendet = {n for n, aus in organize["excludeByName"].items() if aus}
    erwartet = {"Time"} | {f"Time {i}" for i in range(1, len(panel["targets"]) + 1)}
    assert erwartet <= ausgeblendet, f"sichtbare Time-Spalten: {sorted(erwartet - ausgeblendet)}"


# --- T23 (Audit cr-e804eb12ce41-25b0d8f-1) --------------------------------------------------------
def test_t23_a7_aufruf_mit_vorwaertsstrichen():
    """Der A7-Aufruf ist fuer Git Bash geschrieben: beide Log-Pfade mit Vorwaertsstrichen, sonst frisst die
    Shell die Rueckwaertsstriche und python meldet FileNotFoundError (Exit 1 = 'unerlaubte Zeile')."""
    zeilen = [z for z in DOKU_11P.read_text(encoding="utf-8").splitlines() if "sys.exit(1 if a or b" in z]
    assert len(zeilen) == 1, zeilen
    aufruf = zeilen[0]
    for datei in ("fehler.jsonl", "ereignisse.jsonl"):
        assert f"C:/ProgramData/ks_startkoordination/{datei}" in aufruf, aufruf[-200:]
    assert "C:\\ProgramData" not in aufruf, "Rueckwaertsstriche im A7-Aufruf"


# --- T24 (Audit cr-b237df6ace2a-aa1a4db-1) --------------------------------------------------------
@pytest.mark.parametrize("halter,kind", [("zukunft", False), ("build", True), ("wecker", False)])
def test_t24_kind_einer_unbekannten_startart_wird_nicht_befreit(umg, halter, kind):
    """Ein lebender Halter in der Elternkette befreit sein Kind nur, wenn seine Stelle bekannt ist und nicht in
    KINDER_NICHT_BEFREIT steht. Eine unbekannte, formgerechte Stelle ('zukunft') befreit nicht: das Kind
    bekommt eine eigene Nummer und einen gezaehlten Einlass. Echter Vorfahr des Testprozesses (psutil)."""
    import psutil  # noqa: PLC0415
    eltern = psutil.Process().parents()
    assert eltern, "Testprozess ohne Vorfahr"
    vorfahr = eltern[0]
    umg.zustand.mkdir()
    eintrag = _nr_form(nr=1, stelle=halter, zustand="eingelassen", pid=vorfahr.pid,
                       start=vorfahr.create_time(), rang=3, vorgriff=10.0)
    (umg.zustand / "nr_000001.json").write_text(json.dumps(eintrag), encoding="ascii")
    t = sk.anfragen("build", "t24", schwelle=None, messer=_messer(5.0))
    if kind:
        assert t.grund == "kind" and t.nr is None, (t.grund, t.nr)
    else:
        assert t.grund != "kind" and t.nr is not None, f"Kind von {halter!r} wurde befreit: {t.grund}"
        assert len(_ereignisse(umg)) == 1, "gezaehlter Einlass fehlt"
        sk.freigeben(t, umg.zustand)


# --- T25 (Audit cr-32c7bc7c11ad-e5566f0-1) --------------------------------------------------------
@pytest.mark.parametrize("echt,erwartet", [("neu", "build"), ("engine", "engine")])
def test_t25_unbekannte_maskierte_startart_gilt_als_ihre_maske(umg, echt, erwartet):
    """Kennt der Leser stelle_echt nicht, gilt die Maske (stelle): ein Halter 'build' mit stelle_echt 'neu'
    befreit sein Kind (Grund kind), vorfahr_halter_stellen() meldet 'build', ks_start_eingelassen zaehlt den
    Platz unter stelle="build". Gegenprobe: ein bekanntes stelle_echt ('engine') wird weiter als engine gelesen."""
    import psutil  # noqa: PLC0415
    vorfahr = psutil.Process().parents()[0]
    umg.zustand.mkdir()
    eintrag = _nr_form(nr=1, stelle="build", stelle_echt=echt, zustand="eingelassen", pid=vorfahr.pid,
                       start=vorfahr.create_time(), rang=5, vorgriff=10.0)
    (umg.zustand / "nr_000001.json").write_text(json.dumps(eintrag), encoding="ascii")
    assert sk.vorfahr_halter_stellen() == (erwartet,)
    with sk._gesperrt(umg.zustand):
        text = sk.prom_text(sk._bereinigen(umg.zustand), sk._zaehler_lesen(umg.zustand), time.time())
    gezaehlt = [z for z in text.splitlines() if z.startswith("ks_start_eingelassen{")]
    set_label = sk._set_label("s")  # Set des Halters (_nr_form)
    assert f'ks_start_eingelassen{{stelle="{erwartet}",set="{set_label}",runner=""}} 1' in gezaehlt, gezaehlt
    for z in gezaehlt:  # Nullzeilen gibt es je Stelle; kein anderer Platz fuer dieses Set darf zaehlen
        if f'set="{set_label}"' in z and f'stelle="{erwartet}"' not in z:
            assert float(z.rsplit(" ", 1)[1]) == 0, f"Platz unter falscher Stelle: {z}"
    t = sk.anfragen("cli_adapter", "t25", schwelle=None, messer=_messer(5.0))
    assert t.grund == "kind" and t.nr is None, (t.grund, t.nr)
