"""SYS-FENSTER-01 E5 - Fenster-Pruefung im Pull-Request (scripts/fenster_pruefung.py).

Reine Auswertung per `ast`/`symtable` ohne Prozessstart; nur die Diff-Faelle starten `git` in einem
Wegwerf-Repo in `tmp_path` (immer mit `**verborgen_kwargs()`, also ohne Fenster). Abnahme-Beispiel 4.
"""
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import fenster_pruefung as fp  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV_ORDNER = _ort_wurzeln.ARCHIV_ORDNER

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Diff-Faelle brauchen ein echtes git-Repo in tmp_path (Index, Umbenennung, Commit-Nachrichten); die reine Auswertung laeuft ohne Prozess",
    zustaendig="SYS-FENSTER-01 #2270",
)

KOPF = "import subprocess\nimport os\n"


def _funde(quelle):
    """Alle Funde einer Quelle, als waere jede Zeile neu."""
    text = textwrap.dedent(quelle)
    return fp.pruefe_quelle(text, range(1, text.count("\n") + 3))


def _rot(quelle):
    return _funde(KOPF + textwrap.dedent(quelle))


# ---------------------------------------------------------------------------------------------
# Schutz-Regel: Bit-Auswertung
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ausdruck", [
    "subprocess.CREATE_NO_WINDOW",
    "subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP",
    "subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW",
    "0x08000200",
    "0x08000000",
    "subprocess.CREATE_NO_WINDOW | 0x200",
    'getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)',
    'getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | subprocess.CREATE_NEW_PROCESS_GROUP',
])
def test_gruen_mit_schutz(ausdruck):
    assert _rot(f'subprocess.run(["git", "status"], creationflags={ausdruck})\n') == []


@pytest.mark.parametrize("ausdruck", [
    "subprocess.CREATE_NEW_PROCESS_GROUP",
    "0",
    "0x200",
    "subprocess.CREATE_NO_WINDOW | 24",                      # 24 = 0x8 | 0x10
    "subprocess.CREATE_NO_WINDOW | 0x10",
    "subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS",
    "subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_CONSOLE",
    "0 & subprocess.CREATE_NO_WINDOW",                        # ergibt 0
    "subprocess.CREATE_NO_WINDOW & 0xFFFF",
    "subprocess.CREATE_NO_WINDOW + 1",
    "subprocess.CREATE_NO_WINDOW ^ 0",
    "subprocess.CREATE_NO_WINDOW if os.name != 'nt' else 0",  # Entscheid E: nur die positive Windows-Weiche ist beweisbar.
    "subprocess.STARTF_USESHOWWINDOW",
    "nirgendwo.CREATE_NO_WINDOW",
    'getattr(subprocess, "CREATE_NO_WINDOW", 0)',             # Default 0 (nachzug.py:562): nicht beweisbar
    "int(subprocess.CREATE_NO_WINDOW)",
])
# W9s12 Entscheid E: der Fall "CREATE_NO_WINDOW if os.name == 'nt' else 0" ist entfallen (Plattform-Weiche gilt als geschuetzt).
def test_rot_ohne_beweisbaren_schutz(ausdruck):
    funde = _rot(f'subprocess.run(["git", "status"], creationflags={ausdruck})\n')
    assert len(funde) == 1 and funde[0].zeile == 3


# Betroffene Stellen: Analyse.wert/kw_wert -> schutz_grund -> pruefe_quelle;
# wurzeln nutzt eine Modul-Konstante. Neue Abhaengigkeiten/Schreiber: leer.
# Verify RED: die bisherige Analyse meldet auch die erlaubte Windows-Weiche.
@pytest.mark.parametrize("test", ["os.name == 'nt'", "sys.platform == 'win32'"])
@pytest.mark.parametrize("dict_form", [True, False])
@pytest.mark.parametrize("konstante", [True, False])
def test_fenster_plattform_weiche_anerkannt(test, dict_form, konstante):
    # Naechster Test: test_gruen_mit_schutz deckt keine Plattform-Weiche ab.
    # Entscheid E (2): "Gilt fuer die Konstantenbindung im Modul und direkt am Aufruf."
    ja, nein = ('{"creationflags": 0x08000000}', '{}') if dict_form else ('0x08000000', '0')
    ausdruck = f"{ja} if {test} else {nein}"
    quelle = KOPF + "import sys\n"
    if konstante:
        quelle += f"FLAGS = {ausdruck}\n"
        ausdruck = "FLAGS"
    argument = f"**({ausdruck})" if dict_form else f"creationflags=({ausdruck})"
    assert _funde(quelle + f'subprocess.run(["git"], {argument})\n') == []


@pytest.mark.parametrize("test,ja,nein", [
    ("os.name != 'nt'", "0x08000000", "0"),
    ("os.name == 'posix'", "0x08000000", "0"),
    ("sys.platform != 'win32'", "0x08000000", "0"),
    ("os.name == 'nt'", "0x08000000", "0x200"),
    ("os.name == 'nt'", "0x200", "0"),
    ("os.name == 'nt'", "0x08000010", "0"),
    ("os.name == 'nt'", "0x08000000", "False"),
])
@pytest.mark.parametrize("dict_form", [True, False])
@pytest.mark.parametrize("konstante", [True, False])
def test_fenster_plattform_weiche_falsche_formen_rot(test, ja, nein, dict_form, konstante):
    # Naechster Test: test_rot_ohne_beweisbaren_schutz hat keine Dict-Weiche.
    # Entscheid E (3): "Jede andere IfExp-Form bleibt unbeweisbar."
    if dict_form:
        ja = '{"creationflags": ' + ja + '}'
        nein = '{}' if nein == '0' else '{"creationflags": ' + nein + '}'
    ausdruck = f"{ja} if {test} else {nein}"
    quelle = KOPF + "import sys\n"
    if konstante:
        quelle += f"FLAGS = {ausdruck}\n"
        ausdruck = "FLAGS"
    argument = f"**({ausdruck})" if dict_form else f"creationflags=({ausdruck})"
    assert len(_funde(quelle + f'subprocess.run(["git"], {argument})\n')) == 1


def test_flaglos_rot_und_zeile_genannt():
    funde = _rot('subprocess.run(["git", "status"])\n')
    assert [(f.zeile, f.aufruf, f.grund) for f in funde] == [(3, "subprocess.run", "ohne creationflags")]


@pytest.mark.parametrize("zeile", [
    "subprocess.run(x, creationflags=subprocess.CREATE_NO_WINDOW)",
    "subprocess.Popen(x, creationflags=subprocess.CREATE_NO_WINDOW)",
    "subprocess.call(x, creationflags=subprocess.CREATE_NO_WINDOW)",
    "subprocess.check_call(x, creationflags=subprocess.CREATE_NO_WINDOW)",
    "subprocess.check_output(x, creationflags=subprocess.CREATE_NO_WINDOW)",
])
def test_alle_subprocess_arten_mit_schutz_gruen(zeile):
    assert _rot(f"x = ['a']\n{zeile}\n") == []


