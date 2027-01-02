"""Abgenommene Beispiele von #5115 (SYS-FIXDIENST-01) als Tests: je ausfuehrbarem Beispiel aus
docs/vorhaben/bau-system/5115-sys-fixdienst-01/BAUPLAN_5115.md, Abschnitt "Beispiele zur Abnahme".

Geschrieben VOR dem Bau (E1, E4, E2) und von einem anderen Modell als dem Bauer; vor dem Bau sind die Tests
rot, weil der Code fehlt. Der Bauer aendert diese Datei nicht.

Strikt Wegwerf-Ablagen: jeder Test arbeitet in `tmp_path` (`KS_ABLAGE_ORDNER = tmp_path/'ablage_zustand'`, von
der conftest gesetzt, hier zusaetzlich ausdruecklich); Kindprozesse bekommen `LOCALAPPDATA` auf einen Wegwerf-Ordner.
Nie `%LOCALAPPDATA%/ks-bau`. Wo der Plan einen Lauf gegen die echte Ablage nennt (Teile von 3, 5, 6, 19), steht
hier eine Nachbildung in tmp_path ("echter Lauf: Router nach Landung").

Schnittstellen-Namen, die der Plan NICHT woertlich festlegt (hier als Annahme gesetzt, an EINER Stelle):
  KONTO_FUNKTION      `ablage_zustand.konto_standardpfad()` (Plan E1: "eigene Funktion, damit Tests sie ersetzen koennen")
  REPARATUR_SKRIPT    `scripts/worker_ablage_reparatur.py` (Plan E2: "z. B.") mit `--ausfuehren`/`--zurueck`, ohne = Trockenlauf
  _nachtragen()       `worker_ablage.ausfaelle_nachtragen()` (Plan E4 d nennt den Namen, nicht das Modul)
  `kennung=` als Schluesselwort von `lauf_schreiben()`, `bericht_ablegen()` und `_gekapselt_fehler()`
Eltern-Weg `_abgekoppelt_starten` wird in 11/17 selbst gefahren (nur das Kind ist ein harmloser Ersatz); 18 nutzt zwei echte Prozesse.
Nicht durchgehend gefahren (`worker_start.py runner` ruft gh/Modelle: nicht ohne Nebenwirkung in tmp): Beispiele 8 und 19 pruefen den Nachtrag direkt;
Beispiel 14 prueft den Zustand `ohne_sperre` nach Plan, nicht den Erwerb der Markensperre.
Nicht ausfuehrbar und deshalb hier nicht getestet: der Prueftermin-Schritt (2027-01-15, Sitzung am Prueftermin),
der Echt-Lauf-Anteil der Beispiele 3, 5, 6, 19 gegen die echte Ablage, und der Aufruf `worker_start.py runner`
als Ganzes (Beispiele 8, 19 pruefen den Nachtrag direkt; die Verdrahtung in `runner` prueft der Router nach Landung).
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiele 1/2/17 muessen einen echten Kindprozess ohne conftest bzw. ueber clean_child_env fahren",
    zustaendig="Ticket #5115",
)

REPO = Path(__file__).resolve().parents[1]
SKRIPTE = REPO / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

import tor_metrik  # noqa: E402
import worker_ablage  # noqa: E402
import worker_start  # noqa: E402
import worker_tafel  # noqa: E402
from start_hilfe import flags_verborgen, verborgen_kwargs  # noqa: E402

KONTO_FUNKTION = "konto_standardpfad"
REPARATUR_SKRIPT = SKRIPTE / "worker_ablage_reparatur.py"
LAUF_FRIST_MIN = 240

ALT = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------------------- Hilfen

@pytest.fixture
def ablage(tmp_path, monkeypatch):
    ordner = tmp_path / "ablage_zustand"
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ordner))
    return ordner


@pytest.fixture
def sperren(ablage):
    gehalten = []

    def halten(name):
        ordner = ablage / "worker_start_sperren"
        ordner.mkdir(parents=True, exist_ok=True)
        pfad = ordner / name
        tor_metrik._sperre_anlegen(str(pfad))
        fh = open(pfad, "r+b")
        tor_metrik._os_lock_try(fh)
        gehalten.append(fh)
        return fh

    def loesen(fh):
        tor_metrik._sperre_freigeben(fh)
        gehalten.remove(fh)

    yield SimpleNamespace(halten=halten, loesen=loesen)
    for fh in list(gehalten):
        tor_metrik._sperre_freigeben(fh)


def _utc(wert):
    return worker_ablage.utc_text(wert)


def _jetzt():
    return datetime.now(timezone.utc)


def _db(ablage):
    db = sqlite3.connect((ablage / "worker.sqlite").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def _zeilen(ablage, sql, *args):
    db = _db(ablage)
    try:
        return [dict(z) for z in db.execute(sql, args)]
    except sqlite3.OperationalError:
        return []
    finally:
        db.close()


def _marke(routine, kennung, gestartet=ALT):
    worker_ablage.start_schreiben(routine, gestartet=gestartet, kennung=kennung)


def _e2_repariert():
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reparatur_stand("
                   "schluessel TEXT PRIMARY KEY, status TEXT, zeit_utc TEXT)")
        db.execute("INSERT OR REPLACE INTO reparatur_stand VALUES('e2','repariert',?)", (_utc(_jetzt()),))


def _nachtragen():
    return worker_ablage.ausfaelle_nachtragen()


def _ausfaelle(ablage, kennung):
    return _zeilen(ablage, "SELECT * FROM laeufe WHERE art='fehler' AND body LIKE ? ORDER BY id",
                   "%Marke " + kennung + "%")


def _lauf_marke(ablage, kennung):
    z = _zeilen(ablage, "SELECT * FROM lauf_marke WHERE kennung=?", kennung)
    return z[0] if z else None


def _lauf_zeile(routine, gestartet, art="bericht", body="Text", id=None):
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (id, routine, _utc(gestartet)[:10], _utc(gestartet), _utc(gestartet + timedelta(minutes=1)),
                    art, 0 if art == "bericht" else 1, "ohne", 0, body))


def _kind_env(tmp_path, **extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ("KS_ABLAGE_ORDNER", "KS_PRUEFER_ROTATION", "PYTEST_CURRENT_TEST")}
    env["LOCALAPPDATA"] = str(tmp_path / "la_wegwerf")
    env["KS_TEST_SCRIPTS"] = str(SKRIPTE)
    env.update({k: str(v) for k, v in extra.items()})
    return env


def _kind_pytest(tmp_path, quelle, env):
    ordner = tmp_path / "kind"
    ordner.mkdir(exist_ok=True)
    (ordner / "test_kind.py").write_text(
        textwrap.dedent(quelle).replace("__KONTO__", KONTO_FUNKTION), encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "--noconftest", "-p", "no:cacheprovider", "-q",
         "--rootdir", str(ordner), "test_kind.py"],
        cwd=str(ordner), env=env, capture_output=True, text=True, timeout=240,
        **verborgen_kwargs())


def _ausgabe(p):
    return (p.stdout or "") + (p.stderr or "")


def _echte_nachbildung(basis):
    """Wegwerf-Nachbildung der 'echten' Ablage unter einem Wegwerf-LOCALAPPDATA (nie das Konto)."""
    ordner = basis / "ks-bau"
    ordner.mkdir(parents=True)
    db = sqlite3.connect(ordner / "worker.sqlite")
    db.execute("CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT, gestartet TEXT, "
               "beendet TEXT, art TEXT, exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT, "
               "eingeschraenkt TEXT NOT NULL DEFAULT '[]')")
    for i, routine in enumerate(["pakete", "newsfeed", "prueftermin", "runner"], start=1):
        db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (i, routine, "2026-12-0%d" % i, "2026-12-0%dT06:00:00+00:00" % i,
                    "2026-12-0%dT06:05:00+00:00" % i, "bericht", 0, "ohne", 0, routine + " · Lauf"))
    db.commit()
    db.close()
    return ordner


def _summe(ordner):
    db = sqlite3.connect((ordner / "worker.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        zeilen = db.execute("SELECT * FROM laeufe ORDER BY id").fetchall()
    finally:
        db.close()
    return hashlib.sha256(repr(zeilen).encode("utf-8")).hexdigest()


# Beschaedigte Ablage im Muster des Lecks (kleine Nachbildung der Reproduktion aus dem Plan IST):
# Routine 'andere', Zeiten auf Test-Werte; `starts` intakt.
DATEN = {
    "ka1": ("newsfeed", datetime(2026, 12, 1, 6, 30, 0, 123456, tzinfo=timezone.utc)),
    "ka2": ("newsfeed", datetime(2026, 12, 2, 6, 30, 1, 654321, tzinfo=timezone.utc)),
    "kp1": ("pakete", datetime(2026, 12, 14, 6, 0, 2, 222222, tzinfo=timezone.utc)),
    "kn1": ("neuerungen", datetime(2026, 12, 14, 5, 0, 3, 333333, tzinfo=timezone.utc)),
    "kx": ("newsfeed", datetime(2026, 12, 5, 6, 30, 0, 1, tzinfo=timezone.utc)),
    "ko": ("orte-raeumen", datetime(2026, 12, 17, 4, 0, 0, 2, tzinfo=timezone.utc)),
    "kl1": ("langfuse-sicherung", datetime(2026, 12, 15, 2, 0, 0, 4, tzinfo=timezone.utc)),
    "kg1": ("go-nachpruefung", datetime(2026, 12, 19, 2, 30, 0, 5, tzinfo=timezone.utc)),
}
LECK_ZEIT = "2026-12-01T09:00:00+00:00"


def _beschaedigte_ablage():
    zeilen = [
        (1, "andere", "2026-12-01", "newsfeed · Lauf 2026-12-01 · ok"),
        (2, "andere", "2026-12-02", "newsfeed · Lauf 2026-12-02 · ok"),
        (3, "andere", "2026-12-14", "pakete · Lauf 2026-12-14 · ok"),
        (1123, "andere", "2026-12-15", "Text"),        # Testzeilen: ids 1123-1150 (Plan E2, IST), Rest wie im Leck
        (1124, "prueftermin", "2026-12-15", "Text"),
        (6, "andere", "2026-11-18", "Handeintrag ohne Berichtstext"),
        (7, "andere", "2026-12-14", "neuerungen · Lauf 2026-12-14 · ok"),
        (8, "andere", "2026-12-03", "newsfeed · Lauf 2026-12-03 · ok"),
        (9, "andere", "2026-12-15", "langfuse-sicherung · Lauf 2026-12-15 · ok"),
        (10, "andere", "2026-12-19", "go-nachpruefung · Lauf 2026-12-19 · ok"),
    ]
    with worker_ablage._verbindung(schreiben=True) as db:
        db.executemany(
            "INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
            "VALUES(?,?,?,?,?,'bericht',0,'ohne',0,?)",
            [(i, r, d, LECK_ZEIT, LECK_ZEIT, b) for i, r, d, b in zeilen])
    for kennung, (routine, zeit) in DATEN.items():
        worker_ablage.start_schreiben(routine, gestartet=zeit, kennung=kennung)


def _skript(*argumente, env=None, tmp_path=None):
    return subprocess.run([sys.executable, str(REPARATUR_SKRIPT), *argumente],
                          cwd=str(REPO), env=env, capture_output=True, text=True, timeout=240,
                          **verborgen_kwargs())


def _skript_env(ablage, tmp_path):
    env = _kind_env(tmp_path, KS_ABLAGE_ORDNER=ablage)
    return env


def _zahl(text, muster):
    m = re.search(r"(\d+)\s+" + muster, text)
    return int(m.group(1)) if m else None


def _datei_stand(ablage):
    """Stabiler Stand: Schema, alle Tabellen mit allen Zeilen (als Werte-Tupel, nicht repr von Row), Kopien."""
    db = sqlite3.connect((ablage / "worker.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        schema = sorted(tuple(r) for r in db.execute("SELECT type, name, sql FROM sqlite_master"))
        inhalt = {}
        for typ, name, _sql in schema:
            if typ == "table" and not name.startswith("sqlite_"):
                inhalt[name] = [tuple(r) for r in db.execute('SELECT * FROM "%s" ORDER BY 1' % name)]
    finally:
        db.close()
    tabellen = sorted(inhalt)
    summe = hashlib.sha256(json.dumps([schema, inhalt], default=str, sort_keys=True).encode("utf-8")).hexdigest()
    kopien = sorted(p.name for p in ablage.glob("worker.sqlite.vor-5115-*"))
    return tabellen, summe, kopien


def test_selbsttest_datei_stand_ist_stabil(ablage):
    _beschaedigte_ablage()
    assert _datei_stand(ablage) == _datei_stand(ablage)


# --------------------------------------------------------------------------- E1: Beispiele 1-4

_VORSPANN = """
import os, sys, pytest
sys.path.insert(0, os.environ["KS_TEST_SCRIPTS"])
import ablage_zustand, worker_ablage
A = os.environ["KS_TEST_A"]

