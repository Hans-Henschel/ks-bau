"""Tests fuer scripts/ks_zugriffe_auswerten.py (GL-19, Zugriffs-Messung je Ordner auf C:).

Nur erfundene Procmon-CSV in tmp_path; keine echte Aufzeichnung, kein Admin, kein Zugriff auf
echte Ordner. Gefangener Fehler je Test steht im Docstring. Nicht abgedeckt: die Aufzeichnung
selbst (braucht Administratorrecht, Handgriff Hans).
"""
from __future__ import annotations

import csv
from pathlib import Path

from scripts import ks_zugriffe_auswerten as za

KOPF = ["Time of Day", "Process Name", "PID", "Operation", "Path", "Result", "Detail"]


def schreibe(tmp_path: Path, zeilen: list[tuple], name: str = "roh.csv") -> Path:
    p = tmp_path / name
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(KOPF)
        for proz, op, pfad, res, det in zeilen:
            w.writerow(["12:00:00", proz, 1, op, pfad, res, det])
    return p


def lesen(op_pfad: str, laenge: str = "4,096", proz: str = "claude.exe", op: str = "ReadFile", res: str = "SUCCESS"):
    return (proz, op, op_pfad, res, f"Offset: 0, Length: {laenge}, I/O Flags: Non-cached")


U = "C:\\Users\\Public\\"
UA = U + "AppData\\"  # benutzerpfad-ok: reiner Text einer Test-CSV, kein Dateizugriff, Platzhalter-Benutzer Public


def test_zuordnung_ordner_ebenen(tmp_path):
    """Fehler: Zugriff landet nur im tiefsten oder nur im obersten Ordner statt in Ebene 2 bis 5."""
    p = schreibe(tmp_path, [lesen(U + ".local\\share\\opencode\\snapshot\\x\\y\\f.bin")])
    erg = za.lese_csv(p)
    assert set(erg.ordner) == {
        U + ".local",
        U + ".local\\share",
        U + ".local\\share\\opencode",
        U + ".local\\share\\opencode\\snapshot",
    }


def test_datei_direkt_im_benutzerordner(tmp_path):
    """Fehler: Datei direkt im Benutzerordner geht verloren (kein Ordner-Schluessel)."""
    erg = za.lese_csv(schreibe(tmp_path, [lesen(U + "ntuser.dat")]))
    assert list(erg.ordner) == ["C:\\Users\\Public"]


def test_zuordnung_programmdata_windows_grob(tmp_path):
    """Fehler: ProgramData/Windows werden tief aufgespalten oder fehlen."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen("C:\\ProgramData\\Docker\\a\\b\\c.bin"),
        lesen("C:\\Windows\\System32\\config\\SAM.log"),
        lesen("C:\\Windows\\notepad.exe"),
    ]))
    assert set(erg.ordner) == {
        "C:\\ProgramData", "C:\\ProgramData\\Docker",
        "C:\\Windows", "C:\\Windows\\System32",
    }
    assert erg.ordner["C:\\Windows"].lesen == 2


def test_nur_laufwerk_c(tmp_path):
    """Fehler: Zugriffe auf D: oder UNC-Pfade werden mitgezaehlt."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen("D:\\KS-Daten\\a\\b.bin"),
        lesen("\\\\server\\share\\x.bin"),
        lesen(U + "a\\b.bin"),
    ]))
    assert erg.zeilen_gezaehlt == 1
    assert U + "a" in erg.ordner and not any(k.startswith("D:") for k in erg.ordner)


def test_summen_lesen_schreiben_getrennt(tmp_path):
    """Fehler: Bytes von Schreiben in die Lese-Spalte (oder umgekehrt) summiert; Tausender-Komma ignoriert."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + "a\\f1", "4,096"),
        lesen(U + "a\\f2", "1,048,576"),
        lesen(U + "a\\f3", "512", op="WriteFile"),
        lesen(U + "a\\f3", "8,192", op="WriteFile"),
    ]))
    z = erg.ordner[U + "a"]
    assert (z.lesen, z.lese_bytes) == (2, 4096 + 1048576)
    assert (z.schreiben, z.schreib_bytes) == (2, 512 + 8192)
    assert z.zugriffe == 4


def test_summen_ueber_ebenen_gleich(tmp_path):
    """Fehler: Eltern-Ordner zaehlt einen Zugriff doppelt oder gar nicht."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + "a\\b\\f1", "100"),
        lesen(U + "a\\c\\f2", "200", op="WriteFile"),
    ]))
    assert erg.ordner[U + "a"].zugriffe == 2
    assert erg.ordner[U + "a"].bytes_gesamt == 300
    assert erg.ordner[U + "a\\b"].zugriffe == 1


