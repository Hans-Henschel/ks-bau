"""E1-Pruefkern scripts/hooks/helferstart_erinnerung.py (Plan REST-3 §9, Tests 1-14 + Beispiele 1/2/3/5).

Echter Aufruf per Subprozess mit stdin-Pipe. Beispiel 4 (OpenCode `task` = allow fuer Lese-, Recherche- und Papier-Helfer, nicht fuer Code-Bau) ist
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
from time import perf_counter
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


def lauf(payload, werkzeug="claude", env_extra=None, raw=None, args=None, vorlauf="", hook_vorlauf=""):
    env = {k: v for k, v in os.environ.items() if k != "KS_HELFER_ERINNERUNG_AUS"}
    env.update(env_extra or {})
    eingabe = raw if raw is not None else json.dumps(payload)
    argv = args if args is not None else ["--werkzeug", werkzeug]
    # V4: nur die externe CPU-Messquelle ersetzen; Hook und Einlass laufen echt.
    # 10 % · isolierter Testwert · kein Warten wegen der Last des echten Rechners.
    code = ("import runpy, sys; "
            f"sys.path.insert(0, {str(REPO / 'scripts')!r}); "
            "import startkoordination; startkoordination.messen = lambda: 10.0; "
            + vorlauf +
            f"sys.argv[0] = {str(SCRIPT)!r}; runpy.run_path({str(SCRIPT)!r}, run_name='__main__')")
    if hook_vorlauf:
        code = ("import runpy, sys; "
                f"sys.path.insert(0, {str(REPO / 'scripts')!r}); "
                "import startkoordination; startkoordination.messen = lambda: 10.0; "
                + vorlauf + f"hook = runpy.run_path({str(SCRIPT)!r}); "
                + f"exec({hook_vorlauf!r}, hook['main'].__globals__); "
                + "sys.exit(hook['main'](sys.argv[1:]))")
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


def ist_fund_hinweis(out):
    # Hans 2026-12-29, m: Alt-Erwartungen deny/block werden zum lauten Hinweis.
    assert len(out.splitlines()) == 1 and out.isascii()
    o = json.loads(out)
    assert set(o) == {"systemMessage", "hookSpecificOutput"}
    assert o["hookSpecificOutput"] == {"hookEventName": "PreToolUse",
                                      "additionalContext": o["systemMessage"]}
    assert "Hinweis zum Helfer-Start" in o["systemMessage"]
    assert "startet trotzdem" in o["systemMessage"]
    return o["systemMessage"]


# 1 + Beispiel 1
def test_claude_model_fehlt():
    rc, out, err = lauf(agent("Lies die Datei MEMO.md und zähle die Abschnitte."))
    assert rc == 0
    t = ist_fund_hinweis(out)
    assert t.startswith("[KS-HELFERSTART-DISZIPLIN]") and "'model' fehlt" in t
    assert "Bitte Auftrag um folgende Zeile" in t
    assert err == ""  # Hans 2026-12-29, m: Fund im einen JSON.


# 2
@pytest.mark.parametrize("w,check", [("claude", ist_fund_hinweis), ("codex", ist_fund_hinweis)])
def test_zeile_fehlt(w, check):
    rc, out, _ = lauf(agent("Lies die Datei MEMO.md.", "haiku", tool="Agent"), w)
    assert rc == 0
    assert "Begründungszeile fehlt" in check(out)


# 3 + Beispiel 3
def test_claude_mismatch():
    rc, out, _ = lauf(agent("Weg: nativ, weil x · Auftrag: lesen · Modell: haiku, weil einfach", "opus"))
    assert rc == 0
    t = ist_fund_hinweis(out)
    assert "'haiku'" in t and "'opus'" in t and "stimmt nicht" in t
    rc, out, _ = lauf(agent(ZEILE_OPUS_MIT, "haiku"))  # umgekehrt
    assert "stimmt nicht" in ist_fund_hinweis(out)


# 4
@pytest.mark.parametrize("w,check", [("claude", ist_fund_hinweis), ("codex", ist_fund_hinweis)])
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
    _pass_mit_hinweis((rc, out, err), w)


# 5 + Beispiel 2
def test_claude_pass_haiku():
    rc, out, err = lauf(agent("Lies MEMO.md. " + ZEILE_HAIKU, "haiku"))
    _pass_mit_hinweis((rc, out, err))


def test_claude_pass_opus_mit_grund_und_pipe_trenner():
    _pass_mit_hinweis(lauf(agent(ZEILE_OPUS_MIT, "opus")))
    z = "weg: nativ, WEIL x | Auftrag: lesen | modell: opus, weil y"
    _pass_mit_hinweis(lauf(agent(z, "opus")))


# 6
@pytest.mark.parametrize("w", ["opencode", "foo"])
def test_unbekanntes_werkzeug(w):
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"), w)
    # W13-B3: eigener argv-Ausfall ist jetzt laut auf stdout, nicht mehr still.
    _lauter_ausfall((rc, out, err))
    assert "unbekanntes --werkzeug" in err


def test_werkzeug_argument_fehlt():
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"), args=[])
    # W13-B3: fehlendes Argument ist eigener Ausfall, nicht stiller Durchlass.
    _lauter_ausfall((rc, out, err))


# 7 + Beispiel 5 (Codex)
def test_codex_pass_und_model_fehlt():
    p = agent("Auftrag. " + ZEILE_HAIKU, "haiku", tool="spawn_agent")
    _pass_mit_hinweis(lauf(p, "codex"), "codex")
    p = agent("Auftrag. " + ZEILE_HAIKU, None, tool="spawn_agent")
    rc, out, _ = lauf(p, "codex")
    t = ist_fund_hinweis(out)
    assert rc == 0 and "'model' fehlt" in t and "cli_adapter.py" in t


# 8
def test_codex_ohne_zeile_gleicher_text_ohne_agents_zitat():
    rc, o_cx, _ = lauf(agent("Lies MEMO.md.", "haiku", tool="spawn_agent"), "codex")
    rc2, o_cl, _ = lauf(agent("Lies MEMO.md.", "haiku"), "claude")
    t_cx, t_cl = ist_fund_hinweis(o_cx), ist_fund_hinweis(o_cl)
    assert t_cx == t_cl
    assert "AGENTS.md:42" not in t_cx


# 9
def test_modellname_abgleich():
    # voller Name <-> Kurzname passt
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: claude-haiku-5-5"
    _pass_mit_hinweis(lauf(agent(z, "haiku")))
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: haiku"
    _pass_mit_hinweis(lauf(agent(z, "claude-haiku-5-5"), "codex"), "codex")
    # Hans 2026-12-29, m: abweichend -> Hinweis, kein Block.
    z = "Weg: nativ, weil x · Auftrag: lesen · Modell: luna"
    assert "stimmt nicht" in ist_fund_hinweis(lauf(agent(z, "haiku"))[1])
    for k in ("sonnet", "fable"):
        z = "Weg: nativ, weil x · Auftrag: lesen · Modell: %s" % k
        assert "erfordert eine Begründung" in ist_fund_hinweis(lauf(agent(z, k))[1])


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
    # W13-B3: Eingabe-Ausfall muss im Ergebnis erscheinen; Exit bleibt 0.
    _lauter_ausfall((rc, out, err))


# 14
def test_codex_model_ohne_zeile_und_textfeld_unbekannt():
    rc, out, _ = lauf(agent("Lies MEMO.md.", "haiku", tool="spawn_agent"), "codex")
    t = ist_fund_hinweis(out)
    assert "Begründungszeile fehlt" in t and "'model' fehlt" not in t
    _pass_mit_hinweis(lauf(agent(ZEILE_HAIKU, "haiku", tool="spawn_agent"), "codex"), "codex")
    # Textfeld `message` wird gelesen
    p = {"tool_name": "spawn_agent", "tool_input": {"message": ZEILE_HAIKU, "model": "haiku"}}
    _pass_mit_hinweis(lauf(p, "codex"), "codex")
    # kein Textfeld ermittelbar -> Exit 0 + Diagnose (Modell vorhanden)
    p = {"tool_name": "spawn_agent", "tool_input": {"model": "haiku", "foo": 1}}
    rc, out, err = lauf(p, "codex")
    assert rc == 0 and out == "" and "nicht ermittelbar" in err


def test_weg_grund_pflicht():
    z = "Weg: nativ · Auftrag: lesen · Modell: haiku"
    assert "Begründungszeile fehlt" in ist_fund_hinweis(lauf(agent(z, "haiku"))[1])


# B.3 + Beispiel 4: Altzeile ohne Auftrag -> eigener Text, nicht "Zeile fehlt".
def test_altzeile_ohne_auftrag_hinweis():
    rc, out, _ = lauf(agent(ZEILE_ALT_OHNE_AUFTRAG, "opus"))
    assert rc == 0
    t = ist_fund_hinweis(out)
    assert "Feld 'Auftrag' fehlt" in t
    assert "Auftrag: bau|lesen|prüfen" in t
    assert "Begründungszeile fehlt" not in t


# B.3: unbekannter Auftrags-Wert wird benannt.
def test_unbekannter_auftrag_hinweis():
    z = "Weg: nativ, weil x · Auftrag: bauen · Modell: haiku, weil klein"
    t = ist_fund_hinweis(lauf(agent(z, "haiku"))[1])
    assert "Auftrag 'bauen' ist unbekannt" in t


# B.3: ASCII-Schreibweise `pruefen` ist erlaubt.
def test_pruefen_ascii_pass():
    z = "Weg: nativ, weil Prüfung · Auftrag: pruefen · Modell: haiku, weil klein"
    _pass_mit_hinweis(lauf(agent(z, "haiku")))


# `prüfen` laesst wie `lesen` ein Modell ohne Bau-Freigabe durch.
def test_pruefen_opus_pass():
    z = "Weg: nativ, weil Prüfung · Auftrag: prüfen · Modell: opus, weil Prüfung"
    _pass_mit_hinweis(lauf(agent(z, "opus")))


# Hans 2026-12-29, m: fable ohne Bau-Freigabe -> Hinweis, lesen pass.
def test_bau_fable_ohne_freigabe_hinweis():
    z = "Weg: nativ, weil Architektur · Auftrag: bau · Modell: fable, weil Architektur"
    t = ist_fund_hinweis(lauf(agent(z, "fable"))[1])
    assert "keine Bau-Freigabe" in t


def test_fable_lesen_pass():
    z = "Weg: nativ, weil Recherche · Auftrag: lesen · Modell: fable, weil Recherche"
    _pass_mit_hinweis(lauf(agent(z, "fable")))


# Hans 2026-12-29, m: Hinweis nennt weiter Karten-Freigaben und Freigegebene.
def test_bau_opus_ohne_freigabe_hinweis_nennt_liste():
    rc, out, _ = lauf(agent(ZEILE_BAU_OPUS, "opus"))
    assert rc == 0
    t = ist_fund_hinweis(out)
    assert "keine Bau-Freigabe" in t
    assert "Karten-Freigaben des Modells: code-review" in t
    assert "claude/claude-sonnet-5-6" in t


# Beispiel 2: bau + freigegebenes claude/claude-sonnet-5-6 -> pass.
def test_bau_freigegebenes_modell_pass():
    _pass_mit_hinweis(lauf(agent(ZEILE_BAU_SONNET, "claude-sonnet-5-6")), bau=True)


# Hans 2026-12-29, m: Kleinliste ersetzt keine Bau-Freigabe; haiku -> Hinweis.
def test_bau_kleinliste_ohne_freigabe_hinweis():
    z = "Weg: nativ, weil Code-Tests · Auftrag: bau · Modell: haiku, weil Code-Tests"
    t = ist_fund_hinweis(lauf(agent(z, "haiku"))[1])
    assert "keine Bau-Freigabe" in t


# GL-2e: Helfer auf Rang 2, Einlass vor dem Start, Platz danach sofort frei.
def test_helferstart_wird_gezaehlt_platz_frei_und_stumm(koordination):
    from scripts import set_schalter
    import startkoordination as sk  # Hook-Prozess rechnet mit der Kernzahl dieses Rechners
    start, prom = koordination
    p = agent("Lies MEMO.md. " + ZEILE_HAIKU, "haiku", cwd=set_schalter.TICKET_DACH + "1234")
    _pass_mit_hinweis(lauf(p))  # nur der neue Form-Hinweis, Einlass bleibt stumm
    (z,) = _ereignisse(start)
    assert (z["stelle"], z["set"], z["rang"]) == ("helfer", "ticket-1234", 2)
    assert z["warte_gruende"] == {} and z["gebucht_prozentpunkte"] == pytest.approx(sk.VORGRIFF_JE_STELLE["helfer"])
    assert len(_ereignisse(start, "freigabe")) == 1  # Platz sofort wieder frei
    assert not list(start.glob("nr_*.json"))
    assert (prom / "ks_start_queue.prom").exists()


def test_codex_helferstart_wird_gezaehlt(koordination):
    start, _ = koordination
    _pass_mit_hinweis(lauf(agent("Auftrag. " + ZEILE_HAIKU, "haiku", tool="spawn_agent"), "codex"), "codex")
    assert [z["stelle"] for z in _ereignisse(start)] == ["helfer"]


def test_zaehlung_auch_bei_lautem_durchlass(koordination):
    start, _ = koordination
    p = {"tool_name": "spawn_agent", "tool_input": {"model": "haiku", "foo": 1}}
    rc, out, err = lauf(p, "codex")  # Textfeld unbekannt: diag-Durchlass, der Helfer startet
    assert rc == 0 and out == "" and "nicht ermittelbar" in err and len(err.strip().splitlines()) == 1
    assert len(_ereignisse(start)) == 1


@pytest.mark.parametrize("fall", ["fund", "unteragent", "fremdes_werkzeug", "kill_switch"])
def test_keine_zaehlung_ausser_beim_echten_helferstart(koordination, fall):
    start, _ = koordination
    env = None
    if fall == "fund":
        p = agent("ohne Modell")
    elif fall == "unteragent":
        p = agent(ZEILE_HAIKU, "haiku", agent_id="abc123")
    elif fall == "fremdes_werkzeug":
        p = {"tool_name": "Bash", "tool_input": {}}
    else:
        p, env = agent(ZEILE_HAIKU, "haiku"), {"KS_HELFER_ERINNERUNG_AUS": "1"}
    lauf(p, env_extra=env)
    # Hans 2026-12-29, m: fehlendes Modell startet jetzt und bekommt einen Einlass.
    if fall == "fund":
        assert len(_ereignisse(start)) == 1
    else:
        assert not (start / "ereignisse.jsonl").exists()


def test_zaehlung_fail_open_mit_einer_diagnose_zeile(tmp_path, koordination, monkeypatch):
    datei = tmp_path / "keine_ordner"
    datei.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_START_DIR", str(datei))  # Ordner nicht anlegbar: Fehler an der Systemgrenze
    rc, out, err = lauf(agent(ZEILE_HAIKU, "haiku"))
    # W13-B3: Einlass-Ausfall und Form-Hinweis bilden ein lautes JSON, auch bei lesen.
    text = _lauter_ausfall((rc, out, err))
    assert text.count("Pflicht-Abschnitte") == 1 and "Einlass/Warten" in text
    zeilen = err.strip().splitlines()
    # Runde 2 cr-4: Kern-Ursache bleibt neben der lauten Ausfall-Zeile sichtbar.
    assert any("Einlass/Warten:" in z and "FEHLER" in z for z in zeilen)
    assert any("Einlass-Pruefung beendet" in z for z in zeilen)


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


# W12-C4: V1-Abweichung: die Ausgabeform ist der echte Hook-Prozessvertrag.
PFLICHT_TEXT = "\n## CWD-Konvention\nx\n## Harte Regeln\nx\n## Bericht-Format\nx\n"


def _brief_meldung(rc, out, err, werkzeug, bau=True):
    assert rc == 0
    if werkzeug == "claude":
        obj = json.loads(out)  # genau ein JSON, kein zweites Urteil
        assert set(obj) == ({"systemMessage", "hookSpecificOutput"} if bau else {"hookSpecificOutput"})
        h = obj["hookSpecificOutput"]
        assert set(h) == {"hookEventName", "additionalContext"}
        assert h["hookEventName"] == "PreToolUse"
        if bau:
            assert obj["systemMessage"] == h["additionalContext"]
        assert err == ""
        return h["additionalContext"]
    if werkzeug == "antigravity":
        assert json.loads(out) == {"decision": "allow"}
    else:
        assert out == ""
    zeilen = [z for z in err.splitlines() if "Pflicht-" in z or "Abschnitts-Pruefung" in z]
    assert len(zeilen) == 1
    return zeilen[0]


def _pass_mit_hinweis(ergebnis, werkzeug="claude", bau=False):
    # W12-C4: nur die bisher leere Ausgabe aendert sich, kein Urteil entfaellt.
    text = _brief_meldung(*ergebnis, werkzeug, bau=bau)
    erwartet = ("Pflicht-Abschnitte fehlen: CWD-Konvention, Harte Regeln, Bericht-Format. "
                "Der Helfer startet trotzdem.")
    if bau:
        erwartet += (" Bitte python scripts/brief_preflight.py brief-skelett und "
                     "python scripts/brief_preflight.py self-check verwenden.")
    if werkzeug != "claude":
        erwartet = "[helferstart_erinnerung] " + erwartet
    assert text == erwartet


def _bau_payload(text, werkzeug, **extra):
    if werkzeug == "antigravity":
        return {"toolCall": {"name": "invoke_subagent", "args": {
            "Model": "claude-sonnet-5-6", "Prompt": text}}, **extra}
    return agent(text, "claude-sonnet-5-6",
                 tool="spawn_agent" if werkzeug == "codex" else "Agent", **extra)


@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
def test_bau_ohne_pflicht_abschnitte_meldet_und_laesst_durch(koordination, werkzeug, encoding):
    text = _brief_meldung(*lauf(_bau_payload(ZEILE_BAU_SONNET, werkzeug), werkzeug,
                               env_extra={"PYTHONIOENCODING": encoding}), werkzeug)
    for name in ("CWD-Konvention", "Harte Regeln", "Bericht-Format"):
        assert name in text
    assert "trotzdem" in text and "startet" in text
    assert "python scripts/brief_preflight.py brief-skelett" in text and "self-check" in text
    assert len(_ereignisse(koordination[0])) == 1


def test_bau_mit_pflicht_abschnitten_ist_stumm(koordination):
    assert lauf(agent(ZEILE_BAU_SONNET + PFLICHT_TEXT, "claude-sonnet-5-6")) == (0, "", "")
    assert len(_ereignisse(koordination[0])) == 1


@pytest.mark.parametrize("dateiname,referenz", [
    ("mein Brief.md", '"mein Brief.md".'),
    ("mein Brief.md", None),  # absolut, weiterhin zitiert wegen Leerzeichen
    ("brief.md", "./brief.md"),
    ("brief.md", '"./brief.md"'),
    ("../brief.md", "../brief.md"),
    ("../brief.md", '"../brief.md"'),
    (".claude/brief.md", ".claude/brief.md"),
    (".claude/brief.md", '".claude/brief.md"'),
    ("brief.md", "./brief.md."),  # Satz-Ende: Punkt hinten weiter abschneiden
])
def test_brief_datei_im_auftrag_zaehlt(tmp_path, dateiname, referenz):
    # Audit: fuehrende Punkte nicht abschneiden; vollstaendiger Brief bleibt stumm.
    cwd = tmp_path / "arbeit"
    cwd.mkdir()
    brief = cwd / dateiname
    brief.parent.mkdir(parents=True, exist_ok=True)
    (cwd / "unlesbar.md").write_bytes(b"\xff\xfe")  # vorhandene, nicht UTF-8-lesbare Datei
    brief.write_text(PFLICHT_TEXT, encoding="utf-8")
    pfad = '"' + str(brief) + '".' if referenz is None else referenz
    text = ZEILE_BAU_SONNET + '\nLies `unlesbar.md` und ' + pfad
    assert lauf(agent(text, "claude-sonnet-5-6", cwd=str(cwd))) == (0, "", "")


@pytest.mark.parametrize("zitat", ["`cat brief.md`", '"Lies brief.md"', "'Lies brief.md'"])
def test_brief_pfad_im_zitierten_befehl_zaehlt(tmp_path, zitat):
    # Fund 3: der zitierte Befehl ist kein Dateiname; sein nackter Pfad ist einer.
    (tmp_path / "brief.md").write_text(PFLICHT_TEXT, encoding="utf-8")
    text = ZEILE_BAU_SONNET + "\n" + zitat
    assert lauf(agent(text, "claude-sonnet-5-6", cwd=str(tmp_path))) == (0, "", "")


@pytest.mark.parametrize("rahmen", [
    "„{}“", "»{}«", "**{}**", "`{}`", '"{}"', "'{}'", "{}",
    "({}),", "[{}].", "<{}>;", "‚{}‘", "“{}”",
])
@pytest.mark.parametrize("dateiname", ["_runtime/brief_test.md", "_runtime/mein Brief.md"])
def test_brief_pfad_in_deutschen_zeichen_und_fett_zaehlt(tmp_path, rahmen, dateiname):
    # Audit-Fund: Zitat-/Fett-Zeichen wurden Teil des Dateinamens; gueltiger Brief meldete Mangel.
    brief = tmp_path / dateiname
    brief.parent.mkdir()
    brief.write_text(PFLICHT_TEXT, encoding="utf-8")
    text = ZEILE_BAU_SONNET + "\nLies " + rahmen.format(dateiname)
    ergebnis = lauf(agent(text, "claude-sonnet-5-6", cwd=str(tmp_path)))
    if " " in dateiname and rahmen in ("{}", "({}),", "[{}].", "<{}>;"):
        _pass_mit_hinweis(ergebnis, bau=True)
    else:
        assert ergebnis == (0, "", "")


@pytest.mark.parametrize("mit_cwd", [False, True])
def test_antigravity_brief_pfad_aus_workspace(tmp_path, mit_cwd):
    # Fund 4: Prozess-cwd (.agents) ist nicht der Workspace; cwd hat aber Vorrang.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    anderer = tmp_path / "cwd"
    anderer.mkdir()
    basis = anderer if mit_cwd else workspace
    (basis / "brief.md").write_text(PFLICHT_TEXT, encoding="utf-8")
    extra = {"workspacePaths": [str(workspace)]}
    if mit_cwd:
        extra["cwd"] = str(anderer)
    payload = _bau_payload(ZEILE_BAU_SONNET + "\nLies brief.md", "antigravity", **extra)
    rc, out, err = lauf(payload, "antigravity")
    assert rc == 0 and json.loads(out) == {"decision": "allow"}
    assert "Pflicht-Abschnitte" not in err and "Abschnitts-Pruefung" not in err


@pytest.mark.parametrize("auftrag", ["lesen", "prüfen"])
def test_lesen_ohne_abschnitte_nur_hinweis(auftrag):
    text = ZEILE_HAIKU.replace("Auftrag: lesen", "Auftrag: " + auftrag)
    meldung = _brief_meldung(*lauf(agent(text, "haiku")), "claude", bau=False)
    assert "Pflicht-" in meldung and "trotzdem" in meldung
    assert "brief-skelett" not in meldung


@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("fehler", ["import", "laufzeit"])
@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
@pytest.mark.parametrize("auftrag", ["bau", "lesen", "pruefen"])
def test_abschnitts_pruefer_ausfall_ist_laut_und_laesst_durch(koordination, werkzeug, fehler, encoding, auftrag):
    vorlauf = ("sys.modules['brief_preflight'] = None; " if fehler == "import" else
               "import brief_preflight; brief_preflight.fehlende_pflicht_sektionen = "
               "lambda text: (_ for _ in ()).throw(RuntimeError('Testausfall')); ")
    # Runde 2 cr-6: eigener Pruefausfall ist bei jeder Auftragsart laut,
    # nicht der unveraenderte gesunde Hinweis auf fehlende Abschnitte.
    zeile = ZEILE_BAU_SONNET.replace("Auftrag: bau", "Auftrag: " + auftrag)
    result = lauf(_bau_payload(zeile, werkzeug), werkzeug,
                  vorlauf=vorlauf, env_extra={"PYTHONIOENCODING": encoding})
    if werkzeug == "antigravity":
        assert result[0] == 0 and json.loads(result[1]) == {"decision": "allow"}
        text = result[2]
    else:
        text = _lauter_ausfall(result)
    assert "Abschnitts-Pruefung" in text and "startet" in text
    assert ("ModuleNotFoundError" if fehler == "import" else "RuntimeError: Testausfall") in text
    assert len(_ereignisse(koordination[0])) == 1


def test_brief_pfad_suche_ist_linear_und_trennt_zitate(tmp_path):
    # Verify RED: ein frueheres `git` verschluckt den spaeteren Brief mit Leerzeichen;
    # viele Zitate oder ein langer Token fuehren ausserdem zu quadratischer Suche.
    brief = tmp_path / "_runtime" / "mein Brief.md"
    brief.parent.mkdir()
    brief.write_text(PFLICHT_TEXT, encoding="utf-8")
    text = ZEILE_BAU_SONNET + "\nNutze `git` und lies `_runtime/mein Brief.md`"
    ergebnis = lauf(agent(text, "claude-sonnet-5-6", cwd=str(tmp_path)))

    spec = importlib.util.spec_from_file_location("helferstart_linear", SCRIPT)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    for wert in ("x" * 32, "pfad.md " * 4):
        zeile = json.dumps({"werte": [wert] * 4000})
        assert len(zeile.encode("utf-8")) >= 134_000 and "\n" not in zeile
        start = perf_counter()
        kandidaten = list(hook._brief_pfad_kandidaten(zeile))
        dauer = perf_counter() - start
        # 1 s gegen vorher etwa 15 s bei 134 KB: grosser Abstand gegen Rechnerlast.
        assert dauer < 1.0, f"Pfadsuche braucht {dauer:.3f} s fuer {len(zeile)} Zeichen"
        assert ("pfad.md" in kandidaten) if ".md" in wert else not kandidaten
    assert ergebnis == (0, "", "")


def _lauter_ausfall(ergebnis):
    rc, out, err = ergebnis
    assert rc == 0
    assert len(out.splitlines()) == 1 and out.isascii()
    obj = json.loads(out)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    assert "ungeprueft" in obj["systemMessage"] and "startet" in obj["systemMessage"]
    assert "GEHEIM" not in out
    assert err.strip()
    return obj["systemMessage"]


# W13-B3 V1/V4: echte stdin-/stdout-/Encoding-Grenze; nur der Defekt wird injiziert.
# Verify RED: bisher stdout leer bei Eingabe/argv/Exception/Einlass-Ausfall.
@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("fall", ["leer", "json", "objekt", "stdin", "argv", "unbekannt",
                                  "laufzeit", "innen", "darstellung", "einlass", "kern_fehler", "spaet"]) # V4: Defekt-Injektion prueft den Guard, nicht den Befund.
def test_eigener_ausfall_ist_laut_und_laesst_durch(werkzeug, fall):
    raw, args, vorlauf, hook_vorlauf = None, None, "", ""
    if fall in ("leer", "json", "objekt"):
        raw = {"leer": "", "json": "{GEHEIM", "objekt": "[]"}[fall]
    elif fall == "stdin":
        vorlauf = "import io; sys.stdin = io.StringIO('GEHEIM'); "
    elif fall in ("argv", "unbekannt"):
        args = [] if fall == "argv" else ["--werkzeug", "GEHEIM"]
    elif fall == "laufzeit":
        hook_vorlauf = "def _lauf(*a):\n raise RuntimeError('GEHEIM')\n"
    elif fall == "innen":
        hook_vorlauf = "def pruefe(*a):\n raise RuntimeError('GEHEIM')\n"
    elif fall == "darstellung":
        hook_vorlauf = ("class Defekt(Exception):\n def __str__(self):\n  raise ValueError('GEHEIM')\n"
                        "def pruefe(*a):\n raise Defekt()\n")
    elif fall == "spaet":
        hook_vorlauf = "def einlass_helfer(*a):\n raise RuntimeError('GEHEIM')\n"
    elif fall == "einlass":
        vorlauf = ("startkoordination.einlass = lambda *a, **k: "
                   "(_ for _ in ()).throw(RuntimeError('Kernursache')); ")
    elif fall == "kern_fehler":
        # Runde 2 cr-2: nur Ticket.grund=fehler ist Einlass-Ausfall, nicht jede FEHLER-Zeile.
        vorlauf = ("import contextlib; from types import SimpleNamespace; exec(\"@contextlib.contextmanager\\n"
                   "def fehler(*a, **k):\\n print('[startkoordination] FEHLER Kernursache', file=sys.stderr)\\n yield SimpleNamespace(grund='fehler')\\n\"); "
                   "startkoordination.einlass = fehler; ")
    payload = _bau_payload(ZEILE_BAU_SONNET.replace("Auftrag: bau", "Auftrag: lesen"), werkzeug)
    result = lauf(payload, werkzeug, raw=raw, args=args, vorlauf=vorlauf,
                  hook_vorlauf=hook_vorlauf, env_extra={"PYTHONIOENCODING": "cp1252"})
    # Runde 2 cr-4: unerwartete innere Fehler bleiben im JSON typ-only,
    # ihre Darstellung ist aber auf stderr auffindbar (kein stiller Ursachenverlust).
    if fall in ("laufzeit", "innen", "spaet"):
        assert "RuntimeError: GEHEIM" in result[2] and "GEHEIM" not in result[1]
    if werkzeug == "antigravity" and fall not in ("argv", "unbekannt"):
        assert result[0] == 0 and json.loads(result[1]) == {"decision": "allow"}
        assert result[2].strip()
    else:
        text = _lauter_ausfall(result)
        if fall == "spaet":
            assert "Pflicht-Abschnitte" in text


# Verify RED: beide Karten-Lesestellen lieferten deny statt lautem Durchlass.
@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
# Runde 2 cr-3: liste ist kein ungeprueftes Urteil; eigener Hinweis-Test unten.
@pytest.mark.parametrize("stelle", ["quelle", "freigabe"])
def test_unlesbare_karte_bei_bau_laesst_laut_durch(koordination, werkzeug, stelle):
    vorlauf = ("import modellkarte; "
               "modellkarte.kategorie_quelle = lambda: {('claude', 'x'): {}, ('codex', 'x'): {}}; "
               "modellkarte.bau_freigegeben = lambda *a: False; ")
    name = {"quelle": "kategorie_quelle", "freigabe": "bau_freigegeben"}[stelle]
    # Eigene Baustein-Ursache ist kein Auftragstext und muss sichtbar bleiben (cr-4).
    vorlauf += f"modellkarte.{name} = lambda *a: (_ for _ in ()).throw(OSError('Kernursache')); "
    text = _lauter_ausfall(lauf(_bau_payload(ZEILE_BAU_SONNET, werkzeug), werkzeug, vorlauf=vorlauf))
    assert "Bau-Freigabe" in text and "Karte reparieren" in text and "OSError" in text
    assert text.count("Pflicht-Abschnitte") == 1
    assert len(_ereignisse(koordination[0])) == 1


# Verify RED: Einlass-Ausfall nur stderr, nicht im bereits ausgegebenen Hinweis-JSON.
@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
@pytest.mark.parametrize("karte_auch", [False, True])
def test_einlass_ausfall_und_abschnitts_hinweis_sind_ein_json(werkzeug, karte_auch):
    vorlauf = ("startkoordination.einlass = lambda *a, **k: "
               "(_ for _ in ()).throw(RuntimeError('Kernursache')); ")
    payload = agent(ZEILE_HAIKU, "haiku")
    if karte_auch:
        vorlauf += ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
                    "(_ for _ in ()).throw(OSError('Kernursache')); ")
        payload = _bau_payload(ZEILE_BAU_SONNET, werkzeug)
    text = _lauter_ausfall(lauf(payload, werkzeug, vorlauf=vorlauf))
    assert text.count("Pflicht-Abschnitte") == 1 and "Einlass" in text
    if karte_auch:
        assert text.count("Bau-Freigabe ungeprueft") == 1


# Hans 2026-12-29, m: bekanntes Nein bleibt Hinweis, auch bei defekter Erlaeuterung.
@pytest.mark.parametrize("werkzeug,check", [("claude", ist_fund_hinweis), ("codex", ist_fund_hinweis)])
@pytest.mark.parametrize("stelle", ["tokens", "liste", "alias_stand"])
def test_fund_bleibt_auch_wenn_die_freigaben_liste_ausfaellt(koordination, werkzeug, check, stelle):
    vorlauf = ("import modellkarte; "
               "modellkarte.kategorie_quelle = lambda: {('claude', 'x'): {}, ('codex', 'x'): {}}; "
               "modellkarte.bau_freigegeben = lambda *a: False; ")
    if stelle == "liste":
        vorlauf += "modellkarte.bau_freigegebene = lambda: (_ for _ in ()).throw(OSError('Kartenursache')); "
    elif stelle == "alias_stand":
        # Runde 3 Verify RED: fehlender Alias-Stand hob das feststehende Nein auf.
        vorlauf += "del modellkarte.AGENT_ALIAS_STAND; "
    else:
        vorlauf += ("modellkarte.kategorie_quelle = lambda: {('claude', 'claude-sonnet-5-6'): "
                    "{'freigabe': [None, 'bau']}, ('codex', 'claude-sonnet-5-6'): "
                    "{'freigabe': [None, 'bau']}}; ")
    rc, out, err = lauf(_bau_payload(ZEILE_BAU_SONNET, werkzeug), werkzeug, vorlauf=vorlauf)
    assert rc == 0
    text = check(out)
    assert "keine Bau-Freigabe" in text and "nicht lesbar" in text
    assert "ausgefallen" not in out and "Abweisung" not in err
    if stelle == "alias_stand":
        assert "Alias-Stand: nicht lesbar" in text
        assert "Alias-Stand nicht lesbar: AttributeError" in err
    assert len(_ereignisse(koordination[0])) == 1


# Runde 2 Verify RED: Nebenfehler nach gewaehrtem Einlass wurde faelschlich Ausfall.
@pytest.mark.parametrize("art", ["export", "messung", "loeschen", "zusatz"])
@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
def test_nebenfehler_des_einlasses_ist_kein_ausfall(werkzeug, art):
    vorlauf = ("import contextlib; from types import SimpleNamespace; exec("
               + repr("@contextlib.contextmanager\ndef nebenfehler(*a, **k):\n"
                      f" print('[startkoordination] FEHLER {art}: Nebenursache', file=sys.stderr)\n"
                      " print('[startkoordination] wartet auf Einlass: Platz 1', file=sys.stderr)\n"
                      " yield SimpleNamespace(grund='frei')\n")
               + "); startkoordination.einlass = nebenfehler; ")
    rc, out, err = lauf(agent(ZEILE_HAIKU + PFLICHT_TEXT, "haiku"), werkzeug, vorlauf=vorlauf)
    assert (rc, out) == (0, "")
    assert "ausgefallen" not in err
    assert "Einlass/Warten:" in err and "wartet auf Einlass" in err
    assert f"FEHLER {art}: Nebenursache" in err


# Runde 2 Verify RED: Ursache/Wartezeilen gingen verloren, Typ allein reicht nicht.
@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
@pytest.mark.parametrize("stelle", ["karte", "einlass", "ticket", "abschnitt", "darstellung"])
def test_ausfall_ursache_bleibt_auffindbar(werkzeug, stelle):
    vorlauf, hook_vorlauf = "", ""
    payload = agent(ZEILE_HAIKU + PFLICHT_TEXT, "haiku")
    if stelle == "karte":
        payload = _bau_payload(ZEILE_BAU_SONNET + PFLICHT_TEXT, werkzeug)
        vorlauf = ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
                   "(_ for _ in ()).throw(OSError('Bausteinursache\\nzweite Zeile\\u2192')); ")
    elif stelle in ("einlass", "ticket"):
        code = ("@contextlib.contextmanager\ndef defekt(*a, **k):\n"
                " print('[startkoordination] wartet auf Einlass: Platz 1', file=sys.stderr)\n"
                " print('[startkoordination] FEHLER sperre_ordner: ' + 'x'*450 + ' ENDE', file=sys.stderr)\n")
        code += (" raise OSError('Bausteinursache\\nzweite Zeile\\u2192')\n yield\n" if stelle == "einlass"
                 else " yield SimpleNamespace(grund='fehler')\n")
        vorlauf = ("import contextlib; from types import SimpleNamespace; exec(" + repr(code)
                   + "); startkoordination.einlass = defekt; ")
    elif stelle == "abschnitt":
        vorlauf = ("import brief_preflight; brief_preflight.fehlende_pflicht_sektionen = "
                   "lambda text: (_ for _ in ()).throw(OSError('Bausteinursache\\nzweite Zeile\\u2192')); ")
    else:
        hook_vorlauf = ("class Defekt(Exception):\n def __str__(self):\n  raise ValueError('GEHEIM')\n"
                        "def kaputt(*a):\n raise Defekt()\n"
                        "bau_freigabe_hinweis = kaputt\n")
        payload = _bau_payload(ZEILE_BAU_SONNET + PFLICHT_TEXT, werkzeug)
    # brief_preflight stellt beim Import stderr auf UTF-8 um; die echte cp1252-
    # Grenze daher NACH diesem Import herstellen, nicht nur per Umgebungsvariable.
    vorlauf = "import brief_preflight; " + vorlauf
    hook_vorlauf += "\nsys.stderr.reconfigure(encoding='cp1252')\n"
    result = lauf(payload, werkzeug, vorlauf=vorlauf, hook_vorlauf=hook_vorlauf,
                  env_extra={"PYTHONIOENCODING": "cp1252"})
    text = _lauter_ausfall(result)
    if stelle in ("karte", "einlass", "abschnitt"):
        assert "OSError: Bausteinursache zweite Zeile\u2192" in text
        assert "OSError: Bausteinursache zweite Zeile\\u2192" in result[2]
    if stelle in ("einlass", "ticket"):
        assert "Einlass/Warten:" in result[2] and "wartet auf Einlass" in result[2]
        assert "x"*450 + " ENDE" in result[2]  # kein Abschneiden der Kern-Ursache
    if stelle == "darstellung":
        assert "Defekt" in text


# Hans 2026-12-29, m: Form-/Freigabe-Funde sind Hinweise, keine Abweisungen.
# V1: echte stdin/stdout/cp1252-Grenze; nur CPU-Messquelle ist isoliert.
# Naechster Alt-Test test_claude_model_fehlt pruefte weder Durchlass noch Einlass.
@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("fall,erwartet", [
    ("modell", "Parameter 'model' fehlt"),
    ("inherit", "Parameter 'model' fehlt"),
    ("zeile", "Begründungszeile fehlt"),
    ("auftrag", "Feld 'Auftrag' fehlt"),
    ("unbekannt", "Auftrag 'bauen' ist unbekannt"),
    ("mismatch", "stimmt nicht"),
    ("grund", "erfordert eine Begründung"),
    ("freigabe", "keine Bau-Freigabe"),
])
def test_form_und_freigabe_funde_melden_und_lassen_durch(koordination, werkzeug, fall, erwartet):
    text, modell = ZEILE_HAIKU, "haiku"
    if fall in ("modell", "inherit"):
        modell = "inherit" if fall == "inherit" else None
    elif fall == "zeile":
        text = "GEHEIMER_AUFTRAG"
    elif fall == "auftrag":
        text, modell = ZEILE_ALT_OHNE_AUFTRAG, "opus"
    elif fall == "unbekannt":
        text = ZEILE_HAIKU.replace("Auftrag: lesen", "Auftrag: bauen")
    elif fall == "mismatch":
        modell = "opus"
    elif fall == "grund":
        text, modell = ZEILE_OPUS_OHNE, "opus"
    elif fall == "freigabe":
        text, modell = ZEILE_BAU_OPUS, "opus"
    if werkzeug == "antigravity":
        payload = {"toolCall": {"name": "invoke_subagent", "args": {"Prompt": text, "Model": modell}}}
    else:
        payload = agent(text, modell, tool="spawn_agent" if werkzeug == "codex" else "Agent")
    # V4: fremde Kartenquelle simuliert ein bekanntes Nein auch fuer Codex/AGY.
    vorlauf = ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
               "{('claude', 'x'): {}, ('codex', 'x'): {}, ('antigravity', 'x'): {}}; "
               "modellkarte.bau_freigegeben = lambda *a: False; ")
    rc, out, err = lauf(payload, werkzeug, vorlauf=vorlauf,
                        env_extra={"PYTHONIOENCODING": "cp1252"})
    assert rc == 0 and len(out.splitlines()) == 1 and out.isascii()
    obj = json.loads(out)
    if werkzeug == "antigravity":
        assert obj == {"decision": "allow"}
        meldung = err
    else:
        assert set(obj) == {"systemMessage", "hookSpecificOutput"}
        assert obj["hookSpecificOutput"] == {"hookEventName": "PreToolUse",
                                              "additionalContext": obj["systemMessage"]}
        meldung = obj["systemMessage"]
    # cp1252 stderr kann Umlaute als ASCII-Escape darstellen.
    assert erwartet in meldung or erwartet.encode("ascii", errors="backslashreplace").decode("ascii") in meldung
    assert "startet trotzdem" in meldung and "zurückgewiesen" not in meldung
    assert "GEHEIMER_AUFTRAG" not in out + err
    assert len(_ereignisse(koordination[0])) == 1
    assert len(_ereignisse(koordination[0], "freigabe")) == 1
    if fall in ("zeile", "auftrag", "unbekannt"):
        assert "Pflicht-Abschnitte" not in out + err


# Hans 2026-12-29, m; Plan Beispiel 6: meldet er nur und blockiert nicht.
# Naechster Alt-Test test_einlass_ausfall_und_abschnitts_hinweis_sind_ein_json
# hatte keinen Form-Fund; dieser Test faengt fruehen Return und doppeltes JSON.
@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
def test_fund_und_weitere_meldungen_sind_ein_json(koordination, werkzeug):
    vorlauf = ("startkoordination.einlass = lambda *a, **k: "
               "(_ for _ in ()).throw(RuntimeError('Einlassursache')); ")
    # V1/V4: echter Hook-Prozess, ausschliesslich Einlass-Defekt injiziert.
    rc, out, err = lauf(_bau_payload(ZEILE_HAIKU, werkzeug), werkzeug, vorlauf=vorlauf)
    assert rc == 0 and len(out.splitlines()) == 1 and out.isascii()
    obj = json.loads(out)
    if werkzeug == "antigravity":
        assert obj == {"decision": "allow"}
        text = err
    else:
        assert set(obj) == {"systemMessage", "hookSpecificOutput"}
        assert obj["hookSpecificOutput"] == {"hookEventName": "PreToolUse",
                                              "additionalContext": obj["systemMessage"]}
        text = obj["systemMessage"]
    assert text.count("stimmt nicht") == 1
    assert text.count("Pflicht-Abschnitte fehlen") == 1
    assert text.count("Einlass/Warten ungeprueft") == 1


# Verify RED: ein frueher Return verdeckt weitere Form-Funde und die Karte.
# V1/V4: echter Hook-/Encoding-Vertrag; nur Karten-Systemgrenze injiziert.
@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("fall", ["modell_und_weg", "grund_und_freigabe",
                                  "mismatch_grund_freigabe", "karte", "nicht_abfragbar"])
def test_mehrere_funde_stehen_alle_im_hinweis(koordination, werkzeug, fall):
    text = "Weg: nativ, weil Formtest · Auftrag: bau · Modell: opus"
    modell, vorlauf = "opus", ""
    erwartet = ["erfordert eine Begründung", "keine Bau-Freigabe"]
    if fall == "modell_und_weg":
        text, modell = "GEHEIMER_AUFTRAG", None
        erwartet = ["Parameter 'model' fehlt", "Begründungszeile fehlt"]
        # Ohne Modell darf die Bau-Karte gar nicht angefragt werden.
        vorlauf = ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
                   "(_ for _ in ()).throw(AssertionError('Karte nicht erwartet')); ")
    elif fall == "mismatch_grund_freigabe":
        # Der Aufruf (opus), nicht die Kleinliste im Text, bestimmt Grund/Freigabe.
        text = text.replace("Modell: opus", "Modell: haiku")
        erwartet.insert(0, "stimmt nicht")
    elif fall == "karte":
        erwartet = ["erfordert eine Begründung", "Bau-Freigabe ungeprueft", "OSError: Kartenursache"]
        vorlauf = ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
                   "(_ for _ in ()).throw(OSError('Kartenursache')); ")
    elif fall == "nicht_abfragbar":
        erwartet = ["erfordert eine Begründung", "Bau-Freigabe nicht abfragbar"]
        vorlauf = "import modellkarte; modellkarte.kategorie_quelle = lambda: {}; "
    if fall in ("grund_und_freigabe", "mismatch_grund_freigabe"):
        # Die isolierte Karte hat keinen Alias-Eintrag: agent_alias('opus')
        # liefert darum 'opus', nicht den Abrufnamen der echten Karte.
        vorlauf = ("import modellkarte; modellkarte.kategorie_quelle = lambda: "
                   "{('claude', 'x'): {}, ('codex', 'x'): {}, ('antigravity', 'x'): {}}; "
                   "modellkarte.bau_freigegeben = lambda cli, model: False if model == "
                   "'opus' else (_ for _ in ()).throw(AssertionError('falsches Modell')); ")
    if werkzeug == "antigravity":
        payload = {"toolCall": {"name": "invoke_subagent", "args": {"Prompt": text + PFLICHT_TEXT,
                                                                        "Model": modell}}}
    else:
        payload = agent(text + PFLICHT_TEXT, modell,
                        tool="spawn_agent" if werkzeug == "codex" else "Agent")
    rc, out, err = lauf(payload, werkzeug, vorlauf=vorlauf,
                        env_extra={"PYTHONIOENCODING": "cp1252"})
    assert rc == 0 and len(out.splitlines()) == 1 and out.isascii()
    if werkzeug == "antigravity":
        assert json.loads(out) == {"decision": "allow"}
        meldung = err
        erwartet = [w.encode("ascii", errors="backslashreplace").decode("ascii") for w in erwartet]
    else:
        meldung = ist_fund_hinweis(out)
    for wort in erwartet:
        assert meldung.count(wort) == 1, meldung
    assert meldung.count("Bitte Auftrag um folgende Zeile") == 1
    assert meldung.count("Der Helfer startet trotzdem") == 1
    assert "GEHEIMER_AUFTRAG" not in out + err
    assert "Karte nicht erwartet" not in out + err
    assert len(_ereignisse(koordination[0])) == 1
    assert len(_ereignisse(koordination[0], "freigabe")) == 1


# Verify RED: Nicht-Objekt-Argumente loesten einen internen Ausfall aus und
# uebersprangen den Einlass; Codex verdeckte ausserdem die fehlende Weg-Zeile.
# V1: echte stdin/stdout/cp1252-Grenze; nur CPU-Messquelle ist isoliert.
@pytest.mark.parametrize("werkzeug", ["claude", "codex", "antigravity"])
@pytest.mark.parametrize("argumente", ["GEHEIMER_AUFTRAG", ["GEHEIMER_AUFTRAG"], 7, True])
def test_falsch_geformte_argumente_melden_und_zaehlen(koordination, werkzeug, argumente):
    if werkzeug == "antigravity":
        payload = {"toolCall": {"name": "invoke_subagent", "args": argumente}}
    else:
        payload = {"tool_name": "spawn_agent" if werkzeug == "codex" else "Agent",
                   "tool_input": argumente}
    rc, out, err = lauf(payload, werkzeug, env_extra={"PYTHONIOENCODING": "cp1252"})
    assert rc == 0 and len(out.splitlines()) == 1 and out.isascii()
    if werkzeug == "antigravity":
        assert json.loads(out) == {"decision": "allow"}
        meldung = err
    else:
        meldung = ist_fund_hinweis(out)
    for fund in ("Parameter 'model' fehlt", "Begründungszeile fehlt"):
        erwartet = (fund.encode("ascii", errors="backslashreplace").decode("ascii")
                    if werkzeug == "antigravity" else fund)
        assert meldung.count(erwartet) == 1
    assert "startet trotzdem" in meldung
    assert "GEHEIMER_AUFTRAG" not in out + err
    for falsch in ("interner Fehler", "Interne Ursache", "ausgefallen", "Pflicht-Abschnitte"):
        assert falsch not in out + err
    assert len(_ereignisse(koordination[0])) == 1
    assert len(_ereignisse(koordination[0], "freigabe")) == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
