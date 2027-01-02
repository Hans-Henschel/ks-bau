"""W9.8: prozessfreie Wiederanlauf-/Sperr-Vertraege, keine echte Ablage.

Gefangener Fehler: lauf endet ohne Wiederanlauf; kein sicherer Sperrschalter.
Naechster Bestand: Runner-Schleifentest prueft run.cmd, nicht den Dauer-Lauf.
Sperre/Log-Trennung haben keinen Bestandstest (Suchbeleg: neue Namen fehlen).
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import herzschlag_dauer as hd


@pytest.fixture(autouse=True)
def ablage(monkeypatch, tmp_path):
    # Bestands-Waechter erlaubt nur diesen Test-Unterordner und dessen Kinder.
    tmp_path = tmp_path / "ablage_zustand"
    tmp_path.mkdir(exist_ok=True)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path))
    # Jede unerwartete Prozessgrenze ist ein Testfehler, niemals ein echter Start.
    def verboten(*args, **kwargs):
        pytest.fail("unerwarteter echter Kindstart")
    # subprocess existiert schon im Bestand der hz-Abhaengigkeit.
    monkeypatch.setattr(hd.hz.subprocess, "run", verboten)
    return tmp_path


def zeilen(ablage):
    return [json.loads(z) for z in (ablage / hd.PROTOKOLL_NAME).read_text(
        encoding="utf-8").splitlines()]


def abbrechen(*args):
    raise KeyboardInterrupt


def test_schleife_startet_nach_ende_neu_und_protokolliert(monkeypatch, ablage, capsys):
    ausgaenge = iter([3, 0])
    reihenfolge = []
    def start():
        try:
            rc = next(ausgaenge)
        except StopIteration:
            raise KeyboardInterrupt
        reihenfolge.append(("ende", rc))
        return rc
    def pause(wert):
        rc = reihenfolge[-1][1]
        letzte = zeilen(ablage)[-1]
        assert letzte["ereignis"] == "dauer_lauf_ende"
        assert letzte["exit"] == rc
        assert "dauer_lauf_ende exit=%s" % rc in capsys.readouterr().out
        reihenfolge.append(("pause", wert))
    monkeypatch.setattr(hd, "_starte_lauf", start)
    monkeypatch.setattr(hd, "_warte", pause)
    # 0: Auftrags-Naht; keine Wartezeit, geprueft wird Ende -> Zeile -> Pause -> Start.
    assert hd.main(["schleife", "--pause", "0"]) == 0
    assert reihenfolge == [("ende", 3), ("pause", 0), ("ende", 0), ("pause", 0)]
    assert [z["ereignis"] for z in zeilen(ablage)] == [
        "schleife_start", "dauer_lauf_ende", "dauer_lauf_ende", "schleife_ende"]
    assert [z["exit"] for z in zeilen(ablage) if "exit" in z] == [3, 0]


@pytest.mark.parametrize("fehler_bei", [
    "schleife_start", "dauer_lauf_ende", "schleife_ende", "alle"])
def test_schleife_protokoll_schreibfehler_laut_und_laeuft_weiter(
        monkeypatch, ablage, capsys, fehler_bei):
    # Naechster Test prueft Neustart nur bei intakter Ablage; hier faellt das
    # echte Datei-Oeffnen aus. Keine Prozesse, keine Wartezeit/Timeouts.
    oeffnen = Path.open
    versuche = []
    starts = []
    pausen = []

    def defektes_oeffnen(pfad, *args, **kwargs):
        if pfad == ablage / hd.PROTOKOLL_NAME and args == ("a",):
            ereignis = ["schleife_start", "dauer_lauf_ende",
                        "dauer_lauf_ende", "schleife_ende"][len(versuche)]
            versuche.append(ereignis)
            if fehler_bei in (ereignis, "alle"):
                raise OSError("Protokoll nicht schreibbar")
        return oeffnen(pfad, *args, **kwargs)

    def start():
        starts.append(len(starts))
        if len(starts) == 3:
            raise KeyboardInterrupt
        return 3

    monkeypatch.setattr(Path, "open", defektes_oeffnen)
    monkeypatch.setattr(hd, "_starte_lauf", start)
    monkeypatch.setattr(hd, "_warte", pausen.append)
    # 0: Auftrags-Naht; nur Reihenfolge/Weiterlauf, kein echtes Schlafen.
    assert hd.main(["schleife", "--pause", "0"]) == 0
    assert starts == [0, 1, 2]
    assert pausen == [0, 0]
    assert versuche == ["schleife_start", "dauer_lauf_ende",
                        "dauer_lauf_ende", "schleife_ende"]
    ausgabe = capsys.readouterr()
    assert ausgabe.out.count("dauer_lauf_ende exit=3") == 2
    assert "Protokoll nicht schreibbar" in ausgabe.err
    assert hd.PROTOKOLL_NAME in ausgabe.err
    for ereignis in set(versuche):
        if fehler_bei in (ereignis, "alle"):
            assert ereignis in ausgabe.err


@pytest.mark.parametrize("beim_warten", [False, True])
def test_schleife_unterbrechung_beendet_mit_schleife_ende(monkeypatch, ablage, beim_warten):
    monkeypatch.setattr(hd, "_starte_lauf", (lambda: 0) if beim_warten else abbrechen)
    monkeypatch.setattr(hd, "_warte", abbrechen)
    assert hd.main(["schleife"]) == 0
    assert zeilen(ablage)[-1]["ereignis"] == "schleife_ende"


def test_schleife_schreibt_ins_dauer_protokoll_nicht_in_herzschlag_jsonl(monkeypatch, ablage):
    alt = ablage / "herzschlag.jsonl"
    alt.write_text("unveraenderte Zustellmessung\n", encoding="utf-8")
    monkeypatch.setattr(hd, "_starte_lauf", lambda: 3)
    monkeypatch.setattr(hd, "_warte", abbrechen)
    assert hd.main(["schleife"]) == 0
    assert [z["ereignis"] for z in zeilen(ablage)] == [
        "schleife_start", "dauer_lauf_ende", "schleife_ende"]
    assert alt.read_text(encoding="utf-8") == "unveraenderte Zustellmessung\n"


def test_schleife_pause_vorgabe_10_s(monkeypatch):
    pausen = []
    monkeypatch.setattr(hd, "_starte_lauf", lambda: 0)
    def pause(wert):
        pausen.append(wert)
        raise KeyboardInterrupt
    monkeypatch.setattr(hd, "_warte", pause)
    assert hd.main(["schleife"]) == 0
    # 10 s: Bauplan-Pipeline (BAUCH wie Runner); Fake wartet nie.
    assert pausen == [10]
    assert hd.WIEDERANLAUF_PAUSE_S == 10


def test_schleife_kind_ist_lauf_in_derselben_konsole(monkeypatch):
    aufrufe = []
    def start(befehl, **kwargs):
        aufrufe.append((befehl, kwargs))
        return SimpleNamespace(returncode=3)
    monkeypatch.setattr(hd.subprocess, "run", start)
    # #5840: Der Stand kommt aus git (eigene Tests in ..._neustart.py) und geht per env mit.
    monkeypatch.setattr(hd, "_stand_lesen", lambda: "stand-1")
    monkeypatch.setenv(hd.STAND_ENV, "vorher")  # Rueckbau des von _starte_lauf gesetzten Werts.
    assert hd._starte_lauf() == 3
    assert aufrufe == [([hd.sys.executable, "-B", str(Path(hd.__file__).resolve()), "lauf"], {})]
    def fehler(*args, **kwargs):
        raise OSError("Start kaputt")
    monkeypatch.setattr(hd.subprocess, "run", fehler)
    assert hd._starte_lauf() == "OSError: Start kaputt"
    monkeypatch.setattr(hd, "_warte", abbrechen)
    assert hd.main(["schleife"]) == 0


def test_sperre_vorgabe_ohne_datei_gesperrt(ablage):
    assert hd.ist_gesperrt() is True
    assert not (ablage / hd.SPERRE_NAME).exists()


def test_sperre_aus_und_an_ueberschreiben_nichts_loeschen(monkeypatch, ablage):
    assert hd.main(["sperre", "aus"]) == 0
    pfad = ablage / hd.SPERRE_NAME
    assert hd.ist_gesperrt() is False
    assert pfad.is_file()
    def verboten(*args, **kwargs):
        pytest.fail("Sperr-Datei darf nicht geloescht werden")
    monkeypatch.setattr(hd.ablage_zustand.os, "unlink", verboten)
    assert hd.main(["sperre", "an"]) == 0
    assert pfad.is_file()
    assert hd.ist_gesperrt() is True
    assert hd.ablage_zustand.lies(hd.SPERRE_NAME)["gesperrt"] is True


@pytest.mark.parametrize("roh", ["kaputt", "[]", '{"schema":1,"eintraege":{}}',
    '{"schema":1,"eintraege":{"gesperrt":0}}',
    '{"schema":1,"eintraege":{"gesperrt":"false"}}'])
def test_sperre_unlesbare_datei_gilt_als_gesperrt_und_laut(ablage, capsys, roh):
    pfad = ablage / hd.SPERRE_NAME
    pfad.write_text(roh, encoding="utf-8")
    assert hd.ist_gesperrt() is True
    assert hd.SPERRE_NAME in capsys.readouterr().err
    meldungen = []
    assert hd.ist_gesperrt(melder=meldungen.append) is True
    assert meldungen
    assert pfad.read_text(encoding="utf-8") == roh


def test_sperre_zeigen_nennt_zustand(ablage, capsys):
    assert hd.main(["sperre", "zeigen"]) == 0
    assert capsys.readouterr().out.strip() == "gesperrt"
    assert not (ablage / "herzschlag_dauer_sperre.json").exists()
    assert hd.sperre_setzen(False) is True
    assert hd.main(["sperre", "zeigen"]) == 0
    assert capsys.readouterr().out.strip() == "frei"
    assert not (ablage / hd.PROTOKOLL_NAME).exists()


def test_sperre_schreibfehler_ist_laut_und_exit_1(monkeypatch, capsys, ablage):
    monkeypatch.setattr(hd.ablage_zustand, "aendere", lambda *a, **k: False)
    assert hd.sperre_setzen(False) is False
    assert hd.main(["sperre", "aus"]) == 1
    assert hd.SPERRE_NAME in capsys.readouterr().err
    assert not (ablage / hd.PROTOKOLL_NAME).exists()


def test_sperre_liegt_in_lokaler_ablage(monkeypatch, ablage):
    assert hd.sperre_setzen(False) is True
    pfad = ablage / hd.SPERRE_NAME
    assert json.loads(pfad.read_text(encoding="utf-8"))["eintraege"]["gesperrt"] is False
    zweite = ablage / "zweiter-rechner"
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(zweite))
    assert hd.ist_gesperrt() is True
    assert hd.sperre_setzen(True) is True
    assert (zweite / hd.SPERRE_NAME).is_file()
    assert json.loads(pfad.read_text(encoding="utf-8"))["eintraege"]["gesperrt"] is False


# Router-Entscheid Erststart (W9.9 (1) T_ab): kein bestehender Test fuer
# administrative Cursor-Vorbereitung; Sperr-Tests pruefen nur die Freigabe.
# Faengt: Startpunkt ohne Prozess, Rueckdreh-Schutz/Erzwingen, Zeitzone,
# echter lauf-Einstieg liest den Merkzettel. Keine echte Abfrage/Zustellung.
def test_startpunkt_schreibt_nur_merkzettel(monkeypatch, ablage):
    monkeypatch.setattr(hd, "lauf_takte", lambda *a: pytest.fail("kein Start erlaubt"))
    assert hd.main(["startpunkt", "2026-12-13T10:00:00+01:00"]) == 0
    assert hd.ablage_zustand.lies(hd.MERKZETTEL_NAME) == {
        "since": "2026-12-13T10:00:00+01:00", "etag": None, "bekannte_ids": []}
    assert not (ablage / hd.STEMPEL_NAME).exists()
    assert not (ablage / hd.SPERRE_NAME).exists()


def test_startpunkt_verweigert_zurueckdrehen(ablage, capsys):
    assert hd.main(["startpunkt", "2026-12-13T10:00:00Z"]) == 0
    vorher = (ablage / hd.MERKZETTEL_NAME).read_bytes()
    assert hd.main(["startpunkt", "2026-12-13T10:30:00+01:00"]) == 2
    assert "--erzwingen" in capsys.readouterr().err
    assert (ablage / hd.MERKZETTEL_NAME).read_bytes() == vorher


def test_startpunkt_erzwingen_dreht_zurueck_mit_protokoll(ablage):
    assert hd.main(["startpunkt", "2026-12-13T10:00:00Z"]) == 0
    assert hd.ablage_zustand.aendere(hd.MERKZETTEL_NAME,
        lambda alt: dict(alt, bekannte_ids=[12], etag="alt"))
    assert hd.main(["startpunkt", "2026-12-13T09:00:00Z", "--erzwingen"]) == 0
    stand = hd.ablage_zustand.lies(hd.MERKZETTEL_NAME)
    assert stand == {"since": "2026-12-13T09:00:00Z", "bekannte_ids": [12], "etag": None}
    [zeile] = [z for z in zeilen(ablage) if z["ereignis"] == "startpunkt_erzwungen"]
    assert zeile["vorher"] == "2026-12-13T10:00:00Z"
    assert zeile["since"] == "2026-12-13T09:00:00Z"


@pytest.mark.parametrize("zeit", ["2026-12-13T10:00:00", "keine Zeit"])
def test_startpunkt_ohne_zeitzone_exit2(ablage, zeit, capsys):
    assert hd.main(["startpunkt", zeit]) == 2
    assert capsys.readouterr().err
    assert not (ablage / hd.MERKZETTEL_NAME).exists()


def test_lauf_liest_vorbereiteten_startpunkt(monkeypatch, ablage):
    assert hd.main(["startpunkt", "2026-12-13T09:58:00Z"]) == 0
    gelesen = []
    def lauf(abfrager):
        gelesen.append(abfrager.zustand["since"])
        raise KeyboardInterrupt
    monkeypatch.setattr(hd, "lauf_takte", lauf)
    assert hd.main(["lauf"]) == 0
    assert gelesen == ["2026-12-13T09:58:00Z"]
