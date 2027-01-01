"""E1-Anschluss: echter Adapter/Bau und Git, nur Modell und Liste unecht.

V1: Worker und Adapter sind echte Prozesse, da gerade die Prozess-Naht Ziel ist.
Git-Testhelfer haben Haengerschutz; die E1-Attrappe beendet keinen lebenden
Worker durch eine Modell-/Transport-Stoppuhr.
"""
import json
from pathlib import Path
import sys

import pytest

from scripts import verteiler as v
import startkoordination as sk
import cli_adapter as ca
import build
from test_verteiler import welt as _welt, git, schreiben

welt = _welt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Git und Worker-Prozess sind der gepruefte Anschluss',
    zustaendig='SYS-RECHNERFREI-01 E1 #5545',
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def anschluss(welt, monkeypatch):
    t = welt['ticket']
    # Der winzige Steuerbaum ruft den echten Adapter auf; nur dessen Modell
    # ist unecht. sys.dont_write_bytecode verhindert Quellbaum-Nebenprodukte.
    wrapper = ('import sys\nsys.dont_write_bytecode = True\n'
               'sys.path.insert(0, ' + repr(str(ROOT / 'scripts')) + ')\n'
               'from cli_adapter import main\nsys.exit(main())\n')
    schreiben(t / 'scripts/cli_adapter.py', wrapper.encode())
    # Bau-System-Marke am echten Repository-Rand; fremde Repos haben sie nicht.
    schreiben(t / 'config/verteiler.json', b'{"an": false}')
    fake = ('import json, pathlib, sys\nsys.stdin.read()\n'
            'pathlib.Path("ziel.txt").write_text("gebaut\\n")\n'
            'if len(sys.argv) > 1:\n'
            ' pathlib.Path(sys.argv[1]).write_text("parallel\\n")\n'
            'receipt = "<<<KS_BUILD_BEGIN>>>" + json.dumps({"files":[{"path":"ziel.txt"}]}) + "<<<KS_BUILD_END>>>"\n'
            'print(json.dumps({"type":"assistant", "message":{"content":[{"type":"text", "text":receipt}]}}))\n'
            'print(json.dumps({"type":"result", "subtype":"success", "is_error":False}))\n')
    schreiben(t / 'fake.py', fake.encode())
    schreiben(t / 'ziel.txt', b'Basis\n')
    git(t, 'add', '.')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Adapter-Naht')
    schreiben(t / 'offen.txt', b'offen und ungesichert\n')
    schreiben(t / 'neu.txt', b'unversioniert\n')
    # Testgrenze: Hardware-Last und Telemetrie nicht pruefen, isoliert abstellen.
    monkeypatch.setenv('KS_START_KOORDINATION', 'aus')
    monkeypatch.setenv('KS_SPUREN_AN', '0')
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    monkeypatch.chdir(t)
    welt['task'] = welt['tmp'] / 'auftrag.md'
    welt['task'].write_text('Baue ziel.txt.\n<<<KS_ASSIGNED_FILES_BEGIN>>>["ziel.txt"]<<<KS_ASSIGNED_FILES_END>>>', encoding='utf-8')
    return welt


def bau(welt, steuer=True):
    t = welt['ticket']
    argv = ['--cli', 'claude', '--model', 'testmodell',
            '--task-file', str(welt['task']), '--out-dir', str(t),
            '--workspace-root', str(t)]
    if steuer:
        argv.extend(['--control-root', str(t)])
    return build.main(argv)


def akte(welt):
    pfade = list((welt['ticket'] / '_runtime/verteiler').glob('*.json'))
    assert len(pfade) == 1
    return json.loads(pfade[0].read_text(encoding='utf-8'))


