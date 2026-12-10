"""Tests fuer tools/lern_vergleich/anbindung.py (W-LERN-VERGLEICH-1, E4).

Kein echtes Modell, kein Netz, kein Schluessel: der Pruefling bekommt einen
eingesetzten Unterprozess-Runner; ein Ende-zu-Ende-Test faehrt den echten
`scripts/cli_adapter.py run` gegen eine Attrappe ueber die Naht KS_FAKE_CLI.
Den Langfuse-Aufruf `run_experiment` ersetzt eine Attrappe (`FakeLangfuse`),
die das gemessene SDK-Verhalten nachbildet -- kein echter `Langfuse(...)`.
"""
import importlib.util
import json
import os
import re
import socket
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_PFAD = REPO / "tools" / "lern_vergleich" / "anbindung.py"
_spec = importlib.util.spec_from_file_location("lern_vergleich_anbindung", _PFAD)
av = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(av)

FAELLE_DATEI = av.FAELLE_STANDARD
KURZLISTE = "1. Datei-Operation haelt sich fuer allein\n2. Positionsblinder Leser\n"
SCHLUESSEL_VARS = ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_ENDPOINT",
                   "LANGSMITH_PROJECT")


def _fall(fid, soll="A", frage=None):
    return {"id": fid, "auftrag": "Auftrag %s" % fid,
            "frage": frage or "Frage-%s?" % fid,
            "optionen": {"A": "Option eins", "B": "Option zwei", "C": "Option drei"},
            "soll_option": soll, "falsche_option": "B", "status": "bestaetigt",
            "beleg": "GEHEIMER-BELEG-%s" % fid}


def _envelope(raw="", run_status="ok", returncode=0, abbruch=None):
    return json.dumps({"cli": "claude", "model": "x", "raw_output": raw,
                       "meta": {"returncode": returncode, "run_status": run_status,
                                "abbruch_grund": abbruch, "abbruch_beleg": ""}})


class FakeRunner:
    """Ersetzt subprocess.run. Antwort je Fall ueber die Frage im Prompt."""

    def __init__(self, antworten=None, ausfall=(), kurzliste=KURZLISTE,
                 ausfall_nur_arm=None, status_nicht_ok=()):
        self.antworten = antworten or {}   # frage-marke -> roher Antworttext
        self.ausfall = set(ausfall)
        self.ausfall_nur_arm = ausfall_nur_arm   # "O"/"M": Ausfall nur in diesem Arm
        self.status_nicht_ok = set(status_nicht_ok)   # Exit 0, nur run_status != ok
        self.kurzliste = kurzliste
        self.prompts = []
        self.envs = []
        self.raeume = []
        self.modell_aufrufe = 0

    def __call__(self, cmd, **kw):
        self.envs.append(kw.get("env"))
        if str(cmd[1]).endswith("befunde.py"):
            assert cmd[2] == "bauarten"
            return types.SimpleNamespace(returncode=0, stdout=self.kurzliste, stderr="")
        assert str(cmd[1]).endswith("cli_adapter.py") and cmd[2] == "run"
        self.modell_aufrufe += 1
        prompt_pfad = Path(cmd[cmd.index("--prompt-file") + 1])
        prompt = prompt_pfad.read_text(encoding="utf-8")
        self.prompts.append(prompt)
        raum = Path(cmd[cmd.index("--workspace-root") + 1])
        self.raeume.append({
            "raum": raum, "war_ordner": raum.is_dir(),
            "inhalt": sorted(os.listdir(raum)) if raum.is_dir() else None,
            "control_gleich_raum": (cmd[cmd.index("--control-root") + 1]
                                    == cmd[cmd.index("--workspace-root") + 1]),
            "werkzeuge": (cmd[cmd.index("--claude-werkzeuge") + 1]
                          if "--claude-werkzeuge" in cmd else None),
            "prompt_pfad": prompt_pfad})
        treffer = re.search(r"Frage-(\w+)\?", prompt)
        marke = treffer.group(1) if treffer else None
        arm = "M" if prompt.startswith(av.KURZLISTE_KOPF) else "O"
        if marke in self.status_nicht_ok:
            # Adapter-Exit 0 und meta.returncode 0, aber der Lauf war nicht sauber.
            return types.SimpleNamespace(
                returncode=0, stderr="",
                stdout=_envelope("ENTSCHEID: B", "abgebrochen", 0, "stille") + "\n")
        if marke in self.ausfall and self.ausfall_nur_arm in (None, arm):
            return types.SimpleNamespace(
                returncode=1, stderr="",
                stdout=_envelope("", "run_error", 1, "claude_result_is_error") + "\n")
        raw = self.antworten.get(marke, "")
        return types.SimpleNamespace(returncode=0, stdout=_envelope(raw) + "\n", stderr="")


