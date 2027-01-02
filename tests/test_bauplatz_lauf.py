"""E9 (#4833): Der Platz haengt am Lauf (`laufen`, `nachsehen`, `abbrechen`), T23-T65.

Eigene Datei, damit das Rot-Tor (REPRO_TIMEOUT_S = 300) die neuen Tests auf der Basis ohne
scripts/bauplatz_lauf.py in einer Laufzeit durchfaehrt, die es traegt. Gemeinsame Helfer
(Welt, RUNNER-Familie, until, acquired) kommen aus tests/test_bauplatz.py.
V3: Test-Takt 0.2 s / Puls 0.08 s der Huelle statt 5/300 s (dieselbe Formel, kein Produkt-Timer).
Schnell scheitern: until(..., beobachte=<laufen-Aufruf>) bricht mit der Ausgabe des Aufrufs ab,
sobald dieser schon mit einem Fehler zu Ende ist, bevor die erwartete Bedingung eintrat
(ohne bauplatz_lauf.py endet `laufen` sofort mit Exit 2 statt 10 s Frist je Warteschritt).
"""
import json
import locale
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest
from start_hilfe import verborgen_kwargs
from test_bauplatz import (
    EXIT_RUNNER,
    INTR_RUNNER,
    PATCH_RUNNER,
    ROOT,
    SCRIPT,
    Welt,
    _lesen_text,
    acquired,
    until,
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echte Prozess-Lebensdauer, echtes Job-Objekt, echter WMI-Start',
    zustaendig='Ticket #4833',
)
TESTLISTE = {
    "T23": "laufen belegt, startet, gibt frei; Exit 0, 7, 0xC0000005",
    "T24": "127, kaputte Ablage 125, --env, spaete Huelle, Job-Aufbau-Fehler 125",
    "T25": "Rufer beendet: nachsehen, abbrechen (wartend, Ueberlebender), Huelle tot 125",
    "T26": "Huelle hart beendet: Job-Baum tot, WMI-Prozess nicht, Platz geht weiter",
    "T27": "Ueberlebende halten, Ausnahmeliste/Compiler-Server/MSBuild-Knoten nicht, PID-Liste",
    "T28": "aus dem Lauf heraus wird nichts belegt oder freigegeben",
    "T29": "laufen mess wartet auf beide und sperrt bau/gui",
    "T30": "Selbst-Verklemmung mit Hand-Belegungen derselben Sitzung",
    "T31": "Sitzung tot: wartende Huelle endet, laufende laeuft zu Ende, Uebergabe zurueck",
    "T32": "erzwungenes Loesen: Lauf-Ende entfernt den Nachfolger nicht",
    "T33": "Unterbrechung als Wartender, Halter, ohne Eintrag",
    "T34": "Warteplatz vom anderen Helfer freigegeben: Exit 6",
    "T35": "belegen bei laufender Huelle wartet",
    "T36": "abbrechen nur aus Sitzung oder Ticket des Laufs",
    "T37": "wartende Huelle hart getoetet: Warteplatz faellt weg, nichts startet",
    "T38": "Lebenszeichen nennt Fenstertitel der Prozesse im Job",
    "T39": "alte Versandfehler nur bei zeigen",
    "T40": "Fehler nach Befehlsstart: Job beenden, warten, dann freigeben; nicht beendbar: Platz gehalten",
    "T41": "gescheitertes Schreiben (Ausgabe, Lebenszeichen, Fenstertitel) beendet nie einen Lauf",
    "T42": "Zusatzfeld ueberlebende: Sperre wiederholt, Fehler gemeldet, Exit-Code bleibt",
    "T43": "nichts haelt mehr nur nach Durchgang ohne verschwundene PID",
    "T44": "eigener Eintrag schon belegt bei erst freigeben: frei und Uebergabe, nicht warte-ende",
    "T45": "Programmpfad absolut im Auftrag",
    "T46": "--env ohne Ruecksicht auf Gross-/Kleinschreibung, kein doppelter Schluessel",
    "T47": "eigene Fehler von nachsehen enden mit 125",
    "T48": "abbrechen aus dem eigenen Lauf heraus wird abgelehnt",
    "T49": "cr-1: Startfehler nach angelegter Huelle: Lauf wird abgebrochen, nie 'nicht gestartet' bei laufendem Befehl",
    "T50": "cr-2: abbrechen kooperativ (Huelle antwortet), hart nur nach Frist und dann Wartezeit auf notierte Prozesse",
    "T51": "cr-3: beschaedigte huelle.json in einem Lauf-Ordner sperrt belegen/freigeben nicht",
    "T52": "cr-4: abbrechen im Fenster zwischen Popen und Job-Zuweisung laesst keinen angehaltenen Prozess zurueck",
    "T53": "cr-5: laufen lehnt abweichendes --ticket im Ticket-Ordner ab, abbrechen findet den Lauf wieder",
    "T54": "cr-6: kurze Datei-Sperren in Warten und Vorstart werden wiederholt, Warteplatz bleibt",
    "T55": "cr-7: Umlaute: UTF-8 fuer den Befehl, Rueckfall auf die lokale Codepage",
    "T56": "cr-8: keine doppelten Zeilenumbrueche beim Durchreichen (auch \\r | \\n ueber zwei Lesevorgaenge)",
    "T57": "cr-9: fehlender Arbeitsordner / Zustandsdatei heisst nicht 'Befehl nicht gefunden'",
    "T58": "cr-10: fruher Fehler von nachsehen/abbrechen sperrt die Ablage nicht (fehler.jsonl nur mit Zustand)",
    "T59": "Runde 5: Sitzung endet waehrend einer Dateisperre vor dem Start: nichts startet, Platz zurueck",
    "T60": "Runde 5: Abbruch-Marke kommt waehrend einer Dateisperre vor dem Start: nichts startet, Platz zurueck",
    "T61": "Runde 5: abbrechen wartet nicht auf bekannte Hilfsdienste; Lauf endet gleichzeitig von selbst",
    "T62": "Runde 6: Lauf mit toter Huelle, auf dessen Prozesse abbrechen noch wartet: freigeben --fuer endet mit 5, erzwungen = Doppelbelegung",
    "T63": "Runde 6 cr-1: nachsehen auf die eigene Lauf-Nummer aus dem Lauf heraus wird abgelehnt (125), fremde bleiben lesbar",
    "T64": "Runde 6 cr-3: gleichzeitige _json_schreiben auf dieselbe Datei stoeren sich nicht, keine Zwischendatei bleibt",
    "T65": "Runde 6 cr-4: Befehl schon zu Ende, nur Ueberlebende abgebrochen: dessen Exit-Code kommt an; sonst 125",
    "T66": "Pannenhilfe T23: langsamer Huellen-Start (laenger als die Befehls-Frist) bricht den Lauf nicht; lauf_starten wartet die Huelle ab",
    "T67": "Pannenhilfe T23: Befehl meldet sich nie: Zeitablauf nennt Dateiliste, ausgabe.log und Alter des lebenden Aufrufs",
}


@pytest.fixture
def w(tmp_path):
    world = Welt(tmp_path)
    try:
        yield world
    finally:
        world.close()


# ======================================================================
# E9 (#4833): Der Platz haengt am Lauf. T23-T39.
# Rueckverfolgung: je Test steht "Beispiel <Nr>" und der Satz woertlich aus dem
# Plan-Beispiel. Echte Unterprozesse, echtes Job-Objekt, echter WMI-Start; die
# Huelle nutzt Test-Takt 0.2 s / Puls 0.08 s (Auftrag uebernimmt die Werte des
# Aufrufers, V3: dieselbe Formel, kein Produkt-Timer). Hilfsprozesse sind kurze
# Python-Kinder; beendet wird nur, was der Test selbst gestartet hat.
# ======================================================================
EXE = sys.executable


def _marke(pfad):
    return f"open({str(pfad)!r}, 'w').write('x')\n"


def _warte_auf(pfad):
    return f"import os, time\nwhile not os.path.exists({str(pfad)!r}): time.sleep(.02)\n"


def _kopie(w, name):
    """Kopie von python.exe unter anderem Programmnamen (Bildname ist das Gepruefte)."""
    ziel = w.path / 'bin'
    ziel.mkdir(exist_ok=True)
    basis = Path(sys._base_executable).parent
    shutil.copy2(basis / 'python.exe', ziel / name)
    for dll in list(basis.glob('python3*.dll')) + list(basis.glob('vcruntime140*.dll')):
        shutil.copy2(dll, ziel / dll.name)
    return ziel / name


def _schlaefer(name_exe, *extra):
    """Code-Teil: startet unter Namen `name_exe` einen Schlaefer und meldet seine PID."""
    teile = ', '.join(repr(x) for x in extra)
    return (f"import subprocess, sys, os\n"
            f"env = dict(os.environ, PYTHONHOME={sys.base_prefix!r})\n"
            f"q = subprocess.Popen([{str(name_exe)!r}, '-c', 'import time; time.sleep(120)'"
            f"{', ' + teile if teile else ''}], env=env, stdin=subprocess.DEVNULL, "
            f"stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n")


def _neutral():
    return {str(p.pid): 'python' for p in psutil.Process().parents() + [psutil.Process()]}


def _pids(text, schluessel):
    return [int(x) for x in __import__('re').findall(rf'{schluessel}=(\d+)', text)]


def test_T23(w):
    # Beispiel 21: "Gegeben `bau` ist frei; wenn #A `laufen bau -- <Skript>` ruft, dann ist der
    # Platz während des Laufs belegt, danach frei, die Ausgabe erscheint beim Aufruf, und er
    # endet mit dem Exit-Code des Skripts."
    # Faengt: Platz bleibt nach dem Lauf liegen, Ausgabe fehlt, Exit-Code verfaelscht
    # (sys.exit statt ExitProcess), Platz fehlt waehrend des Laufs.
    a = w.session()
    go, lauft = w.path / 'go', w.path / 'lauft'
    code = (_marke(lauft) + "print('hallo-aus-dem-lauf', flush=True)\n" + _warte_auf(go))
    p, lid = w.lauf_starten(a, 'bau', code)
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    halter = w.show()['bau']['halter']
    assert halter['ticket'] == 4567 and halter['art'] == 'lauf' and halter['lauf'] == lid
    assert p.poll() is None
    # 0xC0000005 kommt unverfaelscht an (gleichzeitig auf gui, vertraegt sich mit bau)
    g = w.lauf(a, 'gui', EXE, '-c',
               'import ctypes; ctypes.windll.kernel32.ExitProcess(ctypes.c_uint(0xC0000005))')
    out_g, err_g = g.communicate(timeout=60)
    assert g.returncode == 0xC0000005, (out_g, err_g)
    assert 'lauf-ende exit=3221225477' in out_g
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    assert 'hallo-aus-dem-lauf' in out and 'lauf-ende exit=0' in out
    assert w.show()['bau']['halter'] is None and w.show()['gui']['halter'] is None
    sieben = w.lauf(a, 'bau', EXE, '-c', 'import sys; sys.exit(7)')
    out7, err7 = sieben.communicate(timeout=60)
    assert sieben.returncode == 7 and 'lauf-ende exit=7' in out7, (out7, err7)
    folge = [e['ereignis'] for e in w.events() if e['stelle'] == 'bau' and e.get('art') == 'lauf']
    assert folge == ['wartet', 'belegt', 'frei', 'wartet', 'belegt', 'frei'], folge


def test_T24(w):
    # Beispiel 22: "Gegeben der Lauf kann nicht sicher starten; wenn #A `laufen` ruft, dann
    # läuft nichts ungeschützt, der Aufruf sagt warum, und kein Platz bleibt liegen."
    # Faengt: Start ohne Job/Ablage, liegengebliebener Platz, stiller Fehler, geerbte
    # Umgebung, Start einer Huelle nach der Startbeleg-Kappe.
    a = w.session()
    marke = w.path / 'gestartet'
    schreibt = _marke(marke)
    # 127: Befehl nicht gefunden, nichts belegt
    p = w.lauf(a, 'bau', 'kein_programm_e9_xyz')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 127 and 'nicht gefunden' in out + err, (out, err)
    assert w.show()['bau']['halter'] is None and not w.show()['bau']['wartende']
    # --env kommt an, Unbenanntes nicht (echte WMI-Huelle erbt keine Umgebung)
    p = w.lauf(a, 'bau', EXE, '-c',
               "import os; print('V1=' + str(os.environ.get('E9_TESTVAR')), "
               "'V2=' + str(os.environ.get('E9_ANDERE')), 'L=' + str(os.environ.get('KS_BAUPLATZ_LAUF')))",
               env=('E9_TESTVAR',), env_extra={'E9_TESTVAR': 'wert-7', 'E9_ANDERE': 'nicht-weitergeben'})
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'V1=wert-7' in out and 'V2=None' in out, (out, err)
    assert 'L=None' not in out
    # kaputte Ablage: 125, Befehl wird nicht gestartet
    gesund = (w.store / 'zustand.json').read_text(encoding='utf-8')
    (w.store / 'zustand.json').write_text('unlesbares JSON', encoding='utf-8')
    p = w.lauf(a, 'bau', EXE, '-c', schreibt)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'Ablage gestoert' in out + err, (out, err)
    # Der Hinweis der anderen Befehle kommt auch hier beim Rufer an (Audit a2c279b4a4f9).
    assert str(w.store) in out + err and '12f_bauplatz.md' in out + err, (out, err)
    assert not marke.exists()
    (w.store / 'zustand.json').write_text(gesund, encoding='utf-8')
    # spaete Huelle: der Rufer gibt nach der verkuerzten Kappe auf (Abbruch-Marke);
    # die danach doch startende Huelle startet nichts und belegt nichts
    vorher = w.lauf_ids()
    p = w.lauf(a, 'bau', EXE, '-c', schreibt, runner=PATCH_RUNNER,
               env_extra={'KS_T_KEINE_HUELLE': '1', 'KS_T_KAPPE': '.5'})
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'meldete sich nicht' in out + err, (out, err)
    lid = next(i for i in w.lauf_ids() if i not in vorher)
    assert (w.laeufe / lid / 'abbruch').exists()
    spaet = subprocess.run([EXE, '-c', ("import sys; sys.path.insert(0, sys.argv[1]); import bauplatz as b, "
                                        "bauplatz_lauf as L; b._exit(L.huelle_main(sys.argv[2]))"),
                            str(ROOT / 'scripts'), str(w.laeufe / lid)], check=False,
                           capture_output=True, text=True, timeout=30, **verborgen_kwargs())
    assert spaet.returncode == 125, (spaet.stdout, spaet.stderr)
    assert not marke.exists() and w.show()['bau']['halter'] is None
    assert w.ende(lid)['exit'] == 125
    # Fehler beim Job-Aufbau (Job() bzw. zuweisen() wirft): 125, Befehl laeuft nicht
    for name, patch in (('job', "class _K:\n    def __init__(self):\n        raise OSError('Job-Aufbau simuliert')\nL.Job = _K\n"),
                        ('zuweisen', "class _K(L.Job):\n    def zuweisen(self, pid):\n        raise OSError('zuweisen simuliert')\nL.Job = _K\n")):
        datei = w.path / f'patch_{name}.py'
        datei.write_text(patch, encoding='utf-8')
        p = w.lauf(a, 'bau', EXE, '-c', schreibt, runner=PATCH_RUNNER,
                   env_extra={'KS_T_HUELLEPATCH': str(datei)})
        out, err = p.communicate(timeout=60)
        assert p.returncode == 125 and 'simuliert' in out + err, (name, out, err)
        assert 'nichts laeuft ungeschuetzt' in out + err
        time.sleep(.3)  # ein faelschlich gestarteter Befehl haette seine Marke laengst gesetzt
        assert not marke.exists(), name
        assert w.show()['bau']['halter'] is None and not w.show()['bau']['wartende'], name


