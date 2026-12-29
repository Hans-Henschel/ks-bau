"""W-MW-1a: erfundene Metadaten, kein Gespraech und kein Netz.

V5-Abweichung: expliziter Router-Auftrag verlangt gemeinsamen seriellen Lauf
mit Trace-/Bericht-Tests; hier keine Prozesse oder zeitabhaengige Assertions.
"""
import contextlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest
import yaml

import cli_adapter as ca
import sitzungs_verbrauch as sv
import spuren_backend as sb

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein echter Kindprozess belegt die Isolation der Spur-Umgebung beim Landen.",
    zustaendig="Ticket #5533")


@pytest.fixture
def welt(tmp_path):
    ziel = tmp_path / "worktrees" / "5533"
    projects = tmp_path / "projects"
    projekt = projects / re.sub(r"[^a-zA-Z0-9-]", "-", str(ziel).replace("\\", "/"))
    projekt.mkdir(parents=True)
    return ziel, projects, projekt


def zeile(ziel, ident="m1", sek=1, output=7, model="claude-sonnet-5-6"):
    return {"cwd": str(ziel), "entrypoint": "orca", "type": "assistant",
            "timestamp": "2026-12-25T10:00:%02dZ" % sek,
            "message": {"id": ident, "model": model, "usage": {
                "input_tokens": 3, "output_tokens": output,
                "cache_read_input_tokens": 11, "cache_creation_input_tokens": 18,
                "cache_creation": {"ephemeral_5m_input_tokens": 5,
                                   "ephemeral_1h_input_tokens": 13}}}}


def spur(pfad, *zeilen):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")


@pytest.fixture
def sender(monkeypatch, tmp_path):
    """Nur SDK/Netzgrenze ersetzt, echte _mit_trace/_verbrauch_in_spur laufen."""
    import lauf_kosten
    huellen, generationen, vorhanden = [], [], []
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.setattr(ca, "_trace_versand_nutzbar", lambda: True)
    import otel_collector
    monkeypatch.setattr(otel_collector, "ensure_dienst", lambda **kw: {"zustand": "antwortet"})
    monkeypatch.setattr(otel_collector, "erreichbar", lambda: True)
    config = tmp_path / "collector.yaml"
    config.write_text(yaml.safe_dump({
        "processors": {"transform/sitzungs_usage": {}},
        "service": {"pipelines": {"traces/langfuse": {
            "processors": ["transform/sitzungs_usage"]}}}}), encoding="utf-8")
    monkeypatch.setattr(otel_collector, "_laufende_einstellung",
                        lambda: (config, config.stat().st_mtime + 1))
    monkeypatch.setattr(ca, "_traceparent", lambda: None)
    monkeypatch.setattr(ca, "_faden_als_otel_kontext", lambda *a: True)
    for name in ("_LETZTER_LAUF", "_TRACEPARENT", "_HUELLE_FADEN"):
        monkeypatch.setattr(ca, name, {})
    monkeypatch.setattr(lauf_kosten, "kontingent_stand", lambda *a, **k: "")

    aktuelle = []

    def traceable(**kw):
        assert kw == {"name": ca.TRACE_NAME, "run_type": "chain"}

        def dekorieren(fn):
            def run(**felder):
                extra = felder.pop("langsmith_extra")
                meta = dict(extra["metadata"])
                huellen.append(meta)
                lauf = SimpleNamespace(start_time=None)
                aktuelle.append(lauf)
                try:
                    output = fn(**felder)
                finally:
                    aktuelle.pop()
                meta['sdk_startzeit'] = lauf.start_time
                vorhanden.append({"extra": {"metadata": dict(meta)}, "output": output})
            return run
        return dekorieren

    @contextlib.contextmanager
    def trace(**kw):
        assert kw["run_type"] == "llm"
        g = dict(kw)
        generationen.append(g)
        lauf = SimpleNamespace(end=lambda **out: g.update(out), start_time=None)
        yield lauf
        g['sdk_startzeit'] = lauf.start_time

    class RunTree:
        def __init__(self, *, name, run_type, start_time, extra, **kw):
            self.name, self.run_type, self.start_time = name, run_type, start_time
            self.meta = extra['metadata']
            self.client = kw['client']
            self.out = {}

        def post(self):
            if self.run_type == 'chain':
                self.meta['sdk_startzeit'] = self.start_time
                huellen.append(self.meta)
            else:
                self.g = dict(name=self.name, run_type=self.run_type, metadata=self.meta,
                              sdk_startzeit=self.start_time)
                generationen.append(self.g)

        def end(self, *, outputs=None, end_time=None):
            self.meta.setdefault('sdk_endzeiten', []).append(end_time)
            if outputs is not None:
                self.out = outputs

        def patch(self):
            if self.run_type == 'chain':
                vorhanden.append({'extra': {'metadata': self.meta}, 'output': self.out})
            else:
                self.g['outputs'] = self.out

    sdk = SimpleNamespace(traceable=traceable, trace=trace,
                          get_tracing_context=lambda: {},
                          tracing_context=lambda **kw: contextlib.nullcontext())
    monkeypatch.setitem(sys.modules, "langsmith", sdk)
    # Nur die SDK-/OTel-Systemgrenze ersetzt, der echte Leer-Weg laeuft.
    monkeypatch.setitem(sys.modules, "langsmith.run_trees", SimpleNamespace(
        get_cached_client=lambda: SimpleNamespace(
            flush=lambda **kw: None, tracing_queue=SimpleNamespace(unfinished_tasks=0)),
        RunTree=RunTree))
    from opentelemetry import trace as otel_trace
    monkeypatch.setattr(otel_trace, "get_tracer_provider", lambda: SimpleNamespace(
        force_flush=lambda **kw: True))
    return huellen, generationen, vorhanden


def generation_ausfall(monkeypatch):
    """Nur die SDK-Generation faellt aus, Huelle bleibt lesbar."""
    sdk = sys.modules['langsmith.run_trees']
    original = sdk.RunTree
    def kaputt(**kw):
        if kw['run_type'] == 'llm':
            raise OSError('erfundener Ausfall')
        return original(**kw)
    monkeypatch.setattr(sdk, 'RunTree', kaputt)
    return original


def test_ticket_bilanz_zaehlt_sitzungs_pakete_nicht_als_laeufe(monkeypatch):
    """Fehler: Nachtrags-Pakete verdraengen echte Laeufe am Bilanz-Limit.
    Nachbar: test_verlust_bericht_nimmt_sitzungs_huelle_nicht_als_beleg
    prueft den Verlust-Bericht, nicht die gemeinsame Bilanz-Quelle.
    Grenze: echte Vereinigung/Kuerzung, kein Backend-Ingest.
    """
    monkeypatch.setattr(sb, '_anfrage', lambda *a, **kw: {'data': [
        {'id': 's1', 'name': sb.HUELLE_NAME, 'metadata': {'anlass': 'sitzung'}},
        {'id': 's2', 'name': sb.HUELLE_NAME, 'metadata': {'anlass': 'sitzung'}},
        {'id': 'b', 'name': sb.HUELLE_NAME, 'metadata': {'anlass': 'bau'}}]})
    monkeypatch.setattr(sb, '_urteile_haengen', lambda laeufe: None)
    laeufe, abgeschnitten = sb.laeufe_der_welle('ticket-5533', limit=2)
    assert [lauf['id'] for lauf in laeufe] == ['b']
    assert not abgeschnitten


def test_wurzelfehler_nach_der_landung_bricht_nichts_ab(monkeypatch, capsys):
    """Fehler: Pfadaufloesung vor Schutz bricht schon gelandeten Auftrag ab.
    Nachbar: test_unlesbare_spur_schreibt_nichts_und_landen_laeuft_weiter
    prueft Buchfehler, nicht die vorgeschaltete Ordnersuche.
    Grenze: Telemetrie-Anschluss, kein echter Merge.
    """
    import ticket_sitzung as ts
    aufrufe = []
    class KaputteWurzel:
        def __fspath__(self):
            aufrufe.append(True)
            raise OSError('erfundener Wurzelfehler')
    monkeypatch.setattr(ts.wurzeln, 'DEFAULT_MAIN_ROOT', KaputteWurzel())
    monkeypatch.setattr(ca, '_trace_an', lambda: False)
    assert ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer='.')) is None
    assert aufrufe == []
    monkeypatch.setattr(ca, '_trace_an', lambda: True)
    assert ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer='.')) is None
    assert 'Sitzungs-Verbrauch' in capsys.readouterr().err


def test_abbruch_nach_bestaetigten_gruppen_zaehlt_nicht_doppelt(welt, sender, monkeypatch):
    """Fehler: zweite Gruppe bricht Prozess ab, erste Buchung geht verloren.
    Nachbar: test_zweites_landen_schreibt_nur_den_zuwachs beendet jeden Lauf.
    Grenze: simulierter Prozessabbruch, keine Platte nach Versand defekt.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'kind'))
    original = ca._mit_trace
    def abbrechen(fn, args):
        if args.lauf_rolle == 'helfer':
            assert az.lies(sv._zaehlbuch_name(5533)) == {'m1': True}
            raise KeyboardInterrupt()
        return original(fn, args)
    monkeypatch.setattr(ca, '_mit_trace', abbrechen)
    with pytest.raises(KeyboardInterrupt):
        sv.schreiben(5533, ziel, projects=projects)
    monkeypatch.setattr(ca, '_mit_trace', original)
    assert sv.schreiben(5533, ziel, projects=projects)['geschrieben'] == 1
    assert len(sender[1]) == 2


def test_generation_ohne_huellen_faden_wird_nicht_gebucht(welt, sender, monkeypatch):
    """Fehler: verwaiste Generation bestaetigt Verbrauch ohne Huellen-Faden.
    Nachbar: test_gescheiterte_huelle_wird_nicht_als_gezaehlt_gebucht
    prueft SDK-Fehler, nicht fehlenden Kontext.
    Grenze: SDK/OTel-Naht, keine echte Zustellung.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    monkeypatch.setattr(ca, '_faden_als_otel_kontext', lambda *a: False)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 0 and e['offen'] == [['m1']]
    assert sender[1] == []
    assert ca._LETZTER_LAUF['verbrauch_quelle'] == 'export_fehler'
    assert az.lies(sv._zaehlbuch_name(5533)) == {}


