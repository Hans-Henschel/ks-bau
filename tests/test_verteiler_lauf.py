"""E4: echte Git-Rundlaeufe mit Listen-Attrappe, keine Nomad-Probe.
V1: Worker-Prozess ist Pruefziel; main wird im Prozess aufgerufen.
V5: Lastprobe mit test_startkoordination_anbindung.py, -n auto am ci-Einlass.
60 s Kindschutz aus welt, keine Produktfrist.
"""
import importlib
import json
import os
import subprocess
import sys
import pytest
from scripts import verteiler as v
from tests import test_verteiler as vt, test_rot_tor as rt

welt = vt.welt
tor = rt.tor
git = vt.git
schreiben = vt.schreiben
_landen_setup = rt._landen_setup
_SUBPROCESS_RUN = subprocess.run

pytestmark = [pytest.mark.rot_tor_echt, pytest.mark.schwer(
    warum_nicht_leichter='Git-Transport, echter pytest und eigener Worker sind das Pruefziel',
    zustaendig='SYS-RECHNERFREI-01 E4 #5548')]


def _main(cmd, *ziele):
    return v.main(['lauf', *[a for p in ziele for a in ('--ergebnis', str(p))], '--', *cmd])


def test_roter_test_wortgleich_und_bericht_am_ort(welt, monkeypatch, capsys):
    ticket = welt['ticket']
    schreiben(ticket / 'test_rot.py',
              b'from pathlib import Path\ndef test_rot():\n'
              b'    assert False, str(Path(__file__).resolve())\n')
    monkeypatch.delenv('PYTEST_ADDOPTS', raising=False)
    bericht = welt['tmp'] / 'ausserhalb' / 'rot.xml'
    bericht.parent.mkdir()
    bericht.touch()
    cmd = [sys.executable, '-m', 'pytest', str(ticket / 'test_rot.py') + '::test_rot', '-q', '--tb=short',
           '--color=no', '--junitxml=' + str(bericht)]
    lokal = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    lokal_xml = bericht.read_bytes()
    bericht.write_bytes(b'')
    assert _main(cmd, bericht) == lokal.returncode == 1
    aus = capsys.readouterr()
    fehler = lambda text: [z for z in text.splitlines() if z.startswith(('FAILED ', 'E '))]
    assert fehler(aus.out) == fehler(lokal.stdout.decode('utf-8'))
    assert any(str(ticket / 'test_rot.py') in z for z in fehler(aus.out))
    import xml.etree.ElementTree as ET
    vorher = ET.fromstring(lokal_xml).find('testsuite')
    nachher = ET.parse(bericht).getroot().find('testsuite')
    assert (vorher.attrib['tests'], vorher.attrib['failures']) == ('1', '1')
    assert (nachher.attrib['tests'], nachher.attrib['failures']) == ('1', '1')
    assert nachher.find('testcase').attrib['name'] == 'test_rot'
    a = v.packen(v.LaufBefehl(cmd, [bericht], ticket), ticket_ordner=ticket)
    zweiter = bericht.with_name('neuer-zufallsname.xml')
    cmd2 = [arg.replace(str(bericht), str(zweiter)) for arg in cmd]
    b = v.packen(v.LaufBefehl(cmd2, [zweiter], ticket), ticket_ordner=ticket)
    assert a['fingerabdruck'] == b['fingerabdruck']