def test_T25(w):
    # Beispiel 23: "Gegeben #A wartet oder läuft mit `laufen`; wenn der Aufruf selbst beendet
    # wird, dann bleiben Reihe und Lauf bestehen, `nachsehen` zeigt das Ergebnis, `abbrechen`
    # aus As Sitzung oder Ticket beendet beides."
    # Faengt: Lauf stirbt mit dem Rufer, nachsehen ohne Ergebnis/Exit-Code.
    a = w.session()
    go, lauft = w.path / 'go', w.path / 'lauft'
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + "print('hallo-nachsehen', flush=True)\n"
                            + _warte_auf(go) + 'import sys; sys.exit(3)')
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    w.stop(p)  # der Aufruf selbst wird hart beendet
    assert w.show()['bau']['halter']['art'] == 'lauf'
    go.write_text('x')
    n = w.start(None, 'nachsehen', lid, runner=EXIT_RUNNER)
    out, err = n.communicate(timeout=60)
    assert n.returncode == 3 and 'hallo-nachsehen' in out and 'lauf-ende exit=3' in out, (out, err)
    assert w.show()['bau']['halter'] is None


def test_T25_abbrechen_wartende_huelle(w):
    # Beispiel 23 (abbrechen beendet beides): eine noch wartende Huelle.
    a, h = w.session(), w.session()
    marke = w.path / 'gestartet'
    assert w.run(h, 'belegen', 'bau', ticket=4505)[0] == 0
    p, lid = w.lauf_starten(a, 'bau', _marke(marke))
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Huelle wartet nicht', beobachte=p)
    w.stop(p)
    assert w.show()['bau']['wartende'][0]['lauf'] == lid  # Reihe bleibt ohne Rufer
    rc, out, err = w.run(a, 'abbrechen', lid, cwd=w.path)
    assert rc == 0, (out, err)
    until(lambda: not w.show()['bau']['wartende'], 'Warteplatz bleibt')
    assert not w._lebt_noch(w.huelle_ident(lid))
    assert w.ende(lid)['exit'] == 125 and not marke.exists()
    assert w.show()['bau']['halter']['ticket'] == 4505


def test_T25_abbrechen_ueberlebender(w):
    # Beispiel 23: abbrechen beendet auch eine Huelle, in der nur noch ein Ueberlebender haelt.
    a = w.session()
    code = _schlaefer(EXE) + "print('SCHLAEFER=%d' % q.pid, flush=True)\n"
    p, lid = w.lauf_starten(a, 'bau', code)
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Schlaefer fehlt', beobachte=p)
    w.merke(sp)
    until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'Ueberlebender nicht erkannt')
    rc, out, err = w.run(a, 'abbrechen', lid, cwd=w.path)
    assert rc == 0, (out, err)
    until(lambda: w.tot(sp), 'Ueberlebender lebt nach abbrechen')
    assert w.show()['bau']['halter'] is None
    p.communicate(timeout=60)
    # Runde 6 cr-4 (Auftrag Punkt 4, keine Abschwaechung): der Befehl war schon mit Exit 0 zu Ende, nur
    # der Ueberlebende wurde abgebrochen; dessen Exit-Code kommt an (vorher 125). T65 prueft 7 und 125.
    assert p.returncode == 0


def test_T25_nachsehen_huelle_tot(w):
    # Beispiel 23: nachsehen bei tot abgestuerzter Huelle ohne ende.json -> 125.
    a = w.session()
    go, lauft = w.path / 'go', w.path / 'lauft'
    _p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(go))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=_p)
    w.kill_huelle(lid)
    n = w.start(None, 'nachsehen', lid, runner=EXIT_RUNNER)
    out, err = n.communicate(timeout=60)
    assert n.returncode == 125 and 'ohne ende.json' in out + err, (out, err)
    assert w.ende(lid) is None


def test_T26(w):
    # Beispiel 24: "Gegeben #A läuft und #B wartet; wenn die Hülle hart stirbt, dann endet alles,
    # was im Job-Objekt des Laufs liegt, und #B erhält den Platz. Über WMI oder den
    # Aufgabenplaner gestartete Prozesse gehören nicht dazu."
    # Faengt: Waisen nach hartem Tod, haengender Platz, WMI-Prozess faelschlich im Job.
    a, b_ = w.session(), w.session()
    lauft = w.path / 'lauft'
    wmi = ("$r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
           "@{CommandLine=$env:E9C}; $r.ProcessId")
    code = (_schlaefer(EXE)
            + "print('ENKEL=%d' % q.pid, flush=True)\n"
            + f"r = subprocess.run(['powershell', '-NoProfile', '-Command', {wmi!r}], "
              f"env=dict(os.environ, E9C=subprocess.list2cmdline([sys.executable, '-c', "
              f"'import time; time.sleep(120)'])), capture_output=True, text=True, creationflags=0x08000000)\n"
            + "print('WMI=%s' % r.stdout.strip(), flush=True)\n"
            + "print('KIND=%d' % os.getpid(), flush=True)\n" + _marke(lauft) + _warte_auf(w.path / 'nie'))
    _p, lid = w.lauf_starten(a, 'bau', code)
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=_p)
    text = w.lauf_log(lid)
    enkel, kind, wmi_pid = _pids(text, 'ENKEL')[0], _pids(text, 'KIND')[0], _pids(text, 'WMI')[0]
    for pid in (enkel, kind, wmi_pid):
        w.merke(pid)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    w.kill_huelle(lid)
    until(lambda: w.tot(enkel) and w.tot(kind), 'Job-Baum lebt nach hartem Tod')
    acquired(waiter)
    assert w.show()['bau']['halter']['ticket'] == 4505
    assert not w.tot(wmi_pid), 'WMI-Prozess gehoert nicht in den Job'


def test_T26_ueberlebender_stirbt_mit_der_huelle(w):
    # Beispiel 24 (Befehl schon beendet, nur ein Ueberlebender haelt): der harte Tod der Huelle
    # beendet ihn, #B erhaelt den Platz.
    a, b_ = w.session(), w.session()
    _p, lid = w.lauf_starten(a, 'bau', _schlaefer(EXE) + "print('SCHLAEFER=%d' % q.pid, flush=True)\n")
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Schlaefer fehlt', beobachte=_p)
    w.merke(sp)
    until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'Ueberlebender nicht erkannt')
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    w.kill_huelle(lid)
    until(lambda: w.tot(sp), 'Ueberlebender lebt nach hartem Tod der Huelle')
    acquired(waiter)


def test_T27(w):
    # Beispiel 25: "Gegeben #As Lauf hat einen bekannten dauerhaften Hilfsdienst gestartet; wenn
    # der Befehl endet, dann lebt der Dienst weiter, wird mit Namen genannt, und der Platz ist
    # frei." Beispiel 32: "Gegeben #As Befehl endet, aber eine von ihm gestartete Engine
    # läuft noch; dann bleibt der Platz bis zu deren Ende gehalten, und die Ausgabe nennt sie."
    # Faengt: Platz frei trotz laufender Engine, Platz haengt wegen Dienst, Kommandozeile in
    # Ausgabe/Ablage, falsche Klassifizierung (echte Bildnamen an echten Prozessen).
    a = w.session()
    geheim = 'GEHEIM-ARG-4711'
    unbekannt = _kopie(w, 'EngineX.exe')
    code = _schlaefer(unbekannt, geheim) + "print('SCHLAEFER=%d' % q.pid, flush=True)\n"
    p, lid = w.lauf_starten(a, 'bau', code)
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Ueberlebender fehlt')
    w.merke(sp)
    ue = until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'Ueberlebender nicht in zeigen')
    assert ue == [{'name': 'EngineX.exe', 'pid': sp}]
    until(lambda: 'Lebenszeichen: Platz bau gehalten wegen EngineX.exe' in w.lauf_log(lid),
          'Lebenszeichen nennt den Ueberlebenden nicht')
    assert f'EngineX.exe (PID {sp})' in w.lauf_log(lid)
    assert p.poll() is None
    psutil.Process(sp).kill()
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and w.show()['bau']['halter'] is None, (out, err)
    # die Kommandozeile erscheint in keiner Ausgabe und nicht in der Ablage
    alles = out + err + w.lauf_log(lid) + (w.store / 'zustand.json').read_text() \
        + (w.store / 'ereignisse.jsonl').read_text()
    assert geheim not in alles


def test_T27_dienste_halten_nicht(w):
    # Beispiel 25 (Hilfsdienst): Ausnahmeliste, Compiler-Server und MSBuild-Knoten halten nicht,
    # leben weiter und sind namentlich genannt; ein dotnet.exe ohne Kennzeichen haelt.
    a = w.session()
    dienst = _kopie(w, 'UnityCrashHandler64.exe')
    dotnet = _kopie(w, 'dotnet.exe')
    msb = _kopie(w, 'MSBuild.exe')
    code = (_schlaefer(dienst) + "d1 = q.pid\n"
            + _schlaefer(dotnet, 'x/VBCSCompiler.dll') + "d2 = q.pid\n"
            + _schlaefer(msb, '/nodemode:1') + "d3 = q.pid\n"
            + "print('DIENSTE=%d DIENSTE=%d DIENSTE=%d' % (d1, d2, d3), flush=True)\n")
    p, lid = w.lauf_starten(a, 'bau', code)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    pids = _pids(out, 'DIENSTE')
    for pid in pids:
        w.merke(pid)
    assert len(pids) == 3 and all(not w.tot(x) for x in pids), 'Dienste muessen weiterleben'
    assert w.show()['bau']['halter'] is None
    for name, pid in (('UnityCrashHandler64.exe', pids[0]), ('dotnet.exe', pids[1]), ('MSBuild.exe', pids[2])):
        assert f'{name} (PID {pid})' in out
    assert 'VBCSCompiler.dll' not in out + err + w.lauf_log(lid) and '/nodemode' not in out + err
    # ein dotnet.exe ohne diese Kennzeichen haelt den Platz
    p, lid = w.lauf_starten(a, 'bau', _schlaefer(dotnet) + "print('SCHLAEFER=%d' % q.pid, flush=True)\n")
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Schlaefer fehlt', beobachte=p)
    w.merke(sp)
    ue = until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'dotnet.exe haelt nicht')
    assert ue == [{'name': 'dotnet.exe', 'pid': sp}]
    psutil.Process(sp).kill()
    p.communicate(timeout=60)
    assert w.show()['bau']['halter'] is None


