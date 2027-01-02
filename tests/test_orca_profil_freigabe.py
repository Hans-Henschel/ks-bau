"""Fixture-Tests fuer die Orca-Profilfreigabe (GL-32)."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest

from scripts import orca_profil_freigabe as freigabe


@pytest.fixture
def db(tmp_path):
    pfad = tmp_path / 'profile-state.db'
    with sqlite3.connect(pfad) as con:
        con.executescript('''
            CREATE TABLE profile_state_documents(domain TEXT PRIMARY KEY, payload TEXT,
                domain_version INTEGER, revision INTEGER, updated_at INTEGER, content_hash TEXT);
            CREATE TABLE profile_state_meta(key TEXT PRIMARY KEY, value TEXT);
        ''')
        payload = json.dumps({'fremd': 'geheim-ä', 'zahl': 1.25,
                              'workspaceBoardAvailable': False})
        con.execute('INSERT INTO profile_state_documents VALUES (?, ?, ?, ?, ?, ?)',
                    ('settings', payload, 1, 7, 100, hashlib.sha256(payload.encode()).hexdigest()))
        con.execute('INSERT INTO profile_state_meta VALUES (?, ?)', ('revision', '12'))
    return pfad


def lesen(db):
    with sqlite3.connect(db) as con:
        return con.execute('SELECT payload, revision, content_hash, updated_at FROM profile_state_documents').fetchone()


def setzen(db, *args):
    return freigabe.main(['setzen', '--db', str(db), *args], app_laeuft=lambda: False)


def test_zeigen_liest_schalter(db, capsys):
    assert freigabe.main(['zeigen', '--db', str(db)]) == 0
    ausgabe = capsys.readouterr().out
    assert 'workspaceBoardAvailable: aus' in ausgabe
    assert 'worktreeCardStyleInSettings: fehlt (gilt als an bei altem Profil)' in ausgabe


def test_setzen_setzt_true_und_laesst_rest(db):
    assert setzen(db) == 0
    payload = json.loads(lesen(db)[0])
    assert payload['fremd'] == 'geheim-ä' and payload['zahl'] == 1.25
    assert list(payload)[:3] == ['fremd', 'zahl', 'workspaceBoardAvailable']
    assert all(payload[k] is True for k in freigabe.SCHALTER)


def test_setzen_hash_und_revision(db):
    assert setzen(db) == 0
    payload, revision, digest, updated = lesen(db)
    assert digest == hashlib.sha256(payload.encode('utf-8')).hexdigest()
    assert revision == 8 and updated > 100
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT value FROM profile_state_meta WHERE key='revision'").fetchone()[0] == '13'


def test_setzen_verweigert_bei_laufender_app(db):
    vorher = lesen(db)
    assert freigabe.main(['setzen', '--db', str(db)], app_laeuft=lambda: True) == 3
    assert lesen(db) == vorher
    assert not list(db.parent.glob('*.sicherung-*'))


def test_setzen_legt_sicherung_an(db):
    vorher = lesen(db)
    assert setzen(db) == 0
    sicherungen = list(db.parent.glob('*.sicherung-*'))
    assert len(sicherungen) == 1
    assert lesen(sicherungen[0]) == vorher


def alles(db):
    """Alle Zeilen und Spalten aller Tabellen."""
    with sqlite3.connect(db) as con:
        tabellen = [z[0] for z in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {t: con.execute(f'SELECT * FROM "{t}" ORDER BY 1').fetchall() for t in tabellen}


def test_zurueck_stellt_wieder_her(db):
    with sqlite3.connect(db) as con:
        con.execute("INSERT INTO profile_state_documents VALUES ('anderes', '{}', 1, 3, 50, 'x')")
        con.execute("INSERT INTO profile_state_meta VALUES ('profile_id', 'p1')")
    vorher = alles(db)
    assert setzen(db) == 0
    assert alles(db) != vorher
    sicherung = next(db.parent.glob('*.sicherung-*'))
    assert freigabe.main(['zurueck', '--db', str(db), '--sicherung', str(sicherung)], app_laeuft=lambda: False) == 0
    assert alles(db) == vorher


def test_mit_dashboard_setzt_ever_enabled(db):
    assert setzen(db, '--mit-dashboard') == 0
    assert json.loads(lesen(db)[0])['experimentalAgentDashboardEverEnabled'] is True


def test_zeigen_gibt_keine_fremden_werte_aus(db, capsys):
    assert freigabe.main(['zeigen', '--db', str(db)]) == 0
    # Die erste Zeile ist der verlangte Pfad, der den Testnamen enthalten kann.
    ausgabe = '\n'.join(capsys.readouterr().out.splitlines()[1:])
    assert 'geheim-ä' not in ausgabe and '1.25' not in ausgabe and 'fremd' not in ausgabe


def test_schon_an_schreibt_nicht(db, capsys):
    assert setzen(db) == 0
    vorher = lesen(db)
    sicherungen = list(db.parent.glob('*.sicherung-*'))
    assert setzen(db) == 0
    assert 'schon an' in capsys.readouterr().out
    assert lesen(db) == vorher
    assert list(db.parent.glob('*.sicherung-*')) == sicherungen


@pytest.mark.parametrize('payload', [None, '[]'])
def test_defekte_settings_schreiben_nicht(db, payload):
    with sqlite3.connect(db) as con:
        if payload is None:
            con.execute('DELETE FROM profile_state_documents')
        else:
            con.execute('UPDATE profile_state_documents SET payload=?', (payload,))
    assert setzen(db) == 2
    assert not list(db.parent.glob('*.sicherung-*'))


def test_zurueck_verweigert_bei_laufender_app(db):
    assert setzen(db) == 0
    vorher = lesen(db)
    sicherung = next(db.parent.glob('*.sicherung-*'))
    assert freigabe.main(['zurueck', '--db', str(db), '--sicherung', str(sicherung)], app_laeuft=lambda: True) == 3
    assert lesen(db) == vorher


@pytest.mark.parametrize('wert', [None, 'kaputt', '1.5'])
def test_setzen_ohne_meta_revision_bricht_ab(db, capsys, wert):
    with sqlite3.connect(db) as con:
        if wert is None:
            con.execute("DELETE FROM profile_state_meta WHERE key='revision'")
        else:
            con.execute("UPDATE profile_state_meta SET value=? WHERE key='revision'", (wert,))
    vorher = alles(db)
    assert setzen(db) == 2
    assert 'profile_state_meta.revision' in capsys.readouterr().err
    assert alles(db) == vorher
    assert not list(db.parent.glob('*.sicherung-*'))


@pytest.mark.parametrize('schaden', [
    "UPDATE profile_state_documents SET payload='[]'",
    'DELETE FROM profile_state_documents',
])
def test_zurueck_heilt_beschaedigtes_ziel(db, schaden):
    vorher = alles(db)
    assert setzen(db) == 0
    sicherung = next(db.parent.glob('*.sicherung-*'))
    with sqlite3.connect(db) as con:
        con.execute(schaden)
    assert freigabe.main(['zurueck', '--db', str(db), '--sicherung', str(sicherung)], app_laeuft=lambda: False) == 0
    assert alles(db) == vorher


def test_setzen_rollback_bei_fehler(db, capsys):
    # Der Trigger wirft beim Meta-UPDATE, also nach dem UPDATE der settings-Zeile.
    with sqlite3.connect(db) as con:
        con.execute('''CREATE TRIGGER stoerung BEFORE UPDATE ON profile_state_meta
                       BEGIN SELECT RAISE(ABORT, 'eingespritzter Fehler'); END''')
    vorher = alles(db)
    assert setzen(db) == 2
    assert 'eingespritzter Fehler' in capsys.readouterr().err
    assert alles(db) == vorher


def test_orca_laeuft_posix_ohne_creationflags_fehler(monkeypatch):
    """T13: unter POSIX wirft subprocess.run bei creationflags != 0 einen ValueError."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import start_hilfe

    aufrufe = []

    def pgrep(befehl, **kwargs):
        if kwargs.get('creationflags', 0) != 0:
            raise ValueError('creationflags is only supported on Windows platforms')
        aufrufe.append(befehl)
        return subprocess.CompletedProcess(befehl, 1, '', '')

    monkeypatch.setattr(start_hilfe, '_NT', False)
    monkeypatch.setattr(freigabe, 'os', SimpleNamespace(name='posix'))
    monkeypatch.setattr(freigabe.subprocess, 'run', pgrep)
    assert freigabe.orca_laeuft() is False
    assert aufrufe == [['pgrep', '-x', 'orca'], ['pgrep', '-x', 'Orca']]


@pytest.mark.parametrize('stdout, exit_code, erwartet', [
    ('"Orca.exe","4711","Console","1","100.000 K"\n', 0, 3),
    ('INFORMATION: Es werden keine Aufgaben ausgef\u00fchrt.\n', 0, 0),
    ('', 1, 2),
])
def test_orca_laeuft_erkennt_tasklist(db, monkeypatch, stdout, exit_code, erwartet):
    def tasklist(befehl, **kwargs):
        assert befehl[0] == 'tasklist'
        ergebnis = subprocess.CompletedProcess(befehl, exit_code, stdout, '')
        if kwargs.get('check'):
            ergebnis.check_returncode()
        return ergebnis

    # Nur das os des Moduls ersetzen; ein globales os.name='nt' verbiegt pathlib.
    monkeypatch.setattr(freigabe, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(freigabe.subprocess, 'run', tasklist)
    if exit_code:
        with pytest.raises(subprocess.CalledProcessError):
            freigabe.orca_laeuft()
    else:
        assert freigabe.orca_laeuft() is (erwartet == 3)
    vorher = alles(db)
    assert freigabe.main(['setzen', '--db', str(db)]) == erwartet
    assert (alles(db) == vorher) is (erwartet != 0)