def test_bau_ueber_build_kommt_ins_ticket_zurueck(anschluss, capsys, monkeypatch):
    t = anschluss['ticket']
    config = json.loads(anschluss['config'].read_text())
    config.update(worker_klon=None, arbeitsordner=None)
    anschluss['config'].write_text(json.dumps(config))
    # ROOT ist die vertrauenswuerdige Steuerfassung, hier der kleine Test-Klon.
    monkeypatch.setattr(v, 'ROOT', anschluss['klon'])
    import verteiler
    monkeypatch.setattr(verteiler, 'ROOT', anschluss['klon'])
    vorher = git(t, 'rev-parse', 'HEAD'), git(t, 'diff', '--cached')
    # Ohne control-root ist trotzdem CWD das Ticket, nicht __file__ des
    # aufgerufenen Werkzeugs (das liegt hier absichtlich im echten Codebaum).
    assert bau(anschluss, steuer=False) == 0
    aus = capsys.readouterr()
    assert 'ziel.txt' in aus.out
    assert (t / 'ziel.txt').read_text() == 'gebaut\n'
    assert (t / 'offen.txt').read_bytes() == b'offen und ungesichert\n'
    assert (t / 'neu.txt').read_bytes() == b'unversioniert\n'
    assert vorher == (git(t, 'rev-parse', 'HEAD'), git(t, 'diff', '--cached'))
    assert akte(anschluss)['zustand'] == 'abgeholt'
    # Genau das Transportverzeichnis ist ausgenommen, nicht alle Runtime-Ziele.
    schreiben(t / '_runtime/anderes.txt', b'fremde Ausgabe')
    schreiben(t / '_runtime/verteiler-aehnlich/datei.txt', b'fremde Ausgabe')
    stand = build._dateistand(t)
    assert '_runtime/anderes.txt' in stand
    assert '_runtime/verteiler-aehnlich/datei.txt' in stand
    assert not any(p.startswith('_runtime/verteiler/') for p in stand)


def test_aufruf_aus_unterordner_packt_ganzes_ticket(anschluss, monkeypatch, capsys):
    unter = anschluss['ticket'] / 'unter'
    unter.mkdir()
    monkeypatch.chdir(unter)
    assert bau(anschluss) == 0
    aus = capsys.readouterr()
    assert 'ziel.txt' in aus.out
    assert (anschluss['ticket'] / 'ziel.txt').read_text() == 'gebaut\n'
    assert Path(akte(anschluss)['ticket_ordner']) == anschluss['ticket']
    assert (anschluss['ticket'] / 'offen.txt').read_bytes() == b'offen und ungesichert\n'


def test_konflikt_waehrend_des_baus_bleibt_abholbar(anschluss, monkeypatch, capsys):
    t = anschluss['ticket']
    # Echte Modell-Grenze: Fake aendert im Lauf dieselbe Datei im Ticket.
    # KS_FAKE_CLI_ARGS bleibt absichtlich ausserhalb der Pfad-Uebersetzung.
    monkeypatch.setenv('KS_FAKE_CLI_ARGS', '"' + (t / 'ziel.txt').as_posix() + '"')
    assert bau(anschluss) == build.EX_RUN_ERROR
    aus = capsys.readouterr()
    assert 'verteiler_konflikt' in aus.err
    assert (t / 'ziel.txt').read_text() == 'parallel\n'
    assert (t / 'offen.txt').read_bytes() == b'offen und ungesichert\n'
    a = akte(anschluss)
    assert a['zustand'] == 'offen'
    assert git(t, 'ls-remote', str(anschluss['server']), a['ergebnis_ref'])
    # Konflikt geklaert: denselben fertigen Auftrag holen, kein neuer Modelllauf.
    schreiben(t / 'ziel.txt', b'Basis\n')
    code, stdout, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    assert 'KS_BUILD_BEGIN' in stdout
    assert (t / 'ziel.txt').read_text() == 'gebaut\n'


def test_ohne_auftragsliste_lauter_abbruch(anschluss, monkeypatch):
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    t = anschluss['ticket']
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            workspace_root=str(t), control_root=str(t))
    assert res['adapter_exit'] == 1
    assert res['abbruch_grund'] == 'auftragsliste_nicht_erreichbar'
    assert (t / 'ziel.txt').read_bytes() == b'Basis\n'
    assert not (t / '_runtime/verteiler').exists()


