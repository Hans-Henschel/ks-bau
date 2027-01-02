"""Beispiel-Tests #2395 (SYS-WORKER-01-ADAPTER-PROFILE): `--nur-web`, `--nur-notion-lesen`.

Je Beispiel 1, 3-13 des Bauplans (Abschnitt „Beispiele zur Abnahme“) mindestens
ein Test `test_b<nn>_...`; Beispiel 2 ist durch die #2171-Tests gedeckt (siehe
Verweis unten) plus einen Byte-Gleichheits-Test der Argv. Schwarzkastig ueber
`python scripts/cli_adapter.py run ...` (Subprozess) mit der Test-Naht
`KS_FAKE_CLI` und der Attrappe `tests/fake_claude_stream.py` (Profil-Modi
`profil`, `profil_haelt`, `init_ungueltig`, Listen ueber `--init-tools` und
`--init-dienste`). Kein echter Modell-, Netz- oder Notion-Aufruf.

Geschrieben VOR dem Bau (E1): ohne die Schalter ist dieser Satz rot.
"""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Adapter wird schwarzkastig als Subprozess mit "
    "Attrappe getestet, weil die Beispiele das Verhalten ueber "
    "Prozessgrenzen pruefen (Start, stdin-Strom, Beenden des Kindprozesses).",
    zustaendig="ticket-2395 / SYS-WORKER-01-ADAPTER-PROFILE")

_REPO = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO / "scripts"
_ADAPTER = _SCRIPTS / "cli_adapter.py"
_FAKE = Path(__file__).resolve().parent / "fake_claude_stream.py"
_MODELL = "attrappe-modell"
_ECHTE_FRAGE = "ECHTE-FRAGE-4711"
_ECHTE_ANTWORT = "ECHTE-ANTWORT-ABC"
_PROBE_ANTWORT = "PROBE-ANTWORT-XYZ"

_WEB = "WebFetch,WebSearch"
_N = "mcp__notion__notion-"
_NOTION = ",".join(_N + n for n in ("search", "fetch", "query-data-sources"))
_NOTION_OK = "notion:connected"


# --------------------------------------------------------------------------- #
# Helfer
# --------------------------------------------------------------------------- #
def _lauf(extra_args, tmp_path, modus="profil", cli="claude", tools="",
          dienste="", env_zusatz=None, attrappe=None):
    """Ruft `cli_adapter.py run` im Subprozess; gibt (proc, eintraege, huelle)."""
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_ECHTE_FRAGE, encoding="utf-8")
    protokoll = tmp_path / "protokoll.jsonl"
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = str(attrappe or _FAKE)
    env["KS_FAKE_CLI_ARGS"] = '--modus %s --protokoll "%s" --init-tools "%s" ' \
        '--init-dienste "%s"' % (modus, str(protokoll).replace("\\", "/"),
                                 tools, dienste)
    env.update(env_zusatz or {})
    cmd = [sys.executable, str(_ADAPTER), "run", "--cli", cli,
           "--model", _MODELL, "--prompt-file", str(prompt),
           "--lauf-rolle", "worker"] + list(extra_args)
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env,
                          cwd=str(_REPO), timeout=120, encoding="utf-8",
                          errors="replace")
    return proc, _nachrichten(_protokoll_alle(tmp_path)), _huelle(proc.stdout)


def _protokoll_alle(tmp_path):
    protokoll = tmp_path / "protokoll.jsonl"
    alle = []
    if protokoll.exists():
        for z in protokoll.read_text(encoding="utf-8").splitlines():
            if z.strip():
                alle.append(json.loads(z))
    return alle


def _starts(tmp_path):
    return [e for e in _protokoll_alle(tmp_path) if e["art"] == "start"]


