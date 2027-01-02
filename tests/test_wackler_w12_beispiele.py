"""W12 (SYS-WACKLER-01, #2670): atomares Ersetzen in ``_atomar()`` wiederholt bei Freigabe-Konflikt.

Beispiele 1-6 aus docs/vorhaben/bau-system/2670-sys-wackler-01/BAUPLAN_SYS-WACKLER-01.md (W12, Ebene A).
Testgrenzen: ``os.replace``, Pause und Uhr sind Attrappen (deterministisch, keine echte 10-s-Wartezeit);
Beispiel 4 liest mit einem echten Lese-Handle unter tmp_path, Beispiel 6 startet echte Kindprozesse.
Die Attrappen bilden keine echte Windows-Sperre ab (kein FILE_SHARE-Verhalten, keine echte Sperrdauer).
Produkt-Namen der Pause/Frist sind offen: die Uhr wird deshalb am Modul ``time`` UND an jedem Modul-Namen
von ``startkoordination`` ersetzt, der die echte Funktion ``time.monotonic``/``time.sleep`` gebunden hat.
"""
import builtins
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 6 prueft Rang, Pause und Aufraeumen zweier echter wartender Programme mit gemeinsam gelesener Probelauf-Uhr; ein Mock wuerde genau diese prozessuebergreifende Eigenschaft ersetzen",
    zustaendig="Ticket-Sitzung #2670",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import startkoordination as sk  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

TEST_SCHUTZ_SEKUNDEN = 60  # Test-Schutz gegen haengende Tests, kein Produktwert
KAPPE_S = 10.0             # Bauplan W12: Kappe 10,0 s
PAUSE_S = 0.02             # Bauplan W12: Pause 0,02 s
TOL = 1e-6


class _Uhr:
    """Steuerbare monotone Uhr: Zeit vergeht nur durch Schlafen."""

    def __init__(self):
        self.t = 1000.0
        self.schlaf = []

    def monotonic(self):
        return self.t

    def sleep(self, sekunden):
        self.schlaf.append(sekunden)
        self.t += sekunden


def _uhr_einsetzen(monkeypatch):
    uhr = _Uhr()
    echt_mono, echt_schlaf = time.monotonic, time.sleep
    for name, wert in list(vars(sk).items()):
        if wert is echt_mono:
            monkeypatch.setattr(sk, name, uhr.monotonic)
        elif wert is echt_schlaf:
            monkeypatch.setattr(sk, name, uhr.sleep)
    monkeypatch.setattr(time, "monotonic", uhr.monotonic)
    monkeypatch.setattr(time, "sleep", uhr.sleep)
    return uhr


def _verweigert(winerror=5):
    return PermissionError(13, "Zugriff verweigert", None, winerror)


class _Ersetzen:
    """Attrappe fuer ``os.replace``: eine Fehlerfolge fuer das Ziel, danach echtes Ersetzen."""

    def __init__(self, monkeypatch, ziel, fehler=(), danach_fehler=None):
        self.ziel = Path(ziel)
        self.fehler = list(fehler)
        self.danach_fehler = danach_fehler  # Fabrik fuer dauerhaften Fehler
        self.aufrufe = []
        self.geworfen = []
        self.echt = os.replace
        monkeypatch.setattr(os, "replace", self)

    def __call__(self, quelle, ziel):
        if Path(ziel) != self.ziel:
            return self.echt(quelle, ziel)
        self.aufrufe.append(time.monotonic())
        if len(self.aufrufe) > 100000:
            raise AssertionError("Ersetz-Schleife endet nicht")
        if self.fehler:
            exc = self.fehler.pop(0)
        elif self.danach_fehler is not None:
            exc = self.danach_fehler(len(self.aufrufe))
        else:
            return self.echt(quelle, ziel)
        self.geworfen.append(exc)
        raise exc


@pytest.fixture
def meldungen(monkeypatch):
    zeilen = []
    monkeypatch.setattr(sk, "_meldung", zeilen.append)
    return zeilen


def _nur_ziel(verz, name="ziel.txt"):
    return sorted(p.name for p in Path(verz).iterdir()) == [name]


