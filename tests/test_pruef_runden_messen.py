"""W4: echte Buch-Dateien im Wegwerf-Ort, nur Spuren-Netzgrenze ersetzt."""
import io
import json
from types import SimpleNamespace

import pytest

from scripts import pruef_runden as pr
import spuren_backend as sb


@pytest.fixture
def welt(tmp_path, monkeypatch):
    ordner = tmp_path / "buch"
    ordner.mkdir()
    papier = tmp_path / "PLAN.md"
    papier.write_text("# Plan\n", encoding="utf-8")
    monkeypatch.setattr(pr, "git_orte", lambda: (tmp_path, ordner))
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([], False))

    def buch(pid="p1", art="plan", ticket="ticket-42", stufe="leicht"):
        return pr.Buch(art, [papier], papier, pid, "", ticket=ticket, stufe=stufe,
                       uhr=lambda: "2026-11-19T00:00:00+00:00")
    return buch


# W13 E8a notwendigkeit: muss. Abhaengigkeiten: git_orte -> Buchdateien ->
# runden_je_plan -> cockpit_quellen; andere Buch-Leser/Schreiber: leer.
def _e8a_buch(welt, pid='e8a', *, art='plan', ticket='ticket-42'):
    b = welt(pid, art=art, ticket=ticket)
    b.eintrag['plan_doc'] = 'PLAN.md'
    b.beenden(0, [{'adapter_exit': 0, 'returncode': 0, 'verdict': 'GO', 'model': 'fixture'}])
    return b


def _e8a_spur(monkeypatch):
    echt = pr._lauf_lesen
    gelesen = []
    def lesen(p):
        gelesen.append(p.name)
        return echt(p)
    monkeypatch.setattr(pr, '_lauf_lesen', lesen)
    return gelesen


def test_e8a_zweiter_aufruf_oeffnet_keine_datei(welt, monkeypatch):
    _e8a_buch(welt)
    erwartet = pr.runden_je_plan()
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan() == erwartet
    assert gelesen == []


def test_e8a_geaenderte_und_geloeschte_datei(welt, monkeypatch):
    b = _e8a_buch(welt)
    c = _e8a_buch(welt, 'anderes', ticket='ticket-43')
    _e8a_buch(welt, 'unveraendert', art='audit')
    assert pr.runden_je_plan()['freigegeben'] == 2
    b.eintrag.update(alle_go=False, hans_go='geaendert')
    b.schreiben()
    c.pfad.unlink()  # Nur synthetische Buchdatei in tmp_path.
    gelesen = _e8a_spur(monkeypatch)
    aus = pr.runden_je_plan()
    assert gelesen == [b.pfad.name]
    assert aus['freigegeben'] == 0 and aus['offen'] == 1


def test_e8a_kompakt_gleich_voll_lesen(welt, monkeypatch):
    _e8a_buch(welt)
    _e8a_buch(welt, 'audit', art='audit', ticket=None)
    b = _e8a_buch(welt, 'test')
    b.eintrag['plan_doc'] = '../../pytest-of-fixture/PLAN.md'
    b.schreiben()
    _, ordner = pr.git_orte()
    voll = [pr._lauf_lesen(p) for p in ordner.glob('*.json')]
    erwartet = pr._runden_rechnen(
        [l for l in voll if not pr._test_eintrag(l) and l['ticket'] is not None],
        min(l['start'] for l in voll))
    kalt = pr.runden_je_plan()
    assert kalt == erwartet
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan() == erwartet
    assert kalt['runden'] == [1] and kalt['offen'] == 0
    assert gelesen == []
    _, ordner = pr.git_orte()
    speicher = json.loads(ordner.with_name('ks_pruef_runden_verdichtet.json').read_text(encoding='utf-8'))
    assert 'kette' not in json.dumps(speicher)


@pytest.mark.parametrize('roh', ['kaputt', '{"form": -1}',
                                '{"form": 1, "dateien": {"x": []}}', 'fremde-form'])
