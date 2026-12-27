"""W-C #5429: echte Ablage, kuenstliche Orte, Uhr und Mitschriften.

Starter-Faelle mit echtem Auftragskopf: test_worker_tafel_werkstatt.py.
Faengt nicht: GitHub-Versand, echte Platten, fremde Mitschriftformate.
"""
import datetime as dt
import importlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

@pytest.fixture
def welt(tmp_path, monkeypatch):
    b = importlib.import_module("orte_bericht")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    root = tmp_path / "platte"
    root.mkdir()
    liste_datei = tmp_path / "orte.json"
    liste_datei.write_text(json.dumps({"version": 1, "zwecke": {}, "zonen": [
        {"pfad": root.as_posix(), "eintraege": [{"name": "erlaubt", "grund": "Test"}]}]}),
        encoding="utf-8")
    liste = b.orte.laden(liste_datei)
    # Echte Skriptsuche, aber kein Lesen des ganzen Arbeitsbaums je Test.
    # Die beiden Skript-Lesetests setzen hier eigene, inhaltlich scharfe Ordner.
    skripte = tmp_path / "skripte_leer"
    skripte.mkdir()
    monkeypatch.setattr(b, "__file__", str(skripte / "orte_bericht.py"))
    class Welt:
        zeit = dt.datetime(2026, 12, 24, 12, tzinfo=dt.timezone.utc)
        stand = None
        protokoll = []

        def lauf(self, pruefen=False, stand="aktuell"):
            return b.laufen(liste, stand=self.stand if stand == "aktuell" else stand,
                            nur_pruefen=pruefen, uhr=lambda: self.zeit,
                            laufwerke=lambda: [], mitschriften_wurzeln=lambda fehler: [tmp_path / "mits"],
                            protokoll=self.protokoll)

        def bestaetige(self, ergebnis):
            self.stand = ergebnis["staende"]

        def neu(self, name="neu"):
            p = root / name
            p.mkdir()
            return p

        def schrift(self, ziel, sitzung="s1", befehl=None, helfer=None, zeit=None):
            ordner = tmp_path / "mits" / "projekt"
            ordner.mkdir(parents=True, exist_ok=True)
            p = ordner / (sitzung + ".jsonl")
            z = {"type": "assistant", "sessionId": sitzung, "agentId": helfer,
                 "cwd": root.as_posix(), "timestamp": (zeit or self.zeit).isoformat(),
                 "message": {"content": [{"type": "tool_use", "name": "Bash",
                                         "input": {"command": befehl or f'mkdir "{ziel.as_posix()}"'}}]}}
            p.write_text(json.dumps(z) + "\n", encoding="utf-8")
            os.utime(p, (self.zeit.timestamp(), self.zeit.timestamp()))
            return p

    w = Welt()
    w.b, w.root, w.tmp, w.liste = b, root, tmp_path, liste
    w.echte_anlagezeit = b.anlagezeit
    anlagen = {}
    # Feste Uhr auch fuer die OS-Anlagezeit; echte Verzeichnis-Eintraege bleiben.
    def anlage(stat, pfad):
        # DirEntry.stat liefert unter Windows st_ino=0; der Pfad ist die Naht.
        return anlagen.setdefault(str(pfad), w.zeit.isoformat())
    monkeypatch.setattr(b, "anlagezeit", anlage)
    w.bestaetige(w.lauf())
    return w


def test_neuer_ordner_steht_mit_ort_zeit_und_unbekannt(welt):
    p = welt.neu()
    e = welt.lauf()
    assert len(e["melden"]) == 1
    f = e["melden"][0]
    assert f["pfad"] == p.as_posix() and f["zeit"]
    assert f["verursacher"]["sitzung"] == "unbekannt" and f["verursacher"]["konto"]
    assert all(t in e["klartext"] for t in (p.as_posix(), "unbekannt", "ohne Grund"))


@pytest.mark.parametrize("unlesbar", [None, "suche", "datei"])
def test_skripte_werden_je_lauf_nur_einmal_gelesen(welt, monkeypatch, unlesbar):
    """Echter Lauf: keine Suche ohne Fund, ein Lesegang fuer mehrere Funde."""
    skripte = welt.tmp / "scripts"
    skripte.mkdir()
    a, b = skripte / "a.py", skripte / "b.py"
    # Runde 5: Hinweis braucht ein ganzes Literal statt eines beliebigen Wortes.
    a.write_text('ort = "fund_eins"', encoding="utf-8")
    b.write_text('ort = "fund_zwei"', encoding="utf-8")
    monkeypatch.setattr(welt.b, "__file__", str(skripte / "orte_bericht.py"))
    scandir, read_text = os.scandir, Path.read_text
    suchen, gelesen = [], []

    def scan(pfad):
        if Path(pfad) == skripte:
            suchen.append(pfad)
            if unlesbar == "suche":
                raise OSError("nicht lesbar")
        return scandir(pfad)

    def lesen(pfad, *args, **kwargs):
        if pfad.parent == skripte:
            gelesen.append(pfad.name)
            if unlesbar == "datei":
                raise OSError("nicht lesbar")
        return read_text(pfad, *args, **kwargs)

    monkeypatch.setattr(os, "scandir", scan)
    monkeypatch.setattr(Path, "read_text", lesen)
    assert welt.lauf()["melden"] == []
    assert suchen == gelesen == []
    welt.neu("fund_eins")
    welt.neu("fund_zwei")
    for lauf in (1, 2):
        e = welt.lauf()
        assert len(e["melden"]) == 2
        assert len(suchen) == lauf
        assert sorted(gelesen) == ([] if unlesbar == "suche" else sorted(["a.py", "b.py"] * lauf))
        ursache = ("Ursache offen (Skriptsuche nicht lesbar)" if unlesbar
                   else "Ursache offen (Ort im Programm: Hinweis, kein Beweis)")
        assert {f["ursache"] for f in e["melden"]} == {ursache}
        assert ursache in e["klartext"]
    welt.bestaetige(e)
    assert welt.lauf()["melden"] == []
    assert len(suchen) == 2