def test_T27_klassifizierung_und_pid_liste(monkeypatch):
    # Plan Punkt 5: unlesbare Kommandozeile = haelt; Mitglieder aus der PID-Liste des Jobs,
    # auch mehr als in den ersten Puffer passen (ERROR_MORE_DATA); Job entschaerfen.
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bauplatz_lauf as L
    import job_objekt

    def unlesbar():
        raise psutil.AccessDenied(1)

    assert L.haelt_nicht('dotnet.exe', unlesbar) is False
    assert L.haelt_nicht('MSBuild.exe', unlesbar) is False
    assert L.haelt_nicht('python.exe', unlesbar) is False
    assert L.haelt_nicht(None, unlesbar) is False
    assert L.haelt_nicht('VBCSCompiler.exe', unlesbar) is True
    assert L.haelt_nicht('dotnet.exe', lambda: ['dotnet.exe', 'C:/x/VBCSCompiler.dll']) is True
    assert L.haelt_nicht('dotnet.exe', lambda: ['dotnet.exe', 'build', 'x.sln']) is False
    assert L.haelt_nicht('dotnet.exe', lambda: ['dotnet.exe', 'MSBuild.dll', '/nodemode:2']) is True
    assert L.haelt_nicht('dotnet.exe', lambda: ['dotnet.exe', 'MSBuild.dll', '/m']) is False
    assert L.haelt_nicht('MSBuild.exe', lambda: ['MSBuild.exe', '/nodemode:1']) is True
    assert L.haelt_nicht('conhost.exe', unlesbar) is True
    assert isinstance(L._fenster_titel({os.getpid()}), list)
    job = job_objekt.Job()
    kinder = []
    try:
        for _ in range(6):
            k = subprocess.Popen([EXE, '-c', 'import time; time.sleep(60)'],
                                 creationflags=0x00000004 | 0x08000000)
            kinder.append(k)
            job.zuweisen(k.pid)
            psutil.Process(k.pid).resume()

        def ruhig_gelesen():
            # ks-bau Lauf 52419337638: der conhost.exe eines Kinds kommt erst ms nach resume() in den
            # Job. Verglichen wird nur bei gleichem Bestand davor und danach, sonst neu lesen.
            vorher = set(job.pids())
            gelesen = set(job.pids(puffer=1))  # Puffer fuer 1 Eintrag: erzwingt ERROR_MORE_DATA
            if vorher != set(job.pids()):
                return None
            assert gelesen == vorher
            return gelesen

        klein = until(ruhig_gelesen, 'Bestand im Job wird nicht ruhig')
        assert {k.pid for k in kinder} <= klein
        job.entschaerfen()
        job.schliessen()
        time.sleep(.3)
        assert all(k.poll() is None for k in kinder), 'entschaerft: Schliessen beendet nichts'
        scharf = job_objekt.Job()  # bestehendes Verhalten unveraendert: Schliessen beendet
        z = subprocess.Popen([EXE, '-c', 'import time; time.sleep(60)'],
                             creationflags=0x00000004 | 0x08000000)
        kinder.append(z)
        scharf.zuweisen(z.pid)
        scharf.schliessen()
        until(lambda: z.poll() is not None, 'Schliessen beendet im scharfen Job nichts mehr')
    finally:
        for k in kinder:
            if k.poll() is None:
                k.kill()


def test_T28(w):
    # Beispiel 26: "Gegeben #A läuft mit `laufen bau`; wenn das Skript darin `belegen bau` ruft,
    # dann bekommt es sofort „hält der eigene Lauf schon“; für jede andere Stelle wird aus dem
    # Lauf heraus nichts belegt."
    # Faengt: Selbst-Verklemmung des Laufs, Platz an einen WMI-Nachfahren ohne Sitzung.
    a = w.session()
    skript, aussen = str(SCRIPT), w.path / 'aussen.txt'
    def ruf(*args):
        return (f"r = subprocess.run([sys.executable, {skript!r}, {', '.join(repr(x) for x in args)}, "
                f"'--ticket', '4567'], capture_output=True, text=True)\n"
                f"print('RC=%d %s' % (r.returncode, (r.stdout + r.stderr).replace(chr(10), ' ')), flush=True)\n")
    code = ("import subprocess, sys\n" + ruf('belegen', 'bau') + ruf('belegen', 'gui')
            + ruf('freigeben', 'bau')
            + f"r = subprocess.run([sys.executable, {skript!r}, 'laufen', 'gui', '--ohne-zeile', '--ticket', '4567', "
              f"'--', sys.executable, '-c', 'pass'], capture_output=True, text=True)\n"
              f"print('RC=%d %s' % (r.returncode, (r.stdout + r.stderr).replace(chr(10), ' ')), flush=True)\n"
            # Aufruf nach Ende des Zwischenprozesses: ein verwaister Nachfahre
            + "subprocess.Popen([sys.executable, '-c', "
              + repr("import subprocess, sys, time\ntime.sleep(.6)\n"
                     f"r = subprocess.run([sys.executable, {skript!r}, 'belegen', 'bau', '--ticket', '4567'], "
                     "capture_output=True, text=True)\n"
                     f"open({str(aussen)!r}, 'w').write('RC=%d %s' % (r.returncode, r.stdout + r.stderr))")
              + "], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n")
    code += _warte_auf(w.path / 'go')
    p, lid = w.lauf_starten(a, 'bau', code)
    until(lambda: aussen.exists() and w.lauf_log(lid).count('RC=') >= 4, 'Aufrufe aus dem Lauf fehlen', beobachte=p)
    zeilen = [x for x in w.lauf_log(lid).splitlines() if x.startswith('RC=')]
    assert zeilen[0].startswith('RC=4') and 'haelt der eigene Lauf schon' in zeilen[0], zeilen
    assert zeilen[1].startswith('RC=2') and 'wird nichts belegt' in zeilen[1], zeilen
    assert zeilen[2].startswith('RC=2') and 'gibt der Lauf selbst frei' in zeilen[2], zeilen
    assert zeilen[3].startswith('RC=125'), zeilen
    assert aussen.read_text().startswith('RC=4') and 'haelt der eigene Lauf schon' in aussen.read_text()
    s = w.show()
    assert s['gui']['halter'] is None and not s['gui']['wartende']  # nichts belegt
    assert s['bau']['halter']['lauf'] == lid  # nichts freigegeben
    (w.path / 'go').write_text('x')
    assert p.communicate(timeout=60)[0] and p.returncode == 0
    # unter laufen mess sind bau und gui gehalten
    code = ("import subprocess, sys\n" + ruf('belegen', 'bau') + ruf('belegen', 'gui') + ruf('belegen', 'mess'))
    p, lid = w.lauf_starten(a, 'mess', code)
    out, err = p.communicate(timeout=60)
    assert out.count('RC=4') == 3 and out.count('haelt der eigene Lauf schon') == 3, (out, err)


def test_T29(w):
    # Beispiel 27: "Gegeben #A braucht `bau` und `gui`; wenn #A `laufen mess` ruft, dann beginnt
    # der Lauf erst, wenn beide frei sind, und bis zu seinem Ende bekommt niemand `bau` oder `gui`."
    # Faengt: Halb-Belegung (nur bau), Vorrang fuer spaetere bau/gui-Anfragen, Start vor Freigabe.
    a, x, y, z, n = [w.session() for _ in range(5)]
    marke, go = w.path / 'gestartet', w.path / 'go'
    assert w.run(x, 'belegen', 'bau', ticket=4001)[0] == 0
    assert w.run(y, 'belegen', 'gui', ticket=4002)[0] == 0
    p, lid = w.lauf_starten(a, 'mess', _marke(marke) + _warte_auf(go))
    until(lambda: w.show()['mess']['wartende'], 'mess wartet nicht')
    waiter = w.start(z, 'belegen', 'bau', ticket=4003)
    w.queue(1)
    assert w.run(x, 'freigeben', 'bau', ticket=4001)[0] == 0
    time.sleep(.5)
    s = w.show()
    assert s['bau']['halter'] is None and len(s['bau']['wartende']) == 1, 'bau darf nicht vor mess vergeben werden'
    assert not marke.exists() and waiter.poll() is None
    assert w.run(y, 'freigeben', 'gui', ticket=4002)[0] == 0
    until(marke.exists, 'mess-Lauf startet nicht')
    assert w.show()['mess']['halter']['lauf'] == lid
    assert w.run(n, 'belegen', 'bau', '--nicht-warten', ticket=4004)[0] == 3
    assert w.run(n, 'belegen', 'gui', '--nicht-warten', ticket=4004)[0] == 3
    assert waiter.poll() is None
    go.write_text('x')
    assert p.communicate(timeout=60)[0] is not None and p.returncode == 0
    acquired(waiter)


def test_T30(w):
    # Beispiel 33: "Gegeben die Sitzung von #A hält `bau` von Hand; wenn ihr `laufen` nie drankommen
    # könnte (dieselbe Stelle, `mess`, oder ein `mess` wartet vorne), dann endet es mit „erst
    # freigeben“ statt zu warten."
    # Faengt: Selbst-Verklemmung (Lauf wartet auf die eigene Hand-Belegung), mess spaeter im Takt,
    # Hand-Warteplatz derselben Stelle blockiert die eigene Huelle.
    s, f, m, o = [w.session() for _ in range(4)]
    marke = w.path / 'gestartet'
    # (a) dieselbe Stelle, und mess
    assert w.run(s, 'belegen', 'bau', ticket=4001)[0] == 0
    for stelle in ('bau', 'mess'):
        p = w.lauf(s, stelle, EXE, '-c', _marke(marke), ticket=4001)
        out, err = p.communicate(timeout=60)
        assert p.returncode == 125 and 'erst freigeben' in out + err, (stelle, out, err)
    assert not marke.exists() and not w.show()['bau']['wartende'] and not w.show()['mess']['wartende']
    assert w.run(s, 'freigeben', 'bau', ticket=4001)[0] == 0
    # (b) mess kommt erst waehrend des Wartens: s haelt gui, f haelt bau, s' laufen bau wartet
    assert w.run(s, 'belegen', 'gui', ticket=4001)[0] == 0
    assert w.run(f, 'belegen', 'bau', ticket=4002)[0] == 0
    p, _lid = w.lauf_starten(s, 'bau', _marke(marke), ticket=4001)
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Lauf wartet nicht', beobachte=p)
    mw = w.start(m, 'belegen', 'mess', ticket=4003)
    until(lambda: w.show()['mess']['wartende'], 'mess wartet nicht')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'erst freigeben' in out + err, (out, err)
    assert not marke.exists() and not any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende'])
    w.stop(mw)
    assert w.run(m, 'freigeben', 'mess', ticket=4003)[0] == 0
    assert w.run(s, 'freigeben', 'gui', ticket=4001)[0] == 0
    # (c) eigener Hand-Warteplatz derselben Stelle wird ersetzt, ein fremder bleibt
    assert w.run(s, 'belegen', 'bau', '--nicht-warten', ticket=4001)[0] == 3
    ow = w.start(o, 'belegen', 'bau', ticket=4005)
    until(lambda: len(w.show()['bau']['wartende']) == 2, 'fremder Warteplatz fehlt')
    p, _lid = w.lauf_starten(s, 'bau', _marke(marke), ticket=4001)
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Lauf wartet nicht', beobachte=p)
    wartende = w.show()['bau']['wartende']
    assert [x['ticket'] for x in wartende] == [4005, 4001]
    assert wartende[1]['art'] == 'lauf' and wartende[0].get('art') != 'lauf'
    assert any(e['ereignis'] == 'warte-ende' and e['grund'] == 'durch laufen ersetzt'
               and e['ticket'] == 4001 for e in w.events())
    assert w.run(f, 'freigeben', 'bau', ticket=4002)[0] == 0
    assert ow.poll() is None or ow.returncode == 0
    assert w.show()['bau']['halter']['ticket'] == 4005


def test_T31(w):
    # Beispiel 28: "Gegeben die Sitzung von #A endet; wenn ihre Hülle noch wartet, dann startet
    # nichts und der Platz bleibt nicht bei ihr; läuft sie schon, dann läuft sie zu Ende und gibt frei."
    # Faengt: Platz bei toter Sitzung, Lauf stirbt mit der Sitzung, Uebergabe an tote wartende
    # Huelle startet, Sitzungs-Pruefung ohne Agent-Kette.
    s, h = w.session(), w.session()
    marke, go = w.path / 'gestartet', w.path / 'go'
    # (a) wartende Huelle endet
    assert w.run(h, 'belegen', 'bau', ticket=4505)[0] == 0
    p, lid = w.lauf_starten(s, 'bau', _marke(marke))
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Huelle wartet nicht', beobachte=p)
    w.stop(s)
    until(lambda: w.ende(lid), 'wartende Huelle endet nicht')
    assert w.ende(lid)['exit'] == 125 and not marke.exists()
    assert w.run(h, 'freigeben', 'bau', ticket=4505)[0] == 0
    assert w.show()['bau']['halter'] is None and not w.show()['bau']['wartende']
    # (b) laufende Huelle laeuft zu Ende
    s2 = w.session()
    p, lid = w.lauf_starten(s2, 'bau', _marke(marke) + _warte_auf(go))
    until(marke.exists, 'Befehl laeuft nicht', beobachte=p)
    w.stop(s2)
    time.sleep(.6)  # mehrere Takte: die Huelle haengt nicht an der Sitzung
    assert w.ende(lid) is None and w.show()['bau']['halter']['lauf'] == lid
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'lauf-ende exit=0' in out, (out, err)
    assert w.show()['bau']['halter'] is None
    # (c) Uebergabe durch einen Programmstand ohne Sitzungs-Pruefung an eine tote wartende
    # Huelle: sie gibt zurueck, ohne zu starten (Warte-Pruefung blind gestellt, damit die
    # Uebergabe sicher vor ihrer eigenen Erkennung kommt; die Start-Pruefung bleibt echt)
    marke.unlink()
    s3, h2 = w.session(), w.session()
    blind = w.path / 'blind'
    blind.write_text('x')
    patch = w.path / 'patch_blind.py'
    patch.write_text("_o = L._sitzung_lebt\n"
                     "def _blind(auftrag, wo):\n"
                     f"    if wo == 'warten' and os.path.exists({str(blind)!r}):\n"
                     "        return True\n"
                     "    return _o(auftrag, wo)\n"
                     "L._sitzung_lebt = _blind\n", encoding='utf-8')
    assert w.run(h2, 'belegen', 'bau', ticket=4506)[0] == 0
    p, lid = w.lauf_starten(s3, 'bau', _marke(marke), runner=PATCH_RUNNER,
                            env_extra={'KS_T_HUELLEPATCH': str(patch)})
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Huelle wartet nicht', beobachte=p)
    w.stop(s3)
    assert w.run(h2, 'freigeben', 'bau', ticket=4506)[0] == 0
    until(lambda: w.ende(lid), 'Huelle endet nicht')
    assert w.ende(lid)['exit'] == 125 and not marke.exists()
    assert 'Platz wird zurueckgegeben' in w.lauf_log(lid) or 'Sitzung beendet' in w.lauf_log(lid)
    assert w.show()['bau']['halter'] is None
    # (d) ohne Agent-Kette (Aufruf ueber ein Shell-Skript nachgestellt: Namens-Naht statt bash):
    # laeuft, sagt das laut, prueft keine Sitzung
    p = w.lauf(None, 'bau', EXE, '-c', _marke(marke) + "print('ohne-kette')", names=_neutral())
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'ohne-kette' in out and marke.exists(), (out, err)
    assert 'ohne Sitzungs-Pruefung' in err
    assert [e for e in w.events() if e.get('art') == 'lauf' and e['ereignis'] == 'belegt'][-1]['sitzung'] is None