def test_andere_operationen_und_fehlerergebnis_ignoriert(tmp_path):
    """Fehler: CreateFile/QueryInfo oder fehlgeschlagene Lesevorgaenge zaehlen als Zugriff."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + "a\\f", op="CreateFile"),
        lesen(U + "a\\f", op="QueryStandardInformationFile"),
        lesen(U + "a\\f", res="END OF FILE"),
        lesen(U + "a\\f", op="readfile"),
    ]))
    assert erg.ordner[U + "a"].zugriffe == 1


def test_laenge_ohne_detail_ist_null():
    """Fehler: fehlendes/anderes Detail wirft statt 0 zu liefern."""
    assert za.parse_laenge("") == 0
    assert za.parse_laenge("Offset: 5") == 0
    assert za.parse_laenge("Offset: 0, Length: 32,768, Priority: Normal") == 32768
    assert za.parse_laenge("Length: 1.024") == 1024


def test_summen_je_prozess(tmp_path):
    """Fehler: Prozess-Summe vermischt Prozesse oder zaehlt Nicht-C:-Zugriffe mit."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + "a\\f", "10", proz="Orca.exe"),
        lesen(U + "a\\f", "20", proz="Orca.exe", op="WriteFile"),
        lesen(U + "a\\f", "5", proz="node.exe"),
        lesen("D:\\x\\f", "999", proz="node.exe"),
    ]))
    assert erg.prozesse["Orca.exe"].bytes_gesamt == 30
    assert erg.prozesse["node.exe"].zugriffe == 1


def test_sortierung_zugriffe_dann_bytes_dann_name(tmp_path):
    """Fehler: Rangliste nach Bytes statt nach Zugriffen, oder instabile Reihenfolge bei Gleichstand."""
    zeilen = [lesen(U + "viel\\f", "1") for _ in range(5)]
    zeilen += [lesen(U + "gross\\f", "1,000,000") for _ in range(2)]
    zeilen += [lesen(U + "bbb\\f", "10") for _ in range(2)]
    zeilen += [lesen(U + "aaa\\f", "10") for _ in range(2)]
    reihe = [z["ordner"] for z in za.zeilen_ordner(za.lese_csv(schreibe(tmp_path, zeilen)))]
    assert reihe[:1] == [U + "viel"] or reihe.index(U + "viel") < reihe.index(U + "gross")
    assert reihe.index(U + "gross") < reihe.index(U + "aaa") < reihe.index(U + "bbb")
    raenge = [z["rang"] for z in za.zeilen_ordner(za.lese_csv(schreibe(tmp_path, zeilen)))]
    assert raenge == list(range(1, len(raenge) + 1))