def test_klebename_nennt_sitzung_und_ursache(welt):
    p = welt.neu("DUsersHansAppDataTemp")
    welt.schrift(p)
    f = welt.lauf()["melden"][0]
    assert f["verursacher"]["sitzung"] == "s1"
    assert f["ursache"] == "schraegstrich-verloren"
    assert welt.b._klebeursache("D\uf03aUsersHansAppDataTemp") == "schraegstrich-verloren"


def test_tag_ohne_neues_meldet_nichts_und_veraendert_nichts(welt):
    p = welt.neu()
    welt.bestaetige(welt.lauf())
    vorher = list(welt.root.iterdir())
    assert welt.lauf()["melden"] == []
    assert list(welt.root.iterdir()) == vorher and p.is_dir()


def test_laufwerk_ohne_zone_ist_nicht_geregelt(welt):
    e = welt.b.laufen(welt.liste, laufwerke=lambda: ["Q:/"],
                      uhr=lambda: welt.zeit, mitschriften_wurzeln=lambda fehler: [], protokoll=[])
    assert any("nicht geregelt" in f["text"] and "Q:/" in f["text"] for f in e["melden"])


def test_pruefung_schreibt_nichts(welt):
    welt.neu()
    vorher = {p.name: p.read_bytes() for p in (welt.tmp / "ablage_zustand").iterdir() if p.is_file()}
    e = welt.lauf(pruefen=True)
    assert e["staende"] == welt.stand
    assert vorher == {p.name: p.read_bytes() for p in (welt.tmp / "ablage_zustand").iterdir() if p.is_file()}


def test_neue_zone_und_fehlendes_laufwerk_melden_keinen_bestand(welt):
    welt.neu("bestand")
    welt.bestaetige(welt.lauf())
    welt.root.rename(welt.tmp / "abwesend")
    welt.bestaetige(welt.lauf())
    (welt.tmp / "abwesend").rename(welt.root)
    extra = welt.tmp / "extra"
    extra.mkdir()
    (extra / "bestand2").mkdir()
    welt.liste["zonen"].append({"pfad": extra.as_posix(), "eintraege": []})
    assert welt.lauf()["melden"] == []


@pytest.mark.parametrize("kaputt", [False, True])
def test_vergleichsstand_verloren_kaputt_und_fehlend(welt, kaputt):
    p = welt.tmp / "ablage_zustand/orte_schnappschuss.json"
    if kaputt:
        p.write_text("{", encoding="utf-8")
    else:
        p.unlink()
    e = welt.lauf()
    assert any("Vergleichsstand verloren" in f["kennung"] for f in e["melden"])


def test_alltagsname_nur_der_anlegende_aufruf(welt):
    p = welt.neu("tmp")
    welt.schrift(p, "leser", f'cat "{p.as_posix()}"')
    welt.schrift(p, "schreiber")
    e = welt.lauf()
    assert e["melden"][0]["verursacher"]["sitzung"] == "schreiber"
    assert "mkdir" not in json.dumps(e) and "command" not in json.dumps(e)


def test_zwei_sitzungen_ergeben_unbekannt(welt):
    p = welt.neu()
    welt.schrift(p, "eins")
    welt.schrift(p, "zwei")
    assert welt.lauf()["melden"][0]["verursacher"]["sitzung"] == "unbekannt"


@pytest.mark.parametrize("quelle", ["protokoll", "mitschrift"])
@pytest.mark.parametrize("haupt_zuerst", [False, True])
def test_hauptsitzung_und_helfer_nennen_nur_die_sitzung(welt, quelle, haupt_zuerst):
    p = welt.neu()
    helfer = [None, "h1"] if haupt_zuerst else ["h1", None]
    if quelle == "protokoll":
        welt.protokoll = [
            {"art": "warnung", "zeit": welt.zeit.isoformat(), "pfad": str(p),
             "sitzung": "s1", "helfer": h, "werkzeug": "Write"} for h in helfer]
    else:
        zeilen = [welt.schrift(p, helfer=h).read_text(encoding="utf-8") for h in helfer]
        welt.schrift(p).write_text("".join(zeilen), encoding="utf-8")
    e = welt.lauf()
    v = e["melden"][0]["verursacher"]
    assert v["sitzung"] == "s1" and v["helfer"] is None
    assert v["konto"] and "Helfer h1" not in e["klartext"]


@pytest.mark.parametrize("versatz", [-11, -10, 0, 60])
def test_alter_grund_gilt_nicht_fuer_neuen_eintrag(welt, versatz):
    p = welt.neu()
    welt.protokoll = [{"art": "grund", "zeit": (
        welt.zeit + dt.timedelta(minutes=versatz)).isoformat(),
        "pfad": str(p), "grund": "Messung X"}]
    e = welt.lauf()
    f = e["melden"][0]
    assert f["grund"] == ("Messung X" if versatz >= -10 else None)
    assert ("nachgereichter Grund" in e["klartext"]) == (versatz >= -10)
    assert ("ohne Grund" in e["klartext"]) == (versatz < -10)
    welt.bestaetige(e)
    assert welt.lauf()["melden"] == []


@pytest.mark.parametrize("versand", [False, True])
def test_mitschrift_fehler_wird_nicht_als_behoben_geschlossen(welt, versand):
    p = welt.neu()
    schrift = welt.schrift(p)
    with schrift.open("a", encoding="utf-8") as fh:
        fh.write("{kaputt\n{kaputt\n")
    erster = welt.lauf()
    fehler = next(f for f in erster["melden"] if f["art"] == "fehler")
    assert fehler["anzahl"] == 2
    assert not fehler.get("dauerhaft")
    assert welt.zeit.date().isoformat() in fehler["kennung"]
    if versand:
        welt.bestaetige(erster)
    welt.zeit += dt.timedelta(days=1)
    zweiter = welt.lauf()
    if not versand:
        assert fehler in zweiter["melden"]  # Keine erneute Suche fuer den offenen Fund.
        welt.bestaetige(zweiter)
        zweiter = welt.lauf()
    assert zweiter["melden"] == []
    assert fehler["kennung"] in zweiter["schliessen"]  # Einmalfall, keine Behebung.
    welt.bestaetige(zweiter)
    assert fehler["kennung"] not in welt.lauf()["schliessen"]
    welt.neu("anderer")
    # Die echte Dateiauswahl filtert nach mtime; am Folgetag erneut beschrieben.
    os.utime(schrift, (welt.zeit.timestamp(), welt.zeit.timestamp()))
    dritter = welt.lauf()
    erneut = next(f for f in dritter["melden"] if f["art"] == "fehler")
    assert erneut["kennung"] != fehler["kennung"] and erneut["anzahl"] == 2