def test_T32(w):
    # Beispiel 31 (zweiter Halbsatz): "auch nach erzwungenem Lösen entfernt As Lauf-Ende keinen
    # fremden Eintrag." Beispiel 34 (letzter Satz): "Auch ein erzwungenes `freigeben` beendet
    # As Lauf nicht."
    # Faengt: Lauf-Ende entfernt den Eintrag des Nachfolgers, Zwangs-Freigabe beendet den Befehl.
    a, b_, pl = w.session(), w.session(), w.session()
    go, lauft = w.path / 'go', w.path / 'lauft'
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(go) + "print('lief-weiter')")
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    rc, out, err = w.run(pl, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'test',
                         ticket=1358)
    assert rc == 0, (out, err)
    acquired(waiter)
    assert p.poll() is None and w.show()['bau']['halter']['ticket'] == 4505
    assert any(e['ereignis'] == 'erzwungen' and e['halter_lebte'] and e.get('lauf') == lid for e in w.events())
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'lief-weiter' in out, (out, err)
    assert w.show()['bau']['halter']['ticket'] == 4505  # fremder Eintrag bleibt


def test_T33(w):
    # Beispiel 29: "Gegeben #A hält `bau` von Hand; wenn ein `belegen`-Aufruf von A unterbrochen
    # wird, dann nennt die Meldung die Belegung und rät nicht zum Freigeben."
    # Faengt: Rat zum Freigeben bei einem Halter, Warteplatz-Hinweis ohne Warteplatz.
    a, b_, c = w.session(), w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    rc, out, err = w.run(a, 'belegen', 'bau', runner=INTR_RUNNER)
    assert rc == 2 and 'belegt' in out + err and 'freigeben' not in out + err, (out, err)
    assert w.show()['bau']['halter']['ticket'] == 4567
    assert w.run(b_, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    rc, out, err = w.run(b_, 'belegen', 'bau', ticket=4505, runner=INTR_RUNNER)
    assert rc == 2 and 'Warteplatz bleibt' in err and 'freigeben bau' in err, (out, err)
    rc, out, err = w.run(c, 'belegen', 'gui', ticket=4506, runner=INTR_RUNNER)
    assert rc == 2 and 'Stand mit zeigen pruefen' in err and 'freigeben' not in err, (out, err)


def test_T34(w):
    # Beispiel 30: "Gegeben zwei Helfer von #B teilen einen Warteplatz und einer wartet; wenn der
    # andere ihn freigibt, dann endet der wartende Aufruf mit Hinweis und reiht sich nicht neu ein."
    # Faengt: Neueinreihen mit neuer Nummer nach fremder Freigabe.
    a, b_ = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    wartend = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    assert w.run(b_, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3  # zweiter Helfer
    assert w.run(b_, 'freigeben', 'bau', ticket=4505)[0] == 0
    out, err = wartend.communicate(timeout=15)
    assert wartend.returncode == 6 and 'nicht mehr da' in out + err, (out, err)
    assert not w.show()['bau']['wartende']
    assert len([e for e in w.events() if e['ereignis'] == 'wartet' and e['ticket'] == 4505]) == 1


def test_T35(w):
    # Beispiel 31 (erster Halbsatz): "Gegeben #A läuft mit `laufen`; wenn ein Ticket mit altem
    # Programm-Stand `belegen` auf dieselbe Stelle ruft, dann wartet es" (alter Stand nachgestellt
    # durch `belegen`, das Lauf-Eintraege nicht kennt).
    # Faengt: Platz fuer ein fremdes belegen waehrend des Laufs.
    a, b_ = w.session(), w.session()
    go, lauft = w.path / 'go', w.path / 'lauft'
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(go))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    rc, out, err = w.run(b_, 'belegen', 'bau', '--nicht-warten', ticket=4505)
    assert rc == 3 and '#4567' in out, (out, err)
    assert w.show()['bau']['halter']['lauf'] == lid and len(w.show()['bau']['wartende']) == 1
    go.write_text('x')
    assert p.communicate(timeout=60)[0] is not None
    assert w.show()['bau']['halter']['ticket'] == 4505  # Uebergabe nach dem Lauf-Ende


def test_T36(w):
    # Beispiel 34: "Gegeben #A läuft mit `laufen` und #B wartet; wenn #B `abbrechen` mit As
    # Lauf-Nummer ruft, dann wird es abgelehnt und A läuft weiter; eine Nachfolge-Sitzung von #A
    # darf abbrechen. Auch ein erzwungenes `freigeben` beendet As Lauf nicht."
    # Faengt: fremder Abbruch, --ticket ueberstimmt den Ticket-Ordner, Zwangs-Freigabe beendet Lauf.
    a, b_, n, pl = [w.session() for _ in range(4)]
    dach = w.path / 'dach'
    (dach / '4999').mkdir(parents=True)
    env = {'KS_TICKET_WORKTREES': str(dach)}
    go, lauft = w.path / 'go', w.path / 'lauft'
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(go))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    # fremde Sitzung, fremdes Ticket
    rc, out, err = w.run(b_, 'abbrechen', lid, ticket=4505, cwd=w.path)
    assert rc == 5 and 'gehoert #4567' in out + err, (out, err)
    # --ticket ueberstimmt den Ticket-Ordner nicht (Ordner 4999 gilt)
    rc, out, err = w.run(b_, 'abbrechen', lid, ticket=4567, cwd=dach / '4999', env_extra=env)
    assert rc == 5, (out, err)
    assert p.poll() is None and w.show()['bau']['halter']['lauf'] == lid
    # erzwungenes freigeben beendet den Prozess nicht
    assert w.run(pl, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'x', ticket=1358)[0] == 0
    acquired(waiter)
    assert p.poll() is None and not lauft.parent.joinpath('ende').exists()
    # Nachfolge-Sitzung desselben Tickets darf abbrechen
    rc, out, err = w.run(n, 'abbrechen', lid, ticket=4567, cwd=w.path)
    assert rc == 0, (out, err)
    out, err = p.communicate(timeout=60)
    assert w.ende(lid)['exit'] == 125 and p.returncode == 125, (out, err)
    # gleiche Sitzung (anderes Ticket) darf abbrechen
    p2, lid2 = w.lauf_starten(a, 'gui', _warte_auf(w.path / 'nie'))
    rc, out, err = w.run(a, 'abbrechen', lid2, ticket=4505, cwd=w.path)
    assert rc == 0, (out, err)
    p2.communicate(timeout=60)


def test_T37(w):
    # Beispiel 24 (Satz 1, wartende Huelle): "wenn die Hülle hart stirbt, dann endet alles, was im
    # Job-Objekt des Laufs liegt, und #B erhält den Platz."
    # Faengt: Uebergabe an eine tote wartende Huelle, haengende Reihe, Start nach dem Tod.
    a, s, b_ = w.session(), w.session(), w.session()
    marke = w.path / 'gestartet'
    assert w.run(a, 'belegen', 'bau', ticket=4001)[0] == 0
    _p, lid = w.lauf_starten(s, 'bau', _marke(marke))
    until(lambda: any(x.get('art') == 'lauf' for x in w.show()['bau']['wartende']), 'Huelle wartet nicht', beobachte=_p)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    until(lambda: len(w.show()['bau']['wartende']) == 2, 'B wartet nicht')
    w.kill_huelle(lid)
    assert w.run(a, 'freigeben', 'bau', ticket=4001)[0] == 0
    acquired(waiter)
    ev = [e for e in w.events() if e.get('lauf') == lid]
    assert any(e['ereignis'] == 'warte-ende' and e['grund'] == 'Sitzung beendet' for e in ev)
    assert not any(e['ereignis'] == 'belegt' for e in ev) and not marke.exists()
    assert w.show()['bau']['halter']['ticket'] == 4505


def test_T38(w):
    # Beispiel 32 (Ausgabe nennt, was haelt): "dann bleibt der Platz bis zu deren Ende gehalten, und
    # die Ausgabe nennt sie." Plan Punkt 18: das Lebenszeichen nennt die Fenstertitel der Prozesse
    # im Job; die Titel-Abfrage ist die Test-Naht, beendet wird nichts.
    # Faengt: stiller Dialog-Haenger, Titel-Zeile ohne Fenster, Beenden durch das Lebenszeichen.
    a = w.session()
    fenster, go, lauft = w.path / 'fenster', w.path / 'go', w.path / 'lauft'
    patch = w.path / 'patch_fenster.py'
    patch.write_text(f"L._fenster_titel = lambda pids: (['Project Change Required'] "
                     f"if os.path.exists({str(fenster)!r}) else [])\n", encoding='utf-8')
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(go), runner=PATCH_RUNNER,
                            env_extra={'KS_T_HUELLEPATCH': str(patch)})
    until(lambda: 'Lebenszeichen: Lauf' in w.lauf_log(lid), 'kein Lebenszeichen', beobachte=p)
    assert 'Fenster:' not in w.lauf_log(lid)
    fenster.write_text('x')
    until(lambda: "Fenster: 'Project Change Required'" in w.lauf_log(lid), 'Fenstertitel fehlt')
    assert p.poll() is None and not w.ende(lid)  # nichts beendet
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and "Project Change Required" in out, (out, err)


def test_T39(w):
    # Beispiel 10 (zweiter Satz): "wenn danach der Planer A’s Platz erzwungen löst, dann ist der
    # Platz frei, das Programm meldet laut „Zeile an #1358 nicht geschrieben“ und zählt den Fehler."
    # Plan Punkt 19: gezaehlte alte Versandfehler meldet nur noch zeigen.
    # Faengt: Meldung bei jedem belegen/freigeben/auswerten, fehlende Zahl/Zeitpunkt bei zeigen.
    a, pl = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    (w.store / 'fehler.jsonl').write_text(
        ''.join(json.dumps({'zeit': z, 'ereignis': 'versand-fehler', 'ticket': 1358}) + '\n'
                for z in ('2026-12-20T10:00:00+00:00', '2026-12-21T11:12:13+00:00')), encoding='utf-8')
    for args in (('belegen', 'bau'), ('freigeben', 'bau'), ('auswerten', '--seit', '2026-12-01')):
        rc, out, err = w.run(a, *args)
        assert 'protokollierte Versandfehler' not in out + err, (args, err)
    assert w.run(a, 'freigeben', 'bau')[0] in (0, 2)
    rc, out, err = w.run(None, 'zeigen')
    assert rc == 0 and '2 protokollierte Versandfehler' in err and '2026-12-21T11:12:13+00:00' in err, err
    rc, out, err = w.run(None, 'zeigen', '--json')
    assert rc == 0 and json.loads(out)['bau']['halter'] is None and 'protokollierte' in err
    # ein gerade scheiternder Versand meldet weiter sofort
    assert w.run(a, 'belegen', 'bau')[0] == 0
    rc, out, err = w.run(pl, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'x',
                         ticket=1358, send='fail')
    assert rc == 0 and 'Zeile an #1358 nicht geschrieben' in err
    rc, out, err = w.run(None, 'zeigen')
    assert '3 protokollierte Versandfehler' in err, err
    # Punkt 15: Hilfe von zeigen
    hilfe = subprocess.run([EXE, str(SCRIPT), 'zeigen', '--help'], check=False, capture_output=True, text=True,
                           timeout=30, **verborgen_kwargs())
    assert 'sagt nicht, ob etwas laeuft' in ' '.join(hilfe.stdout.split())


# ---- E9 Runde 2 (Audit e5c4a1f4e9ce): der Platz wird erst freigegeben, wenn das Job-Objekt
# nachweislich leer, bewusst entschaerft oder beendet ist, auf jedem Weg. Fehler werden ueber die
# Huellen-Test-Naht (KS_T_HUELLEPATCH, laeuft in der echten Huelle) eingespritzt.
# V3-Abweichung: Wartetakt .2 s / Puls .08 s des Test-Runners statt 5/300 s, damit Takt und
# Lebenszeichen ohne minutenlange Wartezeit beobachtbar sind (kein Produkt-Timer).
POPEN_FEHLER = (
    "import subprocess\n_P = subprocess.Popen\n"
    "class _K(_P):\n"
    "    def wait(self, timeout=None):\n"
    "        if timeout is not None and os.path.exists({boom!r}):\n"
    "            raise RuntimeError('Fehler nach dem Start eingespritzt')\n"
    "        return super().wait(timeout)\n"
    "L.subprocess.Popen = _K\n")


def _patch(w, name, code):
    datei = w.path / f'patch_{name}.py'
    datei.write_text(code, encoding='utf-8')
    return {'KS_T_HUELLEPATCH': str(datei)}


def _kind(w, lid):
    pid = until(lambda: next(iter(_pids(w.lauf_log(lid), 'KIND')), None), 'KIND fehlt')
    w.merke(pid)
    return pid


KIND_CODE = "import os\nprint('KIND=%d' % os.getpid(), flush=True)\n"


def test_T40(w):
    # Beispiel 24 (Runde 2, gpt-6.1-sol Kern :696): "Gegeben #A läuft und #B wartet; wenn die Hülle
    # hart stirbt, dann endet alles, was im Job-Objekt des Laufs liegt, und #B erhält den Platz."
    # Fehler nach dem Befehlsstart: erst Job beenden und warten, dann freigeben, dann ende.json.
    # Faengt: Platz geht an #B, waehrend der Befehl noch lebt (Job offen).
    a, b_ = w.session(), w.session()
    lauft, boom = w.path / 'lauft', w.path / 'boom'
    code = KIND_CODE + _marke(lauft) + _warte_auf(w.path / 'nie')
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER,
                            env_extra=_patch(w, 'T40', POPEN_FEHLER.format(boom=str(boom))))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    kind = _kind(w, lid)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    boom.write_text('x')
    acquired(waiter)
    assert w.tot(kind), 'Platz frei, obwohl der Befehl noch lebt'
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125, (out, err)
    assert 'Fehler nach dem Befehlsstart' in w.lauf_log(lid)
    assert w.ende(lid)['exit'] == 125
    assert w.show()['bau']['halter']['ticket'] == 4505