def test_mehrzeiliger_aufruf_nennt_erste_zeile_und_gruen_mit_flag():
    ohne = _rot('subprocess.run(\n    ["git", "status"],\n    capture_output=True,\n)\n')
    assert [f.zeile for f in ohne] == [3]
    mit = _rot('subprocess.run(\n    ["git", "status"],\n    capture_output=True,\n'
               "    creationflags=subprocess.CREATE_NO_WINDOW,\n)\n")
    assert mit == []


def test_asyncio_und_wrapper_folgen_der_schutz_regel():
    assert len(_rot("import asyncio\nasyncio.create_subprocess_exec('git')\n")) == 1
    assert _rot("import asyncio\nasyncio.create_subprocess_exec('git', creationflags=0x08000000)\n") == []
    assert len(_rot("import lastsicht\nlastsicht.run(subprocess.Popen, ['git'])\n")) == 1
    assert _rot("import lastsicht\nlastsicht.run(subprocess.Popen, ['git'], creationflags=0x08000000)\n") == []
    assert len(_rot("from lastsicht import starte\nstarte(subprocess.Popen, ['git'])\n")) == 1


# ---------------------------------------------------------------------------------------------
# Hilfe und Herkunfts-Namen (Art B, symtable)
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kopf, aufruf", [
    ("from start_hilfe import verborgen_kwargs\n", "subprocess.run(x, **verborgen_kwargs())"),
    ("from start_hilfe import verborgen_kwargs as vk\n", "subprocess.run(x, **vk())"),
    ("import start_hilfe\n", "subprocess.run(x, **start_hilfe.verborgen_kwargs())"),
    ("import start_hilfe as sh\n", "subprocess.run(x, **sh.verborgen_kwargs())"),
    ("import scripts.start_hilfe\n", "subprocess.run(x, **scripts.start_hilfe.verborgen_kwargs())"),
    ("from scripts import start_hilfe as sh\n", "subprocess.run(x, **sh.verborgen_kwargs())"),
    ("from scripts.start_hilfe import flags_verborgen\n", "subprocess.run(x, creationflags=flags_verborgen())"),
    ("from start_hilfe import flags_verborgen\n",
     "subprocess.run(x, creationflags=flags_verborgen(subprocess.CREATE_NEW_PROCESS_GROUP))"),
    ("from subprocess import CREATE_NO_WINDOW\n", "subprocess.run(x, creationflags=CREATE_NO_WINDOW)"),
    ("from subprocess import CREATE_NO_WINDOW as C\n", "subprocess.run(x, creationflags=C)"),
    ("import subprocess as sp\n", "sp.run(x, creationflags=sp.CREATE_NO_WINDOW)"),
    ("from subprocess import run\n", "run(x, creationflags=0x08000000)"),
    ("import _winapi\n", "subprocess.run(x, creationflags=_winapi.CREATE_NO_WINDOW)"),
])
def test_hilfe_und_alias_gruen(kopf, aufruf):
    assert _rot(f"{kopf}x = ['a']\n{aufruf}\n") == []


@pytest.mark.parametrize("quelle", [
    # lokal definierte gleichnamige Hilfe
    "def verborgen_kwargs():\n    return {}\nsubprocess.run(x, **verborgen_kwargs())\n",
    # anders importiert
    "from fremd import verborgen_kwargs\nsubprocess.run(x, **verborgen_kwargs())\n",
    # Neuzuweisung im Modul
    "from start_hilfe import verborgen_kwargs\nverborgen_kwargs = lambda: {}\nsubprocess.run(x, **verborgen_kwargs())\n",
    # Parameter-Verschattung
    "from start_hilfe import verborgen_kwargs\ndef start(verborgen_kwargs):\n    subprocess.run(x, **verborgen_kwargs())\n",
    # Walrus
    "from start_hilfe import verborgen_kwargs\nif (verborgen_kwargs := dict):\n    pass\nsubprocess.run(x, **verborgen_kwargs())\n",
    # for-Bindung
    "from start_hilfe import verborgen_kwargs\nfor verborgen_kwargs in [dict]:\n    pass\nsubprocess.run(x, **verborgen_kwargs())\n",
    # global-Rebind in einer Funktion
    "from start_hilfe import verborgen_kwargs\ndef spaeter():\n    global verborgen_kwargs\n    verborgen_kwargs = dict\n"
    "subprocess.run(x, **verborgen_kwargs())\n",
    # lokaler Import in der Funktion (Spec: kein lokaler Name)
    "def start():\n    from start_hilfe import verborgen_kwargs\n    subprocess.run(x, **verborgen_kwargs())\n",
    # freie Variable
    "from start_hilfe import verborgen_kwargs\ndef aussen():\n    verborgen_kwargs = dict\n    def innen():\n"
    "        subprocess.run(x, **verborgen_kwargs())\n",
    # zwei Bindungen (try/except)
    "try:\n    from start_hilfe import verborgen_kwargs\nexcept ImportError:\n    def verborgen_kwargs():\n        return {}\n"
    "subprocess.run(x, **verborgen_kwargs())\n",
    # Hilfe aus einem Modul ohne start_hilfe im Namen
    "import hilfe\nsubprocess.run(x, **hilfe.verborgen_kwargs())\n",
])
def test_herkunfts_name_nicht_beweisbar_rot(quelle):
    funde = _rot("x = ['a']\n" + quelle)
    assert len(funde) == 1


def test_konstante_ueberschattet_rot():
    quelle = "from subprocess import CREATE_NO_WINDOW\nCREATE_NO_WINDOW = 0\nsubprocess.run(x, creationflags=CREATE_NO_WINDOW)\n"
    assert len(_rot("x = ['a']\n" + quelle)) == 1
    param = "def start(CREATE_NO_WINDOW):\n    subprocess.run(x, creationflags=CREATE_NO_WINDOW)\n"
    assert len(_rot("x = ['a']\n" + param)) == 1


def test_funktions_lokaler_import_von_subprocess_ist_nicht_beweisbar():
    quelle = "def start():\n    import subprocess\n    subprocess.run(['a'], creationflags=subprocess.CREATE_NO_WINDOW)\n"
    assert len(_funde(quelle)) == 1


def test_stern_import_macht_herkunft_unbeweisbar():
    quelle = "from fremd import *\nfrom start_hilfe import verborgen_kwargs\nimport subprocess\nsubprocess.run(x, **verborgen_kwargs())\n"
    assert len(_funde(quelle)) == 1


