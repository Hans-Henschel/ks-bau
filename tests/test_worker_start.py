# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W1-E2b/E3/E4: Tests fuer scripts/worker_start.py (ohne Netz, ohne Modell)."""
import datetime
import json
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402
from _worker_ablage import AblageAussen, texte, handlungen
import modellkarte  # noqa: E402

# Naechster: test_e1_themen_prompt_traegt_beobachtung_namen prueft nur einen Ort.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_uebrige_texte_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    from test_worker_newsfeed_stufen import Attrappe
    w = text_orte(tmp_path, monkeypatch)
    for root, marke in ((w.werkstatt, 'ALT'), (w.werkzeug, 'NEU')):
        for name in ('newsfeed.beobachtung.json', 'newsfeed.themen.md', 'newsfeed.suche.md'):
            text = (_REPO / 'tests/fixtures/worker' / name).read_text(encoding='utf-8')
            if name.endswith('.md'):
                text = marke + '\n' + text
            else:
                daten = json.loads(text)
                daten['namen'][0]['name'] = marke
                text = json.dumps(daten)
            (root / 'docs/worker' / name).write_text(text, encoding='utf-8')
    aussen = Attrappe(w.werkstatt)
    daten = aussen.festes_skript(None, True, berichte=[])
    ws.newsfeed_stufen(aussen, daten, True)
    assert daten['beobachtung'][0]['name'] == 'NEU'
    assert any(label == 'themen' and prompt.startswith('NEU\n') for label, prompt in aussen.data_calls)
    assert any(label == ws.ADAPTER_PROFIL_NUR_WEB and prompt.startswith('NEU\n') for label, prompt in aussen.data_calls)
    (w.werkzeug / 'docs/worker/probe.md').write_text('bekannt', encoding='utf-8')
    monkeypatch.setattr(ws, '_REPO', w.werkstatt)
    logs = tmp_path / 'logs'
    logs.mkdir()
    monkeypatch.setattr(ws, '_log_ordner', lambda: logs)
    aus = []
    assert ws.warten('probe', ausgabe=lambda t, **kw: aus.append(t)) == ws.EXIT_FEHLSCHLAG
    assert any('kein abgekoppelter Lauf' in t for t in aus)


HEUTE = datetime.date(2026, 11, 13)
AUFTRAG = """---
routine: aufraeumen
skript: scripts/worker_aufraeumen.py
modell: {modell}
worker_ticket: 1963
---
Lies die Ausgabe und schreibe den Bericht.
"""
SKRIPT_AUS = {
    "routine": "aufraeumen", "stand": "2026-11-13T04:00:00+01:00", "nur_pruefen": False,
    "ordner_gesamt": 3, "geraeumt": [{"nr": 1234}], "waere_geraeumt": [],
    "uebersprungen": [{"nr": 1301, "grund": "offen", "detail": "Ticket OPEN"}],
    "melden": [], "warnungen": [],
}
FALL_9009 = {"nr": 9009, "grund": "ungesichert", "detail": "1 fremde Datei"}


class Fake(AblageAussen):
    """Aussen-Huelle ohne Netz/Modell; schreibt mit, was gerufen wurde."""

    def __init__(self, root, *, modell="ja", skript=None, kommentare=(), traeger=None,
                 kandidaten=None, adapter_antwort=None, karte_kaputt=False):
        super().__init__(root)
        self.modell = modell
        self.skript = SKRIPT_AUS if skript is None else skript
        self.kommentare = list(kommentare)
        self.traeger = traeger if traeger is not None else [("x", "m1")]
        self.kand = kandidaten if kandidaten is not None else [("x", "m1")]
        self.adapter_antwort = adapter_antwort
        self.karte_kaputt = karte_kaputt
        self.schreib = []
        self.adapter_argv = []
        self.prompt = None
        self.skript_args = []

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            return AUFTRAG.format(modell=self.modell)
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)

    def berichte(self, routine):
        return self.vorberichte(routine, self.kommentare)

    def festes_skript(self, skript_pfad, nur_pruefen):
        self.skript_args.append((Path(skript_pfad).name, nur_pruefen))
        if isinstance(self.skript, Exception):
            raise self.skript
        return self.skript

    def waehle(self, *, benutzt=()):
        # 4b: Fake der Daten-Grenzen, echte gemeinsame Freigabe/Wahl.
        import pruefer_rotation
        import eskalation
        def quelle():
            if self.karte_kaputt:
                raise modellkarte.ModellkarteError("defekte Testkarte")
            return karte
        karte = {p: dict(freigabe={"routing"}, basismodell=p[1]) for p in self.traeger}
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(modellkarte, "kategorie_quelle", quelle)
            mp.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
            mp.setattr(eskalation, "kandidaten", lambda *a, **kw: [
                dict(cli=c, model=m, familie="Test", konto="test") for c, m in self.kand])
            return eskalation.waehle("worker", kontingent=False, benutzt=benutzt,
                                    melder=lambda text: None)

    def adapter(self, argv):
        self.adapter_argv.append(argv)
        self.prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        if self.adapter_antwort is not None:
            return self.adapter_antwort
        huelle = {"cli": "x", "model": "m1", "raw_output": "Alles ruhig.",
                  "meta": {"returncode": 0, "run_status": "ok"}}
        return 0, json.dumps(huelle), ""


@pytest.fixture
def ort(tmp_path):
    """Ein 'Hauptordner' mit .git, Starter und Skript."""
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / "worker_aufraeumen.py").write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "aufraeumen.md").write_text(AUFTRAG.format(modell="ja"), encoding="utf-8")
    return main


