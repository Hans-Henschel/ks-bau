"""E1-Pruefkern scripts/hooks/helferstart_erinnerung.py (Plan REST-3 §9, Tests 1-14 + Beispiele 1/2/3/5).

Echter Aufruf per Subprozess mit stdin-Pipe. Beispiel 4 (OpenCode `task` = deny) ist
Konfiguration (E3, opencode.json) und im Pruefkern nicht testbar -> hier nicht enthalten.
Der Matcher-Test auf .claude/settings.json gehoert zu E2 (Anschluss) und fehlt bewusst.

Zeilenform seit SYS-HELFER-FREIGABE-01 B.3: `Weg: …, weil … · Auftrag: bau|lesen|prüfen ·
Modell: …`; die Altzeile ohne Auftrag bekommt den eigenen TEXT_AUFTRAG_FEHLT (Beispiel 4).
"""
# Rangfolge GL-2e (#2860): Helfer Rang 2 · Landen 3 · Gegencheck 4 · Bau 5 · Tests 6; ab 80 % warten Rang 2 bis 6.
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "hooks" / "helferstart_erinnerung.py"
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))

# Geänderte Testdatei mit Kindprozessen -> Marke nach regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md (d).
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Waechter wird als echter Subprozess mit stdin-Payload "
                         "geprueft (Hook-Vertrag); der Prozessweg ist die Pruef-Frage",
    zustaendig="Ticket 1600 / SYS-HELFER-FREIGABE-01")


@pytest.fixture(autouse=True)
def koordination(tmp_path, monkeypatch):
    """Isolation (E4b): Einlass/Warten des Hooks schreibt nie in die echten Ordner
    (%ProgramData%/ks_startkoordination, C:/prometheus/textfile). BEIDE Variablen immer setzen:
    `lauf()` erbt os.environ, der Hook laeuft als eigener Prozess."""
    start, prom = tmp_path / "start", tmp_path / "prom"
    start.mkdir()
    prom.mkdir()  # der Export legt den Ordner nicht an; fehlt er, meldet der Hook eine Diagnose
    monkeypatch.setenv("KS_START_DIR", str(start))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(prom))
    for name in ("KS_START_KOORDINATION", "KS_START_VORRANG", "RUNNER_NAME"):
        monkeypatch.delenv(name, raising=False)
    return start, prom


def _ereignisse(start, art="einlass"):
    pfad = Path(start) / "ereignisse.jsonl"
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z.get("ereignis", "einlass") == art]


ZEILE_HAIKU = ("Weg: nativ, weil harness-gebunden · Auftrag: lesen · "
               "Modell: haiku, weil einfache Lese- und Zählaufgabe")
ZEILE_OPUS_OHNE = "Weg: nativ, weil harness-gebunden · Auftrag: lesen · Modell: opus"
ZEILE_OPUS_MIT = ("Weg: nativ, weil harness-gebunden · Auftrag: lesen · "
                  "Modell: opus, weil Architektur-Urteil")
ZEILE_ALT_OHNE_AUFTRAG = ("Weg: nativ, weil harness-gebunden · "
                          "Modell: opus, weil Architektur-Urteil")
ZEILE_BAU_OPUS = ("Weg: nativ, weil Architektur-Urteil · Auftrag: bau · "
                  "Modell: opus, weil Architektur-Urteil")
ZEILE_BAU_SONNET = ("Weg: nativ, weil Code-Tests · Auftrag: bau · "
                    "Modell: claude-sonnet-5-6, weil Code-Tests")


