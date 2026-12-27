"""Orts-Liste und Leser `scripts/orte.py` (W-A, #5427), ohne Bezug auf diesen Rechner.

Jeder Test benutzt eine eigene kleine Liste und Wegwerf-Ordner; nichts entsteht ausserhalb von tmp_path.
"""
import json
import os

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
    _schreibe(liste.parent / "orte_rechner.json", {"mess": "<Ort>/rechner_messung"},
              [{"pfad": "<Ort>", "eintraege": [{"name": "extra", "grund": "nur hier"}]}])
    mit = orte.laden(str(liste))
    assert len(mit["zonen"]) == 1 and mit["zwecke"]["mess"] == "<Ort>/rechner_messung"
    assert orte.beurteile(str(ort / "extra"), liste=mit)["grund"] == "nur hier"
    assert orte.beurteile(str(ort / "Bau_System"), liste=mit)["gelistet"] is True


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


# --- Fehlformen --------------------------------------------------------------------

@pytest.mark.parametrize("befehl, werkzeug", [
    (r"mkdir C:\Users\probe\AppData\Local\Temp\a", "Bash"),
    (r"mkdir D:\ablage\_runtime\klebe", "Bash"),
    ('mkdir "C\uf03aablageklebe"', "Bash"),
    ('mkdir "C:UsersprobeAppDataLocalTemp"', "PowerShell"),
    ("C\uf03aablageklebe/x.txt", "Write"),
])
def test_form_schraegstrich_verloren(befehl, werkzeug):
    assert orte.form_befund(befehl, werkzeug) == "schraegstrich-verloren"


@pytest.mark.parametrize("befehl, werkzeug", [
    ("mkdir -p D:/d/ablage", "Bash"),
    ("New-Item -ItemType Directory /d/ablage", "PowerShell"),
    ("python -c \"import os;os.makedirs('/d/neu')\"", "Bash"),
    ("D:/d/ablage/x.txt", "Write"),
])
def test_form_laufwerk_als_ordner(befehl, werkzeug):
    assert orte.form_befund(befehl, werkzeug) == "laufwerk-als-ordner"


@pytest.mark.parametrize("befehl, werkzeug", [
    ("mkdir /d/ablage", "Bash"),
    ("ls /c/Windows", "Bash"),
    (r'mkdir "C:\Users\probe\AppData\Local\Temp\a"', "Bash"),
    (r"mkdir C:\Users\probe\AppData\Local\Temp\a", "PowerShell"),
    (r"grep C:UsersAppData protokoll.txt", "Bash"),
])
def test_form_still_bei_richtigen_und_nur_lesenden_befehlen(befehl, werkzeug):
    assert orte.form_befund(befehl, werkzeug) is None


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