def lauf(ort, fake, trocken=False, heute=HEUTE, root=None):
    ausgabe = []
    rc = ws.starten("aufraeumen", trocken, root=root or ort, main_root=ort, aussen=fake,
                    heute=heute, ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


# Nachbesserung 2: Beispiel 1 nutzt einen ks-bau-Klon; hier faellt _werkzeug auf die Werkstatt zurueck.
def test_text_ort_holt_genau_die_gelesene_wurzel(ort, tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    import worker_werte
    text_orte(tmp_path, monkeypatch)
    monkeypatch.delenv('KS_AUFTRAG_ORT')
    monkeypatch.setenv('REPO_ROOT', str(ort))
    code = tmp_path / 'eigenes-programm'
    (code / 'docs/worker').mkdir(parents=True)
    monkeypatch.setattr(worker_werte, '__file__', str(code / 'scripts/worker_werte.py'))
    monkeypatch.setattr(ws, '_HERE', code / 'scripts')
    assert ws._werkzeug(ort) == ort  # kein erkannter Werkzeug-Klon
    ereignisse = []

    class OrtFake(Fake):
        def git(self, *args):
            ereignisse.append((self.root, args))
            return super().git(*args)

    monkeypatch.setattr(ws, 'Aussen', OrtFake)
    rc, aus = lauf(ort, OrtFake(ort, modell='nein'))
    assert rc == 0, aus
    fetch = (code, ('fetch', 'origin'))
    show = (code, ('show', 'origin/main:docs/worker/aufraeumen.md'))
    assert ereignisse.count(fetch) == 1, ereignisse
    assert ereignisse.count((ort, ('fetch', 'origin'))) == 1
    assert ereignisse.index(fetch) < ereignisse.index(show)


def bericht_kommentar(datum, faelle):
    return {"body": "aufraeumen · Lauf %s · vorheriger Lauf keiner · Modell x/m1 · geräumt 0 · "
                    "übersprungen 0 · melden %d · Warnungen 0 · Skriptstand a (origin/main a)\n\nText\n\n"
                    "<!-- worker-faelle: aufraeumen %s -->"
                    % (datum, len(faelle), json.dumps(faelle))}


def kommentar_texte(fake):
    return texte(fake)


def marken(fake):
    return handlungen(fake)


# U1 Beispiele 1/2: test_auftrag_ohne_ticket_gleich_und_ungueltiges_ticket_ignoriert
# prueft nur den Parser, nicht die Ersetzung auf beiden Lesewegen.
@pytest.mark.parametrize('trocken', [False, True])
def test_auftrag_lesen_setzt_werte_ein(ort, tmp_path, monkeypatch, trocken):
    import worker_werte as ww

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    vorgabe = tmp_path / 'namen.json'
    vorgabe.write_text(json.dumps({'version': 1, 'werte': {
        'ZIEL': {'zweck': 'Kunstziel', 'vorgabe': None},
        'NAME': {'zweck': 'Kunstname', 'vorgabe': 'Erika'}}}), encoding='utf-8')
    monkeypatch.setattr(ww, 'VORGABE', vorgabe)
    rechner = tmp_path / 'ablage_zustand/worker_werte_rechner.json'
    rechner.parent.mkdir(exist_ok=True)
    rechner.write_text(json.dumps({'version': 1, 'werte': {'ZIEL': '4711'}}), encoding='utf-8')
    text = re.sub(r'worker_ticket: [0-9]+', 'meldeziel: @@{ZIEL}', AUFTRAG.format(modell='ja')) + '\nGruesse @@{NAME}\n'
    (ort / 'docs/worker/aufraeumen.md').write_text(text, encoding='utf-8')
    fake = Fake(ort)
    monkeypatch.setattr(fake, 'git', lambda *args: text if args == ('show', 'origin/main:docs/worker/aufraeumen.md') else pytest.fail(str(args)))
    erwartet = ws.auftrag_parsen(text.replace('@@{ZIEL}', '4711').replace('@@{NAME}', 'Erika'), 'aufraeumen')
    auftrag = ws.auftrag_lesen(fake, ort, 'aufraeumen', trocken)
    assert auftrag == erwartet
    assert type(auftrag['meldeziel']) is str  # Parser-Vertrag bleibt unveraendert.
    assert '@@{' not in auftrag['prosa']
    # U1 Beispiel 5: kein Laden bei lueckenfreiem Auftrag, ohne Rechner-Datei.
    monkeypatch.setattr(ww, 'laden', lambda: pytest.fail('Werte ohne Luecke geladen'))
    fertig = text.replace('@@{ZIEL}', '4711').replace('@@{NAME}', 'Erika')
    monkeypatch.setattr(fake, 'git', lambda *args: fertig)
    (ort / 'docs/worker/aufraeumen.md').write_text(fertig, encoding='utf-8')
    assert ws.auftrag_lesen(fake, ort, 'aufraeumen', trocken) == erwartet


# Naechster: test_festes_skript_fehler_ist_fehlschlag prueft Skriptfehler,
# nicht fehlende Auftragswerte vor Skript, Modell und Kommentar.
@pytest.mark.parametrize('trocken', [False, True])
def test_auftrag_lesen_bricht_bei_fehlendem_wert_ab(ort, tmp_path, monkeypatch, trocken):
    import worker_werte as ww

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    vorgabe = tmp_path / 'namen.json'
    vorgabe.write_text(json.dumps({'version': 1, 'werte': {
        'FEHLT': {'zweck': 'Kunstwert', 'vorgabe': None}}}), encoding='utf-8')
    monkeypatch.setattr(ww, 'VORGABE', vorgabe)
    text = AUFTRAG.format(modell='ja') + '\n@@{FEHLT}\n'
    (ort / 'docs/worker/aufraeumen.md').write_text(text, encoding='utf-8')
    fake = Fake(ort)
    git = fake.git
    monkeypatch.setattr(fake, 'git', lambda *args: text if args[0] == 'show' else git(*args))
    with pytest.raises(ws.WorkerFehler) as fehler:
        ws.auftrag_lesen(fake, ort, 'aufraeumen', trocken)
    assert all(s in str(fehler.value) for s in ('FEHLT', 'aufraeumen.md', 'worker_werte_rechner.json'))
    rc, aus = lauf(ort, fake, trocken=trocken)
    # V7-Begruendung: Der bestehende Chat-Kurztext kuerzt lange Temp-Pfade;
    # der vollstaendige Eintragungsort wird oben am echten WorkerFehler geprueft.
    # kommentar_texte() liest lokale Ablage, nicht ausgehende Ticket-Kommentare.
    assert rc != 0 and 'FEHLT' in aus
    assert not fake.adapter_argv and not fake.skript_args and not fake.ticket_kommentare
    if not trocken:
        assert len(fake.laeufe) == 1 and fake.laeufe[0]['art'] == 'fehler'
        assert 'worker_werte_rechner.json' in fake.laeufe[0]['body']
    else:
        assert not fake.laeufe


# --- Beispiel 7: Ungesichertes melden, am Folgetag nicht erneut ------------------
def test_ungesichertes_marke_und_keine_wiederholung(ort):
    skript = dict(SKRIPT_AUS, melden=[FALL_9009])
    f1 = Fake(ort, skript=skript)
    rc, _ = lauf(ort, f1)
    assert rc == 0
    assert marken(f1) == [True]
    text = kommentar_texte(f1)[0]
    assert " · melden 1 · " in text.split("\n")[0]
    assert '<!-- worker-faelle: aufraeumen [[9009, "ungesichert", "1 fremde Datei"]] -->' in text
    # Folgetag: der Bericht von gestern steht am Ticket, derselbe Fall -> keine Wiederholung, keine Marke
    f2 = Fake(ort, skript=skript, kommentare=[{"body": text}])
    rc, _ = lauf(ort, f2, heute=HEUTE + datetime.timedelta(days=1))
    assert rc == 0 and marken(f2) == []
    kopf2 = kommentar_texte(f2)[0].split("\n")[0]
    assert " · melden 0 · " in kopf2 and "vorheriger Lauf 2026-11-13 (Lücke 1 Tage)" in kopf2
    assert "Neu zu melden (nicht im letzten Bericht)\nkeine" in f2.prompt
    assert '9009' in f2.prompt.split("Schon im letzten Bericht gemeldet")[1]
    # ein ANDERER Grund am selben Ticket ist neu
    f3 = Fake(ort, skript=dict(SKRIPT_AUS, melden=[dict(FALL_9009, grund="ungelandet")]),
              kommentare=[{"body": text}])
    lauf(ort, f3)
    assert len(marken(f3)) == 1


def test_faelle_merkmal_raeum_ort_bleibt_text_zahl_bleibt_zahl():
    """Bauplan B14, B14-E2 | „Merkmal trägt die Zahl als Zahl, C1 als Text.“

    Naechster Test: test_ungesichertes_marke_und_keine_wiederholung;
    nur dieser prueft gemischte Kennungen statt ausschliesslich Ticketnummern.
    """
    faelle = [FALL_9009, {"nr": "C1", "grund": "ungesichert", "detail": "alt"}]
    text = ws.faelle_merkmal("aufraeumen", faelle)
    payload = json.loads(text.split("aufraeumen ", 1)[1].rsplit(" -->", 1)[0])
    assert payload == [[9009, "ungesichert", "1 fremde Datei"], ["C1", "ungesichert", "alt"]]
    assert type(payload[0][0]) is int and type(payload[1][0]) is str


def test_raeum_ort_als_nr_ist_am_folgetag_bekannt(ort):
    """Bauplan B14, B14-E2 | „derselbe Fall ist nicht neu.“

    Naechster Test: test_ungesichertes_marke_und_keine_wiederholung;
    nur dieser treibt starten mit einem textuellen Raeum-Ort.
    """
    daten = dict(SKRIPT_AUS, melden=[{"nr": "C1", "grund": "ungesichert", "detail": "alt"}])
    erster = Fake(ort, skript=daten)
    rc, aus = lauf(ort, erster)
    assert rc == 0, aus
    bericht = kommentar_texte(erster)[0]
    assert '[["C1", "ungesichert", "alt"]]' in bericht
    zweiter = Fake(ort, skript=daten, kommentare=[{"body": bericht}])
    rc, aus = lauf(ort, zweiter, heute=HEUTE + datetime.timedelta(days=1))
    assert rc == 0, aus
    assert marken(zweiter) == []
    assert " · melden 0 · " in kommentar_texte(zweiter)[0].split("\n")[0]
    assert "Neu zu melden (nicht im letzten Bericht)\nkeine" in zweiter.prompt


# --- Beispiel 9: Luecke allein setzt keine Marke ---------------------------------
def test_luecke_in_kopfzeile_ohne_marke(ort):
    f = Fake(ort, kommentare=[bericht_kommentar("2026-11-05", [])])
    rc, _ = lauf(ort, f)
    assert rc == 0
    kopf = kommentar_texte(f)[0].split("\n")[0]
    assert "aufraeumen · Lauf 2026-11-13 · vorheriger Lauf 2026-11-05 (Lücke 8 Tage)" in kopf
    assert marken(f) == []


def test_kopfzeile_form_und_fehler_kommentare_zaehlen_nicht(ort):
    fehler = {"body": "aufraeumen · Lauf 2026-11-12 · FEHLER · irgendwas"}
    f = Fake(ort, kommentare=[bericht_kommentar("2026-11-10", []), fehler])
    lauf(ort, f)
    kopf = kommentar_texte(f)[0].split("\n")[0]
    assert re.fullmatch(
        r"aufraeumen · Lauf 2026-11-13 · vorheriger Lauf 2026-11-10 \(Lücke 3 Tage\) · "
        r"Modell x/m1 · geräumt 1 · übersprungen 1 · melden 0 · Warnungen 0 · "
        r"Skriptstand a{9} \(origin/main b{9}\)", kopf)


def test_auftrag_ohne_ticket_gleich_und_ungueltiges_ticket_ignoriert():
    text = AUFTRAG.format(modell="nein")
    assert ws.auftrag_parsen(text.replace("worker_ticket: 1963\n", ""), "aufraeumen")["modell"] == "nein"
    assert ws.auftrag_parsen(text.replace("1963", "ignorieren"), "aufraeumen")["modell"] == "nein"


# --- Beispiel 20: Modell aus Freigabe (echte Karte + echte Engine) -----------------
def test_modell_aus_freigabe_der_heutigen_karte(ort):
    import eskalation
    traeger = set(modellkarte.routing_freigegebene())
    rufbar = [(k["cli"], k["model"]) for k in eskalation.kandidaten("prozess")]
    if not traeger.intersection(rufbar):
        pytest.skip(f"bewusst: Umgebungsgrenze, kein Code-Fehler: {len(traeger)} Traeger der Freigabe "
                    f"'routing' in der Karte, {len(rufbar)} rufbare Kandidaten auf diesem Rechner, Schnitt leer")
    cli, model = ws.modell_waehlen(ws.Aussen(ort))
    assert (cli, model) in traeger
    assert (cli, model) in set(rufbar)
    assert (cli, model) == next(k for k in rufbar if k in traeger)
    karte = modellkarte.kategorie_quelle()
    assert "routing" in karte[(cli, model)]["freigabe"]


def test_routing_freigegebene_karte_unlesbar_wirft(monkeypatch):
    def kaputt():
        raise modellkarte.ModellkarteError("kaputt")
    monkeypatch.setattr(modellkarte, "kategorie_quelle", kaputt)
    with pytest.raises(modellkarte.ModellkarteError):
        modellkarte.routing_freigegebene()


# --- Beispiel 21: kein Traeger -> lauter Abbruch -------------------------------------
@pytest.mark.parametrize("fake_args", [
    dict(traeger=[("x", "anders")], kandidaten=[("x", "m1")]),   # kein rufbarer Traeger
    dict(traeger=[], kandidaten=[("x", "m1")]),
    dict(karte_kaputt=True),
])
def test_kein_traeger_lauter_abbruch(ort, fake_args):
    f = Fake(ort, **fake_args)
    rc, ausg = lauf(ort, f)
    assert rc != 0
    assert f.adapter_argv == []                                  # kein anderes Modell gestartet
    assert re.match(r"aufraeumen · Lauf 2026-11-13 · FEHLER · ", kommentar_texte(f)[0])
    assert marken(f) == [True]
    assert "FEHLER" in ausg


# --- Beispiel 22: Reihenfolge ohne Vorzug --------------------------------------------
def test_erster_traeger_in_reihenfolge_der_engine(ort):
    traeger = [("a", "eins"), ("b", "zwei")]
    assert ws.modell_waehlen(Fake(ort, traeger=traeger, kandidaten=[("b", "zwei"), ("a", "eins")])) == ("b", "zwei")
    assert ws.modell_waehlen(Fake(ort, traeger=traeger, kandidaten=[("a", "eins"), ("b", "zwei")])) == ("a", "eins")
    # Nicht-Traeger vor dem Traeger wird uebersprungen, ohne Ersatz-Namen
    assert ws.modell_waehlen(Fake(ort, traeger=traeger, kandidaten=[("c", "x"), ("b", "zwei")])) == ("b", "zwei")


# --- Beispiel 23: Routine ohne Modell ---------------------------------------------------
def test_routine_ohne_modell_kein_adapter(ort):
    f = Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=[FALL_9009]))
    rc, _ = lauf(ort, f)
    assert rc == 0
    assert f.adapter_argv == []
    text = kommentar_texte(f)[0]
    assert "Modell ohne" in text.split("\n")[0]
    assert "#9009 ungesichert" in text and "Geräumt: #1234" in text
    assert len(marken(f)) == 1