def _nachrichten(alle):
    """Nutzer-Nachrichten (JSON-Zeilen) aus der Eingangsspur der Attrappe."""
    ergebnis = []
    for e in alle:
        if e["art"] != "eingang":
            continue
        try:
            msg = json.loads(e["inhalt"])
        except ValueError:
            continue
        if isinstance(msg, dict) and msg.get("type") == "user":
            inhalt = (msg.get("message") or {}).get("content", "")
            if isinstance(inhalt, list):
                inhalt = "".join(str(b.get("text", "")) for b in inhalt
                                 if isinstance(b, dict))
            ergebnis.append({"pid": e["pid"], "seq": e["seq"],
                             "inhalt": str(inhalt)})
    return ergebnis


def _huelle(stdout):
    for zeile in reversed((stdout or "").splitlines()):
        zeile = zeile.strip()
        if zeile.startswith("{"):
            try:
                return json.loads(zeile)
            except ValueError:
                continue
    return None


def _lebt(pid):
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


# Gnadenfrist der Tot-Pruefung wie in #2171 (15 s): der Adapter ist schon
# zurueckgekehrt; die Attrappe `profil_haelt` beendet sich nur durch kill (ihre
# Selbstabschaltung kommt erst nach 300 s).
def _warte_bis_tot(pid, sekunden=15.0):
    import time
    ende = time.time() + sekunden
    while time.time() < ende:
        if not _lebt(pid):
            return True
        time.sleep(0.2)
    return not _lebt(pid)


def _text_und_fehler(proc, huelle):
    teile = [proc.stdout or "", proc.stderr or ""]
    if huelle:
        teile.append(json.dumps(huelle, ensure_ascii=False))
    return "\n".join(teile)


def _erlaubt(proc, eintraege, huelle, tmp_path):
    """Gemeinsame Pruefung eines erlaubten Laufs: Probe, dann echte Nachricht."""
    assert proc.returncode == 0, "Exit %s, stderr: %s" % (
        proc.returncode, (proc.stderr or "")[-400:])
    assert len(eintraege) == 2, eintraege
    probe, echt = eintraege
    assert "Antworte nur mit OK" in probe["inhalt"]
    assert _ECHTE_FRAGE not in probe["inhalt"], "Probe darf keine Daten tragen"
    assert _ECHTE_FRAGE in echt["inhalt"]
    assert probe["pid"] == echt["pid"], "beide Nachrichten in derselben Sitzung"
    alle = _protokoll_alle(tmp_path)
    init = [e for e in alle if e["art"] == "init"]
    result = [e for e in alle if e["art"] == "result"]
    assert init and result, alle
    assert echt["seq"] > init[0]["seq"], "echte Nachricht kam vor der Liste"
    assert echt["seq"] > result[0]["seq"], "echte Nachricht kam vor dem 1. result"
    assert huelle is not None
    assert huelle["raw_output"].strip() == _ECHTE_ANTWORT, huelle["raw_output"]
    assert _PROBE_ANTWORT not in (proc.stdout or "")


def _abweichung(proc, eintraege, huelle):
    """Gemeinsame Pruefung eines Abbruchs: Marke da, echte Nachricht nie gesendet,
    Programm beendet."""
    assert proc.returncode != 0, "Lauf haette abbrechen muessen"
    assert "werkzeuge_abweichung:" in _text_und_fehler(proc, huelle)
    for e in eintraege:
        assert _ECHTE_FRAGE not in e["inhalt"], "echte Nachricht darf nie ankommen"
    assert len(eintraege) <= 1, "nur die Probe darf angekommen sein"
    if eintraege:
        assert _warte_bis_tot(eintraege[0]["pid"]), "Prozess wurde nicht beendet"


def _ablehnung(proc, eintraege, tmp_path):
    """Gemeinsame Pruefung einer Ablehnung vor dem Start: Exit 2, Marke, kein Start."""
    assert proc.returncode == 2, (proc.returncode, (proc.stderr or "")[-400:])
    assert "werkzeuge_ablehnung:" in (proc.stderr or ""), proc.stderr
    assert _starts(tmp_path) == [], "Programm wurde gestartet"
    assert eintraege == [], "nichts darf gesendet worden sein"


_PROFILE = {"--nur-web": (_WEB, ""), "--nur-notion-lesen": (_NOTION, _NOTION_OK)}


