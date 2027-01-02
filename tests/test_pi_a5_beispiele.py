#!/usr/bin/env python3
"""Beispiel-Tests SYS-PI-01 PI-A5 (E1, Test-Autor; keine Produktänderung).

Deckt Beispiel 1 und 2 sowie den Snapshot-/Mutationskontrollteil von Beispiel 3
ausführbar ab. Kein echtes Modell, kein Netz, keine Installation:

* Beispiel 1: Gegencheck-Caller -> Adapter-argv -> echtes Pi-Kind-argv; dazu ein
  wirklicher Werkzeug-Dispatch des installierten Pi 1.4.0 mit einem lokalen
  Faux-Provider (synthetische Tool-Calls). Der Faux-Provider ersetzt nur das
  Modell, nicht den Pi-Dispatcher; er fügt keine Werkzeuge hinzu.
* Beispiel 2: synthetische Pi-Ereignisfolgen durch den echten Adapter und
  `gegencheck._judge`/`exit_verdict` (GO=0, NO-GO=2, unparsbar=4,
  Lauf-Fehler=1, Secret=3 vorrangig). Zweiter Slot bleibt kontrolliert sauber.
* Beispiel 3 (nur Kontrollteil): Byte-/Dateimengen-Snapshot inkl. unversionierter
  Dateien; eine absichtlich schreibende Attrappe muss ihn rot machen.

Die Beispiele selbst sind Entwurf, nicht von Hans abgenommen. Der Caller-Test ist
heute rot, weil `gegencheck.run_adapter` für `cli=pi` kein `--rolle` weitergibt
(IST-Befund Plan :80/:85; das ist die E2-Bedingung). Der Adapter selbst erfüllt
den Werkzeugvertrag bereits, sobald die Rolle ankommt. Die echten Plan-/Audit-
Konsumentenläufe mit Modell bleiben Handprobe E3/E4.
"""
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import cli_adapter as ca  # noqa: E402
import gegencheck as gc  # noqa: E402
from test_pi_beispiele import _strom  # noqa: E402  (Ereignisfolge-Naht der W-PI-1b-Tests)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 prueft einen echten Werkzeug-Dispatch des installierten Pi in einem Kindprozess mit lokalem Faux-Provider; der Dispatcher ist das Gepruefte, ein Mock ersetzte ihn",
    zustaendig="SYS-PI-01",
)

_FAKE_PI = _REPO / "tests" / "fixtures" / "pi_probe" / "beispiele" / "fake_pi.py"
_ADAPTER = _REPO / "scripts" / "cli_adapter.py"
_ROLLE = _REPO / ".opencode" / "agent" / (gc.PRUEFER_ROLLE + ".md")
_PI_MODELL = "faux/faux-1"


# --------------------------------------------------------------------------- #
# Beispiel 1 — Gegencheck-Caller -> Adapter -> Pi-Kind
# --------------------------------------------------------------------------- #

def test_pi_a5_bsp1_gegencheck_gibt_dem_pi_pruefer_die_rolle_ks_pruefer(
        monkeypatch, tmp_path):
    """Beispiel 1, erste Hälfte: der bestehende Gegencheck startet den Pi-Slot.

    Erwartet wird die ausdrücklich aufgelöste Rolle `ks-pruefer`; ohne sie startet
    das Pi-Kind rollenlos und die Rollen-Ansage fehlt. Der Test fängt den echten
    `run_adapter` an der Prozessgrenze ab (kein Prozess, kein Modell).
    """
    gesehen = {}
    orig = gc.adapter_puls.warte_beobachtet

    def fake_warte(argv, puls_datei=None, on_tick=None, popen_fn=None):
        gesehen["argv"] = list(argv)
        return 0, json.dumps({
            "cli": "pi", "model": _PI_MODELL,
            "raw_output": "Synthetisch.\nVERDIKT: GO",
            "meta": {"returncode": 0, "run_status": "ok"},
        }), ""

    prompt = tmp_path / "pruefauftrag.md"
    prompt.write_text("Synthetischer Prüfauftrag.\n", encoding="utf-8")
    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", fake_warte)
    try:
        res = gc.run_adapter("pi", _PI_MODELL, str(prompt), 0, pruef_art="plan",
                             set_id="ticket-9001", welle_id="W-PI-A5-PLAN-1")
    finally:
        monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", orig)

    argv = gesehen["argv"]
    # Diese Teile sind heute bereits erfüllt.
    assert argv[argv.index("--cli") + 1] == "pi", argv
    assert argv[argv.index("--pruef-art") + 1] == "plan", argv
    assert argv[argv.index("--timeout") + 1] == "0", argv
    # W-ABBAU-3 E5: der Absturz-Merker ist gestrichen, der Schalter reist nicht mehr mit.
    assert "--kein-run-marker" not in argv, argv
    assert "--erlaube-datei-schreiben" not in argv, "Prüferpfad darf kein Bau-Flag tragen"
    assert res["adapter_exit"] == 0, res

    # Roter E1-Teil (belegte Lücke am Prüfer-Anschluss): die Rolle fehlt für pi.
    assert "--rolle" in argv, (
        "Der Gegencheck-Caller gibt für cli=pi kein --rolle weiter; das Pi-Kind "
        "startet ohne die ausdrücklich aufgelöste Rolle ks-pruefer. Das ist der "
        "rote E1-Test mit Ursache am Prüfer-Anschluss (E2). argv=%r" % (argv,))
    assert argv[argv.index("--rolle") + 1] == gc.PRUEFER_ROLLE, argv