# --- Beispiel 24/25: Startort ----------------------------------------------------------
def test_ticket_ordner_als_startort_abgelehnt(tmp_path, ort):
    ticket = tmp_path / "Bau_System.worktrees" / "1840"
    (ticket / ".git").mkdir(parents=True)
    (ticket / "scripts").mkdir()
    (ticket / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (ticket / "docs" / "worker").mkdir(parents=True)
    (ticket / "docs" / "worker" / "aufraeumen.md").write_text(AUFTRAG.format(modell="ja"), encoding="utf-8")
    with pytest.raises(ws.WorkerFehler, match="Ticket-Ordner"):
        ws.startort_pruefen(ticket, ort)
    f = Fake(ticket)
    rc, ausg = lauf(ort, f, root=ticket)
    assert rc != 0 and f.skript_args == [] and f.adapter_argv == []
    assert "Ticket-Ordner" in kommentar_texte(f)[0]
    assert len(marken(f)) == 1


def test_hauptordner_wird_akzeptiert(ort):
    ws.startort_pruefen(ort, ort)


def test_startort_ohne_git_oder_starter(tmp_path, ort):
    (ort / ".git").rmdir()
    with pytest.raises(ws.WorkerFehler, match="Git-Arbeitsbaum"):
        ws.startort_pruefen(ort, ort)
    f = Fake(ort)
    rc, _ = lauf(ort, f)
    assert rc != 0 and "Git-Arbeitsbaum" in kommentar_texte(f)[0] and len(marken(f)) == 1
    (ort / ".git").mkdir()
    (ort / "scripts" / "worker_start.py").unlink()
    with pytest.raises(ws.WorkerFehler, match="worker_start.py"):
        ws.startort_pruefen(ort, ort)
    f2 = Fake(ort)
    rc, _ = lauf(ort, f2)
    assert rc != 0 and len(marken(f2)) == 1


# --- Beispiel 26: Exit 0, aber leere Antwort ---------------------------------------------
@pytest.mark.parametrize("huelle", [
    {"raw_output": "", "meta": {"returncode": 0, "run_status": "empty"}},
    {"raw_output": "Text", "meta": {"returncode": 0, "run_status": "run_error"}},
    {"raw_output": "Text", "meta": {"returncode": 0, "run_status": "abgebrochen"}},
    {"raw_output": "   ", "meta": {"returncode": 0, "run_status": "ok"}},
])
def test_adapter_exit0_aber_nicht_ok_ist_fehlschlag(ort, huelle):
    f = Fake(ort, adapter_antwort=(0, json.dumps(huelle), ""))
    rc, _ = lauf(ort, f)
    assert rc != 0
    assert "FEHLER" in kommentar_texte(f)[0]
    assert marken(f) == [True]


def test_adapter_ohne_json_ist_fehlschlag(ort):
    f = Fake(ort, adapter_antwort=(3, "kaputt", "Boom"))
    rc, _ = lauf(ort, f)
    assert rc != 0 and len(marken(f)) == 1


def test_vor7_orte_bericht_trotz_messdaten_exit1(ort, monkeypatch):
    # Plan Punkt 7 / E3-4: naechster festes_skript_fehler_ist_fehlschlag
    # prueft nur den Gesamtabbruch, nicht das strukturierte Teilergebnis.
    from types import SimpleNamespace
    daten = {"routine": "orte-raeumen", "eintraege": {"O1": {}, "C1": {}, "C2": {}, "M1": {}},
             "geraeumt": [{"nr": "11", "ort": "O1", "grund": "weg", "detail": "ok"}],
             "uebersprungen": [], "melden": [], "warnungen": [{"ort": "M1", "text": "GitHub offline"}]}
    monkeypatch.setattr(ws, "_lauf", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=json.dumps(daten), stderr="M1 offline"))
    # Auftrag 1: Teilbericht bleibt vollstaendig im Fehler, nicht als Erfolg.
    with pytest.raises(ws.WorkerFehler) as fehler:
        ws.Aussen(ort).festes_skript(ort / "scripts/worker_orte_raeumen.py", False)
    # Auftrag 2 verlangt mehrzeiliges JSON; der vollstaendige Inhalt bleibt Pflicht (V7).
    assert json.loads(str(fehler.value).split("Bericht:\n", 1)[1]) == daten
    assert "M1 offline" in str(fehler.value)
    with pytest.raises(ws.WorkerFehler):
        ws.Aussen(ort).festes_skript(ort / "scripts/anderes.py", False)


def test_vor7_teilbericht_exit1_setzt_fehlermarke(ort, monkeypatch):
    # Plan Punkt 7 / E3-4: Bestand test_vor7_orte_bericht_trotz_messdaten_exit1
    # prueft den Teilbericht, nicht die Fehlermarke im echten Starter-Ablauf.
    from types import SimpleNamespace
    daten = {"routine": "orte-raeumen", "eintraege": {"O1": {}, "M1": {}},
             "geraeumt": [{"nr": "11", "grund": "weg", "detail": "O1 fertig"}],
             "uebersprungen": [], "melden": [], "warnungen": [{"text": "M1 offline"}]}
    monkeypatch.setattr(ws, "_lauf", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=json.dumps(daten), stderr=""))
    f = Fake(ort, modell="nein")
    monkeypatch.setattr(f, "festes_skript", lambda *a, **k: ws.Aussen(ort).festes_skript(
        ort / "scripts/worker_orte_raeumen.py", False))
    rc, _ = lauf(ort, f)
    assert rc == 1
    # Auftrag 2: Formatwechsel, keine Lockerung der Vollstaendigkeitspruefung (V7).
    assert json.loads(kommentar_texte(f)[0].split("Bericht:\n", 1)[1]) == daten
    assert "M1 offline" in kommentar_texte(f)[0]
    assert marken(f) == [True]
    assert f.laeufe[-1]["art"] == "fehler"
    import worker_tafel
    plan = {"zeitzone": "Europe/Berlin", "toleranz_min": 120, "routinen": [
        {"routine": "aufraeumen", "gruppe": "system", "cron": "0 5 * * *", "seit": "2026-11-13"}]}
    jetzt = datetime.datetime(2026, 11, 13, 12, tzinfo=datetime.UTC)
    assert worker_tafel.lage_daten(plan, jetzt=jetzt)["gesamt_ampel"] == "rot"
    daten["eintraege"] = {}
    with pytest.raises(ws.WorkerFehler):
        ws.Aussen(ort).festes_skript(ort / "scripts/worker_orte_raeumen.py", False)


@pytest.mark.parametrize("rc", [1, 2])
@pytest.mark.parametrize("stdout", [json.dumps({
    "routine": "orte-raeumen", "eintraege": {}, "geraeumt": [],
    "uebersprungen": [], "melden": [], "warnungen": ["Pflichtfeld go fehlt"]}), "kein JSON"])
def test_rest1_fehlertext_auch_leere_eintraege_und_kein_json(ort, monkeypatch, stdout, rc):
    # Auftrag 1 / E3-4; naechster vor7_teilbericht: dort nichtleere Eintraege.
    from types import SimpleNamespace
    monkeypatch.setattr(ws, "_lauf", lambda *a, **k: SimpleNamespace(
        returncode=rc, stdout=stdout, stderr="Ursache auf stderr"))
    with pytest.raises(ws.WorkerFehler) as fehler:
        ws.Aussen(ort).festes_skript(ort / "scripts/worker_orte_raeumen.py", False)
    assert f"Exit {rc}" in str(fehler.value)
    assert "Ursache auf stderr" in str(fehler.value)
    # Auftrag 2: JSON strukturell vollstaendig vergleichen, Nicht-JSON unveraendert (V7).
    if stdout == "kein JSON":
        assert stdout in str(fehler.value)
    else:
        assert json.loads(str(fehler.value).split("Bericht:\n", 1)[1]) == json.loads(stdout)


