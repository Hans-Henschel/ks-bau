"""#6477: Die End-Meldung der Treue-Pruefung nennt je Pruefer den Ausschlussgrund.

Faengt fehlende oder vertauschte Gruende auf dem Weg gegencheck, kontra, Graph;
nicht das Verhalten echter Programme und Konten.
"""
import json
import subprocess
from types import SimpleNamespace

import pytest

import test_kontingent_wahl as wahlwelt
from test_kontingent_wahl import A, A2, B, C, KARTE, _leser, _paare, _stand, _state, _zeile, gc, gp, pr
import pruef_runden

welt = wahlwelt.welt  # Fixture: feste Karte und Familien, kein echter Bestand

GRUENDE = [{"modell": "agy/agy/gemini-x", "grund": "Programm agy nicht zugelassen"},
           {"modell": "opencode/openai/gpt-x", "grund": "Kontingent bis morgen"}]


def _halt(**kw):
    bericht = {"verb": "treue", "geprueft_von": "0 von 2", "pruefer": []}
    bericht.update(kw)
    return bericht


def _knoten(monkeypatch, ordner, bericht, stderr=""):
    """treue_node mit ersetzter Prozessgrenze; (Ergebnis, Anzahl Aufrufe)."""
    aufrufe = []

    def run(cmd, **kw):
        aufrufe.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, json.dumps(bericht), stderr)

    monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda state: False)
    monkeypatch.setattr(gp, "_treue_ablage_ordner", lambda: ordner)
    monkeypatch.setattr(gp.subprocess, "run", run)
    state = _state(vorfeld_tor_scharf=True, workspace_root=str(ordner), plan_docs=[],
                   konzept_doc="konzept.md", hauptplan_doc="hauptplan.md")
    return gp.treue_node(state), len(aufrufe)


def _motor(monkeypatch, ordner, motor_stdout):
    """kontra.treue mit ersetztem Motor-Prozess; die Ausgabe als dict."""
    from test_kontra import _treue_docs, _treue_lauf
    docs = _treue_docs(ordner)
    with monkeypatch.context() as m:
        return _treue_lauf(m, ordner, docs, rc=1, stdout=motor_stdout)[2]


def test_beide_gruende_in_der_endmeldung(monkeypatch, tmp_path):
    bericht = _halt(nicht_pruefbar="kontingent", kontingent_bis="morgen",
                    keine_zweite_familie=GRUENDE)
    ergebnis, aufrufe = _knoten(monkeypatch, tmp_path, bericht)
    assert aufrufe == 1
    grund = ergebnis["vorfeld_block_grund"]
    for eintrag in GRUENDE:
        assert "%s · %s" % (eintrag["modell"], eintrag["grund"]) in grund


def test_ohne_gruende_meldung_wie_bisher(monkeypatch, tmp_path):
    bericht = _halt(nicht_pruefbar="kontingent", kontingent_bis="morgen")
    ergebnis, _ = _knoten(monkeypatch, tmp_path, bericht)
    assert ergebnis["vorfeld_block_grund"] == (
        "Treue-Station: Kontingent: passende Pruefer-Konten leer; "
        "frueheste Rueckkehr morgen")


def test_nur_programm_grund_statt_json_fehler(monkeypatch, tmp_path):
    ergebnis, aufrufe = _knoten(monkeypatch, tmp_path,
                                _halt(keine_zweite_familie=GRUENDE[:1]))
    assert aufrufe == 1
    assert ergebnis["vorfeld_block_grund"] == (
        "Treue-Station: " + gc.zweite_familie_text(GRUENDE[:1]))
    assert ergebnis["treue_geprueft_von"] == "0 von 2"


def test_kontra_reicht_gruende_weiter(monkeypatch, tmp_path):
    motor = {"findings": [], "keine_zweite_familie": GRUENDE, "exit_verdict": "LAUF-FEHLER"}
    ausgabe = _motor(monkeypatch, tmp_path, json.dumps(motor))
    assert ausgabe["keine_zweite_familie"] == GRUENDE