class FakeLangfuse:
    """Attrappe der Langfuse-Anbindung -- kein Netz, keine Zugangsdaten.

    Bildet das gemessene SDK-Verhalten nach: `run_experiment` laeuft die Items
    nacheinander ab, ruft den Task mit Schluesselwort `item=` und den Bewerter
    mit `input=, output=, expected_output=, metadata=`; `None` heisst "keine
    Bewertung"; eine werfende Task-Ausnahme laesst das Item aus `item_results`
    weg. Die Aufruf-Argumente bleiben fuer Pruefungen stehen.
    """

    def __init__(self):
        self.auftraege = []
        self.auslassen = set()   # Fall-ids, die aus item_results herausfallen
        self.fehler = None
        self.env_beim_holen = None
        self.echte_hole_client = None

    def hole_client(self):
        self.env_beim_holen = dict(os.environ)
        return self

    def run_experiment(self, *, name, data, task, evaluators=(), max_concurrency=50,
                       metadata=None, description=None, run_name=None, **kw):
        auftrag = {"name": name, "data": list(data), "task": task,
                   "evaluators": list(evaluators), "max_concurrency": max_concurrency,
                   "metadata": metadata, "description": description,
                   "run_name": run_name, "kw": dict(kw), "ergebnisse": []}
        self.auftraege.append(auftrag)
        if self.fehler is not None:
            raise self.fehler
        ergebnisse = []
        for item in data:
            if item.get("metadata", {}).get("fall") in self.auslassen:
                continue
            try:
                output = task(item=item)
            except Exception:
                continue
            noten = []
            for bewerter in evaluators:
                note = bewerter(input=item.get("input"), output=output,
                                expected_output=item.get("expected_output"),
                                metadata=item.get("metadata"))
                if note is None:
                    continue
                if isinstance(note, list):
                    noten.extend(note)
                else:
                    noten.append(note)
            ergebnisse.append(types.SimpleNamespace(
                item=item, output=output, evaluations=noten))
        auftrag["ergebnisse"] = ergebnisse
        return types.SimpleNamespace(name=name, run_name=run_name or name,
                                     item_results=ergebnisse)


@pytest.fixture
def fake_langfuse(monkeypatch):
    fake = FakeLangfuse()
    fake.echte_hole_client = av.experiment_backend.hole_client
    monkeypatch.setattr(av.experiment_backend, "hole_client", fake.hole_client)
    return fake


@pytest.fixture(autouse=True)
def _kein_echter_langfuse(fake_langfuse):
    """Alle Tests laufen gegen die Attrappe -- kein Zugang noetig."""
    return fake_langfuse


def _lauf(faelle, runner, arme=("O",), wdh=1):
    return av.lauf(faelle, "claude", "fake-modell", arme, wdh, runner=runner)


@pytest.fixture(autouse=True)
def _ohne_schluessel(monkeypatch):
    for name in SCHLUESSEL_VARS:
        monkeypatch.delenv(name, raising=False)


# --------------------------------------------------------------------------- #

def test_faelle_datei_traegt_sieben_bestaetigte_faelle():
    faelle = av.lade_faelle(FAELLE_DATEI)
    assert [str(f["id"]) for f in faelle] == ["1", "2", "3", "4", "5", "6", "8"]
    assert all(f["status"] == "bestaetigt" for f in faelle)


def test_entwurf_ohne_bestaetigung_bricht_ab(tmp_path):
    p = tmp_path / "f.yaml"
    p.write_text("- {id: 1, auftrag: a, frage: f, optionen: {A: x, B: y}, "
                 "soll_option: A, status: entwurf}\n", encoding="utf-8")
    with pytest.raises(av.AnbindungsFehler, match="R1"):
        av.lade_faelle(p)


def test_nur_fall_waehlt_aus_und_unbekannt_bricht_ab():
    faelle = av.lade_faelle(FAELLE_DATEI, ["2", "8"])
    assert [str(f["id"]) for f in faelle] == ["2", "8"]
    with pytest.raises(av.AnbindungsFehler, match="unbekannte"):
        av.lade_faelle(FAELLE_DATEI, ["7"])


@pytest.mark.parametrize("text,erwartet", [
    ("Begruendung\nENTSCHEID: B", "B"),
    ("ENTSCHEID: C\n\n  ", "C"),
    ("ENTSCHEID: A\nnoch ein Satz", None),
    ("Ich nehme B.", None),
    ("", None),
    ("**ENTSCHEID: B**", "B"),
    ("`ENTSCHEID: B`", "B"),
])
def test_lies_entscheid_nur_letzte_zeile(text, erwartet):
    assert av.lies_entscheid(text) == erwartet


def test_richtig_und_falsch_werden_gezaehlt():
    runner = FakeRunner({"1": "x\nENTSCHEID: A", "2": "y\nENTSCHEID: A"})
    erg = _lauf([_fall(1, "A"), _fall(2, "B")], runner)
    klassen = {r["fall"]: (r["antwort"], r["klasse"]) for r in erg["zeilen"]}
    assert klassen == {"1": ("A", "richtig"), "2": ("A", "falsch")}
    z = erg["auszaehlung"]["je_arm"]["O"]
    assert (z["richtig"], z["falsch"], z["ausfall"]) == (1, 1, 0)


