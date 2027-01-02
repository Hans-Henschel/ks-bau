"""Orts-Liste und Leser `scripts/orte.py` (W-A, #5427), ohne Bezug auf diesen Rechner.

Jeder Test benutzt eine eigene kleine Liste und Wegwerf-Ordner; nichts entsteht ausserhalb von tmp_path.
"""
import json
import os
from pathlib import Path

import pytest

from scripts import orte


@pytest.fixture(autouse=True)
def eigene_welt(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.upper().startswith("KS_ORT_"):
            monkeypatch.delenv(name)
    ort = tmp_path / "ort"
    (ort / "Bau_System").mkdir(parents=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    liste = tmp_path / "liste" / "orte.json"
    liste.parent.mkdir()
    _schreibe(liste, {"mess": "<Ort>/messung", "temp": "%TEMP%"},
              [{"pfad": "<Ort>", "eintraege": [{"name": "Bau_System", "grund": "Hauptordner"}]}])
    monkeypatch.setattr(orte, "LISTE_PFAD", str(liste))
    return ort, liste


def _schreibe(datei, zwecke, zonen):
    datei.write_text(json.dumps({"version": 1, "zwecke": zwecke, "zonen": zonen}), encoding="utf-8")


def _rechner_datei(tmp_path):
    """Platz der Rechner-Liste in der Wegwerf-Ablage (`KS_ABLAGE_ORDNER`); legt den Ordner an."""
    ordner = tmp_path / "ablage"
    ordner.mkdir(exist_ok=True)
    return ordner / "orte_rechner.json"


def _fehlendes_laufwerk():
    return next(b for b in "QZYVURNMLK" if not os.path.isdir(b + ":\\")) + ":/gibt_es_nicht"


def _gleich(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


# --- Zwecke ------------------------------------------------------------------------

def test_zweck_ordner_loest_ort_auf_und_legt_nur_auf_wunsch_an(eigene_welt):
    ort, _liste = eigene_welt
    assert _gleich(orte.zweck_ordner("mess", anlegen=False), ort / "messung")
    assert not (ort / "messung").exists()
    orte.zweck_ordner("mess")
    assert (ort / "messung").is_dir()


def test_zweck_uebersteuert_durch_ks_ort_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_ORT_MESS", str(tmp_path / "anders"))
    assert _gleich(orte.zweck_ordner("mess", anlegen=False), tmp_path / "anders")


def test_unbekannter_und_nicht_gelisteter_zweck_sind_fehler():
    with pytest.raises(orte.OrteFehler):
        orte.zweck_ordner("quatsch")
    with pytest.raises(orte.OrteFehler, match="KS_ORT_SICHERUNG"):
        orte.zweck_ordner("sicherung")


def test_fehlendes_laufwerk_ist_fehler_und_start_text_laesst_den_ort_weg(monkeypatch):
    monkeypatch.setenv("KS_ORT_MESS", _fehlendes_laufwerk())
    with pytest.raises(orte.OrteFehler, match="KS_ORT_MESS"):
        orte.zweck_ordner("mess")
    text = orte.start_text()
    assert "gibt_es_nicht" not in text and "- mess:" not in text


# --- Liste -------------------------------------------------------------------------

def test_rechner_datei_legt_zonen_zusammen_und_ueberschreibt_zwecke(eigene_welt, tmp_path):
    ort, liste = eigene_welt
    ohne = orte.laden(str(liste))
    assert orte.beurteile(str(ort / "extra"), liste=ohne)["gelistet"] is False
    rechner = _rechner_datei(tmp_path)
    _schreibe(rechner, {"mess": "<Ort>/rechner_messung"},
              [{"pfad": "<Ort>", "eintraege": [{"name": "extra", "grund": "nur hier"}]}])
    mit = orte.laden(str(liste))
    assert "rechner_fehlt" not in mit
    assert len(mit["zonen"]) == 1 and mit["zwecke"]["mess"] == "<Ort>/rechner_messung"
    assert orte.beurteile(str(ort / "extra"), liste=mit)["grund"] == "nur hier"
    assert orte.beurteile(str(ort / "Bau_System"), liste=mit)["gelistet"] is True


def test_rechner_liste_neben_orte_json_zaehlt_nicht(eigene_welt, tmp_path):
    ort, liste = eigene_welt
    _schreibe(liste.parent / "orte_rechner.json", {"mess": "<Ort>/alte_messung"},
              [{"pfad": "<Ort>", "eintraege": [{"name": "alt_eintrag", "grund": "alter Platz"}]}])
    geladen = orte.laden(str(liste))
    assert geladen["zwecke"]["mess"] == "<Ort>/messung"
    assert orte.beurteile(str(ort / "alt_eintrag"), liste=geladen)["gelistet"] is False
    assert _gleich(geladen["rechner_fehlt"], _rechner_datei(tmp_path))


def test_fehlende_rechner_liste_wird_laut_gemeldet(eigene_welt, tmp_path, capsys):
    ort, liste = eigene_welt
    erwartet = os.path.abspath(str(tmp_path / "ablage" / "orte_rechner.json"))
    meldung = ("ACHTUNG Orts-Liste: Rechner-Liste fehlt, erwartet %s. Es gelten nur die Zonen aus "
               "config/orte.json; auf den Laufwerken und im Benutzerordner gilt sonst nur die Grundregel: "
               "ganz oben nichts Neues." % erwartet)

    geladen = orte.laden()
    assert geladen["rechner_fehlt"] == erwartet
    assert orte.beurteile(str(ort / "Bau_System"))["gelistet"] is True
    assert orte.beurteile(str(ort / "neu"))["gelistet"] is False
    assert orte.start_text().splitlines()[1] == meldung
    assert orte.main(["zeigen"]) == 0
    aus = capsys.readouterr()
    assert aus.out.splitlines()[0] == meldung
    assert aus.err.splitlines() == [meldung]

    zonen = []
    for i in range(20):
        (ort / ("z%02d" % i)).mkdir()
        zonen.append({"pfad": "<Ort>/z%02d" % i, "eintraege": [{"name": "a", "grund": "g"}]})
    _schreibe(liste, {"temp": "%TEMP%"}, zonen)
    zeilen = orte.start_text().splitlines()
    assert len(zeilen) == 15 and zeilen[1] == meldung and zeilen[-1].startswith("weitere:")
    assert capsys.readouterr().err == ""


def test_kaputte_rechner_liste_in_der_ablage_wirft(tmp_path):
    rechner = _rechner_datei(tmp_path)
    rechner.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(orte.OrteFehler, match="orte_rechner.json"):
        orte.laden()


def test_start_text_nennt_kaputte_rechner_liste(tmp_path, capsys):
    rechner = _rechner_datei(tmp_path)
    rechner.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(orte.OrteFehler) as fehler:
        orte.laden()
    ursache = str(fehler.value)
    assert os.path.abspath(str(rechner)) in ursache and "Expecting property name" in ursache

    assert orte.start_text().splitlines() == [
        "ACHTUNG Orts-Liste: %s. Bis zur Reparatur gibt es keine Orts-Hinweise." % ursache]

    capsys.readouterr()
    assert orte.main(["zeigen"]) == 2
    assert capsys.readouterr().err.splitlines() == ["FEHLER: %s" % ursache]


@pytest.mark.parametrize("inhalt", [
    "{kaputt",
    '{"version": 2, "zwecke": {}, "zonen": []}',
    '{"version": 1, "zwecke": {}, "zonen": [{"pfad": "<Ort>", "eintraege": [{"name": "a"}]}]}',
    '{"version": 1, "zwecke": {"quatsch": "x"}, "zonen": []}',
])
def test_ungueltige_liste_ist_laut(eigene_welt, inhalt):
    _ort, liste = eigene_welt
    liste.write_text(inhalt, encoding="utf-8")
    with pytest.raises(orte.OrteFehler):
        orte.laden(str(liste))


def test_beurteile_oben_neu_auch_bei_tiefem_pfad_und_tief_im_gelisteten_frei(eigene_welt, tmp_path):
    ort, _liste = eigene_welt
    u = orte.beurteile(str(ort / "neu" / "unter" / "datei.txt"))
    assert (u["name"], u["gelistet"], u["existiert"]) == ("neu", False, False)
    assert orte.beurteile(str(ort / "BAU_SYSTEM" / "neu")) is None       # Name ohne Gross/Klein
    assert orte.beurteile(str(ort / "Bau_System" / "neu")) is None
    assert orte.beurteile(str(tmp_path / "ausserhalb_jeder_zone")) is None


def test_ort_nicht_bestimmbar_ist_frei_und_wird_vermerkt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path / "fehlt"))
    assert orte.beurteile(str(tmp_path / "x")) is None
    zeilen = orte.protokoll_lesen()
    assert [z["art"] for z in zeilen] == ["fehler"] and "<Ort>" in zeilen[0]["meldung"]


def test_system_ort_und_beurteile_fragen_ks_main_root_nie_ab(eigene_welt, tmp_path, monkeypatch):
    """B (Runde 11): die `<Ort>`-Bestimmung haengt nicht an KS_MAIN_ROOT/MAIN_ROOT
    (`systemorte()` bekommt eine Umgebung ohne sie); start_text() und beurteile() fragen den
    Koeder-Pfad ueber isdir/exists/lexists nie ab."""
    ort, _liste = eigene_welt
    koeder = str(tmp_path / "koeder_ks_main_root")
    monkeypatch.setenv("KS_MAIN_ROOT", koeder)
    monkeypatch.setenv("MAIN_ROOT", koeder)
    gesehen = []
    echt_isdir, echt_exists, echt_lexists = os.path.isdir, os.path.exists, os.path.lexists

    def merke(funktion):
        def frage(pfad):
            gesehen.append(str(pfad))
            return funktion(pfad)
        return frage

    monkeypatch.setattr(os.path, "isdir", merke(echt_isdir))
    monkeypatch.setattr(os.path, "exists", merke(echt_exists))
    monkeypatch.setattr(os.path, "lexists", merke(echt_lexists))
    text = orte.start_text()
    assert "Orts-Liste:" in text
    assert orte.beurteile(str(ort / "neu"))["gelistet"] is False
    assert gesehen, "die Messung selbst muss Pfade gesehen haben"
    koeder_v = koeder.replace("\\", "/").casefold()
    assert not [p for p in gesehen if koeder_v in p.replace("\\", "/").casefold()], gesehen


# --- Grundregel (B13-E1) ------------------------------------------------------------

def _grundregel_welt(tmp_path, monkeypatch):
    """Nur Dateisystem-Grenzen stellen; auf keinem echten Laufwerk etwas anlegen."""
    wurzel = os.path.splitdrive(str(tmp_path))[0] + os.sep
    home = str(tmp_path / "benutzer")
    monkeypatch.setenv("USERPROFILE", home)
    monkeypatch.setenv("HOME", home)
    bestand = set()
    fragen = []
    echt_isdir = os.path.isdir

    def isdir(pfad):
        fragen.append(("isdir", str(pfad)))
        return True if _gleich(pfad, wurzel) else echt_isdir(pfad)

    def lexists(pfad):
        fragen.append(("lexists", str(pfad)))
        return any(_gleich(pfad, p) for p in bestand)

    monkeypatch.setattr(os.path, "isdir", isdir)
    monkeypatch.setattr(os.path, "lexists", lexists)
    return wurzel, home, bestand, fragen


def test_grundregel_oben_auf_laufwerk_ohne_zone(tmp_path, monkeypatch):
    wurzel, _home, bestand, fragen = _grundregel_welt(tmp_path, monkeypatch)
    liste = {"version": 1, "zwecke": {}, "zonen": []}
    oben = os.path.join(wurzel, "neutral_neu")
    for pfad in (oben, os.path.join(oben, "tief", "datei")):
        fragen.clear()
        assert orte.beurteile(pfad, liste=liste) == {
            "zone": wurzel, "name": "neutral_neu", "gelistet": False,
            "grund": None, "existiert": False, "allgemein": True}
        assert fragen == [("isdir", wurzel), ("lexists", oben)]
    bestand.add(oben)  # Auch ein defekter Link zaehlt als vorhandener Eintrag (lexists).
    assert orte.beurteile(oben, liste=liste) is None
    assert orte.beurteile(os.path.join(oben, "tief", "neu"), liste=liste) is None
    assert orte.beurteile(wurzel, liste=liste) is None
    assert orte.beurteile("//neutral/freigabe/neu", liste=liste) is None
    monkeypatch.setattr(os.path, "isdir", lambda pfad: False)
    assert orte.beurteile(os.path.join(wurzel, "neutral_neu"), liste=liste) is None


def test_grundregel_oben_im_benutzerordner(tmp_path, monkeypatch):
    wurzel, home, bestand, _fragen = _grundregel_welt(tmp_path, monkeypatch)
    liste = {"version": 1, "zwecke": {}, "zonen": []}
    oben = os.path.join(home, "neutral_neu")
    for pfad in (oben, os.path.join(oben, "tief", "datei")):
        assert orte.beurteile(pfad, liste=liste) == {
            "zone": home, "name": "neutral_neu", "gelistet": False,
            "grund": None, "existiert": False, "allgemein": True}
    bestand.add(oben)
    assert orte.beurteile(os.path.join(oben, "tief", "neu"), liste=liste) is None
    assert orte.beurteile(os.path.join(home, ".neutral", "neu"), liste=liste) is None
    assert orte.beurteile(home, liste=liste) is None
    # Gleicher Textanfang ist kein Benutzerordner (Pfadgrenze).
    bestand.clear()
    assert orte.beurteile(home + "_anders/neu", liste=liste)["zone"] == wurzel


def test_grundregel_laesst_liste_vorgehen_und_zonen_unveraendert(tmp_path, monkeypatch):
    wurzel, home, bestand, fragen = _grundregel_welt(tmp_path, monkeypatch)
    liste = {"version": 1, "zwecke": {}, "zonen": [
        {"pfad": home, "eintraege": [{"name": "frei", "grund": "gelistet"}]}]}
    vorher = orte.zonen(liste)
    bestand.add(os.path.join(home, "vorhanden"))
    for name in ("neu", "vorhanden", ".neutral", "frei"):
        fragen.clear()
        urteil = orte.beurteile(os.path.join(home, name), liste=liste)
        assert "allgemein" not in urteil
        assert urteil["gelistet"] == (name == "frei")
        assert urteil["existiert"] == (name == "vorhanden")
        assert [art for art, _pfad in fragen] == ["lexists"]
    assert orte.beurteile(os.path.join(home, "frei", "tief"), liste=liste) is None
    # Der Leser liefert keine synthetischen Zonen an den Tagesbericht.
    assert orte.beurteile(os.path.join(wurzel, "neutral_neu"), liste=liste)["allgemein"]
    assert orte.zonen(liste) == vorher
    leer = {"version": 1, "zwecke": {}, "zonen": []}
    orte.beurteile(os.path.join(wurzel, "neutral_neu"), liste=leer)
    assert orte.zonen(leer) == []


def test_grundregel_wenn_ort_selbst_wurzel_oder_benutzerordner_ist(tmp_path, monkeypatch):
    wurzel, home, bestand, _fragen = _grundregel_welt(tmp_path, monkeypatch)
    for zone in (wurzel, home):
        monkeypatch.setattr(orte, "_system_ort", lambda ort, zone=zone: zone)
        liste = {"version": 1, "zwecke": {}, "rechner_fehlt": "neutral.json", "zonen": [
            {"pfad": "<Ort>", "eintraege": [{"name": "frei", "grund": "gelistet"}]}]}
        oben = os.path.join(zone, "neutral_neu")
        assert orte.beurteile(oben, liste=liste)["allgemein"] is True
        bestand.add(oben)
        assert orte.beurteile(os.path.join(oben, "tief"), liste=liste) is None
        assert orte.beurteile(os.path.join(zone, "frei"), liste=liste)["gelistet"]
        assert orte.beurteile(os.path.join(zone, "frei", "tief"), liste=liste) is None
        assert orte.beurteile(zone, liste=liste) is None
        if zone == home:
            assert orte.beurteile(os.path.join(zone, ".neutral"), liste=liste) is None
        del liste["rechner_fehlt"]
        assert "allgemein" not in orte.beurteile(oben, liste=liste)
        assert orte.beurteile(oben, liste=liste)["existiert"] is True
    # Fehlende Rechner-Liste veraendert eine tiefere Produkt-Zone nicht.
    liste = {"version": 1, "zwecke": {}, "rechner_fehlt": "neutral.json", "zonen": [
        {"pfad": str(tmp_path / "tiefe_zone"), "eintraege": []}]}
    assert "allgemein" not in orte.beurteile(tmp_path / "tiefe_zone" / "neu", liste=liste)


# --- Fehlformen --------------------------------------------------------------------

@pytest.mark.parametrize("befehl, werkzeug", [
    (r"mkdir C:\Users\probe\AppData\Local\Temp\a", "Bash"),
    (r"mkdir D:\ablage\_runtime\klebe", "Bash"),
    ('mkdir "C\uf03aablageklebe"', "Bash"),
    ('mkdir "C:UsersprobeAppDataLocalTemp"', "PowerShell"),
    ("C\uf03aablageklebe/x.txt", "Write"),
    # Runde 9, A: die aeussere Bash verschluckt die Schraegstriche vor `cmd /c` und `powershell -Command`.
    (r"cmd //c mkdir D:\ablage\neu", "Bash"),
    (r"powershell -Command New-Item -ItemType Directory D:\ablage\neu", "Bash"),
])
def test_form_schraegstrich_verloren(befehl, werkzeug):
    assert orte.form_befund(befehl, werkzeug) == "schraegstrich-verloren"


@pytest.mark.parametrize("befehl, werkzeug", [
    ("mkdir -p D:/d/ablage", "Bash"),
    ("New-Item -ItemType Directory /d/ablage", "PowerShell"),
    ("python -c \"import os;os.makedirs('/d/neu')\"", "Bash"),
    ("D:/d/ablage/x.txt", "Write"),
])
def test_form_laufwerk_als_ordner(monkeypatch, befehl, werkzeug):
    monkeypatch.setattr(orte, "_ist_windows", lambda: True)
    assert orte.form_befund(befehl, werkzeug) == "laufwerk-als-ordner"


@pytest.mark.parametrize("befehl, werkzeug", [
    ("mkdir /d/ablage", "Bash"),
    ("ls /c/Windows", "Bash"),
    (r'mkdir "C:\Users\probe\AppData\Local\Temp\a"', "Bash"),
    (r"mkdir C:\Users\probe\AppData\Local\Temp\a", "PowerShell"),
    (r"grep C:UsersAppData protokoll.txt", "Bash"),
    # Runde 6, A: das Bash-Merkmal des einzelnen Ziels entscheidet, nicht das aeussere Werkzeug.
    ("bash -c 'echo x > /d/00_AI_Projekte/foo.txt'", "PowerShell"),
    # Runde 6, B: Lesepfad mit /d/ und relativer Schreibpfad sind keine Fehlform.
    ("python -c \"s=open('/d/in.txt').read(); open('out.txt','w').write(s)\"", "Bash"),
    # Runde 7, D: Lesepfad in join, reine Leseform und Variable im Schreibaufruf sind keine Fehlform.
    ("python -c \"open(os.path.join('/d/in.txt', 'x'))\"", "Bash"),
    ("python -c \"from pathlib import Path; Path('/d/neu').read_text()\"", "Bash"),
    ("python -c \"p='/d/neu'; import os; os.makedirs(p)\"", "Bash"),
    # Runde 14, B: Lese-Modi mit x im Kompressions-Flag (tarfile.open) schreiben nicht.
    ("python -c \"import tarfile; tarfile.open('/d/neu', 'r:xz')\"", "Bash"),
    ("python -c \"import tarfile; tarfile.open('/d/neu', 'r|xz')\"", "Bash"),
])
def test_form_still_bei_richtigen_und_nur_lesenden_befehlen(befehl, werkzeug):
    assert orte.form_befund(befehl, werkzeug) is None


def _fall(fall, befehl, werkzeug, cwd, erwartet):
    return pytest.param(befehl, werkzeug, cwd, erwartet, id=fall)


@pytest.mark.parametrize("befehl, werkzeug, cwd, erwartet", [
    # A: zwei verklebte Ziele -> zwei Eintraege; form_stelle gibt nur den ersten.
    _fall("zwei-klebe",
          r"mkdir C:\Users\probe\AppData\Local\Temp\a C:\Users\probe\AppData\Local\Temp\b",
          "Bash", None,
          [("schraegstrich-verloren", "C:UsersprobeAppDataLocalTempa", None),
           ("schraegstrich-verloren", "C:UsersprobeAppDataLocalTempb", None)]),
    # A: derselbe Pfad zweimal -> einmal.
    _fall("gleiche-einmal", "mkdir D:/d/ablage D:/d/ablage", "Bash", None,
          [("laufwerk-als-ordner", "D:/d/ablage", "D:/d")]),
    # A: nicht aufloesbare Teile, oben bleibt der oberste Eintrag.
    _fall("oben-variable", "mkdir -p D:/w/$NAME", "Bash", None,
          [("laufwerk-als-ordner", "D:/w/$NAME", "D:/w")]),
    _fall("oben-klammer", "mkdir -p D:/w/{a,b}", "Bash", None,
          [("laufwerk-als-ordner", "D:/w/{a,b}", "D:/w")]),
    _fall("dollar-braces", r"mkdir D:/d/${NAME}", "Bash", None,
          [("laufwerk-als-ordner", "D:/d/${}", "D:/d")]),
    # B: Programm-Code mit cwd auf D: -> D:/d/neu; ohne cwd bleibt der rohe Pfad.
    pytest.param("python -c \"import os; os.makedirs('/d/neu')\"", "Bash", "D:/basis",
                 [("laufwerk-als-ordner", "D:/d/neu", "D:/d")], id="b-mit-cwd",
                 marks=pytest.mark.skipif(os.name != "nt",
                                           reason="Laufwerks-Pfade (C:/, D:/) loest nur Windows auf")),
    _fall("b-ohne-cwd", "python -c \"import os; os.makedirs('/d/neu')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    # B: aufgeloest wird gegen den Arbeitsordner an der Stelle des Programms (`cd` davor zaehlt).
    pytest.param("cd C:/work && python -c \"import os; os.makedirs('/d/neu')\"", "Bash", "D:/basis",
                 [("laufwerk-als-ordner", "C:/d/neu", "C:/d")], id="b-cd-arbeitordner",
                 marks=pytest.mark.skipif(os.name != "nt",
                                           reason="Laufwerks-Pfade (C:/, D:/) loest nur Windows auf")),
    # C: nur wenn das Programm nach den Huellen selbst der Befehl ist.
    _fall("c-docker-exec", "docker exec app python -c \"import os; os.makedirs('/d/cache')\"",
          "Bash", None, []),
    _fall("c-ssh", "ssh host python -c \"import os; os.makedirs('/d/cache')\"", "Bash", None, []),
    _fall("c-timeout-dauer", "timeout 5 python -c \"import os; os.makedirs('/d/neu')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    # D: Reihenfolge ueber beide Regeln hinweg: Shell-Ziele in Befehlsreihenfolge.
    _fall("d-reihenfolge-shell", r"mkdir D:/d/new C:\Users\probe\AppData\a", "Bash", None,
          [("laufwerk-als-ordner", "D:/d/new", "D:/d"),
           ("schraegstrich-verloren", "C:UsersprobeAppDataa", None)]),
    # A: Python-Code wird mit `ast.parse` zerlegt; Lesepfade und Variablen zaehlen nicht.
    _fall("a-lesen-schreiben-ein-ausdruck",
          "python -c \"from pathlib import Path; Path('/d/input').read_text(); "
          "Path('out.txt').write_text('x')\"", "Bash", None, []),
    _fall("a-lesen-schreiben-zwei-zeilen",
          "python -c \"from pathlib import Path\nPath('/d/input').read_text()\n"
          "Path('out.txt').write_text('x')\"", "Bash", None, []),
    _fall("a-lesen-dann-neu",
          "python -c \"from pathlib import Path\ns = Path('in.txt').read_text()\n"
          "Path('/d/neu').write_text(s)\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("a-parent-mkdir",
          "python -c \"from pathlib import Path; Path('/d/neu/x.txt').parent.mkdir(parents=True)\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("a-verknuepfung",
          "python -c \"from pathlib import Path; (Path('/d/neu') / 'x.txt').write_text('x')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu/x.txt", None)]),
    _fall("a-path-open-schreibend",
          "python -c \"from pathlib import Path; Path('/d/neu').open('w')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("a-ftext-mit-wert",
          "python -c \"from pathlib import Path; n='x'; Path(f'/d/{n}').write_text('y')\"",
          "Bash", None, []),
    _fall("a-ast-kaputt", "python -c \"from pathlib import Path; Path('/d/neu'\"", "Bash", None, []),
    # D: Programm-Code-Schreibformen, Lesepfad und Variable nicht.
    _fall("node-nicht-erkannt", "node -e \"require('fs').mkdirSync('/d/neu')\"", "Bash", None, []),
    _fall("d-roh-praefix", "python -c \"import os; os.makedirs(r'/d/neu')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-named-name", "python -c \"import os; os.makedirs(name='/d/neu')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-named-path", "python -c \"import os; os.mkdir(path='/d/neu')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-named-file", "python -c \"open(file='/d/neu', mode='w')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-open-append", "python -c \"open('/d/neu', 'a').write('x')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-wrapper-join",
          "python -c \"import os; os.makedirs(os.path.join('/d/neu', 'x'))\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu/x", None)]),
    _fall("d-wrapper-path",
          "python -c \"from pathlib import Path; Path(os.path.join('/d/neu', 'x')).write_text('x')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu/x", None)]),
    _fall("d-path-write-text",
          "python -c \"from pathlib import Path; Path('/d/neu').write_text('x')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-lesepfad-davor",
          "python -c \"import os; s=open('/c/in.txt').read(); os.makedirs('/d/neu')\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    # Runde 9, B: feste Teile von join, Path(a, b) und /-Ketten zusammensetzen, erst danach .parent.
    _fall("b-join-zwei-teile",
          "python -c \"import os; os.makedirs(os.path.join('/d', 'neu'))\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("b-path-verknuepfung",
          "python -c \"from pathlib import Path; (Path('/d') / 'neu').mkdir()\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("b-parent-nach-kette",
          "python -c \"from pathlib import Path; "
          "(Path('/d/neu') / 'a' / 'x.txt').parent.mkdir(parents=True)\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu/a", None)]),
    _fall("b-parent-unbekanntes-ende",
          "python -c \"from pathlib import Path; p='x'; "
          "(Path('/d/neu') / p).parent.mkdir(parents=True)\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("b-join-mit-unbekanntem-teil",
          "python -c \"import os; p='x'; os.makedirs(os.path.join('/d', 'neu', p))\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu/", None)]),
    # Runde 9, C: dirname (ein Teil weniger), abspath, normpath und str um einen festen Pfad.
    _fall("c-dirname",
          "python -c \"import os; os.makedirs(os.path.dirname('/d/neu/sub/x.txt'), exist_ok=True)\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu/sub", None)]),
    _fall("c-abspath",
          "python -c \"import os; os.makedirs(os.path.abspath('/d/neu'))\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("c-normpath",
          "python -c \"import os; os.makedirs(os.path.normpath('/d/neu/../neu2'))\"", "Bash", None,
          [("laufwerk-als-ordner", "/d/neu2", None)]),
    _fall("c-str",
          "python -c \"from pathlib import Path; import os; os.makedirs(str(Path('/d/neu')))\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    # Runde 10, C: feste Teile mit ntpath.join (Windows-Regeln) statt eigener Logik.
    _fall("c-join-leerer-anfang",
          "python -c \"import os; os.makedirs(os.path.join('', 'd/neu'))\"",
          "Bash", None, []),
    pytest.param("python -c \"import os; os.makedirs(os.path.join('D:/basis', '/d/neu'))\"",
                 "Bash", "C:/basis",
                 [("laufwerk-als-ordner", "D:/d/neu", "D:/d")], id="c-join-laufwerk-wurzel",
                 marks=pytest.mark.skipif(os.name != "nt",
                                           reason="Laufwerks-Pfade (C:/, D:/) loest nur Windows auf")),
    # Runde 10, D: der Interpreter zaehlt an jeder Stelle des Befehls (wie auf origin/main).
    _fall("d-uv-run-python",
          "uv run python -c \"import os; os.makedirs('/d/neu')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("d-timeout-kill-python",
          "timeout -s KILL 5 python -c \"import os; os.makedirs('/d/neu')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    # Runde 11, E: _CODE_PFAD nimmt auch den Laufwerks-Ordner selbst an (/d, D:/d ohne Rest);
    # relative Texte wie `d` zaehlen nicht.
    _fall("e-laufwerk-ordner-parent",
          "python -c \"from pathlib import Path; Path('/d/x.txt').parent.mkdir(parents=True)\"",
          "Bash", None, [("laufwerk-als-ordner", "/d", None)]),
    _fall("e-laufwerk-ordner-makedirs", "python -c \"import os; os.makedirs('/d')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d", None)]),
    _fall("e-laufwerk-ordner-d-laufwerk", "python -c \"import os; os.makedirs('D:/d')\"",
          "Bash", None, [("laufwerk-als-ordner", "D:/d", "D:/d")]),
    _fall("e-relativ-d-zaehlt-nicht", "python -c \"import os; os.makedirs('d')\"",
          "Bash", None, []),
    # Runde 11, F: Platzhalter mitten im Ordnernamen -> fester Anfang nur bis zum letzten `/`
    # vor dem Platzhalter.
    _fall("f-platzhalter-im-ordnernamen",
          "python -c \"import os; os.makedirs('D:/w$VER/out')\"", "Bash", None, []),
    _fall("f-parent-platzhalter-im-namen",
          "python -c \"from pathlib import Path; Path('/d/neu/a$X').parent.mkdir(parents=True)\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    # Runde 10, E: Shell-Platzhalter vor ast.parse neutral ersetzen; Platzhalter im Pfadtext
    # gilt wie ein unbekannter Teil.
    _fall("e-platzhalter-im-ausdruck",
          "python -c \"open('/d/neu/x.txt','w').write(str($N))\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu/x.txt", None)]),
    _fall("e-platzhalter-im-pfadtext",
          "python -c \"from pathlib import Path; Path('/d/neu/$N/x.txt').write_text('x')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu/", None)]),
    # Runde 14, B: der Teil vor dem ersten `:`/`|` entscheidet; `bw` schreibt trotz erstem `b`.
    _fall("g-tar-schreiben",
          "python -c \"import tarfile; tarfile.open('/d/neu', 'w:xz')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
    _fall("g-modus-bw",
          "python -c \"open('/d/neu', 'bw')\"",
          "Bash", None, [("laufwerk-als-ordner", "/d/neu", None)]),
])
def test_form_stellen_je_fall(monkeypatch, befehl, werkzeug, cwd, erwartet):
    monkeypatch.setattr(orte, "_ist_windows", lambda: True)
    stellen = orte.form_stellen(befehl, werkzeug, cwd)
    assert len(stellen) == len(erwartet), (befehl, stellen)
    for stelle, (regel, pfad, oben) in zip(stellen, erwartet):
        assert set(stelle) == {"regel", "pfad", "oben"}, (befehl, stelle)
        assert stelle["regel"] == regel, (befehl, stelle)
        assert _gleich(stelle["pfad"], pfad), (befehl, stelle)
        if oben is None:
            assert stelle["oben"] is None, (befehl, stelle)
        else:
            assert _gleich(stelle["oben"], oben), (befehl, stelle)
    erste = orte.form_stelle(befehl, werkzeug, cwd)
    if erwartet:
        assert erste == {"regel": stellen[0]["regel"], "pfad": stellen[0]["pfad"]}, (befehl, erste)
    else:
        assert erste is None, (befehl, erste)


