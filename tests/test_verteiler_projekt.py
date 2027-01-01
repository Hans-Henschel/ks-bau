"""E4 Teil 2: zwei echte Git-Staende, private Wegwerf-Server.
Faengt Pfade, Konflikte und Transport; keine fremden Konten/Netzanmeldung.
H6: Git-Helfer aus test_verteiler hat 60 s Kindschutz, keine Produktfrist.
V2: jeder Fall braucht eigene Geschichte fuer die Konflikt-/Geheimnis-Probe.
"""
import importlib
import json
from pathlib import Path
import sys

import pytest
from scripts import verteiler as v
from tests import test_verteiler as vt, test_rot_tor as rt

welt = vt.welt
git = vt.git
schreiben = vt.schreiben
tor = rt.tor
pytestmark = [pytest.mark.rot_tor_echt, pytest.mark.schwer(
    warum_nicht_leichter='Zwei Git-Geschichten und echter Worker sind das Pruefziel',
    zustaendig='SYS-RECHNERFREI-01 E4 #5548')]


@pytest.fixture
def projekt(welt, request):
    verschachtelt = getattr(request, 'param', 'nebenan') == 'verschachtelt'
    p = (welt['ticket'] if verschachtelt else welt['tmp']) / 'projekt'
    if verschachtelt:
        schreiben(welt['ticket']/'.gitignore', b'_runtime/\nprojekt/\n')
    p.mkdir()
    git(p, 'init', '-q', '-b', 'main')
    git(p, 'config', 'user.name', 'Test')
    git(p, 'config', 'user.email', 'test@localhost')
    git(p, 'config', 'core.autocrlf', 'false')
    schreiben(p / '.gitignore', b'node_modules/\n_runtime/\n')
    schreiben(p / 'offen.txt', b'Projektbasis\n')
    schreiben(p / '.gitattributes', b'*.ps1 text eol=crlf\n')
    schreiben(p / 'format.ps1', b'zeile\r\n')
    git(p, 'add', '.')
    git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Projektbasis')
    origin = welt['tmp'] / 'projekt-origin.git'
    git(welt['tmp'], 'init', '--bare', '-q', str(origin))
    git(p, 'remote', 'add', 'origin', str(origin))
    git(p, 'push', '-q', '-u', 'origin', 'main')
    return dict(welt, projekt=p, projekt_origin=origin)


def befehl(welt):
    t, p = welt['ticket'], welt['projekt']
    return [sys.executable, str(t / 'zwei.py'), '--workspace-root', str(p),
            '--out-dir', str(p), '--control-root', str(t)]


def vorbereiten(welt):
    schreiben(welt['ticket'] / 'zwei.py', (
        'from pathlib import Path\nimport sys\n'
        'a=sys.argv; p=Path(a[a.index("--workspace-root")+1]); '
        't=Path(a[a.index("--control-root")+1])\n'
        'assert (p/"offen.txt").read_text()=="Projekt offen\\n"\n'
        'assert (t/"offen.txt").read_text()=="Steuer offen\\n"\n'
        'assert (p/"format.ps1").read_bytes()==b"zeile\\r\\n"\n'
        '(p/"offen.txt").write_bytes(b"Projekt gebaut\\n")\n'
        '(t/"offen.txt").write_bytes(b"Steuer gebaut\\n")\n').encode())
    schreiben(welt['ticket'] / 'offen.txt', b'Steuer offen\n')
    schreiben(welt['projekt'] / 'offen.txt', b'Projekt offen\n')