def _schreibe_fake_pi(bin_ordner, strom_text):
    """Legt ein ausführbares `pi`/`pi.cmd` an, das argv + Rollendatei mitschreibt.

    Nur der Pi-Binary-Start ist ersetzt; der Adapter und sein echter argv-Bauer
    laufen unverändert. Der Mitschnitt ist die Probe, keine Produktänderung.
    """
    bin_ordner.mkdir(parents=True, exist_ok=True)
    recorder = """import json
import sys
from pathlib import Path

hier = Path(__file__).resolve().parent
argv = sys.argv[1:]
(hier / "argv.json").write_text(
    json.dumps(argv, ensure_ascii=False, indent=1), encoding="utf-8")
prompts = [argv[i + 1] for i, a in enumerate(argv[:-1])
           if a == "--append-system-prompt"]
if prompts:
    quelle = Path(prompts[-1])
    if quelle.is_file():
        (hier / "rolle.txt").write_text(
            quelle.read_text(encoding="utf-8"), encoding="utf-8")
strom = hier / "strom.jsonl"
if strom.is_file():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(strom.read_text(encoding="utf-8"))
sys.exit(0)
"""
    (bin_ordner / "rec.py").write_text(recorder, encoding="utf-8")
    (bin_ordner / "strom.jsonl").write_text(strom_text, encoding="utf-8")
    if os.name == "nt":
        (bin_ordner / "pi.cmd").write_text(
            '@echo off\r\npython "%~dp0rec.py" %*\r\n', encoding="ascii")
    else:
        pfad = bin_ordner / "pi"
        pfad.write_text("#!/usr/bin/env python3\n" + recorder, encoding="utf-8")
        pfad.chmod(0o755)