def test_kandidaten_markierung(tmp_path):
    """Fehler: E5-Kandidat nicht erkannt, oder Eltern-Ordner (.local) falsch als Kandidat markiert."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(UA + "Roaming\\orca\\agent-session-domain.db-wal", op="WriteFile"),
        lesen(U + ".claude\\projects\\p\\s.jsonl"),
        lesen(U + ".local\\share\\opencode\\opencode.db"),
        lesen(U + ".cache\\opencode\\packages\\x"),
        lesen(UA + "Roaming\\Notion\\Cache\\c"),
        lesen(U + ".gemini\\antigravity-cli\\log\\l"),
        lesen(UA + "Local\\Docker\\wsl\\disk.vhdx"),
    ]))
    zeilen = {z["ordner"]: z["kandidat"] for z in za.zeilen_ordner(erg)}
    assert zeilen[UA + "Roaming\\orca"] == "Orca"
    assert zeilen[U + ".claude"] == "claude"
    assert zeilen[U + ".claude\\projects"] == "claude"
    assert zeilen[U + ".local\\share\\opencode"] == "opencode"
    assert zeilen[U + ".cache\\opencode"] == "opencode-cache"
    assert zeilen[UA + "Roaming\\Notion"] == "Notion"
    assert zeilen[U + ".gemini\\antigravity-cli"] == "gemini/Antigravity"
    assert zeilen[U + ".local"] == "" and zeilen[U + ".local\\share"] == ""
    assert zeilen[UA + "Local\\Docker"] == ""


def test_opencode_archiv_ist_nicht_opencode():
    """Fehler: Praefix-Vergleich ordnet `opencode-archiv` dem Ordner `opencode` zu."""
    assert za.kandidat_von(U + ".local\\share\\opencode-archiv") == "opencode-archiv"
    assert za.kandidat_von(U + ".local\\share\\opencodeX") == ""


def test_anmeldedatei_namen_erkannt():
    """Fehler: ein Muster der Ausschlussliste fehlt oder greift auf harmlose Namen."""
    for n in ("auth.json", "auth-neu.json", "mcp-auth.json", ".credentials.json", ".credentials.lock",
              "openai-oauth-accounts.json", "Cookies", "Cookies-journal", "agent-session-authority.key",
              "x.pem", "website_secrets.json", "secrets-store.lock", "Network Trust Tokens",
              "Local Storage", "IndexedDB", "bridge-token", "antigravity-oauth-token"):
        assert za.ist_anmeldename(n), n
    for n in ("opencode.db", "settings.json", "projects", "author.txt", "keyboard.txt", "log"):
        assert not za.ist_anmeldename(n), n


def test_maskierung_in_markdown_und_csv(tmp_path):
    """Fehler: Anmeldedatei-/Ordnername erscheint im Klartext in Markdown, Ordner-CSV oder Prozess-CSV."""
    p = schreibe(tmp_path, [
        lesen(U + ".claude\\.credentials.json"),
        lesen(UA + "Roaming\\Notion\\Partitions\\notion\\Local Storage\\leveldb\\000003.log"),
        lesen(UA + "Roaming\\orca\\daemon\\x.token"),
        lesen(U + ".codex\\auth.json", op="WriteFile"),
    ])
    out = tmp_path / "aus"
    assert za.main([str(p), "--out", str(out)]) == 0
    text = "".join((out / n).read_text(encoding="utf-8") for n in
                   ("auswertung.md", "auswertung_ordner.csv", "auswertung_prozesse.csv")).lower()
    for geheim in ("credentials", "local storage", "x.token", "auth.json"):
        assert geheim not in text, geheim
    assert za.MASKE in text


def test_anmeldedatei_zaehlung_je_ordner(tmp_path):
    """Fehler: Ordner mit Anmeldedatei wird nicht markiert, oder dieselbe Datei zaehlt mehrfach."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + ".claude\\.credentials.json"),
        lesen(U + ".claude\\.credentials.json", op="WriteFile"),
        lesen(U + ".claude\\.credentials.lock"),
        lesen(U + ".claude\\projects\\p.jsonl"),
    ]))
    zeilen = {z["ordner"]: z for z in za.zeilen_ordner(erg)}
    assert zeilen[U + ".claude"]["anmeldedateien"] == 2
    assert zeilen[U + ".claude\\projects"]["anmeldedateien"] == 0
    # Zugriffe auf Anmeldedateien zaehlen in der Ordner-Summe weiter mit (nur der Name ist maskiert)
    assert zeilen[U + ".claude"]["zugriffe"] == 4


def test_csv_spalten_nach_name_nicht_nach_stelle(tmp_path):
    """Fehler: feste Spaltenstelle; Procmon-Spaltenauswahl anders -> falsche Spalte summiert."""
    p = tmp_path / "anders.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["PID", "Detail", "Path", "Result", "Operation", "Process Name"])
        w.writerow([1, "Offset: 0, Length: 64", U + "a\\f", "SUCCESS", "WriteFile", "x.exe"])
    erg = za.lese_csv(p)
    assert erg.ordner[U + "a"].schreib_bytes == 64


def test_csv_ohne_pflichtspalte_meldet_klar(tmp_path):
    """Fehler: fehlende Spalte fuehrt zu stillem Leer-Ergebnis statt zu Fehlermeldung."""
    p = tmp_path / "kaputt.csv"
    p.write_text("Process Name,Path\nx,y\n", encoding="utf-8")
    try:
        za.lese_csv(p)
    except ValueError as e:
        assert "operation" in str(e).lower()
    else:
        raise AssertionError("ValueError erwartet")


def test_leere_messung_schreibt_dateien(tmp_path):
    """Fehler: Auswertung ohne Zugriffe bricht ab statt leere, lesbare Ausgabe zu schreiben."""
    p = schreibe(tmp_path, [])
    out = tmp_path / "leer"
    assert za.main([str(p), "--out", str(out)]) == 0
    assert "keine Zugriffe der Kandidaten-Programme" in (out / "auswertung.md").read_text(encoding="utf-8")
    assert (out / "auswertung_ordner.csv").exists()


# --- Zielklaerung Hans 12.12.: Rangliste der Chat-Werkzeug-Prozesse, Docker bleibt, Orte ausserhalb ---

def test_werkzeug_prozesse_erkannt():
    """Fehler: Werkzeug-Prozess nicht erkannt oder fremder Prozess (docker, chrome, pip) faelschlich Werkzeug."""
    for n in ("claude.exe", "Orca.exe", "orca-sidecar.exe", "codex.exe", "codex-windows-sandbox.exe",
              "opencode.exe", "opencode-pty.exe", "agy.exe", "node.exe", "Notion.exe"):
        assert za.ist_werkzeug(n), n
    for n in ("com.docker.backend.exe", "wsl.exe", "chrome.exe", "pip.exe", "pytest.exe", "OneDrive.exe", "pidgin.exe"):
        assert not za.ist_werkzeug(n), n