def _pruefe_wahl(monkeypatch, welt, capsys, override, kandidaten=None):
    """Echter cmd_check bis zur Graph-Meldung; (kontra-Ausgabe, Graph-Ergebnis).

    stderr des Motors geht an den Knoten weiter, wie es kontra durchreicht.
    """
    zeile = _zeile()
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    zugaenge = kandidaten or (lambda: _paare([A, B, C]))
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: zugaenge())
    # #6477: agy ist zugelassen; als "nicht zugelassenes Programm" dient die gekuerzte Liste.
    monkeypatch.setattr(gc, "TREUE_CLIS", tuple(c for c in gc.TREUE_CLIS if c != "agy"))
    # Ersetzt nur die Versions-Probe installierter Programme.
    monkeypatch.setattr(gc, "treue_faehig",
                        lambda cli, *a: (cli in gc.TREUE_CLIS, "Test-Probe"))
    monkeypatch.setattr(gc, "run_adapter", lambda *a, **kw: pytest.fail("kein Start"))
    # H5: Pruefrunden-Buch und Halte-Tafel des echten Rechners bleiben unberuehrt.
    monkeypatch.setattr(pruef_runden, "git_orte", lambda start=None: (welt, welt / "buch"))
    monkeypatch.setattr(gc, "familien_frei", lambda args, hinweis=False: False)
    prompt, konzept, plan = (welt / n for n in ("prompt.md", "k.md", "p.md"))
    for datei in (prompt, konzept, plan):
        datei.write_text("Pruefen " + datei.name, encoding="utf-8")
    args = SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art="treue", bau_modell=None, pruefer_override=override,
        papier_datei=[str(konzept), str(plan)],
        _karte_fn=lambda: KARTE, _drift_namen=[],
        _kandidaten_fn=zugaenge,
        _rotation_pfad=str(welt / "rotation.json"))
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    motor = capsys.readouterr()
    ausgabe = _motor(monkeypatch, welt, motor.out)
    return ausgabe, _knoten(monkeypatch, welt, ausgabe, motor.err)[0]


def test_durchstich_wahl_bis_meldung(monkeypatch, welt, capsys):
    ausgabe, ergebnis = _pruefe_wahl(monkeypatch, welt, capsys, [])

    gruende ={e["modell"]: e["grund"] for e in ausgabe["keine_zweite_familie"]}
    programm = gruende["/".join(C)]
    konto = gruende["/".join(A)]
    assert programm == "Programm agy nicht zugelassen: kein Treue-Leseprofil"
    assert konto.startswith("Kontingent bis ")
    grund = ergebnis["vorfeld_block_grund"]
    assert "%s · %s" % ("/".join(C), programm) in grund
    assert "%s · %s" % ("/".join(A), konto) in grund


def test_andere_sperr_ursache_steht_in_der_meldung(monkeypatch, welt, capsys):
    # Gesetztes Paar aus zwei Pruefern derselben Familie: das Schloss lehnt es ab.
    paar = ["%d=%s:%s" % (platz, cli, model) for platz, (cli, model) in enumerate((A, A2))]
    ausgabe, ergebnis = _pruefe_wahl(monkeypatch, welt, capsys, paar)

    ursache = ausgabe["sperr_grund"]
    assert "Beide Pruefer gehoeren zur Familie 'openai'" in ursache
    grund = ergebnis["vorfeld_block_grund"]
    assert grund.count(ursache) == 1
    assert grund.index(ursache) < grund.index("keine zweite Familie verfügbar")


def test_registry_ausfall_bleibt_werkzeugfehler(monkeypatch, welt, capsys):
    def kaputt():
        raise OSError("Probe-Registry weg")

    ausgabe, ergebnis = _pruefe_wahl(monkeypatch, welt, capsys, [], kaputt)

    assert "sperr_grund" not in ausgabe
    assert "Probe-Registry weg" in ergebnis["vorfeld_block_grund"]


def test_abhilfe_hinweis_steht_in_der_meldung(monkeypatch, tmp_path):
    hinweis = "Abhilfe: Befehl-Probe"
    for extra in ({}, {"nicht_pruefbar": "kontingent", "kontingent_bis": "morgen"}):
        motor = dict(extra, findings=[], keine_zweite_familie=GRUENDE,
                     familien_hinweis=hinweis, exit_verdict="LAUF-FEHLER")
        ausgabe = _motor(monkeypatch, tmp_path, json.dumps(motor))
        grund = _knoten(monkeypatch, tmp_path, ausgabe)[0]["vorfeld_block_grund"]
        assert grund.count(hinweis) == 1
        assert grund.index(GRUENDE[-1]["grund"]) < grund.index(hinweis)