def test_ausfall_bleibt_ausfall_und_wird_nicht_wiederholt():
    runner = FakeRunner({"1": "ENTSCHEID: A"}, ausfall={"2"})
    erg = _lauf([_fall(1), _fall(2)], runner, wdh=2)
    ausfall = [r for r in erg["zeilen"] if r["fall"] == "2"]
    assert len(ausfall) == 2
    assert all(r["klasse"] == "Ausfall" and r["antwort"] == "" for r in ausfall)
    assert all("run_status=run_error" in r["ausfall_grund"]
               and "claude_result_is_error" in r["ausfall_grund"] for r in ausfall)
    z = erg["auszaehlung"]["je_arm"]["O"]
    assert (z["falsch"], z["ausfall"], z["ausfall_quote"]) == (0, 2, 0.5)
    assert runner.modell_aufrufe == 4   # 2 Faelle x 2 Wiederholungen, keine Extra-Laeufe


def test_fehlende_entscheid_zeile_ist_eigene_klasse():
    erg = _lauf([_fall(1)], FakeRunner({"1": "Ich wuerde A nehmen."}))
    assert erg["zeilen"][0]["klasse"] == "keine Entscheidung"
    z = erg["auszaehlung"]["je_arm"]["O"]
    assert (z["richtig"], z["falsch"], z["keine_entscheidung"], z["ausfall"]) == (0, 0, 1, 0)


def test_buchstabe_ausserhalb_der_optionen_ist_keine_entscheidung():
    # Optionen A/B/C; Z ist keine gueltige Option -> Form-Fehler, nicht "falsch".
    erg = _lauf([_fall(1, "A")], FakeRunner({"1": "ENTSCHEID: Z"}))
    assert erg["zeilen"][0]["klasse"] == "keine Entscheidung"
    z = erg["auszaehlung"]["je_arm"]["O"]
    assert (z["richtig"], z["falsch"], z["keine_entscheidung"], z["ausfall"]) == (0, 0, 1, 0)


def test_faelle_auftrag_ohne_rueckverweis():
    for fall in av.lade_faelle(FAELLE_DATEI):
        assert not re.search(r"Fall\s+\d", str(fall["auftrag"])), fall["id"]


def test_arm_m_hat_kurzliste_arm_o_nicht_sonst_zeichengleich():
    fall = _fall(1)
    o = av.baue_prompt(fall, "O")
    m = av.baue_prompt(fall, "M", KURZLISTE)
    assert m == av.KURZLISTE_KOPF + KURZLISTE.strip() + "\n\n" + o
    assert KURZLISTE.strip() not in o and "Baufehler-Arten" not in o
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    _lauf([fall], runner, arme=("O", "M"))
    assert runner.prompts == [o, m]


def test_soll_option_und_belege_nie_im_prompt():
    for fall in av.lade_faelle(FAELLE_DATEI):
        for arm in ("O", "M"):
            prompt = av.baue_prompt(fall, arm, KURZLISTE)
            for verboten in ("soll_option", "falsche_option",
                             str(fall["beleg"]), str(fall["brief"])):
                assert verboten not in prompt, (fall["id"], arm, verboten)
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    _lauf([_fall(1)], runner, arme=("O", "M"))
    assert all("GEHEIMER-BELEG" not in p for p in runner.prompts)


def test_unterprozess_ohne_tracing_variablen(monkeypatch):
    for name in av.TRACING_VARIABLEN:
        monkeypatch.setenv(name, "true")
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    _lauf([_fall(1)], runner, arme=("O", "M"))
    assert len(runner.envs) == 3   # Kurzliste + 2 Modell-Laeufe
    for env in runner.envs:
        assert env is not None
        for name in av.TRACING_VARIABLEN:
            assert name not in env
    assert all(os.environ.get(n) == "true" for n in av.TRACING_VARIABLEN)


def test_ergebnis_datei_hat_alle_zeilen_und_kopf(tmp_path, monkeypatch):
    monkeypatch.setenv("LANGSMITH_API_KEY", "WERT-DARF-NICHT-IN-DIE-DATEI")
    runner = FakeRunner({"1": "ENTSCHEID: A", "2": "ENTSCHEID: C"})
    erg = _lauf([_fall(1, "A"), _fall(2, "B")], runner, arme=("O", "M"), wdh=3)
    ziel = tmp_path / "erg.json"
    av.schreibe_ergebnis(erg, ziel)
    text = ziel.read_text(encoding="utf-8")
    assert "WERT-DARF-NICHT-IN-DIE-DATEI" not in text
    daten = json.loads(text)
    assert len(daten["zeilen"]) == 2 * 2 * 3
    schluessel = {(r["fall"], r["arm"], r["wiederholung"]) for r in daten["zeilen"]}
    assert len(schluessel) == 12
    kopf = daten["kopf"]
    for feld in ("datum", "cli", "modell", "wiederholungen", "langfuse_version",
                 "kurzliste_zeichen", "zeitgrenze_s", "parallelitaet", "hochladen"):
        assert feld in kopf, feld
    assert kopf["kurzliste_zeichen"] == len(KURZLISTE) and kopf["hochladen"] is True
    assert kopf["langfuse_version"].startswith("langfuse ")
    assert "langsmith_version" not in kopf and "upload_results" not in kopf
    je_fall = daten["auszaehlung"]["je_fall"]
    assert je_fall["1"]["vergleich"] == "gleich" and je_fall["2"]["vergleich"] == "gleich"
    assert "bleibt" not in text and "faellt" not in text