def test_nur_unlesbare_zeilen_nennen_keinen_nachhol_befehl(welt, sender, lande_sender, monkeypatch, capsys):
    """Fehler: endloser Nachhol-Befehl fuer bereits erledigten lesbaren Bestand.
    Nachbar: test_schreiben_gibt_nur_zaehler_und_den_nachhol_befehl_aus
    prueft offene Gruppen, nicht allein unlesbare Zeilen.
    Grenze: echter CLI-/Lande-Anschluss, keine echte Landung.
    """
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    z = zeile(ziel)
    del z['cwd']
    spur(projekt / 's.jsonl', z)
    spur(projekt / 'lesbar.jsonl', zeile(ziel, 'lesbar'))
    argv = ['5533', '--schreiben', '--steuer-ordner', str(ziel)]
    assert sv.main(argv) == 3
    assert len(sender[1]) == 1
    assert ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel)) is None
    assert len(sender[1]) == 1
    aus = capsys.readouterr()
    assert 'Nachholen:' not in aus.err and 'Zahl-Luecke' in aus.err


def test_standardordner_mit_echten_systemorten(welt, monkeypatch, capsys):
    """Faengt str/Path-Typfehler im Standardpfad mit echten Systemorten.
    Nachbar: test_spuren_aus_und_cli_zeigt_nur ersetzt systemorte.
    Grenze: echte Umgebungs-Naht und Lesen, keine falsch eingestellte Umgebung.
    """
    import wurzeln
    ziel, projects, projekt = welt
    ziel.parent.mkdir(parents=True)
    monkeypatch.setenv('KS_WORKTREES_ROOT', str(ziel.parent))
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    assert wurzeln.systemorte().arbeitsordner_dach == str(ziel.parent).replace('\\', '/')
    spur(projekt / 's.jsonl', zeile(ziel))
    assert sv.main(['5533']) == 0
    erg = json.loads(capsys.readouterr().out)
    assert erg['dateien'] == 1
    assert erg['unlesbar'] == erg['dateien_unlesbar'] == 0
    assert len(erg['gruppen']) == 1
    assert erg['gruppen'][0]['rolle'] == 'hauptsitzung'
    assert erg['gruppen'][0]['nachrichten'] == 1
    assert erg['gruppen'][0]['usage']['output'] == 7


def test_buchfehler_stoppt_vor_der_naechsten_gruppe(welt, sender, monkeypatch):
    """Fehler: nach bestaetigtem Versand ohne Buchung weitere Gruppen senden.
    Nachbar: test_abbruch_nach_bestaetigten_gruppen_zaehlt_nicht_doppelt
    hat erfolgreiche Checkpoints, nicht versagendes os.replace.
    Grenze: echter atomarer Buchweg, keine reale kaputte Platte.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'kind'))
    def kaputt(*a):
        raise OSError('erfundener Buchfehler')
    with monkeypatch.context() as m:
        m.setattr(az.os, 'replace', kaputt)
        assert sv.schreiben(5533, ziel, projects=projects) is None
    assert len(sender[1]) == 1
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    assert sv.schreiben(5533, ziel, projects=projects)['geschrieben'] == 2


def test_fehlendes_yaml_ist_keine_aktive_einstellung(monkeypatch):
    """Fehler: optionale Dienst-Probe wirft bei fehlendem PyYAML.
    Nachbar: test_dienst_mit_alter_einstellung_schreibt_nichts hat PyYAML.
    Grenze: echte Importgrenze, keine Paket-Deinstallation.
    """
    import otel_collector as oc
    monkeypatch.setitem(sys.modules, 'yaml', None)
    assert oc.schritt_aktiv('transform/sitzungs_usage') is False


def test_sitzung_ist_auf_der_adapter_cli_nicht_waehlbar(capsys):
    """Fehler: internen Sitzungs-Sonderweg ueber oeffentliche CLI ausloesen.
    Nachbar: test_huelle_traegt_rolle_ticket_und_nutzung_mit_1h_cache
    prueft den erlaubten internen Wert, nicht den CLI-Ausschluss.
    Grenze: echter Parser, kein Adapter-Prozess/Modell.
    """
    with pytest.raises(SystemExit) as exc:
        ca.main(['run', '--cli', 'claude', '--anlass', 'sitzung'])
    assert exc.value.code == 2
    assert "invalid choice: 'sitzung'" in capsys.readouterr().err
    assert 'sitzung' in ca.TRACE_ANLAESSE


def test_ein_paket_je_rolle_modell_und_tag_mit_startzeit(welt, sender):
    """Faengt Paketflut und Landetag statt Nachrichtentag; nicht Langfuse-Ingest.
    Naechster: test_huelle_traegt_rolle_ticket_und_nutzung_mit_1h_cache hat einen Tag.
    """
    from datetime import datetime
    ziel, projects, projekt = welt
    a, b, c = (zeile(ziel, str(i), sek=i) for i in (1, 2, 3))
    c['timestamp'] = '2026-12-26T01:00:00+01:00'
    spur(projekt / 's.jsonl', a, b, c)
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'helfer'))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert len(e['gruppen']) == len(sender[0]) == len(sender[1]) == 3
    erwartet = ['2026-12-25T10:00:02+00:00', '2026-12-26T00:00:00+00:00',
                '2026-12-25T10:00:01+00:00']
    assert [g['verbrauch_bis'] for g in e['gruppen']] == erwartet
    assert [h['sdk_startzeit'] for h in sender[0]] == [datetime.fromisoformat(t) for t in erwartet]
    assert [g['sdk_startzeit'] for g in sender[1]] == [datetime.fromisoformat(t) for t in erwartet]


def test_haengender_versand_bricht_nach_der_ersten_frist_ab(welt, sender, monkeypatch):
    """Faengt wiederholtes Warten nach Frist; keine reale HTTP-Zustellung.
    Naechster: test_otlp_puffer_wird_begrenzt_geleert hat nur ein Paket.
    """
    import threading
    from opentelemetry import trace
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'zweites'))
    freigabe, fertig = threading.Event(), threading.Event()
    aufrufe = []
    def haengen(**kw):
        aufrufe.append(kw)
        try:
            assert freigabe.wait(5)  # Nur Test-Teardown-Haengerschutz.
            return True
        finally:
            fertig.set()
    monkeypatch.setattr(sv, 'VERSAND_WARTE_MS', 10)  # V3: Testnaht, Produkt 5000 ms.
    monkeypatch.setattr(trace, 'get_tracer_provider', lambda: SimpleNamespace(force_flush=haengen))
    try:
        e = sv.schreiben(5533, ziel, projects=projects)
        assert len(sender[0]) == len(aufrufe) == 1
        assert e['geschrieben'] == 0 and len(e['offen']) == 2
    finally:
        freigabe.set()
        assert fertig.wait(5)


@pytest.mark.parametrize('queue', [SimpleNamespace(unfinished_tasks=1), None, SimpleNamespace()])
def test_stiller_fristablauf_im_ersten_leeren_bucht_nicht(welt, sender, monkeypatch, queue):
    """Fehler: stilles SDK-Timeout bestaetigt noch wartende Nachrichten.
    Nachbar test_haengender_versand_bricht_nach_der_ersten_frist_ab prueft
    einen blockierten OTel-Aufruf, nicht den still zurueckkehrenden Client.
    Grenze: echte Buchung/Leerung; keine HTTP-Annahme oder SDK-Aenderung.
    """
    import ablage_zustand as az
    from opentelemetry import trace
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'zweites'))
    aufrufe, otel = [], []
    client = SimpleNamespace(tracing_queue=queue, flush=lambda **kw: aufrufe.append(kw))
    monkeypatch.setattr(sys.modules['langsmith.run_trees'], 'get_cached_client', lambda: client)
    monkeypatch.setattr(trace, 'get_tracer_provider', lambda: SimpleNamespace(
        force_flush=lambda **kw: otel.append(kw) or True))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 0 and len(e['offen']) == 2
    assert len(sender[1]) == len(aufrufe) == 1
    assert aufrufe == [{'timeout': 5.0}] and otel == []
    assert az.lies(sv._zaehlbuch_name(5533)) == {}


def test_gerade_geschriebene_letzte_zeile_ist_offen_nicht_kaputt(
        welt, sender, lande_sender, monkeypatch, capsys):
    """Fehler: halbe Schlusszeile wird zur dauerhaften Zahl-Luecke (Exit 3).
    Nachbar test_nur_unlesbare_zeilen_nennen_keinen_nachhol_befehl hat
    abgeschlossene kaputte Zeilen, nicht eine noch schreibbare Schlusszeile.
    Grenze: Lesen/Buchen/CLI/Landen; kein echter Mitschrift-Schreiber oder Netz.
    """
    import ablage_zustand as az
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    pfad = projekt / 's.jsonl'
    zweite = json.dumps(zeile(ziel, 'zweites', sek=2))
    erste = json.dumps(zeile(ziel)) + '\n'
    pfad.write_text(erste + zweite[:len(zweite) // 2], encoding='utf-8')
    argv = ['5533', '--schreiben', '--steuer-ordner', str(ziel)]
    assert sv.main(argv) == 1
    aus = json.loads(capsys.readouterr().out)
    assert aus['geschrieben'] == 0 and aus['unlesbar'] == 0
    # Ohne fruehere Nachricht bleibt die ganze letzte Nachricht offen.
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    assert sender[0] == sender[1] == []
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel))
    assert 'Nachholen:' in capsys.readouterr().err
    # Vollstaendige Schlusszeile ist auch ohne LF lesbar und nachholbar.
    pfad.write_text(erste + zweite, encoding='utf-8')
    assert sv.main(argv) == 0
    assert len(sender[1]) == 1 and 'verbrauch_unlesbar' not in sender[0][0]
    assert az.lies(sv._zaehlbuch_name(5533)) == {'m1': True, 'zweites': True}
    capsys.readouterr()
    # Mit Zeilenende bleibt derselbe Formatfehler eine dauerhafte Luecke.
    pfad.write_text(erste + zweite + '\n{\n', encoding='utf-8')
    assert sv.main(argv) == 3
    assert json.loads(capsys.readouterr().out)['unlesbar'] == 1


@pytest.mark.parametrize('leer', [False, True])
def test_nachricht_vor_halber_schlusszeile_wird_erst_spaeter_voll_gezaehlt(
        welt, sender, monkeypatch, capsys, leer):
    """Fehler: vorlaeufige Nutzung wird vor halber Fortsetzung endgueltig gebucht.
    Nachbar test_gerade_geschriebene_letzte_zeile_ist_offen_nicht_kaputt hat
    keine bereits lesbare vorlaeufige Zeile derselben ID vor der halben Zeile.
    Grenze: echte Lese-/Versand-/Buch-/CLI-Wege bis SDK, kein Nachwachsen
    ohne halbe Schlusszeile (Router-Messung: 0 von 23.618 Nachrichten).
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    pfad = projekt / 's.jsonl'
    frueher = zeile(ziel, 'frueher')
    vorlaeufig = zeile(ziel, 'offen', sek=2, output=1)
    if leer:
        vorlaeufig['message']['usage'] = dict(input_tokens=0, output_tokens=0)
    voll = zeile(ziel, 'offen', sek=3, output=19)
    anfang = json.dumps(frueher) + '\n' + json.dumps(vorlaeufig) + '\n'
    schluss = json.dumps(voll)
    pfad.write_text(anfang + schluss[:len(schluss) // 2], encoding='utf-8')
    argv = ['5533', '--schreiben', '--steuer-ordner', str(ziel)]
    assert sv.main(argv) == 1
    aus = capsys.readouterr()
    assert json.loads(aus.out) == dict(
        pakete=1, geschrieben=1, offen=0, zeilen_offen=1, unlesbar=0)
    assert 'noch offene Schlusszeilen' in aus.err
    assert az.lies(sv._zaehlbuch_name(5533)) == {'frueher': True}
    assert len(sender[0]) == len(sender[1]) == 1
    assert 'verbrauch_unlesbar' not in sender[0][0]
    # Auch ein weiterer Lauf vor Fertigstellung bucht die offene ID nicht leer.
    assert sv.main(argv) == 1
    assert json.loads(capsys.readouterr().out)['geschrieben'] == 0
    assert az.lies(sv._zaehlbuch_name(5533)) == {'frueher': True}
    pfad.write_text(anfang + schluss + '\n', encoding='utf-8')
    assert sv.main(argv) == 0
    assert json.loads(capsys.readouterr().out)['geschrieben'] == 1
    assert az.lies(sv._zaehlbuch_name(5533)) == {'frueher': True, 'offen': True}
    assert len(sender[0]) == len(sender[1]) == 2
    assert [json.loads(g['metadata']['ks_sitzungs_usage']) for g in sender[1]] == [
        dict(input=3, output=output, cache_read_input_tokens=11,
             cache_creation_input_tokens=5, input_cache_creation_1h=13)
        for output in (7, 19)]
    assert sv.main(argv) == 0
    assert json.loads(capsys.readouterr().out)['geschrieben'] == 0
    assert len(sender[0]) == len(sender[1]) == 2


def test_dienst_ausfall_beim_leeren_bucht_nicht(welt, sender, monkeypatch):
    """Faengt Buchung nach Diensttod trotz Flush-True; nicht Ablehnung dahinter.
    Naechster: test_exportfehler_bestaetigt_keinen_wasserstand wirft beim Erzeugen.
    """
    import otel_collector as oc
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'zweites'))
    monkeypatch.setattr(oc, 'erreichbar', lambda: False)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 0 and len(e['offen']) == 2
    assert len(sender[1]) == 1
    assert az.lies(sv._zaehlbuch_name(5533)) == {}