def test_e8a_kaputter_speicher_wird_neu_gebaut(welt, monkeypatch, roh):
    _e8a_buch(welt)
    erwartet = pr.runden_je_plan()
    _, ordner = pr.git_orte()
    pfad = ordner.with_name('ks_pruef_runden_verdichtet.json')
    if roh == 'fremde-form':
        # W13 E8a: passende Dateimerkmale, aber falsches Ergebnis aus fremder Form.
        speicher = json.loads(pfad.read_text(encoding='utf-8'))
        speicher['form'] = pr.RUNDEN_SPEICHER_FORM + 1
        speicher['dateien']['e8a.json'][3]['alle_go'] = False
        roh = json.dumps(speicher)
    pfad.write_text(roh, encoding='utf-8')
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan() == erwartet
    assert gelesen == ['e8a.json']
    assert pfad.read_text(encoding='utf-8') != roh


def test_e8a_kaputte_buchdatei_bleibt_fehler(welt):
    b = _e8a_buch(welt)
    pr.runden_je_plan()
    b.pfad.write_text('{"kaputt": true}', encoding='utf-8')
    with pytest.raises(ValueError):
        pr.runden_je_plan()


@pytest.mark.parametrize('sichern_scheitert', [False, True])
def test_e8a_zeitgrenze_x_von_y_und_weiter(welt, monkeypatch, capsys, sichern_scheitert):
    _e8a_buch(welt)
    _e8a_buch(welt, 'zweites', ticket='ticket-43')
    with monkeypatch.context() as patch:
        patch.setattr(pr, 'RUNDEN_LESEZEIT_S', 0)
        with pytest.raises(pr.BuchWirdEingelesen, match='Buch wird eingelesen: 0 von 2'):
            pr.runden_je_plan()
    # Uhr statt Warten: nach der ersten Datei ist die Lesezeit aufgebraucht.
    echt = pr._lauf_lesen
    ersetzen = pr.os.replace
    sicherungen = []
    def ersetzen_mit_fehler(quelle, ziel):
        sicherungen.append(ziel)
        if sichern_scheitert and len(sicherungen) == 1:
            raise OSError('Fixture: Zwischensichern fehlgeschlagen')
        return ersetzen(quelle, ziel)
    monkeypatch.setattr(pr.os, 'replace', ersetzen_mit_fehler)
    uhr = [0.0]
    def lesen(p):
        lauf = echt(p)
        uhr[0] += 21
        return lauf
    monkeypatch.setattr(pr, '_lauf_lesen', lesen)
    import time
    monkeypatch.setattr(time, 'monotonic', lambda: uhr[0])
    with pytest.raises(pr.BuchWirdEingelesen, match='Buch wird eingelesen: 1 von 2'):
        pr.runden_je_plan()
    _, ordner = pr.git_orte()
    speicher = json.loads(ordner.with_name('ks_pruef_runden_verdichtet.json').read_text(encoding='utf-8'))
    # W13 E8a: auch nach fehlgeschlagenem Zwischensichern abschliessend sichern.
    assert len(speicher['dateien']) == 1
    assert len(sicherungen) == (2 if sichern_scheitert else 1)
    fehler = capsys.readouterr().err
    assert ('Runden-Speicher nicht geschrieben' in fehler) is sichern_scheitert
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan()['freigegeben'] == 2
    assert len(gelesen) == 1


def test_e8a_verschwundene_datei_ist_fehler(welt, monkeypatch):
    b = _e8a_buch(welt)
    echt = pr._lauf_lesen
    def lesen(p):
        p.unlink()  # Nur Fixture-Datei, nach Liste/Stat, vor Oeffnen.
        return echt(p)
    monkeypatch.setattr(pr, '_lauf_lesen', lesen)
    with pytest.raises(OSError):
        pr.runden_je_plan()
    monkeypatch.setattr(pr, '_lauf_lesen', echt)
    assert not b.pfad.exists()
    assert pr.runden_je_plan()['freigegeben'] == 0


def test_e8a_aelterer_speicher_ueber_neuerem(welt, monkeypatch):
    b = _e8a_buch(welt)
    pr.runden_je_plan()
    _, ordner = pr.git_orte()
    pfad = ordner.with_name('ks_pruef_runden_verdichtet.json')
    alt = pfad.read_bytes()
    b.eintrag.update(alle_go=False, hans_go='neuer')
    b.schreiben()
    neu = pr.runden_je_plan()
    pfad.write_bytes(alt)
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan() == neu
    assert neu['offen'] == 1 and neu['freigegeben'] == 0
    assert gelesen == [b.pfad.name]