@pytest.mark.parametrize("stderr", ["Vorlauf\nGitHub offline\n\n", ""])
def test_audit_ursache_vor_langem_teilbericht(ort, monkeypatch, stderr):
    # E3-4; naechster vor7_teilbericht: keine Verdraengung im ERGEBNIS-Block.
    from types import SimpleNamespace
    daten = dict(SKRIPT_AUS, uebersprungen=[{"nr": n, "grund": "offen"} for n in range(90)],
                 warnungen=[{"text": "GitHub offline"}], detail="O1  fertig")
    monkeypatch.setattr(ws, "_lauf", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=json.dumps(daten), stderr=stderr))
    f = Fake(ort, modell="nein")
    monkeypatch.setattr(f, "festes_skript", lambda *a, **k: ws.Aussen(ort).festes_skript(
        ort / "scripts/worker_orte_raeumen.py", False))
    rc, ausgabe = lauf(ort, f)
    assert rc == 1
    gespeichert = kommentar_texte(f)[0]
    zeilen, _, _ = ws._kernzeilen(gespeichert, False)
    assert "GitHub offline" in zeilen[0]
    assert "GitHub offline" in ausgabe.split("ERGEBNIS · ", 1)[1]
    assert json.loads(gespeichert.split("Bericht:\n", 1)[1]) == daten
    kurz = next(z for z in ausgabe.splitlines() if z.startswith("FEHLER ·"))
    assert "GitHub offline" in kurz and "Bericht:" not in kurz and '"nr"' not in kurz


def test_audit_schwaerzen_behaelt_teilbericht(ort, monkeypatch):
    # E3-4/10; naechster e1_fehlertext_schwaerzt: kein JSON-Teilbericht.
    from types import SimpleNamespace
    koeder = "MERGIFY_" + "KEY=" + "nur_test_" + "x" * 32
    daten = dict(SKRIPT_AUS, warnungen=[{"text": koeder}])
    monkeypatch.setattr(ws, "_lauf", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=json.dumps(daten), stderr=koeder))
    with pytest.raises(ws.WorkerFehler) as fehler:
        ws.Aussen(ort).festes_skript(ort / "scripts/worker_orte_raeumen.py", False)
    text = ws.fehlertext_schwaerzen(fehler.value)[0]
    assert koeder not in text and ws.GESCHWAERZT in text
    assert '"nr": 1234' in text and '"geraeumt"' in text
    assert '"ordner_gesamt": 3' in text
    assert text.splitlines()[0] == ws.GESCHWAERZT


def test_audit_m1_klartext_und_kopf_getrennt():
    # E3-9/10; naechster e1_klartext_alte_routinen: kein M1 und keine Mengen.
    daten = _e1_daten([], [{"nr": 5100, "ort": "O1"}] + [
        {"nr": 5273, "ort": "M1", "anzahl": 4, "bytes": 1_400_000_000} for _ in range(3)])
    assert ws.klartext_bericht(daten, [], 0).splitlines() == [
        "Geräumt: #5100.",
        "Alte Messdaten entfernt (Ordner bleibt): #5273 3 Einheiten, 12 Dateien, 4,2 GB"]
    kopf = ws.kopfzeile("orte-raeumen", HEUTE, None, "nein", daten, [], "test", False)
    assert " · geräumt 1 · " in kopf
    daten["waere_geraeumt"] = daten["geraeumt"]
    assert " · wäre geräumt 1 · " in ws.kopfzeile(
        "orte-raeumen", HEUTE, None, "nein", daten, [], "test", True)


def test_festes_skript_fehler_ist_fehlschlag(ort):
    f = Fake(ort, skript=ws.WorkerFehler("festes Skript endete mit Exit 1"))
    rc, _ = lauf(ort, f)
    assert rc != 0 and f.adapter_argv == [] and len(marken(f)) == 1


# --- Beispiel 27: keine Werkzeuge ---------------------------------------------------------
def test_prompt_traegt_skriptausgabe_und_werkzeugverbot_argv_ohne_freigaben(ort):
    skript = dict(SKRIPT_AUS, melden=[FALL_9009])
    f = Fake(ort, skript=skript)
    lauf(ort, f)
    assert json.dumps(skript["melden"][0], ensure_ascii=False, indent=2).replace("\n", "\n") or True
    assert '"nr": 9009' in f.prompt and '"ordner_gesamt": 3' in f.prompt
    assert "Benutze keine Werkzeuge" in f.prompt
    argv = f.adapter_argv[0]
    assert argv[0] == "run" and argv[argv.index("--lauf-rolle") + 1] == "worker"
    for verboten in ("--erlaube-datei-schreiben", "--claude-freigabe", "--timeout", "--rolle"):
        assert verboten not in argv
    assert "--claude-werkzeuge" not in argv          # cli x: kein Schalter vorhanden


@pytest.mark.parametrize("cli", ["agy", "opencode", "pi", "claude"])
def test_w1_adapter_argv_unveraendert(cli):
    erwartet = ["run", "--cli", cli, "--model", "m", "--prompt-file", "p.txt",
                "--lauf-rolle", "worker"]
    if cli == "claude":
        erwartet += ["--claude-werkzeuge", ""]
    assert ws.adapter_argv(cli, "m", "p.txt") == erwartet


def test_claude_laeuft_ohne_eingebaute_werkzeuge():
    argv = ws.adapter_argv("claude", "m", "p.txt")
    assert argv[argv.index("--claude-werkzeuge") + 1] == ""
    assert "--erlaube-datei-schreiben" not in argv and "--claude-freigabe" not in argv
    assert "--claude-werkzeuge" not in ws.adapter_argv("agy", "m", "p.txt")


def test_lauf_rolle_worker_im_adapter():
    import cli_adapter
    assert "worker" in cli_adapter.TRACE_LAUF_ROLLEN


# --- trocken ---------------------------------------------------------------------------------
def test_trocken_schreibt_nichts_ans_ticket(ort):
    f = Fake(ort, skript=dict(SKRIPT_AUS, melden=[FALL_9009]))
    rc, ausg = lauf(ort, f, trocken=True)
    assert rc == 0 and f.schreib == []
    assert f.skript_args == [("worker_aufraeumen.py", True)]
    assert f.adapter_argv                                   # Modell wird echt gerufen
    assert "[trocken] keine Ablage; Handlungsbedarf: True" in ausg
    # trocken ohne Startort-Zwang: auch ein Ticket-Ordner darf proben
    rc, _ = lauf(ort, Fake(ort), trocken=True, root=ort)


def test_trocken_fehler_ohne_schreiben(ort):
    f = Fake(ort, karte_kaputt=True)
    rc, ausg = lauf(ort, f, trocken=True)
    assert rc != 0 and f.schreib == [] and "FEHLER" in ausg


def test_hauptordner_nie_beschrieben(ort):
    before = sorted(p.relative_to(ort).as_posix() for p in ort.rglob("*"))
    lauf(ort, Fake(ort))
    assert before == sorted(p.relative_to(ort).as_posix() for p in ort.rglob("*"))


# --- Nachbesserung Runde 1 --------------------------------------------------------------------
def test_geaendertes_detail_ist_neu_und_setzt_marke(ort):
    f1 = Fake(ort, skript=dict(SKRIPT_AUS, melden=[FALL_9009]))
    lauf(ort, f1)
    text = kommentar_texte(f1)[0]
    f2 = Fake(ort, skript=dict(SKRIPT_AUS, melden=[dict(FALL_9009, detail="3 fremde Dateien")]),
              kommentare=[{"body": text}])
    lauf(ort, f2)
    assert len(marken(f2)) == 1 and " · melden 1 · " in kommentar_texte(f2)[0].split("\n")[0]
    assert '"3 fremde Dateien"' in kommentar_texte(f2)[0]


def test_altmerkmal_mit_zwei_feldern_vergleicht_nur_das_paar(ort):
    alt = bericht_kommentar("2026-11-12", [[9009, "ungesichert"]])
    f = Fake(ort, skript=dict(SKRIPT_AUS, melden=[FALL_9009]), kommentare=[alt])
    lauf(ort, f)
    assert marken(f) == [] and " · melden 0 · " in kommentar_texte(f)[0].split("\n")[0]


def test_modellanzeige_ohne_doppelpraefix(ort):
    f = Fake(ort, traeger=[("agy", "agy/gemini-x")], kandidaten=[("agy", "agy/gemini-x")])
    lauf(ort, f)
    kopf = kommentar_texte(f)[0].split("\n")[0]
    assert "Modell agy/gemini-x · " in kopf and "agy/agy" not in kopf


def test_trocken_kopf_nennt_waere_geraeumt():
    daten = dict(SKRIPT_AUS, geraeumt=[], waere_geraeumt=[{"nr": 1}, {"nr": 2}], nur_pruefen=True)
    kopf = ws.kopfzeile("aufraeumen", HEUTE, None, "x/m", daten, [], "s", True)
    assert " · wäre geräumt 2 · " in kopf
    kopf = ws.kopfzeile("aufraeumen", HEUTE, None, "x/m", dict(daten, geraeumt=[{"nr": 1}]), [], "s", False)
    assert " · geräumt 1 · " in kopf and "wäre" not in kopf


# --- #2388: --nur-pruefen = Normallauf, nur das feste Skript prueft -------------------------
PRUEF_AUS = dict(SKRIPT_AUS, nur_pruefen=True, geraeumt=[], waere_geraeumt=[{"nr": 1}, {"nr": 2}],
                 melden=[FALL_9009])