def test_nur_cache_tokens_und_leere_nachrichten_bleiben_nicht_offen(welt, sender, monkeypatch):
    """Faengt Cache-only-Verlust und leere Huellen; nicht Cache-Serverpreis.
    Naechster: test_optionale_cache_nullwerte_bleiben_lesbar hat immer input/output.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    cache, leer = zeile(ziel, 'cache'), zeile(ziel, 'leer')
    cache['message']['usage']['input_tokens'] = cache['message']['usage']['output_tokens'] = 0
    leer['message']['usage'] = dict(input_tokens=0, output_tokens=0)
    spur(projekt / 's.jsonl', cache, leer)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 2 and e['offen'] == []
    assert len(sender[0]) == len(sender[1]) == 1
    assert e['gruppen'][0]['ids'] == ['cache']
    assert az.lies(sv._zaehlbuch_name(5533)) == {'cache': True, 'leer': True}
    assert sv.schreiben(5533, ziel, projects=projects)['gruppen'] == []
    # Neue tokenlose Nachricht braucht auch bei ausgefallenem Dienst nichts.
    import otel_collector as oc
    leer['message']['id'] = 'noch-leer'
    spur(projekt / 's.jsonl', leer)
    monkeypatch.setattr(oc, 'ensure_dienst', lambda **kw: {'zustand': 'fehlt'})
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 1 and e['offen'] == []
    assert len(sender[0]) == len(sender[1]) == 1


def test_schreiben_gibt_nur_zaehler_und_den_nachhol_befehl_aus(welt, sender, lande_sender, monkeypatch, capsys):
    """Faengt Kennungsflut und unbrauchbaren Nachhol-Hinweis, nicht echte Landung.
    Naechster: test_papier_landung_liest_steuer_ticket_und_nur_zuwachs prueft keinen Text.
    """
    import ticket_sitzung as ts
    import otel_collector as oc
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel, 'geheime-erfundene-kennung'))
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    monkeypatch.setattr(oc, 'erreichbar', lambda: False)
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel))
    aus = capsys.readouterr()
    assert json.loads(aus.out) == dict(pakete=1, geschrieben=0, offen=1, zeilen_offen=0, unlesbar=0)
    assert 'kennung' not in aus.out + aus.err
    assert '5533 --schreiben --steuer-ordner' in aus.err
    assert ts.subprocess.list2cmdline([str(Path(ts.wurzeln.DEFAULT_MAIN_ROOT).resolve()
                                          / 'scripts/sitzungs_verbrauch.py')]) in aus.err
    assert str(ziel) in aus.err and 'naechstes Landen' not in aus.err


def test_nachhol_befehl_zeigt_auf_die_kopie_mit_dem_werkzeug(tmp_path, monkeypatch, capsys):
    """Faengt Papier-Hauptordner statt Code-Kopie; nicht deren veralteten Stand.
    Nachbar test_nachhol_befehl_nennt_immer_den_vollen_steuer_ordner
    prueft den Steuer-Pfad, aber keine existierende Skriptdatei.
    """
    import ticket_sitzung as ts
    haupt = tmp_path / 'papier haupt'
    kopie = tmp_path / 'code kopie'
    skript = kopie / 'scripts' / 'sitzungs_verbrauch.py'
    haupt.mkdir()
    skript.parent.mkdir(parents=True)
    skript.touch()  # Nur der ausgegebene Pfad wird geprueft, keine Ausfuehrung.
    monkeypatch.setattr(ts.wurzeln, 'hauptordner_ort', lambda: str(haupt))
    monkeypatch.setattr(ts.wurzeln, 'DEFAULT_MAIN_ROOT', str(kopie))
    monkeypatch.setattr(ca, '_trace_an', lambda: True)
    monkeypatch.setattr(ts.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=tmp_path / '5533'))
    meldung = capsys.readouterr().err
    befehl = meldung.split('Nachholen: python ', 1)[1].strip()
    # list2cmdline setzt den Skriptpfad mit Leerzeichen in Anfuehrungszeichen.
    gedruckter_pfad = Path(befehl.split('"', 2)[1])
    assert gedruckter_pfad.is_file()
    assert gedruckter_pfad == skript.resolve()
    assert not (haupt / 'scripts' / 'sitzungs_verbrauch.py').exists()


def test_nachhol_befehl_nennt_immer_den_vollen_steuer_ordner(welt, sender, monkeypatch, capsys):
    """Fehler: Standard-Ticket ohne Pfad liest nach Raeumen das falsche Ticket.
    Nachbar test_schreiben_gibt_nur_zaehler_und_den_nachhol_befehl_aus
    prueft nur einen vom Skript-Standard abweichenden Steuer-Ordner.
    """
    import ticket_sitzung as ts
    ziel, _, _ = welt
    kopie = ziel.parent.parent / 'code kopie mit leerzeichen'
    monkeypatch.setattr(ts, 'SKRIPTE', ziel / 'scripts')
    monkeypatch.setattr(ts.wurzeln, 'DEFAULT_MAIN_ROOT', str(kopie))
    monkeypatch.setattr(ts.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    ziel.parent.mkdir(parents=True)
    monkeypatch.chdir(ziel.parent)  # Ticket selbst existiert nicht mehr.
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel))
    meldung = capsys.readouterr().err
    assert '--steuer-ordner ' + ts.subprocess.list2cmdline([str(ziel.resolve())]) in meldung
    assert ts.subprocess.list2cmdline([str(kopie / 'scripts/sitzungs_verbrauch.py')]) in meldung


@pytest.mark.parametrize('schritt', ['post', 'patch'])
def test_gescheiterte_huelle_wird_nicht_als_gezaehlt_gebucht(welt, sender, monkeypatch, capsys, schritt):
    """Fehler: Generation erfolgreich, Huelle kaputt, Nachricht trotzdem gebucht.
    Nachbar test_exportfehler_bestaetigt_keinen_wasserstand bricht nur Generation ab.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    sdk = sys.modules['langsmith.run_trees']
    original = getattr(sdk.RunTree, schritt)

    def kaputt(self):
        if self.run_type == 'chain':
            raise OSError('erfundener Huellenfehler')
        return original(self)

    monkeypatch.setattr(sdk.RunTree, schritt, kaputt)
    assert sv.main(['5533', '--schreiben', '--steuer-ordner', str(ziel)]) == 1
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    assert 'Gruppe bleibt offen' in capsys.readouterr().err
    assert len(sender[1]) == (0 if schritt == 'post' else 1)
    monkeypatch.setattr(sdk.RunTree, schritt, original)
    assert sv.main(['5533', '--schreiben', '--steuer-ordner', str(ziel)]) == 0
    assert az.lies(sv._zaehlbuch_name(5533)) == {'m1': True}


