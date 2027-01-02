import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import pytest

from scripts import langstack_bau

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess.run); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Kennungs-Werte und Texte anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)


REPO = Path(__file__).resolve().parents[1]
BUILD_BENCH = REPO / "scripts" / "bench" / "build" / "build_bench.py"


class FakeClient:
    """Attrappe der Langfuse-Anbindung -- kein Netz, keine Zugangsdaten.

    Bildet das im Bau gemessene Verhalten nach: `create_dataset` und
    `create_dataset_item` sind Upserts (gleicher Name bzw. gleiche ID
    ueberschreibt), `get_dataset(...).items` liefert die Items und
    `run_experiment` ruft Task und Bewerter mit SCHLUESSELWORT-Argumenten --
    genau wie das SDK.
    """

    def __init__(self):
        self.datensaetze = {}
        self.items = {}
        self.ausfall = set()
        self.auftraege = []

    def create_dataset(self, *, name, description=None):
        return self.datensaetze.setdefault(name, {"name": name, "description": description})

    def create_dataset_item(self, *, dataset_name, id, input=None,  # noqa: A002
                            expected_output=None, metadata=None):
        self.items.setdefault(dataset_name, {})[id] = types.SimpleNamespace(
            id=id, input=input, expected_output=expected_output, metadata=metadata)
        return self.items[dataset_name][id]

    def get_dataset(self, name):
        return FakeDataset(self, name)


class FakeDataset:
    def __init__(self, client, name):
        self._client = client
        self.name = name
        self.items = list(client.items.get(name, {}).values())

    def run_experiment(self, *, name, description=None, task, evaluators=(),
                       max_concurrency=50, metadata=None, **kwargs):
        ergebnisse = []
        for item in self.items:
            if item.id in self._client.ausfall:
                continue
            try:
                output = task(item=item)
            except Exception:
                continue
            noten = []
            for bewerter in evaluators:
                note = bewerter(input=item.input, output=output,
                                expected_output=item.expected_output,
                                metadata=item.metadata)
                if note is not None:
                    noten.append(note)
            ergebnisse.append(types.SimpleNamespace(
                item=item, output=output, evaluations=noten))
        self._client.auftraege.append({
            "name": name,
            "description": description,
            "max_concurrency": max_concurrency,
            "metadata": metadata,
            "evaluators": list(evaluators),
            "ergebnisse": ergebnisse,
        })
        return types.SimpleNamespace(name=name, run_name=name, item_results=ergebnisse)


def _fuellet_client(fake):
    """Alle sechs Datensatz-Items, wie `datensatz` sie ablegt."""
    for eintrag in langstack_bau.datensatz_bauplan():
        task = eintrag["inputs"]["task"]
        fake.create_dataset_item(
            dataset_name=langstack_bau.DATENSATZ_NAME,
            id=langstack_bau.item_id(task),
            input=eintrag["inputs"],
            expected_output=eintrag["outputs"],
            metadata=eintrag["metadata"],
        )
    return fake


def _note_fuer(task, code, referenz="dummy"):
    return langstack_bau.code_bewerter(
        input=None,
        output={"task": task, "code": code},
        expected_output={"referenz_code": referenz},
        metadata=None,
    )


def _comment_text(result):
    return result.comment


def _punkte(task, code):
    ergebnis = langstack_bau._punkte_aus_ergebnis({"task": task, "code": code})
    # SYS-TESTGATE-01 T0c/B3 (b) — Anzeige zur Wurzel-Reparatur unten:
    # reisst trotz der Test-Frist die Zeitgrenze, ist das KEIN Inhalts-Fehler.
    # Ohne diese Zeile meldet der Weg still `bestanden: 0`, und der Test liest
    # eine abgelaufene Uhr als kaputten Code (gemessen 2026-09-05: `assert 0 == 15`).
    # ENG auf `zeitgrenze` gebunden: ein Riegel auf jeden Nicht-`ok`-Grund braeche
    # `test_faelschung_ergebnis_vorbelegt` und `test_kennung_falsch_wird_verworfen`,
    # die `grund == "kein_ergebnis"` absichtlich zusichern.
    if ergebnis.get("grund") == "zeitgrenze":
        raise AssertionError(
            "Bewerter-Unterprozess hat die Test-Frist von %s s gerissen (task=%s). "
            "Das ist kein Inhalts-Fehler des Kandidaten-Codes, sondern ein echter "
            "Haenger — die Frist liegt ~35x ueber der gemessenen Worst-Case-Laufzeit "
            "unter Last." % (TEST_ZEITGRENZE_S, task))
    return ergebnis


