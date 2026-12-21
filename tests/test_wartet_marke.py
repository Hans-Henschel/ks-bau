"""Tests wartet_marke.py (Ticket #1083): Lesung der juengsten Zeile, Abgleich mit gh-Attrappe, Testsperre,
Aufruf aus `ticket_sitzung._board_abgleich`, Form des Workflows. Kein Netz."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import wartet_marke as wm  # noqa: E402

M = "wartet-auf-hans"


def _k(*texte):
    return [{"body": t} for t in texte]


def _t(nr, body="", comments=(), labels=(), state="OPEN"):
    return {"number": nr, "title": "T%d" % nr, "state": state, "body": body,
            "comments": _k(*comments), "labels": [{"name": n} for n in labels]}


# --- Lesung -----------------------------------------------------------------------------------------

def test_ueberschrift_mit_zusatz_wird_gelesen():           # #831-Fall
    body = "## Ziel\nx\n\n## Wartet auf Hans (sechs Fragen)\n1. Frage A\n2. Frage B\n\n## Rest\ny\n"
    assert wm.wartet_zeile(body, []) == ("offen", wm.ORT_ABSCHNITT, "1. Frage A")


def test_juengste_zeile_im_vorletzten_kommentar():          # #1032-Fall
    k = _k("Wartet auf Hans: alt", "Wartet auf Hans: Start #1034 auf Dein Wort", "Stand: Bau laeuft")
    assert wm.wartet_zeile("", k) == ("offen", wm.ORT_KOMMENTAR, "Start #1034 auf Dein Wort")


def test_nichts_im_juengsten_kommentar_schlaegt_aelteren_offenen():
    k = _k("Wartet auf Hans: Go fuer A?", "Wartet auf Hans: Nichts.")
    assert wm.wartet_zeile("## Wartet auf Hans\nFrage\n", k)[0] == "nichts"


def test_erste_zeile_im_kommentar_gewinnt():
    k = _k("Kopf\nWartet auf Hans: erste\nWartet auf Hans: zweite")
    assert wm.wartet_zeile("", k)[2] == "erste"


@pytest.mark.parametrize("zeile,zustand,inhalt", [
    ("**Wartet auf Hans:** Go fuer B?", "offen", "Go fuer B?"),
    ("**Wartet auf Hans**: Nichts", "nichts", "Nichts"),
    ("**Wartet auf Hans: Nichts.**", "nichts", "Nichts."),
    ("  wartet auf hans: nichts mehr", "nichts", "nichts mehr"),
])
def test_fette_und_kleine_zeile(zeile, zustand, inhalt):
    assert wm.wartet_zeile("", _k(zeile)) == (zustand, wm.ORT_KOMMENTAR, inhalt)


def test_html_kommentar_und_trenner_zaehlen_nicht():
    body = "## Wartet auf Hans\n<!-- Vorlage: Frage hier -->\n\n---\nFusszeile\n"
    assert wm.wartet_zeile(body, []) == (None, None, None)
    body = "## Wartet auf Hans\n<!-- Vorlage -->\nNichts\n"
    assert wm.wartet_zeile(body, [])[0] == "nichts"


@pytest.mark.parametrize("kommentar", ["Wartet auf Hans:", "**Wartet auf Hans:**", "Wartet auf Hans:\nFrage?",
                                       "Wartet auf Hans:\n\nStand: fertig"])
def test_leere_zeile_ist_keine_zeile_und_folgezeile_zaehlt_nicht(kommentar):
    assert wm.wartet_zeile("", _k(kommentar)) == (None, None, None)
    # aeltere echte Zeile bleibt die juengste, die leere setzt nichts
    assert wm.wartet_zeile("", _k("Wartet auf Hans: Nichts", kommentar))[0] == "nichts"


def test_leere_zeile_setzt_keine_marke(wartet_marke_frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans:\n\nStand: fertig"])])
    erg = wm.abgleichen(gh)
    assert gh.edits == [] and erg.gesetzt == []


def test_keine_zeile():
    assert wm.wartet_zeile("## Ziel\nx\n", _k("Stand: fertig", None)) == (None, None, None)
    assert wm.wartet_zeile(None, None) == (None, None, None)


def test_tiefere_ueberschrift_ist_kein_abschnitt():
    assert wm.wartet_zeile("### Wartet auf Hans\nFrage\n", [])[0] is None


def test_widerspruch_abschnitt_offen_kommentar_nichts():
    body = "## Wartet auf Hans\nFrage A\n"
    assert wm.widerspruch(body, _k("Wartet auf Hans: Nichts"))
    assert not wm.widerspruch(body, _k("Wartet auf Hans: Frage B"))
    assert not wm.widerspruch(body, [])
    assert not wm.widerspruch("## Wartet auf Hans\nNichts\n", _k("Wartet auf Hans: Nichts"))


def test_w2_r1_alle_gruende_und_erledigungen_alt_nach_neu():
    body = "## Wartet auf Hans\n[aus-text] Alte Frage\n<!-- [versteckt] Vorlage -->\n---\n[fuss] nie lesen"
    k = _k("Wartet auf Hans: [a] Frage A\nWartet auf Hans: [b] Frage B\nErledigt: aus-text, a",
           "Erledigt: b\nWieder offen: a",
           "Nur ein fremder Kommentar")
    assert wm.offene_gruende(body, k) == [("a", wm.ORT_KOMMENTAR, "Frage A")]


def test_w2_r2_stand_kommentar_gewinnt_gegen_ticket_text():
    body = "## Wartet auf Hans\nAlte Stand-Frage\n"
    k = _k("Wartet auf Hans: Nichts", "Fremder Kommentar")
    assert wm.offene_gruende(body, k) == []
    assert wm.wartet_zeile(body, k) == ("nichts", wm.ORT_KOMMENTAR, "Nichts")
    assert wm.widerspruch(body, k)  # weiterhin Hinweis, kein eigener Halt


def test_w2_r2_stand_text_ohne_kommentar_stand_bleibt():
    assert wm.offene_gruende("## Wartet auf Hans\nText-Frage", _k("Nur ein Hinweis")) == [
        (None, wm.ORT_ABSCHNITT, "Text-Frage")]


def test_w2_r3_nichts_erledigt_nie_benannte_gruende():
    k = _k("Wartet auf Hans: [a] Frage A", "Wartet auf Hans: [b] Frage B",
           "## Stand\nWartet auf Hans: Nichts\nErledigt: a", "Fremd")
    assert wm.offene_gruende("", k) == [("b", wm.ORT_KOMMENTAR, "Frage B")]
    assert wm.wartet_zeile("", k) == ("offen", wm.ORT_KOMMENTAR, "Frage B")


def test_w2_r3_wieder_offen_und_erneute_erledigung():
    k = _k("Wartet auf Hans: [a] Frage A", "## Stand\nWartet auf Hans: Nichts\nErledigt: a",
           "## Stand\nWartet auf Hans: Nichts\nWieder offen: a")
    assert [g[0] for g in wm.offene_gruende("", k)] == ["a"]
    k += _k("## Stand\nWartet auf Hans: Nichts\nErledigt: a")
    assert wm.offene_gruende("", k) == []
    k += _k("Wartet auf Hans: [a] Frage A nochmals zitiert")
    assert wm.offene_gruende("", k) == []  # nur Wieder offen oeffnet, kein Zitat


@pytest.mark.parametrize("stempel", ["lauf-1", "2026-11-30T12:30:00Z"])
def test_w2_r3a_alt_halt_ueberlebt_auch_aelteres_nichts(stempel):
    halt = "Graph-Abbruch %s: Stopp (5) — Hans entscheidet" % stempel
    body = "## Wartet auf Hans\nNichts\n" + halt
    k = _k("Wartet auf Hans: Nichts")
    assert wm.offene_gruende(body, k) == [("halt-" + stempel, wm.ORT_ABSCHNITT, halt)]
    k += _k("## Stand\nErledigt: halt-%s\nWartet auf Hans: Nichts" % stempel)
    assert wm.offene_gruende(body, k) == []
    assert body.endswith(halt)  # Leser schreibt den Text nie um


def test_w2_r4_nur_benannter_kommentargrund_setzt_marke(frei):
    k = "Wartet auf Hans: [a] Frage A"
    assert wm.wartet_zeile("", _k(k)) == ("offen", wm.ORT_KOMMENTAR, "Frage A")
    gh = Gh(liste=[_t(1, comments=[k])])
    assert wm.abgleichen(gh).gesetzt == [(1, "Frage A")]
    assert gh.edits == [("1", "--add-label", M)]


def test_w2_r4_nirgends_zeile_ist_none_nicht_leere_liste():
    assert wm.offene_gruende(None, _k("Keine Zeile")) is None
    assert wm.offene_gruende(None, _k("Wartet auf Hans: Nichts")) == []


def test_w2_r5_aktivierung_bleibt_beim_abgleich_nicht_im_leser(frei):
    import ticket_sitzung as ts
    k = _k("Wartet auf Hans: Nichts")
    assert wm.offene_gruende("", k) == [] and ts._wartet_fund("", k) is None
    gh = Gh(liste=[_t(1, comments=[k[0]["body"]], labels=[M, "grund:aktivierung"])])
    assert wm.abgleichen(gh).entfernt == [] and gh.edits == []


def test_w2_r6_grenzen_unveraendert():
    assert (wm.KOMMENTAR_GRENZE, wm.LISTE_GRENZE, wm.GH_ZEITLIMIT) == (100, 1000, 60)


@pytest.mark.parametrize("body,k", [(42, []), ("", "kein Array"), ("", ["kein Objekt"]),
                                    ("", [{"body": 42}])])
def test_w2_unlesbare_eingabe_nie_durchlass(body, k):
    with pytest.raises(ValueError):
        wm.offene_gruende(body, k)
    with pytest.raises(ValueError):
        wm.wartet_zeile(body, k)


@pytest.mark.parametrize("body,k", [
    ("## Wartet auf Hans\nFrage", _k("Wartet auf Hans: Nichts", "Fremd")),
    ("", _k("Wartet auf Hans: Frage", "Fremd")),
    ("## Wartet auf Hans\nGraph-Abbruch lauf: Stopp (5) — Frage", _k("Wartet auf Hans: Nichts")),
    ("", _k("Wartet auf Hans: [a] Frage", "Wartet auf Hans: Nichts")),
    ("", _k("Wartet auf Hans: [a] Frage", "Erledigt: a\nWartet auf Hans: Nichts")),
])
def test_w2_leser_urteilen_gleich(body, k):
    import ticket_sitzung as ts
    assert bool(ts._wartet_fund(body, k)) == (wm.wartet_zeile(body, k)[0] == wm.OFFEN)


@pytest.mark.parametrize("zustand,hat,erwartet", [
    ("offen", False, "setzen"), ("offen", True, None),
    ("nichts", True, "entfernen"), ("nichts", False, None),
    (None, True, None), (None, False, None),
])
def test_soll(zustand, hat, erwartet):
    assert wm.soll(zustand, hat) == erwartet


# --- Abgleich mit gh-Attrappe -----------------------------------------------------------------------

class Gh:
    def __init__(self, liste=None, tickets=None, ausfall=()):
        self.liste = liste or []
        self.tickets = {str(t['number']): t for t in self.liste if isinstance(t, dict) and 'number' in t}
        self.tickets.update(tickets or {})
        self.ausfall = set(ausfall)
        self.aufrufe = []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ('api', 'graphql'):
            assert '--paginate' in args and '--slurp' in args
            query = args[-1]
            assert 'issues(first: 20,' in query and 'comments(last: 100)' in query
            return json.dumps(_seiten(self.liste, self.tickets))
        if args[:2] == ("issue", "view"):
            return json.dumps(self.tickets[args[2]])
        if args[:2] == ("issue", "edit"):
            if args[2] in self.ausfall:
                sys.exit("ABBRUCH: `gh issue edit` fehlgeschlagen: Netz weg")
            return ""
        raise AssertionError(args)

    @property
    def edits(self):
        return [a[2:] for a in self.aufrufe if a[:2] == ("issue", "edit")]


def _seiten(liste, tickets=None):
    nodes = []
    for t in liste:
        labels = t.get('labels')
        voll = (tickets or {}).get(str(t['number']), t).get('comments', [])
        nodes.append(dict(t, labels={'totalCount': len(labels), 'nodes': labels}
                          if isinstance(labels, list) else labels,
                          comments={'totalCount': len(voll), 'nodes': voll[-wm.KOMMENTAR_GRENZE:]}))
    return [{'data': {'repository': {'issues': {'totalCount': len(nodes),
        'pageInfo': {'hasNextPage': False, 'endCursor': None}, 'nodes': nodes}}}}]


@pytest.fixture
def frei(wartet_marke_frei):
    return None


def test_abgleich_setzt_entfernt_und_laesst_marke_ohne_zeile(frei):
    gh = Gh(liste=[
        _t(1, comments=["Wartet auf Hans: Go?"]),
        _t(2, comments=["Wartet auf Hans: Nichts"], labels=[M]),
        _t(3, labels=[M]),                                     # Marke ohne Zeile: bleibt
        _t(4, comments=["Wartet auf Hans: Go?"], labels=[M]),  # schon richtig
        _t(5),
    ])
    erg = wm.abgleichen(gh)
    assert gh.edits == [("1", "--add-label", M), ("2", "--remove-label", M)]
    assert erg.gesetzt == [(1, "Go?")] and erg.entfernt == [(2, "Nichts")] and erg.ohne_zeile == [3]
    assert erg.gelesen == 5 and erg.ok
    zeilen = wm.meldungen(erg)
    assert any(z.startswith("WARNUNG: #3: Marke ohne Zeile") for z in zeilen)
    assert gh.aufrufe[0][:2] == ('api', 'graphql')


def test_grenze_1000_bricht_ohne_aenderung_ab(frei):
    gh = Gh(liste=[_t(i, comments=["Wartet auf Hans: x"]) for i in range(wm.LISTE_GRENZE)])
    with pytest.raises(ValueError, match="LISTE_GRENZE"):
        wm.abgleichen(gh)
    assert gh.edits == []


def test_nur_zeigen_aendert_nichts(frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"]), _t(2, comments=["Wartet auf Hans: Nichts"], labels=[M])])
    erg = wm.abgleichen(gh, nur_zeigen=True)
    assert gh.edits == [] and len(erg.gesetzt) == 1 and len(erg.entfernt) == 1
    assert "zu setzen" in wm.meldungen(erg)[0]


def test_fehlschlag_beim_setzen_stoppt_die_anderen_nicht(frei):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: a"]), _t(2, comments=["Wartet auf Hans: b"])], ausfall={"1"})
    erg = wm.abgleichen(gh)
    assert [e[0] for e in gh.edits] == ["1", "2"] and erg.gesetzt == [(2, "b")]
    assert not erg.ok and erg.fehler[0][0] == 1 and "Netz weg" in erg.fehler[0][1]


def test_einzelticket_und_geschlossenes_ticket(frei):
    gh = Gh(tickets={"7": _t(7, comments=["Wartet auf Hans: Go?"]),
                     "8": _t(8, comments=["Wartet auf Hans: Go?"], state="CLOSED")})
    assert wm.abgleichen(gh, nr=7).gesetzt == [(7, "Go?")]
    erg = wm.abgleichen(gh, nr=8)
    assert erg.gesetzt == [] and gh.edits == [("7", "--add-label", M)]
    assert all(a[:2] != ("issue", "list") for a in gh.aufrufe)


def test_viele_kommentare_werden_einzeln_nachgelesen(frei):
    kurz = _t(9)
    voll = _t(9, comments=["x"] * 276 + ["Wartet auf Hans: spaet"])
    gh = Gh(liste=[kurz], tickets={"9": voll})
    assert wm.abgleichen(gh).gesetzt == [(9, "spaet")]
    assert [a[2] for a in gh.aufrufe if a[:2] == ('issue', 'view')] == ['9']


@pytest.mark.parametrize('fall', ['exit', 'anderes_ticket', 'kommentare_fehlen', 'state_fehlt'])
def test_gemeinsamer_leser_sammelt_ansichtsfehler_und_liest_seriell_weiter(fall):
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        if args[:2] == ('api', 'graphql'):
            return json.dumps(_seiten([_t(1, comments=['x'] * 101), _t(2, comments=['x'] * 101)]))
        assert args[:2] == ('issue', 'view')
        if args[2] == '1':
            if fall == 'exit':
                raise SystemExit('Ansicht ausgefallen')
            t = _t(3 if fall == 'anderes_ticket' else 1)
            if fall == 'kommentare_fehlen':
                del t['comments']
            elif fall == 'state_fehlt':
                del t['state']
            return json.dumps(t)
        return json.dumps(_t(2, comments=['Wartet auf Hans: Frage?']))
    tickets, fehler = wm.tickets_lesen(gh)
    assert [t['number'] for t in tickets] == [2]
    assert len(fehler) == 1 and fehler[0][0] == 1
    assert [a[2] for a in aufrufe[1:]] == ['1', '2']


@pytest.mark.parametrize('anzahl', [0, 100, 101, 276])
def test_e214_nur_ueber_100_nachlesen_auch_alte_wartet_zeile_erhalten(anzahl):
    kommentare = ['Wartet auf Hans: alte Frage?'] + ['Stand: läuft'] * max(0, anzahl - 1) if anzahl else []
    gh = Gh(liste=[_t(7, comments=kommentare)])
    tickets, fehler = wm.tickets_lesen(gh)
    assert not fehler and len(tickets[0]['comments']) == anzahl
    assert [a[2] for a in gh.aufrufe if a[:2] == ('issue', 'view')] == (['7'] if anzahl > 100 else [])
    if anzahl:
        assert wm.wartet_zeile(tickets[0]['body'], tickets[0]['comments'])[2] == 'alte Frage?'


@pytest.mark.parametrize('fall', ['fehlt', 'doppelt', 'offene_seite', 'graphql', 'gesamt_geaendert'])
def test_e214_unvollstaendige_seiten_laut_vor_abgleich(frei, fall):
    seiten = _seiten([_t(1), _t(2)])
    c = seiten[0]['data']['repository']['issues']
    if fall == 'fehlt':
        c['nodes'].pop()
    elif fall == 'doppelt':
        c['nodes'][1] = c['nodes'][0]
    elif fall == 'offene_seite':
        c['pageInfo'] = {'hasNextPage': True, 'endCursor': 'weiter'}
    elif fall == 'graphql':
        seiten[0]['errors'] = [{'message': 'Ausfall'}]
    else:
        c['pageInfo'] = {'hasNextPage': True, 'endCursor': 'weiter'}
        zweite = _seiten([_t(3)])
        seiten.extend(zweite)
    aufrufe = []
    def gh(*args):
        aufrufe.append(args)
        assert args[:2] == ('api', 'graphql')
        return json.dumps(seiten)
    with pytest.raises(ValueError, match='E214'):
        wm.abgleichen(gh)
    assert len(aufrufe) == 1


def test_e214_mehrere_seiten_und_label_ueberlauf_laut():
    seiten = _seiten([_t(1, labels=['x'] * 51)]) + _seiten([_t(2)])
    for i, s in enumerate(seiten):
        c = s['data']['repository']['issues']
        c['totalCount'] = 2
        c['pageInfo'] = {'hasNextPage': i == 0, 'endCursor': 'weiter' if i == 0 else None}
    tickets, fehler = wm.tickets_lesen(lambda *args: json.dumps(seiten))
    assert [t['number'] for t in tickets] == [2]
    assert len(fehler) == 1 and fehler[0][0] == 1 and 'Grenze 50' in fehler[0][1]


def test_cli_repo_fuer_graphql_ueber_umgebung_und_view_ueber_flag(monkeypatch):
    aufrufe = []
    def run(args, **kwargs):
        aufrufe.append((args, kwargs))
        return wm.subprocess.CompletedProcess(args, 0, stdout='[]')
    monkeypatch.setattr(wm.subprocess, 'run', run)
    gh = wm._gh_cli('beispiel/repo')
    gh('api', 'graphql')
    gh('issue', 'view', '7')
    assert '--repo' not in aufrufe[0][0]
    assert aufrufe[0][1]['env']['GH_REPO'] == 'beispiel/repo'
    assert aufrufe[1][0][-2:] == ['--repo', 'beispiel/repo']


def test_gh_cli_fehler_ohne_ausgabe_nennt_exit_code(monkeypatch):
    def run(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='', stderr='')
    monkeypatch.setattr(wm.subprocess, 'run', run)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Exit 1, keine Ausgabe')
    def run_mit_text(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='', stderr='Netz weg ')
    monkeypatch.setattr(wm.subprocess, 'run', run_mit_text)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Netz weg')
    # #5140 Audit: leeres stderr (nur Zeilenumbruch) darf eine Ursache in stdout nicht verdecken
    def run_stdout(args, **kwargs):
        return wm.subprocess.CompletedProcess(args, 1, stdout='Ursache im stdout', stderr='\n')
    monkeypatch.setattr(wm.subprocess, 'run', run_stdout)
    with pytest.raises(SystemExit) as exc:
        wm._gh_cli('beispiel/repo')('api', 'graphql')
    assert str(exc.value.code).endswith('fehlgeschlagen: Ursache im stdout')


def test_widerspruch_wird_gemeldet(frei):
    gh = Gh(liste=[_t(1, body="## Wartet auf Hans\nFrage\n", comments=["Wartet auf Hans: Nichts"], labels=[M])])
    erg = wm.abgleichen(gh)
    assert erg.widersprueche == [1] and erg.entfernt == [(1, "Nichts")]
    assert any("Abschnitt offen, juengster Kommentar Nichts" in z for z in wm.meldungen(erg))


@pytest.mark.parametrize("antwort", ["kein json", "{}"])
def test_unbrauchbare_liste_ist_valueerror(frei, antwort):
    with pytest.raises(ValueError):
        wm.abgleichen(lambda *a: antwort)


def test_unlesbares_einzelticket_in_der_liste_ist_fehler(frei):
    gh = Gh(liste=[{"number": 1, "labels": "kaputt"}, _t(2, comments=["Wartet auf Hans: b"])])
    erg = wm.abgleichen(gh)
    assert erg.fehler and erg.fehler[0][0] == 1 and erg.gesetzt == [(2, "b")]


def test_cli_exit_codes(frei, monkeypatch, capsys):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"])])
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: gh)
    assert wm.main(["--nur-zeigen"]) == 0 and gh.edits == []
    assert "Nur gezeigt" in capsys.readouterr().out
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: (lambda *a: sys.exit("ABBRUCH: Netz weg")))
    assert wm.main([]) == 1
    assert "Netz weg" in capsys.readouterr().err


def test_soll_aktivierung():
    assert wm.soll("nichts", True, True) is None
    assert wm.soll("offen", False, True) == "setzen"
    assert wm.soll("nichts", True, False) == "entfernen"


@pytest.mark.parametrize("grund", ["grund:aktivierung", "Grund:Aktivierung"])
def test_aktivierung_behaelt_marke_bei_nichts(frei, grund):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Nichts"], labels=[M, grund])])
    erg = wm.abgleichen(gh)
    assert gh.edits == [] and erg.entfernt == [] and erg.ohne_zeile == []


@pytest.mark.parametrize("grund", ["grund:aktivierung", "Grund:Aktivierung"])
def test_aktivierung_ohne_zeile_wird_nicht_gemeldet(frei, grund):
    gh = Gh(liste=[_t(2, labels=[M, grund])])
    erg = wm.abgleichen(gh)
    assert erg.ohne_zeile == []
    assert not any("Marke ohne Zeile" in z for z in wm.meldungen(erg))
    gh = Gh(liste=[_t(3, labels=[M])])
    assert wm.abgleichen(gh).ohne_zeile == [3]


def test_ohne_aktivierung_wird_marke_bei_nichts_entfernt(frei):
    gh = Gh(liste=[_t(4, comments=["Wartet auf Hans: Nichts"], labels=[M])])
    wm.abgleichen(gh)
    assert gh.edits == [("4", "--remove-label", M)]


def test_aktivierung_setzt_fehlende_marke_bei_offener_zeile(frei):
    gh = Gh(liste=[_t(5, comments=["Wartet auf Hans: Go?"], labels=["grund:aktivierung"])])
    wm.abgleichen(gh)
    assert gh.edits == [("5", "--add-label", M)]


def test_aktivierung_einzelabruf_behaelt_marke(frei):
    gh = Gh(tickets={"6": _t(6, comments=["Wartet auf Hans: Nichts"], labels=[M, "grund:aktivierung"])})
    wm.abgleichen(gh, nr=6)
    assert gh.edits == []


def test_aktivierung_mit_zweitem_grund_greift_nicht(frei):
    gh = Gh(liste=[_t(7, comments=["Wartet auf Hans: Nichts"], labels=[M, "grund:aktivierung", "grund:ziel"])])
    wm.abgleichen(gh)
    assert gh.edits == [("7", "--remove-label", M)]


# --- Testsperre -------------------------------------------------------------------------------------

def test_sperre_verhindert_jeden_gh_aufruf():
    aufrufe = []
    with pytest.raises(ValueError, match="gesperrt"):
        wm.abgleichen(lambda *a: aufrufe.append(a))
    assert aufrufe == []


def test_sperre_gilt_ueber_board_abgleich(monkeypatch, capsys):
    """In-process (kein Kindprozess): `_board_abgleich` ruft mit Sperre nie gh und warnt laut."""
    import os
    import ticket_sitzung as ts
    assert os.environ.get(wm.SPERR_VARIABLE)          # conftest setzt die Sperre (vererbt an Unterprozesse)
    aufrufe = []
    monkeypatch.setattr(ts, "_gh", lambda *a: aufrufe.append(a) or "")
    ts._board_abgleich()
    assert aufrufe == []
    err = capsys.readouterr().err
    assert "Wartet-Marken-Abgleich nicht gelaufen" in err and "gesperrt" in err


def test_cli_mit_und_ohne_sperre(monkeypatch, capsys):
    gh = Gh(liste=[_t(1, comments=["Wartet auf Hans: Go?"])])
    monkeypatch.setattr(wm, "_gh_cli", lambda repo=None: gh)
    monkeypatch.setenv(wm.SPERR_VARIABLE, "1")
    assert wm.main(["--nur-zeigen"]) == 1 and gh.aufrufe == []
    assert "gesperrt" in capsys.readouterr().err
    monkeypatch.delenv(wm.SPERR_VARIABLE)
    assert wm.main(["--nur-zeigen"]) == 0 and gh.edits == []
    assert "#1: Marke wartet-auf-hans zu setzen" in capsys.readouterr().out


# --- Aufruf aus ticket_sitzung ----------------------------------------------------------------------

def test_board_abgleich_ruft_den_marken_abgleich_zuerst(monkeypatch, capsys):
    import board_abgleich
    import ticket_sitzung as ts
    folge = []

    def marke(gh, repo=None):                     # V7 (B′7.3 (e)): der Aufrufer reicht jetzt `repo` herein
        folge.append("marke")
        return wm.Ergebnis(gesetzt=[(5, "Go?")], ohne_zeile=[6])

    def board(gh):
        folge.append("board")
        return board_abgleich.Ergebnis()

    monkeypatch.setattr(wm, "abgleichen", marke)
    monkeypatch.setattr(board_abgleich, "abgleichen", board)
    ts._board_abgleich()
    assert folge == ["marke", "board"]
    cap = capsys.readouterr()
    assert "Wartet-Marke: #5: Marke wartet-auf-hans gesetzt" in cap.out
    assert "WARNUNG: Wartet-Marke: #6: Marke ohne Zeile" in cap.err


def test_fehler_im_marken_abgleich_ist_nur_warnung(monkeypatch, capsys):
    import board_abgleich
    import ticket_sitzung as ts
    folge = []

    def marke(gh, repo=None):                     # V7 (B′7.3 (e)): der Aufrufer reicht jetzt `repo` herein
        sys.exit("ABBRUCH: Netz weg")

    monkeypatch.setattr(wm, "abgleichen", marke)
    monkeypatch.setattr(board_abgleich, "abgleichen", lambda gh: folge.append("board") or board_abgleich.Ergebnis())
    ts._board_abgleich()
    assert folge == ["board"]
    assert "WARNUNG: Wartet-Marken-Abgleich nicht gelaufen: ABBRUCH: Netz weg" in capsys.readouterr().err


def test_modul_ist_eigenstaendig():
    text = (SKRIPTE / "wartet_marke.py").read_text(encoding="utf-8")
    for name in ("ticket_sitzung", "wurzeln", "welle_merge"):
        assert "import %s" % name not in text


# --- Workflow-Form ----------------------------------------------------------------------------------

