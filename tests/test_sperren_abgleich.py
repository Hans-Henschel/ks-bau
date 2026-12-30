"""W11-B: echter main(argv)-Ablauf, nur die Git-Dateiliste ist eine Systemnaht.

Fängt Drift beider Richtungen und unterscheidet Eingabefehler (2) von Befunden
(1). Fängt nicht tatsächliches Anhalten, Lücken-Inhalte oder den GitHub-Runner.
Die kleine Repo-Kopie entsteht einmal je Modul, ohne Kindprozess. Die echten
Git- und PowerShell-Wege fahren die schreibgeschützten test_5569_beispiele
und der Regressionstest für einen PR-Kopf ohne versioniertes Verzeichnis.
"""

import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Workflow-Regressionstest importiert Prozess-Hilfen und prüft Git/PowerShell echt.",
    zustaendig="#5569")

REPO = Path(__file__).resolve().parents[1]
VERZEICHNIS = 'scripts/sperren_verzeichnis.json'
INPUTS = {VERZEICHNIS, '.claude/settings.json', '.mergify.yml', 'opencode.json',
          'scripts/hooks/deny_policy.json', 'scripts/einordnung_regeln.json',
          '.github/workflows/ks-bau-pruefung.yml', '.github/workflows/ks-vortest.yml'}
spec = importlib.util.spec_from_file_location('sperren_abgleich_test', REPO / 'scripts/sperren_abgleich.py')
abgleich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abgleich)


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for wert in obj.values():
            yield from _strings(wert)
    elif isinstance(obj, list):
        for wert in obj:
            yield from _strings(wert)


def _lesen(root, rel=VERZEICHNIS):
    return json.loads((root / rel).read_text(encoding='utf-8'))


def _schreiben(root, obj, rel=VERZEICHNIS):
    # Unveränderte Daten nicht bloß umformatieren; die Mutation bleibt vollständig.
    vorher = json.dumps(_lesen(root, rel), sort_keys=True, ensure_ascii=False)
    nachher = json.dumps(obj, sort_keys=True, ensure_ascii=False)
    if vorher != nachher:
        (root / rel).write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')


@pytest.fixture(scope='module')
def grund(tmp_path_factory):
    daten = _lesen(REPO)
    dateien = set(INPUTS)
    for wert in _strings(daten):
        if (('/' in wert or wert.endswith(('.py', '.yaml', '.yml', '.json', '.ps1', '.sh')))
                and not Path(wert).is_absolute() and '..' not in Path(wert).parts
                and (REPO / wert).is_file()):
            dateien.add(wert)
    dateien.update(p.relative_to(REPO).as_posix() for p in (REPO / 'scripts/hooks').glob('*_gate_adapter.py'))
    root = tmp_path_factory.mktemp('sperren_grund')
    for f in dateien:
        ziel = root / f
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / f, ziel)
    return root, dateien


@pytest.fixture(scope='module')
def symbolnamen():
    return {}


@pytest.fixture(autouse=True)
def geteilte_symbolnamen(symbolnamen, monkeypatch):
    # Nur gleiche Datei-Inhalte teilen. Geaenderte Quellen laufen erneut
    # durch den echten Parser; insbesondere bleibt der Syntaxfehler-Fall rot.
    vorhanden = abgleich.Symbole.vorhanden

    def mit_cache(self, datei, symbol):
        if datei.endswith(('.py', '.ps1')) and datei not in self.cache:
            schluessel = (datei, (self.wurzel / datei).read_bytes())
            if schluessel in symbolnamen:
                self.cache[datei] = symbolnamen[schluessel]
            else:
                ergebnis = vorhanden(self, datei, symbol)
                symbolnamen[schluessel] = self.cache[datei]
                return ergebnis
        return vorhanden(self, datei, symbol)

    monkeypatch.setattr(abgleich.Symbole, 'vorhanden', mit_cache)


@pytest.fixture(scope='module')
def originale(grund):
    root, _ = grund
    return {f: (root / f).read_bytes() for f in INPUTS | {'scripts/hooks/einordnung_waechter.py'}}


@pytest.fixture
def welt(grund, originale, monkeypatch):
    root, dateien = grund
    # Unveränderliche Ausgangsbytes einmal lesen, Änderungen immer zurückstellen.
    adapter = root / 'scripts/hooks/neuer_gate_adapter.py'
    index = set(dateien)
    monkeypatch.setattr(abgleich, 'dateiliste', lambda wurzel: set(index))
    try:
        yield root, index
    finally:
        for f, inhalt in originale.items():
            ziel = root / f
            if not ziel.exists() or ziel.read_bytes() != inhalt:
                ziel.write_bytes(inhalt)
        if adapter.exists():
            adapter.unlink()
        zweiter_workflow = root / '.github/workflows/zweiter.yml'
        if zweiter_workflow.exists():
            zweiter_workflow.unlink()


