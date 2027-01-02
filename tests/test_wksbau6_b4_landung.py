"""Plan B'4.4/B'4.5, Tests 42-52, L1-L5/L9/L10, Ticket #4607.
Rueckverfolgung: BAUPLAN_SYS-KSBAU-01.md:781: Zwei getrennte Landungen.
Grenze: Fake-wm/git pruefen Reihenfolge, Rollen, Argumente und Landestand,
nicht das echte Zusammenspiel von GitHub/Mergify und zwei Klonen (B'4.6).
V4: abgenommene Beispiel-Welt; Nachbar-Tore ersetzt, Rollenrouting echt.
"""
from pathlib import Path

import pytest
from _wksbau6_b4_welt import Welt, NR, TICKET_REPO, SHA_PAPIER, _kern
import ticket_sitzung as ts

ECHTE_REIHE = ts._pruefreihe
ECHTES_UNCOMMITTET = ts._uncommittet


@pytest.mark.parametrize('ist_papier', [False, True])
def test_unbestimmtes_ergebnis_kein_neuer_landen_befehl(welt, monkeypatch, capsys, ist_papier):
    """Naechster: Test 50; neu: Write-Stopp ohne Kommentar, Marken oder Retry-Befehl."""
    w = welt(code='gelandet' if ist_papier else 'ungelandet')
    monkeypatch.setattr(ts, '_pr_landen_mit_vortest', lambda *a, **k:
                        w.wm.PrLandung('INDETERMINATE', 'Merge-Ausgang unklar', '77'))
    monkeypatch.setattr(ts, '_halt_labels', lambda *a, **k: pytest.fail('Write-Stopp verletzt'))
    rc, out, err = w.landen(capsys, papier=ist_papier)
    seite = 'papier' if ist_papier else 'code'
    assert rc == 3, out + err
    assert seite + '=UNBESTIMMT' in out.splitlines()[-1]
    assert 'Antrag zuerst' in err and 'pruefen' in err
    assert not any(z.strip().startswith('landen ') for z in out.splitlines())
    assert not w.kommentare


@pytest.mark.parametrize('daten', [
    {'state': state, **kopf}
    for state in ('OPEN', 'CLOSED')
    for kopf in ({}, {'headRefOid': None}, {'headRefOid': ''},
                 {'headRefOid': 'c0de' * 10})
] + [{'state': 'MERGED', 'headRefOid': 'a' * 40}])
def test_seitenstand_lesbarer_ungemergter_antrag_ist_leer(welt, monkeypatch, capsys, daten):
    """Naechster: unvollstaendige PR-Antwort; neu: lesbar ohne passenden Merge-Beleg.

    Runde 5/L3 ersetzt die strengere Runde 3: OPEN/CLOSED brauchen keinen Kopf;
    nur MERGED braucht headRefOid. Keine Abschwaechung der Unlesbarkeits-Pruefung.
    """
    w = welt(code='leer')
    monkeypatch.setattr(w.wm, '_gh_json', lambda *a: (daten, ''))
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 0, out + err
    assert out.splitlines()[-1] == 'Landestand: code=LEER papier=GELANDET (PR #88)'
    assert w.reihen == [w.papier]
    assert [l[0] for l in w.landungen] == [w.papier]
    assert not w.mutierende_git_aufrufe('code')
    assert len(w.kommentare) == 1 and out.splitlines()[-1] in w.kommentare[0]


@pytest.mark.parametrize('feld,wert', [
    ('state', None), ('state', ''), ('state', ' '), ('state', 'UNKNOWN'),
    ('headRefOid', None), ('headRefOid', ''), ('headRefOid', ' '),
])
def test_seitenstand_ungueltige_pr_werte_sind_unbekannt(welt, monkeypatch, capsys, feld, wert):
    """Naechster: unvollstaendige PR-Antwort; neu: vorhandene, aber unbrauchbare Werte."""
    w = welt(code='leer')
    daten = {'state': 'MERGED', 'headRefOid': 'c0de' * 10, 'number': 77}
    daten[feld] = wert
    monkeypatch.setattr(w.wm, '_gh_json', lambda *a: (daten, ''))
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 2, out + err
    assert 'code=UNBEKANNT' in out.splitlines()[-1]
    assert 'PR-Antwort ungueltig' in err
    assert not w.reihen and not w.landungen and not w.kommentare
    assert not w.mutierende_git_aufrufe('code') and not w.mutierende_git_aufrufe('papier')