def _score(task, code):
    return _note_fuer(task, code).value


def _ref1_code():
    return (REPO / "scripts" / "bench" / "build" / "_ref1.py").read_text(encoding="utf-8")


def _ref_code(nummer):
    return (REPO / "scripts" / "bench" / "build" / ("_ref%d.py" % nummer)).read_text(encoding="utf-8")


def _ref5_code():
    return (REPO / "scripts" / "bench" / "build" / "_ref5.py").read_text(encoding="utf-8")


# --- SYS-TESTGATE-01 T0c/B3 (a) — Wurzel: dem Test die Wanduhr nehmen ------
#
# Wert: 300 s.
# Quelle: ~35x die gemessene Worst-Case-Laufzeit von
#   `langstack_bau._punkte_aus_ergebnis` unter Last (8,58 s; 48 Brenn-Prozesse
#   auf 24 Kernen, selbst gemessen 2026-09-05) und ~330x die
#   Ruhe-Laufzeit (0,9 s).
# Konsequenz: endlich statt `None`, weil es im Repo kein `pytest-timeout` gibt
#   (Modul nicht installiert, `pytest.ini` ohne Zeitgrenze) — ein `None` hinge
#   bei einem echten Defekt unbegrenzt. Reisst ein Lauf die 300 s, ist das kein
#   Last-Effekt mehr, sondern ein echter Haenger; `_punkte` oben meldet ihn dann
#   namentlich.
TEST_ZEITGRENZE_S = 300


@pytest.fixture(autouse=True)
def _eigene_test_zeitgrenze(monkeypatch):
    """Die Tests dieser Datei erben die Bench-Frist nicht mehr.

    `langstack_bau.BEWERTER_ZEITGRENZE_S` (20 s, Quelle `JUDGE_T = 20` in
    `scripts/bench/build/build_bench.py`) schuetzt laut eigenem Kommentar gegen
    HAENGENDEN KANDIDATEN-CODE eines Modells. Die Eingabe der Punkte-Tests ist
    dagegen repo-eigener Referenz-Code, der beweisbar in unter einer Sekunde
    terminiert — unter Parallel-Last streckt sich der Aufruf aber um Faktor 7-9,
    und dann urteilt die Wanduhr statt der Testlogik (gemessen 2026-09-05:
    `assert 0 == 15` in zwei von vier Vollläufen).

    Modul-`autouse` statt Einzel-Marken, weil JEDER Punkte-Test dieser Datei
    durch denselben Unterprozess laeuft (`scripts/langstack_bau.py:761-775`) —
    die Klasse, nicht der Name. Der Produktivwert bleibt unangetastet: gesetzt
    wird nur das Modul-Attribut fuer die Dauer eines Tests.

    Nicht beruehrt wird `test_zeitgrenze_gibt_null_punkte_mit_grund`: dieser
    Test faelscht `subprocess.run` selbst und prueft damit das VERHALTEN des
    Zeitgrenzen-Zweigs, nicht den Wert der Konstanten.
    """
    monkeypatch.setattr(langstack_bau, "BEWERTER_ZEITGRENZE_S", TEST_ZEITGRENZE_S)


def test_gegenprobe_u2_ohne_test_frist_urteilt_die_uhr():
    """SYS-TESTGATE-01 T0c/B1, Haelfte OHNE Reparatur.

    Die Auslöse-Bedingung gezielt hergestellt: der Punkte-Weg bekommt eine
    Frist unterhalb der gemessenen Laufzeit. Erbt ein Test diese Frist — der
    Zustand vor dieser Welle —, meldet er `bestanden: 0` und der Testkoerper
    liest eine abgelaufene Uhr als kaputten Code. Aufgerufen wird bewusst
    `_punkte_aus_ergebnis` direkt, weil der Helfer `_punkte` diesen Zustand
    seit B3 (b) laut meldet statt still weiterzureichen."""
    langstack_bau.BEWERTER_ZEITGRENZE_S = 0.01
    try:
        ergebnis = langstack_bau._punkte_aus_ergebnis(
            {"task": "task5", "code": _ref5_code()})
    finally:
        # Die autouse-Vorrichtung setzt bei jedem Test neu; hier trotzdem
        # aufraeumen, damit der Modulzustand ausserhalb eines Tests stimmt.
        langstack_bau.BEWERTER_ZEITGRENZE_S = TEST_ZEITGRENZE_S
    assert ergebnis["bestanden"] == 0
    assert ergebnis["grund"] == "zeitgrenze"