@pytest.mark.parametrize('projekt', ['nebenan', 'verschachtelt'], indirect=True)
def test_zwei_staende_gleichnamige_datei_landet_im_richtigen_ordner(projekt, monkeypatch):
    # Fehler vor Bau: externes Workspace wird abgewiesen, zweiter Stand fehlt.
    vorbereiten(projekt)
    t, p = projekt['ticket'], projekt['projekt']
    vorher = [(git(r, 'rev-parse', 'HEAD'), (r/'.git/index').read_bytes()) for r in (t,p)]
    prompt = t/'_runtime/pfade.txt'
    schreiben(prompt, (p.as_posix() + ' ' + t.as_posix()).encode())
    runner = t/'zwei.py'
    schreiben(runner, runner.read_bytes() + (
        'text=Path(a[a.index("--prompt-file")+1]).read_text()\n'
        'assert text==p.as_posix()+" "+t.as_posix()\n').encode())
    a = v.packen(befehl(projekt) + ['--prompt-file', str(prompt)], ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    code, _, err = v.uebernehmen(a)
    assert code == 0, err
    assert (t/'offen.txt').read_bytes() == b'Steuer gebaut\n'
    assert (p/'offen.txt').read_bytes() == b'Projekt gebaut\n'
    assert vorher == [(git(r, 'rev-parse', 'HEAD'), (r/'.git/index').read_bytes()) for r in (t,p)]
    assert not (p/'_runtime/verteiler').exists()


def test_projekt_test_verteilt_mit_offenen_aenderungen(projekt, monkeypatch):
    g = importlib.import_module('graph_prototype_w_graph2')
    t, p = projekt['ticket'], projekt['projekt']
    vorbereiten(projekt)
    schreiben(t/'config/verteiler.json', b'{"an":false}')
    # Eigener Projekt-Test erzeugt seine ignorierten Pakete selbst.
    # Nur bekannte Eingabetexte werden umgeschrieben, nicht Projekt-Quellcode.
    # Deshalb kommen absolute Wurzeln als Testargumente statt im Quellcode mit.
    schreiben(p/'pruefung.py', (
        'from pathlib import Path\nimport sys\n'
        'p=Path.cwd(); t=Path(sys.argv[1])\n'
        'assert p==Path(__file__).resolve().parent\n'
        'assert (p/"offen.txt").read_bytes()==b"Projekt offen\\n"\n'
        'assert (t/"offen.txt").read_bytes()==b"Steuer offen\\n"\n'
        'q=p/"node_modules/paket"; q.mkdir(parents=True); (q/"index.js").write_bytes(b"Paket")\n'
        'print("Tests  1 passed (1)")\n').encode())
    schreiben(p/'ks-projekt.json', json.dumps({'test': ['python', 'pruefung.py', t.as_posix()]}).encode())
    monkeypatch.setattr(g, 'REPO_ROOT', t)
    result = g._test_node_projekt({'set_id': 'projekt-test'}, p, git(p, 'rev-parse', 'HEAD'))
    assert result['test_returncode'] == 0, result
    assert result['test_gelaufen_anzahl'] == 1
    assert 'Ignorierte Projekt-Ordner kommen nicht zurueck: node_modules' in '\n'.join(result['test_output_tail'])
    assert not (p/'node_modules').exists()
    akten = list((t/'_runtime/verteiler').glob('*.json'))
    assert len(akten) == 1
    a = json.loads(akten[0].read_text(encoding='utf-8'))
    assert a['zustand'] == 'abgeholt' and a['projekt']['ticket_ordner'] == p.as_posix()


def test_konflikt_im_projekt_schreibt_in_keinen_ordner(projekt, monkeypatch):
    vorbereiten(projekt)
    t, p = projekt['ticket'], projekt['projekt']
    a = v.packen(befehl(projekt), ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    schreiben(p/'offen.txt', b'Parallele Arbeit\n')
    with pytest.raises(v.VerteilerFehler, match='verteiler_konflikt: Projekt'):
        v.uebernehmen(a)
    assert (t/'offen.txt').read_bytes() == b'Steuer offen\n'
    assert (p/'offen.txt').read_bytes() == b'Parallele Arbeit\n'
    schreiben(p/'offen.txt', b'Projekt offen\n')
    assert v.uebernehmen(a)[0] == 0
    assert (t/'offen.txt').read_bytes() == b'Steuer gebaut\n'


def test_fehlender_klon_wird_angelegt_sonst_abgelehnt(projekt, monkeypatch):
    vorbereiten(projekt)
    a = v.packen(befehl(projekt), ticket_ordner=projekt['ticket'])
    s = vt.ergebnis(projekt, a, monkeypatch)
    klon = Path(s['projekt_klon'])
    assert klon.is_dir()
    assert git(klon, 'remote', 'get-url', 'origin') == str(projekt['projekt_origin'])
    assert git(klon, 'rev-parse', '--is-shallow-repository') == 'false'
    kopf = git(klon, 'rev-parse', 'origin/main')
    a2 = v.packen(befehl(projekt) + ['zweiter'], ticket_ordner=projekt['ticket'])
    s2 = vt.ergebnis(projekt, a2, monkeypatch)
    assert s2['projekt_klon'] == str(klon)
    assert git(klon, 'rev-parse', 'origin/main') == kopf
    # Ein anderer Worker ohne erreichbares Projekt-origin lehnt VOR Start ab.
    # Einrichtung bleibt echt, nur Klon-Quelle als Systemgrenze unbrauchbar.
    paket = json.loads(v.w.lesen(projekt['ticket'], a['eingabe'], v.w.META+'/auftrag.json'))
    paket['projekt']['origin'] = str(projekt['tmp']/'gibt-es-nicht.git')
    sha = v.w.commit(projekt['ticket'], {v.w.META+'/auftrag.json': json.dumps(paket).encode()}, [a['eingabe']], basis=a['eingabe'])
    a3 = dict(a, auftrag='fehlender-klon', eingabe=sha, eingabe_ref='refs/ks-auftrag/fehlender-klon/eingabe')
    code, status = vt.worker(projekt, a3)
    assert code == 76 and status['zustand'] == 'abgelehnt'
    assert 'Git-Schritt fehlgeschlagen: clone' in status['grund']


def test_oertliche_projekt_commits_reisen_nicht_ueber_origin(projekt, monkeypatch):
    vorbereiten(projekt)
    p = projekt['projekt']
    schreiben(p/'nur-oertlich.txt', b'Lokaler Commit\n')
    git(p, 'add', 'nur-oertlich.txt')
    git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Nur oertlich')
    head = git(p, 'rev-parse', 'HEAD')
    refs = git(projekt['projekt_origin'], 'show-ref')
    a = v.packen(befehl(projekt), ticket_ordner=projekt['ticket'])
    s = vt.ergebnis(projekt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert git(projekt['projekt_origin'], 'show-ref') == refs
    assert git(projekt['server'], 'rev-list', '--all').find(head) == -1
    assert Path(s['projekt_klon']).is_dir()
    assert v.w.lesen(projekt['ticket'], a['eingabe'], v.w.META+'/projekt.bundle').startswith(b'# v')


@pytest.mark.parametrize('ort', ['offen', 'commit', 'name'])
def test_geheimnis_im_projekt_verlaesst_den_rechner_nicht(projekt, ort):
    vorbereiten(projekt)
    p = projekt['projekt']
    synthetisch = b'ghp_' + b'A'*36
    schreiben(p/('.env' if ort == 'name' else 'privat.txt'), synthetisch)
    if ort == 'commit':
        git(p, 'add', 'privat.txt')
        git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Nur lokal')
        # Auch historischer, inzwischen geloeschter Fund muss blockieren.
        git(p, 'rm', '-q', 'privat.txt')
        git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Entfernt')
    with pytest.raises(v.VerteilerFehler) as exc:
        v.packen(befehl(projekt), ticket_ordner=projekt['ticket'])
    assert exc.value.exit_code == 3
    assert synthetisch.decode() not in str(exc.value)
    assert git(projekt['server'], 'for-each-ref') == ''
    assert not list((projekt['ticket']/'_runtime/verteiler').glob('*.json'))


def test_landen_projekt_tests_ohne_liste(projekt, monkeypatch, capsys):
    ts = importlib.import_module('ticket_sitzung')
    schreiben(projekt['projekt']/'ks-projekt.json', json.dumps(
        {'test': ['python', '-c', 'print("Tests  1 passed (1)")']}).encode())
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    monkeypatch.setenv('KS_START_KOORDINATION', 'aus')  # Hardware-Last ist nicht das Pruefziel.
    # Landungs-Verbraucher bleibt oertlich, keine Liste darf aufgerufen werden.
    monkeypatch.setattr(v, '_liste', lambda: pytest.fail('Landung fragt Verteiler-Liste'))
    assert ts._fremd_tests(projekt['projekt']) is None
    assert '1 passed' in capsys.readouterr().out
    assert not (projekt['ticket']/'_runtime/verteiler').exists()


def test_halbe_uebernahme_beider_staende_wird_wiedergefunden(projekt, monkeypatch):
    vorbereiten(projekt)
    t, p = projekt['ticket'], projekt['projekt']
    argv = befehl(projekt)
    a = v.packen(argv, ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    echt = v.w.atomar
    einmal = []

    def unterbrechen(pfad, daten):
        if Path(pfad) == t/'offen.txt' and not einmal:
            einmal.append(True)
            raise OSError('Eigene OS-Naht zwischen beiden Schreibvorgaengen')
        return echt(pfad, daten)

    monkeypatch.setattr(v.w, 'atomar', unterbrechen)
    with pytest.raises(OSError):
        v.uebernehmen(a)
    assert (p/'offen.txt').read_bytes() == b'Projekt gebaut\n'
    wieder = v.packen(argv, ticket_ordner=t, nur_fortsetzen=True)
    assert wieder is not None and wieder['auftrag'] == a['auftrag']
    assert v.uebernehmen(wieder)[0] == 0
    assert (t/'offen.txt').read_bytes() == b'Steuer gebaut\n'


def test_umgebung_geheimnisriegel_und_pfadumschreibung(welt, monkeypatch, capsys):
    t = welt['ticket']
    monkeypatch.setenv('PYTEST_ADDOPTS', 'ghp_' + 'A'*36)
    with pytest.raises(v.VerteilerFehler) as exc:
        v.packen(v.LaufBefehl([sys.executable, '-c', 'pass'], [], t), ticket_ordner=t)
    assert exc.value.exit_code == 3
    assert git(welt['server'], 'for-each-ref') == ''
    monkeypatch.setenv('PYTEST_ADDOPTS', '--basetemp=' + (t/'_runtime/temp').as_posix())
    code = ('import os; from pathlib import Path; '
            'assert os.environ["PYTEST_ADDOPTS"] == "--basetemp=" + '
            '(Path.cwd()/"_runtime/temp").as_posix(); print("umgeschrieben")')
    assert v.main(['lauf', '--', sys.executable, '-c', code]) == 0
    assert 'umgeschrieben' in capsys.readouterr().out


@pytest.mark.parametrize('extern', [False, True])
def test_genannter_lauf_ordner_reist_oder_bricht_laut_ab(welt, extern):
    t = welt['ticket']
    ordner = welt['tmp']/'aussen' if extern else t/'ignoriert'
    schreiben(ordner/'datei.txt', b'Mitreisen\n')
    schreiben(t/'.gitignore', b'_runtime/\nignoriert/\n')
    argv = v.LaufBefehl([sys.executable, '-c', 'pass', str(ordner)], [], t)
    if extern:
        with pytest.raises(v.VerteilerFehler, match='Genannter Pfad ausserhalb'):
            v.packen(argv, ticket_ordner=t)
    else:
        a = v.packen(argv, ticket_ordner=t)
        assert v.w.lesen(t, a['eingabe'], 'ignoriert/datei.txt') == b'Mitreisen\n'


def test_nicht_startbares_git_ist_kein_oertlicher_lauf(tmp_path, monkeypatch):
    def kaputt(*a, **k):
        raise OSError('Git ist nicht startbar')
    monkeypatch.setattr(v.w, 'textgit', kaputt)
    with pytest.raises(OSError, match='Git ist nicht startbar'):
        v.ticket_ordner_hier(tmp_path)


def test_lauf_nebenprodukte_nennen_echten_worker_ort(welt, monkeypatch):
    t = welt['ticket']
    # Vorhandene GitHub-Grenze als kleine Test-Naht, kein Produkt-Limit.
    monkeypatch.setattr(v.w, 'DATEI_GRENZE', 4096)
    schreiben(t/'.gitignore', b'_runtime/\nprodukte/\n')
    schreiben(t/'neben.py', b'from pathlib import Path\np=Path("produkte"); p.mkdir(); (p/"gross.bin").write_bytes(b"x"*4097)\n')
    a = v.packen(v.LaufBefehl([sys.executable, 'neben.py'], [], t), ticket_ordner=t)
    s = vt.ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 0
    meldung = stderr.decode('utf-8').split('[verteiler] Erhaltene Nebenprodukte: ')[-1]
    assert s['rechner'] in meldung and s['kopie'] in meldung
    assert t.as_posix() not in meldung
    assert (Path(s['kopie'])/'produkte/gross.bin').is_file()


@pytest.mark.parametrize('art', ['test_node', 'projekt', 'beispiel'])
def test_graph_verwendet_vertreter_lifecycle(tmp_path, monkeypatch, art):
    from tests import test_verteiler_lauf as tl
    from tests import test_graph_beispiel_kette as bk
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'verteiler_ticket', lambda *a: tmp_path)
    g, _ = tl._graph_test(monkeypatch, tmp_path, (1, '', ''))
    monkeypatch.setattr(g, 'REPO_ROOT', tmp_path)
    gesehen = []

    def vertreter(cmd, **kw):
        gesehen.append(cmd)
        raise KeyboardInterrupt

    monkeypatch.setattr(kanon, 'lauf_vertreter', vertreter)
    with pytest.raises(KeyboardInterrupt):
        if art == 'test_node':
            g.test_node({'welle_id': 'TEST-E4', 'test_path': 'tests'})
        elif art == 'projekt':
            ts = importlib.import_module('ticket_sitzung')
            monkeypatch.setattr(ts, '_fremd_testbefehl', lambda *a: ([sys.executable, 'test.py'], None))
            monkeypatch.setattr(ts, '_fremd_zaehlbefehl', lambda *a: (None, None))
            g._test_node_projekt({'set_id': 'test'}, tmp_path, 'head')
        else:
            stubs = bk.Stubs(tmp_path)
            def run(cmd, **kw):
                if 'lauf' in cmd:
                    cmd = cmd[cmd.index('--') + 1:]
                return stubs(cmd, **kw)
            bk._lauf(monkeypatch, tmp_path, run)
    assert len(gesehen) == 1 and 'lauf' in gesehen[0]


def test_rot_vergleich_stoerung_und_vertreter_lifecycle(tmp_path, monkeypatch, tor):
    import subprocess
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'verteiler_ticket', lambda *a: tmp_path)
    echt_run = tor._run

    def run(cmd, repo):
        if cmd[0] == 'git':
            if cmd[1] == 'diff':
                return subprocess.CompletedProcess(cmd, 0, 'app.py\0', '')
            return subprocess.CompletedProcess(cmd, 0, 'ticket-head\n', '')
        return echt_run(cmd, repo)

    gesehen = []
    def vertreter(cmd, **kw):
        gesehen.append(cmd)
        return subprocess.CompletedProcess(cmd, 78, '', v.LAUF_STOERUNG+'Netz getrennt')

    monkeypatch.setattr(tor, '_run', run)
    monkeypatch.setattr(kanon, 'lauf_vertreter', vertreter)
    code, grund = tor.rot_tor_pruefen(tmp_path, 'origin/main', 'HEAD', verteilt=True)
    assert len(gesehen) == 1 and 'lauf' in gesehen[0]
    assert code == 3 and 'Verteiler-Stoerung: Netz getrennt' in grund
    assert str(tmp_path/'scripts/rot_vor_gruen.py') in gesehen[0]


def test_rot_pruefer_stammt_aus_steuerordner_nicht_werkstueck(projekt, monkeypatch, tor):
    t, p = projekt['ticket'], projekt['projekt']
    vorbereiten(projekt)
    schreiben(t/'config/verteiler.json', b'{"an":false}')
    schreiben(p/'app.py', b'value = 2\n')
    git(p, 'add', 'app.py')
    git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Projekt-Aenderung')
    schreiben(t/'scripts/rot_vor_gruen.py', (
        'from pathlib import Path\nimport sys,json\n'
        'p=Path(sys.argv[sys.argv.index("--repo")+1]); t=Path(__file__).resolve().parents[1]\n'
        'assert p!=t\n'
        'assert (p/"offen.txt").read_bytes()==b"Projekt offen\\n"\n'
        'assert (t/"offen.txt").read_bytes()==b"Steuer offen\\n"\n'
        'print(json.dumps({"exit_code":0,"message":"Steuer-Pruefer lief"}))\n').encode())
    schreiben(p/'scripts/rot_vor_gruen.py', b'raise AssertionError("Werkstueck entscheidet ueber sich selbst")\n')
    schreiben(t/'scripts/verteiler.py', (
        'import sys\nsys.path.insert(0,' + repr(str(v.ROOT)) + ')\n'
        'from scripts.verteiler import main\nsys.exit(main())\n').encode())
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(kanon, 'ROOT', t)
    code, grund = tor.rot_tor_pruefen(p, 'origin/main', 'HEAD', verteilt=True)
    assert code == 0 and grund == 'Steuer-Pruefer lief', grund
    assert len(list((t/'_runtime/verteiler').glob('*.json'))) == 1
    assert not (p/'_runtime/verteiler').exists()