# ---------------------------------------------------------------------------------------------
# Grundsatz: Variablen nur bei genau einer direkten Zuweisung davor (Art A)
# ---------------------------------------------------------------------------------------------
def test_einfache_einzige_zuweisung_gruen():
    quelle = "def f():\n    flags = subprocess.CREATE_NO_WINDOW\n    subprocess.run(['a'], creationflags=flags)\n"
    assert _rot(quelle) == []
    modul = "FLAGS = subprocess.CREATE_NO_WINDOW\nsubprocess.run(['a'], creationflags=FLAGS)\n"
    assert _rot(modul) == []
    in_funktion = "FLAGS = subprocess.CREATE_NO_WINDOW\ndef f():\n    subprocess.run(['a'], creationflags=FLAGS)\n"
    assert _rot(in_funktion) == []


def test_variable_kette_gruen():
    quelle = ("def f():\n    basis = subprocess.CREATE_NO_WINDOW\n    flags = basis | subprocess.CREATE_NEW_PROCESS_GROUP\n"
              "    subprocess.run(['a'], creationflags=flags)\n")
    assert _rot(quelle) == []


@pytest.mark.parametrize("quelle", [
    # bedingte Zuweisung
    "def f(c):\n    if c:\n        flags = subprocess.CREATE_NO_WINDOW\n    subprocess.run(['a'], creationflags=flags)\n",
    "def f(c):\n    flags = 0\n    if c:\n        flags = subprocess.CREATE_NO_WINDOW\n    subprocess.run(['a'], creationflags=flags)\n",
    # erweiterte Zuweisung
    "def f():\n    flags = subprocess.CREATE_NEW_PROCESS_GROUP\n    flags |= subprocess.CREATE_NO_WINDOW\n"
    "    subprocess.run(['a'], creationflags=flags)\n",
    # Parameter
    "def f(flags):\n    subprocess.run(['a'], creationflags=flags)\n",
    # Zuweisung nach dem Aufruf
    "def f():\n    subprocess.run(['a'], creationflags=flags)\n    flags = subprocess.CREATE_NO_WINDOW\n",
    # Zuweisung in Schleife / try
    "def f():\n    for _ in range(2):\n        flags = subprocess.CREATE_NO_WINDOW\n    subprocess.run(['a'], creationflags=flags)\n",
    "def f():\n    try:\n        flags = subprocess.CREATE_NO_WINDOW\n    finally:\n        pass\n"
    "    subprocess.run(['a'], creationflags=flags)\n",
    # Tupel-Zuweisung
    "def f():\n    flags, x = subprocess.CREATE_NO_WINDOW, 1\n    subprocess.run(['a'], creationflags=flags)\n",
    # nicht auswertbarer Wert
    "def f():\n    flags = compute()\n    subprocess.run(['a'], creationflags=flags)\n",
    # nonlocal
    "def aussen():\n    flags = subprocess.CREATE_NO_WINDOW\n    def innen():\n        nonlocal flags\n"
    "        subprocess.run(['a'], creationflags=flags)\n",
    # global-Rebind
    "FLAGS = subprocess.CREATE_NO_WINDOW\ndef f():\n    global FLAGS\n    FLAGS = 0\nsubprocess.run(['a'], creationflags=FLAGS)\n",
    # Attribut / Funktionsergebnis
    "subprocess.run(['a'], creationflags=self.flags)\n",
    "subprocess.run(['a'], creationflags=berechne())\n",
])
def test_variable_nicht_beweisbar_rot(quelle):
    assert len(_rot(quelle)) == 1


# ---------------------------------------------------------------------------------------------
# **kwargs
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("quelle", [
    "subprocess.run(['a'], **{'creationflags': subprocess.CREATE_NO_WINDOW})\n",
    "subprocess.run(['a'], **dict(creationflags=subprocess.CREATE_NO_WINDOW))\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW, 'check': True}\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = dict(check=True, creationflags=0x08000000)\n    subprocess.run(['a'], **kw)\n",
    "from start_hilfe import verborgen_kwargs\ndef f():\n    kw = verborgen_kwargs()\n    subprocess.run(['a'], **kw)\n",
    "from start_hilfe import verborgen_kwargs\nsubprocess.run(['a'], check=True, **verborgen_kwargs())\n",
    "from start_hilfe import verborgen_kwargs\nsubprocess.run(['a'], **{'check': True, **verborgen_kwargs()})\n",
])
def test_kwargs_gruen(quelle):
    assert _rot(quelle) == []


@pytest.mark.parametrize("quelle", [
    "def f(**kw):\n    subprocess.run(['a'], **kw)\n",
    "def f(kw):\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW}\n    kw['creationflags'] = 0\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW}\n    kw.update(creationflags=0)\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW}\n    aendere(kw)\n    subprocess.run(['a'], **kw)\n",
    "def f(c):\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW}\n    if c:\n        kw = {}\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'check': True}\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW, **anderes()}\n    subprocess.run(['a'], **kw)\n",
    "def f():\n    kw = {'creationflags': subprocess.CREATE_NO_WINDOW, 'creationflags': 0}\n    subprocess.run(['a'], **kw)\n",
    "subprocess.run(['a'], **prozessgruppe_kwargs())\n",
    "from adapter_puls import prozessgruppe_kwargs\nsubprocess.run(['a'], **prozessgruppe_kwargs())\n",
])
def test_kwargs_nicht_beweisbar_rot(quelle):
    assert len(_rot(quelle)) == 1


# ---------------------------------------------------------------------------------------------
# Arten ohne creationflags und Fabrik-Weitergabe
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("zeile", [
    "subprocess.getoutput('dir')",
    "subprocess.getstatusoutput('dir')",
    "os.system('dir')",
    "os.popen('dir')",
    "os.startfile('x')",
    "os.spawnl(os.P_NOWAIT, 'a', 'a')",
    "os.execv('a', ['a'])",
    "multiprocessing.Process(target=f)",
    "multiprocessing.Pool(2)",
    "concurrent.futures.ProcessPoolExecutor()",
    "pty.spawn(['a'])",
])
def test_arten_ohne_creationflags_immer_rot(zeile):
    kopf = "import multiprocessing\nimport concurrent.futures\nimport pty\n"
    funde = _funde(KOPF + kopf + zeile + "\n")
    assert len(funde) == 1 and "ohne creationflags-Parameter" in funde[0].grund


def test_arten_ohne_creationflags_ueber_alias():
    assert len(_funde("import os as betriebssystem\nbetriebssystem.system('dir')\n")) == 1
    assert len(_funde("from os import system\nsystem('dir')\n")) == 1
    assert len(_funde("from concurrent.futures import ProcessPoolExecutor as P\nP()\n")) == 1
    assert len(_funde("from multiprocessing import Process\nProcess(target=f)\n")) == 1