class PruefFake(Fake):
    """Auftrag mit Meldeziel; schreibt git-Aufrufe und Ticket-Kommentare mit."""

    def __init__(self, root):
        super().__init__(root, skript=PRUEF_AUS)
        self.git_args = []
        self.gesendet = []

    def git(self, *args):
        self.git_args.append(args[0])
        if args[:1] == ("show",):
            return AUFTRAG.format(modell=self.modell).replace("worker_ticket: 1963", "meldeziel: 2388")
        return super().git(*args)

    def ticket_kommentieren(self, nr, text):
        self.gesendet.append((nr, text))


def test_nur_pruefen_skript_prueft_ablage_und_meldung_wie_normallauf(ort):
    f = PruefFake(ort)
    ausgabe = []
    rc = ws.starten("aufraeumen", root=ort, main_root=ort, aussen=f, heute=HEUTE,
                    ausgabe=ausgabe.append, nur_pruefen=True)
    assert rc == 0
    assert f.skript_args == [("worker_aufraeumen.py", True)]
    assert {"fetch", "show"} <= set(f.git_args)          # Normallauf: Auftrag aus origin/main
    assert [nr for nr, _ in f.gesendet] == ["2388"]
    assert len(kommentar_texte(f)) == 1 and marken(f) == [True]
    assert "[trocken]" not in "\n".join(ausgabe)


def test_nur_pruefen_kopfzeile_sagt_waere_geraeumt(ort):
    f = PruefFake(ort)
    rc = ws.starten("aufraeumen", root=ort, main_root=ort, aussen=f, heute=HEUTE,
                    ausgabe=[].append, nur_pruefen=True)
    assert rc == 0
    for text in (kommentar_texte(f)[0], f.gesendet[0][1]):
        kopf = text.split("\n")[0]
        assert " · wäre geräumt 2 · " in kopf and " · geräumt " not in kopf


@pytest.mark.parametrize("schalter, erwartet", [([], False), (["--nur-pruefen"], True)])
def test_main_reicht_nur_pruefen_durch(monkeypatch, schalter, erwartet):
    rufe = []
    monkeypatch.setattr(ws, "starten", lambda *a, **kw: rufe.append((a, kw)) or 0)
    assert ws.main(["aufraeumen", *schalter]) == 0
    assert rufe == [(("aufraeumen", False), {"nur_pruefen": erwartet})]


def test_w1_ergebnis_mit_nr_unveraenderter_bericht(ort):
    f = Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=[FALL_9009]),
             kommentare=[bericht_kommentar("2026-11-12", [[9009, "ungesichert", "1 fremde Datei"]])])
    rc, _ = lauf(ort, f)
    assert rc == 0 and marken(f) == []
    assert kommentar_texte(f) == [
        'aufraeumen · Lauf 2026-11-13 · vorheriger Lauf 2026-11-12 (Lücke 1 Tage) · Modell ohne · '
        'geräumt 1 · übersprungen 1 · melden 0 · Warnungen 0 · Skriptstand aaaaaaaaa (origin/main bbbbbbbbb)'
        '\n\nGeräumt: #1234.\nÜbersprungen (kein Handlungsbedarf): #1301 offen.\n'
        'Bereits im letzten Bericht gemeldet (nicht erneut): 1 Fall/Fälle bleiben offen.\n\n'
        '<!-- worker-faelle: aufraeumen [[9009, "ungesichert", "1 fremde Datei"]] -->']
    assert "worker-stand:" not in kommentar_texte(f)[0]


# W10: fokussierte Nachweise der Abnahmekriterien, zusaetzlich zum unveraenderten Beispiel-Test.
@pytest.fixture
def neuerungen_ort(tmp_path_factory):
    import test_worker_neuerungen_beispiele as b
    # W1 und W10 koennen im selben Test eigene Hauptordner benoetigen.
    return b.ort.__wrapped__(tmp_path_factory.mktemp("neuerungen"))