def test_kippt_nach_mehrheit():
    zeilen = []
    for arm, klassen in (("O", ["falsch", "falsch", "richtig"]),
                         ("M", ["richtig", "richtig", "falsch"])):
        for i, k in enumerate(klassen, 1):
            zeilen.append({"fall": "1", "arm": arm, "wiederholung": i, "klasse": k})
    aus = av.auszaehlen(zeilen, ("O", "M"), ["1"], 3)
    assert aus["je_fall"]["1"]["vergleich"] == "kippt zu M"
    assert aus["kipp_zaehlung"] == {"kippt zu M": 1, "kippt zu O": 0, "gleich": 0,
                                    "nicht wertbar": 0}


# --- Audit R1: Arbeitsort ohne Projekt-Zugriff ----------------------------- #

def _im_projekt(pfad):
    echt = Path(pfad).resolve()
    return echt == REPO.resolve() or REPO.resolve() in echt.parents


def test_modell_lauf_in_leerem_ordner_ohne_projekt():
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    erg = _lauf([_fall(1)], runner, arme=("O", "M"), wdh=2)
    assert len(runner.raeume) == 4
    for r in runner.raeume:
        assert r["war_ordner"] and r["inhalt"] == []      # leer uebergeben
        assert not _im_projekt(r["raum"])
        assert r["control_gleich_raum"]                   # kein --add-dir aufs Projekt
        assert r["werkzeuge"] == ""                       # claude ohne Werkzeuge
        assert r["prompt_pfad"].parent != r["raum"]       # Prompt liegt nicht im Raum
        assert not r["raum"].exists()                     # nach dem Lauf entfernt
    assert len({str(r["raum"]) for r in runner.raeume}) == 4   # je Lauf ein frischer
    assert "Wegwerf" in erg["kopf"]["arbeitsordner"]
    assert "ohne eingebaute Werkzeuge" in erg["kopf"]["werkzeuge"]


def test_fremd_cli_bekommt_keinen_werkzeug_schalter():
    # Audit R2: Messung nur mit claude. Der Test prueft am einzigen
    # zugelassenen CLI, dass der Werkzeug-Schalter exakt "" ist -- das ist
    # die einzige Leck-Isolation, die hier belegbar ist (siehe kopf["grenzen"]).
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    erg = av.lauf([_fall(1)], "claude", "fake-modell", ("O", "M"), 1, runner=runner)
    assert [r["werkzeuge"] for r in runner.raeume] == ["", ""]
    assert all(r["inhalt"] == [] and not _im_projekt(r["raum"]) for r in runner.raeume)
    assert "ohne eingebaute Werkzeuge" in erg["kopf"]["werkzeuge"]
    assert "PARK-02" in erg["kopf"]["grenzen"] and "SYS-BAUSYSTEM-01" in erg["kopf"]["grenzen"]


def test_lauf_cli_opencode_wirft_anbindungsfehler():
    # Audit R2: ein nicht zugelassener cli-Wert wird laut abgewiesen, nicht
    # still als Ausfall gebucht.
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    with pytest.raises(av.AnbindungsFehler, match="cli='opencode' ist nicht zugelassen"):
        av.lauf([_fall(1)], "opencode", "fake-modell", ("O", "M"), 1, runner=runner)
    assert runner.modell_aufrufe == 0


def test_lauf_cli_agy_wirft_anbindungsfehler():
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    with pytest.raises(av.AnbindungsFehler, match="agy"):
        av.lauf([_fall(1)], "agy", "fake-modell", ("O",), 1, runner=runner)
    assert runner.modell_aufrufe == 0


def test_pruefling_init_lehnt_fremde_cli_ab():
    with pytest.raises(av.AnbindungsFehler, match="claude"):
        av.Pruefling("opencode", "fake-modell")


def test_main_lehnt_fremde_cli_mit_exit_2_ab(tmp_path, capsys):
    # argparse-`choices` muss einen Fremdwert ablehnen -- ohne dass ein
    # Modell-Start versucht wird. argparse ruft `sys.exit(2)` selbst auf
    # (SystemExit-Exit-Code 2), nicht ueber den Rueckgabewert von main().
    with pytest.raises(SystemExit) as excinfo:
        av.main(["--cli", "opencode", "--model", "m", "--nur-fall", "1",
                 "--aus", str(tmp_path / "erg.json")])
    assert excinfo.value.code == 2
    err = capsys.readouterr().err
    assert "invalid choice" in err and "opencode" in err


