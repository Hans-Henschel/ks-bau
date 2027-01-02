"""W11-C Go-Pruefung: echte Git-Refs, main(argv), gh nur an Systemgrenze.

Prueft Go-Zuordnung, Form, Wiederverwendung, Kommentar-Belege und Git-Basis.
Tags namens origin/main duerfen weder Go-Basis noch Skript umlenken.
Workflow-Vertrag: .github/workflows/ks-bau-pruefung.yml, Schritt Sperren-Abgleich.
Abhaengigkeiten: main(argv), echte Git-Refs, gh-JSON und die vorhandenen
PowerShell-Helfer aus test_5569_beispiele; weitere Schreibstellen: leer.
V5: Lastprobe laut Auftrag drei parallele Prozesse statt xdist.
"""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
REL = 'scripts/sperren_verzeichnis.json'
spec = importlib.util.spec_from_file_location('sperren_go_test', REPO / 'scripts/sperren_abgleich.py')
abgleich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abgleich)
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Merge-base, Git-Objekte und fehlendes main-Skript brauchen echte Git-Refs.',
    zustaendig='#5801')


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
                          creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)


def schreiben(root, daten):
    (root / REL).write_text(json.dumps(daten, ensure_ascii=False), encoding='utf-8')


def lesen(root):
    return json.loads((root / REL).read_text(encoding='utf-8'))