def lauf(payload, werkzeug="claude", env_extra=None, raw=None, args=None):
    env = {k: v for k, v in os.environ.items() if k != "KS_HELFER_ERINNERUNG_AUS"}
    env.update(env_extra or {})
    eingabe = raw if raw is not None else json.dumps(payload)
    argv = args if args is not None else ["--werkzeug", werkzeug]
    # V4: nur die externe CPU-Messquelle ersetzen; Hook und Einlass laufen echt.
    # 10 % · isolierter Testwert · kein Warten wegen der Last des echten Rechners.
    code = ("import runpy, sys; "
            f"sys.path.insert(0, {str(REPO / 'scripts')!r}); "
            "import startkoordination; startkoordination.messen = lambda: 10.0; "
            f"sys.argv[0] = {str(SCRIPT)!r}; runpy.run_path({str(SCRIPT)!r}, run_name='__main__')")
    p = subprocess.run([sys.executable, "-c", code] + argv, input=eingabe.encode("utf-8"),
                       capture_output=True, env=env, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8", errors="replace")


def agent(prompt, model=None, tool="Agent", **extra):
    ti = {"prompt": prompt}
    if model is not None:
        ti["model"] = model
    d = {"tool_name": tool, "tool_input": ti}
    d.update(extra)
    return d


def ist_claude_deny(out):
    o = json.loads(out)
    assert set(o) == {"hookSpecificOutput"}, "kein top-level decision erlaubt"
    h = o["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and h["permissionDecision"] == "deny"
    return h["permissionDecisionReason"]


def ist_codex_deny(out):
    o = json.loads(out)
    assert o["decision"] == "block"
    return o["reason"]


# 1 + Beispiel 1
def test_claude_model_fehlt():
    rc, out, err = lauf(agent("Lies die Datei MEMO.md und zähle die Abschnitte."))
    assert rc == 0
    t = ist_claude_deny(out)
    assert t.startswith("[KS-HELFERSTART-DISZIPLIN]") and "'model' fehlt" in t
    assert "Bitte Auftrag um folgende Zeile" in t
    assert err.strip()  # Diagnose-Zeile


# 2
@pytest.mark.parametrize("w,check", [("claude", ist_claude_deny), ("codex", ist_codex_deny)])
def test_zeile_fehlt(w, check):
    rc, out, _ = lauf(agent("Lies die Datei MEMO.md.", "haiku", tool="Agent"), w)
    assert rc == 0
    assert "Begründungszeile fehlt" in check(out)


# 3 + Beispiel 3
def test_claude_mismatch():
    rc, out, _ = lauf(agent("Weg: nativ, weil x · Auftrag: lesen · Modell: haiku, weil einfach", "opus"))
    assert rc == 0
    t = ist_claude_deny(out)
    assert "'haiku'" in t and "'opus'" in t and "stimmt nicht" in t
    rc, out, _ = lauf(agent(ZEILE_OPUS_MIT, "haiku"))  # umgekehrt
    assert "stimmt nicht" in ist_claude_deny(out)


# 4
@pytest.mark.parametrize("w,check", [("claude", ist_claude_deny), ("codex", ist_codex_deny)])
@pytest.mark.parametrize("name", ["opus", "sonnet", "fable", "sol", "gemini", "flash",
                                  "gemini-flash", "gpt-5-codex"])
def test_gross_ohne_grund(w, check, name):
    z = "Weg: nativ, weil harness-gebunden · Auftrag: lesen · Modell: %s" % name
    rc, out, _ = lauf(agent(z, name, tool="spawn_agent" if w == "codex" else "Agent"), w)
    assert rc == 0
    assert "erfordert eine Begründung" in check(out)


@pytest.mark.parametrize("name", ["haiku", "luna", "deepseek-flash", "glm-flash", "qwen-flash",
                                  "glm-5.3-flash", "claude-haiku-5-5"])
@pytest.mark.parametrize("w", ["claude", "codex"])
def test_klein_ohne_grund_pass(w, name):
    z = "Weg: nativ, weil harness-gebunden · Auftrag: lesen · Modell: %s" % name
    rc, out, err = lauf(agent(z, name, tool="spawn_agent" if w == "codex" else "Agent"), w)
    assert (rc, out, err) == (0, "", "")


# 5 + Beispiel 2
def test_claude_pass_haiku():
    rc, out, err = lauf(agent("Lies MEMO.md. " + ZEILE_HAIKU, "haiku"))
    assert (rc, out, err) == (0, "", "")


def test_claude_pass_opus_mit_grund_und_pipe_trenner():
    assert lauf(agent(ZEILE_OPUS_MIT, "opus")) == (0, "", "")
    z = "weg: nativ, WEIL x | Auftrag: lesen | modell: opus, weil y"
    assert lauf(agent(z, "opus")) == (0, "", "")


# 6
@pytest.mark.parametrize("w", ["opencode", "foo"])
def test_unbekanntes_werkzeug(w):
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"), w)
    assert rc == 0 and out == "" and "unbekanntes --werkzeug" in err


def test_werkzeug_argument_fehlt():
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"), args=[])
    assert rc == 0 and out == "" and err.strip()


# 7 + Beispiel 5 (Codex)
def test_codex_pass_und_model_fehlt():
    p = agent("Auftrag. " + ZEILE_HAIKU, "haiku", tool="spawn_agent")
    assert lauf(p, "codex") == (0, "", "")
    p = agent("Auftrag. " + ZEILE_HAIKU, None, tool="spawn_agent")
    rc, out, _ = lauf(p, "codex")
    t = ist_codex_deny(out)
    assert rc == 0 and "'model' fehlt" in t and "cli_adapter.py" in t


# 8
def test_codex_ohne_zeile_gleicher_text_ohne_agents_zitat():
    rc, o_cx, _ = lauf(agent("Lies MEMO.md.", "haiku", tool="spawn_agent"), "codex")
    rc2, o_cl, _ = lauf(agent("Lies MEMO.md.", "haiku"), "claude")
    t_cx, t_cl = ist_codex_deny(o_cx), ist_claude_deny(o_cl)
    assert t_cx == t_cl
    assert "AGENTS.md:42" not in t_cx


# 9
def test_modellname_abgleich():
    # voller Name <-> Kurzname passt
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: claude-haiku-5-5"
    assert lauf(agent(z, "haiku")) == (0, "", "")
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: haiku"
    assert lauf(agent(z, "claude-haiku-5-5"), "codex") == (0, "", "")
    # abweichend -> Abweisung
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: luna"
    assert "stimmt nicht" in ist_claude_deny(lauf(agent(z, "haiku"))[1])
    for k in ("sonnet", "fable"):
        z = "Weg: nativ, weil x · Auftrag: lesen · Modell: %s" % k
        assert "erfordert eine Begründung" in ist_claude_deny(lauf(agent(z, k))[1])


# 10
def test_unteragent_passthrough():
    rc, out, err = lauf(agent("ohne alles", None, agent_id="abc123"))
    assert (rc, out, err) == (0, "", "")


# 11
def test_kill_switch():
    rc, out, err = lauf(agent("ohne alles"), env_extra={"KS_HELFER_ERINNERUNG_AUS": "1"})
    assert rc == 0 and out == "" and "Kill-Switch" in err


# 12
@pytest.mark.parametrize("w,tool", [("claude", "Bash"), ("claude", "spawn_agent"),
                                    ("codex", "Bash")])
def test_fremdes_werkzeug(w, tool):
    rc, out, err = lauf({"tool_name": tool, "tool_input": {}}, w)
    assert rc == 0 and out == "" and "fremdes Werkzeug" in err


# 13
@pytest.mark.parametrize("raw", ["", "   ", "{kaputt", "[1,2]"])
def test_kaputte_eingabe(raw):
    rc, out, err = lauf(None, raw=raw)
    assert rc == 0 and out == "" and err.strip()


# 14
def test_codex_model_ohne_zeile_und_textfeld_unbekannt():
    rc, out, _ = lauf(agent("Lies MEMO.md.", "haiku", tool="spawn_agent"), "codex")
    t = ist_codex_deny(out)
    assert "Begründungszeile fehlt" in t and "'model' fehlt" not in t
    assert lauf(agent(ZEILE_HAIKU, "haiku", tool="spawn_agent"), "codex") == (0, "", "")
    # Textfeld `message` wird gelesen
    p = {"tool_name": "spawn_agent", "tool_input": {"message": ZEILE_HAIKU, "model": "haiku"}}
    assert lauf(p, "codex") == (0, "", "")
    # kein Textfeld ermittelbar -> Exit 0 + Diagnose (Modell vorhanden)
    p = {"tool_name": "spawn_agent", "tool_input": {"model": "haiku", "foo": 1}}
    rc, out, err = lauf(p, "codex")
    assert rc == 0 and out == "" and "nicht ermittelbar" in err


def test_weg_grund_pflicht():
    z = "Weg: nativ · Auftrag: lesen · Modell: haiku"
    assert "Begründungszeile fehlt" in ist_claude_deny(lauf(agent(z, "haiku"))[1])


# B.3 + Beispiel 4: Altzeile ohne Auftrag -> eigener Text, nicht "Zeile fehlt".
def test_altzeile_ohne_auftrag_deny():
    rc, out, _ = lauf(agent(ZEILE_ALT_OHNE_AUFTRAG, "opus"))
    assert rc == 0
    t = ist_claude_deny(out)
    assert "Feld 'Auftrag' fehlt" in t
    assert "Auftrag: bau|lesen|prüfen" in t
    assert "Begründungszeile fehlt" not in t


# B.3: unbekannter Auftrags-Wert wird benannt.
def test_unbekannter_auftrag_deny():
    z = "Weg: nativ, weil x · Auftrag: bauen · Modell: haiku, weil klein"
    t = ist_claude_deny(lauf(agent(z, "haiku"))[1])
    assert "Auftrag 'bauen' ist unbekannt" in t


# B.3: ASCII-Schreibweise `pruefen` ist erlaubt.
def test_pruefen_ascii_pass():
    z = "Weg: nativ, weil Prüfung · Auftrag: pruefen · Modell: haiku, weil klein"
    assert lauf(agent(z, "haiku")) == (0, "", "")


# `prüfen` laesst wie `lesen` ein Modell ohne Bau-Freigabe durch.
def test_pruefen_opus_pass():
    z = "Weg: nativ, weil Prüfung · Auftrag: prüfen · Modell: opus, weil Prüfung"
    assert lauf(agent(z, "opus")) == (0, "", "")


# fable: ungemessen, keine Bau-Freigabe -> bau deny, lesen pass.
def test_bau_fable_ohne_freigabe_deny():
    z = "Weg: nativ, weil Architektur · Auftrag: bau · Modell: fable, weil Architektur"
    t = ist_claude_deny(lauf(agent(z, "fable"))[1])
    assert "keine Bau-Freigabe" in t


def test_fable_lesen_pass():
    z = "Weg: nativ, weil Recherche · Auftrag: lesen · Modell: fable, weil Recherche"
    assert lauf(agent(z, "fable")) == (0, "", "")


# Beispiel 1: bau + opus -> deny nennt Karten-Freigaben und die Freigegebenen.
def test_bau_opus_ohne_freigabe_deny_nennt_liste():
    rc, out, _ = lauf(agent(ZEILE_BAU_OPUS, "opus"))
    assert rc == 0
    t = ist_claude_deny(out)
    assert "keine Bau-Freigabe" in t
    assert "Karten-Freigaben des Modells: code-review" in t
    assert "claude/claude-sonnet-5-6" in t


# Beispiel 2: bau + freigegebenes claude/claude-sonnet-5-6 -> pass.
def test_bau_freigegebenes_modell_pass():
    assert lauf(agent(ZEILE_BAU_SONNET, "claude-sonnet-5-6")) == (0, "", "")


# Kleinliste ersetzt keine Bau-Freigabe: haiku unter bau -> deny.
def test_bau_kleinliste_ohne_freigabe_deny():
    z = "Weg: nativ, weil Code-Tests · Auftrag: bau · Modell: haiku, weil Code-Tests"
    t = ist_claude_deny(lauf(agent(z, "haiku"))[1])
    assert "keine Bau-Freigabe" in t


# GL-2e: Helfer auf Rang 2, Einlass vor dem Start, Platz danach sofort frei.
def test_helferstart_wird_gezaehlt_platz_frei_und_stumm(koordination):
    from scripts import set_schalter
    import startkoordination as sk  # Hook-Prozess rechnet mit der Kernzahl dieses Rechners
    start, prom = koordination
    p = agent("Lies MEMO.md. " + ZEILE_HAIKU, "haiku", cwd=set_schalter.TICKET_DACH + "1234")
    assert lauf(p) == (0, "", "")  # Vertrag "Pass: stderr leer" haelt trotz Zaehlung
    (z,) = _ereignisse(start)
    assert (z["stelle"], z["set"], z["rang"]) == ("helfer", "ticket-1234", 2)
    assert z["warte_gruende"] == {} and z["gebucht_prozentpunkte"] == pytest.approx(sk.VORGRIFF_JE_STELLE["helfer"])
    assert len(_ereignisse(start, "freigabe")) == 1  # Platz sofort wieder frei
    assert not list(start.glob("nr_*.json"))
    assert (prom / "ks_start_queue.prom").exists()


def test_codex_helferstart_wird_gezaehlt(koordination):
    start, _ = koordination
    assert lauf(agent("Auftrag. " + ZEILE_HAIKU, "haiku", tool="spawn_agent"), "codex") == (0, "", "")
    assert [z["stelle"] for z in _ereignisse(start)] == ["helfer"]


def test_zaehlung_auch_bei_lautem_durchlass(koordination):
    start, _ = koordination
    p = {"tool_name": "spawn_agent", "tool_input": {"model": "haiku", "foo": 1}}
    rc, out, err = lauf(p, "codex")  # Textfeld unbekannt: diag-Durchlass, der Helfer startet
    assert rc == 0 and out == "" and "nicht ermittelbar" in err and len(err.strip().splitlines()) == 1
    assert len(_ereignisse(start)) == 1


@pytest.mark.parametrize("fall", ["deny", "unteragent", "fremdes_werkzeug", "kill_switch"])
def test_keine_zaehlung_ausser_beim_echten_helferstart(koordination, fall):
    start, _ = koordination
    env = None
    if fall == "deny":
        p = agent("ohne Modell")
    elif fall == "unteragent":
        p = agent(ZEILE_HAIKU, "haiku", agent_id="abc123")
    elif fall == "fremdes_werkzeug":
        p = {"tool_name": "Bash", "tool_input": {}}
    else:
        p, env = agent(ZEILE_HAIKU, "haiku"), {"KS_HELFER_ERINNERUNG_AUS": "1"}
    lauf(p, env_extra=env)
    assert not (start / "ereignisse.jsonl").exists()


def test_zaehlung_fail_open_mit_einer_diagnose_zeile(tmp_path, koordination, monkeypatch):
    datei = tmp_path / "keine_ordner"
    datei.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_START_DIR", str(datei))  # Ordner nicht anlegbar: Fehler an der Systemgrenze
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"))
    assert rc == 0 and out == ""  # der Helfer startet (kein deny, kein Abbruch)
    zeilen = err.strip().splitlines()
    assert len(zeilen) == 1 and "Einlass/Warten" in zeilen[0] and "Einlass-Pruefung beendet" in zeilen[0]


@pytest.mark.parametrize("cpu,wartezeit", [(90, 15), (50, 0)])
def test_helfer_wartet_bei_last_nicht_darunter(koordination, monkeypatch, capsys, cpu, wartezeit):
    import startkoordination as sk
    start, _ = koordination
    spec = importlib.util.spec_from_file_location("helferstart_erinnerung_e4b", SCRIPT)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)

    zeit, pausen, gesehen = [1000.0], [], []

    def schlafen(sekunden):
        gesehen.extend(sk.status()["wartend"])
        pausen.append(sekunden)
        zeit[0] += sekunden

    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    werte = iter([cpu, 50])
    monkeypatch.setattr(sk, "messen", lambda: next(werte))
    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: zeit[0], sleep=schlafen))
    wartender = {"nr": 1, "stelle": "build", "set": "davor", "zustand": "wartet", "eintritt": zeit[0],
                 **sk._ident(), "rang": 5, "vorgriff": sk.VORGRIFF_JE_STELLE["build"], "vorrang": ""}
    sk._atomar(sk._nr_pfad(start, 1), json.dumps(wartender))
    hook.einlass_helfer({"tool_name": "Agent", "cwd": str(REPO)})
    err = capsys.readouterr().err
    if wartezeit:
        assert len(err.strip().splitlines()) == 1 and "wartet auf Einlass" in err
        assert "FEHLER" not in err
    else:
        assert err == ""
    (z,) = _ereignisse(start)
    assert z["stelle"] == "helfer" and z["rang"] == 2 and z["wartezeit_sekunden"] == wartezeit
    assert z["warte_gruende"] == ({"grenze": 1} if wartezeit else {})
    assert pausen == ([15] if wartezeit else [])
    if wartezeit:
        assert [(w["stelle"], w["rang"], w["platz"]) for w in gesehen] == [
            ("helfer", 2, 1), ("build", 5, 2)]
    assert len(_ereignisse(start, "freigabe")) == 1
    assert sk._nr_pfad(start, 1).exists()  # der Wartende davor bleibt unberuehrt (kein Kill, kein Signal)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
