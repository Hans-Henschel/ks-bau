"""SYS-PCLAST-01 GL-18 (#3469): CPU und Speicher des ganzen Prozessbaums je Ticket.

Abnahme-Beispiele 1-8 des Plans. Echte Job-Objekt-Laeufe brauchen Windows (Kinder
mit ``KS_CPU_MESSUNG=an``); alles andere (Schreiber, Ableitung, Grundlinie,
Platz-Verfall) laeuft plattformfrei.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import lastsicht
import set_schalter
from start_hilfe import verborgen_kwargs
import tor_metrik

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_WINDOWS = pytest.mark.skipif(sys.platform != "win32",
                              reason="Job Objects (CreateJobObjectW) gibt es nur unter Windows")
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird das Job Object ueber die Prozessgrenze (echte Kinder und Enkel)",
    zustaendig="SYS-PCLAST-01 #3469")

SET = "ticket-4711"
_ENKEL = ("import time\n"
          "t = time.process_time()\n"
          "while time.process_time() - t < 1.0:\n"
          "    pass\n")
_VORSPANN = (
    "import os, subprocess, sys, time\n"
    f"sys.path.insert(0, {str(_SCRIPTS)!r})\n"
    "import lastsicht\n"
    "lastsicht.FLUSH_MIN_ABSTAND_SEKUNDEN = 0.2\n")


@pytest.fixture(autouse=True)
def frischer_stand(monkeypatch):
    monkeypatch.setattr(lastsicht, "_stand", {})
    monkeypatch.setattr(lastsicht, "_exportiert", {})
    monkeypatch.setattr(lastsicht, "_kontext", {"set": None, "quelle": "nicht_gesetzt"})
    monkeypatch.setattr(lastsicht, "_letzter_flush", time.monotonic())
    monkeypatch.setattr(lastsicht, "_atexit_registriert", True)
    monkeypatch.setattr(lastsicht, "_messer", None)
    monkeypatch.delenv("KS_SET_ID", raising=False)


def _umgebung(prom_dir, **extra):
    env = dict(os.environ)
    env.pop("KS_CPU_JOB", None)
    env.update({"KS_CPU_MESSUNG": "an", "KS_TOR_TEXTFILE_DIR": str(prom_dir),
                "KS_SET_ID": SET, "PYTHONIOENCODING": "utf-8"})
    env.update(extra)
    return env


def _kind(tmp_path, code, name="kind.py", **extra):
    skript = tmp_path / name
    skript.write_text(_VORSPANN + code, encoding="utf-8")
    prom = tmp_path / "prom"
    prom.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, str(skript)], cwd=str(tmp_path),
                          env=_umgebung(prom, **extra), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=90, **verborgen_kwargs())


def _text(tmp_path, set_id=SET):
    ordner = tmp_path / "prom"
    pfad = ordner / f"ks_last_{set_id}.prom"
    # Lauf 49979677244: Lesen kollidierte auf Windows mit os.replace im Kind.
    # Jeder Schreiber haelt diese Sperre bis nach _atomar_schreiben.
    sperre = tor_metrik._sperre_erwerben(str(ordner), set_id, "ks_last")
    if sperre is None:
        raise TimeoutError(f"Messdatei nicht lesbar: Sperre fuer {pfad.name} nicht bekommen")
    try:
        return pfad.read_text(encoding="ascii") if pfad.exists() else ""
    finally:
        tor_metrik._sperre_freigeben(sperre)


def _reihen(text, name):
    """``{labeltext: wert}`` der Messzeilen mit genau diesem Namen."""
    muster = re.compile(r"^" + re.escape(name) + r"\{([^}]*)\}\s+(\S+)$", re.M)
    return {m.group(1): float(m.group(2)) for m in muster.finditer(text)}


def _warte_bis(bedingung, was, deckel=60.0):
    """Zustand neu lesen, bis er gilt (H2: kein feste Wartezeit als Synchronisation)."""
    ende = time.monotonic() + deckel
    while time.monotonic() < ende:
        try:
            if bedingung():
                return
        except TimeoutError:
            # Sperrfrist abgelaufen: Zustand noch nicht lesbar; Gesamtdeckel bleibt.
            pass
        time.sleep(0.05)
    raise AssertionError(f"nicht eingetreten: {was}")


# --- Beispiel 1 --------------------------------------------------------------

@_WINDOWS
def test_beispiel1_enkel_cpu_steht_unter_der_einstiegsart(tmp_path):
    (tmp_path / "enkel.py").write_text(_ENKEL, encoding="utf-8")
    stopp = tmp_path / "stopp1"
    skript = tmp_path / "kind.py"
    skript.write_text(
        _VORSPANN + "lastsicht.messe_prozessbaum('andere')\n"
        "subprocess.run([sys.executable, 'enkel.py'], check=True)\n"
        f"while not os.path.exists({str(stopp)!r}):\n"
        "    time.sleep(0.05)\n", encoding="utf-8")
    prom = tmp_path / "prom"
    prom.mkdir(exist_ok=True)
    kind = subprocess.Popen([sys.executable, str(skript)], cwd=str(tmp_path),
                            env=_umgebung(prom), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            **verborgen_kwargs())
    try:
        # Speicher-Zeile aus der Laufzeit (nicht die Nullzeile nach Prozessende).
        _warte_bis(lambda: _ram(tmp_path) > 0, "ks_ram_bytes > 0 waehrend des Laufs")
        stopp.write_text("ende")
        _aus, fehl = kind.communicate(timeout=60)
    finally:
        if kind.poll() is None:
            kind.kill()
            kind.communicate()
    assert kind.returncode == 0, fehl
    cpu = _reihen(_text(tmp_path), "ks_cpu_sekunden_total")
    assert list(cpu) == [f'set="{SET}",art="andere"']
    assert cpu[f'set="{SET}",art="andere"'] >= 0.8
    assert fehl.count("[lastsicht]") == 0


# --- Beispiel 2 --------------------------------------------------------------

@_WINDOWS
def test_beispiel2_verschachtelte_messer_zaehlen_nicht_doppelt(tmp_path):
    (tmp_path / "enkel.py").write_text(_ENKEL, encoding="utf-8")
    (tmp_path / "innen.py").write_text(
        _VORSPANN + "lastsicht.messe_prozessbaum('andere')\n"
        "subprocess.run([sys.executable, 'enkel.py'], check=True)\n", encoding="utf-8")
    lauf = _kind(tmp_path,
                 "lastsicht.messe_prozessbaum('build')\n"
                 "subprocess.run([sys.executable, 'innen.py'], check=True)\n")
    assert lauf.returncode == 0, lauf.stderr
    cpu = _reihen(_text(tmp_path), "ks_cpu_sekunden_total")
    assert list(cpu) == [f'set="{SET}",art="build"']  # der innere Messer misst nicht
    # ~1,0 s Enkel + Interpreter-Starts; doppelt gezaehlt waeren >= 2,0 s.
    assert 0.8 <= sum(cpu.values()) < 1.75


# --- Beispiel 3 --------------------------------------------------------------

def _dach(tmp_path, monkeypatch):
    dach = tmp_path / "dach"
    arbeitsordner = dach / "3469" / "scripts"
    arbeitsordner.mkdir(parents=True)
    norm = str(dach).replace("\\", "/").rstrip("/") + "/"
    monkeypatch.setattr(set_schalter, "TICKET_DACH", norm.lower() if os.name == "nt" else norm)
    monkeypatch.chdir(arbeitsordner)


def test_beispiel3_set_aus_ticket_ordner_nie_unbekannt(tmp_path, monkeypatch):
    _dach(tmp_path, monkeypatch)
    prom = tmp_path / "prom"
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(prom))
    lastsicht._buche("git", ["git", "status"], "erfolg", startspanne=0.01)
    assert lastsicht.flush() is True
    assert (prom / "ks_last_ticket-3469.prom").is_file()
    text = (prom / "ks_last_ticket-3469.prom").read_text(encoding="ascii")
    assert 'set="ticket-3469"' in text and 'set="unbekannt"' not in text
    assert not (prom / "ks_last_unbekannt.prom").exists()
    assert lastsicht.zusammenfassung()["set_quelle"] == "ticket_ordner"


def test_beispiel3_rangfolge_setze_kontext_vor_umgebung_vor_cwd(tmp_path, monkeypatch):
    _dach(tmp_path, monkeypatch)
    assert lastsicht._set_lesen() == "ticket-3469"
    monkeypatch.setattr(lastsicht, "_kontext", {"set": None, "quelle": "nicht_gesetzt"})
    monkeypatch.setenv("KS_SET_ID", "ticket-1")
    assert lastsicht._set_lesen() == "ticket-1"
    lastsicht.setze_kontext(None, quelle="test")  # leer: Ableitung bleibt stehen
    assert lastsicht._set_lesen() == "ticket-1"
    lastsicht.setze_kontext("x", quelle="test")
    assert lastsicht._set_lesen() == "x"


def test_beispiel3_ausserhalb_des_dachs_bleibt_unbekannt_laut_markiert(tmp_path, monkeypatch):
    monkeypatch.setattr(set_schalter, "TICKET_DACH", str(tmp_path / "leer").replace("\\", "/").lower() + "/")
    monkeypatch.chdir(tmp_path)
    assert lastsicht._set_lesen() == "unbekannt"
    assert lastsicht.zusammenfassung()["set_quelle"] == "nicht_ableitbar"


# --- Beispiel 4 --------------------------------------------------------------

@_WINDOWS
def test_beispiel4_zuweisung_wirft_lauf_geht_weiter_fehlerzaehler(tmp_path):
    lauf = _kind(tmp_path,
                 "import job_messung\n"
                 "def _wirft(self):\n"
                 "    raise OSError('Attrappe: Zuweisung abgelehnt')\n"
                 "job_messung.Job.eigenen_prozess_zuweisen = _wirft\n"
                 "lastsicht.messe_prozessbaum('andere')\n"
                 "print('weiter')\n")
    assert lauf.returncode == 0
    assert lauf.stdout.strip() == "weiter"
    assert lauf.stderr.count("[lastsicht]") == 1, lauf.stderr
    text = _text(tmp_path)
    assert _reihen(text, "ks_cpu_messung_fehler_total") == {f'set="{SET}",art="andere"': 1.0}
    assert not _reihen(text, "ks_cpu_sekunden_total")
    assert "KS_CPU_JOB" not in lauf.stderr


@_WINDOWS
def test_importfehler_job_messung_zaehlt_messfehler(tmp_path):
    lauf = _kind(tmp_path,
                 "sys.modules['job_messung'] = None  # Import scheitert (ImportError)\n"
                 "lastsicht.messe_prozessbaum('andere')\n"
                 "print('weiter')\n")
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "weiter"
    assert lauf.stderr.count("[lastsicht]") == 1, lauf.stderr
    text = _text(tmp_path)
    assert _reihen(text, "ks_cpu_messung_fehler_total") == {f'set="{SET}",art="andere"': 1.0}
    assert not _reihen(text, "ks_cpu_sekunden_total")


def test_build_setzt_set_vor_jedem_vorlauf(monkeypatch):
    """Die Messung beginnt in main(); --set-id muss VOR Vorlauf/git-Start gelten,
    sonst steht CPU unter dem abgeleiteten Set und wird nie umgebucht."""
    import build
    spur = []
    monkeypatch.setattr(build.lastsicht, "messe_prozessbaum", lambda *a, **k: spur.append("messen"))
    monkeypatch.setattr(build.lastsicht, "setze_kontext",
                        lambda sid, **k: spur.append(("set", sid)))
    monkeypatch.setattr(build, "cmd_build", lambda args: spur.append("cmd_build") or 0)
    assert build.main(["--cli", "opencode", "--model", "x/y", "--set-id", "ticket-7",
                       "--welle-id", "w1", "--task-file", "t.txt", "--out-dir", "o"]) == 0
    assert spur == ["messen", ("set", "ticket-7"), "cmd_build"]


def test_cmd_build_setzt_set_vor_einlass_und_vorlauf(monkeypatch):
    import argparse
    import contextlib
    import build
    spur = []
    monkeypatch.setattr(build.lastsicht, "setze_kontext",
                        lambda sid, **k: spur.append(("set", sid)))

    @contextlib.contextmanager
    def _einlass(*a, **k):
        spur.append("einlass")
        yield
    monkeypatch.setattr(build.startkoordination, "einlass", _einlass)
    monkeypatch.setattr(build, "_cmd_build_impl", lambda args: spur.append("impl") or 0)
    monkeypatch.setattr(build, "_schreibe_bau_bericht", lambda *a, **k: None)
    build.cmd_build(argparse.Namespace(set_id="ticket-8"))
    assert spur[:2] == [("set", "ticket-8"), "einlass"], spur


# --- Beispiel 5 --------------------------------------------------------------

def test_beispiel5_schalter_aus_kein_job_keine_marke_keine_reihe(tmp_path):
    lauf = _kind(tmp_path,
                 "lastsicht.messe_prozessbaum('andere')\n"
                 "print(os.environ.get('KS_CPU_JOB'), lastsicht._messer)\n",
                 KS_CPU_MESSUNG="aus")
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "None None"
    assert not list((tmp_path / "prom").glob("ks_last_*.prom"))


# --- Beispiel 6 --------------------------------------------------------------

def test_beispiel6_start_und_cpu_export_bleiben_beide_in_der_datei(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    assert tor_metrik.schreibe_start_zaehler("set-z", {"git": {"erfolg": 2}})
    assert tor_metrik.schreibe_start_zaehler("set-z", {}, {"graph": 1.5})
    assert tor_metrik.schreibe_start_zaehler("set-z", {"git": {"erfolg": 1}}, {"graph": 0.5})
    text = (tmp_path / "ks_last_set-z.prom").read_text(encoding="ascii")
    assert 'ks_prozessstart_total{set="set-z",art="git",ergebnis="erfolg"} 3.0' in text
    assert 'ks_cpu_sekunden_total{set="set-z",art="graph"} 2.0' in text


# --- Beispiel 7 --------------------------------------------------------------

class _Attrappe:
    def schliessen(self):
        pass


def test_beispiel7_grundlinie_null_zuerst_dann_der_zuwachs(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    lastsicht.setze_kontext("set-g", quelle="test")
    messer = lastsicht._Messer("andere", _Attrappe())
    monkeypatch.setattr(lastsicht, "_messer", messer)
    messer.cpu_summe = 2.0
    messer.gelesen = True
    assert lastsicht.flush() is True
    datei = tmp_path / "ks_last_set-g.prom"
    assert _reihen(datei.read_text(encoding="ascii"), "ks_cpu_sekunden_total") == {
        'set="set-g",art="andere"': 0.0}
    # Ein Export unmittelbar danach (z. B. setze_kontext) gibt den Zuwachs NICHT frei:
    # zwischen Null und Zuwachs muss ein Abtasttakt (= ein Scrape) liegen.
    assert lastsicht.flush() is True
    assert _reihen(datei.read_text(encoding="ascii"), "ks_cpu_sekunden_total") == {
        'set="set-g",art="andere"': 0.0}
    messer.grundlinie_zeit -= lastsicht.FLUSH_MIN_ABSTAND_SEKUNDEN + 1   # Takt verstrichen
    assert lastsicht.flush() is True
    assert _reihen(datei.read_text(encoding="ascii"), "ks_cpu_sekunden_total") == {
        'set="set-g",art="andere"': 2.0}
    messer.cpu_summe = 3.5
    assert lastsicht.flush() is True
    assert _reihen(datei.read_text(encoding="ascii"), "ks_cpu_sekunden_total") == {
        'set="set-g",art="andere"': 3.5}


def test_beispiel7_schlussexport_verliert_den_zuwachs_nicht(tmp_path, monkeypatch):
    """Kurzlauf: Grundlinie und Zuwachs im selben (letzten) Export, nichts geht verloren."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    lastsicht.setze_kontext("set-k", quelle="test")
    messer = lastsicht._Messer("andere", _Attrappe())
    monkeypatch.setattr(lastsicht, "_messer", messer)
    messer.cpu_summe = 0.7
    messer.gelesen = True
    messer.schluss = True
    assert lastsicht.flush() is True
    assert _reihen((tmp_path / "ks_last_set-k.prom").read_text(encoding="ascii"),
                   "ks_cpu_sekunden_total") == {'set="set-k",art="andere"': 0.7}