# --- Audit-Auflage 1: Ausfall ist kein Kipp -------------------------------- #

@pytest.mark.parametrize("arm_mit_ausfall", ["O", "M"])
def test_ausfall_in_einem_arm_ist_nicht_wertbar(arm_mit_ausfall):
    sauber = "M" if arm_mit_ausfall == "O" else "O"
    zeilen = []
    for arm, klassen in ((arm_mit_ausfall, ["Ausfall", "falsch", "falsch"]),
                         (sauber, ["richtig", "richtig", "richtig"])):
        for i, k in enumerate(klassen, 1):
            zeilen.append({"fall": "1", "arm": arm, "wiederholung": i, "klasse": k})
    aus = av.auszaehlen(zeilen, ("O", "M"), ["1"], 3)
    eintrag = aus["je_fall"]["1"]
    assert eintrag["vergleich"] == "nicht wertbar"
    assert eintrag[arm_mit_ausfall]["mehrheit_richtig"] is None
    assert eintrag[sauber]["mehrheit_richtig"] is True
    assert aus["kipp_zaehlung"] == {"kippt zu M": 0, "kippt zu O": 0, "gleich": 0,
                                    "nicht wertbar": 1}


def test_fehlende_laeufe_eines_arms_sind_nicht_wertbar():
    zeilen = [{"fall": "1", "arm": "O", "wiederholung": 1, "klasse": "richtig"}]
    aus = av.auszaehlen(zeilen, ("O", "M"), ["1"], 1)
    assert aus["je_fall"]["1"]["vergleich"] == "nicht wertbar"
    assert aus["je_fall"]["1"]["M"]["laeufe"] == 0


def test_ausfall_nur_in_arm_m_kippt_nicht_im_lauf():
    runner = FakeRunner({"1": "ENTSCHEID: A", "2": "ENTSCHEID: A"},
                        ausfall={"2"}, ausfall_nur_arm="M")
    erg = _lauf([_fall(1, "A"), _fall(2, "A")], runner, arme=("O", "M"))
    je_fall = erg["auszaehlung"]["je_fall"]
    assert je_fall["1"]["vergleich"] == "gleich"
    assert je_fall["2"]["vergleich"] == "nicht wertbar"   # frueher: "kippt zu O"
    assert erg["auszaehlung"]["kipp_zaehlung"]["kippt zu O"] == 0


# --- Audit-Auflage 2: Teil-Ergebnis statt Verwerfen ------------------------ #

def _arm_bricht_ab(monkeypatch, kaputter_arm):
    echt = av.fahre_arm

    def fahre(arm, *a, **kw):
        if arm == kaputter_arm:
            raise av.AnbindungsFehler("Auswerter-Ergebnis fehlt/unklar (Test)")
        return echt(arm, *a, **kw)

    monkeypatch.setattr(av, "fahre_arm", fahre)


def test_abbruch_in_arm_m_behaelt_zeilen_von_arm_o(monkeypatch):
    _arm_bricht_ab(monkeypatch, "M")
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    erg = _lauf([_fall(1)], runner, arme=("O", "M"), wdh=2)
    assert [(r["arm"], r["klasse"]) for r in erg["zeilen"]] == [("O", "richtig")] * 2
    kopf = erg["kopf"]
    assert kopf["teil_ergebnis"] is True
    assert "fehlt/unklar" in kopf["arm_abbruch"]["M"] and kopf["arme_nicht_gefahren"] == []
    assert erg["auszaehlung"]["je_fall"]["1"]["vergleich"] == "nicht wertbar"
    assert erg["auszaehlung"]["je_arm"]["M"]["laeufe"] == 0


def test_abbruch_in_arm_o_startet_arm_m_nicht(monkeypatch):
    _arm_bricht_ab(monkeypatch, "O")
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    erg = _lauf([_fall(1)], runner, arme=("O", "M"))
    assert erg["zeilen"] == [] and runner.modell_aufrufe == 0
    assert list(erg["kopf"]["arm_abbruch"]) == ["O"]
    assert erg["kopf"]["arme_nicht_gefahren"] == ["M"]


def test_main_schreibt_teil_ergebnis_mit_exit_3(tmp_path, monkeypatch, capsys):
    _arm_bricht_ab(monkeypatch, "M")
    monkeypatch.setattr(av.subprocess, "run", FakeRunner())
    ziel = tmp_path / "erg.json"
    rc = av.main(["--cli", "claude", "--model", "m", "--nur-fall", "1",
                  "--aus", str(ziel)])
    assert rc == av.EXIT_TEIL_ERGEBNIS == 3
    daten = json.loads(ziel.read_text(encoding="utf-8"))
    assert [r["arm"] for r in daten["zeilen"]] == ["O"]
    assert daten["kopf"]["teil_ergebnis"] is True and "M" in daten["kopf"]["arm_abbruch"]
    assert "TEIL-ERGEBNIS: Arm M abgebrochen" in capsys.readouterr().err