def test_transport_fehlt_laeuft_nicht_oertlich(anschluss, monkeypatch):
    config = json.loads(anschluss['config'].read_text())
    config['transport_server'] = None
    anschluss['config'].write_text(json.dumps(config))
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    t = anschluss['ticket']
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            workspace_root=str(t), control_root=str(t))
    assert res['adapter_exit'] == 1
    assert res['abbruch_grund'] == 'verteiler_transport_fehlt'
    assert (t / 'ziel.txt').read_bytes() == b'Basis\n'
    assert not (t / '_runtime/verteiler').exists()
    assert git(anschluss['server'], 'for-each-ref') == ''


def test_worker_verteilt_nicht_noch_einmal(anschluss, monkeypatch):
    ergebnisse = []
    echt = build.run_adapter
    def beobachten(*args, **kwargs):
        res = echt(*args, **kwargs)
        ergebnisse.append(res)
        return res
    monkeypatch.setattr(build, 'run_adapter', beobachten)
    monkeypatch.setenv('KS_VERTEILER_WORKER', '1')
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    assert bau(anschluss) == 0
    assert (anschluss['ticket'] / 'ziel.txt').read_text() == 'gebaut\n'
    assert not (anschluss['ticket'] / '_runtime/verteiler').exists()
    # build zeigt erfolgreiche Adapter-stderr nicht im Chat; Vertrag ist das
    # Ergebnis von run_adapter(), deshalb hier messen statt am falschen Kanal.
    assert '[KS_FAKE_CLI]' in ergebnisse[0]['stderr_tail']


def test_schalter_aus_gleich_heutigem_aufruf(anschluss, monkeypatch, capsys):
    config = json.loads(anschluss['config'].read_text())
    config['an'] = False
    anschluss['config'].write_text(json.dumps(config))
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    # Beim ausgeschalteten Anschluss darf keine Transportfunktion anlaufen.
    def verboten(*_a, **_kw):
        pytest.fail('Transport bei Schalter aus')
    import verteiler
    monkeypatch.setattr(verteiler, 'vertreten', verboten)
    monkeypatch.setattr(verteiler, 'projekt_ticket', verboten)
    monkeypatch.setattr(ca, '_verteiler_befehl', verboten)
    assert bau(anschluss) == 0
    aus = capsys.readouterr()
    assert '[verteiler]' not in aus.err
    assert 'KS_VERTEILER_LISTE' not in aus.err
    assert not (anschluss['ticket'] / '_runtime/verteiler').exists()
    assert (anschluss['ticket'] / 'ziel.txt').read_text() == 'gebaut\n'


@pytest.mark.parametrize('art', ['go_sichtung', 'go_nachpruefung'])
def test_go_pruefarten_bleiben_oertlich(anschluss, monkeypatch, capsys, art):
    import verteiler
    def verboten(*_a, **_kw):
        pytest.fail('GO-Pruefung wurde verteilt')
    monkeypatch.setattr(verteiler, 'vertreten', verboten)
    # Wie im echten Lauf: blinder Ordner ausserhalb jedes Git-Baums.
    blind = anschluss['tmp'] / 'blind'
    stand = blind / 'stand'
    stand.mkdir(parents=True)
    # Ohne Modell-Lauf: erst der oertliche Weg prueft die Aufruf-Form und
    # weist --cli claude fuer diese Pruef-Arten mit Exit 2 ab.
    code = ca.main(['run', '--cli', 'claude', '--model', 'testmodell',
                    '--prompt-file', str(anschluss['task']), '--pruef-art', art,
                    '--workspace-root', str(blind), '--stand-ordner', str(stand)])
    err = capsys.readouterr().err
    assert code == 2, err
    assert 'braucht opencode/pi' in err
    assert '[verteiler] Pruef-Art %s: oertlicher Lauf' % art in err
    assert 'Geheimnis-Riegel' in err
    assert 'Projekt-Ordner' not in err
    assert not (anschluss['ticket'] / '_runtime/verteiler').exists()