def test_T40_job_nicht_beendbar(w):
    # Beispiel 24 (Runde 2): ist der Job nicht beendbar, bleibt der Platz gehalten, bis die Huelle
    # endet, laut gemeldet; danach beendet das Schliessen des Jobs den Baum, der Platz wird bereinigt.
    # Faengt: Freigabe trotz nicht beendbarem Job.
    a = w.session()
    lauft, boom = w.path / 'lauft', w.path / 'boom'
    patch = (POPEN_FEHLER.format(boom=str(boom))
             + "class _J(L.Job):\n    def beenden(self):\n        raise OSError('beenden eingespritzt')\n"
               "L.Job = _J\n")
    code = KIND_CODE + _marke(lauft) + _warte_auf(w.path / 'nie')
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=_patch(w, 'T40b', patch))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    kind = _kind(w, lid)
    h = w.huelle_ident(lid)
    boom.write_text('x')
    until(lambda: w.ende(lid), 'ende.json fehlt')
    log = w.lauf_log(lid)
    assert 'Job nicht beendbar' in log and 'Platz bleibt gehalten' in log, log
    eintrag = [e for e in w.zustand()['eintraege'] if e.get('lauf') == lid]
    assert eintrag and eintrag[0]['zustand'] == 'belegt', 'Platz nicht mehr gehalten'
    until(lambda: not w._lebt_noch(h), 'Huelle lebt noch')
    until(lambda: w.tot(kind), 'Baum lebt nach dem Ende der Huelle')
    assert w.show()['bau']['halter'] is None
    assert 'tot-frei' in [e['ereignis'] for e in w.events()]
    assert p.communicate(timeout=60)[0] is not None


def test_T41(w):
    # Beispiel 24 (Runde 2, cr-7): "wenn die Hülle hart stirbt, dann endet alles, was im Job-Objekt
    # des Laufs liegt" - das Gegenstueck: ein gescheitertes Schreiben (Ausgabe, Lebenszeichen,
    # Fenstertitel) beendet nie einen Lauf; Exit-Code und ende.json bleiben.
    # Faengt: Lauf stirbt mit der Huelle, weil say/Lebenszeichen einen OSError wirft.
    a = w.session()
    lauft, go, fertig, aus = (w.path / n for n in ('lauft', 'go', 'fertig', 'ausgefallen'))
    patch = ("_o = open\n"
             "class _W:\n"
             "    def __init__(self, f):\n        self._f = f\n"
             "    def write(self, d):\n"
             "        if b'Lebenszeichen' in d or b'Fenster:' in d:\n"
             f"            _o({str(aus)!r}, 'a').write('x')\n"
             "            raise OSError('Ausgabe eingespritzt')\n"
             "        return self._f.write(d)\n"
             "    def fileno(self):\n        return self._f.fileno()\n"
             "    def __enter__(self):\n        return self\n"
             "    def __exit__(self, *a):\n        self._f.close()\n"
             "L.open = lambda *a, **k: _W(_o(*a, **k)) if 'ausgabe.log' in str(a[0]) else _o(*a, **k)\n"
             "def _titel(pids):\n    raise RuntimeError('Fenstertitel eingespritzt')\n"
             "L._fenster_titel = _titel\n")
    code = _marke(lauft) + _warte_auf(go) + _marke(fertig)
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=_patch(w, 'T41', patch))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    until(aus.exists, 'kein Schreibfehler eingespritzt')
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    assert fertig.exists(), 'der Befehl wurde beendet'
    assert w.ende(lid)['exit'] == 0 and w.show()['bau']['halter'] is None


def test_T42(w):
    # Beispiel 32 (Runde 2, cr-2): "Gegeben #As Befehl endet, aber eine von ihm gestartete Engine
    # läuft noch; dann bleibt der Platz bis zu deren Ende gehalten, und die Ausgabe nennt sie."
    # Fehler beim Setzen des Zusatzfelds `ueberlebende` werden gemeldet, beenden nichts, der Exit-Code
    # bleibt; kurze Sperren (PermissionError) werden wiederholt.
    # Faengt: Lauf stirbt am Zusatzfeld, Exit-Code verfaelscht, Sperre nicht wiederholt.
    a = w.session()
    patch = ("_o = L._ueberlebende_setzen\n_n = [0]\n"
             "def _s(root, auftrag, st, liste):\n"
             "    if liste:\n"
             "        _n[0] += 1\n"
             "        if _n[0] <= 3:\n            raise PermissionError('Sperre eingespritzt')\n"
             "    else:\n        raise OSError('Ablage eingespritzt')\n"
             "    return _o(root, auftrag, st, liste)\n"
             "L._ueberlebende_setzen = _s\n")
    code = _schlaefer(EXE) + "print('SCHLAEFER=%d' % q.pid, flush=True)\nsys.exit(5)\n"
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=_patch(w, 'T42', patch))
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Schlaefer fehlt', beobachte=p)
    w.merke(sp)
    until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'Zusatzfeld nach Sperre nicht gesetzt')
    assert w.show()['bau']['halter']['lauf'] == lid
    w._toeten(*w.fremd[-1])
    out, err = p.communicate(timeout=60)
    assert p.returncode == 5, (out, err)
    assert 'Zusatzfeld ueberlebende nicht gesetzt' in w.lauf_log(lid)
    assert w.show()['bau']['halter'] is None


def test_T43(monkeypatch):
    # Beispiel 32 (Runde 2, cr-3): "dann bleibt der Platz bis zu deren Ende gehalten".
    # "Nichts haelt mehr" gilt nur nach einem Durchgang ohne verschwundene PID; sonst fragt die
    # Huelle den Job erneut. Faengt: Platz frei, weil ein lebender Prozess im ersten Durchgang
    # als verschwunden galt.
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bauplatz_lauf as L
    import job_objekt
    job = job_objekt.Job()
    k = subprocess.Popen([EXE, '-c', 'import time; time.sleep(60)'], creationflags=0x08000000)
    try:
        job.zuweisen(k.pid)
        aufrufe, echt, echt_pids = [0], L._prozess_name, job.pids

        def pids(*a, **kw):
            aufrufe[0] += 1
            return echt_pids(*a, **kw)

        def name(pid):
            if aufrufe[0] == 1:
                raise psutil.NoSuchProcess(pid)
            return echt(pid)

        monkeypatch.setattr(job, 'pids', pids)
        monkeypatch.setattr(L, '_prozess_name', name)
        halten, _dienste = L._ueberlebende(job, -1)
        assert aufrufe[0] >= 2 and k.pid in [p for _, p in halten], (aufrufe, halten)
    finally:
        k.kill()
        k.wait(timeout=10)
        job.schliessen()


def test_T44(w):
    # Beispiel 33 (Runde 2, gemini): "wenn ihr `laufen` nie drankommen könnte [...], dann endet es
    # mit „erst freigeben“ statt zu warten." Wurde der eigene Eintrag inzwischen belegt, geht er
    # ueber den normalen Freigabe-Weg zurueck (Ereignis frei, Uebergabe an den naechsten).
    # Faengt: warte-ende auf einem belegten Eintrag, offenes Belegt-Intervall, Wartender rueckt nicht nach.
    a, b_, c = w.session(), w.session(), w.session()
    patch = ("def _s(entries, auftrag):\n"
             "    if any(e.get('lauf') == auftrag['id'] and e['zustand'] == 'belegt' for e in entries):\n"
             "        return 'erst freigeben: eingespritzt'\n"
             "    return None\n"
             "L._selbstverklemmung = _s\n")
    assert w.run(b_, 'belegen', 'bau', ticket=4505)[0] == 0
    p, lid = w.lauf_starten(a, 'bau', "pass\n", runner=PATCH_RUNNER, env_extra=_patch(w, 'T44', patch))
    w.queue(1)
    waiter = w.start(c, 'belegen', 'bau', ticket=4600)
    w.queue(2)
    assert w.run(b_, 'freigeben', 'bau', ticket=4505)[0] == 0
    acquired(waiter)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'erst freigeben' in out + err, (out, err)
    folge = [e['ereignis'] for e in w.events() if e.get('lauf') == lid]
    assert folge == ['wartet', 'belegt', 'frei'], folge
    assert w.show()['bau']['halter']['ticket'] == 4600


def test_T45(w):
    # Beispiel 22 (Runde 2, cr-1): "Gegeben der Lauf kann nicht sicher starten; wenn #A `laufen`
    # ruft, dann läuft nichts ungeschützt" - der Programmpfad wird absolut im Auftrag gespeichert,
    # weil die Huelle aus einem anderen Arbeitsordner startet.
    # Faengt: relativer Programmpfad im Auftrag.
    a = w.session()
    kopie = _kopie(w, 'e9rel.exe')
    p = w.lauf(a, 'bau', './bin/e9rel.exe', '-c', 'pass', runner=PATCH_RUNNER, cwd=w.path,
               env_extra={'KS_T_KEINE_HUELLE': '1', 'KS_T_KAPPE': '.5'})
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125, (out, err)
    lid = w.lauf_ids()[-1]
    befehl = json.loads((w.laeufe / lid / 'auftrag.json').read_text(encoding='utf-8'))['befehl']
    assert os.path.isabs(befehl[0]) and Path(befehl[0]).samefile(kopie), befehl


def test_T46(w):
    # Beispiel 21 (Runde 2, cr-4): "die Ausgabe erscheint beim Aufruf" mit der Umgebung des Auftrags -
    # `--env` wird ohne Ruecksicht auf Gross-/Kleinschreibung zusammengefuehrt, kein doppelter Schluessel.
    # Faengt: zwei Schluessel E9_CASEVAR und E9_CaseVar in der Befehls-Umgebung.
    a = w.session()
    spur = w.path / 'env_schluessel.json'
    patch = ("os.environ['E9_CASEVAR'] = 'alt'\n_P = L.subprocess.Popen\n"
             "class _K(_P):\n"
             "    def __init__(self, *a, **k):\n"
             f"        open({str(spur)!r}, 'w').write(json.dumps(sorted(x for x in k['env'] if x.upper() == 'E9_CASEVAR')))\n"
             "        super().__init__(*a, **k)\n"
             "L.subprocess.Popen = _K\n")
    p = w.lauf(a, 'bau', EXE, '-c', "import os; print('V=' + os.environ.get('E9_CASEVAR', '?'))",
               env=('KS_BAUPLATZ_TEST_DIR', 'E9_CaseVar'), env_extra={'E9_CaseVar': 'neu', **_patch(w, 'T46', patch)},
               runner=PATCH_RUNNER)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'V=neu' in out, (out, err)
    assert json.loads(spur.read_text(encoding='utf-8')) == ['E9_CaseVar']


def test_T47(w):
    # Beispiel 23 (Runde 2, cr-5): "`nachsehen` zeigt das Ergebnis" - eigene Fehler von nachsehen (und
    # laufen) enden mit 125, nicht mit 1, das ein Befehl selbst liefern kann.
    # Faengt: Exit 1 bei unlesbarer Lauf-Ablage.
    lid = '4567-abcdef'
    (w.laeufe / lid).mkdir(parents=True)
    (w.laeufe / lid / 'auftrag.json').write_text(json.dumps({'id': lid}), encoding='utf-8')
    (w.laeufe / lid / 'huelle.json').write_text('kaputt', encoding='utf-8')
    rc, out, err = w.run(None, 'nachsehen', lid, runner=EXIT_RUNNER)
    assert rc == 125 and 'Ablage gestoert' in out + err, (rc, out, err)


def test_T48(w):
    # Beispiel 23 (Runde 2, cr-6): "`abbrechen` aus As Sitzung oder Ticket beendet beides" - aber nicht
    # aus dem eigenen Lauf heraus: klare Ablehnung wie belegen/freigeben/laufen (Beispiel 26), nichts
    # wird beendet. Faengt: der Lauf bricht sich selbst ab und stirbt mit seiner Huelle.
    a = w.session()
    fertig = w.path / 'fertig'
    code = ("import os, subprocess, sys\n"
            f"r = subprocess.run([sys.executable, {str(SCRIPT)!r}, 'abbrechen', os.environ['KS_BAUPLATZ_LAUF'], "
            "'--ticket', '4567'], capture_output=True, text=True)\n"
            "print('RC=%d %s' % (r.returncode, (r.stdout + r.stderr).replace(chr(10), ' ')), flush=True)\n"
            + _marke(fertig))
    p, lid = w.lauf_starten(a, 'bau', code)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and fertig.exists(), (out, err)
    assert 'RC=2' in out and 'nicht abgebrochen' in out, out
    assert not (w.laeufe / lid / 'abbruch').exists() and w.ende(lid)['exit'] == 0


# ======================================================================
# E9 Runde 3 (Code-Review 9ad523bbf913, Funde cr-9ad523bbf913-52c1590-1 bis -10): je Fund ein Test.
# Rechnerlast/Zeit: kurze harmlose Python-Kinder; die Abbruch-Frist des Rufers wird ueber die
# Test-Naht KS_T_ABBRUCH_FRIST auf 0,5 s gekuerzt (V3: Produktwert 15 s, sonst waere jeder
# Hart-Beenden-Test 15 s lang; dieselbe Formel, kein Produkt-Timer).
# ======================================================================
def _ruferpatch(w, name, code):
    datei = w.path / f'rufer_{name}.py'
    datei.write_text(code, encoding='utf-8')
    return {'KS_T_RUFERPATCH': str(datei)}