@pytest.mark.parametrize('code,papier,ist_papier', [
    ('leer', 'leer', False), ('gelandet', 'ungelandet', False),
    ('ungelandet', 'leer', True), ('leer', 'leer', True),
])
def test_nur_pruefen_laeuft_formpruefung_auch_bei_leerer_seite(
        welt, monkeypatch, capsys, code, papier, ist_papier):
    """Naechster: Test 49; neu: Probelauf meldet Formmangel auch ohne Landungsbedarf.

    V4: Nachbar-Formtore ersetzt wie Welt; echtes Routing muss die Reihe ausfuehren.
    Runde 4: Nur der Beispiel-Vergleich darf im Papier-Ordner holen (B'4.2),
    die Code-Lesung bleibt lokal und muss das ausweisen.
    """
    w = welt(code=code, papier=papier)
    def reihe(*args, **kw):
        yield 'FORM-MANGEL: Uebergabe unvollstaendig'
        yield from w._reihe(*args, **kw)
    monkeypatch.setattr(ts, '_pruefreihe', reihe)
    rc = ts.cmd_landen(w.args(papier=ist_papier, nur_pruefen=True))
    erfasst = capsys.readouterr()
    assert rc == 2, erfasst.out + erfasst.err
    assert 'FORM-MANGEL: Uebergabe unvollstaendig' in erfasst.out
    assert w.reihen == [w.papier if ist_papier else w.code]
    assert not w.landungen and not w.kommentare
    assert not [a for a, cwd in w.git_calls
                if cwd == w.code and _kern(a) == ('fetch', 'origin')]
    assert 'Seite code: lokal, ungeholt' in erfasst.err
    assert not w.mutierende_git_aufrufe('code') and not w.mutierende_git_aufrufe('papier')
    assert erfasst.out.splitlines()[-1].startswith('Landestand: code=')


@pytest.mark.parametrize('code,papier,dirty,ist_papier,rc_erwartet', [
    ('ungelandet', 'ungelandet', (), True, 2),
    ('leer', 'ungelandet', (' M scripts/x.py',), True, 2),
    ('leer', 'leer', (), False, 2),
    ('leer', 'ungelandet', (), False, 0),
])
def test_abbruch_vor_wirkung_schreibt_keinen_ticket_kommentar(
        welt, capsys, code, papier, dirty, ist_papier, rc_erwartet):
    """Naechster: Test 48/49/52; neu: auch der Ticket-Kommentar ist eine Wirkung."""
    w = welt(code=code, papier=papier, code_dirty=dirty)
    rc, out, err = w.landen(capsys, papier=ist_papier)
    assert rc == rc_erwartet, out + err
    assert not w.landungen and not w.reihen
    assert w.kommentare == []


def test_blockierter_lauf_aendert_letzte_landung_nicht(welt, monkeypatch, capsys):
    """Naechster: Test 50; neu: echter Telemetrie-Leser behaelt Praxis-Bezugszeit."""
    import orca_ticket
    w = welt()
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    kommentare = [{'body': text, 'createdAt': '2026-12-17T06:00:00Z'}
                  for text in w.kommentare]
    vorher = orca_ticket._letzte_landung(kommentare, NR)
    assert vorher is not None
    assert 'Landestand: code=GELANDET (PR #77) papier=OFFEN' in kommentare[0]['body']
    monkeypatch.setattr(ts, '_issue_kommentar', lambda nr, text, **kw:
                        kommentare.append({'body': text, 'createdAt': '2026-12-17T07:00:00Z'}) or True)
    w.code_dirty = [' M scripts/x.py']
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 2, out + err
    assert orca_ticket._letzte_landung(kommentare, NR) == vorher
    # Runde 4 ersetzt Runde 2: ohne neue Landung gar kein Kommentar,
    # sonst zaehlen Herzschlag und Schliessen ihn als inhaltlichen Beitrag.
    w.code_dirty = []
    w.papier_ergebnis = 'BLOCKED'
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 2, out + err
    assert orca_ticket._letzte_landung(kommentare, NR) == vorher
    assert len(kommentare) == 1