@pytest.mark.parametrize('quelle', ['parameter', 'umgebung'])
def test_projekt_ordner_verteilt_beide_stande(anschluss, monkeypatch, quelle):
    projekt = anschluss['tmp'] / 'projekt'
    projekt.mkdir()
    schreiben(projekt / '.gitignore', b'_runtime/\n')
    git(projekt, 'init', '-q', '-b', 'main')
    git(projekt, 'config', 'user.name', 'Test')
    git(projekt, 'config', 'user.email', 'test@localhost')
    git(projekt, 'add', '.')
    git(projekt, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Projektbasis')
    origin = anschluss['tmp'] / 'projekt.git'
    git(anschluss['tmp'], 'init', '--bare', '-q', str(origin))
    git(projekt, 'remote', 'add', 'origin', str(origin))
    git(projekt, 'push', '-q', 'origin', 'main')
    if quelle == 'umgebung':
        monkeypatch.setenv('REPO_ROOT', str(projekt))
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            workspace_root=str(projekt) if quelle == 'parameter' else None,
                            control_root=str(anschluss['ticket']))
    assert res['adapter_exit'] == 0, res
    assert (projekt / 'ziel.txt').read_text() == 'gebaut\n'
    assert akte(anschluss)['zustand'] == 'abgeholt'
    assert akte(anschluss)['projekt']['ticket_ordner'] == projekt.as_posix()
    assert '[verteiler] Projekt-Ordner: oertlicher Lauf' not in res['stderr_tail']


@pytest.mark.parametrize('zielart', ['extern', 'intern', 'relativ_extern', 'aus'])
def test_bauziel_ausserhalb_des_tickets_laeuft_oertlich(anschluss, monkeypatch, zielart):
    t = anschluss['ticket']
    ziel = t / 'ausgabe' if zielart == 'intern' else anschluss['tmp'] / 'ausgabe'
    ziel.mkdir()
    # Das Modell befolgt den echten build-Prompt statt nur im CWD zu schreiben.
    fake = ('import json, pathlib, re, sys\n'
            'text=sys.stdin.read()\n'
            'z=re.search(r"Schreibe die Dateien selbst nach: (.+)", text).group(1).strip()\n'
            'pathlib.Path(z).mkdir(parents=True, exist_ok=True)\n'
            'pathlib.Path(z, "ziel.txt").write_text("gebaut\\n")\n'
            'receipt="<<<KS_BUILD_BEGIN>>>" + json.dumps({"files":[{"path":"ziel.txt"}]}) + "<<<KS_BUILD_END>>>"\n'
            'print(json.dumps({"type":"assistant", "message":{"content":[{"type":"text", "text":receipt}]}}))\n'
            'print(json.dumps({"type":"result", "subtype":"success", "is_error":False}))\n')
    schreiben(t / 'fake.py', fake.encode())
    if zielart != 'intern':
        monkeypatch.delenv('KS_VERTEILER_LISTE')
    if zielart == 'aus':
        config = json.loads(anschluss['config'].read_text())
        config['an'] = False
        anschluss['config'].write_text(json.dumps(config))
    argv = ['--cli', 'claude', '--model', 'testmodell',
            '--task-file', str(anschluss['task']), '--out-dir',
            '../ausgabe' if zielart == 'relativ_extern' else str(ziel),
            '--workspace-root', str(t), '--control-root', str(t)]
    ergebnisse = []
    echt = build.run_adapter
    def beobachten(*args, **kwargs):
        res = echt(*args, **kwargs)
        ergebnisse.append(res)
        return res
    monkeypatch.setattr(build, 'run_adapter', beobachten)
    assert build.main(argv) == 0
    assert (ziel / 'ziel.txt').read_text() == 'gebaut\n'
    assert (t / 'ziel.txt').read_bytes() == b'Basis\n'
    assert (t / 'offen.txt').read_bytes() == b'offen und ungesichert\n'
    if zielart == 'intern':
        assert akte(anschluss)['zustand'] == 'abgeholt'
    else:
        assert not (t / '_runtime/verteiler').exists()
        assert ('[verteiler] Projekt-Ordner: oertlicher Lauf' in
                ergebnisse[0]['stderr_tail']) == (zielart != 'aus')


