"""GL-45 (#4951) N1/N2/N4: Stelle ``engine`` und der Import-Weg fuer Fremd-Projekte.

Rueckverfolgung (Test-ID | Plan-Abschnitt / Beispiel | "Satz woertlich" aus dem Plan):
- test_t1_engine_stelle_rang5_vorgriff25 | Beispiel 1 / T1 | "kommt sofort ein Ticket mit Rang 5 und Vorgriff 25,0 Punkten"
- test_t2_import_aus_fremdem_ordner_halter_kind_exit | Beispiel 2 / T2 | "das Kind sieht `vorfahr_halter_stellen() == ('engine',)` und endet mit Exit 7, und nach dem Block ist der Halter weg"
- test_t2b_import_schreibt_nichts_in_den_hauptordner | Beispiel 4 / T2b | "hat der Hauptordner keine neue Datei"
- test_t3_kind_des_blocks_wartet_nicht | T3 | "Ein Kind des Blocks fragt an Stelle `build` an und bekommt Grund `kind`, ohne zu warten"
- test_t4_halter_hart_beendet_platz_weg | Beispiel 6 / T4 | "danach meldet es den Halter nicht mehr"
- test_t5_ausschalter_und_fehlerweg_block_laeuft | Beispiel 5 / T5 | "eine laute Zeile nennt den Ausschalter, es entsteht kein Platz"
- test_t7_wartet_ueber_grenze_lebenszeichen_nach_helfer | Beispiel 3 / T7 | "der Block startet erst, nachdem der Helfer eingelassen wurde und die Last fällt"

Alle Tests: KS_START_DIR und KS_TOR_TEXTFILE_DIR zeigen auf tmp_path, nie auf %ProgramData%.
Die Sonde laeuft als eigener Python-Prozess in einem fremden Arbeitsordner (tmp_path/fremd),
das Skript liegt in einem anderen Ordner (tmp_path/sonde).
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft den Import-Weg aus einem fremden Ordner mit echten Kindprozessen "
                         "(Halter = PID+Startzeit, Elternkette, Exit-Code); ein Mock ersetzte genau "
                         "die geprueften Eigenschaften",
    zustaendig="ticket-4951",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import startkoordination as sk  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

TEST_SCHUTZ_SEKUNDEN = 60  # Test-Schutz gegen haengende Tests, kein Produktwert

# Import-Kette der Sonde ab scripts/startkoordination.py (Kopf-Importe): startkoordination,
# lastsicht, tor_metrik, runner_namen. Drift faellt laut auf (Sonde endet mit rc != 0),
# nicht still; prueft nur wenige Dateien, Kopie kostet Millisekunden.
SONDE_MODULE = ("startkoordination.py", "lastsicht.py", "tor_metrik.py", "runner_namen.py")

# Kind des Blocks: Halter-Sicht, Anfrage an eine andere Stelle, Exit 7.
KIND = (
    "import json, os, sys; sys.dont_write_bytecode = True; "
    "sys.path.insert(0, os.environ['PROBE_SCRIPTS']); "
    "import startkoordination as sk; "
    "t = sk.anfragen('build', 'kind-probe', messer=lambda: 99.0, zyklus=0.05); "
    "print(json.dumps([list(sk.vorfahr_halter_stellen()), t.grund, t.wartezeit])); "
    "sys.exit(7)"
)

PROBE = r'''
import json, os, subprocess, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["PROBE_SCRIPTS"])
t0 = time.perf_counter()
import startkoordination as sk
import_s = time.perf_counter() - t0
sk.LEBENSZEICHEN_S = float(os.environ.get("PROBE_LEBEN", "300"))
lastdatei = os.environ.get("PROBE_LAST")
def messer():
    return float(open(lastdatei).read().strip()) if lastdatei else 10.0
stelle = os.environ.get("PROBE_STELLE", "engine")
modus = os.environ.get("PROBE_MODUS", "kind")
with sk.einlass(stelle, "probe", messer=messer, zyklus=0.05, einschwing=0.0):
    print("BLOCK", flush=True)
    halter = [h["stelle"] for h in sk.status()["halter"]]
    if modus == "halten":
        time.sleep(120)
    kind = None
    if modus == "kind":
        kind = subprocess.run([sys.executable, "-B", "-c", os.environ["PROBE_KIND"]],
                              capture_output=True, text=True, timeout=30)
    print(json.dumps({"halter_im_block": halter, "import_s": import_s,
                      "kind_exit": kind.returncode if kind else None,
                      "kind_out": kind.stdout.strip() if kind else None}), flush=True)
print("ENDE", flush=True)
'''


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_START_DIR", str(tmp_path / "start"))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path / "textfile"))
    (tmp_path / "textfile").mkdir()
    for name in ("KS_START_KOORDINATION", "KS_START_VORRANG", "RUNNER_NAME"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "fremd").mkdir()
    (tmp_path / "sonde").mkdir()
    (tmp_path / "sonde" / "probe.py").write_text(PROBE, encoding="utf-8")
    env = dict(os.environ)
    env.update(PROBE_SCRIPTS=str(SCRIPTS), PROBE_KIND=KIND)
    return {"tmp": tmp_path, "env": env, "start": tmp_path / "start"}


def _sonde(u, *, zusatz=None, stdout=None, stderr=None):
    env = dict(u["env"])
    env.update(zusatz or {})
    return subprocess.Popen([sys.executable, "-B", str(u["tmp"] / "sonde" / "probe.py")],
                            cwd=u["tmp"] / "fremd", env=env, text=True,
                            stdout=stdout or subprocess.PIPE, stderr=stderr or subprocess.PIPE, **verborgen_kwargs())


def _lauf(u, zusatz=None):
    p = _sonde(u, zusatz=zusatz)
    try:
        out, err = p.communicate(timeout=TEST_SCHUTZ_SEKUNDEN)  # Test-Schutz
    finally:
        if p.poll() is None:
            p.kill()
    zeilen = out.splitlines()
    daten = next((json.loads(z) for z in zeilen if z.startswith("{")), None)
    return p.returncode, zeilen, daten, err


def _warte(bedingung, was):
    ende = time.monotonic() + TEST_SCHUTZ_SEKUNDEN  # Test-Schutz
    while time.monotonic() < ende:
        if bedingung():
            return
        time.sleep(0.05)
    raise AssertionError(f"Test-Schutz abgelaufen: {was}")


def test_t1_engine_stelle_rang5_vorgriff25(umgebung, monkeypatch):
    """Faengt: ValueError 'unbekannte Stelle engine' (Stelle fehlt in STELLEN und Tabellen)."""
    monkeypatch.setattr(sk, "KERNE_GESAMT", 24)
    monkeypatch.setattr(sk, "VORGRIFF_JE_STELLE", sk.vorgriffe_je_stelle(24))
    with sk.einlass("engine", "RTS-BR-4137", schwelle=80.0, messer=lambda: 30.0) as t:
        assert t.rang == 5 and t.nr is not None
    zeilen = [json.loads(z) for z in
              (umgebung["start"] / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines() if z]
    einlass = [z for z in zeilen if z.get("stelle") == "engine" and z.get("ereignis", "einlass") == "einlass"]
    assert len(einlass) == 1
    assert einlass[0]["gebucht_prozentpunkte"] == pytest.approx(25.0)
    assert einlass[0]["rang"] == 5


def test_t2_import_aus_fremdem_ordner_halter_kind_exit(umgebung):
    """Faengt: Stelle fehlt; Import aus fremdem Ordner (sys.path) ungeprueft (Plattform-Probe)."""
    rc, zeilen, daten, err = _lauf(umgebung)
    assert rc == 0, err
    assert daten["halter_im_block"] == ["engine"]
    assert daten["kind_exit"] == 7
    stellen, _grund, _wartezeit = json.loads(daten["kind_out"])
    assert tuple(stellen) == ("engine",)
    assert zeilen[-1] == "ENDE"
    assert sk.status()["halter"] == []  # nach dem Block ist der Halter weg


def test_t3_kind_des_blocks_wartet_nicht(umgebung):
    """Faengt: ein Nachfahre stellte sich hinter dem eigenen Halter an (Selbst-Stau, bei Last 99 %)."""
    rc, _zeilen, daten, err = _lauf(umgebung)
    assert rc == 0, err
    _stellen, grund, wartezeit = json.loads(daten["kind_out"])
    assert grund == "kind"
    assert wartezeit == 0.0


def _isolierte_sonde(tmp_path):
    """Kopie der Import-Kette der Sonde nach tmp_path/haupt/scripts.

    runner_namen leitet config/rechner.json aus ``__file__``/parents[1] ab; die Datei
    kommt darum mit nach tmp_path/haupt/config."""
    haupt = tmp_path / "haupt"
    ordner = haupt / "scripts"
    ordner.mkdir(parents=True)
    for name in SONDE_MODULE:
        (ordner / name).write_bytes((SCRIPTS / name).read_bytes())
    (haupt / "config").mkdir()
    (haupt / "config" / "rechner.json").write_bytes((ROOT / "config" / "rechner.json").read_bytes())
    return ordner


def test_t2b_import_schreibt_nichts_in_den_hauptordner(umgebung):
    """Faengt: Import legt __pycache__ oder Zustand im Hauptordner der Sonde an (-B fehlt/wirkt nicht).
    Faengt nicht: Dateien, die ein anderer Prozess im echten Repo-Ordner anlegt; der Hauptordner
    der Sonde ist eine isolierte Kopie der Import-Kette unter tmp_path/haupt/scripts."""
    haupt_scripts = _isolierte_sonde(umgebung["tmp"])

    def stand():
        return {str(p.relative_to(haupt_scripts)) for p in haupt_scripts.rglob("*") if p.is_file()}
    vorher = stand()
    rc, _zeilen, daten, err = _lauf(umgebung, {"PROBE_SCRIPTS": str(haupt_scripts)})
    assert rc == 0, err
    nachher = stand()
    neu, weg = sorted(nachher - vorher), sorted(vorher - nachher)
    assert not neu and not weg, f"Dateien im Hauptordner der Sonde: neu {neu}, verschwunden {weg}"
    assert daten["import_s"] <= 0.5  # Beispiel 4: gemessen 0,09 bis 0,13 s


def test_t4_halter_hart_beendet_platz_weg(umgebung):
    """Faengt: der Platz bliebe nach hartem Ende des Halters stehen."""
    p = _sonde(umgebung, zusatz={"PROBE_MODUS": "halten"})
    try:
        assert p.stdout.readline().strip() == "BLOCK"
        _warte(lambda: [h["stelle"] for h in sk.status()["halter"]] == ["engine"], "Halter engine")
        p.kill()
        p.wait(timeout=TEST_SCHUTZ_SEKUNDEN)
        _warte(lambda: sk.status()["halter"] == [], "Halter nach hartem Ende weg")
    finally:
        if p.poll() is None:
            p.kill()
        p.communicate()


def test_t5_ausschalter_block_laeuft(umgebung):
    """Faengt: der Block wird blockiert oder es entsteht trotz Ausschalter ein Platz."""
    rc, zeilen, daten, err = _lauf(umgebung, {"KS_START_KOORDINATION": "aus"})
    assert rc == 0, err
    assert daten["halter_im_block"] == []
    assert "KS_START_KOORDINATION=aus" in err
    assert zeilen[-1] == "ENDE"


def test_t5_fehlerweg_block_laeuft_laut(umgebung):
    """Faengt: ein Fehler im Zustandsordner blockiert den Block (Fail-open fehlt).
    Der Zustandsordner ist hier eine Datei: mkdir/Sperre scheitern."""
    kaputt = umgebung["tmp"] / "kein_ordner"
    kaputt.write_text("x", encoding="utf-8")
    rc, zeilen, daten, err = _lauf(umgebung, {"KS_START_DIR": str(kaputt)})
    assert rc == 0, err
    assert daten["halter_im_block"] == []
    assert "Start laeuft sofort" in err
    assert zeilen[-1] == "ENDE"


def test_t7_wartet_ueber_grenze_lebenszeichen_nach_helfer(umgebung):
    """Faengt: der Block startet ohne Einlass bei Last ueber 80 %, kein Lebenszeichen auf stderr,
    oder der wartende Helfer (Rang 2) wird ueberholt.
    Faengt nicht: das Wartezeit-Verhalten unter echter Last (Last kommt aus einer Datei)."""
    tmp = umgebung["tmp"]
    last = tmp / "last.txt"
    last.write_text("95", encoding="utf-8")
    dateien = {n: (tmp / f"{n}.out").open("w+", encoding="utf-8") for n in
               ("helfer_out", "helfer_err", "engine_out", "engine_err")}
    gemeinsam = {"PROBE_LAST": str(last), "PROBE_LEBEN": "0.2", "PROBE_MODUS": "leer"}
    prozesse = []
    try:
        prozesse.append(_sonde(umgebung, zusatz={**gemeinsam, "PROBE_STELLE": "helfer"},
                               stdout=dateien["helfer_out"], stderr=dateien["helfer_err"]))
        _warte(lambda: [w["stelle"] for w in sk.status()["wartend"]] == ["helfer"], "Helfer wartet")
        prozesse.append(_sonde(umgebung, zusatz=gemeinsam,
                               stdout=dateien["engine_out"], stderr=dateien["engine_err"]))
        _warte(lambda: [w["stelle"] for w in sk.status()["wartend"]] == ["helfer", "engine"],
               "Helfer und Engine warten (Platz 1 und 2)")

        def text(n):
            dateien[n].flush()
            return Path(dateien[n].name).read_text(encoding="utf-8")
        _warte(lambda: "wartet weiter auf Einlass" in text("engine_err"), "Lebenszeichen auf stderr")
        assert "BLOCK" not in text("engine_out")  # der Block laeuft nicht
        last.write_text("10", encoding="utf-8")
        for p in prozesse:
            p.wait(timeout=TEST_SCHUTZ_SEKUNDEN)
        assert "BLOCK" in text("engine_out")
        ereignisse = [json.loads(z) for z in
                      (umgebung["start"] / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines() if z]
        reihenfolge = [z["stelle"] for z in ereignisse if z.get("ereignis", "einlass") == "einlass"]
        assert reihenfolge == ["helfer", "engine"]
    finally:
        for p in prozesse:
            if p.poll() is None:
                p.kill()
        for f in dateien.values():
            f.close()