def test_e8a_ersetzt_zwischen_erfassen_und_oeffnen(welt, monkeypatch):
    b = _e8a_buch(welt)
    _e8a_buch(welt, 'unveraendert', art='audit')
    echt = pr._lauf_lesen
    def lesen(p):
        if p == b.pfad:
            b.eintrag.update(alle_go=False, hans_go='ersetzt und andere Groesse')
            b.schreiben()
        return echt(p)
    monkeypatch.setattr(pr, '_lauf_lesen', lesen)
    assert pr.runden_je_plan()['offen'] == 1
    monkeypatch.setattr(pr, '_lauf_lesen', echt)
    gelesen = _e8a_spur(monkeypatch)
    assert pr.runden_je_plan()['offen'] == 1
    assert gelesen == [b.pfad.name]


@pytest.mark.parametrize('wertbar', [False, True])
def test_e8a_unbekannte_stufe_verwirft_speicher_nicht(welt, monkeypatch, wertbar):
    # RED: fremder Stufentext verwirft heute auch einen gesunden Speicher.
    b = _e8a_buch(welt)
    b.eintrag.update(stufe='anderer-code-stand', exit=0 if wertbar else 3)
    b.schreiben()
    if wertbar:
        # Voll-Lesen meldet fuer eine wertbare unbekannte Stufe weiterhin KeyError.
        with pytest.raises(KeyError):
            pr.runden_je_plan()
    else:
        erwartet = pr.runden_je_plan()
    gelesen = _e8a_spur(monkeypatch)
    if wertbar:
        with pytest.raises(KeyError):
            pr.runden_je_plan()
    else:
        assert pr.runden_je_plan() == erwartet
    assert gelesen == []


def test_e8a_gesperrter_speicher_wird_nicht_ueberschrieben(welt, monkeypatch):
    # RED: PermissionError wird heute als kaputter Inhalt behandelt und ersetzt.
    _e8a_buch(welt)
    erwartet = pr.runden_je_plan()
    _, ordner = pr.git_orte()
    pfad = ordner.with_name('ks_pruef_runden_verdichtet.json')
    vorher = pfad.read_bytes()
    from pathlib import Path
    echt = Path.read_text
    gelesen = _e8a_spur(monkeypatch)
    with monkeypatch.context() as patch:
        def lesen(p, *a, **kw):
            if p == pfad:
                raise PermissionError('Fixture: kurz gesperrt')
            return echt(p, *a, **kw)
        patch.setattr(Path, 'read_text', lesen)
        with pytest.raises(PermissionError):
            pr.runden_je_plan()
    assert pfad.read_bytes() == vorher
    assert gelesen == []
    assert pr.runden_je_plan() == erwartet


def huelle(pid, art="plan", **meta):
    return {"extra": {"metadata": dict(meta, pruefung_id=pid, pruef_art=art)}}


def test_runden_je_plan_zaehlt_fassungen(welt):
    """W10 H2: jede Freigabe endet eine Kette, offene/Test-Ketten nicht im Mittel.

    Nächster Test test_audit_schreibt_messzeile_ohne_warnrunde zählt Läufe,
    nicht Fassungen/Ketten. Fängt wiederholte Freigaben desselben Papiers.
    """
    for i, go in enumerate((False, False, True, False, True, False)):
        b = welt(str(i))
        b.eintrag.update(hash=str(i), start=f'2026-11-19T00:0{i}:00+00:00')
        b.beenden(0 if go else 2, [{'adapter_exit': 0, 'returncode': 0,
            'verdict': 'GO' if go else 'NO-GO', 'model': 'fixture'}])
    test = welt('test')
    test.eintrag['plan_doc'] = '../../pytest-of-fixture/PLAN.md'
    test.beenden(0, [{'adapter_exit': 0, 'returncode': 0, 'verdict': 'GO', 'model': 'fixture'}])
    d = pr.runden_je_plan()
    assert d['runden'] == [3, 2]
    assert d['mittel'] == d['median'] == 2.5
    assert d['freigegeben'] == 2 and d['offen'] == 1
    assert d['beginn'].startswith('2026-11-19')


