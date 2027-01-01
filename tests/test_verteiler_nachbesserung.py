"""Audit 28071016131c: Wegwerf-Git, keine Fernkonten."""
import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from scripts import verteiler as v
from tests import test_verteiler as vt
from tests import test_verteiler_projekt as vp

projekt = vp.projekt
welt = vt.welt
tor = vp.tor

pytestmark = [pytest.mark.rot_tor_echt, pytest.mark.schwer(
    warum_nicht_leichter='Echte Git-Spitzen und zwei Ergebnisbaeume sind das Pruefziel',
    zustaendig='SYS-RECHNERFREI-01 E4 #5548')]


@pytest.mark.parametrize('rel', ['node_modules/paket.txt', '_runtime/__pycache__/beleg.pyc'])
def test_steuer_runtime_und_ignorierte_dateien_wie_bisher(welt, monkeypatch, rel):
    # Audit a: auch Runtime-Beiwerk und ignorierte Pakete im Steuerstand
    # folgen origin/main; der Projekt-Ausschluss darf hier nicht hineinreichen.
    t = welt['ticket']
    vt.schreiben(t/'.gitignore', b'_runtime/\nnode_modules/\n')
    ausgabe = rel
    if rel.startswith('_runtime/'):
        # V7: Der Prompt nennt die Runtime absichtlich nicht; sonst wuerde
        # der bestehende Vertrag direkt statt in die getrennte Ablage liefern.
        fake = t/'fake.py'
        vt.schreiben(fake, fake.read_bytes().replace(b'q=pathlib.Path(p);',
            b'q=pathlib.Path("_runtime") / p;'))
        ausgabe = rel[len('_runtime/'):]
    _, a = vt.auftrag(welt, {ausgabe: 'Erhalten'})
    assert rel not in a['runtime_ziele']
    vt.ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    ziel = (t/'_runtime/verteiler'/a['auftrag']/rel[len('_runtime/'):]
            if rel.startswith('_runtime/') else t/rel)
    assert ziel.read_bytes() == b'Erhalten'
    assert 'Ignorierte Projekt-Ordner' not in stderr


def test_projekt_arbeitsort_unterscheidet_auftraege(projekt, monkeypatch):
    # Fund 1: packages/a und packages/b duerfen keinen Auftrag teilen.
    p, t = projekt['projekt'], projekt['ticket']
    for name in ('a', 'b'):
        vt.schreiben(p/('packages/'+name+'/quelle.txt'), b'Quelle')
    cmd = v.LaufBefehl([sys.executable, '-c', 'pass'], [], t)
    monkeypatch.chdir(p/'packages/a')
    a = v.packen(cmd, ticket_ordner=t)
    monkeypatch.chdir(p/'packages/b')
    b = v.packen(cmd, ticket_ordner=t)
    assert a['auftrag'] != b['auftrag']
    assert a['identitaet'] != b['identitaet']


@pytest.mark.parametrize('ort', ['gitfrei', 'projekt'])
def test_abbruch_blinder_control_root_faellt_auf_cwd(projekt, monkeypatch, ort):
    # Fund 3: dieselbe Steuerwahl wie cmd_run.
    t = projekt['ticket']
    blind = projekt['tmp']/'blind'
    blind.mkdir()
    root = blind if ort == 'gitfrei' else projekt['projekt']
    monkeypatch.chdir(t)
    assert v.akten_ordner(argv=['--control-root', str(root)]) == [t]