@pytest.mark.parametrize('daten,erwartet', [
    ({}, 'UNBEKANNT'),
    ({'state': 'MERGED'}, 'UNBEKANNT'),
    ({'headRefOid': 'c0de' * 10}, 'UNBEKANNT'),
    ([], 'LEER'),
])
def test_seitenstand_unvollstaendige_pr_antwort_ist_unbekannt(
        welt, monkeypatch, capsys, daten, erwartet):
    """Naechster: Lesefehler-Test; neu: erfolgreiche, aber unvollstaendige PR-Antwort.

    Eine leere Liste bleibt der ausdrueckliche Beleg fuer keinen Antrag.
    Runde 5: headRefOid ist nur bei MERGED Pflicht; state bleibt immer Pflicht.
    """
    w = welt(code='leer')
    monkeypatch.setattr(w.wm, '_gh_json', lambda *a: (daten, ''))
    rc, out, err = w.landen(capsys, papier=True)
    if erwartet == 'UNBEKANNT':
        assert rc == 2, out + err
        assert out.splitlines()[-1].startswith('Landestand: code=UNBEKANNT ')
        assert 'PR-Antwort unvollstaendig' in err
        assert not w.kommentare and not w.reihen and not w.landungen
        assert not w.mutierende_git_aufrufe('code')
        assert not w.mutierende_git_aufrufe('papier')
    else:
        assert rc == 0, out + err
        assert out.splitlines()[-1] == 'Landestand: code=LEER papier=GELANDET (PR #88)'
        assert w.landungen[0][0] == w.papier


def test_seitenstand_holt_origin_vorher(welt, monkeypatch):
    """Naechster: Test 48; neu: jede Seite fetch vor Zaehlen, OFFEN ohne PR-Abfrage."""
    w = welt(code='ungelandet')
    for ordner in (w.code, w.papier):
        start = len(w.git_calls)
        assert ts._seitenstand(w.wm, ordner) == 'OFFEN'
        aufrufe = [(tuple(_kern(a)), cwd) for a, cwd in w.git_calls[start:]]
        assert aufrufe[:2] == [(('fetch', 'origin'), ordner),
                               (('rev-list', '--count', 'origin/main..HEAD'), ordner)]
    assert w.gh_calls == []
    original = ts.git
    def git(*args, **kw):
        if _kern(args) == ('fetch', 'origin'):
            from types import SimpleNamespace
            return SimpleNamespace(returncode=17, stdout='', stderr='origin nicht erreichbar')
        pytest.fail('Lesung nach gescheitertem fetch: %r' % (args,))
    monkeypatch.setattr(ts, 'git', git)
    with pytest.raises(ValueError, match='fetch origin.*17.*origin nicht erreichbar'):
        ts._seitenstand(w.wm, w.code)
    monkeypatch.setattr(ts, 'git', original)


@pytest.mark.parametrize('fehler', ['pr', 'fetch', 'papier_fehlt'])
@pytest.mark.parametrize('ist_papier', [False, True])
def test_landestand_zeile_auch_bei_lesefehler(welt, monkeypatch, capsys, fehler, ist_papier):
    """Naechster: Test 50; neu: frueher Lesefehler/fehlender Ordner hat Schlusszeile."""
    w = welt(code='leer')
    if fehler == 'pr':
        monkeypatch.setattr(w.wm, '_gh_json', lambda *a: (None, 'API nicht erreichbar'))
    elif fehler == 'fetch':
        original = ts.git
        def git(*args, **kw):
            if _kern(args) == ('fetch', 'origin'):
                from types import SimpleNamespace
                return SimpleNamespace(returncode=17, stdout='', stderr='origin nicht erreichbar')
            return original(*args, **kw)
        monkeypatch.setattr(ts, 'git', git)
    else:
        def papier_fehlt(o):
            raise SystemExit('Papier-Ordner fehlt: %s' % w.papier)
        monkeypatch.setattr(ts, 'papier_ordner_von', papier_fehlt)
    rc, out, err = w.landen(capsys, papier=ist_papier)
    assert rc == 2, out + err
    assert out.splitlines()[-1].startswith('Landestand: code=')
    assert 'papier=' in out.splitlines()[-1] and 'UNBEKANNT' in out.splitlines()[-1]
    assert {'pr': 'API nicht erreichbar', 'fetch': 'origin nicht erreichbar',
            'papier_fehlt': str(w.papier)}[fehler] in err
    assert not w.kommentare and not w.reihen and not w.landungen


@pytest.fixture
def welt(monkeypatch, tmp_path):
    n = []

    def bauen(**kw):
        n.append(1)
        return Welt(monkeypatch, tmp_path / str(len(n)), **kw)
    return bauen