def test_beispiel_1_ersetzen_gelingt_nach_konflikten(tmp_path, monkeypatch, meldungen):
    ziel = tmp_path / "ziel.txt"
    ziel.write_text("alt", encoding="ascii")
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, ziel, [_verweigert(5), _verweigert(32)])
    tmp_oeffnungen = []
    echt_open = builtins.open

    def zaehlend(datei, *a, **k):
        if str(datei).endswith(".tmp"):
            tmp_oeffnungen.append(str(datei))
        return echt_open(datei, *a, **k)

    monkeypatch.setattr(builtins, "open", zaehlend)
    neu = "neu\n" * 50
    assert sk._atomar(ziel, neu) is None
    monkeypatch.undo()
    assert len(ers.aufrufe) == 3
    assert len(uhr.schlaf) == 2 and all(0 < s <= KAPPE_S for s in uhr.schlaf)
    assert len(tmp_oeffnungen) == 1  # nach Konflikt nicht erneut geschrieben
    assert ziel.read_text(encoding="ascii") == neu
    assert _nur_ziel(tmp_path)
    assert meldungen  # Konflikt/Erfolg sichtbar ueber _meldung


def test_beispiel_2_dauerhafter_konflikt_endet_nach_kappe(tmp_path, monkeypatch, meldungen):
    ziel = tmp_path / "ziel.txt"
    ziel.write_text("alt", encoding="ascii")
    uhr = _uhr_einsetzen(monkeypatch)
    start = uhr.t
    ers = _Ersetzen(monkeypatch, ziel, danach_fehler=lambda n: _verweigert(32 if n % 2 else 5))
    with pytest.raises(PermissionError) as info:
        sk._atomar(ziel, "neu")
    assert info.value is ers.geworfen[-1]  # unveraendert weitergereicht, nicht verpackt
    assert len(ers.aufrufe) >= 2
    assert max(ers.aufrufe) <= start + KAPPE_S + TOL  # kein Versuch nach der Kappe
    assert sum(uhr.schlaf) <= KAPPE_S + TOL  # Pause hoechstens bis zur Restfrist
    assert uhr.t - start >= KAPPE_S - PAUSE_S - TOL  # Frist wurde ausgeschoepft
    monkeypatch.undo()
    assert ziel.read_text(encoding="ascii") == "alt"
    assert _nur_ziel(tmp_path)
    assert meldungen


def test_beispiel_2_aufraeumfehler_verdeckt_urspruenglichen_fehler_nicht(tmp_path, monkeypatch, meldungen):
    ziel = tmp_path / "ziel.txt"
    ziel.write_text("alt", encoding="ascii")
    _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, ziel, danach_fehler=lambda n: _verweigert())

    def kein_entfernen(pfad, *a, **k):
        raise OSError(32, "Aufraeumen verweigert")

    monkeypatch.setattr(os, "unlink", kein_entfernen)
    monkeypatch.setattr(os, "remove", kein_entfernen)
    with pytest.raises(PermissionError) as info:
        sk._atomar(ziel, "neu")
    assert info.value is ers.geworfen[-1]
    monkeypatch.undo()
    assert ziel.read_text(encoding="ascii") == "alt"


@pytest.mark.parametrize("fehler", [OSError(28, "kein Platz"), FileNotFoundError(2, "weg")])
def test_beispiel_3_anderer_fehler_ohne_wiederholung(tmp_path, monkeypatch, meldungen, fehler):
    ziel = tmp_path / "ziel.txt"
    ziel.write_text("alt", encoding="ascii")
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, ziel, [fehler])
    with pytest.raises(OSError) as info:
        sk._atomar(ziel, "neu")
    assert info.value is fehler
    assert len(ers.aufrufe) == 1
    assert uhr.schlaf == []
    monkeypatch.undo()
    assert ziel.read_text(encoding="ascii") == "alt"
    assert _nur_ziel(tmp_path)  # Hilfsdatei wie bisher aufgeraeumt