def test_hineinverschobener_ordner_nutzt_fenster(welt, monkeypatch):
    p = welt.neu()
    welt.zeit += dt.timedelta(days=1)
    welt.schrift(p, zeit=welt.zeit - dt.timedelta(hours=1))
    # OS-Anlagezeit ist nicht portabel setzbar: nur die Stat-Systemgrenze ersetzen.
    original = welt.b.schnappschuss
    def scan(liste):
        n = original(liste)
        n["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = (
            welt.zeit - dt.timedelta(days=10)).isoformat()
        return n
    monkeypatch.setattr(welt.b, "schnappschuss", scan)
    f = welt.lauf()["melden"][0]
    assert f["verursacher"]["sitzung"] == "s1"


def test_viele_fehler_ein_buendel_unter_der_grenze(welt):
    welt.protokoll = [{"art": "fehler", "zeit": welt.zeit.isoformat(),
                      "grund": "Lesefehler", "pfad": ""} for _ in range(2000)]
    e = welt.lauf()
    assert len(e["melden"]) == 1 and e["melden"][0]["anzahl"] == 2000
    assert len(e["klartext"]) < 65536


def test_mehr_als_50_rest_kommt_im_naechsten_lauf(welt):
    for i in range(53):
        welt.neu(f"neu{i:02}")
    e = welt.lauf()
    assert len(e["melden"]) == 50 and "3" in e["klartext"] and "Obergrenze" in e["klartext"]
    welt.bestaetige(e)
    rest = welt.lauf()
    assert len(rest["melden"]) == 3
    assert not {f["kennung"] for f in e["melden"]} & {f["kennung"] for f in rest["melden"]}


def test_wochenzahl_und_quote_ueber_mehrere_tage(welt):
    welt.neu("eins")
    welt.bestaetige(welt.lauf())
    welt.zeit += dt.timedelta(days=2)
    p = welt.neu("zwei")
    welt.schrift(p)
    e = welt.lauf()
    assert e["zahlen"]["woche_ohne_liste"] == 2
    assert e["zahlen"]["unbekannt_quote"] == 0.5
    assert sum(e["zahlen"]["a4_14_tage"]["ursachen"].values()) == 2
    assert e["zahlen"]["a4_14_tage"]["ursache_offen"] == 1
    welt.bestaetige(e)
    welt.zeit += dt.timedelta(days=36)
    e = welt.lauf()
    assert e["zahlen"]["woche_ohne_liste"] == 0 and e["zahlen"]["aufbewahrt"] == 0


def test_klebename_gegen_urspruengliches_befehlsziel(welt):
    """Nicht nur identischer Klebename, sondern der Originalpfad muss passen."""
    p = welt.neu("CUsersHansAppDataTemp")
    welt.schrift(p, befehl='mkdir "C:/Users/Hans/AppData/Temp"')
    e = welt.lauf()
    assert e["melden"][0]["verursacher"]["sitzung"] == "s1"
    assert e["melden"][0]["ursache"] == "schraegstrich-verloren"


def test_unlesbare_mitschrift_und_helfer_werden_nicht_still(welt):
    """Kaputte JSON-Zeile wird gezaehlt; ein belegter Helfer wird genannt."""
    p = welt.neu()
    schrift = welt.schrift(p, helfer="h1")
    with schrift.open("a", encoding="utf-8") as fh:
        fh.write("{kaputt\n")
    e = welt.lauf()
    # Runde 2: fachliche Korrektur, kein schwaecherer Check: ein Helfer ist eindeutig.
    assert e["melden"][0]["verursacher"]["sitzung"] == "s1"
    assert e["melden"][0]["verursacher"]["helfer"] == "h1"
    assert any(f["art"] == "fehler" and f["anzahl"] == 1 for f in e["melden"])


def test_ort_platzhalter_wird_aufgeloest(welt, monkeypatch):
    class Orte:
        system_ort = str(welt.root)
    monkeypatch.setattr(importlib.import_module("scripts.wurzeln"), "systemorte", lambda env=None: Orte())
    monkeypatch.setenv("TEMP", str(welt.root))
    welt.liste["zonen"] = [{"pfad": "<Ort>", "eintraege": []},
                           {"pfad": "%TEMP%", "eintraege": []}]
    welt.bestaetige(welt.lauf())
    p = welt.neu("platzhalter")
    e = welt.b.laufen(welt.liste, stand=welt.stand, uhr=lambda: welt.zeit,
                      laufwerke=lambda: [welt.root.drive + "/"],
                      mitschriften_wurzeln=lambda fehler: [], protokoll=[])
    assert [f["pfad"] for f in e["melden"] if f["art"] == "fund"] == [p.as_posix()]
    assert not any(f["art"] == "laufwerk" for f in e["melden"])


@pytest.mark.parametrize("ziel", ["a.txt", "sub/x"])
def test_datei_unter_neuem_ordner_nennt_den_anleger(welt, ziel):
    p = welt.neu()
    welt.schrift(p / ziel, sitzung="anleger")
    # Gleiches Praefix ohne Pfadgrenze ist kein Beleg fuer den neuen Ordner.
    welt.schrift(welt.root / "neu2" / ziel, sitzung="anderer")
    f = welt.lauf()["melden"][0]
    assert f["verursacher"]["sitzung"] == "anleger"
    assert "anderer" not in json.dumps(f)


