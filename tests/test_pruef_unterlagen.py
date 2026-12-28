"""SYS-FIXDIENST-01: echte Git-Unterlagen, nur Modellprozesse ersetzt.

V5-Abweichung: der Auftrag verlangt getrennte Prozesse je Testmodul; Last
entsteht durch die gleichzeitig gestarteten Nachbarmodule, ohne xdist.
Git-Zeitgrenze 15 s: vorhandene Git-Testgrenze; ein haengendes Git wird rot.
"""
import json
from pathlib import Path, PureWindowsPath
import shlex
import shutil
import subprocess
from subprocess import run as echt_run
from types import SimpleNamespace

import pytest
import graph_prototype_w_graph2 as gp
from start_hilfe import flags_verborgen, verborgen_kwargs


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=15, **verborgen_kwargs()).stdout.decode("utf-8")


@pytest.fixture(scope="module")
def basis_werk(tmp_path_factory):
    repo = tmp_path_factory.mktemp("basis_werk")
    git(repo, "init")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "commit", "--allow-empty", "-m", "basis")
    git(repo, "branch", "origin/main")
    return repo


@pytest.fixture
def werk(tmp_path, monkeypatch, basis_werk):
    # Git-Grundzustand nur einmal erzeugen; Mutationen bleiben fall-lokal.
    import pruef_unterlagen
    monkeypatch.setattr(pruef_unterlagen, "__file__",
                        str(tmp_path / "steuer" / "scripts" / "pruef_unterlagen.py"))
    repo = tmp_path / "werk"
    shutil.copytree(basis_werk, repo)
    return repo


def commit(repo, files):
    for name, text in files.items():
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Bau mit Umlauten")


@pytest.fixture(scope="module")
def werk_mit_test(tmp_path_factory):
    # Ein unveraendertes Repo fuer alle Rollen-/Transportfaelle.
    repo = tmp_path_factory.mktemp("rollen_werk")
    git(repo, "init")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "commit", "--allow-empty", "-m", "basis")
    git(repo, "branch", "origin/main")
    commit(repo, {"tests/test_neu.py": "assert True\n"})
    return repo


def auftrag(repo, tmp_path, bericht="", **extra):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    p = Path(gp._auftrag_mit_diff(str(prompt), str(repo), bau_bericht=bericht, **extra))
    try:
        return p.read_text(encoding="utf-8")
    finally:
        p.unlink()  # eigene, nie versionierte Temp-Datei


def test_zwei_bau_runden_geben_dem_pruefer_beide_berichte(werk, tmp_path, monkeypatch):
    # Fehler A1: erfolgreicher zweiter Bau verdraengt den ersten Bericht.
    # Nachbar test_fk2_e9_audit_knoten_transportiert_bau_bericht: nur eine Runde.
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    berichte = iter(["--- Modell-Bericht (fixture) ---\n" + text for text in
                     ("ERSTER-BAUBERICHT", "ZWEITER-BAUBERICHT", "ZWEITER-BAUBERICHT")])
    gesehen = []

    def run(argv, **kwargs):
        if str(gp.BUILD_SCRIPT) in argv:
            return subprocess.CompletedProcess(argv, 0, next(berichte), "")
        if str(gp.GEGENCHECK_SCRIPT) in argv:
            gesehen.append(Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
            return subprocess.CompletedProcess(argv, 0, json.dumps({"findings": []}), "")
        return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"},
                        creationflags=flags_verborgen(kwargs.get("creationflags", 0)))

    monkeypatch.setattr(subprocess, "run", run)
    state = dict(welle_id="TEST-FIXDIENST", set_id="TEST-FIXDIENST", native="claude", workspace_root=str(werk),
                 prompt_file=str(prompt), build_task_file=str(prompt),
                 build_cli="opencode", build_model="fixture", build_out_dir=str(tmp_path))
    state.update(gp.build_node(state))
    state.update(gp.build_node(state))
    gp.pruefen_node(state)
    text = gesehen[0]
    assert "ERSTER-BAUBERICHT" in text and "ZWEITER-BAUBERICHT" in text
    assert text.index("ERSTER-BAUBERICHT") < text.index("ZWEITER-BAUBERICHT")
    assert "Runde 1" in text and "Runde 2" in text and "Exit 0" in text
    assert git(werk, "rev-parse", "HEAD").strip() in text
    state.update(gp.build_node(state))
    assert state["bau_bericht"].count("ZWEITER-BAUBERICHT") == 1


@pytest.mark.parametrize("altbestand", [False, True])
def test_wortgleiche_runde_bleibt_als_runde_sichtbar(werk, tmp_path, altbestand):
    # A1 / Fund 3: der Zwei-Runden-Nachbar prueft nur Text-Deduplizierung,
    # nicht den erhaltenen Kopf und die Bericht-Wertung der Wiederholung.
    from pruef_unterlagen import bau_bericht_anhaengen
    erster = "--- Modell-Bericht (fixture) ---\n  | ERSTER-BERICHT\n"
    bericht = erster if altbestand else bau_bericht_anhaengen("", erster, 1, "eins")
    bericht = bau_bericht_anhaengen(bericht, "ANDERE AUSGABE", 0, "zwei")
    bericht = bau_bericht_anhaengen(bericht, erster, 3, "drei")
    bericht = bau_bericht_anhaengen(bericht, erster, 0, "vier")
    bericht = bau_bericht_anhaengen(bericht, "", 0, "fuenf")
    bericht = bau_bericht_anhaengen(bericht, " \n", 1, "sechs")
    assert bericht.count("ERSTER-BERICHT") == 1
    assert "Bau-Nachlauf (Exit 3) · Runde 3 · Stand drei" in bericht
    assert "Bau-Runde 4 (Exit 0; Stand vier)" in bericht
    assert bericht.count("Ausgabe wortgleich mit Runde 1") == 2
    assert "Bau-Runde 5 (Exit 0; Stand fuenf)\n\nkeine Ausgabe" in bericht
    assert "Bau-Nachlauf (Exit 1) · Runde 6 · Stand sechs\n\nkeine Ausgabe" in bericht
    text = auftrag(werk, tmp_path, bericht)
    assert "Bau-Runde 3 (Exit 3): kein Modell-Bericht enthalten" not in text
    assert "Bau-Runde 4 (Exit 0): kein Modell-Bericht enthalten" not in text
    assert "Bau-Runde 5 (Exit 0): kein Modell-Bericht enthalten" in text
    assert "Bau-Runde 6 (Exit 1): kein Modell-Bericht enthalten" in text


