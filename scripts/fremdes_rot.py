"""SYS-TESTZURECHNUNG-01: nur nachgewiesen gleiches Bestands-Rot ausnehmen.

Die Systemgrenzen Git, pytest/XML und Herkunft liefern bei Unklarheit einen
Grund statt einer Freigabe. Kein Fallback und keine eigene Zeitgrenze.
"""
import git_lesen
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import startkoordination
from rot_vor_gruen import _pytest_summary

ABHAENGIGKEITS_MUSTER = ('requirements*.txt', ':(glob)**/requirements*.txt',
                         'pyproject.toml', ':(glob)**/pyproject.toml',
                         'package*.json', ':(glob)**/package*.json')

BASIS_START = """import os
import sys
import ks_rot_herkunft
import site
import runpy

if not sys.flags.safe_path:
    del sys.path[0]
site.main()
if not sys.flags.safe_path:
    sys.path.insert(0, os.getcwd())
runpy.run_module('pytest', run_name='__main__', alter_sys=True)
"""

HERKUNFT_PLUGIN = r"""
'''PYTEST_DONT_REWRITE: Herkunft vor und waehrend pytest belegen.'''
import json
import os
import re
import shlex
import sys
import threading
import urllib.parse

_root = os.path.normcase(os.path.realpath(os.environ['KS_ROT_ARBEITSBAUM']))
_git = os.path.join(_root, '.git')
_treffer = []
_prozesse = []
_folge = threading.local()
# Beim Laden gelesen: ein Test kann SystemRoot/ComSpec nicht nachtraeglich umlenken.
_system_cmd = os.path.normcase(os.path.join(os.environ.get('SystemRoot', ''), 'System32', 'cmd.exe'))


def _versionsabfrage(executable, befehl, cwd, env):
    '''Genau der Ersatz von platform bei WMI-Ausfall: <System-cmd.exe> /c "ver".'''
    if os.name != 'nt' or cwd is not None or env is not None or not isinstance(befehl, str):
        return False
    programm, _, rest = befehl.partition(' /c ')
    return (os.path.isabs(_system_cmd) and rest == '"ver"' and executable is not None
            and os.path.normcase(programm) == _system_cmd
            and os.path.normcase(os.fsdecode(executable)) == _system_cmd)


def _unter(pfad):
    if not isinstance(pfad, (str, bytes, os.PathLike)):
        return False
    p = os.path.normcase(os.path.realpath(os.fsdecode(pfad)))
    return (p == _root or p.startswith(_root + os.sep)) and not (p == _git or p.startswith(_git + os.sep))


def _zeigt(text):
    text = os.fsdecode(text).replace('\\', '/').casefold()
    normal = _root.replace('\\', '/').casefold()
    ende = r'''(?=$|[/\\:;'"()\[\]{}\s])'''
    if re.search(r'''(?<![\w./\\-])''' + re.escape(normal) + ende, text):
        return True
    ohne_slash = re.escape(normal.lstrip('/'))
    return re.search(r'''(?<![\w./\\-])file:(?:/{2,3}(?:localhost/)?|/)'''
                     + ohne_slash + ende, text) is not None


def _sqlite_pfad(text):
    roh = os.fsdecode(text)
    rest = roh[5:].split('#', 1)[0].split('?', 1)[0]
    if rest.startswith('//'):
        rest = rest[2:]
        if '/' not in rest:
            return None, True
        autoritaet, rest = rest.split('/', 1)
        if autoritaet and autoritaet.lower() != 'localhost':
            return None, True
        rest = '/' + rest
    pfad = urllib.parse.unquote(rest)
    if pfad == ':memory:':
        return None, False
    if os.name == 'nt' and re.match(r'^/[A-Za-z]:(?:/|$)', pfad):
        pfad = pfad[1:]
    if not pfad:
        return None, True
    return pfad, False


_GIT_ORTS_VARIABLEN = (
    'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR',
    'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES',
)


def _git_umgebung_zeigt(umgebung):
    if umgebung is None:
        umgebung = os.environ
    try:
        eintraege = list(umgebung.items())
    except (AttributeError, TypeError):
        return True
    for schluessel, wert in eintraege:
        if isinstance(schluessel, bytes):
            schluessel = os.fsdecode(schluessel)
        name = str(schluessel).upper()
        if name not in _GIT_ORTS_VARIABLEN and not name.startswith('GIT_CONFIG'):
            continue
        if wert is None:
            continue
        if not isinstance(wert, (str, bytes, os.PathLike)):
            return True
        if _zeigt(wert):
            return True
    return False


def _audit(ereignis, args):
    if ereignis == 'sqlite3.connect':
        roh = args[0]
        if isinstance(roh, (str, bytes, os.PathLike)) and os.fsdecode(roh).lower().startswith('file:'):
            pfad, unklar = _sqlite_pfad(roh)
            try:
                treffer = unklar or (pfad is not None and _unter(pfad))
            except (OSError, ValueError):
                treffer = True
            if treffer:
                _treffer.append(ereignis + ': ' + os.fsdecode(roh))
        elif _unter(roh):
            _treffer.append(ereignis + ': ' + os.fsdecode(roh))
    elif ereignis in ('open', 'os.listdir', 'os.scandir'):
        pfad = args[0]
        if pfad is None and ereignis in ('os.listdir', 'os.scandir'):
            pfad = os.getcwd()
        if _unter(pfad):
            _treffer.append(ereignis + ': ' + os.fsdecode(pfad))
    elif ereignis == 'subprocess.Popen':
        executable, befehl, cwd, _env = args
        if isinstance(befehl, str):
            woerter = shlex.split(befehl, posix=False)
        else:
            woerter = list(befehl)
        programm = executable if executable is not None else (woerter[0] if woerter else '')
        name = os.path.basename(os.fsdecode(programm).strip('"')).lower()
        erlaubt = (name in ('git', 'git.exe') and not _unter(cwd if cwd is not None else os.getcwd())
                   and not any(_zeigt(w) for w in woerter) and not (cwd is not None and _zeigt(cwd))
                   and not _git_umgebung_zeigt(_env))
        _folge.git = erlaubt and executable is None
        # shell=True traegt hier den cmd.exe-Pfad als Programm, nicht None.
        _folge.ver = executable if _versionsabfrage(executable, befehl, cwd, _env) else None
        if not erlaubt and _folge.ver is None:
            _prozesse.append(ereignis)
    elif ereignis == '_winapi.CreateProcess':
        # Die Befehlszeile dieses Ereignisses ist unbrauchbar (CPython meldet Zeichensalat):
        # geprueft wird sie oben, hier zaehlt nur dasselbe Programm, genau einmal.
        ver = getattr(_folge, 'ver', None)
        erlaubt = ((getattr(_folge, 'git', False) and args[0] is None)
                   or (ver is not None and args[0] == ver))
        _folge.git, _folge.ver = False, None
        if not erlaubt:
            _prozesse.append(ereignis)
    elif (ereignis in ('os.system', 'os.exec', 'os.posix_spawn', 'os.spawn',
                        'os.startfile', 'os.startfile/2', 'os.fork', 'os.forkpty')
          or ereignis.startswith(('os.exec.', 'os.spawn.'))):
        _prozesse.append(ereignis)


sys.addaudithook(_audit)


def pytest_sessionfinish(session, exitstatus):
    for name, modul in list(sys.modules.items()):
        pfad = getattr(modul, '__file__', None)
        if pfad is not None and _unter(pfad):
            _treffer.append('sys.modules: ' + name + ': ' + str(pfad))
    for pfad in sys.path:
        if _unter(pfad):
            _treffer.append('sys.path: ' + str(pfad))
    with open(os.environ['KS_ROT_HERKUNFT'], 'w', encoding='utf-8') as datei:
        json.dump({'treffer': _treffer, 'prozesse': _prozesse}, datei)
"""