def test_werkzeug_rangliste_nur_werkzeug_prozesse(tmp_path):
    """Fehler: Docker-Verkehr verdraengt Werkzeug-Ordner in der Werkzeug-Rangliste (Anteil an C: statt an den Werkzeugen)."""
    zeilen = [lesen(UA + "Local\\Docker\\wsl\\disk.vhdx", "1,000", proz="com.docker.backend.exe") for _ in range(500)]
    zeilen += [lesen(U + ".claude\\projects\\p\\s.jsonl", "10", proz="claude.exe") for _ in range(3)]
    zeilen += [lesen(U + ".local\\share\\opencode\\opencode.db", "10", proz="opencode.exe", op="WriteFile") for _ in range(7)]
    w = za.zeilen_werkzeug(za.lese_csv(schreibe(tmp_path, zeilen)))
    assert w[0]["rang"] == 1
    assert not any("Docker" in z["ordner"] for z in w)
    oc = next(z for z in w if z["ordner"] == U + ".local\\share\\opencode")
    assert oc["zugriffe"] == 7 and oc["anteil_ebene_prozent"] == 70.0  # 7 von 10 Zugriffen der Ordner mit sechs Pfadteilen


def test_umzugsposten_schwelle(tmp_path):
    """Fehler: Schwelle falsch angewandt (> statt >=); Posten-Ebene falsch (Unterordner statt oberster freier Ordner)."""
    zeilen = [lesen(U + ".claude\\projects\\x\\f", proz="claude.exe") for _ in range(99)]
    zeilen += [lesen(U + ".claude\\plugins\\f", proz="claude.exe")]  # 1 von 100 in Ebene 3 = genau 1 %
    erg = za.lese_csv(schreibe(tmp_path, zeilen))
    w = {z["ordner"]: z["umzugsposten"] for z in za.zeilen_werkzeug(erg, 1.0)}
    assert w[U + ".claude\\projects"] == "ja"
    assert w[U + ".claude\\plugins"] == "ja"
    assert w[U + ".claude\\projects\\x"].startswith("kein Posten (enthalten im Posten")
    w2 = {z["ordner"]: z["umzugsposten"] for z in za.zeilen_werkzeug(erg, 1.5)}
    assert w2[U + ".claude\\plugins"] == "nein"


def test_eltern_und_wurzeln_nie_posten(tmp_path):
    """Fehler: AppData, AppData\\Local, Wurzeln (.claude, orca) oder Ordner mit Anmeldedatei erhalten `ja`."""
    zeilen = [lesen(U + ".claude\\.credentials.json", proz="claude.exe")]
    zeilen += [lesen(U + ".claude\\projects\\x\\f", proz="claude.exe") for _ in range(5)]
    zeilen += [lesen(UA + "Roaming\\orca\\x.token", proz="Orca.exe")]
    zeilen += [lesen(UA + "Roaming\\orca\\logs\\l.log", proz="Orca.exe") for _ in range(5)]
    zeilen += [lesen(UA + "Roaming\\orca\\claude-profiles\\a\\.credentials.json", proz="Orca.exe")]
    erg = za.lese_csv(schreibe(tmp_path, zeilen))
    w = {z["ordner"]: z["umzugsposten"] for z in za.zeilen_werkzeug(erg, 0.0)}
    for nie in (U + "AppData", UA + "Roaming", U + ".claude", UA + "Roaming\\orca",
                UA + "Roaming\\orca\\claude-profiles"):
        assert w[nie].startswith("kein Posten"), (nie, w[nie])
    assert w[U + ".claude\\projects"] == "ja"
    assert w[UA + "Roaming\\orca\\logs"] == "ja"
    assert [k for k, v in w.items() if v in ("ja", "nein")] == [U + ".claude\\projects", UA + "Roaming\\orca\\logs"] or         sorted(k for k, v in w.items() if v in ("ja", "nein")) == sorted([U + ".claude\\projects", UA + "Roaming\\orca\\logs"])


def test_docker_unter_appdata_local_wird_ausgefiltert(tmp_path):
    """Fehler: Docker-Verkehr (Prozess node.exe) macht AppData oder AppData\\Local zum Posten oder zaehlt in Eltern-Summen."""
    zeilen = [lesen(UA + "Local\\Docker\\wsl\\disk.vhdx", proz="node.exe") for _ in range(50)]
    zeilen += [lesen(UA + "Local\\wsl\\x.vhdx", proz="claude.exe") for _ in range(5)]
    zeilen += [lesen(U + ".claude\\projects\\f", proz="claude.exe")]
    erg = za.lese_csv(schreibe(tmp_path, zeilen))
    assert erg.docker_gefiltert == 55
    assert UA + "Local" not in erg.werkzeug_ordner and U + "AppData" not in erg.werkzeug_ordner
    assert UA + "Local" in erg.ordner  # Sicht aller Prozesse bleibt vollstaendig
    w = za.zeilen_werkzeug(erg, 0.0)
    assert not any("AppData" in z["ordner"] for z in w)
    assert all(not str(z["umzugsposten"]).startswith("ja") for z in w if z["ordner"] == U + ".claude")
    assert not any("Docker" in z["datei"] for z in za.zeilen_dateien(erg))