@pytest.fixture(autouse=True)
def _konto(monkeypatch):
    monkeypatch.setattr(ablage_zustand, "__KONTO__", lambda: A)

def _schreiben():
    worker_ablage.lauf_schreiben("runner", "bericht", "t", None, False)

def _nennt_beide(msg, ziel):
    msg = msg.lower()
    return os.path.realpath(A).lower() in msg and (ziel.lower() in msg or os.path.realpath(ziel).lower() in msg)
"""


def test_beispiel_01a_riegel_leeres_ordner_env_rueckfall_auf_konto_pfad(tmp_path):
    A = tmp_path / "la_konto" / "ks-bau"
    quelle = _VORSPANN + """
def test_a():
    with pytest.raises(RuntimeError) as e:
        _schreiben()
    assert _nennt_beide(str(e.value), A)
    assert not os.path.exists(os.path.join(A, "worker.sqlite"))
"""
    env = _kind_env(tmp_path, KS_TEST_A=A, KS_ABLAGE_ORDNER="", LOCALAPPDATA=A.parent)
    env["KS_ABLAGE_ORDNER"] = ""
    p = _kind_pytest(tmp_path, quelle, env)
    assert p.returncode == 0, _ausgabe(p)
    assert not (A / "worker.sqlite").exists()


def test_beispiel_01b_riegel_andere_schreibweise_und_punktpunkt(tmp_path):
    A = tmp_path / "la_konto" / "ks-bau"
    anders = os.path.join(str(A), "..", A.name)
    gross = str(A).upper()
    quelle = _VORSPANN + """
@pytest.mark.parametrize("ziel", [os.environ["KS_TEST_ZIEL_PUNKTPUNKT"], os.environ["KS_TEST_ZIEL_GROSS"]])
def test_b(ziel, monkeypatch):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", ziel)
    with pytest.raises(RuntimeError) as e:
        _schreiben()
    assert _nennt_beide(str(e.value), ziel)
    assert not os.path.exists(os.path.join(A, "worker.sqlite"))
"""
    env = _kind_env(tmp_path, KS_TEST_A=A, LOCALAPPDATA=A.parent,
                    KS_TEST_ZIEL_PUNKTPUNKT=anders, KS_TEST_ZIEL_GROSS=gross)
    p = _kind_pytest(tmp_path, quelle, env)
    assert p.returncode == 0, _ausgabe(p)
    assert not (A / "worker.sqlite").exists()


def test_beispiel_01c_anderer_ordner_b_schreibt(tmp_path):
    A = tmp_path / "la_konto" / "ks-bau"
    B = tmp_path / "ordner_b"
    quelle = _VORSPANN + """
def test_c():
    _schreiben()
    assert os.path.exists(os.path.join(os.environ["KS_ABLAGE_ORDNER"], "worker.sqlite"))
    assert not os.path.exists(os.path.join(A, "worker.sqlite"))
"""
    env = _kind_env(tmp_path, KS_TEST_A=A, KS_ABLAGE_ORDNER=B, LOCALAPPDATA=A.parent)
    p = _kind_pytest(tmp_path, quelle, env)
    assert p.returncode == 0, _ausgabe(p)
    assert (B / "worker.sqlite").exists()
    assert not (A / "worker.sqlite").exists()


def test_beispiel_02_kind_ueber_clean_child_env_model_registry_bricht_ab(tmp_path):
    A = tmp_path / "la_konto" / "ks-bau"
    quelle = _VORSPANN + """
KIND = '''
import sys
sys.path.insert(0, %r)
import ablage_zustand
ablage_zustand.__KONTO__ = lambda: %r
import model_registry
try:
    model_registry._modelle_in_ablage(["m1"], None)
except RuntimeError as exc:
    print("RIEGEL", exc)
    sys.exit(0)
print("KEIN-RIEGEL")
sys.exit(3)
'''

def test_kind():
    import clean_child_env, subprocess
    env = clean_child_env.clean_child_env(extra={"KS_TEST_SCRIPTS": os.environ["KS_TEST_SCRIPTS"]})
    assert "KS_ABLAGE_ORDNER" not in env
    code = KIND % (os.environ["KS_TEST_SCRIPTS"], A)
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0 and "RIEGEL" in p.stdout, p.stdout + p.stderr
    assert os.path.realpath(A).lower() in p.stdout.lower()
    assert not os.path.exists(os.path.join(A, "opencode_modelle.json"))