def test_runden_je_plan_mehrpapier_laeufe_bleiben_eine_kette(welt):
    """Audit Runde 3: je (Ticket, Plan-Papier), nicht je Papiermenge.

    Nächster Test test_runden_je_plan_zaehlt_fassungen hat nur Einzelpapier;
    dieser fängt die künstliche offene Kette bei wechselnden Begleitpapieren.
    """
    for i, go in enumerate((False, False, True)):
        b = welt(f'mehrpapier-{i}')
        b.eintrag.update(hash=str(i), start=f'2026-11-19T00:0{i}:00+00:00')
        if i == 0:
            b.eintrag['kette']['papiere'].append('ENTWURF_Karte.md')
        b.beenden(0 if go else 2, [{'adapter_exit': 0, 'returncode': 0,
            'verdict': 'GO' if go else 'NO-GO', 'model': 'fixture'}])
    d = pr.runden_je_plan()
    assert d['runden'] == [3]
    assert d['mittel'] == d['median'] == 3
    assert d['freigegeben'] == 1 and d['offen'] == 0


def test_runden_je_plan_beginn_auch_ohne_ticket(welt):
    """Audit Runde 3: „Gezählt seit“ = frühester Buch-Eintrag überhaupt.

    Nächster Test test_runden_je_plan_zaehlt_fassungen hat nur Ticket-Einträge;
    dieser fängt ein fälschlich auf den ersten Ticket-Lauf verkürztes Datum.
    """
    alt = welt('buchbeginn', art='kontra', ticket=None)
    alt.eintrag['start'] = '2026-11-12T16:17:30+00:00'
    alt.schreiben()
    b = welt('plan-spaeter')
    b.beenden(0, [{'adapter_exit': 0, 'returncode': 0, 'verdict': 'GO', 'model': 'fixture'}])
    d = pr.runden_je_plan()
    assert d['beginn'] == alt.eintrag['start']
    assert d['runden'] == [1] and d['offen'] == 0


def test_audit_schreibt_messzeile_ohne_warnrunde(welt):
    for nr in range(4):
        b = welt(str(nr), "audit")
        b.schreiben()
        b.beenden(2, [{"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO", "model": "test"}])
        assert b.erlaubt() and b.runde == "nicht angewandt"
        assert b.zustand["hashes"] == set()
    plan = welt("neu")
    assert plan.runde == "1" and plan.erlaubt()
    m = pr.messen("42")
    assert m["arten"]["audit"]["buch"] == 4
    assert m["messgroesse_z5"] == 4


@pytest.mark.parametrize("repo_ort", ["temp", "arbeitskopie"])
def test_audit_schreibweg_gibt_ticket_stufe_mit_und_ruft_warnung_nie(
        welt, tmp_path, monkeypatch, repo_ort):
    import gegencheck as gc
    import pruef_runden as buch_modul
    # Wie im Graph: Prompt im echten Temp-Ort, Repo in der Arbeitskopie.
    # Auf diesem Windows-Setup sind das C: und G:. Nur das Buch wird umgelenkt.
    repo = tmp_path if repo_ort == "temp" else pr.Path(__file__).resolve().parents[1]
    monkeypatch.setattr(buch_modul, "git_orte", lambda: (repo, tmp_path / "buch"))
    monkeypatch.setattr(gc, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))

    def verboten(*a):
        pytest.fail("Audit darf erlaubt/warntext nicht aufrufen")

    def modellwahl(*a):
        raise ValueError("Test-Ende an Modellgrenze")

    monkeypatch.setattr(buch_modul.Buch, "erlaubt", verboten)
    monkeypatch.setattr(buch_modul.Buch, "warntext", verboten)
    monkeypatch.setattr(gc, "_pruefkarte", modellwahl)
    args = SimpleNamespace(native="claude", prompt_file=str(tmp_path / "PLAN.md"),
                           pruef_art="audit", welle_id="ticket-42", pruef_stufe="leicht")
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    eintraege = list((tmp_path / "buch").glob("*.json"))
    assert len(eintraege) == 1
    lauf = pr._lauf_lesen(eintraege[0])
    assert (lauf["art"], lauf["ticket"], lauf["stufe"]) == ("audit", "ticket-42", "leicht")
    papier = tmp_path / "PLAN.md"
    erwarteter_pfad = (papier.as_posix() if papier.drive.casefold() != repo.drive.casefold()
                       else pr.Path(pr.os.path.relpath(papier, repo)).as_posix())
    assert lauf["kette"] == {"art": "audit", "papiere": [erwarteter_pfad]}
    assert lauf["plan_doc"] == erwarteter_pfad
    assert lauf["hash"] == pr.fassungs_hash([papier], repo)