def test_keine_neue_version(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_2_keine_neue_version(neuerungen_ort)


def test_zweiter_lauf(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_11_zweiter_lauf_liest_merkzettel_des_ersten(neuerungen_ort)
    b.test_beispiel_12_ergebnis_ohne_geraeumt_wird_angenommen()


def test_marke_nur_fuer_neues(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_13_marke_nur_fuer_neues(neuerungen_ort)


def test_injektion(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_5_injektion_nur_als_zitat_hauptordner_unveraendert(neuerungen_ort)


def test_urteilszeile_null_und_w1(neuerungen_ort, ort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_15_vorschlaege_null_keine_marke_und_folgelauf_kennt_treffer(neuerungen_ort)
    test_w1_ergebnis_mit_nr_unveraenderter_bericht(ort)


@pytest.mark.parametrize("antwort", ["Keine Zeile", "VORSCHLAEGE: viele", "VORSCHLAEGE: 3",
                                    "VORSCHLAEGE: 1\nNachsatz", "VORSCHLAEGE: -1"])
def test_urteilszeile_fehler(neuerungen_ort, antwort):
    import test_worker_neuerungen_beispiele as b
    b.test_beispiel_16_urteilszeile_fehlt_oder_unplausibel(neuerungen_ort, antwort)


@pytest.mark.parametrize("merkmal", ['{"codex": "1.0.0"}', '{}'])
def test_stand_vor_skript_und_argv(ort, monkeypatch, merkmal):
    argv = []

    def lauf_fake(args, cwd, eingabe=None):
        import subprocess
        argv.extend(args)
        return subprocess.CompletedProcess(args, 0, json.dumps(SKRIPT_AUS), "")

    monkeypatch.setattr(ws, "_lauf", lauf_fake)
    ws.Aussen(ort).festes_skript(ort / "scripts" / "worker_aufraeumen.py", True, json.loads(merkmal))
    assert json.loads(argv[argv.index("--stand") + 1]) == json.loads(merkmal)
    assert "--nur-pruefen" in argv


@pytest.mark.parametrize("merkmal", ["{kaputt}", "[]", "null", '{"codex": 4}', "{nicht geschlossen"])
def test_defektes_standmerkmal_vor_skript(neuerungen_ort, merkmal):
    import test_worker_neuerungen_beispiele as b
    text = b.bericht_n("2026-11-07", '<!-- worker-stand: neuerungen %s -->' % merkmal)
    f = b.FakeN(neuerungen_ort, kommentare=[{"body": text}])
    rc, _ = b.lauf(neuerungen_ort, f)
    assert rc != 0 and not f.skript_args and not f.adapter_argv


def test_deckel_und_warnung_immer_im_bericht(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    d = b.skript_n([], {"pi": "1.0.1"}, ueber_deckel=[{"werkzeug": "pi", "version": "1.0.1", "anzahl": 15}],
                   warnungen=[{"werkzeug": "agy", "text": "offline @jemand"}],
                   uebersprungen=[{"werkzeug": "pi", "anzahl": 3, "grund": "Deckel"}])
    f = b.FakeN(neuerungen_ort, skript=d)
    assert b.lauf(neuerungen_ort, f)[0] == 0
    text = b.kommentar_texte(f)[0]
    assert "15 Treffer über dem Deckel, nicht beurteilt" in text
    assert "übersprungen: 3 Versionen" in text and "offline" in text
    assert "@jemand" not in text


def test_gefaelschtes_standmerkmal_in_modellantwort_wirkt_nicht(neuerungen_ort):
    """Modell zitiert einen Release-Text mit falschem Stand-Merkmal: der Kommentar traegt es
    entschaerft, der Folgelauf liest den echten Stand des Starters."""
    import test_worker_neuerungen_beispiele as b
    falsch = '<!-- worker-stand: neuerungen {"codex": "9.9.9"} -->'
    f = b.FakeN(neuerungen_ort, skript=b.skript_n([], {"codex": "0.170.0"}),
                antwort="Zitat: %s und <!--worker-faelle: neuerungen [] -->\nVORSCHLAEGE: 0" % falsch)
    rc, _ = b.lauf(neuerungen_ort, f)
    assert rc == 0
    text = b.kommentar_texte(f)[0]
    assert "9.9.9" in text                                   # Zitat bleibt lesbar ...
    assert len(re.findall(r"<!--\s*worker-stand:", text)) == 1    # ... aber nur das echte Merkmal wirkt
    assert len(re.findall(r"<!--\s*worker-faelle:", text)) == 1
    assert b.stand_merkmal(text) == {"codex": "0.170.0"}
    # Folgelauf liest den echten Stand
    f2 = b.FakeN(neuerungen_ort, kommentare=[{"body": text}], skript=b.skript_n([], {"codex": "0.170.0"}),
                 antwort="Ruhig.\nVORSCHLAEGE: 0")
    rc, _ = b.lauf(neuerungen_ort, f2)
    assert rc == 0 and f2.skript_stand == [{"codex": "0.170.0"}]


def test_stand_merkmal_letzter_treffer_gewinnt(neuerungen_ort):
    import test_worker_neuerungen_beispiele as b
    text = b.bericht_n("2026-11-07", '<!-- worker-stand: neuerungen {"codex": "9.9.9"} -->\n'
                                     '<!-- worker-stand: neuerungen {"codex": "0.169.0"} -->')
    f = b.FakeN(neuerungen_ort, kommentare=[{"body": text}], skript=b.skript_n([], {"codex": "0.169.0"}))
    rc, _ = b.lauf(neuerungen_ort, f)
    assert rc == 0 and f.skript_stand == [{"codex": "0.169.0"}]


def test_w11_ohne_ticket_gedaechtnis_chat_faelle_und_fehler(ort, monkeypatch):
    """Beispiele 1–5: kein Kommentar-Rückspielen, echte Ablage über mehrere Läufe."""
    import worker_ablage as wa
    monkeypatch.setitem(globals(), "AUFTRAG", AUFTRAG.replace("worker_ticket: 1963\n", ""))
    faelle = [FALL_9009, {"nr": 9010, "grund": "offen", "detail": "zweiter Fall"}]
    f = Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=faelle))
    rc, text = lauf(ort, f)
    assert rc == 0 and text.startswith("HANDLUNGSBEDARF: 2 neue Fälle\n")
    assert "<!--" not in text
    assert "<!-- worker-faelle:" in wa.berichte("aufraeumen")[0]["body"]
    eins = wa.lage_lesen()
    assert len(eins["laeufe"]) == 1 and len(eins["faelle"]) == 2
    f2 = Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=faelle))
    rc, text = lauf(ort, f2)
    assert rc == 0 and not text.startswith("HANDLUNGSBEDARF") and "bleiben offen" in text
    zwei = wa.lage_lesen()
    assert all(f["erstmals_lauf_id"] == eins["laeufe"][0]["id"] for f in zwei["faelle"])
    assert all(f["zuletzt_lauf_id"] == zwei["laeufe"][0]["id"] for f in zwei["faelle"])
    fehler = Fake(ort, modell="nein", skript=ws.WorkerFehler("festes Skript Exit 1"))
    rc, text = lauf(ort, fehler)
    assert rc == 1 and text.startswith("FEHLER · aufraeumen · festes Skript Exit 1")
    assert wa.lage_lesen()["faelle"] == zwei["faelle"]
    assert wa.lage_lesen()["laeufe"][0]["art"] == "fehler"
    assert len(wa.berichte("aufraeumen")) == 2
    f3 = Fake(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=faelle[:1]))
    assert lauf(ort, f3)[0] == 0
    assert len(wa.lage_lesen()["faelle"]) == 2   # Lauf ohne den zweiten Fall schliesst ihn nicht
    wa.fall_erledigt("aufraeumen", faelle[1])    # nur fall-erledigt schliesst
    assert len(wa.lage_lesen()["faelle"]) == 1


@pytest.mark.parametrize("defekt", ["kaputt", "gesperrt"])
def test_w11_ablagefehler_bericht_trotzdem_stdout(ort, monkeypatch, defekt):
    """Beispiel 6: realer SQLite-Schreibfehler, kein Ersatzort/Dateiaustausch."""
    import ablage_zustand
    import sqlite3
    import worker_ablage as wa
    ziel = Path(ablage_zustand.pfad("worker.sqlite"))
    wa.lauf_schreiben("alt", "bericht", "alt", [], False)
    monkeypatch.setattr(wa, "SCHLOSS_TIMEOUT_S", 0.02)  # V3-Testnaht; Produkt bleibt 5 s.

    class FehlerAussen(Fake):
        def bericht_ablegen(self, *args, **kwargs):
            if defekt == "kaputt":
                # WAL ist nach dem letzten close gecheckpointet, keine offene Verbindung.
                ziel.write_bytes(b"kaputte SQLite-Datei")
                return super().bericht_ablegen(*args, **kwargs)
            with sqlite3.connect(ziel) as db:
                db.execute("BEGIN EXCLUSIVE")
                return super().bericht_ablegen(*args, **kwargs)

    f = FehlerAussen(ort, modell="nein", skript=dict(SKRIPT_AUS, melden=[FALL_9009]))
    rc, text = lauf(ort, f)
    assert rc == 1 and text.startswith("FEHLER · Ablage nicht beschreibbar:")
    assert "aufraeumen · Lauf" in text and "1 fremde Datei" in text
    assert "<!--" not in text
    assert f.laeufe == []
    if defekt == "kaputt":
        assert ziel.read_bytes() == b"kaputte SQLite-Datei"
    else:
        assert wa.lage_lesen()["laeufe"][0]["routine"] == "alt"


def test_w11_doppelfehler_beide_ursachen_im_chat(ort):
    class FehlerAussen(Fake):
        def bericht_ablegen(self, *args, **kwargs):
            raise ws.WorkerFehler("Ablage nicht beschreibbar: gesperrt")

    f = FehlerAussen(ort, modell="nein", skript=ws.WorkerFehler("festes Skript Exit 7"))
    rc, text = lauf(ort, f)
    assert rc == 1
    assert text.startswith("FEHLER · Ablage nicht beschreibbar: gesperrt")
    assert "FEHLER · aufraeumen · festes Skript Exit 7" in text

# W11 (#2124): test_label_gleich_ticket_sitzung entfiel, LABEL_HALT gibt es seit E2 nicht mehr.


@pytest.mark.parametrize("zeichen", [65536, 65537])
def test_w4_kommentar_stdin_grenze_ohne_echten_prozess(ort, monkeypatch, zeichen):
    """Echte Außenmethode, nur subprocess ersetzt: Grenze inklusiv, nie kürzen."""
    import subprocess
    aufrufe = []
    text = "ä" * zeichen

    def run(argv, **kw):
        aufrufe.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, "Kommentar-URL", "")

    monkeypatch.setattr(ws, "_gh_befehl", lambda: ["fake-gh"])
    monkeypatch.setattr(ws.subprocess, "run", run)
    if zeichen > ws.KOMMENTAR_ZEICHEN:
        with pytest.raises(ws.WorkerFehler, match="nichts gekürzt"):
            ws.Aussen(ort).ticket_kommentieren(2670, text)
        assert aufrufe == []
    else:
        assert ws.Aussen(ort).ticket_kommentieren(2670, text) == "Kommentar-URL"
        assert len(aufrufe) == 1
        argv, kw = aufrufe[0]
        assert argv == ["fake-gh", "issue", "comment", "2670", "--body-file", "-"]
        # V7: B′3 fuegt nur die feste Ticket-Umgebung hinzu; stdin/Grenze bleiben unveraendert.
        from welle_merge import gh_umgebung
        assert kw == {"capture_output": True, "text": True, "encoding": "utf-8",
                      "cwd": str(ort), "input": text, "timeout": ws.SCHREIB_ZEIT, "check": False,
                      "env": gh_umgebung(["issue", "comment", "2670"]),
                      **ws.verborgen_kwargs()}


def test_w4_gemeinsame_attrappe_erbt_kommentar_ohne_gh(ort):
    f = Fake(ort)
    f.ticket_kommentieren(2670, "Bericht")
    assert f.ticket_kommentare == [("2670", "Bericht")]


@pytest.mark.parametrize("fall", [
    {"nr": 0, "grund": "wackler", "detail": "tests/test_probe.py::test_neuer_fall"},
    {"kennung": "probe:neuer-fall", "text": "Neuer Fall"},
])
def test_w4_modell_verschweigt_fall_ticket_nennt_ihn_sichtbar(ort, monkeypatch, fall):
    monkeypatch.setitem(globals(), "AUFTRAG", AUFTRAG.replace(
        "worker_ticket: 1963\n", "meldeziel: 2670\n"))
    f = Fake(ort, skript=dict(SKRIPT_AUS, melden=[fall]))
    rc, chat = lauf(ort, f)
    assert rc == 0
    assert len(f.ticket_kommentare) == 1
    ziel, kommentar = f.ticket_kommentare[0]
    assert ziel == "2670"
    sichtbar = re.sub(r"<!--.*?-->", "", kommentar, flags=re.DOTALL)
    kennung = fall.get("kennung", fall.get("detail"))
    assert "Alles ruhig." in sichtbar  # Absichtlich unvollständiger Modelltext aus Fake.adapter.
    assert kennung in sichtbar
    assert "Neue Fälle:\n- " + kennung + "\n" in sichtbar
    assert sichtbar.index("Alles ruhig.") < sichtbar.index(kennung)
    assert kommentar.index(kennung) < kommentar.index("<!-- worker-faelle:")
    assert ws.faelle_merkmal("aufraeumen", [fall]) in kommentar
    assert kennung not in chat  # Chat-Ansicht bleibt wie bisher, Ergänzung nur am Ticket.
    assert f.laeufe[0]["art"] == "bericht"


def test_w4_echter_kommentar_ohne_prozess_attrappe_laut_gesperrt(ort):
    with pytest.raises(AssertionError, match="Test-Sperre: kein echter Worker-Ticket-Kommentar"):
        ws.Aussen(ort).ticket_kommentieren(2670, "Darf niemals versandt werden")


@pytest.mark.parametrize("fehler", ["exit", "timeout", "start"])
def test_w4_kommentar_fehler_wird_workerfehler(ort, monkeypatch, fehler):
    import subprocess
    aufrufe = []

    def run(argv, **kw):
        aufrufe.append(argv)
        if fehler == "timeout":
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        if fehler == "start":
            raise OSError("Test: Programm fehlt")
        return subprocess.CompletedProcess(argv, 1, "", "HTTP 502")

    monkeypatch.setattr(ws, "_gh_befehl", lambda: ["fake-gh"])
    monkeypatch.setattr(ws.subprocess, "run", run)
    erwartet = {"exit": "HTTP 502", "timeout": "ohne Antwort", "start": "nicht startbar"}
    with pytest.raises(ws.WorkerFehler, match=erwartet[fehler]):
        ws.Aussen(ort).ticket_kommentieren(2670, "Bericht")
    assert len(aufrufe) == 1  # Keine Wiederholung an der Schreibnaht.