# --------------------------------------------------------------------------- #
# Beispiel 1 - Hilfe nennt die Schalter
# --------------------------------------------------------------------------- #
def test_b01_hilfe_nennt_alle_drei_schalter():
    proc = subprocess.run([sys.executable, str(_ADAPTER), "run", "--help"],
                          capture_output=True, text=True, cwd=str(_REPO),
                          timeout=60, encoding="utf-8", errors="replace")
    assert proc.returncode == 0
    for schalter in ("--ohne-werkzeuge", "--nur-notion-lesen", "--nur-web"):
        assert schalter in proc.stdout, schalter


# --------------------------------------------------------------------------- #
# Beispiel 2 - ohne Schalter / mit --ohne-werkzeuge Zeichen fuer Zeichen gleich
# --------------------------------------------------------------------------- #
# Die bisherigen #2171-Tests (tests/test_cli_adapter_ohne_werkzeuge.py und
# tests/test_cli_adapter_ohne_werkzeuge_env.py) decken Beispiel 2 ab und bleiben
# grün; die EINE bewusste Aenderung (Hilfe-Test dort Z. 168-169) macht der Bau
# in E2, nicht diese Datei. Zusaetzlich hier: die Start-Argv beider Laeufe als
# fester Wortlaut (gemessen vor der Welle, Stand 9dbaf5397).
def _shim_dir(tmp_path):
    protokoll = str(tmp_path / "protokoll.jsonl").replace("\\", "/")
    ordner = tmp_path / "shim"
    ordner.mkdir()
    fake, py = str(_FAKE), sys.executable
    if os.name == "nt":
        (ordner / "claude.cmd").write_text(
            '@"%s" "%s" --modus leer --protokoll "%s" %%*\r\n'
            % (py, fake, protokoll), encoding="utf-8")
    else:
        sh = ordner / "claude"
        sh.write_text('#!/bin/sh\nexec "%s" "%s" --modus leer --protokoll '
                      '"%s" "$@"\n' % (py, fake, protokoll), encoding="utf-8")
        sh.chmod(0o755)
    return ordner


def _echte_argv(tmp_path, extra):
    """Start-argv, die der Adapter dem `claude`-Kind uebergibt (ohne die zwei
    Attrappen-Argumente des Shims)."""
    shim = _shim_dir(tmp_path)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_ECHTE_FRAGE, encoding="utf-8")
    env = dict(os.environ)
    env.pop("KS_FAKE_CLI", None)
    env.pop("KS_FAKE_CLI_ARGS", None)
    env["PATH"] = str(shim) + os.pathsep + env.get("PATH", "")
    proc = subprocess.run(
        [sys.executable, str(_ADAPTER), "run", "--cli", "claude", "--model",
         _MODELL, "--prompt-file", str(prompt), "--lauf-rolle", "worker",
         # Lokaler Offline-Shim, absichtlich kein echtes Modell: der Pflicht-
         # Grund oeffnet nur diesen Mess-Aufruf, nicht den geprueften Profil-Riegel.
         "--freigabe-ausnahme", "Offline-Shim: Werkzeugprofil-argv vergleichen"] + extra,
        capture_output=True, text=True, env=env, cwd=str(_REPO), timeout=120,
        encoding="utf-8", errors="replace")
    assert proc.returncode == 0, (proc.returncode, (proc.stderr or "")[-400:])
    starts = _starts(tmp_path)
    assert len(starts) == 1, starts
    argv = starts[0]["argv"]
    assert argv[:4] == ["--modus", "leer", "--protokoll", argv[3]]
    return argv[4:]


_ARGV_BASIS = ["-p", "--model", _MODELL, "--output-format", "stream-json",
               "--verbose", "--strict-mcp-config", "--mcp-config"]