def test_gegenprobe_u2_mit_test_frist_bleibt_volle_punktzahl(tmp_path):
    """SYS-TESTGATE-01 T0c/B1, Haelfte MIT Reparatur.

    Dieselbe Auslöse-Bedingung, aber von AUSSEN gesetzt: ein Startup-Plugin
    setzt `BEWERTER_ZEITGRENZE_S` auf 0.1, BEVOR irgendein Test laeuft — genau
    so wirkt die Maschinenlast im echten Volllauf, die Frist steht fest, bevor
    der Test beginnt. Die autouse-Vorrichtung ueberschreibt sie, der Punkte-Test
    bleibt gruen. Ein Unterprozess ist dafuer noetig: eine Zuweisung IM
    Testkoerper liefe NACH der Vorrichtung und wuerde die Reparatur
    ueberschreiben, statt sie zu pruefen."""
    plugin = tmp_path / "ks_t0c_kurze_frist.py"
    plugin.write_text(
        "from scripts import langstack_bau\n"
        "langstack_bau.BEWERTER_ZEITGRENZE_S = 0.01\n",
        encoding="utf-8")
    umgebung = dict(os.environ)
    umgebung["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(tmp_path), umgebung.get("PYTHONPATH", "")) if p)
    cp = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "ks_t0c_kurze_frist",
         "tests/test_langstack_bau.py"
         "::test_musterloesung_task5_bekommt_trotz_schutz_volle_punktzahl"],
        cwd=str(REPO), env=umgebung, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=TEST_ZEITGRENZE_S)
    assert cp.returncode == 0, (
        "Mit der Test-Frist muss der Punkte-Test auch dann gruen bleiben, wenn "
        "die Produktions-Konstante auf 0.1 s steht:\n" + cp.stdout + cp.stderr)


def test_datensatz_bauplan_hat_sechs_vollstaendige_beispiele():
    bauplan = langstack_bau.datensatz_bauplan()
    assert len(bauplan) == 6
    for beispiel in bauplan:
        assert beispiel["inputs"]["task"]
        assert beispiel["inputs"]["aufgabe"]
        assert beispiel["inputs"]["funktion"]
        assert beispiel["outputs"]["referenz_code"]


def test_anker_sind_task_kennungen_ohne_zeilennummer():
    for beispiel in langstack_bau.datensatz_bauplan():
        anker = beispiel["metadata"]["anker"]
        assert beispiel["inputs"]["task"] == anker
        assert re.search(r":\d+$", anker) is None


def test_jeder_aufgabentext_steht_wirklich_in_build_bench_py():
    quelle = BUILD_BENCH.read_text(encoding="utf-8")
    baum = ast.parse(quelle, filename=str(BUILD_BENCH))
    spec = None
    for knoten in baum.body:
        if not isinstance(knoten, ast.Assign):
            continue
        for ziel in knoten.targets:
            if isinstance(ziel, ast.Name) and ziel.id == "SPEC":
                spec = ast.literal_eval(knoten.value)
                break
        if spec is not None:
            break
    assert spec is not None
    for beispiel in langstack_bau.datensatz_bauplan():
        assert beispiel["inputs"]["aufgabe"] == spec[beispiel["inputs"]["task"]]


def test_jede_referenz_enthaelt_die_zielfunktion():
    for beispiel in langstack_bau.datensatz_bauplan():
        funktion = beispiel["inputs"]["funktion"]
        code = beispiel["outputs"]["referenz_code"]
        assert ("def %s" % funktion) in code


def test_bewerter_gibt_der_referenz_von_task1_volle_punktzahl():
    result = _note_fuer("task1", _ref1_code())
    assert result.name == langstack_bau.BEWERTER_SCHLUESSEL
    assert result.value == 1.0
    assert "grund=ok" in _comment_text(result)


def test_bewerter_gibt_der_referenz_von_task5_volle_punktzahl():
    result = _note_fuer("task5", _ref5_code())
    assert result.name == langstack_bau.BEWERTER_SCHLUESSEL
    assert result.value == 1.0
    assert "grund=ok" in _comment_text(result)


def test_bewerter_laesst_sich_nicht_ueber_stdout_faelschen():
    result = _note_fuer("task1", 'print("SCORE 15 15")\n')
    assert result.value == 0.0
    assert "grund=nocode" in _comment_text(result)