def test_fabrik_weitergabe_rot():
    assert len(_rot("import functools\np = functools.partial(subprocess.run, ['a'])\n")) == 1
    assert len(_rot("def f(fabrik=subprocess.Popen):\n    return fabrik\n")) >= 1   # Default und Rueckgabe des Alias
    assert len(_rot("liste = [subprocess.run]\n")) == 1
    assert len(_rot("def f(g):\n    return g\nf(subprocess.Popen)\n")) == 1
    assert len(_rot("class K(subprocess.Popen):\n    pass\n")) == 1
    # an den Wrapper weitergereicht: nicht die Weitergabe, nur der Wrapper-Aufruf wird beurteilt
    assert _rot("import lastsicht\nlastsicht.run(subprocess.Popen, ['a'], creationflags=0x08000000)\n") == []
    # kein Wert-Kontext: Typ-Hinweis, isinstance, Attribut-Kette
    assert _rot("def f() -> subprocess.Popen:\n    return None\n") == []
    assert _rot("ok = isinstance(None, subprocess.Popen)\n") == []
    assert _rot("alt = subprocess.Popen.__init__\n") == []


def test_getattr_dynamisch_rot():
    assert len(_rot("name = 'run'\ngetattr(subprocess, name)(['a'])\n")) == 1
    assert len(_rot("getattr(subprocess, 'run')(['a'])\n")) == 1
    assert _rot("x = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)\n") == []


def test_unabhaengige_funktionen_gleichen_namens_werden_nicht_gemeldet():
    assert _funde("def run(x):\n    return x\nrun(1)\nlast.run(1)\nself.run(2)\n") == []


# ---------------------------------------------------------------------------------------------
# Neu-Regel auf Zeilenebene (ohne git)
# ---------------------------------------------------------------------------------------------
ALT = ("import subprocess\n"            # 1
       "\n"                              # 2
       "def f(x):\n"                     # 3
       "    flags = subprocess.CREATE_NO_WINDOW\n"   # 4
       "    subprocess.run(\n"           # 5
       "        x,\n"                    # 6
       "        creationflags=flags,\n"  # 7
       "    )\n"                        # 8
       "\n"                              # 9
       "def g(x):\n"                     # 10
       "    subprocess.run(x)\n"         # 11
       "    return 1\n")                 # 12


def test_unberuehrter_altaufruf_wird_nicht_gemeldet():
    assert fp.pruefe_quelle(ALT, {12}) == []
    assert fp.pruefe_quelle(ALT, {2}) == []


def test_beruehrte_zeile_im_bereich_loest_pruefung_aus():
    assert [f.zeile for f in fp.pruefe_quelle(ALT, {11})] == [11]
    assert [f.zeile for f in fp.pruefe_quelle(ALT, {10})] == []      # Kopf der Funktion ist nicht der Aufruf
    assert [f.zeile for f in fp.pruefe_quelle(ALT, {10, 11, 12})] == [11]


def test_aenderung_nur_an_der_zuweisung_prueft_den_aufruf():
    geaendert = ALT.replace("flags = subprocess.CREATE_NO_WINDOW", "flags = subprocess.CREATE_NEW_PROCESS_GROUP")
    assert [f.zeile for f in fp.pruefe_quelle(geaendert, {4})] == [5]
    assert fp.pruefe_quelle(geaendert, {12}) == []                    # Zuweisung unberuehrt: Aufruf aussen vor


def test_entferntes_creationflags_wird_ueber_den_loesch_anker_gefunden():
    ohne_flag = ALT.replace("        creationflags=flags,\n", "")
    # Loesch-Hunk `@@ -7 +6,0 @@`: Anker sind die neuen Zeilen 6 und 7 (innerhalb des Aufrufs 5-7)
    assert [f.zeile for f in fp.pruefe_quelle(ohne_flag, {6, 7})] == [5]


def test_beruehrung_an_der_grenze_des_aufrufs():
    quelle = "import subprocess\nsubprocess.run(\n    ['a']\n)\nx = 1\n"
    assert [f.zeile for f in fp.pruefe_quelle(quelle, {4})] == [2]
    assert fp.pruefe_quelle(quelle, {5}) == []


def test_eigene_dateien_bestehen_die_eigene_pruefung():
    for datei in (_SCRIPTS / "fenster_pruefung.py", Path(__file__)):
        text = datei.read_text(encoding="utf-8")
        assert fp.pruefe_quelle(text, range(1, text.count("\n") + 3)) == [], datei.name


# ---------------------------------------------------------------------------------------------
# Diff-Faelle gegen ein Wegwerf-Repo (Index = PR-Kopf, HEAD = Basis, wie im Job ks-gate)
# ---------------------------------------------------------------------------------------------
def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false",
                        "-c", "core.safecrlf=false", "-c", "commit.gpgsign=false", *args],
                       cwd=repo, capture_output=True, text=True, encoding="utf-8",
                       timeout=300, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _schreibe(repo, dateien):
    for pfad, inhalt in dateien.items():
        p = Path(repo) / pfad
        if inhalt is None:
            p.unlink()
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def _pr(tmp_path, monkeypatch, basis, neu, nachricht="aenderung"):
    """Basis committen, `neu` anwenden und committen, dann `reset --soft` auf die Basis; gibt den Bereich zurueck."""
    _git(tmp_path, "init", "-q")
    _schreibe(tmp_path, basis)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "basis", "--allow-empty")
    basis_sha = _git(tmp_path, "rev-parse", "HEAD")
    _schreibe(tmp_path, neu)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", nachricht, "--allow-empty")
    kopf = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "reset", "-q", "--soft", basis_sha)
    monkeypatch.chdir(tmp_path)
    return f"{basis_sha}..{kopf}"


def _lauf(tmp_path, monkeypatch, basis, neu, nachricht="aenderung"):
    return fp.pruefe(_pr(tmp_path, monkeypatch, basis, neu, nachricht))


BASIS = "import subprocess\n\ndef f():\n    return 1\n"


def test_beispiel4_neue_zeile_ohne_flag_rot_mit_datei_und_zeile(tmp_path, monkeypatch):
    neu = BASIS + 'subprocess.run(["git", "status"])\n'
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": neu})
    assert rc == 1
    assert any(z.startswith("ROT: scripts/a.py:5: subprocess.run") for z in aus)


@pytest.mark.parametrize("zeile", [
    'subprocess.run(["git", "status"], creationflags=subprocess.CREATE_NO_WINDOW)',
    'subprocess.run(["git", "status"], **verborgen_kwargs())',
    'subprocess.run(["git", "status"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)',
])
def test_beispiel4_mit_schutz_gruen(tmp_path, monkeypatch, zeile):
    neu = "from start_hilfe import verborgen_kwargs\n" + BASIS + zeile + "\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": neu})
    assert rc == 0, aus
    assert aus[-1] == "Fenster-Pruefung gruen (0 Ausnahme(n) genutzt)."


def test_beispiel4_nur_process_group_rot(tmp_path, monkeypatch):
    neu = BASIS + 'subprocess.run(["git", "status"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)\n'
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": neu})
    assert rc == 1 and any("ROT: scripts/a.py:5:" in z for z in aus)