@pytest.mark.parametrize("helfer", [("h1",), ("h1", "h2")])
def test_ein_helfer_wird_genannt_zwei_ergeben_unbekannt(welt, helfer):
    p = welt.neu()
    welt.protokoll = [{"art": "warnung", "zeit": welt.zeit.isoformat(), "pfad": str(p),
                       "sitzung": "s1", "helfer": h, "werkzeug": "Write"} for h in helfer]
    e = welt.lauf()
    v = e["melden"][0]["verursacher"]
    if len(helfer) == 1:
        assert v["sitzung"] == "s1" and v["helfer"] == "h1"
        assert "Helfer h1" in e["klartext"]
    else:
        assert v["sitzung"] == "unbekannt" and v["helfer"] is None
    assert v["konto"]


def test_fehlerzeile_mit_meldung_erscheint_im_buendel(welt):
    welt.protokoll = [
        {"art": "fehler", "zeit": welt.zeit.isoformat(), **felder}
        for felder in ({"meldung": "Leser kaputt", "grund": None},
                       {"meldung": "Leser kaputt", "grund": "nicht dieser Text"},
                       {"grund": "Alttext"}, {"grund": None})]
    e = welt.lauf()
    assert {f["text"]: f["anzahl"] for f in e["melden"]} == {
        "Leser kaputt": 2, "Alttext": 1, "Fehler ohne Meldung": 1}
    assert "Leser kaputt" in e["klartext"] and "nicht dieser Text" not in e["klartext"]


def test_alte_warnungen_wiederholen_sich_nicht_und_sprengen_nichts(welt):
    # Erstlauf ohne bestaetigten Stand: nur letzte 24 Stunden.
    def warn(pfad, wann):
        return {"art": "warnung", "zeit": wann.isoformat(), "pfad": str(pfad)}
    welt.protokoll = [warn(welt.tmp / "alt", welt.zeit - dt.timedelta(days=2)),
                      warn(welt.tmp / "frisch", welt.zeit - dt.timedelta(hours=1))]
    erster = welt.lauf(stand=None)
    assert "Warnungen: 1;" in erster["klartext"]
    assert "schon wieder weg: " + str(welt.tmp / "alt") not in erster["klartext"]
    welt.bestaetige(erster)
    welt.zeit += dt.timedelta(days=1)
    welt.protokoll += [warn(welt.tmp / f"weg{i:03}", welt.zeit - dt.timedelta(hours=1))
                       for i in range(63) for _ in range(2)]
    # Unbestaetigter Versand darf die Warnungen nicht verschlucken.
    e = welt.lauf()
    assert e["klartext"] == welt.lauf()["klartext"]
    assert "Warnungen: 63;" in e["klartext"]
    assert e["klartext"].count("schon wieder weg: ") == 50
    assert "weitere verschwundene Pfade: 13" in e["klartext"]
    assert str(welt.tmp / "frisch") not in e["klartext"]
    assert len(e["klartext"]) < 65536
    welt.bestaetige(e)
    folge = welt.lauf()
    assert "Warnungen: 0;" in folge["klartext"] and "schon wieder weg:" not in folge["klartext"]
    assert "a4_14_tage" in folge["zahlen"] and "woche_ohne_liste" in folge["zahlen"]


@pytest.mark.parametrize("fall", ["ort", "vergleich", "fremd"])
def test_ort_nicht_bestimmbar_nennt_den_grund(welt, monkeypatch, capsys, fall):
    def laden():
        return welt.liste
    monkeypatch.setattr(welt.b.orte, "laden", laden)
    if fall == "ort":
        def zonen(liste):
            raise welt.b.orte.OrteFehler("<Ort> nicht bestimmbar: Systemort fehlt")
        monkeypatch.setattr(welt.b.orte, "zonen", zonen)
        argv = ["--json", "--nur-pruefen"]
    elif fall == "vergleich":
        argv = ["--json", "--nur-pruefen", "--stand", '{"schnappschuss":"verloren"}']
    else:
        def kaputt():
            raise ValueError("VERTRAULICHER_BEFEHL")
        monkeypatch.setattr(welt.b.orte, "laden", kaputt)
        argv = ["--json", "--nur-pruefen"]
    assert welt.b.main(argv) == 1
    text = capsys.readouterr().err
    if fall == "ort":
        assert "<Ort> nicht bestimmbar: Systemort fehlt" in text
    elif fall == "vergleich":
        assert "Vergleichsstand verloren" in text
    else:
        assert "ValueError" in text and "VERTRAULICHER_BEFEHL" not in text


def test_rest_ueber_50_behaelt_verursacher(welt):
    welt.zeit += dt.timedelta(hours=1)
    for i in range(51):
        p = welt.neu(f"rest{i:02}")
    welt.schrift(p, sitzung="anleger")
    # Stat-Naht merkt die Anlage vor dem spaeteren Berichtszeitpunkt.
    welt.b.schnappschuss(welt.liste)
    welt.zeit += dt.timedelta(minutes=30)
    erster = welt.lauf()
    welt.bestaetige(erster)
    welt.zeit += dt.timedelta(hours=2)
    welt.schrift(p / "spaeter.txt", sitzung="fremder")
    rest = welt.lauf()["melden"]
    assert len(rest) == 1 and rest[0]["pfad"] == p.as_posix()
    assert rest[0]["verursacher"]["sitzung"] == "anleger"
    assert rest[0]["bis"] == (welt.zeit - dt.timedelta(hours=2)).isoformat()


@pytest.mark.parametrize("versand", ["gescheitert", "zurueckgestellt"])
def test_fehlende_zone_behaelt_stand_und_offenen_fund(welt, versand):
    welt.neu("altbestand")
    welt.bestaetige(welt.lauf())
    welt.zeit += dt.timedelta(hours=1)
    p = welt.neu("z_offen")
    welt.schrift(p, sitzung="anleger")
    if versand == "zurueckgestellt":
        for i in range(50):
            welt.neu(f"a{i:02}")
    erster = welt.lauf()
    if versand == "zurueckgestellt":
        welt.bestaetige(erster)
    welt.root.rename(welt.tmp / "abwesend")
    welt.zeit += dt.timedelta(hours=1)
    welt.protokoll = [{"art": "aufgehalten", "zeit": welt.zeit.isoformat(), "grund": "Probe"}]
    abwesend = welt.lauf()
    assert any(f["art"] == "aufgehalten" for f in abwesend["melden"])
    welt.bestaetige(abwesend)
    (welt.tmp / "abwesend").rename(welt.root)
    welt.zeit += dt.timedelta(hours=1)
    welt.schrift(p / "spaeter.txt", sitzung="fremder")
    rueckkehr = welt.lauf()
    funde = [f for f in rueckkehr["melden"] if f["art"] == "fund"]
    assert [f["name"] for f in funde].count("z_offen") == 1
    assert "altbestand" not in [f["name"] for f in funde]
    offen = next(f for f in funde if f["name"] == "z_offen")
    assert offen["verursacher"]["sitzung"] == "anleger"
    welt.bestaetige(rueckkehr)
    assert welt.lauf()["melden"] == []