@pytest.mark.parametrize('stand', ['steuer', 'projekt'])
def test_blosses_befehlswort_ist_kein_eingabeordner(projekt, monkeypatch, stand):
    # Fund 8: npm run build darf ignoriertes build/ nicht lesen.
    root = projekt['ticket'] if stand == 'steuer' else projekt['projekt']
    vt.schreiben(root/'.gitignore', (root/'.gitignore').read_bytes()+b'build/\n')
    vt.schreiben(root/'build/alt.txt', b'Nur oertlich')
    monkeypatch.chdir(root)
    a = v.packen(v.LaufBefehl([sys.executable, '-c', 'pass', 'build'], [], projekt['ticket']),
                  ticket_ordner=projekt['ticket'])
    stand_akte = a if stand == 'steuer' else a['projekt']
    assert 'build/alt.txt' not in stand_akte['summen']
    paket = json.loads(v.w.lesen(projekt['ticket'], a['eingabe'], v.w.META+'/auftrag.json'))
    ziele = paket['genannte_ziele'] if stand == 'steuer' else paket['projekt']['genannte_ziele']
    assert 'build' not in ziele


@pytest.mark.parametrize('fehlend', [False, True])
def test_tags_aufloesen_nicht_commits_ignorieren_ein_abruf(projekt, monkeypatch, fehlend):
    # Fund 9: lokale annotierte Tags aufloesen, Blob-Tags ueberspringen.
    p, t = projekt['projekt'], projekt['ticket']
    vt.git(p, '-c', 'core.hooksPath=NUL', 'tag', '-a', 'release', '-m', 'Release')
    blob = vt.git(p, 'rev-parse', 'HEAD:offen.txt')
    vt.git(p, '-c', 'core.hooksPath=NUL', 'tag', '-a', 'blob', '-m', 'Blob', blob)
    vt.git(p, 'push', '-q', 'origin', '--tags')
    if fehlend:
        anderer = projekt['tmp']/'tags'
        vt.git(t, 'clone', '-q', '-b', 'main', str(projekt['projekt_origin']), str(anderer))
        vt.git(anderer, 'config', 'user.name', 'Test')
        vt.git(anderer, 'config', 'user.email', 'test@localhost')
        for n in ('eins', 'zwei'):
            vt.git(anderer, '-c', 'core.hooksPath=NUL', 'tag', '-a', n, '-m', n)
        vt.git(anderer, 'push', '-q', 'origin', '--tags')
    head = vt.git(p, 'rev-parse', 'HEAD')
    echt, abrufe = v.w.git, []
    def git(root, *args, **kw):
        if Path(root) == p and args[0] == 'fetch':
            abrufe.append(args)
        return echt(root, *args, **kw)
    monkeypatch.setattr(v.w, 'git', git)
    bekannt = v._oertliche_commits_pruefen(
        dict(ticket_ordner=str(p), head=head, origin_main=head, server=str(projekt['server'])),
        nur_klon_refs=True)
    assert head in bekannt
    assert blob not in bekannt
    assert len(abrufe) == int(fehlend)