def test_landeziel_rolle_nach_repo_des_ordners(welt, monkeypatch):
    """42 | naechster: Beispiel 6 | neu: Markenrangfolge, nicht Umweltschalter."""
    w = welt()
    werk = w.code.parent / 'hmdi' / NR
    monkeypatch.setattr(ts, '_werkstueck_pfad', lambda p, nr: werk)
    for schalter in ('ks-bau', 'kalter-stern'):
        monkeypatch.setenv('KS_TICKET_WEG', schalter)
        for projekt, papier, rolle, ordner in (
                (None, False, 'code', w.code), (None, True, 'papier', w.papier),
                ('hmdi', False, 'werkstueck', werk), ('hmdi', True, 'papier', w.papier),
                ('ks-bau', False, 'code', w.code), ('KS-Bau.', False, 'code', w.code),
                ('kalter-stern', False, 'code', w.code)):
            ziel = ts._landeziel(w.args(papier=papier), NR, w.code, {'projekt': projekt})
            assert (ziel.rolle, ziel.ordner, ziel.steuer) == (rolle, ordner, w.code)
    w.ks_bau = False
    assert ts._landeziel(w.args(), NR, w.code, {'projekt': None}).rolle == 'alt'


def test_code_lauf_antrag_in_ks_bau_mit_refs_auf_kalter_stern(welt, monkeypatch, capsys):
    """43 | naechster: Beispiel 1 | neu: Nachlauf-Hauptordner, Telemetrie-Link."""
    w = welt()
    nach = []
    monkeypatch.setattr(ts, '_nach_landen', lambda o, h, r: nach.append((o, h)) or 0)
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    assert [l[:2] for l in w.landungen] == [(w.code, 'KS-BAU-HAUPT')]
    assert w.landungen[0][2].startswith('Refs ' + TICKET_REPO + '#' + NR)
    assert nach == [(w.code, 'KS-BAU-HAUPT')]
    assert len(w.kommentare) == 1
    assert 'https://github.com/Hans-Henschel/ks-bau/pull/77' in w.kommentare[0]


def _echte_reihe(monkeypatch):
    """V4: echte Reihe, nur unabhaengige Nachbar-Tore ersetzt."""
    monkeypatch.setattr(ts, '_pruefreihe', ECHTE_REIHE)
    monkeypatch.setattr(ts, '_uebergabe_lesen', lambda o, *a: ('uebergabe', None))
    monkeypatch.setattr(ts, '_gitleaks_pruefen', lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, '_offene_marken_maengel', lambda *a: [])
    monkeypatch.setattr(ts, '_landen_vermerke', lambda *a, **k: None)
    monkeypatch.setattr(ts, '_papiere_form', lambda *a: iter(()))
    monkeypatch.setattr(ts, '_abschluss_baustein',
                        lambda nr, stand, zweig: stand.update(abschluss_baustein='x'))


def test_code_lauf_hat_rot_tor_und_keine_papier_teile(welt, monkeypatch, capsys):
    """44 | naechster: test_rot_tor.py | neu: Code-Rolle mit echter Fremd-Reihe."""
    w = welt()
    _echte_reihe(monkeypatch)
    tore, tests = [], []
    import rot_tor
    monkeypatch.setattr(rot_tor, 'rot_tor_pruefen', lambda o, *a: (tore.append(o) or 0, 'ok'))
    monkeypatch.setattr(ts, '_fremd_tests', lambda o: tests.append(o))
    for name in ('_papiere_form', '_papiere_landen', '_ersatz_landen', '_zustand_landen'):
        monkeypatch.setattr(ts, name, lambda *a, **k: pytest.fail('Papier-Teil im Code-Lauf'))
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    assert tore == [w.code] and tests == [w.code]


@pytest.mark.parametrize('projekt', ['ks-bau', 'KS-Bau'])
def test_fremd_orte_werkzeug_projekt_gibt_ticket_ordner(welt, projekt):
    """45 | naechster: Fremd-Landungen | neu: kein Werkstueckpfad fuer ks-bau."""
    w = welt()
    assert ts._fremd_orte(w.args(), NR, projekt, w.code) == (w.code, w.code)