def test_beispiel_4_leser_sieht_alt_oder_neu(tmp_path, monkeypatch):
    ziel = tmp_path / "ziel.txt"
    alt, neu = "A" * 200_000, "B" * 300_000
    ziel.write_text(alt, encoding="ascii")
    ers = _Ersetzen(monkeypatch, ziel, [_verweigert(32), _verweigert(5)])
    gesehen, stopp, laeuft = [], threading.Event(), threading.Event()

    def leser():
        while not stopp.is_set():
            try:
                gesehen.append(ziel.read_text(encoding="ascii"))
            except OSError:
                pass  # kein erfolgreicher Lesezugriff
            laeuft.set()

    th = threading.Thread(target=leser, daemon=True)
    th.start()
    try:
        assert laeuft.wait(TEST_SCHUTZ_SEKUNDEN)
        sk._atomar(ziel, neu)
        stopp.wait(0.05)
    finally:
        stopp.set()
        th.join(TEST_SCHUTZ_SEKUNDEN)
    assert len(ers.aufrufe) >= 3  # echter Leser kann weitere Konflikte ausloesen
    assert gesehen
    assert all(text in (alt, neu) for text in gesehen)
    assert ziel.read_text(encoding="ascii") == neu
    assert _nur_ziel(tmp_path)


def test_beispiel_5_freies_ziel_ohne_pause(tmp_path, monkeypatch, meldungen):
    ziel = tmp_path / "ziel.txt"
    ziel.write_text("alt", encoding="ascii")
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, ziel)
    assert sk._atomar(ziel, "neu") is None
    assert len(ers.aufrufe) == 1 and uhr.schlaf == []
    assert meldungen == []  # Erfolgsweg ohne Konflikt: keine Zusatzmeldung
    monkeypatch.undo()
    assert ziel.read_text(encoding="ascii") == "neu"
    assert _nur_ziel(tmp_path)


def test_beispiel_5_vorbereitungsfehler_ohne_ersetzen(tmp_path, monkeypatch, meldungen):
    ziel = tmp_path / "fehlt" / "ziel.txt"  # Ordner fehlt: Hilfsdatei nicht anlegbar
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, ziel)
    with pytest.raises(FileNotFoundError):
        sk._atomar(ziel, "neu")
    assert ers.aufrufe == [] and uhr.schlaf == []
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


def test_beispiel_6_ersetzte_testuhr_ohne_monotonic_uebersteht_konflikt(tmp_path, monkeypatch, meldungen):
    uhr = tmp_path / "rang_uhr.txt"
    uhr.write_text("1000", encoding="ascii")
    schlaf = []
    # wie im Kindprozess des Rang-und-Pause-Falls: nur time und sleep, kein monotonic
    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: 1000.0, sleep=schlaf.append))
    ers = _Ersetzen(monkeypatch, uhr, [_verweigert(5), _verweigert(32)])
    assert sk._atomar(uhr, "1075") is None
    assert len(ers.aufrufe) == 3
    monkeypatch.undo()
    assert uhr.read_text(encoding="ascii") == "1075"
    assert _nur_ziel(tmp_path, "rang_uhr.txt")