def test_w4_ueberlaenge_im_echten_lauf_behaelt_bericht_ohne_faelle(ort, monkeypatch):
    import worker_ablage as wa
    monkeypatch.setitem(globals(), "AUFTRAG", AUFTRAG.replace(
        "worker_ticket: 1963\n", "meldeziel: 2670\n"))

    class TicketFake(Fake):
        ticket_kommentieren = ws.Aussen.ticket_kommentieren

    def verboten(*args, **kwargs):
        pytest.fail("Überlänge darf keinen Prozess starten")

    monkeypatch.setattr(ws.subprocess, "run", verboten)
    antwort = "Bericht vollständig: " + "ä" * ws.KOMMENTAR_ZEICHEN
    huelle = {"raw_output": antwort, "meta": {"run_status": "ok"}}
    f = TicketFake(ort, skript=dict(SKRIPT_AUS, melden=[FALL_9009]),
                   adapter_antwort=(0, json.dumps(huelle), ""))
    rc, chat = lauf(ort, f)
    assert rc == ws.EXIT_FEHLSCHLAG
    assert "FEHLER" in chat and "nichts gekürzt" in chat and antwort in chat
    lage = wa.lage_lesen()
    assert lage["faelle"] == []
    assert len(lage["laeufe"]) == 1 and lage["laeufe"][0]["art"] == "fehler"
    assert antwort in lage["laeufe"][0]["body"]


@pytest.mark.parametrize("ziel", ["", "0", "-1", "2670 --edit-last", "falsch"])
def test_w4_ungueltiges_meldeziel_laut(ziel):
    text = AUFTRAG.format(modell="nein").replace("worker_ticket: 1963", "meldeziel: " + ziel)
    with pytest.raises(ws.WorkerFehler, match="meldeziel"):
        ws.auftrag_parsen(text, "aufraeumen")


def test_w12_auftragskopf_ideen_feld():
    """`ideen: ja` (W12 E7) braucht urteil_zeile: ja; unbekannte Werte sind laut."""
    kopf = AUFTRAG.format(modell="ja").replace("worker_ticket: 1963\n",
                                               "worker_ticket: 1963\nurteil_zeile: ja\nideen: ja\n")
    assert ws.auftrag_parsen(kopf, "aufraeumen")["ideen"] == "ja"
    ohne_urteil = AUFTRAG.format(modell="ja").replace("worker_ticket: 1963\n",
                                                      "worker_ticket: 1963\nideen: ja\n")
    with pytest.raises(ws.WorkerFehler, match="urteil_zeile"):
        ws.auftrag_parsen(ohne_urteil, "aufraeumen")
    falsch = AUFTRAG.format(modell="ja").replace("worker_ticket: 1963\n",
                                                 "worker_ticket: 1963\nideen: vielleicht\n")
    with pytest.raises(ws.WorkerFehler, match="ideen"):
        ws.auftrag_parsen(falsch, "aufraeumen")


def test_t5_lauf_schreibt_start_marke_zuerst_trocken_nicht(ort):
    import worker_ablage
    rc, _ = lauf(ort, Fake(ort), trocken=True)
    assert rc == 0 and worker_ablage.lage_lesen().get("starts", []) == []
    rc, _ = lauf(ort, Fake(ort))
    assert rc == 0
    (marke,) = worker_ablage.lage_lesen()["starts"]
    assert marke["routine"] == "aufraeumen" and marke["kennung"]


def test_t5_start_marke_kaputt_ist_lauter_fehler(ort, monkeypatch):
    def kaputt(routine):
        raise ws.WorkerFehler("Ablage nicht beschreibbar: Test")
    monkeypatch.setattr(ws, "start_marke_schreiben", kaputt)
    rc, ausgabe = lauf(ort, Fake(ort))
    assert rc == ws.EXIT_FEHLSCHLAG and "Ablage nicht beschreibbar" in ausgabe


# --- #3028 W2 E1: Zusammenfassung der Meldung nach `gruppe`, Raeumungszeile, Schliessen/Marke -----------------
K1 = "tests/t.py::test_a|2026-12-10T00:05:00+00:00"
K2 = "tests/t.py::test_b|2026-12-10T00:05:00+00:00"
GRUPPEN_TEXT = "Gruppe aus drei PRs zu tests/t.py::test_a (ab 00:05 UTC): #11, #12, #13; alle auf Rechner ks-pc-2"


def _e1_fall(nr, gruppe=None, meldung=None):
    fall = {"kennung": "austritt:%d:e%d" % (nr, nr), "nr": nr,
            "grund": "gemeinsame-ursache" if gruppe else "einzel", "detail": "Austritt PR %d" % nr}
    # wie das Skript `schlange`: jeder Fall traegt beide Felder, ohne Gruppe leer
    fall.update(gruppe=gruppe or [], meldung=meldung if gruppe else {})
    return fall


def _e1_daten(melden, geraeumt=()):
    return dict(SKRIPT_AUS, melden=melden, geraeumt=list(geraeumt), uebersprungen=[], warnungen=[])


def _e1_text(melden, geraeumt=()):
    return ws.klartext_bericht(_e1_daten(melden, geraeumt), melden, 0).splitlines()


def test_e1_klartext_gruppe_und_schliessen(ort):
    gruppe3 = [_e1_fall(n, [K1], {K1: GRUPPEN_TEXT}) for n in (11, 12, 13)]
    einzel = _e1_fall(7)
    einzel_zeile = "- #7 einzel: Austritt PR 7"

    # (a) drei neue Faelle gleicher Kette -> genau eine Zeile (ein Fall je PR bleibt in melden)
    zeilen = _e1_text(gruppe3)
    assert zeilen == ["Ungelöst, bitte ansehen (neu):", "- " + GRUPPEN_TEXT, "Nichts geräumt."]

    # (b) Fall ohne `gruppe`: Zeile wie bisher (alter Wortlaut)
    assert _e1_text([einzel]) == ["Ungelöst, bitte ansehen (neu):", einzel_zeile, "Nichts geräumt."]

    # (c) gemischt: Reihenfolge der Faelle bleibt, Gruppe nur einmal
    assert _e1_text([gruppe3[0], einzel, *gruppe3[1:]])[1:3] == ["- " + GRUPPEN_TEXT, einzel_zeile]

    # (d) zwei Ketten gleichen Anzeigetexts, verschiedenes `gruppe` -> zwei Zeilen
    zwei = [_e1_fall(21, [K1], {K1: "Gruppe aus zwei PRs (gekuerzt)"}),
            _e1_fall(22, [K2], {K2: "Gruppe aus zwei PRs (gekuerzt)"})]
    assert _e1_text(zwei)[1:3] == ["- Gruppe aus zwei PRs (gekuerzt)"] * 2

    # (e) ein Fall in zwei Ketten steht in zwei Zeilen
    beide = _e1_fall(31, [K1, K2], {K1: "Kette X", K2: "Kette Y"})
    assert _e1_text([beide])[1:3] == ["- Kette X", "- Kette Y"]

    # (f) Fall mit `gruppe`, aber ohne Text zur Kennung, wird nie still weggelassen
    kaputt = _e1_fall(41, [K1], {})
    assert _e1_text([kaputt])[1] == "- #41 gemeinsame-ursache: Austritt PR 41"

    # (g) `nr: 0` mit `kennung` (Stau, Vollstaendigkeit): Zeile wie bisher, kein Fehler
    voll = {"kennung": "schlange-vollstaendigkeit:2026-12-09T00:00:00+00:00", "nr": 0, "gruppe": [], "meldung": {},
            "grund": "schlange-vollstaendigkeit-unbekannt", "detail": "Nachholfenster ab 2026-12-09"}
    assert _e1_text([voll])[1] == "- #0 schlange-vollstaendigkeit-unbekannt: Nachholfenster ab 2026-12-09"

    # (h) Raeumungszeile hoechstens 300 Zeichen, Rest gezaehlt; kurze Zeile unveraendert
    viele = [{"nr": 1000 + i} for i in range(200)]
    # gekuerzt wird nur in Berichten mit den neuen Fall-Feldern, daher steht ein solcher Fall dabei
    raeumung = [z for z in _e1_text([einzel], viele) if z.startswith("Geräumt:")]
    assert len(raeumung) == 1 and len(raeumung[0]) <= ws.RAEUMUNG_ZEICHEN == 300
    gezeigt = raeumung[0].count("#")
    assert raeumung[0].endswith("… und %d weitere." % (200 - gezeigt)) and gezeigt > 20
    assert _e1_text([], [{"nr": 5}, {"nr": 6}]) == ["Geräumt: #5, #6."]

    # (i) 9d, voller Starter-Pfad: viele Schliessungen + neue Gruppe im selben Takt -> die Gruppenzeile
    # steht im ERGEBNIS-Block (nicht in der "weggelassen"-Zaehlung); Raeumungszeile im Bericht <= 300.
    f = Fake(ort, modell="nein", skript=_e1_daten(gruppe3, viele))
    rc, ausgabe = lauf(ort, f)
    assert rc == 0
    block = ausgabe[ausgabe.index("ERGEBNIS · "):].splitlines()
    assert "- " + GRUPPEN_TEXT in block
    assert block.index("- " + GRUPPEN_TEXT) < next(i for i, z in enumerate(block) if z.startswith("Geräumt:"))
    gespeichert = [z for z in f.laeufe[0]["body"].splitlines() if z.startswith("Geräumt:")]
    assert len(gespeichert) == 1 and len(gespeichert[0]) <= 300
    assert f.laeufe[0]["body"].count("Gruppe aus drei PRs") == 1
    assert "melden 3" in f.laeufe[0]["body"]          # gezaehlt werden Faelle, nicht Zeilen