# pytest 9.2: JUnit shorten_message() und Assertion-Kuerzung. Beide
# Belegquellen muessen dieselben bekannten Unvollstaendigkeits-Marken abweisen.
KUERZUNGS_MARKEN = ('Full output truncated', 'Use -v to get more', 'use -vv',
                   "use '-vv'", 'full report in element text')


class NichtVergleichbar(Exception):
    """Fehlender Beleg; der Aufrufer behaelt das urspruengliche Rot."""


def _lauf(cmd, cwd, env=None, eingabe=None):
    strom = {'input': eingabe} if eingabe is not None else {'stdin': subprocess.DEVNULL}
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True,
                          text=True, encoding='utf-8', errors='replace', **strom)


def _git(repo, *args):
    lauf = _lauf(['git', '-c', 'core.hooksPath=', *args], repo)
    if lauf.returncode:
        raise NichtVergleichbar('Git fehlgeschlagen: ' + ' '.join(args) + ': ' + lauf.stderr.strip())
    return lauf.stdout.strip()


def _git_nullgetrennt(repo, *args):
    lauf = _lauf(['git', '-c', 'core.hooksPath=', *args], repo)
    if lauf.returncode:
        raise NichtVergleichbar('Git fehlgeschlagen: ' + ' '.join(args) + ': ' + lauf.stderr.strip())
    return [eintrag for eintrag in lauf.stdout.split('\0') if eintrag]