# --- Beispiel 8 --------------------------------------------------------------

_SPEICHER_KIND = (
    "lastsicht.messe_prozessbaum('andere')\n"
    "halte = bytearray({mb} * 1024 * 1024)\n"
    "print('bereit', flush=True)\n"
    "stopp = {stopp!r}\n"
    "ende = time.monotonic() + 60\n"
    "while not os.path.exists(stopp) and time.monotonic() < ende:\n"
    "    time.sleep(0.05)\n")


def _starte_speicherkind(tmp_path, mb, stopp, name):
    skript = tmp_path / name
    skript.write_text(_VORSPANN + _SPEICHER_KIND.format(mb=mb, stopp=str(stopp)), encoding="utf-8")
    prom = tmp_path / "prom"
    prom.mkdir(exist_ok=True)
    return subprocess.Popen([sys.executable, str(skript)], cwd=str(tmp_path),
                            env=_umgebung(prom), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            **verborgen_kwargs())


def _ram(tmp_path):
    return sum(_reihen(_text(tmp_path), "ks_ram_bytes").values())


@_WINDOWS
def test_beispiel8_speicher_waehrend_des_laufs_danach_null(tmp_path):
    stopp = tmp_path / "stopp"
    kind = _starte_speicherkind(tmp_path, 200, stopp, "halter.py")
    try:
        _warte_bis(lambda: _ram(tmp_path) >= 150e6, "ks_ram_bytes >= 150 Mio. waehrend des Laufs")
        stopp.write_text("ende")
        kind.communicate(timeout=60)
    finally:
        if kind.poll() is None:
            kind.kill()
            kind.communicate()
    assert kind.returncode == 0
    assert _reihen(_text(tmp_path), "ks_ram_bytes") == {f'set="{SET}",art="andere"': 0.0}


