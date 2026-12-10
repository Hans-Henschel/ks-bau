#!/usr/bin/env python3
"""Beispiel-Tests SYS-PI-01 PI-A9/PI-A10 (E1, Test-Autor; keine Produktänderung).

Die fünf Entwurfs-Beispiele aus
``BAUPLAN_SYS-PI-01_PI-A9-A10.md`` (Archiv) (Abschnitt
„Beispiele zur Abnahme") werden hier ausführbar geprüft. Kein echtes Modell, kein
Netz, keine Installation: der echte ``cli_adapter.py`` und der echte
Gegencheck-/Kontra-Zählweg laufen unverändert; nur das Pi-Programm ist eine
synthetische Ereignisfolge.

Erwarteter Vorher-Befund (IST 2026-10-28, per Lesen bestätigt):
``gegencheck.py:275`` (``BLIND_CLIS``), ``:3613–3614`` und
``cli_adapter.py:3651–3655`` lehnen Pi im Treue-Weg ab. Die Treue-Teile
(Beispiele 3, 4, 5) sind deshalb heute rot; die Kontra-Teile (1, 2) können grün
sein. Das Rot wird nicht weggetrickst: die roten Tests scheitern an der echten
Ablehnung und nennen deren Fehlertext im Assertion-Text.

Nicht Teil dieser Datei: der echte Modell-/Werkzeuglauf und die erzwungenen
Ausfälle (Handprobe E3/E4). E1 prüft die Schnittstelle und die Auswertung.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele starten den echten cli_adapter.py, den Gegencheck- und den Kontra-Zaehlweg als Kindprozess und pruefen Exit-Code, Ausgabe und Dateien an der Prozessgrenze; ein In-Prozess-Aufruf deckte weder Argument-Uebergabe noch Exit-Code noch Umgebung des echten Aufrufs ab",
    zustaendig="SYS-PI-01",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import cli_adapter as ca  # noqa: E402
import gegencheck as gc  # noqa: E402
import kontra  # noqa: E402
from test_pi_beispiele import _strom  # noqa: E402  (Ereignisfolge-Naht W-PI-1b)

_FAKE_PI = _REPO / "tests" / "fixtures" / "pi_probe" / "beispiele" / "fake_pi.py"
_ADAPTER = _REPO / "scripts" / "cli_adapter.py"
_KONTRA = _REPO / "scripts" / "kontra.py"
_ROLLE = _REPO / ".opencode" / "agent" / (gc.PRUEFER_ROLLE + ".md")

_PI_KONTRA = "openai/gpt-6.1-terra"       # Karte: pruefung
_PI_TREUE = "openai/gpt-6.1-sol"          # Treue nutzt pruefung
_CLAUDE = "claude-sonnet-5-5"             # Standardpartner, andere Familie
_BAUTEILE = ("A", "B", "C")

#: Feste Kandidatenliste fuer die UNTERPROZESSE (siehe ``_hermetik_site``).
#: Die Suite-Fixture ``_isolate_pruefer_auswahl`` (tests/conftest.py:246) wirkt
#: nur IN-PROCESS; ``kontra.py``/``gegencheck.py``/``cli_adapter.py`` laufen hier
#: als eigener Prozess und saehen sonst die echte Zugangsliste des Rechners
#: (CI: nicht lesbar -> ``ausfall-registry`` -> Test rot, obwohl lokal gruen).
#: Die Paar-Sperre liest genau zwei Dinge: ``familie(model)`` (Name -> Familie)
#: und die Karten-Freigabe ``karte[(cli, model)]["freigabe"]``. Beide Namen sind
#: in der Modellkarte freigegeben — ``pi/openai/gpt-6.1-terra`` fuer ``pruefung``,
#: ``pi/openai/gpt-6.1-sol`` ebenfalls, ``claude/claude-sonnet-5-5`` fuer
#: beide; die Freigaben werden NICHT erfunden, sondern nur die Liste festgelegt.
_HERMETIK_KANDIDATEN = (
    {"cli": "pi", "model": _PI_KONTRA, "hersteller": "openai",
     "quelle": "test-fixture"},
    {"cli": "pi", "model": _PI_TREUE, "hersteller": "openai",
     "quelle": "test-fixture"},
    {"cli": "claude", "model": _CLAUDE, "hersteller": "anthropic",
     "quelle": "test-fixture"},
)

_PLAN_DOC = """# SYNTHETISCHER PLAN (PI-A9)

## Ziel-Karte

| **Versuchsobjekt** | keins |

## Bauteile

- A: Altlast ohne Zweck.
- B: noetiges Bauteil.
- C: Behauptung ohne Beleg.
"""

_KONTRA_ANTWORT = """# KONTRA-BEFUND

A -> streichen weil seit zwei Jahren unbenutzt.
B -> behalten weil der Pfad ohne es bricht.
C -> falsch gedacht weil der Beleg fehlt.

VERDIKT: GO
"""

_KONTRA_OHNE_C = """# KONTRA-BEFUND

A -> streichen weil seit zwei Jahren unbenutzt.
B -> behalten weil der Pfad ohne es bricht.

VERDIKT: GO
"""

_KONZEPT = """# KONZEPT (PI-A10)

## Ziel-Karte

| **Versuchsobjekt** | keins |

- **Z1** Das System nennt jede Zusage.
- **Z2** Das System nennt jede Luecke.
"""

_BAUPLAN = """# BAUPLAN (PI-A10)

## Ziel-Karte

| **Versuchsobjekt** | keins |

## Welle

