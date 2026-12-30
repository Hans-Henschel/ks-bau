"""Kunstwerte; alle Quellen und die Ablage unter tmp_path, keine echte Werkstatt.

Naechste vorhandene Tests: test_worker_werte_beispiele.py Beispiele 1/2/4/5.
Hier zusaetzlich die Modul-Fehler, Maskierung, Pfadgrenzen und leere/kaputte Dateien.
"""
import json
import sys
from pathlib import Path

import pytest

import test_worker_werte_beispiele as ex

welt = ex.welt


@pytest.fixture(autouse=True)
def import_zustand(monkeypatch):
    # Die isolierte Skriptkopie ergaenzt beim Import ihren scripts-Ort (H4).
    monkeypatch.setattr(sys, 'path', list(sys.path))


def modul(welt, **vorgaben):
    return ex.modul(ex.werkzeug(welt, **vorgaben))


# Naechster: Beispiel 1; hier auch direkter expliziter wurzel-Pfad.
# Plan U1 Beispiel 1 | „ist das Ergebnis Zeichen für Zeichen der ursprüngliche Text“.
@pytest.mark.parametrize('ende', ['\n', '\r\n', ''])
def test_muster_ergibt_ausgangsdatei_byte_gleich(welt, ende):
    m = modul(welt, NAME=None)
    ex.werte(welt.rechner, NAME='Erika Beispiel-Müller $x')
    ex.vorlage(welt, 'probe.md', 'Grüße @@{NAME}' + ende)
    assert m.lesen('probe.md', welt.werkstatt).encode('utf-8') == ('Grüße Erika Beispiel-Müller $x' + ende).encode('utf-8')


# Naechster: Beispiel 2; hier direkt einsetzen() statt nur lesen/CLI.
# Plan U1 Beispiel 2 | „nennt beide Namen und die Datei zum Eintragen“.
def test_fehlende_und_leere_werte_nennt_alle_namen(welt):
    m = modul(welt, DA=None, FEHLT=None, LEER=None, LEERRAUM=None)
    ex.werte(welt.rechner, DA='Probe', LEER='', LEERRAUM=' \t ')
    with pytest.raises(m.WorkerFehler) as e:
        m.einsetzen('@@{DA} @@{FEHLT} @@{LEER} @@{LEERRAUM}', 'quelle.md')
    assert all(n in str(e.value) for n in ('FEHLT', 'LEER', 'LEERRAUM', 'quelle.md', str(welt.rechner)))


# Naechster: Beispiel 2 prueft fehlende gueltige Namen, keine Syntaxfehler.
# Plan U1 Bauteil | „@@{ mit anderem Inhalt ist ein Fehler“.
@pytest.mark.parametrize('text', ['@@{klein}', '@@{', '@@{NAME-NEIN}', '@@{}'])
def test_tippfehler_im_platzhalter_bricht_ab(welt, text):
    m = modul(welt)
    with pytest.raises(m.WorkerFehler, match='Platzhalter'):
        m.einsetzen(text, 'probe.md')


# Naechster: Beispiel 5 hat fehlende Datei, hier kaputte Dateien UND Zugriffssperre.
# Plan U1 Beispiel 5 | „dann läuft alles wie heute“.
def test_text_ohne_platzhalter_oeffnet_keine_wertedatei(welt, monkeypatch):
    m = modul(welt)
    ex.schreibe(welt.rechner, b'{kaputt')
    ex.schreibe(m.VORGABE, b'{kaputt')
    monkeypatch.setattr(m, 'laden', lambda *a, **k: pytest.fail('Wertedatei geoeffnet'))
    text = 'Grüße\r\n@@ -1 +1 @@ @@NAME {KS_SYSTEM_ORT}\n'
    ex.vorlage(welt, 'probe.md', text)
    assert m.lesen('probe.md') == text


# Naechster: Beispiel 2 nur fehlende Werte, keine kaputte Form oder unbekannte Schluessel.
# Plan U1 Bauteil | „Kaputte Datei oder Name, den die Vorgabe-Liste nicht kennt: Abbruch.“
def test_kaputte_datei_und_unbekannter_name_brechen_ab(welt):
    m = modul(welt, NAME='neutral')
    for roh in (b'{kaputt', b'[]', b'{"version":2,"werte":{}}',
                b'{"version":1,"werte":{"FALSCH":"x"}}',
                b'{"version":1,"werte":{"NAME":"a\\nb"}}',
                b'{"version":1,"werte":{"NAME":42}}'):
        ex.schreibe(welt.rechner, roh)
        with pytest.raises(m.WorkerFehler):
            m.einsetzen('@@{NAME}', 'probe.md')
    ex.werte(welt.rechner, NAME='Probe')
    ex.schreibe(m.VORGABE, b'{kaputt')
    with pytest.raises(m.WorkerFehler):
        m.einsetzen('@@{NAME}', 'probe.md')
    for rel in ('../probe.md', 'bots/../probe.md', str(welt.werkstatt / 'probe.md'), 'C:\\probe.md', '..\\probe.md'):
        with pytest.raises(m.WorkerFehler, match='relativ'):
            m.lesen(rel)