def test_nutzung_ohne_cwd_ist_unlesbar(welt, sender):
    """Faengt stillen Ausschluss einer nutzenden Datei ohne Ort; kein Dateidefekt.
    Naechster: test_kaputte_zeile_in_adapter_mitschrift_zaehlt_nicht hat Defekte.
    """
    ziel, projects, projekt = welt
    z = zeile(ziel)
    del z['cwd']
    spur(projekt / 's.jsonl', z)
    e = sv.schreiben(5533, ziel, projects=projects)
    # Geaenderter Vertrag: fehlender Ort ist eine Nachrichten-Luecke,
    # kein OSError und damit keine Schreibsperre fuer andere Dateien.
    assert e['dateien_unlesbar'] == 0 and e['unlesbar'] == 1
    assert e['geschrieben'] == 0
    assert sender[0] == sender[1] == []


@pytest.mark.parametrize('sdk', [False, True])
@pytest.mark.parametrize('mit_nutzung', [False, True])
def test_elternsitzung_ohne_ort_sperrt_das_ticket_nicht(welt, sender, sdk, mit_nutzung):
    """Faengt Ortverlust durch Eltern ohne cwd; nicht andere Harnesses."""
    ziel, projects, projekt = welt
    eltern = zeile(ziel, 'ohne-ort')
    del eltern['cwd']
    if sdk:
        eltern['entrypoint'] = 'sdk-cli'
    if not mit_nutzung:
        del eltern['message']
    spur(projekt / 's.jsonl', eltern, {'type': 'verwaltung'})
    spur(projekt / 's' / 'subagents' / 'agent-x.jsonl', zeile(ziel, 'kind'))
    spur(projekt / 'eigene.jsonl', zeile(ziel, 'eigene'))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['dateien_unlesbar'] == 0
    assert e['unlesbar'] == int(mit_nutzung and not sdk)
    assert e['geschrieben'] == (1 if sdk else 2) and e['offen'] == []
    assert [g['rolle'] for g in e['gruppen']] == (
        ['hauptsitzung'] if sdk else ['hauptsitzung', 'helfer'])


def test_sitzungs_huelle_hat_ende_gleich_start_und_keinen_kontingent_stand(welt, sender, monkeypatch):
    """Faengt historische Dauer und heutiges Kontingent; nicht Langfuse-Anzeige."""
    import lauf_kosten
    import model_registry
    aufrufe = []
    monkeypatch.setattr(model_registry, 'konto', lambda *a: 'erfundenes-konto')
    monkeypatch.setattr(lauf_kosten, 'kostenart', lambda k: 'abo')
    monkeypatch.setattr(lauf_kosten, 'kontingent_stand',
                        lambda *a, **kw: aufrufe.append(kw) or 'heutiger-stand')
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 1
    for meta in [sender[0][0], sender[1][0]['metadata']]:
        assert meta['sdk_endzeiten'] == [sender[0][0]['sdk_startzeit']] * 2
    assert sender[0][0]['konto'] == 'erfundenes-konto'
    assert sender[0][0]['kostenart'] == 'abo'
    assert 'kontingent_start' not in sender[0][0]
    assert 'kontingent_ende' not in sender[2][0]['output']
    assert aufrufe == []


def test_verlust_bericht_nimmt_sitzungs_huelle_nicht_als_beleg(monkeypatch):
    """Faengt falschen Verlust-Verdacht durch Nachtrag am echten Leser-Pfad.

    Filter liegt jetzt zentral vor der Leere-Pruefung; alle bisherigen
    Klassifikations-/Stunden-Zusicherungen bleiben mit gemischter Quelle.
    """
    from datetime import datetime, timezone, timedelta
    import langfuse_verlust_bericht as lvb
    zeit = datetime(2026, 12, 25, 10, tzinfo=timezone.utc)
    m = dict(kennung='erfundene-pruefung', set_id='ticket-5533',
             welle='ticket-5533', zeit=zeit, zeilen=['GO'])
    roh = dict(id='erfundene-sitzung', startTime=zeit.isoformat(), endTime=zeit.isoformat(),
               metadata=dict(set_id='ticket-5533', welle_id='ticket-5533', anlass='sitzung'))
    # Echter Lauf einer anderen Welle ausserhalb der geprueften Stunde:
    # Quelle ist nicht leer, aber dieser Lauf belegt die Mitschrift nicht.
    fremd = dict(id='erfundener-bau', startTime=(zeit - timedelta(hours=1)).isoformat(),
                 endTime=(zeit - timedelta(hours=1)).isoformat(),
                 metadata=dict(set_id='ticket-9001', welle_id='fremd', anlass='bau'))
    monkeypatch.setattr(lvb, 'beobachtungen', lambda *a: ([roh, fremd], False))
    hs, abgeschnitten = lvb.huellen_lesen(zeit - timedelta(hours=2), zeit)
    assert not abgeschnitten and [h['id'] for h in hs] == ['erfundener-bau']
    ohne = lvb.klassifiziere([m], [], {'fehler': 'erfundene Luecke'})
    assert ohne[0]['klasse'] == 'unklar'
    assert lvb.klassifiziere([m], hs, {'fehler': 'erfundene Luecke'}) == ohne
    assert lvb.sets_je_stunde(hs, zeit, zeit) == {}
    # Ein echter Bau-Geschwisterlauf bleibt dagegen ein Beleg.
    roh['metadata']['anlass'] = 'bau'
    hs, _ = lvb.huellen_lesen(zeit - timedelta(hours=2), zeit)
    assert lvb.klassifiziere([m], hs, {'fehler': 'erfundene Luecke'})[0]['klasse'] == 'a'
    assert lvb.sets_je_stunde(hs, zeit, zeit) == {'2026-12-25T10:00Z': 1}


@pytest.mark.parametrize('schreiben', [False, True])
def test_unbekannte_preisbedingung_hat_eigene_meldung(welt, sender, monkeypatch, capsys, schreiben):
    """Faengt Zaehlbuch-/Mitschrift-Fehlmeldung bei Preisfehler; keine Serverpreise."""
    import langfuse_modelle
    ziel, projects, projekt = welt
    monkeypatch.setitem(langfuse_modelle.MODELLE, 'erfundene-preisbedingung', {
        'stufen': [{'preise': {}}, {'bedingung': None, 'preise': {}}]})
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    spur(projekt / 's.jsonl', zeile(ziel, model='erfundene-preisbedingung'))
    args = ['5533', '--steuer-ordner', str(ziel)]
    if schreiben:
        args.append('--schreiben')
    assert sv.main(args) == 1
    aus = capsys.readouterr()
    assert 'Unbekannte Preisbedingung' in aus.err
    assert 'Zaehlbuch' not in aus.err and 'Mitschriften nicht lesbar' not in aus.err
    assert sender[0] == sender[1] == []


def test_nur_belegter_preis_gilt_auch_fuer_sitzungen(welt, sender):
    """Fehler: bekannte Preise ausserhalb MODELLE fehlen an Sitzungs-Paketen.
    Nachbar: test_unbekanntes_modell_ueberlaesst_preis_langfuse hat keinen Preis.
    Grenze: echte Tabelle und Versand bis SDK-Grenze, keine Server-Berechnung.
    """
    from langfuse_modelle import MODELLE, NUR_BELEGT
    ziel, projects, projekt = welt
    modell = 'claude-opus-5'
    assert modell not in MODELLE and modell in NUR_BELEGT
    spur(projekt / 's.jsonl', zeile(ziel, model=modell))
    e = sv.schreiben(5533, ziel, projects=projects)
    erwartet = (3 * 5 + 7 * 25 + 11 * .5 + 5 * 6.25 + 13 * 10) / 1e6
    assert e['geschrieben'] == 1 and e['offen'] == []
    assert e['gruppen'][0]['kosten']['total'] == pytest.approx(erwartet)
    assert json.loads(sender[1][0]['metadata']['ks_sitzungs_kosten'])['total'] == pytest.approx(erwartet)