def test_puls_traegt_eigene_pid(anschluss, monkeypatch):
    argv = [sys.executable, str(anschluss['ticket'] / 'scripts/cli_adapter.py'), 'run',
            '--prompt-file', str(anschluss['task'])]
    a = v.packen(argv, ticket_ordner=anschluss['ticket'])
    puls = anschluss['tmp'] / 'puls.json'
    monkeypatch.setattr(v.os, 'getpid', lambda: 12345)
    stand = {'zustand': 'laeuft', 'ablehnungen': [], 'rechner': 'attrappe',
             'zuweisung': 'alloc', 'grund': 'arbeitet'}
    monkeypatch.setattr(v, 'lage', lambda _a: stand)
    class PulsGeprueft(Exception):
        pass
    def pause(_s):
        gelesen = json.loads(puls.read_text(encoding='utf-8'))
        assert gelesen['pid'] == 12345
        assert gelesen['fremd_pid'] == 12345
        assert 'arbeitet' in gelesen['text']
        raise PulsGeprueft
    with pytest.raises(PulsGeprueft):
        v.warten(a['auftrag'], ticket_ordner=anschluss['ticket'], puls_datei=puls, pause=pause)
    # --puls-datei ist optional: auch ein direkter Aufrufer wartet weiter.
    def ohne_puls(_s):
        raise PulsGeprueft
    with pytest.raises(PulsGeprueft):
        v.warten(a['auftrag'], ticket_ordner=anschluss['ticket'], puls_datei=None, pause=ohne_puls)


def test_zwei_baue_nacheinander_mit_vorgabe_ordnern(anschluss, monkeypatch, capsys):
    config = json.loads(anschluss['config'].read_text())
    config.update(worker_klon=None, arbeitsordner=None)
    anschluss['config'].write_text(json.dumps(config))
    monkeypatch.setattr(v, 'ROOT', anschluss['klon'])
    import verteiler
    monkeypatch.setattr(verteiler, 'ROOT', anschluss['klon'])
    for _ in range(2):
        assert bau(anschluss, steuer=False) == 0
        aus = capsys.readouterr()
        assert 'ziel.txt' in aus.out
        # Fake nutzt write_text: Windows schreibt CRLF, Ziel ist der Text.
        assert (anschluss['ticket'] / 'ziel.txt').read_text() == 'gebaut\n'
        assert (anschluss['ticket'] / 'offen.txt').read_bytes() == b'offen und ungesichert\n'
    akten = [json.loads(p.read_text(encoding='utf-8')) for p in
             (anschluss['ticket'] / '_runtime/verteiler').glob('*.json')]
    assert len(akten) == 2 and all(a['zustand'] == 'abgeholt' for a in akten)
    assert len({a['auftrag'] for a in akten}) == 2
    for a in akten:
        daten = v._liste()._lesen(a['auftrag'])['angaben']
        status = Path(daten['status_datei'])
        assert status.is_file(), 'Attrappe muss die vorgegebene Statusdatei nutzen'
        # V7: Status und Akte duerfen sich nicht verdecken; konkreter Ordner egal.
        assert status.resolve() not in {p.resolve() for p in
            (anschluss['ticket'] / '_runtime/verteiler').glob('*.json')}
        assert not Path(a['kopie']).exists()
        assert Path(a['kopie']).parent == anschluss['ticket'] / '_runtime/verteiler'


def test_im_auftrag_genannte_dateien_und_ziele(anschluss, capsys):
    t = anschluss['ticket']
    eingabe = t / '_runtime/quelle.txt'
    bericht = t / '_runtime/ergebnis.txt'
    schreiben(eingabe, b'ignorierte Eingabe')
    anschluss['task'].write_text('Lies ' + eingabe.as_posix() + '\nSchreibe ' +
        bericht.as_posix() + '\n<<<KS_ASSIGNED_FILES_BEGIN>>>["ziel.txt", "_runtime/ergebnis.txt"]<<<KS_ASSIGNED_FILES_END>>>', encoding='utf-8')
    fake = (t / 'fake.py').read_text(encoding='utf-8')
    fake = fake.replace('sys.stdin.read()',
        'prompt=sys.stdin.read(); import re\n'
        'quelle=re.search(r"Lies ([^\\n]+)", prompt).group(1)\n'
        'bericht=re.search(r"Schreibe ([^\\n]+)", prompt).group(1)\n'
        'pathlib.Path(bericht).write_bytes(pathlib.Path(quelle).read_bytes())')
    schreiben(t / 'fake.py', fake.encode())
    assert bau(anschluss) == 0, capsys.readouterr()
    assert bericht.read_bytes() == b'ignorierte Eingabe'
    assert eingabe.read_bytes() == b'ignorierte Eingabe'