def _gleich(repo, basis, datei):
    try:
        with git_lesen.mit_index_kopie(repo) as env:
            lauf = _lauf(['git', 'diff', '--quiet', basis, '--', datei], repo, env=env)
    except git_lesen.IndexKopieFehler as exc:
        raise NichtVergleichbar('Index-Kopie fehlgeschlagen: ' + str(exc)) from exc
    if lauf.returncode not in (0, 1):
        raise NichtVergleichbar('Git-Vergleich fehlgeschlagen: ' + lauf.stderr.strip())
    return lauf.returncode == 0


def _wurzel_ersetzen(text, wurzel, ersatz):
    # Nur die Wurzel, keine allgemeine Slash-/Whitespace-Normalisierung.
    varianten = {str(wurzel), str(wurzel).replace('\\', '/'), str(wurzel).replace('/', '\\')}
    for variante in sorted(varianten, key=len, reverse=True):
        muster = (r'''(?<![\w./\\-])''' + re.escape(variante)
                  + r'''(?=$|[/\\:;'"()\[\]{}\s])''')
        text = re.sub(muster, lambda m: ersatz, text,
                      flags=re.IGNORECASE if os.name == 'nt' else 0)
    return text


def _normal(text, wurzeln):
    for wurzel in wurzeln:
        text = _wurzel_ersetzen(text, wurzel, '<wurzel>')
    text = re.sub(r' at 0x[0-9a-fA-F]+', ' at 0xADRESSE', text)
    return re.sub(r'pytest-\d+', 'pytest-NR', text)


def _ortszeile(zeile):
    """Eine Orts-Zeile hat einen Pfad; Fehler- und Quelltext nie."""
    if re.match(r'^(?:\s|[E>]\s)', zeile):
        return None
    return re.fullmatch(r'(.+?):(\d+):(.*)', zeile)


def _ortspfad(pfad, wurzeln):
    # Ortsnamen wie <frozen ...> sind kein Pfad und werden nicht aufgeloest.
    if re.fullmatch(r'<[^<>]+>', pfad) and pfad != '<wurzel>':
        return pfad
    # Die erste Wurzel ist immer der Arbeitsordner genau dieses Laufs.
    if not wurzeln:
        return pfad
    absolut = (Path(wurzeln[0]) / pfad).resolve()
    for wurzel in wurzeln:
        try:
            return '<wurzel>/' + absolut.relative_to(Path(wurzel).resolve()).as_posix()
        except ValueError:
            continue
    return absolut.as_posix()


def _test_id_teile(nodeid):
    """Nur Datei/Klasse/Funktion zerlegen; Parameter bleiben unveraendert."""
    name, klammer, parameter = nodeid.partition('[')
    return name.split('::'), klammer + parameter