# --- Beispiel 6, echte Prozesse (nach test_rang_t12_bsp2_echte_prozesse_rang_und_pause) ----------
@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    import lastsicht
    zustand = tmp_path / "zustand"
    export = tmp_path / "export"
    export.mkdir()
    monkeypatch.setenv("KS_START_DIR", str(zustand))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    for name in ("KS_START_KOORDINATION", "RUNNER_NAME", "KS_START_VORRANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sk, "_export_aus_gemeldet", False)
    monkeypatch.setattr(sk, "SCHWELLE", None)

    def keine_echte_messung(*a, **k):
        raise AssertionError("echte Messung im Test")

    monkeypatch.setattr(lastsicht, "ressourcen_lesen", keine_echte_messung)
    monkeypatch.setattr(sk, "messen", lambda: 12.5)
    return {"zustand": zustand, "tmp": tmp_path}


def _warte(bedingung, was):
    ende = time.monotonic() + TEST_SCHUTZ_SEKUNDEN
    while time.monotonic() < ende:
        if bedingung():
            return
        time.sleep(0.05)
    raise AssertionError(f"Test-Schutz abgelaufen: {was}")


def _lies(pfad):
    try:
        return pfad.read_text(encoding="utf-8")
    except OSError:
        return ""  # waehrend Ersetzen kurz nicht lesbar; _warte versucht erneut


def test_beispiel_6_rang_und_pause_fall(umgebung, monkeypatch):
    env = umgebung
    cpu = env["tmp"] / "rang_cpu.txt"
    uhr = env["tmp"] / "rang_uhr.txt"
    cpu.write_text("86", encoding="ascii")
    uhr.write_text("1000", encoding="ascii")
    code = r'''
import sys, time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import startkoordination as s
stelle, basis = sys.argv[2], Path(sys.argv[3])
def zahl(name):
    # Windows-Lesekonflikt beim Ersetzen: bis 200 Versuche mit 10 ms Pause
    # (2 s Test-Schutz, kein Produktwert), danach letzten Fehler laut werfen.
    for versuch in range(200):
        try:
            return float((basis / name).read_text(encoding="ascii"))
        except PermissionError:
            if versuch == 199:
                raise
            time.sleep(0.01)
s.time = SimpleNamespace(time=lambda: zahl("rang_uhr.txt"), sleep=lambda _: time.sleep(0.05))
t = s.anfragen(stelle, stelle, schwelle=80, messer=lambda: zahl("rang_cpu.txt"))
(basis / (stelle + ".ein")).write_text(str(t.nr), encoding="ascii")
while not (basis / "freigeben").exists():
    time.sleep(0.05)
s.freigeben(t)
'''
    procs, logs = {}, {}
    try:
        for stelle in ("build", "gegencheck"):
            log = env["tmp"] / f"{stelle}.stderr"
            logs[stelle] = log.open("w", encoding="utf-8")
            procs[stelle] = subprocess.Popen(
                [sys.executable, "-c", code, str(SCRIPTS), stelle, str(env["tmp"])],
                env=os.environ.copy(), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=logs[stelle], **verborgen_kwargs())
            anzahl = len(procs)
            _warte(lambda: len(list(env["zustand"].glob("nr_*.json"))) == anzahl,
                   f"{stelle} zieht seine Nummer bei CPU 86")
        _warte(lambda: "Platz 2 (Rang 5)" in _lies(env["tmp"] / "build.stderr"),
               "Build sieht hoeheren Rang vor sich")
        sk._atomar(cpu, "65")
        _warte(lambda: (env["tmp"] / "gegencheck.ein").exists(), "Gegencheck startet zuerst")
        assert not (env["tmp"] / "build.ein").exists()
        _warte(lambda: "einschwingen" in _lies(env["tmp"] / "build.stderr"),
               "Build meldet Pause sichtbar nach Gegencheck")
        # Elternprozess ersetzt die gemeinsam gelesene Uhr und trifft dabei auf zwei Freigabe-Konflikte
        ers = _Ersetzen(monkeypatch, uhr, [_verweigert(5), _verweigert(32)])
        sk._atomar(uhr, "1075")
        assert len(ers.aufrufe) >= 3  # echte Kind-Leser
        monkeypatch.undo()
        _warte(lambda: (env["tmp"] / "build.ein").exists(), "Build startet am 75-s-Rand")
        (env["tmp"] / "freigeben").write_text("ja", encoding="ascii")
        for p in procs.values():
            assert p.wait(timeout=TEST_SCHUTZ_SEKUNDEN) == 0
        import json
        zeilen = [json.loads(z) for z in (env["zustand"] / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines() if z]
        zeilen = [z for z in zeilen if z.get("ereignis", "einlass") == "einlass"]
        assert [z["stelle"] for z in zeilen] == ["gegencheck", "build"]
        assert [z["rang"] for z in zeilen] == [4, 5]
        assert zeilen[-1]["wartezeit_sekunden"] == 75
        assert list(env["zustand"].glob("nr_*.json")) == []  # beide Programme aufgeraeumt
        assert not list(env["tmp"].glob("*.tmp"))
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()  # nur eigene Testkinder
            p.wait(timeout=TEST_SCHUTZ_SEKUNDEN)
        for log in logs.values():
            log.close()