def test_worker_marke_erreicht_den_modell_prozess(anschluss, capsys):
    t = anschluss['ticket']
    fake = (t / 'fake.py').read_text(encoding='utf-8')
    fake = fake.replace('sys.stdin.read()',
        'sys.stdin.read(); import os\n'
        'assert os.environ.get("KS_VERTEILER_WORKER") == "1", "Worker-Marke fehlt"')
    schreiben(t / 'fake.py', fake.encode())
    assert bau(anschluss) == 0, capsys.readouterr()
    assert (t / 'ziel.txt').read_text() == 'gebaut\n'
    assert akte(anschluss)['zustand'] == 'abgeholt'


def test_fremdes_repo_ohne_schalter_verteilt_mit_steuerwurzel(anschluss, monkeypatch):
    t = anschluss['ticket']
    projekt = anschluss['tmp'] / 'fremdes-repo'
    projekt.mkdir()
    git(projekt, 'init', '-q', '-b', 'main')
    git(projekt, 'config', 'user.name', 'Test')
    git(projekt, 'config', 'user.email', 'test@localhost')
    schreiben(projekt/'.gitignore', b'_runtime/\n')
    git(projekt, 'add', '.')
    git(projekt, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Projektbasis')
    origin = anschluss['tmp'] / 'projekt.git'
    git(anschluss['tmp'], 'init', '--bare', '-q', str(origin))
    git(projekt, 'remote', 'add', 'origin', str(origin))
    git(projekt, 'push', '-q', 'origin', 'main')
    monkeypatch.chdir(projekt)
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            control_root=str(t))
    assert res['adapter_exit'] == 0, res
    assert (projekt / 'ziel.txt').read_text() == 'gebaut\n'
    assert '[verteiler] Projekt-Ordner: oertlicher Lauf' not in res['stderr_tail']
    assert akte(anschluss)['zustand'] == 'abgeholt'
    assert not (projekt / '_runtime/verteiler').exists()


def test_control_root_hat_vorrang_vor_cwd_steuerkopie(anschluss, monkeypatch):
    t = anschluss['ticket']
    andere = anschluss['tmp']/'andere-steuerkopie'
    git(anschluss['tmp'], 'clone', '-q', str(t), str(andere))
    monkeypatch.chdir(andere)
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            workspace_root=str(t), control_root=str(t))
    assert res['adapter_exit'] == 0, res
    assert akte(anschluss)['zustand'] == 'abgeholt'
    assert (t/'ziel.txt').read_text() == 'gebaut\n'
    assert not (andere/'_runtime/verteiler').exists()


def test_ordner_ohne_git_laeuft_oertlich(anschluss, monkeypatch):
    projekt = anschluss['tmp'] / 'ohne-git'
    projekt.mkdir()
    monkeypatch.chdir(projekt)
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    res = build.run_adapter('claude', 'testmodell', anschluss['task'], 0,
                            control_root=str(anschluss['ticket']))
    assert res['adapter_exit'] == 0, res
    assert (projekt / 'ziel.txt').read_text() == 'gebaut\n'
    assert '[verteiler] Projekt-Ordner: oertlicher Lauf' in res['stderr_tail']
    assert not (projekt / '_runtime/verteiler').exists()