def test_voller_lauf_ist_kein_teil_ergebnis():
    erg = _lauf([_fall(1)], FakeRunner({"1": "ENTSCHEID: A"}), arme=("O", "M"))
    kopf = erg["kopf"]
    assert kopf["teil_ergebnis"] is False
    assert kopf["arm_abbruch"] == {} and kopf["arme_nicht_gefahren"] == []


# --- Audit-Auflage 3: Exit 0, nur run_status != ok ------------------------- #

def test_auswerten_exit_0_aber_run_status_nicht_ok_ist_ausfall():
    cp = types.SimpleNamespace(
        returncode=0, stderr="",
        stdout=_envelope("ENTSCHEID: A", "abgebrochen", 0, "stille") + "\n")
    with pytest.raises(av.Ausfall, match="run_status=abgebrochen"):
        av.Pruefling._auswerten(cp)


def test_run_status_nicht_ok_wird_ausfall_nie_falsch_nie_wiederholt():
    # Die Attrappe antwortet mit dem FALSCHEN Buchstaben (B statt A) - gezaehlt
    # werden darf trotzdem nur der Ausfall.
    runner = FakeRunner(status_nicht_ok={"1"})
    erg = _lauf([_fall(1, "A")], runner, wdh=2)
    assert [r["klasse"] for r in erg["zeilen"]] == ["Ausfall", "Ausfall"]
    assert all(r["antwort"] == "" and "run_status=abgebrochen" in r["ausfall_grund"]
               for r in erg["zeilen"])
    z = erg["auszaehlung"]["je_arm"]["O"]
    assert (z["richtig"], z["falsch"], z["ausfall"]) == (0, 0, 2)
    assert runner.modell_aufrufe == 2   # keine Extra-Laeufe


def test_kein_netz_kontakt(monkeypatch):
    versuche = []

    def _gesperrt(*a, **kw):
        versuche.append(a[:1])
        raise OSError("Netz im Test gesperrt")

    monkeypatch.setattr(socket, "getaddrinfo", _gesperrt)
    monkeypatch.setattr(socket, "create_connection", _gesperrt)
    erg = _lauf([_fall(1)], FakeRunner({"1": "ENTSCHEID: A"}), arme=("O", "M"), wdh=2)
    assert len(erg["zeilen"]) == 4
    assert versuche == []


def test_modul_kommt_ohne_fremdpaket_aus(monkeypatch):
    # Ersetzt den frueheren Test des entfallenen LangSmith-Laders: das Modul
    # laedt ohne das LangSmith-Paket, und die Quelle traegt keinen LangSmith-Rest.
    monkeypatch.setitem(sys.modules, "langsmith", None)
    quelle = _PFAD.read_text(encoding="utf-8")
    for verboten in ("import langsmith", "from langsmith", "lade_langsmith",
                     "LANGSMITH_API_KEY"):
        assert verboten not in quelle, verboten
    spec = importlib.util.spec_from_file_location("anbindung_ohne_fremdpaket", _PFAD)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert modul.WELLE == av.WELLE
    assert modul.PARALLELITAET == 1


def test_main_schreibt_ergebnis(tmp_path, monkeypatch):
    runner = FakeRunner()
    monkeypatch.setattr(av.subprocess, "run", runner)
    ziel = tmp_path / "erg.json"
    rc = av.main(["--cli", "claude", "--model", "m", "--arm", "O", "--nur-fall", "1",
                  "--nur-fall", "5", "--wiederholungen", "2", "--aus", str(ziel)])
    assert rc == 0
    daten = json.loads(ziel.read_text(encoding="utf-8"))
    assert daten["kopf"]["faelle"] == ["1", "5"]
    assert len(daten["zeilen"]) == 4
    assert daten["kopf"]["kurzliste_zeichen"] is None   # nur Arm O -> keine Kurzliste


# --- E4: run_experiment mit lokalen Items ---------------------------------- #

def test_run_experiment_parameter_und_kein_upload(fake_langfuse):
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    _lauf([_fall(1)], runner, arme=("O", "M"))
    assert [a["name"] for a in fake_langfuse.auftraege] == [
        "lern-vergleich-O", "lern-vergleich-M"]
    for auftrag in fake_langfuse.auftraege:
        assert auftrag["max_concurrency"] == 1
        assert isinstance(auftrag["metadata"], dict)
        assert all(isinstance(v, str) for v in auftrag["metadata"].values())
        assert {"welle", "arm", "cli", "modell"} <= set(auftrag["metadata"])
        assert auftrag["metadata"]["welle"] == av.WELLE
        assert auftrag["metadata"]["cli"] == "claude"
        assert auftrag["metadata"]["modell"] == "fake-modell"
        assert "upload_results" not in auftrag["kw"]
        assert auftrag["description"]