def _job_liste(w, lid):
    text = _lesen_text(w.laeufe / lid / 'job.json', fehlt_ok=True)
    return json.loads(text) if text else []


def test_T49(w):
    # Beispiel 22 (cr-1): "Gegeben der Lauf kann nicht sicher starten; wenn #A `laufen` ruft, dann
    # läuft nichts ungeschützt, der Aufruf sagt warum, und kein Platz bleibt liegen."
    # Faengt: WMI meldet einen Fehler, nachdem die Huelle schon lebt und den Befehl gestartet hat;
    # `laufen` sagt "nicht gestartet" (125), der Befehl laeuft weiter und haelt den Platz.
    a = w.session()
    lauft = w.path / 'lauft'
    code = KIND_CODE + _marke(lauft) + _warte_auf(w.path / 'nie')
    env = {**_patch(w, 'T49', 'pass\n'), 'KS_T_START_FEHLER': str(lauft)}
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=env)
    out, err = p.communicate(timeout=60)
    kind = _pids(w.lauf_log(lid), 'KIND')[0]  # kein merke(): nach dem Abbruch ist er schon tot
    assert p.returncode == 125 and 'nicht gestartet' in out + err, (out, err)
    assert 'abgebrochen' in out + err, (out, err)
    assert w.tot(kind), 'der Befehl laeuft trotz "nicht gestartet" weiter'
    assert w.show()['bau']['halter'] is None and not w.show()['bau']['wartende']
    assert w.ende(lid)['exit'] == 125


def test_T50(w):
    # Beispiel 23: "`abbrechen` aus As Sitzung oder Ticket beendet beides." Beispiel 24: "dann endet
    # alles, was im Job-Objekt des Laufs liegt, und #B erhält den Platz." (cr-2)
    # A: die Huelle antwortet, beendet Job und Enkel selbst und gibt frei, bevor abbrechen endet.
    # B: antwortet sie nicht binnen der Frist, wird sie hart beendet; der Platz bleibt, bis die
    # vorher aus dem Job notierten Prozesse (PID und Startzeit) nicht mehr leben.
    # Faengt: abbrechen toetet die Huelle sofort und gibt den Platz weiter, waehrend der
    # Prozessbaum noch endet.
    a, b_, c = w.session(), w.session(), w.session()
    lauft = w.path / 'lauft'
    code = (_schlaefer(EXE) + "print('ENKEL=%d' % q.pid, flush=True)\n" + KIND_CODE
            + _marke(lauft) + _warte_auf(w.path / 'nie'))
    p, lid = w.lauf_starten(a, 'bau', code)
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    enkel, kind = _pids(w.lauf_log(lid), 'ENKEL')[0], _kind(w, lid)
    w.merke(enkel)
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    rc, out, err = w.run(a, 'abbrechen', lid, cwd=w.path)
    assert rc == 0, (out, err)
    assert (w.laeufe / lid / 'abbruch-gesehen').exists(), 'die Huelle hat nicht selbst geantwortet'
    assert w.tot(enkel) and w.tot(kind), 'Baum lebt, obwohl abbrechen schon zurueck ist'
    acquired(waiter)
    frei = [e for e in w.events() if e.get('lauf') == lid and e['ereignis'] == 'frei']
    assert frei and frei[0]['grund'] == 'abgebrochen', frei
    p.communicate(timeout=60)
    # B: Huelle antwortet nicht (Test-Patch), Frist 0,5 s, danach hart; Wartezeit auf notierte Prozesse
    lauft2, frei2, gefragt = w.path / 'lauft2', w.path / 'frei', w.path / 'gefragt'
    code2 = (_schlaefer(EXE) + "print('ENKEL=%d' % q.pid, flush=True)\n" + KIND_CODE
             + _marke(lauft2) + _warte_auf(w.path / 'nie'))
    _p2, lid2 = w.lauf_starten(c, 'gui', code2, runner=PATCH_RUNNER,
                              env_extra=_patch(w, 'T50b', "L._abbruch_da = lambda lauf: False\n"))
    until(lauft2.exists, 'Befehl 2 laeuft nicht', beobachte=_p2)
    enkel2, kind2 = _pids(w.lauf_log(lid2), 'ENKEL')[0], _kind(w, lid2)
    w.merke(enkel2)
    h2 = w.huelle_ident(lid2)
    until(lambda: any(x['pid'] == enkel2 for x in _job_liste(w, lid2)), 'job.json nennt den Enkel nicht')
    waiter2 = w.start(a, 'belegen', 'gui', ticket=4600)
    until(lambda: w.show()['gui']['wartende'], 'Warteplatz gui fehlt')
    ruf = ("_o = L._prozess_lebt\n"
           "def _l(ident):\n"
           f"    if not os.path.exists({str(frei2)!r}):\n"
           f"        open({str(gefragt)!r}, 'a').write('x')\n"
           "        return True\n"
           "    return _o(ident)\n"
           "L._prozess_lebt = _l\n")
    ab = w.start(c, 'abbrechen', lid2, cwd=w.path, runner=PATCH_RUNNER,
                 env_extra={'KS_T_ABBRUCH_FRIST': '.5', **_ruferpatch(w, 'T50b', ruf)})
    until(gefragt.exists, 'abbrechen wartet nicht auf die notierten Prozesse')
    assert not w._lebt_noch(h2) and ab.poll() is None
    assert w.show()['gui']['halter']['lauf'] == lid2, 'Platz ging weiter, bevor die Prozesse weg sind'
    frei2.write_text('x')
    out, err = ab.communicate(timeout=30)
    assert ab.returncode == 0, (out, err)
    assert w.tot(enkel2) and w.tot(kind2)
    acquired(waiter2)
    assert w.show()['gui']['halter']['ticket'] == 4600


def test_T51(w):
    # Beispiel 11: "Gegeben die Ablage des Programms ist unlesbar; wenn A `belegen bau` ruft, dann
    # endet der Aufruf mit Exit 1 und dem Grund" - gemeint ist die Ablage des Platzes; ein
    # beschaedigter alter Lauf-Ordner sperrt andere Sitzungen nie (cr-3): je Ordner ueberspringen,
    # einmal melden. Faengt: ValueError/TypeError aus huelle.json beendet belegen/freigeben mit Exit 1.
    a = w.session()
    namen = {'4567-aaaaa1': '', '4567-aaaaa2': 'kaputt', '4567-aaaaa3': '"x"'}
    for lid, inhalt in namen.items():
        (w.laeufe / lid).mkdir(parents=True)
        (w.laeufe / lid / 'huelle.json').write_text(inhalt, encoding='utf-8')
    rc, out, err = w.run(a, 'belegen', 'bau')
    assert rc == 0, (out, err)
    for lid in namen:
        assert (out + err).count(f'Lauf-Ordner {lid} uebersprungen') == 1, (lid, out, err)
    rc, out, err = w.run(a, 'freigeben', 'bau')
    assert rc == 0, (out, err)
    assert w.show()['bau']['halter'] is None


def test_T52(w):
    # Beispiel 23 (cr-4): "`abbrechen` aus As Sitzung oder Ticket beendet beides." - auch dann, wenn die
    # Huelle gerade zwischen Popen (angehalten) und Job-Zuweisung steht: kein haengender Prozess.
    # A: abbrechen setzt die Marke und wartet auf die Huelle; sie beendet den Start selbst.
    # B: antwortet die Huelle in diesem Fenster nie, wird sie samt ihrem angehaltenen Kind beendet.
    # Faengt: Huelle hart beendet zwischen Popen und Zuweisung, der angehaltene Prozess bleibt ewig.
    a = w.session()
    lauft, go, pidf = w.path / 'lauft', w.path / 'go', w.path / 'kind.pid'

    def haken(pid_datei, go_datei):
        return ("import time\n_z = L.Job.zuweisen\n"
                "def _zw(self, pid):\n"
                f"    open({str(pid_datei)!r}, 'w').write(str(pid))\n"
                f"    while not os.path.exists({str(go_datei)!r}):\n"
                "        time.sleep(.02)\n"
                "    return _z(self, pid)\n"
                "L.Job.zuweisen = _zw\n")

    code = _marke(lauft) + _warte_auf(w.path / 'nie')
    _p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=_patch(w, 'T52a', haken(pidf, go)))
    kind = int(until(lambda: _lesen_text(pidf, fehlt_ok=True) or None, 'Befehl nicht angelegt', beobachte=_p))
    w.merke(kind)
    ab = w.start(a, 'abbrechen', lid, cwd=w.path)
    until((w.laeufe / lid / 'abbruch').exists, 'abbrechen setzt die Marke nicht')
    assert ab.poll() is None, 'abbrechen beendet die Huelle sofort, statt auf ihre Antwort zu warten'
    go.write_text('x')
    out, err = ab.communicate(timeout=30)
    assert ab.returncode == 0, (out, err)
    assert w.tot(kind) and not lauft.exists()
    assert w.show()['bau']['halter'] is None
    # B: die Huelle haengt im Fenster und antwortet nie
    lauft2, pidf2 = w.path / 'lauft2', w.path / 'kind2.pid'
    haken2 = haken(pidf2, w.path / 'nie_go') + "L._abbruch_da = lambda lauf: False\n"
    _p2, lid2 = w.lauf_starten(a, 'bau', _marke(lauft2), runner=PATCH_RUNNER,
                               env_extra=_patch(w, 'T52b', haken2))
    kind2 = int(until(lambda: _lesen_text(pidf2, fehlt_ok=True) or None, 'Befehl 2 nicht angelegt', beobachte=_p2))
    w.merke(kind2)
    rc, out, err = w.run(a, 'abbrechen', lid2, cwd=w.path, runner=PATCH_RUNNER,
                         env_extra={'KS_T_ABBRUCH_FRIST': '.5'})
    assert rc == 0, (out, err)
    assert w.tot(kind2) and not lauft2.exists(), 'angehaltener Prozess der hart beendeten Huelle lebt'
    assert w.show()['bau']['halter'] is None


def test_T53(w):
    # Beispiel 23 (cr-5): "`abbrechen` aus As Sitzung oder Ticket beendet beides." Ein Lauf liegt nie
    # unter einer Nummer, aus der ihn dieselbe Regel (Ticket-Ordner geht vor) nicht abbrechen laesst.
    # Faengt: `laufen --ticket 1358` im Ordner 4999 wird angenommen; abbrechen aus dem Ordner
    # sieht Ticket 4999 und lehnt mit Exit 5 ab.
    a = w.session()
    dach = w.path / 'dach'
    ordner = dach / '4999'
    ordner.mkdir(parents=True)
    env = {'KS_TICKET_WORKTREES': str(dach)}
    p = w.lauf(a, 'bau', EXE, '-c', 'pass', ticket=1358, cwd=ordner, runner=PATCH_RUNNER,
               env_extra={**env, 'KS_T_KEINE_HUELLE': '1', 'KS_T_KAPPE': '.5'})
    out, err = p.communicate(timeout=60)
    assert p.returncode == 2 and 'widerspricht' in out + err, (p.returncode, out, err)
    assert w.lauf_ids() == []
    p, lid = w.lauf_starten(a, 'bau', _warte_auf(w.path / 'nie'), ticket=4999, cwd=ordner,
                            runner=PATCH_RUNNER, env_extra={**env, **_patch(w, 'T53', 'pass\n')})
    # Der Lauf-Ordner erscheint vor auftrag.json: auf die Datei warten statt sie sofort zu lesen.
    auftrag = json.loads(until(lambda: _lesen_text(w.laeufe / lid / 'auftrag.json', fehlt_ok=True),
                               'auftrag.json fehlt', beobachte=p))
    assert auftrag['ticket'] == 4999 and lid.startswith('4999-')
    until(lambda: w.show()['bau']['halter'], 'Lauf haelt den Platz nicht', beobachte=p)
    rc, out, err = w.run(None, 'abbrechen', lid, ticket=4999, cwd=ordner, env_extra=env)
    assert rc == 0, (out, err)
    p.communicate(timeout=60)


def test_T54(w):
    # Beispiel 3: "Gegeben A hält `bau`; wenn B, C, D nacheinander `belegen bau` rufen, dann erhalten
    # sie den Platz in genau dieser Reihenfolge." (cr-6) Eine kurze Datei-Sperre (PermissionError)
    # wirft die wartende Huelle nie aus der Reihe: in _warten (Schreiben, Lesen) und _vorstart
    # wird begrenzt wiederholt; der Warteplatz behaelt seine Nummer.
    # Faengt: erste Sperre -> "Ablage gestoert", Eintrag weg, Befehl startet nie.
    a, b_ = w.session(), w.session()
    zaehl = w.path / 'sperren'
    patch = ("_w = b._schreiben\n_a = [0]\n"
             "def _sw(p, v):\n"
             "    if _a[0] < 3:\n"
             "        _a[0] += 1\n"
             f"        open({str(zaehl)!r}, 'a').write('w')\n"
             "        raise PermissionError('Schreibsperre eingespritzt')\n"
             "    return _w(p, v)\n"
             "b._schreiben = _sw\n"
             "_l = b._lesen\n_n = [0]\n_arm = [False]\n"
             "def _x(p):\n"
             "    if _arm[0] and _n[0] < 3:\n"
             "        _n[0] += 1\n"
             f"        open({str(zaehl)!r}, 'a').write('l')\n"
             "        raise PermissionError('Lesesperre eingespritzt')\n"
             "    return _l(p)\n"
             "b._lesen = _x\n"
             "_s = L._sitzung_lebt\n"
             "def _sl(auftrag, wo):\n"
             "    if wo == 'start':\n"
             "        _arm[0] = True\n"
             "    return _s(auftrag, wo)\n"
             "L._sitzung_lebt = _sl\n")
    assert w.run(b_, 'belegen', 'bau', ticket=4505)[0] == 0
    p, lid = w.lauf_starten(a, 'bau', "print('ok-t54', flush=True)\n", runner=PATCH_RUNNER,
                            env_extra=_patch(w, 'T54', patch))
    s = w.queue(1)
    assert s['bau']['wartende'][0]['lauf'] == lid
    until(lambda: _lesen_text(zaehl, fehlt_ok=True) == 'www', 'Schreibsperren nicht eingespritzt')
    assert w.run(b_, 'freigeben', 'bau', ticket=4505)[0] == 0
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'ok-t54' in out, (out, err)
    assert _lesen_text(zaehl) == 'wwwlll'
    folge = [e['ereignis'] for e in w.events() if e.get('lauf') == lid]
    assert folge == ['wartet', 'belegt', 'frei'], folge