@pytest.mark.skipif(sys.platform != "win32", reason="CI-Schritt benötigt Windows PowerShell")
@pytest.mark.parametrize('datei_auf_platte', [False, True])
def test_pr_kopf_ohne_versioniertes_verzeichnis_verlangt_rebase(grund, tmp_path, datei_auf_platte):
    """Audit #5569 Punkt 4: älterer/gelöschter Index-Eintrag, auch mit Restdatei.

    Nachbar: test_5569_beispiele.test_schritt_im_pull_request_ist_rot_bei_abweichung_und_gruen_ohne
    prüft Inhaltsdrift bei vorhandenem Verzeichnis, nicht die Rebase-Diagnose.
    Fängt Exit 2/Eingabefehler statt klarer CI-Meldung; nicht den GitHub-Runner.
    V1: PowerShell-Workflow hat kein main(argv); echter Block statt Nachbau.
    """
    from test_5569_beispiele import (
        _abgleich_schritt, _ausgabe, _git, _schritt_lauf, _schritt_run_text,
    )

    root, _ = grund
    kopie = tmp_path / 'kopie'
    shutil.copytree(root, kopie)
    _git(kopie, 'init', '-b', 'main')
    _git(kopie, 'add', '-A')
    _git(kopie, 'commit', '-m', 'Basis mit Abgleich und Verzeichnis')
    _git(kopie, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    # Wie nach reset --soft im Job: der Index entspricht dem geprüften Kopf.
    # Restdatei absichtlich behalten: Test-Path allein wäre kein Nachweis.
    _git(kopie, 'update-index', '--force-remove', VERZEICHNIS)
    if not datei_auf_platte:
        (kopie / VERZEICHNIS).unlink()
    ps1 = tmp_path / 'pr_schritt.ps1'
    ps1.write_bytes(_schritt_run_text(_abgleich_schritt()).encode('utf-8-sig'))
    runner_temp = tmp_path / 'runner_temp'
    runner_temp.mkdir()

    lauf = _schritt_lauf(ps1, kopie, runner_temp)
    ausgabe = _ausgabe(lauf)
    assert lauf.returncode == 1, ausgabe
    assert '::error::Zweig ohne scripts/sperren_verzeichnis.json: auf main nachziehen (rebase)' in ausgabe
    assert 'Eingabefehler:' not in ausgabe


@pytest.fixture
def status_welt(welt):
    """E3a: nur Wegwerf-Eingaben, E3b bleibt im echten Repo ausgeschaltet."""
    root, index = welt
    daten = _lesen(root)
    for regel in ('default', 'notweg'):
        daten['job_bedingungen'].append({
            'regel': regel, 'abschnitt': 'queue_conditions', 'job': 'ks-einordnung',
            'art': 'status', 'datei': 'scripts/ticket_sitzung.py', 'symbol': 'cmd_einordnung()'})
    # Der Status ist hier reines Inventar, keine Aenderung einer Sperre.
    daten['blockt_ohne_sperre'].append({
        'werkzeug': 'status-probe', 'haelt_an_bei': 'Teststatus', 'dateien': [], 'symbole': [],
        'deny': [], 'jobs': ['ks-einordnung'], 'haken': []})
    _schreiben(root, daten)
    p = root / '.mergify.yml'
    quelle = p.read_text(encoding='utf-8')
    block = ('      - or:\n'
             '          - check-success = ks-einordnung\n'
             '          - label = weg:schlank\n'
             '          - label = ks-burst\n')
    quelle = quelle.replace('    merge_conditions:', block + '    merge_conditions:')
    assert quelle.count('check-success = ks-einordnung') == 2
    p.write_text(quelle, encoding='utf-8')
    assert 'scripts/ticket_sitzung.py' in index
    return root


def test_status_sorte_lehnt_workflow_job_ab(welt, capsys):
    """S06: Workflow-Job im or/Status bleibt R1, nicht fremde Repo-Jobs.

    Nachbar S01 prueft echte Skript-Status, job_nur_in_or keinen als status
    getarnten Workflow-Job. Plan E3: eigene Sorte „Status von Skript“
    (Setzer: Datei + Symbol).
    Betroffen: abgleichen(), dieses Testblatt, 3f-Doku; Abhaengigkeiten:
    workflow_jobs/Symbole echt, nur Git-Dateiliste ersetzt. go_aenderungen()
    und mergify_lesen() unveraendert; sonstige Aenderungen leer.
    """
    root, _ = welt
    daten = _lesen(root)
    job = next(j for j in daten['job_bedingungen'] if j['job'] == 'ks-vortest')
    job.pop('workflow')
    job.update(art='status', datei='scripts/ticket_sitzung.py', symbol='cmd_einordnung()')
    _schreiben(root, daten)
    p = root / '.mergify.yml'
    p.write_text(p.read_text(encoding='utf-8').replace(
        '      - check-success = ks-vortest\n',
        '      - or:\n          - check-success = ks-vortest\n'
        '          - label = ohne-vortest\n', 1), encoding='utf-8')
    assert abgleich.main(['--wurzel', str(root)]) == 1
    ausgabe = capsys.readouterr().out
    assert 'R1 ks-vortest:' in ausgabe
    assert 'Workflow-Job' in ausgabe and 'kein Skript-Status' in ausgabe
    assert '.github/workflows/ks-vortest.yml' in ausgabe


def test_status_sorte_gruen(status_welt, capsys):
    """S01: zwei or/status-Paare lesbar; nicht die Mergify-Auswertung.

    Nachbar test_echtes_repo_ist_gruen enthaelt keine status-Sorte.
    Plan E3: „eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol)“.
    Betroffen: Abgleich/Form/Leser, Test und 3f-Doku; go_aenderungen leer.
    """
    assert abgleich.main(['--wurzel', str(status_welt)]) == 0
    assert 'Eingabefehler' not in capsys.readouterr().out


@pytest.mark.parametrize('fehlt', ['block', 'zeile'])
def test_status_sorte_fehlende_seite(status_welt, capsys, fehlt):
    """S02: fehlender Block R1, fehlende Zeile R2; nicht reine Label-Drift.

    Nachbar test_richtung_1_meldet_kennung prueft nur Workflow-Jobs.
    Plan E3: „eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol)“.
    """
    if fehlt == 'zeile':
        daten = _lesen(status_welt)
        daten['job_bedingungen'] = [j for j in daten['job_bedingungen']
                                   if not (j['job'] == 'ks-einordnung' and j['regel'] == 'default')]
        _schreiben(status_welt, daten)
    else:
        p = status_welt / '.mergify.yml'
        p.write_text(p.read_text(encoding='utf-8').replace(
            '      - or:\n          - check-success = ks-einordnung\n'
            '          - label = weg:schlank\n          - label = ks-burst\n', '', 1), encoding='utf-8')
    assert abgleich.main(['--wurzel', str(status_welt)]) == 1
    ausgabe = capsys.readouterr().out
    assert ('R1' if fehlt == 'block' else 'R2') + ' ks-einordnung:' in ausgabe
    assert 'default, queue_conditions, status' in ausgabe


@pytest.mark.parametrize('mutation', ['not', 'and', 'zweiter_check', 'merge'])
def test_status_sorte_verdrehte_bedingung(status_welt, capsys, mutation):
    """S03: falsche Gruppen sind nicht status; nicht weitere zulaessige Labels.

    Nachbar job_nur_in_or im Richtung-1-Test prueft keinen Skript-Status.
    Plan E3: „eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol)“.
    """
    p = status_welt / '.mergify.yml'
    text = p.read_text(encoding='utf-8')
    block = ('      - or:\n          - check-success = ks-einordnung\n'
             '          - label = weg:schlank\n          - label = ks-burst\n')
    if mutation in {'not', 'and'}:
        text = text.replace(block, block.replace('- or:', '- ' + mutation + ':'), 1)
    elif mutation == 'zweiter_check':
        text = text.replace(block, block + '          - check-success = ks-vortest\n', 1)
    else:
        text = text.replace(block + '    merge_conditions:\n', '    merge_conditions:\n' + block, 1)
    p.write_text(text, encoding='utf-8')
    assert abgleich.main(['--wurzel', str(status_welt)]) == 1
    ausgabe = capsys.readouterr().out
    assert 'R1 ks-einordnung:' in ausgabe
    assert 'verschachtelt' in ausgabe


def test_status_sorte_setzer_fehlt(status_welt, capsys):
    """S04: fehlende Funktion wird R1; nicht das tatsaechliche Setzen.

    Nachbar symbol_fehlt prueft Durchsetzer, nicht job_bedingungen.
    Plan E3: „eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol)“.
    """
    daten = _lesen(status_welt)
    for j in daten['job_bedingungen']:
        if j['art'] == 'status':
            j['symbol'] = 'nicht_vorhanden()'
    _schreiben(status_welt, daten)
    assert abgleich.main(['--wurzel', str(status_welt)]) == 1
    assert 'R1 ks-einordnung: Symbol nicht_vorhanden() fehlt' in capsys.readouterr().out


@pytest.mark.parametrize('fehler', ['workflow', 'datei', 'symbol', 'merge'])
def test_status_sorte_form(status_welt, capsys, fehler):
    """S05: halbe status-Zeile ist Eingabefehler; nicht falscher vorhandener Setzer.

    Nachbar test_kaputte_eingabe_ist_exit_2 kennt die neue status-Form nicht.
    Plan E3: „eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol)“.
    """
    daten = _lesen(status_welt)
    j = next(j for j in daten['job_bedingungen'] if j['art'] == 'status')
    if fehler == 'workflow':
        j['workflow'] = '.github/workflows/ks-vortest.yml'
    elif fehler == 'merge':
        j['abschnitt'] = 'merge_conditions'
    else:
        del j[fehler]
    _schreiben(status_welt, daten)
    assert abgleich.main(['--wurzel', str(status_welt)]) == 2
    assert 'Eingabefehler' in capsys.readouterr().out


def test_status_sorte_verschachteltes_or(status_welt, capsys):
    """S07: inneres or ist verschachtelt, nicht Mergifys Auswertung.

    Nachbar S03 prueft not/and, aber kein inneres or.
    Plan E3: eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol).
    Betroffen: mergify_lesen(), dieses Blatt; main/Abgleich echt, nur Git-Liste
    ersetzt. go_aenderungen(), Symbole und alle anderen Dateien unveraendert.
    """
    p = status_welt / '.mergify.yml'
    p.write_text(p.read_text(encoding='utf-8').replace(
        '      - or:\n          - check-success = ks-einordnung\n',
        '      - or:\n          - or:\n              - check-success = ks-einordnung\n',
        1), encoding='utf-8')
    assert abgleich.main(['--wurzel', str(status_welt)]) == 1
    ausgabe = capsys.readouterr().out
    assert 'R1 ks-einordnung:' in ausgabe
    assert 'verschachtelt' in ausgabe


@pytest.mark.parametrize('form', ['sh', 'konstante'])
def test_status_sorte_setzer_form(status_welt, capsys, form):
    """S08: nur pruefbare Setzer; nicht ob die Funktion den Status setzt.

    Nachbar S05 prueft fehlende Felder, nicht Endung/Funktionsform.
    Plan E3: eigene Sorte „Status von Skript“ (Setzer: Datei + Symbol).
    Betroffen: pruefe_form(), dieses Blatt, 3f-Doku; Symbole unveraendert.
    """
    daten = _lesen(status_welt)
    j = next(j for j in daten['job_bedingungen'] if j['art'] == 'status')
    if form == 'sh':
        j.update(datei='scripts/hooks/einordnung_waechter.sh', symbol='erfundener_setzer')
    else:
        j['symbol'] = 'SKRIPTE'  # vorhandene Konstante, keine Setzer-Funktion
    _schreiben(status_welt, daten)
    assert abgleich.main(['--wurzel', str(status_welt)]) == 2
    ausgabe = capsys.readouterr().out
    assert 'Eingabefehler' in ausgabe
    assert 'job_bedingungen.' in ausgabe


def test_echtes_repo_ist_gruen(grund, monkeypatch, capsys):
    """Fehler: selbst das unveränderte Verzeichnis passt nicht zum heutigen Code."""
    _, dateien = grund
    monkeypatch.setattr(abgleich, 'dateiliste', lambda wurzel: set(dateien))
    assert abgleich.main(['--wurzel', str(REPO)]) == 0
    meldung = capsys.readouterr().out
    # Auftrag Runde 2 c: auch die Sperre mit reinem Melder hat keinen Durchsetzer.
    for wort in ('43 Sperren', 'Durchsetzer', '7 ohne Durchsetzer', 'Haken', 'deny', 'Jobs'):
        assert wort in meldung


@pytest.mark.parametrize('fall', [
    'ohne_durchsetzer', 'datei', 'symbol', 'konstante', 'powershell',
    'haken', 'falsches_ereignis', 'deny', 'job_ueberspringbar', 'job_fehlend',
    'job_nicht_jede_regel', 'job_nur_in_or', 'kennung_doppelt', 'einordnung_fehlt',
    'einordnung_fremd', 'marke', 'sammel', 'testdatei', 'wirkung', 'deckung',
    'block_haken_helferstart_erinnerung', 'block_haken_uebergabe_waechter',
    'block_haken_selbstanklage_waechter', 'block_haken_nachzug_melder',
    'block_deny', 'block_task', 'block_question', 'block_task_allow',
    'policy_env-file', 'policy_key-file', 'policy_schluessel-orte',
    'policy_mainfolder-write', 'policy_vertretung-stellen',
    'policy_pruef-stufe-herabsetzen', 'policy_allow',
    'starter_sh', 'starter_py', 'starter_mehrere',
    'matcher', 'haken_zweite_gruppe', 'bericht_entfernt', 'zusatzbefehl',
    'haken_doppelt_fehlt', 'job_eine_regel', 'symbol_fehlt',
    'powershell_symbol_fehlt', 'starter_fehlt', 'starter_ausserhalb', 'starter_unterordner',
    'haken_async', 'haken_if', 'haken_timeout', 'haken_statusMessage',
    'haken_type', 'haken_zukunft', 'gruppe_zukunft', 'disableAllHooks',
    'opencode_und_policy_entfernt', 'opencode_policy_entfernt',
    'opencode_zuordnung', 'opencode_doppelt', 'job_workflow_umbenannt',
    'job_workflow_doppelt', 'job_workflow_falscher_pfad',
])
def test_richtung_1_meldet_kennung(welt, capsys, fall):
    """Fehler je Fall: gelisteter Schutz ist nicht mehr vollständig auffindbar."""
    root, index = welt
    daten = _lesen(root)
    s = daten['sperren'][0]
    k = s['kennung']
    if fall in {'haken_async', 'haken_if', 'haken_timeout', 'haken_statusMessage',
                'haken_type', 'haken_zukunft', 'gruppe_zukunft', 'disableAllHooks'}:
        k = 'disableAllHooks' if fall == 'disableAllHooks' else 'einordnung_waechter'
        st = _lesen(root, '.claude/settings.json')
        gruppe = st['hooks']['PreToolUse'][0]
        h = next(h for h in gruppe['hooks'] if 'einordnung_waechter' in h['command'])
        if fall == 'disableAllHooks':
            st['disableAllHooks'] = True
        elif fall == 'gruppe_zukunft':
            gruppe['if'] = 'false'
        else:
            feld = fall.removeprefix('haken_')
            h[feld] = {'async': True, 'if': 'false', 'timeout': 1,
                       'statusMessage': 'anders', 'type': 'anderer_typ',
                       'zukunft': {'aktiv': False}}[feld]
        _schreiben(root, st, '.claude/settings.json')
    elif fall in {'opencode_und_policy_entfernt', 'opencode_policy_entfernt'}:
        k = 'zugangsdaten-nicht-anfassen'
        p = _lesen(root, 'scripts/hooks/deny_policy.json')
        p['resources'][0]['opencode_read_deny'].remove('*.env')
        _schreiben(root, p, 'scripts/hooks/deny_policy.json')
        if fall == 'opencode_und_policy_entfernt':
            oc = _lesen(root, 'opencode.json')
            del oc['permission']['read']['*.env']
            _schreiben(root, oc, 'opencode.json')
    elif fall in {'opencode_zuordnung', 'opencode_doppelt'}:
        if fall == 'opencode_zuordnung':
            k = 'unbekanntes-werkzeug'
            daten['opencode_deny'][0]['gehoert_zu'] = k
        else:
            k = daten['opencode_deny'][0]['gehoert_zu']
            daten['opencode_deny'].append(dict(daten['opencode_deny'][0]))
    elif fall == 'job_workflow_falscher_pfad':
        k = 'gitleaks'
        for j in daten['job_bedingungen']:
            if j['job'] == k:
                j['workflow'] = '.github/workflows/falscher-pfad.yml'
    elif fall in {'job_workflow_umbenannt', 'job_workflow_doppelt'}:
        k = 'gitleaks'
        p = root / '.github/workflows/ks-bau-pruefung.yml'
        quelle = p.read_text(encoding='utf-8')
        if fall.endswith('umbenannt'):
            quelle = quelle.replace('  gitleaks:', '  gitleaks-anders:')
        else:
            # Kein zweiter Haus-Workflow vorhanden: gleichwertige Wegwerf-Datei.
            p = root / '.github/workflows/zweiter.yml'
            index.add('.github/workflows/zweiter.yml')
            quelle = 'jobs:\n  gitleaks:\n    runs-on: windows-latest\n'
        p.write_text(quelle, encoding='utf-8')
    elif fall in {'matcher', 'haken_zweite_gruppe', 'bericht_entfernt', 'zusatzbefehl', 'haken_doppelt_fehlt'}:
        k = 'einordnung_waechter'
        st = _lesen(root, '.claude/settings.json')
        if fall == 'matcher':
            st['hooks']['PreToolUse'][0]['matcher'] = 'NurEinAnderesWerkzeug'
        elif fall == 'haken_zweite_gruppe':
            gruppe = st['hooks']['PreToolUse'][1]
            gruppe['hooks'] = [h for h in gruppe['hooks'] if k not in h['command']]
        elif fall == 'haken_doppelt_fehlt':
            # Gleiche Eintraege zaehlen mehrfach, auch wenn Mengen gleich bleiben.
            eintrag = next(e for e in daten['haken_eintraege'] if k in e['haken']['command'])
            daten['haken_eintraege'].append(dict(eintrag))
        else:
            k = 'nachzug_melder' if fall == 'bericht_entfernt' else k
            for gruppen in st['hooks'].values():
                for gruppe in gruppen:
                    for h in gruppe['hooks']:
                        if fall == 'bericht_entfernt' and '--bericht' in h['command']:
                            h['command'] = h['command'].replace(' --bericht', '')
                        elif fall == 'zusatzbefehl' and k in h['command']:
                            h['command'] += ' && echo zusaetzlich'
        _schreiben(root, st, '.claude/settings.json')
    elif fall == 'job_eine_regel':
        k = 'ks-tests'
        p = root / '.mergify.yml'
        p.write_text(p.read_text(encoding='utf-8').replace(
            '      - check-success = ks-tests\n', '', 1), encoding='utf-8')
    elif fall in {'symbol_fehlt', 'powershell_symbol_fehlt'}:
        if fall == 'powershell_symbol_fehlt':
            s = next(x for x in daten['sperren'] if x['kennung'] == 'temp-raeumen-grenzen')
            k = s['kennung']
        del s['durchsetzer'][0]['symbol']
    elif fall == 'starter_fehlt':
        s['durchsetzer'][0]['starter'] = 'scripts/hooks/fehlender_starter.sh'
    elif fall.startswith('block_haken_'):
        name = fall.removeprefix('block_haken_')
        # W13-B2 (#5639): reine Melder stehen in meldet_nur, ausgehängt bleibt ein Befund.
        o = next((o for o in daten['blockt_ohne_sperre'] if name in o['haken']), None)
        if o is not None:
            k = o['werkzeug']
        else:
            assert name in [m['haken'] for m in daten['meldet_nur']]
            k = name
        st = _lesen(root, '.claude/settings.json')
        for gruppen in st['hooks'].values():
            for gruppe in gruppen:
                gruppe['hooks'] = [h for h in gruppe['hooks'] if name not in h['command']]
        _schreiben(root, st, '.claude/settings.json')
    elif fall == 'block_deny':
        o = next(o for o in daten['blockt_ohne_sperre'] if 'Bash(*pruef_stufe.py herabsetzen*)' in o['deny'])
        k = o['werkzeug']
        st = _lesen(root, '.claude/settings.json')
        st['permissions']['deny'].remove(o['deny'][0])
        _schreiben(root, st, '.claude/settings.json')
    elif fall.startswith('block_task') or fall == 'block_question':
        tool = 'question' if fall == 'block_question' else 'task'
        k = next(o['gehoert_zu'] for o in daten['opencode_deny'] if o['werkzeug'] == tool)
        oc = _lesen(root, 'opencode.json')
        if fall.endswith('_allow'):
            oc['permission'][tool] = 'allow'
        else:
            del oc['permission'][tool]
        _schreiben(root, oc, 'opencode.json')
    elif fall.startswith('policy_'):
        rid = 'env-file' if fall == 'policy_allow' else fall.removeprefix('policy_')
        p = _lesen(root, 'scripts/hooks/deny_policy.json')
        res = next(r for r in p['resources'] if r['id'] == rid)
        feld = next(f for f in res if f.startswith('opencode_') and f.endswith('_deny'))
        tool = feld[len('opencode_'):-len('_deny')]
        muster = res[feld][0]
        k = rid
        oc = _lesen(root, 'opencode.json')
        if fall == 'policy_allow':
            oc['permission'][tool][muster] = 'allow'
        else:
            del oc['permission'][tool][muster]
        _schreiben(root, oc, 'opencode.json')
    elif fall in {'starter_ausserhalb', 'starter_unterordner'}:
        rel = 'scripts/nachzug.py' if fall == 'starter_ausserhalb' else 'scripts/hooks/checks/secret.py'
        k = Path(rel).stem
        st = _lesen(root, '.claude/settings.json')
        command = 'python ' + rel
        st['hooks']['Stop'][0]['hooks'].append({'type': 'command', 'command': command})
        daten['haken_eintraege'].append(abgleich.haken_eintrag(
            'Stop', st['hooks']['Stop'][0], {'type': 'command', 'command': command}))
        index.discard(rel)
        _schreiben(root, st, '.claude/settings.json')
    elif fall.startswith('starter_'):
        k = 'einordnung_waechter'
        rel = 'scripts/hooks/einordnung_waechter.' + ('py' if fall == 'starter_py' else 'sh')
        if fall != 'starter_sh':
            st = _lesen(root, '.claude/settings.json')
            for gruppen in st['hooks'].values():
                for gruppe in gruppen:
                    for h in gruppe['hooks']:
                        if 'einordnung_waechter.sh' in h['command']:
                            if fall == 'starter_py':
                                h['command'] = h['command'].replace('einordnung_waechter.sh', 'einordnung_waechter.py')
                            else:
                                rel = 'scripts/hooks/zweiter_starter.sh'
                                h['command'] += ' && bash ' + rel
                                k = 'zweiter_starter'
            _schreiben(root, st, '.claude/settings.json')
        index.discard(rel)
    elif fall == 'ohne_durchsetzer':
        s['durchsetzer'] = []
        s['luecke'] = ''
    elif fall == 'datei':
        s['durchsetzer'][0]['datei'] = 'scripts/fehlendes_werkzeug.py'
    elif fall == 'symbol':
        s['durchsetzer'][0]['symbol'] = 'nicht_vorhandene_funktion()'
    elif fall == 'konstante':
        s = next(x for x in daten['sperren'] if x['kennung'] == 'popup-und-fremdstart-werkzeuge')
        k = s['kennung']
        s['durchsetzer'][0]['symbol'] = 'NICHT_VORHANDENE_KONSTANTE'
    elif fall == 'powershell':
        s = next(x for x in daten['sperren'] if x['kennung'] == 'temp-raeumen-grenzen')
        k = s['kennung']
        s['durchsetzer'][0]['symbol'] = 'Nicht-VorhandeneFunktion'
    elif fall in {'haken', 'falsches_ereignis'}:
        st = _lesen(root, '.claude/settings.json')
        for gruppe in st['hooks']['PreToolUse']:
            gruppe['hooks'] = [h for h in gruppe['hooks'] if 'einordnung_waechter' not in h['command']]
        if fall == 'falsches_ereignis':
            st['hooks']['SessionStart'][0]['hooks'].append({'type': 'command', 'command': 'bash scripts/hooks/einordnung_waechter.sh'})
        _schreiben(root, st, '.claude/settings.json')
    elif fall == 'deny':
        s = next(x for x in daten['sperren'] if x['kennung'] == 'schalter-nur-hans')
        k = s['kennung']
        st = _lesen(root, '.claude/settings.json')
        st['permissions']['deny'].remove(s['durchsetzer'][1]['deny'][0])
        _schreiben(root, st, '.claude/settings.json')
    elif fall in {'job_ueberspringbar', 'job_nicht_jede_regel'}:
        p = root / '.mergify.yml'
        alt = p.read_text(encoding='utf-8')
        # In ks-bau steht der Job in merge_conditions; diesen Eintrag mutieren.
        neu = ('      - check-skipped = ks-gate' if fall == 'job_ueberspringbar'
               else '      - label = keine-pflicht').join(
                   alt.rsplit('      - check-success = ks-gate', 1))
        p.write_text(neu, encoding='utf-8')
    elif fall == 'job_nur_in_or':
        p = root / '.mergify.yml'
        p.write_text(('      - or:\n          - check-success = ks-gate\n          - label = ohne-pruefung').join(
            p.read_text(encoding='utf-8').rsplit('      - check-success = ks-gate', 1)), encoding='utf-8')
    elif fall == 'job_fehlend':
        del s['durchsetzer'][1]['job']
    elif fall == 'kennung_doppelt':
        daten['sperren'].append(dict(s))
    elif fall in {'einordnung_fehlt', 'einordnung_fremd'}:
        e = _lesen(root, 'scripts/einordnung_regeln.json')
        if fall == 'einordnung_fehlt':
            e = [x for x in e if x['id'] != k]
        else:
            e.append({'id': 'fremde-kennung'})
            k = 'fremde-kennung'
        _schreiben(root, e, 'scripts/einordnung_regeln.json')
    elif fall == 'marke':
        s['durchsetzer'][0]['marke'] = 'Unbekannt'
    elif fall == 'sammel':
        s['durchsetzer'].append({'marke': 'Sammel', 'sammel': ['unbekannt']})
    elif fall == 'testdatei':
        s['tests'].append('tests/test_fehlt.py')
    elif fall == 'wirkung':
        s['wirkung'] = 'keins'
    elif fall == 'deckung':
        s['deckung'] = 'keine'
    _schreiben(root, daten)
    assert abgleich.main(['--wurzel', str(root)]) == 1
    aus = capsys.readouterr().out
    assert any('R1 ' + k + ':' in z for z in aus.splitlines()), aus
    if fall == 'datei':
        assert 'scripts/fehlendes_werkzeug.py' in aus
    if fall in {'starter_sh', 'starter_py', 'starter_mehrere', 'starter_ausserhalb', 'starter_unterordner'}:
        assert rel in aus
    if fall in {'matcher', 'haken_zweite_gruppe', 'haken_doppelt_fehlt'}:
        assert 'PreToolUse' in aus and 'Matcher' in aus
    if fall == 'job_eine_regel':
        assert 'default' in aus


@pytest.mark.parametrize('fall,kennung', [
    ('haken', 'neuer_waechter'), ('deny', 'Read(neu.secret)'),
    ('policy_claude', 'Read(neu.policy)'), ('policy_opencode', 'bash:*neu-policy*'),
    ('opencode', 'bash:*neu-opencode*'), ('task', 'task'), ('question', 'question'),
    ('job', 'neuer-job'), ('adapter', 'scripts/hooks/neuer_gate_adapter.py'),
    ('melder_blockt', 'ruhig_marke'), ('melder_weg', 'wieder_melder'),
    ('haken_doppelt', 'einordnung_waechter'), ('haken_ausserhalb', 'fremder_starter'),
    ('haken_unterordner', 'fremder_starter'), ('job_doppelt', 'ks-tests'),
])
def test_richtung_2_meldet_nicht_gelistet(welt, capsys, fall, kennung):
    """Fehler je Fall: ein wirklicher Durchsetzer fehlt in den Listen."""
    root, index = welt
    if fall in {'haken_doppelt', 'haken_ausserhalb', 'haken_unterordner'}:
        st = _lesen(root, '.claude/settings.json')
        if fall == 'haken_doppelt':
            h = next(h for h in st['hooks']['PreToolUse'][0]['hooks'] if kennung in h['command'])
            st['hooks']['PreToolUse'][0]['hooks'].append(dict(h))
        else:
            rel = 'scripts/' + ('hooks/checks/' if fall == 'haken_unterordner' else '') + kennung + '.py'
            command = 'python ' + rel
            st['hooks']['Stop'][0]['hooks'].append({'type': 'command', 'command': command})
            index.add(rel)
            # Exakten Eintrag mitpflegen: nur die fehlende Werkzeug-Zuordnung soll binden.
            d = _lesen(root)
            d['haken_eintraege'].append(abgleich.haken_eintrag(
                'Stop', st['hooks']['Stop'][0], {'type': 'command', 'command': command}))
            _schreiben(root, d)
        _schreiben(root, st, '.claude/settings.json')
    elif fall == 'job_doppelt':
        p = root / '.mergify.yml'
        p.write_text(p.read_text(encoding='utf-8').replace(
            '      - check-success = ks-tests',
            '      - check-success = ks-tests\n      - check-success = ks-tests', 1), encoding='utf-8')
    elif fall in {'haken', 'deny', 'melder_weg'}:
        st = _lesen(root, '.claude/settings.json')
        if fall == 'haken':
            st['hooks']['Notification'][0]['hooks'].append({'type': 'command', 'command': 'bash scripts/hooks/neuer_waechter.sh'})
        elif fall == 'deny':
            st['permissions']['deny'].append(kennung)
        else:
            for gruppen in st['hooks'].values():
                for g in gruppen:
                    g['hooks'] = [h for h in g['hooks'] if kennung not in h['command']]
        _schreiben(root, st, '.claude/settings.json')
    elif fall in {'policy_claude', 'policy_opencode'}:
        p = _lesen(root, 'scripts/hooks/deny_policy.json')
        p['resources'].append({'id': 'neue-policy', 'claude_deny': [kennung]} if fall == 'policy_claude'
                              else {'id': 'neue-policy', 'opencode_bash_deny': ['*neu-policy*']})
        _schreiben(root, p, 'scripts/hooks/deny_policy.json')
    elif fall == 'opencode':
        o = _lesen(root, 'opencode.json')
        o['permission']['bash']['*neu-opencode*'] = 'deny'
        _schreiben(root, o, 'opencode.json')
    elif fall in {'task', 'question'}:
        d = _lesen(root)
        d['opencode_deny'] = [o for o in d['opencode_deny'] if o['werkzeug'] != kennung]
        _schreiben(root, d)
    elif fall == 'job':
        p = root / '.mergify.yml'
        p.write_text(p.read_text(encoding='utf-8').replace('      - check-success = ks-gate',
                     '      - check-success = ks-gate\n      - check-success = neuer-job', 1), encoding='utf-8')
    elif fall == 'adapter':
        index.add(kennung)
        (root / kennung).write_text('def main():\n    return 0\n', encoding='utf-8')
    elif fall == 'melder_blockt':
        d = _lesen(root)
        d['blockt_ohne_sperre'][0]['haken'].append(kennung)
        _schreiben(root, d)
    assert abgleich.main(['--wurzel', str(root)]) == 1
    aus = capsys.readouterr().out
    assert any('R2 ' + kennung + ':' in z for z in aus.splitlines()), aus
    assert 'Verzeichnis-Zeile nachziehen oder Durchsetzer wiederherstellen' in aus


@pytest.mark.parametrize('fall', [
    'fehlt', 'json', 'form', 'falscher_listentyp', 'doppeltes_feld',
    'settings', 'policy', 'opencode', 'einordnung', 'mergify_keine_regel',
    'mergify_keine_jobs', 'mergify_kaputter_job', 'syntax', 'git_fehler',
    'mergify_name_fehlt', 'starter_form', 'workflow_form', 'workflow_fehlt',
    'haken_form', 'opencode_liste_form',
])
def test_kaputte_eingabe_ist_exit_2(welt, monkeypatch, capsys, fall):
    """Fehler je Fall: nicht prüfbare Eingabe wird als Grün oder Befund behandelt."""
    root, index = welt
    if fall == 'fehlt':
        (root / VERZEICHNIS).unlink()
    elif fall in {'json', 'form', 'falscher_listentyp', 'doppeltes_feld'}:
        wert = {'json': '{kaputt', 'form': '[]', 'doppeltes_feld': '{"version":1,"version":1}'}
        if fall == 'falscher_listentyp':
            d = _lesen(root)
            d['sperren'][0]['durchsetzer'] = {}
            _schreiben(root, d)
        else:
            (root / VERZEICHNIS).write_text(wert[fall], encoding='utf-8')
    elif fall in {'settings', 'policy', 'opencode', 'einordnung'}:
        rel = {'settings': '.claude/settings.json', 'policy': 'scripts/hooks/deny_policy.json',
               'opencode': 'opencode.json', 'einordnung': 'scripts/einordnung_regeln.json'}[fall]
        (root / rel).write_text('{}', encoding='utf-8')
    elif fall.startswith('mergify'):
        wert = {'mergify_keine_regel': 'queue_rules: []\n',
                'mergify_keine_jobs': 'queue_rules:\n  - name: x\n    queue_conditions:\n      - label = x\n    merge_conditions:\n      - label = y\n',
                'mergify_name_fehlt': (root / '.mergify.yml').read_text(encoding='utf-8').replace('  - name: default', '  - batch_size: 1'),
                'mergify_kaputter_job': 'queue_rules:\n  - name: x\n    queue_conditions:\n      - label = x\n    merge_conditions:\n      - check-success = "nicht-lesbar"\n'}[fall]
        (root / '.mergify.yml').write_text(wert, encoding='utf-8')
    elif fall == 'workflow_form':
        (root / '.github/workflows/ks-bau-pruefung.yml').write_text('jobs: {}\n', encoding='utf-8')
    elif fall == 'workflow_fehlt':
        (root / '.github/workflows/ks-bau-pruefung.yml').unlink()
    elif fall in {'haken_form', 'opencode_liste_form'}:
        d = _lesen(root)
        if fall == 'haken_form':
            d['haken_eintraege'][0]['haken'] = []
        else:
            d['opencode_deny'][0]['muster'] = []
        _schreiben(root, d)
    elif fall == 'starter_form':
        d = _lesen(root)
        d['sperren'][0]['durchsetzer'][0]['starter'] = ['scripts/hooks/einordnung_waechter.sh']
        _schreiben(root, d)
    elif fall == 'syntax':
        (root / 'scripts/hooks/einordnung_waechter.py').write_text('def kaputt(', encoding='utf-8')
    elif fall == 'git_fehler':
        def kaputt(wurzel):
            raise OSError('git-Dateiliste nicht lesbar')
        monkeypatch.setattr(abgleich, 'dateiliste', kaputt)
    assert abgleich.main(['--wurzel', str(root)]) == 2
    assert 'Eingabefehler:' in capsys.readouterr().out


@pytest.mark.parametrize('fall,exitcode,kennung', [
    ('a_fremder_workflow', 0, ''),
    ('a_fremder_workflow_einzug', 0, ''),
    ('a_fremder_workflow_zitate', 0, ''),
    ('a_doppeljob_yaml', 1, 'gitleaks'),
    ('a_doppeljob_zitate', 1, 'gitleaks'),
    ('b_prompt_neu', 1, 'Stop'),
    ('b_http_neu', 1, 'Stop'),
    ('b_prompt_gelistet', 0, ''),
    ('b_http_gelistet', 0, ''),
    ('b_command_ohne_command', 2, 'Haken.command'),
    ('c_selbst', 1, 'loeschen'),
    ('c_ring', 1, 'loeschen'),
    ('c_luecke', 1, 'loeschen'),
    ('c_nur_melder', 1, 'loeschen'),
    ('d_settings_ohne_deny', 1, 'loeschen'),
    ('d_settings_leeres_deny', 1, 'loeschen'),
    ('d_ausserhalb_nicht_eingehaengt', 1, 'loeschen'),
    ('d_ausserhalb_eingehaengt', 0, ''),
    ('e_funktion_als_konstante', 1, 'loeschen'),
    ('e_konstante_als_funktion', 1, 'popup-und-fremdstart-werkzeuge'),
])
def test_runde_5_vertrag(welt, capsys, fall, exitcode, kennung):
    """Fehler a-e: gültige Fremddaten rot, oder ungedeckter Schutz schein-grün.

    Abhängigkeiten: main() und seine echten Eingabeleser; geändert werden nur
    die Testkopien. Neue Dateien werden im finally entfernt (H5).
    """
    root, index = welt
    neu = []
    try:
        d = _lesen(root)
        s = d['sperren'][0]
        if fall.startswith('a_'):
            rel = '.github/workflows/runde5.' + ('yaml' if fall == 'a_doppeljob_yaml' else 'yml')
            neu.append(root / rel)
            index.add(rel)
            inhalt = {
                'a_fremder_workflow': 'jobs:\n    fremder-job:\n        runs-on: ubuntu-latest\n',
                'a_fremder_workflow_einzug': 'jobs:\n fremder-job:\n  runs-on: ubuntu-latest\n',
                'a_fremder_workflow_zitate': 'jobs:\n  "fremder-job":\n    runs-on: ubuntu-latest\n',
                'a_doppeljob_yaml': 'jobs:\n    gitleaks:\n        runs-on: ubuntu-latest\n',
                'a_doppeljob_zitate': "jobs:\n  'gitleaks':\n    runs-on: ubuntu-latest\n",
            }[fall]
            neu[-1].write_text(inhalt, encoding='utf-8')
        elif fall.startswith('b_'):
            st = _lesen(root, '.claude/settings.json')
            typ = fall.split('_')[1]
            h = ({'type': 'prompt', 'prompt': 'Nur melden, niemals ausführen.'} if typ == 'prompt'
                 else {'type': 'http', 'url': 'https://example.invalid/haken'} if typ == 'http'
                 else {'type': 'command'})
            gruppe = st['hooks']['Stop'][0]
            gruppe['hooks'].append(h)
            if fall.endswith('_gelistet'):
                d['haken_eintraege'].append(abgleich.haken_eintrag('Stop', gruppe, h))
            _schreiben(root, st, '.claude/settings.json')
        elif fall.startswith('c_'):
            ziel = (s if fall == 'c_selbst' else d['sperren'][1] if fall == 'c_ring'
                    else next(x for x in d['sperren'] if x['kennung'] ==
                              ('kontext-halt' if fall == 'c_nur_melder' else 'landen-per-skript')))
            s['durchsetzer'] = [{'marke': 'Sammel', 'sammel': [ziel['kennung']]}]
            if fall == 'c_ring':
                ziel['durchsetzer'] = [{'marke': 'Sammel', 'sammel': [s['kennung']]}]
        elif fall.startswith('d_settings'):
            h = {'marke': 'Haken Claude', 'datei': '.claude/settings.json'}
            if fall.endswith('leeres_deny'):
                h['deny'] = []
            s['durchsetzer'].append(h)
        elif fall.startswith('d_ausserhalb'):
            rel = 'scripts/runde5_haken.py'
            neu.append(root / rel)
            neu[-1].write_text('def main():\n    return 0\n', encoding='utf-8')
            index.add(rel)
            s['durchsetzer'].append({'marke': 'Haken Claude', 'datei': rel, 'symbol': 'main()'})
            if fall == 'd_ausserhalb_eingehaengt':
                st = _lesen(root, '.claude/settings.json')
                gruppe = st['hooks']['PreToolUse'][0]
                h = {'type': 'command', 'command': 'python ' + rel}
                gruppe['hooks'].append(h)
                d['haken_eintraege'].append(abgleich.haken_eintrag('PreToolUse', gruppe, h))
                _schreiben(root, st, '.claude/settings.json')
        elif fall == 'e_funktion_als_konstante':
            s['durchsetzer'][0]['symbol'] = 'main'
        elif fall == 'e_konstante_als_funktion':
            s = next(x for x in d['sperren'] if x['kennung'] == kennung)
            s['durchsetzer'][0]['symbol'] = 'BLOCKSET()'
        _schreiben(root, d)
        assert abgleich.main(['--wurzel', str(root)]) == exitcode, capsys.readouterr().out
        aus = capsys.readouterr().out
        if exitcode:
            assert kennung in aus, aus
            if exitcode == 1:
                assert ('R2' if fall.startswith('b_') else 'R1') in aus, aus
            if fall.startswith('b_') and exitcode == 1:
                assert typ in aus, aus
        else:
            assert aus.startswith('OK:'), aus
    finally:
        for p in neu:
            p.unlink()


@pytest.mark.parametrize('fall', ['name_nicht_erster_schluessel', 'vierte_einordnung', 'claude_webfetch'])
def test_zulaessige_daten_aenderung_bleibt_gruen(welt, capsys, fall):
    """Fehler: alte Skript-Kopie lehnt gueltige neue Daten oder YAML-Reihenfolge ab."""
    root, _ = welt
    if fall == 'name_nicht_erster_schluessel':
        p = root / '.mergify.yml'
        p.write_text(p.read_text(encoding='utf-8').replace(
            '  - name: default\n    branch_protection_injection_mode: merge',
            '  - branch_protection_injection_mode: merge\n    name: default'), encoding='utf-8')
    elif fall == 'claude_webfetch':
        st = _lesen(root, '.claude/settings.json')
        st['permissions']['deny'].append('WebFetch')
        _schreiben(root, st, '.claude/settings.json')
        d = _lesen(root)
        d['blockt_ohne_sperre'][0]['deny'].append('WebFetch')
        _schreiben(root, d)
    else:
        d = _lesen(root)
        import copy
        neu = copy.deepcopy(d['sperren'][0])
        neu.update(kennung='vierte-kennung', einordnung=True)
        d['sperren'].append(neu)
        _schreiben(root, d)
        e = _lesen(root, 'scripts/einordnung_regeln.json')
        e.append({'id': 'vierte-kennung'})
        _schreiben(root, e, 'scripts/einordnung_regeln.json')
    assert abgleich.main(['--wurzel', str(root)]) == 0, capsys.readouterr().out
