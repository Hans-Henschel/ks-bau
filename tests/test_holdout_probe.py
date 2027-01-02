"""Unit-Tests holdout_probe (W3-H-FEST E1 + E3).

Vertrag: BAUPLAN_SYS-ZIELFADEN-01_W3-H-FEST.md, Schnittstellen-Vertrag
2026-10-22. Nur Fakes, tmp_path, kein Netz, kein Modell.
"""

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import gate_vorflug as gv  # noqa: E402
import holdout_probe as hp  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein Fall legt ein echtes Git-Repo an und ruft git als Kindprozess, weil die Probe den echten Stand vor und nach dem Bau liest; alle anderen laufen schon mit Fakes",
    zustaendig="SYS-ZIELFADEN-01",
)

PAPIER = _REL_VORHABEN + "/bauplaene/BAUPLAN_Probe.md"
ZIEL = "Hans sieht jeden Fall vor und nach dem Bau."


@pytest.fixture(autouse=True)
def probe_aktiv(monkeypatch):
    monkeypatch.delenv("KS_HOLDOUT_PROBE", raising=False)


def _git(root, *args):
    proc = subprocess.run(
        ["git", "-c", "user.name=Probe-Test", "-c", "user.email=probe@example.invalid",
         "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={root / 'leere_hooks'}",
         "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", check=True)
    return proc.stdout.strip()


def _plan_text(root, mit_karte=True, mit_abnahme=True):
    text = "# BAUPLAN — Probe\n\n## Hans-Übersicht\n\n" + ZIEL + "\n\n"
    if mit_karte:
        text += ("## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
                 "| **Kernziele** | Z1 |\n\n**Z1:** " + ZIEL + "\n\n")
    text += ("### Beispiele zur Abnahme\n\n"
             "1. **Gegeben** ein Fall, **wenn** die Probe läuft, **dann** sieht Hans es.\n")
    if mit_abnahme:
        ziffer = gv.beispiel_bloecke(text, str(root))[0]["abnahme_ziffer"]
        text += f"**Abnahme:** Hans 2026-10-22 · 1 · Prüfziffer {ziffer}\n"
    return text


@pytest.fixture
def probe(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    root = tmp_path / "welle"
    root.mkdir()
    main = tmp_path / "main_fixture"
    main.mkdir()
    papier = root / PAPIER
    papier.parent.mkdir(parents=True)
    papier.write_text(_plan_text(root), encoding="utf-8")
    (root / "fall.py").write_text("wert = 0\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "vorher")
    basis = _git(root, "rev-parse", "HEAD")
    (root / "fall.py").write_text("wert = 1\n", encoding="utf-8")
    _git(root, "add", "fall.py")
    _git(root, "commit", "-qm", "nachher")
    kopf = _git(root, "rev-parse", "HEAD")
    calls = {"schreiber": 0, "ausfuehrer": 0, "bestaetiger": 0}
    st = {"faelle": None, "urteile": None, "beim_ausfuehren": None}

    def schreiber(auftrag, *, ausschluss_familien):
        calls["schreiber"] += 1
        calls["auftrag"] = auftrag
        calls["ausschluss"] = ausschluss_familien
        return {"status": "ok", "grund": None, "modell": "opencode/openai/s",
                "dauer_s": 1, "faelle": st["faelle"] or [
                    {"nr": 1, "gegeben": "g", "wenn": "w", "dann": "d",
                     "orakel": "wert ist 1", "ziel_bezug": ZIEL}]}

    def ausfuehrer(faelle, *, kopie_vorher, kopie_nachher, fixture_root):
        calls["ausfuehrer"] += 1
        if st["beim_ausfuehren"]:
            st["beim_ausfuehren"]()
        return {"status": "ok", "grund": None, "modell": "opencode/zai/a",
                "dauer_s": 2, "urteile": st["urteile"] or [
                    {"nr": 1, "vorher": "falsch", "nachher": "richtig",
                     "beleg_vorher": "b0", "beleg_nachher": "b1"}]}

    def bestaetiger(fund_bericht):
        calls["bestaetiger"] += 1
        return {"urteile": [{"modell": "opencode/openai/x", "verdikt": "GO", "grund": "g"},
                            {"modell": "opencode/zai/y", "verdikt": "NO-GO", "grund": "n"}],
                "dauer_s": 3}

    @contextmanager
    def kopie_bauer(worktree, commit):
        ziel = tmp_path / ("kopie_" + commit)
        ziel.mkdir(exist_ok=True)
        yield ziel

    def fixture_bauer(ziel):
        Path(ziel).mkdir(parents=True, exist_ok=True)
        return Path(ziel)

    kw = dict(worktree=root, main_root=main, ausgangs_commit=basis, kopf_commit=kopf,
              papiere=[PAPIER], manifest=["fall.py", PAPIER], klasse=2,
              welle_id="W-PROBE-UNIT", set_id="ticket-9001", bau_familien=["anthropic"],
              schreiber=schreiber, ausfuehrer=ausfuehrer, bestaetiger=bestaetiger,
              kopie_bauer=kopie_bauer, fixture_bauer=fixture_bauer)
    return kw, calls, st


# --- Klassen-Tabelle (vollständig) ------------------------------------------

@pytest.mark.parametrize("vorher,nachher,ziel,klasse", [
    ("richtig", "falsch", True, "Rückschritt"),
    ("richtig", "falsch", False, "Rückschritt"),
    ("falsch", "falsch", True, "Ziel verfehlt"),
    ("falsch", "falsch", False, "alter Fehler außerhalb"),
    ("falsch", "richtig", False, "unterscheidend"),
    ("nicht_anwendbar", "richtig", True, "unterscheidend"),
    ("richtig", "richtig", True, "nicht unterscheidend"),
    ("nicht_beantwortet", "richtig", True, "nicht beantwortet"),
    ("richtig", "nicht_beantwortet", False, "nicht beantwortet"),
    ("nicht_anwendbar", "nicht_beantwortet", False, "nicht beantwortet"),
    ("richtig", "nicht_anwendbar", True, "nicht anwendbar"),
    ("falsch", "nicht_anwendbar", True, "nicht anwendbar"),
    ("nicht_anwendbar", "falsch", True, "nicht anwendbar"),
    ("nicht_anwendbar", "nicht_anwendbar", True, "nicht anwendbar"),
])
def test_klassen_tabelle(vorher, nachher, ziel, klasse):
    assert hp.klassifiziere(vorher, nachher, ziel) == klasse


def test_ziel_verfehlt_ist_fund_alter_fehler_nicht(probe):
    kw, calls, st = probe
    st["faelle"] = [{"nr": 1, "gegeben": "g", "wenn": "w", "dann": "d", "orakel": "o",
                     "ziel_bezug": ZIEL},
                    {"nr": 2, "gegeben": "g", "wenn": "w", "dann": "d", "orakel": "o",
                     "ziel_bezug": "Ein Satz, der nirgends steht."}]
    st["urteile"] = [{"nr": 1, "vorher": "falsch", "nachher": "falsch"},
                     {"nr": 2, "vorher": "falsch", "nachher": "falsch"}]
    e = hp.fuehre_probe(**kw)
    assert [f["klasse"] for f in e["faelle"]] == ["Ziel verfehlt", "alter Fehler außerhalb"]
    assert [f["ziel_der_welle"] for f in e["faelle"]] == [True, False]
    assert calls["bestaetiger"] == 1
    assert [b["nr"] for b in e["bestaetigungen"]] == [1]


# --- Geltungs-Filter ---------------------------------------------------------

@pytest.mark.parametrize("aenderung,grund", [
    ({"klasse": 1}, "Klasse < 2"),
    ({"manifest": [PAPIER, "README.md"]}, "keine Code-Datei im Manifest"),
    ({"ausgangs_commit": None}, "kein Ausgangs-Commit"),
])
def test_geltungs_filter(probe, aenderung, grund):
    kw, calls, _ = probe
    kw.update(aenderung)
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_anwendbar", grund)
    assert hp.meldezeilen(e)[0] == f"[holdout-probe] Probe nicht anwendbar · Grund {grund}"
    assert calls["schreiber"] == 0 and e["ergebnis_pfad"] is None


@pytest.mark.parametrize("karte,abnahme,grund", [
    (False, True, "keine Ziel-Karte"),
    (True, False, "keine abgenommenen Beispiele"),
])
def test_geltungs_filter_papier(probe, karte, abnahme, grund):
    kw, calls, _ = probe
    root = kw["worktree"]
    (root / PAPIER).write_text(_plan_text(root, karte, abnahme), encoding="utf-8")
    _git(root, "commit", "-qam", "plan")
    kw["ausgangs_commit"] = kw["kopf_commit"] = _git(root, "rev-parse", "HEAD")
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_anwendbar", grund)
    assert calls["schreiber"] == 0


def test_test_naht_ohne_modell_kopie_datei(probe, monkeypatch, tmp_path):
    kw, calls, _ = probe
    monkeypatch.setenv("KS_HOLDOUT_PROBE", "aus")
    vorher = sorted(p.name for p in tmp_path.iterdir())
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_anwendbar", "Test-Naht")
    assert calls == {"schreiber": 0, "ausfuehrer": 0, "bestaetiger": 0}
    assert sorted(p.name for p in tmp_path.iterdir()) == vorher
    assert hp.meldezeilen(e) == ["[holdout-probe] Probe nicht anwendbar · Grund Test-Naht"]


# --- Absicht (K2, 3b) --------------------------------------------------------

def test_absicht_nur_papier_kein_code(probe):
    kw, calls, _ = probe
    e = hp.fuehre_probe(**kw)
    assert e["absicht_quelle"] == "ausgangs_commit"
    assert ZIEL in calls["auftrag"]
    assert "wert = " not in calls["auftrag"] and "fall.py" not in calls["auftrag"]
    assert calls["ausschluss"] == ["anthropic"]


def test_absicht_endstand_laut(probe):
    kw, _, _ = probe
    root = kw["worktree"]
    neu = _REL_VORHABEN + "/bauplaene/BAUPLAN_Neu.md"
    (root / neu).write_text(_plan_text(root), encoding="utf-8")
    kw["papiere"] = [neu]
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    assert e["absicht_quelle"] == "endstand"
    assert ("[holdout-probe] Absicht aus dem Endstand gelesen — nicht blind gegen "
            "Plan-Änderungen während des Baus") in hp.meldezeilen(e)


def test_unabhaengigkeit_nicht_belegt(probe, monkeypatch):
    kw, calls, _ = probe
    kw["bau_familien"] = None
    e = hp.fuehre_probe(**kw)
    assert e["unabhaengigkeit"] == "nicht belegt"
    assert calls["ausschluss"] == []
    assert "[holdout-probe] Unabhängigkeit nicht belegt" in hp.meldezeilen(e)


# --- Ablage, R5, Wiederverwendung -------------------------------------------

def test_r5_ersatzablage_laut(probe, tmp_path):
    kw, _, _ = probe
    e = hp.fuehre_probe(**kw)
    pfad = Path(e["ergebnis_pfad"])
    assert pfad.is_file() and not pfad.is_relative_to(kw["main_root"])
    assert pfad.is_relative_to(tmp_path / "ks_holdout_ablage")
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    assert daten["schema"] == "holdout_probe/1" and daten["status"] == "ausgewertet"
    assert any("nicht als git-ignoriert belegt" in z for z in hp.meldezeilen(e))


def test_ablage_im_main_root_wenn_ignoriert(probe):
    kw, _, _ = probe
    main = kw["main_root"]
    (main / ".gitignore").write_text("_runtime/\n", encoding="utf-8")
    _git(main, "init", "-q")
    e = hp.fuehre_probe(**kw)
    erwartet = main / "_runtime/holdout" / f"W-PROBE-UNIT__{kw['kopf_commit'][:12]}.json"
    assert Path(e["ergebnis_pfad"]) == erwartet and erwartet.is_file()
    assert not any("git-ignoriert" in z for z in hp.meldezeilen(e))


def test_wiederverwendung_startet_keinen_lauf(probe):
    kw, calls, _ = probe
    erst = hp.fuehre_probe(**kw)
    assert erst["wiederverwendet"] is False
    zweit = hp.fuehre_probe(**kw)
    assert zweit["wiederverwendet"] is True
    assert calls["schreiber"] == 1 and calls["ausfuehrer"] == 1
    assert zweit["ergebnis_pfad"] == erst["ergebnis_pfad"]
    assert zweit["faelle"] == erst["faelle"]
    assert any("wiederverwendet" in z for z in hp.meldezeilen(zweit))


def test_nicht_beantwortet_wird_nicht_wiederverwendet(probe):
    kw, calls, _ = probe
    kw["fixture_bauer"] = lambda ziel: None
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_beantwortet", "kein Fixture-Root")
    assert calls["ausfuehrer"] == 0
    hp.fuehre_probe(**kw)
    assert calls["schreiber"] == 2


# --- Zustands-Schutz ---------------------------------------------------------

BERUEHRT = "[holdout-probe] Probe hat den echten Zustand berührt"


@pytest.fixture
def git_main(probe):
    """Hauptordner als Git-Repo mit getrackten Dateien (git status lesbar)."""
    kw, _, _ = probe
    main = kw["main_root"]
    (main / "_runtime/holdout").mkdir(parents=True)
    for rel in ("_runtime/holdout/alt.json", "fremd.txt", "W-PROBE-UNIT.txt"):
        (main / rel).write_text("0\n", encoding="utf-8")
    _git(main, "init", "-q")
    _git(main, "add", ".")
    _git(main, "commit", "-qm", "basis")
    return main


def test_zustand_unberuehrt(git_main, probe):
    kw, _, _ = probe
    e = hp.fuehre_probe(**kw)
    assert e["zustand_beruehrt"] is False
    assert not any("Zustand" in z or "anderer Stelle" in z for z in hp.meldezeilen(e))


def test_zustand_pfad_mit_probe_arbeitsordner_beruehrt(git_main, probe):
    kw, _, st = probe
    gesehen = {}

    def fixture_bauer(ziel):
        Path(ziel).mkdir(parents=True, exist_ok=True)
        gesehen["fixture"] = Path(ziel)
        return Path(ziel)

    kw["fixture_bauer"] = fixture_bauer
    st["beim_ausfuehren"] = lambda: (
        git_main / (gesehen["fixture"].parents[1].name + ".log")).write_text("1\n", encoding="utf-8")
    e = hp.fuehre_probe(**kw)
    assert gesehen["fixture"].parents[1].name.startswith("ks_holdout_")
    assert e["zustand_beruehrt"] is True
    assert ("[holdout-probe] Zustands-Schutz: der Probe zuzuordnen: "
            + gesehen["fixture"].parents[1].name + ".log") in hp.meldezeilen(e)


def test_zustand_eigene_ablage_zaehlt_nicht_fremder_pfad_sichtbar(git_main, probe):
    kw, _, st = probe

    def schreiben():
        (git_main / "_runtime/holdout/alt.json").write_text("1\n", encoding="utf-8")
        (git_main / "fremd.txt").write_text("1\n", encoding="utf-8")

    st["beim_ausfuehren"] = schreiben
    e = hp.fuehre_probe(**kw)
    assert e["zustand_beruehrt"] is False
    zeilen = hp.meldezeilen(e)
    assert ("[holdout-probe] Hauptordner von anderer Stelle geändert (1 Pfade, nicht der "
            "Probe zuzuordnen: fremd.txt)") in zeilen
    assert not any("_runtime/holdout" in z for z in zeilen if "Zustand" in z
                   or "anderer Stelle" in z)


def test_zustand_pfad_mit_welle_id_beruehrt(git_main, probe):
    kw, _, st = probe
    st["beim_ausfuehren"] = lambda: (git_main / "W-PROBE-UNIT.txt").write_text(
        "1\n", encoding="utf-8")
    e = hp.fuehre_probe(**kw)
    assert e["zustand_beruehrt"] is True
    assert ("[holdout-probe] Zustands-Schutz: der Probe zuzuordnen: W-PROBE-UNIT.txt"
            in hp.meldezeilen(e))


def test_zustand_git_status_unlesbar_laut(probe):
    kw, _, _ = probe  # main_fixture ist kein Git-Repo
    e = hp.fuehre_probe(**kw)
    assert e["zustand_beruehrt"] is False
    assert any(z.startswith("[holdout-probe] Zustands-Schutz nicht prüfbar · Grund "
                            "git status Exit ") for z in hp.meldezeilen(e))


# --- Bestätigung -------------------------------------------------------------

def test_bestaetiger_ausnahme_wird_ausfall(probe):
    kw, _, st = probe
    st["urteile"] = [{"nr": 1, "vorher": "richtig", "nachher": "falsch"}]

    def kaputt(bericht):
        raise OSError("weg")
    kw["bestaetiger"] = kaputt
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet"
    (b,) = e["bestaetigungen"]
    assert b["urteile"][0]["verdikt"] == "AUSFALL"
    assert "Bestätigung nicht beantwortet" in b["urteile"][0]["grund"]


def test_parse_gegencheck_einzelurteile():
    ausgabe = ("vorlauf\n=== Gegencheck-Befund (Native: claude) ===\n"
               "  [opencode/openai/gpt-x] Verdikt: GO\n"
               "  [opencode/zai/glm-y] Verdikt: NO-GO  (2 Blocker-Zeile(n))\n"
               "  [agy/gemini-z] LAUF-FEHLER (timeout): Notbremse\n"
               "  [WECHSEL/vorlauf] a/b -> c/d (grund)\n")
    urteile = hp._parse_gegencheck(ausgabe)
    assert [(u["modell"], u["verdikt"]) for u in urteile] == [
        ("opencode/openai/gpt-x", "GO"), ("opencode/zai/glm-y", "NO-GO"),
        ("agy/gemini-z", "AUSFALL")]


def test_r12_bestaetiger_ohne_ticket_ist_benannte_holdoutpruefung(
        monkeypatch, tmp_path, capsys):
    """#3236 E9.3: Nachbar test_parse_gegencheck_einzelurteile prueft nur
    Antwortlesen; hier muss der echte Aufrufer den Nicht-Audit-Vertrag senden."""
    gesehen = {}

    def run(argv, **kw):
        gesehen["argv"] = argv
        gesehen["auftrag"] = Path(
            argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        return _Cp("=== Gegencheck-Befund ===\n"
                   "[opencode/openai/x] Verdikt: GO\n")

    monkeypatch.setattr(hp.subprocess, "run", run)
    ergebnis = hp._echter_bestaetiger(tmp_path, "claude")("Fund mit Beleg")
    assert gesehen["argv"][gesehen["argv"].index("--pruef-art") + 1] == "holdout"
    assert "Holdout-Fundbestätigung" in gesehen["auftrag"]
    assert "kein Bau-Audit" in gesehen["auftrag"]
    assert "ohne Ticket-Fund-Inventar" in capsys.readouterr().err
    assert ergebnis["urteile"][0]["verdikt"] == "GO"
    assert "--audit-ticket" not in gesehen["argv"]
    import gegencheck as gc
    from types import SimpleNamespace
    assert gc._audit_start(SimpleNamespace(pruef_art="holdout"), "fall", []) is None
    prompt = gc.prompt_mit_format(gesehen["auftrag"], pruef_art="holdout")
    assert gc.PROMPT_HOLDOUT_FUNDBESTAETIGUNG in prompt
    assert gc.PROMPT_AUDIT_TESTFRAGE not in prompt
    assert gc.PROMPT_AUDIT_EINBETTUNG not in prompt
    assert gc.FREIGABE_PRUEF_ART["holdout"] == "audit"


# --- Unparsbare Modell-Antwort ----------------------------------------------

class _Cp:
    def __init__(self, stdout, returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, "", returncode


def _huelle(raw, rc=0, abbruch=None):
    return json.dumps({"cli": "opencode", "model": "openai/m", "raw_output": raw,
                       "meta": {"duration_s": 4.2, "run_status": "ok" if rc == 0 else "run_error",
                                "abbruch_grund": abbruch}})


@pytest.mark.parametrize("stdout,rc,status,run_status", [
    (_huelle("Ich habe keine Lust auf JSON."), 0, "ausfall", "unparsbar"),
    (_huelle('{"faelle": "kein Array"}'), 0, "ausfall", "unparsbar"),
    ("kaputte Hülle", 0, "ausfall", "keine_huelle"),
    # Fruehere Notbremse (Exit 4) ist jetzt ein Ausfall mit Adapter-Grund, kein
    # Zeitlimit der Probe (W-HOLDOUT-LEBENSZEICHEN-1 E2).
    (_huelle("", 4, "notbremse"), 4, "ausfall", "run_error"),
    (_huelle("", 1), 1, "ausfall", "run_error"),
])
def test_adapter_lauf_unparsbar_nie_geraten(monkeypatch, tmp_path, stdout, rc,
                                            status, run_status):
    gesehen = {}

    def fake_run(argv, **kw):
        gesehen["argv"] = argv
        gesehen["kw"] = kw
        return _Cp(stdout, rc)
    monkeypatch.setattr(hp.subprocess, "run", fake_run)
    lauf = hp._adapter_lauf("auftrag", kandidat={"cli": "opencode", "model": "openai/m"},
                            rolle="ks-pruefer", arbeit=tmp_path / "a",
                            schluessel="faelle")
    assert lauf["status"] == status
    assert lauf.get("run_status") == run_status
    assert "faelle" not in lauf
    assert "--welle-id" not in gesehen["argv"] and "--set-id" not in gesehen["argv"]
    assert gesehen["argv"][gesehen["argv"].index("--timeout") + 1] == "0"
    assert "timeout" not in gesehen["kw"]  # keine Frist um den Kindprozess herum


def test_adapter_lauf_notbremse_ist_ausfall_mit_grund(monkeypatch, tmp_path):
    """E2: Der Adapter-Riegel faellt als Ausfall an, sein Grund faehrt mit —
    die Probe kennt kein Zeitlimit mehr."""
    monkeypatch.setattr(
        hp.subprocess, "run",
        lambda argv, **kw: _Cp(_huelle("", 4, "notbremse"), 4))
    lauf = hp._adapter_lauf("a", kandidat={"cli": "opencode", "model": "openai/m"},
                            rolle="ks-pruefer", arbeit=tmp_path / "a",
                            schluessel="faelle")
    assert lauf["status"] == "ausfall"
    assert lauf["abbruch_grund"] == "notbremse"
    assert "zeitlimit" not in json.dumps(lauf).lower()


def test_adapter_lauf_parst_json_aus_prosa(monkeypatch, tmp_path):
    raw = 'Hier die Fälle:\n```json\n{"faelle": [{"nr": 1, "orakel": "o"}]}\n```\nfertig'
    monkeypatch.setattr(hp.subprocess, "run", lambda argv, **kw: _Cp(_huelle(raw)))
    lauf = hp._adapter_lauf("a", kandidat={"cli": "opencode", "model": "openai/m"},
                            rolle="ks-pruefer", arbeit=tmp_path / "a",
                            schluessel="faelle")
    assert lauf["status"] == "ok" and lauf["faelle"] == [{"nr": 1, "orakel": "o"}]
    assert lauf["modell"] == "opencode/openai/m" and lauf["dauer_s"] == 4.2


def test_schreiber_unparsbar_ergibt_nicht_beantwortet(probe):
    kw, calls, _ = probe
    kw["schreiber"] = lambda auftrag, **k: {"status": "ausfall", "run_status": "unparsbar",
                                            "grund": "x", "modell": "m", "dauer_s": 1}
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_beantwortet",
                                         "Ausfall Fall-Schreiber (unparsbar)")
    assert calls["ausfuehrer"] == 0


def test_ausfuehrer_unbekanntes_urteil_nicht_beantwortet(probe):
    kw, _, st = probe
    st["urteile"] = [{"nr": 1, "vorher": "vielleicht", "nachher": "richtig"}]
    e = hp.fuehre_probe(**kw)
    assert e["faelle"][0]["vorher"] == "nicht_beantwortet"
    assert e["faelle"][0]["klasse"] == "nicht beantwortet"


# --- Kommando ----------------------------------------------------------------

def test_kommando_run_exit_0_test_naht(probe, monkeypatch, capsys):
    kw, _, _ = probe
    monkeypatch.setenv("KS_HOLDOUT_PROBE", "aus")
    rc = hp.main(["run", "--worktree", str(kw["worktree"]), "--ausgangs-commit",
                  kw["ausgangs_commit"], "--papier", PAPIER, "--klasse", "2",
                  "--welle-id", "W-X", "--main-root", str(kw["main_root"])])
    assert rc == 0
    assert "[holdout-probe] Probe nicht anwendbar · Grund Test-Naht" in capsys.readouterr().out


def test_kommando_run_manifest_aus_diff(probe, monkeypatch, capsys):
    kw, _, _ = probe
    gesehen = {}

    def fake(**k):
        gesehen.update(k)
        return {"status": "nicht_anwendbar", "grund": "Klasse < 2"}
    monkeypatch.setattr(hp, "fuehre_probe", fake)
    rc = hp.main(["run", "--worktree", str(kw["worktree"]), "--ausgangs-commit",
                  kw["ausgangs_commit"], "--papier", PAPIER, "--klasse", "1",
                  "--welle-id", "W-X", "--main-root", str(kw["main_root"])])
    assert rc == 0
    assert gesehen["manifest"] == ["fall.py"]
    assert gesehen["kopf_commit"] == kw["kopf_commit"]


def test_kommando_exit_0_bei_aufruf_fehler(capsys):
    assert hp.main(["run", "--klasse", "zwei"]) == 0
    assert "Aufruf-Fehler" in capsys.readouterr().out


# --- Audit-Runde 1 -----------------------------------------------------------

def _neuer_stand(root, text, nachricht, pfad=PAPIER):
    (root / pfad).write_text(text, encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", nachricht)
    return _git(root, "rev-parse", "HEAD")


def test_befund1_abnahme_nach_claim_aus_welle_kopf(probe):
    kw, calls, _ = probe
    root = kw["worktree"]
    kw["ausgangs_commit"] = _neuer_stand(root, _plan_text(root, mit_abnahme=False),
                                         "claim: nur Entwurf")
    (root / "fall.py").write_text("wert = 2\n", encoding="utf-8")
    kw["kopf_commit"] = _neuer_stand(root, _plan_text(root), "abnahme nach claim")
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    assert calls["schreiber"] == 1
    assert "sieht Hans es" in calls["auftrag"]
    assert any(z.startswith("[holdout-probe] Beispiele aus dem Welle-Kopf (abgenommen "
                            "nach dem Claim, Prüfziffer ") for z in hp.meldezeilen(e))


def test_befund1_ohne_abnahme_am_kopf_nicht_anwendbar(probe):
    kw, calls, _ = probe
    root = kw["worktree"]
    # Abnahme am Ausgangs-Commit vorhanden, am Kopf entfernt: der Kopf zählt.
    kw["kopf_commit"] = _neuer_stand(root, _plan_text(root, mit_abnahme=False),
                                     "abnahme weg")
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_anwendbar", "keine abgenommenen Beispiele")
    assert calls["schreiber"] == 0


def _faelle(n):
    return [{"nr": i, "gegeben": "g", "wenn": "w", "dann": "d", "orakel": "o",
             "ziel_bezug": ZIEL} for i in range(1, n + 1)]


def test_befund2_mehr_als_fuenf_faelle_gekappt_laut(probe):
    kw, calls, st = probe
    st["faelle"] = _faelle(7)
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet"
    assert [f["nr"] for f in e["faelle"]] == [1, 2, 3, 4, 5]
    assert "3 bis 5 Prüf-Fälle" in calls["auftrag"]
    assert "[holdout-probe] Fall-Schreiber lieferte 7 Fälle, genommen 5" in hp.meldezeilen(e)


def test_befund2_weniger_als_drei_faelle_laufen_laut(probe):
    kw, _, st = probe
    st["faelle"] = _faelle(2)
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet" and len(e["faelle"]) == 2
    assert ("[holdout-probe] Fall-Schreiber lieferte nur 2 Fälle (verlangt 3 bis 5)"
            in hp.meldezeilen(e))


def test_befund2_genau_drei_ohne_hinweis(probe):
    kw, _, st = probe
    st["faelle"] = _faelle(3)
    e = hp.fuehre_probe(**kw)
    assert not any("Fall-Schreiber lieferte" in z for z in hp.meldezeilen(e))


HAUPT = _REL_VORHABEN + "/bauplaene/BAUPLAN_Haupt.md"
HAUPT_ZIEL = "Jede Welle trifft das Hauptziel."


def test_befund3_hauptplan_nur_ziel_karte(probe):
    kw, calls, _ = probe
    root = kw["worktree"]
    (root / HAUPT).write_text(
        "# BAUPLAN — Haupt\n\n## Hans-Übersicht\n\nGEHEIM-TECHNIK Übersicht des "
        "Hauptplans.\n\n## Ziel-Karte\n\n**Z1:** " + HAUPT_ZIEL + "\n\n"
        "## Vision-Anker\n\nGEHEIM-VISION des Hauptplans.\n\n"
        "## Ebene B — Tech-Details\n\nGEHEIM-EBENE-B\n", encoding="utf-8")
    welle = _plan_text(root).replace(
        "# BAUPLAN — Probe\n\n",
        "# BAUPLAN — Probe\n\n**Stand:** 2026-10-22 · **Hauptplan:** "
        "[BAUPLAN_Haupt](BAUPLAN_Haupt.md)\n\n")
    kw["ausgangs_commit"] = kw["kopf_commit"] = _neuer_stand(root, welle, "mit haupt")
    kw["papiere"] = [PAPIER, HAUPT]
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    assert HAUPT_ZIEL in calls["auftrag"] and ZIEL in calls["auftrag"]
    assert "GEHEIM" not in calls["auftrag"]
    assert any("Hauptplan %s: nur die Ziel-Karte" % HAUPT in z for z in hp.meldezeilen(e))


def test_befund3_k2_waechter_entfernt_code_zeilen_laut(probe):
    kw, calls, _ = probe
    root = kw["worktree"]
    welle = _plan_text(root).replace(
        ZIEL + "\n\n", ZIEL + "\nDer Bau steckt in scripts/x.py und tests/test_x.py.\n"
        "Stand 7de4d2d51 ist gemeint.\nAm 20261022 ohne Code.\n\n", 1)
    kw["ausgangs_commit"] = kw["kopf_commit"] = _neuer_stand(root, welle, "code-zeile")
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    auftrag = calls["auftrag"].split("## Absichts-Material", 1)[1]
    assert "scripts/" not in auftrag and "7de4d2d51" not in auftrag
    assert "Am 20261022 ohne Code." in auftrag and ZIEL in auftrag
    # 3 = zwei eingefügte Zeilen + die Abnahme-Zeile (Prüfziffer = Hex), die im
    # Test-Papier innerhalb des Ziel-Karten-Abschnitts steht.
    assert "Prüfziffer" not in auftrag
    assert ("[holdout-probe] K2: 3 Zeilen mit Code-Bezug aus dem Absichts-Material "
            "entfernt") in hp.meldezeilen(e)


# --- Fix Konsumenten-Pfad-Probe: Ausführer-Wahl, Arbeitsbereich, Diagnose, Aufräumen

class _FakeEskalation:
    def __init__(self):
        self.slots = []

    def waehle(self, slot, *, ausschluss_familien=(),
               zusaetzliche_freigabe=None, kontingent,
               leer_merker_letzter_ausweg=False):
        self.slots.append((slot, tuple(ausschluss_familien),
                           zusaetzliche_freigabe, kontingent, leer_merker_letzter_ausweg))
        return SimpleNamespace(cli="opencode", model="zai/%s-kandidat" % slot,
                               startname="zai/%s-kandidat" % slot,
                               konto="test-konto", denkstufe=None,
                               grund="Test-Wahl " + slot, kontingent_bis=None)


def test_ausfuehrer_nimmt_bauer_slot_schreiber_pruefer(monkeypatch, tmp_path):
    # 4b: Die Naht ist waehle(), nicht der entfernte kandidaten()-Filter.
    import kontingent_stand
    stand = {"test": "Stand vor der Wahl"}
    monkeypatch.setattr(kontingent_stand, "lies", lambda: stand)
    fake = _FakeEskalation()
    monkeypatch.setitem(sys.modules, "eskalation", fake)
    gesehen = []
    monkeypatch.setattr(hp, "_adapter_lauf",
                        lambda prompt, **kw: gesehen.append(kw) or {"status": "ok"})
    hp._echter_ausfuehrer(tmp_path / "ausfuehrer", ["openai"])(
        [{"nr": 1}], kopie_vorher="v", kopie_nachher="n", fixture_root="f")
    hp._echter_schreiber(tmp_path)("auftrag", ausschluss_familien=["openai"])
    # Runde 4: ausdrueckliche Lockerung nur fuer den Ausfuehrer mitpruefen.
    assert fake.slots == [("bauer", ("openai",), {"recon"}, stand, True),
                          ("pruefer", ("openai",), None, stand, False)]
    assert gesehen[0]["ausfuehren"] is True
    assert gesehen[0]["rolle"] == "ks-recon-empirie"
    assert gesehen[0]["kandidat"]["model"] == "zai/bauer-kandidat"
    assert gesehen[0]["kandidat"]["wahl_grund"] == "Test-Wahl bauer"
    assert gesehen[1].get("ausfuehren", False) is False


def test_ausfuehrer_ohne_bauer_kandidat_laut(monkeypatch, tmp_path):
    import kontingent_stand
    monkeypatch.setattr(kontingent_stand, "lies", lambda: False)

    class Leer:
        @staticmethod
        def waehle(slot, *, ausschluss_familien=(),
                   zusaetzliche_freigabe=None, kontingent,
                   leer_merker_letzter_ausweg=False):
            assert leer_merker_letzter_ausweg is True
            assert slot == "bauer"
            assert ausschluss_familien == ("openai",)
            assert zusaetzliche_freigabe == {"recon"}
            assert kontingent is False
            return SimpleNamespace(model=None, kontingent_bis=None)

    monkeypatch.setitem(sys.modules, "eskalation", Leer)
    monkeypatch.setattr(hp, "_adapter_lauf",
                        lambda *a, **kw: pytest.fail("Start ohne Bau-Kandidat"))
    with pytest.raises(RuntimeError, match="kein bauer-Kandidat"):
        hp._echter_ausfuehrer(tmp_path, ["openai"])(
            [], kopie_vorher="v", kopie_nachher="n", fixture_root="f")


@pytest.mark.parametrize("cli,ausfuehren,rolle_da,erlaubnis_da", [
    ("opencode", True, True, False),
    ("agy", True, False, True),
    ("claude", True, False, True),
    ("pi", True, False, True),
    ("opencode", False, True, False),
    ("agy", False, False, False),
])
def test_adapter_argv_ausfuehrungs_recht(tmp_path, cli, ausfuehren, rolle_da,
                                         erlaubnis_da):
    argv = hp._adapter_argv(cli, "m/x", rolle="ks-recon-empirie",
                            prompt_datei=tmp_path / "p.md",
                            arbeit=tmp_path, ausfuehren=ausfuehren)
    assert ("--rolle" in argv) is rolle_da
    assert ("--erlaube-datei-schreiben" in argv) is erlaubnis_da
    assert argv[argv.index("--workspace-root") + 1] == str(tmp_path)
    assert argv[argv.index("--timeout") + 1] == "0"
    assert "--welle-id" not in argv and "--set-id" not in argv


def test_kopien_und_fixture_im_ausfuehrer_arbeitsbereich(probe):
    kw, _calls, _ = probe
    kw["kopie_bauer"] = None  # echter Weg: git worktree add
    gesehen = {}

    def ausfuehrer(faelle, *, kopie_vorher, kopie_nachher, fixture_root):
        gesehen.update(v=Path(kopie_vorher), n=Path(kopie_nachher), f=Path(fixture_root))
        assert (Path(kopie_vorher) / "fall.py").read_text(encoding="utf-8") == "wert = 0\n"
        assert (Path(kopie_nachher) / "fall.py").read_text(encoding="utf-8") == "wert = 1\n"
        return {"status": "ok", "grund": None, "modell": "opencode/zai/a", "dauer_s": 1,
                "urteile": [{"nr": 1, "vorher": "falsch", "nachher": "richtig"}]}
    kw["ausfuehrer"] = ausfuehrer
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    bereich = gesehen["f"].parent
    assert bereich.name == "ausfuehrer"
    assert gesehen["v"] == bereich / "vorher" and gesehen["n"] == bereich / "nachher"
    assert not bereich.exists()
    liste = _git(kw["worktree"], "worktree", "list")
    assert "vorher" not in liste and "nachher" not in liste


def test_adapter_lauf_unparsbar_traegt_roh_auszug(monkeypatch, tmp_path):
    roh = "A" * 5000 + "ENDE-OHNE-JSON"
    monkeypatch.setattr(hp.subprocess, "run", lambda argv, **kw: _Cp(_huelle(roh)))
    lauf = hp._adapter_lauf("a", kandidat={"cli": "opencode", "model": "openai/m"},
                            rolle="ks-recon-empirie", arbeit=tmp_path / "a",
                            schluessel="urteile", ausfuehren=True)
    assert (lauf["status"], lauf["run_status"]) == ("ausfall", "unparsbar")
    assert len(lauf["roh_auszug"]) == hp.ROH_AUSZUG_ZEICHEN
    assert lauf["roh_auszug"].endswith("ENDE-OHNE-JSON")


def test_adapter_lauf_ohne_huelle_traegt_stdout_und_stderr(monkeypatch, tmp_path):
    cp = _Cp("kaputt", 1)
    cp.stderr = "Traceback: Fehler am Ende"
    monkeypatch.setattr(hp.subprocess, "run", lambda argv, **kw: cp)
    lauf = hp._adapter_lauf("a", kandidat={"cli": "agy", "model": "agy/g"},
                            rolle="ks-recon-empirie", arbeit=tmp_path / "a",
                            schluessel="urteile", ausfuehren=True)
    assert lauf["run_status"] == "keine_huelle"
    assert lauf["roh_auszug"] == "kaputt"
    assert lauf["stderr_auszug"].endswith("Fehler am Ende")


def test_ausfuehrer_unparsbar_diagnose_im_ergebnis_kurz_laut(probe):
    kw, _calls, _ = probe
    kw["ausfuehrer"] = lambda faelle, **k: {
        "status": "ausfall", "run_status": "unparsbar", "grund": "x",
        "modell": "agy/agy/g", "dauer_s": 9.9, "roh_auszug": "ROH-TEXT-DES-MODELLS",
        "stderr_auszug": ""}
    e = hp.fuehre_probe(**kw)
    assert (e["status"], e["grund"]) == ("nicht_beantwortet",
                                         "Ausfall Ausführer (unparsbar)")
    assert e["diagnose"][0]["rolle"] == "Ausführer"
    assert e["diagnose"][0]["roh_auszug"] == "ROH-TEXT-DES-MODELLS"
    zeilen = hp.meldezeilen(e)
    assert not any("ROH-TEXT-DES-MODELLS" in z for z in zeilen)
    assert any("Diagnose Ausführer (run_status unparsbar" in z for z in zeilen)
    assert any(z.startswith("[holdout-probe] Ergebnis: ") for z in zeilen)
    abgelegt = json.loads(Path(e["ergebnis_pfad"]).read_text(encoding="utf-8"))
    assert abgelegt["diagnose"][0]["roh_auszug"] == "ROH-TEXT-DES-MODELLS"


def test_entferne_baum_mit_schreibgeschuetzter_datei(tmp_path):
    import os
    import stat
    baum = tmp_path / "baum" / ".git" / "objects"
    baum.mkdir(parents=True)
    datei = baum / "ab"
    datei.write_text("x", encoding="utf-8")
    os.chmod(datei, stat.S_IREAD)
    assert hp._entferne_baum(tmp_path / "baum") is True
    assert not (tmp_path / "baum").exists()


def test_arbeitsordner_mit_schreibschutz_vollstaendig_weg(probe, tmp_path):
    import os
    import stat
    kw, _calls, _ = probe

    def fixture_bauer(ziel):
        objekte = Path(ziel) / ".git" / "objects"
        objekte.mkdir(parents=True)
        (objekte / "pack").write_text("x", encoding="utf-8")
        os.chmod(objekte / "pack", stat.S_IREAD)
        return Path(ziel)
    kw["fixture_bauer"] = fixture_bauer
    e = hp.fuehre_probe(**kw)
    assert e["status"] == "ausgewertet", e
    assert not any("Arbeitsordner nicht vollständig entfernt" in h for h in e["hinweise"])
    assert [p for p in tmp_path.glob("ks_holdout_*") if p.name != "ks_holdout_ablage"] == []


def test_arbeitsordner_rest_bleibt_laut(probe, monkeypatch):
    kw, _calls, _ = probe
    monkeypatch.setattr(hp, "_entferne_baum", lambda pfad: False)
    e = hp.fuehre_probe(**kw)
    assert any("Arbeitsordner nicht vollständig entfernt" in z for z in hp.meldezeilen(e))

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.


def test_echter_bestaetiger_import_ohne_conftest_pfad(tmp_path):
    """#3392 S48: Im echten Aufruf (`python scripts/holdout_probe.py`) steht nur
    scripts/ auf sys.path; tests/conftest.py legt die Repo-Wurzel zusaetzlich
    hinein und verdeckte so das fehlende `utils`. Der Unterprozess hat bewusst
    nur scripts/ (`-I`: weder CWD noch PYTHONPATH); nur das Modell-Kommando
    wird ersetzt, der Import von utils und der Auftrag laufen echt."""
    skripte = Path(hp.__file__).resolve().parent
    code = (
        "import sys, subprocess\n"
        "sys.path.insert(0, %r)\n"
        "import holdout_probe as hp\n"
        "class Cp:\n"
        "    returncode = 0\n"
        "    stdout = '=== Gegencheck-Befund ===\\n[opencode/openai/x] Verdikt: GO\\n'\n"
        "    stderr = ''\n"
        "hp.subprocess.run = lambda argv, **kw: Cp()\n"
        "e = hp._echter_bestaetiger(%r, 'claude')('Fund mit Beleg')\n"
        "print(e['urteile'][0]['verdikt'])\n"
    ) % (str(skripte), str(tmp_path))
    cp = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                        cwd=str(tmp_path), **verborgen_kwargs())
    assert cp.returncode == 0, cp.stderr
    assert cp.stdout.strip().splitlines()[-1] == "GO", cp.stdout + cp.stderr
