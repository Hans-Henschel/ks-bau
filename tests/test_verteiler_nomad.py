"""E2-Vertrag gegen lokale HTTP-Attrappe, niemals echter Agent/Modell.

Die fremden Programme sind nur an ihrer Prozessgrenze ersetzt. Nomad-JSON,
HTTP, CAS, Auswertung und Dateierzeugung laufen echt. Alle Orte sind tmp_path.
V5-Lastprobe liegt vor Landung bei der Sitzung; hier kein paralleler Testlauf.
"""
import hashlib
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
from types import SimpleNamespace
import zipfile

import pytest

from scripts import verteiler as v
from scripts import verteiler_nomad as n
from scripts import verteiler_worker as w
from tests.test_verteiler import welt as _welt

welt = _welt


@pytest.fixture
def nomad(tmp_path):
    zustand = {'job': None, 'allocs': [], 'evals': [], 'requests': [], 'bootstrap': 0,
               'verwaltung': 'attrappe-verwaltung', 'einreich': 'attrappe-einreich',
               'health_codes': [], 'health_requests': [], 'job_codes': [], 'leader_codes': [],
               'submit_responses': [], 'job_error_text': '', 'job_stumm': None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def antwort(self, code, inhalt, *, text=False):
            roh = inhalt.encode() if text else json.dumps(inhalt).encode()
            self.send_response(code)
            self.send_header('Content-Length', str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def do_GET(self):
            if self.path == '/v1/agent/health':
                zustand['health_requests'].append((self.path, self.headers.get('X-Nomad-Token')))
                code = zustand['health_codes'].pop(0) if zustand['health_codes'] else 200
                return self.antwort(code, {'client': {'ok': code == 200}})
            if self.path == '/v1/status/leader':
                code = zustand['leader_codes'].pop(0) if zustand['leader_codes'] else 200
                return self.antwort(code, '192.0.2.1:4647')
            if self.path == '/v1/nodes':
                return self.antwort(200, [{'ID': 'bereit', 'Status': 'ready', 'SchedulingEligibility': 'eligible'},
                                          {'ID': 'weg', 'Status': 'down', 'SchedulingEligibility': 'eligible'}])
            if self.path == '/v1/acl/token/self':
                token = self.headers.get('X-Nomad-Token')
                if token == zustand['verwaltung']:
                    return self.antwort(200, {'Type': 'management'})
                if token == zustand['einreich']:
                    return self.antwort(200, {'Type': 'client'})
                return self.antwort(403, {'error': token})
            if self.path.endswith('/allocations'):
                return self.antwort(200, zustand['allocs'])
            if self.path.endswith('/evaluations'):
                return self.antwort(200, zustand['evals'])
            if self.path.startswith('/v1/job/'):
                if zustand['job_stumm'] is not None:
                    ereignis = zustand['job_stumm']
                    zustand['job_stumm'] = None
                    ereignis.wait()  # Test gibt vor Teardown frei, kein Schlafen als Synchronisation.
                    return
                code = zustand['job_codes'].pop(0) if zustand['job_codes'] else (404 if zustand['job'] is None else 200)
                if code >= 400 and zustand['job_error_text']:
                    return self.antwort(code, zustand['job_error_text'], text=True)
                return self.antwort(code, zustand['job'])
            return self.antwort(404, {})

        def do_POST(self):
            daten = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            zustand['requests'].append((self.path, daten))
            if self.path == '/v1/jobs':
                if zustand['submit_responses']:
                    code, text = zustand['submit_responses'].pop(0)
                    return self.antwort(code, text, text=True)
                if zustand['job'] is not None:
                    return self.antwort(500, 'Enforcing job modify index 0: job already exists', text=True)
                zustand['job'] = daten['Job']
                return self.antwort(200, {'EvalID': 'evaluation'})
            if self.path == '/v1/acl/bootstrap':
                zustand['bootstrap'] += 1
                if zustand['bootstrap'] > 1:
                    return self.antwort(400, 'ACL bootstrap already done (reset index: 8)', text=True)
                return self.antwort(200, {'SecretID': zustand['verwaltung']})
            if self.path == '/v1/acl/token':
                return self.antwort(200, {'SecretID': zustand['einreich']})
            if self.path == '/v1/acl/policy/ks-einreichen':
                return self.antwort(200, {})
            return self.antwort(404, {})

        def do_DELETE(self):
            zustand['job']['Stop'] = True
            self.antwort(200, {})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    ordner = tmp_path / 'nomad'
    ordner.mkdir()
    # Synthetischer Attrappen-Zugang, keine echten Zugangsdaten.
    (ordner / 'einreich_token').write_text(zustand['einreich'], encoding='utf-8')
    liste = n.Liste({'adresse': 'http://127.0.0.1:' + str(server.server_port), 'ordner': str(ordner)})
    try:
        yield liste, zustand
    finally:
        if zustand['job_stumm'] is not None:
            zustand['job_stumm'].set()
        server.shutdown()
        thread.join()
        server.server_close()


def alloc(kennung, index, client, desired='run', code=None):
    return {'ID': kennung, 'CreateIndex': index, 'ClientStatus': client,
            'DesiredStatus': desired, 'NodeID': 'node-' + kennung,
            'NodeName': 'worker-' + kennung,
            'TaskStates': {'worker': {'Events': [] if code is None else [
                {'Type': 'Terminated', 'ExitCode': code}]}}}


@pytest.mark.parametrize('status', [500, 503, 429, 403])
def test_http_500_beim_warten_wird_wiederholt(nomad, tmp_path, monkeypatch, status):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['allocs'] = [alloc('fertig', 1, 'complete')]
    s['job_codes'] = [status, 200]
    monkeypatch.setattr(v, 'lage', liste.lage)
    a = {'auftrag': 'auftrag', 'ticket_ordner': str(tmp_path), 'puls_abstand_s': 5}
    takte = []
    if status == 403:
        with pytest.raises(n.NomadHTTPFehler, match='403'):
            v._lage_mit_wiederholung(a, None, pause=takte.append)
        assert not takte and s['job_codes'] == [200]
    else:
        puls = tmp_path / 'puls.json'
        stand = v._lage_mit_wiederholung(a, puls, pause=takte.append)
        assert stand['zustand'] == 'fertig' and takte == [5]
        akte = json.loads((tmp_path / '_runtime/verteiler/auftrag.json').read_text())
        assert len(akte['listen_aussetzer']) == 1
        assert 'wiederholt' in json.loads(puls.read_text())['text']


def test_abgerissene_antwort_ist_verbindungsfehler(nomad, monkeypatch):
    from http.client import IncompleteRead
    liste, _ = nomad
    @contextmanager
    def antwort(_, **kwargs):
        def read():
            raise IncompleteRead(b'privater Antwortteil', 100)
        yield SimpleNamespace(read=read)
    monkeypatch.setattr(liste.netz, 'open', antwort)
    with pytest.raises(OSError, match='auftragsliste_nicht_erreichbar') as exc:
        liste.anfrage('GET', '/v1/status/leader')
    assert 'privater Antwortteil' not in str(exc.value)


@pytest.mark.parametrize('text', ['1 error occurred: privater Fremdtext',
                                 '2 errors occurred:\n* privater Fremdtext'])
def test_dauerhafte_ablehnung_beim_einreichen_endet_laut(nomad, welt, monkeypatch, text):
    from tests.test_verteiler import auftrag, PollSchutz
    liste, s = nomad
    argv, a = auftrag(welt)
    s['submit_responses'] = [(500, text)]
    monkeypatch.delenv('KS_VERTEILER_LISTE')
    monkeypatch.setattr(n, 'Liste', lambda: liste)
    def kein_retry(_):
        raise PollSchutz('Dauerhaft unzulaessigen Auftrag nicht wiederholen')
    monkeypatch.setattr(v.time, 'sleep', kein_retry)
    code, stdout, stderr = v.vertreten(argv, ticket_ordner=welt['ticket'], puls_datei=None)
    assert code == 1 and stdout == ''
    assert stderr == 'auftragsliste_fehler: Nomad lehnt den Auftrag als unzulässig ab'
    assert 'privater Fremdtext' not in stderr
    akte = json.loads((welt['ticket'] / '_runtime/verteiler' / (a['auftrag'] + '.json')).read_text())
    assert akte['zustand'] not in ('offen', 'übernimmt')
    assert len([p for p, _ in s['requests'] if p == '/v1/jobs']) == 1
    assert v.packen(argv, ticket_ordner=welt['ticket'])['auftrag'] != a['auftrag']


@pytest.mark.parametrize('status,text', [(500, 'anderer Aussetzer'),
                                       (503, '1 error occurred: voruebergehend')])
def test_andere_einreich_5xx_bleiben_aussetzer(nomad, status, text):
    liste, s = nomad
    s['submit_responses'] = [(status, text)]
    with pytest.raises(n.NomadHTTPAussetzer):
        liste.einreichen('auftrag', {})


def test_validierungstext_bei_lage_bleibt_aussetzer(nomad, tmp_path, monkeypatch):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['allocs'] = [alloc('fertig', 1, 'complete')]
    s['job_codes'] = [500, 200]
    s['job_error_text'] = '1 error occurred: privater Fremdtext'
    monkeypatch.setattr(v, 'lage', liste.lage)
    a = {'auftrag': 'auftrag', 'ticket_ordner': str(tmp_path), 'puls_abstand_s': 5}
    takte = []
    assert v._lage_mit_wiederholung(a, None, pause=takte.append)['zustand'] == 'fertig'
    assert takte == [5]
    assert 'privater Fremdtext' not in json.dumps(a)


def test_stummer_dienst_haelt_warten_nicht_an(nomad, tmp_path, monkeypatch):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['allocs'] = [alloc('fertig', 1, 'complete')]
    freigabe = threading.Event()
    s['job_stumm'] = freigabe
    echt_open = liste.netz.open
    fristen = []
    def oeffnen(req, *, timeout=None):
        fristen.append(timeout)
        # V3: echte Socket-Frist an der Netzgrenze auf 0,05 s verkuerzen;
        # ohne Produkt-Frist bleibt der Test rot, aber haengt nicht.
        return echt_open(req, timeout=0.05)
    monkeypatch.setattr(liste.netz, 'open', oeffnen)
    monkeypatch.setattr(v, 'lage', liste.lage)
    a = {'auftrag': 'auftrag', 'ticket_ordner': str(tmp_path), 'puls_abstand_s': 5}
    puls = tmp_path / 'puls.json'
    takte = []
    def pause(takt):
        takte.append(takt)
        assert len(takte) == 1
        assert 'wiederholt' in json.loads(puls.read_text())['text']
        freigabe.set()
    try:
        stand = v._lage_mit_wiederholung(a, puls, pause=pause)
        assert stand['zustand'] == 'fertig' and takte == [5]
        assert fristen and all(f == 30 for f in fristen)
        assert len(a['listen_aussetzer']) == 1
    finally:
        freigabe.set()


def test_lage_nennt_jeden_fehlstart(nomad):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['allocs'] = [alloc('exit', 1, 'failed', 'stop', 2), alloc('treiber', 2, 'failed', 'stop')]
    s['allocs'][1]['TaskStates']['worker']['Events'] = [
        {'Type': 'Driver Failure', 'DisplayMessage': 'fremder privater Freitext'},
        {'Type': 'Not Restarting', 'DisplayMessage': 'ebenfalls kein Diagnose-Inhalt'}]
    ablehnungen = liste.lage('auftrag')['ablehnungen']
    assert len(ablehnungen) == 2
    assert ablehnungen[0]['exit_code'] == 2
    assert ablehnungen[0]['grund'] == 'Worker unerwartet beendet'
    assert ablehnungen[1]['ereignis_typ'] == 'Driver Failure'
    assert ablehnungen[1]['grund'] == 'Worker-Programm nicht startbar'
    assert 'fremder privater Freitext' not in json.dumps(ablehnungen)


@pytest.mark.parametrize('status', [200, 403, 429, 500])
def test_starten_verweigert_belegten_port(nomad, monkeypatch, status):
    liste, s = nomad
    s['health_codes'] = [status]
    port = liste.adresse.rsplit(':', 1)[1]
    (liste.ordner / 'client.hcl').write_text('ports { http = ' + port + ' }')
    def verboten(*_a, **_kw):
        pytest.fail('Fremder Port darf keinen Agentenstart ausloesen')
    monkeypatch.setattr(n.subprocess, 'Popen', verboten)
    with pytest.raises(n.NomadFehler, match='Port.*belegt'):
        n.starten(liste.ordner, 'client')
    assert not (liste.ordner / 'client.pid').exists()


@pytest.mark.parametrize('phase', ['vor_bootstrap', 'nach_bootstrap', 'vor_einreich_token'])
def test_einrichten_server_setzt_fort(nomad, monkeypatch, phase):
    liste, s = nomad
    server_vorbereiten(liste, monkeypatch)
    echt = liste.anfrage
    ziel = {'vor_bootstrap': '/v1/acl/bootstrap', 'nach_bootstrap': '/v1/acl/policy/ks-einreichen',
            'vor_einreich_token': '/v1/acl/token'}[phase]
    def anfrage(methode, pfad, *args, **kw):
        if pfad == '/v1/acl/bootstrap':
            assert all((liste.ordner / name).exists() for name in ('verwaltung_token', 'einreich_token'))
        if pfad == ziel:
            raise OSError('synthetischer Abbruch vor dem Schritt')
        return echt(methode, pfad, *args, **kw)
    monkeypatch.setattr(liste, 'anfrage', anfrage)
    with pytest.raises(OSError):
        n.einrichten_server(liste)
    assert all((liste.ordner / name).exists() for name in ('verwaltung_token', 'einreich_token'))
    monkeypatch.setattr(liste, 'anfrage', echt)
    n.einrichten_server(liste)
    assert (liste.ordner / 'verwaltung_token').read_text() == s['verwaltung']
    assert (liste.ordner / 'einreich_token').read_text() == s['einreich']
    assert s['bootstrap'] == 1


def test_einrichten_server_wartet_auf_fuehrer(nomad, monkeypatch):
    liste, s = nomad
    server_vorbereiten(liste, monkeypatch)
    s['leader_codes'] = [500, 200]
    takte = []
    monkeypatch.setattr(n.time, 'sleep', takte.append)
    n.einrichten_server(liste)
    assert takte == [5] and s['bootstrap'] == 1


@pytest.mark.parametrize('adresse', ['http://192.0.2.2:4646', 'http://127.0.0.1:4645'])
def test_einrichten_server_lehnt_fremde_adresse_ab(nomad, monkeypatch, adresse):
    liste, s = nomad
    server_vorbereiten(liste, monkeypatch)
    n._vorlage('server', liste.ordner, {'DATEN': liste.ordner / 'daten-server', 'RPC_IP': '192.0.2.1'})
    liste.adresse = adresse
    def verboten(*_a, **_kw):
        pytest.fail('Falsche Adresse muss vor dem Start abgewiesen werden')
    monkeypatch.setattr(n, 'starten', verboten)
    with pytest.raises(n.NomadFehler, match='Adresse'):
        n.einrichten_server(liste)
    assert not s['requests']


@pytest.mark.parametrize('lokal_voraus', [False, True])
def test_einrichten_worker_wechselt_zweig(nomad, tmp_path, monkeypatch, lokal_voraus):
    from tests.test_verteiler import git
    liste, _ = nomad
    quelle = tmp_path / 'quelle'
    quelle.mkdir()
    git(quelle, 'init', '-q', '-b', 'main')
    git(quelle, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', 'Basis')
    git(quelle, 'checkout', '-qb', 'bau')
    git(quelle, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', 'Bau')
    git(liste.ordner, 'clone', '-q', '--branch', 'main', str(quelle), 'klon')
    monkeypatch.setattr(n, '_installieren', lambda *args: None)
    klon = liste.ordner / 'klon'
    if lokal_voraus:
        git(klon, 'checkout', '-q', 'bau')
        git(klon, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
            '-c', 'core.hooksPath=NUL', 'commit', '--allow-empty', '-qm', 'Lokal voraus')
        vorher = git(klon, 'rev-parse', 'HEAD')
        with pytest.raises(n.NomadFehler, match='weicht.*ab'):
            n.einrichten_worker(liste, server_adresse='192.0.2.1:4647', klon_quelle=str(quelle), zweig='bau')
        assert git(klon, 'rev-parse', 'HEAD') == vorher, 'kein reset --hard'
        return
    n.einrichten_worker(liste, server_adresse='192.0.2.1:4647', klon_quelle=str(quelle), zweig='bau')
    assert git(klon, 'branch', '--show-current') == 'bau'
    assert git(klon, 'rev-parse', 'HEAD') == git(klon, 'rev-parse', 'origin/bau')


def test_whoami_vertraegt_umlaute(tmp_path, monkeypatch):
    befehle = []
    def run(argv, **kwargs):
        befehle.append(argv)
        roh = b'"Test-\xfc","S-1-5-21-1"' if argv[0] == 'whoami' else b''
        return SimpleNamespace(returncode=0, stdout=roh)
    monkeypatch.setattr(n.subprocess, 'run', run)
    monkeypatch.setattr(n, 'os', SimpleNamespace(name='nt', open=n.os.open, close=n.os.close,
                                               O_CREAT=n.os.O_CREAT, O_EXCL=n.os.O_EXCL, O_WRONLY=n.os.O_WRONLY))
    n._geschuetzte_datei(tmp_path / 'synthetischer_zugang')
    assert befehle[-1][-1] == '*S-1-5-21-1:(F)'
    assert (tmp_path / 'synthetischer_zugang').read_bytes() == b''


def test_icacls_ausgabe_mit_umlaut(tmp_path, monkeypatch):
    befehle = []
    def run(argv, **kwargs):
        befehle.append(argv)
        roh = b'Profil-\xfc erfolgreich verarbeitet' if argv[0] == 'icacls' else b'"Test","S-1-5-21-1"'
        return SimpleNamespace(returncode=0, stdout=roh)
    monkeypatch.setattr(n.subprocess, 'run', run)
    monkeypatch.setattr(n, 'os', SimpleNamespace(name='nt', open=n.os.open, close=n.os.close,
                                               O_CREAT=n.os.O_CREAT, O_EXCL=n.os.O_EXCL, O_WRONLY=n.os.O_WRONLY))
    pfad = tmp_path / 'Profil-ü' / 'synthetischer_zugang'
    pfad.parent.mkdir()
    n._geschuetzte_datei(pfad)
    assert befehle[-1] == ['icacls', str(pfad), '/inheritance:r', '/grant:r', '*S-1-5-21-1:(F)']
    assert pfad.read_bytes() == b''


def test_job_hat_pflichtfelder(nomad):
    liste, s = nomad
    liste.einreichen('auftrag', {'auftrag': 'auftrag'})
    _, body = s['requests'][-1]
    assert body['EnforceIndex'] is True and body['JobModifyIndex'] == 0
    job = body['Job']
    assert job['ID'] == 'auftrag' and job['Type'] == 'batch'
    g = job['TaskGroups'][0]
    assert g['Count'] == 1
    assert g['RestartPolicy'] == {'Attempts': 0, 'Mode': 'fail'}
    assert g['ReschedulePolicy'] == {'Attempts': 0, 'Interval': 0, 'Unlimited': True,
                                   'Delay': 5000000000, 'DelayFunction': 'constant'}
    assert not any('disconnect' in k.lower() for k in g)
    assert g['Constraints'] == [{'LTarget': '${meta.ks_klon}', 'Operand': 'is_set'}]
    task = g['Tasks'][0]
    assert task['Driver'] == 'raw_exec'
    assert task['Resources'] == {'CPU': 100, 'MemoryMB': 300}
    assert task['Config'] == {'command': '${meta.ks_python}',
        'args': ['${NOMAD_TASK_DIR}/worker.py', '${NOMAD_TASK_DIR}/angaben.json']}
    assert task['Env'] == {'KS_WORKER_KLON': '${meta.ks_klon}', 'KS_WORKER_ARBEIT': '${meta.ks_arbeit}'}
    assert len(task['Templates']) == 2
    for tmpl in task['Templates']:
        assert (tmpl['LeftDelim'], tmpl['RightDelim']) == n.BEGRENZER
    liste.einreichen('auftrag', {'auftrag': 'anderer Inhalt'})
    assert s['job'] == job, 'HTTP 500 fuer vorhandene Kennung ist idempotent, kein Ersetzen'


def test_worker_quelltext_ohne_begrenzer(nomad, tmp_path, monkeypatch):
    liste, s = nomad
    quelle = (n.ROOT / 'scripts/verteiler_worker.py').read_text(encoding='utf-8')
    assert all(b not in quelle for b in n.BEGRENZER)
    # 900.000 Zeichen sind gemessen, kein kuenstliches 40.000-Zeichen-Limit.
    root = tmp_path / 'quelle'
    (root / 'scripts').mkdir(parents=True)
    gross = '# ' + 'x' * 899997 + '\n'
    assert len(gross) == 900000
    (root / 'scripts/verteiler_worker.py').write_text(gross, encoding='utf-8')
    monkeypatch.setattr(n, 'ROOT', root)
    liste.einreichen('gross', {})
    assert s['job']['TaskGroups'][0]['Tasks'][0]['Templates'][0]['EmbeddedTmpl'] == gross
    vorher = len(s['requests'])
    for b in n.BEGRENZER:
        with pytest.raises(n.NomadFehler, match='Begrenzer'):
            liste.einreichen('begrenzt', {'text': b})
        (root / 'scripts/verteiler_worker.py').write_text('# ' + b, encoding='utf-8')
        with pytest.raises(n.NomadFehler, match='Begrenzer'):
            liste.einreichen('begrenzt', {})
    assert len(s['requests']) == vorher


def test_lage_nimmt_nur_gueltige_zuweisung(nomad):
    liste, s = nomad
    assert liste.lage('auftrag')['zustand'] == 'unbekannt'
    s['job'] = {'ID': 'auftrag'}
    # Absichtlich nicht zeitlich sortiert; altes spaetes Ergebnis nicht uebernehmen.
    s['allocs'] = [alloc('alt', 2, 'complete', 'stop'), alloc('neu', 3, 'running')]
    assert liste.lage('auftrag')['zuweisung'] == 'neu'
    assert liste.lage('auftrag')['zustand'] == 'laeuft'
    s['allocs'][1]['ClientStatus'] = 'pending'
    assert liste.lage('auftrag')['zustand'] == 'wartet'
    assert liste.lage('auftrag')['zuweisung'] is None
    s['allocs'][1]['ClientStatus'] = 'complete'
    assert liste.lage('auftrag')['zuweisung'] == 'neu'
    assert liste.lage('auftrag')['zustand'] == 'fertig'


def test_lage_uebersetzt_ablehnung(nomad):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['allocs'] = [alloc('c', 3, 'failed', 'stop', 77), alloc('a', 1, 'failed', 'stop', 75),
                   alloc('b', 2, 'failed', 'stop', 76), alloc('d', 4, 'lost', 'stop')]
    a = liste.lage('auftrag')['ablehnungen']
    assert [x['zuweisung'] for x in a] == ['a', 'b', 'c', 'd']
    assert [x['exit_code'] for x in a] == [75, 76, 77, None]
    assert [x['grund'] for x in a] == [n.ABLEHNUNGEN[75], n.ABLEHNUNGEN[76], n.ABLEHNUNGEN[77], 'Rechner ausgefallen']
    assert [x['rechner'] for x in a] == ['worker-a', 'worker-b', 'worker-c', 'worker-d']


def test_lage_kein_passender_rechner(nomad):
    liste, s = nomad
    s['job'] = {'ID': 'auftrag'}
    s['evals'] = [{'FailedTGAllocs': {'bau': {'ConstraintFiltered': {'meta.ks_klon is set': 2}}}}]
    stand = liste.lage('auftrag')
    assert stand['zustand'] == 'wartet'
    assert 'meta.ks_klon' in stand['grund'] and '2' in stand['grund']


def server_vorbereiten(liste, monkeypatch):
    # Die Programme bleiben an ihrer OS-Grenze Attrappen; kein Nomad/Tailscale-Start.
    befehle = []
    monkeypatch.setattr(n, '_installieren', lambda *args: None)
    monkeypatch.setattr(n, 'starten', lambda *args: befehle.append(['starten']))
    # Der ersetzte Agent bleibt an der OS-Grenze lebend; _bereit laeuft echt.
    monkeypatch.setattr(n, '_laeuft', lambda ordner, rolle: rolle == 'server')
    def programm(argv):
        befehle.append(list(map(str, argv)))
        if argv[0] == 'tailscale' and argv[1] == 'ip':
            return '192.0.2.1'
        if argv[0] == 'whoami':
            return '"Test","S-1-5-21-1"'
        if argv[0] == 'icacls':
            assert Path(argv[1]).read_bytes() == b'', 'DACL muss vor dem Inhalt gesetzt sein'
        return ''
    monkeypatch.setattr(n, '_programm', programm)
    (liste.ordner / 'einreich_token').unlink()  # eigene, unversionierte Attrappen-Datei
    n._vorlage('server', liste.ordner, {'DATEN': liste.ordner / 'daten-server', 'RPC_IP': '192.0.2.1'})
    p = liste.ordner / 'server.hcl'
    p.write_text(p.read_text().replace('http = 4646', 'http = ' + liste.adresse.rsplit(':', 1)[1]))
    return befehle


@pytest.mark.parametrize('phase', ['neu', 'wiederholung', 'ungueltig', 'leer'])
def test_freigabe_erst_nach_token(nomad, monkeypatch, phase):
    liste, s = nomad
    server_vorbereiten(liste, monkeypatch)
    programm = n._programm
    freigaben = []
    def freigeben(argv):
        if argv[:2] == ['tailscale', 'serve']:
            for name, typ in [('verwaltung_token', 'management'), ('einreich_token', 'client')]:
                token = liste._token(name)
                assert liste.anfrage('GET', '/v1/acl/token/self', token=token)['Type'] == typ
            freigaben.append(True)
        return programm(argv)
    monkeypatch.setattr(n, '_programm', freigeben)
    if phase != 'neu':
        n.einrichten_server(liste)
        freigaben.clear()  # Fehlende Freigabe nach unterbrochenem serve nachholen.
    if phase == 'ungueltig':
        (liste.ordner / 'einreich_token').write_text('ungueltige-attrappe')
        with pytest.raises(n.NomadFehler):
            n.einrichten_server(liste)
        assert not freigaben
    elif phase == 'leer':
        echt = liste.anfrage
        def anfrage(methode, pfad, *args, **kw):
            if pfad == '/v1/acl/token':
                return {'SecretID': ''}
            return echt(methode, pfad, *args, **kw)
        (liste.ordner / 'einreich_token').write_text('')
        monkeypatch.setattr(liste, 'anfrage', anfrage)
        with pytest.raises(n.NomadFehler):
            n.einrichten_server(liste)
        assert not freigaben
    else:
        n.einrichten_server(liste)
        assert freigaben == [True]
        assert s['bootstrap'] == 1


@pytest.mark.parametrize('schritt', ['oeffnen', 'pruefen', 'startzeit', 'speichern', 'kontextende'])
def test_fehler_nach_start_laesst_keinen_agenten(tmp_path, monkeypatch, schritt):
    (tmp_path / 'client.hcl').write_text('ports { http = 5646 }', encoding='utf-8')
    beendet = []
    p = SimpleNamespace(pid=123, poll=lambda: None,
                        terminate=lambda: beendet.append('terminate'),
                        wait=lambda: beendet.append('wait'))
    monkeypatch.setattr(n, '_laeuft', lambda *args: False)
    agent_port_vor_start_frei(monkeypatch, lambda *args, **kw: p)
    @contextmanager
    def prozess(*args):
        if schritt == 'oeffnen':
            raise n.NomadFehler('Prozesskennung nicht pruefbar')
        yield None if schritt == 'pruefen' else (SimpleNamespace(), 'griff')
        if schritt == 'kontextende':
            raise OSError('synthetischer Fremdtext')
    monkeypatch.setattr(n, '_prozess', prozess)
    def startzeit(*args):
        if schritt == 'startzeit':
            raise n.NomadFehler('Startzeit nicht pruefbar')
        return 987654
    monkeypatch.setattr(n, '_startzeit', startzeit)
    echt_write = Path.write_text
    def schreiben(pfad, *args, **kw):
        if schritt == 'speichern' and pfad.suffix == '.pid':
            raise PermissionError('synthetischer Fremdtext')
        return echt_write(pfad, *args, **kw)
    monkeypatch.setattr(Path, 'write_text', schreiben)
    with pytest.raises(n.NomadFehler) as exc:
        n.starten(tmp_path, 'client')
    assert beendet == ['terminate', 'wait'], 'Nur der eigene Popen-Griff darf beendet werden'
    assert 'synthetischer Fremdtext' not in str(exc.value)


@pytest.mark.parametrize('art', ['exe', 'hcl'])
@pytest.mark.parametrize('abbruch', [True, False])
def test_einrichten_schreibt_dateien_atomar(tmp_path, monkeypatch, art, abbruch):
    ziel = tmp_path / ('nomad.exe' if art == 'exe' else 'client.hcl')
    ersetzt = []
    echt_replace = n.os.replace
    def ersetzen(quelle, nach):
        assert Path(quelle).parent == ziel.parent and Path(nach) == ziel
        assert Path(quelle).read_bytes()
        assert not ziel.exists(), 'Zieldatei darf vor replace nicht halb geschrieben sein'
        ersetzt.append(True)
        if abbruch:
            raise OSError('synthetischer Schreibfehler')
        return echt_replace(quelle, nach)
    monkeypatch.setattr(n.os, 'replace', ersetzen)
    monkeypatch.setattr(n, '_programm', lambda *args: 'Nomad v2.1.1')
    archiv = tmp_path / 'nomad.zip'
    with zipfile.ZipFile(archiv, 'w') as z:
        z.writestr('nomad.exe', b'attrappe-exe')
    def schreiben():
        if art == 'exe':
            n._installieren(tmp_path, archiv, hashlib.sha256(archiv.read_bytes()).hexdigest())
        else:
            n._vorlage('client', tmp_path, {'DATEN': tmp_path / 'daten'})
    if abbruch:
        with pytest.raises(OSError):
            schreiben()
        assert not ziel.exists()
        monkeypatch.setattr(n.os, 'replace', echt_replace)
        schreiben()  # Der zweite Versuch darf nicht an einem Rest scheitern.
    else:
        schreiben()
    assert ersetzt == [True] and ziel.read_bytes()
    assert {p.name for p in tmp_path.iterdir()} == {'nomad.zip', ziel.name}


def test_einrichten_server_gibt_kein_token_aus(nomad, monkeypatch, capsys):
    liste, s = nomad
    befehle = server_vorbereiten(liste, monkeypatch)
    n.einrichten_server(liste)
    aus = capsys.readouterr()
    for token in (s['verwaltung'], s['einreich']):
        assert token not in aus.out + aus.err + repr(befehle)
    assert (liste.ordner / 'verwaltung_token').read_text() == s['verwaltung']
    assert (liste.ordner / 'einreich_token').read_text() == s['einreich']
    hcl = (liste.ordner / 'server.hcl').read_text()
    assert 'min_heartbeat_ttl = "10s"' in hcl and 'heartbeat_grace = "10s"' in hcl
    assert hcl.count('"720h"') == 2
    policy = next(d for p, d in s['requests'] if p == '/v1/acl/policy/ks-einreichen')
    assert policy['Rules'] == n.REGEL
    assert 'alloc-exec' not in policy['Rules']
    # Auch ein HTTP-Fehler, dessen Body ein Token spiegelt, bleibt inhaltsfrei.
    with pytest.raises(n.NomadHTTPFehler) as fehler:
        liste.anfrage('GET', '/v1/acl/token/self', token='absichtlich-ungueltig')
    assert 'absichtlich-ungueltig' not in str(fehler.value)


def test_einrichten_server_wiederholbar(nomad, monkeypatch):
    liste, s = nomad
    server_vorbereiten(liste, monkeypatch)
    n.einrichten_server(liste)
    vorher = {p.name: p.read_bytes() for p in liste.ordner.iterdir()}
    n.einrichten_server(liste)
    assert vorher == {p.name: p.read_bytes() for p in liste.ordner.iterdir()}
    assert s['bootstrap'] == 1
    (liste.ordner / 'einreich_token').unlink()  # nur eigene Attrappe
    # Neuer Vertrag: fehlendes Einreich-Token wird mit bestehender Verwaltung ergaenzt.
    n.einrichten_server(liste)
    assert (liste.ordner / 'verwaltung_token').read_text() == s['verwaltung']
    assert (liste.ordner / 'einreich_token').read_text() == s['einreich']
    assert s['bootstrap'] == 1
    (liste.ordner / 'verwaltung_token').unlink()  # nur eigene Attrappe
    hcl = (liste.ordner / 'server.hcl').read_bytes()
    with pytest.raises(n.NomadFehler, match='Bootstrap bereits vergeben'):
        n.einrichten_server(liste)
    assert (liste.ordner / 'server.hcl').read_bytes() == hcl
    assert (liste.ordner / 'verwaltung_token').read_bytes() == b''
    assert (liste.ordner / 'einreich_token').read_text() == s['einreich']
    assert s['bootstrap'] == 2, 'ein abgewiesener Bootstrap, niemals Reset oder Ueberschreiben'


def test_einrichten_worker_schreibt_erwartete_dateien(nomad, monkeypatch):
    liste, _ = nomad
    monkeypatch.setattr(n, '_installieren', lambda *args: None)
    befehle = []
    def programm(argv):
        befehle.append(list(map(str, argv)))
        if argv[1] == 'clone':
            (Path(argv[-1]) / '.git').mkdir(parents=True)
        if 'get-url' in argv:
            return 'https://example.invalid/repo.git'
        return ''
    monkeypatch.setattr(n, '_programm', programm)
    kwargs = {'server_adresse': '192.0.2.1:4647', 'klon_quelle': 'https://example.invalid/repo.git', 'zweig': 'main'}
    n.einrichten_worker(liste, **kwargs)
    hcl = (liste.ordner / 'client.hcl').read_text()
    for wert in (liste.ordner / 'klon', liste.ordner / 'arbeit', n.sys.executable):
        assert json.dumps(str(wert)) in hcl
    assert '192.0.2.1:4647' in hcl and 'ks_klon' in hcl and 'ks_arbeit' in hcl and 'ks_python' in hcl
    assert (liste.ordner / 'arbeit').is_dir()
    n.einrichten_worker(liste, **kwargs)
    assert sum('clone' in b for b in befehle) == 1
    assert any('fetch' in b for b in befehle) and any('merge' in b and '--ff-only' in b for b in befehle)


def test_server_und_client_teilen_keinen_port():
    ports = []
    for rolle, erwartet in (('server', [4646, 4647, 4648]), ('client', [5646, 5647, 5648])):
        text = (n.ROOT / 'config/nomad' / (rolle + '.hcl')).read_text(encoding='utf-8')
        block = re.search(r'(?m)^ports\s*\{([^}]+)\}', text)
        assert block is not None, rolle + ': ausdrueckliche Ports fehlen'
        werte = []
        for name in ('http', 'rpc', 'serf'):
            feld = re.search(r'\b' + name + r'\s*=\s*(\d+)\b', block[1])
            assert feld is not None, rolle + ': Port ' + name + ' fehlt'
            werte.append(int(feld[1]))
        assert werte == erwartet
        ports.extend(werte)
    assert len(set(ports)) == 6


def test_client_vorlage_nennt_advertise():
    text = (n.ROOT / 'config/nomad/client.hcl').read_text(encoding='utf-8')
    block = re.search(r'(?m)^advertise\s*\{([^}]+)\}', text)
    assert block is not None, 'Loopback braucht ausdrueckliches advertise'
    for name in ('http', 'rpc', 'serf'):
        assert re.search(r'\b' + name + r'\s*=\s*"127\.0\.0\.1"', block[1])
    client = re.search(r'(?m)^client\s*\{([^}]+)', text)
    assert client is not None
    assert 'network_interface = "Loopback Pseudo-Interface 1"' in client[1]


def agent_port_vor_start_frei(monkeypatch, popen_attrappe):
    """OS-/HTTP-Grenze: erst der ersetzte Popen macht die Attrappe erreichbar."""
    gestartet = False
    echt_anfrage = n.Liste.anfrage
    def starten(*args, **kwargs):
        nonlocal gestartet
        gestartet = True
        return popen_attrappe(*args, **kwargs)
    def anfrage(self, methode, pfad, *args, **kwargs):
        if pfad == '/v1/agent/health' and not gestartet:
            raise ConnectionRefusedError('noch kein Agent')
        return echt_anfrage(self, methode, pfad, *args, **kwargs)
    monkeypatch.setattr(n.subprocess, 'Popen', starten)
    monkeypatch.setattr(n.Liste, 'anfrage', anfrage)


@pytest.mark.parametrize('vor_kennung', [True, False])
def test_starten_meldet_sofort_beendeten_agenten(tmp_path, monkeypatch, capsys, vor_kennung):
    (tmp_path / 'client.hcl').write_text('ports { http = 5646 }', encoding='utf-8')
    logtext = 'Fremder Log-Inhalt darf nicht in die Diagnose'
    (tmp_path / 'logs').mkdir()
    logpfad = tmp_path / 'logs/client.log'
    logpfad.write_text(logtext, encoding='utf-8')
    monkeypatch.setattr(n, 'einstellungen', lambda: {'adresse': 'http://127.0.0.1:4646', 'ordner': str(tmp_path)})
    monkeypatch.setattr(n.subprocess, 'Popen', lambda *a, **kw: SimpleNamespace(pid=123, poll=lambda: 1))
    @contextmanager
    def prozess(*args):
        yield None if vor_kennung else (SimpleNamespace(), 'griff')
    monkeypatch.setattr(n, '_prozess', prozess)
    monkeypatch.setattr(n, '_startzeit', lambda *args: 987654)
    def anfrage(*args, **kwargs):
        raise OSError('HTTP noch nicht bereit')
    monkeypatch.setattr(n.Liste, 'anfrage', anfrage)
    assert n.main(['starten', '--worker']) == 1
    aus = capsys.readouterr()
    assert 'gestartet' not in aus.out
    assert str(logpfad) in aus.err
    assert logtext not in aus.out + aus.err


@pytest.mark.parametrize('beendet', [False, True])
def test_starten_wartet_auf_agent_health(nomad, monkeypatch, capsys, beendet):
    liste, s = nomad
    # Dynamischer HTTP-Port aus eigener HCL, nicht der Server-Standardport.
    port = liste.adresse.rsplit(':', 1)[1]
    (liste.ordner / 'client.hcl').write_text('ports { http = ' + port + ' }', encoding='utf-8')
    s['health_codes'] = [500, 500] if beendet else [500, 200]
    lauf = {'lebt': True, 'takte': []}
    agent_port_vor_start_frei(monkeypatch, lambda *a, **kw: SimpleNamespace(
        pid=123, poll=lambda: None if lauf['lebt'] else 1))
    @contextmanager
    def prozess(*args):
        yield SimpleNamespace(), 'griff'
    monkeypatch.setattr(n, '_prozess', prozess)
    monkeypatch.setattr(n, '_startzeit', lambda *args: 987654)
    def schlafen(takt):
        lauf['takte'].append(takt)
        assert len(lauf['takte']) <= 2, 'kein weiterer Versuch nach Bereitschaft oder Prozessende'
        assert 'gestartet' not in capsys.readouterr().out
        if beendet and len(lauf['takte']) == 2:
            lauf['lebt'] = False
    monkeypatch.setattr(n.time, 'sleep', schlafen)
    if beendet:
        with pytest.raises(n.NomadFehler, match='Agent vor Erreichbarkeit beendet') as exc:
            n.starten(liste.ordner, 'client')
        assert str(liste.ordner / 'logs/client.log') in str(exc.value)
        assert 'gestartet' not in capsys.readouterr().out
        assert lauf['takte'] == [0.5, 0.5]
    else:
        n.starten(liste.ordner, 'client')
        assert capsys.readouterr().out == 'client gestartet\n'
        assert lauf['takte'] == [0.5]
    assert s['health_requests'] == [('/v1/agent/health', None)] * 2
    assert s['health_codes'] == []


def test_worker_nimmt_eigene_orte(tmp_path, monkeypatch):
    from tests.test_verteiler import git
    klon, arbeit = tmp_path / 'klon', tmp_path / 'arbeit'
    server = tmp_path / 'server.git'
    klon.mkdir()
    server.mkdir()
    git(klon, 'init', '-q')
    git(server, 'init', '--bare', '-q')
    monkeypatch.setenv('KS_WORKER_KLON', str(klon))
    monkeypatch.setenv('KS_WORKER_ARBEIT', str(arbeit))
    monkeypatch.setenv('NOMAD_ALLOC_ID', 'allocation-eigen')
    gesehen = []
    def schutz(p):
        gesehen.append(p)
        return None, None
    monkeypatch.setattr(w, 'schutz', schutz)
    monkeypatch.setattr(w, 'modul', lambda *args: SimpleNamespace(
        anfragen=lambda *a, **kw: None, verborgen_kwargs=n.verborgen_kwargs))
    a = {'auftrag': 'auftrag', 'server': str(server),
         'worker_klon': 'fremder-klon', 'arbeitsordner': 'fremde-arbeit',
         'status_datei': str(tmp_path / 'fremder-status.json'), 'helfer_lauf': True, 'eingereicht': 0}
    assert w.ausfuehren(a) == 75
    assert gesehen == [str(klon)]
    status = json.loads((arbeit / 'status/auftrag.json').read_text())
    assert status['zuweisung'] == 'allocation-eigen' and status['kopie'] == str(arbeit)
    assert not Path(a['status_datei']).exists()
    assert a['worker_klon'] == 'fremder-klon', 'Aufrufer-Daten nicht veraendern'
    monkeypatch.setenv('KS_WORKER_ARBEIT', 'relativ')
    assert w.ausfuehren(a) == 77


def test_zuweisungen_unbekannter_auftrag_ist_none(nomad):
    liste, s = nomad  # Wie am Dienst gemessen: Zuweisungen 200 [], der Job selbst 404.
    assert liste.zuweisungen('auftrag') is None
    s['job'] = {'ID': 'auftrag'}
    assert liste.zuweisungen('auftrag') == []
    s['job_codes'] = [500]
    with pytest.raises(OSError, match='auftragsliste_nicht_erreichbar'):
        liste.zuweisungen('auftrag')
    s.update(job=None, allocs=[alloc('a', 1, 'running')], job_codes=[500])
    assert liste.zuweisungen('auftrag') == [{'rechner': 'worker-a', 'status': 'running'}]
    assert s['job_codes'] == [500]  # Nicht leer: keine zweite Abfrage.


def test_abbrechen_unbekannt_und_bekannt(nomad):
    liste, s = nomad
    with pytest.raises(n.NomadFehler, match='Unbekannter Auftrag'):
        liste.abbrechen('auftrag')
    s['job'] = {'ID': 'auftrag'}
    liste.abbrechen('auftrag')
    assert liste.lage('auftrag')['zustand'] == 'abgebrochen'


def test_http_fehler_und_system_proxy(nomad, monkeypatch):
    liste, _ = nomad
    monkeypatch.setenv('HTTP_PROXY', 'http://example.invalid:1')
    monkeypatch.setenv('HTTPS_PROXY', 'http://example.invalid:1')
    monkeypatch.setenv('NO_PROXY', '')
    frisch = n.Liste(liste.config)
    assert frisch.erreichbar()
    with pytest.raises(n.NomadHTTPFehler) as fehler:
        frisch.anfrage('GET', '/nicht-vorhanden')
    assert fehler.value.status == 404


def test_installieren_prueft_sha256(tmp_path, monkeypatch):
    archiv = tmp_path / 'nomad.zip'
    with zipfile.ZipFile(archiv, 'w') as z:
        z.writestr('nomad.exe', b'attrappe-exe')
        z.writestr('../nicht-extrahieren', b'fremd')
    ordner = tmp_path / 'installation'
    with pytest.raises(n.NomadFehler, match='SHA256'):
        n._installieren(ordner, archiv, '0' * 64)
    assert not ordner.exists()
    monkeypatch.setattr(n, '_programm', lambda argv: 'Nomad v2.1.1')
    n._installieren(ordner, archiv, hashlib.sha256(archiv.read_bytes()).hexdigest())
    assert (ordner / 'nomad.exe').read_bytes() == b'attrappe-exe'
    assert not (tmp_path / 'nicht-extrahieren').exists()


def test_agent_start_stop_und_stand(nomad, monkeypatch):
    liste, s = nomad
    port = liste.adresse.rsplit(':', 1)[1]
    (liste.ordner / 'server.hcl').write_text('ports { http = ' + port + ' }\nserver {}')
    gestartet = []
    beendet = []
    agent_port_vor_start_frei(monkeypatch, lambda argv, **kw: (
        gestartet.append((argv, kw)) or SimpleNamespace(pid=123, poll=lambda: None)))
    @contextmanager
    def prozess(pid, programm, startzeit=None):
        assert pid == 123 and programm == liste.ordner / 'nomad.exe'
        assert startzeit in (None, 987654)
        k = SimpleNamespace(TerminateProcess=lambda h, code: (beendet.append((h, code)) or True),
                            WaitForSingleObject=lambda h, zeit: 0)
        yield k, 'gepruefter-griff'
    monkeypatch.setattr(n, '_prozess', prozess)
    monkeypatch.setattr(n, '_startzeit', lambda k, h: 987654)
    n.starten(liste.ordner, 'server')
    n.starten(liste.ordner, 'server')
    assert len(gestartet) == 1, 'kein zweiter Agent bei wiederholtem Start'
    assert json.loads((liste.ordner / 'server.pid').read_text()) == {'pid': 123, 'startzeit': 987654}
    assert gestartet[0][1]['close_fds'] is True
    if n.os.name == 'nt':
        assert gestartet[0][1]['creationflags'] & n.subprocess.CREATE_NO_WINDOW
    else:
        assert 'creationflags' not in gestartet[0][1]
    n.stoppen(liste.ordner, 'server')
    assert beendet == [('gepruefter-griff', 0)]
    (liste.ordner / 'verwaltung_token').write_text(s['verwaltung'])
    info = n.stand(liste)
    assert info['server'] is True and info['client'] is False
    assert info['erreichbar'] is True and info['rechner_bereit'] == ['bereit']


@pytest.mark.parametrize('fremd', ['pfad', 'startzeit', 'zugriff'])
def test_starten_nach_neustart_mit_fremder_pid(nomad, monkeypatch, capsys, fremd):
    liste, _ = nomad
    ordner = liste.ordner
    (ordner / 'server.hcl').write_text(
        'ports { http = ' + liste.adresse.rsplit(':', 1)[1] + ' }\n')
    (ordner / 'server.pid').write_text(json.dumps({'pid': 123, 'startzeit': 100}))
    geoeffnet, geschlossen, gestartet = [], [], []

    def oeffnen(rechte, erben, pid):
        geoeffnet.append(pid)
        return 0 if pid == 123 and fremd == 'zugriff' else pid

    def bild(h, flags, puffer, laenge):
        puffer.value = str(ordner / ('fremd.exe' if h == 123 and fremd == 'pfad' else 'nomad.exe'))
        return True

    def zeiten(h, anfang, ende, kernel, benutzer):
        anfang._obj.dwLowDateTime = 200
        return True

    k = SimpleNamespace(
        OpenProcess=oeffnen, CloseHandle=lambda h: geschlossen.append(h),
        WaitForSingleObject=lambda h, takt: 258,
        QueryFullProcessImageNameW=bild, GetProcessTimes=zeiten,
        TerminateProcess=lambda *args: pytest.fail('Fremder Prozess darf nie beendet werden'))
    # Windows-/Start-Grenze ersetzt; Identitaetspruefung und gespeicherter Zustand bleiben echt.
    monkeypatch.setattr(n, 'os', SimpleNamespace(name='nt', path=n.os.path))
    monkeypatch.setattr(n.ctypes, 'WinDLL', lambda *args, **kw: k, raising=False)
    monkeypatch.setattr(n.ctypes, 'get_last_error', lambda: 5, raising=False)
    monkeypatch.setattr(n.subprocess, 'CREATE_NEW_PROCESS_GROUP', 0, raising=False)
    monkeypatch.setattr(n.subprocess, 'CREATE_NO_WINDOW', 0, raising=False)
    agent_port_vor_start_frei(monkeypatch, lambda argv, **kw: (
        gestartet.append(argv) or SimpleNamespace(pid=456, poll=lambda: None)))
    assert n.stand(liste)['server'] is False
    n.stoppen(ordner, 'server')
    assert 'server nicht gestartet' in capsys.readouterr().out
    assert json.loads((ordner / 'server.pid').read_text())['pid'] == 123
    n.starten(ordner, 'server')
    n.starten(ordner, 'server')
    assert len(gestartet) == 1
    assert json.loads((ordner / 'server.pid').read_text()) == {'pid': 456, 'startzeit': 200}
    assert n.stand(liste)['server'] is True
    assert geoeffnet.count(123) == 3
    assert geschlossen.count(123) == (0 if fremd == 'zugriff' else 3)
    assert geschlossen.count(456) == 3


def test_default_liste_und_ausfall_vor_packen(tmp_path, monkeypatch):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'an': True, 'transport_server': 'https://example.invalid/privat.git',
        'protokoll_ausgaben': [], 'puls_abstand_s': 5,
        'nomad': {'adresse': 'http://127.0.0.1:4646', 'ordner': str(tmp_path / 'nomad')}}))
    monkeypatch.setenv('KS_VERTEILER_CONFIG', str(config))
    monkeypatch.delenv('KS_VERTEILER_LISTE', raising=False)
    assert v._liste() is n
    def unerreichbar():
        raise OSError('Netz nicht erreichbar')
    monkeypatch.setattr(n, 'erreichbar', unerreichbar)
    def verboten(*args, **kwargs):
        pytest.fail('Bei unerreichbarer Liste weder Packen, Schieben noch Modell')
    monkeypatch.setattr(v, 'packen', verboten)
    monkeypatch.setattr(w, 'git', verboten)
    code, stdout, stderr = v.vertreten(['python', 'adapter.py'], ticket_ordner=tmp_path, puls_datei=None)
    assert code == 1 and stdout == ''
    assert 'auftragsliste_nicht_erreichbar' in stderr


def test_nomad_zuordnung_und_liste_je_ticket(nomad, monkeypatch):
    liste, _ = nomad
    gesehen = []
    jobs = [{'ID': 'eigen', 'Status': 'running', 'Meta': {'ticket': '5547'}},
            {'ID': 'beendet', 'Status': 'dead', 'Meta': {'ticket': '5547'}},
            {'ID': 'fremd', 'Status': 'running', 'Meta': {'ticket': '4711'}},
            {'ID': 'ohne', 'Status': 'pending', 'Meta': None}]

    def anfrage(methode, pfad, daten=None, **_kw):
        gesehen.append((methode, pfad, daten))
        return jobs if methode == 'GET' else {}

    monkeypatch.setattr(liste, 'anfrage', anfrage)
    assert liste.auftraege('5547') == ['eigen']
    assert gesehen[0][1] == '/v1/jobs?meta=true'
    liste.einreichen('a', {'ticket_nr': '5547'})
    liste.einreichen('b', {'ticket_nr': None})
    assert gesehen[1][2]['Job']['Meta'] == {'ticket': '5547'}
    assert 'Meta' not in gesehen[2][2]['Job']