def test_T55(w):
    # Beispiel 21 (cr-7): "die Ausgabe erscheint beim Aufruf" - Umlaute kommen an. Der Befehl bekommt
    # PYTHONIOENCODING=utf-8; was kein UTF-8 ist (Werkzeug in der lokalen Codepage), wird ueber die
    # lokale Codepage gelesen. Faengt: umgeleitetes Python schreibt cp1252, der Rufer zeigt U+FFFD.
    a = w.session()
    cp = locale.getpreferredencoding(False)
    code = ("import sys\n"
            "print('Pr\\u00fcfung l\\u00e4uft', flush=True)\n"
            f"sys.stdout.buffer.write('\\u00dcbung \\u00e4\\n'.encode({cp!r}, 'replace'))\n"
            "sys.stdout.buffer.flush()\n")
    p, _lid = w.lauf_starten(a, 'bau', code)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    assert 'Pr\\xfcfung l\\xe4uft' in out and '\\xdcbung \\xe4' in out, out
    assert '\\ufffd' not in out, out


def test_T56(w, monkeypatch, capsys):
    # Beispiel 21 (cr-8): "die Ausgabe erscheint beim Aufruf" - ohne doppelte Zeilenumbrueche; auch ein
    # \r am Ende eines Lesevorgangs, dessen \n erst im naechsten kommt, ergibt einen Umbruch.
    # Faengt: aus "a\r\n" wird "a\r\r\n" (Leerzeile beim Verbraucher).
    a = w.session()
    code = "import sys\nprint('zeile-a')\nprint('zeile-b', flush=True)\n"
    p, _lid = w.lauf_starten(a, 'bau', code)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    assert 'zeile-a\nzeile-b\n' in out and '\r' not in out, repr(out)
    # \r und \n in zwei Lesevorgaengen (die Huelle schreibt eigene Zeilen dazwischen, darum
    # ohne Lauf: die Klasse direkt an einer Datei)
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bauplatz_lauf as L
    log = w.path / 'unit.log'
    log.write_bytes(b'ende-a\r')
    ausgabe = L._Ausgabe(log)
    ausgabe.holen()
    with open(log, 'ab') as f:
        f.write(b'\nende-b\r\n')
    ausgabe.holen()
    ausgabe.abschluss()
    assert capsys.readouterr().out == 'ende-a\nende-b\n'


def test_T57(w):
    # Beispiel 22 (cr-9): "der Aufruf sagt warum" - ein fehlender Arbeitsordner oder eine fehlende
    # Zustandsdatei wird als das gemeldet, was sie ist (125), nie als "Befehl nicht gefunden" (127);
    # der angehaltene Prozess wird beendet, nichts laeuft. Faengt: FileNotFoundError aus cwd/Ablage = 127.
    a = w.session()
    marke, pidf = w.path / 'gestartet', w.path / 'kind.pid'
    weg = w.path / 'gibt-es-nicht'
    cwd_weg = ("_l = L._lauf\n"
               "def _x(root, lauf, auftrag, log, say, st):\n"
               f"    auftrag['cwd'] = {str(weg)!r}\n"
               "    return _l(root, lauf, auftrag, log, say, st)\n"
               "L._lauf = _x\n")
    p = w.lauf(a, 'bau', EXE, '-c', _marke(marke), runner=PATCH_RUNNER, env_extra=_patch(w, 'T57a', cwd_weg))
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'Arbeitsordner fehlt' in out + err, (p.returncode, out, err)
    assert 'Befehl nicht gefunden' not in out + err and not marke.exists()
    assert w.show()['bau']['halter'] is None
    zustand_weg = ("_P = L.subprocess.Popen\n"
                   "class _K(_P):\n"
                   "    def __init__(self, *a, **k):\n"
                   "        super().__init__(*a, **k)\n"
                   f"        open({str(pidf)!r}, 'w').write('%d %r' % (self.pid, __import__('psutil').Process(self.pid).create_time()))\n"
                   "L.subprocess.Popen = _K\n"
                   "def _v(*a, **k):\n"
                   "    raise FileNotFoundError('zustand.json fehlt')\n"
                   "L._vorstart = _v\n")
    p = w.lauf(a, 'bau', EXE, '-c', _marke(marke), runner=PATCH_RUNNER,
               env_extra=_patch(w, 'T57b', zustand_weg))
    out, err = p.communicate(timeout=60)
    assert p.returncode == 125 and 'zustand.json fehlt' in out + err, (p.returncode, out, err)
    assert 'Befehl nicht gefunden' not in out + err and not marke.exists()
    pid, start = _lesen_text(pidf).split()
    w.fremd.append((int(pid), float(start)))
    until(lambda: w.tot(int(pid)), 'angehaltener Prozess lebt')
    assert w.show()['bau']['halter'] is None


def test_T58(w):
    # Beispiel 11: "Gegeben die Ablage des Programms ist unlesbar; wenn A `belegen bau` ruft, dann endet
    # der Aufruf mit Exit 1 und dem Grund; es wird nie stillschweigend „frei“ angenommen." (cr-10)
    # Ein frueher Fehler von nachsehen/abbrechen auf einem frischen Rechner legt kein fehler.jsonl
    # ohne zustand.json an (gleiches Muster wie auswerten aus E8): belegen funktioniert danach.
    # Faengt: fehler.jsonl allein macht jede spaetere Ablage-Transaktion zu "zustand.json fehlt ...".
    a = w.session()
    lid, lid2 = '4567-abcdef', '4567-abcdee'
    for n in (lid, lid2):
        (w.laeufe / n).mkdir(parents=True)
    (w.laeufe / lid / 'auftrag.json').write_text(json.dumps({'id': lid}), encoding='utf-8')
    (w.laeufe / lid / 'huelle.json').write_text('kaputt', encoding='utf-8')
    (w.laeufe / lid2 / 'auftrag.json').write_text('kaputt', encoding='utf-8')
    assert not w.store.exists()
    rc, out, err = w.run(None, 'nachsehen', lid, runner=EXIT_RUNNER)
    assert rc == 125 and 'Ablage gestoert' in out + err, (rc, out, err)
    assert not (w.store / 'fehler.jsonl').exists(), 'nachsehen legt fehler.jsonl ohne Zustand an'
    rc, out, err = w.run(a, 'abbrechen', lid2, cwd=w.path)
    assert rc == 1 and 'Ablage gestoert' in out + err, (rc, out, err)
    assert not (w.store / 'fehler.jsonl').exists(), 'abbrechen legt fehler.jsonl ohne Zustand an'
    assert w.run(a, 'belegen', 'bau')[0] == 0


SPERR_PATCH = ("_l = b._lesen\n_arm = [False]\n_s = L._sitzung_lebt\n"
               "def _sl(auftrag, wo):\n"
               "    if wo == 'start':\n"
               "        _arm[0] = True\n"
               "    return _s(auftrag, wo)\n"
               "L._sitzung_lebt = _sl\n"
               "def _x(p):\n"
               "    if _arm[0] and os.path.exists({sperre!r}):\n"
               "        open({gesperrt!r}, 'a').write('x')\n"
               "        raise PermissionError('Lesesperre eingespritzt')\n"
               "    return _l(p)\n"
               "b._lesen = _x\n")


def _sperre_vor_start(w, name, wirkung):
    """Lauf, dessen Start an einer Lesesperre haengt; `wirkung(lid)` aendert dann Sitzung oder
    Marke, danach faellt die Sperre. Liefert (Aufruf, Lauf-Nr, Marke-Datei)."""
    s = w.session()
    marke, sperre, gesperrt = w.path / 'gestartet', w.path / 'sperre', w.path / 'gesperrt'
    sperre.write_text('x')
    code = SPERR_PATCH.format(sperre=str(sperre), gesperrt=str(gesperrt))
    p, lid = w.lauf_starten(s, 'bau', _marke(marke), runner=PATCH_RUNNER,
                            env_extra=_patch(w, name, code))
    until(gesperrt.exists, 'Sperre nicht eingespritzt', beobachte=p)
    wirkung(s, lid)
    sperre.unlink()
    out, err = p.communicate(timeout=60)
    return p, out, err, lid, marke


def test_T59(w):
    # Beispiel 28: "Gegeben die Sitzung von #A endet; wenn ihre Hülle noch wartet, dann startet
    # nichts und der Platz bleibt nicht bei ihr; läuft sie schon, dann läuft sie zu Ende und gibt frei."
    # Die Sitzung endet erst NACH der ersten Pruefung, waehrend einer Dateisperre vor dem Start.
    # Faengt: _vorstart prueft die Sitzung nur einmal vor der Wiederholungsschleife; nach der
    # Sperre startet der Befehl trotz toter Sitzung (T31 stoppt die Sitzung nur vor der ersten Pruefung).
    p, out, err, lid, marke = _sperre_vor_start(w, 'T59', lambda s, _lid: w.stop(s))
    assert p.returncode == 125, (p.returncode, out, err)
    assert not marke.exists(), 'Befehl startete trotz toter Sitzung'
    assert 'Sitzung beendet' in w.lauf_log(lid) and '; Platz bau Nr' not in w.lauf_log(lid)
    assert w.show()['bau']['halter'] is None


def test_T60(w):
    # Beispiel 23: "`abbrechen` aus As Sitzung oder Ticket beendet beides." (Marke vor dem Start)
    # Die Abbruch-Marke kommt erst NACH der ersten Pruefung, waehrend einer Dateisperre.
    # Faengt: _vorstart prueft die Marke nur einmal vor der Wiederholungsschleife; der Befehl
    # startet trotz gesetzter Marke (T50/T52 setzen die Marke vor oder nach dem Start, nie dazwischen).
    p, out, err, lid, marke = _sperre_vor_start(
        w, 'T60', lambda _s, lid: (w.laeufe / lid / 'abbruch').write_text('x', encoding='utf-8'))
    assert p.returncode == 125, (p.returncode, out, err)
    assert not marke.exists(), 'Befehl startete trotz Abbruch-Marke'
    assert 'Abbruch-Marke: nichts gestartet' in w.lauf_log(lid) and '; Platz bau Nr' not in w.lauf_log(lid)
    assert w.show()['bau']['halter'] is None


def test_T61(w):
    # Beispiel 25: "Gegeben #As Lauf hat einen bekannten dauerhaften Hilfsdienst gestartet; wenn der
    # Befehl endet, dann lebt der Dienst weiter, wird mit Namen genannt, und der Platz ist frei."
    # Hier ruft `abbrechen` im Fenster zwischen Befehls-Ende und ende.json; der Lauf endet dabei von
    # selbst (Hilfsdienst lebt, Huelle wird kurz festgehalten). Faengt: abbrechen wartet ewig auf den
    # Hilfsdienst aus job.json; und meldet "abgebrochen" statt dass der Lauf von selbst endete.
    a = w.session()
    dienst = _kopie(w, 'UnityCrashHandler64.exe')
    weiter = w.path / 'weiter'
    patch = ("_e = L._entfernen\n"
             "def _en(*a, **k):\n"
             "    import time\n"
             f"    while not os.path.exists({str(weiter)!r}):\n"
             "        time.sleep(.02)\n"
             "    return _e(*a, **k)\n"
             "L._entfernen = _en\n")
    code = _schlaefer(dienst) + "print('DIENST=%d' % q.pid, flush=True)\n"
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER, env_extra=_patch(w, 'T61', patch))
    pid = until(lambda: next(iter(_pids(w.lauf_log(lid), 'DIENST')), None), 'Dienst fehlt', beobachte=p)
    w.merke(pid)
    until(lambda: 'Dienste laufen weiter' in w.lauf_log(lid), 'Lauf-Ende nicht erreicht', beobachte=p)
    until(lambda: any(x['pid'] == pid for x in _job_liste(w, lid)), 'job.json nennt den Dienst nicht')
    ab = w.start(a, 'abbrechen', lid, cwd=w.path)
    try:
        until(lambda: (w.laeufe / lid / 'abbruch').exists(), 'abbrechen setzt keine Marke')
        weiter.write_text('x')  # die Huelle endet jetzt von selbst
        out, err = ab.communicate(timeout=20)
        assert ab.returncode == 0, (out, err)
        assert 'von selbst' in out + err and 'abgebrochen' not in out + err, (out, err)
    finally:
        if ab.poll() is None:
            ab.kill()
        weiter.write_text('x')
    p.communicate(timeout=60)
    assert w.ende(lid)['exit'] == 0
    assert not w.tot(pid), 'der Hilfsdienst muss weiterleben'
    assert w.show()['bau']['halter'] is None


