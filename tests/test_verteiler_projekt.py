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


def test_buendel_nimmt_pull_refs_mit_und_nutzt_stdin(projekt, monkeypatch):
    # Fund 2/3: Pull-Refs sind keine Klon-Voraussetzungen; argv waechst nicht.
    p = projekt['projekt']
    schreiben(p/'lokal.txt', b'Nur Pull-Ref\n')
    git(p, 'add', '.')
    git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Pull')
    head = git(p, 'rev-parse', 'HEAD')
    git(p, 'push', '-q', 'origin', 'HEAD:refs/pull/5/head')
    echt = v.w.git
    bundle_aufrufe = []
    def beobachtet(wo, *args, **kw):
        if args[:2] == ('bundle', 'create'):
            bundle_aufrufe.append((args, kw))
        return echt(wo, *args, **kw)
    monkeypatch.setattr(v.w, 'git', beobachtet)
    vorbereiten(projekt)
    a = v.packen(befehl(projekt), ticket_ordner=projekt['ticket'])
    assert bundle_aufrufe and '--stdin' in bundle_aufrufe[0][0]
    assert '^'+head not in bundle_aufrufe[0][1]['eingabe'].decode().splitlines()
    vt.ergebnis(projekt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0


def test_veralteter_projekt_klon_holt_origin_main(projekt, monkeypatch):
    p, t = projekt['projekt'], projekt['ticket']
    a = v.packen([sys.executable, '-c', 'pass', '--workspace-root', str(p)], ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    alt = git(p, 'rev-parse', 'HEAD')
    schreiben(p/'neu.txt', b'Veroeffentlicht\n')
    git(p, 'add', '.')
    git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Neues main')
    neu = git(p, 'rev-parse', 'HEAD')
    git(p, 'push', '-q', 'origin', 'HEAD:main')
    git(p, 'checkout', '-q', '--detach', alt)
    a2 = v.packen([sys.executable, '-c', 'pass', '--workspace-root', str(p)], ticket_ordner=t)
    assert a2['projekt']['origin_main'] == neu
    s = vt.ergebnis(projekt, a2, monkeypatch)
    assert s['zustand'] == 'fertig'
    assert v.uebernehmen(a2)[0] == 0


@pytest.mark.parametrize('modus', ['adapter', 'lauf'])
def test_genannte_projekt_eingaben_ohne_beiwerk(projekt, monkeypatch, modus):
    t, p = projekt['ticket'], projekt['projekt']
    schreiben(p/'.gitignore', b'_runtime/\nnode_modules/\n__pycache__/\n.pytest_cache/\n')
    schreiben(p/'_runtime/prompt.txt', (p.as_posix()+' '+t.as_posix()).encode())
    for name in ('__pycache__/a.pyc', '.pytest_cache/a', 'node_modules/a'):
        schreiben(p/'_runtime'/name, b'ghp_'+b'A'*36)
    schreiben(t/'eingabe.py', (
        'from pathlib import Path\nimport sys\n'
        'p=Path(sys.argv[1]); t=Path.cwd()\n'
        'assert (p/"_runtime/prompt.txt").read_text()==p.as_posix()+" "+t.as_posix()\n'
        'assert not (p/"_runtime/node_modules").exists()\n').encode())
    if modus == 'adapter':
        argv = [sys.executable, str(t/'eingabe.py'), str(p), '--workspace-root', str(p),
                '--prompt-file', str(p/'_runtime/prompt.txt')]
    else:
        # Freie Pfade werden mitgenommen, Texte nur bei ausdruecklichem Textargument umgeschrieben.
        schreiben(p/'_runtime/prompt.txt', b'Inhalt\n')
        schreiben(t/'eingabe.py', b'from pathlib import Path\nimport sys\np=Path(sys.argv[1]); assert (p/"_runtime/prompt.txt").read_bytes()==b"Inhalt\\n"\nassert not (p/"_runtime/node_modules").exists()\n')
        monkeypatch.chdir(p)
        argv = v.LaufBefehl([sys.executable, str(t/'eingabe.py'), str(p), str(p/'_runtime')], [], t)
    a = v.packen(argv, ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0


def test_lauf_ordner_liest_keinen_sauberen_bestand_oder_beiwerk(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t/'tests/sauber.py', b'ghp_'+b'A'*36)
    git(t, 'add', '.')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Bestand')
    git(t, 'push', '-q', 'origin', 'HEAD:main')
    schreiben(t/'.gitignore', b'_runtime/\n__pycache__/\n.pytest_cache/\nnode_modules/\n')
    schreiben(t/'tests/__pycache__/a.pyc', b'ghp_'+b'A'*36)
    schreiben(t/'tests/node_modules/a', b'ghp_'+b'A'*36)
    echt = Path.read_bytes
    def lesen(p):
        assert p != t/'tests/sauber.py', 'Sauberer Bestand wird gelesen'
        assert '__pycache__' not in p.parts and 'node_modules' not in p.parts
        return echt(p)
    monkeypatch.setattr(Path, 'read_bytes', lesen)
    a = v.packen(v.LaufBefehl([sys.executable, '-c', 'pass', 'tests'], [], t), ticket_ordner=t)
    assert 'tests/__pycache__/a.pyc' not in a['summen']


def test_projekt_ticketnummer_hat_vorrang(projekt, monkeypatch):
    p, t = projekt['projekt'], projekt['ticket']
    git(t, 'checkout', '-qb', 'ticket/111-steuer')
    git(p, 'checkout', '-qb', 'ticket/222-projekt')
    a = v.packen(befehl(projekt), ticket_ordner=t)
    assert a['ticket_nr'] == '222'
    monkeypatch.setattr(v, 'auftraege', lambda nr: [])
    monkeypatch.setattr(v, '_abbrechen_alle', lambda dran, *args, **kw: dran)
    gefunden = v.abbrechen_ticket('222', [t], warten=False)
    assert gefunden[0][0] == a['auftrag']


def test_lauf_aus_gitfreiem_arbeitsort_wird_abgewiesen(welt, monkeypatch):
    ort = welt['tmp']/'gitfrei'
    ort.mkdir()
    monkeypatch.chdir(ort)
    with pytest.raises(v.VerteilerFehler, match='Arbeitsordner'):
        v.packen(v.LaufBefehl([sys.executable, '-c', 'pass'], [], welt['ticket']), ticket_ordner=welt['ticket'])


@pytest.mark.parametrize('art', ['ohne_origin', 'ohne_commit', 'untermodul'])
def test_nicht_packbares_projekt_bleibt_oertlich(projekt, art):
    p, t = projekt['projekt'], projekt['ticket']
    if art == 'ohne_origin':
        git(p, 'remote', 'remove', 'origin')
    elif art == 'ohne_commit':
        git(p, 'checkout', '-q', '--orphan', 'leer')
    else:
        head = git(p, 'rev-parse', 'HEAD')
        git(p, 'update-index', '--add', '--cacheinfo', '160000,'+head+',sub')
    assert v.projekt_ticket(befehl(projekt), t)
    cmd = [sys.executable, '-c', 'pass']
    assert v.lauf_befehl(cmd, p, steuer_ordner=t) is cmd


@pytest.mark.parametrize('ziel', ['gebaut', '.'])
def test_ignoriertes_projekt_schreibziel_kommt_zurueck(projekt, monkeypatch, ziel):
    p, t = projekt['projekt'], projekt['ticket']
    schreiben(p/'.gitignore', b'_runtime/\nnode_modules/\ngebaut/\n')
    schreiben(t/'ziel.py', b'from pathlib import Path\nimport sys\np=Path(sys.argv[2]); p.mkdir(parents=True,exist_ok=True); (p/"neu.txt").write_bytes(b"gebaut\\n")\n')
    a = v.packen([sys.executable, str(t/'ziel.py'), '--out-dir', str(p/ziel)], ticket_ordner=t)
    echt_git = v.w.git
    def git_beobachtet(root, *args, **kw):
        if Path(root).name.startswith('p-') and args[0] == 'hash-object' and '--stdin-paths' in args:
            assert b'/offen.txt"' not in kw['eingabe'], 'Sauberer Bestand wird erneut gehasht'
        return echt_git(root, *args, **kw)
    monkeypatch.setattr(v.w, 'git', git_beobachtet)
    vt.ergebnis(projekt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert (p/ziel/'neu.txt').read_bytes() == b'gebaut\n'


def test_zwei_auftraege_teilen_klonsperre(projekt, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    from contextlib import contextmanager
    p, t = projekt['projekt'], projekt['ticket']
    a = v.packen([sys.executable, '-c', 'pass', '--workspace-root', str(p)], ticket_ordner=t)
    kopie = projekt['tmp']/'eingabe'
    kopie.mkdir()
    schreiben(kopie/v.w.META/'projekt.bundle', v.w.lesen(t, a['eingabe'], v.w.META+'/projekt.bundle'))
    angaben = dict(a, worker_klon=str(projekt['klon']))
    echt = v.w._projekt_klonsperre
    eingetreten = threading.Event()
    zweiter_da = threading.Event()
    startsperre = threading.Lock()
    aufrufe = []
    @contextmanager
    def sperre(*args):
        with startsperre:
            nr = len(aufrufe)
            aufrufe.append(nr)
        if nr == 1:
            zweiter_da.set()
        with echt(*args):
            if nr == 0:
                eingetreten.set()
                assert zweiter_da.wait(vt.SCHUTZ_S), 'Zweiter Auftrag kommt nicht'
            yield
    monkeypatch.setattr(v.w, '_projekt_klonsperre', sperre)
    # Beide Auftraege greifen wirklich auf denselben fehlenden Klon zu.
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(v.w._projekt_kopie, a['projekt'], angaben, kopie, v.time.sleep)
        assert eingetreten.wait(vt.SCHUTZ_S)
        f2 = pool.submit(v.w._projekt_kopie, a['projekt'], angaben, kopie, v.time.sleep)
        r1, r2 = f1.result(), f2.result()
    assert r1[1] == r2[1] and r1[0] != r2[0]
    assert git(r1[0], 'rev-parse', 'HEAD') == a['projekt']['head']
    assert git(r2[0], 'rev-parse', 'HEAD') == a['projekt']['head']


def test_projekt_buendel_und_pruefung_sperren_projektablage(projekt, monkeypatch):
    from contextlib import contextmanager
    p, t = projekt['projekt'], projekt['ticket']
    echt = v._ablage_sperre
    gehalten = []
    @contextmanager
    def sperre(root, puls):
        with echt(root, puls):
            gehalten.append(Path(root))
            try:
                yield
            finally:
                gehalten.pop()
    git_echt = v.w.git
    schritte = set()
    def git_beobachtet(root, *args, **kw):
        if Path(root) == p and args[0] in ('commit-tree', 'hash-object', 'update-ref', 'bundle', 'rev-list'):
            assert p in gehalten, args
            schritte.add(args[0])
        return git_echt(root, *args, **kw)
    monkeypatch.setattr(v, '_ablage_sperre', sperre)
    monkeypatch.setattr(v.w, 'git', git_beobachtet)
    v.packen(befehl(projekt), ticket_ordner=t)
    assert {'commit-tree', 'bundle', 'rev-list'} <= schritte


def test_neues_eingebettetes_projekt_repo_verliert_keine_ergebnisse(projekt, monkeypatch):
    p, t = projekt['projekt'], projekt['ticket']
    schreiben(t/'sub.py', (
        'from pathlib import Path\nimport subprocess,sys\n'
        'p=Path(sys.argv[2]); sub=p/"sub"; sub.mkdir()\n'
        'subprocess.run(["git","init","-q",str(sub)], check=True,stdin=subprocess.DEVNULL)\n'
        '(sub/"nutz.txt").write_bytes(b"Nutzdatei\\n")\n'
        '(p/"neu.txt").write_bytes(b"Projekt\\n")\n').encode())
    a = v.packen([sys.executable, str(t/'sub.py'), '--workspace-root', str(p)], ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    erg = v.uebernehmen(a)
    assert erg[0] == 0, erg
    assert (p/'neu.txt').read_bytes() == b'Projekt\n'
    assert (p/'sub/nutz.txt').read_bytes() == b'Nutzdatei\n'
    assert not (p/'sub/.git').exists()


def test_halbe_uebernahme_projekt_wieder_sauber(projekt, monkeypatch):
    vorbereiten(projekt)
    t, p = projekt['ticket'], projekt['projekt']
    schreiben(t/'zwei.py', (t/'zwei.py').read_bytes().replace(b'Projekt gebaut', b'Projektbasis'))
    a = v.packen(befehl(projekt), ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    echt = v.w.atomar
    def unterbrechen(pfad, daten):
        if Path(pfad) == t/'offen.txt':
            raise OSError('Unterbrechung nach Projekt')
        return echt(pfad, daten)
    monkeypatch.setattr(v.w, 'atomar', unterbrechen)
    with pytest.raises(OSError):
        v.uebernehmen(a)
    assert (p/'offen.txt').read_bytes() == b'Projektbasis\n'
    wieder = v.packen(befehl(projekt), ticket_ordner=t, nur_fortsetzen=True)
    assert wieder is not None and wieder['auftrag'] == a['auftrag']
    monkeypatch.setattr(v.w, 'atomar', echt)
    assert v.uebernehmen(wieder)[0] == 0


def test_fehlerergebnis_ohne_projekt_ist_fortsetzbar(projekt, monkeypatch):
    t = projekt['ticket']
    a = v.packen(befehl(projekt), ticket_ordner=t)
    # Fehler NACH Befehlsstart ueber den echten Worker-Fehlerweg erzeugen.
    echt = v.w._projekt_baum
    calls = []
    def baum(*args, **kw):
        calls.append(True)
        if len(calls) == 2:
            raise v.w.TransportFehler('Test-Fehler beim Einsammeln')
        return echt(*args, **kw)
    monkeypatch.setattr(v.w, '_projekt_baum', baum)
    vt.ergebnis(projekt, a, monkeypatch)
    speichern = v._akte_schreiben
    def akte(daten):
        if daten['zustand'] == 'abgeholt':
            raise OSError('Unterbrochen nach uebernimmt')
        return speichern(daten)
    monkeypatch.setattr(v, '_akte_schreiben', akte)
    with pytest.raises(OSError):
        v.uebernehmen(a)
    assert a['projekt_ergebnis_summen'] == {}
    wieder = v.packen(befehl(projekt), ticket_ordner=t, nur_fortsetzen=True)
    assert wieder is not None and wieder['auftrag'] == a['auftrag']


def test_abbruch_akten_kommen_aus_control_root(projekt, monkeypatch):
    p, t = projekt['projekt'], projekt['ticket']
    monkeypatch.chdir(p)
    gesehen = []
    class Prozess:
        stdin = stdout = stderr = None
        def __init__(self, *args, **kw):
            pass
        def communicate(self, *args, **kw):
            raise KeyboardInterrupt
        def poll(self):
            return 0
    echt_popen = v.subprocess.Popen
    def starten(argv, **kw):
        return echt_popen(argv, **kw) if argv[0] == 'git' else Prozess(argv, **kw)
    monkeypatch.setattr(v.subprocess, 'Popen', starten)
    monkeypatch.setattr(v, 'kennung_falls_aktiv', lambda proc: [123, 1.0])
    monkeypatch.setattr(v, 'baum_beenden', lambda proc: None)
    monkeypatch.setattr(v, '_rohre_schliessen', lambda proc: None)
    monkeypatch.setattr(v, 'vertreter_abbrechen_und_melden', lambda prozesse, ordner: gesehen.append(ordner))
    for args in ([sys.executable, 'cli_adapter.py', 'run', '--control-root', str(t)],
                 [sys.executable, 'cli_adapter.py', 'run', '--control-root='+str(t)],
                 [sys.executable, 'verteiler.py', 'lauf', '--steuer-root', str(t), '--', 'python']):
        assert v.akten_ordner(argv=args) == [t]
        with pytest.raises(KeyboardInterrupt):
            v.lauf_vertreter(args)
    assert gesehen == [[t], [t], [t]]


@pytest.mark.parametrize('zahl', [3, 0])
def test_projekt_zaehlt_im_selben_auftrag(projekt, monkeypatch, zahl):
    g = importlib.import_module('graph_prototype_w_graph2')
    p, t = projekt['projekt'], projekt['ticket']
    schreiben(t/'config/verteiler.json', b'{"an":false}')
    schreiben(p/'.gitignore', b'_runtime/\nreports/\nnode_modules/\n')
    schreiben(p/'pruefung.py', b'from pathlib import Path\np=Path("reports"); p.mkdir(); (p/"zahl.txt").write_text("'+str(zahl).encode()+b'")\nprint("Pruefung fertig")\n')
    schreiben(p/'zaehlen.py', b'from pathlib import Path\nprint(Path("reports/zahl.txt").read_text())\n')
    schreiben(p/'ks-projekt.json', json.dumps({'test': ['python', 'pruefung.py'],
              'test_zaehlen': ['python', 'zaehlen.py']}).encode())
    # Fremde Programm-Grenze: Test-Steuerbaum nutzt die echte Auswertung des
    # installierten Bau-Systems, statt deren umfangreiche Abhaengigkeiten zu kopieren.
    schreiben(t/'scripts/ticket_sitzung.py', (
        'import sys,runpy\nsys.path.insert(0,'+repr(str(v.ROOT/'scripts'))+')\n'
        'globals().update(runpy.run_path('+repr(str(v.ROOT/'scripts/ticket_sitzung.py'))+'))\n').encode())
    monkeypatch.setattr(g, 'REPO_ROOT', t)
    result = g._test_node_projekt({'set_id': 'projekt-zaehlung'}, p, git(p, 'rev-parse', 'HEAD'))
    assert result['test_gelaufen_anzahl'] == zahl, result
    assert result['test_returncode'] == (0 if zahl > 0 else 1), result
    assert not (p/'reports').exists()
    akten = list((t/'_runtime/verteiler').glob('*.json'))
    assert len(akten) == 1 and json.loads(akten[0].read_text())['zustand'] == 'abgeholt'


def test_ausdruecklicher_steuerordner_ersetzt_andere_steuerkopie(projekt, monkeypatch):
    p, t = projekt['projekt'], projekt['ticket']
    andere = projekt['tmp']/'andere-steuerkopie'
    andere.mkdir()
    git(andere, 'init', '-q')
    schreiben(andere/'config/verteiler.json', b'{"an":false}')
    schreiben(t/'kontrolle.py', b'from pathlib import Path\nassert Path("offen.txt").read_bytes()==b"vorher\\n"\n')
    monkeypatch.chdir(andere)
    a = v.packen([sys.executable, str(t/'kontrolle.py'), '--workspace-root', str(p),
                  '--control-root', str(t)], ticket_ordner=t)
    assert a['projekt']['ticket_ordner'] == p.as_posix()
    vt.ergebnis(projekt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0


def test_klon_nutzt_bestehenden_netz_stilleschutz(monkeypatch, tmp_path):
    import subprocess
    aufrufe = []
    def run(argv, **kwargs):
        aufrufe.append(argv)
        return subprocess.CompletedProcess(argv, 0, b'', b'')
    monkeypatch.setattr(v.w.subprocess, 'run', run)
    v.w.git(tmp_path, 'clone', '--no-checkout', 'https://example.invalid/projekt.git', 'kopie')
    assert all(wert in aufrufe[0] for wert in v.w.STUMM_ENDE)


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