def test_unveraenderte_datei_mit_beispielwert_reist(welt):
    """Bestand darf Muster enthalten; dieselbe Datei offen geaendert nicht."""
    ticket = welt['ticket']
    pfad = ticket / 'test_bestand.py'
    inhalt = b'# Beispielwert: ' + b'ghp_' + b'A' * 36 + b'\ndef test_bestand():\n    pass\n'
    schreiben(pfad, inhalt)
    git(ticket, 'add', 'test_bestand.py')
    git(ticket, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Versionierter Beispielwert')
    cmd = v.LaufBefehl([sys.executable, '-m', 'pytest', str(pfad) + '::test_bestand'], [], ticket)
    a = v.packen(cmd, ticket_ordner=ticket)
    assert v.w.lesen(ticket, a['eingabe'], 'test_bestand.py') == inhalt
    schreiben(pfad, inhalt + b'# Offene Aenderung\n')
    with pytest.raises(v.VerteilerFehler, match='Geheimnis-Treffer: test_bestand.py'):
        v.packen(cmd, ticket_ordner=ticket)


def test_testknoten_verteilt_nennt_denselben_fehler(welt, monkeypatch, capsys):
    """Echtes test_node -> CLI -> Attrappe -> Worker -> Ticket, kein run-Ersatz."""
    g = importlib.import_module('graph_prototype_w_graph2')
    kanon = importlib.import_module('verteiler')
    ticket = welt['ticket']
    schreiben(ticket / 'config/verteiler.json', b'{"an":false}\n')
    schreiben(ticket / 'test_rot.py', b'def test_rot():\n    assert 1 == 2, "E4-Testfehler"\n')
    monkeypatch.delenv('PYTEST_ADDOPTS', raising=False)
    monkeypatch.setenv('KS_START_KOORDINATION', 'aus')  # Hardware-Grenze; eigene Fixture-Orte.
    # V1/H6: echter Graph-Verbraucher ist das Pruefziel, nicht ein CLI-Stub.
    # Dessen laufender pytest bekommt wie im Produkt keine neue Stoppuhr;
    # Git-/Listen-Helfer behalten ihre eigenen Prozessgrenzen.
    monkeypatch.setattr(subprocess, 'run', _SUBPROCESS_RUN)
    state = {'welle_id': 'TEST-E4', 'test_path': 'test_rot.py',
             'workspace_root': str(ticket), 'uebernahme_tor_scharf': True}
    with monkeypatch.context() as lokal:
        lokal.setattr(kanon, 'aktiv', lambda: False)
        vorher = g.test_node(state)
    capsys.readouterr()
    nachher = g.test_node(state)
    log = capsys.readouterr().err
    assert nachher['test_returncode'] == vorher['test_returncode'] == 1
    assert nachher['rot_tor_exit'] is None
    assert nachher['test_gelaufen_anzahl'] == vorher['test_gelaufen_anzahl'] == 1
    assert nachher['test_rot_namen'] == vorher['test_rot_namen'] == ['test_rot.py::test_rot']
    assert nachher['test_rot_block'] == vorher['test_rot_block']
    assert any('E4-Testfehler' in z for z in nachher['test_rot_block'])
    assert all(z in log for z in nachher['test_rot_block'])
    akten = list((ticket / '_runtime/verteiler').glob('*.json'))
    assert len(akten) == 1, 'Verteilter Test-Knoten muss einen echten Auftrag abholen'
    assert json.loads(akten[0].read_text(encoding='utf-8'))['zustand'] == 'abgeholt'


def test_lauf_unterscheidet_stoerung_von_rotem_test(monkeypatch, capsys):
    """Listen-/Transportfehler sind keine roten Tests, auch bei Befehl-Exit 78."""
    monkeypatch.setattr(v, 'aktiv', lambda: True)
    monkeypatch.setattr(v, 'ticket_ordner_hier', lambda: v.ROOT)
    for grund in ('auftragsliste_nicht_erreichbar', 'verteiler_konflikt', 'Geheimnis-Treffer'):
        monkeypatch.setattr(v, 'vertreten', lambda *a, **k: (1, '', grund))
        assert _main(['python', '-c', 'pass']) == 78
        assert v.lauf_stoerung(78, capsys.readouterr().err) == grund
    monkeypatch.setattr(v, 'vertreten', lambda *a, **k: v.ModellErgebnis((78, b'', b'Testfehler')))
    assert _main(['python', '-c', 'pass']) == 78
    assert v.lauf_stoerung(78, capsys.readouterr().err) is None


@pytest.mark.parametrize('code', [78, 4294963248] if os.name == 'nt' else [78])
def test_lauf_reicht_bytes_und_exit_durch(welt, code):
    schreiben(welt['ticket'] / 'bytes.py',
              b'import sys; sys.stdout.buffer.write(bytes([195,164,13,10,255])); '
              b'sys.stderr.buffer.write(bytes([195,182,13,10,254])); '
              b'sys.stdout.flush(); sys.stderr.flush(); '
              b'code=int(sys.argv[1]); '
              b'exec("import ctypes; ctypes.windll.kernel32.ExitProcess(ctypes.c_uint32(code))") '
              b'if code>2147483647 else sys.exit(code)\n')
    # V1: ein Hüllen-Test des CLI fuer CRLF an echten Standardstroemen.
    cp = subprocess.run([sys.executable, str(v.ROOT / 'scripts/verteiler.py'),
                         'lauf', '--', sys.executable, 'bytes.py', str(code)],
                        capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    assert cp.returncode == code
    assert cp.stdout == bytes([195, 164, 13, 10, 255])
    assert cp.stderr.endswith(bytes([195, 182, 13, 10, 254]))
    assert v.LAUF_STOERUNG.encode() not in cp.stderr


@pytest.mark.parametrize('wert', [None, '-q'])
def test_umgebung_des_testlaufs_reist_mit(welt, monkeypatch, capsys, wert):
    werte = {'PYTHONDONTWRITEBYTECODE': '1', 'PYTEST_ADDOPTS': '-q',
             'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    for name, gesetzt in werte.items():
        if wert is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, gesetzt)
    # Echte abweichende Worker-Umgebung, bevor ausfuehren() env baut. Die
    # Listen-Attrappe allein wuerde die Aufruferwerte unveraendert vererben.
    queue = welt['klon'] / 'scripts/startkoordination.py'
    zusatz = '\nimport os\n' + '\n'.join(
        'os.environ[%r] = %r' % (name, 'utf-8' if name == 'PYTHONIOENCODING' else
                                '1' if name != 'PYTEST_ADDOPTS' else '-v')
        if wert is None else 'os.environ.pop(%r, None)' % name
        for name in werte)
    schreiben(queue, queue.read_bytes() + zusatz.encode())
    schreiben(welt['ticket'] / 'env.py',
              b'import os,json; print(json.dumps({k:os.environ.get(k) for k in '
              b'["PYTHONDONTWRITEBYTECODE","PYTEST_ADDOPTS","PYTHONUTF8",'
              b'"PYTHONIOENCODING","KS_VERTEILER_WORKER"]}))\n')
    assert _main([sys.executable, 'env.py']) == 0
    assert json.loads(capsys.readouterr().out) == {
        'PYTHONDONTWRITEBYTECODE': None if wert is None else '1',
        'PYTEST_ADDOPTS': wert, 'PYTHONUTF8': None if wert is None else '1',
        'PYTHONIOENCODING': None if wert is None else 'utf-8', 'KS_VERTEILER_WORKER': '1'}


def test_worker_haelt_platz_als_graph_pytest(welt, capsys):
    schreiben(welt['ticket'] / 'platz.py',
              b'import os,pathlib,json; p=pathlib.Path(os.environ["KS_START_DIR"]); '
              b'print(json.dumps([json.loads(f.read_text())["stelle"] for f in p.glob("nr_*.json")]))\n')
    assert _main([sys.executable, 'platz.py']) == 0
    assert json.loads(capsys.readouterr().out) == ['graph_pytest']
    assert not list((welt['tmp'] / 'queue').glob('nr_*.json'))


def test_rot_vergleich_gegen_head_des_tickets(welt, monkeypatch, tor):
    ticket = welt['ticket']
    basis = git(ticket, 'rev-parse', 'HEAD')
    git(ticket, 'update-ref', 'refs/remotes/origin/main', basis)
    schreiben(ticket / 'app.py', b'value = 1\n')
    git(ticket, 'add', 'app.py')
    git(ticket, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Ticket-Aenderung')
    head = git(ticket, 'rev-parse', 'HEAD')
    # Reprocheck-Grenze: Ersatz prueft echte Git-Geschichte, nicht Node.
    schreiben(ticket / 'scripts/rot_vor_gruen.py', (
        'import json,subprocess,sys\n'
        'def git(*a):\n'
        ' return subprocess.check_output(["git",*a], stdin=subprocess.DEVNULL, timeout=60).decode().strip()\n'
        'a=sys.argv; head=a[a.index("--head")+1]; base=a[a.index("--base")+1]\n'
        'info={"head":head,"base":base,"worker_head":git("rev-parse","HEAD"),'
        '"fork":git("merge-base","origin/main","HEAD"),'
        '"shallow":git("rev-parse","--is-shallow-repository")}\n'
        'print(json.dumps({"exit_code":0,"message":json.dumps(info)}))\n').encode())
    assert not str(tor.__file__).startswith(str(ticket))
    # Fixture-Repos sind winzig; der Worker-Klon kennt die Basis absichtlich nicht.
    schreiben(ticket / 'config/verteiler.json', b'{"an":false}\n')
    ausgaben = []
    echt_run = tor._run

    def beobachten(cmd, repo):
        cp = echt_run(cmd, repo)
        if 'lauf' in cmd:
            ausgaben.append(cp)
        return cp

    monkeypatch.setattr(tor, '_run', beobachten)
    result = tor.rot_tor_graph(ticket, 'HEAD', {'test_returncode': 0})
    assert result['rot_tor_exit'] == 0
    assert len(ausgaben) == 1
    info = json.loads(json.loads(ausgaben[0].stdout)['message'])
    assert info == {'head': head, 'base': basis, 'worker_head': head,
                    'fork': basis, 'shallow': 'false'}


def _graph_test(monkeypatch, tmp_path, ausgang):
    g = importlib.import_module('graph_prototype_w_graph2')
    monkeypatch.setattr(g, '_require_test_welle', lambda *a, **k: None)
    monkeypatch.setattr(g, '_current_head_sha', lambda *a: 'ticket-head')
    monkeypatch.setattr(g, 'arbeits_wurzel', lambda state: str(tmp_path))
    aufrufe = []

    def run(cmd, **kw):
        aufrufe.append(cmd)
        return subprocess.CompletedProcess(cmd, *ausgang)

    monkeypatch.setattr(g.subprocess, 'run', run)
    # Vertreter-Prozess ist hier Systemgrenze; echte Abmeldung separat geprueft.
    kanon = importlib.import_module('verteiler')
    # Git-Wurzel ist an dieser Graph-Naht unecht wie der Kindprozess.
    monkeypatch.setattr(kanon, 'ticket_ordner_hier', lambda *a: tmp_path)
    monkeypatch.setattr(kanon, 'lauf_vertreter', lambda *a, **k: g.subprocess.run(*a, **k))
    return g, aufrufe


@pytest.mark.parametrize('worker', [False, True])
def test_lauf_verweigert_aus_und_worker_vor_packen(tmp_path, monkeypatch, capsys, worker):
    config = tmp_path / 'verteiler.json'
    config.write_text(json.dumps({'an': False}))
    monkeypatch.setenv('KS_VERTEILER_CONFIG', str(config))
    if worker:
        monkeypatch.setenv('KS_VERTEILER_WORKER', '1')
    else:
        monkeypatch.delenv('KS_VERTEILER_WORKER', raising=False)
    monkeypatch.setattr(v, 'vertreten', lambda *a, **k: pytest.fail('darf nicht packen'))
    assert _main([sys.executable, '-c', 'pass']) == 78
    grund = v.lauf_stoerung(78, capsys.readouterr().err)
    assert ('Worker' if worker else 'ausgeschaltet') in grund


@pytest.mark.parametrize('extern', [False, True])
def test_schalterpfad_reist_mit_oder_wird_abgewiesen(welt, extern):
    ticket = welt['ticket']
    eingabe = (welt['tmp'] if extern else ticket / '_runtime') / 'fall.json'
    schreiben(eingabe, b'{"fall":42}')
    cmd = v.LaufBefehl([sys.executable, '-c', 'pass', '--config=' + str(eingabe)], [], ticket)
    if extern:
        with pytest.raises(v.VerteilerFehler, match='ausserhalb des Pakets'):
            v.packen(cmd, ticket_ordner=ticket)
    else:
        a = v.packen(cmd, ticket_ordner=ticket)
        assert v.w.lesen(ticket, a['eingabe'], '_runtime/fall.json') == eingabe.read_bytes()


def test_geteilte_akte_behaelt_eigene_ergebnisziele(welt, monkeypatch, capsys):
    ticket = welt['ticket']
    schreiben(ticket / 'ergebnis.py',
              b'import pathlib,sys; pathlib.Path(sys.argv[1]).write_text("Bericht")\n')
    eins, zwei = welt['tmp'] / 'eins.xml', welt['tmp'] / 'zwei.xml'
    cmd = [sys.executable, 'ergebnis.py', str(zwei)]
    fremd = v.LaufBefehl([sys.executable, 'ergebnis.py', str(eins)], [eins], ticket)
    a = v.packen(fremd, ticket_ordner=ticket)
    echt_warten = v.warten

    def warten(*args, **kw):
        stand = echt_warten(*args, **kw)
        assert stand['auftrag'] == a['auftrag']
        # Deterministischer Interleave: anderer Vertreter speichert seine Ziele.
        stand['lauf'] = fremd.lauf
        v._akte_schreiben(stand)
        return stand

    monkeypatch.setattr(v, 'warten', warten)
    assert _main(cmd, zwei) == 0
    assert zwei.read_text() == 'Bericht'
    assert not eins.exists()
    capsys.readouterr()


@pytest.mark.parametrize('verteilt', [False, True])
def test_beispielform_holt_platz_nur_oertlich(tmp_path, monkeypatch, verteilt):
    import contextlib
    from tests import test_graph_beispiel_kette as bk
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'aktiv', lambda: True)
    monkeypatch.setattr(kanon, 'ticket_ordner_hier', lambda *a: tmp_path)
    # Der eigene Vertreter ist wie der oertliche Prozess an dieser Naht unecht.
    monkeypatch.setattr(kanon, 'lauf_vertreter', lambda *a, **k: bk.gp.subprocess.run(*a, **k))
    monkeypatch.setattr(kanon, 'verteiler_ticket', lambda *a: tmp_path if verteilt else None)
    monkeypatch.setattr(bk.gp, 'REPO_ROOT', tmp_path)
    einlaesse, innen = [], []

    @contextlib.contextmanager
    def einlass(stelle, set_id, **kw):
        einlaesse.append((stelle, kw['oertlich']))
        innen.append(True)
        try:
            yield
        finally:
            innen.pop()

    monkeypatch.setattr(bk.gp.startkoordination, 'einlass', einlass)
    stubs = bk.Stubs(tmp_path)

    def run(cmd, **kw):
        if 'pytest' in cmd:
            assert innen, 'Formlauf ohne Lastplatz-Einlass'
            if verteilt:
                cmd = cmd[cmd.index('--') + 1:]
        return stubs(cmd, **kw)

    _, result = bk._lauf(monkeypatch, tmp_path, run)
    assert not result.get('beispiel_block_grund')
    assert einlaesse == [('graph_pytest', not verteilt)]


@pytest.mark.parametrize('art', ['projekt', 'nicht_verteilbar', 'verteilt'])
def test_testknoten_setzt_oertlich_und_worker_cwd(tmp_path, monkeypatch, art):
    import contextlib
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'verteiler_ticket', lambda *a: tmp_path if art == 'verteilt' else None)
    g, _ = _graph_test(monkeypatch, tmp_path, (1, '1 failed', ''))
    monkeypatch.setattr(g, 'REPO_ROOT', tmp_path)
    innen, einlaesse = [], []

    @contextlib.contextmanager
    def einlass(stelle, set_id, **kw):
        einlaesse.append((stelle, kw['oertlich']))
        innen.append(True)
        try:
            yield
        finally:
            innen.pop()

    monkeypatch.setattr(g.startkoordination, 'einlass', einlass)

    def run(cmd, **kw):
        assert innen
        if art == 'verteilt':
            assert kw.get('cwd') == str(tmp_path), 'Verteilter Lauf erbt fremden CWD'
        return subprocess.CompletedProcess(cmd, 1, '1 failed', '')

    monkeypatch.setattr(g.subprocess, 'run', run)
    if art == 'projekt':
        ts = importlib.import_module('ticket_sitzung')
        monkeypatch.setattr(ts, '_fremd_testbefehl', lambda *a: ([sys.executable, 'test.py'], None))
        monkeypatch.setattr(ts, '_fremd_zaehlbefehl', lambda *a: (None, None))
        result = g._test_node_projekt({'set_id': 'test'}, tmp_path, 'head')
    else:
        result = g.test_node({'welle_id': 'TEST-E4', 'test_path': 'tests'})
    assert result['test_returncode'] == 1
    assert einlaesse == [('graph_pytest', art != 'verteilt')]


def test_halttext_nennt_verteiler_stoerung():
    e = importlib.import_module('eskalation')
    text = e._TERMINAL_GRUND[e.Situation.PRUEF_INFRA_ROT_TOR]
    assert 'Verteiler-Stoerung' in text
    assert 'Log' in text


def test_geheimnis_ausgabe_nennt_rechner_und_erhaltene_kopie(welt, capsys):
    schreiben(welt['ticket'] / 'ausgabe.py', b'print("ghp_" + "A" * 36)\n')
    assert _main([sys.executable, 'ausgabe.py']) == 78
    aus = capsys.readouterr()
    grund = v.lauf_stoerung(78, aus.err)
    assert 'Geheimnis-Treffer' in grund
    assert '; Rechner: ' in grund and '; erhaltene Kopie: ' in grund
    kopie = grund.split('; erhaltene Kopie: ', 1)[1]
    from pathlib import Path
    assert Path(kopie).is_dir()
    assert not aus.out
    assert 'ghp_' + 'A' * 36 not in aus.err


def test_knoten_unveraendert_bei_schalter_aus(tmp_path, monkeypatch):
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'aktiv', lambda: False)
    monkeypatch.setattr(kanon, 'ticket_ordner_hier', lambda *a: pytest.fail('Git bei aus'))
    befehl = ['python', '-m', 'pytest', 'tests']
    assert kanon.lauf_befehl(befehl, tmp_path) is befehl
    g, aufrufe = _graph_test(monkeypatch, tmp_path, (1, 'FAILED tests/a.py::test_a', ''))
    result = g.test_node({'welle_id': 'TEST-E4', 'test_path': 'tests'})
    assert result['test_returncode'] == 1
    assert aufrufe[0][:3] == [sys.executable, '-m', 'pytest']
    assert 'lauf' not in aufrufe[0]
    from tests import test_graph_beispiel_kette as bk
    monkeypatch.setattr(bk.gp, 'REPO_ROOT', tmp_path)
    stubs = bk.Stubs(tmp_path)
    _, result = bk._lauf(monkeypatch, tmp_path, stubs)
    assert not result.get('beispiel_block_grund')
    assert stubs.arten == ['schreiber', 'pytest', 'pruefer']
    assert next(cmd for art, cmd in stubs.calls if art == 'pytest')[1:3] == ['-m', 'pytest']