def test_alt_lesbar_und_ueber_langfuse_id_zugeordnet(welt, monkeypatch):
    b = welt(ticket=None, stufe=None)
    b.schreiben()
    alt = dict(b.eintrag)
    for feld in ("ticket", "stufe", "klassen"):
        del alt[feld]
    b.pfad.write_text(json.dumps(alt), encoding="utf-8")
    gelesen = pr._lauf_lesen(b.pfad)
    assert all(gelesen[f] is None for f in ("ticket", "stufe", "klassen"))
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([huelle("p1"), huelle("p1")], False))
    m = pr.messen("42")
    assert m["arten"]["plan"]["buch"] == m["arten"]["plan"]["langfuse"] == 1
    assert m["arten"]["plan"]["huellen"] == 2
    assert m["eintraege"][0]["zuordnung"] == "Langfuse.pruefung_id"
    assert any("Fehlende Klassen: 1" in l for l in m["luecken"])


@pytest.mark.parametrize("pfad", ["../../pytest-of-hans/pytest-1/PLAN.md",
                                    r"C:\Temp\pytest-of-hans\pytest-1\PLAN.md"])
def test_pytest_ausgeblendet_und_gezaehlt(welt, pfad):
    b = welt()
    b.eintrag["plan_doc"] = pfad
    b.schreiben()
    m = pr.messen("42")
    assert m["ausgeblendete_tests"] == 1
    assert m["arten"]["plan"]["buch"] == 0
    assert any("Test-Einträge (gesamtes Buch): 1" in l for l in m["luecken"])


def test_abweichung_auch_bei_gleicher_anzahl(welt, monkeypatch, capsys):
    welt().schreiben()
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([huelle("anders")], False))
    assert pr.main(["messen", "--ticket", "42", "--json"]) == 0
    m = json.loads(capsys.readouterr().out)
    assert m["arten"]["plan"]["nur_buch"] == ["p1"]
    assert m["arten"]["plan"]["nur_langfuse"] == ["anders"]
    assert any("Abweichung Buch gegen Langfuse plan" in l for l in m["luecken"])


def test_messen_text_in_cp1252_strom(welt, monkeypatch):
    welt().schreiben()
    # Auch dynamische Messdaten koennen Zeichen ausserhalb von cp1252 enthalten.
    pid = "anders-\u2194"
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([huelle(pid)], False))
    with io.BytesIO() as puffer:
        with io.TextIOWrapper(puffer, encoding="cp1252") as strom:
            with monkeypatch.context() as patch:
                patch.setattr(pr.sys, "stdout", strom)
                assert pr.main(["messen", "--ticket", "42"]) == 0
                strom.flush()
                out = puffer.getvalue().decode("utf-8")
            assert strom.encoding == "utf-8"
            assert strom.errors == "replace"
            assert "Abweichung Buch gegen Langfuse plan: Buch 1, Langfuse 1" in out
            assert pid in out


@pytest.mark.parametrize("art", [None, "", "unbekannt"])
def test_ohne_art_zaehlt_leer_und_adapter_platzhalter(welt, monkeypatch, art):
    daten = [huelle("ohne-art", art), huelle("mit-art", "plan"),
             {"extra": {"metadata": {"pruefung_id": "fehlende-art"}}}]
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: (daten, False))
    m = pr.messen("42")
    assert m["nebenzahlen"]["ohne_art"] == 2
    assert m["arten"]["plan"]["langfuse"] == 1
    assert "Langfuse-Hüllen ohne_art: 2 (keine Sollzahl)" in m["luecken"]