def test_beispiel4_commit_ausnahme_gruen_und_genannt(tmp_path, monkeypatch):
    neu = BASIS + 'subprocess.run(["git", "status"])\n'
    nachricht = "Aenderung\n\nFenster-sichtbar: scripts/a.py · interaktives Kind, Fenster gewollt\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": neu}, nachricht)
    assert rc == 0
    assert any(z.startswith("Ausnahme genutzt: scripts/a.py (1 Stelle(n))") and "interaktives Kind" in z for z in aus)


def test_ausnahme_gilt_nur_fuer_den_genannten_pfad(tmp_path, monkeypatch):
    neu = {"scripts/a.py": BASIS + "subprocess.run(['a'])\n", "scripts/b.py": BASIS + "subprocess.run(['b'])\n"}
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": BASIS, "scripts/b.py": BASIS}, neu,
                    "x\n\nFenster-sichtbar: scripts/a.py · Grund\n")
    assert rc == 1
    assert any(z.startswith("Ausnahme genutzt: scripts/a.py") for z in aus)
    assert any(z.startswith("ROT: scripts/b.py:5") for z in aus)
    assert not any(z.startswith("ROT: scripts/a.py") for z in aus)


def test_unveraenderte_altzeile_ohne_flag_wird_nicht_gemeldet(tmp_path, monkeypatch):
    alt = BASIS + 'subprocess.run(["git", "status"])\n'
    neu = alt + "\nx = 1\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": alt}, {"scripts/a.py": neu})
    assert rc == 0, aus


def test_geaenderte_altzeile_wird_gemeldet(tmp_path, monkeypatch):
    alt = BASIS + 'subprocess.run(["git", "status"])\n'
    neu = BASIS + 'subprocess.run(["git", "log"])\n'
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": alt}, {"scripts/a.py": neu})
    assert rc == 1 and any("ROT: scripts/a.py:5" in z for z in aus)


def test_reines_loeschen_der_creationflags_zeile_ist_rot(tmp_path, monkeypatch):
    alt = ("import subprocess\n\ndef f():\n    subprocess.run(\n        ['git', 'status'],\n"
           "        creationflags=subprocess.CREATE_NO_WINDOW,\n    )\n")
    neu = alt.replace("        creationflags=subprocess.CREATE_NO_WINDOW,\n", "")
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": alt}, {"scripts/a.py": neu})
    assert rc == 1 and any("ROT: scripts/a.py:4:" in z for z in aus), aus


def test_aenderung_nur_an_der_zuweisung_ist_rot(tmp_path, monkeypatch):
    alt = ("import subprocess\n\ndef f():\n    flags = subprocess.CREATE_NO_WINDOW\n"
           "    subprocess.run(['git'], creationflags=flags)\n")
    neu = alt.replace("CREATE_NO_WINDOW", "CREATE_NEW_PROCESS_GROUP")
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": alt}, {"scripts/a.py": neu})
    assert rc == 1 and any("ROT: scripts/a.py:5:" in z for z in aus), aus


def test_unberuehrter_aufruf_bei_aenderung_woanders_nicht_gemeldet(tmp_path, monkeypatch):
    alt = BASIS + "def g():\n    subprocess.run(['a'])\n    return 1\n"
    neu = alt.replace("def f():\n    return 1\n", "def f():\n    return 2\n")
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": alt}, {"scripts/a.py": neu})
    assert rc == 0, aus


def test_neue_datei_alle_aufrufe_neu(tmp_path, monkeypatch):
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"},
                    {"plan/skript.py": "import subprocess\nsubprocess.run(['a'])\n"})
    assert rc == 1 and any("ROT: plan/skript.py:2" in z for z in aus)


def test_geloeschte_datei_nichts_zu_pruefen(tmp_path, monkeypatch):
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": "import subprocess\nsubprocess.run(['a'])\n"},
                    {"scripts/a.py": None})
    assert rc == 0, aus


def test_umbenannt_mit_neuem_start_rot_reine_umbenennung_nicht(tmp_path, monkeypatch):
    inhalt = "".join(f"x{i} = {i}\n" for i in range(30)) + "import subprocess\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": inhalt},
                    {"scripts/a.py": None, "scripts/b.py": inhalt + "subprocess.run(['a'])\n"})
    assert rc == 1 and any("ROT: scripts/b.py:32" in z for z in aus), aus


def test_reine_umbenennung_ohne_inhaltsaenderung_keine_meldung(tmp_path, monkeypatch):
    inhalt = "import subprocess\nsubprocess.run(['a'])\n" + "".join(f"x{i} = {i}\n" for i in range(30))
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": inhalt}, {"scripts/a.py": None, "scripts/b.py": inhalt})
    assert rc == 0, aus


def test_ausnahme_bei_umbenennung_zaehlt_der_neue_pfad(tmp_path, monkeypatch):
    inhalt = "".join(f"x{i} = {i}\n" for i in range(30)) + "import subprocess\n"
    neu = {"scripts/a.py": None, "scripts/b.py": inhalt + "subprocess.run(['a'])\n"}
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/a.py": inhalt}, neu, "x\n\nFenster-sichtbar: scripts/b.py · Grund\n")
    assert rc == 0, aus
    assert any(z.startswith("Ausnahme genutzt: scripts/b.py") for z in aus)


def test_nicht_py_dateien_und_ausgenommene_orte_werden_nicht_geprueft(tmp_path, monkeypatch):
    start = "import subprocess\nsubprocess.run(['a'])\n"
    neu = {"tools/x.ps1": "Start-Process a\n", "docs/x.md": start, "scripts/" + _ARCHIV_ORDNER + "/alt.py": start,
           "tests/fixtures/probe.py": start}
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, neu)
    assert rc == 0, aus


def test_plan_und_tools_werden_geprueft(tmp_path, monkeypatch):
    start = "import subprocess\nsubprocess.run(['a'])\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"plan/a/treiber.py": start, "tools/b.py": start})
    assert rc == 1
    assert any("ROT: plan/a/treiber.py:2" in z for z in aus) and any("ROT: tools/b.py:2" in z for z in aus)