def test_umgeleitetes_projektergebnis_nennt_richtigen_rueckpfad(projekt, monkeypatch):
    # Fund 10: stdout zeigt zur geretteten Datei, nicht zum alten dist.
    p, t = projekt['projekt'], projekt['ticket']
    vt.schreiben(p/'.gitignore', (p/'.gitignore').read_bytes()+b'dist/\n')
    vt.schreiben(p/'dist/alt.txt', b'Oertlich')
    vt.schreiben(t/'produkt.py', (
        'from pathlib import Path\nimport sys\n'
        'p=Path(sys.argv[2]); p.parent.mkdir(parents=True,exist_ok=True); '
        'p.write_bytes(b"Fern"); print(p.as_posix())\n').encode())
    a = v.packen([sys.executable, str(t/'produkt.py'), '--out-dir', str(p/'dist/alt.txt')], ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    code, stdout, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    ziel = Path(stdout.strip())
    assert ziel != p/'dist/alt.txt'
    assert ziel.read_bytes() == b'Fern'
    assert (p/'dist/alt.txt').read_bytes() == b'Oertlich'


@pytest.mark.parametrize('art', ['gross', 'symlink'])
def test_ignorierte_pruefung_ohne_scan_vor_git_add(welt, monkeypatch, art):
    # Audit i: Groesse/Link entscheiden auch ohne Scanner vor git add.
    t = welt['ticket']
    vt.schreiben(t/'.gitignore', b'_runtime/\nprodukt/\n')
    vt.schreiben(t/'produkt/neu.bin', b'x'*4097)
    monkeypatch.setattr(v.w, 'DATEI_GRENZE', 4096)
    if art == 'symlink':
        original = Path.is_symlink
        monkeypatch.setattr(Path, 'is_symlink', lambda p: p.name == 'neu.bin' or original(p))
    with v.w.mit_index_kopie(t, kopieren=True) as env:
        weg, funde = v.w._ignorierte_aufnehmen(t, env)
        assert 'produkt/neu.bin' in weg
        assert funde == []
        assert b'produkt/neu.bin' not in v.w.git(t, 'ls-files', env=env)
        with pytest.raises(v.w.TransportFehler):
            v.w._ignorierte_aufnehmen(t, env, ziele=['produkt'])


@pytest.mark.parametrize('art', ['test_node', 'projekt', 'beispiel', 'rot_graph', 'rot_pruefen'])
def test_git_wurzelfehler_ist_infrastruktur(tmp_path, monkeypatch, tor, art):
    # Fund 12: Git-Wurzelfehler wird laut Infrastruktur, nie Crash.
    from tests import test_verteiler_lauf as tl, test_graph_beispiel_kette as bk
    kanon = importlib.import_module('verteiler')
    g, _ = tl._graph_test(monkeypatch, tmp_path, (0, '', ''))
    def kaputt(*a, **kw):
        raise kanon.w.TransportFehler('Git-Schritt fehlgeschlagen: rev-parse')
    monkeypatch.setattr(kanon, 'lauf_befehl', kaputt)
    if art == 'rot_graph':
        result = tor.rot_tor_graph(tmp_path, 'head', dict(test_returncode=0, test_output_tail=[]))
        assert result['rot_tor_exit'] == 3
        assert 'Infrastruktur' in ''.join(result['test_output_tail'])
    elif art == 'rot_pruefen':
        def run(cmd, repo):
            return subprocess.CompletedProcess(cmd, 0, 'app.py\0' if cmd[1] == 'diff' else 'head', '')
        monkeypatch.setattr(tor, '_run', run)
        code, grund = tor.rot_tor_pruefen(tmp_path, 'base', 'head', verteilt=True)
        assert code == 3 and 'Infrastruktur' in grund
    elif art == 'test_node':
        result = g.test_node({'welle_id': 'TEST-E4', 'test_path': 'tests'})
        assert result['rot_tor_exit'] == 3
    elif art == 'projekt':
        ts = importlib.import_module('ticket_sitzung')
        monkeypatch.setattr(ts, '_fremd_testbefehl', lambda *a: ([sys.executable, 'test.py'], None))
        monkeypatch.setattr(ts, '_fremd_zaehlbefehl', lambda *a: (None, None))
        result = g._test_node_projekt({'set_id': 'test'}, tmp_path, 'head')
        assert result['rot_tor_exit'] == 3
    else:
        result = bk._lauf(monkeypatch, tmp_path, bk.Stubs(tmp_path))
        assert 'Infrastruktur' in str(result)


def test_control_root_ohne_workspace_verliert_aufrufbaum_nicht(projekt, monkeypatch):
    # Fund 1: ohne ausdrueckliches Werkstueck nie still am anderen Baum bauen.
    p, t = projekt['projekt'], projekt['ticket']
    vt.schreiben(p/'config/verteiler.json', b'{"an":false}')
    monkeypatch.chdir(p)
    argv = [sys.executable, '-c', 'pass', '--control-root', str(t)]
    with pytest.raises(v.VerteilerFehler, match='workspace-root'):
        v.packen(argv, ticket_ordner=t)
    assert not list((t/'_runtime/verteiler').glob('*.json'))


@pytest.mark.parametrize('stand', ['steuer', 'projekt'])
def test_runtime_out_dir_ist_keine_eingabe(projekt, monkeypatch, stand):
    # Fund 2: alte ignorierte Ausgaben duerfen weder gelesen noch versandt werden.
    t = projekt['ticket']
    root = t if stand == 'steuer' else projekt['projekt']
    ziel = root/'_runtime/ausgabe'
    vt.schreiben(ziel/'alt.txt', b'Bleibt oertlich')
    a = v.packen([sys.executable, '-c', 'pass', '--out-dir', str(ziel)], ticket_ordner=t)
    paket = json.loads(v.w.lesen(t, a['eingabe'], v.w.META+'/auftrag.json'))
    stand_akte = a if stand == 'steuer' else a['projekt']
    assert '_runtime/ausgabe/alt.txt' not in stand_akte['summen']
    vt.ergebnis(projekt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    assert (ziel/'alt.txt').read_bytes() == b'Bleibt oertlich'
    assert paket['ticket_ordner'] == t.as_posix()


def test_ticket_abbruch_erreicht_auch_laufenden_steuerbaum(projekt, monkeypatch):
    # Fund 3: laufendes Werkzeug und Aufrufbaum sind verschiedene Steuerbaeume.
    t, root = projekt['ticket'], projekt['projekt']
    vt.schreiben(root/'config/verteiler.json', b'{"an":false}')
    vt.git(t, 'checkout', '-qb', 'ticket/5548-probe')
    monkeypatch.setattr(v, 'ROOT', root)
    a = dict(auftrag='fern', ticket_nr='5548', zustand='offen', puls_abstand_s=0.01)
    pfad = root/'_runtime/verteiler/fern.json'
    vt.schreiben(pfad, json.dumps(a).encode())
    gesehen = []
    monkeypatch.setattr(v, 'auftraege', lambda nr: [])
    def abbrechen(ziele, *args, **kw):
        gesehen.extend(ziele)
        return []
    monkeypatch.setattr(v, '_abbrechen_alle', abbrechen)
    assert v.main(['abbrechen', '--ticket', '5548']) == 0
    assert '5548' in v._marken_lesen(t)
    assert '5548' in v._marken_lesen(root)
    assert any(eins[1] == pfad for eins in gesehen)


@pytest.mark.parametrize('adresse', ['relativ', 'absolut', 'file', 'https', 'ssh'])
def test_oertliches_origin_nur_mit_test_attrappe(projekt, monkeypatch, adresse):
    # Fund 4: entfernte Worker koennen lokale Quellen nicht erreichen.
    p, t = projekt['projekt'], projekt['ticket']
    adressen = {'relativ': '../projekt-origin.git',
                'absolut': str(projekt['projekt_origin']),
                'file': projekt['projekt_origin'].as_uri(),
                'https': 'https://example.invalid/projekt.git',
                'ssh': 'git@example.invalid:projekt.git'}
    vt.git(p, 'remote', 'set-url', 'origin', adressen[adresse])
    assert v._projekt_packbar(p)
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    oertlich = adresse in ('relativ', 'absolut', 'file')
    assert v.projekt_ticket(['--workspace-root', str(p)], t) == oertlich


def test_worker_klon_uebersteht_zweig_zu_unterzweig(projekt, monkeypatch):
    # Fund 5: alter Tracking-Ref feature blockiert sonst feature/a dauerhaft.
    p, t = projekt['projekt'], projekt['ticket']
    vt.git(p, 'branch', 'feature')
    vt.git(p, 'push', '-q', 'origin', 'feature')
    # Nur die Klon-Faehigkeit pruefen; kein unangelegtes Modellskript aufrufen.
    argv = [sys.executable, '-c', 'pass', '--workspace-root', str(p)]
    a = v.packen(argv, ticket_ordner=t)
    vt.ergebnis(projekt, a, monkeypatch)
    vt.git(p, 'push', '-q', 'origin', ':feature')
    vt.git(p, 'branch', '-D', 'feature')
    vt.git(p, 'checkout', '-qb', 'feature/a')
    vt.schreiben(p/'neue-basis.txt', b'Neue Basis')
    vt.git(p, 'add', '.')
    vt.git(p, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Neue Basis')
    vt.git(p, 'push', '-q', 'origin', 'feature/a')
    b = v.packen(argv, ticket_ordner=t)
    status = vt.ergebnis(projekt, b, monkeypatch)
    assert status['zustand'] == 'fertig'
    assert v.uebernehmen(b)[0] == 0


@pytest.mark.parametrize('art', ['fehler', 'geheimnis', 'nebenprodukt', 'lauf_nebenprodukt'])
def test_erhaltener_projektort_und_grund_werden_gemeldet(projekt, monkeypatch, art):
    # Fund 6: Fehler und Nebenprodukte muessen auf die echte Werkstueck-Kopie zeigen.
    p, t = projekt['projekt'], projekt['ticket']
    vt.schreiben(p/'.gitignore', (p/'.gitignore').read_bytes()+b'dist/\n')
    if art == 'geheimnis':
        inhalt = 'b"ghp_"+b"A"*36'
    else:
        inhalt = 'b"x"*4097'
    vt.schreiben(t/'produkt.py', ('from pathlib import Path\n'
        'p=Path("dist"); p.mkdir(); (p/"gross.bin").write_bytes('+inhalt+')\n').encode())
    monkeypatch.chdir(p)
    if art == 'lauf_nebenprodukt':
        argv = v.LaufBefehl([sys.executable, str(t/'produkt.py')], [], t)
    else:
        argv = [sys.executable, str(t/'produkt.py'), '--workspace-root', str(p)]
        if art in ('fehler', 'geheimnis'):
            argv += ['--out-dir', str(p/'dist')]
    a = v.packen(argv, ticket_ordner=t)
    monkeypatch.setattr(v.w, 'DATEI_GRENZE', 4096)
    status = vt.ergebnis(projekt, a, monkeypatch)
    ergebnis = json.loads(v.w.lesen(projekt['server'], status['ref'], v.w.META+'/ergebnis.json'))
    code, _, stderr = v.uebernehmen(a)
    if isinstance(stderr, bytes):
        stderr = stderr.decode()
    assert code == (1 if art == 'fehler' else 3 if art == 'geheimnis' else 0)
    assert ergebnis['projekt']['kopie'] in stderr
    assert Path(ergebnis['projekt']['kopie']).is_dir()
    assert status['projekt_kopie'] == ergebnis['projekt']['kopie']
    if art in ('nebenprodukt', 'lauf_nebenprodukt'):
        assert '100 MiB' in stderr


def test_projekt_tail_enthaelt_keine_verteilerzeilen(tmp_path, monkeypatch):
    # Fund 13: kein zufaelliger Worker-Ort im Fehlerfingerabdruck.
    from tests import test_verteiler_lauf as tl
    g, _ = tl._graph_test(monkeypatch, tmp_path, (0, '', ''))
    ts = importlib.import_module('ticket_sitzung')
    kanon = importlib.import_module('verteiler')
    monkeypatch.setattr(ts, '_fremd_testbefehl', lambda *a: ([sys.executable, 'test.py'], None))
    monkeypatch.setattr(ts, '_fremd_zaehlbefehl', lambda *a: (None, None))
    monkeypatch.setattr(kanon, 'lauf_befehl', lambda cmd, *a, **kw: ['verteilt', *cmd])
    monkeypatch.setattr(kanon, 'lauf_vertreter', lambda cmd, **kw:
        subprocess.CompletedProcess(cmd, 1, 'FAIL app.test\nE Ursache\n',
            '\n'.join('[verteiler] Worker '+str(n) for n in range(10))))
    result = g._test_node_projekt({'set_id': 'test'}, tmp_path, 'head')
    # V7: Der unveraenderte Landungs-Vertrag haengt seinen Mangeltext an.
    # Auch mit dieser dritten echten Diagnose darf keine Verteilerzeile hinein.
    assert result['test_output_tail'] == ['FAIL app.test', 'E Ursache',
        'ABBRUCH: Projekt-Testlauf ist rot (Exit 1) - nicht gelandet.']