@pytest.mark.parametrize('fehler', ['fehlt', 'mehrdeutig', 'nicht_lesbar'])
def test_fehlender_mitschriftordner_beschuldigt_nicht_das_zaehlbuch(
        welt, sender, monkeypatch, capsys, fehler):
    """Fehler: Lesefehler der Mitschriften wird als Zaehlbuchfehler gemeldet.
    Nachbar: test_buchfehler_stoppt_vor_der_naechsten_gruppe prueft echte Buchfehler.
    Grenze: echter CLI-/Lesepfad, Leserechte nur an Dateisystemgrenze simuliert;
    keine Orca-Formatveraenderung.
    """
    import ablage_zustand as az
    ziel, projects, projekt = welt
    monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects))
    if fehler == 'fehlt':
        monkeypatch.setenv('KS_CLAUDE_PROJECTS_DIR', str(projects / 'fehlt'))
    else:
        original = Path.iterdir
        def eintraege(pfad):
            if pfad == projects:
                if fehler == 'nicht_lesbar':
                    raise PermissionError('erfundener privater Lesefehler')
                return iter([projekt, projekt])
            return original(pfad)
        monkeypatch.setattr(Path, 'iterdir', eintraege)
    assert sv.main(['5533', '--schreiben', '--steuer-ordner', str(ziel)]) == 1
    aus = capsys.readouterr()
    assert 'Mitschriften nicht lesbar' in aus.err
    assert 'Zaehlbuch' not in aus.err and 'Zählbuch' not in aus.err
    assert str(projects) not in aus.err and str(ziel) not in aus.err
    assert 'erfundener privater Lesefehler' not in aus.err
    assert sender[0] == sender[1] == []
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    assert json.loads(aus.out)['geschrieben'] == 0


def test_unbekanntes_modell_ueberlaesst_preis_langfuse(welt, sender):
    """Faengt Nullpreis-Ersatz fuer unbekanntes Modell; keine Serverberechnung.
    Naechster: test_haiku_wird_je_anfrage_in_die_richtige_preisstufe_gelegt kennt das Modell.
    """
    ziel, projects, projekt = welt
    spur(projekt / 's.jsonl', zeile(ziel, model='erfundenes-modell'))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e['geschrieben'] == 1 and 'kosten' not in e['gruppen'][0]
    assert 'ks_sitzungs_kosten' not in sender[1][0]['metadata']


def test_startzeit_erreicht_installiertes_sdk(monkeypatch):
    """Echtes SDK bis create/update, kein Netz; nicht Collector-Ingest.
    Naechster: test_ein_paket_je_rolle_modell_und_tag_mit_startzeit ersetzt das SDK.
    """
    from datetime import datetime, timezone
    from langsmith import tracing_context, run_trees
    import lauf_kosten
    zeit = datetime(2026, 12, 25, 10, tzinfo=timezone.utc)
    creates, updates = [], []
    client = SimpleNamespace(create_run=lambda **kw: creates.append(kw), otel_exporter=None,
                             update_run=lambda **kw: updates.append(kw))
    # Keine SDK-Standardverbindung auch bei einer fehlerhaften Kontextweitergabe.
    monkeypatch.setattr(run_trees, 'get_cached_client', lambda **kw: client)
    monkeypatch.setattr(ca, '_trace_an', lambda: True)
    monkeypatch.setattr(ca, '_trace_versand_nutzbar', lambda: True)
    monkeypatch.setattr(ca, '_trace_felder', lambda a: {'anlass': 'sitzung'})
    monkeypatch.setattr(lauf_kosten, 'kontingent_stand', lambda *a, **kw: '')
    for name in ('_LETZTER_LAUF', '_TRACEPARENT', '_HUELLE_FADEN'):
        monkeypatch.setattr(ca, name, {})
    args = SimpleNamespace(anlass='sitzung', sitzungs_startzeit=zeit)
    def senden(a):
        assert ca._verbrauch_in_spur('sitzung', 'claude-haiku-5-5',
            {'input_tokens': 1, 'output_tokens': 1, 'sitzungs_usage': {'input': 1, 'output': 1}},
            startzeit=zeit) == 'sitzung'
        return 0
    with tracing_context(enabled=True, client=client):
        assert ca._mit_trace(senden, args) == 0
    assert ca.SITZUNGS_NAME == 'cli_adapter.sitzung'
    assert ca.VERBRAUCH_NAME == 'cli_adapter.verbrauch'
    assert ca.TRACE_NAME == 'cli_adapter.run'
    assert {u['name'] for u in updates} == {ca.TRACE_NAME, ca.SITZUNGS_NAME}
    assert {u['name'] for u in creates} == {ca.TRACE_NAME, ca.SITZUNGS_NAME}
    assert all(u['start_time'] == zeit for u in creates + updates)
    assert all(u['end_time'] == zeit for u in updates)


def test_harness_stichprobe_und_rollen_lassen_sitzungen_aus():
    """Faengt Verdrängung echter Adapter durch Sitzungen; kein Backend-Abruf.
    Naechster: tests/test_harness_vergleich_messung.py prueft Quellen ohne Sitzungen.
    """
    from datetime import datetime, timezone
    from scripts import harness_vergleich_messung as hm
    zeit = '2026-12-25T10:00:00+00:00'
    echt = dict(id='adapter', traceId='ta', name='cli_adapter.run', startTime=zeit,
                metadata={'cli': 'claude', 'rolle': 'bau'})
    sitzung = dict(id='sitzung', traceId='ts', name='cli_adapter.run', startTime=zeit,
                   metadata={'cli': 'claude', 'rolle': 'hauptsitzung', 'anlass': 'sitzung'})
    kind = dict(id='generation', traceId='ts', name='cli_adapter.sitzung', startTime=zeit)
    daten = [echt, sitzung, kind]
    assert hm.rollen_anteile(daten)['claude']['n'] == 1
    assert hm.messen(daten, {}, datetime(2026, 12, 26, tzinfo=timezone.utc)) == hm.messen(
        [echt], {}, datetime(2026, 12, 26, tzinfo=timezone.utc))


def test_fortgesetzte_nachricht_zaehlt_beim_zweiten_landen_nicht_erneut(welt, sender):
    """Zwei Landungen mit wachsender ID; keine Zusage fuer deren spaeten Rest."""
    ziel, projects, projekt = welt
    pfad = projekt / "s.jsonl"
    spur(pfad, zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    spur(pfad, zeile(ziel), zeile(ziel, sek=2, output=19),
         zeile(ziel, ident="m2", sek=3, output=23))
    sv.schreiben(5533, ziel, projects=projects)
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 23]
    assert [h["verbrauch_bis"] for h in sender[0]] == [
        "2026-12-25T10:00:01+00:00", "2026-12-25T10:00:03+00:00"]


@pytest.mark.parametrize("tief", [False, True])
@pytest.mark.parametrize("sdk", [False, True])
@pytest.mark.parametrize("kind_sdk", [False, True])
def test_helfer_mit_anderem_startordner_folgt_der_elternsitzung(welt, tief, sdk, kind_sdk):
    """Eltern bestimmen Ticket auch bei tiefer Ablage; keine Fremdharnesses.
    Herkunftsvertrag laut Auftrag: sdk-cli am Kind ODER Eltern schliesst aus.
    Interaktive Kinder belegen weiterhin die unveraenderte Orts-Vererbung.
    """
    ziel, projects, projekt = welt
    eltern = zeile(ziel, ident="eltern")
    if sdk:
        eltern["entrypoint"] = "sdk-cli"
    spur(projekt / "s.jsonl", eltern)
    kind = zeile(ziel / "scripts", ident="kind")
    if kind_sdk:
        kind["entrypoint"] = "sdk-cli"
    ort = projekt / "s" / "subagents"
    if tief:
        ort = ort / "workflows" / "erfunden"
    spur(ort / "agent-x.jsonl", kind)
    e = sv.lesen(ziel, projects=projects)
    assert [(g["rolle"], g["nachrichten"]) for g in e["gruppen"]] == (
        [] if sdk else [("hauptsitzung", 1)] + ([] if kind_sdk else [("helfer", 1)]))