def _abschnitt(stdout, nodeid, wurzeln):
    teile, parameter = _test_id_teile(nodeid)
    name = '.'.join(teile[1:]) + parameter
    erlaubt = {name, 'ERROR at setup of ' + name, 'ERROR at teardown of ' + name}
    abschnitte = []
    aktiv = None
    for zeile in stdout.splitlines():
        kopf = re.fullmatch(r'_+\s+(.+?)\s+_+', zeile)
        if kopf and re.search(r'[^_\s]', kopf[1]):
            aktiv = [] if kopf[1] in erlaubt else None
            if aktiv is not None:
                abschnitte.append(aktiv)
            continue
        if aktiv is not None:
            if (re.fullmatch(r'-+ Captured .* -+', zeile)
                    or re.fullmatch(r'=+(?: .+? )?=+', zeile)):
                aktiv = None
            else:
                aktiv.append(zeile)
    testdatei = nodeid.split('::', 1)[0].replace('\\', '/')
    if len(abschnitte) > 1:
        abschnitte = [teil for teil in abschnitte if any(
            (ort := _ortszeile(z))
            and (_ortspfad(ort[1], wurzeln).replace('\\', '/') == testdatei
                 or _ortspfad(ort[1], wurzeln).replace('\\', '/').endswith('/' + testdatei))
            for z in teil)]
    if len(abschnitte) != 1:
        return None
    zeilen = abschnitte[0]
    if any(mark in '\n'.join(zeilen) for mark in KUERZUNGS_MARKEN):
        return None
    e_zeilen = [z for z in zeilen if re.match(r'^E\s', z)]
    if not e_zeilen or any('...' in z or '…' in z for z in e_zeilen):
        return None
    ergebnis = []
    for z in zeilen:
        ort = _ortszeile(z)
        if not (re.match(r'^[E>]\s', z) or ort):
            continue
        if ort:
            z = _ortspfad(ort[1], wurzeln) + ':' + ort[2] + ':' + ort[3]
        z = _normal(z, wurzeln)
        ergebnis.append(z)
    return ergebnis


def _rahmen_geaendert(repo, basis, abschnitt):
    """Auch gleiche Fehlertexte aus geaendertem Code bleiben eigenes Rot."""
    for zeile in abschnitt:
        ort = _ortszeile(zeile)
        if not ort:
            continue
        pfad = ort[1].replace('\\', '/')
        if pfad.startswith('<wurzel>/'):
            pfad = pfad[len('<wurzel>/'):]
        elif re.fullmatch(r'<[^<>]+>', pfad):
            continue  # Erzeugter oder eingefrorener Code gehoert nicht zum Bau.
        else:
            try:
                pfad = (Path(repo) / pfad).resolve().relative_to(Path(repo).resolve()).as_posix()
            except ValueError:
                continue  # Auch relative externe Rahmen gehoeren nicht zum Bau.
        if not _git(repo, 'ls-tree', '--name-only', basis, '--', pfad) or not _gleich(repo, basis, pfad):
            return True
    return False


def _ignorierte_abhaengigkeit(repo):
    treffer = _git_nullgetrennt(repo, 'ls-files', '--others', '--ignored', '--exclude-standard',
                                '-z', '--', *ABHAENGIGKEITS_MUSTER)
    ordner = list(dict.fromkeys(Path(datei).parent.as_posix() + '/' for datei in treffer))
    if not ordner:
        return False
    # Die Wurzel selbst kann nicht ignoriert sein und zaehlt wie bisher als nicht ignoriert.
    if './' in ordner:
        return True
    lauf = _lauf(['git', 'check-ignore', '--stdin', '-z'], repo,
                 eingabe=''.join(ordner_eintrag + '\0' for ordner_eintrag in ordner))
    if lauf.returncode not in (0, 1):
        raise NichtVergleichbar('Git check-ignore fehlgeschlagen: ' + lauf.stderr.strip())
    ignoriert = {eintrag for eintrag in lauf.stdout.split('\0') if eintrag}
    return ignoriert != set(ordner)