@pytest.mark.parametrize("fehlerart", [SyntaxError, ValueError, RecursionError, fp.GitFehler, OSError])
@pytest.mark.parametrize("fehlerort", ["umzug", "nachauswertung"])
def test_ausfall_hat_eigenen_code_und_fund_geht_vor(tmp_path, monkeypatch, fehlerart, fehlerort):
    # Naechster Test: test_syntaxfehler_ist_rot_fail_closed kennt keine Mischung aus Fund und Ausfall.
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"},
                    {"scripts/kaputt.py": "def f(:\n"})
    assert rc == 3 and any("nicht parsebar" in z for z in aus), aus
    (tmp_path / "gemischt").mkdir()
    bereich = _pr(tmp_path / "gemischt", monkeypatch, {"README.txt": "x\n"},
                  {"scripts/a.py": "import subprocess\nsubprocess.run(['a'])\n",
                   "scripts/z.py": "def f(:\n"})
    rc, aus = fp.pruefe(bereich)
    assert rc == 1 and any("ROT: scripts/a.py:2" in z for z in aus)
    assert any("nicht parsebar" in z for z in aus)
    # Runde 3: Fehler gezielt nach der echten ersten Fund-Erkennung ausloesen.
    # V4: Nur der defekte Umzugsvergleich/die defekte Nachauswertung wird ersetzt,
    # nicht die erste Analyse oder die Entscheidung ueber den bereits erkannten Fund.
    echte_funde = fp.Analyse.funde
    def kaputt(*args):
        raise fehlerart("Nachvergleich fehlgeschlagen")
    with monkeypatch.context() as m:
        if fehlerort == "umzug":
            m.setattr(fp._Umzug, "zeilen", kaputt)
        else:
            m.setattr(fp._Umzug, "zeilen", lambda *a: {1})
            def nachauswertung(self, zeilen):
                if zeilen == {2}:
                    return kaputt()
                return echte_funde(self, zeilen)
            m.setattr(fp.Analyse, "funde", nachauswertung)
        rc, aus = fp.pruefe(bereich)
        assert rc == 1, aus
        assert any("ROT: scripts/a.py:2" in z for z in aus), aus
        assert any("Nachvergleich fehlgeschlagen" in z and "NICHT PRUEFBAR" in z for z in aus), aus
    # Git kann auch erst nach einem echten Fund ausfallen: Fund darf nicht verloren gehen.
    echt = fp._git
    def git(*args):
        if args == ("show", ":scripts/z.py"):
            raise fp.GitFehler("Lesen fehlgeschlagen")
        return echt(*args)
    monkeypatch.setattr(fp, "_git", git)
    assert fp.pruefe(bereich)[0] == 1
    monkeypatch.setattr(fp, "_git", lambda *a: (_ for _ in ()).throw(fp.GitFehler("git kaputt")))
    assert fp.main(["--bereich", bereich]) == 3
    # Skript-Einstieg: eigener Import-Fehler muss ebenfalls den Ausfall-Code liefern.
    import builtins
    import runpy
    echter_import = builtins.__import__
    for modul in ("verschiebung_erkennen", "start_hilfe", "testgate_klassen"):
        def importiere(name, *args, **kwargs):
            if name == modul:
                raise ImportError("Modul nicht ladbar")
            return echter_import(name, *args, **kwargs)
        with monkeypatch.context() as m:
            m.setattr(builtins, "__import__", importiere)
            with pytest.raises(SystemExit) as exc:
                runpy.run_path(fp.__file__, run_name="__main__")
            assert exc.value.code == 3


def test_syntaxfehler_ist_rot_fail_closed(tmp_path, monkeypatch):
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"scripts/kaputt.py": "def f(:\n    pass\n"})
    # W13-C1a-E4: Ausfall ist kein Fund; eigener Code, nicht als bestanden behauptet.
    assert rc == 3 and any("NICHT PRUEFBAR: scripts/kaputt.py:1" in z and "nicht parsebar" in z for z in aus), aus


def test_nicht_dekodierbare_datei_ist_rot(tmp_path, monkeypatch):
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"},
                    {"scripts/latin.py": "# \xe4\xf6\xfc\nimport subprocess\n".encode("latin-1")})
    # W13-C1a-E4: UTF-8-Ausfall bekommt ausschliesslich Code 3.
    assert rc == 3 and any("nicht als UTF-8 lesbar" in z for z in aus), aus


def test_bom_datei_wird_gelesen(tmp_path, monkeypatch):
    inhalt = b"\xef\xbb\xbfimport subprocess\nsubprocess.run(['a'])\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"scripts/bom.py": inhalt})
    assert rc == 1 and any("ROT: scripts/bom.py:2" in z for z in aus), aus


def test_crlf_datei_zeilennummern_stimmen(tmp_path, monkeypatch):
    inhalt = b"import subprocess\r\nx = 1\r\nsubprocess.run(['a'])\r\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"scripts/crlf.py": inhalt})
    assert rc == 1 and any("ROT: scripts/crlf.py:3" in z for z in aus), aus


def test_binaerdatei_wird_uebergangen_und_genannt(tmp_path, monkeypatch):
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"scripts/b.py": b"\x00\x01\x02import subprocess\x00"})
    assert rc == 0 and any(z == "uebergangen (Binaerdatei): scripts/b.py" for z in aus), aus