""".replace("__KONTO__", KONTO_FUNKTION)
    env = _kind_env(tmp_path, KS_TEST_A=A, LOCALAPPDATA=A.parent)
    p = _kind_pytest(tmp_path, quelle, env)
    assert p.returncode == 0, _ausgabe(p)
    assert not (A / "opencode_modelle.json").exists()


def test_beispiel_03_marker_tests_mit_conftest_gruen_und_echte_ablage_unveraendert(tmp_path):
    echt = _echte_nachbildung(tmp_path / "la_echt")
    vorher = _summe(echt)
    env = _kind_env(tmp_path, LOCALAPPDATA=tmp_path / "la_echt")
    p = subprocess.run([sys.executable, "-m", "pytest", "tests/test_schliessen_gegenprobe.py", "-k", "marker",
                        "-q", "-p", "no:cacheprovider"],
                       cwd=str(REPO), env=env, capture_output=True, text=True, timeout=600,
                       **verborgen_kwargs())
    assert p.returncode == 0, _ausgabe(p)[-2000:]
    assert _summe(echt) == vorher


_FREMDZEILE_PLUGIN = """
import json, os, sqlite3, pytest

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    ordner = os.environ.get("KS_ABLAGE_ORDNER")
    db_pfad = os.path.join(ordner, "worker.sqlite") if ordner else None
    fremd = None
    if db_pfad and os.path.exists(db_pfad):
        con = sqlite3.connect(db_pfad)
        cur = con.execute("INSERT INTO laeufe(routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body)"
                          " VALUES('fremd-5115','2026-12-10','2026-12-10T06:00:00+00:00','2026-12-10T06:05:00+00:00',"
                          "'bericht',0,'ohne',0,'fremde Zeile')")
        fremd = cur.lastrowid
        con.commit()
        con.close()
    yield
    if fremd is not None:
        con = sqlite3.connect(db_pfad)
        zeile = con.execute("SELECT routine, gestartet, beendet FROM laeufe WHERE id=?", (fremd,)).fetchone()
        con.close()
        with open(os.environ["KS_TEST_ERGEBNIS"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"test": item.name, "zeile": list(zeile) if zeile else None}) + chr(10))