def test_e1_klartext_alte_routinen_unveraendert():
    """Bericht ohne `gruppe`/`meldung`: alte Reihenfolge, ungekuerzte Raeumungszeile (Stand 4e8a149150)."""
    nummern = range(1000, 1100)
    neue = [{"nr": 7, "grund": "ungesichert", "detail": "1 fremde Datei"}]
    daten = dict(SKRIPT_AUS, melden=neue, geraeumt=[{"nr": n} for n in nummern],
                 uebersprungen=[{"nr": 1301, "grund": "offen"}], warnungen=[{"nr": 8, "text": "w"}])
    assert ws.klartext_bericht(daten, neue, 2) == "\n".join([
        "Geräumt: " + ", ".join("#%d" % n for n in nummern) + ".",
        "Übersprungen (kein Handlungsbedarf): #1301 offen.",
        "Ungelöst, bitte ansehen (neu):",
        "- #7 ungesichert: 1 fremde Datei",
        "Bereits im letzten Bericht gemeldet (nicht erneut): 2 Fall/Fälle bleiben offen.",
        "Warnungen: #8 w."])


class SchlangeFake(Fake):
    """Starter-Fake, dessen festes Skript das echte `worker_schlange` gegen eine Fake-Welt rechnet."""

    def __init__(self, root, welt):
        super().__init__(root, modell="nein")
        self.welt, self.jetzt = welt, None

    def git(self, *args):
        if args[:1] == ("show",):
            # V7 (Nachtrag Luecke 6 U1 #5029): der Auftragstext ist Eingabe; Kopie unter tests/fixtures statt docs/worker (Papier)
            auftrag = Path(__file__).resolve().parent / "fixtures" / "worker_vorlagen" / "docs" / "worker" / "schlange.md"
            return auftrag.read_text(encoding="utf-8")
        return super().git(*args)

    def festes_skript(self, skript_pfad, nur_pruefen):
        import test_worker_schlange as welt_tests
        assert Path(skript_pfad).name == "worker_schlange.py"
        bericht = welt_tests.takt(self.welt, self.jetzt, nur_pruefen)
        return json.loads(json.dumps(dict(bericht, nur_pruefen=nur_pruefen)))


def test_e1_prueflauf_ueber_starter_merkmal_stabil(ort):
    """Echter Lauf, Prueflauf, echter Lauf ueber `starten`: das Faelle-Merkmal des Pruefberichts gleicht dem des
    Vorberichts, der naechste echte Lauf meldet nur den neuen Austritt."""
    import test_worker_schlange as sw
    import worker_ablage
    (ort / "scripts" / "worker_schlange.py").write_text("# x", encoding="utf-8")
    welt = sw.Welt()
    fake = SchlangeFake(ort, welt)

    def starte(jetzt, nur_pruefen=False):
        fake.jetzt, ausgabe = jetzt, []
        rc = ws.starten("schlange", False, root=ort, main_root=ort, aussen=fake, heute=HEUTE,
                        ausgabe=ausgabe.append, nur_pruefen=nur_pruefen)
        assert rc == 0, ausgabe
        body = fake.laeufe[-1]["body"]
        return body, re.findall(r"<!-- worker-faelle: schlange .*? -->", body)

    welt.austritt(3358, sw.JETZT - 20 * sw.MIN)
    _, vor_merkmal = starte(sw.JETZT)
    marke = worker_ablage.marke_lesen()
    welt.austritt(3359, sw.JETZT + 10 * sw.MIN, tests=("tests/test_neu.py::test_n",))
    pruef, pruef_merkmal = starte(sw.JETZT + 30 * sw.MIN, nur_pruefen=True)
    assert len(vor_merkmal) == 1 and "austritt:3358:" in vor_merkmal[0]
    assert pruef_merkmal == vor_merkmal
    assert " · melden 0 · " in pruef and worker_ablage.marke_lesen() == marke
    echt, echt_merkmal = starte(sw.JETZT + 60 * sw.MIN)
    assert " · melden 1 · " in echt and "austritt:3358:" in echt_merkmal[0] and "austritt:3359:" in echt_merkmal[0]


def test_e1_pruefe_ergebnis_neue_felder():
    ok = _e1_daten([_e1_fall(1, [K1], {K1: "x"})])
    ws.pruefe_ergebnis(dict(ok, schliessen=["a"], marke_bis="2026-12-10T10:00:00Z"))
    ws.pruefe_ergebnis(ok)
    for schlecht in ({"schliessen": "a"}, {"schliessen": [""]}, {"schliessen": [1]},
                     {"marke_bis": "2026-12-10T10:00:00"}, {"marke_bis": "gestern"}, {"marke_bis": 5}):
        with pytest.raises(ws.WorkerFehler):
            ws.pruefe_ergebnis(dict(ok, **schlecht))
    for schlecht in ({"gruppe": "K1"}, {"gruppe": [""]}, {"meldung": "text"}):
        with pytest.raises(ws.WorkerFehler):
            ws.pruefe_ergebnis(dict(ok, melden=[dict(_e1_fall(1), **schlecht)]))


def test_e1_schliessen_und_marke_gehen_nur_im_bericht_pfad_in_die_ablage(ort):
    import worker_ablage
    offen = {"kennung": "stau:S1:2026-12-10T00:00:00+00:00", "nr": 0, "grund": "stau", "detail": "6 PRs"}
    assert lauf(ort, Fake(ort, modell="nein", skript=_e1_daten([offen])))[0] == 0
    assert worker_ablage.marke_lesen() is None
    zu = dict(_e1_daten([]), schliessen=[offen["kennung"]], marke_bis="2026-12-10T10:00:00Z")
    # Trockenlauf und Skriptfehler: keine Marke, keine Schliessung.
    assert lauf(ort, Fake(ort, modell="nein", skript=dict(zu)), trocken=True)[0] == 0
    assert lauf(ort, Fake(ort, modell="nein", skript=ws.WorkerFehler("kaputt")))[0] == ws.EXIT_FEHLSCHLAG
    assert worker_ablage.marke_lesen() is None
    assert [f["offen"] for f in worker_ablage.faelle_lesen("aufraeumen")] == [1]
    # Echter Bericht: beides atomar mit der Ablage; die Felder stehen nicht im Klartext-Bericht.
    f = Fake(ort, modell="nein", skript=dict(zu))
    assert lauf(ort, f)[0] == 0
    assert worker_ablage.marke_lesen() == "2026-12-10T10:00:00+00:00"
    assert [x["offen"] for x in worker_ablage.faelle_lesen("aufraeumen")] == [0]
    assert "marke_bis" not in f.laeufe[0]["body"] and "schliessen" not in f.laeufe[0]["body"]


@pytest.mark.parametrize("text", ["MERGIFY_KEY=ATTRAPPE-KEIN-SCHLUESSEL-ATTRAPPE-KEIN-SCHLUESSEL",
                                  "Fehler: MERGIFY_KEY: abc123",
                                  "Bearer ATTRAPPE-KEIN-SCHLUESSEL-ATTRAPPE-KEIN-SCHLUESSEL"])
def test_e1_fehlertext_schwaerzt_mergify_schluessel(text):
    ausgabe, n = ws.fehlertext_schwaerzen("HTTP 401\n" + text + "\nEnde")
    assert n >= 1 and "abc" not in ausgabe and "HTTP 401" in ausgabe and "Ende" in ausgabe
    assert ws.fehlertext_schwaerzen("MERGIFY_KEY fehlt in der Umgebung") == ("MERGIFY_KEY fehlt in der Umgebung", 0)


def test_w13_runde4_rueckfall_steht_vor_langem_modelltext():
    daten = {"melden": [{"nr": 0, "grund": "wackler-rueckfall", "detail": "t::a", "fix_commit": "abcdef123456",
                         "rueckfall_am": "2026-11-20T00:00:00Z", "lauf": 5},
                        {"nr": 0, "grund": "wackler-verdacht", "detail": "t::b"}]}
    voran = "\n".join(ws.wackler_hinweise(daten))
    modell = "\n".join("Modellzeile %d" % i for i in range(40))
    zeilen, _, _ = ws._kernzeilen(voran + "\n\n" + modell, False)
    assert zeilen[0].startswith("Rückfall nach Fix: t::a") and "Wiederholt rot" in zeilen[1]
    assert "Rückfall nach Fix" not in ws.feste_hinweise(daten, ohne_wackler=True)
    assert "Rückfall nach Fix" in ws.feste_hinweise(daten)


def test_langfuse_sicherung_aufraeumen_null_anzahl_zwei(monkeypatch):
    """#4402 E4: wochentlicher Takt -> Alters-Aufraeumen aus (0), nur die Anzahl-Regel (2) raeumt; Ablage fest G:."""
    import shutil
    import ks_paths
    aufrufe = []

    class Aussen:
        letzte_zeilen = []
        aeltere_zeilen = 0

        def durchreichen(self, argv):
            aufrufe.append(list(argv))
            return 0

    monkeypatch.delenv("KS_LANGFUSE_ABLAGE", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: "PWSH")
    monkeypatch.setattr(ws, "_lauf_eintragen", lambda *a, **k: 0)
    assert ws.langfuse_sicherung(Aussen()) == 0
    aufruf = next(a for a in aufrufe if str(a[0]) == "PWSH")
    assert aufruf[aufruf.index("-AufraeumenTage") + 1] == "0"
    assert aufruf[aufruf.index("-AufbewahrenAnzahl") + 1] == "2"
    assert aufruf[aufruf.index("-Ablage") + 1] == "G:/Sicherungen/langfuse" == ks_paths.langfuse_sicherung_ablage()

