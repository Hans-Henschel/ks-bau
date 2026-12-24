"""W15 E2: cockpit_kurz (reine Dateilesung im Sammler-Takt). Vertrag: test_cockpit_uebersetzer.py."""
import ast
import json
import subprocess

import pytest
import cockpit_quellen as cq
from test_cockpit_uebersetzer import ROOT, freigabe_schreiben, kurz_modul, url


@pytest.fixture
def kurz(tmp_path, monkeypatch):
    modul = kurz_modul()
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path))
    monkeypatch.setattr(modul, "FREIGABE_DATEI", tmp_path / "freigabe.json")
    return modul


@pytest.mark.parametrize("familie", ["anthropic", "Anthropic", "haiku", "sonnet", "claude-opus"])
def test_r2_freigabe_familien_alias(kurz, familie):
    # test_freigabe_datei prueft bisher nur 'claude', nicht den Registry-Namen.
    from test_cockpit_uebersetzer import freigabe_eintrag
    beleg = kurz.FREIGABE_DATEI.parent / "beleg.json"
    beleg.write_text("{}", encoding="utf-8")
    kurz.FREIGABE_DATEI.write_text(json.dumps({"handgriff": freigabe_eintrag(
        beleg, pruefer_familie=familie)}), encoding="utf-8")
    assert kurz.freigegeben("handgriff") is False


def rund(cache):
    return json.loads(json.dumps(cache))  # wie ueber die Datei


def test_schluessel_und_zustaende(kurz):
    cache = {}
    kurz.merken(cache, "handgriff", url(1), "Alter Text", "Alt kurz")
    cache = rund(cache)
    assert kurz.stand(cache, "handgriff", url(1), "Alter Text") == ("Alt kurz", True)
    assert kurz.stand(cache, "handgriff", url(1), "Neuer Text") == ("Alt kurz", False)
    # neuer Handgriff am selben Ticket: andere Kommentar-URL
    assert kurz.stand(cache, "handgriff", url(1, 2), "Neuer Text") == (None, None)


def test_schluessel_und_zustaende_hooks(kurz):
    cache = {}
    kurz.merken(cache, "hook_zweck", ("E", "A", "h1"), "Zweck eins", "Kurz eins")
    cache = rund(cache)
    assert kurz.stand(cache, "hook_zweck", ("E", "A", "h2"), "Zweck zwei") == (None, None)
    kurz.merken(cache, "hook_zweck", ("E", "A", "h2"), "Zweck zwei", "Kurz zwei")
    cache = rund(cache)
    assert kurz.stand(cache, "hook_zweck", ("E", "A", "h1"), "Zweck eins") == ("Kurz eins", True)
    assert kurz.stand(cache, "hook_zweck", ("E", "A", "h2"), "Zweck zwei") == ("Kurz zwei", True)
    assert kurz.stand(cache, "hook_zweck", ("E", "A", "h1"), "Zweck neu") == ("Kurz eins", False)


@pytest.mark.parametrize("name,neu", [("PROMPT_FASSUNG", "000000000000"), ("MODELL", "claude-anderes")])
def test_schluessel_und_zustaende_fassung_und_modell(kurz, monkeypatch, name, neu):
    cache = {}
    kurz.merken(cache, "handgriff", url(1), "Text", "Kurz")
    monkeypatch.setattr(kurz, name, neu)
    assert kurz.stand(rund(cache), "handgriff", url(1), "Text") == (None, None)
    assert kurz.stand(rund(cache), "handgriff", url(1), "Anderer Text") == (None, None)


def test_schluessel_und_zustaende_titel_gegen_idee(kurz):
    cache = {}
    kurz.merken(cache, "ticket_titel", 7, "Titel des Tickets", "Ticket kurz")
    cache = rund(cache)
    assert kurz.stand(cache, "idee", 7, "Text der Idee") == (None, None)
    kurz.merken(cache, "idee", 7, "Text der Idee", "Idee kurz")
    cache = rund(cache)
    assert kurz.stand(cache, "ticket_titel", 7, "Titel des Tickets") == ("Ticket kurz", True)
    assert kurz.stand(cache, "idee", 7, "Text der Idee") == ("Idee kurz", True)


@pytest.mark.parametrize("fassung", ["PROMPT_FASSUNG", "MODELL"])
def test_schluessel_und_zustaende_neuuebersetzung(tmp_path, monkeypatch, fassung):
    from test_cockpit_uebersetzer import Welt
    welt = Welt(tmp_path, monkeypatch)
    freigabe_schreiben(welt.freigabe, "handgriff")
    welt.quellen(hand=["Dienst neu starten alpha"])
    assert welt.lauf() == 0
    monkeypatch.setattr(welt.kurz, fassung, "000000000000")
    freigabe_schreiben(welt.freigabe, "handgriff")
    assert felder(welt.takt(monkeypatch, "Dienst neu starten alpha")) == [(None, None)]
    assert welt.lauf() == 0
    assert len(welt.aufrufe) == 2


def felder(daten):
    return [(r["kurz_text"], r["kurz_aktuell"]) for r in daten["handgriffe"]]


HALTE = ("Offen in der Abhak-Ansicht: 4\n" + "\n".join(
    f"- #{nr} · Handgriff: {t} · Befehl: `x` · Warum nur Hans: Konto · 1 Tage alt · [Link]({url(nr)})"
    for nr, t in ((1, "Text eins"), (2, "Text zwei neu"), (3, "Text drei")))
    + "\n- #4 · Halt h4 · Stellung aus · 1 Tage alt · Frage: F · Wahl: W · Rückholweg: R · [Link]("
    + url(4) + ")")


