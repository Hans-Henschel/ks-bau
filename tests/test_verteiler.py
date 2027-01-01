"""E1: echter Git-Transport in Wegwerf-Repos, kein echtes Modell/Netz.

V1-Abweichung: der Rundlauf braucht einen eigenstaendigen Worker-Prozess,
damit persistentes Wiederfinden, Zuweisung und Worker-Umgebung geprueft werden.
Alle Subprozesse haben Test-Schutz (60 s) und keine Terminal-Eingabe.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import threading

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import verteiler as v
from scripts import verteiler_worker as w
from tests._prozess import LEBT, TOT, griffe_bis_testende, halte

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echter Git-Transport und eigener Worker-Prozess sind das Pruefziel; keine Netz- oder Git-Attrappe',
    zustaendig='SYS-RECHNERFREI-01 E1 #5545',
)

ROOT = Path(__file__).resolve().parents[1]
ATTRAPPE = ROOT / 'tests/fixtures/verteiler_attrappe.py'
SCHUTZ_S = 60  # Nur Test-Haengerschutz, kein Pipeline-Limit.


@pytest.fixture(autouse=True)
def _griffe_zu():
    with griffe_bis_testende():
        yield


def git(wo, *args):
    p = subprocess.run(['git', '-C', str(wo), *args], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=SCHUTZ_S, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr.decode('utf-8', 'replace')
    return p.stdout.decode('utf-8').strip()


def schreiben(p, daten):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(daten)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'path', list(sys.path))
    for name in ('_verteiler_scan', '_verteiler_namen', '_verteiler_start', '_verteiler_start_hilfe'):
        monkeypatch.setitem(sys.modules, name, None)
    ticket = tmp_path / 'ticket'
    ticket.mkdir()
    git(ticket, 'init', '-q')
    git(ticket, 'config', 'user.name', 'Test')
    git(ticket, 'config', 'user.email', 'test@localhost')
    git(ticket, 'config', 'core.autocrlf', 'false')
    schreiben(ticket / '.gitignore', b'_runtime/\n')
    schreiben(ticket / 'config/verteiler.json', b'{"an":false}')
    schreiben(ticket / '.gitattributes', b'*.ps1 text eol=crlf\n')
    schreiben(ticket / 'offen.txt', b'vorher\n')
    schreiben(ticket / 'weg.txt', b'weg\n')
    # Ein winziger Adapter-Ersatz: nur die externe Modell-Grenze ist unecht.
    schreiben(ticket / 'adapter.py',
              b'import os, subprocess, sys\n'
              b'p = subprocess.run([sys.executable, os.environ["KS_FAKE_CLI"]], '
              b'input=open(sys.argv[2], "rb").read(), capture_output=True, '
              b'**({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))\n'
              b'sys.stdout.buffer.write(p.stdout); sys.stderr.buffer.write(p.stderr)\n'
              b'sys.exit(p.returncode)\n')
    schreiben(ticket / 'fake.py',
              b'import json, pathlib, sys\n'
              b'a=json.load(sys.stdin)\n'
              b'for p,d in a["dateien"].items():\n'
              b' q=pathlib.Path(p); q.parent.mkdir(parents=True, exist_ok=True)\n'
              b' if d is None: q.unlink()\n'
              b' else: q.write_bytes(d.encode())\n'
              b'print(json.dumps({"cwd": str(pathlib.Path.cwd())}))\n'
              b'print(a["stderr"], file=sys.stderr)\n')
    git(ticket, 'add', '.')
    git(ticket, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Testbasis')
    server = tmp_path / 'server.git'
    server.mkdir()
    git(server, 'init', '--bare', '-q')
    git(ticket, 'remote', 'add', 'origin', str(server))
    # Vertrauens-Klon klein, Scanner unveraendert. Kein Git-Aufruf im echten Repo.
    klon = tmp_path / 'worker-klon'
    for rel in ('scripts/secret_scan.py', 'scripts/papier_pfade.py',
                'scripts/start_hilfe.py', 'scripts/hooks/checks/secret.py',
                'scripts/hooks/deny_policy.json'):
        schreiben(klon / rel, (ROOT / rel).read_bytes())
    # Echte Warteschlange, nur Messquelle an der Hardware-Grenze ersetzt.
    queue = ('import sys\nsys.path.insert(0, ' + repr(str(ROOT / 'scripts')) + ')\n'
             'import startkoordination as sk\n'
             'freigeben = sk.freigeben\n'
             'def anfragen(*args, **kwargs):\n'
             ' return sk.anfragen(*args, **kwargs, schwelle=None, messer=lambda:0)\n')
    schreiben(klon / 'scripts/startkoordination.py', queue.encode())
    git(klon, 'init', '-q')
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'an': True, 'protokoll_ausgaben': ['docs/befunde/ausfaelle/'],
                                 'puls_abstand_s': 0.01, 'transport_server': str(server),
                                 'worker_klon': str(klon),
                                 'arbeitsordner': str(tmp_path / 'arbeit'),
                                 'nomad': {'adresse': 'http://127.0.0.1:4646',
                                           'ordner': str(tmp_path / 'nomad-nicht-eingerichtet')}}))
    monkeypatch.setenv('KS_VERTEILER_CONFIG', str(config))
    monkeypatch.setenv('KS_VERTEILER_LISTE', str(ATTRAPPE))
    monkeypatch.setenv('KS_VERTEILER_ATTRAPPE_DIR', str(tmp_path / 'liste'))
    monkeypatch.setenv('KS_START_DIR', str(tmp_path / 'queue'))
    monkeypatch.setenv('KS_TOR_TEXTFILE_DIR', str(tmp_path / 'export'))
    monkeypatch.setenv('KS_FAKE_CLI', str(ticket / 'fake.py'))
    monkeypatch.setenv('NOMAD_ALLOC_ID', 'test-alloc')
    monkeypatch.delenv('KS_WORKER_KLON', raising=False)
    monkeypatch.delenv('KS_WORKER_ARBEIT', raising=False)
    monkeypatch.delenv('KS_VERTEILER_WORKER', raising=False)
    monkeypatch.delenv('KS_START_KOORDINATION', raising=False)
    monkeypatch.delenv('KS_START_VORRANG', raising=False)
    monkeypatch.chdir(ticket)
    # Deadline am Kindprozess-Helfer, auch bei Aufrufen aus Produktcode.
    echt_run = subprocess.run

    def run(*args, **kwargs):
        kwargs.setdefault('timeout', SCHUTZ_S)
        return echt_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', run)
    return {'ticket': ticket, 'server': server, 'klon': klon, 'tmp': tmp_path, 'config': config}


def auftrag(welt, dateien=None, stderr='', name='prompt.json', *, extra=()):
    p = welt['ticket'] / '_runtime' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'dateien': {} if dateien is None else dateien, 'stderr': stderr}), encoding='utf-8')
    argv = [sys.executable, 'adapter.py', '--prompt-file', str(p), *extra]
    return argv, v.packen(argv, ticket_ordner=welt['ticket'])


class PollSchutz(BaseException):
    """Test-Ende, das ein breiter Produkt-except nicht verschlucken darf."""


def begrenzte_pause():
    aufrufe = 0

    def pause(_sekunden):
        nonlocal aufrufe
        aufrufe += 1
        if aufrufe > 3:
            raise PollSchutz('Worker wiederholt nach beendetem Schieben statt zu enden')
    return pause


def worker(welt, a, *, pause=None):
    w.git(welt['ticket'], 'push', '-q', str(welt['server']), a['eingabe'] + ':' + a['eingabe_ref'])
    angaben = dict(a, worker_klon=str(welt['klon']), arbeitsordner=str(welt['tmp'] / 'arbeit'),
                   status_datei=str(welt['tmp'] / 'status.json'))
    code = w.ausfuehren(angaben, pause=begrenzte_pause() if pause is None else pause)
    status = json.loads((welt['tmp'] / 'status.json').read_text())
    return code, status


def ergebnis(welt, a, monkeypatch):
    code, s = worker(welt, a)
    assert code == 0, s
    a['zuweisung'] = s['zuweisung']
    a['ergebnis_ref'] = s['ref']
    monkeypatch.setattr(v, 'lage', lambda _: dict(s, ablehnungen=[]))
    return s


@pytest.mark.parametrize('wert', [None, '', '  ', 7])
def test_ohne_transport_server_wird_nichts_geschoben(welt, monkeypatch, wert):
    argv, _ = auftrag(welt, {'offen.txt': 'privater offener Stand'})
    config = json.loads(welt['config'].read_text())
    config['transport_server'] = wert
    welt['config'].write_text(json.dumps(config))
    assert v.aktiv() is True, 'Fehlender Transport darf keinen oertlichen Lauf erlauben'
    def verboten(*_a, **_kw):
        pytest.fail('Packen vor Pruefung des Transportziels')
    monkeypatch.setattr(v, 'packen', verboten)
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 1 and not stdout
    assert 'verteiler_transport_fehlt' in stderr and 'privat' in stderr
    assert git(welt['server'], 'for-each-ref') == ''


@pytest.mark.parametrize('schritt', ['warten', 'einreichen'])
@pytest.mark.parametrize('datei', ['einstellung', 'worker'])
def test_fehlende_einstellung_beendet_warten(welt, monkeypatch, schritt, datei):
    from scripts import verteiler_nomad as n
    argv, a = auftrag(welt)
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    if datei == 'einstellung':
        monkeypatch.setenv('KS_VERTEILER_CONFIG', str(welt['tmp'] / 'fehlt.json'))
    else:
        monkeypatch.setattr(n, 'ROOT', welt['tmp'] / 'fehlende-steuerfassung')
        # Fehlende Worker-Quelle ist nur beim Einreichen relevant.
        if schritt == 'warten':
            with pytest.raises(n.NomadFehler):
                n.Liste({'adresse': 'http://127.0.0.1:1', 'ordner': str(welt['tmp'])}).einreichen(a['auftrag'], {})
            return
    def kein_retry(_):
        raise PollSchutz('Oertlicher Dateifehler darf nicht wiederholt werden')
    if schritt == 'warten':
        with pytest.raises(v.VerteilerFehler, match='auftragsliste_fehler'):
            v._lage_mit_wiederholung(a, None, pause=kein_retry)
    else:
        echt_liste = n.Liste
        if datei == 'einstellung':
            # Die Datei verschwindet erst an der Einreich-Grenze.
            monkeypatch.setenv('KS_VERTEILER_CONFIG', str(welt['config']))
            def liste():
                monkeypatch.setenv('KS_VERTEILER_CONFIG', str(welt['tmp'] / 'fehlt.json'))
                return echt_liste()
            monkeypatch.setattr(n, 'Liste', liste)
        monkeypatch.setattr(n, 'erreichbar', lambda: True)
        monkeypatch.setattr(v, 'lage', lambda _: {'zustand': 'unbekannt'})
        monkeypatch.setattr(v.time, 'sleep', kein_retry)
        code, stdout, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 1 and not stdout and 'auftragsliste_fehler' in stderr
        gespeichert = json.loads((welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')).read_text())
        assert gespeichert['zustand'] == 'einreichen_abgelehnt'
        assert not gespeichert.get('listen_aussetzer')


def test_leerraum_vor_transport_adresse(welt):
    config = json.loads(welt['config'].read_text())
    config['transport_server'] = '  https://attrappe:synthetisch@example.invalid/privat.git \t'
    welt['config'].write_text(json.dumps(config))
    _, a = auftrag(welt)
    assert a['server'] == 'https://example.invalid/privat.git'
    paket = w.lesen(welt['ticket'], a['eingabe'], w.META + '/auftrag.json').decode('utf-8')
    akte = (welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')).read_text()
    for text in (paket, akte):
        assert 'synthetisch' not in text and 'attrappe:' not in text


def test_altes_origin_main_wird_geprueft(welt):
    t = welt['ticket']
    head = git(t, 'rev-parse', 'HEAD')
    geheimnis = 'ghp_' + 'A' * 36  # ausschliesslich synthetischer Scanner-Fall
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', geheimnis)
    alt = git(t, 'rev-parse', 'HEAD')
    git(t, 'update-ref', 'refs/remotes/origin/main', alt)
    git(t, 'checkout', '-q', '--detach', head)
    argv, a = auftrag(welt)
    assert a['origin_main'] == alt and a['head'] == head
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 3 and not stdout
    assert stderr == 'Geheimnis-Treffer; Commit: ' + alt
    assert geheimnis not in stderr
    assert git(welt['server'], 'for-each-ref') == ''


def test_aussetzer_nach_fertig_verliert_ergebnis_nicht(welt, monkeypatch):
    _, a = auftrag(welt, {'offen.txt': 'fertig'})
    s = ergebnis(welt, a, monkeypatch)
    aufrufe = []
    def lage(_):
        aufrufe.append(1)
        if len(aufrufe) == 1:
            raise ConnectionResetError('unterbrochen')
        return s
    monkeypatch.setattr(v, 'lage', lage)
    code, _, stderr = v.uebernehmen(a, pause=begrenzte_pause())
    assert code == 0, stderr
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'fertig'
    assert len(aufrufe) == 2 and len(a['listen_aussetzer']) == 1


@pytest.mark.parametrize('angenommen', [True, False])
def test_verlorene_einreich_antwort_erzeugt_keinen_zweiten_auftrag(welt, monkeypatch, angenommen):
    argv, _ = auftrag(welt, {'offen.txt': 'fertig'})
    einreichen_original = v.einreichen
    kennungen = []
    def einreichen(kennung, angaben):
        kennungen.append(kennung)
        if len(kennungen) == 1:
            if angenommen:
                einreichen_original(kennung, angaben)
            raise ConnectionResetError('Antwort verloren')
        return einreichen_original(kennung, angaben)
    monkeypatch.setattr(v, 'einreichen', einreichen)
    code, _, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 0, stderr
    assert len(kennungen) == (1 if angenommen else 2) and len(set(kennungen)) == 1
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'fertig'
    assert len(list((welt['ticket'] / '_runtime/verteiler').glob('*.json'))) == 1


def test_gewoehnliches_wort_ist_kein_ziel(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t / '.git/info/exclude', b'build/\n')
    schreiben(t / 'build/beigabe.txt', b'bleibt hier')
    argv, _ = auftrag(welt)
    p = Path(argv[-1])
    daten = json.loads(p.read_text())
    daten['hinweis'] = 'build build "build/"'
    p.write_text(json.dumps(daten))
    git_original_ordner = w.git
    prozesse = []
    def git_naht(wo, *args, **kw):
        if 'ls-files' in args and '--' in args and args[-1] == 'build':
            prozesse.append(args)
        return git_original_ordner(wo, *args, **kw)
    monkeypatch.setattr(w, 'git', git_naht)
    a = v.packen(argv, ticket_ordner=t)
    paket = json.loads(w.lesen(t, a['eingabe'], w.META + '/auftrag.json'))
    assert 'build' not in paket['genannte_ziele']
    assert len(a['hinweise']) == 1
    assert len(prozesse) == 2, 'hoechstens zwei ls-files je verschiedenem Ordner'


def test_langes_wort_im_auftrag_stoert_packen_nicht(welt):
    argv, _ = auftrag(welt)
    p = Path(argv[-1])
    daten = json.loads(p.read_text())
    daten['hinweis'] = 'A' * 40000
    p.write_text(json.dumps(daten))
    a = v.packen(argv, ticket_ordner=welt['ticket'])
    assert a['eingabe'] and a['hinweise'] == []


def test_transport_server_getrennt_von_origin(welt):
    t = welt['ticket']
    origin = welt['tmp'] / 'origin.git'
    origin.mkdir()
    git(origin, 'init', '--bare', '-q')
    git(t, 'remote', 'set-url', 'origin', str(origin))
    head = git(t, 'rev-parse', 'HEAD')
    # main ist absichtlich kein Vorfahr des Tickets; Eingabe allein reicht nicht.
    schreiben(t / 'nur-main.txt', b'Main')
    git(t, 'add', '.')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Main voraus')
    main = git(t, 'rev-parse', 'HEAD')
    git(t, 'push', '-q', 'origin', 'HEAD:refs/heads/main')
    git(t, 'checkout', '-q', '--detach', head)
    fake = ('import json, pathlib, subprocess\n'
            'def g(*a):\n'
            ' return subprocess.check_output(["git", *a], '
            '**({"creationflags": subprocess.CREATE_NO_WINDOW} if __import__("os").name == "nt" else {})).decode().strip()\n'
            'pathlib.Path("pruefung.json").write_text(json.dumps({'
            '"origin":g("remote","get-url","origin"), '
            '"main":g("rev-parse","refs/remotes/origin/main"),'
            '"head":g("rev-parse","HEAD"),"index":g("write-tree")}))\n')
    schreiben(t / 'fake.py', fake.encode())
    argv, _ = auftrag(welt)
    code, _, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 0, stderr
    pruefung = json.loads((t / 'pruefung.json').read_text())
    assert pruefung == {'origin': str(origin), 'main': main, 'head': head,
                        'index': git(t, 'rev-parse', head + '^{tree}')}
    assert git(origin, 'for-each-ref', '--format=%(refname)') == 'refs/heads/main'
    refs = git(welt['server'], 'for-each-ref', '--format=%(refname)').splitlines()
    assert any(r.endswith('/main') for r in refs)
    assert any(r.endswith('/eingabe') for r in refs)


@pytest.mark.parametrize('feld', ['nachricht', 'author', 'committer'])
def test_geheimnis_in_commit_nachricht_sperrt(welt, feld, monkeypatch):
    t = welt['ticket']
    # Ausschliesslich synthetisches Scanner-Testmaterial.
    geheimnis = 'ghp_' + 'A' * 36
    args = ['-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm',
            geheimnis if feld == 'nachricht' else 'Text']
    with monkeypatch.context() as commit_umgebung:
        commit_umgebung.setenv('GIT_AUTHOR_NAME', geheimnis if feld == 'author' else 'Test')
        commit_umgebung.setenv('GIT_AUTHOR_EMAIL', 'test@example.invalid')
        commit_umgebung.setenv('GIT_COMMITTER_NAME', geheimnis if feld == 'committer' else 'Test')
        commit_umgebung.setenv('GIT_COMMITTER_EMAIL', 'test@example.invalid')
        git(t, *args)
    sha = git(t, 'rev-parse', 'HEAD')
    argv, _ = auftrag(welt)
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 3 and not stdout
    assert stderr == 'Geheimnis-Treffer; Commit: ' + sha
    assert geheimnis not in stderr
    assert git(welt['server'], 'for-each-ref') == ''


def test_unverwandter_server_holt_keine_fremde_historie(welt, monkeypatch):
    t = welt['ticket']
    origin = welt['tmp'] / 'origin.git'
    origin.mkdir()
    git(origin, 'init', '--bare', '-q')
    git(t, 'remote', 'set-url', 'origin', str(origin))
    git(t, 'push', '-q', 'origin', 'HEAD:refs/heads/main')
    fremd = welt['tmp'] / 'fremd'
    fremd.mkdir()
    git(fremd, 'init', '-q')
    git(fremd, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', 'Fremder Baum')
    sha = git(fremd, 'rev-parse', 'HEAD')
    git(fremd, 'push', '-q', str(welt['server']), 'HEAD:refs/heads/main')
    git(welt['server'], 'symbolic-ref', 'HEAD', 'refs/heads/main')
    _, a = auftrag(welt)
    git_original_historie = w.git
    def naht(wo, *args, **kw):
        assert not (args[0] == 'fetch' and str(welt['server']) in args), 'Fremde Historie geholt'
        return git_original_historie(wo, *args, **kw)
    monkeypatch.setattr(w, 'git', naht)
    v._oertliche_commits_pruefen(a)
    with pytest.raises(w.TransportFehler):
        w.git(t, 'cat-file', '-e', sha)


def _zwei_gleichzeitig(monkeypatch, ist_schritt, erster, zweiter):
    """Haelt den ersten Vertreter im Schritt fest, bis der zweite wartet oder eindringt."""
    adapter_puls = v.adapter_puls
    drin, weiter = threading.Event(), threading.Event()
    eindringlinge, echt_git, echt_puls = [], w.git, adapter_puls.schreibe_puls

    def naht(wo, *args, **kwargs):
        if ist_schritt(args):
            if not drin.is_set():
                drin.set()
                assert weiter.wait(SCHUTZ_S), 'Zweiter Vertreter kam nie an'
            elif not weiter.is_set():
                eindringlinge.append(args[0])
                weiter.set()
        return echt_git(wo, *args, **kwargs)

    def puls(pfad, daten):
        echt_puls(pfad, daten)
        weiter.set()  # Lebenszeichen des Wartenden.

    monkeypatch.setattr(w, 'git', naht)
    monkeypatch.setattr(adapter_puls, 'schreibe_puls', puls)
    with ThreadPoolExecutor(max_workers=2) as pool:
        eins = pool.submit(erster)
        assert drin.wait(SCHUTZ_S)
        zwei = pool.submit(zweiter)
        ergebnisse = eins.result(SCHUTZ_S), zwei.result(SCHUTZ_S)
    assert not eindringlinge, 'Zweiter Vertreter lief ueberlappend: ' + str(eindringlinge)
    return ergebnisse


def test_gleichzeitige_auftraege_holen_origin_ohne_stoerung(welt, monkeypatch):
    t = welt['ticket']
    origin = welt['tmp'] / 'origin.git'
    fremd = welt['tmp'] / 'fremd'
    git(welt['tmp'], 'clone', '-q', '--bare', str(t), str(origin))
    git(welt['tmp'], 'clone', '-q', str(origin), str(fremd))
    git(fremd, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', 'Neue Spitze')
    git(fremd, 'push', '-q', 'origin', 'HEAD')
    git(t, 'remote', 'set-url', 'origin', str(origin))
    # Arbeitsbaeume teilen die Git-Ablage und damit die Sperre.
    baum = welt['tmp'] / 'baum'
    git(t, 'worktree', 'add', '-q', '--detach', str(baum))
    _, a = auftrag(welt)
    echt_git, geholt = w.git, []

    def zaehlen(wo, *args, **kwargs):
        if args[0] == 'fetch':
            geholt.append(args)
        return echt_git(wo, *args, **kwargs)

    monkeypatch.setattr(w, 'git', zaehlen)
    puls = welt['tmp'] / 'puls.json'
    _zwei_gleichzeitig(
        monkeypatch, lambda args: args[0] in ('cat-file', 'fetch', 'rev-list'),
        lambda: v._oertliche_commits_pruefen(a),
        lambda: v._oertliche_commits_pruefen(dict(a, ticket_ordner=str(baum)), puls))
    assert len(geholt) == 1, 'Nur der erste holt'
    assert puls.exists()


def test_gleichzeitiges_packen_schreibt_nacheinander(welt, monkeypatch):
    argv, _ = auftrag(welt)
    schreiben(welt['ticket'] / 'offen.txt', b'neuer Stand\n')
    puls = welt['tmp'] / 'puls.json'
    a, b = _zwei_gleichzeitig(
        monkeypatch, lambda args: 'add' in args or args[0] == 'commit-tree',
        lambda: v.packen(argv, ticket_ordner=welt['ticket']),
        lambda: v.packen(argv, ticket_ordner=welt['ticket'], puls_datei=puls))
    assert a['fingerabdruck'] == b['fingerabdruck']
    assert puls.exists()


@pytest.mark.parametrize('schreibweise', ['absolut', 'relativ'])
def test_genannter_ignorierter_ordner_wird_gemeldet(welt, capsys, schreibweise):
    t = welt['ticket']
    schreiben(t / '.git/info/exclude', b'beigaben/\n')
    ordner = t / 'beigaben'
    schreiben(ordner / 'daten.txt', b'Nicht mitnehmen')
    argv, _ = auftrag(welt)
    p = Path(argv[-1])
    daten = json.loads(p.read_text())
    daten['hinweis'] = 'Lies "' + (ordner.as_posix() if schreibweise == 'absolut' else 'beigaben/') + '".'
    p.write_text(json.dumps(daten))
    a = v.packen(argv, ticket_ordner=t)
    aus = capsys.readouterr().err
    assert ordner.as_posix() in aus and 'ignorierter Ordner' in aus
    assert len(a['hinweise']) == 1 and ordner.as_posix() in a['hinweise'][0]
    akte = json.loads((t / '_runtime/verteiler' / (a['auftrag'] + '.json')).read_text())
    assert akte['hinweise'] == a['hinweise']
    assert 'beigaben/daten.txt' not in git(t, 'ls-tree', '-r', '--name-only', a['eingabe']).splitlines()


@pytest.mark.parametrize('versioniert', [True, False])
def test_ordner_mit_versionierten_dateien_ohne_hinweis(welt, capsys, versioniert):
    t = welt['ticket']
    schreiben(t / '.git/info/exclude', b'beigaben/__pycache__/\n')
    schreiben(t / 'beigaben/regel.md', b'Mitreisender Inhalt\n')
    if versioniert:
        git(t, 'add', 'beigaben/regel.md')
    schreiben(t / 'beigaben/__pycache__/regel.pyc', b'Ignoriertes Beiwerk')
    argv, _ = auftrag(welt)
    p = Path(argv[-1])
    daten = json.loads(p.read_text())
    daten['hinweis'] = 'Lies "beigaben/".'
    p.write_text(json.dumps(daten))
    capsys.readouterr()
    a = v.packen(argv, ticket_ordner=t)
    assert 'ignorierter Ordner' not in capsys.readouterr().err
    assert a['hinweise'] == []
    baum = git(t, 'ls-tree', '-r', '--name-only', a['eingabe']).splitlines()
    assert 'beigaben/regel.md' in baum
    assert 'beigaben/__pycache__/regel.pyc' not in baum


@pytest.mark.parametrize('erste', [False, True])
@pytest.mark.parametrize('fehler', ['netz', 'http403', 'http503', 'wert'])
def test_lage_aussetzer_beendet_warten_nicht(welt, monkeypatch, erste, fehler):
    from urllib.error import HTTPError
    t = welt['ticket']
    argv, a = auftrag(welt, {'offen.txt': 'fertig'})
    s = ergebnis(welt, a, monkeypatch)
    echt_lage = v.lage
    aufrufe = []
    def lage(kennung):
        aufrufe.append(kennung)
        if len(aufrufe) == 1:
            if fehler.startswith('http'):
                raise HTTPError('https://example.invalid/', int(fehler[4:]), 'Fehler', {}, None)
            if fehler == 'wert':
                raise ValueError('Kein Verbindungsfehler')
            raise ConnectionResetError('Verbindung weg')
        return echt_lage(kennung)
    monkeypatch.setattr(v, 'lage', lage)
    puls = welt['tmp'] / 'puls.json'
    if fehler in ('http403', 'wert'):
        if erste:
            code, _, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=puls)
            assert code == 1
            assert ('Status 403' if fehler == 'http403' else 'ValueError') in stderr
        else:
            with pytest.raises(v.VerteilerFehler if fehler == 'http403' else ValueError,
                               match='Status 403' if fehler == 'http403' else 'Verbindungsfehler'):
                v.warten(a['auftrag'], ticket_ordner=t, puls_datei=puls, pause=begrenzte_pause())
        assert len(aufrufe) == 1
        return
    if erste:
        code, _, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=puls)
        assert code == 0, stderr
        assert (t / 'offen.txt').read_bytes() == b'fertig'
    else:
        fertig = v.warten(a['auftrag'], ticket_ordner=t, puls_datei=puls, pause=begrenzte_pause())
        assert fertig['ergebnis_ref'] == s['ref']
    akte = json.loads((t / '_runtime/verteiler' / (a['auftrag'] + '.json')).read_text())
    assert len(akte['listen_aussetzer']) == 1
    assert 'wiederholt' in json.loads(puls.read_text())['text']
    assert len(aufrufe) >= 2


def test_neustart_nach_abgeliefertem_ergebnis_baut_nicht_neu(welt, monkeypatch):
    _, a = auftrag(welt, {'offen.txt': 'fertiges Ergebnis'})
    echt_run = subprocess.run
    modell_starts = []

    def lauf(argv, **kwargs):
        if argv[0] != 'git':
            modell_starts.append(tuple(argv))
        return echt_run(argv, **kwargs)

    monkeypatch.setattr(subprocess, 'run', lauf)
    code, status = worker(welt, a)
    assert code == 0 and status['zustand'] == 'fertig'
    ref = status['ref']
    vorher = git(welt['server'], 'rev-parse', ref)
    assert len(modell_starts) == 1
    kopien = set((welt['tmp'] / 'arbeit').iterdir())
    echt_modul = w.modul
    platz_anfragen = []

    def modul(klon, name, relativ):
        m = echt_modul(klon, name, relativ)
        if relativ == 'scripts/startkoordination.py':
            echt_anfragen = m.anfragen

            def anfragen(*args, **kwargs):
                platz_anfragen.append(args)
                return echt_anfragen(*args, **kwargs)

            m.anfragen = anfragen
        return m

    monkeypatch.setattr(w, 'modul', modul)
    code, status = worker(welt, a)
    assert len(modell_starts) == 1, 'Gleiche Zuweisung darf das Modell nicht neu starten'
    assert platz_anfragen == []
    assert code == 0 and status['zustand'] == 'fertig'
    assert status['grund'] == 'Ergebnis war schon abgeliefert'
    assert status['ref'] == ref and status['zuweisung'] == 'test-alloc'
    assert len(modell_starts) == 1
    assert git(welt['server'], 'rev-parse', ref) == vorher
    assert set((welt['tmp'] / 'arbeit').iterdir()) == kopien


def test_abgeliefertes_ergebnis_trotz_statusfehler(welt, monkeypatch, capsys):
    _, a = auftrag(welt, {'offen.txt': 'fertiges Ergebnis'})
    code, status = worker(welt, a)
    assert code == 0
    ref = status['ref']
    vorher = git(welt['server'], 'rev-parse', ref)
    echt_run = subprocess.run

    def lauf(argv, **kwargs):
        assert argv[0] == 'git', 'Abgeliefertes Ergebnis darf keinen Modellstart ausloesen'
        return echt_run(argv, **kwargs)

    def statusfehler(*args, **kwargs):
        raise PermissionError('synthetischer Fremdtext')

    monkeypatch.setattr(subprocess, 'run', lauf)
    monkeypatch.setattr(w, '_status', statusfehler)
    capsys.readouterr()
    code, _ = worker(welt, a)
    assert code == 0, 'Statusmedium darf einen belegten Ergebnis-Ref nicht entwerten'
    aus = capsys.readouterr()
    assert 'Endstatus nicht schreibbar' in aus.err
    assert 'synthetischer Fremdtext' not in aus.out + aus.err
    assert git(welt['server'], 'rev-parse', ref) == vorher


def test_worker_orte_gelangen_nicht_zum_modell(welt, monkeypatch):
    schreiben(welt['ticket'] / 'fake.py',
              b'import json, os, pathlib\n'
              b'pathlib.Path("umgebung.json").write_text(json.dumps({k: os.environ[k] '
              b'for k in ("KS_WORKER_KLON", "KS_WORKER_ARBEIT", "KS_VERTEILER_WORKER") if k in os.environ}))\n')
    _, a = auftrag(welt)
    monkeypatch.setenv('KS_WORKER_KLON', str(welt['klon']))
    monkeypatch.setenv('KS_WORKER_ARBEIT', str(welt['tmp'] / 'arbeit'))
    w.git(welt['ticket'], 'push', '-q', str(welt['server']), a['eingabe'] + ':' + a['eingabe_ref'])
    angaben = dict(a, worker_klon='nicht-benutzt', arbeitsordner='nicht-benutzt',
                   status_datei=str(welt['tmp'] / 'nicht-benutzt.json'))
    assert w.ausfuehren(angaben, pause=begrenzte_pause()) == 0
    status = json.loads((welt['tmp'] / 'arbeit/status' / (a['auftrag'] + '.json')).read_text())
    ref = w.holen(welt['ticket'], a['server'], status['ref'])
    umgebung = json.loads(w.lesen(welt['ticket'], ref, 'umgebung.json'))
    assert umgebung == {'KS_VERTEILER_WORKER': '1'}
    assert os.environ['KS_WORKER_KLON'] == str(welt['klon']), 'Nur Kindumgebung bereinigen'
    assert os.environ['KS_WORKER_ARBEIT'] == str(welt['tmp'] / 'arbeit')


def test_fremder_ergebnis_ref_endet_statt_endlos(welt, monkeypatch):
    t = welt['ticket']
    _, a = auftrag(welt, {'offen.txt': 'fertiges Ergebnis'})
    ref = 'refs/ks-auftrag/' + a['auftrag'] + '/test-alloc'
    head = git(t, 'rev-parse', 'HEAD')
    echt_run = subprocess.run

    def lauf(argv, **kwargs):
        # Der konkurrierende Ref entsteht erst waehrend des Modell-Laufs.
        if argv[0] != 'git':
            git(t, 'push', '-q', str(welt['server']), head + ':' + ref)
        return echt_run(argv, **kwargs)

    monkeypatch.setattr(subprocess, 'run', lauf)
    code, status = worker(welt, a)
    assert code == 0 and status['zustand'] == 'eigener_fehler'
    assert 'ergebnis_ref_belegt' in status['grund']
    assert (Path(status['kopie']) / 'offen.txt').read_bytes() == b'fertiges Ergebnis'
    assert git(welt['server'], 'rev-parse', ref) == head


def test_commit_pruefung_mit_vielen_refs(welt, monkeypatch):
    t = welt['ticket']
    head = git(t, 'rev-parse', 'HEAD')
    tips = {f'{i:040x}' for i in range(1, 4601)}
    lokal = set(sorted(tips)[:2300])
    prozesse = []
    echt_git = w.git
    # Git-Server-/Objektgrenze: tausende echte Commits aufzubauen waere genau
    # der zu vermeidende Prozessaufwand. Der Geheimnis-Rundlauf bleibt echt.
    def git_naht(wo, *args, **kwargs):
        prozesse.append((args, kwargs.get('eingabe')))
        assert sum(len(str(a)) + 1 for a in args) < 32767
        if args[0] in ('remote', 'for-each-ref', 'rev-parse'):  # rev-parse: Ort der Ablage-Sperre.
            return echt_git(wo, *args, **kwargs)
        if args[0] == 'ls-remote':
            return ''.join(f'{sha} refs/heads/r{i}\n{sha} refs/tags/t{i}\n'
                           for i, sha in enumerate(sorted(tips))).encode()
        if args[0] == 'cat-file':
            assert args[1] == '--batch-check', 'Kein Git-Prozess je Verweis'
            eingabe = kwargs['eingabe'].decode().splitlines()
            assert len(eingabe) == len(tips) and set(eingabe) == tips
            return ''.join(sha + (' commit 100\n' if sha in lokal else ' missing\n')
                           for sha in eingabe).encode()
        assert args == ('rev-list', '--stdin')
        revisionen = kwargs['eingabe'].decode().splitlines()
        assert revisionen[0] == head
        assert set(revisionen[1:]) == {'^' + sha for sha in lokal}
        return b''
    monkeypatch.setattr(w, 'git', git_naht)
    v._oertliche_commits_pruefen({'ticket_ordner': str(t), 'server': str(welt['server']), 'head': head, 'origin_main': None})
    gross = len(prozesse)
    prozesse.clear()
    tips = set(sorted(tips)[:4])
    lokal = set(tips)
    v._oertliche_commits_pruefen({'ticket_ordner': str(t), 'server': str(welt['server']), 'head': head, 'origin_main': None})
    assert gross == len(prozesse), 'Prozesszahl darf nicht mit der Ref-Zahl wachsen'


@pytest.mark.parametrize('wurzel', ['C:/a/T', 'C:\\a\\T'])
def test_pfad_vor_satzzeichen_und_andere_grossschreibung(wurzel):
    # Windows-Pfade sind auch auf POSIX-Testhosts dieselben Transportdaten.
    text = wurzel.lower() + '. ' + wurzel.swapcase() + '! ' + wurzel + '.worktrees'
    ziel = 'D:/kopie' if '/' in wurzel else 'D:\\kopie'
    assert w.ersetzen(text, {wurzel: 'D:/kopie'}) == ziel + '. ' + ziel + '! ' + wurzel + '.worktrees'


def test_relative_pfade_und_ordnerziele_im_auftrag(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t / '_runtime/eingaben/mit leer.txt', b'Quelle')
    schreiben(t / '_runtime/berichte/alt.txt', b'Alt')
    argv, _ = auftrag(welt, {'_runtime/berichte/neu.txt': 'Bericht'})
    p = Path(argv[-1])
    daten = json.loads(p.read_text())
    daten['hinweis'] = 'Lies "_runtime/eingaben/mit leer.txt:12". Schreibe in `_runtime/berichte/`.'
    p.write_text(json.dumps(daten))
    a = v.packen(argv, ticket_ordner=t)
    assert w.lesen(t, a['eingabe'], '_runtime/eingaben/mit leer.txt') == b'Quelle'
    assert w.lesen(t, a['eingabe'], '_runtime/berichte/alt.txt') == b'Alt'
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert (t / '_runtime/berichte/neu.txt').read_bytes() == b'Bericht'


@pytest.mark.parametrize('defekt', ['Pfad', 'JSON', 'Auftrag', 'Arbeitsort', 'Text'])
def test_dauerhafter_fehler_vor_dem_lauf_endet(welt, monkeypatch, defekt):
    _, a = auftrag(welt)
    echt = w.lesen
    def kaputtes_paket(wo, ref, p):
        roh = echt(wo, ref, p)
        if p == w.META + '/auftrag.json':
            if defekt == 'JSON':
                return b'{ungueltig'
            if defekt == 'Auftrag':
                raise w.TransportFehler('Auftrag im Paket unlesbar')
            paket = json.loads(roh)
            if defekt == 'Arbeitsort':
                paket['arbeits_rel'] = '../fremd'
            else:
                paket['texte'] = ['../fremd.txt' if defekt == 'Pfad' else '_runtime/fehlt.txt']
            return json.dumps(paket).encode()
        return roh
    monkeypatch.setattr(w, 'lesen', kaputtes_paket)
    code, status = worker(welt, a)
    assert code == 0, status
    assert status['zustand'] == 'fertig'
    meldung = json.loads(echt(welt['ticket'], w.holen(welt['ticket'], str(welt['server']), status['ref']), w.META + '/ergebnis.json'))
    assert meldung['exit_code'] != 0
    assert 'Unbrauchbares Paket' in meldung['grund']
    assert {'Pfad': 'Pfad', 'JSON': 'JSONDecodeError', 'Auftrag': 'unlesbar',
            'Arbeitsort': 'Pfad', 'Text': 'FileNotFoundError'}[defekt] in meldung['grund']


def test_holen_wird_bei_netzfehler_wiederholt(welt, monkeypatch, capsys):
    _, a = auftrag(welt, {'offen.txt': 'Worker'})
    s = ergebnis(welt, a, monkeypatch)
    echt = w.git
    zaehler = {'ls-remote': 0, 'fetch': 0}
    def netz(wo, *args, **kwargs):
        if args[0] in zaehler:
            zaehler[args[0]] += 1
            if zaehler[args[0]] == 1:
                raise w.TransportFehler('Git-Schritt fehlgeschlagen: ' + args[0])
        return echt(wo, *args, **kwargs)
    monkeypatch.setattr(w, 'git', netz)
    puls = welt['tmp'] / 'retry-puls.json'
    a = v.warten(a['auftrag'], ticket_ordner=welt['ticket'], puls_datei=puls, pause=begrenzte_pause())
    assert puls.is_file(), 'Netz-Wiederholung braucht ein Lebenszeichen'
    assert v.uebernehmen(a, pause=begrenzte_pause())[0] == 0
    assert zaehler == {'ls-remote': 2, 'fetch': 2}
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'Worker'
    assert s['ref'] == a['ergebnis_ref']
    assert 'wiederhol' in capsys.readouterr().err


def test_unterordner_als_arbeitsort_packt_keinen_bestand(welt):
    t = welt['ticket']
    schreiben(t / 'unter/.gitignore', b'versteckt/\n')
    schreiben(t / 'unter/versteckt/nicht-mit.txt', b'nicht mitnehmen')
    git(t, 'add', 'unter/.gitignore')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Unterordner')
    argv, _ = auftrag(welt)
    a = v.packen(argv + ['--workspace-root', str(t / 'unter'), '--control-root', str(t / 'unter')], ticket_ordner=t)
    assert 'unter/versteckt/nicht-mit.txt' not in a['summen']
    assert not git(t, 'ls-tree', '-r', a['eingabe'], '--', 'unter/versteckt')
    schreiben(t / '_runtime/papiere/mit.txt', b'mitnehmen')
    a = v.packen(argv + ['--workspace-root', str(t / '_runtime/papiere')], ticket_ordner=t)
    assert w.lesen(t, a['eingabe'], '_runtime/papiere/mit.txt') == b'mitnehmen'


@pytest.mark.parametrize('crlf', [False, True])
def test_vorgemerkt_und_zurueckgesetzt_laesst_sich_packen(welt, crlf):
    t = welt['ticket']
    git(t, 'config', 'core.autocrlf', 'true' if crlf else 'false')
    zurueck = b'vorher\r\n' if crlf else b'vorher\n'
    schreiben(t / 'offen.txt', b'vorgemerkt\n')
    git(t, 'add', 'offen.txt')
    schreiben(t / 'offen.txt', zurueck)
    vorher = (t / '.git/index').read_bytes(), git(t, 'rev-parse', 'HEAD')
    _, a = auftrag(welt)
    assert w.lesen(t, a['eingabe'], 'offen.txt') == b'vorher\n'
    assert vorher == ((t / '.git/index').read_bytes(), git(t, 'rev-parse', 'HEAD'))
    assert (t / 'offen.txt').read_bytes() == zurueck


@pytest.mark.parametrize('stelle', ['packen', 'worker'])
def test_aenderung_in_derselben_sekunde_reist_mit(welt, monkeypatch, stelle):
    t = welt['ticket']
    sekunde = 1_700_000_000  # Fest, ganzzahlig; keine Wartezeit/Uhr-Abhaengigkeit.
    hin, zurueck = b'offen!\n', b'gebaut\n'

    def stempeln(p):
        os.utime(p, (sekunde, sekunde))
        assert p.stat().st_mtime_ns == sekunde * 1_000_000_000

    def stat_regeln(wo):
        # Die Falle unabhaengig von ctime und Subsekunden sichtbar machen.
        git(wo, 'config', 'core.trustctime', 'false')
        git(wo, 'config', 'core.checkstat', 'minimal')

    stat_regeln(t)
    datei, index = t / 'offen.txt', t / '.git/index'
    if stelle == 'packen':
        stempeln(datei)
        git(t, 'add', 'offen.txt')
        stempeln(index)
    schreiben(datei, hin)
    stempeln(datei)
    index_vorher = index.read_bytes(), index.stat().st_mtime_ns
    _, a = auftrag(welt, {'offen.txt': zurueck.decode()})
    assert w.lesen(t, a['eingabe'], 'offen.txt') == hin
    assert (index.read_bytes(), index.stat().st_mtime_ns) == index_vorher

    echt_git, echt_baum, echt_run = w.git, w.index_baum, subprocess.run
    gesehen = []

    def git_naht(wo, *args, **kwargs):
        out = echt_git(wo, *args, **kwargs)
        if args[:3] == ('reset', '-q', '--mixed'):
            # Worker-Checkout: Index kennt HEAD, Platte die offene Eingabe.
            # Gleiche Statdaten wie vor der Aenderung, aber andere Roh-Bytes.
            stat_regeln(wo)
            p = Path(wo) / 'offen.txt'
            assert p.read_bytes() == hin
            schreiben(p, b'vorher\n')
            stempeln(p)
            echt_git(wo, 'add', 'offen.txt')
            stempeln(Path(wo) / '.git/index')
            schreiben(p, hin)
            stempeln(p)
        return out

    def baum_naht(wo, env, ausgelassen=(), *, pflicht=()):
        baum = echt_baum(wo, env, ausgelassen, pflicht=pflicht)
        gesehen.append(w.lesen(wo, baum, 'offen.txt'))
        if len(gesehen) == 1:
            assert gesehen[-1] == hin, 'Worker-Basis verliert die offene Eingabe'
            # Derselbe private Index bleibt ueber den Modell-Lauf bestehen.
            stempeln(Path(env['GIT_INDEX_FILE']))
        return baum

    def modell_naht(argv, **kwargs):
        out = echt_run(argv, **kwargs)
        if argv[0] != 'git':
            p = Path(kwargs['cwd']) / 'offen.txt'
            assert p.read_bytes() == zurueck
            stempeln(p)
        return out

    monkeypatch.setattr(w, 'git', git_naht)
    monkeypatch.setattr(w, 'index_baum', baum_naht)
    monkeypatch.setattr(subprocess, 'run', modell_naht)
    ergebnis(welt, a, monkeypatch)
    assert gesehen == [hin, zurueck]
    assert v.uebernehmen(a)[0] == 0
    assert datei.read_bytes() == zurueck
    assert (index.read_bytes(), index.stat().st_mtime_ns) == index_vorher


def test_unveraenderte_dateien_werden_nicht_gelesen(welt, monkeypatch):
    t = welt['ticket']
    for nr in range(24):
        schreiben(t / f'bestand/{nr}.txt', b'sauber\n')
    git(t, 'add', 'bestand')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Bestand')
    original = Path.read_bytes
    gelesen = []

    def lesen(p):
        if 'bestand' in p.parts:
            gelesen.append(str(p))
        return original(p)

    monkeypatch.setattr(Path, 'read_bytes', lesen)
    _, a = auftrag(welt, {'offen.txt': 'Worker'})
    assert gelesen == [], 'Packen liest saubere Dateien einzeln'
    ergebnis(welt, a, monkeypatch)
    assert gelesen == [], 'Worker liest saubere Dateien einzeln'
    assert v.uebernehmen(a)[0] == 0
    assert (t / 'offen.txt').read_bytes() == b'Worker'


def test_aenderung_am_unveraenderten_bestand_ist_konflikt(welt, monkeypatch):
    t = welt['ticket']
    git(t, 'config', 'core.autocrlf', 'true')
    (t / 'offen.txt').unlink()
    git(t, 'checkout', '--', 'offen.txt')
    _, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    # V7: Auftrag entfernt nur die Vorgabe einer inneren Darstellung;
    # Konflikt, Nicht-Schreiben, Loeschung und CRLF bleiben unten geprueft.
    ergebnis(welt, a, monkeypatch)
    schreiben(t / 'offen.txt', b'parallel\r\n')
    with pytest.raises(v.VerteilerFehler, match='Konflikt'):
        v.uebernehmen(a)
    assert (t / 'offen.txt').read_bytes() == b'parallel\r\n'
    assert not (t / 'zusatz.txt').exists()
    assert git(welt['server'], 'show-ref', a['ergebnis_ref'])
    (t / 'offen.txt').unlink()
    with pytest.raises(v.VerteilerFehler, match='Konflikt'):
        v.uebernehmen(a)
    assert not (t / 'zusatz.txt').exists()
    schreiben(t / 'offen.txt', b'vorher\r\n')
    assert v.uebernehmen(a)[0] == 0, 'Unveraenderte CRLF-Datei ist kein Konflikt'
    assert (t / 'offen.txt').read_bytes() == b'Worker'


def test_packen_laesst_ticket_unberuehrt(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t / 'offen.txt', b'offen\r\n')
    vor = (git(t, 'rev-parse', 'HEAD'), (t / '.git/index').read_bytes(), (t / 'offen.txt').read_bytes())
    auftrag(welt)
    assert vor == (git(t, 'rev-parse', 'HEAD'), (t / '.git/index').read_bytes(), (t / 'offen.txt').read_bytes())
    monkeypatch.setattr(w, 'git', lambda *a, **k: pytest.fail('aktiv darf kein Git starten'))
    env = {'KS_VERTEILER_CONFIG': str(welt['config'])}
    assert v.aktiv(env)
    assert not v.aktiv(dict(env, KS_VERTEILER_WORKER='1'))


def test_packen_ignoriert_fremde_git_umgebung(welt, monkeypatch):
    t = welt['ticket']
    fremd = welt['tmp'] / 'fremd'
    fremd.mkdir()
    git(fremd, 'init', '-q')
    git(fremd, 'config', 'user.name', 'Test')
    git(fremd, 'config', 'user.email', 'test@localhost')
    schreiben(fremd / 'fremd.txt', b'fremde Basis\n')
    git(fremd, 'add', '.')
    git(fremd, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Fremde Basis')
    schreiben(fremd / 'fremd.txt', b'fremde Aenderung\n')
    schreiben(t / 'offen.txt', b'vorgemerkt\n')
    git(t, 'add', 'offen.txt')
    schreiben(t / 'offen.txt', b'offen\r\n')
    (t / 'weg.txt').unlink()
    schreiben(t / 'neu.txt', b'neu\n')
    indexe = [t / '.git/index', fremd / '.git/index']
    vorher = [p.read_bytes() for p in indexe]
    head = w.textgit(t, 'rev-parse', 'HEAD')
    fremd_head = w.textgit(fremd, 'rev-parse', 'HEAD')
    with monkeypatch.context() as env:
        env.setenv('GIT_DIR', str(fremd / '.git'))
        env.setenv('GIT_WORK_TREE', str(fremd))
        env.setenv('GIT_INDEX_FILE', str(indexe[1]))
        _, a = auftrag(welt)
        delta = w.unterschied(t, head, a['eingabe'])
        assert delta == {'offen.txt', 'weg.txt', 'neu.txt', w.META + '/auftrag.json', *a['texte']}
        assert w.lesen(t, a['eingabe'], 'offen.txt') == b'offen\r\n'
        assert w.lesen(t, a['eingabe'], 'neu.txt') == b'neu\n'
        assert not w.git(t, 'ls-tree', a['eingabe'], '--', 'weg.txt')
        assert w.lesen(t, a['eingabe'], a['texte'][0]) == (t / a['texte'][0]).read_bytes()
        assert w.textgit(t, 'rev-parse', 'HEAD') == head
        assert w.textgit(fremd, 'rev-parse', 'HEAD') == fremd_head
        assert [p.read_bytes() for p in indexe] == vorher
    assert (t / 'offen.txt').read_bytes() == b'offen\r\n'
    assert (t / 'neu.txt').read_bytes() == b'neu\n'
    assert not (t / 'weg.txt').exists()
    assert (fremd / 'fremd.txt').read_bytes() == b'fremde Aenderung\n'


@pytest.mark.parametrize('gesperrt', [False, True])
def test_packen_frischt_den_echten_index_nicht_auf(welt, gesperrt):
    t = welt['ticket']
    datei = t / 'offen.txt'
    stat = datei.stat()
    # Gleiche Bytes, andere Statdaten: diff will sonst den Index auffrischen.
    os.utime(datei, ns=(stat.st_atime_ns, stat.st_mtime_ns - 10_000_000_000))
    index = t / '.git/index'
    sperre = t / '.git/index.lock'
    vorher = index.read_bytes()
    if gesperrt:
        schreiben(sperre, b'fremde Sperre\n')
    auftrag(welt)
    assert index.read_bytes() == vorher
    if gesperrt:
        assert sperre.read_bytes() == b'fremde Sperre\n'
    else:
        assert not sperre.exists()
    assert datei.read_bytes() == b'vorher\n'


def test_programmstarts_ohne_sichtbares_fenster(welt, monkeypatch):
    _, a = auftrag(welt)
    echt = subprocess.run
    gesehen = {'git': [], 'modell': []}

    def startnaht(argv, **kwargs):
        art = 'git' if argv[0] == 'git' else 'modell'
        gesehen[art].append(dict(kwargs))
        return echt(argv, **kwargs)

    monkeypatch.setattr(subprocess, 'run', startnaht)
    ergebnis(welt, a, monkeypatch)
    for art, starts in gesehen.items():
        assert starts, f'{art}: Startnaht nicht erreicht'
        for kwargs in starts:
            if sys.platform == 'win32':
                assert kwargs.get('creationflags') == subprocess.CREATE_NO_WINDOW, art
            else:
                assert 'creationflags' not in kwargs, art


def test_rundlauf_neu_geloescht_umlaut(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t / 'offen.txt', b'offene Arbeit\n')
    _, a = auftrag(welt, {'neu Groesse \u00fc.txt': 'neu\r\n', 'weg.txt': None})
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert (t / 'offen.txt').read_bytes() == b'offene Arbeit\n'
    assert (t / 'neu Groesse \u00fc.txt').read_bytes() == b'neu\r\n'
    assert not (t / 'weg.txt').exists()
    assert git(welt['server'], 'show-ref', a['eingabe_ref'])


def test_unveraenderter_crlf_checkout_ist_kein_konflikt(welt, monkeypatch):
    schreiben(welt['ticket'] / 'offen.txt', b'vorher\r\n')
    _, a = auftrag(welt, {'offen.txt': 'Worker\r\n'})
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'Worker\r\n'


def test_ps1_behaelt_crlf_in_der_kopie(welt, monkeypatch):
    schreiben(welt['ticket'] / 'probe.ps1', b'Write-Output ok\r\n')
    _, a = auftrag(welt, stderr='')
    echt = subprocess.run
    gesehen = []

    def lauf(*args, **kwargs):
        if 'cwd' in kwargs and Path(kwargs['cwd']) != welt['ticket']:
            gesehen.append((Path(kwargs['cwd']) / 'probe.ps1').read_bytes())
        return echt(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', lauf)
    ergebnis(welt, a, monkeypatch)
    assert gesehen == [b'Write-Output ok\r\n']


def test_zwei_gleichzeitige_packvorgaenge(welt, monkeypatch):
    argv, a = auftrag(welt)
    (welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')).unlink()
    schranke = threading.Barrier(2, timeout=SCHUTZ_S)
    original = v._ablage_sperre

    def gleichzeitig(*args, **kwargs):
        schranke.wait()  # Beide kommen zugleich am Schreiben an; die Sperre reiht sie.
        return original(*args, **kwargs)

    monkeypatch.setattr(v, '_ablage_sperre', gleichzeitig)
    with ThreadPoolExecutor(max_workers=2) as pool:
        ergebnisse = list(pool.map(lambda _: v.packen(argv, ticket_ordner=welt['ticket']), range(2)))
    assert ergebnisse[0]['fingerabdruck'] == ergebnisse[1]['fingerabdruck']
    assert not list((welt['ticket'] / '.git').glob('*ks-index*'))


def test_fehlender_pfad_bricht_vor_dem_schieben_ab(welt):
    with pytest.raises(v.VerteilerFehler, match='fehlt'):
        v.packen([sys.executable, 'adapter.py', '--prompt-file', '_runtime/nicht-da'], ticket_ordner=welt['ticket'])
    assert git(welt['server'], 'for-each-ref') == ''


def test_git_status_in_der_kopie_wie_im_ticket(welt, monkeypatch):
    t = welt['ticket']
    schreiben(t / 'offen.txt', b'offen\n')
    schreiben(t / 'neu.txt', b'neu\n')
    vor = git(t, 'status', '--porcelain', '-uall')
    _, a = auftrag(welt)
    echt = subprocess.run
    gesehen = []

    def lauf(*args, **kwargs):
        if 'cwd' in kwargs and Path(kwargs['cwd']) != t:
            gesehen.append(git(kwargs['cwd'], 'status', '--porcelain', '-uall'))
        return echt(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', lauf)
    ergebnis(welt, a, monkeypatch)
    assert gesehen == [vor]


def test_konflikt_schreibt_nichts(welt, monkeypatch):
    _, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    ergebnis(welt, a, monkeypatch)
    schreiben(welt['ticket'] / 'offen.txt', b'fremde Arbeit')
    with pytest.raises(v.VerteilerFehler, match='Konflikt'):
        v.uebernehmen(a)
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'fremde Arbeit'
    assert not (welt['ticket'] / 'zusatz.txt').exists()
    assert git(welt['server'], 'show-ref', a['ergebnis_ref'])


def test_uebernehmen_nach_abbruch_wiederholbar(welt, monkeypatch):
    _, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    ergebnis(welt, a, monkeypatch)
    original = w.atomar
    geschrieben = []

    def unterbrechen(p, d):
        if Path(p).suffix != '.json':
            if geschrieben:
                raise OSError('Test-Unterbrechung')
            geschrieben.append(str(p))
        original(p, d)

    monkeypatch.setattr(w, 'atomar', unterbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', original)
    assert v.uebernehmen(a)[0] == 0
    assert (welt['ticket'] / 'zusatz.txt').read_bytes() == b'neu'


def test_gleichnamige_runtime_datei_zweier_auftraege(welt, monkeypatch):
    # V7 / Audit-Regel b,c: ignorierte Ergebnisse brauchen ein genanntes Ziel.
    # Ein vorhandenes, nicht mitgereistes Produkt bleibt lokal; beide Ergebnisse
    # bleiben weiterhin unabhaengig unter ihrem eigenen Akten-Ordner erhalten.
    t = welt['ticket']
    schreiben(t/'.gitignore', b'_runtime/\nberichte/\n')
    schreiben(t/'berichte/bericht.txt', b'oertlich')
    fake = t / 'fake.py'
    schreiben(fake, fake.read_bytes().replace(b'q=pathlib.Path(p);',
        b'q=pathlib.Path("berichte") / p;'))
    extra = ('--out-dir', str(t/'berichte'))
    _, a = auftrag(welt, {'bericht.txt': 'eins'}, extra=extra)
    ergebnis(welt, a, monkeypatch)
    v.uebernehmen(a)
    _, b = auftrag(welt, {'bericht.txt': 'zwei'}, extra=extra)
    ergebnis(welt, b, monkeypatch)
    v.uebernehmen(b)
    for fall, text in ((a, b'eins'), (b, b'zwei')):
        assert (t / '_runtime/verteiler' / fall['auftrag'] / 'berichte/bericht.txt').read_bytes() == text
    assert (t/'berichte/bericht.txt').read_bytes() == b'oertlich'


def test_geheimnis_in_eingabe_und_beigabe_wird_nicht_geschoben(welt):
    erfunden = 'sk-' + 'Q7' * 15
    schreiben(welt['ticket'] / 'neu.txt', erfunden.encode())
    with pytest.raises(v.VerteilerFehler) as e:
        auftrag(welt)
    assert e.value.exit_code == 3 and erfunden not in str(e.value)
    (welt['ticket'] / 'neu.txt').unlink()
    bei = welt['tmp'] / 'beigabe.txt'
    bei.write_text(erfunden)
    with pytest.raises(v.VerteilerFehler) as e:
        v.packen([sys.executable, 'adapter.py', '--prompt-file', str(bei)], ticket_ordner=welt['ticket'])
    assert e.value.exit_code == 3
    assert git(welt['server'], 'for-each-ref') == ''


def test_geheimnis_beim_worker_laesst_kopie_liegen(welt, monkeypatch):
    # Eingabe fundfrei, Fake baut den erfundenen Test-Treffer erst auf dem Worker.
    fake = welt['ticket'] / 'fake.py'
    fake.write_text('from pathlib import Path\nimport sys\n'
                    's="sk-" + "Q7" * 15\n'
                    'Path("_runtime").mkdir(exist_ok=True)\n'
                    'Path("_runtime/fund.txt").write_text(s)\n'
                    'print(s, file=sys.stderr)\n')
    _, a = auftrag(welt)
    s = ergebnis(welt, a, monkeypatch)
    assert Path(s['kopie']).exists()
    code, out, err = v.uebernehmen(a)
    assert code == 3 and not out and 'sk-' + 'Q7' * 15 not in err
    assert not (welt['ticket'] / '_runtime/verteiler' / a['auftrag'] / 'fund.txt').exists()


def test_kopie_nach_schieben_weg_sonst_noch_da(welt, monkeypatch):
    _, a = auftrag(welt, {'zaehler.txt': 'ein Lauf'})
    original = w.git
    wiederholt = []
    laeufe = []
    original_run = subprocess.run

    def modell(*args, **kwargs):
        if 'adapter.py' in args[0]:
            laeufe.append(1)
        return original_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', modell)

    def git_grenze(wo, *args, **kwargs):
        if args[0] == 'push' and Path(wo) != welt['ticket'] and not wiederholt:
            wiederholt.append(Path(wo))
            assert (Path(wo) / 'zaehler.txt').read_text() == 'ein Lauf'
            raise OSError('Transport voruebergehend weg')
        return original(wo, *args, **kwargs)

    monkeypatch.setattr(w, 'git', git_grenze)
    s = ergebnis(welt, a, monkeypatch)
    assert len(wiederholt) == 1 and not Path(s['kopie']).exists()
    assert laeufe == [1], 'Schiebe-Wiederholung darf das Modell nicht neu starten'


def test_workerfehler_nach_modelllauf_endet_mit_null(welt, monkeypatch):
    _, a = auftrag(welt, {'zaehler.txt': 'ein Lauf'})
    original = w.commit
    versuche = []
    laeufe = []
    original_run = subprocess.run

    def modell(*args, **kwargs):
        if 'adapter.py' in args[0]:
            laeufe.append(1)
        return original_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', modell)

    def fehler(*args, **kwargs):
        versuche.append(1)
        if len(versuche) == 1:
            raise OSError('Eigener Nachlauf kaputt')
        return original(*args, **kwargs)

    monkeypatch.setattr(w, 'commit', fehler)
    s = ergebnis(welt, a, monkeypatch)
    assert Path(s['kopie']).exists()
    assert v.uebernehmen(a)[0] == 1
    assert (Path(s['kopie']) / 'zaehler.txt').read_text() == 'ein Lauf'
    assert len(versuche) == 2
    assert laeufe == [1], 'Eigener Nachlauf-Fehler darf das Modell nicht wiederholen'


def test_holen_scheitert_ist_ablehnung(welt):
    _, a = auftrag(welt)
    a['eingabe_ref'] = 'refs/ks-auftrag/fehlt/eingabe'
    args = dict(a, worker_klon=str(welt['klon']), arbeitsordner=str(welt['tmp'] / 'arbeit'),
                status_datei=str(welt['tmp'] / 'status.json'))
    # E2 unterscheidet Holen/Anlegen (76) von voller Last-Warteschlange (75).
    assert w.ausfuehren(args) == 76
    s = json.loads((welt['tmp'] / 'status.json').read_text())
    assert s['zustand'] == 'abgelehnt' and 'Holen' in s['grund']


def test_beendet_ohne_ergebnis_ist_eigener_fehler(welt, monkeypatch):
    _, a = auftrag(welt)
    monkeypatch.setattr(v, 'lage', lambda _: {'zustand': 'fertig', 'zuweisung': 'test-alloc',
                                            'rechner': 'Test-Rechner', 'ablehnungen': []})
    with pytest.raises(v.VerteilerFehler, match='beendet_ohne_ergebnis: Test-Rechner / test-alloc'):
        v.warten(a['auftrag'], ticket_ordner=welt['ticket'], puls_datei=welt['tmp'] / 'puls.json')


def test_neues_origin_main_bricht_wiederfinden_nicht(welt, monkeypatch):
    # Ein Fetch in einer anderen Sitzung darf den laufenden Auftrag nicht ersetzen.
    t = welt['ticket']
    alt = git(t, 'rev-parse', 'HEAD')
    git(t, 'update-ref', 'refs/remotes/origin/main', alt)
    _, a = auftrag(welt)
    eingereicht = {}
    # Nur die Listen-/Prozessgrenze ersetzen; Packen und gemeinsame Refs bleiben echt.
    monkeypatch.setattr(v, 'einreichen', lambda kennung, daten: eingereicht.setdefault(kennung, daten))
    v.einreichen(a['auftrag'], a)
    neu = git(t, 'commit-tree', git(t, 'rev-parse', 'HEAD^{tree}'), '-p', alt, '-m', 'Neuer Main')
    git(t, 'update-ref', 'refs/remotes/origin/main', neu)
    _, b = auftrag(welt)
    assert b['auftrag'] == a['auftrag']
    assert b['auftrag'] in eingereicht
    assert b['origin_main'] == alt


def test_wiederfinden_nach_fingerabdruck(welt):
    _, a = auftrag(welt)
    _, b = auftrag(welt, name='anderer-tempname.json')
    assert a['auftrag'] == b['auftrag']
    schreiben(welt['ticket'] / 'docs/befunde/ausfaelle/neu.md', b'Protokoll')
    _, c = auftrag(welt, name='dritter-tempname.json')
    assert a['auftrag'] == c['auftrag']
    schreiben(welt['ticket'] / 'andere-neue-datei.txt', b'wirklich neuer Stand')
    _, d = auftrag(welt)
    assert d['auftrag'] != a['auftrag']


@pytest.mark.parametrize('fall', ['crlf', 'waehrend_packen'])
def test_paket_enthaelt_nur_geaenderte_dateien(welt, monkeypatch, fall):
    t = welt['ticket']
    git(t, 'config', 'core.autocrlf', 'true')
    # Index-Statdaten wie beim echten Checkout: LF im Index, CRLF auf Platte.
    (t / 'offen.txt').unlink()
    git(t, 'checkout', '--', 'offen.txt')
    assert (t / 'offen.txt').read_bytes() == b'vorher\r\n'
    schreiben(t / 'neu.txt', b'neu\r\n')
    if fall == 'waehrend_packen':
        original = w.commit
        def geaendert(*args, **kwargs):
            schreiben(t / 'neu.txt', b'parallel\r\n')
            return original(*args, **kwargs)
        monkeypatch.setattr(w, 'commit', geaendert)
        with pytest.raises(ValueError, match='neu.txt'):
            auftrag(welt)
        assert git(welt['server'], 'for-each-ref') == ''
        assert not list((t / '_runtime/verteiler').glob('*.json'))
        return
    _, a = auftrag(welt)
    delta = set(git(t, 'diff', '--name-only', 'HEAD', a['eingabe']).splitlines())
    assert delta == {'neu.txt', '_runtime/prompt.json', w.META + '/auftrag.json'}
    assert w.lesen(t, a['eingabe'], 'neu.txt') == b'neu\r\n'
    # Neuer Vertrag: sauberer Bestand ist durch HEAD statt Plattenhash vertreten.
    # V7: Keine Vorgabe zur internen Summen-Darstellung; Delta unten bleibt Pflicht.
    assert w.textgit(t, 'rev-parse', a['eingabe'] + ':offen.txt') == git(t, 'rev-parse', 'HEAD:offen.txt')
    ergebnis(welt, a, monkeypatch)
    assert w.textgit(welt['server'], 'rev-parse', a['ergebnis_ref'] + ':offen.txt') == git(t, 'rev-parse', 'HEAD:offen.txt')
    assert 'offen.txt' not in git(welt['server'], 'diff', '--name-only', a['eingabe'], a['ergebnis_ref']).splitlines()


@pytest.mark.parametrize('fall', ['nutzdatei', 'auftragstext'])
def test_halbes_uebernehmen_wird_wiedergefunden(welt, monkeypatch, fall):
    argv, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'},
                      stderr=welt['ticket'].as_posix() if fall == 'auftragstext' else '')
    ergebnis(welt, a, monkeypatch)
    original = w.atomar
    geschrieben = []

    def unterbrechen(p, d):
        if Path(p).suffix != '.json':
            if geschrieben:
                raise OSError('Test-Unterbrechung')
            geschrieben.append(str(p))
        original(p, d)

    monkeypatch.setattr(w, 'atomar', unterbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', original)
    wieder = v.packen(argv, ticket_ordner=welt['ticket'])
    assert wieder['auftrag'] == a['auftrag']
    assert v.uebernehmen(wieder)[0] == 0
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'Worker'
    assert (welt['ticket'] / 'zusatz.txt').read_bytes() == b'neu'
    schreiben(welt['ticket'] / 'fremd.txt', b'fremd')
    assert v.packen(argv, ticket_ordner=welt['ticket'])['auftrag'] != a['auftrag']


@pytest.mark.parametrize('einstieg', ['vertreten', 'uebernehmen'])
@pytest.mark.parametrize('fall', ['vorhanden', 'fehlt', 'netzfehler'])
def test_halbes_uebernehmen_ohne_auftrag_in_der_liste(welt, monkeypatch, einstieg, fall):
    """Nachbar: halbes_uebernehmen_wird_wiedergefunden behaelt die Listenlage.

    Hier darf ein vergessenes fertiges Ergebnis keinen zweiten Modelllauf ausloesen.
    """
    argv, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    ergebnis(welt, a, monkeypatch)
    original = w.atomar
    geschrieben = []

    def unterbrechen(p, d):
        if Path(p).suffix != '.json':
            if geschrieben:
                raise OSError('Test-Unterbrechung')
            geschrieben.append(str(p))
        original(p, d)

    monkeypatch.setattr(w, 'atomar', unterbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', original)
    assert len(geschrieben) == 1
    akte = welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')
    a = json.loads(akte.read_text())
    assert a['zustand'] == 'übernimmt'
    if fall == 'fehlt':
        # Fehlenden Server-Ref darstellen, ohne einen vorhandenen Ref zu loeschen.
        a['ergebnis_ref'] = 'refs/ks-auftrag/' + a['auftrag'] + '/nicht-vorhanden'
        v._akte_schreiben(a)

    def verboten(*_args, **_kwargs):
        raise AssertionError('Fertiges Ergebnis darf die Auftragsliste nicht fragen')

    monkeypatch.setattr(v, 'lage', verboten)
    monkeypatch.setattr(v, 'einreichen', verboten)
    pause = begrenzte_pause()  # BaseException beendet auch einen falschen Endlos-Retry.
    monkeypatch.setattr(v.time, 'sleep', pause)
    holen = w.holen
    versuche = []

    def netz(*args):
        versuche.append(args)
        if fall == 'netzfehler' and len(versuche) == 1:
            raise w.TransportFehler('Test-Netzausfall')
        return holen(*args)

    monkeypatch.setattr(w, 'holen', netz)
    if einstieg == 'vertreten':
        # Defaultargumente binden time.sleep beim Import; auch dieser Einstieg
        # bekommt daher ausdruecklich den BaseException-Pollschutz.
        uebernehmen = v.uebernehmen
        monkeypatch.setattr(v, 'uebernehmen', lambda akte, **kw: uebernehmen(akte, pause=pause, **kw))
        code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    elif fall == 'fehlt':
        with pytest.raises(v.VerteilerFehler) as exc:
            v.uebernehmen(a, pause=pause)
        code, err = exc.value.exit_code, str(exc.value)
    else:
        code, _, err = v.uebernehmen(a, pause=pause)
    if fall == 'fehlt':
        assert code != 0
        assert a['auftrag'] in err and a['ergebnis_ref'] in err
        assert 'fehlt' in err
        assert json.loads(akte.read_text())['zustand'] == 'übernimmt'
    else:
        assert code == 0, err
        assert (welt['ticket'] / 'offen.txt').read_bytes() == b'Worker'
        assert (welt['ticket'] / 'zusatz.txt').read_bytes() == b'neu'
        assert json.loads(akte.read_text())['zustand'] == 'abgeholt'
        assert len(versuche) == (2 if fall == 'netzfehler' else 1)
    assert len(list(akte.parent.glob('*.json'))) == 1


def test_halbes_uebernehmen_ohne_eingerichtete_liste(welt, monkeypatch):
    """Nachbar vergisst den Job, hat aber weiterhin eine eingerichtete Liste."""
    argv, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    ergebnis(welt, a, monkeypatch)
    atomar = w.atomar
    geschrieben = []

    def unterbrechen(p, daten):
        if Path(p).suffix != '.json':
            if geschrieben:
                raise OSError('Test-Unterbrechung')
            geschrieben.append(str(p))
        atomar(p, daten)

    monkeypatch.setattr(w, 'atomar', unterbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', atomar)
    assert len(geschrieben) == 1
    akte = welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')
    assert json.loads(akte.read_text())['zustand'] == 'übernimmt'
    monkeypatch.delenv('KS_VERTEILER_LISTE')

    def verboten(*_args, **_kwargs):
        raise AssertionError('Kein neuer Commit, Push, Listenaufruf oder Modelllauf erlaubt')

    from scripts import verteiler_nomad
    def nicht_erreichbar():
        raise OSError('Liste nicht erreichbar')
    monkeypatch.setattr(verteiler_nomad, 'erreichbar', nicht_erreichbar)
    monkeypatch.setattr(v, 'einreichen', verboten)
    monkeypatch.setattr(v, 'lage', verboten)
    monkeypatch.setattr(w, 'commit', verboten)
    git_echt = w.git

    def git_ohne_push(wo, *args, **kwargs):
        assert args[0] != 'push', 'Das vorhandene Ergebnis wird nur geholt'
        return git_echt(wo, *args, **kwargs)

    monkeypatch.setattr(w, 'git', git_ohne_push)
    pause = begrenzte_pause()
    uebernehmen = v.uebernehmen
    monkeypatch.setattr(v, 'uebernehmen', lambda akte, **kw: uebernehmen(akte, pause=pause, **kw))
    code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 0, err
    assert (welt['ticket'] / 'offen.txt').read_bytes() == b'Worker'
    assert (welt['ticket'] / 'zusatz.txt').read_bytes() == b'neu'
    assert json.loads(akte.read_text())['zustand'] == 'abgeholt'
    assert len(list(akte.parent.glob('*.json'))) == 1


@pytest.mark.parametrize('wurzel', ['C:/ks/Straße/ticket', 'C:/ks/İ/ticket', 'C:/ks/ﬅ/ticket'])
@pytest.mark.parametrize('trenner', ['/', '\\', '\\\\'])
def test_scharfes_s_im_pfad_wird_uebersetzt(wurzel, trenner):
    """Nachbar prueft nur ASCII-casefold; hier darf Unicode nicht laenger werden."""
    quelle = wurzel.replace('/', trenner)
    ziel = 'C:/tmp/w-abc'.replace('/', trenner)
    text = 'in ' + quelle + trenner + 'x; ' + quelle + '.worktrees'
    assert w.ersetzen(text, {wurzel: 'C:/tmp/w-abc'}) == (
        'in ' + ziel + trenner + 'x; ' + quelle + '.worktrees')
    assert w.ersetzen(ziel + trenner + 'x', {'C:/tmp/w-abc': wurzel}) == quelle + trenner + 'x'


@pytest.mark.parametrize('fall', ['datei', 'ueber_100_mib'])
def test_grosse_ergebnisse_reisen_als_dateien(welt, monkeypatch, fall):
    # Kleinster Beleg fuer den Formatfehler: Inhalt darf auch klein nicht im JSON stehen.
    _, a = auftrag(welt, {'gross.bin': 'Inhalt' * 1024})
    if fall == 'ueber_100_mib':
        # V4: Dateigroesse an OS-Grenze statt 100 MiB Testlast simulieren.
        class Gross(bytes):
            def __len__(self):
                return 100 * 1024 * 1024 + 1
        original = Path.read_bytes
        monkeypatch.setattr(Path, 'read_bytes', lambda p: Gross(original(p)) if p.name == 'gross.bin' else original(p))
        s = ergebnis(welt, a, monkeypatch)
        assert Path(s['kopie']).exists()
        code, out, err = v.uebernehmen(a)
        assert code == 1 and not out
        assert all(wort in err for wort in ('100 MiB', 'E7', 'gross.bin'))
        assert not (welt['ticket'] / 'gross.bin').exists()
        return
    ergebnis(welt, a, monkeypatch)
    w.git(welt['ticket'], 'fetch', '-q', str(welt['server']), a['ergebnis_ref'])
    meldung = json.loads(w.lesen(welt['ticket'], 'FETCH_HEAD', w.META + '/ergebnis.json'))
    # V7: Verhalten statt innerem Marker; kein doppelter Inhalt in der Meldung.
    assert 'Inhalt' * 1024 not in json.dumps(meldung)
    assert len(json.dumps(meldung)) < len(b'Inhalt' * 1024)
    assert w.lesen(welt['ticket'], 'FETCH_HEAD', 'gross.bin') == b'Inhalt' * 1024
    assert v.uebernehmen(a)[0] == 0
    assert (welt['ticket'] / 'gross.bin').read_bytes() == b'Inhalt' * 1024


@pytest.mark.parametrize('fall', ['symlink', 'git', 'fremd', 'groesse', 'konflikt'])
def test_fehlermeldung_nennt_datei_und_schritt(welt, monkeypatch, fall):
    argv, a = auftrag(welt)
    if fall == 'symlink':
        # OS-Symlinkprivileg nicht erforderlich: Naht des Dateisystems.
        original = Path.is_symlink
        schreiben(welt['ticket'] / 'offen.txt', b'geaendert\n')
        monkeypatch.setattr(Path, 'is_symlink', lambda p: p.name == 'offen.txt' or original(p))
        erwartet = ['Packen', 'Symlink', 'offen.txt']
    elif fall == 'git':
        git(welt['ticket'], 'remote', 'remove', 'origin')
        erwartet = ['Packen', 'Git-Schritt', 'remote', '(Exit ']
    elif fall == 'groesse':
        # V4: Dateigroesse an OS-Grenze simuliert, keine 100-MiB-Testlast.
        class Gross(bytes):
            def __len__(self):
                return 100 * 1024 * 1024 + 1
        original = Path.read_bytes
        monkeypatch.setattr(Path, 'read_bytes', lambda p: Gross(b'x') if p.name == 'offen.txt' else original(p))
        schreiben(welt['ticket'] / 'offen.txt', b'x')
        erwartet = ['Packen', '100 MiB', 'E7', 'offen.txt']
    elif fall == 'konflikt':
        argv, a = auftrag(welt, {'offen.txt': 'Worker'})
        ergebnis(welt, a, monkeypatch)
        schreiben(welt['ticket'] / 'offen.txt', b'fremd')
        monkeypatch.setattr(v, 'packen', lambda *_a, **_kw: a)
        monkeypatch.setattr(v, 'warten', lambda *_a, **_kw: a)
        erwartet = ['Konflikt', 'offen.txt', a['auftrag'], a['ergebnis_ref']]
    else:
        monkeypatch.setattr(v, 'packen', lambda *_a, **_kw: (_ for _ in ()).throw(OSError('VERTRAULICH')))
        erwartet = ['Packen', 'OSError']
    code, out, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code != 0 and not out
    assert all(text in err for text in erwartet), err
    assert 'VERTRAULICH' not in err


def test_vorgabe_fuer_klon_und_arbeitsordner(welt, monkeypatch):
    config = json.loads(welt['config'].read_text())
    del config['worker_klon'], config['arbeitsordner']
    welt['config'].write_text(json.dumps(config))
    argv, _ = auftrag(welt)
    gesehen = []
    monkeypatch.setattr(v, 'einreichen', lambda _a, daten: gesehen.append(daten))
    # Provider-Grenze: nicht den echten Steuer-Klon als Test-Worker starten.
    monkeypatch.setattr(v, 'warten', lambda *_a, **_kw: gesehen[0])
    monkeypatch.setattr(v, 'uebernehmen', lambda _a, **_kw: (0, '', ''))
    assert v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)[0] == 0
    assert Path(gesehen[0]['worker_klon']) == v.ROOT
    assert Path(gesehen[0]['arbeitsordner']) == welt['ticket'] / '_runtime/verteiler'


@pytest.mark.parametrize(('fall', 'dauerhaft'), [
    (fall, dauerhaft)
    for fall in ('status', 'liste', 'exit', 'liste_schreiben')
    for dauerhaft in (False, True)
] + [('exit_atomar', False)])
def test_attrappe_liest_waehrend_der_worker_schreibt(tmp_path, monkeypatch, fall, dauerhaft):
    """Nachbar: atomare_akten prueft die Ticket-Akte, nicht die Listen-Attrappe.

    OS-Naehte erzwingen Sperren und den Leser zwischen Anlegen und Schreiben
    der Exit-Datei. Kein echter Prozess und keine Wartezeit auf die Uhr.
    """
    monkeypatch.setenv('KS_VERTEILER_LISTE', str(ATTRAPPE))
    monkeypatch.setenv('KS_VERTEILER_ATTRAPPE_DIR', str(tmp_path / 'liste'))
    liste = v._liste()
    monkeypatch.setattr(liste, '_PROZESSE', {})
    status = tmp_path / 'status.json'
    daten = {'angaben': {'status_datei': str(status)}, 'worker': '',
             'zustand': 'offen', 'rechner': None, 'ablehnungen': []}

    class Prozess:
        def wait(self, **_kwargs):
            return 0

    monkeypatch.setattr(subprocess, 'Popen', lambda *_a, **_kw: Prozess())
    liste._start('testauftrag', daten)
    ordner = Path(daten['verzeichnis'])
    beendet = ordner / 'exit.json'
    akte = tmp_path / 'liste/testauftrag.json'
    status.write_text(json.dumps({'zustand': 'fertig', 'grund': '',
                                 'rechner': 'attrappe', 'zuweisung': daten['zuweisung']}),
                      encoding='utf-8')
    original_read, original_replace = Path.read_text, os.replace
    pausen = []
    monkeypatch.setattr(w.time, 'sleep', pausen.append)

    if fall == 'exit_atomar':
        original_write = Path.write_text
        umbenannt = []

        def schreiben_naht(p, text, *args, **kwargs):
            if p == beendet:
                # Direkter Write macht die Datei sichtbar, bevor ihr JSON da ist.
                original_write(p, '', encoding='utf-8')
                liste.lage('testauftrag')
            return original_write(p, text, *args, **kwargs)

        def ersetzen_naht(quelle, ziel):
            if Path(ziel) == beendet:
                assert Path(quelle).parent == beendet.parent
                assert not beendet.exists(), 'Exit darf erst vollstaendig sichtbar sein'
                assert json.loads(original_read(Path(quelle), encoding='utf-8')) == {'code': 0, 'grund': ''}
                umbenannt.append(1)
            return original_replace(quelle, ziel)

        monkeypatch.setattr(Path, 'write_text', schreiben_naht)
        monkeypatch.setattr(os, 'replace', ersetzen_naht)
        monkeypatch.setattr(subprocess, 'run', lambda *a, **kw: subprocess.CompletedProcess(a[0], 0))
        wrapper = ordner / 'start.py'
        monkeypatch.setattr(sys, 'argv', [str(wrapper), 'worker'])
        exec(compile(wrapper.read_text(encoding='utf-8'), str(wrapper), 'exec'),
             {'__file__': str(wrapper)})
        assert umbenannt == [1], 'Wrapper muss exit.json atomar veroeffentlichen'
        assert liste.lage('testauftrag')['zustand'] == 'fertig'
        assert pausen == []
        return

    beendet.write_text(json.dumps({'code': 0, 'grund': ''}), encoding='utf-8')
    ziel = {'status': status, 'liste': akte, 'exit': beendet, 'liste_schreiben': akte}[fall]
    versuche = []

    def sperre():
        versuche.append(1)
        if dauerhaft or len(versuche) <= 2:
            raise PermissionError('synthetische Dateisperre')

    def lesen_naht(p, *args, **kwargs):
        if fall != 'liste_schreiben' and p == ziel:
            sperre()
        return original_read(p, *args, **kwargs)

    def ersetzen_naht(quelle, zielpfad):
        if fall == 'liste_schreiben' and Path(zielpfad) == ziel:
            sperre()
        return original_replace(quelle, zielpfad)

    monkeypatch.setattr(Path, 'read_text', lesen_naht)
    monkeypatch.setattr(os, 'replace', ersetzen_naht)
    if dauerhaft:
        with pytest.raises(PermissionError, match='synthetische Dateisperre'):
            liste.lage('testauftrag')
        assert len(versuche) == w.DATEI_VERSUCHE
        assert len(pausen) == w.DATEI_VERSUCHE - 1
    else:
        stand = liste.lage('testauftrag')
        assert stand['zustand'] == 'fertig' and stand['rechner'] == 'attrappe'
        assert stand['ablehnungen'] == []
        assert len(versuche) == 3 and len(pausen) == 2
        assert json.loads(original_read(akte, encoding='utf-8'))['zustand'] == 'fertig'
    assert not list(akte.parent.glob('.verteiler-*'))


def test_vertreten_startet_eigenstaendigen_worker(welt):
    argv, _ = auftrag(welt, {'offen.txt': 'aus eigenem Prozess'})
    # Test-Schutz auf die Poll-Schleife; Produkt-Warten hat keine Stoppuhr.
    echt = v.lage
    ende = time.monotonic() + SCHUTZ_S

    def lage(auftrag):
        assert time.monotonic() < ende, 'Worker-Rundlauf haengt'
        return echt(auftrag)

    from unittest.mock import patch
    with patch.object(v, 'lage', lage):
        code, out, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=welt['tmp'] / 'puls.json')
    assert code == 0, err
    assert (welt['ticket'] / 'offen.txt').read_text() == 'aus eigenem Prozess'
    assert Path(json.loads(out)['cwd']) == welt['ticket']


@pytest.mark.parametrize('rueckwaerts', [False, True])
def test_pfade_werden_in_einem_durchgang_ersetzt(welt, rueckwaerts):
    ticket = welt['ticket'].as_posix()
    kopie = ticket + '/_runtime/verteiler/w-kurz'
    karte = {ticket: kopie, ticket + '/papier': kopie + '/papier'}
    if rueckwaerts:
        karte = {neu: alt for alt, neu in karte.items()}
    for alt, neu in karte.items():
        # V7: konsistente Eingabe-/Ausgabeschreibweise, weiterhin genau ein Durchgang.
        for trenner in ('/', '\\', '\\\\'):
            form = alt.replace('/', trenner)
            ziel = neu.replace('/', trenner)
            assert w.ersetzen(form + trenner + 'datei', karte) == ziel + trenner + 'datei'


@pytest.mark.parametrize('tiefe', [1, 2, 5])
def test_pfade_in_verschachteltem_json_werden_uebersetzt(welt, monkeypatch, tiefe):
    # Modell-Grenze: Windows-Ausgabe auch auf POSIX; echter Worker/Git/Rueckweg.
    schreiben(welt['ticket'] / 'fake.py', (
        'import json, pathlib, sys\n'
        'json.load(sys.stdin)\n'
        'kopie = str(pathlib.Path.cwd()).replace("/", chr(92))\n'
        'bericht = pathlib.Path("_runtime/bericht.md")\n'
        'bericht.parent.mkdir(exist_ok=True)\n'
        'bericht.write_text("fertig", encoding="utf-8")\n'
        'daten = {"files": [{"path": kopie + chr(92) + "offen.txt"}], '
        '"bericht": kopie + chr(92) + "_runtime" + chr(92) + "bericht.md"}\n'
        f'for _ in range({tiefe}): daten = json.dumps(daten)\n'
        'print(json.dumps({"raw_output": daten}))\n'
        'for anzahl in (1, 2, 3, 4, 8, 32):\n'
        ' print(kopie.replace(chr(92), chr(92) * anzahl) + ".worktrees", file=sys.stderr)\n'
        ' print((kopie.swapcase() if kopie[1:2] == ":" else kopie).replace(chr(92), chr(92) * anzahl) + '
        'chr(92) * anzahl + "offen.txt!", file=sys.stderr)\n'
    ).encode())
    _, a = auftrag(welt)
    ergebnis(welt, a, monkeypatch)
    code, stdout, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    daten = json.loads(stdout)['raw_output']
    for _ in range(tiefe):
        daten = json.loads(daten)
    ticket = str(welt['ticket']).replace('/', '\\')
    bericht = welt['ticket'] / '_runtime/verteiler' / a['auftrag'] / 'bericht.md'
    assert daten == {'files': [{'path': ticket + '\\offen.txt'}],
                     'bericht': str(bericht).replace('/', '\\')}
    assert bericht.read_text(encoding='utf-8') == 'fertig'
    assert Path(a['kopie']).name not in stdout
    kopie = a['kopie'].replace('/', '\\')
    assert len(stderr.splitlines()) == 12
    for anzahl, (nachbar, pfad) in zip((1, 2, 3, 4, 8, 32),
                                     zip(stderr.splitlines()[::2], stderr.splitlines()[1::2])):
        trenner = '\\' * anzahl
        assert nachbar == kopie.replace('\\', trenner) + '.worktrees'
        assert pfad == ticket.replace('\\', trenner) + trenner + 'offen.txt!'


def test_gleichzeitiges_uebernehmen_verwechselt_nichts(welt, monkeypatch):
    _, a = auftrag(welt, {'eins.txt': 'eins'})
    ergebnis(welt, a, monkeypatch)
    _, b = auftrag(welt, {'zwei.txt': 'zwei'}, name='zweiter-prompt.json')
    ergebnis(welt, b, monkeypatch)
    staende = {x['auftrag']: {'zustand': 'fertig', 'zuweisung': x['zuweisung']} for x in (a, b)}
    monkeypatch.setattr(v, 'lage', lambda nr: staende[nr])
    original = w.lesen
    schranke = threading.Barrier(2, timeout=SCHUTZ_S)

    def lesen(wo, ref, pfad):
        if pfad.endswith('ergebnis.json'):
            # Beide Fetches beendet, bevor eine Kennung gelesen wird. Im Fetch
            # selbst treffen sie sich nicht mehr: er laeuft unter der Ablage-Sperre.
            schranke.wait()
        return original(wo, ref, pfad)

    monkeypatch.setattr(w, 'lesen', lesen)
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultate = list(pool.map(v.uebernehmen, (a, b)))
    assert [r[0] for r in resultate] == [0, 0]
    assert (welt['ticket'] / 'eins.txt').read_bytes() == b'eins'
    assert (welt['ticket'] / 'zwei.txt').read_bytes() == b'zwei'


def test_blinder_ordner_liegt_ausserhalb_von_git(welt, monkeypatch):
    t = welt['ticket']
    blind = welt['tmp'] / 'blind'
    schreiben(blind / 'papier.md', b'blind')
    argv, _ = auftrag(welt)
    argv += ['--workspace-root', str(blind), '--pruef-art', 'treue']
    a = v.packen(argv, ticket_ordner=t)
    original = subprocess.run
    gesehen = []

    def pruefen(*args, **kwargs):
        if 'adapter.py' in args[0]:
            ziel = Path(args[0][args[0].index('--workspace-root') + 1])
            assert (ziel / 'papier.md').read_bytes() == b'blind'
            assert not any((p / '.git').exists() for p in (ziel, *ziel.parents))
            gesehen.append(ziel)
        return original(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', pruefen)
    w.git(t, 'push', '-q', str(welt['server']), a['eingabe'] + ':' + a['eingabe_ref'])
    args = dict(a, worker_klon=str(welt['klon']), arbeitsordner=str(t / '_runtime/verteiler'),
                status_datei=str(welt['tmp'] / 'status.json'))
    assert w.ausfuehren(args) == 0
    assert len(gesehen) == 1
    assert not gesehen[0].exists()
    assert blind.is_dir(), 'Nur die selbst angelegte blinde Kopie wird entfernt'


@pytest.mark.parametrize('geaendert', [False, True])
def test_unveraenderte_eingabe_kommt_nicht_zurueck(welt, monkeypatch, geaendert):
    t = welt['ticket']
    prompt = t / '_runtime/prompt.json'
    # Modell schreibt optional in die Eingabe, nachdem der Worker sie umschrieb.
    fake = ('import pathlib, sys\np=pathlib.Path(sys.argv[1])\n'
            'text=p.read_text(encoding="utf-8")\n'
            'assert str(pathlib.Path.cwd()).replace("\\\\", "/") in text\n')
    if geaendert:
        fake += 'p.write_bytes((text + "\\ngeaendert").encode("utf-8"))\n'
    schreiben(t / 'eingabe_lauf.py', fake.encode())
    schreiben(prompt, ('Ticket: ' + t.as_posix()).encode())
    argv = [sys.executable, 'eingabe_lauf.py', str(prompt), '--prompt-file', str(prompt)]
    a = v.packen(argv, ticket_ordner=t)
    vorher = prompt.read_bytes()
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert prompt.read_bytes() == vorher + (b'\ngeaendert' if geaendert else b'')


@pytest.mark.parametrize('fall', ['unbekannt', 'wrapper_langer_lauf', 'wrapper_startfehler'])
def test_verschwundener_auftrag_endet_benannt(welt, monkeypatch, fall):
    argv, a = auftrag(welt)
    if fall in ('wrapper_langer_lauf', 'wrapper_startfehler'):
        liste = v._liste()
        args = dict(a, status_datei=str(welt['tmp'] / 'eigener-status.json'))
        daten = {'angaben': args, 'worker': '', 'zustand': 'offen',
                 'rechner': None, 'ablehnungen': []}
        class Prozess:
            def wait(self, **_kwargs):
                return 0
        with monkeypatch.context() as lokal:
            lokal.setattr(subprocess, 'Popen', lambda *_a, **_kw: Prozess())
            liste._start(a['auftrag'], daten)
        ordner = Path(daten['verzeichnis'])
        # V7/V8: Der Auftrag verbietet eine Stoppuhr fuer lebende Worker.
        # OS-Grenze simuliert einen langen, aber erfolgreichen Lauf: ein
        # gesetztes Timeout wuerde ihn abbrechen, ohne Timeout liefert er fertig.
        # Kein reales Warten, kein Prozess und keine erhoehte Frist im Test.
        def langer_lauf(*args, **kwargs):
            if fall == 'wrapper_startfehler':
                raise OSError('synthetischer Startfehler')
            if kwargs.get('timeout') is not None:
                raise subprocess.TimeoutExpired('worker', kwargs['timeout'])
            w.json_schreiben(Path(daten['angaben']['status_datei']),
                             {'zustand': 'fertig', 'grund': '', 'rechner': 'attrappe',
                              'zuweisung': daten['zuweisung']})
            return subprocess.CompletedProcess(args[0], 0)
        with monkeypatch.context() as lokal:
            lokal.setattr(subprocess, 'run', langer_lauf)
            lokal.setattr(sys, 'argv', [str(ordner / 'start.py'), 'worker'])
            exec(compile((ordner / 'start.py').read_text(encoding='utf-8'), str(ordner / 'start.py'), 'exec'),
                 {'__file__': str(ordner / 'start.py')})
        stand = liste.lage(a['auftrag'])
        assert stand['zustand'] == 'fertig'
        ende = json.loads((ordner / 'exit.json').read_text())
        if fall == 'wrapper_startfehler':
            assert 'Worker-Start' in stand['grund'] and 'OSError' in stand['grund']
            assert ende == {'code': 0, 'grund': stand['grund']}
            assert 'synthetischer' not in stand['grund'], 'Fremder Fehlertext bleibt oertlich'
        else:
            assert stand['grund'] == '', 'Lebender Worker darf nicht durch eine Stoppuhr enden'
            assert ende == {'code': 0, 'grund': ''}
        assert not stand['ablehnungen'], 'Wrapper darf keinen zweiten Modelllauf ausloesen'
        return
    monkeypatch.setattr(v, 'lage', lambda _: {'zustand': 'unbekannt', 'zuweisung': None,
                                            'rechner': None, 'ablehnungen': []})
    def nicht_warten(_):
        pytest.fail('Unbekannter Auftrag darf nicht weiter warten')
    with pytest.raises(v.VerteilerFehler, match='auftrag_verschwunden.*' + a['auftrag']):
        v.warten(a['auftrag'], ticket_ordner=welt['ticket'], puls_datei=None, pause=nicht_warten)
    assert v.packen(argv, ticket_ordner=welt['ticket'])['auftrag'] != a['auftrag']


def test_langer_pfad_in_der_vorgabe_kopie(welt, monkeypatch):
    t = welt['ticket']
    rel = '/'.join(['langer_ordner_' + 'x' * 26] * 3) + '/' + 'd' * 40 + '.txt'
    # V7: Langer echter Pfad statt Vorgabe einer inneren Namenslaenge.
    schreiben(t / rel, b'lang')
    _, a = auftrag(welt, {rel: 'gebaut'})
    w.git(t, 'push', '-q', str(welt['server']), a['eingabe'] + ':' + a['eingabe_ref'])
    original = subprocess.run
    gesehen = []

    def windows_grenze(*args, **kwargs):
        cmd = args[0]
        if cmd[0] == 'git' and 'checkout' in cmd:
            # Windows-MaxPath an der OS-Grenze nachstellen; Git bleibt echt.
            wo = Path(cmd[cmd.index('-C') + 1])
            gesehen.append(wo)
        return original(*args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', windows_grenze)
    args = dict(a, worker_klon=str(welt['klon']), arbeitsordner=str(t / '_runtime/verteiler'),
                status_datei=str(welt['tmp'] / 'status.json'))
    assert w.ausfuehren(args) == 0
    s = json.loads((welt['tmp'] / 'status.json').read_text())
    assert s['zustand'] == 'fertig', s
    assert len(gesehen) == 1
    assert not gesehen[0].exists(), 'Erfolgreicher Langpfad-Lauf raeumt seine Kopie'
    a.update(zuweisung=s['zuweisung'], ergebnis_ref=s['ref'])
    monkeypatch.setattr(v, 'lage', lambda _: dict(s, ablehnungen=[]))
    assert v.uebernehmen(a)[0] == 0
    assert (t / rel).read_bytes() == b'gebaut'


@pytest.mark.parametrize('zustand', ['fertig', 'abgebrochen'])
def test_beendeter_auftrag_blockiert_keinen_neuen(welt, monkeypatch, zustand):
    argv, a = auftrag(welt)
    monkeypatch.setattr(v, 'lage', lambda _: {'zustand': zustand, 'zuweisung': 'tot',
                                            'rechner': 'Test', 'ablehnungen': []})
    with pytest.raises(v.VerteilerFehler):
        v.warten(a['auftrag'], ticket_ordner=welt['ticket'], puls_datei=None)
    assert v.packen(argv, ticket_ordner=welt['ticket'])['auftrag'] != a['auftrag']


@pytest.mark.parametrize('fehler', ['status', 'aufraeumen'])
def test_statusfehler_nach_dem_schieben_beendet_den_lauf(welt, monkeypatch, fehler):
    _, a = auftrag(welt, {'offen.txt': 'fertiges Ergebnis'})
    original_status, original_commit = w._status, w.commit
    commits = []
    def status(p, **felder):
        if felder['zustand'] == 'fertig':
            raise PermissionError('Status belegt')
        return original_status(p, **felder)
    def commit(*args, **kwargs):
        commits.append(1)
        return original_commit(*args, **kwargs)
    if fehler == 'status':
        monkeypatch.setattr(w, '_status', status)
    else:
        def aufraeumen(_kopie):
            raise PermissionError('Kopie belegt')
        monkeypatch.setattr(w, '_raeumen', aufraeumen)
    monkeypatch.setattr(w, 'commit', commit)
    code, _ = worker(welt, a)
    assert code == 0
    assert commits == [1], 'Nach Ref-Nachweis darf kein Fehler-Ergebnis entstehen'
    ref = 'refs/ks-auftrag/' + a['auftrag'] + '/test-alloc'
    assert w.lesen(welt['server'], ref, 'offen.txt') == b'fertiges Ergebnis'
    meldung = json.loads(w.lesen(welt['server'], ref, w.META + '/ergebnis.json'))
    assert meldung['exit_code'] == 0


@pytest.mark.parametrize('form', ['posix', 'windows', 'json'])
def test_ersetzen_achtet_auf_pfadgrenze_und_schreibweise(welt, monkeypatch, form):
    alt, neu = 'C:/a/T', 'D:/b/K'
    quelle = {'posix': alt, 'windows': alt.replace('/', '\\'),
              'json': alt.replace('/', '\\\\')}[form]
    ziel = {'posix': neu, 'windows': neu.replace('/', '\\'),
            'json': neu.replace('/', '\\\\')}[form]
    trenner = {'posix': '/', 'windows': '\\', 'json': '\\\\'}[form]
    text = quelle + '.worktrees' + trenner + 'x ' + quelle + trenner + 'papier.md'
    assert w.ersetzen(text, {alt: neu}) == quelle + '.worktrees' + trenner + 'x ' + ziel + trenner + 'papier.md'
    unter = welt['ticket'] / 'unter'
    schreiben(unter / 'rel.txt', b'relativ')
    monkeypatch.chdir(unter)
    a = v.packen([sys.executable, '../adapter.py', '--papier-datei', 'rel.txt'], ticket_ordner=welt['ticket'])
    assert w.lesen(welt['ticket'], a['eingabe'], 'unter/rel.txt') == b'relativ'


def test_blinde_papiere_liegen_im_blinden_ordner(welt, monkeypatch):
    blind = welt['tmp'] / 'blind'
    schreiben(blind / 'papier.md', b'blindes Papier')
    argv, _ = auftrag(welt)
    argv += ['--workspace-root', str(blind), '--pruef-art', 'treue',
             '--papier-datei', str(blind / 'papier.md')]
    a = v.packen(argv, ticket_ordner=welt['ticket'])
    original = subprocess.run
    gesehen = []
    def modell(*args, **kwargs):
        if 'adapter.py' in args[0]:
            cmd = args[0]
            basis = Path(cmd[cmd.index('--workspace-root') + 1])
            papier = Path(cmd[cmd.index('--papier-datei') + 1])
            assert papier.parent == basis
            assert papier.read_bytes() == b'blindes Papier'
            gesehen.append(papier)
        return original(*args, **kwargs)
    monkeypatch.setattr(subprocess, 'run', modell)
    ergebnis(welt, a, monkeypatch)
    assert len(gesehen) == 1


@pytest.mark.parametrize('halb', [False, True])
def test_wiederfinden_bei_neuem_papierordner(welt, monkeypatch, halb):
    """Nachbar: neue_papierpfade prueft nur externe einzelne Beigaben."""
    t = welt['ticket']

    def vorbereiten(name, papier=b'Gleiches Papier'):
        root = t / '_runtime' / name
        schreiben(root / 'papier.md', papier)
        prompt = root / 'prompt.json'
        schreiben(prompt, json.dumps({
            'dateien': {(root / 'bericht.json').as_posix(): json.dumps({
                'papier': (root / 'papier.md').as_posix()}), 'offen.txt': 'Worker'},
            'stderr': (root / 'bericht.json').as_posix(),
        }).encode())
        argv = [sys.executable, 'adapter.py', '--prompt-file', str(prompt),
                '--workspace-root', str(root), '--control-root', str(root)]
        return root, argv

    erster, argv = vorbereiten('papier_pruefung_erster')
    a = v.packen(argv, ticket_ordner=t)
    if halb:
        ergebnis(welt, a, monkeypatch)
        original = w.atomar

        def abbrechen(p, daten):
            original(p, daten)
            if Path(p).name == 'bericht.json':
                raise OSError('Test-Unterbrechung nach Bericht')

        monkeypatch.setattr(w, 'atomar', abbrechen)
        with pytest.raises(OSError, match='Test-Unterbrechung'):
            v.uebernehmen(a)
        monkeypatch.setattr(w, 'atomar', original)
        assert (erster / 'bericht.json').exists()
    zweiter, argv2 = vorbereiten('papier_pruefung_zweiter')
    if halb:
        # Schon uebernommenes Papier im aktuellen Ordner: anderer Fingerabdruck,
        # aber genau das Ergebnis, waehrend offen.txt noch nicht geschrieben ist.
        schreiben(zweiter / 'bericht.json', (erster / 'bericht.json').read_bytes().replace(
            erster.as_posix().encode(), zweiter.as_posix().encode()))
        assert (t / 'offen.txt').read_bytes() == b'vorher\n'
    # Der alte temporaere Ordner ist beim neuen Aufruf nicht mehr vorhanden.
    for p in erster.iterdir():
        p.unlink()
    erster.rmdir()
    b = v.packen(argv2, ticket_ordner=t, nur_fortsetzen=halb)
    assert b is not None and b['auftrag'] == a['auftrag']
    _, anders = vorbereiten('papier_pruefung_geaendert', b'Anderes Papier')
    assert v.packen(anders, ticket_ordner=t)['auftrag'] != a['auftrag']
    if not halb:
        ergebnis(welt, b, monkeypatch)
    code, stdout, stderr = v.uebernehmen(b, pause=begrenzte_pause())
    assert code == 0
    assert (t / 'offen.txt').read_bytes() == b'Worker'
    bericht = zweiter / 'bericht.json'
    assert json.loads(bericht.read_text()) == {'papier': (zweiter / 'papier.md').as_posix()}
    assert bericht.as_posix() in stderr
    assert erster.as_posix() not in stdout + stderr
    assert not erster.exists(), 'Rueckgabe darf den alten Ordner nicht wiederherstellen'
    _, dauerhaft1 = vorbereiten('dauerhaft_eins')
    _, dauerhaft2 = vorbereiten('dauerhaft_zwei')
    assert (v.packen(dauerhaft1, ticket_ordner=t)['auftrag'] !=
            v.packen(dauerhaft2, ticket_ordner=t)['auftrag'])


def test_wiederfinden_bei_neuen_papierpfaden(welt):
    def packen(nr):
        papier = welt['tmp'] / ('papier-' + nr + '.md')
        schreiben(papier, b'Gleicher Inhalt')
        prompt = welt['tmp'] / ('prompt-' + nr + '.md')
        schreiben(prompt, ('Pruefe ' + papier.as_posix()).encode())
        return v.packen([sys.executable, 'adapter.py', '--prompt-file', str(prompt),
                         '--papier-datei', str(papier)], ticket_ordner=welt['ticket'])
    a, b = packen('eins'), packen('zwei')
    assert a['auftrag'] == b['auftrag']
    papier = welt['tmp'] / 'papier-zwei.md'
    schreiben(papier, b'Anderer Inhalt')
    prompt = welt['tmp'] / 'prompt-zwei.md'
    c = v.packen([sys.executable, 'adapter.py', '--prompt-file', str(prompt),
                  '--papier-datei', str(papier)], ticket_ordner=welt['ticket'])
    assert c['auftrag'] != a['auftrag'], 'Normalisierung darf Inhalte nicht ignorieren'

    # Der Wahl-Grund aendert sich mit dem Kontostand: er reist mit, macht aber
    # keinen neuen Auftrag (sonst doppelter bezahlter Lauf).
    def mit_grund(grund):
        return v.packen([sys.executable, 'adapter.py', '--prompt-file', str(prompt),
                         '--wahl-grund', grund], ticket_ordner=welt['ticket'])
    erster, zweiter = mit_grund('Wahl kontra: 1 übersprungen'), mit_grund('Wahl kontra: 2 übersprungen')
    assert erster['auftrag'] == zweiter['auftrag']
    assert erster['fingerabdruck'] == zweiter['fingerabdruck']
    paket = json.loads(w.lesen(welt['ticket'], erster['eingabe'], w.META + '/auftrag.json'))
    assert paket['argv'][-2:] == ['--wahl-grund', 'Wahl kontra: 1 übersprungen']


@pytest.mark.parametrize('helfer', [False, True])
def test_abgelehnter_lauf_raeumt_seine_kopie(welt, monkeypatch, helfer):
    argv, _ = auftrag(welt)
    if helfer:
        argv.append('--helfer-lauf')
    a = v.packen(argv, ticket_ordner=welt['ticket'])
    original = w.holen
    gesehen = []
    def holen(wo, *_args):
        gesehen.append(Path(wo))
        raise w.TransportFehler('Test-Holen fehlgeschlagen')
    monkeypatch.setattr(w, 'holen', holen)
    code, s = worker(welt, a)
    # Seit d1e80ec5e: 76 fuer gescheitertes Holen; 75 nur fuer volle Last-Warteschlange.
    assert code == 76 and s['zustand'] == 'abgelehnt'
    assert len(gesehen) == 1 and not gesehen[0].exists()
    monkeypatch.setattr(w, 'holen', original)
    # An der Systemgrenze der oertlichen Lastmessung den angefragten Rang sehen.
    echt_modul = w.modul
    stellen = []
    def modul(*args):
        m = echt_modul(*args)
        if args[1] == '_verteiler_start':
            anfragen = m.anfragen
            def anfrage(stelle, *a, **kw):
                stellen.append(stelle)
                return anfragen(stelle, *a, **kw)
            m.anfragen = anfrage
        return m
    monkeypatch.setattr(w, 'modul', modul)
    assert worker(welt, a)[0] == 0
    assert stellen == ['helfer' if helfer else 'cli_adapter']


@pytest.mark.parametrize('fall', ['neu', 'geaendert', 'geloescht'])
def test_ignorierte_ergebnisse_gehen_nicht_verloren(welt, monkeypatch, fall):
    t = welt['ticket']
    schreiben(t / '.gitignore', b'_runtime/\nprodukte/\n*.pyc\n__pycache__/\n.pytest_cache/\n')
    produkt = t / 'produkte/neu.bin'
    if fall != 'neu':
        schreiben(produkt, b'Alter Inhalt')
    # V7 / Audit-Regel b: neues ignoriertes Produkt ist ausdrueckliches Ausgabeziel.
    extra = ('--out-dir', str(t/'produkte')) if fall == 'neu' else ()
    argv, a = auftrag(welt, {'produkte/neu.bin': None if fall == 'geloescht' else 'Ergebnis',
                             '__pycache__/x.pyc': 'Nebenprodukt',
                             '.pytest_cache/v/cache/nodeids': 'Nebenprodukt'}, extra=extra)
    if fall != 'neu':
        argv += ['--stand-ordner', str(produkt)]
        a = v.packen(argv, ticket_ordner=t)
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    if fall == 'geloescht':
        assert not produkt.exists()
    else:
        assert produkt.read_bytes() == b'Ergebnis'
    assert not (t / '__pycache__/x.pyc').exists()
    assert not (t / '.pytest_cache').exists()


def test_geheimnis_in_ungeschobenem_commit(welt):
    t = welt['ticket']
    # Nur synthetischer Treffer im Wegwerf-Repo; nie echte Zugangsdaten lesen.
    erfunden = 'sk-' + 'Q7' * 15
    schreiben(t / 'historisch.txt', erfunden.encode())
    git(t, 'add', 'historisch.txt')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Noch nicht veroeffentlicht')
    commit = git(t, 'rev-parse', 'HEAD')
    git(t, 'rm', 'historisch.txt')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Wieder entfernt')
    argv, _ = auftrag(welt)
    code, out, err = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 3 and not out
    assert 'historisch.txt' in err and commit in err and erfunden not in err
    assert git(welt['server'], 'for-each-ref') == ''


def test_atomare_akten_wiederholen_windows_sperren(welt, monkeypatch):
    """OS-Naht: kurz lesegesperrte Akte bleibt atomar und wiederauffindbar."""
    original_replace, original_read = w.os.replace, Path.read_text
    schreiben_versuche, lesen_versuche, pausen = [], [], []

    def ersetzen(quelle, ziel):
        if Path(ziel).suffix == '.json':
            schreiben_versuche.append(1)
            if len(schreiben_versuche) <= 2:
                raise PermissionError('Leser haelt die Akte')
        return original_replace(quelle, ziel)

    def lesen(p, *args, **kwargs):
        if p.parent.name == 'verteiler' and p.suffix == '.json':
            lesen_versuche.append(1)
            if len(lesen_versuche) <= 2:
                raise PermissionError('Schreiber haelt die Akte')
        return original_read(p, *args, **kwargs)

    monkeypatch.setattr(w.os, 'replace', ersetzen)
    monkeypatch.setattr(Path, 'read_text', lesen)
    monkeypatch.setattr(w.time, 'sleep', pausen.append)
    argv, a = auftrag(welt)
    assert v.packen(argv, ticket_ordner=welt['ticket'])['auftrag'] == a['auftrag']
    assert len(schreiben_versuche) >= 3 and len(lesen_versuche) >= 3
    assert len(pausen) == 4
    assert not list((welt['ticket'] / '_runtime/verteiler').glob('.verteiler-*'))


@pytest.mark.parametrize('fall', ['runtime', 'verschachtelt', 'nicht_ignoriert', 'gitlink'])
def test_git_repo_im_ignorierten_ordner_sperrt_das_packen_nicht(welt, monkeypatch, fall):
    t = welt['ticket']
    ignoriert = fall in ('runtime', 'verschachtelt')
    rel = '_runtime/klon' if fall == 'runtime' else 'neu/klon'
    if fall == 'verschachtelt':
        # Git muss auch unter einem neuen, selbst nicht ignorierten Ordner filtern.
        schreiben(t / '.git/info/exclude', b'neu/klon/\n')
    repo = t / rel
    repo.mkdir(parents=True)
    git(repo, 'init', '-q')
    schreiben(repo / 'eingabe.txt', b'genannte Eingabe')
    schreiben(repo / 'ungenannt.txt', b'reist nicht mit')
    git(repo, 'add', '.')
    git(repo, '-c', 'user.name=T', '-c', 'user.email=t@local',
        '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Test')
    if fall == 'gitlink':
        git(t, 'add', rel)
        # Auch ignoriert bleibt ein bereits vorgemerkter Gitlink ein Hindernis.
        schreiben(t / '.git/info/exclude', (rel + '/\n').encode())
    head = git(t, 'rev-parse', 'HEAD')
    index = Path(w.textgit(t, 'rev-parse', '--path-format=absolute', '--git-path', 'index'))
    index_vorher = index.read_bytes()
    prompt = t / '_runtime/prompt.json'
    schreiben(prompt, json.dumps({'dateien': {}, 'stderr': '',
                                 'hinweis': 'Lies "' + (repo / 'eingabe.txt').as_posix() + '".'}).encode())
    argv = [sys.executable, 'adapter.py', '--prompt-file', str(prompt)]
    if not ignoriert:
        with pytest.raises(v.VerteilerFehler, match=rel):
            v.packen(argv, ticket_ordner=t)
        with pytest.raises(w.TransportFehler, match=rel):
            w.commit(t, {}, [head], schnappschuss=True)
        return
    with monkeypatch.context() as m:
        echt_walk = w.os.walk

        def walk(wo, *args, **kwargs):
            assert not Path(wo).resolve().is_relative_to(t), 'Ticket-Packseite durchsucht Ordner'
            return echt_walk(wo, *args, **kwargs)

        m.setattr(w.os, 'walk', walk)
        # Beide Schutzstellen muessen ignorierte Repos auslassen, nicht nur packen.
        w.commit(t, {}, [head], schnappschuss=True)
        a = v.packen(argv, ticket_ordner=t)
    namen = git(t, 'ls-tree', '-r', '--name-only', a['eingabe']).splitlines()
    assert all('.git' not in Path(p).parts for p in namen)
    assert rel + '/ungenannt.txt' not in namen
    assert w.lesen(t, a['eingabe'], rel + '/eingabe.txt') == b'genannte Eingabe'
    assert git(t, 'rev-parse', 'HEAD') == head
    assert index.read_bytes() == index_vorher
    assert (repo / 'eingabe.txt').read_bytes() == b'genannte Eingabe'
    ergebnis(welt, a, monkeypatch)
    assert v.uebernehmen(a)[0] == 0
    assert (repo / 'eingabe.txt').read_bytes() == b'genannte Eingabe'


@pytest.mark.parametrize('mit_commit', [False, True])
@pytest.mark.parametrize('ordner', ['fremd', '_runtime/fremd'])
def test_git_ordner_in_den_ergebnissen(welt, monkeypatch, mit_commit, ordner):
    t = welt['ticket']
    programm = ('import os, pathlib, subprocess\n'
                'schutz = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}\n'
                f'p=pathlib.Path({ordner!r}); p.mkdir(parents=True)\n'
                'subprocess.run(["git", "init", "-q", str(p)], check=True, **schutz)\n'
                '(p/"nutz.txt").write_text("gerettet")\n'
                'pathlib.Path("weiter.txt").write_text("fertig")\n')
    if mit_commit:
        programm += ('subprocess.run(["git", "-C", str(p), "add", "."], check=True, **schutz)\n'
                     'subprocess.run(["git", "-C", str(p), "-c", "user.name=T", '
                     '"-c", "user.email=t@local", "-c", "core.hooksPath=NUL", '
                     '"commit", "-qm", "Test"], check=True, **schutz)\n')
    schreiben(t / 'modell.py', programm.encode())
    # V7 / Audit-Regel b: auch der neue ignorierte Repo-Ordner braucht ein Ausgabeziel.
    argv = [sys.executable, 'modell.py', '--out-dir', str(t/ordner)]
    a = v.packen(argv, ticket_ordner=t)
    ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    ziel = t / ordner
    assert (ziel / 'nutz.txt').read_text() == 'gerettet'
    assert (t / 'weiter.txt').read_text() == 'fertig'
    assert not (ziel / '.git').exists()
    assert ordner in stderr
    # Auch Beigaben lassen Git-Verwaltung aus; Ticket-Repos werden benannt.
    bei = v._beigabe(ziel, False, lambda _: False)
    assert all('.git' not in Path(p).parts for p in bei['dateien'])
    repo = t / 'eingabe-repo'
    repo.mkdir()
    git(repo, 'init', '-q')
    schreiben(repo / 'normal.txt', b'Inhalt')
    bei = v._beigabe(repo, False, lambda _: False)
    assert bei['dateien'] == {'normal.txt': 'SW5oYWx0'}
    with pytest.raises((v.VerteilerFehler, w.TransportFehler), match='eingabe-repo'):
        v.packen(argv, ticket_ordner=t)


def test_vorhandene_ignorierte_datei_ist_kein_konflikt(welt, monkeypatch, capsys):
    t = welt['ticket']
    schreiben(t / '.gitignore', b'_runtime/\n*.privat\n')
    schreiben(t / 'bericht.privat', b'oertlich')
    # V7 / Audit-Regel b: genanntes Ausgabeziel, aber keine mitgereiste Eingabe.
    _, a = auftrag(welt, {'bericht.privat': 'Worker', 'zusatz.txt': 'fertig'},
                   extra=('--out-dir', str(t/'bericht.privat')))
    ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    ziel = t / '_runtime/verteiler' / a['auftrag'] / 'bericht.privat'
    assert code == 0
    assert (t / 'bericht.privat').read_bytes() == b'oertlich'
    assert ziel.read_text() == 'Worker'
    assert (t / 'zusatz.txt').read_text() == 'fertig'
    meldung = stderr + capsys.readouterr().err
    assert 'bericht.privat' in meldung and ziel.as_posix() in meldung


@pytest.mark.parametrize('restauriert', [False, True])
def test_halbes_uebernehmen_mit_loeschung(welt, monkeypatch, restauriert):
    t = welt['ticket']
    schreiben(t / 'offen.txt', b'ungesichert')
    schreiben(t / 'neu.txt', b'neu')
    argv, a = auftrag(welt, {'neu.txt': None, 'offen.txt': 'vorher\n', 'z.txt': 'fertig'})
    ergebnis(welt, a, monkeypatch)
    original = w.atomar
    def abbrechen(p, d):
        if Path(p).name == 'z.txt':
            raise OSError('Unterbrechung')
        original(p, d)
    monkeypatch.setattr(w, 'atomar', abbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', original)
    if restauriert:
        schreiben(t / 'neu.txt', b'neu')
    assert v.packen(argv, ticket_ordner=t)['auftrag'] == a['auftrag']
    assert v.uebernehmen(a)[0] == 0
    assert not (t / 'neu.txt').exists()
    assert (t / 'offen.txt').read_bytes() == b'vorher\n'


def test_genannte_datei_in_anderer_grossschreibung(welt):
    t = welt['ticket']
    p = t / '_runtime/Eingabe.txt'
    schreiben(p, b'benoetigt')
    prompt = t / '_runtime/auftrag.txt'
    schreiben(prompt, ('Lies ' + p.as_posix().swapcase() + '.').encode())
    a = v.packen([sys.executable, 'adapter.py', '--prompt-file', str(prompt)], ticket_ordner=t)
    assert w.lesen(t, a['eingabe'], '_runtime/Eingabe.txt') == b'benoetigt'


def test_veroeffentlichte_geschichte_wird_nicht_geprueft(welt, monkeypatch):
    t = welt['ticket']
    git(t, 'push', '-q', 'origin', 'HEAD:refs/heads/main')
    head = git(t, 'rev-parse', 'HEAD')
    git(t, 'update-ref', 'refs/remotes/origin/main', head)
    server_arbeit = welt['tmp'] / 'server-arbeit'
    git(welt['tmp'], 'clone', '-q', str(welt['server']), str(server_arbeit))
    git(server_arbeit, 'checkout', '-q', 'main')
    schreiben(server_arbeit / 'spaeter.txt', b'Server weiter')
    git(server_arbeit, 'add', 'spaeter.txt')
    git(server_arbeit, '-c', 'user.name=T', '-c', 'user.email=t@local',
        '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Server')
    git(server_arbeit, 'push', '-q', 'origin', 'HEAD:refs/heads/main')
    git(welt['server'], 'symbolic-ref', 'HEAD', 'refs/heads/main')
    spitze = git(server_arbeit, 'rev-parse', 'HEAD')
    assert subprocess.run(['git', '-C', str(t), 'cat-file', '-e', spitze],
                          capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=SCHUTZ_S, **verborgen_kwargs()).returncode != 0
    # Server-Spitze fehlt wirklich; keine Attrappe fuer cat-file.
    echt = w.git
    def naht(wo, *args, **kw):
        if args[0] == 'diff-tree':
            pytest.fail('Veroeffentlichte Geschichte erneut gelesen')
        return echt(wo, *args, **kw)
    monkeypatch.setattr(w, 'git', naht)
    refs = git(t, 'show-ref')
    fetch_head = t / '.git/FETCH_HEAD'
    vorher = fetch_head.read_bytes() if fetch_head.exists() else None
    v._oertliche_commits_pruefen({'ticket_ordner': str(t), 'server': str(welt['server']), 'head': head, 'origin_main': head})
    assert git(t, 'show-ref') == refs
    assert (fetch_head.read_bytes() if fetch_head.exists() else None) == vorher


@pytest.mark.parametrize('richtung', ['ordner_datei', 'datei_ordner'])
@pytest.mark.parametrize('stoerung', ['keine', 'fremd', 'abbruch'])
def test_ordner_wird_zur_datei_und_umgekehrt(welt, monkeypatch, richtung, stoerung):
    t = welt['ticket']
    ordner = richtung == 'ordner_datei'
    schreiben(t / ('pkg/x.py' if ordner else 'pkg'), b'alt')
    git(t, 'add', 'pkg')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Ausgangsform')
    programm = ('import pathlib\np=pathlib.Path("pkg")\n' +
                ('(p/"x.py").unlink(); p.rmdir(); p.write_text("neu")\n' if ordner else
                 'p.unlink(); p.mkdir(); (p/"x.py").write_text("neu")\n'))
    schreiben(t / 'fake.py', programm.encode())
    argv, a = auftrag(welt)
    ergebnis(welt, a, monkeypatch)
    if stoerung == 'fremd':
        if ordner:
            schreiben(t / 'pkg/fremd.txt', b'behalten')
            schreiben(t / '.git/info/exclude', b'pkg/fremd.txt\n')
        else:
            schreiben(t / 'pkg', b'fremd')
        with pytest.raises(v.VerteilerFehler, match='verteiler_konflikt.*pkg'):
            v.uebernehmen(a)
        assert (t / ('pkg/x.py' if ordner else 'pkg')).read_bytes() == (b'alt' if ordner else b'fremd')
        if ordner:
            assert (t / 'pkg/fremd.txt').read_bytes() == b'behalten'
        return
    if stoerung == 'abbruch':
        echt = w.atomar
        def abbrechen(p, daten):
            if Path(p).name != a['auftrag'] + '.json':
                raise OSError('Unterbrechung vor Schreiben')
            return echt(p, daten)
        with monkeypatch.context() as m:
            m.setattr(w, 'atomar', abbrechen)
            with pytest.raises(OSError, match='Unterbrechung'):
                v.uebernehmen(a)
        assert v.packen(argv, ticket_ordner=t)['auftrag'] == a['auftrag']
    assert v.uebernehmen(a)[0] == 0
    assert (t / ('pkg' if ordner else 'pkg/x.py')).read_bytes() == b'neu'
    assert v.uebernehmen(a)[0] == 0


@pytest.mark.parametrize('schema', ['http', 'https'])
def test_zugangsdaten_der_server_adresse_reisen_nicht(welt, monkeypatch, schema):
    t = welt['ticket']
    kennwort = 'nur-erfundenes-passwort'
    sauber = schema + '://example.invalid/repo.git'
    adresse = schema + '://testbenutzer:' + kennwort + '@example.invalid/repo.git'
    git(t, 'remote', 'set-url', 'origin', adresse)
    config = json.loads(welt['config'].read_text())
    config['transport_server'] = adresse
    welt['config'].write_text(json.dumps(config))
    argv, _ = auftrag(welt)
    echt = w.git
    def git_grenze(wo, *args, **kw):
        # Nur die Netzadresse wird am Git-Rand auf den Wegwerf-Server abgebildet.
        assert adresse not in args
        netz = args[0] in ('fetch', 'push', 'ls-remote')
        return echt(wo, *(str(welt['server']) if netz and x == sauber else x for x in args), **kw)
    monkeypatch.setattr(w, 'git', git_grenze)
    def einreichen(kennung, angaben):
        assert kennwort not in json.dumps(angaben)
        assert angaben['server'] == sauber
        assert w.ausfuehren(angaben, pause=begrenzte_pause()) == 0
    monkeypatch.setattr(v, 'einreichen', einreichen)
    monkeypatch.setattr(v, 'warten', lambda *args, **kw: json.loads((t / '_runtime/verteiler' / (args[0] + '.json')).read_text()))
    # Statt eigener Liste: Ergebnisabholung prueft den nachgewiesenen Worker-Ref.
    def abholen(a, **kw):
        status = json.loads((welt['tmp'] / 'arbeit/status' / (a['auftrag'] + '.json')).read_text())
        a['zuweisung'], a['ergebnis_ref'] = status['zuweisung'], status['ref']
        monkeypatch.setattr(v, 'lage', lambda _: dict(status, ablehnungen=[]))
        return echt_uebernehmen(a, **kw)
    echt_uebernehmen = v.uebernehmen
    monkeypatch.setattr(v, 'uebernehmen', abholen)
    # Beobachtung vor dem Loeschen der eigenen Kopie: .git/config ist sauber.
    echt_raeumen = w._raeumen
    def raeumen(p):
        if (Path(p) / '.git/config').exists():
            config = (Path(p) / '.git/config').read_text()
            assert kennwort not in config and sauber in config
        return echt_raeumen(p)
    monkeypatch.setattr(w, '_raeumen', raeumen)
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 0, stderr
    assert kennwort not in stdout + stderr
    for p in (t / '_runtime/verteiler').glob('*.json'):
        assert kennwort not in p.read_text()
    for nummer, adresse_unveraendert in enumerate(('git@host:repo.git', str(welt['server']))):
        # Neuer Auftrag statt Wiederfinden des vorigen Servers.
        schreiben(t / 'unterschied.txt', str(nummer).encode())
        assert v.packen(argv, ticket_ordner=t, server=adresse_unveraendert)['server'] == adresse_unveraendert


def test_veralteter_tracking_zweig_ist_kein_nachweis(welt):
    t = welt['ticket']
    basis = git(t, 'rev-parse', 'HEAD')
    # Ausschliesslich synthetisches Scanner-Testmaterial, kein echter Schluessel.
    schreiben(t / 'alt.txt', ('ghp_' + 'A' * 36).encode())
    git(t, 'add', 'alt.txt')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Oertlicher Altstand')
    alt = git(t, 'rev-parse', 'HEAD')
    git(t, 'update-ref', 'refs/remotes/origin/entfernt', alt)
    (t / 'alt.txt').unlink()
    git(t, 'add', '-u')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Wieder sauber')
    git(t, 'push', '-q', 'origin', basis + ':refs/heads/main')
    argv, _ = auftrag(welt)
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
    assert code == 3 and not stdout, stderr
    assert 'alt.txt' in stderr
    assert git(welt['server'], 'for-each-ref', '--format=%(refname)') == 'refs/heads/main'


@pytest.mark.parametrize('vorher_geloescht', [False, True])
def test_geloeschte_datei_ist_nicht_sauber(welt, monkeypatch, vorher_geloescht):
    t = welt['ticket']
    if vorher_geloescht:
        (t / 'weg.txt').unlink()
    argv, a = auftrag(welt, {'offen.txt': 'Worker', 'zusatz.txt': 'neu'})
    ergebnis(welt, a, monkeypatch)
    original = w.atomar
    geschrieben = []
    def abbrechen(p, d):
        if Path(p).suffix != '.json':
            if geschrieben:
                raise OSError('Unterbrechung')
            geschrieben.append(p)
        original(p, d)
    monkeypatch.setattr(w, 'atomar', abbrechen)
    with pytest.raises(OSError, match='Unterbrechung'):
        v.uebernehmen(a)
    monkeypatch.setattr(w, 'atomar', original)
    if vorher_geloescht:
        schreiben(t / 'weg.txt', b'weg\n')
    else:
        (t / 'weg.txt').unlink()
    assert v.packen(argv, ticket_ordner=t)['auftrag'] != a['auftrag']


@pytest.mark.parametrize('hinweis', ['_runtime/verteiler', '_runtime/verteiler/status/lauf.json',
                                    '.git', '.git/config', 'unter/.git/config'])
def test_genannte_ablage_und_git_reisen_nicht_mit(welt, hinweis):
    t = welt['ticket']
    if not hinweis.startswith('.git'):
        schreiben(t / hinweis / 'beleg.txt' if '.' not in Path(hinweis).name else t / hinweis, b'Verwaltung')
    prompt = t / '_runtime/auftrag.json'
    schreiben(prompt, json.dumps({'dateien': {}, 'stderr': 'Hinweis: ' + str(t / hinweis)}).encode())
    argv = [sys.executable, 'adapter.py', '--prompt-file', str(prompt)]
    a = v.packen(argv, ticket_ordner=t)
    assert not any(p == hinweis or p.startswith(hinweis + '/') for p in a['summen'])
    assert not any(p == hinweis or p.startswith(hinweis + '/') for p in a['runtime_ziele'])
    # Eine echte Akten-Aenderung darf keinen zweiten Modell-Auftrag erzeugen.
    a['ablehnungen'].append({'grund': 'Test-Aenderung'})
    v._akte_schreiben(a)
    wieder = v.packen(argv, ticket_ordner=t)
    assert wieder['auftrag'] == a['auftrag']
    assert wieder['fingerabdruck'] == a['fingerabdruck']


@pytest.mark.parametrize('offen', [False, True])
def test_ordner_am_loeschziel_ist_konflikt(welt, monkeypatch, offen):
    t = welt['ticket']
    if offen:
        schreiben(t / 'weg.txt', b'offene Aenderung')
    _, a = auftrag(welt, {'weg.txt': None, 'offen.txt': 'Ergebnis'})
    ergebnis(welt, a, monkeypatch)
    (t / 'weg.txt').unlink()
    schreiben(t / 'weg.txt/fremd.txt', b'fremder Inhalt')
    with pytest.raises(v.VerteilerFehler, match='verteiler_konflikt.*weg.txt'):
        v.uebernehmen(a)
    assert (t / 'offen.txt').read_bytes() == b'vorher\n'
    assert (t / 'weg.txt/fremd.txt').read_bytes() == b'fremder Inhalt'
    assert a['zustand'] == 'offen'
    assert git(t, 'ls-remote', str(welt['server']), a['ergebnis_ref'])


def test_repo_neben_der_ablage_wird_erkannt(welt, monkeypatch):
    t = welt['ticket']
    neben = '_runtime/verteiler-aehnlich/repo'
    # Ignorierter Kandidat beginnt selbst mit dem Verwaltungs-Praefix;
    # ein pauschal ignoriertes _runtime/ wuerde den Randfall verdecken.
    schreiben(t / '.gitignore', b'_runtime/verteiler/\n_runtime/verteiler-aehnlich/\n')
    schreiben(t / '_runtime/marker.txt', b'versionierter Runtime-Pfad')
    git(t, 'add', '-f', '_runtime/marker.txt')
    git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Runtime im HEAD')
    # GitHub-Groessennaht: kein echter grosser Cache fuer diesen Randfall.
    monkeypatch.setattr(w, 'DATEI_GRENZE', 4096)
    programm = ('import os, pathlib, subprocess\n'
                'schutz = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}\n'
                f'p=pathlib.Path({neben!r}); p.mkdir(parents=True)\n'
                'subprocess.run(["git", "init", "-q", str(p)], check=True, '
                'stdin=subprocess.DEVNULL, timeout=60, **schutz)\n'
                '(p/"gross.bin").write_bytes(b"x" * 4097)\n'
                'pathlib.Path("fertig.txt").write_text("Bau-Ergebnis")\n')
    schreiben(t / 'modell.py', programm.encode())
    a = v.packen([sys.executable, 'modell.py'], ticket_ordner=t)
    s = ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 0, stderr
    assert (t / 'fertig.txt').read_text() == 'Bau-Ergebnis'
    assert neben in stderr and 'Git-Verwaltung ausgelassen' in stderr
    assert (Path(s['kopie']) / neben / 'gross.bin').is_file()
    assert not (t / neben).exists()


@pytest.mark.parametrize('lesefehler', ['nicht_datei', 'lesen'])
def test_unlesbare_datei_gilt_nicht_als_geloescht(welt, monkeypatch, lesefehler):
    t = welt['ticket']
    _, a = auftrag(welt, {'offen.txt': 'Modell-Ergebnis', 'weg.txt': None})
    echt_inhalte = w.inhalte
    echt_datei, echt_lesen = Path.is_file, Path.read_bytes
    gesehen = []

    def inhalte_naht(wo, pfade, **kwargs):
        # OS-Lesegrenze erst beim Einsammeln des fertigen Ergebnisbaums.
        # Hier kein echter Long-Path-Ausloeser: LongPathsEnabled ist an.
        with monkeypatch.context() as m:
            def betroffen(p):
                return p == Path(wo) / 'offen.txt'
            def lesen(p):
                if betroffen(p):
                    gesehen.append(p)
                    raise OSError('simulierter OS-Lesefehler')
                return echt_lesen(p)
            if lesefehler == 'nicht_datei':
                m.setattr(Path, 'is_file', lambda p: False if betroffen(p) else echt_datei(p))
            m.setattr(Path, 'read_bytes', lesen)
            return echt_inhalte(wo, pfade, **kwargs)

    monkeypatch.setattr(w, 'inhalte', inhalte_naht)
    s = ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert code == 1, stderr
    assert 'Workerfehler nach Modellstart' in stderr
    assert all(wort in stderr for wort in ('offen.txt', s['rechner'], s['kopie']))
    assert Path(s['kopie']).is_dir()
    assert (Path(s['kopie']) / 'offen.txt').read_bytes() == b'Modell-Ergebnis'
    assert (t / 'offen.txt').read_bytes() == b'vorher\n'
    assert (t / 'weg.txt').read_bytes() == b'weg\n'
    assert gesehen, 'Leseversuch fuer vorhandenen Baum-Eintrag fehlt'


@pytest.mark.parametrize('fall', ['gross', 'runtime', 'symlink', 'genannt', 'versioniert', 'geheimnis'])
def test_ungeeignetes_nebenprodukt_kostet_nicht_das_ergebnis(welt, monkeypatch, fall):
    t = welt['ticket']
    neben = '_runtime/cache.bin' if fall == 'runtime' else 'produkte/cache.bin'
    schreiben(t / '.gitignore', b'_runtime/\nprodukte/\n')
    if fall in ('genannt', 'versioniert'):
        schreiben(t / neben, b'vorher')
    if fall == 'versioniert':
        git(t, 'add', '-f', neben)
        git(t, '-c', 'core.hooksPath=NUL', 'commit', '-qm', 'Versionierte Eingabe')
    # Naht an der GitHub-Grenze: 4096 statt 100 MiB, keine grosse Testlast.
    # setattr raising=False erlaubt Verify RED auch ohne die neue Konstante.
    monkeypatch.setattr(w, 'DATEI_GRENZE', 4096, raising=False)
    # Synthetischen Treffer erst beim Modell zusammensetzen, nicht im Eingabecode.
    inhalt = '("ghp_" + "A" * 36 + "\\n")' if fall == 'geheimnis' else repr('x')
    programm = ('import pathlib\n'
                f'p=pathlib.Path({neben!r}); p.parent.mkdir(parents=True, exist_ok=True)\n'
                f'p.write_text({inhalt} + "x" * 4097)\n'
                'pathlib.Path("fertig.txt").write_text("Bau-Ergebnis")\n')
    schreiben(t / 'modell.py', programm.encode())
    argv = [sys.executable, 'modell.py']
    if fall == 'genannt':
        argv += ['--stand-ordner', str(t / neben)]
    a = v.packen(argv, ticket_ordner=t)
    original_read, original_link = Path.read_bytes, Path.is_symlink

    def lesen(p):
        if p.name == 'cache.bin' and p.is_relative_to(welt['tmp'] / 'arbeit'):
            pytest.fail('Uebergrosses Nebenprodukt vor der Groessenentscheidung ganz gelesen')
        return original_read(p)

    monkeypatch.setattr(Path, 'read_bytes', lesen)
    if fall == 'symlink':
        # OS-Naht ohne Windows-Symlinkprivileg; nur die Worker-Datei ist verknuepft.
        monkeypatch.setattr(Path, 'is_symlink', lambda p: (
            p.name == 'cache.bin' and p.is_relative_to(welt['tmp'] / 'arbeit')) or original_link(p))
        original_readlink = w.os.readlink
        monkeypatch.setattr(w.os, 'readlink', lambda p: 'nicht-mitnehmen' if Path(p).name == 'cache.bin'
                            else original_readlink(p))
    s = ergebnis(welt, a, monkeypatch)
    code, _, stderr = v.uebernehmen(a)
    assert Path(s['kopie']).exists()
    assert (Path(s['kopie']) / neben).exists()
    # V7 / Audit-Regel b: genanntes IGNORIERTES Nebenprodukt bleibt allein
    # zurueck; versionierte Dateien bleiben dagegen Pflicht und scheitern laut.
    if fall in ('versioniert', 'geheimnis'):
        assert code == (3 if fall == 'geheimnis' else 1), stderr
        assert not (t / 'fertig.txt').exists()
    else:
        assert code == 0, stderr
        assert (t / 'fertig.txt').read_text() == 'Bau-Ergebnis'
        if fall == 'genannt':
            assert (t / neben).read_bytes() == b'vorher'
        else:
            assert not (t / neben).exists()
        assert all(wort in stderr for wort in (neben, s['rechner'], s['kopie']))


# --- SYS-RECHNERFREI-01 E3: Halt und Abbruch --------------------------------

def laufender_auftrag(welt, nr, name):
    """Echter Worker der Attrappe, dessen Modell bis zum Abbruch laeuft."""
    from tests._warten import warte_bis
    t = welt['ticket']
    git(t, 'checkout', '-q', '-B', 'ticket/' + nr + '-probe')
    schreiben(t / 'fake.py',
              b'import json, os, pathlib, sys, time\n'
              b'a=json.load(sys.stdin)\n'
              b'pathlib.Path(a["marke"]).write_text(str(os.getpid()))\n'
              b'time.sleep(600)\n')
    marke = welt['tmp'] / (name + '.laeuft')
    prompt = t / '_runtime' / name
    schreiben(prompt, json.dumps({'marke': marke.as_posix()}).encode())
    a = v.packen([sys.executable, 'adapter.py', '--prompt-file', str(prompt)], ticket_ordner=t)
    w.git(t, 'push', '-q', str(welt['server']), a['eingabe'] + ':' + a['eingabe_ref'])
    v.einreichen(a['auftrag'], dict(a, worker_klon=str(welt['klon']),
                                    arbeitsordner=str(welt['tmp'] / 'arbeit'),
                                    status_datei=str(welt['tmp'] / (name + '.status'))))
    pid = warte_bis(lambda: marke.exists() and marke.read_text(), SCHUTZ_S, 'Modell startet nicht')
    griff = halte(int(pid))  # H7: Todesbeweis am gehaltenen Griff, nicht an der Nummer.
    assert griff.zustand() == LEBT, griff.meldung()
    return a, griff


def akte(welt, a):
    pfad = welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')
    return json.loads(pfad.read_text(encoding='utf-8'))


def test_abbrechen_ticket_nur_eigenes_ticket(welt, capsys):
    fremd, fremder_prozess = laufender_auftrag(welt, '4711', 'fremd.json')
    eigen, eigener_prozess = laufender_auftrag(welt, '5547', 'eigen.json')
    git(welt['ticket'], 'checkout', '-q', '-B', 'ticket/5547-probe')
    try:
        assert v.main(['abbrechen', '--ticket', '5547']) == 0
        out = capsys.readouterr().out
        assert eigen['auftrag'] in out and fremd['auftrag'] not in out
        assert eigener_prozess.zustand() == TOT, eigener_prozess.meldung()
        assert fremder_prozess.zustand() == LEBT, fremder_prozess.meldung()
        assert akte(welt, eigen)['zustand'] == 'abgebrochen'
        assert akte(welt, fremd)['zustand'] == 'offen'
        assert v.lage(eigen['auftrag'])['zustand'] == 'abgebrochen', 'Abgebrochenes startet nicht neu'
    finally:
        v.abbrechen(fremd['auftrag'])
        v.abbrechen(eigen['auftrag'])


def test_abbrechen_ticket_findet_auftrag_ohne_akte(welt):
    a, prozess = laufender_auftrag(welt, '5547', 'ohne.json')
    try:
        (welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')).unlink()
        ergebnisse = v.abbrechen_ticket('5547', [welt['ticket']])
        assert [(e['auftrag'], e['bestaetigt']) for e in ergebnisse] == [(a['auftrag'], True)]
        assert prozess.zustand() == TOT, prozess.meldung()
    finally:
        v.abbrechen(a['auftrag'])


def test_abbrechen_ticket_liste_nicht_erreichbar(welt, monkeypatch, capsys):
    from types import SimpleNamespace
    git(welt['ticket'], 'checkout', '-q', '-B', 'ticket/5547-probe')
    _, a = auftrag(welt)

    def weg(*_a):
        raise OSError('Verbindung abgelehnt')

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=weg, abbrechen=weg, zuweisungen=weg, auftraege=weg))
    assert v.main(['abbrechen', '--ticket', '5547']) == 1
    out = capsys.readouterr().out
    assert 'läuft noch' in out and a['auftrag'] in out and 'abgebrochen' not in out
    assert akte(welt, a)['zustand'] == 'offen', 'Ein zweiter Aufruf muss greifen koennen'
    # Ausgeschaltet und ohne offene Akte: keine Liste, kein Netz.
    config = json.loads(welt['config'].read_text())
    config['an'] = False
    welt['config'].write_text(json.dumps(config))
    monkeypatch.setattr(v, '_liste', lambda: pytest.fail('Netz-Aufruf trotz Aus und ohne Akte'))
    assert v.abbrechen_ticket('5547', [welt['tmp'] / 'leer']) == []


def test_kontra_wiederholung_nach_abgeholtem_lauf_startet_neu(welt):
    argv, _ = auftrag(welt)
    for _lauf in range(2):
        code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 0, err
    akten = [json.loads(p.read_text(encoding='utf-8'))
             for p in (welt['ticket'] / '_runtime/verteiler').glob('*.json')]
    assert len(akten) == 2 and {x['zustand'] for x in akten} == {'abgeholt'}
    assert len(list((welt['tmp'] / 'liste').glob('*.json'))) == 2, 'Zweiter Lauf neu eingereicht'


def test_vertreten_packt_nach_abbruch_neu(welt, monkeypatch):
    argv, _ = auftrag(welt)

    def getoetet(*_a, **_k):
        raise PollSchutz()

    # Erster Vertreter stirbt nach dem Einreichen; die Akte bleibt offen.
    with monkeypatch.context() as lokal:
        lokal.setattr(v, 'warten', getoetet)
        with pytest.raises(PollSchutz):
            v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    ordner = welt['ticket'] / '_runtime/verteiler'
    alt = next(x for x in (json.loads(p.read_text(encoding='utf-8')) for p in ordner.glob('*.json'))
               if x.get('listen_eingereicht'))
    # Abbruch nur in der Liste, wie aus einem anderen Ordner des Tickets.
    v.abbrechen(alt['auftrag'])
    assert akte(welt, alt)['zustand'] == 'offen'
    code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 0, err
    assert akte(welt, alt)['zustand'] == 'abgebrochen' and not merk_dateien(welt['ticket'])
    neu =[x for x in (json.loads(p.read_text(encoding='utf-8')) for p in ordner.glob('*.json'))
           if x['zustand'] == 'abgeholt']
    assert len(neu) == 1 and neu[0]['auftrag'] != alt['auftrag']


def schaltbarer_auftrag(welt):
    """Auftrag in einem Ticket-Zweig; das Modell haengt, solange 'schlaf' liegt.

    Der Schalter liegt ausserhalb des Tickets: der Fingerabdruck bleibt gleich.
    """
    t = welt['ticket']
    git(t, 'checkout', '-q', '-B', 'ticket/5547-probe')
    schlaf = welt['tmp'] / 'schlaf'
    schlaf.write_text('an')
    schreiben(t / 'fake.py',
              ('import os, time\n'
               'if os.path.exists(' + repr(str(schlaf)) + '):\n'
               ' time.sleep(600)\n').encode())
    argv, _ = auftrag(welt)
    return argv, schlaf


def eingereichte_akten(welt):
    ordner = welt['ticket'] / '_runtime/verteiler'
    akten = [json.loads(p.read_text(encoding='utf-8')) for p in ordner.glob('*.json')]
    return [a for a in akten if a.get('listen_eingereicht')]


def vertreter_nach_einreichen_toeten(welt, monkeypatch, argv):
    def getoetet(*_a, **_k):
        raise PollSchutz()

    with monkeypatch.context() as lokal:
        lokal.setattr(v, 'warten', getoetet)
        with pytest.raises(PollSchutz):
            v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    alt, = eingereichte_akten(welt)
    return alt


@pytest.mark.parametrize('wann', ['vor_der_pruefung', 'im_einreichen'])
def test_abbruch_vor_dem_einreichen_haelt(welt, monkeypatch, wann):
    argv, schlaf = schaltbarer_auftrag(welt)
    name = '_oertliche_commits_pruefen' if wann == 'vor_der_pruefung' else 'einreichen'
    echt = getattr(v, name)
    abbrueche = []

    def mit_abbruch(*args):
        abbrueche.extend(v.abbrechen_ticket('5547', [welt['ticket']]))
        return echt(*args)

    def nicht_warten(*_a, **_k):
        raise PollSchutz('Vertreter wartet trotz Abbruch auf seinen Auftrag')

    jobs = welt['tmp'] / 'liste'
    try:
        with monkeypatch.context() as lokal:
            lokal.setattr(v, name, mit_abbruch)
            lokal.setattr(v, 'warten', nicht_warten)
            code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 1 and err.startswith('verteiler_abgebrochen'), err
        # Im Einreichen ist der Auftrag abgesendet, aber unbeantwortet: er kommt
        # noch an, also darf dieser Abbruch kein bestaetigtes Ende melden.
        assert [e['bestaetigt'] for e in abbrueche] == [wann == 'vor_der_pruefung']
        eingereicht = [p.stem for p in jobs.glob('*.json')]
        assert len(eingereicht) == (0 if wann == 'vor_der_pruefung' else 1)
        for kennung in eingereicht:
            assert v.lage(kennung)['zustand'] == 'abgebrochen'
            assert [z['status'] for z in v.zuweisungen(kennung)] == ['complete']
        ordner = welt['ticket'] / '_runtime/verteiler'
        alt, = [json.loads(p.read_text(encoding='utf-8')) for p in ordner.glob('*.json')]
        assert alt['zustand'] == 'abgebrochen' and not merk_dateien(welt['ticket'])
        # Ein neuer Aufruf stoert sich nicht an der alten Marke.
        schlaf.unlink()
        code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 0, err
    finally:
        for pfad in jobs.glob('*.json'):
            v.abbrechen(pfad.stem)


def test_neustart_wartet_auf_ende_des_alten_laufs(welt, monkeypatch):
    argv, schlaf = schaltbarer_auftrag(welt)
    schlaf.unlink()
    alt = vertreter_nach_einreichen_toeten(welt, monkeypatch, argv)
    v.abbrechen(alt['auftrag'])
    folge = ['running', 'pending', 'complete']
    ereignisse = []
    puls = welt['tmp'] / 'puls.json'
    echt, echt_stellen = v.einreichen, v.zuweisungen
    uebernahme = []

    def stellen(kennung):
        if kennung != alt['auftrag']:  # Die eine Abfrage beim Uebernehmen.
            uebernahme.append(list(ereignisse))
            return echt_stellen(kennung)
        if ereignisse:
            assert 'r1' in puls.read_text(encoding='utf-8'), 'Warten ohne Puls'
        ereignisse.append(folge.pop(0))
        return [{'rechner': 'r1', 'status': ereignisse[-1]}]

    def einreichen(*args):
        ereignisse.append('einreichen')
        return echt(*args)

    monkeypatch.setattr(v, 'zuweisungen', stellen)
    monkeypatch.setattr(v, 'einreichen', einreichen)
    code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=puls)
    assert code == 0, err
    assert ereignisse == ['running', 'pending', 'complete', 'einreichen']
    assert uebernahme == [ereignisse]
    assert akte(welt, alt)['zustand'] == 'abgebrochen' and not merk_dateien(welt['ticket'])


@pytest.mark.parametrize('abbruch', ['nur_liste', 'im_ticket'])
def test_neustart_bei_verlorenem_rechner_bleibt_auffindbar(welt, monkeypatch, abbruch):
    argv, schlaf = schaltbarer_auftrag(welt)
    alt = vertreter_nach_einreichen_toeten(welt, monkeypatch, argv)
    echt = v.zuweisungen
    monkeypatch.setattr(v, 'zuweisungen', lambda kennung: (
        [{'rechner': 'r1', 'status': 'lost'}] if kennung == alt['auftrag'] else echt(kennung)))
    try:
        if abbruch == 'nur_liste':
            v.abbrechen(alt['auftrag'])
        else:
            erst, = v.abbrechen_ticket('5547', [welt['ticket']])
            assert erst['bestaetigt'] is False and akte(welt, alt)['zustand'] == 'offen'
        schlaf.unlink()
        code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 0, err
        assert len(eingereichte_akten(welt)) == 2, 'Neu eingereicht, alte Akte bleibt'
        stand = akte(welt, alt)
        assert stand['zustand'] == 'abgebrochen'
        assert [p.stem for p in merk_dateien(welt['ticket'])] == [alt['auftrag']]
        spaeter = v.abbrechen_ticket('5547', [welt['ticket']])
        assert [(e['auftrag'], e['rechner'], e['bestaetigt']) for e in spaeter] == [
            (alt['auftrag'], 'r1', False)]
    finally:
        v.abbrechen(alt['auftrag'])


@pytest.mark.parametrize('wann', ['beim_packen', 'beim_warten'])
def test_abbruch_waehrend_des_wartens_oder_packens_haelt(welt, monkeypatch, wann):
    """Fund 1: ein Abbruch, waehrend noch keine neue Akte da ist, haelt trotzdem."""
    argv, schlaf = schaltbarer_auftrag(welt)
    jobs = welt['tmp'] / 'liste'
    abbrueche = []

    def abbrechen():
        abbrueche.extend(v.abbrechen_ticket('5547', [welt['ticket']]))

    def nicht_warten(*_a, **_k):
        raise PollSchutz('Vertreter wartet trotz Abbruch auf seinen Auftrag')

    try:
        with monkeypatch.context() as lokal:
            if wann == 'beim_packen':
                schlaf.unlink()
                echt_packen = v.packen

                def packen(*args, **kw):
                    abbrechen()
                    return echt_packen(*args, **kw)

                lokal.setattr(v, 'packen', packen)
            else:
                alt = vertreter_nach_einreichen_toeten(welt, monkeypatch, argv)
                v.abbrechen(alt['auftrag'])
                schlaf.unlink()
                echt_stellen = v.zuweisungen
                gerufen = []

                def stellen(kennung):
                    if gerufen:
                        return echt_stellen(kennung)
                    gerufen.append(kennung)
                    abbrechen()  # waehrend der Vertreter auf den alten Lauf wartet
                    return [{'rechner': 'r1', 'status': 'running'}]

                lokal.setattr(v, 'zuweisungen', stellen)
            lokal.setattr(v, 'warten', nicht_warten)
            vorher = len(list(jobs.glob('*.json')))
            code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 1 and err.startswith('verteiler_abgebrochen'), err
        assert all(e['bestaetigt'] for e in abbrueche)
        assert len(list(jobs.glob('*.json'))) == vorher, 'Trotz Abbruch neu eingereicht'
        # Ein neuer Aufruf stoert sich nicht an der Marke von vorher.
        code, _, err = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 0, err
    finally:
        for pfad in jobs.glob('*.json'):
            v.abbrechen(pfad.stem)


def test_abbruch_laesst_nicht_zuordenbare_auftraege_laufen(welt, capsys):
    """Fund 7: Akte ohne Ticket-Nummer nur anfassen, wenn der Ordner dazugehoert."""
    a, prozess = laufender_auftrag(welt, '4711', 'ohne_nummer.json')
    try:
        pfad = welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')
        daten = akte(welt, a)
        daten['ticket_nr'] = None
        pfad.write_text(json.dumps(daten), encoding='utf-8')
        # Nicht angeruehrt heisst unbestaetigt (Audit ba9fd902d6d4): Exit 1.
        assert v.main(['abbrechen', '--ticket', '5547']) == 1
        out = capsys.readouterr().out
        assert 'nicht zuordenbar' in out and a['auftrag'] in out
        assert prozess.zustand() == LEBT and akte(welt, a)['zustand'] == 'offen', prozess.meldung()
        git(welt['ticket'], 'checkout', '-q', '-B', 'ticket/5547-probe')
        assert v.main(['abbrechen', '--ticket', '5547']) == 0
        assert prozess.zustand() == TOT and akte(welt, a)['zustand'] == 'abgebrochen', prozess.meldung()
    finally:
        v.abbrechen(a['auftrag'])


# --- Audit ba9fd902d6d4 ------------------------------------------------------

def offene_akte(ordner, name, **felder):
    v._akte_schreiben(dict(auftrag=name, ticket_ordner=str(ordner), zustand='offen',
                           puls_abstand_s=0.01, ticket_nr='9001', **felder))


def akte_zustand(ordner, name):
    return json.loads((ordner / '_runtime/verteiler' / (name + '.json')).read_text())['zustand']


@pytest.mark.parametrize('alt', ['endet', 'lost'])
def test_abbruch_wartet_auf_alte_zuweisung_neben_fertigem_ergebnis(tmp_path, monkeypatch, alt):
    from types import SimpleNamespace
    offene_akte(tmp_path, 'a')
    abgebrochen = []
    folge = ['running', 'running', 'complete' if alt == 'endet' else 'lost']

    def zuweisungen(_auftrag):
        status = folge.pop(0) if len(folge) > 1 else folge[0]
        return [{'rechner': 'r1', 'status': status}, {'rechner': 'r2', 'status': 'complete'}]

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lambda _a: {'zustand': 'fertig', 'rechner': 'r2'}, abbrechen=abgebrochen.append,
        auftraege=lambda _nr: [], zuweisungen=zuweisungen))
    ergebnisse = v.abbrechen_ticket('9001', [tmp_path], pause=lambda _s: None)
    assert abgebrochen == ['a']
    if alt == 'endet':
        assert ergebnisse == [] and len(folge) == 1, 'Ende der alten Zuweisung abgewartet'
    else:
        assert [(e['rechner'], e['bestaetigt']) for e in ergebnisse] == [('r1', False)]
    assert akte_zustand(tmp_path, 'a') == 'offen', 'Das fertige Ergebnis bleibt abholbar'


def test_ergebnis_kurz_vor_dem_abbruch_bleibt_abholbar(tmp_path, monkeypatch):
    """Echte Nomad-Liste, nur die HTTP-Grenze ist ersetzt."""
    from scripts import verteiler_nomad as n
    offene_akte(tmp_path, 'a')
    stand = {'Stop': False, 'client': 'running'}

    def anfrage(methode, pfad, *_a, **_k):
        if methode == 'DELETE':
            # Der Worker wurde zwischen Lage-Abfrage und Abbruch fertig.
            stand.update(Stop=True, client='complete')
            return {}
        if pfad.endswith('/allocations'):
            return [{'ID': 'z', 'CreateIndex': 1, 'ClientStatus': stand['client'],
                     'DesiredStatus': 'run', 'NodeID': 'n', 'NodeName': 'r1'}]
        if pfad.startswith('/v1/jobs') or pfad.endswith('/evaluations'):
            return []
        return {'Stop': stand['Stop']}

    liste = n.Liste({'adresse': 'http://127.0.0.1:1', 'ordner': str(tmp_path)})
    monkeypatch.setattr(liste, 'anfrage', anfrage)
    monkeypatch.setattr(v, '_liste', lambda: liste)
    assert v.abbrechen_ticket('9001', [tmp_path], pause=lambda _s: None) == []
    assert stand['Stop'], 'Der Abbruch ging hinaus'
    assert akte_zustand(tmp_path, 'a') == 'offen'
    danach = liste.lage('a')
    assert (danach['zustand'], danach['zuweisung']) == ('fertig', 'z')


@pytest.mark.parametrize('weg', ['ticket', 'vertreter'])
def test_abbruch_sendet_erst_alle_dann_wartet_er(tmp_path, monkeypatch, weg):
    from types import SimpleNamespace
    kennung = [4242, 1.5]
    for name in ('a', 'b'):
        offene_akte(tmp_path, name, vertreter=[kennung])
    ereignisse, gestoppt = [], set()

    def abbrechen(auftrag):
        ereignisse.append('abbrechen ' + auftrag)
        gestoppt.add(auftrag)

    def zuweisungen(auftrag):
        ereignisse.append('warten ' + auftrag)
        return [{'rechner': 'r1', 'status': 'complete'}]

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lambda a: {'zustand': 'abgebrochen' if a in gestoppt else 'laeuft', 'rechner': 'r1'},
        abbrechen=abbrechen, auftraege=lambda _nr: [], zuweisungen=zuweisungen))
    if weg == 'ticket':
        ergebnisse = v.abbrechen_ticket('9001', [tmp_path])
    else:
        ergebnisse = v.abbrechen_vertreter([kennung], [tmp_path])
    assert ereignisse == ['abbrechen a', 'abbrechen b', 'warten a', 'warten b']
    assert [e['bestaetigt'] for e in ergebnisse] == [True, True]


def test_abbruch_ueber_den_huellprozess(tmp_path, monkeypatch):
    """Zwischen dem Gestarteten und dem Vertreter liegen zwei Prozesse."""
    from types import SimpleNamespace
    (tmp_path / '_runtime/verteiler').mkdir(parents=True)
    anmelden = ('import sys\n'
                'sys.path.insert(0, ' + repr(str(ROOT)) + ')\n'
                'from scripts import verteiler as v\n'
                'v._vertreter_anmelden({"auftrag": "a", "ticket_ordner": ' + repr(str(tmp_path)) +
                ', "zustand": "offen", "puls_abstand_s": 0.01})\n')

    def huelle(kind):
        return ('import subprocess, sys\n'
                'subprocess.run([sys.executable, "-c", ' + repr(kind) + '], check=True, '
                'stdin=subprocess.DEVNULL, timeout=' + str(SCHUTZ_S) + ')\n')

    from tests._warten import warte_bis
    da = tmp_path / 'da'
    start = (huelle(huelle(anmelden)) +
             'open(' + repr(str(da)) + ', "w").close()\nsys.stdin.read()\n')
    proc = subprocess.Popen([sys.executable, '-c', start], stdin=subprocess.PIPE,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        warte_bis(da.exists, SCHUTZ_S, 'Huellen melden sich nicht')
        kennung = v.prozess_kennung(proc.pid)
        monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
            lage=lambda _a: {'zustand': 'laeuft', 'rechner': 'r1'},
            abbrechen=lambda _a: None, zuweisungen=lambda _a: []))
        ergebnisse = v.abbrechen_vertreter([kennung], [tmp_path])
    finally:
        proc.communicate(timeout=SCHUTZ_S)
    assert [(e['auftrag'], e['bestaetigt']) for e in ergebnisse] == [('a', True)]


@pytest.mark.parametrize('wert,nummer', [
    ('5547', '5547'), ('#5547', '5547'), ('ticket-5547', '5547'),
    ('abc', None), ('5547x', None), ('', None), ('##5547', None)])
def test_abbrechen_ticket_weist_falsche_nummer_ab(monkeypatch, capsys, wert, nummer):
    gerufen = []
    monkeypatch.setattr(v, 'abbrechen_ticket', lambda nr, *a, **k: gerufen.append(nr) or [])
    monkeypatch.setattr(v, '_zweig_ticket', lambda _wurzel: nummer)  # Ticket-Ordner.
    if nummer is None:
        with pytest.raises(SystemExit) as ende:
            v.main(['abbrechen', '--ticket', wert])
        assert ende.value.code == 2 and gerufen == []
        assert 'Ticket-Nummer' in capsys.readouterr().err
    else:
        assert v.main(['abbrechen', '--ticket', wert]) == 0 and gerufen == [nummer]


def test_abholen_laeuft_unter_ablage_sperre(welt, monkeypatch):
    _, a = auftrag(welt)
    ergebnis(welt, a, monkeypatch)
    echt, gesperrt = w.holen, []
    ablage = w.textgit(welt['ticket'], 'rev-parse', '--path-format=absolute', '--git-common-dir')

    def holen(*args):
        with open(Path(ablage) / 'ks-verteiler.lock', 'a+b') as f:
            f.seek(0)
            try:
                v._os_lock_try(f)
            except OSError:
                gesperrt.append(True)
            else:
                v._os_unlock(f)
                gesperrt.append(False)
        return echt(*args)

    monkeypatch.setattr(w, 'holen', holen)
    v.uebernehmen(a)
    assert gesperrt == [True]


# --- Audit d49e896a1129 ------------------------------------------------------

@pytest.mark.parametrize('beleg', [True, False])
def test_abbruch_beendet_den_ganzen_baum_vor_der_aktensuche(tmp_path, monkeypatch, capsys, beleg):
    """Huelle plus Enkel: beim Akten-Scan lebt keiner mehr; ohne Beleg sagt es die Meldung."""
    import psutil
    adapter_puls = v.adapter_puls
    from _warten import warte_bis as warte
    monkeypatch.setattr(v, 'aktiv', lambda *_a: True)
    monkeypatch.setattr(v, 'ticket_ordner_hier', lambda *_a: tmp_path)
    marke = tmp_path / 'enkel.pid'
    enkel_code = ('import os, pathlib, time\n'
                  'p = pathlib.Path(' + repr(str(marke)) + ')\n'
                  'p.with_suffix(".tmp").write_text(str(os.getpid()))\n'
                  'p.with_suffix(".tmp").replace(p)\n'
                  'time.sleep(' + str(SCHUTZ_S) + ')\n')
    huelle = ('import subprocess, sys\n'
              'subprocess.run([sys.executable, "-c", ' + repr(enkel_code) + '], '
              'stdin=subprocess.DEVNULL, timeout=' + str(SCHUTZ_S) + ')\n')
    argv = [sys.executable, '-c', huelle]
    echt = subprocess.Popen.communicate
    enkel, beim_scan = [], []

    def strg_c(proc, *a, **kw):
        if proc.args != argv:
            return echt(proc, *a, **kw)
        warte(marke.exists, SCHUTZ_S, 'Enkel startet nicht')
        enkel.append(halte(int(marke.read_text())))
        raise KeyboardInterrupt

    def scan(*_a, **_kw):
        try:
            warte(lambda: enkel[0].zustand() == TOT, 5, 'Enkel lebt')
        except AssertionError:
            beim_scan.append(enkel[0].meldung())
        else:
            beim_scan.append(TOT)
        return []

    monkeypatch.setattr(subprocess.Popen, 'communicate', strg_c)
    monkeypatch.setattr(v, 'abbrechen_vertreter', scan)
    if not beleg:
        echt_kill = adapter_puls.kill_baum

        def ohne_beleg(proc, **kw):
            echt_kill(proc, **kw)
            return adapter_puls.KillErgebnis(True, False, 'attrappe', 'Nachkommen UNBEKANNT')

        monkeypatch.setattr(adapter_puls, 'kill_baum', ohne_beleg)
    try:
        with pytest.raises(KeyboardInterrupt):
            v.lauf_vertreter(argv, stdin=subprocess.DEVNULL, timeout=SCHUTZ_S, **verborgen_kwargs())
    finally:
        for griff in enkel:
            # Der offene Griff haelt die Nummer: sie trifft nur den eigenen Enkel.
            if griff.zustand() == LEBT:
                psutil.Process(griff.pid).kill()
    assert beim_scan == [TOT]
    assert ('Prozessbaum-Ende unbestätigt' in capsys.readouterr().err) is (not beleg)


@pytest.mark.parametrize('war', ['lost', 'liste_weg', 'nie_eingereicht'])
def test_unbestaetigter_abbruch_wird_ohne_beleg_nicht_bestaetigt(tmp_path, monkeypatch, war):
    from types import SimpleNamespace
    offene_akte(tmp_path, 'a', listen_eingereicht=war != 'nie_eingereicht')
    stand = {'zustand': 'laeuft', 'rechner': 'r1'}

    def lage(_a):
        if war == 'liste_weg' and stand['zustand'] == 'laeuft':
            raise OSError('weg')
        return dict(stand)

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lage, abbrechen=lambda _a: None, auftraege=lambda _nr: [],
        zuweisungen=lambda _a: [{'rechner': 'r1', 'status': 'lost'}]))
    if war != 'nie_eingereicht':
        erst = v.abbrechen_ticket('9001', [tmp_path], pause=lambda _s: None)
        assert [e['bestaetigt'] for e in erst] == [False]
    stand['zustand'] = 'unbekannt'  # Nomad hat den Job abgeraeumt.
    for _aufruf in range(2 if war != 'nie_eingereicht' else 1):
        e, = v.abbrechen_ticket('9001', [tmp_path], pause=lambda _s: None)
        assert e['bestaetigt'] is (war == 'nie_eingereicht'), e
    if war != 'nie_eingereicht':
        assert 'führt den Auftrag nicht mehr' in e['grund']
    assert len(merk_dateien(tmp_path)) == (war != 'nie_eingereicht')


@pytest.mark.parametrize('zweig', ['main', 'ticket/4711-fremd', None])
def test_abbrechen_aus_fremdem_ordner_meldet_die_grenze(tmp_path, monkeypatch, capsys, zweig):
    from types import SimpleNamespace
    monkeypatch.setattr(v, 'ROOT', tmp_path)  # Kein echter Steuerbaum im Abbruch-Test.
    if zweig is not None:
        git(tmp_path, 'init', '-q')
        git(tmp_path, 'symbolic-ref', 'HEAD', 'refs/heads/' + zweig)
        git(tmp_path, '-c', 'user.name=T', '-c', 'user.email=t@localhost', '-c',
            'core.hooksPath=NUL', 'commit', '-qm', 'x', '--allow-empty')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path.parent))
    monkeypatch.setattr(v, 'aktiv', lambda *_a: True)
    monkeypatch.setattr(v, 'einstellungen', lambda *_a: {'puls_abstand_s': 0.01})
    gestoppt = []
    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lambda _a: {'zustand': 'abgebrochen' if gestoppt else 'laeuft', 'rechner': 'r1'},
        abbrechen=gestoppt.append, auftraege=lambda _nr: ['x'], zuweisungen=lambda _a: []))
    assert v.main(['abbrechen', '--ticket', '5547']) == 1
    out = capsys.readouterr().out
    assert gestoppt == ['x'] and 'Ende bestätigt' in out
    assert 'nicht erreicht' in out


# --- Runde 10: ein Ort fuer Auftraege mit unbestaetigtem Ende -----------------

def liste_an_der_naht(monkeypatch, stand):
    """`stand`: {'auftraege', 'lage', 'status'} ist die ganze Auftragsliste (Rechner r1)."""
    from types import SimpleNamespace
    monkeypatch.setattr(v, 'einstellungen', lambda *_a: {'puls_abstand_s': 0.01})
    monkeypatch.setattr(v, 'aktiv', lambda *_a: True)
    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        auftraege=lambda _nr: list(stand['auftraege']),
        lage=lambda _a: {'zustand': stand['lage'], 'rechner': 'r1'}, abbrechen=lambda _a: None,
        zuweisungen=lambda _a: [{'rechner': 'r1', 'status': stand['status']}]))


def merk_dateien(ordner):
    return sorted((ordner / '_runtime/verteiler').glob('*.unbestaetigt'))


def abbruch_9001(ordner):
    return v.abbrechen_ticket('9001', [ordner], pause=lambda _s: None)


def test_offenes_ende_ohne_akte_bleibt_gemerkt(tmp_path, monkeypatch):
    stand = {'auftraege': ['x'], 'lage': 'laeuft', 'status': 'lost'}
    liste_an_der_naht(monkeypatch, stand)
    erst, = abbruch_9001(tmp_path)
    assert erst['bestaetigt'] is False
    datei, = merk_dateien(tmp_path)
    inhalt = json.loads(datei.read_text(encoding='utf-8'))
    assert (inhalt['auftrag'], inhalt['ticket_nr'], inhalt['rechner']) == ('x', '9001', 'r1')
    assert 'lost' in inhalt['grund'] and inhalt['zeit'] > 0
    stand.update(auftraege=[], lage='unbekannt')  # Nomad hat den Job abgeraeumt.
    for _aufruf in range(2):
        e, = abbruch_9001(tmp_path)
        assert (e['auftrag'], e['rechner'], e['bestaetigt']) == ('x', 'r1', False)
        zeile, = v.abbruch_zeilen([e])
        assert all(t in zeile for t in ('r1', str(datei), 'von Hand gelöscht'))
    assert merk_dateien(tmp_path) == [datei]
    datei.unlink()
    assert abbruch_9001(tmp_path) == []


def test_offenes_ende_ueberlebt_wartenden_vertreter_und_neustart(tmp_path, monkeypatch):
    stand = {'auftraege': [], 'lage': 'laeuft', 'status': 'lost'}
    liste_an_der_naht(monkeypatch, stand)
    offene_akte(tmp_path, 'a', listen_eingereicht=True)
    erst, fragen = [], []

    def lage_mit_wiederholung(*_args, **_kw):
        fragen.append(1)
        if len(fragen) == 1:
            erst.extend(abbruch_9001(tmp_path))  # waehrend der Vertreter wartet
        # Danach raeumt Nomad den Job ab.
        return {'zustand': 'laeuft' if len(fragen) == 1 else 'unbekannt', 'rechner': 'r1',
                'ablehnungen': [], 'zuweisung': None}

    with monkeypatch.context() as lokal:
        lokal.setattr(v, '_lage_mit_wiederholung', lage_mit_wiederholung)
        with pytest.raises(v.VerteilerFehler, match='auftrag_verschwunden'):
            v.warten('a', ticket_ordner=tmp_path, puls_datei=None, pause=lambda _s: None)
    assert [e['bestaetigt'] for e in erst] == [False]
    assert akte_zustand(tmp_path, 'a') == 'verschwunden'  # wie vor dem Neu-Einreichen
    stand['lage'] = 'unbekannt'
    e, = abbruch_9001(tmp_path)
    assert (e['auftrag'], e['bestaetigt']) == ('a', False), e


def test_offenes_ende_loest_sich_wenn_der_rechner_zurueck_ist(tmp_path, monkeypatch):
    stand = {'auftraege': ['x'], 'lage': 'laeuft', 'status': 'lost'}
    liste_an_der_naht(monkeypatch, stand)
    assert [e['bestaetigt'] for e in abbruch_9001(tmp_path)] == [False]
    assert len(merk_dateien(tmp_path)) == 1 and v.offene_akten([tmp_path])
    stand.update(auftraege=[], lage='abgebrochen', status='complete')
    e, = abbruch_9001(tmp_path)
    assert (e['auftrag'], e['bestaetigt']) == ('x', True)
    assert merk_dateien(tmp_path) == [] and not v.offene_akten([tmp_path])
    assert abbruch_9001(tmp_path) == []


@pytest.mark.parametrize('ort', ['lauf_vertreter', 'gegencheck', 'praxis_lauf', 'gegenprobe'])
def test_strg_c_direkt_nach_dem_start_beendet_den_baum(tmp_path, monkeypatch, ort):
    import importlib
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    direkt = importlib.import_module('verteiler')  # so importieren die Aufrufer
    monkeypatch.chdir(tmp_path)
    kinder = []

    def strg_c(proc):
        kinder.append(proc)
        raise KeyboardInterrupt

    for modul in (v, direkt):
        monkeypatch.setattr(modul, 'aktiv', lambda *_a: True)
        monkeypatch.setattr(modul, 'kennung_falls_aktiv', strg_c)
    argv = [sys.executable, '-c', 'import time; time.sleep(' + str(SCHUTZ_S) + ')']
    try:
        with pytest.raises(KeyboardInterrupt):
            if ort == 'lauf_vertreter':
                v.lauf_vertreter(argv, stdin=subprocess.DEVNULL, timeout=SCHUTZ_S, **verborgen_kwargs())
            elif ort == 'gegencheck':
                gc = importlib.import_module('gegencheck')
                prompt = tmp_path / 'prompt.md'
                prompt.write_text('x', encoding='utf-8')
                echt = subprocess.Popen
                gc.run_adapter('claude', 'testmodell', prompt, None,
                               popen_fn=lambda _argv, **kw: echt(argv, **kw))
            elif ort == 'praxis_lauf':
                from scripts import praxis_lauf as pl
                pl.fuehre_schritt(pl.Schritt('x', argv))
            else:
                from scripts import gegenprobe_test as gp
                gp._lauf_sichtbar(argv, str(tmp_path))
        kind, = kinder
        kind.wait(timeout=10)  # Test-Schutz; ohne Baum-Ende laeuft das Kind weiter.
    finally:
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=SCHUTZ_S)


@pytest.mark.parametrize('fehler', ['belegt', 'dauerhaft'])
def test_ablage_sperre_meldet_dauerhaften_fehler(welt, monkeypatch, fehler):
    import errno
    echt, versuche, pausen = v._os_lock_try, [], []

    def sperren(f):
        versuche.append(1)
        if fehler == 'dauerhaft':
            raise OSError(errno.ENOLCK, 'keine Sperren')
        if len(versuche) == 1:
            raise PermissionError(errno.EACCES, 'belegt')
        echt(f)

    def pause(_s):
        pausen.append(1)
        if len(pausen) > 3:
            raise PollSchutz('wartet endlos auf eine Sperre, die niemand haelt')

    monkeypatch.setattr(v, '_os_lock_try', sperren)
    monkeypatch.setattr(v.time, 'sleep', pause)
    if fehler == 'belegt':
        with v._ablage_sperre(welt['ticket'], None):
            pass
        assert len(versuche) == 2 and pausen == [1]
    else:
        with pytest.raises(v.VerteilerFehler, match='verteiler_sperre.*' + str(errno.ENOLCK)):
            with v._ablage_sperre(welt['ticket'], None):
                pass
        assert pausen == []


# --- Audit e4b9532b90e7 ------------------------------------------------------

@pytest.mark.parametrize('ort', ['praxis_lauf', 'gegenprobe'])
def test_abbruch_beim_start_der_ausgabe_threads_beendet_den_baum(tmp_path, monkeypatch, ort):
    import importlib
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    direkt = importlib.import_module('verteiler')  # so importieren die Aufrufer
    monkeypatch.chdir(tmp_path)
    kinder, abgebrochen = [], []
    echt_popen, echt_start = subprocess.Popen, threading.Thread.start

    class Gemerkt(echt_popen):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            kinder.append(self)

    def start(thread):
        monkeypatch.setattr(threading.Thread, 'start', echt_start)  # nur der erste Start
        raise KeyboardInterrupt

    for modul in (v, direkt):
        monkeypatch.setattr(modul, 'aktiv', lambda *_a: True)  # Kennung gibt es nur dann.
        monkeypatch.setattr(modul, 'kennung_falls_aktiv', lambda _p: [1, 2.0])
        monkeypatch.setattr(modul, 'vertreter_abbrechen_und_melden',
                            lambda prozesse, ordner=None: abgebrochen.append(prozesse))
    argv = [sys.executable, '-c', 'import time; time.sleep(' + str(SCHUTZ_S) + ')']
    try:
        monkeypatch.setattr(subprocess, 'Popen', Gemerkt)
        monkeypatch.setattr(threading.Thread, 'start', start)
        with pytest.raises(KeyboardInterrupt):
            if ort == 'praxis_lauf':
                from scripts import praxis_lauf as pl
                pl.fuehre_schritt(pl.Schritt('x', argv))
            else:
                from scripts import gegenprobe_test as gp
                gp._lauf_sichtbar(argv, str(tmp_path))
        monkeypatch.setattr(subprocess, 'Popen', echt_popen)
        kinder[0].wait(timeout=10)  # Test-Schutz; ohne Baum-Ende laeuft das Kind weiter.
        assert abgebrochen == [[[1, 2.0]]]
    finally:
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=SCHUTZ_S)


def test_stiller_git_abruf_endet_und_wird_wiederholt(tmp_path, monkeypatch):
    git(tmp_path, 'init', '-q')
    echt, netz = subprocess.run, []

    class Ende(BaseException):
        pass

    def run(argv, **kwargs):
        befehl = next((b for b in ('fetch', 'push', 'ls-remote') if b in argv), None)
        if befehl is None:
            return echt(argv, **kwargs)
        kopf = argv[:argv.index('-C')]
        assert 'http.lowSpeedLimit=1' in kopf and 'http.lowSpeedTime=60' in kopf, argv
        netz.append(befehl)
        if befehl == 'fetch' and netz.count('fetch') == 2:
            raise Ende
        # Der erste Abruf endet wie ein von git beendeter stummer Abruf.
        return subprocess.CompletedProcess(argv, 128 if befehl == 'fetch' else 0, b'sha ref\n', b'')

    monkeypatch.setattr(w.subprocess, 'run', run)
    a = {'ticket_ordner': str(tmp_path), 'zustand': 'übernimmt', 'server': 'https://x.invalid/r',
         'ergebnis_ref': 'refs/ks-auftrag/a/1', 'auftrag': 'a', 'puls_abstand_s': 0}
    with pytest.raises(Ende):
        v.uebernehmen(a, pause=lambda _s: None)
    assert netz == ['ls-remote', 'fetch', 'ls-remote', 'fetch']
    w.git(tmp_path, 'push', '-q', 'https://x.invalid/r', 'a:b')
    assert netz[-1] == 'push'


# --- Audit 3d700bedf602 ------------------------------------------------------

@pytest.mark.parametrize('fall', ['schreibfehler', 'http_fehler', 'abbruch_offen'])
def test_fehler_beim_warten_bricht_den_fern_auftrag_ab(welt, monkeypatch, fall):
    """Der Vertreter endet selbst: sein laufender Auftrag darf nicht weiterarbeiten."""
    from urllib.error import HTTPError
    from tests._warten import warte_bis
    t = welt['ticket']
    git(t, 'checkout', '-q', '-B', 'ticket/5547-probe')
    marke = welt['tmp'] / 'modell.laeuft'
    schreiben(t / 'fake.py', ('import os, pathlib, time\n'
                              'pathlib.Path(' + repr(str(marke)) + ').write_text(str(os.getpid()))\n'
                              'time.sleep(600)\n').encode())
    argv, _ = auftrag(welt)
    pid, fehler = [], []
    echt_schreiben, echt_lage, echt_abbrechen = v._akte_schreiben, v.lage, v.abbrechen

    def einmal_nach_modellstart(exc):
        if not fehler and eingereichte_akten(welt):
            text = warte_bis(lambda: marke.exists() and marke.read_text(), SCHUTZ_S, 'Modell startet nicht')
            pid.append(halte(int(text)))
            fehler.append(1)
            raise exc

    def schreiben_voll(a):
        if 'zuweisung' in a:  # erst der Schreiber in warten()
            einmal_nach_modellstart(OSError('Platte voll'))
        echt_schreiben(a)

    def lage_abgelehnt(kennung):
        einmal_nach_modellstart(HTTPError('http://x.invalid', 403, 'nein', {}, None))
        return echt_lage(kennung)

    def weg(_kennung):
        raise OSError('Verbindung abgelehnt')

    if fall == 'http_fehler':
        monkeypatch.setattr(v, 'lage', lage_abgelehnt)
    else:
        monkeypatch.setattr(v, '_akte_schreiben', schreiben_voll)
    if fall == 'abbruch_offen':
        monkeypatch.setattr(v, 'abbrechen', weg)
    try:
        code, stdout, stderr = v.vertreten(argv, ticket_ordner=t, puls_datei=None)
        a, = eingereichte_akten(welt)
        assert (code, stdout) == (1, ''), stderr
        assert stderr.startswith('auftragsliste_http_fehler: Status 403' if fall == 'http_fehler'
                                 else 'verteiler_eigener_fehler: Warten: OSError'), stderr
        assert v.ist_transportstoerung(stderr) and a['auftrag'] in stderr, stderr
        if fall == 'abbruch_offen':
            assert 'läuft noch' in stderr and merk_dateien(t)
        else:
            assert 'Ende bestätigt' in stderr, stderr
            assert pid[0].zustand() == TOT and a['zustand'] == 'abgebrochen', pid[0].meldung()
    finally:
        for a in eingereichte_akten(welt):
            echt_abbrechen(a['auftrag'])


def test_zweiter_durchgang_fragt_stumme_liste_nicht_je_akte(tmp_path, monkeypatch):
    from types import SimpleNamespace
    for name in ('a', 'b', 'c'):
        offene_akte(tmp_path, name, listen_eingereicht=True)
    lagen, stellen, tot = [], [], {'lage': True}

    def lage(auftrag):
        lagen.append(auftrag)
        if tot['lage']:
            raise OSError('weg')
        return {'zustand': 'laeuft', 'rechner': 'r1'}

    def zuweisungen(auftrag):
        stellen.append(auftrag)
        raise OSError('weg')

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lage, abbrechen=lambda _a: None, zuweisungen=zuweisungen, auftraege=lambda _nr: []))
    ergebnisse = abbruch_9001(tmp_path)
    assert lagen == ['a', 'a'], 'je Vorlauf und Hauptlauf genau eine Abfrage'
    assert [e['bestaetigt'] for e in ergebnisse] == [False] * 3 and len(merk_dateien(tmp_path)) == 3
    # Erst im Hauptlauf faellt die Verbindung aus: die uebrigen werden nur gemerkt.
    tot['lage'] = False
    lagen.clear()
    ergebnisse = abbruch_9001(tmp_path)
    assert stellen == ['a'] and lagen == ['a', 'b', 'c', 'a'], (stellen, lagen)
    assert [e['bestaetigt'] for e in ergebnisse] == [False] * 3 and len(merk_dateien(tmp_path)) == 3

    # Schon die Auftragsliste ist stumm: im Vorlauf keine Abfrage, im Hauptlauf eine.
    def keine_liste(_nr):
        raise OSError('weg')

    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lage, abbrechen=lambda _a: None, zuweisungen=zuweisungen, auftraege=keine_liste))
    tot['lage'] = True
    lagen.clear()
    stellen.clear()
    ergebnisse = abbruch_9001(tmp_path)
    assert lagen == ['a'] and stellen == [], (stellen, lagen)
    assert [e['bestaetigt'] for e in ergebnisse] == [False] * 4 and len(merk_dateien(tmp_path)) == 3


# --- Audit bc54d4ce0e28 ------------------------------------------------------

@pytest.mark.parametrize('beleg', ['belegt', 'unbelegt', 'kill_wirft'])
def test_unbestaetigtes_baum_ende_wird_gemeldet(monkeypatch, capsys, beleg):
    """Gemeinsamer Helfer aller Abbruchwege: meldet das unbelegte Ende und wirft nie."""
    adapter_puls = v.adapter_puls

    def kill(_proc, **_kw):
        if beleg == 'kill_wirft':
            raise OSError('Griff weg')
        return adapter_puls.KillErgebnis(True, beleg == 'belegt', 'attrappe', 'Nachkommen UNBEKANNT')

    monkeypatch.setattr(adapter_puls, 'kill_baum', kill)
    with pytest.raises(KeyboardInterrupt):  # Die Ursache bleibt.
        try:
            raise KeyboardInterrupt
        except BaseException:
            v.baum_beenden(object())
            raise
    assert ('Prozessbaum-Ende unbestätigt' in capsys.readouterr().err) is (beleg != 'belegt')


# --- Audit 3a1e6b2c24f5 ------------------------------------------------------

def beide_verteiler(monkeypatch):
    """Die Aufrufer importieren `verteiler`, die Tests `scripts.verteiler`."""
    import importlib
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    module = (v, importlib.import_module('verteiler'))
    for modul in module:
        monkeypatch.setattr(modul, 'aktiv', lambda *_a: True)
        monkeypatch.setattr(modul, 'kennung_falls_aktiv', lambda _p: [1, 2.0])
    return module


def bau_attrappe(monkeypatch, proc, job):
    """Bau ohne echten Prozess: nur die Start-Grenzen sind unecht."""
    import importlib
    build = importlib.import_module('build')
    monkeypatch.setattr(build, '_bau_job', job)
    monkeypatch.setattr(build.lastsicht, 'starte', lambda *_a, **_kw: proc)
    return build


@pytest.mark.skipif(os.name != 'nt', reason='Angehaltenes Kind gibt es nur im Windows-Start')
@pytest.mark.parametrize('an', [True, False])
@pytest.mark.parametrize('weg', ['bau', 'praxis_lauf'])
def test_gescheiterter_abschuss_im_startfenster_erhaelt_den_abbruch(tmp_path, monkeypatch, capsys,
                                                                    weg, an):
    """Scheitert kill() am angehaltenen Kind, reist der Abbruch weiter und der Fehler wird genannt."""
    from types import SimpleNamespace
    for modul in beide_verteiler(monkeypatch):
        monkeypatch.setattr(modul, 'aktiv', lambda *_a: an)
        monkeypatch.setattr(modul, 'baum_beenden', lambda _p: None)
        monkeypatch.setattr(modul, 'vertreter_abbrechen_und_melden', lambda *_a, **_kw: [])
    monkeypatch.chdir(tmp_path)
    abbruch = KeyboardInterrupt('urspruenglicher Halt')
    kinder = []

    def halt(*_a):
        raise abbruch

    def kill_scheitert(*_a):
        raise OSError('Kill fehlgeschlagen')

    echt_kill = subprocess.Popen.kill
    try:
        with pytest.raises(KeyboardInterrupt) as info:
            if weg == 'bau':
                proc = SimpleNamespace(pid=os.getpid(), kill=kill_scheitert, wait=halt)
                job = SimpleNamespace(zuweisen=halt, aktive=lambda: 0, beenden=lambda: None,
                                      schliessen=lambda: None)
                build = bau_attrappe(monkeypatch, proc, lambda: job)
                build.run_adapter('claude', 'synthetic', 'unbenutzt.md', 0)
            else:
                from scripts import praxis_lauf as pl

                class Zaeh(subprocess.Popen):
                    def __init__(self, *a, **kw):
                        super().__init__(*a, **kw)
                        kinder.append(self)

                    kill = kill_scheitert

                monkeypatch.setattr(pl.Job, 'prozess_zuweisen', halt)
                monkeypatch.setattr(pl.subprocess, 'Popen', Zaeh)
                pl.fuehre_schritt(pl.Schritt('x', [sys.executable, '-c', 'pass']))
        assert info.value is abbruch
        assert 'Kill fehlgeschlagen' in capsys.readouterr().err
    finally:
        for p in kinder:
            echt_kill(p)
            p.wait(timeout=SCHUTZ_S)


@pytest.mark.parametrize('weg', ['abmeldung', 'oertlich', 'baum', 'eigener_fehler', 'bau_oserror',
                                 'gegencheck_oserror', 'praxis_stille', 'gegenprobe_stille',
                                 'ausnahme_laeuft'])
def test_erstes_strg_c_waehrend_der_abmeldung_beendet_den_lauf(tmp_path, monkeypatch, capsys, weg):
    """Ohne laufende Ausnahme darf ein erstes Strg-C beim Aufraeumen nicht verschwinden."""
    import importlib
    from types import SimpleNamespace
    module = beide_verteiler(monkeypatch)
    monkeypatch.chdir(tmp_path)
    gerufen = []

    def strg_c(*_a, **_kw):
        gerufen.append(1)
        if len(gerufen) == 1:
            raise KeyboardInterrupt
        return []

    for modul in module:
        monkeypatch.setattr(modul, 'abbrechen_vertreter', strg_c)
    schlaefer = [sys.executable, '-c', 'import time; time.sleep(' + str(SCHUTZ_S) + ')']

    def oserror_nach_start(argv, _puls, *, popen_fn, **_kw):
        popen_fn(argv)
        raise OSError('Beobachter kaputt')

    if weg == 'ausnahme_laeuft':  # Gegenprobe: der Aufrufer reicht schon eine Ausnahme weiter.
        with pytest.raises(RuntimeError, match='Ursache'):
            try:
                raise RuntimeError('Ursache')
            finally:
                v.vertreter_abbrechen_und_melden([[1, 2.0]], [])
        assert 'Abbruch-Fehler: KeyboardInterrupt' in capsys.readouterr().err
        return
    with pytest.raises(KeyboardInterrupt):
        if weg == 'abmeldung':
            v.vertreter_abbrechen_und_melden([[1, 2.0]], [])
        elif weg == 'oertlich':
            v.oertlich_dann_fern(strg_c, [[1, 2.0]], [])
        elif weg == 'baum':
            monkeypatch.setattr(v.adapter_puls, 'kill_baum', strg_c)
            v.baum_beenden(object())
        elif weg == 'eigener_fehler':
            offene_akte(tmp_path, 'a', listen_eingereicht=True)
            monkeypatch.setattr(v, '_abbrechen_einen', strg_c)
            v._eigenen_abbrechen({'auftrag': 'a', 'ticket_ordner': str(tmp_path),
                                  'puls_abstand_s': 0.01})
        elif weg == 'bau_oserror':
            def ohne_job():
                raise OSError('kein Job')

            build = bau_attrappe(monkeypatch, SimpleNamespace(pid=os.getpid()), ohne_job)
            monkeypatch.setattr(build, '_bau_aufraeumen', lambda *_a: True)
            monkeypatch.setattr(module[1], 'baum_beenden', lambda _p: None)
            monkeypatch.setattr(build.adapter_puls, 'warte_beobachtet', oserror_nach_start)
            build.run_adapter('claude', 'synthetic', 'unbenutzt.md', 0)
        elif weg == 'gegencheck_oserror':
            gc = importlib.import_module('gegencheck')
            prompt = tmp_path / 'prompt.md'
            prompt.write_text('x', encoding='utf-8')
            monkeypatch.setattr(gc.adapter_puls, 'warte_beobachtet', oserror_nach_start)
            gc.run_adapter('claude', 'testmodell', prompt, None,
                           popen_fn=lambda _argv, **_kw: SimpleNamespace(pid=os.getpid()))
        elif weg == 'praxis_stille':
            from scripts import praxis_lauf as pl
            pl.fuehre_schritt(pl.Schritt('x', schlaefer), stille_max=0.5)
        else:
            from scripts import gegenprobe_test as gp
            echt = v.adapter_puls.kill_baum

            def erst_strg_c(proc, **kw):
                strg_c()
                return echt(proc, **kw)

            monkeypatch.setattr(v.adapter_puls, 'kill_baum', erst_strg_c)
            monkeypatch.setattr(module[1], 'abbrechen_vertreter', lambda *_a, **_kw: [])
            gp._lauf_sichtbar(schlaefer, str(tmp_path), stille_s=0.5)
    assert gerufen


def test_ueberlebendes_kind_haelt_die_ausnahme_nicht_auf(tmp_path, monkeypatch):
    """Scheitert der Abschuss, reist die Ausnahme sofort weiter statt auf das Kind zu warten."""
    beide_verteiler(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(v, 'baum_beenden', lambda _p: None)  # Abschuss wirkungslos.
    monkeypatch.setattr(v, 'vertreter_abbrechen_und_melden', lambda *_a, **_kw: [])
    kinder = []

    class Gemerkt(subprocess.Popen):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            if a[0][0] == sys.executable:  # Nicht der Git-Aufruf davor.
                kinder.append(self)

    monkeypatch.setattr(v.subprocess, 'Popen', Gemerkt)
    # Das Kind endet nach 20 s selbst (nur Test-Schutz); vorher muss die Ausnahme da sein.
    argv = [sys.executable, '-c', 'import time; time.sleep(20)']
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            v.lauf_vertreter(argv, capture_output=True, stdin=subprocess.DEVNULL, timeout=0.5,
                             **verborgen_kwargs())
        assert kinder[0].poll() is None, 'hat auf das Ende des Kindes gewartet'
    finally:
        for p in kinder:
            p.kill()
            p.wait(timeout=SCHUTZ_S)


@pytest.mark.parametrize('stand', ['unbeantwortet', 'beantwortet', 'zuweisung_gesehen', 'http_403'])
def test_abbruch_vor_der_einreich_antwort_ist_unbestaetigt(tmp_path, monkeypatch, request, stand):
    """Ein abgesendetes, nie beantwortetes Einreichen kann noch ankommen."""
    from types import SimpleNamespace
    if stand == 'http_403':  # Eindeutig abgelehnt: kein offener Auftrag.
        from urllib.error import HTTPError
        welt = request.getfixturevalue('welt')
        argv, a = auftrag(welt)

        def abgelehnt(*_a):
            raise HTTPError('http://x.invalid', 403, 'nein', {}, None)

        monkeypatch.setattr(v, 'einreichen', abgelehnt)
        code, _, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 1 and 'Status 403' in stderr, stderr
        assert akte_zustand(welt['ticket'], a['auftrag']) == 'einreichen_abgelehnt'
        return
    felder = {'beantwortet': {'einreichen_beantwortet': True},
              'zuweisung_gesehen': {'rechner': 'r1'}}.get(stand, {})
    offene_akte(tmp_path, 'a', listen_eingereicht=True, **felder)
    liste = {'zustand': 'unbekannt'}
    abgebrochen = []
    monkeypatch.setattr(v, 'einstellungen', lambda *_a: {'an': True, 'puls_abstand_s': 0.01})
    monkeypatch.setattr(v, '_liste', lambda: SimpleNamespace(
        lage=lambda _a: {'zustand': liste['zustand'], 'rechner': None}, abbrechen=abgebrochen.append,
        auftraege=lambda _nr: [], zuweisungen=lambda _a: []))
    e, = abbruch_9001(tmp_path)
    assert e['bestaetigt'] is (stand != 'unbeantwortet'), e
    assert len(merk_dateien(tmp_path)) == (stand == 'unbeantwortet')
    if stand != 'unbeantwortet':
        return
    zweiter, = abbruch_9001(tmp_path)  # Folge-Stopp: weiter unbestaetigt.
    assert zweiter['bestaetigt'] is False and v.offene_akten([tmp_path])
    liste['zustand'] = 'laeuft'  # Der Auftrag kommt doch noch an.
    dritter, = abbruch_9001(tmp_path)
    assert abgebrochen == ['a'] and dritter['bestaetigt'] is True
    assert merk_dateien(tmp_path) == []
    # Nach der Pruefung von Hand geloescht: danach ist nichts mehr offen.
    offene_akte(tmp_path, 'b', listen_eingereicht=True)
    liste['zustand'] = 'unbekannt'
    abbruch_9001(tmp_path)
    datei, = merk_dateien(tmp_path)
    datei.unlink()
    assert abbruch_9001(tmp_path) == [] and not v.offene_akten([tmp_path])


# --- Audit e0281af488f7: ein Ergebnis ist nicht das Ende auf allen Rechnern ----

def test_jeder_zustandswechsel_haelt_ein_offenes_ende_fest_nur_eine_stelle():
    import ast
    baum = ast.parse((ROOT / 'scripts/verteiler.py').read_text(encoding='utf-8'))
    setzer = {f.name for f in ast.walk(baum) if isinstance(f, ast.FunctionDef)
              for k in ast.walk(f) if isinstance(k, ast.Assign)
              for z in k.targets if isinstance(z, ast.Subscript)
              and isinstance(z.slice, ast.Constant) and z.slice.value == 'zustand'}
    assert setzer == {'_zustand_setzen'}


@pytest.mark.parametrize('weg', ['wiedereinstieg', 'wiederholung_403', 'wiederholung_fehler',
                                 'beendet_lost', 'beendet_stumm'])
def test_jeder_zustandswechsel_haelt_ein_offenes_ende_fest(welt, monkeypatch, weg):
    from urllib.error import HTTPError
    argv, a = auftrag(welt)
    if weg == 'wiedereinstieg':
        a['listen_eingereicht'] = True  # Vertreter starb waehrend des Einreichens.
        v._akte_schreiben(a)
        code, _, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 0, stderr
        erwartet = 'verschwunden'
    elif weg.startswith('wiederholung'):
        fehler = [OSError('Antwort verloren'),
                  HTTPError('http://x.invalid', 403, 'nein', {}, None)
                  if weg == 'wiederholung_403' else v.VerteilerFehler('auftragsliste_fehler: nein')]

        def einreichen(*_a):
            raise fehler.pop(0)

        monkeypatch.setattr(v, 'einreichen', einreichen)
        code, _, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
        assert code == 1 and 'unbestätigt' in stderr and not fehler, stderr
        erwartet = 'einreichen_abgelehnt'
    else:
        a['listen_eingereicht'] = True
        v._akte_schreiben(a)
        monkeypatch.setattr(v, 'lage', lambda _a: {
            'zustand': 'fertig', 'zuweisung': None, 'rechner': 'r1', 'ablehnungen': []})

        def stellen(_a):
            if weg == 'beendet_stumm':
                raise OSError('weg')
            return [{'rechner': 'alt', 'status': 'lost'}]

        monkeypatch.setattr(v, 'zuweisungen', stellen)
        with pytest.raises(v.VerteilerFehler, match='beendet_ohne_ergebnis'):
            v.warten(a['auftrag'], ticket_ordner=welt['ticket'], puls_datei=None)
        erwartet = 'beendet_ohne_ergebnis'
    assert akte_zustand(welt['ticket'], a['auftrag']) == erwartet
    assert [p.stem for p in merk_dateien(welt['ticket'])] == [a['auftrag']]


@pytest.mark.parametrize('daneben', ['lost', 'running', 'stumm', 'beendet'])
def test_alte_zuweisung_neben_uebernommenem_ergebnis_bleibt_gemerkt(welt, monkeypatch, daneben):
    argv, a = auftrag(welt, {'offen.txt': 'nachher'})
    fragen = []

    def stellen(_a):
        fragen.append(1)
        if daneben == 'stumm':
            raise OSError('weg')
        neu = {'rechner': 'neu', 'status': 'complete'}
        return [neu] if daneben == 'beendet' else [{'rechner': 'alt', 'status': daneben}, neu]

    monkeypatch.setattr(v, 'zuweisungen', stellen)
    code, _, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 0 and fragen == [1], stderr
    assert (welt['ticket'] / 'offen.txt').read_text() == 'nachher'
    assert akte_zustand(welt['ticket'], a['auftrag']) == 'abgeholt'
    assert len(merk_dateien(welt['ticket'])) == (daneben != 'beendet')
    assert v.offene_akten([welt['ticket']]) is (daneben != 'beendet')
    assert ('unbestätigt' in stderr) is (daneben != 'beendet')


@pytest.mark.parametrize('weg', ['liste_erst_stumm', 'vertreter_schreibt', 'vertreter_marke',
                                 'folge_stopp'])
def test_von_hand_geloeschte_datei_kommt_nicht_wieder(tmp_path, monkeypatch, weg):
    stand = {'auftraege': [], 'lage': 'laeuft', 'status': 'lost'}
    liste_an_der_naht(monkeypatch, stand)
    stumm = [weg != 'folge_stopp']

    def lage(_a):
        if stumm[0]:
            raise OSError('weg')
        return {'zustand': stand['lage'], 'rechner': None}

    liste = v._liste()
    liste.lage = lage
    monkeypatch.setattr(v, '_liste', lambda: liste)
    offene_akte(tmp_path, 'a', listen_eingereicht=True)
    vertreter = v._akte_lesen(tmp_path / '_runtime/verteiler/a.json')  # wartet noch
    assert [e['bestaetigt'] for e in abbruch_9001(tmp_path)] == [False]
    stumm[0] = False
    stand['lage'] = 'unbekannt'
    if weg == 'vertreter_schreibt':
        v._akte_schreiben(vertreter)  # etwa nach einem OSError beim Einreichen
    elif weg == 'vertreter_marke':
        v._zustand_setzen(vertreter, 'offen')  # wie in _marke_pruefen
    elif weg == 'folge_stopp':
        assert [e['bestaetigt'] for e in abbruch_9001(tmp_path)] == [False]
    datei, = merk_dateien(tmp_path)
    datei.unlink()
    assert abbruch_9001(tmp_path) == []
    assert merk_dateien(tmp_path) == [] and not v.offene_akten([tmp_path])


# --- Runde 21: eine Modulkopie, auch bei umgeleitetem stderr ------------------

@pytest.mark.parametrize('zuerst', [
    'import adapter_puls',
    'from scripts import adapter_puls',
    'import verteiler',
    'from scripts import verteiler',
])
def test_verteiler_laden_bei_umgeleitetem_stderr_mit_einer_puls_kopie(zuerst):
    code = ('import io, sys\n'
            'sys.path[:0] = [' + repr(str(ROOT / 'scripts')) + ', ' + repr(str(ROOT)) + ']\n'
            'echt, sys.stderr = sys.stderr, io.StringIO()\n'
            + zuerst + '\n'
            'import verteiler, adapter_puls\n'
            'from scripts import adapter_puls as paket\n'
            'sys.stderr = echt\n'
            'assert verteiler.adapter_puls is adapter_puls is paket\n')
    lauf = subprocess.run([sys.executable, '-c', code], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, errors='replace', timeout=SCHUTZ_S)
    assert lauf.returncode == 0, lauf.stderr
