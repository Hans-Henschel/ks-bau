"""#5795 W3a: `cli_adapter.py run --bild` (nur claude ohne Werkzeuge).

Faengt Aufbau, Ablehnung und Spuren mit nachgestelltem Programm; faengt NICHT,
ob das echte Modell die Bilder sieht oder wie das echte Programm seine Ausgabe
formt.
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die geschriebene Nachricht ist nur ueber die "
    "Prozessgrenze (stdin des Kindes) zu pruefen.",
    zustaendig="ticket-5795 / IDEEN-EINGANG-01")

_REPO = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO / "scripts"
_FAKE = Path(__file__).resolve().parent / "fake_claude_stream.py"
_FRAGE = "ECHTE-FRAGE-4711"

if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from start_hilfe import verborgen_kwargs  # noqa: E402

# Nur die Dateikoepfe zaehlen; der Rest ist Fuellung.
_PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
_JPEG = b"\xff\xd8\xff\xe0" + bytes(range(255, -1, -1))


def _bild(tmp_path, name, daten):
    pfad = tmp_path / name
    pfad.write_bytes(daten)
    return pfad


def _b64(daten):
    return base64.b64encode(daten).decode("ascii")


def _adapter(tmp_path, extra, cli="claude", fake=_FAKE):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_FRAGE, encoding="utf-8")
    protokoll = tmp_path / "protokoll.jsonl"
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = str(fake)
    env["KS_FAKE_CLI_ARGS"] = "--modus leer --protokoll %s" % protokoll.as_posix()
    cmd = [sys.executable, str(_SCRIPTS / "cli_adapter.py"), "run", "--cli", cli,
           "--model", "attrappe-modell", "--prompt-file", str(prompt),
           "--lauf-rolle", "worker"] + list(extra)
    proc = subprocess.run(cmd, capture_output=True, env=env, cwd=str(_REPO),
                          stdin=subprocess.DEVNULL, timeout=120,
                          encoding="utf-8", errors="replace",
                          **verborgen_kwargs())
    eintraege = []
    if protokoll.exists():
        eintraege = [json.loads(z) for z in
                     protokoll.read_text(encoding="utf-8").splitlines() if z]
    return proc, eintraege


def _gesendet(eintraege):
    return [e["inhalt"] for e in eintraege if e["art"] == "eingang"]


def _huelle(proc):
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_bild_ergibt_bildblock_und_text(tmp_path):
    # Endungen absichtlich vertauscht: der Typ kommt aus dem Dateikopf.
    eins = _bild(tmp_path, "eins.jpg", _PNG)
    zwei = _bild(tmp_path, "zwei.png", _JPEG)
    proc, eintraege = _adapter(tmp_path, [
        "--ohne-werkzeuge", "--bild", str(eins), "--bild", str(zwei)])
    assert proc.returncode == 0, proc.stderr
    probe, echt = [json.loads(z) for z in _gesendet(eintraege)]
    assert probe["message"]["content"] == "Antworte nur mit OK."
    assert echt["message"]["content"] == [
        {"type": "image", "source": {"type": "base64",
                                     "media_type": "image/png", "data": _b64(_PNG)}},
        {"type": "image", "source": {"type": "base64",
                                     "media_type": "image/jpeg", "data": _b64(_JPEG)}},
        {"type": "text", "text": _FRAGE},
    ]


def test_ohne_bild_nachricht_unveraendert(tmp_path):
    proc, eintraege = _adapter(tmp_path, ["--ohne-werkzeuge"])
    assert proc.returncode == 0, proc.stderr
    assert _gesendet(eintraege)[1] == json.dumps(
        {"type": "user", "message": {"role": "user", "content": _FRAGE}},
        ensure_ascii=False)
    assert "bilder" not in _huelle(proc)["meta"]
    import cli_adapter as ca
    assert "--no-session-persistence" not in ca._claude_argv(
        "fake-claude", "m", profil="ohne-werkzeuge")


@pytest.mark.parametrize("cli,schalter", [
    ("claude", []),
    ("claude", ["--nur-web"]),
    ("opencode", []),
    ("opencode", ["--ohne-werkzeuge"]),
])
def test_bild_nur_ohne_werkzeuge(tmp_path, cli, schalter):
    bild = _bild(tmp_path, "a.png", _PNG)
    proc, eintraege = _adapter(tmp_path, schalter + ["--bild", str(bild)], cli=cli)
    assert proc.returncode == 2, proc.stderr
    assert "werkzeuge_ablehnung:" in proc.stderr
    assert eintraege == [], "Programm wurde gestartet"
    assert proc.stdout.strip() == ""


def test_bild_schluessel_ort_abgelehnt(tmp_path, monkeypatch, capsys):
    """`_is_secret` wird nachgestellt; die Namensliste ist anderswo getestet."""
    import cli_adapter as ca
    from hooks.checks import secret

    bild = _bild(tmp_path, "harmlose-probe.png", _PNG).resolve()
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(_FRAGE, encoding="utf-8")
    geoeffnet = []
    echt_open = Path.open

    def open_spur(self, *args, **kwargs):
        if self.name == bild.name:
            geoeffnet.append(str(self))
        return echt_open(self, *args, **kwargs)

    def kein_start(*args, **kwargs):
        raise AssertionError("Programm wurde gestartet")

    monkeypatch.setattr(secret, "_is_secret", lambda p: Path(p) == bild)
    monkeypatch.setattr(Path, "open", open_spur)
    monkeypatch.setattr(ca, "_spawn", kein_start)
    monkeypatch.setenv("KS_FAKE_CLI", str(_FAKE))
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    rc = ca.main(["run", "--cli", "claude", "--model", "attrappe-modell",
                  "--prompt-file", str(prompt), "--lauf-rolle", "worker",
                  "--ohne-werkzeuge", "--bild", str(bild)])
    assert rc == ca.EX_SECRET
    assert geoeffnet == [], "Datei wurde geoeffnet"
    aus = capsys.readouterr()
    assert "GEHEIMNIS-RIEGEL" in aus.err
    assert aus.out == ""


@pytest.mark.parametrize("name,daten", [
    ("fehlt.png", None),
    ("text.png", b"nur Text"),
    ("leer.jpg", b""),
    ("riff.webp", b"RIFF\x00\x00\x00\x00WAVE"),
])
def test_bild_fehlt_oder_kein_bild(tmp_path, name, daten):
    pfad = tmp_path / name
    if daten is not None:
        pfad.write_bytes(daten)
    proc, eintraege = _adapter(tmp_path, ["--ohne-werkzeuge", "--bild", str(pfad)])
    assert proc.returncode == 1, proc.stderr
    assert "FEHLER (--bild)" in proc.stderr
    assert eintraege == [], "Programm wurde gestartet"
    assert proc.stdout.strip() == ""


# Nachgestelltes Programm, das die Nutzer-Nachricht auf stdout zurueckspiegelt.
_SPIEGEL = r'''
import json, sys
def aus(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
for nr, zeile in enumerate(iter(sys.stdin.readline, ""), 1):
    aus({"type": "system", "subtype": "init", "tools": [], "mcp_servers": []})
    if nr == 2:
        aus(json.loads(zeile))
    aus({"type": "assistant", "message": {"content": [{"type": "text", "text": "A%d" % nr}]}})
    aus({"type": "result", "subtype": "success", "is_error": False, "result": "A%d" % nr})
    if nr == 2:
        break
'''


def test_bilddaten_nicht_in_protokollen(tmp_path):
    # Groesser als der Zeilen-Deckel, damit ein Echo ihn reisst.
    import cli_adapter as ca
    daten = _PNG + os.urandom(2 * ca.JSONL_RESTPUFFER_MAX)
    anfang = _b64(daten)[:40]
    bild = _bild(tmp_path, "gross.png", daten)

    puls = tmp_path / "puls.json"
    proc, _ = _adapter(tmp_path, ["--ohne-werkzeuge", "--bild", str(bild),
                                  "--puls-datei", str(puls)])
    assert proc.returncode == 0, proc.stderr
    assert _huelle(proc)["meta"]["bilder"] == [{
        "name": "gross.png", "bytes": len(daten),
        "sha256": hashlib.sha256(daten).hexdigest()}]
    spuren = proc.stdout + proc.stderr + (tmp_path / "prompt.txt").read_text("utf-8")
    if puls.exists():
        spuren += puls.read_text("utf-8")
    assert anfang not in spuren
    # Sitzungs-Mitschrift des Programms (sie wuerde die Bilder auf Platte legen).
    assert "--no-session-persistence" in ca._claude_argv(
        "fake-claude", "m", profil="ohne-werkzeuge", bild=True)

    # Echo: mit Bildern verworfen, ohne Bilder gilt der Deckel wie bisher.
    spiegel = tmp_path / "spiegel.py"
    spiegel.write_text(_SPIEGEL, encoding="utf-8")
    for bloecke in (ca._bild_lesen([str(bild)])[0], []):
        probe = ca._WerkzeugProbe(ca.PROFILE["ohne-werkzeuge"]["claude"])
        probe.bilder = bloecke
        # Ohne Bilder muss der Prompt selbst den Deckel reissen.
        text = _FRAGE if bloecke else "x" * len(_b64(daten))
        out, err, rc = ca._spawn([sys.executable, str(spiegel)], text, 60,
                                 cli="claude", stdin_stufen=probe)
        if bloecke:
            assert (probe.fehler, out, rc) == (None, "A2", 0), err
            assert anfang not in out + err
        else:
            assert "Parser-Deckel" in (probe.fehler or "")


# Nachgestelltes Programm, das schon in der Probe-Phase beim Anbieter scheitert.
_PROBE_AUSFALL = r'''
import json, sys
def aus(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
sys.stdin.readline()
aus({"type": "system", "subtype": "init", "tools": %(tools)s, "mcp_servers": []})
for ereignis in %(vorher)r:
    aus(ereignis)
aus({"type": "result", "subtype": "success", "is_error": True,
     "api_error_status": %(status)r, "result": %(text)r})
'''
_ABSAGE = {"type": "rate_limit_event",
           "rate_limit_info": {"status": "rejected", "rateLimitType": "five_hour"}}


@pytest.mark.parametrize("vorher,status,text,art,grund,tools", [
    ([], None, "Not logged in - Please run /login", "local", None, "[]"),
    ([], None, "API Error: Unable to connect to API (ENOTFOUND)", "local", None, "[]"),
    ([], 500, "API Error: 500", "provider", None, "[]"),
    ([_ABSAGE], 429, "You've hit your limit", "provider", "kontingent_erschoepft", "[]"),
    # offene Werkzeugliste: die Abweichung bleibt der Grund, nichts wird durchgereicht
    ([_ABSAGE], 429, "You've hit your limit", "", None, '["Read"]'),
])
def test_fehler_in_der_probe_bleibt_sichtbar(tmp_path, vorher, status, text, art, grund, tools):
    programm = tmp_path / "ausfall.py"
    programm.write_text(_PROBE_AUSFALL % {"vorher": vorher, "status": status, "text": text,
                                          "tools": tools}, encoding="utf-8")
    proc, _ = _adapter(tmp_path, ["--ohne-werkzeuge"], fake=programm)
    huelle = _huelle(proc)
    meta = huelle["meta"]
    assert (meta["run_status"], huelle["raw_output"]) == ("run_error", "")
    assert meta["strukturierter_fehler_art"] == art
    assert meta["strukturierter_fehler"] is bool(art)
    # das harte Limit behaelt seinen eigenen Wortlaut, nicht den des result
    erwartet = "rate_limit_event status=rejected (hartes Limit erreicht)" if grund else text
    assert meta["strukturierter_fehler_text"] == (erwartet if art else "")
    if grund:
        assert meta["abbruch_grund"] == grund
    else:
        assert meta["abbruch_grund"].startswith("werkzeuge_abweichung: ")


# Probe gelingt trotz Kontingent-Ereignis; der echte Lauf endet dann ohne result.
_PROBE_GELINGT_ECHT_BRICHT = r'''
import json, sys
def aus(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
sys.stdin.readline()
aus({"type": "system", "subtype": "init", "tools": [], "mcp_servers": []})
aus(%(absage)r)
aus({"type": "result", "subtype": "success", "is_error": False, "result": "OK"})
sys.stdin.readline()
'''


def test_probe_fehler_gilt_nicht_nach_erfolgreicher_probe(tmp_path):
    programm = tmp_path / "abbruch.py"
    programm.write_text(_PROBE_GELINGT_ECHT_BRICHT % {"absage": _ABSAGE}, encoding="utf-8")
    proc, _ = _adapter(tmp_path, ["--ohne-werkzeuge"], fake=programm)
    meta = _huelle(proc)["meta"]
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"].startswith("werkzeuge_abweichung: "), meta
    assert (meta["strukturierter_fehler"], meta["strukturierter_fehler_art"],
            meta["strukturierter_fehler_text"]) == (False, "", "")