def test_form_python_fester_anfang_vor_unbekanntem_teil_bleibt_mit_schraegstrich(monkeypatch):
    monkeypatch.setattr(orte, "_ist_windows", lambda: True)
    befehl = "python -c \"import os, pathlib; p='x'; "
    befehl += "os.makedirs(pathlib.Path('/d') / 'neu' / p)\""
    stellen = orte.form_stellen(befehl, "Bash")
    assert [(s["regel"], s["pfad"]) for s in stellen] == [("laufwerk-als-ordner", "/d/neu/")]


def test_form_stellen_uebrige_fernprogramme_bleiben_still():
    """D: podman, kubectl, wsl und _FERN laufen woanders wie docker/ssh -> kein Programm-Code."""
    for befehl in (
        "podman exec app python -c \"import os; os.makedirs('/d/cache')\"",
        "kubectl exec app -- python -c \"import os; os.makedirs('/d/cache')\"",
        "wsl python -c \"import os; os.makedirs('/d/cache')\"",
        "rsync host python -c \"import os; os.makedirs('/d/cache')\"",
        "scp host python -c \"import os; os.makedirs('/d/cache')\"",
        "sftp host python -c \"import os; os.makedirs('/d/cache')\"",
    ):
        assert orte.form_stellen(befehl, "Bash") == [], befehl