def _junit(pfad, namen):
    try:
        baum = ET.parse(pfad)
    except (OSError, ET.ParseError) as exc:
        raise NichtVergleichbar('JUnit nicht lesbar: ' + str(exc)) from exc
    result = {}
    for nodeid in namen:
        teile, parameter = _test_id_teile(nodeid)
        klasse = teile[0].replace('\\', '/').removesuffix('.py').replace('/', '.')
        klasse += ''.join('.' + teil for teil in teile[1:-1])
        faelle = [f for f in baum.iter('testcase')
                  if f.get('classname') == klasse and f.get('name') == teile[-1] + parameter]
        rot = [(kind.tag, kind.get('message', '')) for f in faelle
               for kind in f if kind.tag in ('failure', 'error')]
        # Setup/teardown koennen denselben Test mehrfach melden: dann ungeklaert.
        if len(faelle) == 1 and len(rot) == 1:
            result[nodeid] = rot[0]
    return result


def pruefe_fremdes_rot(arbeitsbaum, returncode, stdout, namen, set_id, *, stderr=''):
    """Belege Bestands-Rot; jede ungeklaerte Systemgrenze behaelt alles rot.

    Kosten nur bei Rot: drei isolierte pytest-Laeufe und ein Wegwerf-Checkout;
    keine Zeitgrenze. Die Lastsperre umfasst auch Git und das Aufraeumen.
    """
    ergebnis = {'fremd': [], 'eigen': list(namen), 'grund': ''}
    if 'ORCA-SPERRE:' in stdout or 'ORCA-SPERRE:' in stderr:
        ergebnis['grund'] = 'Sitzungsfund ORCA-SPERRE: Exit nicht allein durch Testfaelle belegt.'
        return ergebnis
    _, zahlen = _pytest_summary(stdout)
    rot = zahlen.get('failed', 0) + zahlen.get('error', 0) + zahlen.get('errors', 0)
    if (returncode != 1 or not namen or any('::' not in n for n in namen)
            or len(namen) != rot or len(set(namen)) != len(namen)):
        ergebnis['grund'] = 'Kein vollstaendiger pytest-Rot-Beleg (Exit, IDs oder Schlusszeile).'
        return ergebnis
    repo = Path(arbeitsbaum).resolve()
    try:
        with startkoordination.einlass('graph_pytest', set_id, oertlich=True):
            basis = _git(repo, 'merge-base', 'origin/main', 'HEAD')
            if (not all(_gleich(repo, basis, muster) for muster in ABHAENGIGKEITS_MUSTER)
                    or _git(repo, 'ls-files', '--others', '--exclude-standard', '--', *ABHAENGIGKEITS_MUSTER)
                    or _ignorierte_abhaengigkeit(repo)):
                raise NichtVergleichbar('Abhaengigkeits-Dateien weichen vom Ausgangsstand ab.')
            kandidaten = []
            for nodeid in namen:
                datei = nodeid.split('::', 1)[0]
                vorhanden = _git(repo, 'ls-tree', '--name-only', basis, '--', datei)
                if vorhanden and _gleich(repo, basis, datei):
                    kandidaten.append(nodeid)
            if not kandidaten:
                return ergebnis
            with tempfile.TemporaryDirectory(prefix='fremdes_rot_') as temp:
                temp = Path(temp)
                checkout = temp / repo.name
                try:
                    _git(repo, '-c', 'core.longpaths=true', 'worktree', 'add', '--detach', str(checkout), basis)
                    args = temp / 'tests.args'
                    args.write_text('\n'.join(kandidaten) + '\n', encoding='utf-8')
                    plugin = 'ks_rot_herkunft'
                    (temp / (plugin + '.py')).write_text(HERKUNFT_PLUGIN, encoding='utf-8')
                    start = temp / 'basis_start.py'
                    start.write_text(BASIS_START, encoding='utf-8')
                    umgebung = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
                    umgebung.pop('PYTEST_ADDOPTS', None)
                    umgebung['PYTHONPATH'] = str(temp) + os.pathsep + umgebung.get('PYTHONPATH', '')
                    basis_env = {k: _wurzel_ersetzen(v, repo, str(checkout))
                                 for k, v in umgebung.items()}
                    laeufe, berichte = [], []
                    for kennung, wurzel, env, python_start in (
                            ('kopf', repo, umgebung, [sys.executable, '-m', 'pytest']),
                            ('basis_h', checkout, basis_env, [sys.executable, '-S', str(start)]),
                            ('basis_v', checkout, basis_env, [sys.executable, '-m', 'pytest'])):
                        xml = temp / (kennung + '.xml')
                        herkunft = temp / (kennung + '_herkunft.json')
                        env = dict(env, KS_ROT_ARBEITSBAUM=str(repo), KS_ROT_HERKUNFT=str(herkunft))
                        lauf = _lauf([*python_start, '@' + str(args),
                                      '-p', 'no:cacheprovider', '-p', 'no:xdist',
                                      '--junit-xml=' + str(xml), '-p', plugin], wurzel, env)
                        if lauf.returncode not in (0, 1):
                            raise NichtVergleichbar('Isolierter pytest-Lauf ausgefallen: '
                                                    + str(lauf.returncode) + ': ' + lauf.stderr)
                        if 'ORCA-SPERRE:' in lauf.stdout or 'ORCA-SPERRE:' in lauf.stderr:
                            raise NichtVergleichbar('Sitzungsfund ORCA-SPERRE im isolierten Lauf.')
                        berichte.append(_junit(xml, kandidaten))
                        laeufe.append(lauf.stdout)
                        if kennung != 'kopf':
                            try:
                                beleg = json.loads(herkunft.read_text(encoding='utf-8'))
                            except (OSError, ValueError) as exc:
                                raise NichtVergleichbar('Herkunfts-Beleg fehlt oder ist unlesbar: ' + str(exc)) from exc
                            if (not isinstance(beleg, dict)
                                    or not isinstance(beleg.get('treffer'), list)
                                    or not isinstance(beleg.get('prozesse'), list)
                                    or beleg['treffer'] or beleg['prozesse']):
                                raise NichtVergleichbar('Basislauf nicht isoliert: ' + kennung + ': ' + str(beleg))
                    wurzeln = (repo, checkout)
                    for nodeid in kandidaten:
                        kopf_rot = berichte[0].get(nodeid)
                        basis_rot = [bericht.get(nodeid) for bericht in berichte[1:]]
                        if (not kopf_rot or not kopf_rot[1]
                                or any(not alt or not alt[1] or kopf_rot[0] != alt[0]
                                       or _normal(kopf_rot[1], wurzeln) != _normal(alt[1], wurzeln)
                                       for alt in basis_rot)
                                or any(m in text for m in (*KUERZUNGS_MARKEN, '...', '…')
                                       for text in [kopf_rot[1], *(alt[1] for alt in basis_rot)])):
                            continue
                        gesamt = _abschnitt(stdout, nodeid, wurzeln)
                        kopf = _abschnitt(laeufe[0], nodeid, wurzeln)
                        if not gesamt or gesamt != kopf:
                            continue
                        alt = [_abschnitt(text, nodeid, (checkout, repo)) for text in laeufe[1:]]
                        if all(kopf == teil for teil in alt) and not _rahmen_geaendert(repo, basis, kopf):
                            ergebnis['fremd'].append(nodeid)
                    ergebnis['eigen'] = [n for n in namen if n not in ergebnis['fremd']]
                finally:
                    # Auch ein fehlgeschlagenes add kann bereits einen Eintrag
                    # angelegt haben. Nur unseren exakten Wegwerf-Pfad entfernen.
                    eintraege = _git(repo, 'worktree', 'list', '--porcelain')
                    registriert = any(
                        z.startswith('worktree ') and Path(z[9:]).resolve() == checkout.resolve()
                        for z in eintraege.splitlines())
                    if registriert:
                        try:
                            _git(repo, '-c', 'core.longpaths=true', 'worktree', 'remove', '--force', str(checkout))
                        except (OSError, NichtVergleichbar) as exc:
                            sys.stderr.write('[FREMDES-ROT] Aufraeumen fehlgeschlagen: ' + str(exc) + '\n')
                            raise
    except (OSError, NichtVergleichbar) as exc:
        ergebnis.update(fremd=[], eigen=list(namen), grund=str(exc))
    return ergebnis