# ======================================================================
# E9 Runde 6 (Audit-Lauf 1aa72ec95c3a): Punkt 1 und cr-1, cr-3, cr-4. Rechnerlast/Zeit: wie oben,
# kurze harmlose Python-Kinder; die Abbruch-Frist des Rufers ueber KS_T_ABBRUCH_FRIST auf 0,5 s
# (V3: Produktwert 15 s, dieselbe Formel, kein Produkt-Timer).
# ======================================================================
def test_T62(w):
    # Beispiel 9a: "wenn der Planer `freigeben bau --fuer 4567` ohne `--erzwingen` ruft, dann endet der
    # Aufruf mit Exit 5 ... und der Platz bleibt bei A"; Beispiel 23: "`abbrechen` aus As Sitzung oder
    # Ticket beendet beides."
    # Die Huelle ist hart beendet, `abbrechen` wartet noch auf die Prozesse des Jobs. Ohne --erzwingen
    # bleibt der Platz gehalten (Exit 5, nichts uebergeben); mit --erzwingen und Grund geht er weiter
    # und zaehlt als Doppelbelegung (halter_lebte).
    # Faengt: Planer-freigeben ohne Zwang nimmt den Eintrag der toten Huelle weg und gibt den Platz an
    # den Wartenden, waehrend noch Prozesse des Laufs leben.
    a, b_, pl = w.session(), w.session(), w.session()
    lauft, frei, gefragt = w.path / 'lauft', w.path / 'frei', w.path / 'gefragt'
    code = _marke(lauft) + _warte_auf(w.path / 'nie')
    p, lid = w.lauf_starten(a, 'bau', code, runner=PATCH_RUNNER,
                            env_extra=_patch(w, 'T62', "L._abbruch_da = lambda lauf: False\n"))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    h = w.huelle_ident(lid)
    until(lambda: _job_liste(w, lid), 'job.json nennt keinen Prozess')
    waiter = w.start(b_, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    ruf = ("_o = L._prozess_lebt\n"
           "def _l(ident):\n"
           f"    if not os.path.exists({str(frei)!r}):\n"
           f"        open({str(gefragt)!r}, 'a').write('x')\n"
           "        return True\n"
           "    return _o(ident)\n"
           "L._prozess_lebt = _l\n")
    ab = w.start(a, 'abbrechen', lid, cwd=w.path, runner=PATCH_RUNNER,
                 env_extra={'KS_T_ABBRUCH_FRIST': '.5', **_ruferpatch(w, 'T62', ruf)})
    try:
        until(gefragt.exists, 'abbrechen wartet nicht auf die notierten Prozesse')
        until(lambda: not w._lebt_noch(h), 'Huelle lebt noch')
        rc, out, err = w.run(pl, 'freigeben', 'bau', '--fuer', '4567', ticket=1358)
        assert rc == 5 and 'abbrechen' in out + err, (rc, out, err)
        assert w.show()['bau']['halter']['lauf'] == lid and waiter.poll() is None
        assert not any(e['ereignis'] in ('fremd-frei', 'erzwungen') for e in w.events())
        rc, out, err = w.run(pl, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'test',
                             ticket=1358)
        assert rc == 0, (out, err)
        acquired(waiter)
        zwang = [e for e in w.events() if e['ereignis'] == 'erzwungen' and e.get('lauf') == lid]
        assert zwang and zwang[0]['halter_lebte'] is True and zwang[0]['grund'] == 'test', zwang
    finally:
        frei.write_text('x')
    out, err = ab.communicate(timeout=30)
    assert ab.returncode == 0, (out, err)
    p.communicate(timeout=60)
    assert w.show()['bau']['halter']['ticket'] == 4505  # abbrechen entfernt den Nachfolger nicht


def test_T63(w):
    # Beispiel 23 (cr-1): "`nachsehen` zeigt das Ergebnis" - aber nicht der eigene Lauf sich selbst:
    # aus dem Lauf heraus auf die eigene Lauf-Nummer wird mit Exit 125 und klarem Satz abgelehnt,
    # nichts wird in die eigene Ausgabe kopiert; fremde Lauf-Nummern bleiben lesbar.
    # Faengt: nachsehen im eigenen Lauf folgt der eigenen Ausgabe und wartet auf das eigene Ende
    # (ende.json kommt erst nach dem Befehl) - der Befehl haengt fuer immer.
    a = w.session()
    p0, fremd = w.lauf_starten(a, 'bau', "print('FREMDE-AUSGABE', flush=True)\n")
    out0, err0 = p0.communicate(timeout=60)
    assert p0.returncode == 0 and 'FREMDE-AUSGABE' in out0, (out0, err0)
    code = ("import os, subprocess, sys\n"
            "def n(lid):\n"
            f"    r = subprocess.run([sys.executable, {str(SCRIPT)!r}, 'nachsehen', lid], capture_output=True,\n"
            "                       text=True, timeout=8, **{'creationflags': 0x08000000})\n"
            "    return r.returncode, (r.stdout + r.stderr).replace(chr(10), ' ')\n"
            "try:\n"
            "    print('EIGEN=%d %s' % n(os.environ['KS_BAUPLATZ_LAUF']), flush=True)\n"
            "except subprocess.TimeoutExpired:\n"
            "    print('EIGEN=haengt', flush=True)\n"
            f"print('FREMD=%d %s' % n({fremd!r}), flush=True)\n")
    p, lid = w.lauf_starten(a, 'bau', code)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (out, err)
    eigen = next(z for z in out.splitlines() if z.startswith('EIGEN='))
    assert eigen.startswith('EIGEN=125 ') and 'eigenen Lauf' in eigen, out
    assert 'FREMDE-AUSGABE' in next(z for z in out.splitlines() if z.startswith('FREMD=0 ')), out
    assert w.ende(lid)['exit'] == 0 and w.show()['bau']['halter'] is None


def test_T64(w):
    # Beispiel 23: "dann bleiben Reihe und Lauf bestehen, `nachsehen` zeigt das Ergebnis" - ende.json
    # schreiben Huelle und abbrechen unter Umstaenden gleichzeitig (cr-3): vier echte Schreiber auf
    # dieselbe Datei stoeren sich nicht; keine Zwischendatei bleibt liegen, auch bei Fehlschlag.
    # Faengt: gemeinsamer Zwischenname `<datei>.tmp` - der zweite Schreiber ersetzt eine schon
    # weggenommene Zwischendatei (FileNotFoundError) oder ueberschreibt den Inhalt des ersten.
    ziel = w.path / 'ende_test.json'
    kind = ("import sys, json\n"
            f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
            "import bauplatz_lauf as L\n"
            "for i in range(60):\n"
            "    L._json_schreiben(sys.argv[1], {'schreiber': sys.argv[2], 'i': i})\n")
    kinder = [subprocess.Popen([sys.executable, '-c', kind, str(ziel), str(n)], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               **verborgen_kwargs()) for n in range(4)]
    ergebnis = []
    try:
        for k in kinder:
            ergebnis.append((k.communicate(timeout=60), k.returncode))
    finally:
        for k in kinder:
            if k.poll() is None:
                k.kill()
    assert all(rc == 0 for _, rc in ergebnis), ergebnis
    assert json.loads(ziel.read_text(encoding='utf-8'))['i'] == 59
    assert [x.name for x in w.path.iterdir() if x.name.startswith('ende_test')] == ['ende_test.json']
    # Fehlschlag: scheitert das Ersetzen, bleibt keine Zwischendatei liegen
    import bauplatz_lauf as L
    echt = L._ersetzen
    L._ersetzen = lambda *a, **k: (_ for _ in ()).throw(OSError('Ersetzen eingespritzt'))
    try:
        with pytest.raises(OSError, match='eingespritzt'):
            L._json_schreiben(ziel, {'x': 1})
    finally:
        L._ersetzen = echt
    assert [x.name for x in w.path.iterdir() if x.name.startswith('ende_test')] == ['ende_test.json']


def test_T65(w):
    # Beispiel 21: "... und er endet mit dem Exit-Code des Skripts." Beispiel 23: "`abbrechen` aus As
    # Sitzung oder Ticket beendet beides." (cr-4)
    # A: Befehl schon mit Exit 7 zu Ende, nur ein Ueberlebender wird abgebrochen: 7 kommt an (Rufer,
    # ende.json, nachsehen), mit dem Vermerk "Ueberlebende abgebrochen". B: Befehl laeuft noch: 125.
    # Faengt: der abgebrochene Lauf meldet immer 125 und verschluckt den schon bekannten Exit-Code.
    a = w.session()
    code = _schlaefer(EXE) + "print('SCHLAEFER=%d' % q.pid, flush=True)\nsys.exit(7)\n"
    p, lid = w.lauf_starten(a, 'bau', code)
    sp = until(lambda: next(iter(_pids(w.lauf_log(lid), 'SCHLAEFER')), None), 'Schlaefer fehlt', beobachte=p)
    w.merke(sp)
    until(lambda: w.show()['bau']['halter'].get('ueberlebende'), 'Ueberlebender nicht erkannt')
    rc, out, err = w.run(a, 'abbrechen', lid, cwd=w.path)
    assert rc == 0, (out, err)
    until(lambda: w.tot(sp), 'Ueberlebender lebt nach abbrechen')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 7 and 'Ueberlebende abgebrochen' in out, (p.returncode, out, err)
    assert w.ende(lid)['exit'] == 7
    rc, out, err = w.run(None, 'nachsehen', lid, runner=EXIT_RUNNER)
    assert rc == 7 and 'Ueberlebende abgebrochen' in out, (rc, out, err)
    assert w.show()['bau']['halter'] is None
    # B: Befehl noch nicht zu Ende
    lauft = w.path / 'lauft'
    p2, lid2 = w.lauf_starten(a, 'bau', _marke(lauft) + _warte_auf(w.path / 'nie'))
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p2)
    rc, out, err = w.run(a, 'abbrechen', lid2, cwd=w.path)
    assert rc == 0, (out, err)
    p2.communicate(timeout=60)
    assert p2.returncode == 125 and w.ende(lid2)['exit'] == 125


def test_T66(w):
    # Beispiel 21: "Gegeben `bau` ist frei; wenn #A `laufen bau -- <Skript>` ruft, dann ist der
    # Platz während des Laufs belegt, danach frei, die Ausgabe erscheint beim Aufruf, und er
    # endet mit dem Exit-Code des Skripts."
    # Faengt: lauf_starten() kehrt zurueck, sobald der Lauf-Ordner da ist; die Befehls-Frist
    # (until) umfasst dann auch den Huellen-Start. Ist dieser langsam (GitHub-Rechner), scheitert
    # der Test mit "Befehl laeuft nicht", obwohl der Lauf gruen wird.
    # Begruendungszeile (V7/V8): Die Befehls-Frist bleibt die normale von 10 s (kein frist=). Neu ist
    # nur die Trennung von Start und Befehl in lauf_starten() mit der Frist des Programms; der
    # Huellen-Start (Patch, vor huelle.json) wird um 12 s verzoegert - ueber den 10 s des Befehls,
    # unter START_BELEG_KAPPE_S = 20 s.
    a = w.session()
    go, lauft, patch = w.path / 'go', w.path / 'lauft', w.path / 'patch_langsam.py'
    patch.write_text('import time\ntime.sleep(12)\n', encoding='utf-8')
    p, lid = w.lauf_starten(a, 'bau', _marke(lauft) + "print('hallo-t66', flush=True)\n" + _warte_auf(go),
                            runner=PATCH_RUNNER, env_extra={'KS_T_HUELLEPATCH': str(patch)})
    until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
    assert w.show()['bau']['halter']['lauf'] == lid
    go.write_text('x')
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0 and 'hallo-t66' in out, (out, err)
    assert w.show()['bau']['halter'] is None


class _ZeitRaffer:
    """Ersatz fuer das time-Modul von test_bauplatz: monotonic() laeuft ab dem Einsetzen `faktor`-mal
    schneller (stetig, ohne Sprung), alles andere (sleep ...) gehoert dem echten Modul."""

    def __init__(self, faktor):
        self._faktor = faktor
        self._basis = time.monotonic()

    def monotonic(self):
        jetzt = time.monotonic()
        return jetzt + (jetzt - self._basis) * (self._faktor - 1)

    def __getattr__(self, name):
        return getattr(time, name)


def test_T67(w, monkeypatch):
    # Beispiel 21: "Gegeben `bau` ist frei; wenn #A `laufen bau -- <Skript>` ruft, dann ist der
    # Platz während des Laufs belegt, danach frei, die Ausgabe erscheint beim Aufruf, und er
    # endet mit dem Exit-Code des Skripts."
    # Faengt: Zeitablauf bei lebendem Aufruf mit der blossen Meldung "Befehl laeuft nicht" ohne
    # Dateiliste, ausgabe.log und Alter; die Frist selbst bleibt (until scheitert weiter).
    # Begruendungszeile (V7/V8): Die Frist von until() bleibt 10 s; nur die Uhr des Helfer-Moduls
    # laeuft in diesem einen Aufruf 7-mal schneller (time-Naht), damit der absichtliche Zeitablauf
    # kurz bleibt. Ohne neuen Parameter laeuft der Test auch gegen die alten Helfer und scheitert
    # dort an der fehlenden Diagnose.
    a = w.session()
    lauft = w.path / 'lauft'
    # Die Ausgabe enthaelt Bytes, die kein UTF-8 sind (lokale Codepage, vgl. T55).
    code = ("import sys\nsys.stdout.buffer.write(b'hallo-t67 \\xff\\xfe\\n')\nsys.stdout.buffer.flush()\n"
            + _warte_auf(w.path / 'nie'))
    p, lid = w.lauf_starten(a, 'bau', code)
    log = w.laeufe / lid / 'ausgabe.log'
    try:
        until(lambda: log.exists() and b'hallo-t67' in log.read_bytes(), 'Ausgabe fehlt', beobachte=p)
        import test_bauplatz
        with monkeypatch.context() as m, pytest.raises(pytest.fail.Exception) as info:
            m.setattr(test_bauplatz, 'time', _ZeitRaffer(7))
            until(lauft.exists, 'Befehl laeuft nicht', beobachte=p)
        text = str(info.value)
        assert text.startswith('Befehl laeuft nicht'), text
        assert 'huelle.json' in text and 'ausgabe.log' in text and 'ende.json' in text, text
        assert "'huelle.json', 'ausgabe.log'" in text.split('da:')[1].split('fehlt')[0], text
        assert 'hallo-t67' in text and 'Alter' in text, text
        assert '\ufffd' in text, text
    finally:
        w.run(a, 'abbrechen', lid, cwd=w.path)
        p.communicate(timeout=60)
