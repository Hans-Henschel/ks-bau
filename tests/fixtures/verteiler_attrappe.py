"""Persistente E1-Auftragsliste. Worker immer als eigener Prozess.

KS_VERTEILER_ATTRAPPE_DIR ist Pflicht: nie Zustand im echten Projekt ablegen.
Nicht-null Exits werden mit neuer Zuweisung beim naechsten Lage-Aufruf
neu eingestellt. Kein Hintergrund-Daemon und kein Modell in diesem Modul.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

# Der Dateipfad-Lader in scripts.verteiler hat den Repo-Importweg eingerichtet.
from scripts.verteiler_worker import atomar, lesen_mit_wiederholung

# Prozessgriffe bleiben bis zum wait erhalten; Zustand ueberlebt neue Vertreter.
_PROZESSE = {}


def _ordner():
    p = Path(os.environ['KS_VERTEILER_ATTRAPPE_DIR'])
    p.mkdir(parents=True, exist_ok=True)
    return p


def _lesen(auftrag):
    return json.loads(lesen_mit_wiederholung(_ordner() / (auftrag + '.json')))


def _schreiben(auftrag, a):
    pfad = _ordner() / (auftrag + '.json')
    atomar(pfad, json.dumps(a).encode('utf-8'))


def _start(auftrag, a):
    alloc = uuid.uuid4().hex
    verzeichnis = _ordner() / auftrag / alloc
    verzeichnis.mkdir(parents=True)
    args = dict(a['angaben'])
    eingabe = verzeichnis / 'angaben.json'
    eingabe.write_text(json.dumps(args), encoding='utf-8')
    worker = verzeichnis / 'worker.py'
    worker.write_text(a['worker'], encoding='utf-8')
    # Wrapper protokolliert Exit auf Platte, auch fuer einen neuen Vertreter.
    # Keine Stoppuhr: lebende Modell-/Transportlaeufe duerfen weiterlaufen.
    # Nur das Einsammeln des bereits beendeten Wrappers unten hat Testschutz.
    wrapper = verzeichnis / 'start.py'
    wrapper.write_text(
        'import json, os, pathlib, subprocess, sys\n'
        'try:\n'
        ' r = subprocess.run(sys.argv[1:], stdin=subprocess.DEVNULL, '
        '**({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))\n'
        ' ende = {"code": r.returncode, "grund": ""}\n'
        'except OSError as exc:\n'
        ' ende = {"code": 0, "grund": "Worker-Start fehlgeschlagen: " + type(exc).__name__}\n'
        'ziel = pathlib.Path(__file__).with_name("exit.json")\n'
        'tmp = ziel.with_suffix(".tmp")\n'
        'tmp.write_text(json.dumps(ende), encoding="utf-8")\n'
        'os.replace(tmp, ziel)\n',
        encoding='utf-8')
    env = dict(os.environ, NOMAD_ALLOC_ID=alloc)
    # Die Attrappe benutzt ausschliesslich die Wegwerf-Orte aus angaben.
    for name in ('KS_WORKER_KLON', 'KS_WORKER_ARBEIT'):
        env.pop(name, None)
    out = open(verzeichnis / 'prozess.log', 'wb')
    try:
        p = subprocess.Popen([sys.executable, str(wrapper), sys.executable, str(worker), str(eingabe)],
                             env=env,
                             stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                             **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
    finally:
        out.close()
    _PROZESSE[alloc] = p
    a['zuweisung'] = alloc
    a['verzeichnis'] = str(verzeichnis)
    a['zustand'] = 'laeuft'
    _schreiben(auftrag, a)


def einreichen(auftrag, angaben):
    if (_ordner() / (auftrag + '.json')).exists():
        return  # EnforceIndex=0: niemals einen vorhandenen Auftrag ersetzen.
    quellpfad = Path(__file__).resolve().parents[2] / 'scripts/verteiler_worker.py'
    a = {'angaben': angaben, 'worker': quellpfad.read_text(encoding='utf-8'),
         'ablehnungen': [], 'rechner': None, 'zustand': 'offen', 'zuweisung': None}
    _start(auftrag, a)


def lage(auftrag):
    if not (_ordner() / (auftrag + '.json')).exists():
        return {'zustand': 'unbekannt', 'zuweisung': None, 'rechner': None, 'ablehnungen': []}
    a = _lesen(auftrag)
    verzeichnis = Path(a['verzeichnis'])
    beendet = verzeichnis / 'exit.json'
    status = Path(a['angaben']['status_datei'])
    if status.exists():
        s = json.loads(lesen_mit_wiederholung(status))
        # Die vorgegebene Statusdatei wird ueber Wiederzuteilungen geteilt;
        # der letzte Worker darf nicht als Status des neuen Laufs gelten.
        if s['zuweisung'] != a['zuweisung']:
            s = {'zustand': 'laeuft', 'grund': 'Worker startet'}
        else:
            a['rechner'] = s['rechner']
    else:
        s = {'zustand': 'laeuft', 'grund': 'Worker startet'}
    if beendet.exists():
        p = _PROZESSE.pop(a['zuweisung'], None)
        if p is not None:
            p.wait(timeout=60)  # Test-Schutz, kein Produkt-Limit.
        ende = json.loads(lesen_mit_wiederholung(beendet))
        code = ende['code']
        if ende['grund'] and a['zustand'] != 'abgebrochen':
            a['zustand'] = 'fertig'
            s = {'zustand': 'eigener_fehler', 'grund': ende['grund']}
        elif code != 0 and a['zustand'] != 'abgebrochen':
            a['ablehnungen'].append({'rechner': a['rechner'], 'grund': s['grund'],
                                     'zuweisung': a['zuweisung'], 'exit_code': code})
            _start(auftrag, a)
            s = {'zustand': 'laeuft', 'grund': 'nach Ablehnung neu zugewiesen'}
        elif a['zustand'] != 'abgebrochen':
            a['zustand'] = 'fertig'
    if not beendet.exists() and s['zustand'] in ('fertig', 'eigener_fehler'):
        s['zustand'] = 'schiebt'  # Aufraeumen/Exit abwarten, keine Kindprozesse liegen lassen.
    _schreiben(auftrag, a)
    return {'zustand': a['zustand'] if a['zustand'] in ('fertig', 'abgebrochen') else s['zustand'],
            'zuweisung': a['zuweisung'], 'rechner': a['rechner'],
            'ablehnungen': a['ablehnungen'], 'grund': s['grund']}


def abbrechen(auftrag):
    # E1-Tests brechen keinen laufenden Modellprozess ab; E3 baut Prozessbaeume.
    a = _lesen(auftrag)
    if not (Path(a['verzeichnis']) / 'exit.json').exists():
        raise RuntimeError('Abbruch laufender Prozesse gehoert zu E3')
    a['zustand'] = 'abgebrochen'
    _schreiben(auftrag, a)