"""


def test_beispiel_04_ohne_conftest_aendert_nur_die_eigene_zeile(tmp_path):
    """Echte Wirkung: Kopie der Datei ohne conftest; vor jedem Test legt ein Plugin in die tmp-Ablage des Tests
    (die `marker_welt()` per `KS_ABLAGE_ORDNER` setzt) eine fremde Zeile, danach wird sie auf Routine und Zeiten geprueft."""
    quelle = (REPO / "tests" / "test_schliessen_gegenprobe.py").read_text(encoding="utf-8")
    kopie = tmp_path / "kopie"
    kopie.mkdir()
    (kopie / "test_schliessen_gegenprobe_kopie.py").write_text(quelle, encoding="utf-8")
    (kopie / "fremdzeile_plugin.py").write_text(_FREMDZEILE_PLUGIN, encoding="utf-8")
    ergebnis = tmp_path / "fremdzeile_ergebnis.jsonl"
    echt = _echte_nachbildung(tmp_path / "la_echt")
    vorher = _summe(echt)
    env = _kind_env(tmp_path, LOCALAPPDATA=tmp_path / "la_echt", KS_TEST_ERGEBNIS=ergebnis,
                    PYTHONPATH=os.pathsep.join([str(SKRIPTE), str(kopie)]))
    p = subprocess.run([sys.executable, "-m", "pytest", "--noconftest", "-p", "no:cacheprovider", "-p",
                        "fremdzeile_plugin", "-q", "--rootdir", str(kopie), "-k", "marker",
                        "test_schliessen_gegenprobe_kopie.py"],
                       cwd=str(kopie), env=env, capture_output=True, text=True, timeout=300,
                       **verborgen_kwargs())
    assert p.returncode == 0, _ausgabe(p)[-2000:]
    eintraege = [json.loads(z) for z in ergebnis.read_text(encoding="utf-8").splitlines()] if ergebnis.exists() else []
    gesehen = {e["test"] for e in eintraege}
    assert any("ausgeblieben" in n for n in gesehen) and any("nie_gelaufen" in n for n in gesehen), \
        "die Tests mit UPDATE liefen nicht in einer tmp-Ablage mit eigenem KS_ABLAGE_ORDNER: %s" % sorted(gesehen)
    for e in eintraege:
        assert e["zeile"] == ["fremd-5115", "2026-12-10T06:00:00+00:00", "2026-12-10T06:05:00+00:00"], e
    assert _summe(echt) == vorher, "die Kopie ohne conftest hat die Nachbildung der echten Ablage veraendert"


# --------------------------------------------------------------------------- E2: Beispiele 5-7, 19, 21

def test_beispiel_05_trockenlauf_meldet_zahlen_und_schreibt_nichts(ablage, tmp_path):
    _beschaedigte_ablage()
    vorher = _datei_stand(ablage)
    p = _skript(env=_skript_env(ablage, tmp_path))
    text = _ausgabe(p)
    assert p.returncode == 0, text
    assert _zahl(text, r"Routinen gesetzt") == 7, text
    assert _zahl(text, r"Testzeilen umbenannt") == 2, text
    assert _zahl(text, r"unbekannt") == 1, text
    assert _zahl(text, r"Startzeiten aus Marken") == 6, text
    assert "geschaetzt:" in text, text
    nachher = _datei_stand(ablage)
    assert nachher == vorher
    assert not any(t in ("reparatur_5115", "reparatur_stand") for t in nachher[0])
    assert nachher[2] == []


def _schreib_transaktion_halten(ablage):
    """Prozess A (der Test) haelt die Schreib-Transaktion der Ablage (BEGIN IMMEDIATE) auf eigener Verbindung."""
    db = sqlite3.connect(str(ablage / "worker.sqlite"), timeout=1, isolation_level=None)
    db.execute("BEGIN IMMEDIATE")
    return db


def test_beispiel_05a_belegte_schreib_transaktion_bricht_ausfuehren_und_zurueck_laut_ab(ablage, tmp_path):
    """Beispiel 5a (R5): kein Wartungs-/Routinen-Sperren-Weg mehr; nur die Schreib-Transaktion entscheidet."""
    _beschaedigte_ablage()
    env = _skript_env(ablage, tmp_path)
    vorher = _datei_stand(ablage)
    halter = _schreib_transaktion_halten(ablage)
    try:
        p = _skript("--ausfuehren", env=env)
        text = _ausgabe(p)
        assert p.returncode != 0, text
        assert "Ablage nicht beschreibbar" in text, text
    finally:
        halter.execute("ROLLBACK")
        halter.close()
    assert _datei_stand(ablage) == vorher                      # keine Kopie, keine Tabellen, Stand gleich
    assert _datei_stand(ablage)[2] == []
    # --zurueck: erst echt reparieren, dann mit gehaltener Transaktion zurueckzunehmen versuchen
    assert _skript("--ausfuehren", env=env).returncode == 0
    repariert = _datei_stand(ablage)
    halter = _schreib_transaktion_halten(ablage)
    try:
        p = _skript("--zurueck", env=env)
        text = _ausgabe(p)
        assert p.returncode != 0, text
        assert "Ablage nicht beschreibbar" in text, text
    finally:
        halter.execute("ROLLBACK")
        halter.close()
    assert _datei_stand(ablage) == repariert


def test_beispiel_05b_junge_und_gehaltene_marken_bleiben_ohne_eintrag(ablage, sperren, tmp_path):
    """Beispiel 5b (R5), Teil 1: Marke juenger als lauf_frist_min (mit Sperrdatei) und aeltere Marke mit gehaltener
    Markensperre bleiben ohne lauf_marke-Eintrag und ohne Ausfall-Zeile."""
    _beschaedigte_ablage()
    _marke("runner", "kjung", _jetzt())
    (ablage / "worker_start_sperren").mkdir(parents=True, exist_ok=True)
    tor_metrik._sperre_anlegen(str(ablage / "worker_start_sperren" / "ks_worker_marke_kjung.lock"))
    _marke("wackler", "kalt", datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc))
    sperren.halten("ks_worker_marke_kalt.lock")
    p = _skript("--ausfuehren", env=_skript_env(ablage, tmp_path))
    assert p.returncode == 0, _ausgabe(p)
    assert _zeilen(ablage, "SELECT name FROM sqlite_master WHERE name='lauf_marke'"), "E2 legt lauf_marke nicht an"
    assert _zeilen(ablage, "SELECT status FROM reparatur_stand WHERE schluessel='e2'") == [{"status": "repariert"}]
    assert _zeilen(ablage, "SELECT * FROM lauf_marke WHERE kennung IN ('kjung','kalt')") == []
    assert _zeilen(ablage, "SELECT id FROM laeufe WHERE body LIKE '%Marke kjung%' OR body LIKE '%Marke kalt%'") == []


def test_beispiel_05b_gehaltene_routinen_sperre_irgendeiner_routine_bricht_ausfuehren_und_zurueck_ab(ablage, sperren, tmp_path):
    """Beispiel 5b (fest): haelt ein Prozess die Routinen-Sperre IRGENDEINER Routine (auch ein Altlauf im Einlass-Warten,
    noch ohne Marke), brechen `--ausfuehren` und `--zurueck` ab ('Lauf <routine> aktiv, spaeter erneut'), nichts geaendert.
    Ohne Bedingung an Marken oder Alter: hier gibt es fuer die gehaltene Routine weder Marke noch Zeile."""
    _beschaedigte_ablage()
    env = _skript_env(ablage, tmp_path)
    vorher = _datei_stand(ablage)
    haelt = sperren.halten("ks_worker_lauf_pakete.lock")
    p = _skript("--ausfuehren", env=env)
    text = _ausgabe(p)
    assert p.returncode != 0, text
    assert "Lauf pakete aktiv" in text and "später erneut" in text, text
    assert _datei_stand(ablage) == vorher
    sperren.loesen(haelt)
    assert _skript("--ausfuehren", env=env).returncode == 0
    repariert = _datei_stand(ablage)
    haelt = sperren.halten("ks_worker_lauf_newsfeed.lock")
    p = _skript("--zurueck", env=env)
    text = _ausgabe(p)
    assert p.returncode != 0, text
    assert "Lauf newsfeed aktiv" in text and "später erneut" in text, text
    assert _datei_stand(ablage) == repariert
    sperren.loesen(haelt)


def test_beispiel_05b_alle_sperren_frei_e2_laeuft_durch_und_haelt_keine_sperre(ablage, sperren, tmp_path):
    """Beispiel 5b (fest), Teil 2: alle Sperren frei -> E2 laeuft durch (auch mit alter Marke ohne Eintrag und Sperrdatei);
    danach ist jede Routinen-Sperre wieder nehmbar (E2 haelt keine Sperre zurueck)."""
    _beschaedigte_ablage()
    _marke("runner", "kaltcode", datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc))
    p = _skript("--ausfuehren", env=_skript_env(ablage, tmp_path))
    assert p.returncode == 0, _ausgabe(p)
    assert _zeilen(ablage, "SELECT status FROM reparatur_stand WHERE schluessel='e2'") == [{"status": "repariert"}]
    for routine in ("runner", "pakete", "newsfeed", "go-nachpruefung"):
        sperren.loesen(sperren.halten("ks_worker_lauf_%s.lock" % routine))


def test_beispiel_05c_start_waehrend_transaktion_wird_nicht_abgelehnt_und_bekommt_keinen_ausfall(ablage):
    """Beispiel 5c (R5): ein Start, der beginnt, waehrend die Schreib-Transaktion gehalten wird, wartet, schreibt nach dem
    Commit Marke und Ergebnis; der Nachtrag legt fuer ihn keinen Ausfall an. (Haltende Seite hier: eine Transaktion des Tests.)"""
    import threading
    import time as zeit
    _e2_repariert()
    ergebnis = {}

    def lauf():
        kennung = worker_start.start_marke_schreiben("runner")
        worker_ablage.lauf_schreiben("runner", "bericht", "ok", None, False, kennung=kennung)
        ergebnis["kennung"] = kennung
        return 0

    def start():
        try:
            ergebnis["rc"] = worker_start._echt_start("runner", lauf, ausgabe=lambda *a, **k: None, mit_einlass=False)
        except BaseException as exc:                              # noqa: BLE001
            ergebnis["fehler"] = repr(exc)

    halter = threading.Thread(target=start)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("SELECT 1")                                    # Transaktion (BEGIN IMMEDIATE) steht
        halter.start()
        zeit.sleep(1.5)
        assert "kennung" not in ergebnis, "der Start hat trotz gehaltener Transaktion geschrieben"
    halter.join(timeout=60)
    assert "fehler" not in ergebnis, ergebnis
    assert ergebnis.get("rc") == 0, ergebnis                      # nicht abgelehnt
    kennung = ergebnis["kennung"]
    assert [z["kennung"] for z in _zeilen(ablage, "SELECT kennung FROM starts WHERE routine='runner'")] == [kennung]
    assert _lauf_marke(ablage, kennung)["quelle"] == "ergebnis"
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    assert [z for z in _ausfaelle(ablage, kennung) if "AUSFALL" in z["body"]] == []


def test_beispiel_06_nach_der_reparatur_keine_zeile_gestartet_kein_ergebnis(ablage, tmp_path):
    _beschaedigte_ablage()
    p = _skript("--ausfuehren", env=_skript_env(ablage, tmp_path))
    assert p.returncode == 0, _ausgabe(p)
    import io
    from contextlib import redirect_stdout
    puffer = io.StringIO()
    with redirect_stdout(puffer):
        rc = worker_tafel.main(["lage"], jetzt=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
    zeilen = puffer.getvalue().splitlines()
    assert rc == 0, puffer.getvalue()
    for routine in ("pakete", "neuerungen", "langfuse-sicherung", "go-nachpruefung"):
        eigene = [z for z in zeilen if z.startswith(routine + " ·")]
        assert eigene, (routine, puffer.getvalue())
        assert not any("gestartet, kein Ergebnis" in z for z in eigene), eigene
    assert any(z.startswith("pakete · letzter Lauf 2026-12-14") for z in zeilen), puffer.getvalue()


def test_beispiel_07_zurueck_stellt_alt_werte_her_ohne_zu_loeschen(ablage, tmp_path):
    _beschaedigte_ablage()
    env = _skript_env(ablage, tmp_path)
    assert _skript("--ausfuehren", env=env).returncode == 0
    kopien = sorted(ablage.glob("worker.sqlite.vor-5115-*"))
    assert len(kopien) == 1
    neu_ts = datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc)
    _lauf_zeile("runner", neu_ts, body="runner · Lauf nach der Reparatur", id=1200)      # neue Zeile, id > 1150
    neue_zeile = _zeilen(ablage, "SELECT * FROM laeufe WHERE id=1200")
    assert len(neue_zeile) == 1
    p = _skript("--zurueck", env=env)
    assert p.returncode == 0, _ausgabe(p)
    assert _zeilen(ablage, "SELECT * FROM laeufe WHERE id=1200") == neue_zeile, "--zurueck hat die neue Zeile veraendert"
    kopie = sqlite3.connect(kopien[0].as_uri() + "?mode=ro", uri=True)
    kopie.row_factory = sqlite3.Row
    try:
        alt = {r["id"]: (r["routine"], r["gestartet"], r["beendet"])
               for r in kopie.execute("SELECT id, routine, gestartet, beendet FROM laeufe")}
    finally:
        kopie.close()
    beruehrt = [z["id"] for z in _zeilen(ablage, "SELECT id FROM reparatur_5115")]
    assert beruehrt, "reparatur_5115 ist leer oder fehlt"
    jetzt = {z["id"]: (z["routine"], z["gestartet"], z["beendet"])
             for z in _zeilen(ablage, "SELECT id, routine, gestartet, beendet FROM laeufe")}
    abweichungen = [i for i in beruehrt if i in alt and jetzt.get(i) != alt[i]]
    assert abweichungen == []
    assert set(alt) <= set(jetzt), "eine Zeile der Kopie fehlt in laeufe (geloescht)"
    stand = _zeilen(ablage, "SELECT status FROM reparatur_stand WHERE schluessel='e2'")
    assert stand and stand[0]["status"] == "zurueckgenommen"


def test_beispiel_19_messgroesse_null_und_zuordnungen_je_quelle(ablage, sperren, tmp_path):
    _beschaedigte_ablage()
    # Gruppe mit mehr Marken als Zeilen (Lage unbestimmt): pr-tag 12-08, zwei Marken, eine Zeile -> geschaetzt
    _lauf_zeile("andere", datetime(2026, 12, 1, 9, tzinfo=timezone.utc), body="pr-tag · Lauf 2026-12-08 · ok", id=11)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE laeufe SET lauf_datum='2026-12-08' WHERE id=11")
    _marke("pr-tag", "kpr1", datetime(2026, 12, 8, 6, 0, 0, 100, tzinfo=timezone.utc))
    _marke("pr-tag", "kpr2", datetime(2026, 12, 8, 6, 10, 0, 200, tzinfo=timezone.utc))
    _marke("wackler", "khalt", datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc))      # R5: Markensperre waehrend E2 gehalten
    haelt = sperren.halten("ks_worker_marke_khalt.lock")
    p = _skript("--ausfuehren", env=_skript_env(ablage, tmp_path))
    assert p.returncode == 0, _ausgabe(p)
    assert _lauf_marke(ablage, "khalt") is None, "E2 darf fuer eine gehaltene Marke nichts anlegen"
    sperren.loesen(haelt)                                                                 # der Lauf ist inzwischen tot
    _marke("runner", "knach1", datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc))   # Start nach E2, tot, ohne Ergebnis
    _nachtragen()
    grenze = _utc(_jetzt() - timedelta(minutes=LAUF_FRIST_MIN))
    offen = _zeilen(ablage,
                    "SELECT COUNT(*) AS n FROM starts s WHERE s.gestartet < ? AND NOT EXISTS ("
                    "SELECT 1 FROM lauf_marke m WHERE m.kennung = s.kennung AND m.lauf_id IS NOT NULL)", grenze)
    assert offen == [{"n": 0}], offen
    quellen = {z["quelle"]: z["n"] for z in _zeilen(
        ablage, "SELECT quelle, COUNT(*) AS n FROM lauf_marke GROUP BY quelle")}
    assert quellen.get("alt:e2") == 3, quellen          # kx, ko und die letzte Marke der unbestimmten pr-tag-Gruppe
    assert quellen.get("zuordnung:e2", 0) >= 1, quellen
    assert quellen.get("ausfall", 0) == 2, quellen      # knach1 und die von E2 ausgelassene Marke khalt (Nachtrag dieses Laufs)
    assert "kind tot" in _ausfaelle(ablage, "khalt")[0]["body"]
    geschaetzt = {q: n for q, n in quellen.items() if "geschaetzt" in q}
    assert geschaetzt.get("zuordnung:e2:geschaetzt", 0) >= 1, quellen    # geschaetzt getrennt von den sicheren Quellen
    sicher = {q: n for q, n in quellen.items() if q in ("zuordnung:e2", "zuordnung:e2:spanne", "ergebnis")}
    assert sicher.get("zuordnung:e2", 0) >= 1 and not set(sicher) & set(geschaetzt), (sicher, geschaetzt)
    alt_zeilen = _zeilen(ablage, "SELECT body FROM laeufe WHERE body LIKE '%ergebnis ausgeblieben (nachtrag 5115, alt)%'")
    assert len(alt_zeilen) == 3, alt_zeilen
    assert sum(" · zuordnung geschaetzt" in z["body"] for z in alt_zeilen) == 1, alt_zeilen
    assert not any(" · zuordnung geschaetzt" in z["body"] for z in alt_zeilen if "Marke kx" in z["body"] or "Marke ko" in z["body"])


def test_beispiel_21_bestandslauf_mit_67_minuten_abstand_wird_per_spanne_zugeordnet(ablage, tmp_path):
    _lauf_zeile("go-nachpruefung", datetime(2026, 12, 20, 2, 43, 18, tzinfo=timezone.utc), art="fehler",
                body="go-nachpruefung · Lauf 2026-12-20 · Exit 1", id=1188)
    _marke("go-nachpruefung", "kgo", datetime(2026, 12, 20, 1, 36, 15, tzinfo=timezone.utc))
    _marke("orte-raeumen", "kor", datetime(2026, 12, 20, 4, 31, 8, tzinfo=timezone.utc))
    p = _skript(env=_skript_env(ablage, tmp_path))
    text = _ausgabe(p)
    assert p.returncode == 0, text
    zeilen = text.splitlines()
    assert any("go-nachpruefung" in z and "zuordnung:e2:spanne" in z for z in zeilen), text
    ausgeblieben = [z for z in zeilen if "ergebnis ausgeblieben" in z]
    assert len(ausgeblieben) == 1 and "orte-raeumen" in ausgeblieben[0], ausgeblieben
    assert not any("go-nachpruefung" in z for z in ausgeblieben)


def test_beispiel_21_marke_16_ms_nach_gestartet_wird_zugeordnet(ablage, tmp_path):
    t0 = datetime(2026, 12, 20, 3, 0, 0, tzinfo=timezone.utc)
    _lauf_zeile("pakete", t0, body="pakete · Lauf 2026-12-20 · ok", id=1190)
    _marke("pakete", "kp16", t0 + timedelta(milliseconds=16))
    p = _skript(env=_skript_env(ablage, tmp_path))
    text = _ausgabe(p)
    assert p.returncode == 0, text
    zeilen = text.splitlines()
    assert any("Marke kp16" in z and "Zeile 1190" in z and "zuordnung:e2:spanne" in z for z in zeilen), text
    assert not any("Marke kp16" in z and "ergebnis ausgeblieben" in z for z in zeilen), text


def test_beispiel_21_bei_zwei_kandidaten_gewinnt_die_naechstgelegene_marke(ablage, tmp_path):
    t0 = datetime(2026, 12, 20, 3, 30, 0, tzinfo=timezone.utc)
    _lauf_zeile("neuerungen", t0, body="neuerungen · Lauf 2026-12-20 · ok", id=1191)
    _marke("neuerungen", "knah", t0 + timedelta(milliseconds=16))
    _marke("neuerungen", "kfern", t0 - timedelta(minutes=10))
    p = _skript(env=_skript_env(ablage, tmp_path))
    text = _ausgabe(p)
    assert p.returncode == 0, text
    zeilen = text.splitlines()
    assert any("Marke knah" in z and "Zeile 1191" in z and "zuordnung:e2:geschaetzt" in z for z in zeilen), text
    assert not any("Marke kfern" in z and "Zeile 1191" in z for z in zeilen), text
    assert any("Marke kfern" in z and "ergebnis ausgeblieben" in z for z in zeilen), text


# --------------------------------------------------------------------------- E4: Beispiele 8-18, 20

def test_beispiel_08_nachtrag_schreibt_genau_eine_zeile_kind_tot(ablage):
    _e2_repariert()
    _marke("runner", "k8", ALT)
    _nachtragen()
    zeilen = _ausfaelle(ablage, "k8")
    assert len(zeilen) == 1, zeilen
    assert "AUSFALL · runner · kind tot" in zeilen[0]["body"]
    assert zeilen[0]["gestartet"] == _utc(ALT)
    marke = _lauf_marke(ablage, "k8")
    assert marke and marke["lauf_id"] == zeilen[0]["id"]
    _nachtragen()
    assert len(_ausfaelle(ablage, "k8")) == 1


def test_beispiel_08_ohne_e2_schreibt_der_nachtrag_nichts_und_meldet_laut(ablage, capsys):
    worker_ablage.start_schreiben("runner", gestartet=ALT, kennung="k8b")
    ergebnis = _nachtragen()
    laut = capsys.readouterr()
    assert "Nachtrag wartet auf E2" in (laut.out + laut.err + repr(ergebnis))
    assert _ausfaelle(ablage, "k8b") == []


def test_beispiel_08_zurueck_nach_vorabpruefung_laesst_nachtrag_nichts_schreiben(ablage, monkeypatch, capsys):
    """Beispiel 8 (R5): setzt ein --zurueck den Stand erst NACH der Vorab-Pruefung auf `zurueckgenommen`, schreibt der
    Nachtrag nichts und meldet 'Nachtrag wartet auf E2' (Pruefung in der Schreib-Transaktion).
    Annahme: `worker_ablage.sperre_nehmen` liegt zwischen Vorab-Pruefung und Schreiben (Stand des Codes); der Test setzt dort ein."""
    _e2_repariert()
    _marke("runner", "k8z", ALT)
    echt = worker_ablage.sperre_nehmen

    def sperre_nach_zurueck(*a, **k):
        with worker_ablage._verbindung(schreiben=True) as db:
            db.execute("UPDATE reparatur_stand SET status='zurueckgenommen' WHERE schluessel='e2'")
        return echt(*a, **k)

    monkeypatch.setattr(worker_ablage, "sperre_nehmen", sperre_nach_zurueck)
    ergebnis = _nachtragen()
    laut = capsys.readouterr()
    assert _ausfaelle(ablage, "k8z") == []
    assert "Nachtrag wartet auf E2" in (laut.out + laut.err + repr(ergebnis))


def test_beispiel_09_nachtrag_trifft_toten_start_nicht_den_lebenden(ablage, sperren):
    _e2_repariert()
    _marke("runner", "k9a", ALT)
    _marke("runner", "k9b", _jetzt())                 # K2 vor Ablauf der Frist
    sperren.halten("ks_worker_lauf_runner.lock")
    sperren.halten("ks_worker_marke_k9b.lock")
    _nachtragen()
    tot = _ausfaelle(ablage, "k9a")
    assert len(tot) == 1 and "kind tot" in tot[0]["body"]
    assert _ausfaelle(ablage, "k9b") == []            # vor Ablauf der Frist nichts
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), "k9b"))
    _nachtragen()                                     # K2 jetzt ueber der Frist, nur die Markensperre unterscheidet
    lebt = _ausfaelle(ablage, "k9b")
    assert len(lebt) == 1 and "laeuft noch ueber frist" in lebt[0]["body"]
    assert not any("kind tot" in z["body"] for z in lebt)
    assert len(_ausfaelle(ablage, "k9a")) == 1


def test_beispiel_10_ueber_frist_eine_zeile_ergebnis_gewinnt(ablage, sperren):
    _e2_repariert()
    _marke("langfuse-preise", "k10", ALT)
    sperren.halten("ks_worker_marke_k10.lock")
    _nachtragen()
    zeilen = _ausfaelle(ablage, "k10")
    assert len(zeilen) == 1 and "AUSFALL · langfuse-preise · laeuft noch ueber frist" in zeilen[0]["body"]
    assert _lauf_marke(ablage, "k10")["quelle"] == "ueber_frist"
    _nachtragen()
    nochmal = _ausfaelle(ablage, "k10")
    assert len(nochmal) == 1 and nochmal[0]["body"] == zeilen[0]["body"]
    neu = worker_ablage.lauf_schreiben("langfuse-preise", "bericht", "ok", None, False, kennung="k10")
    marke = _lauf_marke(ablage, "k10")
    assert marke["quelle"] == "ergebnis" and marke["lauf_id"] == neu and marke["ersetzt_lauf_id"] == zeilen[0]["id"]
    assert _ausfaelle(ablage, "k10")[0]["body"].endswith("überholt durch Lauf %d" % neu)


def test_beispiel_10_stirbt_der_lauf_ergaenzt_derselbe_eintrag_kind_tot(ablage, sperren):
    _e2_repariert()
    _marke("langfuse-preise", "k10b", ALT)
    fh = sperren.halten("ks_worker_marke_k10b.lock")
    _nachtragen()
    erste = _ausfaelle(ablage, "k10b")
    assert len(erste) == 1
    sperren.loesen(fh)
    _nachtragen()
    danach = _ausfaelle(ablage, "k10b")
    assert len(danach) == 1 and danach[0]["id"] == erste[0]["id"]
    assert "danach: kind tot" in danach[0]["body"]
    assert _lauf_marke(ablage, "k10b")["quelle"] == "ausfall"


def _eltern_weg(ablage, tmp_path, monkeypatch, routine, kind_code):
    """Faehrt `_abgekoppelt_starten` selbst; nur das Kind ist ein harmloser Ersatz (`kind_code`). Rueckgabe:
    (Kennung aus der Umgebung des Kindes, Prozess, Log-Ordner)."""
    logs = tmp_path / "worker_laeufe"
    monkeypatch.setattr(worker_start, "_log_ordner", lambda: logs)
    gesehen = {}
    popen_patch = pytest.MonkeyPatch()  # eigener Patch, damit der Ersatz den echten Popen ohne Alias aufrufen kann

    def ersatz(argv, **kw):
        popen_patch.undo()  # ab hier ist `subprocess.Popen` wieder der echte (Einmal-Ersatz: ein Start je Weg)
        gesehen["env"] = dict(kw.get("env") or {})
        gesehen["argv"] = list(argv)
        kw = dict(kw)
        flags = kw.pop("creationflags", 0)  # unveraendert durchgereicht (| CREATE_NO_WINDOW, im Kind schon gesetzt)
        p = subprocess.Popen([sys.executable, "-c", kind_code], **kw, creationflags=flags_verborgen(flags))
        gesehen["prozess"] = p
        return p

    popen_patch.setattr(worker_start.subprocess, "Popen", ersatz)
    try:
        worker_start._abgekoppelt_starten(routine, ausgabe=lambda *a, **k: None)
    finally:
        popen_patch.undo()
    gesehen["prozess"].wait(timeout=60)
    return gesehen, logs


def test_beispiel_11_abgekoppeltes_kind_stirbt_warten_zweimal_ein_ausfall(ablage, tmp_path, monkeypatch):
    _e2_repariert()
    gesehen, logs = _eltern_weg(ablage, tmp_path, monkeypatch, "newsfeed", "import time; time.sleep(2)")
    kennung = gesehen["env"].get("KS_LAUF_KENNUNG")
    assert kennung, "der Eltern-Weg gibt dem Kind keine KS_LAUF_KENNUNG mit"
    assert [z["kennung"] for z in _zeilen(ablage, "SELECT kennung FROM starts WHERE routine='newsfeed'")] == [kennung]
    seite = list(logs.glob("newsfeed_*.pid.json"))
    assert len(seite) == 1 and json.loads(seite[0].read_text(encoding="utf-8")).get("kennung") == kennung
    stumm = lambda *a, **k: None  # noqa: E731
    worker_start.warten("newsfeed", ausgabe=stumm)
    worker_start.warten("newsfeed", ausgabe=stumm)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    zeilen = _ausfaelle(ablage, kennung)
    assert len(zeilen) == 1, zeilen
    assert "kind tot" in zeilen[0]["body"] and list(logs.glob("newsfeed_*.log"))[0].name in zeilen[0]["body"]


def test_beispiel_12_gekapselter_lauf_traegt_kennung_und_ergebnis(ablage):
    _e2_repariert()
    kennung = "k12"
    assert worker_tafel.main(["start-eintragen", "go-nachpruefung", "--kennung", kennung], jetzt=ALT) == 0
    assert worker_tafel.main(["lauf-eintragen", "go-nachpruefung", "--exit", "0", "--text=ok",
                              "--kennung", kennung], jetzt=ALT + timedelta(minutes=5)) == 0
    assert [z["kennung"] for z in _zeilen(ablage, "SELECT kennung FROM starts WHERE kennung=?", kennung)] == [kennung]
    assert _lauf_marke(ablage, kennung)["quelle"] == "ergebnis"
    _nachtragen()
    assert _ausfaelle(ablage, kennung) == []


def test_beispiel_12_gekapselt_fehler_traegt_kennung_und_ergebnis(ablage, capsys):
    _e2_repariert()
    kennung = "k12f"
    assert worker_tafel.main(["start-eintragen", "go-nachpruefung", "--kennung", kennung], jetzt=ALT) == 0
    aussen = worker_start.Aussen(worker_start._repo())
    worker_start._gekapselt_fehler(aussen, "go-nachpruefung", RuntimeError("boom"), ALT, kennung=kennung)
    marke = _lauf_marke(ablage, kennung)
    assert marke["quelle"] == "ergebnis"
    zeile = _zeilen(ablage, "SELECT art FROM laeufe WHERE id=?", marke["lauf_id"])
    assert zeile == [{"art": "fehler"}]
    _nachtragen()
    assert [z for z in _ausfaelle(ablage, kennung) if "AUSFALL" in z["body"]] == []


def test_beispiel_13_lage_lesen_waehlt_juengsten_lauf_nach_gestartet(ablage):
    zehn = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    _lauf_zeile("pakete", zehn + timedelta(minutes=10), art="bericht", body="pakete · Lauf Erfolg")
    _lauf_zeile("pakete", zehn, art="fehler", body="AUSFALL · pakete · kind tot · Marke k13")   # hoehere id
    lauf = [z for z in worker_ablage.lage_lesen()["laeufe"] if z["routine"] == "pakete"]
    assert len(lauf) == 1
    assert lauf[0]["gestartet"] == _utc(zehn + timedelta(minutes=10)) and lauf[0]["art"] == "bericht"
    import io
    from contextlib import redirect_stdout
    puffer = io.StringIO()
    with redirect_stdout(puffer):
        worker_tafel.main(["lage"], jetzt=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
    zeile = [z for z in puffer.getvalue().splitlines() if z.startswith("pakete ·")]
    assert zeile and "letzter Lauf" in zeile[0]
    assert worker_tafel.zeit_text(zehn + timedelta(minutes=10)) in zeile[0], zeile


def test_beispiel_14_gestoerte_sperre_nachweis_gestoert_ohne_todesbehauptung(ablage):
    """Zustand nach gestoerter Markensperre wie im Plan E4 (b): `lauf_marke(K, NULL, 'ohne_sperre')`. Wer die
    Markensperre nimmt, legt der Plan nicht auf eine Funktion fest; hier wird nur das benannte Ergebnis geprueft."""
    _e2_repariert()
    kennung = "k14"
    worker_ablage.start_schreiben("runner", kennung=kennung)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS lauf_marke(kennung TEXT PRIMARY KEY, lauf_id INTEGER, "
                   "quelle TEXT, ersetzt_lauf_id INTEGER)")
        db.execute("INSERT INTO lauf_marke(kennung, lauf_id, quelle) VALUES(?, NULL, 'ohne_sperre')", (kennung,))
    _nachtragen()
    assert _ausfaelle(ablage, kennung) == []                       # vor Ablauf der Frist nichts
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    zeilen = _ausfaelle(ablage, kennung)
    assert len(zeilen) == 1
    assert "AUSFALL · runner · nachweis gestoert, ergebnis ausgeblieben" in zeilen[0]["body"]
    assert "kind tot" not in zeilen[0]["body"]
    assert _lauf_marke(ablage, kennung)["quelle"] == "ausfall_ungeprueft"
    _nachtragen()
    assert len(_ausfaelle(ablage, kennung)) == 1
    neu = worker_ablage.lauf_schreiben("runner", "bericht", "ok", None, False, kennung=kennung)
    marke = _lauf_marke(ablage, kennung)
    assert marke["quelle"] == "ergebnis" and marke["ersetzt_lauf_id"] == zeilen[0]["id"]
    assert _ausfaelle(ablage, kennung)[0]["body"].endswith("überholt durch Lauf %d" % neu)


def test_beispiel_14_offener_ohne_sperre_eintrag_hindert_e2_nicht(ablage, tmp_path):
    """Beispiel 14 (R12): E2 laeuft durch und legt fuer die Marke keine `alt:e2`-Zeile an; der offene `ohne_sperre`-Eintrag
    bleibt Sache des Nachtrags (Zustand 'nachweis gestoert'); das echte Ergebnis ersetzt diese Zeile."""
    _beschaedigte_ablage()
    kennung = "k14e2"
    _marke("wackler", kennung, datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc))
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS lauf_marke(kennung TEXT PRIMARY KEY, lauf_id INTEGER, "
                   "quelle TEXT, ersetzt_lauf_id INTEGER)")
        db.execute("INSERT INTO lauf_marke(kennung, lauf_id, quelle) VALUES(?, NULL, 'ohne_sperre')", (kennung,))
    p = _skript("--ausfuehren", env=_skript_env(ablage, tmp_path))
    assert p.returncode == 0, _ausgabe(p)
    marke = _lauf_marke(ablage, kennung)
    assert marke["quelle"] == "ohne_sperre" and marke["lauf_id"] is None, marke      # nicht alt:e2
    assert _ausfaelle(ablage, kennung) == []
    _nachtragen()
    zeilen = _ausfaelle(ablage, kennung)
    assert len(zeilen) == 1 and "AUSFALL · wackler · nachweis gestoert, ergebnis ausgeblieben" in zeilen[0]["body"]
    assert _lauf_marke(ablage, kennung)["quelle"] == "ausfall_ungeprueft"
    neu = worker_ablage.lauf_schreiben("wackler", "bericht", "ok", None, False, kennung=kennung)
    marke = _lauf_marke(ablage, kennung)
    assert marke["quelle"] == "ergebnis" and marke["lauf_id"] == neu and marke["ersetzt_lauf_id"] == zeilen[0]["id"], marke
    assert _ausfaelle(ablage, kennung)[0]["body"].endswith("überholt durch Lauf %d" % neu)


def test_beispiel_15_hand_marke_zuordnung_und_ausfall(ablage, capsys):
    _e2_repariert()
    assert worker_tafel.main(["start-eintragen", "pakete"], jetzt=ALT) == 0
    kennung = re.search(r"Kennung (\w+)", capsys.readouterr().out).group(1)
    assert _lauf_marke(ablage, kennung)["quelle"] == "hand"
    assert worker_tafel.main(["lauf-eintragen", "pakete", "--exit", "0", "--text=ok"],
                             jetzt=ALT + timedelta(minutes=3)) == 0
    marke = _lauf_marke(ablage, kennung)
    assert marke["lauf_id"] is not None
    _nachtragen()
    assert _ausfaelle(ablage, kennung) == []
    # zweite Hand-Marke ohne Ergebnis: genau eine Ausfall-Zeile nach der Frist
    assert worker_tafel.main(["start-eintragen", "neuerungen"], jetzt=ALT + timedelta(hours=1)) == 0
    k2 = re.search(r"Kennung (\w+)", capsys.readouterr().out).group(1)
    _nachtragen()
    zeilen = _ausfaelle(ablage, k2)
    assert len(zeilen) == 1
    assert "AUSFALL · neuerungen · hand-marke, ergebnis ausgeblieben" in zeilen[0]["body"]


@pytest.mark.parametrize("stunden, zugeordnet", [(23, True), (25, False)])
def test_beispiel_15_hand_ergebnis_nach_ausfall_nur_innerhalb_24_stunden_zugeordnet(ablage, capsys, stunden, zugeordnet):
    _e2_repariert()
    assert worker_tafel.main(["start-eintragen", "pakete"], jetzt=ALT) == 0
    kennung = re.search(r"Kennung (\w+)", capsys.readouterr().out).group(1)
    _nachtragen()
    ausfall = _ausfaelle(ablage, kennung)
    assert len(ausfall) == 1 and "hand-marke, ergebnis ausgeblieben" in ausfall[0]["body"]
    assert worker_tafel.main(["lauf-eintragen", "pakete", "--exit", "0", "--text=ok"],
                             jetzt=ALT + timedelta(hours=stunden)) == 0
    marke = _lauf_marke(ablage, kennung)
    neu = _zeilen(ablage, "SELECT id FROM laeufe WHERE routine='pakete' AND art='bericht' ORDER BY id DESC LIMIT 1")
    assert neu and neu[0]["id"] > ausfall[0]["id"]
    if zugeordnet:
        assert marke["quelle"] == "ergebnis" and marke["lauf_id"] == neu[0]["id"]
        assert marke["ersetzt_lauf_id"] == ausfall[0]["id"]
    else:
        assert marke["quelle"] != "ergebnis" and marke["lauf_id"] == ausfall[0]["id"], marke
        assert _ausfaelle(ablage, kennung)[0]["body"] == ausfall[0]["body"]        # alte Ausfall-Zeile unveraendert


def test_beispiel_16_ergebnis_nach_ausfall_ersetzt_ohne_zu_loeschen(ablage):
    _e2_repariert()
    _marke("runner", "k16", ALT)
    _nachtragen()
    ausfall = _ausfaelle(ablage, "k16")
    assert len(ausfall) == 1
    neu = worker_ablage.lauf_schreiben("runner", "bericht", "ok", None, False, kennung="k16")
    marke = _lauf_marke(ablage, "k16")
    assert marke["quelle"] == "ergebnis" and marke["ersetzt_lauf_id"] == ausfall[0]["id"]
    assert _ausfaelle(ablage, "k16")[0]["body"].endswith("überholt durch Lauf %d" % neu)
    ids = {z["id"] for z in _zeilen(ablage, "SELECT id FROM laeufe")}
    assert {ausfall[0]["id"], neu} <= ids


def test_beispiel_17_abgekoppelt_kindstart_scheitert_sofort_ein_ausfall(ablage, tmp_path, monkeypatch):
    _e2_repariert()
    monkeypatch.setattr(worker_start, "_log_ordner", lambda: tmp_path / "worker_laeufe")

    def kein_start(*a, **k):
        raise OSError("kein Start")

    monkeypatch.setattr(worker_start.subprocess, "Popen", kein_start)
    worker_start._abgekoppelt_starten("newsfeed", ausgabe=lambda *a, **k: None)
    zeilen = [z for z in _zeilen(ablage, "SELECT * FROM laeufe WHERE art='fehler'")
              if "AUSFALL · newsfeed · abgekoppelter start fehlgeschlagen · Marke " in z["body"]]
    assert len(zeilen) == 1, zeilen
    kennung = zeilen[0]["body"].rsplit("Marke ", 1)[1].split()[0]
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    assert len(_ausfaelle(ablage, kennung)) == 1


def test_beispiel_17_kind_stirbt_vor_erster_zeile_nach_frist_ein_ausfall(ablage, tmp_path, monkeypatch):
    _e2_repariert()
    gesehen, _logs = _eltern_weg(ablage, tmp_path, monkeypatch, "newsfeed", "import sys; sys.exit(1)")
    kennung = gesehen["env"].get("KS_LAUF_KENNUNG")
    assert kennung and gesehen["env"].get("KS_LAUF_MARKE_STEHT") == "1"
    assert [z["kennung"] for z in _zeilen(ablage, "SELECT kennung FROM starts WHERE routine='newsfeed'")] == [kennung]
    _nachtragen()
    assert _ausfaelle(ablage, kennung) == []                          # Frist nicht abgelaufen
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    _nachtragen()
    zeilen = _ausfaelle(ablage, kennung)
    assert len(zeilen) == 1 and "AUSFALL · newsfeed · kind tot" in zeilen[0]["body"]


def test_beispiel_17_kind_abgelehnt_wegen_routinen_sperre_sofort_eine_zeile(ablage, sperren, monkeypatch):
    _e2_repariert()
    kennung = "k17c"
    _marke("newsfeed", kennung, _jetzt())
    monkeypatch.setenv("KS_LAUF_KENNUNG", kennung)
    monkeypatch.setenv("KS_LAUF_MARKE_STEHT", "1")
    sperren.halten("ks_worker_lauf_newsfeed.lock")
    worker_start._echt_start("newsfeed", lambda: 0, ausgabe=lambda *a, **k: None, mit_einlass=False)
    zeilen = _ausfaelle(ablage, kennung)
    assert len(zeilen) == 1 and "AUSFALL · newsfeed · abgelehnt: routine belegt" in zeilen[0]["body"], zeilen
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("UPDATE starts SET gestartet=? WHERE kennung=?", (_utc(ALT), kennung))
    _nachtragen()
    nachher = _ausfaelle(ablage, kennung)
    assert len(nachher) == 1 and "kind tot" not in nachher[0]["body"]
    # R5: die Ablehnung ist weder Lauf noch Start fuer die Tafel, aber ein frueherer Fehler (auch ohne anderen Lauf der Routine)
    lage = worker_ablage.lage_lesen()
    assert [z for z in lage["laeufe"] if z["routine"] == "newsfeed"] == [], lage["laeufe"]
    assert kennung not in [s["kennung"] for s in lage.get("starts", [])], lage.get("starts")
    frueher = worker_ablage.fruehere_fehler(_jetzt() - timedelta(days=2))
    assert any(z["routine"] == "newsfeed" and "abgelehnt: routine belegt" in z["body"] for z in frueher), frueher


_NACHTRAG_KIND = """
import os, sys, time
sys.path.insert(0, os.environ["KS_TEST_SCRIPTS"])
import worker_ablage
tor = os.environ["KS_TEST_TOR"]
offen = time.time() + 60
while not os.path.exists(tor) and time.time() < offen:
    time.sleep(0.01)