@pytest.mark.parametrize("defekt", [None, "rolle", "model", "verbrauch_bis"])
def test_alter_sammel_dienst_fuehrt_nicht_zu_doppeltem_schreiben(welt, sender, monkeypatch, capsys, defekt):
    """Zaehlbuch bleibt gueltig, auch wenn Backend-Metadaten fehlen.
    Umbau: Backend-Marken bestaetigen nichts mehr; lokale ID bleibt erledigt.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    import otel_collector
    monkeypatch.setattr(otel_collector, "ensure_dienst", lambda **kw: {
        "zustand": "laeuft_fremd", "konfiguration": "erfundene-alte-config"})
    meta = sender[2][0]["extra"]["metadata"]
    for key in ("rolle", "model", "verbrauch_bis"):
        wert = meta.pop(key)
        if key != defekt:
            meta["attributes.langsmith.metadata." + key] = wert
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[1]) == 1
    assert sv.schreiben(5533, ziel, projects=projects)["gruppen"] == []


@pytest.mark.parametrize("feld", ["cache_creation", "cache_read_input_tokens",
                                 "cache_creation_input_tokens", "ephemeral_5m_input_tokens",
                                 "ephemeral_1h_input_tokens"])
def test_optionale_cache_nullwerte_bleiben_lesbar(welt, feld):
    """Nullable Cache-Felder sind keine kaputten Zeilen; keine Serverpreise."""
    ziel, projects, projekt = welt
    z = zeile(ziel)
    usage = z["message"]["usage"]
    if feld.startswith("ephemeral_"):
        usage["cache_creation"][feld] = None
    else:
        usage[feld] = None
    spur(projekt / "s.jsonl", z)
    e = sv.lesen(ziel, projects=projects)
    assert e["unlesbar"] == 0
    assert e["gruppen"][0]["usage"]["output"] == 7


def test_jede_nachricht_zaehlt_genau_einmal(welt):
    """Faengt Stream-Mehrfachzeilen; nicht Kostenrechnung des Servers.
    Naechster: test_kosten_je_spur_mittel summiert bereits fertige Spuren.
    """
    ziel, projects, projekt = welt
    a, b = zeile(ziel), zeile(ziel, output=19)
    spur(projekt / "s1.jsonl", *([a] * 8), b, zeile(ziel, ident="fake", model="<synthetic>"))
    e = sv.lesen(ziel, projects=projects)
    assert e["unlesbar"] == 0
    assert e["gruppen"][0]["nachrichten"] == 1
    assert e["gruppen"][0]["usage"] == {"input": 3, "output": 19,
        "cache_read_input_tokens": 11, "cache_creation_input_tokens": 5, "input_cache_creation_1h": 13}


def test_adapter_kindlaeufe_zaehlen_nicht_doppelt(welt):
    """Faengt Adapter-Sitzung und deren eingebauten Helfer, nicht Provider-Telemetrie.
    Naechster: test_jede_nachricht_zaehlt_genau_einmal prueft keine Herkunft.
    """
    ziel, projects, projekt = welt
    a = zeile(ziel, ident="adapter")
    a["entrypoint"] = "sdk-cli"
    spur(projekt / "sdk.jsonl", a)
    spur(projekt / "sdk" / "subagents" / "agent-a.jsonl", zeile(ziel, ident="child"))
    spur(projekt / "orca.jsonl", zeile(ziel, ident="main"))
    spur(projekt / "orca" / "subagents" / "agent-b.jsonl", zeile(ziel, ident="native"))
    e = sv.lesen(ziel, projects=projects)
    assert [(g["rolle"], g["nachrichten"]) for g in e["gruppen"]] == [
        ("hauptsitzung", 1), ("helfer", 1)]


def test_helfer_eines_adapter_laufs_zaehlt_auch_ohne_eltern_herkunft_nicht(welt):
    """Fehler: Eltern ohne Herkunft ueberschreiben sdk-cli des Helfers.
    Nachbar: test_adapter_kindlaeufe_zaehlen_nicht_doppelt kennt sdk-cli
    nur an den Eltern. Hier fehlen dort Herkunft und Nutzung.
    Grenze: faengt markierte Adapter-Helfer, nicht Helfer ohne jede Herkunft.
    """
    ziel, projects, projekt = welt
    spur(projekt / "sdk.jsonl", {"cwd": str(ziel), "type": "verwaltung"})
    kind = zeile(ziel, ident="adapter-helfer")
    kind["entrypoint"] = "sdk-cli"
    spur(projekt / "sdk" / "subagents" / "agent-a.jsonl", kind)
    spur(projekt / "orca.jsonl", zeile(ziel, ident="interaktiv"))
    e = sv.lesen(ziel, projects=projects)
    assert e["unlesbar"] == e["dateien_unlesbar"] == 0
    assert [(g["rolle"], g["ids"], g["nachrichten"]) for g in e["gruppen"]] == [
        ("hauptsitzung", ["interaktiv"], 1)]


def test_fremdes_ticket_zaehlt_nicht_mit(welt):
    """Faengt 55330 und spaeteren cwd-Wechsel; nicht andere Harnesses.
    Naechster: test_adapter_kindlaeufe_zaehlen_nicht_doppelt variiert keinen Ort.
    """
    ziel, projects, projekt = welt
    fremd = ziel.with_name("55330")
    spur(projekt / "fremd.jsonl", zeile(fremd), zeile(ziel, ident="spaeter"))
    spur(projekt / "eigen.jsonl", zeile(ziel, ident="hier"), zeile(fremd, ident="wechsel"))
    g = sv.lesen(ziel, projects=projects)["gruppen"]
    assert len(g) == 1 and g[0]["nachrichten"] == 2


def test_zweites_landen_schreibt_nur_den_zuwachs(welt, sender):
    """Faengt wiederholte Landung mit Zaehlbuch, nicht Ingest-Latenz.
    Naechster: test_kosten_je_spur_mittel liest nur fertige Daten.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == len(sender[1]) == 1
    spur(projekt / "s.jsonl", zeile(ziel), zeile(ziel, ident="m2", sek=2, output=17))
    spur(projekt / "s" / "subagents" / "agent-x.jsonl", zeile(ziel, ident="h1"))
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 3
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 17, 7]
    assert [h["verbrauch_nachrichten"] for h in sender[0]] == ["1", "1", "1"]


@pytest.mark.parametrize("fehler", ["gestoert", "abgeschnitten"])
def test_unlesbare_spur_schreibt_nichts_und_landen_laeuft_weiter(welt, sender, lande_sender, monkeypatch, capsys, fehler):
    """Faengt kaputtes Zaehlbuch fail-soft am Lande-Einstieg; nicht echten Merge.
    Umbau: unbekannter lokaler Stand statt unbekannter Backend-Wasserstand.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs hat lesbares Buch.
    """
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))

    import ablage_zustand as az
    buch = Path(az.pfad(sv._zaehlbuch_name(5533)))
    buch.parent.mkdir(parents=True, exist_ok=True)
    buch.write_text("{" if fehler == "abgeschnitten" else '{"schema": 99}', encoding="utf-8")
    assert ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel)) is None
    assert sender[0] == [] and sender[1] == []
    # Neue Meldung unterscheidet Buchen von Versand; keine Sendung bleibt geprueft.
    assert "Zaehlbuch nicht lesbar/schreibbar; NICHTS bestaetigt" in capsys.readouterr().err


def test_huelle_traegt_rolle_ticket_und_nutzung_mit_1h_cache(welt, sender):
    """Faengt Huellen-/Generationsvertrag bis Collector-Konfiguration, nicht Serverpreise.
    Naechster: Test-Verbrauchsfaelle in test_cli_adapter_trace pruefen nur kombinierten Cache.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    sv.schreiben(5533, ziel, projects=projects)
    h, g = sender[0][0], sender[1][0]
    assert h["rolle"] == "hauptsitzung" and h["anlass"] == "sitzung"
    assert h["set_id"] == h["welle_id"] == "ticket-5533"
    assert h["konto"] == "claude:anthropic" and h["kostenart"] == "abo"
    assert h["cli"] == "claude" and h["model"] == "claude-sonnet-5-6"
    assert h["verbrauch_von"] == h["verbrauch_bis"] == "2026-12-25T10:00:01+00:00"
    assert "verbrauch_unlesbar" not in h
    assert "hauptsitzung" in ca.TRACE_LAUF_ROLLEN and "helfer" in ca.TRACE_LAUF_ROLLEN
    assert "sitzung" in ca.TRACE_ANLAESSE
    usage = json.loads(g["metadata"]["ks_sitzungs_usage"])
    assert usage == {"input": 3, "output": 7, "cache_read_input_tokens": 11,
                     "cache_creation_input_tokens": 5, "input_cache_creation_1h": 13}
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/otel_collector.yaml").read_text(encoding="utf-8"))
    regel = config["processors"]["transform/sitzungs_usage"]["trace_statements"][0]
    assert regel == ('set(span.attributes["langfuse.observation.usage_details"], '
        'span.attributes["langsmith.metadata.ks_sitzungs_usage"]) '
        'where span.name == "cli_adapter.sitzung" and '
        'span.attributes["langsmith.metadata.ks_verbrauch_cli"] == "sitzung" and '
        'span.attributes["langsmith.metadata.ks_sitzungs_usage"] != nil')
    assert "transform/sitzungs_usage" in config["service"]["pipelines"]["traces/langfuse"]["processors"]


@pytest.mark.parametrize("kaputt", [b"{\n", b"\x00\n", b"\xff\n"])
def test_kaputte_zeile_sperrt_nicht_und_steht_an_der_huelle(welt, sender, capsys, kaputt):
    """Faengt Dauersperre, verschwiegenes Loch und UTF-8-Abbruch vor dem Rest.
    Faengt nicht die Tokenzahl der kaputten Zeile.
    Naechster: test_unlesbare_mitschrift_sperrt_wasserstand prueft Dateiausfall.
    """
    ziel, projects, projekt = welt
    pfad = projekt / "s.jsonl"
    pfad.write_bytes(json.dumps(zeile(ziel)).encode("utf-8") + b"\n" + kaputt
                     + json.dumps(zeile(ziel, ident="m2", sek=2, output=17)).encode("utf-8") + b"\n")
    spur(projekt / "s" / "subagents" / "agent-x.jsonl", zeile(ziel, ident="h1"))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["unlesbar"] == 1
    assert len(sender[0]) == len(sender[1]) == 2
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [24, 7]
    assert all(h["verbrauch_unlesbar"] == "1" for h in sender[0])
    assert all("verbrauch_bis" in h for h in sender[0])
    assert "1 unlesbare Zeilen" in capsys.readouterr().err
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 2
    assert "verbrauch_unlesbar" in ca.TRACE_METADATA_FELDER
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/otel_collector.yaml").read_text(encoding="utf-8"))
    assert {"key": "langfuse.trace.metadata.verbrauch_unlesbar",
            "from_attribute": "langsmith.metadata.verbrauch_unlesbar",
            "action": "upsert"} in config["processors"]["attributes/langfuse_ks"]["actions"]


def test_unlesbare_mitschrift_sperrt_wasserstand(welt, sender, monkeypatch, capsys):
    """Dateiausfall sperrt weiter, auch wenn andere Dateien lesbar sind.
    Naechster: test_unlesbare_spur_schreibt_nichts_und_landen_laeuft_weiter prueft Netz.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    kaputt = projekt / "kaputt.jsonl"
    spur(kaputt, zeile(ziel, ident="m2"))
    original = Path.open

    def oeffnen(pfad, *args, **kwargs):
        if pfad == kaputt:
            raise OSError("erfundener Dateiausfall")
        return original(pfad, *args, **kwargs)

    monkeypatch.setattr(Path, "open", oeffnen)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["dateien_unlesbar"] == 1 and e["unlesbar"] == 0
    assert sender[0] == sender[1] == []
    assert "Schreiben gesperrt" in capsys.readouterr().err