def test_b02_ohne_schalter_und_ohne_werkzeuge_argv_byte_gleich(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    ohne = _echte_argv(tmp_path / "a", [])
    assert ohne == _ARGV_BASIS + [str(_REPO / ".mcp.json")]
    mit = _echte_argv(tmp_path / "b", ["--ohne-werkzeuge"])
    assert mit == _ARGV_BASIS + [str(_REPO / "scripts" / "mcp_leer.json"),
                                 "--input-format", "stream-json", "--tools", ""]


# --------------------------------------------------------------------------- #
# Beispiel 3 - Web-Profil, erlaubter Lauf
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tools", ["WebFetch,WebSearch", "WebSearch,WebFetch"])
def test_b03_web_erlaubt_sendet_echte_nachricht(tmp_path, tools):
    proc, eintraege, huelle = _lauf(["--nur-web"], tmp_path, tools=tools)
    _erlaubt(proc, eintraege, huelle, tmp_path)


# --------------------------------------------------------------------------- #
# Beispiel 4 - Web-Profil, ein Werkzeug zu viel
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tools,dienste", [
    (_WEB + ",Bash", ""),
    (_WEB + ",mcp__context7__query-docs", ""),
    (_WEB, "context7:connected"),
])
def test_b04_web_zusatzwerkzeug_bricht_ab(tmp_path, tools, dienste):
    proc, eintraege, huelle = _lauf(["--nur-web"], tmp_path,
                                    modus="profil_haelt", tools=tools,
                                    dienste=dienste)
    _abweichung(proc, eintraege, huelle)


# --------------------------------------------------------------------------- #
# Beispiel 5 - Web-Profil, ein Werkzeug fehlt (Soll-Liste ist genau)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tools", ["WebSearch", "WebFetch", ""])
def test_b05_web_fehlendes_werkzeug_bricht_ab(tmp_path, tools):
    proc, eintraege, huelle = _lauf(["--nur-web"], tmp_path,
                                    modus="profil_haelt", tools=tools)
    _abweichung(proc, eintraege, huelle)


# --------------------------------------------------------------------------- #
# Beispiel 6 - Notion-Profil, erlaubter Lauf
# --------------------------------------------------------------------------- #
def test_b06_notion_erlaubt_sendet_echte_nachricht(tmp_path):
    proc, eintraege, huelle = _lauf(["--nur-notion-lesen"], tmp_path,
                                    tools=_NOTION, dienste=_NOTION_OK)
    _erlaubt(proc, eintraege, huelle, tmp_path)


# --------------------------------------------------------------------------- #
# Beispiel 7 - Notion-Profil, ein weiteres Werkzeug in der Liste
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("zusatz", [
    _N + "create-pages", _N + "update-page", _N + "ein-bisher-unbekanntes-werkzeug",
    "Bash"])
def test_b07_notion_zusatzwerkzeug_bricht_ab(tmp_path, zusatz):
    proc, eintraege, huelle = _lauf(["--nur-notion-lesen"], tmp_path,
                                    modus="profil_haelt",
                                    tools=_NOTION + "," + zusatz,
                                    dienste=_NOTION_OK)
    _abweichung(proc, eintraege, huelle)


# --------------------------------------------------------------------------- #
# Beispiel 8 - Notion-Profil, Dienst nicht verbunden
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("dienste", ["notion:pending", "notion:needs-auth", ""])
def test_b08_notion_dienst_nicht_connected_bricht_ab(tmp_path, dienste):
    proc, eintraege, huelle = _lauf(["--nur-notion-lesen"], tmp_path,
                                    modus="profil_haelt", tools=_NOTION,
                                    dienste=dienste)
    _abweichung(proc, eintraege, huelle)
    # Kein Token gesucht oder geschrieben: im Wegwerf-Ordner nur Prompt + Protokoll.
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "prompt.txt", "protokoll.jsonl"]