@pytest.mark.parametrize("altformat", [False, True])
def test_verschobener_ordner_nach_zonen_ausfall_nutzt_letzten_zonen_stand(welt, monkeypatch, altformat):
    seit = welt.zeit
    if altformat:
        def ohne_zonenzeit(daten):
            for name in ("bestaetigt", "kandidat"):
                stand = daten[name] if name == "bestaetigt" else daten[name]["stand"]
                for zone in stand["snapshot"]["zonen"].values():
                    zone.pop("zeit", None)
            daten.pop("offen", None)
            return daten
        assert welt.b.ablage.aendere(welt.b.SNAP_DATEI, ohne_zonenzeit)
    welt.root.rename(welt.tmp / "abwesend")
    welt.zeit += dt.timedelta(hours=2)
    welt.protokoll = [{"art": "aufgehalten", "zeit": welt.zeit.isoformat(), "grund": "Probe"}]
    welt.bestaetige(welt.lauf())
    (welt.tmp / "abwesend").rename(welt.root)
    p = welt.neu()
    welt.schrift(p, sitzung="verschieber", zeit=seit + dt.timedelta(hours=1))
    welt.zeit += dt.timedelta(hours=1)
    original = welt.b.schnappschuss

    def scan(liste):
        n = original(liste)
        n["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = (
            seit - dt.timedelta(days=10)).isoformat()
        return n

    monkeypatch.setattr(welt.b, "schnappschuss", scan)
    fund = next(f for f in welt.lauf()["melden"] if f["art"] == "fund")
    assert fund["seit"] == seit.isoformat()
    assert fund["verursacher"]["sitzung"] == "verschieber"


@pytest.mark.parametrize("zurueckgestellt", [False, True])
def test_spaetere_gleiche_fehler_desselben_tages_werden_gemeldet(welt, zurueckgestellt):
    zeile = {"art": "fehler", "zeit": welt.zeit.isoformat(), "meldung": "Leser kaputt"}
    welt.protokoll = [dict(zeile) for _ in range(3)]
    erster = welt.lauf()
    welt.bestaetige(erster)
    assert welt.lauf()["melden"] == []
    welt.zeit += dt.timedelta(hours=1)
    # Auch identische Zeitstempel sind einzelne neue Protokollzeilen.
    welt.protokoll += [dict(zeile) for _ in range(5)]
    if zurueckgestellt:
        for i in range(50):
            welt.neu(f"vorrang{i:02}")
        vorrang = welt.lauf()
        assert all(f["art"] == "fund" for f in vorrang["melden"])
        welt.bestaetige(vorrang)
    zweiter = welt.lauf()
    assert len(zweiter["melden"]) == 1
    buendel = zweiter["melden"][0]
    assert buendel["anzahl"] == 5
    assert buendel["kennung"] != erster["melden"][0]["kennung"]
    welt.protokoll += [dict(zeile) for _ in range(2)]
    # Ein bereits vorbereitetes, noch nicht quittiertes Buendel bleibt stabil.
    assert welt.lauf()["melden"] == zweiter["melden"]
    welt.bestaetige(zweiter)
    dritter = welt.lauf()
    assert len(dritter["melden"]) == 1 and dritter["melden"][0]["anzahl"] == 2
    assert dritter["melden"][0]["kennung"] != buendel["kennung"]
    welt.bestaetige(dritter)
    assert welt.lauf()["melden"] == []


@pytest.mark.parametrize("klasse", [KeyError, RuntimeError])
def test_unerwartete_ausnahme_nennt_nur_die_klasse(welt, monkeypatch, capsys, klasse):
    def kaputt():
        raise klasse("VERTRAULICHER_BEFEHL")

    monkeypatch.setattr(welt.b.orte, "laden", kaputt)
    try:
        code = welt.b.main(["--json", "--nur-pruefen"])
    except Exception as exc:
        assert False, f"Ausnahme entkommt: {type(exc).__name__}"
    assert code == 1
    ausgabe = capsys.readouterr()
    assert klasse.__name__ in ausgabe.err
    assert "VERTRAULICHER_BEFEHL" not in ausgabe.err + ausgabe.out
    assert "Traceback" not in ausgabe.err and ausgabe.out == ""


@pytest.mark.parametrize("wert", [None, "kaputt"])
def test_unlesbare_protokollzeit_zaehlt_als_lesefehler(welt, wert):
    welt.protokoll = [{"art": "aufgehalten", "grund": "VERTRAULICHER_BEFEHL"},
                      {"art": "warnung", "zeit": wert, "pfad": str(welt.root / "weg")},
                      {"art": "fehler", "zeit": wert, "meldung": "VERTRAULICHER_BEFEHL"}]
    e = welt.lauf()
    assert any(f["art"] == "fehler" and f["anzahl"] == 3 for f in e["melden"])
    assert "VERTRAULICHER_BEFEHL" not in json.dumps(e)


