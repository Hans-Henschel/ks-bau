"""W-WIEDEREINSTIEG-1 E2 - Start-Ausloeser Claude (scripts/hooks/wieder_melder.py, Anlasser wieder_melder.sh).

Abnahme A6: Exit 0 in jedem Fehlerfall; stumm bei KS_SELBSTLAUF_STILL=1 und bei agent_id; Ausgabe-Form
(hookSpecificOutput/SessionStart/additionalContext, kein decision-Feld). Hook-Anteil der Beispiele 1, 5, 6, 10:
Text unveraendert durchreichen, stumm fuer Pruefer-/Bau-Laeufe. Unterlauf gemockt, kein Netz.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "hooks"))
import wieder_melder  # noqa: E402

MELDER_PY = REPO / "scripts" / "hooks" / "wieder_melder.py"
MELDER_SH = REPO / "scripts" / "hooks" / "wieder_melder.sh"
GIT_BASH = Path("C:/Program Files/Git/bin/bash.exe")

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Melder wird als echter Hook-Prozess (python, Git-Bash) per subprocess.run gestartet; echte Prozess-Laeufe ueber .py und .sh pruefen den Vertrag (Exit 0, stdin/stdout, Ausgabe-Form) an der Prozessgrenze",
    zustaendig="SYS-DELEGATOR-START-01 W-WIEDEREINSTIEG-1B",
)
TEXT ="Wieder: ticket-9 · Rolle dieses Ordners: Mini · Selbstlauf: aus\nStand (#9): ⚠ 2 Commits"


@pytest.fixture
def melder(monkeypatch):
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(wieder_melder, "ticket_kennung_aus_cwd",
                        lambda cwd: "ticket-9" if "ticket9" in str(cwd) else None)
    return wieder_melder


def fuettere(monkeypatch, capsys, roh, argv=None):
    io = __import__("io")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh.encode("utf-8")), encoding="utf-8"))
    rc = wieder_melder.main(argv)
    return rc, capsys.readouterr()


def test_ausgabe_form_bei_ticket_cwd(melder, monkeypatch, capsys):
    aufrufe = []
    monkeypatch.setattr(melder, "hole_text", lambda cwd: aufrufe.append(cwd) or TEXT)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9", "source": "clear"}))
    assert rc == 0 and out.err == ""
    assert aufrufe == ["/x/ticket9"]
    zeilen = [z for z in out.out.splitlines() if z.strip()]
    assert len(zeilen) == 1
    nutz = json.loads(zeilen[0])
    assert list(nutz) == ["hookSpecificOutput"], "kein decision-Feld"
    h = nutz["hookSpecificOutput"]
    assert h["hookEventName"] == "SessionStart"
    assert h["additionalContext"] == TEXT, "Text unveraendert durchgereicht"
    assert h["additionalContext"].startswith("Wieder:")
    assert zeilen[0].isascii()


def test_werkzeug_codex_gibt_klartext_ohne_json(melder, monkeypatch, capsys):
    """SYS-OPENHANDS-01 E7.12a: Codex nimmt bei SessionStart Klartext-Stdout als Entwickler-Kontext."""
    monkeypatch.setattr(melder, "hole_text", lambda cwd: TEXT)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9", "source": "startup"}),
                       ["--werkzeug", "codex"])
    assert rc == 0 and out.err == ""
    assert out.out == TEXT + "\n", "derselbe Text als Klartext, nichts drumherum"
    with pytest.raises(ValueError):
        json.loads(out.out)  # Codex-Pfad: kein JSON


def test_codex_klartext_bytes_sind_utf8_auch_bei_cp1252_strom(melder, monkeypatch):
    """E7.12a (Audit-Nachbesserung): Codex liest UTF-8. Ein cp1252-Textstrom kann `·`, `Ä` und `—`
    vollstaendig kodieren, liefert dann aber cp1252-Bytes; die Ausgabe muss trotzdem UTF-8 sein.
    Der echte Strom ist hier ein TextIOWrapper mit cp1252 (Python-Default unter Windows ohne UTF-8-Modus)."""
    io = __import__("io")
    text = "Wieder: ticket-9 \u00b7 \u00c4nderungen \u2014 Stand"
    monkeypatch.setattr(melder, "hole_text", lambda cwd: text)
    roh = io.BytesIO()
    strom = io.TextIOWrapper(roh, encoding="cp1252", newline="")
    monkeypatch.setattr(sys, "stdout", strom)
    monkeypatch.setattr(sys, "stdin",
                        io.TextIOWrapper(io.BytesIO(json.dumps({"cwd": "/x/ticket9"}).encode("utf-8")),
                                         encoding="utf-8"))
    assert wieder_melder.main(["--werkzeug", "codex"]) == 0
    strom.flush()
    assert roh.getvalue() == (text + "\n").encode("utf-8")


def test_ohne_werkzeug_argument_weiter_json(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder, "hole_text", lambda cwd: TEXT)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert rc == 0 and list(json.loads(out.out)) == ["hookSpecificOutput"]


def test_stumm_bei_agent_id(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder, "hole_text", lambda cwd: pytest.fail("darf nicht laufen"))
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9", "agent_id": "a"}))
    assert (rc, out.out, out.err) == (0, "", "")


def test_stumm_bei_still_marke(melder, monkeypatch, capsys):
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
    monkeypatch.setattr(melder, "hole_text", lambda cwd: pytest.fail("darf nicht laufen"))
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert (rc, out.out, out.err) == (0, "", "")


@pytest.mark.parametrize("roh", ["{kaputt", "", "   ", "[1,2]", '"text"', "null"])
def test_stumm_bei_kaputter_oder_leerer_eingabe(melder, monkeypatch, capsys, roh):
    monkeypatch.setattr(melder, "hole_text", lambda cwd: pytest.fail("darf nicht laufen"))
    monkeypatch.setattr(melder.os, "getcwd", lambda: "/x/kein-ticket")
    rc, out = fuettere(monkeypatch, capsys, roh)
    assert (rc, out.out, out.err) == (0, "", "")


def test_stumm_bei_nicht_ticket_cwd(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder, "hole_text", lambda cwd: pytest.fail("darf nicht laufen"))
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/anderswo"}))
    assert (rc, out.out, out.err) == (0, "", "")


def test_prozess_cwd_wenn_eingabe_ohne_cwd(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder.os, "getcwd", lambda: "/x/ticket9")
    monkeypatch.setattr(melder, "hole_text", lambda cwd: TEXT)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"source": "startup"}))
    assert rc == 0 and json.loads(out.out)["hookSpecificOutput"]["additionalContext"] == TEXT


def test_stumm_bei_leerer_ausgabe_des_unterlaufs(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder, "hole_text", lambda cwd: "")
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert (rc, out.out, out.err) == (0, "", "")


def test_exit_0_bei_fehler_im_unterlauf(melder, monkeypatch, capsys):
    def kaputt(cwd):
        raise OSError("Skript fehlt")
    monkeypatch.setattr(melder, "hole_text", kaputt)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert (rc, out.out, out.err) == (0, "", "")


def test_exit_0_bei_fehlendem_skript(melder, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(melder, "SKRIPT", str(tmp_path / "gibt_es_nicht.py"))
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert rc == 0 and out.out == ""  # Unterlauf meldet Fehler auf stderr des Kindes, nichts auf stdout


def test_exit_0_ohne_ticket_schalter(melder, monkeypatch, capsys):
    monkeypatch.setattr(melder, "ticket_kennung_aus_cwd", None)
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert (rc, out.out, out.err) == (0, "", "")


def test_keine_verbotenen_importe():
    quelle = MELDER_PY.read_text(encoding="utf-8")
    for name in ("reno" + "_orient", "session_briefing", "session_bausteine"):
        assert name not in quelle


def _prozess(befehl, daten, env_extra=None, cwd=None):
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env.update(env_extra or {})
    p = subprocess.run(befehl, input=daten, capture_output=True, env=env, timeout=60, cwd=str(cwd or REPO))
    assert p.returncode == 0, p.stderr
    return p


@pytest.mark.parametrize("roh", [b"{kaputt", b"", b'{"cwd": "C:/kein/ticket"}'])
def test_prozess_py_exit_0_und_stumm(roh, tmp_path):
    # Prozess-cwd = tmp_path (kein Ticket-Ordner): leere Eingabe faellt auf das Prozess-cwd zurueck und schweigt
    p = _prozess([sys.executable, str(MELDER_PY)], roh, cwd=tmp_path)
    assert p.stdout == b"" and p.stderr == b""


@pytest.mark.skipif(not (GIT_BASH.exists() or shutil.which("bash")), reason="bash fehlt")
def test_sh_anlasser_exit_0_und_stumm(tmp_path):
    bash = str(GIT_BASH) if GIT_BASH.exists() else shutil.which("bash")
    for roh, extra in ((b"{kaputt", None), (b'{"cwd": "C:/kein/ticket"}', None),
                       (json.dumps({"cwd": str(REPO), "agent_id": "a"}).encode(), None),
                       (json.dumps({"cwd": str(REPO)}).encode(), {"KS_SELBSTLAUF_STILL": "1"})):
        p = _prozess([bash, str(MELDER_SH)], roh, extra, cwd=tmp_path)
        assert p.stdout == b"" and p.stderr == b""
    # fehlendes Skript: Anlasser bleibt stumm mit Exit 0
    p = _prozess([bash, str(MELDER_SH)], b"{}", {"CLAUDE_PROJECT_DIR": str(tmp_path)})
    assert p.stdout == b""


def test_stumm_bei_unterlauf_mit_rueckgabecode_ungleich_0(melder, monkeypatch, capsys):
    class Ergebnis:
        returncode = 1
        stdout = b"Wieder: unvollstaendig\r\n"
        stderr = b"Traceback"
    monkeypatch.setattr(melder.subprocess, "run", lambda *a, **k: Ergebnis())
    rc, out = fuettere(monkeypatch, capsys, json.dumps({"cwd": "/x/ticket9"}))
    assert (rc, out.out, out.err) == (0, "", "")