# --- angelegte Ziele ---------------------------------------------------------------

@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    ("Bash", "mkdir -p -m 755 neu", ["neu"]),
    ("Bash", "touch a b", ["a", "b"]),
    ("Bash", "echo hi > aus.txt 2>&1", ["aus.txt"]),
    ("Bash", "mkdir neu 2>/dev/null", ["neu"]),
    ("Bash", "cat > aus.txt <<'EOF'\nmkdir nein\nEOF\ntouch danach", ["aus.txt", "danach"]),
    ("Bash", "rm -rf weg; rmdir weg2; del weg3", []),
    ("Bash", "mv alt ziel", ["ziel"]),
    ("Bash", "cp alt kopie", ["kopie"]),
    # Runde 3: Herunterlader stehen nicht in der Erlaubt-Tabelle, darum kein Ziel (bisher `geladen`).
    ("Bash", "curl -sSo geladen http://example.invalid", []),
    ("Bash", "cd sub && mkdir neu", ["sub/neu"]),
    ("Bash", "cd /d sub && mkdir neu_5416", ["sub/neu_5416"]),
    ("Bash", "pushd sub; touch a; popd; touch b", ["sub/a", "b"]),
    ("Bash", "cd \"$X\" && mkdir unbekannt", []),
    ("Bash", "popd; mkdir unbekannt", []),
    ("Bash", "bash -c 'mkdir verschachtelt'", ["verschachtelt"]),
    ("PowerShell", "New-Item -ItemType Directory neu", ["neu"]),
    ("PowerShell", "New-Item -Path sub -Name n.txt -ItemType File -Value inhalt", ["sub/n.txt"]),
    ("PowerShell", "Remove-Item -Recurse weg", []),
    ("PowerShell", "Move-Item -Path alt -Destination ziel", ["ziel"]),
    ("PowerShell", "Rename-Item sub/alt neu", ["sub/neu"]),
    ("PowerShell", "Set-Content -Path:s.txt -Value wert", ["s.txt"]),
    ("PowerShell", "Set-Location sub; mkdir neu 2>$null", ["sub/neu"]),
])
def test_angelegte_ziele_je_form(tmp_path, werkzeug, befehl, erwartet):
    ziele = orte.angelegte_ziele(werkzeug, {"command": befehl}, str(tmp_path))
    assert ziele == [os.path.normpath(os.path.join(str(tmp_path), e)) for e in erwartet]