# --------------------------------------------------------------------------- #
# Beispiel 9 - nicht unterstuetzte Programme
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("schalter", ["--nur-web", "--nur-notion-lesen"])
@pytest.mark.parametrize("cli", ["pi", "opencode", "agy"])
def test_b09_unterstuetzte_clis_nur_claude(tmp_path, cli, schalter):
    tools, dienste = _PROFILE[schalter]
    proc, eintraege, _huelle_ = _lauf([schalter], tmp_path, cli=cli,
                                      tools=tools, dienste=dienste)
    _ablehnung(proc, eintraege, tmp_path)
    zeilen = [z for z in proc.stderr.splitlines() if "werkzeuge_ablehnung:" in z]
    assert any(cli in z for z in zeilen), zeilen
    grund = zeilen[0].split("werkzeuge_ablehnung:", 1)[1]
    woerter = re.findall(r"\w+", re.sub(re.escape(cli), "", grund, count=1,
                                         flags=re.IGNORECASE))
    assert woerter, "Ablehnung nur mit Marke und Name: %r" % zeilen[0]
    assert (proc.stdout or "").strip() == ""


# --------------------------------------------------------------------------- #
# Beispiel 10 - zwei Profile zugleich
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("paar", [
    ["--nur-web", "--nur-notion-lesen"],
    ["--nur-web", "--ohne-werkzeuge"],
    ["--nur-notion-lesen", "--ohne-werkzeuge"],
])
def test_b10_zwei_profile_lehnen_ab(tmp_path, paar):
    proc, eintraege, _huelle_ = _lauf(paar, tmp_path, tools=_WEB)
    _ablehnung(proc, eintraege, tmp_path)


# --------------------------------------------------------------------------- #
# Beispiel 11 - kein anderer Werkzeug-Schalter daneben
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("zusatz", [
    ["--claude-werkzeuge", "Read"],
    ["--claude-freigabe", "Bash(echo *)"],
    ["--erlaube-datei-schreiben"],
    ["--rolle", "irgendeine-rolle"],
    ["--pruef-art", "treue"],
    ["--pruef-art", "go_nachpruefung"],
    ["--pruef-art", "go_sichtung"],
])
@pytest.mark.parametrize("schalter", ["--nur-web", "--nur-notion-lesen"])
def test_b11_profil_mit_anderen_werkzeugschaltern_lehnt_ab(tmp_path, schalter,
                                                           zusatz):
    tools, dienste = _PROFILE[schalter]
    proc, eintraege, _huelle_ = _lauf([schalter] + zusatz, tmp_path,
                                      tools=tools, dienste=dienste)
    _ablehnung(proc, eintraege, tmp_path)


# --------------------------------------------------------------------------- #
# Beispiel 12 - keine Probe-Liste, kein Lauf
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("modus", ["keine_liste", "keine_liste_result",
                                   "init_ohne_felder", "init_ungueltig"])
@pytest.mark.parametrize("schalter", ["--nur-web", "--nur-notion-lesen"])
def test_b12_keine_liste_ist_abweichung(tmp_path, schalter, modus):
    tools, dienste = _PROFILE[schalter]
    proc, eintraege, huelle = _lauf([schalter], tmp_path, modus=modus,
                                    tools=tools, dienste=dienste)
    _abweichung(proc, eintraege, huelle)


# --------------------------------------------------------------------------- #
# Beispiel 13 - kein Notion-Token im Repo (Text-Scan + Kind-Umgebung)
# --------------------------------------------------------------------------- #
# Muster fuer Zugangsdaten-Literale (nur Adresse des Dienstes ist erlaubt).
_GEHEIMNIS_MUSTER = [
    r"\bntn_[A-Za-z0-9]{10,}", r"\bsecret_[A-Za-z0-9]{20,}",
    r"\bsk-[A-Za-z0-9_-]{16,}", r"Bearer\s+[A-Za-z0-9._~+/=-]{16,}",
    r"(?i)notion_(?:token|api_key|secret)",
    r"(?i)(?:token|passwort|password|passwd|api[_-]?key|secret)"
    r"\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']",
]
_SECRET_NAME = re.compile(r"(?i)TOKEN|SECRET|PASSW|API_?KEY|CREDENTIAL|BEARER")


def _geheimnis_treffer(text):
    return [m.group(0) for muster in _GEHEIMNIS_MUSTER
            for m in re.finditer(muster, text)]