def test_knoten_meldet_stoerung_als_infrastruktur(tmp_path, monkeypatch, capsys):
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'verteiler_ticket', lambda *a: tmp_path)
    grund = 'auftragsliste_nicht_erreichbar'
    ausgang = (78, '', v.LAUF_STOERUNG + grund + '\n')
    g, aufrufe = _graph_test(monkeypatch, tmp_path, ausgang)
    result = g.test_node({'welle_id': 'TEST-E4', 'test_path': 'tests',
                          'uebernahme_tor_scharf': True})
    assert result['rot_tor_exit'] == result['test_returncode'] == 3
    assert result['test_rot_namen'] == []
    assert grund in '\n'.join(result['test_rot_block'])
    assert grund in capsys.readouterr().err
    assert 'lauf' in aufrufe[0] and '--ergebnis' in aufrufe[0]
    from tests import test_graph_beispiel_kette as bk
    monkeypatch.setattr(bk.gp, 'REPO_ROOT', tmp_path)
    stubs = bk.Stubs(tmp_path)

    def beispiel_run(cmd, **kw):
        if 'lauf' in cmd:
            assert '--ergebnis' in cmd
            return subprocess.CompletedProcess(cmd, *ausgang)
        return stubs(cmd, **kw)

    _, result = bk._lauf(monkeypatch, tmp_path, beispiel_run)
    assert grund in result['beispiel_block_grund']
    assert 'Infrastruktur' in result['beispiel_block_grund']
    assert stubs.arten == ['schreiber']