def test_angelegte_ziele_datei_werkzeuge_absolute_pfade_und_klebeform(tmp_path):
    ziel = (tmp_path / "a.txt").as_posix()
    assert orte.angelegte_ziele("Write", {"file_path": ziel}, None) == [os.path.normpath(ziel)]
    assert orte.angelegte_ziele("Bash", {"command": "popd; touch " + ziel}, str(tmp_path)) == [os.path.normpath(ziel)]
    klebe = orte.angelegte_ziele("Bash", {"command": r"mkdir D:\ablage\klebe"}, str(tmp_path))
    assert klebe == [os.path.join(os.path.normpath(str(tmp_path)), "D\uf03aablageklebe")]
    assert orte.angelegte_ziele("Read", {"file_path": ziel}, None) == []


def test_angelegte_ziele_git_bash_laufwerks_schreibweise(tmp_path):
    # `/c/x` meint in Git-Bash das Laufwerk C:; ausserhalb von Windows ist es ein gewoehnlicher Pfad.
    erwartet = "C:/neu_5416.txt" if os.name == "nt" else "/c/neu_5416.txt"
    ziele = orte.angelegte_ziele("Bash", {"command": "echo hi > /c/neu_5416.txt"}, str(tmp_path))
    assert ziele == [os.path.normpath(erwartet)]