def test_alt_ticket_landen_unveraendert(welt, monkeypatch, capsys):
    """46 | naechster: Beispiel 6 | neu: keine neue Papier-Aufloesung im Routing."""
    w = welt(ks_bau=False)
    for name in ('papier_ordner_von', '_fremd_orte', '_nach_landen'):
        monkeypatch.setattr(ts, name, lambda *a, **k: pytest.fail('Alt-Weg veraendert'))
    # B'4.2 erlaubt dem Beispielvergleich die Selbst-Aufloesung; hier nur Routing.
    def reihe(*a, **k):
        a[5].update(konflikt=False, zaehler=0, uebergabe='uebergabe', abschluss_baustein='x')
        yield ts.FORM_ENDE
    monkeypatch.setattr(ts, '_pruefreihe', reihe)
    rc, out, err = w.landen(capsys)
    assert rc == 0, out + err
    assert [l[:2] for l in w.landungen] == [(w.code, 'KALTER-STERN-HAUPT')]
    assert 'Landestand' not in out + err


def test_papier_lauf_ordner_steuer_und_antrag_in_kalter_stern(welt, monkeypatch, capsys):
    """47 | naechster: Beispiel 3 | neu: Steuerort, Papier-Teile, Beispiel-Testwurzel."""
    w = welt(code='gelandet')
    _echte_reihe(monkeypatch)
    uebergaben, teile = [], []
    monkeypatch.setattr(ts, '_uebergabe_lesen', lambda o, *a: (uebergaben.append(o) or 'uebergabe', None))
    monkeypatch.setattr(ts, '_papiere_form', lambda o, *a: teile.append(('form', o)) or iter(()))
    monkeypatch.setattr(ts, '_papiere_landen', lambda o, *a: teile.append(('umzug', o)))
    monkeypatch.setattr(ts, '_ersatz_landen', lambda o, *a, **k: teile.append(('ersatz', o)) or [])
    monkeypatch.setattr(ts, '_zustand_landen', lambda o, *a: teile.append(('zustand', o)) or [])
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 0, out + err
    assert uebergaben == [w.code]
    assert [l[:2] for l in w.landungen] == [(w.papier, 'KALTER-STERN-HAUPT')]
    assert set(teile) == {(name, w.papier) for name in ('form', 'umzug', 'ersatz', 'zustand')}
    assert Path(w.vergleiche[0]['kw']['test_ordner']) == w.code
    args = w.args(papier=True)
    args.beispiele_hans_go = 'Hans 2026-12-17'
    assert ts.cmd_landen(args) == 2


def test_papier_lauf_vor_code_lauf_bricht_ab_vor_jeder_wirkung(welt, capsys):
    """48 | naechster: Beispiel 2 | neu: kein fetch, beide erlaubten Code-Lagen."""
    for code in ('ungelandet', 'gelandet', 'leer'):
        w = welt(code=code)
        rc, out, err = w.landen(capsys, papier=True)
        if code == 'ungelandet':
            assert rc == 2 and 'zuerst' in out + err and 'landen ' + NR in out + err
            assert not w.landungen and not w.reihen
            # L3/Audit: lesendes fetch ist erlaubt; Rebase/Push bleiben verboten.
            assert not [a for a, _ in w.git_calls if _kern(a)[0] in ('rebase', 'push')]
        else:
            assert rc == 0, out + err
            assert w.landungen[0][0] == w.papier


@pytest.mark.parametrize('papier, erwartet', [('ungelandet', 0), ('leer', 2), ('gelandet', 0)])
def test_leere_seite_endet_ohne_antrag_exit_null_nur_wenn_andere_seite_arbeit_hat(welt, monkeypatch, capsys, papier, erwartet):
    """49 | naechster: Beispiel 4 | neu: andere Seite schon gelandet zaehlt auch."""
    w = welt(code='leer', papier=papier)
    if papier == 'gelandet':
        original = w.wm._gh_json
        def gh(args, cwd):
            if Path(cwd) == w.papier:
                return {'number': 88, 'state': 'MERGED', 'headRefOid': SHA_PAPIER}, ''
            return original(args, cwd)
        monkeypatch.setattr(w.wm, '_gh_json', gh)
    rc, out, err = w.landen(capsys)
    assert rc == erwartet, out + err
    assert not w.landungen and not w.reihen
    assert ('Seite code: nichts zu landen (LEER)' if erwartet == 0 else 'nichts zu landen - Zweig') in out + err