def test_einlass_graph_pytest_frei_nur_wenn_verteilt(tmp_path, monkeypatch):
    sk = importlib.import_module('startkoordination')
    kanon = importlib.import_module('verteiler')
    anfragen, freigaben = [], []
    monkeypatch.setattr(kanon, 'aktiv', lambda: True)
    monkeypatch.setattr(sk, 'ordner', lambda: tmp_path)
    monkeypatch.setattr(sk, 'anfragen', lambda stelle, *_a, **_kw: anfragen.append(stelle) or stelle)
    monkeypatch.setattr(sk, 'freigeben', lambda t, _v: freigaben.append(t))
    with sk.einlass('graph_pytest', 'test'):
        assert anfragen == []
    with sk.einlass('graph_pytest', 'test', oertlich=True):
        assert anfragen == ['graph_pytest']
    monkeypatch.setattr(kanon, 'aktiv', lambda: False)
    with sk.einlass('graph_pytest', 'worker'):
        assert anfragen == ['graph_pytest', 'graph_pytest']
    assert freigaben == anfragen


def test_landen_ruft_rot_tor_ohne_verteiler(tmp_path, monkeypatch, tor):
    ts, args, events = _landen_setup(monkeypatch, tmp_path)
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'aktiv', lambda: True)
    monkeypatch.setattr(kanon, 'lauf_befehl', lambda *a, **kw: pytest.fail('Landung verteilt'))
    calls = []

    def run(cmd, repo):
        calls.append(cmd)
        assert events == ['rebase']
        if cmd[:2] == ['git', 'merge-base']:
            return subprocess.CompletedProcess(cmd, 0, 'basis\n', '')
        if cmd[:2] == ['git', 'diff']:
            return subprocess.CompletedProcess(cmd, 0, 'app.py\0', '')
        return subprocess.CompletedProcess(cmd, 2, json.dumps(
            {'exit_code': 2, 'message': 'kein neuer Test'}), '')

    monkeypatch.setattr(tor, '_run', run)
    assert ts.cmd_landen(args) == 2  # Rot-Beleg fehlt, nicht Liste/Infrastruktur.
    assert len(calls) == 3
    assert calls[-1][calls[-1].index('--head') + 1] == 'HEAD'