# --- Protokoll und Texte -----------------------------------------------------------

def test_protokoll_in_eigener_ablage_ueberspringt_kaputte_zeilen(tmp_path):
    orte.protokoll_schreiben("warnung", "x/neu", werkzeug="Bash", sitzung="s1", regel="oben-neu")
    datei = tmp_path / "ablage" / "orte_protokoll.jsonl"
    with open(datei, "ab") as fh:
        fh.write(b"{halb\n")
    assert orte.main(["grund", str(tmp_path / "neu"), "bleibt"]) == 0
    assert orte.main(["aufgehalten", "warten"]) == 0
    zeilen = orte.protokoll_lesen()
    assert [z["art"] for z in zeilen] == ["warnung", "grund", "aufgehalten"]
    assert zeilen[0]["sitzung"] == "s1" and zeilen[0]["helfer"] is None and zeilen[0]["v"] == 1
    assert zeilen[1]["grund"] == "bleibt" and zeilen[2]["grund"] == "warten"
    assert orte.protokoll_lesen(seit="9999") == []
    with pytest.raises(ValueError):
        orte.protokoll_schreiben("sperre", "x")


def test_start_text_hoechstens_15_zeilen_mit_sichtbarer_kuerzung(eigene_welt):
    ort, liste = eigene_welt
    zonen = []
    for i in range(20):
        (ort / ("z%02d" % i)).mkdir()
        zonen.append({"pfad": "<Ort>/z%02d" % i, "eintraege": [{"name": "a", "grund": "g"}]})
    _schreibe(liste, {"temp": "%TEMP%"}, zonen)
    zeilen = orte.start_text().splitlines()
    assert len(zeilen) == 15
    assert zeilen[-1] == "weitere: `python scripts/orte.py zeigen`"


# --- Runde 2: Funde F1 bis F14 -----------------------------------------------------
# `{w}` = Wegwerf-Wurzel; vorhanden sind `{w}/zone` und `{w}/basis` (Arbeits-Ordner).

@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    # F1: Kopieren/Verschieben in einen Ordner legt `<Ordner>/<Quelle>` an
    ("Bash", "cp -r projekt {w}/zone/", ["zone/projekt"]),
    ("Bash", "mv projekt {w}/zone", ["zone/projekt"]),
    ("Bash", "cp a b {w}/zone", ["zone/a", "zone/b"]),
    ("Bash", "cp -t {w}/zone a", ["zone/a"]),
    ("PowerShell", "Move-Item projekt {w}/zone/", ["zone/projekt"]),
    ("PowerShell", "Copy-Item -Recurse projekt {w}/zone", ["zone/projekt"]),
    ("Bash", "cp *.log {w}/zone/", []),
    ("Bash", "cp -r projekt/. {w}/zone/", []),
    # Runde 3: Archive und `install` stehen nicht in der Erlaubt-Tabelle, darum kein Ziel.
    ("Bash", "tar -xf a.tar -C {w}/zone", []),
    ("Bash", "install -m 755 a ziel", []),
    # F2: PowerShell-Schalter verschlucken kein Argument
    ("PowerShell", "mkdir -p {w}/neu", ["neu"]),
    ("PowerShell", "tee -Append {w}/log.txt", ["log.txt"]),
    # F3: Werte anderer Parameter sind kein Ziel
    ("PowerShell", "Copy-Item a {w}/neu -ErrorAction Stop", ["neu"]),
    ("PowerShell", "Set-Content -ErrorAction Stop {w}/neu.txt wert", ["neu.txt"]),
    # F4: maskiertes Leerzeichen
    ("Bash", "touch {w}/Program\\ Files/x/y", ["Program Files/x/y"]),
    ("Bash", "mkdir {w}/neu\\ ordner", ["neu ordner"]),
    # F5: angrenzende Anfuehrung ist ein Wort
    ("PowerShell", 'mkdir "$base"\\neu', []),
    ("Bash", 'mkdir "{w}"/d/x', ["d/x"]),
    ("Bash", "mkdir {{a,b}}", []),
    # F6: Unter-Shell hat ihren eigenen Ordner
    ("Bash", "(cd {w}/zone && ls)\nmkdir neu", ["basis/neu"]),
    ("Bash", "(cd {w}/zone && touch a); touch b", ["zone/a", "basis/b"]),
    ("Bash", "x=$(cd {w}/zone && pwd); touch b", ["basis/b"]),
    ("Bash", "cd {w}/zone | cat; touch b", ["basis/b"]),
    # F7: Text in Anfuehrung und Here-String ist kein Befehl
    ("Bash", 'git commit -m "Titel\nmkdir {w}/neu entfernt\n"', []),
    ("PowerShell", "Set-Content {w}/neu.txt @'\nmkdir nein\nit's\n'@", ["neu.txt"]),
    ("PowerShell", '$t = @"\nmkdir nein\n"@\nmkdir ja', ["basis/ja"]),
    ("Bash", 'grep x <<< "mkdir nein"; touch ja', ["basis/ja"]),
    ("Bash", 'mkdir "offen', []),
    # F8: Schluesselwoerter, Huellen und `$(…)`
    ("Bash", "for d in a; do mkdir {w}/neu; done", ["neu"]),
    ("Bash", "if true; then mkdir {w}/neu; fi", ["neu"]),
    ("Bash", "echo $(date); mkdir {w}/neu", ["neu"]),
    ("Bash", "sudo timeout 5s mkdir neu", ["basis/neu"]),
    ("PowerShell", "if (Test-Path x) {{ mkdir neu }}", ["basis/neu"]),
    ("PowerShell", "$d = New-Item -ItemType Directory neu", ["basis/neu"]),
    ("Bash", "[[ a > b ]] && echo ja", []),
    ("Bash", "(( 2 > 1 )) && echo ja", []),
    # F9: `<<` in einer Rechnung oder ohne Endzeichen ist kein Heredoc
    ("Bash", "echo $((1<<n))\nmkdir {w}/neu", ["neu"]),
    ("Bash", "echo a <<ENDE\nmkdir {w}/neu", ["neu"]),
    # F10: Kommentare
    ("Bash", "# don't\nmkdir neu 2>/dev/null", ["basis/neu"]),
    ("Bash", "ls # mkdir nein", []),
    ("PowerShell", "<# mkdir nein #> ls", []),
    # F11: Komma-Liste
    ("PowerShell", "mkdir {w}/a,{w}/neu", ["a", "neu"]),
    ("PowerShell", "mkdir a, b", ["basis/a", "basis/b"]),
    ("PowerShell", "New-Item -ItemType Directory -Path a,b", ["basis/a", "basis/b"]),
    # F13: die Kind-Shell aendert den Ordner der Eltern-Shell nicht
    ("Bash", "bash -c 'cd sub; touch x'; touch y", ["basis/sub/x", "basis/y"]),
    ("Bash", "powershell -Command 'cd sub; mkdir x'; touch y", ["basis/sub/x", "basis/y"]),
    # F14: Parameter mit Doppelpunkt-Wert
    ("PowerShell", "New-Item -ItemType:Directory neu", ["basis/neu"]),
])
def test_angelegte_ziele_runde_2(tmp_path, werkzeug, befehl, erwartet):
    (tmp_path / "zone").mkdir()
    (tmp_path / "basis").mkdir()
    ziele = orte.angelegte_ziele(werkzeug, {"command": befehl.format(w=tmp_path.as_posix())},
                                 str(tmp_path / "basis"))
    assert ziele == [os.path.normpath(os.path.join(str(tmp_path), e)) for e in erwartet]