def test_exportfehler_bestaetigt_keinen_wasserstand(welt, sender, monkeypatch, capsys):
    """Faengt stillen Verlust nach Generation-Exportfehler, nicht HTTP-Bestaetigung.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs nimmt erfolgreichen Export an.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    generation_ausfall(monkeypatch)
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[0]) == 1 and "verbrauch_bis" in sender[0][0]
    assert "Gruppe bleibt offen" in capsys.readouterr().err
    import ablage_zustand as az
    assert az.lies(sv._zaehlbuch_name(5533)) == {}


def test_papier_landung_liest_steuer_ticket_und_nur_zuwachs(welt, sender, lande_sender, monkeypatch):
    """Faengt Lesen im Papier- statt Sitzungsordner bei zweiter Seite.
    Naechster: test_w2e1_landen_ruft_nachlese_nach_der_landung
    prueft den Anschluss, nicht die Herkunft der Sitzungs-Mitschrift.
    Grenze: echte Zielaufloesung und Verbrauch; kein Git-Merge/Backend-Ingest.
    """
    import ticket_sitzung as ts
    ziel, projects, projekt = welt
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    papier = ziel.parent.parent / "papier" / "5533"
    monkeypatch.setattr(ts, "papier_ordner_von", lambda ort: papier)
    code_ziel = ts._landeziel(SimpleNamespace(papier=False), "5533", ziel,
                             {"projekt": None}, ks_bau=True)
    papier_ziel = ts._landeziel(SimpleNamespace(papier=True), "5533", ziel,
                               {"projekt": None}, ks_bau=True)
    assert papier_ziel.ordner == papier and papier_ziel.steuer == ziel
    spur(projekt / "s.jsonl", zeile(ziel))
    ts._sitzungs_verbrauch(5533, code_ziel)
    spur(projekt / "s.jsonl", zeile(ziel), zeile(ziel, ident="m2", sek=2, output=17))
    ts._sitzungs_verbrauch(5533, papier_ziel)
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 17]


@pytest.fixture
def lande_sender(sender, monkeypatch):
    """Prozess-/Netzgrenze ersetzt, echter CLI-Parser und Steuer-Pfad laufen."""
    import ticket_sitzung as ts

    def starten(befehl, **kwargs):
        assert befehl[1].endswith("sitzungs_verbrauch.py")
        assert "--steuer-ordner" in befehl
        return SimpleNamespace(returncode=sv.main(befehl[2:]))

    monkeypatch.setattr(ts.subprocess, "run", starten)


def test_landen_vererbt_keine_spur_umgebung_an_folgebefehle(welt, monkeypatch, capfd):
    """Echter Kindprozess veraendert Spur-Schalter, Eltern bleiben unveraendert.
    V1/H6: einzige echte Prozessprobe; Produktaufruf hat bewusst keine neue Stoppuhr.
    Naechster Papier-Landetest prueft Zuordnung, nicht Prozess-Isolation.
    """
    import os
    import ticket_sitzung as ts
    ziel, _, _ = welt
    skripte = ziel / "scripts"
    skripte.mkdir(parents=True)
    # Wegwerf-Programm an der Prozessgrenze, kein SDK oder echtes Backend.
    (skripte / "sitzungs_verbrauch.py").write_text(
        'import os, sys\nos.environ["LANGSMITH_TRACING"] = "true"\n'
        'assert "--steuer-ordner" in sys.argv\n'
        'print("erfundener-kindprozess")\n', encoding="utf-8")
    monkeypatch.setattr(ts, "SKRIPTE", skripte)
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    vorher = dict(os.environ)
    ts._sitzungs_verbrauch(5533, SimpleNamespace(steuer=ziel / "steuer"))
    assert dict(os.environ) == vorher
    assert "erfundener-kindprozess" in capfd.readouterr().out


@pytest.mark.parametrize("zustand", ["fehlt", "prueffehler"])
def test_ohne_sammel_dienst_laut_und_ohne_endmarke(welt, sender, monkeypatch, capsys, zustand):
    """Echte Ensure-Sicherung, Netzgrenze ausgefallen; kein spaeter Exportabbruch."""
    import otel_collector
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    aufrufe = []

    def ensure(**kw):
        aufrufe.append(kw)
        if zustand == "prueffehler":
            raise OSError("erfunden")
        return {"zustand": "fehlt", "grund": "erfunden"}

    monkeypatch.setattr(otel_collector, "ensure_dienst", ensure)
    assert sv.schreiben(5533, ziel, projects=projects)["offen"] == [["m1"]]
    assert len(aufrufe) == 1
    assert sender[0] == sender[1] == sender[2] == []
    meldung = capsys.readouterr().err
    assert "Kein Verbrauch gesendet" in meldung
    assert "NICHTS geschrieben" not in meldung
    assert "Neustart: python scripts/otel_collector.py stop; python scripts/otel_collector.py start" in meldung


@pytest.mark.parametrize("exportfehler", [False, True])
def test_sitzungs_huelle_gilt_im_modell_bericht_als_lesbar(welt, sender, monkeypatch, exportfehler):
    """Echte Sender-Ausgabe bis Bericht/Reissleine; keine Langfuse-Kostenrechnung."""
    from datetime import date
    import langfuse_modell_bericht as mb
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    if exportfehler:
        generation_ausfall(monkeypatch)
    sv.schreiben(5533, ziel, projects=projects)
    h = dict(id="erfunden", traceId="t", startTime="2026-12-25T10:00:00Z",
             metadata=sender[0][0], output=sender[2][0]["output"])
    assert mb.ausgabe_von(h)["run_status"] == ("run_error" if exportfehler else "ok")
    tag = date(2026, 12, 25)
    b = mb.rechne([h], {h["id"]}, {}, {}, {}, tag, tag, tag)
    assert b["warnungen"]["nicht_lesbar"] == 0
    assert not b["reissleine"]["nicht_lesbar"]
    assert b['huellen_im_fenster'] == 0 and b['zellen'] == []
    assert b['sitzungen'][0]['export_fehler'] == int(exportfehler)
    assert ('Exportfehler: %d' % int(exportfehler)) in mb.text(b)


def test_zwei_gleichzeitige_landungen_senden_nur_einmal(welt, sender):
    """Fehler: Schloss nur beim Buchen laesst beide vorher senden.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs ist seriell.
    Grenze: zwei Faeden mit echtem Datei-Schloss, kein Prozessabsturz.
    """
    from concurrent.futures import ThreadPoolExecutor
    import threading
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    start = threading.Barrier(2)

    def landen():
        start.wait(timeout=5)  # Test-Haengerschutz, keine feste Wartezeit.
        return sv.schreiben(5533, ziel, projects=projects)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(landen), pool.submit(landen)
        ergebnisse = [a.result(timeout=10), b.result(timeout=10)]
    assert sum(e["geschrieben"] for e in ergebnisse) == 1
    assert len(sender[1]) == 1


def test_otlp_puffer_wird_begrenzt_geleert(welt, sender, monkeypatch, capsys):
    """Fehler: Client.flush allein leert kein OTel; dessen Zeitgrenze wird ignoriert.
    Naechster: test_gescheiterter_export_endet_mit_exit_1_und_bleibt_offen hat sofortigen False.
    Grenze: SDK-Grenze blockiert; keine echte HTTP-Annahme.
    """
    import threading
    from opentelemetry import trace
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    monkeypatch.setattr(sv, "VERSAND_WARTE_MS", 10)  # V3: kurze Testfrist, Produktwert unveraendert.
    freigabe, fertig = threading.Event(), threading.Event()
    aufrufe = []

    def flush(**kw):
        aufrufe.append(("client", kw))

    def force_flush(**kw):
        aufrufe.append(("otel", kw))
        try:
            assert freigabe.wait(5)  # Haengerschutz fuer Test-Teardown.
            return True
        finally:
            fertig.set()

    monkeypatch.setattr(sys.modules["langsmith.run_trees"], "get_cached_client",
                        lambda: SimpleNamespace(flush=flush, tracing_queue=SimpleNamespace(unfinished_tasks=0)))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: SimpleNamespace(force_flush=force_flush))
    try:
        assert sv.main(["5533", "--schreiben", "--steuer-ordner", str(ziel)]) == 1
        assert json.loads(capsys.readouterr().out)["offen"] == 1
    finally:
        freigabe.set()
        assert fertig.wait(5)
    assert aufrufe == [("client", {"timeout": 0.01}), ("otel", {"timeout_millis": 10})]


def test_spuren_aus_und_cli_zeigt_nur(welt, sender, monkeypatch, capsys):
    """Faengt versehentlichen Versand ohne Schalter und beim Nur-Zeigen.
    Naechster: TestRiegel1AusWeiche prueft nicht den neuen CLI-Einstieg.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    import wurzeln
    monkeypatch.setattr(wurzeln, 'systemorte', lambda: SimpleNamespace(arbeitsordner_dach=ziel.parent))
    assert sv.main(["5533"]) == 0
    assert json.loads(capsys.readouterr().out)["gruppen"][0]["nachrichten"] == 1
    monkeypatch.delenv("KS_SPUREN_AN")
    assert sv.schreiben(5533, ziel, projects=projects) is None
    assert sender[0] == [] and sender[1] == []