@pytest.mark.parametrize("quelle", ["diff", "bau", "volltext", "titel", "echt"])
def test_ersetzte_zeichen_werden_genannt(werk, tmp_path, monkeypatch, quelle):
    # A5: Kodierungs-Nachbarn pruefen nur Ueberleben, nicht Verlust-Hinweis
    # und Zahl. Ein echtes U+FFFD darf keinen Ersatz-Hinweis ausloesen.
    from pruef_unterlagen import _dekodiere
    for roh, zahl in (
        (b"", 0), (b"ASCII", 0), ("\ufffd\u00e4".encode("utf-8"), 0),
        (b"\xe4\xff\xe2\x82", 3), (b"\xe2\x82", 1),
        (b"\xf0\x9f\x92", 1), (b"\xe2(\xa1", 2),
        (b"\xed\xa0\x80", 3), (b"\xf0\x80\x80\x80", 4),
        (b"\xef\xbf\xbd\xff", 1), (b"danach wieder gueltig", 0),
    ):
        assert _dekodiere(roh) == (roh.decode("utf-8", errors="replace"), zahl)
    ungueltig = b"\xe4\xff\xe2\x82"  # drei Decoder-Fehler, der letzte umfasst zwei Bytes
    echt = "\ufffd".encode("utf-8")
    files = {"scripts/code.py": b"# " + echt + (ungueltig if quelle == "diff" else b"") + b"\n"}
    if quelle == "diff":
        files["docs/zweite.md"] = b"Zweite Datei " + echt + b"\xff\n"
    commit(werk, files)
    runtime = werk / "_runtime"
    runtime.mkdir()
    datei = runtime / "build_01_out.txt"
    datei.write_bytes(b"# Grund: Bericht-Volltext (fixture)\nBAU " + echt +
                     (ungueltig if quelle in ("bau", "volltext") else b""))
    if quelle == "titel":
        def run(argv, **kwargs):
            if argv[0] == "git" and "--format=%h %s" in argv:
                return subprocess.CompletedProcess(argv, 0, b"abc Titel " + echt + ungueltig, b"")
            return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"},
                            creationflags=flags_verborgen(kwargs.get("creationflags", 0)))
        monkeypatch.setattr(subprocess, "run", run)
    bericht = ("--- Modell-Bericht (fixture) ---\n"
               f"  …[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {datei}]"
               if quelle == "volltext" else "")
    text = auftrag(werk, tmp_path, bericht)
    hinweise = [z for z in text.split("\n") if "UTF-8" in z and "ersetzte Stellen" in z]
    if quelle == "echt":
        assert hinweise == []
    else:
        assert len(hinweise) == (2 if quelle == "diff" else 1)
        if quelle == "diff":
            assert any("scripts/code.py: 3 ersetzte Stellen" in z for z in hinweise)
            assert any("docs/zweite.md: 1 ersetzte Stellen" in z for z in hinweise)
            befehle = [shlex.split(z.removeprefix("  Ansehen: ")) for z in text.split("\n")
                       if z.startswith("  Ansehen: ")]
            assert len(befehle) == 2
            for befehl in befehle:
                patch = echt_run(befehl, check=True, capture_output=True,
                                 stdin=subprocess.DEVNULL, timeout=15,
                                 **verborgen_kwargs()).stdout
                assert b"\xff" in patch
        elif quelle in ("bau", "volltext"):
            assert "3 ersetzte Stellen" in hinweise[0]
            assert str(datei) in hinweise[0]
        else:
            assert "3 ersetzte Stellen" in hinweise[0]
            assert "Commit-Titel" in hinweise[0]