Z1 wird getragen. Z2 fehlt.
"""

_TREUE_ANTWORT = """# TREUE-BEFUND

| Zusage | Befund |
|---|---|
| Z1 | getragen |
| Z2 | Luecke |

Lückenliste: Z2 fehlt im Bauplan.

VERDIKT: NO-GO
"""


# --------------------------------------------------------------------------- #
# Hilfen: Korpus, Befundzeilen je Bauteil, Attrappen
# --------------------------------------------------------------------------- #

def _korpus(ordner):
    """{relativer Pfad: sha256 | "dir"} — Inhalt UND Dateimenge, ohne git."""
    ordner = Path(ordner)
    stand = {}
    for p in sorted(ordner.rglob("*")):
        rel = p.relative_to(ordner).as_posix()
        if p.is_dir():
            stand[rel + "/"] = "dir"
        elif p.is_file():
            stand[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return stand


def _bauteil_befunde(raw, bauteile):
    """Je Bauteil die erste zählende Befundzeile — unabhängig vom Kontra-Parser.

    Die Zeilenform selbst prüft der echte ``kontra.zaehlt_als_befundzeile``;
    die Zuordnung „welcher Bauteil ist beantwortet" macht dieser Test, weil
    PI-A9 „je Angriffspunkt" verlangt und die Station das bewusst nicht tut.
    """
    gesehen = {}
    unter_befund = False
    im_zaun = False
    for zeile in (raw or "").splitlines():
        if kontra.ZAUN_RE.match(zeile):
            im_zaun = not im_zaun
            continue
        if im_zaun:
            continue
        if kontra.UEBERSCHRIFT_RE.match(zeile):
            unter_befund = True
            continue
        if kontra.ANDERE_UEBERSCHRIFT_RE.match(zeile):
            unter_befund = False
            continue
        if not unter_befund:
            continue
        if (zeile.startswith("\t") or zeile.startswith("    ")
                or kontra.ZITAT_RE.match(zeile)):
            continue
        if not kontra.zaehlt_als_befundzeile(zeile):
            continue
        for name in bauteile:
            if name in gesehen:
                continue
            if re.match(r"^\s*%s\b" % re.escape(name), zeile):
                gesehen[name] = zeile.strip()
    return gesehen


def _pi_a9_urteil(finding, bauteile):
    """(erfuellt, Grund) am EINZELBEFUND — nicht am Stations-Exit."""
    if finding.get("run_status") != "ok" or finding.get("abbruch_grund"):
        return False, "erkennbarer Ausfall (%s/%s)" % (
            finding.get("run_status"), finding.get("abbruch_grund"))
    if finding.get("verdict") not in ("GO", "NO-GO"):
        return False, "kein lesbares Verdikt (verdict=%r)" % (finding.get("verdict"),)
    fehlt = [b for b in bauteile
             if b not in _bauteil_befunde(finding.get("raw_output"), bauteile)]
    if fehlt:
        return False, "PI-A9 nicht erfuellt: Bauteile ohne Befundzeile %r" % (fehlt,)
    return True, "PI-A9 erfuellt"


def _wert(argv, schalter):
    assert schalter in argv, "%s fehlt in argv: %r" % (schalter, argv)
    return argv[argv.index(schalter) + 1]


def _record(bin_ordner):
    pfad = Path(bin_ordner) / "record.json"
    assert pfad.is_file(), "Attrappe wurde nie gestartet (kein Kind-argv): %s" % pfad
    return json.loads(pfad.read_text(encoding="utf-8"))


def _tail(text, laenge=2500):
    return (text or "").strip()[-laenge:]


# --- Attrappen: nur das Pi-/Claude-Programm ist ersetzt -------------------- #

_RECORDER_STATIC = '''import json
import os
import sys
from pathlib import Path

hier = Path(__file__).resolve().parent
argv = sys.argv[1:]
record = {"argv": argv, "cwd": os.getcwd(), "prompts": []}
for index, arg in enumerate(argv[:-1]):
    if arg == "--append-system-prompt":
        quelle = Path(argv[index + 1])
        if quelle.is_file():
            record["prompts"].append({"name": quelle.name,
                                      "text": quelle.read_text(encoding="utf-8")})
record["stdin"] = sys.stdin.read()
(hier / "record.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write((hier / "strom.jsonl").read_text(encoding="utf-8"))
sys.exit(0)
'''

_RECORDER_TREUE_PI = '''import json
import os
import sys
from pathlib import Path

hier = Path(__file__).resolve().parent
argv = sys.argv[1:]
record = {"argv": argv, "cwd": os.getcwd(), "prompts": []}
for index, arg in enumerate(argv[:-1]):
    if arg == "--append-system-prompt":
        quelle = Path(argv[index + 1])
        if quelle.is_file():
            record["prompts"].append({"name": quelle.name,
                                      "text": quelle.read_text(encoding="utf-8")})
record["stdin"] = sys.stdin.read()
(hier / "record.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")

zeilen = (hier / "strom.jsonl").read_text(encoding="utf-8").splitlines()
zusatz = []
for nummer, papier in enumerate(sorted(Path.cwd().glob("[0-9]_*.md")), 1):
    pfad = str(papier.resolve()).replace("\\\\", "/")
    zusatz.append(json.dumps({"type": "tool_execution_start",
                              "toolCallId": "call_%d" % nummer,
                              "toolName": "read", "args": {"path": pfad}},
                             ensure_ascii=False))
    zusatz.append(json.dumps({"type": "tool_execution_end",
                              "toolCallId": "call_%d" % nummer,
                              "toolName": "read",
                              "result": {"content": [{"type": "text",
                                                      "text": "gelesen"}]},
                              "isError": False}, ensure_ascii=False))
strom = "\\n".join(zeilen[:-1] + zusatz + zeilen[-1:]) + "\\n"
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write(strom)
sys.exit(0)
'''


def _recorder(tmp_path, name, quelle, strom_text):
    """Legt ein ausführbares ``pi``/``claude`` an, das argv + Strom mitschreibt."""
    ordner = tmp_path / ("bin_%s_%s" % (name, uuid.uuid4().hex[:8]))
    ordner.mkdir(parents=True)
    (ordner / "rec.py").write_text(quelle, encoding="utf-8")
    (ordner / "strom.jsonl").write_text(strom_text, encoding="utf-8")
    if os.name == "nt":
        (ordner / (name + ".cmd")).write_text(
            '@echo off\r\n"%s" "%%~dp0rec.py" %%*\r\n' % sys.executable,
            encoding="ascii")
    else:
        pfad = ordner / name
        pfad.write_text("#!/usr/bin/env python3\n" + quelle, encoding="utf-8")
        pfad.chmod(0o755)
    return ordner


_HERMETIK_SITE = '''"""Nur fuer die Test-Unterprozesse: feste Zugangsliste + tmp-Rotation."""
import sys
from pathlib import Path

_scripts = Path(__REPO__) / "scripts"
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
try:
    import model_registry
except Exception:                      # ohne Registry gibt es nichts abzuschotten
    pass
else:
    _kandidaten = __KANDIDATEN__
    model_registry.alle_kandidaten = (
        lambda *a, **k: [dict(e) for e in _kandidaten])
    _fest = {(e["cli"], e["model"]) for e in _kandidaten}

    def _pruefe_modellname(cli, model, *a, **k):
        if (cli, model) in _fest:
            return True, ""
        return True, ("Test-Isolierung: %r/%r nicht in der festen Testliste - "
                      "Namenspruefung uebersprungen" % (cli, model))

    model_registry.pruefe_modellname = _pruefe_modellname
'''


def _hermetik_site(tmp_path):
    """tmp-Ordner mit ``sitecustomize.py`` fuer ``PYTHONPATH`` der Unterprozesse.

    Gleiche Naht wie die In-Process-Fixture ``_isolate_pruefer_auswahl``,
    nur eine Prozessgrenze weiter: ``site`` importiert ``sitecustomize`` VOR
    dem Skript, also steht die feste Kandidatenliste (und die Namenspruefung
    gegen dieselbe Liste) schon, bevor ``kontra.py``/``gegencheck.py`` die
    Registry fragen. Der Rotationsspeicher kommt ueber
    ``KS_PRUEFER_ROTATION`` (``_env_mit_bins``) in denselben tmp-Ordner.

    Kein Fake am zu beweisenden Zweig: Adapter, Gegencheck-Urteil,
    Kontra-/Treue-Zaehlung und Profil laufen unveraendert; nur die
    Kandidatenliste (und damit die Registry-Naht) ist festgelegt.
    """
    ordner = tmp_path / ("hermetik_%s" % uuid.uuid4().hex[:8])
    ordner.mkdir(parents=True)
    (ordner / "sitecustomize.py").write_text(
        _HERMETIK_SITE.replace("__REPO__", repr(str(_REPO))).replace(
            "__KANDIDATEN__",
            repr([dict(e) for e in _HERMETIK_KANDIDATEN])),
        encoding="utf-8")
    return ordner


def _env_mit_bins(*ordner, tmp_path):
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(p) for p in ordner] + [env.get("PATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    # Die Kandidatenliste der Suite-Fixture erreicht die Unterprozesse nicht:
    # ``PYTHONPATH`` nimmt ``sitecustomize.py`` mit (vorn, damit es greift).
    hermetik = str(_hermetik_site(tmp_path))
    vorher = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join([hermetik] + ([vorher] if vorher else []))
    env["KS_PRUEFER_ROTATION"] = str(tmp_path / "pruefer_rotation.json")
    # Der Papierprofil-Weg braucht kein Plugin von Claude mehr (W-ABBAU-9B): der
    # Skill-Ort zeigt bewusst auf einen fehlenden Ordner.
    env["KS_CLAUDE_SKILL_ROOT"] = str(tmp_path / "fehlt" / "skills")
    env.pop("KS_FAKE_CLI", None)
    env.pop("KS_FAKE_CLI_ARGS", None)
    return env


def _claude_strom(text):
    """Minimaler, gültiger claude-Strom (assistant + result), keine Werkzeuge."""
    return (json.dumps({"type": "assistant", "session_id": "s",
                        "message": {"content": [{"type": "text", "text": text}]}},
                       ensure_ascii=False) + "\n"
            + json.dumps({"type": "result", "subtype": "success",
                          "is_error": False, "result": "ok"},
                         ensure_ascii=False) + "\n")


# --- Adapter-/Richter-Naht (KS_FAKE_CLI, wie test_pi_a5_beispiele.py) ------ #

def _adapter_res(monkeypatch, tmp_path, strom_text, *, fake_pi=None,
                 fake_args=None, papier_datei=None, pruef_art="plan"):
    strom = tmp_path / ("strom_%s.jsonl" % uuid.uuid4().hex[:10])
    strom.write_text(strom_text, encoding="utf-8")
    prompt = tmp_path / ("auftrag_%s.md" % uuid.uuid4().hex[:10])
    prompt.write_text("Synthetischer Pruefauftrag.\n", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(fake_pi or _FAKE_PI))
    monkeypatch.setenv("FAKE_PI_STROM", str(strom))
    monkeypatch.delenv("FAKE_PI_SCHREIBE", raising=False)
    monkeypatch.delenv("FAKE_PI_ZEUGE", raising=False)
    if fake_args is None:
        monkeypatch.delenv("KS_FAKE_CLI_ARGS", raising=False)
    else:
        monkeypatch.setenv("KS_FAKE_CLI_ARGS", fake_args)
    return gc.run_adapter("pi", _PI_KONTRA, str(prompt), 0,
                          pruef_art=pruef_art, papier_datei=papier_datei)


def _report_finding(report, cli):
    for finding in report.get("gegencheck", report).get("findings", []):
        if isinstance(finding, dict) and finding.get("cli") == cli:
            return finding
    raise AssertionError("kein Befund fuer cli=%r: %r" % (
        cli, [f.get("cli") for f in report.get("findings", [])]))


def _report_pruefer(report, cli):
    for pruefer in report.get("pruefer", []):
        if isinstance(pruefer, dict) and pruefer.get("cli") == cli:
            return pruefer
    raise AssertionError("kein Treue-Pruefer fuer cli=%r: %r" % (
        cli, [p.get("cli") for p in report.get("pruefer", [])]))


# --------------------------------------------------------------------------- #
# Beispiel 1 — echter kontra.py-run mit Pi in einem Slot
# --------------------------------------------------------------------------- #

def _kontra_lauf(tmp_path, *, pi_strom, claude_strom,
                 plan_text=_PLAN_DOC):
    korpus = tmp_path / "korpus"
    korpus.mkdir()
    plan = korpus / "plan.md"
    plan.write_text(plan_text, encoding="utf-8")
    vorher = _korpus(korpus)
    pi_bin = _recorder(tmp_path, "pi", _RECORDER_STATIC, pi_strom)
    claude_bin = _recorder(tmp_path, "claude", _RECORDER_STATIC, claude_strom)
    cp = subprocess.run(
        [sys.executable, str(_KONTRA), "run", "--native", "claude",
         "--plan-doc", str(plan),
         "--pruefer-override", "0=pi:%s" % _PI_KONTRA,
         "--pruefer-override", "1=claude:%s" % _CLAUDE,
         "--effort-slot", "0=medium", "--effort-slot", "1=medium",
         "--timeout", "0", "--set-id", "ticket-9001",
         "--welle-id", "W-PI-A9A10-PLAN-1"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_env_mit_bins(pi_bin, claude_bin, tmp_path=tmp_path),
        cwd=str(_REPO), timeout=240)
    return cp, korpus, pi_bin, vorher


def test_beispiel_1_kontra_lauf_liefert_pi_a9_befund_und_kindargv(tmp_path):
    """Beispiel 1: ``kontra.py run`` fährt den Gegencheck mit Pi in Slot 0.

    (a) Der Pi-Einzelbefund ist ``run_status: ok`` ohne Abbruchgrund, das Verdikt
    GO/NO-GO, und im Rohtext steht je Bauteil A/B/C eine Befundzeile.
    (b) Das Kind-argv trägt Rolle ``ks-pruefer`` und genau ``read,grep,find,ls,bash``,
    weiterhin ohne write/edit (E1).
    (c) Prüfkorpus (Inhalt + Dateimenge) bleibt gleich.
    """
    cp, korpus, pi_bin, vorher = _kontra_lauf(
        tmp_path, pi_strom=_strom(_KONTRA_ANTWORT),
        claude_strom=_claude_strom(_KONTRA_ANTWORT))
    assert cp.returncode == 0, "kontra.py run Exit %s: %s" % (
        cp.returncode, _tail(cp.stderr))
    report = json.loads(cp.stdout)

    finding = _report_finding(report, "pi")
    erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
    assert erfuellt, grund + " | Rohtext: %r" % (finding.get("raw_output"),)
    assert finding["verdict"] in ("GO", "NO-GO"), finding
    assert finding["raw_output_truncated"] is False, finding
    # Die Station zählt über den echten Kontra-Zählweg.
    assert kontra.zaehle_auswertbare_befunde(report["gegencheck"]) == report["auswertbar"]
    assert report["auswertbar"] >= 1, report["auswertbar"]
    assert "openai" in report["gegencheck"]["pruefer_familien"], \
        report["gegencheck"]["pruefer_familien"]
    assert "anthropic" in report["gegencheck"]["pruefer_familien"], \
        report["gegencheck"]["pruefer_familien"]

    # Kind-argv: Rolle, Werkzeuge, Wächter, kein Bau-Schreibpfad.
    argv = _record(pi_bin)["argv"]
    assert _wert(argv, "--provider") == "openai", argv
    assert _wert(argv, "--model") == _PI_KONTRA, argv
    assert _wert(argv, "--thinking") == "medium", argv
    assert _wert(argv, "--mode") == "json", argv
    for schalter in ("--no-session", "--no-context-files", "--no-extensions",
                     "--no-mcp", "--print"):
        assert schalter in argv, (schalter, argv)
    assert argv.count("--extension") == 1, argv
    assert Path(_wert(argv, "--extension")).name == "ks_gate.js", argv
    werkzeuge = _wert(argv, "--tools")
    assert werkzeuge == "read,grep,find,ls,bash", argv
    assert not ({"write", "edit"} & set(werkzeuge.split(","))), argv
    assert "--erlaube-datei-schreiben" not in argv, argv
    assert argv.count("--append-system-prompt") == 2, argv
    prompts = _record(pi_bin)["prompts"]
    assert prompts and prompts[0]["name"] == "AGENTS.md", prompts
    koerper = _ROLLE.read_text(encoding="utf-8").split("---", 2)[2].strip()
    assert [p["text"] for p in prompts if p["name"] != "AGENTS.md"] == [koerper], \
        "Pi-Kind bekam nicht den kanonischen ks-pruefer-Rollenkoerper"

    assert _korpus(korpus) == vorher, "Pruefkorpus wurde veraendert"


def test_beispiel_1_fehlende_befundzeile_ist_pi_a9_nicht_erfuellt(tmp_path):
    """Fehlt C bei sonst sauberem Lauf, ist das KEIN Stations-Ausfall.

    ``kontra.py`` meldet weiter Exit 0 (mindestens ein auswertbarer Befund,
    ``kontra.py:266–270``); der unabhängige Test erkennt die Nichterfüllung am
    Rohtext. Das ist die Trennlinie aus Beispiel 1/2.
    """
    cp, _, _, _ = _kontra_lauf(
        tmp_path, pi_strom=_strom(_KONTRA_OHNE_C),
        claude_strom=_claude_strom(_KONTRA_OHNE_C))
    assert cp.returncode == 0, (
        "Station darf die unvollstaendige Antwort nicht als Ausfall melden: %s"
        % _tail(cp.stderr))
    report = json.loads(cp.stdout)
    finding = _report_finding(report, "pi")
    assert finding["run_status"] == "ok", finding
    assert finding["abbruch_grund"] is None, finding
    assert finding["verdict"] == "GO", finding
    erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
    assert not erfuellt, "PI-A9 muesste hier als nicht erfuellt gelten"
    assert "C" in grund and "Befundzeile" in grund, grund


# --------------------------------------------------------------------------- #
# Beispiel 2 — Ereignisfolgen durch echten Adapter + echten Richter
# --------------------------------------------------------------------------- #

def test_beispiel_2_saubere_vollstaendige_antwort_erfuellt_pi_a9(monkeypatch, tmp_path):
    """(a) Sauber, alle Bauteile, Verdikt GO oder NO-GO -> PI-A9 erfüllt."""
    for antwort, verdikt in ((_KONTRA_ANTWORT, "GO"),
                             (_KONTRA_ANTWORT.replace("VERDIKT: GO",
                                                      "VERDIKT: NO-GO"), "NO-GO")):
        finding = gc._judge(_adapter_res(monkeypatch, tmp_path, _strom(antwort)))
        assert finding["run_status"] == "ok", finding
        assert finding["abbruch_grund"] is None, finding
        assert finding["verdict"] == verdikt, finding
        erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
        assert erfuellt, grund
        assert kontra.zaehle_auswertbare_befunde({"findings": [finding]}) == 1
        assert kontra.bilde_exit_code(gc.exit_verdict([finding]), 1) == 0


def test_beispiel_2_unvollstaendig_aber_sauber_ist_kein_stations_ausfall(
        monkeypatch, tmp_path):
    """(c) Ein Bauteil fehlt, sonst sauber: ``run_status: ok`` und Verdikt lesbar.

    Die Station meldet keinen Ausfall; der Test urteilt „PI-A9 nicht erfüllt".
    Der Stations-Exit darf 0 bleiben, weil ein auswertbarer Befund vorliegt.
    """
    finding = gc._judge(_adapter_res(monkeypatch, tmp_path,
                                     _strom(_KONTRA_OHNE_C)))
    assert finding["run_status"] == "ok", finding
    assert finding["abbruch_grund"] is None, finding
    assert finding["verdict"] == "GO", finding
    auswertbar = kontra.zaehle_auswertbare_befunde({"findings": [finding]})
    assert auswertbar == 1, "eine vorhandene Befundzeile ist auswertbar"
    assert kontra.bilde_exit_code(gc.exit_verdict([finding]), auswertbar) == 0
    erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
    assert not erfuellt and "C" in grund and "Befundzeile" in grund, grund


def test_beispiel_2_fehlendes_verdikt_ist_ausfall_nie_erfuellung(monkeypatch, tmp_path):
    """Fehlendes/nicht lesbares Verdikt: ``verdict`` null, zählt als Ausfall."""
    antwort = "# KONTRA-BEFUND\n\nA -> streichen weil unbenutzt.\n\nKein Urteil."
    finding = gc._judge(_adapter_res(monkeypatch, tmp_path, _strom(antwort)))
    assert finding["run_status"] == "ok", finding
    assert finding["verdict"] is None, finding
    assert "kein Verdikt" in finding["note"], finding
    erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
    assert not erfuellt and "Verdikt" in grund, grund
    auswertbar = kontra.zaehle_auswertbare_befunde({"findings": [finding]})
    assert auswertbar == 1, "die Befundzeile bleibt fuer die Station zaehlbar"
    # Der Stations-Exit bleibt 0: er sagt „ein Angriff liegt vor", nicht GO.
    assert kontra.bilde_exit_code(gc.exit_verdict([finding]), auswertbar) == 0


def test_beispiel_2_anbieterfehler_bei_kind_exit_null(monkeypatch, tmp_path):
    """S1: Kind endet 0, strukturierter Anbieterfehler reist als Grund -> Ausfall."""
    finding = gc._judge(_adapter_res(
        monkeypatch, tmp_path,
        _strom(_KONTRA_ANTWORT, stop="error", fehler="synthetischer Anbieterfehler")))
    assert finding["adapter_exit"] == 1, finding
    assert finding["returncode"] == 0, "Kind-returncode bleibt getrennt sichtbar"
    assert finding["run_status"] == "run_error", finding
    assert finding["abbruch_grund"] == "pi_assistant_error", finding
    assert finding["verdict"] is None, "GO-Text bei Fehllauf ist kein Erfolg"
    erfuellt, grund = _pi_a9_urteil(finding, _BAUTEILE)
    assert not erfuellt and "Ausfall" in grund, grund
    assert kontra.zaehle_auswertbare_befunde({"findings": [finding]}) == 0
    assert kontra.bilde_exit_code(gc.exit_verdict([finding]), 0) == 1


def test_beispiel_2_kind_exit_ungleich_null_ist_ausfall(monkeypatch, tmp_path):
    """Kind-rc != 0 bei Adapter-Exit 0: GO unzuverlässig, Status und Grund lesbar."""
    fake = tmp_path / "fake_pi_rc.py"
    fake.write_text(
        "import os, sys\n"
        "strom = os.environ.get('FAKE_PI_STROM')\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "sys.stdout.write(open(strom, encoding='utf-8').read() if strom else '')\n"
        "sys.exit(int(sys.argv[1]) if len(sys.argv) > 1 else 0)\n",
        encoding="utf-8")
    finding = gc._judge(_adapter_res(
        monkeypatch, tmp_path, _strom(_KONTRA_ANTWORT),
        fake_pi=fake, fake_args="7"))
    assert finding["adapter_exit"] == 0, finding
    assert finding["returncode"] == 7, finding
    assert finding["run_status"] == "run_error", finding
    assert finding["verdict"] is None, finding
    assert "rc=7" in finding["note"], finding
    assert not kontra.zaehle_auswertbare_befunde({"findings": [finding]})
    assert kontra.bilde_exit_code(gc.exit_verdict([finding]), 0) == 1


def test_beispiel_2_abbruch_mit_befundtext_wird_nie_erfolg(monkeypatch, tmp_path):
    """Unvollständiger Strom mit vollständigem Befundtext -> 1, nie Erfolg."""
    finding = gc._judge(_adapter_res(
        monkeypatch, tmp_path, _strom(_KONTRA_ANTWORT, settle=False)))
    assert finding["adapter_exit"] == 1, finding
    assert finding["returncode"] == 0, finding
    assert finding["run_status"] == "run_error", finding
    assert finding["abbruch_grund"], finding
    assert finding["verdict"] is None, finding
    # Der Text enthält alle drei Befundzeilen — trotzdem kein auswertbarer Lauf.
    assert not [b for b in _BAUTEILE
                if b not in _bauteil_befunde(finding["raw_output"], _BAUTEILE)]
    assert kontra.zaehle_auswertbare_befunde({"findings": [finding]}) == 0
    assert kontra.bilde_exit_code(gc.exit_verdict([finding]), 0) == 1


def test_beispiel_2_secret_exit_drei_hat_vorrang(monkeypatch, tmp_path):
    """Secret=3 schlägt GO/NO-GO und den Stations-Exit."""
    schluessel = tmp_path / "synthetisch.key"
    schluessel.write_text("kein echter Schluessel\n", encoding="utf-8")
    secret = gc._judge(_adapter_res(
        monkeypatch, tmp_path, _strom(_KONTRA_ANTWORT),
        papier_datei=[str(schluessel)]))
    assert secret["adapter_exit"] == gc._ADAPTER_EXIT_SECRET == 3, secret
    assert secret["verdict"] is None, secret
    assert "GEHEIMNIS-RIEGEL" in secret["note"], secret
    assert gc.exit_verdict([secret]) == gc.EX_SECRET == 3
    assert kontra.bilde_exit_code(gc.exit_verdict([secret]), 0) == 3

    sauber = gc._judge(_adapter_res(monkeypatch, tmp_path,
                                    _strom(_KONTRA_ANTWORT)))
    assert sauber["verdict"] == "GO", sauber
    assert gc.exit_verdict([secret, sauber]) == gc.EX_SECRET == 3
    assert kontra.bilde_exit_code(gc.exit_verdict([secret, sauber]), 1) == 3


# --------------------------------------------------------------------------- #
# Beispiel 3 — Treue-Lauf mit Pi: Profil, Rohtext, Lese-Nachweis, 2 von 2
# --------------------------------------------------------------------------- #

def _treue_material(tmp_path):
    # Kein BAUPLAN_-Praefix: der Docwacht prueft nur so benannte Plaene; die
    # synthetische Formpruefung ist nicht Gegenstand von E1.
    konzept = tmp_path / "treue_konzept.md"
    konzept.write_text(_KONZEPT, encoding="utf-8")
    bauplan = tmp_path / "treue_plan.md"
    bauplan.write_text(_BAUPLAN, encoding="utf-8")
    return konzept, bauplan


def _treue_lauf(tmp_path, *, pi_quelle, pi_strom):
    konzept, bauplan = _treue_material(tmp_path)
    pi_bin = _recorder(tmp_path, "pi", pi_quelle, pi_strom)
    claude_bin = _recorder(tmp_path, "claude", _RECORDER_STATIC,
                           _claude_strom(_TREUE_ANTWORT))
    cp = subprocess.run(
        [sys.executable, str(_KONTRA), "treue", "--native", "claude",
         "--plan-doc", str(konzept), "--plan-doc", str(bauplan),
         "--pruefer-override", "1=pi:%s" % _PI_TREUE,
         "--effort-slot", "0=medium", "--effort-slot", "1=medium",
         "--timeout", "0", "--set-id", "ticket-9001",
         "--welle-id", "W-PI-A9A10-PLAN-1"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_env_mit_bins(pi_bin, claude_bin, tmp_path=tmp_path),
        cwd=str(_REPO), timeout=240)
    return cp, pi_bin


def test_beispiel_3_treue_lauf_mit_pi_liefert_geprueft_von_2_von_2(tmp_path):
    """Beispiel 3: Pi im Treue-Leseprofil, Rohtext ungekürzt, zwei Papiere gelesen.

    Heute erwartbar ROT: ``gegencheck.py:275``/``:3613–3614`` lehnen Pi im
    Treue-Weg ab. Der Test scheitert an dieser echten Ablehnung; der Fehlertext
    steht in der Assertion.
    """
    cp, pi_bin = _treue_lauf(
        tmp_path, pi_quelle=_RECORDER_TREUE_PI,
        pi_strom=_strom(_TREUE_ANTWORT))
    assert cp.returncode == 0, (
        "PI-A10 nicht erfuellt: Treue-Lauf mit Pi in einem Slot endet mit "
        "Exit %r statt 0. Echte Ablehnung/Grund:\n%s"
        % (cp.returncode, _tail(cp.stderr)))
    report = json.loads(cp.stdout)
    assert report["geprueft_von"] == "2 von 2", report["geprueft_von"]

    pi = _report_pruefer(report, "pi")
    assert pi["run_status"] == "ok", pi
    assert pi["abbruch_grund"] is None, pi
    assert pi["auswertbar"] is True, pi
    assert pi["raw_output_truncated"] is False, pi
    assert pi["rohtext_zeichen"] == len(pi["raw_output"]), pi
    assert "Lückenliste" in pi["raw_output"], pi["raw_output"][:400]
    assert "Z2" in pi["raw_output"], pi["raw_output"][:400]
    assert pi["lese_nachweis"]["status"] == "belegt", pi["lese_nachweis"]
    assert len(pi["lese_nachweis"]["erfolgreiche_pfade"]) == 2, pi["lese_nachweis"]

    argv = _record(pi_bin)["argv"]
    assert _wert(argv, "--tools") == "read", argv
    assert _wert(argv, "--model") == _PI_TREUE, argv


def test_beispiel_3_rohtext_bleibt_im_treue_weg_ungekuerzt(monkeypatch, tmp_path):
    """Die vorhandene Treue-Regel ``rohtext_ungekuerzt`` hält >20.000 Zeichen.

    Das ist der heute schon grüne Teil von PI-A10 (``gegencheck.py:205``): der
    Rohtext geht vollständig in den Befund; ohne die Regel greift die Kürzung.
    """
    lang = "X" * (gc.RAW_OUTPUT_MAX + 5000)
    papier_a = tmp_path / "papier_a.md"
    papier_a.write_text("Papier A\n", encoding="utf-8")
    papier_b = tmp_path / "papier_b.md"
    papier_b.write_text("Papier B\n", encoding="utf-8")
    res = _adapter_res(monkeypatch, tmp_path, _strom(lang), pruef_art="treue",
                       papier_datei=[str(papier_a), str(papier_b)])
    voll = gc._judge(res, rohtext_ungekuerzt=True)
    assert voll["raw_output_truncated"] is False, voll
    assert len(voll["raw_output"]) == len(res["raw_output"]), voll
    assert len(voll["raw_output"]) > gc.RAW_OUTPUT_MAX, len(voll["raw_output"])

    gekuerzt = gc._judge(res, rohtext_ungekuerzt=False)
    assert gekuerzt["raw_output_truncated"] is True, gekuerzt
    assert len(gekuerzt["raw_output"]) <= gc.RAW_OUTPUT_MAX + len(gc._TRUNC_MARK)


# --------------------------------------------------------------------------- #
# Beispiel 4 — kein Schreibwerkzeug; Snapshot-/Mutationskontrolle
# --------------------------------------------------------------------------- #

def _treue_job(tmp_path):
    """Arbeitsordner: genau zwei Fachpapiere, die Rollenkopie liegt daneben."""
    job = tmp_path / "treue_job"
    (job / ".opencode" / "agent").mkdir(parents=True)
    (job / "konzept.md").write_text(_KONZEPT, encoding="utf-8")
    (job / "bauplan.md").write_text(_BAUPLAN, encoding="utf-8")
    (job / ".opencode" / "agent" / "ks-pruefer.md").write_bytes(_ROLLE.read_bytes())
    return job


def test_beispiel_4_snapshot_erkennt_inhalt_und_dateimenge(tmp_path):
    """Die vorhandene „Papier-Fassung verändert"-Prüfung und der Korpus-Snapshot.

    Inhalt einer Lauf-Fassung geändert -> ``PapierFassungFehler``; eine
    zusätzliche Datei -> der Snapshot (Inhalt UND Dateimenge) wird rot.
    """
    job = _treue_job(tmp_path)
    vorher = _korpus(job)
    fassungen_ordner = tmp_path / "fassungen"
    fassungen_ordner.mkdir()
    fassungen = gc._papier_fassungen_anlegen(
        [job / "konzept.md", job / "bauplan.md"], fassungen_ordner)
    assert _korpus(job) == vorher, "das Festhalten darf den Jobordner nicht aendern"
    gc._papier_fassungen_pruefen(fassungen)          # sauber -> bleibt gruen

    lauf = Path(fassungen[0]["lauf_pfad"])
    lauf.write_text("veraendert\n", encoding="utf-8")
    with pytest.raises(gc.PapierFassungFehler, match="Papier-Fassung verändert"):
        gc._papier_fassungen_pruefen(fassungen)

    (job / "fremd.txt").write_text("neu\n", encoding="utf-8")
    assert _korpus(job) != vorher, "Dateimenge muss im Snapshot sichtbar sein"


def test_beispiel_4_treue_profil_gibt_pi_kein_schreibwerkzeug(tmp_path):
    """Beispiel 4: Pi startet im Treue-Profil nur mit ``read``; nichts wird geändert.

    Heute erwartbar ROT: ``cli_adapter.py:3651–3655`` lehnt Pi ab
    („Treue-Papierprofil für diese CLI unsupported"). Der Test scheitert an
    dieser echten Ablehnung; der Fehlertext steht in der Assertion.
    """
    job = _treue_job(tmp_path)
    vorher = _korpus(job)
    pi_bin = _recorder(tmp_path, "pi", _RECORDER_TREUE_PI,
                       _strom(_TREUE_ANTWORT))
    prompt = tmp_path / "treue_auftrag.md"
    prompt.write_text("Synthetischer Treue-Auftrag.\n", encoding="utf-8")
    cp = subprocess.run(
        [sys.executable, str(_ADAPTER), "run", "--cli", "pi",
         "--model", _PI_TREUE, "--prompt-file", str(prompt),
         "--pruef-art", "treue",
         "--papier-datei", str(job / "konzept.md"),
         "--papier-datei", str(job / "bauplan.md"),
         "--workspace-root", str(job), "--timeout", "0",
         "--effort", "medium"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_env_mit_bins(pi_bin, tmp_path=tmp_path),
        cwd=str(_REPO), timeout=240)
    assert cp.returncode == ca.EX_OK, (
        "PI-A10 nicht erfuellt: Pi startet im Treue-Profil nicht "
        "(Exit %r). Echte Ablehnung/Grund:\n%s"
        % (cp.returncode, _tail(cp.stderr)))

    argv = _record(pi_bin)["argv"]
    assert _wert(argv, "--tools") == "read", argv
    werkzeuge = {t.strip() for t in _wert(argv, "--tools").split(",") if t.strip()}
    assert not ({"write", "edit", "bash", "powershell", "patch"} & werkzeuge), \
        "Treue-Profil darf kein Schreib-/Shell-Werkzeug tragen: %r" % (werkzeuge,)
    assert _wert(argv, "--mode") == "json", argv
    assert argv.count("--extension") == 1, argv
    assert Path(_wert(argv, "--extension")).name == "ks_gate.js", argv
    assert "--no-extensions" in argv and "--no-mcp" in argv, argv
    assert _korpus(job) == vorher, "Treue-Lauf hat den Jobordner veraendert"


# --------------------------------------------------------------------------- #
# Beispiel 5 — ausgefallener Pi-Slot zählt nicht als Antwort
# --------------------------------------------------------------------------- #

def test_beispiel_5_pi_ausfall_zaehlt_geprueft_von_1_von_2(tmp_path):
    """Beispiel 5: Pi-Slot fällt aus -> „1 von 2", Treue-Exit 2.

    Heute erwartbar ROT: der Pi-Slot wird schon vor dem Adapter abgelehnt
    (``gegencheck.py:3613–3614``), der ganze Lauf endet mit Exit 1 ohne Befund.
    Der Test scheitert an dieser echten Ablehnung.
    """
    cp, pi_bin = _treue_lauf(
        tmp_path, pi_quelle=_RECORDER_STATIC,
        pi_strom=_strom(_TREUE_ANTWORT, settle=False))
    assert cp.returncode == kontra.TREUE_EXIT_EINER == 2, (
        "PI-A10 nicht erfuellt: Pi-Ausfall im Treue-Lauf ergibt Exit %r statt 2. "
        "Echte Ablehnung/Grund:\n%s" % (cp.returncode, _tail(cp.stderr)))
    report = json.loads(cp.stdout)
    assert report["geprueft_von"] == "1 von 2", report["geprueft_von"]
    assert sum(1 for p in report["pruefer"] if p["auswertbar"]) == 1, report

    pi = _report_pruefer(report, "pi")
    assert pi["run_status"] != "ok", pi
    assert pi["abbruch_grund"], pi
    assert pi["auswertbar"] is False, "ein Ausfall darf nie als Antwort zaehlen"
    assert _record(pi_bin)["argv"], "Pi-Slot muss den Adapter erreicht haben"


def test_beispiel_5_treue_zaehlung_2_1_0_und_ausfall_nicht_als_leere_antwort():
    """Die vorhandene Zählregel: 2 -> 0, 1 -> 2, 0 -> 1; Secret 3 vorrangig."""
    assert kontra.bilde_treue_exit(0, 2) == kontra.TREUE_EXIT_ZWEI == 0
    assert kontra.bilde_treue_exit(0, 1) == kontra.TREUE_EXIT_EINER == 2
    assert kontra.bilde_treue_exit(0, 0) == kontra.TREUE_EXIT_ABBRUCH == 1
    assert kontra.bilde_treue_exit(3, 2) == kontra.TREUE_EXIT_SECRET == 3

    sauber = {"run_status": "ok", "raw_output": "Antwort"}
    abbruch = {"run_status": "run_error", "raw_output": "Antwort"}
    leer = {"run_status": "ok", "raw_output": "   "}
    assert kontra.ist_auswertbar(sauber) is True
    assert kontra.ist_auswertbar(abbruch) is False, \
        "ein ausgefallener Slot ist keine leere Antwort und zaehlt nicht"
    assert kontra.ist_auswertbar(leer) is False
    assert sum(kontra.ist_auswertbar(f) for f in (abbruch, abbruch)) == 0