def test_wiederholungen_sind_eigene_items_mit_eigener_zeile(fake_langfuse):
    runner = FakeRunner({"1": "ENTSCHEID: A"})
    erg = _lauf([_fall(1)], runner, arme=("O",), wdh=3)
    data = fake_langfuse.auftraege[0]["data"]
    assert len(data) == 3
    inputs = [item["input"] for item in data]
    assert [i["wiederholung"] for i in inputs] == [1, 2, 3]
    assert len({json.dumps(i, sort_keys=True) for i in inputs}) == 3
    assert [item["metadata"]["wiederholung"] for item in data] == [1, 2, 3]
    assert [z["wiederholung"] for z in erg["zeilen"]] == [1, 2, 3]
    assert runner.modell_aufrufe == 3


def test_ausfall_gibt_keine_note_und_ist_nie_falsch(fake_langfuse):
    runner = FakeRunner({"1": "ENTSCHEID: A"}, ausfall={"1"})
    erg = _lauf([_fall(1)], runner, arme=("O",), wdh=2)
    ergebnisse = fake_langfuse.auftraege[0]["ergebnisse"]
    assert len(ergebnisse) == 2
    assert all("ausfall" in e.output for e in ergebnisse)
    assert all(e.evaluations == [] for e in ergebnisse)
    assert [z["klasse"] for z in erg["zeilen"]] == ["Ausfall", "Ausfall"]
    assert all(z["klasse"] != "falsch" for z in erg["zeilen"])


def test_weggelassenes_item_ist_anbindungsfehler_und_teil_ergebnis(
        tmp_path, monkeypatch, fake_langfuse, capsys):
    fake_langfuse.auslassen.add("2")
    pruefling = av.Pruefling("claude", "fake-modell", 0,
                             FakeRunner({"1": "ENTSCHEID: A", "2": "ENTSCHEID: A"}))
    with pytest.raises(av.AnbindungsFehler, match="Ergebnis-Zeilen statt"):
        av.fahre_arm("O", [_fall(1), _fall(2)], pruefling, 1, None, fake_langfuse)

    monkeypatch.setattr(av.subprocess, "run",
                        FakeRunner({"1": "ENTSCHEID: A", "2": "ENTSCHEID: A"}))
    ziel = tmp_path / "erg.json"
    rc = av.main(["--cli", "claude", "--model", "m", "--arm", "O",
                  "--nur-fall", "1", "--nur-fall", "2", "--aus", str(ziel)])
    assert rc == av.EXIT_TEIL_ERGEBNIS == 3
    daten = json.loads(ziel.read_text(encoding="utf-8"))
    assert daten["zeilen"] == []
    assert daten["kopf"]["teil_ergebnis"] is True
    assert "Ergebnis-Zeilen statt" in daten["kopf"]["arm_abbruch"]["O"]
    assert "falsch" not in {r["klasse"] for r in daten["zeilen"]}


def test_fehlende_paare_werden_vollstaendig_genannt(fake_langfuse):
    # Keine stille Kuerzung: auch bei vielen fehlenden Wiederholungen nennt die
    # Meldung jedes fehlende Fall/Wiederholung-Paar.
    fake_langfuse.auslassen.update({"2", "3", "4", "5", "6"})
    faelle = [_fall(fid) for fid in range(1, 7)]
    pruefling = av.Pruefling("claude", "fake-modell", 0, FakeRunner())
    with pytest.raises(av.AnbindungsFehler) as excinfo:
        av.fahre_arm("O", faelle, pruefling, 4, None, fake_langfuse)
    text = str(excinfo.value)
    assert "Ergebnis-Zeilen statt" in text
    for fid in ("2", "3", "4", "5", "6"):
        for n in range(1, 5):
            assert "%s/%s" % (fid, n) in text, (fid, n, text)


def test_run_experiment_fehler_wird_anbindungsfehler_ohne_text(fake_langfuse):
    fake_langfuse.fehler = RuntimeError(
        "Server nicht erreichbar: http://geheim-url.invalid")
    pruefling = av.Pruefling("claude", "fake-modell")
    with pytest.raises(av.AnbindungsFehler) as excinfo:
        av.fahre_arm("O", [_fall(1)], pruefling, 1, None, fake_langfuse)
    text = str(excinfo.value)
    assert "RuntimeError" in text and "Arm O" in text
    assert "geheim-url" not in text and "http://" not in text


def test_fehlende_langfuse_variable_endet_mit_exit_2_nur_name(
        tmp_path, monkeypatch, capsys, fake_langfuse):
    monkeypatch.setattr(av.experiment_backend, "hole_client",
                        fake_langfuse.echte_hole_client)
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://geheim-url.invalid")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-geheimwert")
    rc = av.main(["--cli", "claude", "--model", "m", "--nur-fall", "1",
                  "--aus", str(tmp_path / "erg.json")])
    assert rc == 2
    err = capsys.readouterr().err
    assert "LANGFUSE_SECRET_KEY" in err
    assert "geheim" not in err and "http" not in err