def test_langfuse_ausfall_exit_null_mit_luecke(welt, monkeypatch, capsys):
    welt().schreiben()

    def ausfall(*a, **k):
        raise sb.SpurenBackendFehler("Dienst offline")

    monkeypatch.setattr(sb, "laeufe_der_welle", ausfall)
    assert pr.main(["messen", "--ticket", "42"]) == 0
    out = capsys.readouterr().out
    assert "nicht gemessen: Dienst offline" in out
    assert "Lücke: Langfuse nicht gemessen: Dienst offline" in out
    assert "Messgröße Z5: plan + audit = 1" in out


def test_abgeschnitten_nie_als_sollzahl(welt, monkeypatch):
    welt().schreiben()
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([huelle("p1")], True))
    m = pr.messen("42")
    assert m["arten"]["plan"]["langfuse"] is None
    assert m["abgeschnitten"]
    assert any("abgeschnitten" in l for l in m["luecken"])


@pytest.mark.parametrize("roh,erwartet", [
    ("EINWAND: a.py:1 — falsch\nHINWEIS: b.py:2 — Rand\nEINWAND: c.py:3 — falsch",
     {"EINWAND": 2, "HINWEIS": 1}),
    ("- **HINWEIS**: a.py:1 — Rand", {"EINWAND": 0, "HINWEIS": 1}),
    ("VERDIKT: GO", None),
])
def test_klassen_bei_beenden(welt, roh, erwartet):
    b = welt()
    b.schreiben()
    assert pr._lauf_lesen(b.pfad)["klassen"] is None
    b.beenden(0, [{"adapter_exit": 0, "returncode": 0, "verdict": "GO",
                   "model": "test", "raw_output": roh}])
    assert pr._lauf_lesen(b.pfad)["klassen"] == erwartet


def test_nebenzahlen_nie_sollzahl(welt, monkeypatch):
    welt().schreiben()
    daten = [huelle("p1", pruef_versuch="0"), huelle("p1", pruef_versuch="1"), huelle(None, "audit"),
             huelle("g", "go_sichtung"), huelle(None, None)]
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: (daten, False))
    m = pr.messen("42")
    assert m["arten"]["plan"]["langfuse"] == 1
    assert m["arten"]["audit"]["langfuse"] == 0
    assert m["nebenzahlen"]["ohne_pruefung_id"] == 2
    assert m["nebenzahlen"]["ohne_art"] == 1
    assert m["nebenzahlen"]["go_sichtung"] == 1
    assert m["nebenzahlen"]["ersatz_versuche"] == 1


@pytest.mark.parametrize("art", ["plan", "audit"])
@pytest.mark.parametrize("marke_im_ende", [True, False])
def test_gekuerzte_prueferantwort_macht_gesamtklassen_unbekannt(welt, art, marke_im_ende):
    import gegencheck as gc

    # Echte Kürzung am Produktionswert, kein nachgebauter Kürzungs-Stub.
    roh = "EINWAND: anfang.py:1 — fehlt nach Kürzung\n" + "x" * gc.RAW_OUTPUT_MAX
    roh += "\nHINWEIS: ende.py:2 — erhalten\n" if marke_im_ende else "\n"
    roh += "VERDIKT: NO-GO"
    gekuerzt = gc._judge({"cli": "test", "model": "test", "adapter_exit": 0,
                         "returncode": 0, "raw_output": roh})
    assert gekuerzt["raw_output_truncated"] is True
    assert "anfang.py" not in gekuerzt["raw_output"]
    voll = gc._judge({"cli": "test", "model": "test", "adapter_exit": 0,
                     "returncode": 0,
                     "raw_output": "EINWAND: voll.py:1 — erhalten\nVERDIKT: NO-GO"})
    b = welt(art=art)
    b.schreiben()
    b.beenden(2, [voll, gekuerzt])
    gelesen = pr._lauf_lesen(b.pfad)
    assert gelesen["klassen"] is None
    assert gelesen["ende"] and gelesen["exit"] == 2
    m = pr.messen("42")
    assert m["arten"][art]["buch"] == 1
    assert any("Fehlende Klassen: 1 (p1)" in l for l in m["luecken"])