def abdruck(name, art, zeile):
    # Unabhaengige Erwartung des oeffentlichen kanonischen JSON-Vertrags.
    return hashlib.sha256(json.dumps([name, art, zeile], sort_keys=True,
                                    ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def go(sha, wort='ja bitte', repo='Hans-Henschel/kalter-stern', kommentar='124'):
    return (f'Sperren-Go: 2026-12-28 sha:{sha} „{wort}“ '
            f'https://github.com/{repo}/issues/5801#issuecomment-{kommentar}')


@pytest.fixture(scope='module')
def grund(tmp_path_factory):
    root = tmp_path_factory.mktemp('go_grund')
    daten = {'version': 1, '_hinweis': 'Test',
             'sperren': [{'kennung': 'probe', 'sperre': 'Testschutz', 'deckung': 'keine',
                          'wirkung': 'keins', 'luecke': 'Testluecke', 'saetze': [],
                          'tests': [], 'durchsetzer': [], 'melder': []}],
             'blockt_ohne_sperre': [{'werkzeug': 'job', 'haelt_an_bei': 'Test',
                                    'dateien': [], 'deny': [], 'jobs': ['testjob'],
                                    'haken': [], 'symbole': []}],
             'meldet_nur': [], 'haken_eintraege': [], 'opencode_deny': [],
             'job_bedingungen': [{'regel': 'test', 'abschnitt': a, 'job': 'testjob',
                                  'art': 'pflicht', 'workflow': '.github/workflows/test.yml'}
                                 for a in ('queue_conditions', 'merge_conditions')],
             'sperren_go': [go('0123456789ab')]}
    # Bereits vorhandene Freigabe mit dem Abdruck einer spaeteren Aenderung:
    # deren blosse Wiederverwendung darf die neue Aenderung nicht decken.
    daten['sperren_go'] = [go(abdruck('sperren', 'neu',
                                    dict(daten['sperren'][0], sperre='Anderer Schutz')), kommentar='123')]
    dateien = {REL: json.dumps(daten, ensure_ascii=False),
               '.claude/settings.json': '{"hooks": {}, "permissions": {"deny": []}}',
               'scripts/hooks/deny_policy.json': '{"resources": []}',
               'scripts/einordnung_regeln.json': '[]', 'opencode.json': '{"permission": {}}',
               '.github/workflows/test.yml': 'jobs:\n  testjob:\n    runs-on: test\n',
               '.mergify.yml': ('queue_rules:\n  - name: test\n    queue_conditions:\n'
                                '      - check-success = testjob\n    merge_conditions:\n'
                                '      - check-success = testjob\n')}
    for rel, text in dateien.items():
        ziel = root / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(text, encoding='utf-8')
    git(root, 'init', '-b', 'main')
    git(root, 'add', '-A')
    git(root, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '-m', 'Testbasis')
    git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    return root


@pytest.fixture
def welt(grund, monkeypatch):
    monkeypatch.delenv('GH_TOKEN', raising=False)
    # V2: kein Kopieren des Git-Objektbaums pro Fall. Nur veraenderliche
    # Arbeitsdatei, Index und Refs sichern; neue Objekte bleiben im Wegwerf-Ort.
    pfade = [REL, '.git/HEAD', '.git/index', '.git/refs/heads/main',
             '.git/refs/remotes/origin/main', '.git/refs/tags/origin/main',
             'scripts/sperren_abgleich.py']
    vorher = {p: (grund / p).read_bytes() if (grund / p).exists() else None
              for p in pfade}
    try:
        yield grund
    finally:
        for p, inhalt in vorher.items():
            ziel = grund / p
            if inhalt is None:
                # Nur eigene Wegwerf-Dateien/Tags; kein Tag leitet den naechsten Fall um.
                ziel.unlink(missing_ok=True)
            else:
                # update-ref -d raeumt auch leere Ref-Elternverzeichnisse auf.
                ziel.parent.mkdir(parents=True, exist_ok=True)
                ziel.write_bytes(inhalt)


def lauf(root, capsys, *args):
    code = abgleich.main(['--wurzel', str(root), *args])
    return code, capsys.readouterr().out


def aendern(root):
    daten = lesen(root)
    daten['sperren'][0]['sperre'] = 'Anderer Schutz'
    sha = abdruck('sperren', 'neu', daten['sperren'][0])
    schreiben(root, daten)
    return daten, sha


def test_aenderung_ohne_go_ist_rot(welt, capsys):
    """Fehler: reine Inhaltsaenderung ohne Freigabe wird gruen."""
    assert lauf(welt, capsys)[0] == 0
    _, sha = aendern(welt)
    code, aus = lauf(welt, capsys)
    assert code == 1, aus
    assert 'R3 sperren/probe:' in aus and f'sha:{sha}' in aus
    assert 'Sperren-Go: <Datum>' in aus


def test_go_mit_abdruck_ist_gruen_und_link_ungeprueft(welt, capsys):
    """Fehler: passende Freigabe ist rot oder Link bleibt still ungeprueft."""
    daten, sha = aendern(welt)
    daten['sperren_go'].append(go(sha))
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == 0, aus
    assert '::warning::Sperren-Go: Link ungeprueft (1)' in aus


@pytest.mark.parametrize('ungueltiges_wort', [' ', ',', '\u200b'])
def test_go_wortlaut_ein_zeichen(welt, capsys, ungueltiges_wort):
    """Fehler: Hans' „1“ wird trotz passender Go-Zeile mit Exit 2 abgewiesen."""
    daten, sha = aendern(welt)
    daten['sperren_go'].append(go(sha, '1'))
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == 0, aus

    daten['sperren_go'][-1] = go(sha, '👍👍')
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == 0, aus

    daten['sperren_go'][-1] = go(sha, ungueltiges_wort)
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == 2, aus
    assert 'Wortlaut braucht' in aus

    assert abgleich.wort_im_kommentar('1', 'Entscheid: „1“') is True
    assert abgleich.wort_im_kommentar('1', 'Entscheid: 1') is False
    assert abgleich.wort_im_kommentar('1', '„sha:1“') is False
    assert abgleich.wort_im_kommentar('1', '„1 ja, 2 nein“') is False


def test_gestrichene_zeile_ohne_go_ist_rot(welt, capsys):
    """Fehler: ersatzlos gestrichene Sperre wird ohne Go akzeptiert."""
    daten = lesen(welt)
    alt = daten['sperren'].pop()
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == 1, aus
    assert 'R3 sperren/probe:' in aus and 'weg' in aus
    assert abdruck('sperren', 'weg', alt) in aus


@pytest.mark.parametrize('fall', [
    'block', 'melder', 'verschoben', 'haken_frei', 'haken_sperre',
    'haken_melder', 'haken_starter', 'haken_sh_py', 'haken_py_sh',
    'haken_anderer_ordner', 'haken_ohne_command', 'haken_unlesbar',
    'deny_frei', 'deny_sperre', 'deny_umgehaengt', 'job_frei', 'job_sperre',
    'job_melder', 'durchsetzer_weg', 'durchsetzer_neu', 'haken_weg',
    'frei_weg', 'frei_neu', 'frei_go', 'frei_go_repo', 'frei_go_link',
    'frei_go_wiederverwendet'])
def test_go_nur_fuer_sperren(welt, capsys, monkeypatch, fall):
    """W13 Punkt 7 / Beispiel 4: Inventar braucht kein Go, Sperren-Zuordnung schon.

    Naechster Test test_go_faelle verlangt bisher auch fuer reine Inventarzeilen
    R3; nur hier werden Basis/Kopf und alte/neue Zuordnung getrennt geprueft.
    """
    basis = lesen(welt)
    basis['_hinweis'] = 'Zuordnungsbasis Runde 4'
    if fall.startswith('haken_') or fall.startswith('durchsetzer_'):
        basis['haken_eintraege'] = [{
            'ereignis': 'Stop', 'matcher': '', 'gruppe': {},
            'haken': {'type': 'command', 'command': 'python scripts/probe.py'}}]
    if fall.startswith('deny_'):
        basis['opencode_deny'] = [{'werkzeug': 'task', 'muster': '', 'gehoert_zu': 'job'}]
    d = {'marke': 'Melder', 'datei': 'scripts/probe.py', 'symbol': 'main()'}
    gebunden = fall in {
        'haken_sperre', 'haken_melder', 'haken_starter', 'haken_sh_py',
        'haken_py_sh', 'haken_anderer_ordner', 'durchsetzer_weg', 'haken_weg'}
    if gebunden:
        if fall == 'haken_starter':
            d = dict(d, datei='scripts/anders.py', starter='scripts/probe.py')
        elif fall == 'haken_sh_py':
            basis['haken_eintraege'][0]['haken']['command'] = 'sh scripts/probe.sh'
        elif fall == 'haken_py_sh':
            d['datei'] = 'scripts/probe.sh'
        elif fall == 'haken_anderer_ordner':
            d['datei'] = 'scripts/anders/probe.py'
        basis['sperren'][0]['melder' if fall == 'haken_melder' else 'durchsetzer'] = [d]
    if fall in {'deny_sperre', 'deny_umgehaengt'}:
        basis['opencode_deny'][0]['gehoert_zu'] = 'probe'
    if fall in {'job_sperre', 'job_melder'}:
        basis['sperren'][0]['melder' if fall == 'job_melder' else 'durchsetzer'] = [
            dict(d, job='testjob')]
    if fall == 'haken_ohne_command':
        basis['haken_eintraege'][0]['haken'] = {'type': 'prompt', 'prompt': 'Test'}
    if fall == 'haken_unlesbar':
        basis['haken_eintraege'][0]['haken']['command'] = 'anderes-programm'
    schreiben(welt, basis)
    git(welt, 'add', REL)
    git(welt, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '-m', 'Zuordnungsbasis')
    git(welt, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    daten = lesen(welt)
    pflicht = set()
    name = 'blockt_ohne_sperre'
    art = 'neu'
    if fall == 'melder':
        daten['meldet_nur'].append({'haken': 'frei', 'grund': 'Inventar'})
    elif fall == 'verschoben':
        daten['blockt_ohne_sperre'].clear()
        daten['meldet_nur'].append({'haken': 'job', 'grund': 'Jetzt nur Meldung'})
    elif fall.startswith('haken_') or fall in {'durchsetzer_weg', 'durchsetzer_neu'}:
        name = 'haken_eintraege'
        daten[name][0]['haken']['timeout'] = 7
        if fall == 'haken_weg':
            art = 'weg'
            daten[name].clear()
        if fall == 'durchsetzer_weg':
            daten['sperren'][0]['durchsetzer'].clear()
        elif fall == 'durchsetzer_neu':
            daten['sperren'][0]['durchsetzer'] = [d]
        if fall not in {'haken_frei', 'haken_anderer_ordner'}:
            pflicht.add(name)
        if fall.startswith('durchsetzer_'):
            pflicht.add('sperren')
    elif fall.startswith('deny_'):
        name = 'opencode_deny'
        if fall == 'deny_umgehaengt':
            daten[name][0]['gehoert_zu'] = 'job'
        else:
            daten[name][0]['zukunft'] = True
        if fall != 'deny_frei':
            pflicht.add(name)
    elif fall.startswith('job_'):
        name = 'job_bedingungen'
        daten[name][0]['zukunft'] = True
        if fall != 'job_frei':
            pflicht.add(name)
    elif fall == 'frei_weg':
        art = 'weg'
        daten[name].clear()
    elif fall == 'frei_neu':
        daten[name].append(dict(daten[name][0], werkzeug='weiteres'))
    else:
        daten[name][0]['haelt_an_bei'] = 'Inventar geaendert'
    if fall.startswith('frei_go'):
        sha = abdruck(name, art, daten[name][0])
        daten['sperren_go'].append(go(sha, repo='fremd/repo' if fall == 'frei_go_repo'
                                     else 'Hans-Henschel/kalter-stern'))
        if fall == 'frei_go_wiederverwendet':
            daten['sperren_go'].append(go(sha).replace('2026-12-28', '2026-12-29'))
        if fall == 'frei_go_link':
            # Nur die Netzgrenze ersetzen; freiwillige Go-Zeile muss dort ankommen.
            aufrufe = []
            def link(treffer, wurzel):
                aufrufe.append(treffer['sha'])
                return 'Test-Kommentar falsch'
            monkeypatch.setattr(abgleich, 'go_link', link)
        if fall != 'frei_go':
            pflicht.add('sperren_go')
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys, *(['--link-pruefen'] if fall == 'frei_go_link' else []))
    assert code != 2, aus
    r3 = [z for z in aus.splitlines() if z.startswith('R3 ')]
    # R1/R2 koennen durch die bewusst isolierte Inventaraenderung mitmelden.
    if pflicht:
        assert code == 1 and r3, aus
        for liste in pflicht:
            # Linkfehler nennen die freiwillig gedeckte Inventarzeile;
            # Wiederverwendung nennt dagegen sperren_go (bestehender Vertrag).
            ort = name if fall in {'frei_go_repo', 'frei_go_link'} else liste
            assert any(z.startswith('R3 ' + ort + '/') for z in r3), aus
        if 'sperren_go' not in pflicht:
            for liste in pflicht:
                zeile = basis[liste][0] if art == 'weg' else daten[liste][0]
                assert any(abdruck(liste, art if liste == name else 'neu', zeile) in z
                           for z in r3), aus
        if fall == 'frei_go_link':
            assert aufrufe == [sha]
        if fall == 'frei_go_wiederverwendet':
            assert 'wiederverwendet' in aus
    else:
        assert not r3, aus
        if fall == 'frei_go':
            assert 'Link ungeprueft (1)' in aus
        if fall in {'block', 'frei_neu', 'frei_go'}:
            assert code == 0, aus


@pytest.mark.parametrize('fall', [
    'form', 'datum', 'gross_hex', 'kurzes_wort', 'zitate', 'link_form',
    'go_liste', 'go_text', 'alter_abdruck', 'wiederverwendet', 'go_weg',
    'go_geaendert', 'go_zuviel', 'doppelte_aenderung', 'neu', 'fremdes_repo',
    'reihenfolge', 'leerraum', 'unbekannte_liste', 'unbekannter_typ',
    'block', 'melder', 'haken', 'deny', 'job', 'doppelt_gedeckt', 'weg_mit_go',
    'alte_verdoppelt', 'altes_paar_neues_datum', 'neues_paar_neues_datum',
    'doppelt_einzeln'])
def test_go_faelle(welt, capsys, fall):
    """Fehler je Fall: Form, Historie oder Multimengen-Abdeckung wird umgangen."""
    daten = lesen(welt)
    erwartet = 1
    if fall in {'reihenfolge', 'leerraum'}:
        erwartet = 0
        daten['job_bedingungen'].reverse()
        if fall == 'leerraum':
            daten['sperren_go'][0] = daten['sperren_go'][0].replace(' ', '  ')
    elif fall in {'go_weg', 'go_geaendert'}:
        daten['sperren_go'] = [] if fall == 'go_weg' else [go('aaaaaaaaaaaa')]
    elif fall == 'go_zuviel':
        daten['sperren_go'].append(go('aaaaaaaaaaaa'))
    elif fall == 'unbekannter_typ':
        daten['zukunft'] = {}
        erwartet = 2
    elif fall in {'block', 'melder', 'haken', 'deny', 'job', 'unbekannte_liste'}:
        # W13 Punkt 7: Inventar bleibt R1/R2-geprueft, braucht aber kein R3-Go.
        # Haken ohne command und Deny einer Sperre bleiben go-pflichtig.
        if fall in {'block', 'job'}:
            erwartet = 0
        name = {'block': 'blockt_ohne_sperre', 'melder': 'meldet_nur',
                'haken': 'haken_eintraege', 'deny': 'opencode_deny',
                'job': 'job_bedingungen', 'unbekannte_liste': 'zukunft'}[fall]
        if name in daten and daten[name]:
            daten[name][0]['zukunft'] = True
        else:
            daten[name] = {'melder': [{'haken': 'neu', 'grund': 'Test'}],
                           'deny': [{'werkzeug': 'task', 'muster': '', 'gehoert_zu': 'probe'}],
                           'haken': [{'ereignis': 'Stop', 'matcher': '', 'gruppe': {},
                                      'haken': {'type': 'prompt', 'prompt': 'Test'}}],
                           'unbekannte_liste': [{'neu': True}]}[fall]
    elif fall in {'neu', 'doppelte_aenderung', 'doppelt_gedeckt',
                  'neues_paar_neues_datum', 'doppelt_einzeln'}:
        daten['sperren'].append(dict(daten['sperren'][0]))
        if fall == 'neu':
            daten['sperren'][-1]['kennung'] = 'zweite'
        else:
            daten['sperren'].append(dict(daten['sperren'][0]))
            daten['sperren_go'].append(go(abdruck('sperren', 'neu', daten['sperren'][0])))
            if fall in {'doppelt_gedeckt', 'neues_paar_neues_datum', 'doppelt_einzeln'}:
                zweite = daten['sperren_go'][-1]
                if fall == 'neues_paar_neues_datum':
                    zweite = zweite.replace('2026-12-28', '2026-12-29')
                elif fall == 'doppelt_einzeln':
                    zweite = zweite.replace('issuecomment-124', 'issuecomment-125')
                daten['sperren_go'].append(zweite)
    elif fall == 'weg_mit_go':
        alt = daten['sperren'].pop()
        daten['sperren_go'].append(go(abdruck('sperren', 'weg', alt)))
        erwartet = 0
    else:
        daten, sha = aendern(welt)
        zeile = go(sha)
        if fall in {'form', 'datum', 'gross_hex', 'kurzes_wort', 'zitate', 'link_form', 'go_liste', 'go_text'}:
            erwartet = 2
            # Hans' Wort 2027-01-02: auch ein einzelner Buchstabe oder eine Ziffer gilt; Leerraum und einzelne Sonderzeichen bleiben ungueltig.
            # https://github.com/Hans-Henschel/kalter-stern/issues/4823#issuecomment-8305658765
            zeile = {'form': zeile + ' muell', 'datum': zeile.replace('2026-12-28', '2026-02-30'),
                     'gross_hex': go('ABCDEF012345'), 'kurzes_wort': go(sha, ' '),
                     'zitate': zeile.replace('“', '"'), 'link_form': zeile.replace('https:', 'http:'),
                     'go_liste': zeile, 'go_text': 42}[fall]
        elif fall == 'alter_abdruck':
            zeile = go('0123456789ab')
        elif fall == 'wiederverwendet':
            zeile = daten['sperren_go'].pop().replace(' ', '  ')
        elif fall in {'alte_verdoppelt', 'altes_paar_neues_datum'}:
            zeile = daten['sperren_go'][0]
            if fall == 'altes_paar_neues_datum':
                zeile = zeile.replace('2026-12-28', '2026-12-29')
        elif fall == 'fremdes_repo':
            zeile = go(sha, repo='fremd/repo')
        daten['sperren_go'].append(zeile)
        if fall == 'go_liste':
            daten['sperren_go'] = zeile
    schreiben(welt, daten)
    code, aus = lauf(welt, capsys)
    assert code == erwartet, aus
    if erwartet == 2:
        assert 'Eingabefehler:' in aus
        assert ('sperren_go' in aus or 'zukunft' in aus)
    elif fall in {'block', 'melder', 'job'}:
        # W13: melder hat hier R1 (nicht eingehaengt), block/job sind sauberes Inventar.
        assert code == (1 if fall == 'melder' else 0), aus
        assert 'R3' not in aus, aus
    elif fall == 'doppelt_einzeln':
        assert 'R3' not in aus, aus  # Zwei eigene Kommentare decken beide Vorkommen; R1 bleibt.
    elif erwartet == 1:
        assert 'R3' in aus, aus
        if fall in {'alte_verdoppelt', 'altes_paar_neues_datum',
                    'doppelt_gedeckt', 'neues_paar_neues_datum'}:
            # Runde 2 verschaerft: Textkopien und dasselbe Kommentar/sha-Paar
            # sind keine zweite Freigabe, auch nicht mit anderem Datum (V7).
            assert 'wiederverwendet' in aus, aus
            assert 'neue Go-Zeile fehlt' in aus, aus


@pytest.mark.parametrize('wort,kommentar,erwartet', [
    ('Ja', 'Nein, NICHT Ja', False),
    ('passt soweit', '„passt soweit, aber …“', False),
    ('passt soweit', 'passt soweit', False),
    ('passt soweit', '„passt sha:abc123 soweit“', False),
    ('passt soweit', '„passt soweit“', True),
    ('passt soweit', '"passt soweit"', True),
    ('passt soweit', '“passt soweit”', True),
    ('passt soweit', '«passt\n soweit»', True),
])
def test_zitat_gleichlauf_mit_waechter(wort, kommentar, erwartet):
    """Fehler: Waechter und Abgleich-Skript (einzelne Kopie, kein Import) urteilen verschieden."""
    ort = REPO / 'scripts/hooks/einordnung_waechter.py'
    spec_w = importlib.util.spec_from_file_location('waechter_gleichlauf', ort)
    waechter = importlib.util.module_from_spec(spec_w)
    spec_w.loader.exec_module(waechter)
    assert abgleich.wort_im_kommentar(wort, kommentar) is erwartet
    assert waechter._wort_im_kommentar(wort, kommentar) is erwartet


@pytest.mark.parametrize('fall', ['ok', 'schalter', 'pull', 'nummer', 'wort', 'teilwort',
                                  'sha', 'sha_suffix', 'gh_fehler', 'json', 'felder',
                                  'timeout', 'fehlt', 'zwei_zeilen',
                                  'member', 'collaborator', 'contributor', 'none',
                                  'first_timer', 'first_time_contributor', 'mannequin',
                                  'association_fehlt', 'bot', 'bot_eingerueckt',
                                  'bot_unvollstaendig', 'bot_zitat', 'bot_erwaehnung',
                                  'entscheid', 'entscheid_eingerueckt', 'entscheid_zusatz',
                                  'entscheid_zitat', 'entscheid_erwaehnung',
                                  'antrag', 'antrag_eingerueckt', 'antrag_zusatz',
                                  'antrag_zitat', 'antrag_erwaehnung', 'bot_koepfe_vertrag'])
def test_link_pruefung(welt, capsys, monkeypatch, fall):
    """Fehler: falscher Kommentar wird belegt oder mehr als einmal gelesen.

    Bot-Entscheid und Bot-Antrag sind kein persoenliches Go;
    Zitat und Erwaehnung bleiben erlaubt.
    """
    koepfe = {'ENTSCHEID_KOPF': '## Bot-Entscheid',
              'ANTRAG_KOPF': '## Antrag an Review-Bot'}
    if fall == 'bot_koepfe_vertrag':
        # Nur lesen/parsen, nie importieren: das Abgleich-Skript bleibt autark.
        baum = ast.parse((REPO / 'scripts/review_antrag.py').read_text(encoding='utf-8-sig'))
        ist = {ziel.id: ast.literal_eval(knoten.value)
               for knoten in baum.body if isinstance(knoten, ast.Assign)
               for ziel in knoten.targets if isinstance(ziel, ast.Name) and ziel.id in koepfe}
        assert ist == koepfe
    daten, sha = aendern(welt)
    daten['sperren_go'].append(go(sha))
    if fall == 'pull':
        daten['sperren_go'][-1] = daten['sperren_go'][-1].replace('/issues/', '/pull/')
    if fall == 'zwei_zeilen':
        daten['sperren'].append(dict(daten['sperren'][0], kennung='zweite'))
        daten['sperren_go'].append(go(abdruck('sperren', 'neu', daten['sperren'][-1])))
    schreiben(welt, daten)
    if fall != 'schalter':
        monkeypatch.setenv('GH_TOKEN', 'nur-test-kein-token')
    aufrufe = []

    def run(args, **kwargs):
        if args[0] != 'gh':
            kwargs.pop('creationflags')
            return subprocess.run(
                args, **kwargs,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        aufrufe.append(args)
        assert args == ['gh', 'api', 'repos/Hans-Henschel/kalter-stern/issues/comments/124']
        assert kwargs['timeout'] == 30
        assert kwargs['stdin'] == subprocess.DEVNULL
        assert kwargs['creationflags'] == (subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        if fall == 'timeout':
            raise subprocess.TimeoutExpired(args, 30)
        if fall == 'fehlt':
            raise FileNotFoundError('gh fehlt')
        body = f'Entscheid: „ja bitte“. sha:{sha}'
        if fall == 'wort':
            body = f'nein sha:{sha}'
        if fall == 'teilwort':
            body = f'„xja bittex“ sha:{sha}'
        if fall == 'sha':
            body = '„ja bitte“ sha:0123456789ab'
        if fall == 'sha_suffix':
            body += 'a'
        if fall == 'zwei_zeilen':
            body += ' sha:' + abdruck('sperren', 'neu', daten['sperren'][-1])
        if fall in {'bot', 'bot_eingerueckt', 'bot_unvollstaendig', 'bot_zitat', 'bot_erwaehnung'}:
            marker = '**Vom Review-Bot abgenommen am'
            praefix = {'bot': '', 'bot_eingerueckt': ' \t', 'bot_unvollstaendig': '',
                       'bot_zitat': '> ', 'bot_erwaehnung': 'Nur eine Erwaehnung: '}[fall]
            body += '\n' + praefix + marker
            if fall != 'bot_unvollstaendig':
                body += ' 2026-12-28**'
        if fall.split('_')[0] in {'entscheid', 'antrag'}:
            art, _, variante = fall.partition('_')
            marker = koepfe['ENTSCHEID_KOPF' if art == 'entscheid' else 'ANTRAG_KOPF']
            praefix = {'': '', 'eingerueckt': ' \t', 'zusatz': '',
                       'zitat': '> ', 'erwaehnung': 'Nur eine Erwaehnung: '}[variante]
            body += '\n' + praefix + marker
            if variante == 'zusatz':
                body += ' fuer #5801'
        obj = {'issue_url': 'https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/'
               + ('999' if fall == 'nummer' else '5801'), 'body': body,
               'author_association': 'OWNER'}
        if fall in {'member', 'collaborator', 'contributor', 'none', 'first_timer',
                    'first_time_contributor', 'mannequin'}:
            obj['author_association'] = fall.upper()
        if fall == 'association_fehlt':
            del obj['author_association']
        if fall == 'felder':
            obj['body'] = None
        return subprocess.CompletedProcess(args, 1 if fall == 'gh_fehler' else 0,
                                           'kaputt' if fall == 'json' else json.dumps(obj), 'Lesefehler')

    monkeypatch.setattr(abgleich, 'subprocess', SimpleNamespace(**{**vars(subprocess), 'run': run}))
    code, aus = lauf(welt, capsys, *(['--link-pruefen'] if fall == 'schalter' else []))
    assert code == (0 if fall in {'ok', 'schalter', 'pull', 'zwei_zeilen', 'member',
                                 'collaborator', 'bot_zitat', 'bot_erwaehnung',
                                 'entscheid_zitat', 'entscheid_erwaehnung',
                                 'antrag_zitat', 'antrag_erwaehnung', 'bot_koepfe_vertrag'} else 1), aus
    if fall in {'contributor', 'none', 'first_timer', 'first_time_contributor',
                'mannequin', 'association_fehlt'}:
        assert 'R3' in aus and 'author_association' in aus, aus
    if fall in {'bot', 'bot_eingerueckt', 'bot_unvollstaendig',
                'entscheid', 'entscheid_eingerueckt', 'entscheid_zusatz',
                'antrag', 'antrag_eingerueckt', 'antrag_zusatz'}:
        assert 'R3' in aus and 'Review-Bot' in aus, aus
    assert len(aufrufe) == (2 if fall == 'zwei_zeilen' else 1)
    assert 'ungeprueft' not in aus


@pytest.mark.parametrize('fall', ['ohne_ref', 'ohne_head', 'basis_fehlt', 'basis_json',
                                  pytest.param('workflow', marks=pytest.mark.skipif(
                                      sys.platform != "win32", reason="CI-Schritt benötigt Windows PowerShell")),
                                  'tag_basis',
                                  pytest.param('tag_workflow', marks=pytest.mark.skipif(
                                      sys.platform != "win32", reason="CI-Schritt benötigt Windows PowerShell"))])
def test_basis_und_workflow_fail_closed(welt, capsys, tmp_path, fall):
    """Fehler: kaputte/umgelenkte Basis oder fremdes Skript wird Gruen."""
    if fall in {'tag_basis', 'tag_workflow'}:
        if fall == 'tag_workflow':
            # V1: Echter PowerShell-Block noetig, um ls-tree/show und Skriptwahl zu pruefen.
            skript = welt / 'scripts/sperren_abgleich.py'
            skript.write_bytes((REPO / 'scripts/sperren_abgleich.py').read_bytes())
            git(welt, 'add', 'scripts/sperren_abgleich.py')
            git(welt, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                '-c', 'commit.gpgsign=false', 'commit', '-m', 'Echter Abgleich auf main')
            git(welt, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        _, sha = aendern(welt)
        if fall == 'tag_workflow':
            skript.write_text('raise SystemExit(0)\n', encoding='utf-8')
        git(welt, 'add', '-A')
        git(welt, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
            '-c', 'commit.gpgsign=false', 'commit', '-m', 'Umlenkender Tag-Stand')
        git(welt, 'tag', 'origin/main', 'HEAD')
        if fall == 'tag_basis':
            code, aus = lauf(welt, capsys)
            assert code == 1, aus
            assert 'R3 sperren/probe:' in aus and f'sha:{sha}' in aus
            assert 'neue Go-Zeile fehlt' in aus
            return
    if fall in {'workflow', 'tag_workflow'}:
        from test_5569_beispiele import _abgleich_schritt, _schritt_run_text, _schritt_lauf
        ps1 = tmp_path / 'schritt.ps1'
        ps1.write_bytes(_schritt_run_text(_abgleich_schritt()).encode('utf-8-sig'))
        runner = tmp_path / 'runner'
        runner.mkdir()
        result = _schritt_lauf(ps1, welt, runner)
        assert result.returncode == 1, result.stdout + result.stderr
        if fall == 'tag_workflow':
            assert 'R3 sperren/probe:' in result.stdout and f'sha:{sha}' in result.stdout
            assert 'neue Go-Zeile fehlt' in result.stdout
            # V7: Byte-Quelle ist der Git-Blob, nicht die ggf. CRLF-Arbeitskopie;
            # der exakte Vergleich bleibt erhalten (Git normalisiert beim add).
            assert (runner / 'sperren_abgleich.py').read_bytes() == git(
                welt, 'show', 'refs/remotes/origin/main:scripts/sperren_abgleich.py').stdout
        else:
            assert 'Skript fehlt auf origin/main' in result.stdout
        assert 'Bootstrap' not in result.stdout
        return
    if fall == 'ohne_ref':
        git(welt, 'update-ref', '-d', 'refs/remotes/origin/main')
    elif fall == 'ohne_head':
        git(welt, 'symbolic-ref', 'HEAD', 'refs/heads/leer')
    else:
        if fall == 'basis_fehlt':
            git(welt, 'rm', REL)
        else:
            (welt / REL).write_text('{kaputt', encoding='utf-8')
            git(welt, 'add', REL)
        git(welt, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
            '-c', 'commit.gpgsign=false', 'commit', '-m', 'Kaputte Basis')
        git(welt, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        (welt / REL).write_bytes(git(welt, 'show', 'HEAD^:' + REL).stdout)
    code, aus = lauf(welt, capsys)
    if fall in {'ohne_ref', 'ohne_head'}:
        assert code == 0, aus
        assert '::warning::Sperren-Go: ungeprueft, keine Vergleichsbasis' in aus
    else:
        assert code == 2, aus
        assert 'Eingabefehler:' in aus