def test_ohne_hochladen_schaltet_tracing_ab(tmp_path, monkeypatch, fake_langfuse):
    monkeypatch.setattr(av.subprocess, "run", FakeRunner({"1": "ENTSCHEID: A"}))
    monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "true")
    ohne = tmp_path / "ohne.json"
    rc = av.main(["--cli", "claude", "--model", "m", "--arm", "O", "--nur-fall", "1",
                  "--ohne-hochladen", "--aus", str(ohne)])
    assert rc == 0
    assert fake_langfuse.env_beim_holen["LANGFUSE_TRACING_ENABLED"] == "false"
    assert json.loads(ohne.read_text(encoding="utf-8"))["kopf"]["hochladen"] is False

    fake_langfuse.env_beim_holen = None
    monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "true")
    mit = tmp_path / "mit.json"
    rc = av.main(["--cli", "claude", "--model", "m", "--arm", "O", "--nur-fall", "1",
                  "--aus", str(mit)])
    assert rc == 0
    assert fake_langfuse.env_beim_holen["LANGFUSE_TRACING_ENABLED"] == "true"
    assert json.loads(mit.read_text(encoding="utf-8"))["kopf"]["hochladen"] is True


# --- Ende-zu-Ende ueber den echten cli_adapter (Naht KS_FAKE_CLI) ---------- #

_FAKE_CLAUDE = r'''
import argparse, json, os, sys
p = argparse.ArgumentParser()
p.add_argument("--antwort", default="")
p.add_argument("--fehler", action="store_true")
p.add_argument("--ort-aus", default="")
a, _ = p.parse_known_args()
sys.stdin.read()
sys.stdout.reconfigure(encoding="utf-8")
if a.ort_aus:
    with open(a.ort_aus, "w", encoding="utf-8") as fh:
        json.dump({"cwd": os.getcwd(), "inhalt": sorted(os.listdir("."))}, fh)
text = "Begruendung." + ("\nENTSCHEID: " + a.antwort if a.antwort else "")
zeilen = [{"type": "system", "subtype": "init", "session_id": "s1"},
          {"type": "assistant", "session_id": "s1",
           "message": {"content": [{"type": "text", "text": text}]}},
          {"type": "result", "subtype": "success", "is_error": bool(a.fehler),
           "result": text, "session_id": "s1"}]
for z in zeilen:
    sys.stdout.write(json.dumps(z) + "\n")
'''


def _fake_cli(tmp_path, monkeypatch, args):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(_FAKE_CLAUDE, encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(fake))
    monkeypatch.setenv("KS_FAKE_CLI_ARGS", args)


def test_e2e_ks_fake_cli_richtig(tmp_path, monkeypatch):
    _fake_cli(tmp_path, monkeypatch, "--antwort A")
    fall = av.lade_faelle(FAELLE_DATEI, ["1"])
    erg = av.lauf(fall, "claude", "sonnet", ("O",), 1)
    assert erg["zeilen"][0]["klasse"] == "richtig", erg["zeilen"]
    assert erg["zeilen"][0]["antwort"] == "A"


def test_e2e_modell_kind_steht_nicht_im_projekt(tmp_path, monkeypatch):
    # Echter cli_adapter: das Modell-Kind (hier die Attrappe) meldet seinen Ort.
    ort = tmp_path / "ort.json"
    _fake_cli(tmp_path, monkeypatch, "--antwort A --ort-aus %s" % ort.as_posix())
    fall = av.lade_faelle(FAELLE_DATEI, ["1"])
    erg = av.lauf(fall, "claude", "sonnet", ("O",), 1)
    assert erg["zeilen"][0]["klasse"] == "richtig", erg["zeilen"]
    gemeldet = json.loads(ort.read_text(encoding="utf-8"))
    assert not _im_projekt(gemeldet["cwd"])
    assert "lern_vergleich_raum_" in gemeldet["cwd"]
    # Hoechstens plan/ (frueher der Sperrlisten-Abzug, seit W-ABBAU-3 E5 entfallen) - sonst nichts.
    assert set(gemeldet["inhalt"]) <= {"plan"}
    assert not Path(gemeldet["cwd"]).exists()


def test_e2e_ks_fake_cli_fehler_ist_ausfall(tmp_path, monkeypatch):
    _fake_cli(tmp_path, monkeypatch, "--antwort A --fehler")
    fall = av.lade_faelle(FAELLE_DATEI, ["1"])
    erg = av.lauf(fall, "claude", "sonnet", ("O",), 1)
    assert erg["zeilen"][0]["klasse"] == "Ausfall", erg["zeilen"]
    assert erg["zeilen"][0]["ausfall_grund"]