print("MELDUNG", repr(worker_ablage.ausfaelle_nachtragen()))
"""


def _nachtrag_kinder(tmp_path, ablage, anzahl):
    tor = tmp_path / ("tor%d" % len(list(tmp_path.glob("tor*"))))
    skript = tmp_path / "nachtrag_kind.py"
    skript.write_text(_NACHTRAG_KIND, encoding="utf-8")
    env = _kind_env(tmp_path, KS_ABLAGE_ORDNER=ablage, KS_TEST_TOR=tor)
    kinder = [subprocess.Popen([sys.executable, str(skript)], env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, **verborgen_kwargs())
              for _ in range(anzahl)]
    tor.write_text("los", encoding="utf-8")
    ausgaben = [k.communicate(timeout=240)[0] for k in kinder]
    assert [k.returncode for k in kinder] == [0] * anzahl, ausgaben
    return ausgaben


def test_beispiel_18_gleichzeitige_nachtraege_eine_zeile_lebender_lauf_nie_tot(ablage, sperren, tmp_path):
    """Echte Ueberlappung: Phase 1 haelt Prozess A (hier der Test) die Nachtrag-Sperre nachweislich, waehrend ein
    zweiter Prozess B seinen Nachtrag startet; B muss `belegt` erkennen, ueberspringen und nichts schreiben.
    Phase 2: zwei Prozesse gleichzeitig ueber ein Tor; insgesamt genau eine Ausfall-Zeile je Marke."""
    _e2_repariert()
    _marke("runner", "k18tot", ALT)
    _marke("langfuse-preise", "k18lebt", ALT)
    sperren.halten("ks_worker_marke_k18lebt.lock")                    # L lebt: Sperre seiner Marke gehalten
    nachtragslock = sperren.halten("ks_worker_nachtrag.lock")         # A ist mitten im Nachtrag
    b = _nachtrag_kinder(tmp_path, ablage, 1)[0]
    assert "MELDUNG" in b and ("bersprungen" in b or "belegt" in b), b
    assert _ausfaelle(ablage, "k18tot") == [] and _ausfaelle(ablage, "k18lebt") == [], "B hat trotz belegter Sperre geschrieben"
    sperren.loesen(nachtragslock)
    _nachtrag_kinder(tmp_path, ablage, 2)
    tot = _ausfaelle(ablage, "k18tot")
    assert len(tot) == 1 and "kind tot" in tot[0]["body"], tot
    lebt = _ausfaelle(ablage, "k18lebt")
    assert len(lebt) == 1 and "laeuft noch ueber frist" in lebt[0]["body"], lebt
    assert "kind tot" not in lebt[0]["body"]
    assert (ablage / "worker_start_sperren" / "ks_worker_marke_k18tot.lock").exists()
    assert (ablage / "worker_start_sperren" / "ks_worker_marke_k18lebt.lock").exists()


def test_beispiel_20_fruehere_ausfaelle_sichtbar_ueberholte_und_alt_nicht(ablage, capsys):
    jetzt = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    zehn = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS lauf_marke(kennung TEXT PRIMARY KEY, lauf_id INTEGER, "
                   "quelle TEXT, ersetzt_lauf_id INTEGER)")
    # pakete: Ausfall 10:00, danach Erfolg 10:10 -> Ausfall bleibt als frueherer Fehler sichtbar
    _lauf_zeile("pakete", zehn, art="fehler", body="AUSFALL · pakete · kind tot · Marke k20a", id=2001)
    _lauf_zeile("pakete", zehn + timedelta(minutes=10), art="bericht", body="pakete · Lauf ok", id=2002)
    # neuerungen: ueberholter Ausfall (ersetzt_lauf_id zeigt auf ihn) -> nicht sichtbar
    _lauf_zeile("neuerungen", zehn, art="fehler", body="AUSFALL · neuerungen · kind tot · Marke k20b", id=2003)
    _lauf_zeile("neuerungen", zehn + timedelta(minutes=10), art="bericht", body="neuerungen · Lauf ok", id=2004)
    # langfuse-sicherung: Alt-Zeile aus E2 -> nicht sichtbar
    _lauf_zeile("langfuse-sicherung", zehn, art="fehler",
                body="AUSFALL · langfuse-sicherung · ergebnis ausgeblieben (nachtrag 5115, alt) · Marke k20c", id=2005)
    _lauf_zeile("langfuse-sicherung", zehn + timedelta(minutes=10), art="bericht", body="Lauf ok", id=2006)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.executemany("INSERT INTO lauf_marke(kennung, lauf_id, quelle, ersetzt_lauf_id) VALUES(?,?,?,?)", [
            ("k20a", 2001, "ausfall", None),
            ("k20b", 2004, "ergebnis", 2003),
            ("k20c", 2005, "alt:e2", None),
        ])
    # R5: eine `abgelehnt`-Zeile (11:00) nach einem Erfolg (10:10) ist nicht "letzter Lauf", wohl aber FRUEHERER FEHLER
    _lauf_zeile("langfuse-preise", zehn + timedelta(minutes=10), art="bericht", body="langfuse-preise · Lauf ok", id=2007)
    _lauf_zeile("langfuse-preise", zehn + timedelta(hours=1), art="fehler",
                body="AUSFALL · langfuse-preise · abgelehnt: routine belegt · Marke k20d", id=2008)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO lauf_marke(kennung, lauf_id, quelle, ersetzt_lauf_id) VALUES(?,?,?,?)",
                   ("k20d", 2008, "abgelehnt", None))
    assert worker_tafel.main(["lage", "--kurz"], jetzt=jetzt) == 0
    text = capsys.readouterr().out
    zehn_text = worker_tafel.zeit_text(zehn)
    zehn_zehn = worker_tafel.zeit_text(zehn + timedelta(minutes=10))
    pakete = [z for z in text.splitlines() if "pakete" in z]
    assert any(("letzter Lauf" in z or "jüngster Lauf" in z) and zehn_zehn in z for z in pakete), text
    assert any("FRÜHERER FEHLER" in z and "Lauf" in z and zehn_text in z for z in text.splitlines()
               if "pakete" in z), text
    preise = [z for z in text.splitlines() if "langfuse-preise" in z]
    assert any("FRÜHERER FEHLER" in z and "11:00" in z and "jüngster Lauf: bericht 2026-12-20 10:10" in z
               for z in preise), text
    assert not any("letzter Lauf" in z and "11:00" in z for z in preise), preise
    sichtbar = [z for z in text.splitlines() if "FRÜHERER FEHLER" in z]
    assert not any("neuerungen" in z for z in sichtbar), sichtbar
    assert not any("langfuse-sicherung" in z for z in sichtbar), sichtbar