def test_anteile_nur_innerhalb_einer_ebene(tmp_path):
    """Fehler: Anteile verschachtelter Ordner gegen dieselbe Gesamtsumme gebildet (Summe weit ueber 100 %)."""
    zeilen = [lesen(U + ".claude\\projects\\x\\y\\f", proz="claude.exe") for _ in range(10)]
    zeilen += [lesen(U + ".codex\\sessions\\f", proz="codex.exe") for _ in range(10)]
    w = za.zeilen_werkzeug(za.lese_csv(schreibe(tmp_path, zeilen)))
    je_ebene: dict[int, float] = {}
    for z in w:
        je_ebene[z["ebene"]] = je_ebene.get(z["ebene"], 0.0) + z["anteil_ebene_prozent"]
    assert all(abs(v - 100.0) < 0.01 for v in je_ebene.values()), je_ebene


def test_datei_csv_vollstaendig_und_alle_ausgaben_im_docstring(tmp_path):
    """Fehler: Datei-CSV still auf 200 gekuerzt; Docstring nennt nicht alle geschriebenen Ausgabedateien."""
    zeilen = [lesen(U + f".claude\\projects\\f{i}.jsonl", proz="claude.exe") for i in range(250)]
    out = tmp_path / "aus"
    assert za.main([str(schreibe(tmp_path, zeilen)), "--out", str(out), "--top", "5"]) == 0
    with open(out / "auswertung_werkzeug_dateien.csv", newline="", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 250
    dateien = sorted(p.name for p in out.iterdir())
    assert len(dateien) == 7  # +auswertung_werkzeug_kinder.csv (Kind-Prozesse, Nachexport 12.12.)
    assert all(n in za.__doc__ for n in dateien), dateien
    assert "250" in (out / "auswertung.md").read_text(encoding="utf-8")


def test_orte_ausserhalb_datenordner(tmp_path):
    """Fehler: Temp, node_modules, Python-Umgebung, Git-Objekte der Werkzeuge werden nicht benannt."""
    zeilen = [
        lesen(UA + "Local\\Temp\\claude\\x.tmp", proz="claude.exe"),
        lesen(U + "proj\\node_modules\\a\\index.js", proz="node.exe"),
        lesen(U + "proj\\.venv\\Lib\\site-packages\\m.py", proz="opencode.exe"),
        lesen("C:\\Repos\\x\\.git\\objects\\ab\\cd", proz="codex.exe"),
        lesen(UA + "Local\\Temp\\p.tmp", proz="chrome.exe"),
    ]
    k = {z["ort"]: z["zugriffe"] for z in za.zeilen_kategorien(za.lese_csv(schreibe(tmp_path, zeilen)))}
    assert k == {"Temp-Ordner": 1, "node_modules": 1, "Python-Umgebung": 1, "Git-Objekte": 1}


def test_dauer_nur_mit_spalte(tmp_path):
    """Fehler: Dauer wird erfunden, wenn die Spalte fehlt, oder falsch summiert."""
    erg = za.lese_csv(schreibe(tmp_path, [lesen(U + "a\\f", proz="claude.exe")]))
    assert erg.dauer_vorhanden is False
    p = tmp_path / "dauer.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(KOPF + ["Duration"])
        w.writerow(["1", "claude.exe", 1, "ReadFile", U + "a\\f", "SUCCESS", "Length: 8", "0.0010000"])
        w.writerow(["1", "claude.exe", 1, "WriteFile", U + "a\\f", "SUCCESS", "Length: 8", "0.0020000"])
    erg = za.lese_csv(p)
    assert erg.dauer_vorhanden and abs(erg.werkzeug_ordner[U + "a"].dauer - 0.003) < 1e-9
    assert za.parse_dauer("") == 0.0 and za.parse_dauer("x") == 0.0


def test_werkzeug_dateien_maskiert(tmp_path):
    """Fehler: Anmeldedatei-Name steht in der Datei-Rangliste der Werkzeuge im Klartext."""
    erg = za.lese_csv(schreibe(tmp_path, [
        lesen(U + ".codex\\auth.json", proz="codex.exe"),
        lesen(U + ".codex\\state_5.sqlite", proz="codex.exe"),
    ]))
    namen = [z["datei"] for z in za.zeilen_dateien(erg, 10)]
    assert not any("auth.json" in n for n in namen)
    assert U + ".codex\\" + za.MASKE in namen and U + ".codex\\state_5.sqlite" in namen


def test_anmeldespeicher_ordner_auf_jeder_ebene_sperren_eltern(tmp_path):
    """Fehler: Notion-Partitions wird Posten, weil nur der letzte Pfadteil (`000003.log`) auf Anmeldenamen geprueft wurde."""
    n = UA + "Roaming\\Notion\\"
    zeilen = []
    for ordner in ("Local Storage", "IndexedDB", "Session Storage", "Network", "Cookies"):
        zeilen += [lesen(n + "Partitions\\notion\\" + ordner + "\\leveldb\\000003.log", proz="Notion.exe") for _ in range(3)]
    zeilen += [lesen(n + "Cache\\c1", proz="Notion.exe") for _ in range(3)]
    zeilen += [lesen(UA + "Roaming\\orca\\Login Data", proz="Orca.exe"),
               lesen(UA + "Roaming\\orca\\Local State", proz="Orca.exe"),
               lesen(UA + "Roaming\\orca\\logs\\l.log", proz="Orca.exe")]
    erg = za.lese_csv(schreibe(tmp_path, zeilen))
    w = {z["ordner"]: z["umzugsposten"] for z in za.zeilen_werkzeug(erg, 0.0)}
    assert w[n + "Partitions"].startswith("kein Posten"), w[n + "Partitions"]
    assert w[n + "Cache"] == "ja"
    assert w[UA + "Roaming\\orca\\logs"] == "ja"
    text = "".join(str(k) for k in w).lower()
    for geheim in ("local storage", "indexeddb", "session storage", "login data", "local state", "cookies"):
        assert geheim not in text, geheim
    for n_ in ("Local Storage", "IndexedDB", "Session Storage", "Login Data", "Local State", "Network", "Cookies"):
        assert za.ist_anmeldename(n_), n_


def test_gross_kleinschreibung_ordner_gleich_und_sperre_nicht_umgehbar(tmp_path):
    """Fehler: `.claude` und `.CLAUDE` werden getrennt aggregiert; die Anmelde-Sperre der Wurzel wird umgangen."""
    zeilen = [lesen(U + ".claude\\.credentials.json", proz="claude.exe"),
              lesen(U + ".CLAUDE\\projects\\a", proz="claude.exe"),
              lesen(U + ".Claude\\Projects\\b", proz="Claude.exe"),
              lesen(U + ".CLAUDE\\sessions\\x.key", proz="CLAUDE.EXE")]
    erg = za.lese_csv(schreibe(tmp_path, zeilen))
    schluessel = [k.casefold() for k in erg.werkzeug_ordner]
    assert len(schluessel) == len(set(schluessel)), schluessel
    w = {z["ordner"].casefold(): z for z in za.zeilen_werkzeug(erg, 0.0)}
    root = w[(U + ".claude").casefold()]
    assert root["zugriffe"] == 4 and root["umzugsposten"].startswith("kein Posten")
    proj = w[(U + ".claude\\projects").casefold()]
    assert proj["zugriffe"] == 2 and proj["umzugsposten"] == "ja"
    assert w[(U + ".claude\\sessions").casefold()]["umzugsposten"].startswith("kein Posten")
    assert len(erg.prozesse) == 1 and len(za.zeilen_prozesse(erg)) == 1


# --- Nachexport 12.12.2026: mehrere CSVs (Rollover roh.pml / roh-1.pml), Spalten Duration und Parent PID ---

KOPF_VOLL = ["Time of Day", "Process Name", "PID", "Parent PID", "Operation", "Path", "Result", "Detail", "Duration"]


def schreibe_voll(pfad: Path, zeilen: list[tuple], kopf: list[str] = KOPF_VOLL) -> Path:
    """Zeilen: (zeit, proz, pid, ppid, op, pfad, dauer); Ergebnis SUCCESS, Detail `Length: 8`."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(kopf)
        for zeit, proz, pid, ppid, op, pf, dauer in zeilen:
            w.writerow([zeit, proz, pid, ppid, op, pf, "SUCCESS", "Offset: 0, Length: 8", dauer])
    return pfad


def test_mehrere_csv_summieren_und_zeitspanne_je_datei(tmp_path):
    """Fehler: nur die erste CSV (roh.csv) wird gelesen, die zweite (roh-1.csv) geht verloren; Zeitspanne fehlt."""
    a = schreibe_voll(tmp_path / "roh.csv", [("22:00:01,5", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.001")])
    b = schreibe_voll(tmp_path / "roh-1.csv", [("22:05:00,1", "claude.exe", 10, 1, "WriteFile", U + "a\\f", "0.002"),
                                                ("22:09:59,9", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.003")])
    erg = za.lese_csv([a, b])
    z = erg.werkzeug_ordner[U + "a"]
    assert (z.lesen, z.schreiben) == (2, 1) and abs(z.dauer - 0.006) < 1e-9
    assert [(d["name"], d["zeilen"], d["erste"], d["letzte"]) for d in erg.dateien] == [
        ("roh.csv", 1, "22:00:01,5", "22:00:01,5"), ("roh-1.csv", 2, "22:05:00,1", "22:09:59,9")]
    assert "22:09:59,9" in za.markdown(erg, 5)


def test_fehlender_aufzeichnungsteil_stoppt_die_auswertung(tmp_path, capsys):
    """Fehler: roh-1.pml (Rollover) liegt neben roh.csv, hat aber keine CSV; die Auswertung deckt still nur den ersten Teil."""
    (tmp_path / "roh.pml").write_bytes(b"x")
    (tmp_path / "roh-1.pml").write_bytes(b"x")
    a = schreibe_voll(tmp_path / "export2" / "roh.csv", [("1", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.1")])
    out = tmp_path / "aus"
    assert za.main([str(a), "--out", str(out)]) == 2
    assert "roh-1.pml" in capsys.readouterr().err and not out.exists()
    b = schreibe_voll(tmp_path / "export2" / "roh-1.csv", [("2", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.1")])
    assert za.main([str(a), str(b), "--out", str(out)]) == 0
    assert za.main([str(a), "--out", str(tmp_path / "aus2"), "--teilweise"]) == 0


def test_kind_prozess_wird_werkzeug_zugeordnet_auch_wenn_eltern_spaeter_stehen(tmp_path):
    """Fehler: git/python unter Claude werden als fremd gezaehlt (Temp-Frage falsch beantwortet), oder die Zuordnung
    scheitert, weil der Eltern-Prozess erst nach dem Kind in der CSV steht; ein Prozess ohne Werkzeug-Vorfahr
    wird faelschlich einem Werkzeug zugeschlagen."""
    T = UA + "Local\\Temp\\x\\f.tmp"
    p = schreibe_voll(tmp_path / "roh.csv", [
        ("1", "git.exe", 30, 20, "WriteFile", T, "0.010"),      # Enkel: git -> bash -> claude
        ("2", "claude.exe", 10, 1, "WriteFile", T, "0.001"),     # Werkzeug direkt
        ("3", "bash.exe", 20, 10, "ReadFile", T, "0.002"),       # Kind (Eltern-Zeile steht erst jetzt)
        ("4", "python.exe", 99, 5, "WriteFile", T, "0.100"),     # Eltern 5 unbekannt: kein Werkzeug-Vorfahr
        ("5", "pytest.exe", 98, 97, "WriteFile", T, "0.100"),    # Eltern 97 = explorer.exe
        ("6", "explorer.exe", 97, 1, "ReadFile", U + "q\\f", "0.0"),
    ])
    erg = za.lese_csv(p)
    h = {(o, q): z for (o, q), z in erg.kinder_herkunft.items()}
    assert h[("Temp-Ordner", za.QUELLE_DIREKT)].schreiben == 1
    kind = h[("Temp-Ordner", za.QUELLE_KIND)]
    assert (kind.schreiben, kind.lesen) == (1, 1) and abs(kind.dauer - 0.012) < 1e-9
    assert h[("Temp-Ordner", za.QUELLE_FREMD)].schreiben == 2
    assert set(erg.kinder_gruppen) == {"claude"} and erg.kinder_gruppen["claude"].zugriffe == 2
    assert {n for (n, o) in erg.kinder_prozess_ort} == {"git.exe", "bash.exe"}


def test_kinder_zeilen_im_posten_und_wartezeit(tmp_path):
    """Fehler: Zugriffe und Wartezeit der Kind-Prozesse fehlen je Ordner (Posten-Wartezeit nur der Werkzeug-Prozesse)."""
    p = schreibe_voll(tmp_path / "roh.csv", [
        ("1", "claude.exe", 10, 1, "ReadFile", U + ".claude\\projects\\f", "0.5"),
        ("2", "node.exe", 11, 10, "ReadFile", U + ".claude\\projects\\g", "0.25"),   # node ist selbst Werkzeug (direkt)
        ("3", "git.exe", 12, 10, "ReadFile", U + ".claude\\projects\\h", "0.125"),
    ])
    erg = za.lese_csv(p)
    zeile = next(r for r in za.zeilen_werkzeug(erg) if r["ordner"] == U + ".claude\\projects")
    assert zeile["zugriffe"] == 2 and zeile["kinder_zugriffe"] == 1
    assert zeile["dauer_s"] == 0.75 and zeile["kinder_dauer_s"] == 0.125 and zeile["gesamt_dauer_s"] == 0.875
    assert "Dauer s" in za.markdown(erg, 5)


def test_ohne_parent_pid_oder_duration_wird_nicht_gemessen_gemeldet(tmp_path):
    """Fehler: fehlende Spalten Duration/Parent PID (alter Export) ergeben leise Nullen statt der Meldung 'nicht gemessen'."""
    erg = za.lese_csv(schreibe(tmp_path, [lesen(U + "a\\f", proz="claude.exe")]))
    assert not erg.eltern_vorhanden and not erg.dauer_vorhanden
    md = za.markdown(erg, 5)
    assert "Parent PID: NEIN" in md and "Duration: NEIN" in md and "Nicht gemessen" in md
    ohne_ppid = schreibe_voll(tmp_path / "x.csv", [("1", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.1")],
                              kopf=[c for c in KOPF_VOLL if c != "Parent PID"])
    # Zeilen sind 9-spaltig geschrieben; die Spalte `Parent PID` fehlt im Kopf -> Kind-Zuordnung aus
    assert not za.lese_csv(ohne_ppid).eltern_vorhanden


def test_procmon_exportformat_mit_dezimalkomma_und_dauer(tmp_path):
    """Fehler: Zeit `22:00:01,9160872` oder Dauer `0.0002770` aus dem echten Procmon-Export falsch gelesen."""
    p = schreibe_voll(tmp_path / "roh.csv", [("22:00:01,9160872", "claude.exe", 10, 1, "ReadFile", U + "a\\f", "0.0002770")])
    erg = za.lese_csv(p)
    assert erg.dateien[0]["erste"] == "22:00:01,9160872"
    assert abs(erg.werkzeug_ordner[U + "a"].dauer - 0.000277) < 1e-12


def test_messskript_exportiert_alle_teile_mit_dauer_und_eltern():
    """Fehler: Mess-Skript exportiert nur roh.pml (Rollover-Teile roh-1.pml ... fehlen) oder ohne Spalten Duration/Parent PID,
    oder stellt die Registry-Spaltenwahl nicht wieder her. Grenze: reine Textpruefung des Skripts; der Procmon-Lauf selbst
    (Export, Registry) ist nur per Hand pruefbar."""
    ps = (Path(__file__).resolve().parents[1] / "scripts" / "ks_zugriffe_messen.ps1").read_text(encoding="utf-8")
    assert "-Filter 'roh*.pml'" in ps                      # alle Aufzeichnungsteile
    assert "0x9c97" in ps and "0x9c8d" in ps                # Parent PID, Duration (per Probe-Export ermittelt)
    assert "'\"Duration\"'" in ps or '"Duration"' in ps    # Kopf des Exports wird geprueft
    assert "StelleSpaltenWiederHer" in ps and "finally" in ps
    assert "@csvs" in ps                                    # Auswerter bekommt alle CSVs


def test_ueberlappende_csv_werden_nicht_doppelt_gezaehlt(tmp_path, capsys):
    """Fehler: zwei CSVs mit denselben Ereignissen (Procmon exportierte roh-1.pml wie roh.pml) verdoppeln still alle Summen."""
    zeilen = [("22:00:01,1", "claude.exe", 10, 1, "ReadFile", U + "a" + chr(92) * 2 + "f", "0.1"),
              ("22:01:58,6", "claude.exe", 10, 1, "ReadFile", U + "a" + chr(92) * 2 + "f", "0.1")]
    a = schreibe_voll(tmp_path / "x" / "roh.csv", zeilen)
    b = schreibe_voll(tmp_path / "x" / "roh-1.csv", zeilen)
    assert za.main([str(a), str(b), "--out", str(tmp_path / "aus")]) == 2
    assert "ueberlappen" in capsys.readouterr().err and not (tmp_path / "aus").exists()
    assert za.main([str(a), str(b), "--out", str(tmp_path / "aus"), "--ueberlappung"]) == 0


def test_messskript_ausgabe_nicht_unter_temp():
    """Fehler: Messdaten landen im Temp-Ordner und werden geraeumt.
    Grenze: Textpruefung der Vorgabe; explizites -AusgabeRoot wird nicht geprueft."""
    import re
    from pathlib import PureWindowsPath

    ps = (Path(__file__).resolve().parents[1] / "scripts" / "ks_zugriffe_messen.ps1").read_text(encoding="utf-8")
    param = re.search(r"(?im)^param\s*\((.*?)^\)", ps, re.DOTALL)
    assert param is not None, "param-Block fehlt"
    vorgabe = re.search(r"(?im)^\s*\[string\]\s*\$AusgabeRoot\s*=\s*(['\"])(.*?)\1", param.group(1))
    assert vorgabe is not None, "AusgabeRoot-Vorgabe fehlt"
    pfad = PureWindowsPath(vorgabe.group(2))
    assert "temp" not in (teil.casefold() for teil in pfad.parts), f"Temp-Pfad: {pfad}"
    assert pfad == PureWindowsPath(r"D:\KS-Daten\ks_zugriffe")