def test_neue_nachrichten_nach_dem_ersten_landen_werden_nachgetragen(welt, sender):
    """Neuer Fehler: neue ID mit aelterem Zeitstempel verschwindet am Wasserstand.
    Naechster: test_zweites_landen_schreibt_nur_den_zuwachs hat neuere Zeiten.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel, sek=20))
    sv.schreiben(5533, ziel, projects=projects)
    spur(projekt / "s.jsonl", zeile(ziel, sek=20), zeile(ziel, "m2", sek=1, output=17))
    # Dieselbe ID taucht danach auch als Helfer auf: weder Rolle noch Zeit
    # duerfen die schon gezaehlte Nachricht wieder freigeben.
    spur(projekt / "s" / "subagents" / "agent-x.jsonl", zeile(ziel, sek=30))
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["geschrieben"] == 1 and e["offen"] == []
    assert [g["ids"] for g in e["gruppen"]] == [["m2"]]
    assert [g["outputs"]["usage_metadata"]["output_tokens"] for g in sender[1]] == [7, 17]


def test_haiku_wird_je_anfrage_in_die_richtige_preisstufe_gelegt(welt, sender):
    """Fehler: kleine Anfragen werden durch Summieren teuer; gemischte Stufen.
    Naechster: test_jede_nachricht_zaehlt_genau_einmal kennt keine Preisstufe.
    """
    ziel, projects, projekt = welt
    nachrichten = []
    for i, eingabe in enumerate((60000, 40000, 100000, 100001), 1):
        z = zeile(ziel, "m%d" % i, sek=i, output=i, model="claude-haiku-5-5")
        z["message"]["usage"]["cache_read_input_tokens"] = eingabe - 21
        nachrichten.append(z)
    spur(projekt / "s.jsonl", *nachrichten)
    e = sv.schreiben(5533, ziel, projects=projects)
    # Ein Paket, Preis pro Nachricht einschliesslich der 100000-Grenze,
    # vollstaendige Usage/Buchung, kein Doppelversand und Collector-Regel.
    assert len(e['gruppen']) == len(sender[1]) == 1
    assert [g["ids"] for g in e["gruppen"]] == [["m1", "m2", "m3", "m4"]]
    nutzung = [json.loads(g["metadata"]["ks_sitzungs_usage"]) for g in sender[1]]
    assert [sum(v for k, v in u.items() if k != "output") for u in nutzung] == [300001]
    assert [u["output"] for u in nutzung] == [10]
    assert json.loads(sender[1][0]['metadata']['ks_sitzungs_kosten'])['total'] == pytest.approx((9 * .1 + 6 * .5 + 199937 * .01 + 15 * .125 + 39 * .2
                          + 3 * .5 + 4 * 2.5 + 99980 * .05 + 5 * .625 + 13) / 1e6)
    assert e["geschrieben"] == 4 and e["offen"] == []
    sv.schreiben(5533, ziel, projects=projects)
    assert len(sender[1]) == 1
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / 'config/otel_collector.yaml').read_text(encoding='utf-8'))
    regel = config['processors']['transform/sitzungs_usage']['trace_statements'][1]
    assert regel == ('set(span.attributes["langfuse.observation.cost_details"], '
        'span.attributes["langsmith.metadata.ks_sitzungs_kosten"]) '
        'where span.name == "cli_adapter.sitzung" and '
        'span.attributes["langsmith.metadata.ks_verbrauch_cli"] == "sitzung" and '
        'span.attributes["langsmith.metadata.ks_sitzungs_kosten"] != nil')


@pytest.mark.parametrize("zustand", ["alt", "fehlt", "nicht_eingebunden", "unbekannt", "kaputt"])
def test_dienst_mit_alter_einstellung_schreibt_nichts(welt, sender, monkeypatch, capsys, zustand):
    """Fehler: gleicher Pfad/antwortender Port bestaetigt noch keine neue Regel.
    Naechster: test_ohne_sammel_dienst_laut_und_ohne_endmarke prueft nur Erreichbarkeit.
    """
    import otel_collector as oc
    import ablage_zustand as az
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    config, start = oc._laufende_einstellung()
    if zustand == "alt":
        start = config.stat().st_mtime - 1
    elif zustand in ("fehlt", "nicht_eingebunden"):
        c = yaml.safe_load(config.read_text(encoding="utf-8"))
        if zustand == "fehlt":
            c["processors"].clear()
        else:
            c["service"]["pipelines"]["traces/langfuse"]["processors"].clear()
        config.write_text(yaml.safe_dump(c), encoding="utf-8")
        start = config.stat().st_mtime + 1
    elif zustand == "kaputt":
        config.write_text("[", encoding="utf-8")
    stand = None if zustand == "unbekannt" else (config, start)
    monkeypatch.setattr(oc, "_laufende_einstellung", lambda: stand)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["offen"] == [["m1"]] and e["geschrieben"] == 0
    assert sender[0] == sender[1] == []
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    assert "python scripts/otel_collector.py stop; python scripts/otel_collector.py start" in capsys.readouterr().err


@pytest.mark.parametrize("fehler", ["generation", "leeren", "leer_exception"])
def test_gescheiterter_export_endet_mit_exit_1_und_bleibt_offen(welt, sender, monkeypatch, capsys, fehler):
    """Fehler: main meldet trotz fehlender Generation/Leer-Bestaetigung Erfolg.
    Naechster: test_exportfehler_bestaetigt_keinen_wasserstand prueft keinen Exit/Retry.
    """
    import ablage_zustand as az
    from opentelemetry import trace
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    def kaputt(**kw):
        raise OSError("erfundener Exportfehler")
    original = sys.modules['langsmith.run_trees'].RunTree
    if fehler == "generation":
        generation_ausfall(monkeypatch)
    else:
        monkeypatch.setattr(trace, "get_tracer_provider", lambda: SimpleNamespace(
            force_flush=kaputt if fehler == "leer_exception" else lambda **kw: False))
    argv = ["5533", "--schreiben", "--steuer-ordner", str(ziel)]
    assert sv.main(argv) == 1
    e = json.loads(capsys.readouterr().out)
    assert e["offen"] == 1 and e["geschrieben"] == 0
    assert az.lies(sv._zaehlbuch_name(5533)) == {}
    monkeypatch.setattr(sys.modules['langsmith.run_trees'], 'RunTree', original)
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: SimpleNamespace(force_flush=lambda **kw: True))
    assert sv.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["geschrieben"] == 1
    assert az.lies(sv._zaehlbuch_name(5533)) == {"m1": True}


@pytest.mark.parametrize("herkunft", ["adapter", "adapter_kind", "fremd", "unbekannt"])
@pytest.mark.parametrize("defekt", ["zeile", "datei"])
def test_kaputte_zeile_in_adapter_mitschrift_zaehlt_nicht(welt, sender, monkeypatch, herkunft, defekt):
    """Fehler: ausgeschlossene Mitschriften lassen gesunden Lauf rot enden.
    Naechster: test_adapter_kindlaeufe_zaehlen_nicht_doppelt hat keine kaputte Zeile.
    """
    ziel, projects, projekt = welt
    spur(projekt / "s.jsonl", zeile(ziel))
    p = projekt / "a.jsonl"
    z = zeile(ziel, ident="ausgeschlossen")
    if herkunft.startswith("adapter"):
        z["entrypoint"] = "sdk-cli"
    elif herkunft == "fremd":
        z["cwd"] = str(ziel.with_name("55330"))
    if herkunft == "adapter_kind":
        spur(p, z)
        p = projekt / "a" / "subagents" / "agent-x.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((b"" if herkunft == "unbekannt" else json.dumps(z).encode("utf-8") + bytes([10]))
                  + (b"{" + bytes([10]) if defekt == "zeile" else b""))
    if defekt == "datei":
        original = Path.open

        @contextlib.contextmanager
        def oeffnen(pfad, *args, **kw):
            with original(pfad, *args, **kw) as datei:
                if pfad == p and args == ("rb",):
                    def zeilen():
                        yield from datei
                        raise OSError("erfundener Lesefehler nach Herkunftszeile")
                    yield zeilen()
                else:
                    yield datei

        monkeypatch.setattr(Path, "open", oeffnen)
    e = sv.schreiben(5533, ziel, projects=projects)
    assert e["unlesbar"] == int(herkunft == "unbekannt" and defekt == "zeile")
    assert e["dateien_unlesbar"] == int(herkunft == "unbekannt" and defekt == "datei")
    erwartet = 0 if herkunft == "unbekannt" and defekt == "datei" else 1
    assert e["geschrieben"] == len(sender[1]) == erwartet
    if erwartet:
        assert ("verbrauch_unlesbar" in sender[0][0]) == (herkunft == "unbekannt")


@pytest.mark.parametrize("antwort", ["gueltig", "mehrere", "leer", "nullzeit", "ungueltige_zeit", "kein_objekt"])
def test_dienst_stand_liest_startzeit_und_pfadschema(monkeypatch, tmp_path, antwort):
    """Fehler: CIM-Antwort muss Zeitpunkt und config-Pfad desselben Dienstes binden.
    Naechster: test_dienst_mit_alter_einstellung_schreibt_nichts setzt die Prozessgrenze.
    Grenze: echte Auswertung, keine echte Windows-CIM-Abfrage.
    """
    import otel_collector as oc
    from datetime import datetime, timezone
    pfad = tmp_path / "erfundene einstellung.yaml"
    obj = {"CommandLine": 'otelcol-contrib.exe --config "' + str(pfad) + '"',
           "Start": "2026-12-28T10:00:00+00:00"}
    if antwort == "nullzeit":
        obj["Start"] = None
    elif antwort == "ungueltige_zeit":
        obj["Start"] = "nicht-zeit"
    daten = [obj, obj] if antwort == "mehrere" else obj
    if antwort == "kein_objekt":
        daten = [3]
    aufrufe = []

    def starten(argv, **kw):
        aufrufe.append((argv, kw))
        return SimpleNamespace(returncode=0, stdout="" if antwort == "leer" else json.dumps(daten))

    monkeypatch.setattr(oc, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(oc.subprocess, "run", starten)
    stand = oc._laufende_einstellung()
    assert stand == ((pfad, datetime(2026, 12, 28, 10, tzinfo=timezone.utc).timestamp())
                     if antwort == "gueltig" else None)
    assert aufrufe[0][0][:3] == ["powershell", "-NoProfile", "-Command"]
    # Fachliche Aenderung laut Auftrag: nur diese Landungsabfrage nutzt 30 s.
    assert aufrufe[0][1]["timeout"] == oc.DIENST_PRUEF_TIMEOUT_S
    assert aufrufe[0][1]["stdin"] == oc.subprocess.DEVNULL