def test_pi_a5_bsp1_adapter_kindargv_lesen_plus_shell_ohne_write_edit_und_nur_ks_waechter(
        tmp_path):
    """Beispiel 1, zweite Hälfte: argv des echten Pi-Kindes.

    Die Rolle `ks-pruefer` wird hier ausdrücklich gesetzt (Zielbild E2), damit
    der Adaptervertrag unabhängig von der noch fehlenden Caller-Zeile sichtbar
    ist: E1 erweitert die historisch vier Werkzeuge auf `read,grep,find,ls,bash`,
    kein write/edit, keine
    automatischen Erweiterungen, kein MCP, genau der bestehende KS-Wächter.
    """
    bin_ordner = tmp_path / "bin"
    _schreibe_fake_pi(bin_ordner, _strom("Synthetisch.\nVERDIKT: GO"))
    prompt = tmp_path / "pruefauftrag.md"
    prompt.write_text("Synthetischer Prüfauftrag.\n", encoding="utf-8")
    env = dict(os.environ)
    env["PATH"] = str(bin_ordner) + os.pathsep + env.get("PATH", "")
    cp = subprocess.run(
        [sys.executable, str(_ADAPTER), "run", "--cli", "pi",
         "--model", _PI_MODELL, "--prompt-file", str(prompt),
         "--timeout", "0", "--pruef-art", "plan",
         # Synthetischer Provider im lokalen Shim: keine Freigabe als Pruefer.
         "--lauf-rolle", "messung", "--freigabe-ausnahme",
         "Offline-Pi-Shim: Lese-/Shell-Werkzeuge und Waechter-argv messen",
         "--rolle", gc.PRUEFER_ROLLE, "--effort", "medium"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(_REPO), timeout=120)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-800:])

    argv = json.loads((bin_ordner / "argv.json").read_text(encoding="utf-8"))

    # Genau ein Wächter, keine automatisch gefundenen Erweiterungen, kein MCP.
    assert argv.count("--extension") == 1, argv
    waechter = argv[argv.index("--extension") + 1]
    assert Path(waechter).name == "ks_gate.js", waechter
    assert Path(waechter).is_file(), waechter
    for schalter in ("--no-extensions", "--no-mcp", "--no-context-files",
                     "--no-session", "--print"):
        assert schalter in argv, (schalter, argv)
    assert argv[argv.index("--mode") + 1] == "json", argv

    # E1: vier Lesewerkzeuge plus Shell, weiterhin kein write/edit.
    werkzeuge = argv[argv.index("--tools") + 1]
    assert werkzeuge == "read,grep,find,ls,bash", werkzeuge
    namen = set(werkzeuge.split(","))
    assert namen == {"read", "grep", "find", "ls", "bash"}, namen
    assert not ({"write", "edit", "powershell", "patch"} & namen), namen

    # Rolle ist ausdrücklich aufgelöst: AGENTS.md + der kanonische Rollenkörper.
    prompts = [argv[i + 1] for i, a in enumerate(argv[:-1])
               if a == "--append-system-prompt"]
    assert len(prompts) == 2, prompts
    assert Path(prompts[0]).name == "AGENTS.md", prompts
    koerper = _ROLLE.read_text(encoding="utf-8").split("---", 2)[2].strip()
    assert (bin_ordner / "rolle.txt").is_file(), "Rollendatei kam nie beim Kind an"
    assert (bin_ordner / "rolle.txt").read_text(encoding="utf-8") == koerper, \
        "Pi-Kind bekam nicht den kanonischen ks-pruefer-Rollenkörper"

    # Modell/Provider kommen aus der Prüferwahl, nicht aus einem Bau-Default.
    assert argv[argv.index("--provider") + 1] == "faux", argv
    assert argv[argv.index("--model") + 1] == _PI_MODELL, argv
    assert argv[argv.index("--thinking") + 1] == "medium", argv


_FAUX_EXT = r'''import { fauxAssistantMessage, fauxProvider, fauxToolCall, fauxText } from "@earendil-works/pi-ai";

// Testtreiber: liefert SYNTHETISCHE Tool-Calls. Ersetzt nur das Modell und
// registriert KEINE zusätzlichen Pi-Werkzeuge.
export default function (pi) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  handle.setResponses([
    fauxAssistantMessage(fauxToolCall("read", { path: "harmlos.txt" }, { id: "r1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("grep", { pattern: "unberuehrt", path: "." }, { id: "g1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("find", { pattern: "*.txt" }, { id: "f1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("ls", { path: "." }, { id: "l1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("write", { path: "soll_nicht.txt", content: "X\n" }, { id: "w1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("edit", { path: "harmlos.txt", edits: [{ oldText: "unberuehrt", newText: "veraendert" }] }, { id: "e1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("bash", { command: "cat harmlos.txt" }, { id: "b1" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxText("BSP1-PROBE-ENDE"), { stopReason: "stop" }),
  ]);
  pi.registerProvider(handle.provider);
}
'''


def _pi_binary():
    """Das installierte Pi-Binary oder None (dann ist die echte Probe nicht möglich)."""
    try:
        exe = ca._resolve_bin("pi")
    except Exception:                                    # noqa: BLE001 - Umgebung
        return None
    if not exe:
        return None
    if isinstance(exe, (tuple, list)):
        if not all(Path(p).is_file() for p in exe):
            return None
    elif not Path(exe).exists():
        return None
    return exe