def test_ungekuerzte_antworten_mit_explizitem_marker_zaehlen(welt):
    b = welt()
    b.beenden(2, [{"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                   "model": "test", "raw_output_truncated": False,
                   "raw_output": "EINWAND: a.py:1 — falsch\nHINWEIS: b.py:2 — Rand"}])
    assert pr._lauf_lesen(b.pfad)["klassen"] == {"EINWAND": 1, "HINWEIS": 1}


@pytest.mark.parametrize("art", ["plan", "audit"])
@pytest.mark.parametrize("fehler", [
    {"adapter_exit": 1}, {"returncode": 1}, {"verdict": "UNKLAR"},
])
def test_ausgefallener_pruefer_macht_gesamtklassen_unbekannt(welt, art, fehler):
    voll = {"adapter_exit": 0, "returncode": 0, "verdict": "GO", "model": "test",
            "raw_output": "HINWEIS: a.py:1 — Rand"}
    b = welt(art=art)
    b.beenden(1, [voll, dict(voll, **fehler)])
    assert pr._lauf_lesen(b.pfad)["klassen"] is None
    m = pr.messen("42")
    assert m["arten"][art]["buch"] == 1
    assert "Fehlende Klassen: 1 (p1)" in m["luecken"]


@pytest.mark.parametrize("befehl", ["messen", "ausgangswert"])
def test_ticket_mit_fuehrender_null_bleibt_zugeordnet(welt, capsys, befehl):
    welt(ticket="ticket-0597").schreiben()
    argument = "--ticket" if befehl == "messen" else "--tickets"
    assert pr.main([befehl, argument, "0597", "--json"]) == 0
    ergebnis = json.loads(capsys.readouterr().out)
    if befehl == "ausgangswert":
        assert ergebnis["tickets"] == ["0597"]
        assert ergebnis["median"] == ergebnis["maximum"] == 1
        ergebnis = ergebnis["messungen"][0]
    assert ergebnis["ticket"] == "ticket-0597"
    assert ergebnis["arten"]["plan"]["buch"] == ergebnis["messgroesse_z5"] == 1
    assert ergebnis["eintraege"][0]["zuordnung"] == "ticket"


def test_explizit_fremdes_ticket_nicht_per_spuren_ueberschreiben(welt, monkeypatch):
    welt(ticket="ticket-99").schreiben()
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda *a, **k: ([huelle("p1")], False))
    assert pr.messen("42")["arten"]["plan"]["buch"] == 0


def test_ausgangswert_liste_quelle_median_maximum(welt, capsys):
    welt().schreiben()
    welt("a1", "audit").schreiben()
    welt("a2", "audit", ticket="ticket-43").schreiben()
    assert pr.main(["ausgangswert", "--tickets", "42,43,44", "--json"]) == 0
    m = json.loads(capsys.readouterr().out)
    assert m["tickets"] == ["42", "43", "44"] and m["ticket_zahl"] == 3
    assert m["quelle"] == "vom Aufrufer übergeben"
    assert m["median"] == 1 and m["maximum"] == 2
    assert [e["messgroesse_z5"] for e in m["messungen"]] == [2, 1, 0]


def test_buch_defekt_ist_keine_gemessene_null(welt, tmp_path, capsys):
    (tmp_path / "buch" / "defekt.json").write_text("{", encoding="utf-8")
    assert pr.main(["ausgangswert", "--tickets", "42", "--json"]) == 0
    m = json.loads(capsys.readouterr().out)
    assert m["median"] is None and m["maximum"] is None
    assert m["messungen"][0]["arten"]["plan"]["buch"] is None
    assert any("Buch nicht gemessen" in l for l in m["messungen"][0]["luecken"])
    assert m["messungen"][0]["ausgeblendete_tests"] is None
    assert any("Test-Einträge (gesamtes Buch): nicht gemessen:" in l
               for l in m["messungen"][0]["luecken"])


def test_cli_falsche_ticket_liste(welt):
    with pytest.raises(SystemExit) as exc:
        pr.main(["ausgangswert", "--tickets", "42,"])
    assert exc.value.code == 2