@pytest.mark.skipif(os.name != "nt", reason="F10/F12: Laufwerks-Buchstaben gibt es nur unter Windows")
def test_angelegte_ziele_laufwerk_ohne_schraegstrich():
    def ziele(werkzeug, befehl, cwd):
        return orte.angelegte_ziele(werkzeug, {"command": befehl}, cwd)

    assert ziele("Bash", "cd D: && mkdir neu", r"D:\projekt\x") == ["D:\\neu"]
    assert ziele("Bash", "cd D: && mkdir neu", r"C:\x") == ["D:\\neu"]
    assert ziele("PowerShell", "cd D:; mkdir neu", r"C:\x") == []
    assert ziele("PowerShell", "mkdir D:neu", r"C:\x") == []
    assert ziele("PowerShell", "mkdir D:neu", r"D:\x") == [r"D:\x\neu"]
    assert orte.form_befund("# don't\n" + r"mkdir D:\ablage\x", "Bash") == "schraegstrich-verloren"


def test_zonen_loest_auf_und_legt_gleiche_orte_zusammen(eigene_welt):
    ort, _liste = eigene_welt
    liste = {"version": 1, "zwecke": {}, "zonen": [
        {"pfad": "<Ort>", "eintraege": [{"name": "a", "grund": "g"}]},
        {"pfad": "<Ort>/", "eintraege": [{"name": "b", "grund": "g"}]},
        {"pfad": _fehlendes_laufwerk(), "eintraege": []}]}
    (pfad, eintraege), = orte.zonen(liste)
    assert _gleich(pfad, ort) and [e["name"] for e in eintraege] == ["a", "b"]
    assert [e["name"] for e in orte.zonen()[0][1]] == ["Bau_System"]      # ohne Liste: `laden()`
    assert _gleich(orte.zonen(liste, ort=ort / "anders")[0][0], ort / "anders")


# --- Runde 3: Funde G1 bis G14 -----------------------------------------------------

@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    # G1: die Pipe vor einer Klammer faerbt das `cd` darin bzw. dahinter nicht
    ("Bash", "ls | (cd {w}/zone && touch a)", ["zone/a"]),
    ("Bash", "echo y | (cat); cd {w}/zone; touch a", ["zone/a"]),
    # G2: Kurz-Buendel werden nach der Tabelle aufgeloest
    ("Bash", "mkdir -pm 755 neu", ["basis/neu"]),
    ("Bash", "cp -rt {w}/zone a", ["zone/a"]),
    ("Bash", "install -Dm 644 a ziel", []),
    # G3, G4: Herunterlader
    ("Bash", "curl -XDELETE http://localhost/x", []),
    ("Bash", "curl --output-dir {w}/zone -o neu.zip http://example.invalid", []),
    # G5: Schalter ohne Wert verschluckt das Ziel nicht
    ("PowerShell", "Get-Process | Export-Csv -NoTypeInformation {w}/neu.csv", ["neu.csv"]),
    # G6: Provider-Pfade sind keine Dateien
    ("PowerShell", "New-Item -Path HKCU:\\Software\\Probe", []),
    ("PowerShell", "Set-Content env:PROBE wert", []),
    # G9: Heredoc hinter einer Klammer
    ("Bash", "(cat <<EOF) > aus.txt\nmkdir nein\nit's\nEOF\ntouch ja", ["basis/aus.txt", "basis/ja"]),
    # G10: Backticks in der Kind-Shell
    ("Bash", 'touch {w}/neu.txt; bash -c "echo `date`"', ["neu.txt"]),
    ("Bash", "touch {w}/neu.txt; bash -c 'mkdir \"offen'", ["neu.txt"]),
    # G11: Archive
    ("PowerShell", "Compress-Archive a {w}/neu.zip -CompressionLevel Optimal", []),
    # G12: `-Path` und `-Name` zusammen
    ("PowerShell", "mkdir -Path {w}/ -Name neu", ["neu"]),
    # G13: eine Funktions-Definition fuehrt nichts aus
    ("PowerShell", "function audit {{ mkdir {w}/x }}; Write-Output fertig", []),
    ("PowerShell", "function a($p) {{ if ($p) {{ mkdir x }} }}; mkdir ja", ["basis/ja"]),
    ("Bash", "function x {{ mkdir nein; }}; touch ja", ["basis/ja"]),
    ("Bash", "x() {{ cd {w}/zone; {{ mkdir nein; }}; }} > log\ntouch ja", ["basis/ja"]),
    ("Bash", "x()\n(\n mkdir nein\n)\ntouch ja", ["basis/ja"]),
    # G14: seltener Schalter
    ("Bash", "cp --parents src/a {w}/zone/", []),
    # Tabelle: unbekannter Schalter liefert nichts, die Umleitung zaehlt trotzdem
    ("Bash", "mkdir --unbekannt neu; ls > aus.txt", ["basis/aus.txt"]),
    ("Bash", "touch -c neu", []),
    ("PowerShell", "New-Item neu -WhatIf", []),
    ("PowerShell", "Copy-Item a {w}/neu -ea Stop -Rec -Forc", ["neu"]),
])
def test_angelegte_ziele_runde_3(tmp_path, werkzeug, befehl, erwartet):
    (tmp_path / "zone").mkdir()
    (tmp_path / "basis").mkdir()
    ziele = orte.angelegte_ziele(werkzeug, {"command": befehl.format(w=tmp_path.as_posix())},
                                 str(tmp_path / "basis"))
    assert ziele == [os.path.normpath(os.path.join(str(tmp_path), e)) for e in erwartet]


def test_datei_werkzeug_nimmt_den_pfad_woertlich(tmp_path):
    # G7
    ziel = tmp_path.as_posix() + "/$neu/x[1].txt"
    assert orte.angelegte_ziele("Write", {"file_path": ziel}, None) == [os.path.normpath(ziel)]


def test_ort_als_laufwerks_wurzel_bleibt_eine_zone(tmp_path):
    # G8: `<Ort>` = `X:/` darf nicht zu `X:` werden und damit aus der Liste fallen.
    liste = {"version": 1, "zwecke": {}, "zonen": [{"pfad": "<Ort>", "eintraege": []}]}
    wurzel = tmp_path.anchor
    assert [z for z, _e in orte.zonen(liste, ort=wurzel)] == [os.path.normpath(wurzel)]