def test_git_fehler_ist_rot_fail_closed(tmp_path, monkeypatch):
    _pr(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": BASIS + "x = 1\n"})
    rc, aus = fp.pruefe("0000000000000000000000000000000000000000..1111111111111111111111111111111111111111")
    # W13-C1a-E4: Git-Ausfall bleibt laut, unterscheidet sich aber von echten Funden.
    assert rc == 3 and aus[0].startswith("NICHT PRUEFBAR: git nicht lesbar")


def test_ausgabe_ist_ascii(tmp_path, monkeypatch):
    neu = BASIS + 'subprocess.run(["git", "status"])\n'
    nachricht = "x\n\nFenster-sichtbar: scripts/\u00e4.py · Gr\u00fcnde\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"scripts/\u00e4.py": BASIS}, {"scripts/\u00e4.py": neu}, nachricht)
    assert rc == 0
    assert all(z.isascii() for z in aus), aus


def test_main_liest_bereich_und_gibt_exit_code(tmp_path, monkeypatch, capsys):
    bereich = _pr(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": BASIS + "subprocess.run(['a'])\n"})
    assert fp.main(["--bereich", bereich]) == 1
    assert "ROT: scripts/a.py:5" in capsys.readouterr().err


def test_nichts_vorgemerkt_trotz_aenderungen_im_bereich_ist_nicht_pruefbar(tmp_path, monkeypatch):
    # #5809: direkt aufgerufen (ohne `reset --soft`) meldete die Pruefung gruen, obwohl sie nichts las.
    bereich = _pr(tmp_path, monkeypatch, {"scripts/a.py": BASIS}, {"scripts/a.py": BASIS + "subprocess.run(['a'])\n"})
    basis, kopf = bereich.split("..")
    _git(tmp_path, "reset", "-q", "--soft", kopf)
    rc, aus = fp.pruefe(bereich)
    # W13-C1a-E4: leerer Index ist Ausfall, niemals ein Fenster-Fund.
    assert rc == 3 and len(aus) == 1 and "NICHT PRUEFBAR" in aus[0] and f"git reset --soft {basis}" in aus[0], aus
    assert fp.pruefe(f"{kopf}..{kopf}")[0] == 0  # wirklich leerer Bereich bleibt gruen


# ---------------------------------------------------------------------------------------------
# Workflow: neuer Schritt im Job ks-gate (keine neuen Jobs)
# ---------------------------------------------------------------------------------------------


# ---------------------------------------------------------------------------------------------
# Audit-Nachbesserung: Reihenfolge der Quellen, Modul-Zuweisung, Lese-/Parse-Fehler ohne Ausnahme
# ---------------------------------------------------------------------------------------------
_HILFE = "from start_hilfe import verborgen_kwargs\ndef f(kw):\n    "


@pytest.mark.parametrize("aufruf, gruen", [
    ("subprocess.run(['a'], **verborgen_kwargs(), **kw)", False),      # spaeteres **kw kann ueberschreiben
    ("subprocess.run(['a'], **kw, **verborgen_kwargs())", True),       # letzte Quelle beweisbar
    ("subprocess.run(['a'], creationflags=0x08000000, **kw)", False),
    ("subprocess.run(['a'], **verborgen_kwargs(), creationflags=0)", False),
    ("subprocess.run(['a'], creationflags=0, **verborgen_kwargs())", True),
])
def test_effektive_reihenfolge_der_quellen(aufruf, gruen):
    assert (_rot(_HILFE + aufruf + "\n") == []) is gruen


def test_modul_zuweisung_macht_aufruf_meldepflichtig():
    assert len(_rot("m = subprocess\nm.run(['a'])\n")) == 1
    assert len(_rot("m = subprocess\nn = m\nn.Popen(['a'])\n")) == 1
    assert len(_rot("sp = os\nsp.system('dir')\n")) == 1
    assert len(_rot("getattr(subprocess, 'run')(['a'])\n")) == 1


def test_lese_und_parse_fehler_nie_per_ausnahme_unterdrueckbar(tmp_path, monkeypatch):
    nachricht = "x\n\nFenster-sichtbar: scripts/kaputt.py · Grund\n"
    rc, aus = _lauf(tmp_path, monkeypatch, {"README.txt": "x\n"}, {"scripts/kaputt.py": "def f(:\n"}, nachricht)
    # W13-C1a-E4: Ausfall nicht durch Ausnahme verschweigen, mit eigenem Code melden.
    assert rc == 3 and any("nicht parsebar" in z for z in aus)


# ---------------------------------------------------------------------------------------------
# Audit Runde 2: Start-Objekte als Wert, dynamischer Modulzugriff, positionales creationflags
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("quelle", [
    "start = subprocess.run\nstart(['cmd'])\n",
    "from subprocess import run as start\nstart(['cmd'])\n",
    "import functools\nstart = functools.partial(subprocess.run, check=True)\nstart(['cmd'])\n",
    "from functools import partial\nstart = partial(subprocess.Popen)\nstart(['cmd'])\n",
    "def f(fabrik=subprocess.Popen):\n    return fabrik(['cmd'])\n",
    "start = lambda *a: subprocess.run\nstart()(['cmd'])\n",
    "def hole():\n    return subprocess.run\nhole()(['cmd'])\n",
    "m = subprocess\nn = m.run\nn(['cmd'])\n",
    "import os as o\ns = o.system\ns('dir')\n",
])
def test_start_objekt_als_wert_macht_aufruf_zum_start(quelle):
    text = KOPF + quelle
    zeilen = {text.count("\n")}                       # nur die letzte Zeile (neuer Aufruf) beruehrt
    assert any(f.zeile == text.count("\n") or f.zeile == text.count("\n") - 1 for f in fp.pruefe_quelle(text, zeilen)), quelle


def test_vorbestehender_alias_und_neuer_aufruf_wird_gemeldet_alter_nicht():
    alt = KOPF + "start = subprocess.run\n"
    assert fp.pruefe_quelle(alt + "x = 1\n", {5}) == []
    funde = fp.pruefe_quelle(alt + "start(['cmd'])\n", {4})
    assert [f.zeile for f in funde] == [4]


def test_alias_aufruf_mit_beweisbarem_schutz_bleibt_gruen():
    text = KOPF + "start = subprocess.run\nstart(['cmd'], creationflags=0x08000000)\n"
    assert fp.pruefe_quelle(text, {4}) == []             # nur der Aufruf ist neu, die Alt-Zuweisung unberuehrt


@pytest.mark.parametrize("zeile", [
    "importlib.import_module('subprocess').run(['cmd'])",
    "importlib.import_module('os').system('dir')",
    "sys.modules['subprocess'].run(['cmd'])",
    "__import__('subprocess').run(['cmd'])",
    "importlib.import_module(name).run(['cmd'])",
    "importlib.import_module(name).system('dir')",
    "m = importlib.import_module('subprocess')\nm.run(['cmd'])",
    "m = sys.modules['subprocess']\nm.Popen(['cmd'])",
])
def test_dynamischer_modulzugriff_wird_gemeldet(zeile):
    assert len(_rot("import importlib, sys\nname = 'x'\n" + zeile + "\n")) == 1


def test_dynamischer_zugriff_auf_fremdes_modul_nicht_gemeldet():
    assert _rot("import importlib\nimportlib.import_module('json').dumps({})\n") == []


_POS = "subprocess.Popen(['a'], -1, None, None, None, None, None, True, False, None, None, None, None, "


@pytest.mark.parametrize("wert, gruen", [
    ("0x08000000", True), ("subprocess.CREATE_NO_WINDOW", True), ("0", False),
    ("subprocess.CREATE_NEW_PROCESS_GROUP", False), ("subprocess.CREATE_NO_WINDOW | 0x10", False),
])
def test_positionales_creationflags_wird_ausgewertet(wert, gruen):
    assert (_rot(_POS + wert + ")\n") == []) is gruen


def test_dreizehn_positionsargumente_ohne_flag_rot():
    assert len(_rot("subprocess.Popen(['a'], -1, None, None, None, None, None, True, False, None, None, None, None)\n")) == 1


# ---------------------------------------------------------------------------------------------
# Start-Objekte an Attribut/Container gebunden; *args vor dem creationflags-Index
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("quelle, zeile", [
    ("class K:\n    def __init__(self):\n        self.start = subprocess.run\n", 6),
    ("obj = object()\nobj.x = functools.partial(subprocess.run, check=True)\n", 5),
    ("liste = []\nliste.append(subprocess.run)\n", 5),
    ("tabelle = {'a': subprocess.Popen}\n", 4),
    ("tabelle = {}\ntabelle['a'] = subprocess.Popen\n", 5),
])
def test_bindung_an_attribut_oder_container_wird_gemeldet(quelle, zeile):
    text = KOPF + "import functools\n" + quelle
    assert [f.zeile for f in fp.pruefe_quelle(text, {zeile})] == [zeile]
    assert fp.pruefe_quelle(text, {1}) == []


def test_aufruf_ueber_attribut_mit_start_bindung_gilt_als_start():
    text = (KOPF + "class K:\n    def __init__(self):\n        self.start = subprocess.run\n"
            "    def los(self):\n        self.start(['cmd'])\n")
    assert [f.zeile for f in fp.pruefe_quelle(text, {7})] == [7]          # nur der Aufruf beruehrt
    gruen = text.replace("self.start(['cmd'])", "self.start(['cmd'], creationflags=0x08000000)")
    assert fp.pruefe_quelle(gruen, {7}) == []
    assert fp.pruefe_quelle(text.replace("self.start(", "self.anderes("), {7}) == []


def test_sternargument_vor_dem_creationflags_index_ist_rot():
    assert len(_rot("subprocess.Popen(*argumente)\n")) == 1
    assert len(_rot("subprocess.run(*argumente, check=True)\n")) == 1


def test_container_bindung_macht_element_und_ergebnis_aufrufe_meldepflichtig():
    alt = KOPF + "d = {'a': subprocess.run}\n"
    for aufruf in ("d['a'](['cmd'])", "fs[0](['cmd'])", "get()(['cmd'])"):
        funde = fp.pruefe_quelle(alt + aufruf + "\n", {4})
        assert [f.zeile for f in funde] == [4], aufruf
    assert fp.pruefe_quelle(alt + "d['a'](['cmd'])\n", {1}) == []      # unberuehrt
    for bindung in ("l = []\nl.append(subprocess.run)\n", "t = {}\nt['k'] = subprocess.Popen\n", "l = [subprocess.run]\n"):
        text = KOPF + bindung + "t['a'](['cmd'])\n"
        assert [f.zeile for f in fp.pruefe_quelle(text, {text.count("\n")})] == [text.count("\n")], bindung


def test_ohne_container_bindung_bleibt_element_aufruf_unbeachtet():
    text = KOPF + "d = {'a': len}\nd['a']([1])\nget()([1])\n"
    assert fp.pruefe_quelle(text, set(range(1, 8))) == []


# ---------------------------------------------------------------------------------------------
# Audit Runde 3: alle Bindungsformen, Modul im Container, Namensraum-Zugriff
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bindung", [
    "start: object = subprocess.run",
    "start = None\nstart |= subprocess.run",
    "a, start = 1, subprocess.run",
    "[start, b] = [subprocess.run, 2]",
    "start = other = subprocess.run",
    "if (start := subprocess.run):\n    pass",
    "for start in [subprocess.run]:\n    pass",
    "x = [start for start in (subprocess.run,)]",
    "with subprocess.run as start:\n    pass",
    "match subprocess.run:\n    case start:\n        pass",
    "start = lambda: 0\nstart = subprocess.run",
])
def test_jede_bindungsform_macht_den_namen_zum_start(bindung):
    text = KOPF + bindung + "\nstart(['cmd'])\n"
    letzte = text.count("\n")
    assert any(f.zeile == letzte for f in fp.pruefe_quelle(text, {letzte})), bindung