# Naechster: Beispiel 1 nur Markdown; XML/JSON muessen Sonderzeichen schuetzen.
# Plan U1 Bauteil | „In .xml werden &, <, > maskiert“.
def test_wert_wird_in_xml_und_json_maskiert(welt):
    import xml.etree.ElementTree as ET
    m = modul(welt, NAME=None)
    wert = 'Erika & <Beispiel> "x" \\ $x'
    ex.werte(welt.rechner, NAME=wert)
    xml = m.einsetzen('<name>@@{NAME}</name>', 'probe.task.xml')
    assert '&amp;' in xml and '&lt;' in xml and '&gt;' in xml
    assert ET.fromstring(xml).text == wert
    assert json.loads(m.einsetzen('{"name":"@@{NAME}"}', 'probe.json')) == {'name': wert}


# Naechster: Beispiel 4 CLI; hier Index statt Arbeitskopie und fehlende Namensliste.
# Plan U1 Beispiel 4 | „und ist nie grün“.
def test_gleichlauf_gleich_abweichung_und_ohne_muster(welt, tmp_path, capsys):
    m = modul(welt)
    muster = tmp_path / 'muster'
    leer = tmp_path / 'leer'
    for repo in (muster, leer, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        ex.git(repo, 'init', '-q')
    rel = 'docs/worker/probe.md'
    ex.schreibe(welt.werkstatt / rel, 'Kopf\nErika Beispiel\n')
    ex.git(welt.werkstatt, 'add', rel)
    ex.git(welt.werkstatt, 'commit', '-qm', 'probe')
    ex.namen(muster, NAME=None)
    ex.werte(welt.rechner, NAME='Erika Beispiel')
    ex.schreibe(muster / rel, 'Kopf\n@@{NAME}\n')
    ex.git(muster, 'add', '.')
    def lauf(repo=muster):
        return m.main(['gleichlauf', '--werkstatt', str(welt.werkstatt), '--muster', str(repo),
                       '--werte', str(welt.rechner), '--stand', 'HEAD'])
    assert lauf() == 0
    ex.schreibe(muster / rel, 'nicht vorgemerkt')
    assert lauf() == 0
    ex.schreibe(muster / rel, 'Kopf\n@@{NAME}!\n')
    ex.git(muster, 'add', rel)
    assert lauf() == 1
    assert 'probe.md: Zeile 2' in capsys.readouterr().out
    assert lauf(leer) == 2
    assert 'nichts verglichen' in capsys.readouterr().out
    ex.git(muster, 'rm', '--cached', 'config/worker_werte.json')
    assert lauf() == 2


# Naechster: test_gleichlauf_gleich_abweichung_und_ohne_muster hat nur Platzhalter.
# Plan U1 Bauteil | „Vergleich mit git show <stand>:<pfad> der Werkstatt“.
def test_gleichlauf_vergleicht_auch_dateien_ohne_platzhalter(welt, tmp_path, capsys):
    m = modul(welt)
    muster = tmp_path / 'muster'
    for repo in (muster, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        ex.git(repo, 'init', '-q')
    ex.namen(muster)
    ex.werte(welt.rechner)
    rel = 'docs/worker/probe.md'
    for repo in (muster, welt.werkstatt):
        ex.schreibe(repo / rel, 'Kopf\nText\n')
        ex.git(repo, 'add', '.')
    ex.git(welt.werkstatt, 'commit', '-qm', 'probe')

    def lauf():
        return m.main(['gleichlauf', '--werkstatt', str(welt.werkstatt), '--muster', str(muster),
                       '--werte', str(welt.rechner), '--stand', 'HEAD'])

    assert lauf() == 0
    assert '1 verglichen; 0 noch nicht umgezogen' in capsys.readouterr().out
    ex.schreibe(muster / rel, 'Kopf\nTexX\n')
    ex.git(muster, 'add', rel)
    assert lauf() == 1
    assert 'probe.md: Zeile 2' in capsys.readouterr().out
    ex.schreibe(muster / rel, 'Kopf\nText\n')
    ex.git(muster, 'add', rel)
    ex.schreibe(muster / 'docs/worker/neu.md', 'ohne Platzhalter')
    assert lauf() == 1
    assert 'neu.md: nicht im Index' in capsys.readouterr().out
    ex.git(muster, 'add', 'docs/worker/neu.md')
    assert lauf() == 1
    assert 'neu.md: nur im Muster' in capsys.readouterr().out
    ex.git(muster, 'rm', '--cached', '-r', 'docs/worker')
    assert lauf() == 2
    meldung = capsys.readouterr().out
    assert 'nichts verglichen' in meldung and 'neu.md: nicht im Index' in meldung


# Naechster: Beispiel 2 CLI; hier auch bestehendes Ziel unveraendert und verbotene rel.
# Plan U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
def test_ausgeben_schreibt_bei_fehlendem_wert_keine_datei(welt, tmp_path):
    m = modul(welt, NAME=None)
    ex.vorlage(welt, 'probe.md', 'Kopf\n@@{NAME}\n')
    ziel = tmp_path / 'aus.md'
    args = ['ausgeben', 'probe.md', '--ziel', str(ziel)]
    assert m.main(args) == 2
    assert not ziel.exists()
    ziel.write_bytes(b'vorher\r\n')
    assert m.main(args) == 2
    assert ziel.read_bytes() == b'vorher\r\n'
    assert m.main(['ausgeben', '../probe.md', '--ziel', str(ziel)]) == 2
    assert json.loads(Path(m.VORGABE).read_bytes())['werte']['NAME']['vorgabe'] is None