def test_b13_notion_konfig_und_adapter_ohne_geheimnis():
    konfig = _SCRIPTS / "mcp_notion.json"
    assert konfig.is_file(), "scripts/mcp_notion.json fehlt"
    text = konfig.read_text(encoding="utf-8")
    daten = json.loads(text)
    assert list(daten) == ["mcpServers"], daten
    assert list(daten["mcpServers"]) == ["notion"], daten
    server = daten["mcpServers"]["notion"]
    # Nur die Adresse des Dienstes: Art + URL, kein Kopf, keine Umgebung, kein Schluessel.
    assert set(server) <= {"type", "url"}, server
    assert server["url"].startswith("https://")
    assert not re.search(r"[@?#]", server["url"]), server["url"]
    assert _geheimnis_treffer(text) == []
    assert _geheimnis_treffer(_ADAPTER.read_text(encoding="utf-8")) == []


_WRAPPER = '''\
import json, os, runpy, sys
args = sys.argv[1:]
datei = args[args.index("--env-datei") + 1]
with open(datei, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(dict(os.environ)) + chr(10))
sys.argv = [%(fake)r] + args
runpy.run_path(%(fake)r, run_name="__main__")
'''


def test_b13_kind_umgebung_des_notion_profils_ohne_geheimnis(tmp_path):
    wrapper = tmp_path / "wrapper_attrappe.py"
    wrapper.write_text(_WRAPPER % {"fake": str(_FAKE)}, encoding="utf-8")
    env_datei = tmp_path / "kind_env.jsonl"
    kanarien = {"NOTION_TOKEN": "KANARIE-TOKEN-4711",
                "NOTION_API_KEY": "KANARIE-KEY-4711",
                "MEIN_GEHEIMNIS_PASSWORT": "KANARIE-PW-4711"}
    # Der Wrapper bekommt seine Zusatz-Argumente ueber KS_FAKE_CLI_ARGS wie die
    # Attrappe selbst; `_lauf` haengt `--init-*` an, `--env-datei` kommt davor.
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_ECHTE_FRAGE, encoding="utf-8")
    env = dict(os.environ)
    env.update(kanarien)
    env["KS_FAKE_CLI"] = str(wrapper)
    env["KS_FAKE_CLI_ARGS"] = "--modus profil --env-datei %s --init-tools %s " \
        "--init-dienste %s" % (shlex.quote(str(env_datei).replace("\\", "/")),
                               shlex.quote(_NOTION), shlex.quote(_NOTION_OK))
    proc = subprocess.run(
        [sys.executable, str(_ADAPTER), "run", "--cli", "claude", "--model",
         _MODELL, "--prompt-file", str(prompt), "--lauf-rolle", "worker",
         "--nur-notion-lesen"],
        capture_output=True, text=True, env=env, cwd=str(_REPO), timeout=120,
        encoding="utf-8", errors="replace")
    assert proc.returncode == 0, (proc.returncode, (proc.stderr or "")[-400:])
    assert env_datei.is_file(), "Attrappe wurde nicht gestartet"
    kind_envs = [json.loads(z) for z in env_datei.read_text(
        encoding="utf-8").splitlines() if z.strip()]
    assert kind_envs, "kein Kind gestartet"
    for kind in kind_envs:
        assert kind.get("ENABLE_CLAUDEAI_MCP_SERVERS") == "false"
        # Rein numerische Werte sind Grenzwerte, keine Geheimnisse (geerbte
        # Maschinen-Variable, z. B. OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX).
        # Engste Ausnahme: nur der Namens-Treffer entfaellt, die Kanarien-
        # Pruefung (Namen und Werte) unten bleibt unveraendert hart.
        namen = [n for n in kind if _SECRET_NAME.search(n)
                 and not re.fullmatch(r"\d+", kind[n])]
        assert namen == [], "Geheimnis-artige Variablen im Kind: %r" % namen
        for wert in kind.values():
            assert "KANARIE" not in wert, "Zugangswert in der Kind-Umgebung"