# --- Runde 4: H2 bis H12 -----------------------------------------------------------

@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    # H4: eine Schleife in der Pipe und ein Hintergrund-Zug aendern den Ordner der Shell nicht
    ("Bash", "ls | while read f; do cd {w}/zone; touch a; done; touch b", ["zone/a", "basis/b"]),
    ("Bash", "cd {w}/zone && make & mkdir neu", ["basis/neu"]),
    # H5: eine Feld-Zuweisung ist kein Befehl
    ("Bash", "cmd=(mkdir -p neu)", []),
    ("Bash", "tools+=(tee touch mkdir)", []),
    # H6: Splatting, die Parameter kennt erst die Shell
    ("PowerShell", "New-Item @p", []),
    # H7: `$'` innerhalb von Anfuehrung ist Text
    ("Bash", "grep -E \"'foo$'\" log > treffer.txt", ["basis/treffer.txt"]),
    # H8: angefuehrte Tilde ist ein Ordner-Name
    ("Bash", 'mkdir -p "~/neu"', ["basis/~/neu"]),
    # H9: Leerzeichen am Rand bleiben
    ("Bash", "mkdir ' neu'", ["basis/ neu"]),
    ("Bash", "touch 'neu '", ["basis/neu "]),
    # H10: eine Zahl hinter `>` ist eine Datei, hinter `>&` eine Kanal-Nummer
    ("Bash", "echo hi > 123", ["basis/123"]),
    ("Bash", "echo hi >&2", []),
    ("Bash", "ls 2>&1", []),
    # H11: Muster in einen fehlenden Ordner legt nichts an
    ("Bash", "cp *.log {w}/neu/", []),
    # H12: Trenner am Ende der Quelle
    ("PowerShell", "Rename-Item {w}/zone/ neu", ["neu"]),
])
def test_angelegte_ziele_runde_4(tmp_path, werkzeug, befehl, erwartet):
    (tmp_path / "zone").mkdir()
    (tmp_path / "basis").mkdir()
    ziele = orte.angelegte_ziele(werkzeug, {"command": befehl.replace("{w}", tmp_path.as_posix())},
                                 str(tmp_path / "basis"))
    assert ziele == [os.path.join(os.path.normpath(str(tmp_path)), *e.split("/")) for e in erwartet]


def test_tilde_ohne_anfuehrung_ist_der_benutzer_ordner(tmp_path):
    # H8, Gegenrichtung
    assert orte.angelegte_ziele("Bash", {"command": "mkdir -p ~/neu"}, str(tmp_path)) == [
        os.path.normpath(os.path.expanduser("~/neu"))]  # benutzerpfad-ok: reiner Pfadbau als Vergleichswert, kein Dateizugriff


def test_form_programm_argument_ausserhalb_des_codes_ist_richtig():
    # H2: Git-Bash wandelt das Argument um, nur Pfade im Programmtext bleiben unveraendert
    befehl = 'python -c "import os,sys; os.makedirs(sys.argv[1])" "/d/projekt/neu"'
    assert orte.form_befund(befehl, "Bash") is None


# Erfundene Anmeldung, zusammengesetzt: am Stueck im Quelltext haelt gitleaks (`curl-auth-user`) sie fuer echt.
_ERFUNDENE_ANMELDUNG = ":".join(("a", "geheim"))


@pytest.mark.parametrize("befehl, erwartet", [
    # H3: Anmeldung und `host:pfad` sind keine verlorenen Schraegstriche
    ("curl -u " + _ERFUNDENE_ANMELDUNG + " http://localhost/x", None),
    ("rsync -a src h:dir", None),
    ("curl -o D:ablage http://localhost/x", "schraegstrich-verloren"),
])
def test_form_ausserhalb_der_tabelle_nur_eindeutige_pfade(monkeypatch, befehl, erwartet):
    # Jeder Laufwerksbuchstabe gilt als vorhanden, damit das Urteil nicht am Rechner haengt.
    monkeypatch.setattr(orte, "_laufwerk_da", lambda buchstabe: True, raising=False)
    assert orte.form_befund(befehl, "Bash") == erwartet


# --- Runde 5: K1 bis K10 -----------------------------------------------------------
# Was nicht sicher laeuft, liefert nichts; ein nach einem Block offener Ordner ist unbekannt.

@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    # K1: ein Skript-Block laeuft nur hinter Ablauf-Woertern, `&`, `.` und `ForEach-Object`
    ("PowerShell", "$s = { New-Item -ItemType Directory {w}/neu }", []),
    ("PowerShell", "Start-Job { mkdir nein }; mkdir ja", ["basis/ja"]),
    ("PowerShell", "& { mkdir a }; . { mkdir b }; 1 | % { mkdir c }", ["basis/a", "basis/b", "basis/c"]),
    ("PowerShell", "try\n{\n mkdir a\n}\nfinally { mkdir b }", ["basis/a", "basis/b"]),
    ("PowerShell", "if ($x) { cd {w}/zone }; mkdir nein; mkdir {w}/ja", ["ja"]),
    ("PowerShell", "& { cd {w}/zone }; mkdir a", ["zone/a"]),
    # K2: Kind-Shell nur mit `-c`, `-lc`, `-l -c`
    ("Bash", "bash -n -c 'mkdir nein'", []),
    ("Bash", "bash -lc 'mkdir a'; sh -l -c 'mkdir b'", ["basis/a", "basis/b"]),
    # K3: `command -v` fragt nur nach
    ("Bash", "command -v mkdir git", []),
    ("Bash", "command -V touch x", []),
    ("Bash", "command mkdir ja", ["basis/ja"]),
    # K4: Schleife im Hintergrund bzw. in der Pipe; danach gilt der alte Ordner
    ("Bash", "for d in a; do cd {w}/zone; done & touch b", ["basis/b"]),
    ("Bash", "while [[ -n $x ]]; do cd {w}/zone; done & touch b", ["basis/b"]),
    ("Bash", "for d in a; do if true; then cd {w}/zone; fi; done & touch b", ["basis/b"]),
    ("Bash", "if [[ -d x ]]; then cd {w}/zone; fi; touch nein; touch {w}/ja", ["ja"]),
    ("Bash", "{ cd {w}/zone; }; touch a", ["zone/a"]),
    # K5: die Pipe vor der Unter-Shell endet mit ihr
    ("Bash", "echo y | (cat)\ncd {w}/zone\ntouch a", ["zone/a"]),
    # K6: das `)` eines `case`-Musters schliesst die Unter-Shell nicht
    ("Bash", "(case $1 in a) cd {w}/zone;; esac); touch b", ["basis/b"]),
    ("Bash", "(case $1 in\n a) cd {w}/zone;;\n b) true;;\nesac\n); touch b", ["basis/b"]),
    # K7: angefuehrtes `[[` ist ein Argument, kein Test
    ("Bash", 'grep -n "[[" datei > {w}/treffer.txt; mkdir {w}/neu', ["treffer.txt", "neu"]),
    # K8: die Umleitung hinter einem Block gilt im Ordner vor dem Block
    ("Bash", "{ cd {w}/zone; make; } > build.log", ["basis/build.log"]),
    ("Bash", "for d in a; do cd {w}/zone; done > build.log", ["basis/build.log"]),
    # K9: `@(…)` ist ein Wert
    ("PowerShell", "Set-Content {w}/neu.txt @('a','b')", ["neu.txt"]),
    ("PowerShell", "Set-Content @p", []),
    # K10: `Push-Location` ohne Ziel
    ("PowerShell", "Push-Location; mkdir a", ["basis/a"]),
])
def test_angelegte_ziele_runde_5(tmp_path, werkzeug, befehl, erwartet):
    (tmp_path / "zone").mkdir()
    (tmp_path / "basis").mkdir()
    ziele = orte.angelegte_ziele(werkzeug, {"command": befehl.replace("{w}", tmp_path.as_posix())},
                                 str(tmp_path / "basis"))
    assert ziele == [os.path.join(os.path.normpath(str(tmp_path)), *e.split("/")) for e in erwartet]


# --- Runde 6: L1 und L2 ------------------------------------------------------------
# Vorhanden sind `{w}/zone`, `{w}/basis`, `{w}/basis/ordner` und `{w}/basis/datei`.