@pytest.fixture
def takt(monkeypatch):
    """Echtes halte(); jeder Prozess-Start an der Grenze wird gezaehlt."""
    befehle = []
    def aufruf(args, **kw):
        befehle.append(list(map(str, args)))
        if args[0] == "gh":
            return json.dumps([{"number": n, "state": "OPEN"} for n in (1, 2, 3, 4)])
        return HALTE
    monkeypatch.setattr(cq, "aufruf", aufruf)
    def verboten(*args, **kw):
        raise AssertionError("Takt startet einen Prozess")
    monkeypatch.setattr(subprocess, "Popen", verboten)
    return befehle


def cache_schreiben(kurz, pfad):
    cache = {}
    kurz.merken(cache, "handgriff", url(1), "Text eins", "Kurz eins")
    kurz.merken(cache, "handgriff", url(2), "Text zwei", "Kurz zwei")
    (pfad / "uebersetzer_cache.json").write_text(json.dumps(cache), encoding="utf-8")


def test_felder_passen_zu_detail_liste(kurz, takt, tmp_path):
    freigabe_schreiben(kurz.FREIGABE_DATEI, "handgriff")
    cache_schreiben(kurz, tmp_path)
    d = cq.halte()
    assert felder(d) == [("Kurz eins", True), ("Kurz zwei", False), (None, None)]
    assert all(r["kurz_aktuell"] in (True, False, None) and (r["kurz_aktuell"] is None or r["kurz_text"])
               for r in d["handgriffe"])
    assert [(r["kurz_text"], r["kurz_aktuell"]) for r in d["protokolle"]] == [(None, None)]
    erwartet = dict(zip((1, 2, 3), felder(d)))
    for kopie in (d["kurzliste"], d["sicht"]["handgriffe"]["kurz"]):
        zeilen = [r for r in kopie if r["nr"] in erwartet]
        assert zeilen
        assert all((r["kurz_text"], r["kurz_aktuell"]) == erwartet[r["nr"]] for r in zeilen)


def test_felder_passen_zu_detail_liste_ueber_main(kurz, takt, tmp_path, capsys):
    import cockpit_erzeuger as ce
    freigabe_schreiben(kurz.FREIGABE_DATEI, "handgriff")
    cache_schreiben(kurz, tmp_path)
    assert cq.main(["halte"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert felder(d)[0] == ("Kurz eins", True)
    ce.schema_pruefen("halte", d)


def test_takt_ruft_kein_modell(kurz):
    baum = ast.parse((ROOT / "scripts/cockpit_kurz.py").read_text(encoding="utf-8"))
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen.update(a.name.split(".")[0] for a in knoten.names)
        elif isinstance(knoten, ast.ImportFrom):
            namen.add((knoten.module or "").split(".")[0])
            namen.update(a.name for a in knoten.names)
    assert not namen & {"subprocess", "cli_adapter", "cockpit_uebersetzer", "importlib", "__import__"}


def test_takt_ruft_kein_modell_zaehlattrappe(kurz, takt, tmp_path):
    freigabe_schreiben(kurz.FREIGABE_DATEI, "handgriff")
    d = cq.halte()  # leerer Zwischenspeicher: nichts zu zeigen, nichts nachzuholen
    assert felder(d) == [(None, None)] * 3
    assert not [b for b in takt if "cli_adapter" in " ".join(b) or "uebersetzer" in " ".join(b)]


def test_takt_sorte_ohne_freigabe_null(kurz, takt, tmp_path):
    freigabe_schreiben(kurz.FREIGABE_DATEI)
    cache_schreiben(kurz, tmp_path)
    assert felder(cq.halte()) == [(None, None)] * 3


@pytest.mark.parametrize("datei", ["uebersetzer_cache.json", "freigabe.json"])
def test_takt_unlesbar_meldet_und_aendert_keine_zahl(kurz, takt, tmp_path, capsys, datei):
    freigabe_schreiben(kurz.FREIGABE_DATEI, "handgriff")
    cache_schreiben(kurz, tmp_path)
    gut = cq.halte()
    capsys.readouterr()
    (tmp_path / datei).write_text("kein json", encoding="utf-8")
    d = cq.halte()
    assert felder(d) == [(None, None)] * 3
    assert capsys.readouterr().err.strip()
    for feld in ("offen_gesamt", "offen_tickets", "geschlossen_tickets", "weitere", "nicht_lesbar"):
        assert d[feld] == gut[feld]


def test_r3_familie_registry(kurz, monkeypatch):
    # cr-4: fable (und kuenftige Registry-Aliase) umgeht feste Sperrliste.
    import model_registry
    from test_cockpit_uebersetzer import freigabe_eintrag
    monkeypatch.setattr(model_registry, "CLAUDE_ALIASE", (*model_registry.CLAUDE_ALIASE, "pruefalias"))
    beleg = kurz.FREIGABE_DATEI.parent / "beleg.json"
    beleg.write_text("{}", encoding="utf-8")
    for familie in (*model_registry.CLAUDE_ALIASE, "Fable", "fable-5"):
        kurz.FREIGABE_DATEI.write_text(json.dumps({"handgriff": freigabe_eintrag(
            beleg, pruefer_familie=familie)}), encoding="utf-8")
        assert kurz.freigegeben("handgriff") is False, familie
