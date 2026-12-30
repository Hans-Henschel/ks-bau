"""A2-T: ausschließlich Fake-Eingaben und Fake-shutdown, keine echten Ordner."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from scripts import pc_aus_wenn_fertig as pc
from scripts.hooks import ruhig_marke as hook


JETZT = datetime(2026, 10, 23, 12, tzinfo=timezone.utc)
# Schlaf waehrend der Vorwarnzeit im Ruhe-Weg (#6072): alle TAKT bis kurz vor dem Aus.
BEWACHT = pc.VORWARNUNG - 20


@pytest.fixture(autouse=True)
def keine_echten_prozesse(monkeypatch):
    def verboten(*args, **kwargs):
        pytest.fail('Test versucht einen echten Prozess zu starten')
    monkeypatch.setattr(pc.subprocess, 'run', verboten)


def marke(ereignis='stop', tasks=0, alter=60):
    return dict(session_id='s1', zeit_utc=(JETZT - timedelta(seconds=alter)).strftime(pc.ZEITFORMAT),
                ereignis=ereignis, background_tasks=tasks)


class Fakes:
    def __init__(self, marks=None, age=60, processes=None):
        self.marks = [marke()] if marks is None else marks
        self.age = age
        self.processes = [] if processes is None else processes
        self.now = JETZT
        self.lines = []
        self.calls = []
        self.sleeps = []
        self.gesendet = []
        self.seam = pc.Naehte(
            marken=lambda _: self.marks,
            verlaeufe=lambda _: [('s1',) + ((JETZT - timedelta(seconds=self.age)).timestamp(),) * 2],
            prozesse=lambda: self.processes, jetzt=lambda: self.now,
            schlafen=self.sleep, shutdown=self.shutdown, ausgabe=self.lines.append,
            orca_liste=self.kein_orca, orca_senden=self.kein_orca,
            stopp_da=lambda: None, shutdown_abbrechen=self.kein_orca,
        )

    def kein_orca(self, *args):
        raise AssertionError('Test ruft echtes orca')

    def leeres_orca(self):
        self.seam.orca_liste = lambda: dict(ok=True, result=dict(
            agents=[], truncated=False, hostScope=dict(hostIds=['local'], omittedHostIds=[])))

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += timedelta(seconds=seconds)

    def shutdown(self):
        self.calls.append('fake shutdown')
        return SimpleNamespace(returncode=0, stdout='fake ok', stderr='')

    def check(self):
        return pc.pruefen('fake-marks', 'fake-projects', self.now, self.seam)

    def run(self, *args):
        return pc.main(['--marken-ordner', 'fake-marks', '--projekte-ordner', 'fake-projects', *args],
                       naehte=self.seam, plattform='win32', umgebung={})


def process(token='pytest', age=60):
    return dict(Name='python.exe', CommandLine=f'python -m {token}', ProcessId=42,
                ParentProcessId=1,
                CreationDate=(JETZT - timedelta(seconds=age)).isoformat())


def test_beispiel_1_neuer_hauptverlauf():
    f = Fakes(age=10)
    assert not f.check().ruhig
    assert f.run('--einmal') == 0
    assert not f.calls


def test_beispiel_2_zwei_pruefungen_genau_ein_aus():
    f = Fakes()
    assert f.run() == 0
    assert f.calls == ['fake shutdown']
    assert sum(f.sleeps) == pc.INTERVALL + BEWACHT
    assert sum('/2)' in line for line in f.lines) == 2


def test_beispiel_3_alter_pytest_sichtbar_ignoriert():
    f = Fakes(processes=[process(age=pc.PYTEST_ALTER + 1)])
    result = f.check()
    assert result.ruhig
    assert 'pytest älter als P ignoriert' in result.hinweise[-1]
    assert 'PID 42' in result.hinweise[-1]
    assert '5401 s' in result.hinweise[-1]


def runner_prozess(name, age):
    # Dienst-Prozesse fremder Konten liefern keine Kommandozeile, nur den Namen.
    p = process(age=age)
    p.update(Name=name, CommandLine=None, ProcessId=77)
    return p


@pytest.mark.parametrize('age', [60, 3 * pc.PYTEST_ALTER])
def test_runner_worker_blockiert_unabhaengig_vom_alter(age):
    result = Fakes(processes=[runner_prozess('Runner.Worker.exe', age)]).check()
    assert not result.ruhig
    assert result.gruende == ['Prüfjob läuft: Runner.Worker PID 77']


def test_runner_listener_allein_ist_ruhig():
    processes = [runner_prozess(name, 60) for name in ('Runner.Listener.exe', 'RunnerService.exe')]
    assert Fakes(processes=processes).check().ruhig


@pytest.mark.parametrize('name', ['pytest.exe', 'py.test.exe'])
@pytest.mark.parametrize('cmd', [None, '', 'unrelated build.py'])
@pytest.mark.parametrize('age', [60, pc.PYTEST_ALTER])
def test_pytest_launcher_jung_blockiert(name, cmd, age):
    p = process(age=age)
    p.update(Name=name, CommandLine=cmd)
    result = Fakes(processes=[p]).check()
    assert not result.ruhig
    assert result.gruende == ['Arbeitsprozess PID 42: pytest']


@pytest.mark.parametrize('name', ['pytest.exe', 'py.test.exe'])
@pytest.mark.parametrize('cmd', [None, 'unrelated build.py'])
def test_pytest_launcher_alt_sichtbar_ignoriert(name, cmd):
    p = process(age=pc.PYTEST_ALTER + 1)
    p.update(Name=name, CommandLine=cmd)
    result = Fakes(processes=[p]).check()
    assert result.ruhig
    assert result.hinweise[-1] == (
        f'pytest älter als P ignoriert: PID 42, Alter {pc.PYTEST_ALTER + 1} s '
        f'(P={pc.PYTEST_ALTER} s)'
    )


@pytest.mark.parametrize('name', ['PYTEST.EXE', 'PY.TEST.EXE'])
@pytest.mark.parametrize('fehlend', [False, True])
def test_pytest_launcher_ohne_startzeit_nicht_messbar(name, fehlend):
    p = process()
    p.update(Name=name, CommandLine=None, CreationDate=None)
    if fehlend:
        del p['CreationDate']
    result = Fakes(processes=[p]).check()
    assert not result.ruhig
    assert any('pytest PID 42: Alter nicht messbar' in grund for grund in result.gruende)


def test_beispiel_4_nur_pruefen_nie_shutdown():
    f = Fakes()
    assert f.run('--nur-pruefen') == 0
    assert not f.calls
    assert any('würde ausschalten' in line for line in f.lines)


def test_beispiel_5_frist_trotz_sitzung_und_prozess():
    f = Fakes(marks=[], processes=[process('build.py')])
    f.leeres_orca()
    # Beispiel 5 (Umstellung auf festen Zeitpunkt, Audit R1): die Uhr startet am
    # selben Tag kurz vor der Grenze; beim Überschreiten kommt das Aus trotzdem,
    # und die Ausgabe nennt die laufende Sitzung und den Arbeitsprozess.
    start = JETZT.astimezone().replace(hour=6, minute=58, second=0, microsecond=0)
    f.now = start
    assert f.run('--spaetestens', '07:00', '--intervall', '90') == 0
    assert len(f.calls) == 1
    assert sum(f.sleeps) == 120 + pc.MIN_WARTEZEIT
    assert sum('/2)' in line for line in f.lines) == 2
    frist_zeile = next(line for line in f.lines if 'Spätestens-Zeit erreicht' in line)
    assert 's1' in frist_zeile and 'PID 42' in frist_zeile
    zeitpunkt_zeile = next(line for line in f.lines if 'Spätestens-Zeitpunkt' in line)
    assert start.strftime('%Y-%m-%dT07:00:00') in zeitpunkt_zeile


def test_frist_nachts_gestartet_kein_aus_beim_start():
    # Audit R1: Start 23:00 mit --spaetestens 07:00 — die Grenze von heute
    # Morgen ist vorbei; fest gelegt wird morgen 07:00, beim Start also kein Aus.
    f = Fakes(marks=[], processes=[process('build.py')])
    f.leeres_orca()
    start = JETZT.astimezone().replace(hour=23, minute=0, second=0, microsecond=0)
    f.now = start
    ziel = start + timedelta(days=1, hours=8)  # Folgetag 07:00 lokale Zeit

    def springe(sekunden):
        f.sleeps.append(sekunden)
        f.now = ziel if f.now < ziel else f.now + timedelta(seconds=sekunden)

    f.seam.schlafen = springe
    # Laufende Sitzung am Aus-Zeitpunkt: Marke und Verlauf frisch gemessen.
    def laufend(_):
        brand = (f.now - timedelta(seconds=60)).astimezone(timezone.utc).strftime(pc.ZEITFORMAT)
        return [dict(session_id='s1', zeit_utc=brand, ereignis='stop', background_tasks=1)]
    f.seam.marken = laufend
    f.seam.verlaeufe = lambda _: [('s1',) + ((f.now - timedelta(seconds=54)).timestamp(),) * 2]
    assert f.run('--spaetestens', '07:00') == 0
    frist_zeile = next(line for line in f.lines if 'Spätestens-Zeitpunkt' in line)
    assert (start + timedelta(days=1)).strftime('%Y-%m-%dT07:00:00') in frist_zeile
    # Genau ein Aus, und zwar erst nach dem Sprung auf den Folgetag 07:00.
    assert len(f.calls) == 1
    # Der erste Sprung bleibt; anschließend muss auch die neue Mindestwartezeit vergehen.
    assert len(f.sleeps) == 1 + pc.MIN_WARTEZEIT / pc.TAKT
    aus_zeile = next(line for line in f.lines if 'Spätestens-Zeit erreicht' in line)
    assert 's1' in aus_zeile and 'PID 42' in aus_zeile


def test_frist_gleicher_tag_wenn_noch_vor_uns():
    f = Fakes(marks=[], processes=[process('build.py')])
    f.leeres_orca()
    start = JETZT.astimezone().replace(hour=6, minute=0, second=0, microsecond=0)
    f.now = start
    ziel = start.replace(hour=7, minute=0)
    f.seam.schlafen = lambda s: setattr(f, 'now', ziel if f.now < ziel else f.now + timedelta(seconds=s))
    assert f.run('--spaetestens', '07:00') == 0
    frist_zeile = next(line for line in f.lines if 'Spätestens-Zeitpunkt' in line)
    # Grenze liegt am selben Kalendertag wie der Start.
    assert start.strftime('%Y-%m-%dT07:00:00') in frist_zeile


def test_berechne_frist_grenzen():
    uhr = datetime.strptime('07:00', '%H:%M').time()
    start = JETZT.astimezone().replace(minute=0, second=0, microsecond=0)
    frueh = start.replace(hour=6)
    # 06:00 gestartet: 07:00 liegt heute noch vor uns → heute.
    assert pc.berechne_frist(frueh, uhr) == frueh.replace(hour=7, tzinfo=None)
    # Genau 07:00 gestartet: das Vorkommen liegt nicht mehr vor uns → morgen.
    assert pc.berechne_frist(start.replace(hour=7), uhr) == \
        (start.replace(hour=7) + timedelta(days=1)).replace(tzinfo=None)
    # 23:00 gestartet: Grenze am Folgetag.
    nacht = start.replace(hour=23)
    frist = pc.berechne_frist(nacht, uhr)
    assert frist.date() == (nacht + timedelta(days=1)).date() and frist.hour == 7


def test_beispiel_6_ohne_marke():
    # Hans 2026-10-28: erste Prüfung, ohne Marke, Hauptdatei innerhalb INTERVALL geschrieben -> Router arbeitet.
    result = Fakes(marks=[]).check()
    assert not result.ruhig
    assert any(g.startswith('Sitzung s1: ohne Marke') for g in result.gruende)


def test_beispiel_9_neuer_zug_trotz_subagent(tmp_path):
    project = tmp_path / 'projekt'
    project.mkdir()
    main = project / 's1.jsonl'
    main.write_text('KEIN JSON: Inhalt darf nicht gelesen werden', encoding='utf-8')
    os.utime(main, (JETZT.timestamp() - 120,) * 2)
    sub = project / 's1' / 'subagents'
    sub.mkdir(parents=True)
    child = sub / 'agent.jsonl'
    child.write_text('nicht lesen', encoding='utf-8')
    os.utime(child, (JETZT.timestamp(),) * 2)
    f = Fakes(marks=[marke(alter=1200)])
    f.seam.verlaeufe = pc.verlaeufe_finden
    result = pc.pruefen('fake', tmp_path, JETZT, f.seam)
    assert not result.ruhig
    assert any('Haupt-Verlauf später' in reason for reason in result.gruende)
    assert list(pc.verlaeufe_finden(tmp_path)) == [
        ('s1', main.stat().st_mtime, child.stat().st_mtime)]


def test_beispiel_10_hintergrund_arbeitet():
    assert not Fakes(marks=[marke(tasks=1)]).check().ruhig


def test_beispiel_11_wartet():
    # W-AUTOAUS-4: wartet-Marke ohne Hintergrund-Arbeit hält den PC nicht an.
    assert Fakes(marks=[marke('wartet', None)]).check().ruhig


def test_wartet_mit_hintergrund_arbeit_blockiert():
    assert not Fakes(marks=[marke('wartet', 2)]).check().ruhig


def test_unbekanntes_ereignis_zaehlt_nicht():
    # Hans 2026-10-28: unbekannt zählt nicht rein (vorher: blockiert). Nur eine Zahl > 0 blockiert.
    assert Fakes(marks=[marke('idle', 0)]).check().ruhig
    assert Fakes(marks=[marke('idle', None)]).check().ruhig
    assert not Fakes(marks=[marke('idle', 1)]).check().ruhig


def test_zaehler_setzt_zurueck():
    f = Fakes()
    def sleep(seconds):
        f.sleep(seconds)
        f.marks = [marke(tasks=1)] if sum(f.sleeps) <= pc.INTERVALL else [marke()]
    f.seam.schlafen = sleep
    assert f.run() == 0
    assert sum(f.sleeps) == 3 * pc.INTERVALL + BEWACHT
    assert sum('/2)' in line for line in f.lines) == 4
    assert len(f.calls) == 1
    assert '(0/2)' in f.lines[1]


def test_nicht_windows_bricht_vor_jedem_lesezugriff_ab():
    f = Fakes()
    f.seam.marken = lambda _: pytest.fail('darf nicht lesen')
    assert pc.main([], naehte=f.seam, plattform='linux', umgebung={}) == 2
    assert not f.calls


def test_subagent_ohne_hauptdatei_ist_keine_sitzung(tmp_path):
    sub = tmp_path / 'projekt' / 's1' / 'subagents'
    sub.mkdir(parents=True)
    (sub / 'agent.jsonl').write_text('nicht lesen', encoding='utf-8')
    assert list(pc.verlaeufe_finden(tmp_path)) == []


@pytest.mark.parametrize('token', ['build.py', 'gegencheck.py', 'cli_adapter.py',
                                 'welle_merge.py', 'kontra.py', 'pytest',
                                 'gobias_messung.py', 'holdout_probe.py'])
def test_arbeitsprozesse_blockieren(token):
    assert not Fakes(processes=[process(token)]).check().ruhig


def test_oberprozesse_zaehlen_nicht():
    assert Fakes(processes=[dict(Name='opencode.exe', CommandLine='opencode run'),
                            dict(Name='pi.exe', CommandLine='pi')]).check().ruhig


def test_startzeit_nicht_messbar_blockiert():
    p = process()
    p['CreationDate'] = None
    assert not Fakes(processes=[p]).check().ruhig


@pytest.mark.parametrize('cmd', [None, ''])
def test_unlesbare_kommandozeile_alt_ist_hinweis(cmd):
    p = process(age=pc.PYTEST_ALTER + 1)
    p.update(Name='pythonw.exe', CommandLine=cmd)
    result = Fakes(processes=[p]).check()
    assert result.ruhig
    assert result.gruende == []
    assert result.hinweise[-1] == (
        '1 Python-Prozess(e) ohne lesbare Kommandozeile älter als P ignoriert '
        f'(P={pc.PYTEST_ALTER} s)'
    )
    assert '5400 s' in result.hinweise[-1]


@pytest.mark.parametrize('cmd', [None, ''])
@pytest.mark.parametrize('age', [0, 60, pc.PYTEST_ALTER])
def test_unlesbare_kommandozeile_jung_blockiert(cmd, age):
    p = process(age=age)
    p['CommandLine'] = cmd
    result = Fakes(processes=[p]).check()
    assert not result.ruhig
    assert result.gruende == ['Python PID 42: Kommandozeile nicht lesbar, jünger als P']
    assert not any('älter als P ignoriert' in h for h in result.hinweise)


@pytest.mark.parametrize('fehlend', [False, True])
def test_unlesbare_kommandozeile_ohne_startzeit_blockiert(fehlend):
    p = process()
    p.update(CommandLine=None, CreationDate=None)
    if fehlend:
        del p['CreationDate']
    result = Fakes(processes=[p]).check()
    assert not result.ruhig
    assert any('Python PID 42: Alter nicht messbar' in grund for grund in result.gruende)
    assert not any('älter als P ignoriert' in h for h in result.hinweise)


def test_lesbare_arbeit_trotz_unlesbarer_python_prozesse_blockiert():
    ohne1 = process(age=pc.PYTEST_ALTER + 1)
    ohne1.update(CommandLine=None, ProcessId=42)
    ohne2 = process(age=pc.PYTEST_ALTER + 1)
    ohne2.update(CommandLine='', ProcessId=43)
    arbeit = process('build.py')
    arbeit['ProcessId'] = 44
    result = Fakes(processes=[ohne1, ohne2, arbeit]).check()
    assert not result.ruhig
    assert result.gruende == ['Arbeitsprozess PID 44: build.py']
    assert result.hinweise[-1] == (
        '2 Python-Prozess(e) ohne lesbare Kommandozeile älter als P ignoriert '
        f'(P={pc.PYTEST_ALTER} s)'
    )


def test_prozessabfrage_fehler_blockiert():
    f = Fakes()
    def kaputt():
        raise OSError('CIM nicht lesbar')
    f.seam.prozesse = kaputt
    assert not f.check().ruhig


def test_prozessabfrage_zeitlimit_meldet_zeitlimit():
    # PROZESS_TIMEOUT: hängt die Abfrage, meldet die Prüfung laut Zeitlimit — nie ruhig, nie stumm.
    f = Fakes()
    def haengt():
        raise subprocess.TimeoutExpired(cmd='powershell.exe', timeout=pc.PROZESS_TIMEOUT)
    f.seam.prozesse = haengt
    result = f.check()
    assert not result.ruhig
    assert 'Prozessliste nicht lesbar (Zeitlimit)' in result.gruende


def test_startzeit_mit_sieben_nachkommastellen_messbar():
    p = process()
    p['CreationDate'] = '2026-10-23T11:59:00.1234567+00:00'  # 60 s vor JETZT
    prozess = Fakes(processes=[p])
    result = prozess.check()
    # Alter messbar: pytest (60 s alt, unter P) zählt als Arbeit, kein „nicht messbar“.
    assert not result.ruhig
    assert not any('nicht messbar' in grund for grund in result.gruende)
    assert 'Arbeitsprozess PID 42: pytest' in result.gruende


def test_startzeit_grenzen():
    assert pc.startzeit('2026-10-23T16:40:00.1234567+02:00') == \
        datetime(2026, 10, 23, 16, 40, 0, 123456, tzinfo=timezone(timedelta(hours=2)))
    assert pc.startzeit('2026-10-23T16:40:00Z') == \
        datetime(2026, 10, 23, 16, 40, 0, tzinfo=timezone.utc)
    assert pc.startzeit('2026-10-23T11:59:00+00:00').minute == 59
    with pytest.raises(ValueError):
        pc.startzeit('2026-10-23T16:40:00')  # keine Zeitzone → nicht messbar


def test_defekte_marke_und_fehlender_verlauf_blockieren(tmp_path):
    (tmp_path / 'kaputt.json').write_text('{', encoding='utf-8')
    f = Fakes()
    f.seam.marken = pc.marken_lesen
    assert not pc.pruefen(tmp_path, 'fake', JETZT, f.seam).ruhig
    f.seam.verlaeufe = pc.verlaeufe_finden
    assert not pc.pruefen(tmp_path, tmp_path / 'fehlt', JETZT, f.seam).ruhig


def test_letzte_marke_gewinnt(tmp_path):
    for name, data in [('a', marke()), ('b', marke('wartet', 1, alter=10))]:
        (tmp_path / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')
    f = Fakes()
    f.seam.marken = pc.marken_lesen
    assert not pc.pruefen(tmp_path, 'fake', JETZT, f.seam).ruhig


def test_grenzen_n_t_p():
    assert Fakes(age=60 - pc.TOLERANZ).check().ruhig
    assert not Fakes(age=60 - pc.TOLERANZ - 1).check().ruhig
    assert Fakes(marks=[], age=pc.SITZUNGSALTER).check().ruhig
    assert not Fakes(processes=[process(age=pc.PYTEST_ALTER)]).check().ruhig


def test_einmal_auch_bei_frist_nie_shutdown():
    f = Fakes()
    assert f.run('--einmal', '--spaetestens', '00:00') == 0
    assert not f.calls


def test_fehlende_umgebung_kein_rueckfall():
    f = Fakes()
    assert pc.main([], naehte=f.seam, plattform='win32', umgebung={}) == 2
    assert any('LOCALAPPDATA fehlt' in line for line in f.lines)


def test_strg_c_sauber():
    f = Fakes(marks=[])
    def abbrechen(_):
        raise KeyboardInterrupt
    f.seam.schlafen = abbrechen
    assert f.run() == 0
    assert not f.calls


@pytest.mark.parametrize('arg', ['0', '-1', 'nan', 'inf'])
def test_ungueltiges_intervall(arg):
    with pytest.raises(SystemExit) as exc:
        Fakes().run('--intervall', arg)
    assert exc.value.code == 2


# --- W-AUTOAUS-3 (E1, E1b, E1c, E2, E3) -------------------------------------------------------

WEGWERF = 'C--Users-x-AppData-Local-Temp-ks-pr2m-a'
PROJ = 'G--proj'


def jsonl(ordner, name, alter):
    """Legt eine Verlaufsdatei an; mtime = JETZT - alter."""
    ordner.mkdir(parents=True, exist_ok=True)
    datei = ordner / name
    datei.write_text('nicht lesen', encoding='utf-8')
    os.utime(datei, (JETZT.timestamp() - alter,) * 2)
    return datei


def echte_verlaeufe(f):
    f.seam.verlaeufe = pc.verlaeufe_finden
    return f


def test_wegwerf_ordner_zaehlt_nicht_und_wird_gemeldet(tmp_path):
    jsonl(tmp_path / WEGWERF, 's9.jsonl', 10)
    jsonl(tmp_path / 'C--Users-y-APPDATA-LOCAL-TEMP-opencode-ks-b', 's8.jsonl', 10)
    result = pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam)
    assert result.ruhig
    assert '2 Wegwerf-Ordner übersprungen' in result.hinweise


def test_wegwerf_ordner_unter_neuem_temp_ort_d_temp_zaehlt_nicht(tmp_path):
    # E5b Bau-Schritt 1 (GL-19, Beispiel (a)): mit TEMP=D:\Temp heisst der Projektordner eines
    # Wegwerf-Laufs `D--Temp-...` und darf nicht als Sitzung zaehlen (Claude kodiert den Pfad so).
    jsonl(tmp_path / 'D--Temp-ks-pr2m-a', 's7.jsonl', 10)
    jsonl(tmp_path / 'd--temp-opencode-ks-b', 's6.jsonl', 10)
    result = pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam)
    assert result.ruhig
    assert '2 Wegwerf-Ordner übersprungen' in result.hinweise


def test_echtes_repo_unter_d_zaehlt_weiter_neben_d_temp_wegwerf(tmp_path):
    # Gegenprobe: ein echter Projektordner auf D: (`D--00-AI-Projekte-...`) bleibt eine Sitzung.
    jsonl(tmp_path / 'D--00-AI-Projekte-01-Bau-System', 's1.jsonl', 10)
    jsonl(tmp_path / 'D--Temp-ks-pr2m-a', 's7.jsonl', 10)
    assert not pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam).ruhig


def test_repo_sitzung_ohne_marke_jung_blockiert(tmp_path):
    # Erste Prüfung: Hauptdatei vor 2 min (innerhalb INTERVALL) -> nicht ruhig.
    jsonl(tmp_path / PROJ, 's1.jsonl', 120)
    result = pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam)
    assert not result.ruhig
    assert any(g.startswith('Sitzung s1: ohne Marke') for g in result.gruende)


def test_ohne_marke_ohne_frische_schreibung_ist_ruhig(tmp_path):
    # Hans 2026-10-28: Hauptdatei vor 30 min, erste Prüfung -> ruhig.
    jsonl(tmp_path / PROJ, 's1.jsonl', 1800)
    f = echte_verlaeufe(Fakes(marks=[]))
    assert pc.pruefen('fake', tmp_path, JETZT, f.seam).ruhig
    # ... und auch mit voriger Prüfung ohne Schreibung seither.
    r = pc.pruefen('fake', tmp_path, JETZT, f.seam, seit=JETZT - timedelta(seconds=300))
    assert r.ruhig and r.aktivitaet == []


def test_ohne_marke_schreibung_seit_voriger_pruefung_zaehlt(tmp_path):
    jsonl(tmp_path / PROJ, 's1.jsonl', 100)
    f = echte_verlaeufe(Fakes(marks=[]))
    r = pc.pruefen('fake', tmp_path, JETZT, f.seam, seit=JETZT - timedelta(seconds=300))
    assert r.aktivitaet == ['s1']  # E3: setzt den Ruhe-Zähler zurück


def test_unlesbare_marke_zaehlt_nicht(tmp_path):
    jsonl(tmp_path / PROJ, 's1.jsonl', 1800)
    f = echte_verlaeufe(Fakes(marks=[dict(session_id='s1', zeit_utc='kaputt')]))
    assert pc.pruefen('fake', tmp_path, JETZT, f.seam).ruhig


def test_repo_sitzung_aelter_als_n_zaehlt_nicht(tmp_path):
    jsonl(tmp_path / PROJ, 's1.jsonl', pc.SITZUNGSALTER)
    assert pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam).ruhig


def test_temp_ordner_ohne_folgebindestrich_zaehlt_weiter(tmp_path):
    jsonl(tmp_path / 'C--Users-hansh-AppData-Local-Temp', 's1.jsonl', 10)
    assert not pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam).ruhig


def test_fall_6_subagent_jung_hauptdatei_alt_blockiert(tmp_path):
    # Hans 2026-10-28: erste Prüfung, ohne Marke zählt nur die Hauptdatei innerhalb INTERVALL;
    # eine junge Subagent-Datei allein zählt erst über E3 (nächster Test). Name bleibt, Aussage: ruhig.
    jsonl(tmp_path / PROJ, 's1.jsonl', pc.SITZUNGSALTER + 100)
    jsonl(tmp_path / PROJ / 's1' / 'subagents', 'a.jsonl', 30)
    ((sid, haupt, akt),) = pc.verlaeufe_finden(tmp_path)
    assert sid == 's1' and akt > haupt
    result = pc.pruefen('fake', tmp_path, JETZT, echte_verlaeufe(Fakes(marks=[])).seam)
    assert result.ruhig


def test_fall_6_subagent_seit_voriger_pruefung_gibt_aktivitaet(tmp_path):
    jsonl(tmp_path / PROJ, 's1.jsonl', pc.SITZUNGSALTER + 100)
    jsonl(tmp_path / PROJ / 's1' / 'subagents', 'a.jsonl', 30)
    f = echte_verlaeufe(Fakes(marks=[marke(alter=pc.SITZUNGSALTER + 500)]))
    result = pc.pruefen('fake', tmp_path, JETZT, f.seam, seit=JETZT - timedelta(seconds=60))
    assert result.aktivitaet == ['s1']


def test_fall_6_gegenprobe_subagent_im_wegwerf_ordner_zaehlt_nicht(tmp_path):
    jsonl(tmp_path / WEGWERF, 's1.jsonl', pc.SITZUNGSALTER + 100)
    jsonl(tmp_path / WEGWERF / 's1' / 'subagents', 'a.jsonl', 30)
    assert list(pc.verlaeufe_finden(tmp_path)) == []


def test_subagent_aendert_haupt_regel_nicht(tmp_path):
    # Beispiel 9 bleibt gültig: Subagent-Zeit zählt nicht für „Haupt-Verlauf später als Marke + T“.
    jsonl(tmp_path / PROJ, 's1.jsonl', 1200)
    jsonl(tmp_path / PROJ / 's1' / 'subagents', 'a.jsonl', 0)
    f = echte_verlaeufe(Fakes(marks=[marke(alter=1200)]))
    result = pc.pruefen('fake', tmp_path, JETZT, f.seam)
    assert result.ruhig and 'Sitzung s1: ruhig' in result.hinweise


def lauf(tmp_path, marks, zwischen=None, ab=1):
    """main über echte Verlaufsdateien; `zwischen(f)` läuft nach dem Schlafen Nr. `ab`.

    Nach dem Aus-Fall endet main selbst; sonst bricht der Lauf nach `zwischen`
    und einer weiteren Prüfung per KeyboardInterrupt ab (Fake, kein shutdown).
    """
    f = echte_verlaeufe(Fakes(marks=marks))
    f.seam.marken = lambda _: f.marks

    def schlafen(s):
        f.sleep(s)
        if sum(f.sleeps) == ab * pc.INTERVALL and zwischen is not None:
            zwischen(f)
        elif zwischen is not None and sum(f.sleeps) > ab * pc.INTERVALL:
            raise KeyboardInterrupt
    f.seam.schlafen = schlafen
    code = pc.main(['--marken-ordner', 'fake', '--projekte-ordner', str(tmp_path)],
                   naehte=f.seam, plattform='win32', umgebung={})
    assert code == 0
    return f


def frische_marke(f):
    return [dict(marke(), zeit_utc=f.now.strftime(pc.ZEITFORMAT))]


def ruhige_basis(tmp_path):
    """Sitzung s1 mit Haupt- und Subagent-Datei, beide 900 s alt, Marke davor."""
    jsonl(tmp_path / PROJ, 's1.jsonl', 900)
    jsonl(tmp_path / PROJ / 's1' / 'subagents', 'a.jsonl', 900)
    return [marke(alter=905)]


def test_4_sitzung_alt_dann_aktiv_dann_fertig(tmp_path):
    jsonl(tmp_path / PROJ, 's1.jsonl', pc.SITZUNGSALTER + 100)

    def schreibt(f):
        os.utime(tmp_path / PROJ / 's1.jsonl', (f.now.timestamp() - 1,) * 2)
        f.marks = frische_marke(f)
    g = echte_verlaeufe(Fakes(marks=[marke(alter=pc.SITZUNGSALTER + 100)]))
    g.seam.marken = lambda _: g.marks
    g.seam.schlafen = lambda s: (g.sleep(s), schreibt(g) if len(g.sleeps) == 1 else None)
    assert pc.main(['--marken-ordner', 'fake', '--projekte-ordner', str(tmp_path)],
                   naehte=g.seam, plattform='win32', umgebung={}) == 0
    # Prüfung 1 ruhig (1/2); Prüfung 2 ruhig, aber Aktivität → 0; Prüfung 3 und 4 → ein Aus.
    assert len(g.calls) == 1 and sum(g.sleeps) == 3 * pc.INTERVALL + BEWACHT
    assert '(1/2)' in g.lines[0] and '(0/2)' in g.lines[1]
    assert 'Aktivität seit vorheriger Prüfung' in g.lines[1]


def test_4a_hauptdatei_zwischen_pruefungen(tmp_path):
    marks = ruhige_basis(tmp_path)

    def schreibt(f):
        os.utime(tmp_path / PROJ / 's1.jsonl', (f.now.timestamp() - 1,) * 2)
        f.marks = frische_marke(f)
    f = lauf(tmp_path, marks, schreibt)
    assert f.calls == []
    assert '(1/2)' in f.lines[0] and '(0/2)' in f.lines[1]
    assert 'Aktivität seit vorheriger Prüfung' in f.lines[1]


def test_4b_nur_neue_marken_zeit(tmp_path):
    marks = ruhige_basis(tmp_path)
    f = lauf(tmp_path, marks, lambda f: setattr(f, 'marks', frische_marke(f)))
    assert f.calls == []
    assert '(0/2)' in f.lines[1] and 'Aktivität seit vorheriger Prüfung' in f.lines[1]


def test_4c_nur_subagent_datei(tmp_path):
    marks = ruhige_basis(tmp_path)
    datei = tmp_path / PROJ / 's1' / 'subagents' / 'a.jsonl'
    f = lauf(tmp_path, marks, lambda f: os.utime(datei, (f.now.timestamp() - 1,) * 2))
    assert f.calls == []
    assert '(0/2)' in f.lines[1] and 'Aktivität seit vorheriger Prüfung' in f.lines[1]


def test_4d_gegenprobe_ohne_aktivitaet_ein_aus(tmp_path):
    f = lauf(tmp_path, ruhige_basis(tmp_path))
    assert f.calls == ['fake shutdown']
    assert '(2/2)' in f.lines[1]


def test_5_wegwerf_schreibt_zwischen_pruefungen_setzt_nicht_zurueck(tmp_path):
    jsonl(tmp_path / WEGWERF, 'w.jsonl', 900)
    f = echte_verlaeufe(Fakes(marks=[]))

    def schlafen(s):
        f.sleep(s)
        os.utime(tmp_path / WEGWERF / 'w.jsonl', (f.now.timestamp() - 1,) * 2)
    f.seam.schlafen = schlafen
    assert pc.main(['--marken-ordner', 'fake', '--projekte-ordner', str(tmp_path)],
                   naehte=f.seam, plattform='win32', umgebung={}) == 0
    assert f.calls == ['fake shutdown']
    assert not any('Aktivität seit' in z for z in f.lines)


def test_erste_pruefung_ohne_aktivitaetsregel(tmp_path):
    # Erster main-Durchlauf: frische Sitzung mit frischer Marke zählt als ruhig (1/2),
    # keine Aktivitäts-Regel ohne vorige Prüfung.
    jsonl(tmp_path / PROJ, 's1.jsonl', 50)
    f = echte_verlaeufe(Fakes(marks=[marke(alter=40)]))
    assert pc.pruefen('fake', tmp_path, JETZT, f.seam).aktivitaet == []
    g = lauf(tmp_path, [marke(alter=40)], lambda g: None, ab=0)
    assert '(1/2)' in g.lines[0]
    assert not any('Aktivität seit' in z for z in g.lines[:1])


def test_sitzungsalter_ist_eine_stunde():
    assert pc.SITZUNGSALTER == 3600


@pytest.mark.parametrize('m_alter, ereignis, tasks, blockiert', [
    (2 * 3600, 'stop', 1, False),      # (a) bg=1 vor 2 h: jenseits 1 h zählt die Sitzung nie (Hans 2026-10-28)
    (7 * 3600, 'stop', 1, False),      # (b) bg=1 vor 7 h zählt nicht
    (2 * 3600, 'stop', 0, False),      # (c) fertig vor 2 h zählt nicht
    (2 * 3600, 'wartet', None, False), # (d) wartet-Marke vor 2 h zählt nicht
    (2 * 3600, 'wartet', 1, False),    # (e) auch wartet mit Zahl > 0 jenseits 1 h nicht
    (2 * 3600, 'idle', 0, False),      # (f) auch unbekanntes Ereignis jenseits 1 h nicht
])
def test_hintergrund_marke_jenseits_n(tmp_path, m_alter, ereignis, tasks, blockiert):
    jsonl(tmp_path / PROJ, 's1.jsonl', m_alter)
    f = echte_verlaeufe(Fakes(marks=[marke(ereignis, tasks, alter=m_alter)]))
    assert (not pc.pruefen('fake', tmp_path, JETZT, f.seam).ruhig) is blockiert


def test_hintergrund_alter_entfernt():
    assert not hasattr(pc, 'HINTERGRUND_ALTER')


@pytest.mark.parametrize('tasks, ruhig', [(None, True), ('x', True), (0, True), (2, False)])
def test_wartet_innerhalb_1h_nur_zahl_blockiert(tasks, ruhig):
    assert Fakes(marks=[marke('wartet', tasks)]).check().ruhig is ruhig


def test_hintergrund_marke_im_wegwerf_ordner_zaehlt_nicht(tmp_path):
    jsonl(tmp_path / WEGWERF, 's1.jsonl', 2 * 3600)
    f = echte_verlaeufe(Fakes(marks=[marke(tasks=1, alter=2 * 3600)]))
    assert pc.pruefen('fake', tmp_path, JETZT, f.seam).ruhig


# --- W-AUTOAUS-4 Audit R1: Hook uebernimmt die Hintergrund-Zahl in die wartet-Marke ---

def _hook_lauf(monkeypatch, tmp_path, ereignis, **felder):
    import io
    monkeypatch.setenv('KS_RUHIG_DIR', str(tmp_path))
    daten = dict(hook_event_name=ereignis, session_id='s1', transcript_path='x', **felder)
    monkeypatch.setattr('sys.stdin', io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode("utf-8")), encoding="utf-8"))
    hook._lauf()
    return json.loads((tmp_path / hook._marken_name('s1')).read_text(encoding='utf-8'))


def _stop(monkeypatch, tmp_path, n):
    return _hook_lauf(monkeypatch, tmp_path, 'Stop', background_tasks=[{'type': 't', 'status': 'running'}] * n)


def _wartet(monkeypatch, tmp_path):
    return _hook_lauf(monkeypatch, tmp_path, 'Notification', notification_type='permission_prompt')


def test_hook_wartet_uebernimmt_hintergrund_zahl(monkeypatch, tmp_path):
    _stop(monkeypatch, tmp_path, 1)
    m = _wartet(monkeypatch, tmp_path)
    assert m['ereignis'] == 'wartet' and m['background_tasks'] == 1 and len(m['hintergrund']) == 1


def test_hook_wartet_ohne_vorige_marke_none(monkeypatch, tmp_path):
    m = _wartet(monkeypatch, tmp_path)
    assert m['background_tasks'] is None and m['hintergrund'] == []


def test_hook_wartet_kaputte_vorige_datei_none(monkeypatch, tmp_path):
    (tmp_path / hook._marken_name('s1')).write_text('{kaputt', encoding='utf-8')
    m = _wartet(monkeypatch, tmp_path)
    assert m['background_tasks'] is None and m['hintergrund'] == []


@pytest.mark.parametrize('n, ruhig', [(1, False), (0, True)])
def test_hook_folge_stop_dann_wartet_ende_zu_ende(monkeypatch, tmp_path, n, ruhig):
    _stop(monkeypatch, tmp_path, n)
    m = _wartet(monkeypatch, tmp_path)
    m['zeit_utc'] = (JETZT - timedelta(seconds=60)).strftime(pc.ZEITFORMAT)
    f = Fakes(marks=[m], age=1800)
    assert f.check().ruhig is ruhig


# --- W-AUTOAUS-05: echte Kontrollflüsse, nur Systemgrenzen gefälscht ----------------

def orca_antwort(*agenten, omitted=(), hosts=('local',), **extras):
    result = dict(agents=list(agenten), truncated=False,
                  hostScope=dict(hostIds=list(hosts), omittedHostIds=list(omitted)))
    result.update(extras)
    return dict(id='test', ok=True, result=result)


def agent(sid='s1', state='working', host='local', alter=60):
    return dict(orcaSessionId=sid, state=state, hostId=host,
                updatedAt=int((JETZT.timestamp() - alter) * 1000))


@pytest.mark.parametrize('alter,anzahl', [(0, 1), (3599, 1), (3600, 0), (10800, 0)])
def test_orca_zaehlt_nur_junge_lokale_working(alter, anzahl):
    f = Fakes()
    f.seam.orca_liste = lambda: orca_antwort(agent(alter=alter), agent('s2', host='razer'),
                                           agent('s3', state='waiting'), omitted=['razer'])
    assert pc.orca_sitzungen(f.seam) == anzahl


@pytest.mark.parametrize('daten', [
    {}, dict(ok=False, result={}), dict(ok=True, result=[]),
    orca_antwort(truncated=True), orca_antwort(hosts=['razer']),
    orca_antwort(omitted=['local']),
    orca_antwort(dict(orcaSessionId='s1', state='working', updatedAt=1), omitted=['razer']),
    orca_antwort(agent(), truncated='false'), orca_antwort(dict(agent(), updatedAt='heute')),
    orca_antwort(None), orca_antwort(dict(agent(), hostId=None)),
])
def test_orca_schema_nicht_lesbar(daten):
    f = Fakes()
    f.seam.orca_liste = lambda: daten
    assert pc.orca_sitzungen(f.seam) is None
    assert any('nicht lesbar' in line for line in f.lines)


def test_fehlende_host_id_nur_bei_vollstaendiger_liste():
    a = agent()
    del a['hostId']
    f = Fakes()
    f.seam.orca_liste = lambda: orca_antwort(a)
    assert pc.orca_sitzungen(f.seam) == 1


@pytest.mark.parametrize('fehler', [FileNotFoundError('orca fehlt'), ValueError('kein JSON'),
                                   subprocess.TimeoutExpired('orca', 30)])
def test_orca_fehler_sind_nicht_null(fehler):
    f = Fakes()
    def lesen():
        raise fehler
    f.seam.orca_liste = lesen
    assert pc.orca_sitzungen(f.seam) is None
    assert 'nicht lesbar' in f.lines[-1]


def test_orca_zeitlimit_und_sendefehler_ueber_echte_adapter(monkeypatch):
    aufrufe = []
    def fake(args, **kwargs):
        aufrufe.append((args, kwargs))
        assert 'capture_output' not in kwargs
        assert kwargs['stdout'].seekable() and kwargs['stderr'].seekable()
        if args[1] == 'agent':
            kwargs['stdout'].write(json.dumps(orca_antwort()).encode())
            return subprocess.CompletedProcess(args, 0)
        kwargs['stderr'].write(b'session_caller_not_live')
        return subprocess.CompletedProcess(args, 1)
    monkeypatch.setattr(pc.subprocess, 'run', fake)
    assert pc.orca_liste_holen()['ok'] is True
    assert aufrufe[-1][1]['timeout'] == pc.ORCA_TIMEOUT
    pc._rundruf_kontext.ende = time.monotonic() + 2
    try:
        assert pc.orca_nachricht('s1', 'betreff', 'text') == 'session_caller_not_live'
        assert 0 < aufrufe[-1][1]['timeout'] <= 2
    finally:
        del pc._rundruf_kontext.ende


def test_rundruf_filtert_und_meldet_einzelfehler():
    f = Fakes()
    f.seam.orca_liste = lambda: orca_antwort(agent('1'), agent('2', 'blocked'), agent('3', 'waiting'),
                                           agent('4', 'done'), agent('5', host='razer'))
    def senden(sid, betreff, text):
        f.gesendet.append((sid, betreff, text))
        return 'session_caller_not_live' if sid == '2' else None
    f.seam.orca_senden = senden
    pc.rundruf(f.seam, f.now, f.now)
    assert sorted(s[0] for s in f.gesendet) == ['1', '2', '3']
    assert any('session_caller_not_live' in line for line in f.lines)


def test_rundruf_gesamtzeit_inklusive_liste():
    f = Fakes()
    def lesen():
        f.now += timedelta(seconds=pc.RUNDRUF_GESAMT)
        return orca_antwort(agent())
    f.seam.orca_liste = lesen
    pc.rundruf(f.seam, f.now, f.now)
    assert not f.gesendet
    assert any('Gesamtzeit abgelaufen' in line for line in f.lines)


def test_rundruf_harte_grenze_acht_worker_kein_nachlauf(monkeypatch):
    # Die geprüfte Wartezeit selbst ist Gegenstand: blockierte Nähte dürfen den
    # Rückweg nicht blockieren. Events statt Schlaf als Synchronisation (H2).
    f = Fakes()
    f.seam.orca_liste = lambda: orca_antwort(*(agent(str(i)) for i in range(20)))
    frei = threading.Event()
    alle_fertig = threading.Condition()
    aktiv = set()
    aufrufe = []
    erster_aufruf = None
    # 5 s: vorhandener Worker-Sicherheitsdeckel unten; bei ganz fehlendem
    # Aufruf laeuft die Testuhr danach weiter, statt den Test haengen zu lassen.
    START_SICHERHEITSDECKEL_S = 5
    uhr_start = time.monotonic()

    class AufrufUhr:
        def __getattr__(self, name):
            return getattr(time, name)

        def monotonic(self):
            with alle_fertig:
                start = erster_aufruf
            if start is None:
                start = uhr_start + START_SICHERHEITSDECKEL_S
            return uhr_start + max(0, time.monotonic() - start)

    # V3/V8: nur Start-Synchronisation verschieben, nicht die 0,1-s-Frist.
    # pc.time ersetzen, niemals das gemeinsam genutzte Modul time veraendern.
    monkeypatch.setattr(pc, 'time', AufrufUhr())

    def senden(sid, betreff, text):
        nonlocal erster_aufruf
        with alle_fertig:
            if erster_aufruf is None:
                erster_aufruf = time.monotonic()
            aktiv.add(sid)
            aufrufe.append(sid)
        try:
            frei.wait(5)  # Test-Sicherheitsdeckel, nicht Synchronisations-Schlaf.
            return None
        finally:
            with alle_fertig:
                aktiv.remove(sid)
                alle_fertig.notify_all()
    f.seam.orca_senden = senden
    monkeypatch.setattr(pc, 'RUNDRUF_GESAMT', .1)
    beginn = time.monotonic()
    try:
        pc.rundruf(f.seam, f.now, f.now)
        assert erster_aufruf is not None, 'kein gemeldeter Aufruf vor Sicherheitsdeckel'
        assert time.monotonic() - erster_aufruf < 2  # echte Uhr ab erstem Aufruf
        # V8: Die strenge 2-s-Grenze gilt ab dem ersten Aufruf. Diese zweite faengt nur
        # Verzoegerungen davor; Aufschlag ist der vorhandene Startdeckel, weil der
        # Fadenstart mitzaehlt (Lauf 52388458838).
        assert time.monotonic() - beginn < START_SICHERHEITSDECKEL_S + 2
        assert 0 < len(aufrufe) <= pc.RUNDRUF_PARALLEL
        assert sum('nicht rechtzeitig' in line for line in f.lines) == 20
    finally:
        frei.set()
        with alle_fertig:
            assert alle_fertig.wait_for(lambda: not aktiv, timeout=5)
    assert len(aufrufe) <= pc.RUNDRUF_PARALLEL


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize('cmd', ['python scripts/ticket_sitzung.py landen 3111',
                               'python scripts/welle_merge.py 3111',
                               pytest.param('"C:/Program Files/Git/bin/git.exe" -C "X:/Repo" push origin main',
                                             id='git-programmpfad-push'),
                               *('git ' + verb for verb in ('push', 'merge', 'rebase', 'commit', 'pull', 'cherry-pick'))])
def test_landen_warten_eigene_regex_und_ende(cmd):
    f = Fakes()
    f.seam.prozesse = lambda: [dict(Name='python.exe', CommandLine=cmd)] if (f.now - JETZT).total_seconds() < 210 else []
    pc.auf_landen_warten(f.seam, JETZT, mit_mindestzeit=True)
    assert sum(f.sleeps) == 210
    assert max(f.sleeps) <= pc.TAKT


@pytest.mark.parametrize('name', ['python.exe', 'git.exe'])
@pytest.mark.parametrize('kommando', [{}, {'CommandLine': None}])
@pytest.mark.parametrize('mit_mindestzeit', [False, True])
def test_landen_warten_ohne_kommandozeile_ohne_zusaetzliches_warten(
        name, kommando, mit_mindestzeit):
    f = Fakes(processes=[dict(Name=name, **kommando)])
    pc.auf_landen_warten(f.seam, JETZT, mit_mindestzeit=mit_mindestzeit)
    assert sum(f.sleeps) == (pc.MIN_WARTEZEIT if mit_mindestzeit else 0)
    assert f.now == JETZT + timedelta(seconds=sum(f.sleeps))
    assert not f.lines


def test_landen_warten_unlesbares_kommando_verdeckt_kein_aktives_landen():
    f = Fakes()
    f.seam.prozesse = lambda: [
        dict(Name='python.exe'),
        *([dict(Name='git.exe', CommandLine='git push origin main')]
          if f.now < JETZT + timedelta(seconds=pc.TAKT) else []),
    ]
    pc.auf_landen_warten(f.seam, JETZT)
    assert sum(f.sleeps) == pc.TAKT
    assert not f.lines


@pytest.mark.parametrize('fehler', [OSError('cim kaputt'), subprocess.TimeoutExpired('cim', 60), ValueError('schema')])
def test_warten_unbekannt_bis_hoechstzeit(fehler):
    f = Fakes()
    def lesen():
        raise fehler
    f.seam.prozesse = lesen
    pc.auf_landen_warten(f.seam, JETZT, mit_mindestzeit=True)
    assert sum(f.sleeps) == pc.HOECHST_WARTEZEIT
    assert any('unbekannt' in line for line in f.lines)
    assert f.lines[-1] == 'Landen unbekannt, Wartezeit abgelaufen'


@pytest.mark.parametrize('phase', ['schlaf', 'pruefung', 'orca', 'rundruf', 'warten'])
def test_stopp_datei_in_jeder_phase(tmp_path, phase):
    f = Fakes(processes=[process('build.py')])
    pfad = tmp_path / 'stopp.flag'
    f.seam.stopp_da = lambda: pc.stopp_lesen(pfad)
    def klick():
        pfad.write_text((JETZT + timedelta(seconds=1)).isoformat(), encoding='utf-8')
    if phase == 'schlaf':
        def schlaf(s):
            f.sleep(s)
            klick()
        f.seam.schlafen = schlaf
    elif phase == 'pruefung':
        f.seam.prozesse = lambda: (klick(), f.processes)[1]
    elif phase == 'orca':
        f.seam.orca_liste = lambda: (klick(), orca_antwort(agent()))[1]
    elif phase == 'rundruf':
        f.seam.orca_liste = lambda: orca_antwort(agent())
        f.seam.orca_senden = lambda *args: klick()
    else:
        f.seam.orca_liste = lambda: orca_antwort(agent())
        f.seam.orca_senden = lambda *args: None
        def schlafen(s):
            f.sleep(s)
            if sum(f.sleeps) > pc.INTERVALL:
                klick()
        f.seam.schlafen = schlafen
    assert f.run(*(['--unter', '2'] if phase in ('orca', 'rundruf', 'warten') else [])) == 0
    assert not f.calls
    assert any('abgebrochen auf Knopfdruck' in line for line in f.lines)
    assert pfad.exists()


def test_alte_stoppdatei_bleibt_unveraendert(tmp_path):
    f = Fakes()
    pfad = tmp_path / 'stopp.flag'
    text = (JETZT - timedelta(days=1)).isoformat()
    pfad.write_text(text, encoding='utf-8')
    f.seam.stopp_da = lambda: pc.stopp_lesen(pfad)
    assert f.run() == 0
    assert f.calls == ['fake shutdown']
    assert pfad.read_text(encoding='utf-8') == text
    assert sum('alt, ignoriert' in line for line in f.lines) == 1


def test_frist_waehrend_laufender_pruefung_und_fruehere_dauer():
    f = Fakes(processes=[process('build.py')])
    start = f.now.astimezone().replace(hour=23, minute=59, second=0)
    f.now = start
    def prozesse():
        f.now += timedelta(seconds=pc.PROZESS_TIMEOUT)
        return f.processes
    f.seam.prozesse = prozesse
    f.seam.orca_liste = lambda: orca_antwort(agent())
    f.seam.orca_senden = lambda *args: None
    aus = []
    f.seam.shutdown = lambda: (aus.append(f.now), SimpleNamespace(returncode=0, stdout='', stderr=''))[1]
    assert f.run('--spaetestens', '03:00', '--nach-minuten', '1') == 0
    frist = start + timedelta(minutes=1)
    assert frist <= aus[0]
    assert (aus[0] - frist).total_seconds() + pc.VORWARNUNG <= pc.FRIST_BIS_AUS
    assert any('spätestens um 00:16' in line for line in [pc.rundruf_text(frist)])


def test_ohne_rundruf_schaltet_nur_senden_ab():
    f = Fakes(processes=[process('build.py')])
    assert f.run('--nach-minuten', '1', '--ohne-rundruf') == 0
    assert sum(f.sleeps) == 60 + pc.MIN_WARTEZEIT
    assert f.calls == ['fake shutdown'] and not f.gesendet


def test_betreff_aus_regel_entspricht_konstante():
    regel = Path(pc.__file__).resolve().parents[1] / 'regeln/uebergabe-zwischen-ticket-sitzungen/regel_pc_aus_rundruf_2026-11-30_ticket-3111.md'
    quelle = regel.read_text(encoding='utf-8')
    assert re.search(r'Betreff `([^`]+)`', quelle).group(1) == pc.RUNDRUF_BETREFF


@pytest.mark.parametrize('code', [0, 5])
def test_ruecknahme_meldet_nur_erfolg_bei_rueckgabe_null(code):
    f = Fakes()
    def shutdown():
        f.calls.append('/s')
        f.seam.stopp_da = lambda: f.now
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    def abbruch():
        f.calls.append('/a')
        return SimpleNamespace(returncode=code, stdout='', stderr='fake Ergebnis')
    f.seam.shutdown = shutdown
    f.seam.shutdown_abbrechen = abbruch
    assert f.run() == (0 if code == 0 else 1)
    assert f.calls == ['/s', '/a']
    meldung = f.lines[-1]
    if code == 0:
        assert meldung.startswith('Aus zurückgenommen')
    else:
        assert not meldung.startswith('Aus zurückgenommen')
        assert meldung.startswith(f'Rücknahme gescheitert: shutdown /a Rückgabe {code}')
        assert 'PC kann ausgehen' in meldung
    assert 'fake Ergebnis' in meldung


@pytest.mark.parametrize('fehler', [OSError('fake Zugriff verweigert'),
                                   subprocess.SubprocessError('fake Aufruffehler')])
def test_ruecknahme_exception_nach_shutdown_meldet_aus_risiko(fehler):
    f = Fakes()
    def shutdown():
        f.calls.append('/s')
        f.seam.stopp_da = lambda: f.now
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    def abbruch():
        f.calls.append('/a')
        raise fehler
    f.seam.shutdown = shutdown
    f.seam.shutdown_abbrechen = abbruch
    assert f.run() == 1
    assert f.calls == ['/s', '/a']
    assert f.lines[-1] == f'Rücknahme gescheitert: {fehler} — PC kann ausgehen'
    assert not any('shutdown fehlgeschlagen' in line for line in f.lines)


def test_defekter_stopp_nach_shutdown_ist_kein_knopfdruck():
    f = Fakes()
    f.seam.stopp_da = lambda: None
    def shutdown():
        f.calls.append('/s')
        f.seam.stopp_da = lambda: pc.startzeit('kaputt')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    def abbruch():
        f.calls.append('/a')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    f.seam.shutdown = shutdown
    f.seam.shutdown_abbrechen = abbruch
    assert f.run() == 0
    assert f.calls == ['/s']
    assert any('Stopp-Datei nicht lesbar' in line for line in f.lines)
    assert not any('Aus zurückgenommen' in line for line in f.lines)


@pytest.mark.parametrize('inhalt', ['', 'kaputt', '2026-01-01T12:00:00'])
def test_defekte_stoppdatei_verhindert_frist_nicht(tmp_path, inhalt):
    f = Fakes(processes=[process('build.py')])
    pfad = tmp_path / 'stopp.flag'
    pfad.write_text(inhalt, encoding='utf-8')
    f.seam.stopp_da = lambda: pc.stopp_lesen(pfad)
    assert f.run('--nach-minuten', '1', '--ohne-rundruf') == 0
    assert f.calls == ['fake shutdown']
    assert pfad.read_text(encoding='utf-8') == inhalt
    assert any('nicht lesbar' in line for line in f.lines)


def test_stopp_lesefehler_verhindert_frist_nicht():
    f = Fakes(processes=[process('build.py')])
    def defekt():
        raise OSError('Lesefehler')
    f.seam.stopp_da = defekt
    assert f.run('--nach-minuten', '1', '--ohne-rundruf') == 0
    assert f.calls == ['fake shutdown']
    assert any('Lesefehler' in line for line in f.lines)


def test_stopp_waehrend_python_start_mit_fenster_startzeit():
    f = Fakes()
    f.now = JETZT + timedelta(seconds=5)  # Kind hat seine Imports erst jetzt fertig.
    f.seam.stopp_da = lambda: JETZT + timedelta(seconds=1)
    assert f.run('--start-zeit', JETZT.isoformat()) == 0
    assert not f.calls
    assert any('abgebrochen auf Knopfdruck' in line for line in f.lines)


@pytest.mark.parametrize('phase', ['liste', 'senden'])
def test_rundruf_standardfake_laesst_test_scheitern(phase):
    f = Fakes()
    if phase == 'senden':
        f.seam.orca_liste = lambda: orca_antwort(agent())
    with pytest.raises(AssertionError, match='Test ruft echtes orca'):
        pc.rundruf(f.seam, JETZT, JETZT)


def test_orca_dateiausgabe_timeout_trotz_geerbter_leitung(monkeypatch):
    # Systemgrenze ersetzen, aber den echten Orca-Aufrufweg treiben. Dateien
    # statt PIPE verhindern das Warten auf geerbtes EOF im Windows-run-Timeout.
    # Die OS-Implementierung selbst wird hier nicht nachgemessen.
    aufrufe = []
    def ersatz(argv, **kw):
        aufrufe.append(argv)
        assert not kw.get('capture_output', False)
        for kanal in ('stdout', 'stderr'):
            assert hasattr(kw[kanal], 'fileno'), 'Orca-Ausgabe muss in Dateien gehen, nicht PIPE'
            assert kw[kanal].fileno() >= 0
        assert kw['stdin'] == subprocess.DEVNULL
        assert kw['timeout'] == pc.ORCA_TIMEOUT
        raise subprocess.TimeoutExpired(argv, kw['timeout'])
    monkeypatch.setattr(pc.subprocess, 'run', ersatz)
    with pytest.raises(subprocess.TimeoutExpired):
        pc.orca_liste_holen()
    assert aufrufe == [['orca', 'agent', 'list', '--json']]


def job_ab(f, ab_abfrage, anzahl=1):
    """Ab der genannten Prozess-Abfrage laeuft `anzahl` Abfragen lang ein Pruefjob."""
    n = []
    def prozesse():
        n.append(None)
        if ab_abfrage <= len(n) < ab_abfrage + anzahl:
            return [runner_prozess('Runner.Worker.exe', 1)]
        return []
    f.seam.prozesse = prozesse
    f.seam.shutdown_abbrechen = lambda: (f.calls.append('fake abbruch'),
                                         SimpleNamespace(returncode=0, stdout='', stderr=''))[1]


# Ruhe-Weg: Abfrage 1+2 Pruefung, 3 Landen, 4 Nachpruefung vor dem Aus, ab 5 Vorwarnzeit.
def test_pruefjob_vor_dem_aus_verhindert_shutdown():
    f = Fakes()
    job_ab(f, 4)
    assert f.run() == 0
    assert f.calls == ['fake shutdown']
    assert sum(f.sleeps) > 2 * pc.INTERVALL


def test_pruefjob_in_der_vorwarnzeit_nimmt_aus_zurueck():
    f = Fakes()
    job_ab(f, 6)
    assert f.run() == 0
    assert f.calls == ['fake shutdown', 'fake abbruch', 'fake shutdown']


@pytest.mark.parametrize('abfrage,erwartet', [(4, ['fake shutdown']),
                                              (5, ['fake shutdown', 'fake abbruch', 'fake shutdown'])])
def test_prozessliste_unlesbar_bei_nachpruefung_kein_aus(abfrage, erwartet):
    f = Fakes()
    job_ab(f, 99)
    echt, n = f.seam.prozesse, []
    def prozesse():
        n.append(None)
        if len(n) == abfrage:
            raise OSError('CIM nicht lesbar')
        return echt()
    f.seam.prozesse = prozesse
    assert f.run() == 0
    assert f.calls == erwartet
    assert sum(f.sleeps) > 2 * pc.INTERVALL


def test_ausdrueckliche_frist_bewacht_vorwarnzeit_nicht():
    f = Fakes(processes=[runner_prozess('Runner.Worker.exe', 1)])
    f.leeres_orca()
    assert f.run('--nach-minuten', '1', '--ohne-rundruf') == 0
    assert f.calls == ['fake shutdown']
    assert sum(f.sleeps) == 60 + pc.MIN_WARTEZEIT


def test_vorwarnzeit_prueft_bis_zwanzig_sekunden_vor_aus_mit_restzeitlimit():
    f = Fakes()
    job_ab(f, 99)
    echt, abfragen = f.seam.prozesse, []
    def prozesse():
        if f.calls:
            rest = pc.VORWARNUNG - (f.now - aus[0]).total_seconds()
            abfragen.append((rest, getattr(pc._rundruf_kontext, 'prozess_timeout', None)))
        return echt()
    aus = []
    f.seam.prozesse = prozesse
    f.seam.shutdown = lambda: (aus.append(f.now), f.shutdown())[1]
    assert f.run() == 0
    assert abfragen[-1] == (20, 15)
    assert all(limit == min(pc.ABFRAGE_HOECHSTENS, rest - 5) for rest, limit in abfragen)
    assert not hasattr(pc._rundruf_kontext, 'prozess_timeout')


def test_prozessabfrage_nutzt_restzeit_als_zeitlimit(monkeypatch):
    limits = []
    def run(*args, **kwargs):
        limits.append(kwargs['timeout'])
        return SimpleNamespace(stdout='[]')
    monkeypatch.setattr(pc.subprocess, 'run', run)
    monkeypatch.setattr(pc._rundruf_kontext, 'prozess_timeout', 7, raising=False)
    pc.prozesse_holen()
    monkeypatch.delattr(pc._rundruf_kontext, 'prozess_timeout')
    pc.prozesse_holen()
    assert limits == [7, pc.PROZESS_TIMEOUT]


def test_strg_c_in_der_vorwarnzeit_nimmt_aus_zurueck():
    f = Fakes()
    job_ab(f, 99)
    def schlafen(sekunden):
        if f.calls:
            raise KeyboardInterrupt
        f.sleep(sekunden)
    f.seam.schlafen = schlafen
    assert f.run() == 0
    assert f.calls == ['fake shutdown', 'fake abbruch']
    assert any('Aus zurückgenommen' in line for line in f.lines)


def shutdown_dauert(f, sekunden):
    """Nur der erste shutdown-Aufruf braucht `sekunden`; Rueckgabe: (Aufrufzeit, Abfragen der Vorwarnzeit)."""
    job_ab(f, 99)
    echt, aufruf, abfragen = f.seam.prozesse, [], []
    def prozesse():
        limit = getattr(pc._rundruf_kontext, 'prozess_timeout', None)
        if aufruf and 'fake abbruch' not in f.calls and limit is not None:
            abfragen.append(((f.now - aufruf[0]).total_seconds(), limit))
        return echt()
    def shutdown():
        if not aufruf:
            aufruf.append(f.now)
            f.now += timedelta(seconds=sekunden)
        return f.shutdown()
    f.seam.prozesse, f.seam.shutdown = prozesse, shutdown
    return abfragen


def test_vorwarnzeit_prueft_bis_spaetes_aus_mit_limit_gegen_fruehes_aus():
    f = Fakes()
    abfragen = shutdown_dauert(f, 10)
    assert f.run() == 0
    assert f.calls == ['fake shutdown']
    assert abfragen[-1] == (pc.VORWARNUNG + 10 - 20, 5)


def test_sehr_langsamer_shutdown_nimmt_aus_zurueck_und_prueft_neu():
    f = Fakes()
    abfragen = shutdown_dauert(f, 30)
    assert f.run() == 0
    assert f.calls == ['fake shutdown', 'fake abbruch', 'fake shutdown']
    assert all(limit > 0 for _, limit in abfragen)


def test_abfrage_der_vorwarnzeit_dauert_hoechstens_15_sekunden():
    f = Fakes()
    abfragen = shutdown_dauert(f, 0)
    assert f.run() == 0
    assert max(limit for _, limit in abfragen) == pc.ABFRAGE_HOECHSTENS == 15


@pytest.mark.parametrize('dauer', [15, 16, 30, 110])
def test_langsamer_shutdown_ruecknahme_vor_dem_fruehesten_aus(dauer):
    # 15 s ist die Gegenprobe: dort geht die letzte Pruefung gerade noch rechtzeitig auf.
    f = Fakes()
    shutdown_dauert(f, dauer)
    echt_shutdown, echt_abbruch = f.seam.shutdown, f.seam.shutdown_abbrechen
    aufruf, abbruch = [], []
    f.seam.shutdown = lambda: (aufruf.append(f.now), echt_shutdown())[1]
    f.seam.shutdown_abbrechen = lambda: (abbruch.append((f.now - aufruf[0]).total_seconds()), echt_abbruch())[1]
    assert f.run() == 0
    assert abbruch and abbruch[0] <= pc.VORWARNUNG - pc.ABBRUCH_RESERVE
    assert f.calls == ['fake shutdown', 'fake abbruch', 'fake shutdown']  # zurueckgenommen, neu geprueft


def test_pruefjob_vor_dem_aus_setzt_auch_schwelle_zurueck():
    # Ruhe und Schwelle werden in derselben Runde erreicht; der Job erscheint erst in pruefjob_da().
    f = Fakes()
    job_ab(f, 4, anzahl=99)
    f.leeres_orca()
    def schlafen(sekunden):
        f.sleep(sekunden)
        if sum(f.sleeps) > pc.INTERVALL + pc.MIN_WARTEZEIT:  # erst hinter dem Warteweg eines erzwungenen Aus
            raise KeyboardInterrupt
    f.seam.schlafen = schlafen
    assert f.run('--unter', '1', '--ohne-rundruf') == 0
    assert f.calls == []
    assert any('Prüfjob läuft' in line for line in f.lines)
    assert sum('Orca-Schwelle' in line and '(1/2)' in line for line in f.lines) == 2  # die Folgerunde lief


@pytest.mark.parametrize('unterbrechungen,code', [(3, 0), (99, 1)])
def test_strg_c_waehrend_ruecknahme_wird_wiederholt(unterbrechungen, code):
    f = Fakes()
    job_ab(f, 5)
    echt, versuche = f.seam.shutdown_abbrechen, []
    def abbrechen():
        versuche.append(None)
        if len(versuche) <= unterbrechungen:
            raise KeyboardInterrupt
        return echt()
    f.seam.shutdown_abbrechen = abbrechen
    if code:
        assert f.run() == 1
        assert len(versuche) == 4
        assert any('PC kann ausgehen' in line for line in f.lines)
        assert not any('Strg+C: Aus wird zurückgenommen' in line or 'Mit Strg+C beendet' in line
                       for line in f.lines)
    else:
        assert f.run() == 0
        assert f.calls[:2] == ['fake shutdown', 'fake abbruch']


def test_echte_vorwarnuhr_ist_monoton(monkeypatch):
    monkeypatch.setattr(pc.time, 'monotonic', lambda: 123.0)
    assert pc._uhr(pc.Naehte()) == 123.0
    assert pc._uhr(Fakes().seam) == JETZT.timestamp()


@pytest.mark.parametrize('stelle', ['shutdown', 'erste_stopp_pruefung', 'ruecknahme'])
def test_strg_c_ab_shutdown_bis_ruecknahme_nimmt_aus_zurueck(stelle):
    f = Fakes()
    job_ab(f, 5 if stelle == 'ruecknahme' else 99)
    offen = [True]
    def einmal():
        if offen:
            offen.clear()
            raise KeyboardInterrupt
    echt_abbruch = f.seam.shutdown_abbrechen
    if stelle == 'shutdown':
        f.seam.shutdown = lambda: (f.shutdown(), einmal())[0]
    elif stelle == 'erste_stopp_pruefung':
        f.seam.stopp_da = lambda: einmal() if f.calls else None
    else:
        f.seam.shutdown_abbrechen = lambda: (einmal(), echt_abbruch())[1]
    assert f.run() == 0
    assert f.calls == ['fake shutdown', 'fake abbruch']


@pytest.mark.parametrize('anlass', ['job', 'stopp', 'strg_c'])
def test_ruecknahme_kommt_vor_jeder_ausgabe(anlass):
    f = Fakes()
    job_ab(f, 5 if anlass == 'job' else 99)
    f.seam.ausgabe = lambda text: f.calls.append('ausgabe')
    if anlass == 'stopp':
        f.seam.stopp_da = lambda: f.now + timedelta(seconds=1) if 'fake shutdown' in f.calls else None
    if anlass == 'strg_c':
        def schlafen(sekunden):
            if 'fake shutdown' in f.calls:
                raise KeyboardInterrupt
            f.sleep(sekunden)
        f.seam.schlafen = schlafen
    assert f.run() == 0
    assert f.calls[f.calls.index('fake shutdown') + 1] == 'fake abbruch'