def test_landestand_zeile_nennt_beide_seiten_und_offene_seite_laut(welt, capsys):
    """50 | naechster: Beispiele 1/3 | neu: Konflikt ohne weiteren Kommentar (Runde 4)."""
    w = welt()
    rc, out, err = w.landen(capsys)
    assert rc == 0 and 'zweite Seite offen' in err
    assert 'landen ' + NR + ' --papier' in out.splitlines()[-2]
    assert out.splitlines()[-1] == 'Landestand: code=GELANDET (PR #77) papier=OFFEN'
    assert len(w.kommentare) == 1 and out.splitlines()[-1] in w.kommentare[0]
    rc, out, err = w.landen(capsys)
    assert rc == 0 and len(w.landungen) == 1  # Wiederholung legt keinen neuen Antrag an.
    assert out.splitlines()[-1] == 'Landestand: code=GELANDET papier=OFFEN'
    w.papier_ergebnis = 'BLOCKED'
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 2 and out.splitlines()[-1] == 'Landestand: code=GELANDET papier=OFFEN'
    # Router Runde 4 ersetzt Runde 2: kein Kommentar ohne Landung; der
    # Code-Kommentar belegt bereits papier=OFFEN (keine Abschwaechung, neuer Vertrag).
    assert len(w.kommentare) == 1
    assert 'Seite code' in w.kommentare[0]
    assert 'Landestand: code=GELANDET (PR #77) papier=OFFEN' in w.kommentare[0]


@pytest.mark.parametrize('code,papier,ist_papier,anzahl', [
    ('ungelandet', 'ungelandet', False, 0), ('gelandet', 'ungelandet', True, 1),
    ('leer', 'ungelandet', True, 1), ('ungelandet', 'leer', False, 1)])
def test_letzte_seite_nimmt_marken_ab_und_board(welt, monkeypatch, capsys, code, papier, ist_papier, anzahl):
    """51 | naechster: Praxis-/Aktivierungstests | neu: letzte Seite entscheidet."""
    w = welt(code=code, papier=papier)
    original = ts._ticket_lage
    def lage(wm, o, nr, stand):
        original(wm, o, nr, stand)
        stand['aktivierung'] = True
        return True, 0
    monkeypatch.setattr(ts, '_ticket_lage', lage)
    marken, board, praxis = [], [], []
    def praxis_lauf(o, nr, art):
        # Der Praxis-Beleg muss juenger als die Telemetrie sein (_letzte_landung).
        assert len(w.kommentare) == 1 and 'Landestand:' in w.kommentare[0]
        praxis.append(o)
    monkeypatch.setattr(ts, '_praxis_nach_landung', praxis_lauf)
    monkeypatch.setattr(ts, '_aktivierung_abnehmen', lambda nr: marken.append(nr))
    monkeypatch.setattr(ts, '_board_abgleich', lambda: board.append(True))
    rc, out, err = w.landen(capsys, papier=ist_papier)
    assert rc == 0, out + err
    assert len(marken) == len(board) == anzahl
    assert praxis == [w.code]  # Praxis benutzt immer den Steuer-Ordner mit den Skripten.


def test_papier_lauf_bricht_bei_uncommittet_im_code_ordner_ab(welt, monkeypatch, capsys):
    """52 | naechster: Beispiel 2 dirty | neu: neue UND getrackte Datei, vor fetch."""
    w = welt(code='leer', code_dirty=[' M scripts/x.py', '?? tests/test_neu.py'])
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 2 and 'scripts/x.py' in out + err and 'tests/test_neu.py' in out + err
    assert 'committ' in out + err and 'landen ' + NR in out + err
    assert not w.reihen and not w.landungen
    # L3/Audit: fetch aktualisiert nur origin, keine Landungswirkung.
    assert not [a for a, _ in w.git_calls if _kern(a)[0] in ('rebase', 'push')]
    rc, out, err = w.landen(capsys)
    assert rc == 2 and 'scripts/x.py' in out + err and 'tests/test_neu.py' in out + err
    original_git = ts.git
    def git(*args, **kw):
        if 'status' in args:
            from types import SimpleNamespace
            return SimpleNamespace(stdout='?? Uebergabe.md\n', stderr='', returncode=0)
        return original_git(*args, **kw)
    monkeypatch.setattr(ts, 'git', git)
    monkeypatch.setattr(ts, '_uncommittet', ECHTES_UNCOMMITTET)
    rc, out, err = w.landen(capsys, papier=True)
    assert rc == 0, out + err