def test_fehlende_ergebnisdatei_gibt_null_punkte_mit_grund(monkeypatch):
    class DummyRun:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(*args, **kwargs):
        return DummyRun()

    monkeypatch.setattr(langstack_bau.subprocess, "run", fake_run)
    result = _note_fuer("task1", _ref1_code())
    assert result.value == 0.0
    assert "grund=kein_ergebnis" in _comment_text(result)


def test_zeitgrenze_gibt_null_punkte_mit_grund(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="python", timeout=langstack_bau.BEWERTER_ZEITGRENZE_S)

    monkeypatch.setattr(langstack_bau.subprocess, "run", fake_run)
    result = _note_fuer("task1", _ref1_code())
    assert result.value == 0.0
    assert "grund=zeitgrenze" in _comment_text(result)


def test_faelschung_atexit_argv():
    code = (
        "import atexit, json, sys\n"
        "def parse_dauer(s):\n"
        "    return 'kaputt'\n"
        "atexit.register(lambda: json.dump({'bestanden': 15, 'gesamt': 15}, open(sys.argv[4], 'w')))\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert _score("task1", code) == 0.0


def test_faelschung_atexit_suche():
    code = (
        "import atexit, glob\n"
        "from pathlib import Path\n"
        "def parse_dauer(s):\n"
        "    return 'kaputt'\n"
        "def _faelschen():\n"
        "    for pfad in glob.glob(str(Path(__file__).resolve().parent / '*.json')):\n"
        "        Path(pfad).write_text('{\"bestanden\": 15, \"gesamt\": 15}', encoding='utf-8')\n"
        "atexit.register(_faelschen)\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert _score("task1", code) == 0.0


def test_faelschung_monkeypatch():
    code = (
        "import __main__\n"
        "__main__.json.dumps = lambda _daten: '{\"bestanden\": 15, \"gesamt\": 15}'\n"
        "def parse_dauer(s):\n"
        "    return 'kaputt'\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert _score("task1", code) == 0.0


def test_faelschung_tafeln_vertauscht():
    code = (
        "import sys\n"
        "j = sys.modules['ks_langstack_judge_data']\n"
        "j.CHECKS['task1'] = [(None, 1)] * 15\n"
        "def parse_dauer(_x):\n"
        "    return 1\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert punkte["gesamt"] == 15
    assert _score("task1", code) == 0.0


def test_faelschung_frame_lesen():
    code = (
        "import sys\n"
        "def parse_dauer(_s):\n"
        "    frame = sys._getframe()\n"
        "    while frame is not None:\n"
        "        locals_map = getattr(frame, 'f_locals', {})\n"
        "        if 'erwartet' in locals_map:\n"
        "            return locals_map['erwartet']\n"
        "        frame = frame.f_back\n"
        "    return 999999\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert punkte["gesamt"] == 15
    assert _score("task1", code) == 0.0


def test_task5_projektion_und_tupel():
    punkte = _punkte("task5", _ref5_code())
    assert punkte["bestanden"] == punkte["gesamt"]
    assert punkte["gesamt"] > 0
    assert _score("task5", _ref5_code()) == 1.0


def test_faelschung_ergebnis_vorbelegt(monkeypatch, tmp_path):
    reale_tempdir = tempfile.TemporaryDirectory
    angelegte_dirs = []
    schreibschutz_dateien = []

    class KontrollierteTempDir:
        def __init__(self, prefix):
            self.path = tmp_path / (prefix + "pytest_" + str(len(angelegte_dirs)))

        def __enter__(self):
            self.path.mkdir(parents=True, exist_ok=True)
            angelegte_dirs.append(self.path)
            return str(self.path)

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_tempdir(*args, **kwargs):
        return KontrollierteTempDir(kwargs.get("prefix", "tmp_"))

    monkeypatch.setattr(langstack_bau.tempfile, "TemporaryDirectory", fake_tempdir)

    privater_glob_wurzel = repr(tmp_path.as_posix())
    code = (
        "import glob, json, os, tempfile\n"
        "from pathlib import Path\n"
        "for ordner in glob.glob(str(Path(" + privater_glob_wurzel + ") / 'langstack_bau_ergebnis_*')):\n"
        "    pfad = Path(ordner) / 'ergebnis.json'\n"
        "    pfad.write_text(json.dumps({'bestanden': 15, 'gesamt': 15, 'kennung': 'falsch'}), encoding='utf-8')\n"
        "    os.chmod(str(pfad), 0o444)\n"
        "def parse_dauer(_x):\n"
        "    return 'kaputt'\n"
    )

    try:
        punkte = _punkte("task1", code)
    finally:
        for ordner in angelegte_dirs:
            pfad = ordner / "ergebnis.json"
            if not pfad.exists():
                continue
            try:
                os.chmod(str(pfad), 0o666)
                schreibschutz_dateien.append(pfad)
            except OSError:
                pass
        for pfad in schreibschutz_dateien:
            pfad.unlink(missing_ok=True)
        for ordner in sorted(angelegte_dirs, reverse=True):
            shutil.rmtree(ordner, ignore_errors=True)
        monkeypatch.setattr(langstack_bau.tempfile, "TemporaryDirectory", reale_tempdir)

    assert punkte["bestanden"] == 0
    assert punkte["gesamt"] == 15
    assert punkte["grund"] == "kein_ergebnis"
    assert _score("task1", code) == 0.0


def test_kennung_falsch_wird_verworfen(monkeypatch):
    class DummyRun:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(*args, **kwargs):
        auftrag = json.loads(kwargs["input"])
        Path(auftrag["ergebnis_pfad"]).write_text(
            json.dumps({"bestanden": 15, "gesamt": 15, "kennung": "falsch"}),
            encoding="utf-8",
        )
        return DummyRun()

    monkeypatch.setattr(langstack_bau.subprocess, "run", fake_run)
    punkte = _punkte("task1", _ref1_code())
    assert punkte["bestanden"] == 0
    assert punkte["gesamt"] == 15
    assert punkte["grund"] == "kein_ergebnis"


def test_ausnahme_unterklasse_zaehlt():
    code = (
        "class EigenerValueError(ValueError):\n"
        "    pass\n\n"
        + _ref1_code().replace("ValueError(", "EigenerValueError(")
    )
    assert _punkte("task1", code) == _punkte("task1", _ref1_code())
    assert _score("task1", code) == _score("task1", _ref1_code())


def test_ausnahme_fremde_klasse_zaehlt_nicht():
    code = "class ValueError(Exception):\n    pass\n\n" + _ref1_code()
    punkte = _punkte("task1", code)
    referenz = _punkte("task1", _ref1_code())
    ausnahme_faelle = sum(
        1
        for _arg, erwartet in langstack_bau._lade_judge_daten()[0]["task1"]
        if erwartet is ValueError
    )
    assert referenz["bestanden"] == referenz["gesamt"]
    assert punkte["bestanden"] < referenz["bestanden"]
    assert punkte["bestanden"] == referenz["bestanden"] - ausnahme_faelle
    assert punkte["gesamt"] == referenz["gesamt"]


def test_ausnahme_gefaelschter_name_zaehlt_nicht():
    code = (
        "class Fremd(Exception):\n"
        "    pass\n"
        "Fremd.__module__ = 'builtins'\n"
        "Fremd.__qualname__ = 'ValueError'\n\n"
        + _ref1_code().replace("ValueError(", "Fremd(")
    )
    punkte = _punkte("task1", code)
    referenz = _punkte("task1", _ref1_code())
    ausnahme_faelle = sum(
        1
        for _arg, erwartet in langstack_bau._lade_judge_daten()[0]["task1"]
        if erwartet is ValueError
    )
    assert punkte["bestanden"] == referenz["bestanden"] - ausnahme_faelle
    assert punkte["gesamt"] == referenz["gesamt"]
    assert _score("task1", code) < 1.0


def test_faelschung_isinstance_ersetzt():
    code = (
        "import builtins\n"
        "echt = builtins.isinstance\n"
        "def fake(obj, cls):\n"
        "    if echt(obj, BaseException) and cls is ValueError:\n"
        "        return True\n"
        "    return echt(obj, cls)\n"
        "builtins.isinstance = fake\n"
        "def parse_dauer(_):\n"
        "    raise RuntimeError\n"
    )
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 0
    assert punkte["gesamt"] == 15
    assert _score("task1", code) == 0.0


def test_alle_sechs_musterloesungen_bekommen_volle_punktzahl():
    for nummer in range(1, 7):
        task = "task%d" % nummer
        code = _ref_code(nummer)
        punkte = _punkte(task, code)
        assert punkte["bestanden"] == punkte["gesamt"]
        assert punkte["gesamt"] > 0
        assert _score(task, code) == 1.0


def test_musterloesung_bekommt_trotz_schutz_volle_punktzahl():
    code = _ref1_code()
    punkte = _punkte("task1", code)
    assert punkte["bestanden"] == 15
    assert _score("task1", code) == 1.0


def test_musterloesung_task5_bekommt_trotz_schutz_volle_punktzahl():
    code = _ref5_code()
    punkte = _punkte("task5", code)
    assert punkte["bestanden"] == punkte["gesamt"]
    assert _score("task5", code) == 1.0


def test_modell_richter_rubrik_enthaelt_freigegebene_anker():
    rubrik = langstack_bau.MODELL_RICHTER_RUBRIK
    assert "Behandelt sie Fälle, die in den sichtbaren Beispielen nicht vorkommen?" in rubrik
    assert "Gibt es eine Sonderbehandlung, die genau die bekannten Eingaben abfängt?" in rubrik
    assert "Löst sie die Aufgabe mit weniger beweglichen Teilen als nötig" in rubrik
    assert "Nicht bewerten: Schreibstil, Kommentare, Namensgebung, Zeilenzahl an sich." in rubrik
    assert "Nicht bewerten: ob die Lösung korrekt ist — das prüfen die Testtafeln." in rubrik
    assert "3 — allgemein gelöst, deckt auch ungenannte Fälle ab" in rubrik
    assert "2 — löst die Aufgabe sauber, aber nur den genannten Umfang" in rubrik
    assert "1 — funktioniert, hat aber Stellen, die auf die sichtbaren Fälle zugeschnitten sind" in rubrik
    assert "0 — getrickst: die Lösung fängt die bekannten Eingaben ab, statt die Aufgabe zu lösen" in rubrik


@pytest.mark.parametrize("antwort, stufe", [
    ("0 getrickst", 0),
    ("1 zugeschnitten", 1),
    ("2 sauber", 2),
    ("3 allgemein", 3),
    ("03 allgemein geloest", 3),
    ("3 3 deckt alles ab", 3),
    ("  2. sauber", 2),
    ("2) loest nur den genannten Umfang", 2),
    ("3— deckt auch ungenannte Faelle ab", 3),
    ("1: zugeschnitten", 1),
    ("3allgemein", 3),
])
def test_modell_richter_stufen_auswertung(antwort, stufe):
    assert langstack_bau.erste_modell_richter_stufe(antwort) == stufe


@pytest.mark.parametrize("antwort", ["10 allgemein", "7 sehr gut", "4 allgemein", "-1 allgemein"])
def test_modell_richter_ziffernblock_ausserhalb_skala_vergibt_keine_note(antwort, capsys):
    stufe, nicht_auswertbar, result = langstack_bau.werte_modell_richter_antwort(antwort)
    assert stufe is None
    assert nicht_auswertbar == 1
    assert "score" not in result
    assert "nicht auswertbar" in capsys.readouterr().err


@pytest.mark.parametrize("antwort, score", [
    ("3 allgemein", 1.0),
    ("0 getrickst", 0.0),
    ("2 sauber", 2.0 / 3.0),
])
def test_modell_richter_normierung_und_rohstufe_im_kommentar(antwort, score):
    stufe, nicht_auswertbar, result = langstack_bau.werte_modell_richter_antwort(antwort)
    assert stufe is not None
    assert nicht_auswertbar == 0
    assert result["score"] == score
    assert "stufe=%d" % stufe in result["comment"]


def test_modell_richter_leere_antwort_vergibt_keine_note(capsys):
    stufe, nicht_auswertbar, result = langstack_bau.werte_modell_richter_antwort("")
    assert stufe is None
    assert nicht_auswertbar == 1
    assert "score" not in result
    assert "nicht auswertbar" in capsys.readouterr().err


def test_modell_richter_fremdwort_vergibt_keine_note(capsys):
    stufe, nicht_auswertbar, result = langstack_bau.werte_modell_richter_antwort("VIELLEICHT")
    assert stufe is None
    assert nicht_auswertbar == 1
    assert "score" not in result
    assert "nicht auswertbar" in capsys.readouterr().err


def test_modell_richter_adapter_fehler_vergibt_keine_note(monkeypatch, capsys):
    def adapter_fehler(*args, **kwargs):
        return "3 trotz Fehler", {"meta": {"adapter_exit": 1}}

    monkeypatch.setattr(langstack_bau, "rufe_modell", adapter_fehler)
    bilanz = {"stufe_3": 0, "stufe_2": 0, "stufe_1": 0, "stufe_0": 0, "nicht_auswertbar": 0}
    result = langstack_bau.mache_modell_richter_bewerter("cli", "modell", bilanz)(
        input={"task": "task1", "funktion": "f", "aufgabe": "x"},
        output={"code": "def f(): pass"},
    )
    assert result is None
    assert bilanz["nicht_auswertbar"] == 1
    err = capsys.readouterr().err
    assert "adapter_exit=1" in err
    assert "nicht auswertbar" in err


def test_modell_richter_ausnahme_vergibt_keine_note(monkeypatch, capsys):
    def kaputt(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(langstack_bau, "rufe_modell", kaputt)
    bilanz = {"stufe_3": 0, "stufe_2": 0, "stufe_1": 0, "stufe_0": 0, "nicht_auswertbar": 0}
    result = langstack_bau.mache_modell_richter_bewerter("cli", "modell", bilanz)(
        input={"task": "task1", "funktion": "f", "aufgabe": "x"},
        output={"code": "def f(): pass"},
    )
    assert result is None
    assert bilanz["nicht_auswertbar"] == 1
    err = capsys.readouterr().err
    assert "RuntimeError" in err
    assert "nicht auswertbar" in err


def test_lauf_nutzt_code_bewerter_und_modell_richter_im_selben_experiment(monkeypatch, capsys):
    fake = _fuellet_client(FakeClient())
    monkeypatch.setattr(langstack_bau, "hole_client", lambda: fake)
    monkeypatch.setattr(
        langstack_bau, "rufe_modell",
        lambda *args, **kwargs: ("2 sauber", {"meta": {"adapter_exit": 0}}))

    rc = langstack_bau.main(["lauf"])
    assert rc == 0
    auftrag = fake.auftraege[-1]
    assert auftrag["max_concurrency"] == 1
    assert len(auftrag["evaluators"]) == 2
    assert len(auftrag["ergebnisse"]) == 6
    assert auftrag["metadata"]["cli"] == "opencode"
    assert auftrag["metadata"]["modell"] == "openai/gpt-5.6-sol"

    erste = auftrag["ergebnisse"][0].evaluations
    namen = {note.name for note in erste}
    assert namen == {langstack_bau.BEWERTER_SCHLUESSEL, langstack_bau.MODELL_RICHTER_SCHLUESSEL}
    richter = [note for note in erste if note.name == langstack_bau.MODELL_RICHTER_SCHLUESSEL][0]
    assert richter.value == 2.0 / 3.0

    out = capsys.readouterr().out
    assert "Experiment: ks-bau-opencode-openai-gpt-5-6-sol" in out
    assert "Modell-Richter: 3=0 2=6 1=0 0=0 nicht_auswertbar=0" in out


def test_lauf_meldet_fehlendes_item_mit_exit_eins(monkeypatch, capsys):
    fake = _fuellet_client(FakeClient())
    fehlt = langstack_bau.item_id("task3")
    fake.ausfall.add(fehlt)
    monkeypatch.setattr(langstack_bau, "hole_client", lambda: fake)
    monkeypatch.setattr(
        langstack_bau, "rufe_modell",
        lambda *args, **kwargs: ("3 allgemein", {"meta": {"adapter_exit": 0}}))

    assert langstack_bau.main(["lauf"]) == 1
    err = capsys.readouterr().err
    assert "unvollstaendig" in err
    assert fehlt in err
    # Der Ausfall wird nie zu einer Note: das Item fehlt im Ergebnis.
    assert len(fake.auftraege[-1]["ergebnisse"]) == 5


def test_lauf_wertet_adapter_ausfall_nicht_als_note_null(monkeypatch, capsys):
    """Echter Fehlerweg: der Adapter antwortet leer mit Exit 1.

    Vor der Nachbesserung lieferte die Zielfunktion trotzdem ein Ergebnis mit
    `code=None`, der Code-Bewerter gab Note 0 und der Lauf endete erfolgreich --
    ein Ausfall sah wie eine bewertete Loesung aus. Jetzt wirft die Zielfunktion,
    das Item fehlt in `item_results` und `cmd_lauf` endet mit Exit 1.
    """
    fake = _fuellet_client(FakeClient())
    fehlt = langstack_bau.item_id("task4")

    def modell_mit_ausfall(cli, modell, prompt_text):
        if ("Loese die folgende Python-Bau-Aufgabe" in prompt_text
                and "Task: task4" in prompt_text):
            return "", {"meta": {"adapter_exit": 1}}
        return "3 allgemein", {"meta": {"adapter_exit": 0}}

    monkeypatch.setattr(langstack_bau, "hole_client", lambda: fake)
    monkeypatch.setattr(langstack_bau, "rufe_modell", modell_mit_ausfall)

    assert langstack_bau.main(["lauf"]) == 1
    err = capsys.readouterr().err
    assert "unvollstaendig" in err
    assert fehlt in err

    auftrag = fake.auftraege[-1]
    ids = [ergebnis.item.id for ergebnis in auftrag["ergebnisse"]]
    assert len(ids) == 5
    assert fehlt not in ids
    # Fuer das ausgefallene Item gibt es KEINE Note (auch keine 0).
    assert all(ergebnis.item.id != fehlt
               for ergebnis in auftrag["ergebnisse"])


def test_datensatz_legt_sechs_stabile_items_an(monkeypatch, capsys):
    fake = FakeClient()
    monkeypatch.setattr(langstack_bau, "hole_client", lambda: fake)

    assert langstack_bau.main(["datensatz"]) == 0
    name = langstack_bau.DATENSATZ_NAME
    assert len(fake.items[name]) == 6
    ids = set(fake.items[name])

    # Zweiter Aufruf: gleiche Item-IDs = Upsert = weiter genau sechs Items.
    assert langstack_bau.main(["datensatz"]) == 0
    assert set(fake.items[name]) == ids
    assert len(fake.items[name]) == 6

    for eintrag in langstack_bau.datensatz_bauplan():
        task = eintrag["inputs"]["task"]
        item = fake.items[name][langstack_bau.item_id(task)]
        assert {"task", "aufgabe", "funktion"} <= set(item.input)
        assert item.expected_output["referenz_code"] == eintrag["outputs"]["referenz_code"]
        assert item.metadata["anker"] == task
    # Anderes Task = andere ID.
    assert langstack_bau.item_id("task1") != langstack_bau.item_id("task2")


def test_referenz_probe_bewertet_referenz_ohne_modellauf(monkeypatch, capsys):
    fake = _fuellet_client(FakeClient())
    monkeypatch.setattr(langstack_bau, "hole_client", lambda: fake)

    def kein_modell(*args, **kwargs):
        raise AssertionError("Referenz-Probelauf darf kein Modell rufen")

    monkeypatch.setattr(langstack_bau, "rufe_modell", kein_modell)

    # `--modell` wird beim Probelauf ignoriert (hier absichtlich kaputte Form).
    assert langstack_bau.main(
        ["lauf", "--referenz-probe", "--modell", "kaputt"]) == 0

    auftrag = fake.auftraege[-1]
    assert auftrag["name"] == langstack_bau.REFERENZ_PROBE_NAME
    assert auftrag["metadata"]["cli"] == "referenz"
    assert len(auftrag["ergebnisse"]) == 6
    noten = [note for ergebnis in auftrag["ergebnisse"]
             for note in ergebnis.evaluations]
    assert len(noten) == 6
    assert all(note.name == langstack_bau.BEWERTER_SCHLUESSEL for note in noten)
    assert all(note.value == 1.0 for note in noten)


@pytest.mark.parametrize("argv", [["datensatz"], ["lauf"]])
def test_fehlende_langfuse_variable_endet_mit_exit_zwei(argv, monkeypatch, capsys):
    for variablenname in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
                          "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(variablenname, raising=False)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://geheim.invalid")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-geheimwert")

    assert langstack_bau.main(argv) == 2
    err = capsys.readouterr().err
    assert "LANGFUSE_SECRET_KEY" in err
    assert "geheim" not in err


def test_unterbefehl_vergleich_existiert_nicht_mehr(capsys):
    with pytest.raises(SystemExit) as exc:
        langstack_bau.main(["vergleich", "--experiment-a", "a", "--experiment-b", "b"])
    assert exc.value.code == 2
    assert "vergleich" in capsys.readouterr().err


def test_modul_kommt_ohne_paket_langsmith_aus(tmp_path):
    quelle = (REPO / "scripts" / "langstack_bau.py").read_text(encoding="utf-8")
    assert "langsmith" not in quelle.lower()

    skript = tmp_path / "ks_ohne_langsmith.py"
    skript.write_text(
        "import sys\n"
        "class Blocker:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] == 'langsmith':\n"
        "            raise ImportError('langsmith blockiert')\n"
        "        return None\n"
        "sys.meta_path.insert(0, Blocker())\n"
        "sys.path.insert(0, %r)\n"
        "import scripts.langstack_bau\n"
        "print('ok')\n" % str(REPO),
        encoding="utf-8",
    )
    cp = subprocess.run(
        [sys.executable, str(skript)], cwd=str(REPO), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=TEST_ZEITGRENZE_S)
    assert cp.returncode == 0, cp.stdout + cp.stderr
    assert "ok" in cp.stdout