def test_geaenderte_anlagezeit_oeffnet_neues_fundfenster(welt, monkeypatch):
    p = welt.neu()
    welt.schrift(p, sitzung="erster")
    erster = welt.lauf()
    welt.zeit += dt.timedelta(hours=2)
    welt.schrift(p, sitzung="neuer")
    original = welt.b.schnappschuss

    def scan(liste):
        n = original(liste)
        n["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = welt.zeit.isoformat()
        return n

    monkeypatch.setattr(welt.b, "schnappschuss", scan)
    zweiter = welt.lauf()["melden"][0]
    assert zweiter["kennung"] != erster["melden"][0]["kennung"]
    assert zweiter["bis"] == welt.zeit.isoformat()
    assert zweiter["verursacher"]["sitzung"] == "neuer"


@pytest.mark.parametrize("datei", ["orte_funde.json", "orte_schnappschuss.json"])
@pytest.mark.parametrize("nur_einmal", [False, True])
def test_gesperrte_ablage_bricht_ab_und_erhaelt_daten(welt, monkeypatch, datei, nur_einmal):
    """Anders als kaputter Inhalt darf ein OS-Lesefehler niemals neu erfassen."""
    import builtins
    welt.neu()
    welt.bestaetige(welt.lauf())
    welt.lauf()
    ordner = welt.tmp / "ablage_zustand"
    vorher = {p.name: p.read_bytes() for p in ordner.iterdir() if p.is_file()}
    oeffnen = builtins.open
    versuche = []

    def gesperrt(pfad, *args, **kwargs):
        if Path(pfad) == ordner / datei:
            versuche.append(pfad)
            if not nur_einmal or len(versuche) == 1:
                raise PermissionError("Test-Sperre")
        return oeffnen(pfad, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", gesperrt)
    monkeypatch.setattr(welt.b.orte, "laden", lambda: welt.liste)
    assert welt.b.main(["--json"]) == 1
    assert vorher == {p.name: p.read_bytes() for p in ordner.iterdir() if p.is_file()}


def _starter_kommentar(e):
    """Echte Formatierer, einschliesslich sichtbarer Fallliste und Merkmal."""
    import html
    import worker_start as s
    text = s.erwaehnungen_entschaerfen(s.merkmale_entschaerfen(e["klartext"]))
    bericht = "orte-bericht · Lauf 2026-12-24\n\n" + text
    bericht += "\n\n" + s.faelle_merkmal("orte-bericht", e["melden"])
    bericht += "\n<!-- worker-stand: orte-bericht %s -->" % s.marker_json(e["staende"])
    liste = "Neue Fälle:\n" + "\n".join(
        "- " + s.erwaehnungen_entschaerfen(html.escape(f["kennung"])) for f in e["melden"])
    return (s.chat_ansicht(bericht, len(e["melden"])) + "\n\n" + liste + "\n\n"
            + s.faelle_merkmal("orte-bericht", e["melden"]))


def test_lange_texte_bleiben_unter_der_kommentar_grenze(welt):
    import worker_start
    welt.protokoll = [{"art": "aufgehalten", "zeit": welt.zeit.isoformat(),
                      "grund": str(i) + "<@name>&" * 2000} for i in range(50)]
    e = welt.lauf()
    assert e["melden"] and "[gekuerzt]" in e["klartext"]
    assert len(_starter_kommentar(e)) < worker_start.KOMMENTAR_ZEICHEN
    # Lange Metadaten werden ebenfalls angezeigt, aber mit sichtbarer Kuerzung.
    for i in range(50):
        p = welt.neu(f"lang{i:02}")
        welt.protokoll.append({"art": "warnung", "zeit": welt.zeit.isoformat(),
                              "pfad": str(p), "sitzung": "s" * 3000,
                              "helfer": "h" * 3000, "werkzeug": "w" * 3000})
    e = welt.lauf()
    assert 1 <= len(e["melden"]) < 50
    assert "noch unbestaetigt" in e["klartext"]
    assert len(_starter_kommentar(e)) < worker_start.KOMMENTAR_ZEICHEN


def test_dauerhafter_lesefehler_wird_nur_einmal_gemeldet(welt):
    zeile = {"art": "warnung", "zeit": "kaputt"}
    welt.protokoll = [zeile]
    erster = welt.lauf()
    kennung = erster["melden"][0]["kennung"]
    welt.bestaetige(erster)
    welt.zeit += dt.timedelta(days=1)
    assert welt.lauf()["melden"] == []
    welt.protokoll.append(dict(zeile))
    zweiter = welt.lauf()
    assert zweiter["melden"][0]["anzahl"] == 2
    assert zweiter["melden"][0]["kennung"] != kennung
    welt.bestaetige(zweiter)
    welt.protokoll = []
    welt.bestaetige(welt.lauf())
    welt.protokoll = [zeile]
    assert welt.lauf()["melden"][0]["kennung"] == kennung


def test_fruehere_einmalfaelle_werden_geschlossen(welt):
    welt.neu()
    welt.protokoll = [{"art": "aufgehalten", "zeit": welt.zeit.isoformat(), "grund": "Probe"},
                      {"art": "warnung", "zeit": "kaputt"}]
    erster = welt.lauf()
    einmal = {f["kennung"] for f in erster["melden"] if f.get("anzahl") != 1}
    dauer = next(f["kennung"] for f in erster["melden"] if f.get("anzahl") == 1)
    welt.bestaetige(erster)
    assert welt.lauf(pruefen=True).get("schliessen", []) == []
    zweiter = welt.lauf()
    assert set(zweiter["schliessen"]) == einmal and dauer not in zweiter["schliessen"]
    welt.bestaetige(zweiter)
    welt.protokoll = []
    assert dauer in welt.lauf()["schliessen"]


@pytest.mark.parametrize("zurueckgestellt", [False, True])
def test_unversendeter_fund_bleibt_auch_nach_loeschung(welt, zurueckgestellt):
    p = welt.neu("z_offen")
    welt.schrift(p, sitzung="anleger")
    if zurueckgestellt:
        for i in range(50):
            welt.neu(f"a{i:02}")
    erster = welt.lauf()
    if zurueckgestellt:
        welt.bestaetige(erster)
    p.rmdir()
    zweiter = welt.lauf()
    fund = next(f for f in zweiter["melden"] if f.get("name") == "z_offen")
    assert fund["verursacher"]["sitzung"] == "anleger"
    assert "schon wieder weg" in zweiter["klartext"]
    welt.bestaetige(zweiter)
    assert welt.lauf()["melden"] == []


def test_klebename_geht_auch_auf_cp1252_ausgabe(welt, monkeypatch):
    p = welt.neu("C\uf03aUsersHansAppDataTemp")
    welt.schrift(p)
    monkeypatch.setattr(welt.b.orte, "laden", lambda: welt.liste)
    laufen = welt.b.laufen
    def testlauf(liste, **kwargs):
        return laufen(liste, stand=welt.stand, uhr=lambda: welt.zeit,
                      laufwerke=lambda: [], mitschriften_wurzeln=lambda fehler: [welt.tmp / "mits"],
                      protokoll=welt.protokoll, nur_pruefen=kwargs["nur_pruefen"])
    monkeypatch.setattr(welt.b, "laufen", testlauf)
    roh = io.BytesIO()
    aus = io.TextIOWrapper(roh, encoding="cp1252")
    monkeypatch.setattr(welt.b.sys, "stdout", aus)
    try:
        assert welt.b.main([]) == 0
        aus.flush()
        text = roh.getvalue().decode("utf-8")
        assert p.name in text and "s1" in text and "schraegstrich-verloren" in text
    finally:
        aus.detach()


def test_handlauf_ohne_stand_erhaelt_versandten_kandidaten(welt):
    welt.neu("versandt")
    versandt = welt.lauf()
    welt.neu("handlauf")
    welt.zeit += dt.timedelta(hours=1)
    welt.lauf(stand=None)
    pruefung = welt.lauf(pruefen=True, stand=versandt["staende"])
    assert pruefung["staende"] == versandt["staende"]
    assert pruefung["melden"] == versandt["melden"]
    assert pruefung.get("schliessen", []) == []
    nachher = welt.lauf(stand=versandt["staende"])
    assert [f["name"] for f in nachher["melden"] if f["art"] == "fund"] == ["handlauf"]
    assert not any("Vergleichsstand verloren" in f["kennung"] for f in nachher["melden"])
    for _ in range(11):
        welt.zeit += dt.timedelta(minutes=1)
        spaeter = welt.lauf(stand=None)
    gespeichert = welt.b.ablage.lies(welt.b.SNAP_DATEI)
    assert len(gespeichert["kandidaten"]) == 10
    assert "Kandidaten-Obergrenze 10" in spaeter["klartext"]


def test_warnung_ohne_sitzung_verdeckt_mitschrift_nicht(welt):
    p = welt.neu()
    welt.schrift(p, sitzung="belegt")
    welt.protokoll = [{"art": "warnung", "zeit": welt.zeit.isoformat(),
                      "pfad": str(p), "sitzung": None}]
    assert welt.lauf()["melden"][0]["verursacher"]["sitzung"] == "belegt"


def test_alltagsname_im_skripttext_ist_kein_fester_ort(welt, monkeypatch):
    skripte = welt.tmp / "scripts"
    sub = skripte / "sub"
    sub.mkdir(parents=True)
    (skripte / "a.py").write_text(
        "tmp_variable = 'temporaer'\nbeispiel = \"prefix'tmp'suffix\"\n"
        "zusatz = f'tmp{1}'\n# 'tmp'\n", encoding="utf-8")
    (skripte / "orte_bericht.py").write_text('ort = "tmp"\n', encoding="utf-8")
    (sub / "b.py").write_text('ort = "D:/fest/sub"\nanderer = "literal"\n', encoding="utf-8")
    monkeypatch.setattr(welt.b, "__file__", str(skripte / "orte_bericht.py"))
    for name in ("tmp", "fest", "literal"):
        p = welt.neu(name)
        welt.schrift(p, sitzung=name)
    ursachen = {f["name"]: f["ursache"] for f in welt.lauf()["melden"]}
    assert ursachen["tmp"] == "Agent waehlt Ort frei"
    assert all(ursachen[n] == "Ort im Programm (Hinweis, kein Beweis)" for n in ("fest", "literal"))


@pytest.mark.parametrize("anlage", [-11644473600, 0, None])
def test_ungewoehnliche_namen_und_zeiten_blockieren_nicht(welt, monkeypatch, anlage):
    # Echte NTFS-Namen mit Surrogaten sind plattformabhaengig: nur scandir ersetzen.
    monkeypatch.setattr(welt.b, "anlagezeit", welt.echte_anlagezeit)
    scan = os.scandir
    name = "sonder_\\ud800_\ud800"
    stat = SimpleNamespace(st_birthtime=anlage, st_ctime=0)

    class Eintrag:
        path = welt.root.as_posix() + "/" + name
        def stat(self, **kwargs):
            return stat
    Eintrag.name = name

    class Scan:
        def __enter__(self):
            return iter([Eintrag()])
        def __exit__(self, *args):
            return False

    def lesen(pfad):
        return Scan() if Path(pfad) == welt.root else scan(pfad)

    monkeypatch.setattr(os, "scandir", lesen)
    e = welt.lauf()
    # Runde 5: JSON allein genuegt nicht; auch der empfangende SQLite-Worker
    # braucht UTF-8-sichere Texte. Das Original muss in der Fund-Ablage bleiben.
    anzeige = name.encode("utf-8", "backslashreplace").decode("utf-8")
    assert len(e["melden"]) == 1 and e["melden"][0]["name"] == anzeige
    assert e["melden"][0]["anlage"].startswith("1601" if anlage == -11644473600 else "1970")
    import worker_ablage
    assert isinstance(worker_ablage.lauf_schreiben(
        "orte-bericht", "bericht", e["klartext"], e["melden"], True), int)
    welt.bestaetige(e)
    assert welt.lauf()["melden"] == []
    (welt.tmp / "ablage_zustand/orte_schnappschuss.json").read_text(encoding="utf-8")
    gespeichert = welt.b._ablage_lesen(welt.b.FUND_DATEI, [])
    assert gespeichert["funde"][0]["name"] == name


def test_gelistete_systemdatei_neu_angelegt_bleibt_still(welt, monkeypatch):
    p = welt.neu("erlaubt")
    welt.bestaetige(welt.lauf())
    welt.lauf()
    original = welt.b.schnappschuss
    welt.zeit += dt.timedelta(days=1)
    def neu(liste):
        daten = original(liste)
        daten["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = welt.zeit.isoformat()
        return daten
    monkeypatch.setattr(welt.b, "schnappschuss", neu)
    assert welt.lauf()["melden"] == []
    welt.neu("ohne_liste")
    assert [f["name"] for f in welt.lauf()["melden"]] == ["ohne_liste"]


def test_vergleichsstand_verloren_steht_auch_bei_vielen_funden(welt):
    welt.lauf()  # Den leeren Anfangsbestand vor dem Verlust bestaetigen.
    for i in range(welt.b.MAX_MELDEN + 1):
        welt.neu(f"fund{i:02}")
    e = welt.lauf(stand={"schnappschuss": "unbekannte-quittung"})
    assert len(e["melden"]) == welt.b.MAX_MELDEN
    assert e["melden"][0]["kennung"].startswith("Vergleichsstand verloren")
    assert all(f["art"] == "fund" for f in e["melden"][1:])
    assert "frueher gemeldete Faelle auf der Tafel von Hand zu schliessen" in e["klartext"]
    assert e["klartext"].index("Vergleichsstand verloren") < e["klartext"].index("fund00")


@pytest.mark.parametrize("fall", ["fehlt", "gelistet", "neu", "laufwerk"])
def test_weg_heisst_nur_wirklich_weg(welt, monkeypatch, fall):
    if fall == "laufwerk":
        welt.zeit += dt.timedelta(minutes=1)
        pfad = "Q:/nicht_erreichbar/neu"
        welt.protokoll = [{"art": "warnung", "zeit": welt.zeit.isoformat(), "pfad": pfad}]
        lexists = os.path.lexists
        isdir = os.path.isdir
        monkeypatch.setattr(os.path, "lexists",
                            lambda p: False if str(p).startswith("Q:") else lexists(p))
        monkeypatch.setattr(os.path, "isdir",
                            lambda p: False if str(p).startswith("Q:") else isdir(p))
        e = welt.lauf()
        assert "nicht pruefbar: " + pfad in e["klartext"]
        assert "schon wieder weg: " + pfad not in e["klartext"]
        return
    p = welt.neu()
    welt.schrift(p, sitzung="erster")
    erster = welt.lauf()
    kennung = erster["melden"][0]["kennung"]
    if fall == "fehlt":
        p.rmdir()
    elif fall == "gelistet":
        # Bestand mit altem Namen, dann unversendet neu angelegt, dann gelistet:
        # vergleich() laesst ihn aus, der offene Fund muss trotzdem bleiben.
        welt.bestaetige(erster)
        welt.lauf()
        original = welt.b.schnappschuss
        welt.zeit += dt.timedelta(hours=1)
        def scan(liste):
            daten = original(liste)
            daten["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = welt.zeit.isoformat()
            return daten
        monkeypatch.setattr(welt.b, "schnappschuss", scan)
        kennung = welt.lauf()["melden"][0]["kennung"]
        welt.liste["zonen"][0]["eintraege"].append({"name": p.name, "grund": "nachgetragen"})
    else:
        original = welt.b.schnappschuss
        welt.zeit += dt.timedelta(hours=1)
        def scan(liste):
            daten = original(liste)
            daten["zonen"][welt.root.as_posix()]["eintraege"][p.name]["anlage"] = welt.zeit.isoformat()
            return daten
        monkeypatch.setattr(welt.b, "schnappschuss", scan)
        welt.schrift(p, sitzung="zweiter")
    e = welt.lauf()
    funde = [f for f in e["melden"] if f["art"] == "fund"]
    assert len(funde) == 1
    f = funde[0]
    assert bool(f.get("weg")) == (fall == "fehlt")
    assert ("schon wieder weg" in e["klartext"]) == (fall == "fehlt")
    if fall == "neu":
        assert f["kennung"] != kennung and f["verursacher"]["sitzung"] == "zweiter"
    else:
        assert f["kennung"] == kennung
    if fall == "gelistet":
        assert f["gelistet"] and f["grund"] == "nachgetragen"
        assert "in Liste: nachgetragen" in e["klartext"]
    welt.bestaetige(e)
    assert welt.lauf()["melden"] == []


@pytest.mark.parametrize("fall", ["gesperrt", "osfehler", "eintrag"])
def test_gesperrter_profilordner_stoppt_den_bericht_nicht(welt, monkeypatch, fall):
    p = welt.neu("aus_home")
    welt.schrift(p, sitzung="home-sitzung")
    home = welt.tmp / "home"
    (home / ".claude").mkdir(parents=True)
    (welt.tmp / "mits").rename(home / ".claude/projects")
    monkeypatch.setattr(Path, "home", lambda: home)
    appdata = welt.tmp / "appdata"
    profiles = appdata / "orca/claude-profiles"
    (profiles / "gut/home/projects").mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    scan = os.scandir
    gelesen = []

    def kaputt(**kwargs):
        raise OSError("VERTRAULICHER_BEFEHL")

    class Scan:
        def __enter__(self):
            with scan(profiles) as it:
                return iter([SimpleNamespace(is_symlink=lambda: False, is_dir=kaputt), *list(it)])
        def __exit__(self, *args):
            return False

    def lesen(pfad):
        gelesen.append(Path(pfad))
        if Path(pfad) == profiles:
            if fall == "eintrag":
                return Scan()
            raise (PermissionError if fall == "gesperrt" else OSError)("VERTRAULICHER_BEFEHL")
        return scan(pfad)

    monkeypatch.setattr(os, "scandir", lesen)
    e = welt.b.laufen(welt.liste, stand=welt.stand, uhr=lambda: welt.zeit,
                      laufwerke=lambda: [], protokoll=[])
    f = next(f for f in e["melden"] if f["art"] == "fund")
    assert f["verursacher"]["sitzung"] == "home-sitzung"
    assert any(f["art"] == "fehler" and f["anzahl"] == 1
               and "Profile" in f["text"] for f in e["melden"])
    assert "VERTRAULICHER_BEFEHL" not in json.dumps(e)
    if fall == "eintrag":
        assert profiles / "gut/home/projects" in gelesen