def test_adapterfehler_auf_dem_worker_bleibt_modell_ausfall(anschluss, monkeypatch, capsys):
    t = anschluss['ticket']
    # Echte Adapter-Fehlerstrecke vor der Envelope: verschwundene Prompt-Datei.
    wrapper = ('import sys, pathlib\nsys.dont_write_bytecode=True\n'
               'sys.path.insert(0, ' + repr(str(ROOT / 'scripts')) + ')\n'
               'from cli_adapter import main\n'
               'pathlib.Path(sys.argv[sys.argv.index("--prompt-file")+1]).unlink()\n'
               'sys.exit(main())\n')
    schreiben(t / 'scripts/cli_adapter.py', wrapper.encode())
    import befunde
    akten = []
    monkeypatch.setattr(befunde, 'fuege_ausfall', lambda **kw: akten.append(kw))
    assert bau(anschluss) == build.EX_RUN_ERROR
    aus = capsys.readouterr()
    assert 'Prompt-Datei nicht gefunden' in aus.err
    assert 'verteiler_abbruch' not in aus.out + aus.err
    assert akten, 'Ein Ergebnis des Worker-Adapters muss als Modell-Ausfall gezaehlt werden'
    assert akte(anschluss)['grund'] == ''


def test_verteiler_stoerung_ist_kein_modell_ausfall(anschluss, monkeypatch):
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    import befunde
    akten = []
    monkeypatch.setattr(befunde, 'fuege_ausfall', lambda **kw: akten.append(kw))
    assert bau(anschluss) == build.EX_RUN_ERROR
    assert akten == [], 'Transportstoerung darf nicht dem Modell zugerechnet werden'


def test_schalter_aus_vergleicht_wie_bisher(anschluss):
    t = anschluss['ticket']
    schreiben(t / '_runtime/verteiler/datei.txt', b'vorher')
    git(t, 'add', '-f', '_runtime/verteiler/datei.txt')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Vergleichsdatei')
    schreiben(t / '_runtime/verteiler/datei.txt', b'nachher')
    config = json.loads(anschluss['config'].read_text())
    for an in (False, True):
        config['an'] = an
        anschluss['config'].write_text(json.dumps(config))
        assert ('_runtime/verteiler/datei.txt' in build._dateistand(t)) is not an
        assert ('_runtime/verteiler/datei.txt' in build._git_stand(t)) is not an


@pytest.mark.parametrize('inhalt', ['{kaputt', '{}', '{"an": true}', '{"an": "nein"}'])
def test_kaputte_einstellung_haelt_nichts_an(anschluss, monkeypatch, capsys, inhalt):
    anschluss['config'].write_text(inhalt)
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    import verteiler
    assert verteiler.aktiv() is False
    assert str(anschluss['config']) in capsys.readouterr().err
    assert bau(anschluss) == 0, capsys.readouterr()
    assert (anschluss['ticket'] / 'ziel.txt').read_text() == 'gebaut\n'
    assert not (anschluss['ticket'] / '_runtime/verteiler').exists()


def test_einlass_gibt_vertreter_frei_und_haelt_oertliche_tests(tmp_path, monkeypatch):
    config = tmp_path / 'verteiler.json'
    config.write_text(json.dumps({'an': True, 'protokoll_ausgaben': [],
                                  'puls_abstand_s': 5}), encoding='utf-8')
    monkeypatch.setenv('KS_VERTEILER_CONFIG', str(config))
    monkeypatch.delenv('KS_VERTEILER_WORKER', raising=False)
    anfragen = []
    freigaben = []
    monkeypatch.setattr(sk, 'ordner', lambda: tmp_path)
    monkeypatch.setattr(sk, 'anfragen', lambda stelle, *_a, **_kw: anfragen.append(stelle) or stelle)
    monkeypatch.setattr(sk, 'freigeben', lambda t, _v: freigaben.append(t))
    for stelle in ('build', 'gegencheck', 'graph_pytest', 'cli_adapter', 'helfer', 'ci', 'engine'):
        # E4: dieser Test prueft ausdruecklich den oertlich bleibenden Testlauf.
        with sk.einlass(stelle, 'test', oertlich=stelle == 'graph_pytest'):
            pass
    assert anfragen == ['graph_pytest', 'cli_adapter', 'helfer', 'ci', 'engine']
    assert freigaben == anfragen
    monkeypatch.setenv('KS_VERTEILER_WORKER', '1')
    for stelle in ('build', 'gegencheck'):
        with sk.einlass(stelle, 'test'):
            pass
    assert anfragen[-2:] == ['build', 'gegencheck']