@pytest.mark.parametrize("bindung", [
    "start, b = holen()",
    "start, *rest = holen()",
    "for start in holen():\n    pass",
    "with holen() as start:\n    pass",
    "match holen():\n    case (start, b):\n        pass",
])
def test_nicht_statischer_wert_ist_unbeweisbar_wenn_start_wert_im_modul(bindung):
    text = KOPF + "d = [subprocess.run]\n" + bindung + "\nstart(['cmd'])\n"
    letzte = text.count("\n")
    assert [f.zeile for f in fp.pruefe_quelle(text, {letzte})] == [letzte], bindung
    ohne = KOPF + bindung + "\nstart(['cmd'])\n"
    assert fp.pruefe_quelle(ohne, {ohne.count("\n")}) == [], bindung


@pytest.mark.parametrize("zeile", [
    "mods = [subprocess, os]\nmods[0].run(['cmd'])",
    "t = {'m': subprocess}\nt['m'].run(['cmd'])",
    "vars(subprocess)['run'](['cmd'])",
    "subprocess.__dict__['run'](['cmd'])",
    "m = subprocess\nname = 'run'\ngetattr(m, name)(['cmd'])",
    "m = subprocess\nvars(m)['run'](['cmd'])",
])
def test_modul_im_container_und_namensraum_zugriff_gemeldet(zeile):
    text = KOPF + zeile + "\n"
    assert fp.pruefe_quelle(text, range(1, text.count("\n") + 3)) != [], zeile


@pytest.mark.parametrize("quelle", [
    'def start(factory):\n    factory(["cmd", "/c", "exit"])\n',
    'def f(fabrik, p):\n    fabrik(["git", "status"], cwd=p)\n',
    'def f(fabrik):\n    fabrik("dir", shell=True)\n',
    'def f(*fabriken):\n    fabriken(("git",))\n',
    'g = lambda fabrik: fabrik(["git"])\n',
    'def f(**kw):\n    kw(["git"])\n',
])
def test_parameter_aufruf_in_programm_form_wird_gemeldet(quelle):
    assert len(_rot(quelle)) == 1, quelle


@pytest.mark.parametrize("quelle", [
    "def f(callback, x):\n    callback(x)\n",
    "def f(callback):\n    callback(1, 2)\n    callback()\n",
    "def f(callback):\n    callback(['a'] + liste)\n",
    'def f():\n    helfer(["git"])\n',
])
def test_parameter_callback_bleibt_gruen(quelle):
    assert _rot(quelle) == [], quelle


def test_unterklasse_von_popen_wird_start_alias():
    for kopf in ("class K(subprocess.Popen):\n    pass\n", "from subprocess import Popen as P\nclass K(P):\n    pass\n"):
        text = KOPF + kopf + "K(['cmd'])\n"
        letzte = text.count("\n")
        assert [f.zeile for f in fp.pruefe_quelle(text, {letzte})] == [letzte]
    ok = KOPF + "class K(subprocess.Popen):\n    pass\nK(['cmd'], creationflags=0x08000000)\n"
    assert fp.pruefe_quelle(ok, {ok.count("\n")}) == []


def test_mutationssuche_ist_auf_den_scope_der_bindung_beschraenkt():
    quelle = ("from start_hilfe import verborgen_kwargs\nkw = verborgen_kwargs()\n"
              "def andere():\n    kw = {}\n    kw['x'] = 1\n    kw.update(a=1)\n"
              "subprocess.run(['a'], **kw)\n")
    assert _rot(quelle) == []
    echt = quelle + "def schlecht():\n    global kw\n    kw['creationflags'] = 0\n"
    assert len(_rot(echt)) == 1


def test_parameter_aufruf_mit_nacktem_string_ist_nur_mit_popen_schluessel_rot():
    assert _rot('def begruessung(callback):\n    callback("Hallo")\n') == []
    assert len(_rot('def f(callback):\n    callback(["git", "status"])\n')) == 1
    assert len(_rot('def f(fabrik):\n    fabrik("dir", shell=True)\n')) == 1