def test_ohne_zustand_kommen_bau_ausgaben_des_werkstuecks(werk, tmp_path):
    # Fehler A2: fehlender State laesst vorhandene Volltexte unsichtbar.
    runtime = werk / "_runtime"
    runtime.mkdir()
    (runtime / "build_02_out.txt").write_text("ZWEITE AUSGABE", encoding="utf-8")
    (runtime / "build_01_out.txt").write_text("ERSTE AUSGABE", encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert text.index("ERSTE AUSGABE") < text.index("ZWEITE AUSGABE")
    assert "build_01_out.txt" in text and "build_02_out.txt" in text
    assert "Zuordnung zum geprüften Kopf nicht geprüft" in text
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nSTATE-BERICHT")
    assert "STATE-BERICHT" in text and "build_01_out.txt" in text
    assert "ERSTE AUSGABE" not in text and "ZWEITE AUSGABE" not in text


@pytest.mark.parametrize("kaputt", [False, True])
def test_bau_laeufe_ohne_ausgabe_werden_genannt(werk, tmp_path, kaputt):
    # Nachbar: test_ohne_bericht_entscheidet_der_test_diff_ueber_die_blockade
    # erkennt keinen teilweisen Verlust, wenn schon eine Ausgabe existiert.
    runtime = werk / "_runtime"
    berichte = runtime / "bau_berichte"
    berichte.mkdir(parents=True)
    (runtime / "build_01_out.txt").write_text("EIN BERICHT", encoding="utf-8")
    zeilen = [json.dumps({"exit": 0, "erfolg": True}),
              json.dumps({"exit": 1, "erfolg": False}),
              json.dumps({"exit": 0, "erfolg": True})]
    if kaputt:
        zeilen.insert(1, "KEIN JSON")
    (berichte / "welle.jsonl").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert "3 Bau-Läufe, davon 2 erfolgreich; 1 Bau-Ausgaben; Berichte fehlen" in text
    assert "EIN BERICHT" in text
    if kaputt:
        assert "Unlesbare Bau-Bericht-Zeile" in text
        assert "welle.jsonl:2" in text
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nZUSTANDSBERICHT")
    # A5-Nachbesserung: ein Zustandsbericht darf Luecken nicht verdecken.
    assert "3 Bau-Läufe, davon 2 erfolgreich; 1 Bau-Ausgaben; Berichte fehlen" in text
    assert ("Unlesbare Bau-Bericht-Zeile" in text) is kaputt


@pytest.mark.parametrize("exit_code", [0, 3])
def test_fehlende_berichte_einzelner_runden_werden_immer_genannt(werk, tmp_path, exit_code):
    # Nachbar test_bau_laeufe_ohne_ausgabe_werden_genannt prueft keine Runden
    # und keine fehlenden/null-Ausgaben bei vorhandenem Zustandsbericht.
    from pruef_unterlagen import bau_bericht_anhaengen
    commit(werk, {"tests/test_neu.py": "assert True\n"})
    quittungen = werk / "_runtime" / "bau_berichte"
    quittungen.mkdir(parents=True)
    fehlt = werk / "_runtime" / "build_fehlt_out.txt"
    (quittungen / "welle.jsonl").write_text(
        json.dumps({"erfolg": True, "ausgabe": str(fehlt)}) + "\n" +
        json.dumps({"erfolg": False, "ausgabe": None}) + "\nKEIN JSON\n",
        encoding="utf-8")
    bericht = bau_bericht_anhaengen("", "--- Modell-Bericht (fixture) ---\n  | BERICHT", 0, "eins")
    bericht = bau_bericht_anhaengen(bericht, "[BUILD] Kein Bericht", exit_code, "zwei")
    bericht = bau_bericht_anhaengen(bericht, "BAUER-MELDUNG (Exit 3): leer", 3, "drei")
    bericht = bau_bericht_anhaengen(bericht, "[BUILD] Wieder kein Bericht", 1, "vier")
    text = auftrag(werk, tmp_path, bericht)
    assert bericht in text
    assert f"Bau-Runde 2 (Exit {exit_code}): kein Modell-Bericht enthalten" in text
    assert "Bau-Runde 4 (Exit 1): kein Modell-Bericht enthalten" in text
    assert "Bau-Runde 1 (Exit 0): kein Modell-Bericht enthalten" not in text
    assert "Bau-Runde 3 (Exit 3): kein Modell-Bericht enthalten" not in text
    assert "### Hinweise zu Bau-Berichten" in text
    assert "welle.jsonl:1: Ausgabedatei fehlt:" in text and str(fehlt) in text
    assert "welle.jsonl:2: ausgabe=null" in text
    assert "Unlesbare Bau-Bericht-Zeile" in text and "welle.jsonl:3:" in text
    assert "PRUEFBLOCKADE" not in text  # A3 bleibt: ein Bericht ist vorhanden.


@pytest.mark.parametrize("gleicher_ordner", [False, True])
def test_nur_ausgaben_des_werkstuecks_und_seiner_quittungen(werk, tmp_path, monkeypatch,
                                                         gleicher_ordner):
    # Nachbar: test_ohne_zustand_kommen_bau_ausgaben_des_werkstuecks
    # prueft nur Werkstueck-Dateien, nicht die __file__-verankerte Bau-Ablage.
    import pruef_unterlagen
    steuer = werk if gleicher_ordner else tmp_path / "steuer"
    (steuer / "scripts").mkdir(parents=True)
    monkeypatch.setattr(pruef_unterlagen, "__file__",
                        str(steuer / "scripts" / "pruef_unterlagen.py"))
    monkeypatch.chdir(tmp_path)  # Quittungs-Pfade sind absolut, nie CWD-relativ.
    for root, inhalt in ((werk, "WERK-AUSGABE"), (steuer, "STEUER-AUSGABE")):
        runtime = root / "_runtime"
        runtime.mkdir(exist_ok=True)
        (runtime / "build_01_out.txt").write_text(inhalt, encoding="utf-8")
    quittungen = werk / "_runtime" / "bau_berichte"
    quittungen.mkdir()
    ausgabe = steuer / "_runtime" / "build_01_out.txt"
    (quittungen / "welle.jsonl").write_text(
        json.dumps({"erfolg": True, "ausgabe": str(ausgabe)}) + "\n" +
        json.dumps({"erfolg": True, "ausgabe": str(ausgabe)}) + "\n", encoding="utf-8")
    (steuer / "_runtime" / "build_fremd_out.txt").write_text("FREMDER_BERICHT", encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert ("FREMDER_BERICHT" in text) is gleicher_ordner
    assert text.count("STEUER-AUSGABE") == 1
    assert ("WERK-AUSGABE" in text) is not gleicher_ordner
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nZUSTANDSBERICHT")
    assert str(steuer / "_runtime" / "build_01_out.txt") in text
    assert "STEUER-AUSGABE" not in text


def test_quittungen_mit_ausgabe_werden_einzeln_geprueft(werk, tmp_path):
    # Nachbar test_bau_laeufe_ohne_ausgabe_werden_genannt zaehlt nur Altbestand.
    runtime = werk / "_runtime"
    quittungen = runtime / "bau_berichte"
    quittungen.mkdir(parents=True)
    vorhanden = runtime / "build_01_out.txt"
    vorhanden.write_text("# Grund: Bericht-Volltext (fixture)\nBERICHT", encoding="utf-8")
    (runtime / "build_02_out.txt").write_text("ALTBESTAND", encoding="utf-8")
    fehlt = tmp_path / "steuer" / "build_fehlt_out.txt"
    eintraege = [{"erfolg": True, "ausgabe": str(vorhanden)},
                {"erfolg": True, "ausgabe": str(fehlt)},
                {"erfolg": False, "ausgabe": None},
                {"erfolg": True}, {"erfolg": True}]
    (quittungen / "welle.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in eintraege), encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert "welle.jsonl:2" in text and str(fehlt) in text
    assert "welle.jsonl:3" in text and "ausgabe=null" in text
    assert "2 Bau-Läufe, davon 2 erfolgreich; 1 Bau-Ausgaben; Berichte fehlen" in text
    assert "welle.jsonl:1:" not in text


def test_gescheiterte_ausgabe_ersetzt_keinen_bericht(werk, tmp_path):
    # Nachbar test_ohne_zustand_kommen_bau_ausgaben_des_werkstuecks prueft nur Transport.
    commit(werk, {"tests/test_neu.py": "assert True\n"})
    runtime = werk / "_runtime"
    runtime.mkdir()
    p = runtime / "build_01_out.txt"
    p.write_text("# Grund: Adapter-Exit 1\nFEHLER_AUSGABE", encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert "FEHLER_AUSGABE" in text
    assert "PRUEFBLOCKADE" in text
    p.write_text("# build.py\n# Grund: Bericht-Volltext (fixture)\nBERICHT", encoding="utf-8")
    assert "PRUEFBLOCKADE" not in auftrag(werk, tmp_path)


@pytest.mark.parametrize("pfad,ist_test", [
    ("src/Button.test.tsx", True), ("backend/tests/api.py", True),
    ("pkg/test/api.go", True), ("src/__tests__/Button.ts", True),
    ("backend/spec/api.rb", True), ("src/test_api.py", True),
    ("src/api_test.go", True), ("src/api.spec.js", True),
    ("tests/fixture.json", False), ("spec/snapshot.txt", False),
    ("src/api.test.csv", False), ("src/normal.ts", False),
])
def test_testdateien_fremder_projekte_werden_erkannt(pfad, ist_test):
    # Die Auftragskette prueft der Nachbar ...test_diff_ueber_die_blockade.
    import pruef_unterlagen as pu
    assert pu._ist_testdatei(pfad) is ist_test


@pytest.mark.parametrize("test_art", ["neu", "geaendert", "geloescht", "kein", "testdaten"])
def test_ohne_bericht_entscheidet_der_test_diff_ueber_die_blockade(werk, tmp_path, test_art):
    # Fehler A3: fehlender Bericht blockiert selbst ohne betroffene Testfrage.
    if test_art in ("geaendert", "geloescht"):
        commit(werk, {"tests/test_alt.py": "assert True\n"})
        git(werk, "branch", "-f", "origin/main", "HEAD")
    if test_art == "geloescht":
        git(werk, "rm", "tests/test_alt.py")
    files = {"neu": {"tests/test_neu.py": "assert True\n"},
             "geaendert": {"tests/test_alt.py": "assert False\n"},
             "geloescht": {"scripts/neu.py": "assert True\n"},
             "kein": {"scripts/neu.py": "assert True\n"},
             "testdaten": {"tests/fixture.json": "{}\n"}}[test_art]
    commit(werk, files)
    text = auftrag(werk, tmp_path)
    assert ("PRUEFBLOCKADE: Bau-Bericht fehlt; Pflichtfeld nicht pruefbar." in text) == (test_art in ("neu", "geaendert"))
    assert str(werk / "_runtime") in text
    if test_art not in ("neu", "geaendert"):
        assert "Testfrage" in text and "entfällt" in text
    assert "Keine Rohdaten" in text


@pytest.mark.parametrize("aenderung", ["umbenannt", "rechte", "inhalt", "neu_leer"])
def test_reine_umbenennung_ist_kein_geaenderter_test(werk, tmp_path, aenderung):
    # Nachbar ...test_diff_ueber_die_blockade hat keine Umbenennung/Rechte.
    # Positivkontrollen: inhaltliche Umbenennung und leere Neuanlage zaehlen.
    commit(werk, {"tests/test_alt.py": "assert True\n" * 10})
    git(werk, "branch", "-f", "origin/main", "HEAD")
    if aenderung in ("umbenannt", "inhalt"):
        git(werk, "mv", "tests/test_alt.py", "tests/test_neu.py")
        if aenderung == "inhalt":
            (werk / "tests/test_neu.py").write_text("assert True\n" * 9 + "assert False\n", encoding="utf-8")
            git(werk, "add", ".")
    elif aenderung == "rechte":
        git(werk, "update-index", "--chmod=+x", "tests/test_alt.py")
    else:
        (werk / "tests/test_leer.py").write_text("", encoding="utf-8")
        git(werk, "add", ".")
    git(werk, "commit", "-m", "Testpfad oder Inhalt")
    text = auftrag(werk, tmp_path)
    hat_tests = aenderung in ("inhalt", "neu_leer")
    assert ("PRUEFBLOCKADE" in text) is hat_tests
    assert ("die Testfrage entfällt" in text) is (not hat_tests)
    if aenderung == "umbenannt":
        assert "R100" in git(werk, "diff", "--name-status", "origin/main...HEAD")
    elif aenderung == "rechte":
        assert "old mode 100644\nnew mode 100755" in text


def test_rohdaten_nur_als_verweis_code_bleibt_vollstaendig(werk, tmp_path):
    # Fehler A4/A5: Rohdaten ueberfluten Papier; falscher Ausschluss verschluckt Code.
    commit(werk, {"docs/alt.csv": "rename_inhalt\n", "docs/weg.log": "loesch_inhalt\n",
                  "scripts/wechsel.py": "wechsel_inhalt\n"})
    git(werk, "branch", "-f", "origin/main", "HEAD")
    git(werk, "mv", "docs/alt.csv", "docs/ä neu.csv")
    git(werk, "mv", "scripts/wechsel.py", "docs/wechsel.csv")
    git(werk, "rm", "docs/weg.log")
    files = {"docs/belege/mess.dat": "ROHDATEN_DAT\n", "docs/befunde/mess.json": "ROHDATEN_JSON\n",
             "docs/vorhaben/mess.txt": "ROHDATEN_TXT\n",
             "docs/worker/zeitplan.json": "KONFIG_ZEITPLAN\n",
             "docs/mess.json": "KONFIG_DOCS\n",
             "docs/bin.log": bytes([0, 1, 2]), "sonst/mess.tsv": "ROHDATEN_TSV\n",
             "scripts/daten.csv": "CODE_CSV\n", "tests/daten.log": "TEST_LOG\n",
             "config/daten.jsonl": "KONFIG_JSONL\n", ".github/daten.csv": "GITHUB_CSV\n",
             "docs/belege/code.py": "CODE_PY\n", "docs/belege/text.md": "MARKDOWN\n"}
    commit(werk, files)
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nBERICHT")
    verweise, diff = text.split("## Bau-Diff", 1)
    # V7: git -C <Werkstueck> diff ist der geforderte fertige Befehl, nicht 'git diff'.
    assert "Nur als Verweis" in verweise and "Ansehen: git -C" in verweise and " diff " in verweise
    for name in ("docs/ä neu.csv", "docs/weg.log", "docs/bin.log", "docs/befunde/mess.json", "docs/vorhaben/mess.txt"):
        assert name in verweise
    for roh in ("ROHDATEN_DAT", "ROHDATEN_JSON", "ROHDATEN_TXT", "ROHDATEN_TSV", "loesch_inhalt", "rename_inhalt"):
        assert roh not in diff
    for code in ("CODE_CSV", "TEST_LOG", "KONFIG_JSONL", "GITHUB_CSV", "CODE_PY", "MARKDOWN", "KONFIG_ZEITPLAN", "KONFIG_DOCS"):
        assert code in diff
    # V7: unveraenderte Renames haben im echten Git-Diff keinen Inhaltshunk.
    # Beide Rename-Zeilen belegen, dass der Code/Rohdaten-Wechsel NICHT entfiel.
    assert "rename from scripts/wechsel.py" in diff
    assert "rename to docs/wechsel.csv" in diff
    assert "Bau mit Umlauten" in verweise
    assert "Binaer" in verweise and "R100" in verweise and "Dateien" in verweise
    assert "7 Dateien" in verweise and "+4/-1" in verweise
    assert git(werk, "rev-parse", "--short", "HEAD").strip() in verweise
    # Nicht nur lesbar: fertige Befehle mit Leerzeichen/Umlaut wirklich ausfuehren.
    for zeile in verweise.splitlines():
        if zeile.startswith("  Ansehen: "):
            befehl = shlex.split(zeile.removeprefix("  Ansehen: "))
            assert befehl[:3] == ["git", "-C", str(werk)]
            assert git(werk, *befehl[3:]).startswith("diff --git ")


@pytest.mark.parametrize("fremde_kodierung", ["diff", "bau"])
def test_viele_rohdaten_und_fremde_kodierung_brechen_den_auftrag_nicht(
        werk, tmp_path, monkeypatch, fremde_kodierung):
    # A4: Nachbar test_rohdaten_nur_als_verweis_code_bleibt_vollstaendig
    # hat weder eine Windows-ueberlange Ausschlussliste noch fremde Kodierung.
    files = {f"docs/mess_{i:04d}_{'x' * 100}.csv": "NUR_ROHDATEN\n"
             for i in range(400)}
    ausschluesse = [":(top,exclude,literal)" + p for p in sorted(files)]
    assert len(subprocess.list2cmdline(
        ["git", "-C", str(werk), "diff", "--find-renames", "origin/main...HEAD",
         "--", ".", *ausschluesse])) > 32767
    code = "# CODE_ERHALTEN\v\f\x85\u2028\u2029\n".encode("utf-8")
    code += b"# " + (bytes([0xE4]) if fremde_kodierung == "diff" else b"a") + b"\n"
    files["scripts/code.py"] = code
    commit(werk, files)
    runtime = werk / "_runtime"
    runtime.mkdir()
    bericht = b"BAU_AUSGABE " + (bytes([0xE4]) if fremde_kodierung == "bau" else b"a")
    (runtime / "build_01_out.txt").write_bytes(bericht)
    diff_aufrufe = []

    def run(argv, **kwargs):
        if argv[0] == "git" and "diff" in argv:
            # OS-Grenze auch auf Nicht-Windows treiben, Git selbst bleibt echt.
            if len(subprocess.list2cmdline(argv)) > 32767:
                raise OSError("Windows-Befehlszeile ueber 32767 Zeichen")
            diff_aufrufe.append(argv)
        return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"},
                        creationflags=flags_verborgen(kwargs.get("creationflags", 0)))

    monkeypatch.setattr(subprocess, "run", run)
    text = auftrag(werk, tmp_path)
    verweise, rest = text.split("## Bau-Diff", 1)
    diff = rest.split("\n\n## Bau-Bericht", 1)[0].split("\n\n", 1)[1]
    assert "400 Dateien; +400/-0" in verweise
    assert all(p in verweise for p in files if p.endswith(".csv"))
    assert "NUR_ROHDATEN" not in diff
    assert "+# CODE_ERHALTEN\v\f\x85\u2028\u2029\n" in diff
    assert code.decode("utf-8", errors="replace").split("\n")[1] in diff
    assert bericht.decode("utf-8", errors="replace") in text
    assert len(diff_aufrufe) == 2  # Inventar und genau ein voller Patch.
    assert all("--" not in argv for argv in diff_aufrufe)


def test_wurzel_im_unterordner_laesst_nichts_weg(werk, tmp_path):
    # A5: Nachbar test_rohdaten_nur_als_verweis_code_bleibt_vollstaendig
    # arbeitet nur von der Repo-Wurzel und faengt den '-- .'-Verlust nicht.
    import pruef_unterlagen as pu
    commit(werk, {"innen/code.py": "INNEN_CODE\n",
                  "aussen/code.py": "AUSSEN_CODE\n",
                  "docs/ausserhalb.csv": "AUSSEN_ROHDATEN\n"})
    wurzel = werk / "innen"
    text = auftrag(wurzel, tmp_path, "--- Modell-Bericht (fixture) ---\nBERICHT")
    verweise, diff = text.split("## Bau-Diff", 1)
    assert "INNEN_CODE" in diff and "AUSSEN_CODE" in diff
    assert "AUSSEN_ROHDATEN" not in diff
    assert "1 Dateien; +1/-0" in verweise
    for zeile in verweise.split("\n"):
        if zeile.startswith("  Ansehen: "):
            befehl = shlex.split(zeile.removeprefix("  Ansehen: "))
            assert ":(top,literal)docs/ausserhalb.csv" in befehl
            assert "+AUSSEN_ROHDATEN" in git(wurzel, *befehl[3:])
    assert pu.diff_aufteilen(wurzel)[1] == git(
        werk, "diff", "--find-renames", "origin/main...HEAD", "--",
        "innen/code.py", "aussen/code.py")


def test_typwechsel_einer_datei_bleibt_vollstaendig_im_auftrag(werk, tmp_path):
    # A4: Der Rohdaten-Nachbar prueft Renames, nicht zwei Patch-Abschnitte
    # fuer einen einzigen Typwechsel. Index-Eintrag braucht keine Symlink-Rechte.
    import pruef_unterlagen as pu
    pfad = "scripts/wechsel.py"
    commit(werk, {pfad: "ALTER_CODE\n", "scripts/nachbar.py": "ALT\n"})
    git(werk, "branch", "-f", "origin/main", "HEAD")
    blob = git(werk, "rev-parse", f"HEAD:{pfad}").strip()
    commit(werk, {"scripts/nachbar.py": "NEUER_NACHBAR\n"})
    git(werk, "update-index", "--cacheinfo", f"120000,{blob},{pfad}")
    git(werk, "commit", "-m", "Typwechsel im Kopf")
    patch = git(werk, "diff", "--find-renames", "origin/main...HEAD")
    assert patch.count(f"diff --git a/{pfad} b/{pfad}\n") == 2
    verweise, diff, inventar = pu.diff_aufteilen(werk)
    assert sum(a.art == "T" and a.nachher == pfad for a in inventar) == 1
    assert "Keine Rohdaten" in verweise
    assert diff == patch
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nBERICHT")
    assert patch in text
    assert "NEUER_NACHBAR" in text


def test_auftrag_nennt_bericht_als_moeglichen_auszug(werk, tmp_path):
    # A5: Nachbar test_fk2_s21_auftrag_benennt_auszug_und_volltext prueft
    # 'Auszug' irgendwo, nicht die falsche Zusicherung in Bericht-Fundort.
    text = auftrag(werk, tmp_path, "--- Modell-Bericht (fixture) ---\nANZEIGE_AUSZUG\nVolltext: _runtime/voll.txt")
    fundort = next(z for z in text.split("\n") if z.startswith("Bericht-Fundort:"))
    assert "build-Anzeige, ggf. Auszug" in fundort
    assert "Volltext:" in fundort
    assert "vollstaendiger Bau-Bericht im folgenden Block" not in text
    assert "ANZEIGE_AUSZUG\nVolltext: _runtime/voll.txt" in text


@pytest.mark.parametrize("ablage", ["vorhanden", "fehlt", "unlesbar", "falscher_name"])
def test_gekappter_zustandsbericht_bringt_seinen_volltext_mit(
        werk, tmp_path, capsys, ablage):
    # Nachbar test_auftrag_nennt_bericht_als_moeglichen_auszug prueft nur den Verweis.
    # Hier muss der echte build-Anzeigepfad den ungekappten Inhalt transportieren.
    import build
    voll = "A" * (build.BERICHT_MAX_ZEICHEN + 1) + "ENDE_DES_VOLLTEXTS"
    # Neues Sicherheitsziel: auch echte Kappungs-Verweise muessen im Runtime liegen.
    runtime = werk / "_runtime"
    runtime.mkdir()
    ziel = runtime / ("fremd.txt" if ablage == "falscher_name" else "build_TEST_out.txt")
    if ablage in ("vorhanden", "falscher_name"):
        ziel.write_text("# Grund: Bericht-Volltext (fixture)\n" + voll, encoding="utf-8")
    elif ablage == "unlesbar":
        ziel.mkdir()
    build._zeige_bericht(voll, "fixture", volltext_pfad=ziel)
    anzeige = capsys.readouterr().err
    assert "ENDE_DES_VOLLTEXTS" not in anzeige
    # Chronik kann denselben Pfad mehrfach nennen; jede Datei nur einmal lesen/einbetten.
    text = auftrag(werk, tmp_path, anzeige + anzeige)
    if ablage == "vorhanden":
        assert text.count(voll) == 1
        assert f"### {ziel.name}" in text
        assert text.index(voll) > text.index(anzeige)
        assert "PRUEFBLOCKADE" not in text
    elif ablage == "falscher_name":
        assert "ENDE_DES_VOLLTEXTS" not in text
        assert "Volltext-Pfad nicht zugelassen" in text
    else:
        assert "Bau-Volltext nicht lesbar" in text
        assert str(ziel) in text


@pytest.mark.parametrize("mit_tests", [False, True])
@pytest.mark.parametrize("ausgabe", ["keine", "prozess", "bericht"])
def test_reine_prozessausgabe_im_zustand_ist_kein_bericht(
        werk, tmp_path, mit_tests, ausgabe):
    # Nachbar test_gescheiterte_ausgabe_ersetzt_keinen_bericht hat keinen Zustand.
    if mit_tests:
        commit(werk, {"tests/test_neu.py": "assert True\n"})
    if ausgabe != "keine":
        runtime = werk / "_runtime"
        runtime.mkdir()
        grund = "Bericht-Volltext (fixture)" if ausgabe == "bericht" else "Adapter-Exit 1"
        (runtime / "build_TEST_out.txt").write_text(
            f"# Grund: {grund}\nWERK_AUSGABE", encoding="utf-8")
    zustand = "[BUILD] Status\nFEHLER: Prozess gescheitert\n  | --- Modell-Bericht (unecht)"
    text = auftrag(werk, tmp_path, zustand)
    assert zustand in text
    assert ("WERK_AUSGABE" in text) is (ausgabe != "keine")
    fehlt = ausgabe != "bericht"
    assert ("PRUEFBLOCKADE" in text) is (fehlt and mit_tests)
    assert ("die Testfrage entfällt" in text) is (fehlt and not mit_tests)


@pytest.mark.parametrize("marke", ["--- Modell-Bericht (fixture) ---", "BAUER-MELDUNG (Exit 3): leer"])
def test_echte_zustandsmarken_lassen_weitere_ausgaben_als_pfadliste(
        werk, tmp_path, marke):
    # Nachbar Prozessausgabe: hier die beiden echten build.py-Rahmen statt Inhalt.
    commit(werk, {"tests/test_neu.py": "assert True\n"})
    runtime = werk / "_runtime"
    runtime.mkdir()
    (runtime / "build_TEST_out.txt").write_text("NUR_PFAD_KEIN_INHALT", encoding="utf-8")
    text = auftrag(werk, tmp_path, "Status\n" + marke + "\nBERICHT")
    assert "PRUEFBLOCKADE" not in text
    assert "build_TEST_out.txt" in text
    assert "NUR_PFAD_KEIN_INHALT" not in text


@pytest.mark.parametrize("zielart", ["fremder_ordner", "falscher_name", "netz", "netz_slash",
                                      "netz_gemischt", "netz_gemischt_umgekehrt", "link"])
def test_nur_erlaubte_ausgabedateien_werden_gelesen(tmp_path, monkeypatch, zielart):
    import pruef_unterlagen as pu
    runtime = tmp_path / "_runtime"
    runtime.mkdir()
    fremd = tmp_path / "build_fremd_out.txt"
    ziel = {"fremder_ordner": fremd, "falscher_name": runtime / "privat.txt",
            "netz": r"\\server\share\build_x_out.txt",
            "netz_slash": "//server/share/build_x_out.txt",
            "netz_gemischt": r"/\server/share/build_x_out.txt",
            "netz_gemischt_umgekehrt": r"\/server/share/build_x_out.txt",
            "link": runtime / "build_link_out.txt"}[zielart]
    echt_resolve = Path.resolve

    def resolve(p, *a, **k):
        assert not PureWindowsPath(p).drive.startswith("\\\\"), "Netzpfad wurde aufgeloest"
        return fremd if zielart == "link" and p == ziel else echt_resolve(p, *a, **k)

    monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(ValueError, match="nicht zugelassen"):
        pu._erlaubte_ausgabe(ziel, tmp_path, {runtime})
    assert pu._erlaubte_ausgabe(runtime / "build_ok_out.txt", tmp_path, {runtime}) == runtime / "build_ok_out.txt"


@pytest.mark.parametrize("quelle", ["quittung", "volltext", "modelltext"])
def test_ausgabepfad_schutz_im_auftrag(werk, tmp_path, monkeypatch, quelle):
    # Tabellen oben pruefen alle Pfadarten; hier bleibt jeder Transport echt.
    zielart = "netz_gemischt"
    # Nachbar: test_nur_ausgaben_des_werkstuecks_und_seiner_quittungen
    # prueft Transport, nicht das Ablehnen fremder Inhalte vor Dateizugriff.
    runtime = werk / "_runtime"
    quittungen = runtime / "bau_berichte"
    quittungen.mkdir(parents=True)
    fremd = tmp_path / "build_fremd_out.txt"
    fremd.write_text("FREMDER_INHALT", encoding="utf-8")
    ziel = {"fremder_ordner": fremd, "falscher_name": runtime / "privat.txt",
            "netz": r"\\server\share\build_x_out.txt",
            "netz_slash": "//server/share/build_x_out.txt",
            "netz_gemischt": r"/\server/share/build_x_out.txt",
            "netz_gemischt_umgekehrt": r"\/server/share/build_x_out.txt",
            "link": runtime / "build_link_out.txt"}[zielart]
    if zielart == "falscher_name":
        ziel.write_text("FREMDER_INHALT", encoding="utf-8")
    echt_resolve = Path.resolve
    echt_read = Path.read_text

    def resolve(p, *a, **k):
        assert not PureWindowsPath(p).drive.startswith("\\\\"), "Netzpfad wurde aufgeloest"
        # Dateisystemgrenze: Windows erlaubt Symlinks nicht auf jedem Konto.
        if zielart == "link" and p == ziel:
            return fremd
        return echt_resolve(p, *a, **k)

    def read(p, *a, **k):
        assert p not in (fremd, runtime / "privat.txt"), "Fremde Datei gelesen"
        return echt_read(p, *a, **k)

    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(Path, "read_text", read)
    zeile = f"  …[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {ziel}]"
    if quelle == "quittung":
        (quittungen / "welle.jsonl").write_text(
            json.dumps({"erfolg": True, "ausgabe": str(ziel)}) + "\n", encoding="utf-8")
        bericht = ""
    else:
        bericht = ("  | " if quelle == "modelltext" else "") + zeile
    text = auftrag(werk, tmp_path, bericht)
    assert "FREMDER_INHALT" not in text
    if quelle != "modelltext":
        assert "nicht zugelassen" in text


def test_unterordner_wurzel_findet_die_berichte(werk, tmp_path):
    # Nachbar test_wurzel_im_unterordner_laesst_nichts_weg prueft nur den Diff.
    commit(werk, {"innen/test_neu.py": "assert True\n"})
    runtime = werk / "_runtime"
    runtime.mkdir()
    (runtime / "build_TEST_out.txt").write_text(
        "# Grund: Bericht-Volltext (fixture)\nBAU_BERICHT", encoding="utf-8")
    text = auftrag(werk / "innen", tmp_path)
    assert "BAU_BERICHT" in text
    assert "PRUEFBLOCKADE" not in text


@pytest.mark.parametrize("rolle", [None, "bauer", "planer", "test-schreiber"])
@pytest.mark.parametrize("art", ["bericht", "meldung", "rohausgabe"])
@pytest.mark.parametrize("transport", ["zustand", "datei"])
def test_nur_bauer_berichte_zaehlen_als_bau_bericht(
        tmp_path, capsys, monkeypatch, rolle, art, transport):
    # Nachbarn: test_gescheiterte_ausgabe_ersetzt_keinen_bericht und
    # test_echte_zustandsmarken_lassen_weitere_ausgaben_als_pfadliste:
    # nur hier gleiche Semantik fuer Rollen, Rohausgabe und Bauer-Meldung.
    import build
    import pruef_unterlagen as pu
    werk = tmp_path
    runtime = werk / "_runtime"
    runtime.mkdir()
    ziel = runtime / "build_TEST_out.txt"
    monkeypatch.setattr(build, "_rohausgabe_pfad", lambda stempel=None: ziel)
    grund = {"bericht": "Bericht-Volltext (fixture)",
             "meldung": "Bauer-Meldung ohne Dateien",
             "rohausgabe": "Envelope nicht verwertbar: fehlt"}[art]
    if transport == "zustand":
        args = SimpleNamespace(cli="fixture", model="fixture", timeout=0,
                               effort=None, rolle=None)
        if rolle is not None:
            args.lauf_rolle = rolle
        if art == "meldung":
            # Echt erzeugte Bauer-Meldung einschliesslich Rollenangabe.
            roh = "<<<KS_BUILD_BEGIN>>>" + json.dumps({
                "files": [], "meldung_art": "leer",
                "bericht": "Rohausgabe ohne verwertbaren Umschlag; lauf_rolle=planer\r--- Modell-Bericht (unecht) ---\r\nFEHLER: Modelltext"}) + "<<<KS_BUILD_END>>>"
            monkeypatch.setattr(build, "run_adapter", lambda *a, **k: {
                "adapter_exit": 0, "raw_output": roh, "returncode": 0})
            args.out_dir = str(werk)
            build._cmd_build_inner(args, "auftrag", werk, None, None, None)
            ziel.unlink(missing_ok=True)
        else:
            quelle = "Rohausgabe ohne verwertbaren Umschlag" if art == "rohausgabe" else "fixture"
            build._zeige_bericht("BERICHT", quelle, args=args)
        bericht = capsys.readouterr().err
        assert "\r" not in bericht
        if art == "meldung":
            assert "\n  | --- Modell-Bericht (unecht) ---\n  | FEHLER: Modelltext" in bericht
    else:
        # Altbestand ohne Rolle bleibt Bauer; neue Dateien ueber echten Schreiber.
        if rolle is None:
            ziel.write_text(f"# Grund: {grund}\nBERICHT", encoding="utf-8")
        else:
            assert build.sichere_rohausgabe("BERICHT", grund, lauf_rolle=rolle) == ziel
            assert f"# Lauf-Rolle: {rolle}\n" in ziel.read_text(encoding="utf-8")
        bericht = ""
    if transport == "zustand":
        erkannt = pu.ist_bau_bericht(bericht, zustand=True)
    else:
        erkannt = pu.ist_bau_bericht(ziel.read_text(encoding="utf-8"),
                                    lauf_rolle=rolle if rolle is not None else "bauer")
    assert erkannt is (rolle in (None, "bauer") and art != "rohausgabe")


@pytest.mark.parametrize("rolle", [None, "bauer", "planer", "test-schreiber"])
@pytest.mark.parametrize("transport", ["zustand", "datei", "quittung"])
def test_bericht_rolle_im_auftrag(werk_mit_test, tmp_path, monkeypatch, rolle, transport):
    # Tabelle oben prueft alle Rahmen; hier prueft jeder Transport die Blockade.
    import build
    import pruef_unterlagen as pu
    runtime = tmp_path / "_runtime"
    runtime.mkdir()
    # Git-Repo bleibt unveraendert; die Ausgaben liegen je Fall getrennt.
    monkeypatch.setattr(pu, "runtime_pfad", lambda root: runtime)
    monkeypatch.setattr(build.wurzeln, "runtime_pfad", lambda root, *teile: runtime.joinpath(*teile))
    datei = runtime / "build_TEST_out.txt"
    bericht = ""
    if transport == "zustand":
        rollenmarke = f"; lauf_rolle={rolle}" if rolle is not None else ""
        bericht = f"--- Modell-Bericht (fixture{rollenmarke}) ---\nBERICHT"
    else:
        rollenmarke = f"# Lauf-Rolle: {rolle}\n" if rolle is not None else ""
        datei.write_text(rollenmarke + "# Grund: Bericht-Volltext (fixture)\nBERICHT", encoding="utf-8")
        if transport == "quittung":
            args = SimpleNamespace(out_dir=str(werk_mit_test), welle_id="TEST", set_id="TEST",
                                   _bericht_pfade=[], _bericht_quittung=True, _bericht_ausgabe=datei)
            if rolle is not None:
                args.lauf_rolle = rolle
            build._schreibe_bau_bericht(args, 3)
            quittung = json.loads((runtime / "bau_berichte" / "TEST.jsonl").read_text(encoding="utf-8"))
            assert quittung["lauf_rolle"] == (rolle if rolle is not None else "bauer")
    text = auftrag(werk_mit_test, tmp_path, bericht)
    assert ("PRUEFBLOCKADE" not in text) is (rolle in (None, "bauer"))


def test_commit_kodierung_und_strenger_pfadfehler(werk, tmp_path, monkeypatch, capsys):
    # Nachbar test_viele_rohdaten_und_fremde_kodierung_brechen_den_auftrag_nicht:
    # nur Diff/Bau-Inhalt; hier Log-Kodierung und strenge Inventar-Grenze.
    import pruef_unterlagen as pu
    commit(werk, {"scripts/code.py": "CODE\n"})
    git(werk, "commit", "--allow-empty", "-m", "Prüfer")
    git(werk, "config", "i18n.logOutputEncoding", "ISO-8859-1")
    assert "Pr\ufffdfer" in auftrag(werk, tmp_path)
    git(werk, "config", "core.quotePath", "false")
    with pytest.raises(RuntimeError, match="UTF-8"):
        pu._git(werk, "log", "--format=%s")
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")

    def run(argv, **kwargs):
        if "--raw" in argv:
            # OS-Grenze: ungueltige Pfad-Bytes, kein Leser-Thread im Kindprozess.
            if kwargs.get("text"):
                raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "Pfad")
            return subprocess.CompletedProcess(argv, 0, b"\xff", b"")
        return echt_run(argv, **{k: v for k, v in kwargs.items() if k != "creationflags"},
                        creationflags=flags_verborgen(kwargs.get("creationflags", 0)))

    monkeypatch.setattr(subprocess, "run", run)
    assert pu.main(["--prompt-file", str(prompt), "--wurzel", str(werk),
                    "--out", str(tmp_path / "out.md")]) == 1
    err = capsys.readouterr().err
    assert "UTF-8" in err and "Traceback" not in err


@pytest.mark.parametrize("hand", [False, True])
def test_relative_wurzel_wird_absolut(werk, tmp_path, monkeypatch, hand):
    # Nachbar test_wurzel_im_unterordner_laesst_nichts_weg hat absolute Pfade.
    import pruef_unterlagen as pu
    commit(werk, {"docs/daten.csv": "DATEN\n"})
    monkeypatch.chdir(werk)
    if hand:
        prompt = tmp_path / "prompt.md"
        prompt.write_text("PRUEFTEXT", encoding="utf-8")
        out = tmp_path / "out.md"
        assert pu.main(["--prompt-file", str(prompt), "--wurzel", ".", "--out", str(out)]) == 0
        text = out.read_text(encoding="utf-8")
    else:
        text = auftrag(".", tmp_path)
    assert f"Werkstueck: {werk}" in text
    for zeile in text.splitlines():
        if zeile.startswith("  Ansehen: "):
            assert shlex.split(zeile.removeprefix("  Ansehen: "))[2] == str(werk)


@pytest.fixture(scope="module")
def git_einstellungen_werk(tmp_path_factory, basis_werk):
    import pruef_unterlagen as pu
    werk = tmp_path_factory.mktemp("git_einstellungen") / "werk"
    shutil.copytree(basis_werk, werk)
    commit(werk, {"innen/a.py": "ALT\n", "aussen/z.py": "AUSSEN\n"})
    # Ein echter Gitlink-Wechsel treibt diff.submodule=log, ohne Fremd-Repo/Netz.
    alt = git(werk, "rev-parse", "HEAD").strip()
    git(werk, "update-index", "--add", "--cacheinfo", f"160000,{alt},modul")
    git(werk, "commit", "-m", "Gitlink im Index")
    git(werk, "branch", "-f", "origin/main", "HEAD")
    neu = git(werk, "rev-parse", "HEAD").strip()
    git(werk, "mv", "innen/a.py", "innen/b.py")
    commit(werk, {"aussen/z.py": "NEU\n"})
    git(werk, "update-index", "--add", "--cacheinfo", f"160000,{neu},modul")
    git(werk, "commit", "-m", "Gitlink geaendert")
    erwartet = pu.diff_aufteilen(werk / "innen")
    assert "Subproject commit" in erwartet[1]
    return werk, erwartet


@pytest.mark.parametrize("einstellung", [
    ("color.ui", "always"), ("diff.external", "nicht-vorhandener-differ"),
    ("diff.orderFile", "FEHLENDE_ORDER_DATEI"), ("diff.renames", "copies"),
    ("diff.relative", "true"), ("diff.submodule", "log"),
    ("diff.mnemonicPrefix", "true"),
])
def test_eigene_git_einstellungen_brechen_den_auftrag_nicht(git_einstellungen_werk, einstellung):
    # Gemeinsamer unveraenderter Git-Verlauf; jede Konfiguration wird zurueckgebaut.
    import pruef_unterlagen as pu
    werk, erwartet = git_einstellungen_werk
    try:
        git(werk, "config", *einstellung)
        assert pu.diff_aufteilen(werk / "innen") == erwartet
    finally:
        git(werk, "config", "--unset", einstellung[0])


def test_textconv_wird_nicht_ausgefuehrt(werk, tmp_path):
    # Nachbar Git-Einstellungen testet keinen per .gitattributes gewaehlten Treiber.
    import pruef_unterlagen as pu
    commit(werk, {".gitattributes": "*.py diff=fixture\n", "code.py": "ALT\n"})
    git(werk, "branch", "-f", "origin/main", "HEAD")
    commit(werk, {"code.py": "NEU\n"})
    git(werk, "config", "diff.fixture.textconv", "nicht-vorhandener-konverter")
    assert "+NEU" in pu.diff_aufteilen(werk)[1]


def test_handbefehl_schreibt_denselben_auftrag(werk, tmp_path):
    # Fehler A6: Hand-Weg baut andere Unterlagen als Graph.
    import pruef_unterlagen as pu
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    out = tmp_path / "out.md"
    assert pu.main(["--prompt-file", str(prompt), "--wurzel", str(werk), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == auftrag(werk, tmp_path)


def test_audit_ohne_bericht_block_meldet_hinweis_und_laeuft(werk, tmp_path, monkeypatch, capsys):
    # Fehler A6: Hand-Audit startet still mit fehlenden Unterlagen.
    import gegencheck as gc
    import audit_code_review
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    args = SimpleNamespace(pruef_art="audit", prompt_file=str(prompt), audit_workspace_root=str(werk))
    monkeypatch.setattr(gc, "_audit_pflichtangaben", lambda args: ("anthropic", 5815, [], None))
    aufrufe = []
    monkeypatch.setattr(audit_code_review, "AuditLauf", lambda *a, **k: aufrufe.append(a) or "LAUF")
    assert gc._audit_start(args, "lauf", [("opencode", "openai/gpt-6.1-sol")]) == "LAUF"
    assert len(aufrufe) == 1
    err = capsys.readouterr().err
    assert "Hinweis" in err
    assert shlex.quote(str(Path(gc.__file__).resolve().with_name("pruef_unterlagen.py"))) + " --prompt-file" in err
    assert "--wurzel" in err and "--out" in err
    prompt.write_text("## Bau-Bericht\nVOLLSTAENDIG", encoding="utf-8")
    gc._audit_start(args, "lauf", [("opencode", "openai/gpt-6.1-sol")])
    assert "pruef_unterlagen.py" not in capsys.readouterr().err