@_WINDOWS
def test_beispiel8_hart_beendetes_kind_laesst_zuletzt_stehen(tmp_path):
    stopp = tmp_path / "nie"
    kind = _starte_speicherkind(tmp_path, 100, stopp, "opfer.py")
    try:
        _warte_bis(lambda: _ram(tmp_path) >= 50e6, "Speicherplatz des Kindes in der Datei")
        kill_zeit = time.time()
        kind.kill()  # TerminateProcess: kein Nachschreiber
        kind.communicate(timeout=60)
    finally:
        if kind.poll() is None:
            kind.kill()
            kind.communicate()
    text = _text(tmp_path)
    zuletzt = _reihen(text, "ks_ram_zuletzt_sekunden")[f'set="{SET}",art="andere"']
    assert _ram(tmp_path) >= 50e6              # Wert bleibt stehen (Leiche) ...
    assert _text(tmp_path) == text             # ... und niemand schreibt mehr
    # (a) Der Wert ist der letzte echte Abtastzeitpunkt: Das Kind tastet im Test alle
    # 0.2 s ab (FLUSH_MIN_ABSTAND_SEKUNDEN im Vorspann); dazu 5 s Toleranz fuer Last
    # und Uhrenauflosung der Textdatei. Ein Wert aus der Zukunft (> 1 s) oder viel
    # aelter faellt auf (z. B. Millisekunden statt Sekunden, falsche Uhr).
    assert -1.0 <= kill_zeit - zuletzt < 5.0, (kill_zeit, zuletzt)
    # (c) Frische-Filter aus der README-Abfrage selbst (nicht im Test nachgetippt):
    # 46 s nach der letzten Abtastung ist der Lauf nicht mehr frisch, 1 s danach schon.
    ist_frisch = _frische_aus_readme()
    assert ist_frisch(jetzt=zuletzt + 46, zuletzt=zuletzt) is False
    assert ist_frisch(jetzt=zuletzt + 1, zuletzt=zuletzt) is True