def _runde_6(tmp_path, werkzeug, befehl):
    (tmp_path / "zone").mkdir()
    (tmp_path / "basis" / "ordner").mkdir(parents=True)
    (tmp_path / "basis" / "datei").write_text("x", encoding="utf-8")
    return orte.angelegte_ziele(werkzeug, {"command": befehl.replace("{w}", tmp_path.as_posix())},
                                str(tmp_path / "basis"))


def _unter(tmp_path, erwartet):
    return [os.path.join(os.path.normpath(str(tmp_path)), *e.split("/")) for e in erwartet]


@pytest.mark.parametrize("befehl, erwartet", [
    ("Copy-Item {w}/x/a.txt", ["basis/a.txt"]),
    ("Copy-Item -LiteralPath {w}/x/a.txt", ["basis/a.txt"]),
    ("Move-Item {w}/x/a.txt", ["basis/a.txt"]),
    ("Move-Item -LiteralPath {w}/x/a.txt", ["basis/a.txt"]),
    ("cp {w}/x/a.txt", ["basis/a.txt"]),
    ("copy {w}/x/a.txt", ["basis/a.txt"]),
    ("mv {w}/x/a.txt", ["basis/a.txt"]),
    ("move {w}/x/a.txt", ["basis/a.txt"]),
    ("Copy-Item {w}/x/a,{w}/x/b", ["basis/a", "basis/b"]),
    ("Copy-Item datei", []),                        # die Quelle liegt schon im aktuellen Ordner
    ("Move-Item ./ordner", []),
    ("Copy-Item {w}/x/a.txt -WhatIf", []),
    ("Copy-Item $q/a.txt", []),                     # unbekannte Quelle: kein Ziel
    ("Copy-Item HKCU:\\Software\\Probe", []),
    ("Get-Item datei | Copy-Item {w}/neu", []),     # das freie Wort bindet `-Path`
    ("Get-Item datei | Move-Item {w}/neu", []),
])
def test_copy_und_move_ohne_ziel_legen_in_den_aktuellen_ordner(tmp_path, befehl, erwartet):
    # L1
    assert _runde_6(tmp_path, "PowerShell", befehl) == _unter(tmp_path, erwartet)


@pytest.mark.parametrize("werkzeug, befehl", [
    ("Bash", "cp datei ."),
    ("Bash", "mv datei ."),
    ("PowerShell", "Copy-Item datei ."),
    ("PowerShell", "Move-Item datei ."),
    ("PowerShell", "Rename-Item datei datei"),
])
def test_ziel_gleich_quelle_legt_nichts_an(tmp_path, werkzeug, befehl):
    assert _runde_6(tmp_path, werkzeug, befehl) == []


@pytest.mark.parametrize("werkzeug, befehl, erwartet", [
    # Bash: in einen fehlenden Ordner geht nur ein einzelner Ordner
    ("Bash", "cp datei ordner {w}/fehlt", []),
    ("Bash", "cp datei {w}/fehlt/", []),
    ("Bash", "mv datei {w}/fehlt/", []),
    ("Bash", "cp -r ordner {w}/fehlt/", ["fehlt"]),
    ("Bash", "mv ordner {w}/fehlt/", ["fehlt"]),
    # PowerShell: `<Ziel>` selbst entsteht, ausser beim Kopieren einer Datei nach `<Ziel>/`
    ("PowerShell", "Copy-Item datei,ordner {w}/fehlt", ["fehlt"]),
    ("PowerShell", "Copy-Item datei {w}/fehlt/", []),
    ("PowerShell", "Copy-Item -Recurse ordner {w}/fehlt/", ["fehlt"]),
    ("PowerShell", "Move-Item datei {w}/fehlt/", ["fehlt"]),
    ("PowerShell", "Move-Item datei,ordner {w}/fehlt", ["fehlt"]),
])
def test_fehlender_ziel_ordner_wie_an_der_shell_gemessen(tmp_path, werkzeug, befehl, erwartet):
    assert _runde_6(tmp_path, werkzeug, befehl) == _unter(tmp_path, erwartet)


@pytest.mark.parametrize("befehl, erwartet", [
    # ein Text-Parameter nimmt keine Liste
    ("New-Item -Name a,b", []),
    ("New-Item -Path zone -Name a,b", []),
    ("Copy-Item datei zone,neu", []),
    ("Move-Item datei zone,neu", []),
    ("Rename-Item datei,ordner neu", []),
    ("'x' | Out-File a,b", []),
    ("'x' | Tee-Object a,b", []),
    ("Get-Date | Export-Csv a,b", []),
    # `Rename-Item` bleibt im Ordner der Quelle
    ("Rename-Item datei {w}/zone/neu", []),
    ("Rename-Item {w}/zone/alt ./neu", ["zone/neu"]),
    ("Rename-Item {w}/zone/alt {w}/zone/neu", ["zone/neu"]),
    # Gegenrichtung: hier nimmt der Parameter die Liste
    ("Set-Content a,b wert", ["basis/a", "basis/b"]),
    ("New-Item a,b", ["basis/a", "basis/b"]),
])
def test_text_parameter_und_umbenennen_wie_an_der_shell(tmp_path, befehl, erwartet):
    assert _runde_6(tmp_path, "PowerShell", befehl) == _unter(tmp_path, erwartet)


def test_protokoll_schreiben_meldet_erfolg_und_fehler(tmp_path, monkeypatch):
    """B (Runde 12): protokoll_schreiben() gibt True zurueck, wenn die Zeile geschrieben wurde,
    und False, wenn das Schreiben scheitert; sonst verhaelt es sich wie bisher."""
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    assert orte.protokoll_schreiben("grund", None, grund="Test", cwd=str(tmp_path)) is True
    assert [z["grund"] for z in orte.protokoll_lesen()] == ["Test"]
    block = tmp_path / "datei"
    block.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(block / "ablage"))
    assert orte.protokoll_schreiben("grund", None, grund="Test", cwd=str(tmp_path)) is False


def test_form_laufwerk_als_ordner_schraegstrich_nur_unter_windows(monkeypatch):
    """C (Runde 12): die Regel `laufwerk-als-ordner` fuer `/x/...` gilt nur unter Windows
    (`orte._ist_windows()`), fuer Datei-Werkzeuge, Shell-Ziele und Programm-Code; `D:/d/...`
    bleibt ueberall."""
    monkeypatch.setattr(orte, "_ist_windows", lambda: False)
    for befehl, werkzeug in (
        ("/d/ablage/x.txt", "Write"),
        ("New-Item -ItemType Directory /d/ablage", "PowerShell"),
        ("python -c \"import os; os.makedirs('/d/neu')\"", "Bash"),
    ):
        assert orte.form_befund(befehl, werkzeug) is None, (befehl, werkzeug)
    for befehl, werkzeug in (
        ("D:/d/ablage/x.txt", "Write"),
        ("mkdir -p D:/d/ablage", "Bash"),
        ("python -c \"import os; os.makedirs('D:/d')\"", "Bash"),
    ):
        assert orte.form_befund(befehl, werkzeug) == "laufwerk-als-ordner", (befehl, werkzeug)
    monkeypatch.setattr(orte, "_ist_windows", lambda: True)
    assert orte.form_befund("/d/ablage/x.txt", "Write") == "laufwerk-als-ordner"


def test_start_text_kennzeichnet_abgeloeste_namen(eigene_welt):
    ort, liste = eigene_welt
    _schreibe(liste, {}, [{"pfad": "<Ort>", "eintraege": [
        {"name": "Bau_System", "grund": "Hauptordner"},
        {"name": "alt-kopie", "grund": "abgelöst, nicht benutzen; Rückbau folgt"},
        {"name": "neu-kopie", "grund": "Nachfolger der abgelösten Kopie"}]}])
    zeile = next(z for z in orte.start_text().splitlines() if z.startswith("Oben in "))
    assert zeile.split(": ", 1)[1] == "Bau_System, alt-kopie (abgelöst, nicht benutzen), neu-kopie"


def test_echte_liste_fuehrt_die_installierte_kopie_als_abgeloest():
    d = json.loads((Path(orte.__file__).resolve().parents[1] / "config" / "orte.json").read_text(encoding="utf-8"))
    grund = {e["name"]: e["grund"] for z in d["zonen"] for e in z["eintraege"]}["ks-bau-installiert"]
    assert grund == "abgelöst, nicht benutzen; gültig ist die Grundkopie `ks-bau/_haupt`; bis #4612 nutzen nur noch vorhandene Hintergrund-Läufe den Ordner; Rückbau in #4612"