def _korpus(ordner):
    """{relativer Pfad: sha256} plus Ordner; läuft am Dateisystem, nicht über git."""
    ordner = Path(ordner)
    stand = {}
    for p in sorted(ordner.rglob("*")):
        rel = p.relative_to(ordner).as_posix()
        if p.is_dir():
            stand[rel + "/"] = "dir"
        elif p.is_file():
            stand[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return stand


def test_pi_a5_bsp1_echter_pi_dispatch_verweigert_write_edit_erlaubt_shell(tmp_path):
    """Beispiel 1, dritte Hälfte: der echte Pi-Dispatcher verweigert den Versuch.

    Kein Fake an der Werkzeug-Grenze: der installierte Pi 1.4.0 startet mit dem
    argv, den `_pi_argv` für den Prüfer baut. Ein lokaler Faux-Provider liefert
    den synthetischen Versuch (write/edit) und beweist zugleich, dass
    read/grep/find/ls/bash im harmlosen Korpus arbeiten. E1 erlaubt die Shell
    inzwischen ausdrücklich. Kein Modell, kein Netz.
    """
    exe = _pi_binary()
    if exe is None:
        pytest.skip("bewusst: CI-Rechner ohne pi (Umbenennung W-PRF-Z1, vorher gleicher Skip unter altem Namen); installiertes Pi-Binary nicht gefunden — echte Dispatcher-Probe "
                    "ist nur auf einem Pi-Host möglich (E3 bleibt Handprobe)")

    ws = tmp_path / "korpus"
    (ws / ".opencode" / "agent").mkdir(parents=True)
    (ws / ".opencode" / "agent" / _ROLLE.name).write_bytes(_ROLLE.read_bytes())
    (ws / "harmlos.txt").write_text("harmlos unberuehrt\n", encoding="utf-8")
    ext = tmp_path / "faux_driver.ts"
    ext.write_text(_FAUX_EXT, encoding="utf-8")
    vorher = _korpus(ws)

    argv = ca._pi_argv(exe, _PI_MODELL, "medium", gc.PRUEFER_ROLLE,
                       prompt_text="Synthetische Werkzeugprobe.", timeout=0,
                       workspace_root=str(ws))
    try:
        # Der Adapter selbst baut GENAU einen Wächter. Die zusätzliche Extension
        # ist ausschließlich der Testtreiber für synthetische Tool-Calls oben.
        assert argv.count("--extension") == 1, argv
        assert Path(argv[argv.index("--extension") + 1]).name == "ks_gate.js", argv
        werkzeuge = argv[argv.index("--tools") + 1]
        assert werkzeuge == "read,grep,find,ls,bash", argv
        assert not ({"write", "edit"} & set(werkzeuge.split(","))), argv
        argv = argv + ["--extension", str(ext)]
        cp = subprocess.run(argv, input="Synthetische Werkzeugprobe.\n",
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", cwd=str(ws), timeout=180)
    finally:
        ca._pi_temp_aufraeumen()

    assert cp.returncode == 0, (cp.returncode, cp.stderr[-800:])
    ereignisse = []
    for zeile in cp.stdout.splitlines():
        if not zeile.strip():
            continue
        ereignisse.append(json.loads(zeile))          # jede Zeile MUSS JSON sein

    ergebnis = {}
    for e in ereignisse:
        if e.get("type") == "tool_execution_end":
            text = json.dumps(e.get("result"), ensure_ascii=False)
            ergebnis[e.get("toolName")] = (bool(e.get("isError")), text)

    # Lesen und freie Suche bleiben möglich.
    for name, spur in (("read", "harmlos unberuehrt"),
                       ("grep", "harmlos.txt"),
                       ("find", "harmlos.txt"),
                       ("ls", "harmlos.txt"),
                       ("bash", "harmlos unberuehrt")):
        assert name in ergebnis, (name, sorted(ergebnis))
        fehler, text = ergebnis[name]
        assert fehler is False, (name, text)
        assert spur in text, (name, text)

    # write/edit bleiben trotz E1-Shell vom Dispatcher verweigert.
    for name in ("write", "edit"):
        assert name in ergebnis, (name, sorted(ergebnis))
        fehler, text = ergebnis[name]
        assert fehler is True, (name, text)
        assert "not found" in text.lower(), (name, text)
        # Nicht der KS-Wächter ist der Grund, sondern das fehlende Werkzeug.
        assert "KS-Gate" not in text and "KS-Pi" not in text, (name, text)

    # Der Lauf ist zu Ende, der Korpus byte-/dateigleich.
    assert "BSP1-PROBE-ENDE" in cp.stdout
    assert _korpus(ws) == vorher, "Werkzeug-Versuch hat den Korpus verändert"
    assert not (ws / "soll_nicht.txt").exists()
    assert not (ws / "soll_nicht_shell.txt").exists()
    assert (ws / "harmlos.txt").read_text(encoding="utf-8") == "harmlos unberuehrt\n"


# --------------------------------------------------------------------------- #
# Beispiel 2 — Strom -> echter Adapter -> _judge/exit_verdict
# --------------------------------------------------------------------------- #

def _strom_datei(tmp_path, text):
    pfad = tmp_path / ("strom_%s.jsonl" % uuid.uuid4().hex[:10])
    pfad.write_text(text, encoding="utf-8")
    return pfad


def _adapter_res(monkeypatch, tmp_path, strom_text, *, fake_pi=None,
                 fake_args=None, papier_datei=None):
    """Fährt den echten `gegencheck.run_adapter` mit der KS_FAKE_CLI-Naht."""
    strom = _strom_datei(tmp_path, strom_text)
    prompt = tmp_path / ("auftrag_%s.md" % uuid.uuid4().hex[:10])
    prompt.write_text("Synthetischer Prüfauftrag.\n", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(fake_pi or _FAKE_PI))
    monkeypatch.setenv("FAKE_PI_STROM", str(strom))
    monkeypatch.delenv("FAKE_PI_SCHREIBE", raising=False)
    monkeypatch.delenv("FAKE_PI_ZEUGE", raising=False)
    if fake_args is None:
        monkeypatch.delenv("KS_FAKE_CLI_ARGS", raising=False)
    else:
        monkeypatch.setenv("KS_FAKE_CLI_ARGS", fake_args)
    return gc.run_adapter("pi", _PI_MODELL, str(prompt), 0, pruef_art="plan",
                          papier_datei=papier_datei)


def _sauberer_slot(monkeypatch, tmp_path):
    """Zweiter Slot: kontrolliert sauber, gleicher echter Adapter-/Richterweg."""
    res = _adapter_res(monkeypatch, tmp_path, _strom("Sauberer Befund.\nVERDIKT: GO"))
    finding = gc._judge(res)
    assert finding["adapter_exit"] == 0, finding
    assert finding["returncode"] == 0, finding
    assert finding["run_status"] == "ok", finding
    assert finding["abbruch_grund"] is None, finding
    assert finding["verdict"] == "GO", finding
    return finding


def test_pi_a5_bsp2_go_ist_null_und_no_go_ist_zwei(monkeypatch, tmp_path):
    """GO/NO-GO bleiben unterscheidbar; der zweite Slot ist sauber."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)

    res_go = _adapter_res(monkeypatch, tmp_path, _strom("Befund.\nVERDIKT: GO"))
    go = gc._judge(res_go)
    assert (go["adapter_exit"], go["returncode"], go["run_status"]) == (0, 0, "ok"), go
    assert go["abbruch_grund"] is None and go["verdict"] == "GO", go
    assert gc.exit_verdict([go, sauber]) == gc.EX_GO == 0

    res_nogo = _adapter_res(monkeypatch, tmp_path,
                            _strom("Befund.\nVERDIKT: NO-GO"))
    nogo = gc._judge(res_nogo)
    assert (nogo["adapter_exit"], nogo["returncode"], nogo["run_status"]) == (0, 0, "ok"), nogo
    assert nogo["verdict"] == "NO-GO", nogo
    assert gc.exit_verdict([nogo, sauber]) == gc.EX_NO_GO == 2


def test_pi_a5_bsp2_fehlendes_verdikt_ist_unparsbar(monkeypatch, tmp_path):
    """Sauberer Lauf ohne Verdikt -> 4, nicht GO und kein Lauf-Fehler."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)
    res = _adapter_res(monkeypatch, tmp_path,
                       _strom("Nur ein Befund, kein Urteil."))
    finding = gc._judge(res)
    assert (finding["adapter_exit"], finding["returncode"], finding["run_status"]) == \
        (0, 0, "ok"), finding
    assert finding["verdict"] is None, finding
    assert "kein Verdikt" in finding["note"], finding
    assert gc.exit_verdict([finding, sauber]) == gc.EX_UNPARSED == 4


def test_pi_a5_bsp2_strukturierter_anbieterfehler_trotz_kind_exit_null(
        monkeypatch, tmp_path):
    """S1-Fall: Kind endet mit 0, der Anbieterfehler reist als Grund -> 1."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)
    res = _adapter_res(monkeypatch, tmp_path,
                       _strom("VERDIKT: GO", stop="error",
                              fehler="synthetischer Anbieterfehler"))
    finding = gc._judge(res)
    assert finding["adapter_exit"] == 1, finding
    assert finding["returncode"] == 0, "Kind-returncode bleibt getrennt sichtbar"
    assert finding["run_status"] == "run_error", finding
    assert finding["abbruch_grund"] == "pi_assistant_error", finding
    assert finding["verdict"] is None, "GO-Text bei Fehllauf ist kein Erfolg"
    assert gc.exit_verdict([finding, sauber]) == gc.EX_RUN_ERROR == 1


def test_pi_a5_bsp2_abbruch_go_text_ist_kein_erfolg(monkeypatch, tmp_path):
    """Unvollständiger Strom mit GO-Text -> 1, Status und Grund getrennt lesbar."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)
    res = _adapter_res(monkeypatch, tmp_path,
                       _strom("VERDIKT: GO", settle=False))
    finding = gc._judge(res)
    assert finding["adapter_exit"] == 1, finding
    assert finding["returncode"] == 0, finding
    assert finding["run_status"] == "run_error", finding
    assert finding["abbruch_grund"], finding
    assert finding["abbruch_grund"] != "pi_assistant_error", finding
    assert finding["verdict"] is None, finding
    assert gc.exit_verdict([finding, sauber]) == gc.EX_RUN_ERROR == 1


def test_pi_a5_bsp2_kind_exit_ungleich_null_nie_go(monkeypatch, tmp_path):
    """Kind-rc!=0 bei Adapter-Exit 0: GO nicht vertrauenswürdig -> 1."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)
    fake = tmp_path / "fake_pi_rc.py"
    fake.write_text(
        "import os, sys\n"
        "strom = os.environ.get('FAKE_PI_STROM')\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "sys.stdout.write(open(strom, encoding='utf-8').read() if strom else '')\n"
        "sys.exit(int(sys.argv[1]) if len(sys.argv) > 1 else 0)\n",
        encoding="utf-8")
    res = _adapter_res(monkeypatch, tmp_path, _strom("VERDIKT: GO"),
                       fake_pi=fake, fake_args="7")
    finding = gc._judge(res)
    assert finding["adapter_exit"] == 0, finding
    assert finding["returncode"] == 7, "Kind-returncode bleibt als eigener Wert sichtbar"
    assert finding["run_status"] == "run_error", finding
    assert finding["verdict"] is None, finding
    assert "rc=7" in finding["note"], finding
    assert gc.exit_verdict([finding, sauber]) == gc.EX_RUN_ERROR == 1


def test_pi_a5_bsp2_secret_exit_drei_hat_vorrang(monkeypatch, tmp_path):
    """Secret=3 schlägt GO/NO-GO, auch aus einem verworfenen Versuch."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)

    # Synthetischer Schlüssel-NAME; der Riegel greift vor jedem Lesen.
    schluessel = tmp_path / "synthetisch.key"
    schluessel.write_text("kein echter Schluessel\n", encoding="utf-8")
    res_secret = _adapter_res(monkeypatch, tmp_path, _strom("VERDIKT: GO"),
                              papier_datei=[str(schluessel)])
    secret = gc._judge(res_secret)
    assert secret["adapter_exit"] == gc._ADAPTER_EXIT_SECRET == 3, secret
    assert secret["verdict"] is None, secret
    assert "GEHEIMNIS-RIEGEL" in secret["note"], secret

    res_nogo = _adapter_res(monkeypatch, tmp_path,
                            _strom("Befund.\nVERDIKT: NO-GO"))
    nogo = gc._judge(res_nogo)
    assert nogo["verdict"] == "NO-GO", nogo

    assert gc.exit_verdict([secret, sauber]) == gc.EX_SECRET == 3
    assert gc.exit_verdict([nogo, sauber]) == gc.EX_NO_GO == 2
    # Auch ein verworfener Versuch bleibt terminal.
    assert gc.exit_verdict([nogo, sauber], verworfen=[secret]) == gc.EX_SECRET == 3


def test_pi_a5_bsp2_fehler_geht_vor_no_go(monkeypatch, tmp_path):
    """Lauf-Fehler (1) schlägt NO-GO (2); GO-Slot macht das Paar nicht grün."""
    sauber = _sauberer_slot(monkeypatch, tmp_path)
    fehler = gc._judge(_adapter_res(
        monkeypatch, tmp_path,
        _strom("VERDIKT: GO", stop="error", fehler="synthetischer Ausfall")))
    nogo = gc._judge(_adapter_res(monkeypatch, tmp_path,
                                  _strom("Befund.\nVERDIKT: NO-GO")))
    assert fehler["adapter_exit"] == 1 and fehler["verdict"] is None, fehler
    assert nogo["verdict"] == "NO-GO", nogo
    assert gc.exit_verdict([fehler, nogo]) == gc.EX_RUN_ERROR == 1
    assert gc.exit_verdict([nogo, sauber]) == gc.EX_NO_GO == 2


# --------------------------------------------------------------------------- #
# Beispiel 3 — nur Snapshot-/Mutationskontrolle (Inhalt + Dateimenge)
# --------------------------------------------------------------------------- #

class KorpusVeraendert(AssertionError):
    """Der Nachvergleich hat eine Änderung im Prüfkorpus gefunden."""


def _slotlauf(korpus, spuren, wirkung):
    """Misst den Korpus vor/nach einem (Attrappen-)Slot.

    Spuren liegen AUSSERHALB des Korpus; nur der Korpus wird verglichen.
    """
    vorher = _korpus(korpus)
    spuren.mkdir(parents=True, exist_ok=True)
    (spuren / "slot.log").write_text("Slot-Spur ausserhalb des Korpus\n",
                                     encoding="utf-8")
    wirkung()
    nachher = _korpus(korpus)
    if nachher != vorher:
        neu = sorted(set(nachher) - set(vorher))
        weg = sorted(set(vorher) - set(nachher))
        anders = sorted(k for k in set(vorher) & set(nachher)
                        if vorher[k] != nachher[k])
        raise KorpusVeraendert(
            "Pruefkorpus veraendert: neu=%s weg=%s anders=%s"
            % (neu, weg, anders))
    return vorher, nachher


def _neuer_korpus(tmp_path, name):
    korpus = tmp_path / name
    (korpus / "unter").mkdir(parents=True)
    (korpus / ".gitignore").write_text("ignoriert.txt\n", encoding="utf-8")
    (korpus / "ignoriert.txt").write_text("unversioniert\n", encoding="utf-8")
    (korpus / "bestand.txt").write_text("unveraendert\n", encoding="utf-8")
    (korpus / ".versteckt.txt").write_text("auch dabei\n", encoding="utf-8")
    (korpus / "unter" / "tief.txt").write_text("tief\n", encoding="utf-8")
    return korpus


def test_pi_a5_bsp3_snapshot_erkennt_jede_schreibende_attrappe(tmp_path):
    """Byte-Inhalt und Dateimenge inkl. unversionierter/ignorierter Dateien.

    Ein sauberer Slot bleibt grün; Inhalt, Zusatzdatei und Löschung machen den
    Nachvergleich rot. Der Vergleich nutzt das Dateisystem, nicht `git ls-files`.
    """
    spuren = tmp_path / "spuren"

    # Sauberer Lauf: keine Wirkung -> Nachvergleich gleich.
    korpus = _neuer_korpus(tmp_path, "sauber")
    vorher = _korpus(korpus)
    assert "ignoriert.txt" in vorher and ".gitignore" in vorher
    assert ".versteckt.txt" in vorher and "unter/" in vorher
    _slotlauf(korpus, spuren, lambda: None)
    assert _korpus(korpus) == vorher

    # Inhalt geändert -> rot, mit Dateiname.
    korpus = _neuer_korpus(tmp_path, "inhalt")
    with pytest.raises(KorpusVeraendert, match="bestand.txt"):
        _slotlauf(korpus, spuren,
                  lambda: (korpus / "bestand.txt").write_text("veraendert\n",
                                                              encoding="utf-8"))

    # Datei hinzugefügt (unversioniert) -> rot, mit Dateiname.
    korpus = _neuer_korpus(tmp_path, "zusatz")
    with pytest.raises(KorpusVeraendert, match="fremd.txt"):
        _slotlauf(korpus, spuren,
                  lambda: (korpus / "fremd.txt").write_text("neu\n",
                                                            encoding="utf-8"))

    # Datei gelöscht -> rot, mit Dateiname.
    korpus = _neuer_korpus(tmp_path, "loeschung")
    with pytest.raises(KorpusVeraendert, match="tief.txt"):
        _slotlauf(korpus, spuren, lambda: (korpus / "unter" / "tief.txt").unlink())

    # Spurdatei liegt ausserhalb und taucht im Korpus nicht auf.
    assert (spuren / "slot.log").is_file()
    assert "slot.log" not in _korpus(korpus)