def _frische_aus_readme():
    """Frische-Ausdruck `time() - ks_ram_zuletzt_sekunden < N` aus der README-Abfrage
    des Abschnitts Prozessbaum je Ticket; liefert eine Funktion (jetzt, zuletzt)."""
    readme = (Path(__file__).resolve().parent.parent / "tools" / "monitoring"
              / "README.md").read_text(encoding="utf-8")
    treffer = re.findall(r"time\(\)\s*-\s*ks_ram_zuletzt_sekunden\s*<\s*(\d+)", readme)
    assert treffer, "README nennt keine Frische-Schwelle"
    assert len(set(treffer)) == 1, f"README nennt widerspruechliche Frische-Schwellen: {treffer}"
    schwelle = int(treffer[0])
    return lambda jetzt, zuletzt: (jetzt - zuletzt) < schwelle


def test_beispiel8_gleichzeitige_kinder_summieren_alter_platz_faellt_heraus(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    datei = tmp_path / "ks_last_ticket-9001.prom"
    t0 = 1_000_000.0
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", {}, ram=(101, "build", 100), jetzt=t0)
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", {}, ram=(202, "build", 250), jetzt=t0 + 10)
    assert _reihen(datei.read_text(encoding="ascii"), "ks_ram_bytes") == {
        'set="ticket-9001",art="build"': 350.0}
    # Platz 101 ist bei t0 + 50 aelter als 45 s und faellt heraus; 202 wird aufgefrischt.
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", {}, ram=(202, "build", 260), jetzt=t0 + 50)
    text = datei.read_text(encoding="ascii")
    assert _reihen(text, "ks_ram_bytes") == {'set="ticket-9001",art="build"': 260.0}
    assert "# ks_ram_slot 101" not in text and "# ks_ram_slot 202 build 260" in text
    # Laufende entfernt den Platz: Reihe bleibt, Wert 0, Zeit fortgeschrieben.
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", {}, ram=(202, "build", None), jetzt=t0 + 60)
    text = datei.read_text(encoding="ascii")
    assert _reihen(text, "ks_ram_bytes") == {'set="ticket-9001",art="build"': 0.0}
    assert _reihen(text, "ks_ram_zuletzt_sekunden") == {'set="ticket-9001",art="build"': t0 + 60}


def test_ram_zuletzt_einer_art_bleibt_bei_fremder_schreibung_unveraendert(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    t0 = 2_000_000.0
    assert tor_metrik.schreibe_start_zaehler("set-q", {}, ram=(1, "graph", 10), jetzt=t0)
    assert tor_metrik.schreibe_start_zaehler("set-q", {}, ram=(2, "landen", 20), jetzt=t0 + 5)
    zuletzt = _reihen((tmp_path / "ks_last_set-q.prom").read_text(encoding="ascii"),
                      "ks_ram_zuletzt_sekunden")
    assert zuletzt['set="set-q",art="graph"'] == t0
    assert zuletzt['set="set-q",art="landen"'] == t0 + 5


# --- Plattform-Grenze und Messer-Bausteine -----------------------------------

def test_job_messung_ist_ueberall_importierbar_und_wirft_erst_beim_anlegen():
    import job_messung
    if sys.platform != "win32":
        with pytest.raises(job_messung.NichtUnterstuetzt):
            job_messung.Job.anlegen()


@pytest.mark.skipif(sys.platform == "win32", reason="bewusst: Plattform-Grenze gilt nur ausserhalb Windows")
def test_messung_ausserhalb_windows_ohne_wirkung_und_ohne_fehlerzaehler(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    monkeypatch.setenv("KS_CPU_MESSUNG", "an")
    lastsicht.messe_prozessbaum("andere")
    assert lastsicht._messer is None and "KS_CPU_JOB" not in os.environ
    assert not list(tmp_path.glob("ks_last_*.prom"))


@_WINDOWS
def test_job_lesen_liefert_vier_werte_im_kind(tmp_path):
    lauf = _kind(tmp_path,
                 "import job_messung\n"
                 "j = job_messung.Job.anlegen()\n"
                 "j.eigenen_prozess_zuweisen()\n"
                 "cpu, ram, aktiv, gesamt = j.lesen()\n"
                 "print(cpu >= 0.0, ram > 0, aktiv >= 1, gesamt >= 1)\n")
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "True True True True"


# --- Nachbesserung Runde 1 ---------------------------------------------------

class _LesefehlerJob:
    """Erste Lesung ok, danach Fehler."""

    def __init__(self):
        self.n = 0

    def lesen(self):
        self.n += 1
        if self.n > 1:
            raise OSError("Attrappe: Lesung scheitert")
        return 1.0, 5000, 1, 1

    def schliessen(self):
        pass


def test_lesefehler_laesst_keinen_alten_ram_platz_als_frisch_stehen(monkeypatch):
    monkeypatch.setattr(lastsicht, "_log_gemeldet", set())
    messer = lastsicht._Messer("andere", _LesefehlerJob())
    lastsicht._abtasten(messer)
    assert messer.ram_aktiv and messer.ram_bytes == 5000
    lastsicht._abtasten(messer)                      # scheitert
    assert messer.fehler == 1.0
    assert not messer.ram_aktiv and messer.ram_entfernen
    vor = messer.vorbereiten("ticket-9002")
    assert vor["ram"] == (messer.pid, "andere", None)   # Platz wird entfernt, nicht erneuert


def _wirft_thread(_messer):
    raise RuntimeError("Attrappe: Thread")


def test_abtastthread_startfehler_wird_gezaehlt(monkeypatch):
    import job_messung

    class _Job:
        def lesen(self):
            return 0.0, 1, 1, 1

        def eigenen_prozess_zuweisen(self):
            pass

        def schliessen(self):
            pass

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(job_messung.Job, "anlegen", staticmethod(_Job), raising=False)
    monkeypatch.setattr(lastsicht, "_abtast_thread_starten", _wirft_thread)
    monkeypatch.setattr(lastsicht, "_atexit_messung_anmelden", lambda: None)
    monkeypatch.setattr(lastsicht, "_flush", lambda **kw: True)
    monkeypatch.setattr(lastsicht, "_log_gemeldet", set())
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", "x")
    monkeypatch.setenv("KS_CPU_MESSUNG", "an")
    monkeypatch.delenv("KS_CPU_JOB", raising=False)
    monkeypatch.setenv("KS_SET_ID", SET)
    try:
        lastsicht.messe_prozessbaum("andere")
        assert lastsicht._messer is not None and lastsicht._messer.fehler == 1.0
    finally:
        os.environ.pop("KS_CPU_JOB", None)


def test_kind_umgebung_traegt_messvariablen_durch_die_gefilterte_umgebung(monkeypatch):
    import clean_child_env
    monkeypatch.setenv("KS_CPU_JOB", "1")
    monkeypatch.setenv("KS_SET_ID", "ticket-1")
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", "C:/x")
    env = clean_child_env.clean_child_env(extra=lastsicht.kind_umgebung() or None)
    assert env["KS_CPU_JOB"] == "1" and env["KS_SET_ID"] == "ticket-1"
    assert env["KS_TOR_TEXTFILE_DIR"] == "C:/x"


# --- Nachbesserung Runde 2 ---------------------------------------------------

class _ImmerLesefehlerJob:
    def lesen(self):
        raise OSError("Attrappe: Lesung scheitert")

    def schliessen(self):
        pass


class _FesterJob:
    def lesen(self):
        return 1.0, 4096, 1, 1

    def schliessen(self):
        pass


def test_ohne_gelungene_lesung_keine_cpu_nullreihe(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    monkeypatch.setattr(lastsicht, "_log_gemeldet", set())
    lastsicht.setze_kontext("set-n", quelle="test")
    messer = lastsicht._Messer("andere", _ImmerLesefehlerJob())
    monkeypatch.setattr(lastsicht, "_messer", messer)
    lastsicht._abtasten(messer)
    assert lastsicht.flush() is True
    text = (tmp_path / "ks_last_set-n.prom").read_text(encoding="ascii")
    assert not _reihen(text, "ks_cpu_sekunden_total")           # Luecke, nie 0
    assert _reihen(text, "ks_cpu_messung_fehler_total") == {'set="set-n",art="andere"': 1.0}


def test_setwechsel_entfernt_den_ram_platz_im_alten_set(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    monkeypatch.setenv("KS_SET_ID", "ticket-alt")
    messer = lastsicht._Messer("andere", _FesterJob())
    monkeypatch.setattr(lastsicht, "_messer", messer)
    lastsicht._abtasten(messer)
    assert lastsicht.flush() is True
    alt = tmp_path / "ks_last_ticket-alt.prom"
    assert _reihen(alt.read_text(encoding="ascii"), "ks_ram_bytes") == {
        'set="ticket-alt",art="andere"': 4096.0}
    lastsicht.setze_kontext("ticket-neu", quelle="test")        # exportiert sofort
    assert _reihen(alt.read_text(encoding="ascii"), "ks_ram_bytes") == {
        'set="ticket-alt",art="andere"': 0.0}
    neu = (tmp_path / "ks_last_ticket-neu.prom").read_text(encoding="ascii")
    assert _reihen(neu, "ks_ram_bytes") == {'set="ticket-neu",art="andere"': 4096.0}
    assert _reihen(neu, "ks_cpu_sekunden_total") == {'set="ticket-neu",art="andere"': 0.0}


def test_abschluss_frischt_den_ram_platz_nicht_mehr_auf():
    messer = lastsicht._Messer("andere", _FesterJob())
    messer.schluss = True
    lastsicht._abtasten(messer)
    assert messer.gelesen and not messer.ram_aktiv


# --- Set-Vorrang im Adapter-Pfad (Audit-Einwand): --set-id > KS_SET_ID > Ticket-Ordner ---

def _adapter_lauf(monkeypatch, extra_argv):
    """Echter Adapter-Einstieg `cli_adapter.main(["run", ...])`; nur der Modell-Lauf
    (`cmd_run` hinter der Trace-Huelle) ist ersetzt. Gibt das danach geltende Set zurueck."""
    import cli_adapter
    monkeypatch.setattr(cli_adapter, "cmd_run", lambda a: 0)
    monkeypatch.setattr(cli_adapter, "_mit_trace", lambda fn, a: fn(a))
    argv = ["run", "--cli", "claude", "--model", "m", "--prompt-file", "p.txt"] + extra_argv
    assert cli_adapter.main(argv) == 0
    return lastsicht._set_lesen()


def test_adapter_ohne_set_id_bleibt_ks_set_id_vor_arbeitsordner(tmp_path, monkeypatch):
    _dach(tmp_path, monkeypatch)  # Arbeitsordner = Ticket 3469
    monkeypatch.setenv("KS_SET_ID", "ticket-1")
    assert lastsicht._set_lesen() == "ticket-1"
    assert _adapter_lauf(monkeypatch, []) == "ticket-1"


def test_adapter_mit_set_id_gewinnt_set_id(tmp_path, monkeypatch):
    _dach(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_SET_ID", "ticket-1")
    assert _adapter_lauf(monkeypatch, ["--set-id", "ticket-9"]) == "ticket-9"


def test_adapter_ohne_set_id_und_ohne_umgebung_gilt_ticket_ordner(tmp_path, monkeypatch):
    _dach(tmp_path, monkeypatch)
    assert _adapter_lauf(monkeypatch, []) == "ticket-3469"


# --- Audit-Einwand: RAM-Platz beim Abschluss nach Lesefehler -------------------

class _ErstOkDanachFehlerJob:
    """Erste Lesung ok, jede weitere scheitert (auch die letzte Probe beim Abschluss)."""

    def lesen(self):
        if getattr(self, "n", 0) >= 1:
            raise OSError("Attrappe: Lesung scheitert")
        self.n = 1
        return 1.0, 7777, 1, 1

    def schliessen(self):
        self.geschlossen = True


@pytest.mark.parametrize("zwischen_export", [False, True])
def test_abschluss_entfernt_ram_platz_auch_nach_lesefehler(tmp_path, monkeypatch, zwischen_export):
    """Echter Ablauf: Probe ok (Platz geschrieben) -> Lesefehler -> normaler Abschluss.
    In der Textdatei darf danach kein lebender RAM-Platz mehr stehen."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    monkeypatch.setattr(lastsicht, "_log_gemeldet", set())
    lastsicht.setze_kontext("ticket-ram", quelle="test")
    job = _ErstOkDanachFehlerJob()
    messer = lastsicht._Messer("andere", job)
    monkeypatch.setattr(lastsicht, "_messer", messer)
    lastsicht._abtasten(messer)                       # erfolgreiche Probe
    assert lastsicht.flush() is True                  # Platz steht in der Datei
    datei = tmp_path / "ks_last_ticket-ram.prom"
    assert _reihen(datei.read_text(encoding="ascii"), "ks_ram_bytes") == {
        'set="ticket-ram",art="andere"': 7777.0}
    lastsicht._abtasten(messer)                       # Lesefehler
    if zwischen_export:
        assert lastsicht.flush() is True
    lastsicht._messung_abschliessen()                 # normaler Prozessabschluss
    ram = _reihen(datei.read_text(encoding="ascii"), "ks_ram_bytes")
    assert all(wert == 0.0 for wert in ram.values()), ram
    assert not messer.ram_aktiv and not messer.ram_entfernen and messer.ram_set is None
    assert job.geschlossen is True


def test_abschluss_wiederholt_misslungenen_export_der_ram_entfernung(tmp_path, monkeypatch):
    """Probe ok -> Lesefehler -> Abschluss, dessen erster Export scheitert: der Platz
    muss trotzdem aus der Textdatei verschwinden (zweiter Versuch)."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(tmp_path))
    monkeypatch.setattr(lastsicht, "_log_gemeldet", set())
    lastsicht.setze_kontext("ticket-ram2", quelle="test")
    messer = lastsicht._Messer("andere", _ErstOkDanachFehlerJob())
    monkeypatch.setattr(lastsicht, "_messer", messer)
    lastsicht._abtasten(messer)
    assert lastsicht.flush() is True
    lastsicht._abtasten(messer)                       # Lesefehler
    echt = tor_metrik.schreibe_start_zaehler
    aufrufe = []

    def erster_scheitert(*args, **kwargs):
        aufrufe.append(1)
        return False if len(aufrufe) == 1 else echt(*args, **kwargs)

    monkeypatch.setattr(tor_metrik, "schreibe_start_zaehler", erster_scheitert)
    lastsicht._messung_abschliessen()
    ram = _reihen((tmp_path / "ks_last_ticket-ram2.prom").read_text(encoding="ascii"),
                  "ks_ram_bytes")
    assert ram and all(wert == 0.0 for wert in ram.values()), ram
    assert not messer.ram_entfernen and messer.ram_set is None
