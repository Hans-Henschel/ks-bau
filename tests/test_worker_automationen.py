"""#3028 T2-A: Bot-Wecker aus dem Zeitplan. Orca ist immer eine Attrappe (kein echter Aufruf)."""
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import worker_automationen as wau


# Naechster: test_soul_angleichen_setzt_werte_vor_vergleich_ein prueft nur eine Quelle.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_soul_angleichen_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    monkeypatch.setattr(wau, '_REPO', w.werkstatt)
    for root, text in ((w.werkstatt, 'alt'), (w.werkzeug, 'neu')):
        bots = root / 'docs/worker/bots'
        bots.mkdir()
        (bots / 'ks-probe.SOUL.md').write_text(text, encoding='utf-8')
    bot = tmp_path / 'bots/ks-probe'
    bot.mkdir(parents=True)
    (bot / 'SOUL.md').write_text('alt', encoding='utf-8')
    assert wau.soul_angleichen('ks-probe', schreiben=True, bots_dir=bot.parent, ausgabe=lambda t: None) == 0
    assert (bot / 'SOUL.md').read_text(encoding='utf-8') == 'neu'
    assert len(list((w.werkstatt / '_runtime/soul_sicherung').glob('*'))) == 1
    assert not (w.werkzeug / '_runtime').exists()

# Nachbesserung 3: vorhandener soul-Test schreibt aus einem normalen Ort, nicht aus einem Ticket.
@pytest.mark.parametrize('rel', ['Bau_System.worktrees/7', 'ks-bau/7', 'kalter-stern/7'])
def test_text_ort_soul_ticket_nur_anzeigen(tmp_path, monkeypatch, rel):
    from test_worker_werte import text_orte
    import worker_werte
    w = text_orte(tmp_path, monkeypatch)
    code = tmp_path / rel
    quelle = code / 'docs/worker/bots/ks-probe.SOUL.md'
    quelle.parent.mkdir(parents=True)
    quelle.write_text('neu', encoding='utf-8')
    monkeypatch.setattr(worker_werte, '__file__', str(code / 'scripts/worker_werte.py'))
    bot = tmp_path / 'bots/ks-probe'
    bot.mkdir(parents=True)
    (bot / 'SOUL.md').write_text('alt', encoding='utf-8')
    args = dict(repo=w.werkstatt, bots_dir=bot.parent, ausgabe=lambda t: None)
    assert wau.soul_angleichen('ks-probe', **args) == wau.EXIT_ABWEICHUNG
    with pytest.raises(WorkerFehler, match='Ticket-Ordner'):
        wau.soul_angleichen('ks-probe', schreiben=True, **args)
    assert (bot / 'SOUL.md').read_text(encoding='utf-8') == 'alt'
    assert not (w.werkstatt / '_runtime').exists()


from worker_ablage import WorkerFehler

HAIKU = ("claude", "claude-haiku-5-5")
BOT = "ks-waechter"
# Werkstatt-Ort der versionierten Wecker-Befehle: der eigene Baum (Wurzel-Vertrag 7.2).
ARBEITSORDNER = REPO.as_posix()  # Werkstatt-Wurzel der Tests: der eigene Baum (conftest setzt REPO_ROOT)


def routing():
    return [("opencode", "x/y"), HAIKU]


@pytest.fixture(autouse=True)
def ohne_echte_werkzeug_kopie(monkeypatch):
    """Diese Tests pruefen die Lage ohne zweites Repo; eine Kopie auf dem Rechner darf sie nicht umlenken."""
    monkeypatch.setattr(wau, "_klon_ort", lambda: None)
    import model_registry
    kandidaten = model_registry.alle_kandidaten()
    kandidaten.append(dict(cli=HAIKU[0], model=HAIKU[1], hersteller="anthropic", quelle="test"))
    monkeypatch.setattr(model_registry, "alle_kandidaten", lambda: kandidaten)


@pytest.fixture
def plan():
    # Zeitplan des eigenen Baums (nicht der Werkstatt am Ort-Einstellungs-Ziel): der Test prueft den Baum-Stand.
    # V7 (Nachtrag Luecke 6 U1 #5029): Zeitplan-Kopie unter tests/fixtures statt docs/worker (Papier); geprueft wird die Produkt-Funktion.
    return wau.plan_lesen(REPO / "tests/fixtures/worker_vorlagen/docs/worker/zeitplan.json")


def als_orca_wecker(soll, bot_kennung="bot-1"):
    """Orcas Speicherform (Quelle im Modul-Kopf: stablyai/orca, Abruf 2026-11-29)."""
    return {"id": "a-" + soll["name"], "name": soll["name"], "rrule": soll["cron"],
            "timezone": soll["zeitzone"], "prompt": soll["prompt"], "enabled": False,
            "precheck": {"command": soll["precheck"], "timeoutSeconds": soll["precheck_timeout_s"] if soll["precheck_timeout_s"] is not None else 60},
            "missedRunGraceMinutes": soll["nachhol"],
            "bot": {"botId": bot_kennung, "runsIn": soll["runs_in"],
                    "agentSetup": {"agent": soll["agent"], "launch": {"model": soll["modell"]}}}}


class Orca:
    def __init__(self, wecker=(), bots=((BOT, "bot-1"),), create_rc=0):
        self.wecker, self.bots, self.create_rc, self.aufrufe = list(wecker), bots, create_rc, []

    def __call__(self, argv):
        self.aufrufe.append(argv)
        if argv[:2] == ["bot", "list"]:
            ergebnis = {"bots": [{"name": n, "id": i} for n, i in self.bots]}
        elif argv[:2] == ["automations", "list"]:
            ergebnis = {"automations": self.wecker}
        else:
            assert argv[:2] == ["automations", "create"], argv
            # Orca-Vertrag, Live-Ablehnung 2026-12-13 (#4085 E5a).
            if "--runs-in" in argv and wert(argv, "--runs-in") == "chat" and (
                "--model" in argv or "--effort" in argv
                or ("--agent" in argv and wert(argv, "--agent") != "bot")
            ):
                return 1, "{}", CHAT_VERTRAG
            return self.create_rc, "{}", "abgelehnt" if self.create_rc else ""
        return 0, json.dumps({"id": "r", "ok": True, "result": ergebnis}), ""

    def angelegt(self):
        return [a for a in self.aufrufe if a[:2] == ["automations", "create"]]


def soll(plan, name):
    r = next(x for x in plan["routinen"] if x["routine"] == name)
    return wau.soll_wecker(plan, r, *HAIKU)


def lauf(funktion, *args, **kwargs):
    zeilen = []
    rc = funktion(*args, ausgabe=zeilen.append, **kwargs)
    return rc, "\n".join(zeilen)


def wert(argv, schalter):
    return argv[argv.index(schalter) + 1]


CHAT_VERTRAG = ("A run in a chat continues on that chat's agent, so --agent, --model "
                "and --effort need --runs-in new.")


def chef_soll(plan, runs_in="chat"):
    r = dict(next(w for w in plan["wachen"] if w["wache"] == "chef-wache"), runs_in=runs_in)
    if runs_in == "new":
        r["modell"] = HAIKU[1]  # Neues Verhalten: explizite Wache braucht routing-Freigabe.
    return wau.soll_wecker(plan, r, *HAIKU, main_root="X")


# Fehler: Chat-Wecker setzt bisher ein von Orca verbotenes eigenes Modell.
def test_create_argv_chat_ohne_agent_und_modell(plan):
    s = chef_soll(plan)
    argv = wau.create_argv(s)
    assert s["agent"] is None and s["modell"] is None
    assert wert(argv, "--runs-in") == "chat"
    assert "--agent" not in argv and "--model" not in argv


# Absicherung: die Chat-Korrektur darf das eigene Setup des new-Pfads nicht entfernen.
def test_create_argv_new_mit_agent_und_modell(plan):
    s = chef_soll(plan, "new")
    argv = wau.create_argv(s)
    assert wert(argv, "--runs-in") == "new"
    assert wert(argv, "--agent") == s["agent"] == HAIKU[0]
    assert wert(argv, "--model") == s["modell"]
    assert s["modell"] is not None


# Fehler: unbekannte Chat-agentSetup-Form wird als Modell-/Agent-Drift gemeldet.
def test_vergleichen_chat_meldet_kein_modell_soll(plan):
    s = chef_soll(plan)
    for setup in ({"agent": "beliebig", "launch": {"model": "fremd"}}, None, {}):
        ist = als_orca_wecker(s)
        if setup is None:
            del ist["bot"]["agentSetup"]
        else:
            ist["bot"]["agentSetup"] = setup
        assert wau.vergleichen(s, ist, "bot-1") == []
        ist["bot"]["runsIn"] = "new"
        assert any("Läuft in" in z for z in wau.vergleichen(s, ist, "bot-1"))


# Fehler: permissive Attrappe verdeckt Orcas Ablehnung bis zur Live-Umstellung.
def test_attrappen_orca_lehnt_chat_mit_modell_ab(plan):
    argv = wau.create_argv(chef_soll(plan))
    orca = Orca()
    assert orca(argv)[0] == 0
    for zusatz in (["--agent", "claude"], ["--model", HAIKU[1]], ["--effort", "high"]):
        rc, _, err = orca(argv + zusatz)
        assert rc != 0 and err == CHAT_VERTRAG
    assert orca(argv + ["--agent", "bot"])[0] == 0
    assert orca(wau.create_argv(chef_soll(plan, "new")))[0] == 0


def test_kein_bot_name_im_skript():
    assert "ks-" not in (REPO / "scripts" / "worker_automationen.py").read_text(encoding="utf-8")


def test_zeigen_neuerungen_bericht_ausserhalb_zeitplan(plan):
    """Verify RED faengt vorab: der geregelte Wochen-Wecker am Spaeher gilt als ABWEICHUNG (Exit 1)."""
    bots = (("ks-spaeher", "s-1"), (BOT, "bot-1"))
    bericht = {"name": "KS-Neuerungen-Bericht", "bot": {"botId": "s-1"}}
    rc, text = lauf(wau.zeigen, plan, "ks-spaeher", orca=Orca(wecker=[bericht], bots=bots), routing=routing)
    assert rc == 0 and "ABWEICHUNG ·" not in text
    assert "KS-Neuerungen-Bericht · Info · außerhalb des Zeitplans laut Regel (#5434)" in text
    rc, text = lauf(wau.zeigen, plan, "ks-spaeher", orca=Orca(wecker=[bericht, dict(bericht)], bots=bots),
                    routing=routing)
    assert rc == 1 and "KS-Neuerungen-Bericht · ABWEICHUNG · 2 Wecker mit dem Namen KS-Neuerungen-Bericht" in text
    am_waechter = {"name": "KS-Neuerungen-Bericht", "bot": {"botId": "bot-1"}}
    rc, text = lauf(wau.zeigen, plan, BOT, orca=Orca(wecker=[am_waechter], bots=bots), routing=routing)
    assert rc == 1 and "ABWEICHUNG · Wecker 'KS-Neuerungen-Bericht' am Bot %s" % BOT in text
    briefing = {"name": "KS-Morgen-Briefing", "bot": {"botId": "s-1"}}
    rc, text = lauf(wau.zeigen, plan, "ks-spaeher", orca=Orca(wecker=[briefing, bericht], bots=bots),
                    routing=routing)
    assert rc == 0 and "KS-Morgen-Briefing · Info · außerhalb des Zeitplans laut Regel (#5206)" in text


def test_karte_unlesbar_ist_laut():
    def kaputt():
        raise RuntimeError("weg")
    with pytest.raises(WorkerFehler, match="Bot-Wecker-Wahl fehlgeschlagen: weg"):
        wau.modell_waehlen(kaputt)


def test_echte_karte_liefert_modell_in_der_grenze():
    agent, modell = wau.modell_waehlen()
    assert agent == "claude" and re.fullmatch(r"claude-(haiku|sonnet)-.+", modell)


@pytest.mark.parametrize("antwort", [
    (1, "", "kaputt"), (0, "kein json", ""), (0, '{"ok": false, "result": {}}', ""), (0, '{"ok": true}', "")])
def test_orca_fehler_exit_2(antwort, capsys):
    assert wau.main(["zeigen", "--bot", BOT], orca=lambda argv: antwort) == wau.EXIT_FEHLER
    assert "FEHLER" in capsys.readouterr().out


def test_batch_huelle_verweigert_veraenderbare_argumente(monkeypatch):
    monkeypatch.delenv("KS_ORCA_BIN", raising=False)
    monkeypatch.setattr(wau.shutil, "which", lambda name: "C:/x/orca.cmd")
    monkeypatch.setattr(wau.subprocess, "run", lambda *a, **k: pytest.fail("darf nicht starten"))
    with pytest.raises(WorkerFehler, match="Batch"):
        wau.orca_lauf(["automations", "create", "--prompt", 'a "b"'])


class _Lauf:
    returncode, stdout, stderr = 0, "ok", ""


def test_orca_lauf_nimmt_ks_orca_bin(monkeypatch, tmp_path):
    exe = tmp_path / "orca.exe"
    exe.write_text("", encoding="utf-8")
    gerufen = []
    monkeypatch.setenv("KS_ORCA_BIN", str(exe))
    monkeypatch.setattr(wau.shutil, "which", lambda name: pytest.fail("PATH darf nicht gefragt werden"))
    monkeypatch.setattr(wau.subprocess, "run", lambda cmd, **k: gerufen.append(cmd) or _Lauf())
    assert wau.orca_lauf(["x", "y"]) == (0, "ok", "")
    assert gerufen == [[str(exe), "x", "y"]]


def test_orca_lauf_ks_orca_bin_fehlt_laut(monkeypatch, tmp_path):
    weg = str(tmp_path / "gibt_es_nicht.exe")
    monkeypatch.setenv("KS_ORCA_BIN", weg)
    # Stiller Rueckfall auf PATH waere der Fehler: which liefert hier ein Orca, das NICHT genommen werden darf.
    monkeypatch.setattr(wau.shutil, "which", lambda name, **k: "C:/pfad/orca.exe" if name == "orca" else None)
    monkeypatch.setattr(wau.subprocess, "run", lambda *a, **k: pytest.fail("darf nicht starten"))
    with pytest.raises(WorkerFehler, match="KS_ORCA_BIN.*gibt_es_nicht"):
        wau.orca_lauf(["x"])


def test_orca_lauf_ohne_env_nimmt_which(monkeypatch):
    gerufen = []
    monkeypatch.delenv("KS_ORCA_BIN", raising=False)
    monkeypatch.setattr(wau.shutil, "which", lambda name, **k: "C:/pfad/orca.exe")
    monkeypatch.setattr(wau.subprocess, "run", lambda cmd, **k: gerufen.append(cmd) or _Lauf())
    wau.orca_lauf(["x"])
    assert gerufen == [["C:/pfad/orca.exe", "x"]]


def test_batch_huelle_gilt_auch_fuer_ks_orca_bin(monkeypatch, tmp_path):
    exe = tmp_path / "orca.cmd"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("KS_ORCA_BIN", str(exe))
    monkeypatch.setattr(wau.subprocess, "run", lambda *a, **k: pytest.fail("darf nicht starten"))
    with pytest.raises(WorkerFehler, match="Batch"):
        wau.orca_lauf(["a", 'b "c"'])


def test_soul_angleichen(tmp_path, monkeypatch):
    # Ohne Luecken darf Angleichen weder Namensliste noch Rechnerwerte oeffnen.
    monkeypatch.setattr(wau.worker_werte, 'laden', lambda *a, **k: pytest.fail('Wertedatei geoeffnet'))
    quelle = tmp_path / "repo/docs/worker/bots/x.SOUL.md"
    quelle.parent.mkdir(parents=True)
    quelle.write_text("neu\n", encoding="utf-8")
    args = {"repo": tmp_path / "repo", "bots_dir": tmp_path / "bots"}
    with pytest.raises(WorkerFehler, match="Bot-Ordner fehlt"):
        wau.soul_angleichen("x", schreiben=True, **args)
    assert not (tmp_path / "bots").exists()
    ziel = tmp_path / "bots/x/SOUL.md"
    ziel.parent.mkdir(parents=True)
    ziel.write_text("alt\n", encoding="utf-8")
    rc, text = lauf(wau.soul_angleichen, "x", **args)
    assert rc == 1 and "-alt" in text and "+neu" in text and ziel.read_text(encoding="utf-8") == "alt\n"
    rc, _ = lauf(wau.soul_angleichen, "x", schreiben=True, **args)
    sicherungen = list((tmp_path / "repo/_runtime/soul_sicherung").iterdir())
    assert rc == 0 and ziel.read_bytes() == quelle.read_bytes()
    assert [s.read_text(encoding="utf-8") for s in sicherungen] == ["alt\n"]
    assert quelle.read_text(encoding="utf-8") == "neu\n"
    assert lauf(wau.soul_angleichen, "x", **args)[0] == 0
    with pytest.raises(WorkerFehler, match="ungültig"):
        wau.soul_angleichen("../x", **args)


# Naechster: Hauptordner-Test kennt keine Werte-Luecken, CRLF oder Werte-Datei.
# U1 Beispiel 1 | „dann ist das Ergebnis Zeichen für Zeichen der ursprüngliche Text“.
@pytest.mark.parametrize('ende', ['\n', '\r\n', ''])
def test_soul_angleichen_setzt_werte_vor_vergleich_ein(tmp_path, monkeypatch, ende):
    import worker_werte as ww
    import test_worker_werte_beispiele as ex

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    vorgabe = tmp_path / 'config/worker_werte.json'
    ex.namen(tmp_path, NAME=None)
    monkeypatch.setattr(ww, 'VORGABE', vorgabe)
    ex.werte(tmp_path / 'ablage_zustand/worker_werte_rechner.json', NAME='Erika $ Beispiel-Müller')
    monkeypatch.setattr(wau, 'hauptordner_text', lambda ausgabe: 'X:/Kunst Ort/Bau_System')
    quelle = tmp_path / 'repo/docs/worker/bots/x.SOUL.md'
    quelle.parent.mkdir(parents=True)
    quelle.write_bytes(('@@{NAME} <Hauptordner>/scripts/a.py' + ende).encode('utf-8'))
    ziel = tmp_path / 'bots/x/SOUL.md'
    ziel.parent.mkdir(parents=True)
    ziel.write_bytes(b'alt\r\n')
    args = {'repo': tmp_path / 'repo', 'bots_dir': tmp_path / 'bots'}
    erwartet = ('Erika $ Beispiel-Müller X:/Kunst Ort/Bau_System/scripts/a.py' + ende).encode('utf-8')
    assert lauf(wau.soul_angleichen, 'x', **args)[0] == 1
    assert ziel.read_bytes() == b'alt\r\n'
    assert lauf(wau.soul_angleichen, 'x', schreiben=True, **args)[0] == 0
    assert ziel.read_bytes() == erwartet
    assert [p.read_bytes() for p in (tmp_path / 'repo/_runtime/soul_sicherung').iterdir()] == [b'alt\r\n']
    rc, text = lauf(wau.soul_angleichen, 'x', **args)
    assert rc == 0 and text.startswith('gleich')


# Naechster: ohne_hauptordner bricht bei Ortsfehler ab, nicht bei fehlenden Werten.
# U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
def test_soul_angleichen_bricht_bei_fehlendem_wert_ab(tmp_path, monkeypatch):
    import worker_werte as ww
    import test_worker_werte_beispiele as ex

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    ex.namen(tmp_path, FEHLT=None)
    monkeypatch.setattr(ww, 'VORGABE', tmp_path / 'config/worker_werte.json')
    quelle = tmp_path / 'repo/docs/worker/bots/x.SOUL.md'
    quelle.parent.mkdir(parents=True)
    quelle.write_bytes(b'@@{FEHLT}\n')
    ziel = tmp_path / 'bots/x/SOUL.md'
    ziel.parent.mkdir(parents=True)
    ziel.write_bytes(b'alt\r\n')
    args = {'repo': tmp_path / 'repo', 'bots_dir': tmp_path / 'bots'}
    for schreiben in (False, True):
        with pytest.raises(WorkerFehler, match='FEHLT'):
            wau.soul_angleichen('x', schreiben=schreiben, **args)
        assert ziel.read_bytes() == b'alt\r\n'
        assert not (tmp_path / 'repo/_runtime').exists()


def test_soul_angleichen_setzt_hauptordner_platzhalter_ein(tmp_path, monkeypatch):
    """Faengt: Platzhalter bleibt in der Bot-Kopie stehen oder der Vergleich laeuft gegen den Rohtext."""
    system_ort = tmp_path / "ort"
    system_ort.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(system_ort))
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    for name in (*wau.wurzeln.ENV_ARBEITSORDNER_DACH, *wau.wurzeln.ENV_FREMD_ORDNER):
        monkeypatch.delenv(name, raising=False)
    haupt = wau.hauptordner_text()
    assert haupt == (system_ort / "Bau_System").as_posix()
    quelle = tmp_path / "repo/docs/worker/bots/x.SOUL.md"
    quelle.parent.mkdir(parents=True)
    quelle.write_text("Pfad `<Hauptordner>/scripts/a.py` und <routine>\n", encoding="utf-8")
    ziel = tmp_path / "bots/x/SOUL.md"
    ziel.parent.mkdir(parents=True)
    args = {"repo": tmp_path / "repo", "bots_dir": tmp_path / "bots"}
    rc, _ = lauf(wau.soul_angleichen, "x", schreiben=True, **args)
    kopie = ziel.read_text(encoding="utf-8")
    assert rc == 0 and kopie == "Pfad `%s/scripts/a.py` und <routine>\n" % haupt
    assert "<Hauptordner>" not in kopie
    rc, text = lauf(wau.soul_angleichen, "x", **args)
    assert rc == 0 and text.startswith("gleich")


def test_soul_angleichen_ohne_hauptordner_bricht_laut_ab(tmp_path, monkeypatch):
    """Faengt: stiller Rueckfall, wenn der Hauptordner nicht bestimmbar ist."""
    monkeypatch.setattr(wau.wurzeln, "systemorte",
                        lambda: (_ for _ in ()).throw(wau.wurzeln.WurzelFehler("kein Ort")))
    quelle = tmp_path / "repo/docs/worker/bots/x.SOUL.md"
    quelle.parent.mkdir(parents=True)
    quelle.write_text("<Hauptordner>\n", encoding="utf-8")
    (tmp_path / "bots/x").mkdir(parents=True)
    with pytest.raises(WorkerFehler, match="Hauptordner nicht bestimmbar"):
        wau.soul_angleichen("x", repo=tmp_path / "repo", bots_dir=tmp_path / "bots")


def test_hauptordner_meldungen_gehen_als_warnung_an_ausgabe(tmp_path, monkeypatch):
    """Faengt: verworfene Meldungen der Ort-Bestimmung (KS_MAIN_ROOT widerspricht KS_SYSTEM_ORT)."""
    system_ort = tmp_path / "ort"
    anderer = tmp_path / "anderer"
    system_ort.mkdir()
    anderer.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(system_ort))
    monkeypatch.setenv("KS_MAIN_ROOT", str(anderer))
    monkeypatch.delenv("MAIN_ROOT", raising=False)
    for name in (*wau.wurzeln.ENV_ARBEITSORDNER_DACH, *wau.wurzeln.ENV_FREMD_ORDNER):
        monkeypatch.delenv(name, raising=False)
    zeilen = []
    haupt = wau.hauptordner_text(zeilen.append)
    assert haupt == anderer.as_posix()
    assert len(zeilen) == 1 and zeilen[0].startswith("WARNUNG") and "widerspricht" in zeilen[0]


def test_werkstatt_wurzel_aus_nicht_git_ordner_ist_der_hauptordner(tmp_path, monkeypatch):
    """Faengt: Bot-Lauf aus ~/.orca/bots/<bot> (kein Git-Baum) nimmt das Arbeitsverzeichnis als Werkstatt."""
    system_ort = tmp_path / "ort"
    (system_ort / "Bau_System" / "docs" / "worker").mkdir(parents=True)
    bot_ordner = tmp_path / "bots" / "ks-chef"
    bot_ordner.mkdir(parents=True)
    monkeypatch.chdir(bot_ordner)
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(system_ort))
    assert wau.werkstatt_wurzel() == system_ort / "Bau_System"
    # ohne Einstellung: bisheriger Ort (Hauptordner der Lage), nicht das Arbeitsverzeichnis
    monkeypatch.delenv("KS_SYSTEM_ORT")
    erwartet = Path(wau.wurzeln.systemorte().hauptordner)
    assert wau.werkstatt_wurzel() == erwartet != bot_ordner


@pytest.mark.parametrize("ursprung,erwartet", [("abc", 0), ("def", 1)])
def test_precheck(ursprung, erwartet):
    aufrufe = []

    def git(wurzel, *args):
        aufrufe.append(args)
        return {"HEAD": "abc", "origin/main": ursprung}.get(args[-1], "")

    assert wau.precheck("X", git=git, ausgabe=lambda z: None, kind=lambda *_: (1, "x")) == erwartet
    assert aufrufe[0] == ("fetch", "origin")


@pytest.mark.parametrize("abbruch", [None, "Wurzel aufloesen", "git fetch", "Vergleich"])
def test_precheck_nennt_dauer_je_schritt(monkeypatch, abbruch):
    """E5a: Faengt fehlende Messzeilen und gepufferte Beginn-Zeilen, nicht die Start-Ursache."""
    class Ausgabe(io.StringIO):
        def flush(self):
            self.sichtbar = self.getvalue()

    strom = Ausgabe()
    strom.sichtbar = ""
    monkeypatch.setattr(sys, "stdout", strom)
    ticks = iter(n / 8 for n in range(6))
    monkeypatch.setattr(time, "perf_counter", lambda: next(ticks))

    def schritt_laeuft(name):
        assert strom.sichtbar, "Beginn fehlt vor dem Schritt oder wurde nicht geflusht"
        assert strom.sichtbar.splitlines()[-1].startswith(f"precheck · {name} · Beginn ")
        if abbruch == name:
            raise WorkerFehler("Messprobe")

    def wurzel():
        schritt_laeuft("Wurzel aufloesen")
        return "X"

    def git(ort, *args):
        assert ort == "X"
        schritt_laeuft("git fetch" if args[0] == "fetch" else "Vergleich")
        return "abc"

    monkeypatch.setattr(wau, "wecker_hauptordner", wurzel)
    if abbruch is None:
        assert wau.precheck(git=git) == 0
    else:
        with pytest.raises(WorkerFehler, match="Messprobe"):
            wau.precheck(git=git)
    schritte = ["Wurzel aufloesen", "git fetch", "Vergleich"]
    if abbruch is not None:
        schritte = schritte[:schritte.index(abbruch) + 1]
    zeilen = strom.getvalue().splitlines()
    for i, name in enumerate(schritte):
        beginn = f"precheck · {name} · Beginn "
        assert zeilen[2 * i].startswith(beginn)
        stempel = datetime.datetime.fromisoformat(zeilen[2 * i][len(beginn):])
        assert stempel.utcoffset() == datetime.timedelta(0)
        assert zeilen[2 * i + 1] == f"precheck · {name} · Dauer 125.000 ms"
    assert len(zeilen) == 2 * len(schritte) + (abbruch is None)


@pytest.mark.parametrize("fall,erwartet", [("gleich", 0), ("abweichend", 1), ("fetch-fehler", 2)])
def test_precheck_exit_und_vergleich_unveraendert(monkeypatch, capsys, fall, erwartet):
    """E5a: Faengt geaenderte Git-Reihenfolge, Ergebnis-Texte und CLI-Fehlercode."""
    aufrufe = []

    def git(ort, *args):
        aufrufe.append((ort, args))
        if fall == "fetch-fehler":
            raise WorkerFehler("fetch kaputt")
        return {"HEAD": "abcdef123456", "origin/main":
                "abcdef123456" if fall == "gleich" else "defabc456789"}.get(args[-1], "")

    original = wau.precheck
    monkeypatch.setattr(wau, "precheck", lambda: original("X", git=git, kind=lambda *_: (1, "x")))
    assert wau.main(["precheck"]) == erwartet
    erwartete_aufrufe = [("X", ("fetch", "origin"))] + ([] if fall == "fetch-fehler" else [
        ("X", ("rev-parse", "HEAD")), ("X", ("rev-parse", "origin/main"))])
    if fall == "abweichend":
        erwartete_aufrufe += [("X", ("rev-parse", "HEAD")), ("X", ("rev-parse", "origin/main"))]
    assert aufrufe == erwartete_aufrufe
    assert capsys.readouterr().out.splitlines()[-1] == {
        "gleich": "precheck · ok abcdef123",
        "abweichend": "precheck · Hauptordner abcdef123 steht nicht auf origin/main defabc456 · x",
        "fetch-fehler": "FEHLER · fetch kaputt",
    }[fall]


def _zustand_git(zustand, erste_head=None):
    """Attrappe fuer HEAD/origin/main; optional weicht der erste HEAD-Aufruf ab (b11)."""
    gelesen = {"erste": False}

    def git(wurzel, *args):
        zustand.setdefault("aufrufe", []).append(args)
        if args[0] == "fetch":
            return ""
        if args[-1] == "HEAD":
            if erste_head is not None and not gelesen["erste"]:
                gelesen["erste"] = True
                return erste_head
            return zustand["head"]
        if args[-1] in ("origin/main", "refs/remotes/origin/main"):
            return zustand["origin"]
        raise AssertionError("unerwarteter git-Aufruf: %r" % (args,))

    return git


def _schloss_attrappe(monkeypatch, *, timeout_error=False):
    import welle_merge

    protokoll = {"enter": [], "exit": []}

    class Schloss:
        def __init__(self, wurzel, timeout=180.0):
            protokoll["enter"].append((wurzel, timeout))

        def __enter__(self):
            if timeout_error:
                raise TimeoutError("belegt")
            protokoll["aktiv"] = True
            return self

        def __exit__(self, *exc):
            protokoll["exit"].append(True)
            protokoll["aktiv"] = False
            return False

    monkeypatch.setattr(welle_merge, "MainTxnLock", Schloss)
    return protokoll


def _baustein_attrappe(monkeypatch, funktion):
    import welle_merge

    aufrufe = []

    def baustein(wurzel):
        aufrufe.append(wurzel)
        return funktion(wurzel)

    monkeypatch.setattr(welle_merge, "_hauptordner_nachziehen", baustein)
    return aufrufe


def _kind_ausfuehren(monkeypatch, git_fake):
    monkeypatch.setattr(wau, "_git", git_fake)
    strom = io.StringIO()
    with contextlib.redirect_stdout(strom):
        rc = wau.nachziehen_kind("X")
    zeilen = [z for z in strom.getvalue().splitlines() if z.strip()]
    return rc, (zeilen[-1] if zeilen else "")


def test_precheck_b01_ok_ohne_kind(monkeypatch):
    monkeypatch.delitem(sys.modules, "welle_merge", raising=False)
    zustand = {"head": "abc123456", "origin": "abc123456"}
    git = _zustand_git(zustand)
    starts = []

    def kind(*args, **kwargs):
        starts.append(args)
        raise AssertionError("kein Kind bei Gleichstand")

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 0
    assert starts == []
    assert "welle_merge" not in sys.modules
    assert zeilen[-1] == "precheck · ok abc123456"


def test_precheck_b02_hinter_nachgezogen(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)
    schloss = _schloss_attrappe(monkeypatch)

    def ziehen(wurzel):
        zustand["head"] = zustand["origin"]
        return True, "nachgezogen"

    baustein = _baustein_attrappe(monkeypatch, ziehen)
    starts = []

    def kind(wurzel, rest):
        starts.append((wurzel, rest))
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 0
    assert starts == [("X", 45)]
    assert schloss["enter"] == [("X", wau.PRECHECK_SPERRE_S)]
    assert schloss["exit"] == [True]
    assert baustein == ["X"]
    assert zeilen[-1].startswith("precheck · ok bbb222222") and "nachgezogen" in zeilen[-1]


def test_precheck_b03_schmutzig_grund(monkeypatch):
    grund = "Hauptordner hat getrackte lokale Aenderungen — nicht vorspulbar, nichts ueberschrieben"
    zustand = {"head": "aaa111111", "origin": "bbb222222", "branch": "main"}
    git = _zustand_git(zustand)
    schloss = _schloss_attrappe(monkeypatch)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (False, grund))

    def kind(wurzel, rest):
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert baustein == ["X"]
    assert schloss["exit"] == [True]
    assert zeilen[-1].endswith(grund)
    assert zustand["head"] == "aaa111111" and zustand["branch"] == "main"
    assert not any(a[0] in ("merge", "reset", "checkout") for a in zustand["aufrufe"])


def test_precheck_b04_sperre_belegt(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)
    schloss = _schloss_attrappe(monkeypatch, timeout_error=True)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (_ for _ in ()).throw(AssertionError("kein ff")))

    def kind(wurzel, rest):
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert baustein == []
    assert schloss["enter"] == [("X", wau.PRECHECK_SPERRE_S)]
    assert zeilen[-1].endswith("Sperre G nach 20 s nicht frei")


def test_precheck_b05_head_voraus(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)
    _schloss_attrappe(monkeypatch)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (True, "Already up to date."))

    def kind(wurzel, rest):
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert baustein == ["X"]
    assert "steht nicht auf origin/main" in zeilen[-1]


def test_precheck_b06_divergent(monkeypatch):
    grund = "nicht vorspulbar: nicht fast-forward"
    zustand = {"head": "aaa111111", "origin": "bbb222222", "branch": "main"}
    git = _zustand_git(zustand)
    schloss = _schloss_attrappe(monkeypatch)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (False, grund))

    def kind(wurzel, rest):
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert baustein == ["X"]
    assert schloss["exit"] == [True]
    assert zeilen[-1].endswith(grund)
    assert zustand["head"] == "aaa111111" and zustand["branch"] == "main"


def test_precheck_b07_nicht_main_kernschalter(monkeypatch):
    grund = "Hauptordner steht nicht auf main — nicht vorspulbar"
    zustand = {"head": "aaa111111", "origin": "bbb222222", "branch": "feature"}
    git = _zustand_git(zustand)
    _schloss_attrappe(monkeypatch)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (False, grund))

    def kind(wurzel, rest):
        return _kind_ausfuehren(monkeypatch, git)

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert baustein == ["X"]
    assert zeilen[-1].endswith(grund)


def test_precheck_b08_chef_tor_unveraendert(plan, monkeypatch):
    s = chef_soll(plan)
    assert "scripts/chef_lage.py precheck" in s["precheck"]
    assert "worker_automationen" not in s["precheck"]

    import chef_lage

    def verboten(*args, **kwargs):
        raise AssertionError("chef_lage.precheck darf worker_automationen.precheck nicht rufen")

    monkeypatch.setattr(wau, "precheck", verboten)
    monkeypatch.setattr(chef_lage, "lage", lambda **kwargs: {"kandidaten": [], "quellenfehler": []})
    monkeypatch.setattr(chef_lage.ablage, "chef_weckbefund_schreiben", lambda *a, **k: None)
    monkeypatch.setattr(chef_lage, "nachzug_starten", lambda: True)
    assert chef_lage.precheck() == 1


def test_precheck_b09_budget_ablauf_kein_kill(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)

    def kind(wurzel, rest):
        raise subprocess.TimeoutExpired(["python", "nachziehen-kind"], rest)

    import adapter_puls

    def kill_verboten(*args, **kwargs):
        raise AssertionError("kein kill_baum im precheck")

    def start_verboten(*args, **kwargs):
        raise AssertionError("kein Prozessstart oder taskkill im precheck")

    monkeypatch.setattr(adapter_puls, "kill_baum", kill_verboten)
    monkeypatch.setattr(wau.subprocess, "run", start_verboten)
    monkeypatch.setattr(wau.subprocess, "Popen", start_verboten)
    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 1
    assert any("Nachzug laeuft noch, nicht mehr abgewartet" in z for z in zeilen)
    assert sum(1 for a in zustand["aufrufe"] if a[-1] == "HEAD") == 2
    assert zeilen[-1].startswith("precheck · Hauptordner aaa111111 steht nicht auf origin/main bbb222222")


def test_precheck_b10_sperre_belegt_andere_zog_nach(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)
    _schloss_attrappe(monkeypatch, timeout_error=True)
    baustein = _baustein_attrappe(monkeypatch, lambda _w: (_ for _ in ()).throw(AssertionError("kein ff")))

    def kind(wurzel, rest):
        ergebnis = _kind_ausfuehren(monkeypatch, git)
        assert ergebnis[0] == 2 and ergebnis[1] == "Sperre G nach 20 s nicht frei"
        zustand["head"] = zustand["origin"]
        return ergebnis

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
    assert rc == 0
    assert baustein == []
    assert zeilen[-1].startswith("precheck · ok bbb222222") and "nachgezogen" in zeilen[-1]


def test_precheck_b11_zwei_gleichzeitig(monkeypatch):
    """Beispiel 11: zwei Precheck echt parallel (Barrier zum gleichzeitigen Start), gemeinsame
    Sperren-Attrappe mit echtem gegenseitigem Ausschluss (threading.Lock), gemeinsamer Attrappen-Repo-Zustand
    (HEAD/origin/main), Kind-Attrappe mit der echten nachziehen-kind-Logik in-process. Faengt fehlende
    Serialisierung/Doppel-ff bei echt parallelem Ablauf mit exklusiver Sperre; faengt kein
    OS-Dateischloss-Verhalten. Rueckverfolgung: BAUPLAN_5072.md Beispiel 11."""
    import welle_merge
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    zaehler = threading.Lock()  # Zaehler-Sperre: Protokoll ist fadensicher, nicht die Sperre selbst
    protokoll = {"enter": [], "exit": 0, "aktiv": 0, "max_aktiv": 0}
    echtes_schloss = threading.Lock()  # echtes gegenseitiges Ausschliessen

    class Schloss:
        def __init__(self, wurzel, timeout=180.0):
            with zaehler:
                protokoll["enter"].append((wurzel, timeout))

        def __enter__(self):
            if not echtes_schloss.acquire(timeout=wau.PRECHECK_SPERRE_S):
                raise TimeoutError("belegt")
            with zaehler:
                protokoll["aktiv"] += 1
                protokoll["max_aktiv"] = max(protokoll["max_aktiv"], protokoll["aktiv"])
            return self

        def __exit__(self, *exc):
            with zaehler:
                protokoll["aktiv"] -= 1
            echtes_schloss.release()
            with zaehler:
                protokoll["exit"] += 1
            return False

    monkeypatch.setattr(welle_merge, "MainTxnLock", Schloss)

    baustein_aufrufe = []

    def ziehen(wurzel):
        baustein_aufrufe.append(wurzel)
        zustand["head"] = zustand["origin"]  # der echte ff: HEAD spulbar auf origin/main
        return True, "nachgezogen"

    monkeypatch.setattr(welle_merge, "_hauptordner_nachziehen", ziehen)

    def kind_git(wurzel, *args):  # Kind liest den gemeinsamen Attrappen-Repo-Zustand live
        if args[0] == "fetch":
            return ""
        if args[-1] == "HEAD":
            return zustand["head"]
        if args[-1] in ("origin/main", "refs/remotes/origin/main"):
            return zustand["origin"]
        raise AssertionError("unerwarteter git-Aufruf: %r" % (args,))

    monkeypatch.setattr(wau, "_git", kind_git)

    class FadenStdout:
        """Faengt print() des Kindes fadensicher (threading.local), statt redirect_stdout global zu tauschen."""

        def __init__(self):
            self.lokal = threading.local()

        def write(self, text):
            puffer = getattr(self.lokal, "puffer", None)
            if puffer is not None:
                puffer.append(text)
            return len(text)

        def flush(self):
            pass

    monkeypatch.setattr(sys, "stdout", FadenStdout())

    def precheck_git():
        """Jeder Precheck sieht beim ersten Vergleich den Abweichungs-Stand des Starts (beide starten gleichzeitig)."""
        erste = {"gelesen": False}

        def git(wurzel, *args):
            if args[0] == "fetch":
                return ""
            if args[-1] == "HEAD":
                if not erste["gelesen"]:
                    erste["gelesen"] = True
                    return "aaa111111"
                return zustand["head"]
            if args[-1] == "origin/main":
                return zustand["origin"]
            raise AssertionError("unerwarteter git-Aufruf: %r" % (args,))

        return git

    barrier = threading.Barrier(2)
    ergebnisse = [None, None]

    def precheck_faden(nr):
        sys.stdout.lokal.puffer = []
        barrier.wait()  # gleichzeitiger Start beider Prechecks
        zeilen = []
        kind_grund = []

        def kind(wurzel, rest):  # echte nachziehen-kind-Logik, in-process
            rc = wau.nachziehen_kind(wurzel)
            kind_zeilen = [z for z in "".join(sys.stdout.lokal.puffer).splitlines() if z.strip()]
            kind_grund.append(kind_zeilen[-1] if kind_zeilen else "")
            return rc, kind_grund[-1]

        rc = wau.precheck("X", git=precheck_git(), kind=kind, uhr=lambda: 0.0, ausgabe=zeilen.append)
        ergebnisse[nr] = {"rc": rc, "zeilen": zeilen, "kind_grund": kind_grund[-1] if kind_grund else None}

    faden_a = threading.Thread(target=precheck_faden, args=(0,))
    faden_b = threading.Thread(target=precheck_faden, args=(1,))
    faden_a.start()
    faden_b.start()
    faden_a.join(60)
    faden_b.join(60)
    assert not faden_a.is_alive() and not faden_b.is_alive(), "Precheck-Faden haengt"

    for ergebnis in ergebnisse:
        assert ergebnis["rc"] == 0, ergebnis["zeilen"]
        assert ergebnis["zeilen"][-1].startswith("precheck · ok bbb222222"), ergebnis["zeilen"]
        assert "nachgezogen" in ergebnis["zeilen"][-1], ergebnis["zeilen"]
    assert baustein_aufrufe == ["X"]  # _hauptordner_nachziehen genau einmal: kein Doppel-ff
    assert sorted(e["kind_grund"] for e in ergebnisse) == ["nachgezogen", "schon aktuell"]
    assert protokoll["max_aktiv"] == 1  # Sperre nie von zwei gleichzeitig gehalten
    assert protokoll["enter"] == [("X", wau.PRECHECK_SPERRE_S)] * 2 and protokoll["exit"] == 2
    assert zustand["head"] == "bbb222222"


def test_precheck_b17_neuvergleich_zeitgrenze(monkeypatch):
    """S1: haengt der Neuvergleich-git nach dem Kind, endet der Elternprozess selbst — Exit 1,
    Grund nennt die Zeitgrenze, Gesamtdauer der Attrappen-Uhr unter Orcas 60 s. Faengt die fehlende
    Zeitgrenze im Neuvergleich; faengt nicht: einen haengenden ersten fetch (vorbestehend, ausserhalb
    des Plans). Rueckverfolgung: BAUPLAN_5072.md Abschnitt S1."""
    zustand = {"head": "aaa111111", "origin": "bbb222222"}

    # 1) Precheck-Ebene: Kind zieht nach, dann haengt der Neuvergleich — der Precheck endet selbst (Exit 1).
    kind_git = _zustand_git(zustand)
    _schloss_attrappe(monkeypatch)
    _baustein_attrappe(monkeypatch, lambda _w: (True, "nachgezogen"))

    gelesen = {"head": 0}

    def git(wurzel, *args):
        if args[0] == "fetch":
            return ""
        if args[-1] == "HEAD":
            gelesen["head"] += 1
            if gelesen["head"] >= 2:  # Neuvergleich: wie der echte _git mit Zeitgrenze (WorkerFehler)
                raise WorkerFehler("git rev-parse HEAD ueberschritt Zeitgrenze 5 s")
            return "aaa111111"
        if args[-1] == "origin/main":
            return "bbb222222"
        raise AssertionError("unerwarteter git-Aufruf: %r" % (args,))

    kind_starts = []

    def kind(wurzel, rest):
        kind_starts.append(wurzel)
        return _kind_ausfuehren(monkeypatch, kind_git)

    zeilen = []
    beginn = time.monotonic()
    rc = wau.precheck("X", git=git, kind=kind, ausgabe=zeilen.append)
    dauer = time.monotonic() - beginn
    assert rc == 1, zeilen
    assert kind_starts == ["X"]
    assert "Neuvergleich" in zeilen[-1] and "Zeitgrenze 5 s" in zeilen[-1], zeilen
    assert dauer < 60, dauer  # Orcas taskkill /t /f trifft den Elternprozess nicht mehr

    # 2) _git-Ebene: ein haengender Aufruf (Subprocess-Timeout) wird in WorkerFehler mit Zeitgrenze umgewandelt.
    def haengt(*args, **kwargs):
        raise subprocess.TimeoutExpired(["git", "rev-parse"], 5)

    monkeypatch.setattr(wau.subprocess, "run", haengt)
    with pytest.raises(WorkerFehler, match="Zeitgrenze 5 s"):
        wau._ECHTES_GIT("X", "rev-parse", "HEAD", timeout=wau.PRECHECK_VERGLEICH_TIMEOUT_S)


def test_precheck_b12_kind_unterbefehl(monkeypatch):
    alt = {k: os.environ.get(k) for k in ("GIT_HTTP_LOW_SPEED_LIMIT", "GIT_HTTP_LOW_SPEED_TIME")}
    try:
        gesetzte_umgebung = []

        def git(gleich, bricht_ab=False):
            def lauf(wurzel, *args):
                gesetzte_umgebung.append((os.environ.get("GIT_HTTP_LOW_SPEED_LIMIT"),
                                         os.environ.get("GIT_HTTP_LOW_SPEED_TIME")))
                if args[-1] == "HEAD":
                    return "aaa111111"
                return "aaa111111" if gleich else "bbb222222"

            return lauf

        # HEAD == origin/main unter G: Exit 0, „schon aktuell“, kein ff.
        protokoll = _schloss_attrappe(monkeypatch)
        baustein = _baustein_attrappe(monkeypatch, lambda _w: (_ for _ in ()).throw(AssertionError("kein ff")))
        rc, zeile = _kind_ausfuehren(monkeypatch, git(gleich=True))
        assert rc == 0 and zeile == "schon aktuell"
        assert baustein == []
        assert protokoll["enter"] == [("X", wau.PRECHECK_SPERRE_S)] and protokoll["exit"] == [True]
        assert gesetzte_umgebung and all(p == ("1000", "20") for p in gesetzte_umgebung)

        # Abweichung: Baustein einmal, Erfolg -> Exit 0, Grundzeile = Ergebnis.
        protokoll = _schloss_attrappe(monkeypatch)
        baustein = _baustein_attrappe(monkeypatch, lambda _w: (True, "nachgezogen"))
        rc, zeile = _kind_ausfuehren(monkeypatch, git(gleich=False))
        assert rc == 0 and zeile == "nachgezogen"
        assert baustein == ["X"] and protokoll["exit"] == [True]

        # Baustein lehnt ab -> Exit 1, letzte Zeile = Grund.
        protokoll = _schloss_attrappe(monkeypatch)
        baustein = _baustein_attrappe(monkeypatch, lambda _w: (False, "nicht vorspulbar: x"))
        rc, zeile = _kind_ausfuehren(monkeypatch, git(gleich=False))
        assert rc == 1 and zeile == "nicht vorspulbar: x"
        assert baustein == ["X"] and protokoll["exit"] == [True]

        # Sperre G belegt -> Exit 2, letzte Zeile = Sperre-Grund, kein ff.
        protokoll = _schloss_attrappe(monkeypatch, timeout_error=True)
        baustein = _baustein_attrappe(monkeypatch, lambda _w: (_ for _ in ()).throw(AssertionError("kein ff")))
        rc, zeile = _kind_ausfuehren(monkeypatch, git(gleich=False))
        assert rc == 2 and zeile == "Sperre G nach 20 s nicht frei"
        assert baustein == []

        # Ausnahme unter G -> Exit 1 und Schloss wieder frei.
        protokoll = _schloss_attrappe(monkeypatch)
        _baustein_attrappe(monkeypatch, lambda _w: (_ for _ in ()).throw(RuntimeError("kaputt")))
        rc, zeile = _kind_ausfuehren(monkeypatch, git(gleich=False))
        assert rc == 1 and zeile == "Nachzug abgelehnt: kaputt"
        assert protokoll["exit"] == [True]
    finally:
        for k, wert in alt.items():
            if wert is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = wert


def test_precheck_b15_restbudget_unter_r(monkeypatch):
    zustand = {"head": "aaa111111", "origin": "bbb222222"}
    git = _zustand_git(zustand)
    takte = iter([0.0, 36.0])
    starts = []

    def kind(*args, **kwargs):
        starts.append(args)
        raise AssertionError("kein Kind unter Restbudget")

    zeilen = []
    rc = wau.precheck("X", git=git, kind=kind, uhr=lambda: next(takte), ausgabe=zeilen.append)
    assert rc == 1
    assert starts == []
    assert "Restbudget 9 s, Nachzug nicht gestartet" in zeilen[-1]


def test_precheck_b16_doku_wortlaut():
    doku = (REPO / "docs/tech/scripts/11h_worker_start.md").read_text(encoding="utf-8")
    assert "Exit 0 nur bei `HEAD == origin/main`" not in doku
    zeile = next(z for z in doku.splitlines()
                 if z.startswith("  - Precheck `python <Hauptordner>/scripts/worker_automationen.py precheck`"))
    assert "Nachzug" in zeile and "Budget" in zeile and "45" in zeile
    # Plan-Papier-Teil entfaellt: Plan-Papiere ziehen ins Archiv um; ihr Wortlaut ist
    # einmalige Abnahme (BAUPLAN_5072 Beispiel 16), kein Dauertest-Gegenstand.


@pytest.fixture
def wache():
    return {"wache": "test-wache", "bot": "test-bot", "cron": "45 9 * * *",
            "modell": "claude-sonnet-5-5", "auftrag": '  Lage lesen; danach "Ausfälle" melden.\n'}


def wache_plan_lesen(tmp_path, wachen):
    # V7 (Nachtrag Luecke 6 U1 #5029): Zeitplan-Kopie unter tests/fixtures statt docs/worker (Papier); geprueft wird die Produkt-Funktion.
    daten = json.loads((REPO / "tests/fixtures/worker_vorlagen/docs/worker/zeitplan.json").read_text(encoding="utf-8"))
    daten["wachen"] = wachen
    for r in daten["routinen"]:  # #5202: Pause-Schalterstand ausgeblendet, siehe Fixture plan
        r["aktiv"] = True
    pfad = tmp_path / "zeitplan.json"
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    return wau.plan_lesen(pfad)


def _ort_setzen(monkeypatch, system_ort):
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(system_ort))


def test_werkstatt_wurzel_kein_umschalten_nach_docs_worker(tmp_path, monkeypatch):
    """Faengt: stiller Wechsel nach "liegt dort docs/worker?" - ausdruecklich REPO_ROOT gilt, sonst der Hauptordner
    (auch wenn das Arbeitsverzeichnis ein Git-Baum mit docs/worker ist); fehlt docs/worker am Ort, bricht es laut ab."""
    system_ort = tmp_path / "ort"
    (system_ort / "Bau_System" / "docs" / "worker").mkdir(parents=True)
    _ort_setzen(monkeypatch, system_ort)
    monkeypatch.chdir(REPO)  # Git-Baum MIT docs/worker: darf den Hauptordner nicht verdraengen
    assert wau.werkstatt_wurzel() == system_ort / "Bau_System"
    leer = tmp_path / "leer"
    leer.mkdir()
    monkeypatch.setenv("REPO_ROOT", str(leer))
    assert wau.werkstatt_wurzel() == leer  # ausdruecklich gewaehlt, kein Wechsel zum Hauptordner
    with pytest.raises(WorkerFehler, match="Werkstatt fehlt") as exc:
        wau.worker_tafel.werkstatt_pruefen(wau.werkstatt_wurzel())
    assert leer.as_posix() in str(exc.value)


def test_zeitplan_wird_aus_der_werkstatt_wurzel_gelesen(tmp_path, monkeypatch):
    """Faengt: Zeitplan-Lesung ueber den __file__-Ort (worker_tafel.ZEITPLAN) statt ueber die Werkstatt-Wurzel."""
    system_ort = tmp_path / "ort"
    ziel = system_ort / "Bau_System" / "docs" / "worker"
    ziel.mkdir(parents=True)
    _ort_setzen(monkeypatch, system_ort)
    assert wau.worker_tafel.zeitplan_pfad() == ziel / "zeitplan.json"
    (ziel / "zeitplan.json").write_text("{}", encoding="utf-8")
    with pytest.raises(WorkerFehler):  # der Ort-Zeitplan wird gelesen (und hier als ungueltig abgelehnt)
        wau.plan_lesen()
    monkeypatch.setenv("REPO_ROOT", str(tmp_path / "ohne"))
    with pytest.raises(WorkerFehler, match="Werkstatt fehlt"):
        wau.plan_lesen()


def test_starten_prueft_startort_gegen_hauptordner_der_einstellung(tmp_path, monkeypatch):
    """Faengt: Vergleich mit dem festen DEFAULT_MAIN_ROOT - ein eingestellter Ort wuerde abgelehnt."""
    import worker_start as ws

    class _Stopp(BaseException):
        pass

    system_ort = tmp_path / "ort"
    system_ort.mkdir()
    _ort_setzen(monkeypatch, system_ort)
    gesehen = {}

    def pruefen(root, main_root):
        gesehen["main_root"] = main_root
        raise _Stopp

    monkeypatch.setattr(ws, "start_marke_schreiben", lambda routine: None)
    monkeypatch.setattr(ws, "startort_pruefen", pruefen)
    with pytest.raises(_Stopp):
        ws.starten("x", root=tmp_path, aussen=object(), ausgabe=lambda z: None)
    assert Path(gesehen["main_root"]).as_posix() == (system_ort / "Bau_System").as_posix()
    assert Path(gesehen["main_root"]).as_posix() != Path(wau.wurzeln.DEFAULT_MAIN_ROOT).as_posix()


def test_worker_skripte_ohne_werkstatt_brechen_laut_ab(tmp_path, monkeypatch):
    """Faengt: stiller Rueckfall auf einen anderen Baum, wenn docs/worker am gewaehlten Ort fehlt (worker_start)."""
    import worker_start as ws
    leer = tmp_path / "leer"
    leer.mkdir()
    monkeypatch.setattr(ws, "_REPO", leer)
    with pytest.raises(WorkerFehler, match="Werkstatt fehlt"):
        ws.starten("x", aussen=object(), ausgabe=lambda z: None)


def test_runde7_startort_hauptordner_gibt_widerspruchsmeldung_aus(tmp_path, monkeypatch, capsys):
    """Runde 7. Faengt: `worker_start.startort_hauptordner` verwirft die Meldungen von `systemorte()`."""
    import worker_start as ws
    ort, anderer = tmp_path / "ort", tmp_path / "anderer"
    ort.mkdir()
    anderer.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_MAIN_ROOT", str(anderer))
    monkeypatch.delenv("MAIN_ROOT", raising=False)
    assert ws.startort_hauptordner() == str(anderer) or ws.startort_hauptordner().replace("\\", "/") == anderer.as_posix()
    assert "widerspricht" in capsys.readouterr().err


def test_precheck_folgt_dem_eingestellten_hauptordner(tmp_path, monkeypatch):
    """Faengt: Precheck des Weckers (Befehl und `precheck()` ohne Argument) am festen Vorgabe-Ort statt am
    eingestellten Hauptordner. Faengt nicht: echten Orca-Wecker."""
    system_ort = tmp_path / "ort"
    system_ort.mkdir()
    _ort_setzen(monkeypatch, system_ort)
    haupt = (system_ort / "Bau_System").as_posix()
    assert wau.precheck_befehl() == "python %s/scripts/worker_automationen.py precheck" % haupt
    assert wau.precheck_befehl("X") == "python X/scripts/worker_automationen.py precheck"
    gesehen = []

    def git(wurzel, *args):
        gesehen.append(Path(wurzel).as_posix())
        return "abc"

    assert wau.precheck(git=git, ausgabe=lambda z: None) == 0
    assert set(gesehen) == {haupt}
    monkeypatch.setenv("REPO_ROOT", str(tmp_path / "bau"))
    assert wau.precheck_befehl() == "python %s/scripts/worker_automationen.py precheck" % (tmp_path / "bau").as_posix()


def test_ohne_einstellung_bleibt_der_precheck_am_hauptordner(monkeypatch):
    """Faengt: Wirkung ohne Einstellung veraendert (gleicher Pfad im Wecker wie bisher)."""
    for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT"):
        monkeypatch.delenv(name, raising=False)
    assert wau.precheck_befehl() == "python %s/scripts/worker_automationen.py precheck" % (
        Path(wau.wurzeln.DEFAULT_MAIN_ROOT).as_posix())


def test_worker_start_skripte_und_logs_folgen_der_werkstatt_wurzel(tmp_path, monkeypatch):
    """Faengt: Kind-Skripte und abgekoppelte Logs am festen Vorgabe-Ort statt an der Werkstatt-Wurzel."""
    import worker_start as ws
    system_ort = tmp_path / "ort"
    system_ort.mkdir()
    _ort_setzen(monkeypatch, system_ort)
    monkeypatch.setattr(ws, "_REPO", None)  # Naht der Test-Umgebung (eigener Baum) aus: die Regel selbst pruefen
    assert ws._hauptordner_scripts() == system_ort / "Bau_System" / "scripts"
    assert ws._log_ordner() == system_ort / "Bau_System" / "_runtime" / "worker_laeufe"


# --------------------------------------------------------------------------- #
# #5508 E2: fester Chat je Routine (`runs_in` fest) und eigene Bot-Wecker
# --------------------------------------------------------------------------- #
FEST_NEWS, FEST_PREISE = "KS · Newsfeed", "KS · Preise"


def fest_routine(**felder):
    return {"routine": "newsfeed", "gruppe": "newsfeed", "befehl": "python x.py", "lang": False,
            "seit": "2026-01-01", "cron": "0 6 * * *", "bot": BOT, "runs_in": "fest",
            "chat_name": FEST_NEWS, **felder}


def fest_wache(**felder):
    return {"wache": "preise", "bot": BOT, "cron": "15 8 * * *", "modell": HAIKU[1], "auftrag": "A",
            "runs_in": "fest", "chat_name": FEST_PREISE, **felder}


def fest_plan(tmp_path, routinen=(), wachen=()):
    pfad = tmp_path / "fest.json"
    pfad.write_text(json.dumps({
        "chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}}, "zeitzone": "Europe/Berlin",
        "toleranz_min": 120, "erneuern": "0 8 * * 1", "routinen": list(routinen), "wachen": list(wachen),
    }), encoding="utf-8")
    return wau.plan_lesen(pfad)


def chat(kennung, titel, closed=False):
    return {"id": kennung, "title": titel, "closed": closed}


class ChatOrca(Orca):
    def __init__(self, chats=(), **kwargs):
        super().__init__(**kwargs)
        self.chats = list(chats)

    def __call__(self, argv):
        if argv[:2] != ["bot", "chats"]:
            return super().__call__(argv)
        self.aufrufe.append(argv)
        assert argv == ["bot", "chats", "--bot", BOT, "--all", "--json"]
        return 0, json.dumps({"id": "r", "ok": True, "result": {"bot": BOT, "chats": self.chats}}), ""

    def chat_aufrufe(self):
        return [a for a in self.aufrufe if a[:2] == ["bot", "chats"]]


def fest_wecker(plan, eintrag, sitzung):
    """Orcas Form eines Weckers mit festem Chat (gemessen 2026-12-28)."""
    s = wau.soll_wecker(plan, eintrag, *HAIKU, chats=[chat("soll-id", eintrag["chat_name"])])
    w = als_orca_wecker(s)
    w["bot"] = {"botId": "bot-1", "runsIn": "chat", "chat": {"sessionId": sitzung, "title": "egal"}}
    return w


def test_fest_plan_pflichtfelder(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()], [fest_wache()])
    assert plan["routinen"][0]["runs_in"] == plan["wachen"][0]["runs_in"] == "fest"
    ohne_routine, ohne_wache = fest_routine(), fest_wache()
    del ohne_routine["chat_name"], ohne_wache["chat_name"]
    for routinen, wachen in (([ohne_routine], []), ([], [ohne_wache]), ([fest_routine(chat_name=" ")], []),
                             ([], [fest_wache(chat_name=5)]), ([fest_routine(runs_in="new")], [])):
        with pytest.raises(WorkerFehler, match="chat_name"):
            fest_plan(tmp_path, routinen, wachen)
    with pytest.raises(WorkerFehler, match="runs_in"):
        fest_plan(tmp_path, [fest_routine(runs_in="Fest")])
    with pytest.raises(WorkerFehler, match="chat_name .* doppelt"):
        fest_plan(tmp_path, [fest_routine()], [fest_wache(chat_name=FEST_NEWS)])
    fest_plan(tmp_path, [fest_routine()], [fest_wache(chat_name=FEST_NEWS, bot="anderer")])


def test_fest_create_argv_loest_namen_auf(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()], [fest_wache()])
    orca = ChatOrca([chat("zu", FEST_NEWS, closed=True), chat("aehnlich", FEST_NEWS + " 2"),
                     chat("n-1", FEST_NEWS), chat("p-1", FEST_PREISE)])
    assert lauf(wau.anlegen, plan, BOT, ausfuehren=True, orca=orca, routing=routing)[0] == 0
    assert [a[a.index("--runs-in") + 1] for a in orca.angelegt()] == ["chat:n-1", "chat:p-1"]
    assert not any("--agent" in a or "--model" in a for a in orca.angelegt())
    assert len(orca.chat_aufrufe()) == 1
    rc, text = lauf(wau.erzeugen, plan, BOT, "preise", orca=orca, routing=routing)
    assert rc == 0 and "--runs-in chat:p-1" in text


def test_fest_chat_fehlt_bricht_laut_ab(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()], [fest_wache()])
    # Die erste Routine hat ihren Chat, die zweite nur einen geschlossenen: nichts darf angelegt werden.
    orca = ChatOrca([chat("n-1", FEST_NEWS), chat("zu", FEST_PREISE, closed=True)])
    with pytest.raises(WorkerFehler, match="fester Chat fehlt.*Preise"):
        lauf(wau.anlegen, plan, BOT, ausfuehren=True, orca=orca, routing=routing)
    with pytest.raises(WorkerFehler, match="fester Chat fehlt"):
        lauf(wau.erzeugen, plan, BOT, orca=orca, routing=routing)
    rc, text = lauf(wau.zeigen, plan, BOT, orca=orca, routing=routing)
    assert rc == 1 and "preise · ABWEICHUNG · fester Chat fehlt" in text and "Abweichungen: 1" in text
    assert "--routine preise" not in text and orca.angelegt() == []
    ohne_id = ChatOrca([chat(None, FEST_NEWS), chat("p-1", FEST_PREISE)])
    with pytest.raises(WorkerFehler, match="fester Chat ohne id"):
        lauf(wau.anlegen, plan, BOT, ausfuehren=True, orca=ohne_id, routing=routing)
    assert ohne_id.angelegt() == []


def test_fest_chat_doppelt_bricht_laut_ab(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()])
    orca = ChatOrca([chat("n-1", FEST_NEWS), chat("n-2", FEST_NEWS)])
    with pytest.raises(WorkerFehler, match="doppelt.*n-1.*n-2"):
        lauf(wau.anlegen, plan, BOT, ausfuehren=True, orca=orca, routing=routing)
    assert orca.angelegt() == []
    rc, text = lauf(wau.zeigen, plan, BOT, orca=orca, routing=routing)
    assert rc == 1 and "n-1" in text and "n-2" in text and "Abweichungen: 1" in text


def test_fest_zeigen_vergleicht_namen(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()])
    eintrag = plan["routinen"][0]
    chats = [chat("n-1", FEST_NEWS), chat("zu", FEST_NEWS, closed=True), chat("x", "Anderer")]
    ohne_sitzung = fest_wecker(plan, eintrag, "n-1")
    del ohne_sitzung["bot"]["chat"]
    for wecker, erwartet in ((fest_wecker(plan, eintrag, "n-1"), None),
                             (fest_wecker(plan, eintrag, "x"), "Chat: Orca 'Anderer'"),
                             (fest_wecker(plan, eintrag, "zu"), "Chat: Orca 'zu' ist kein offener Chat"),
                             (ohne_sitzung, "`bot.chat.sessionId` fehlt")):
        rc, text = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(chats, wecker=[wecker]), routing=routing)
        if erwartet is None:
            assert rc == 0 and "newsfeed · stimmt überein" in text
        else:
            assert rc == 1 and erwartet in text and "Abweichungen: 1" in text
    ruht = fest_plan(tmp_path, [fest_routine(aktiv=False)])
    rc, text = lauf(wau.zeigen, ruht, BOT, orca=ChatOrca(), routing=routing)
    assert rc == 0 and "newsfeed · Info · fester Chat fehlt" in text


def home_chat_zeigen(tmp_path, chat_feld):
    """`zeigen` fuer eine Routine mit Soll `runs_in` `chat`; `chat_feld` ist Orcas `bot.chat` (None: fehlt)."""
    routine = fest_routine(runs_in="chat")
    del routine["chat_name"]
    plan = fest_plan(tmp_path, [routine])
    w = als_orca_wecker(wau.soll_wecker(plan, plan["routinen"][0], *HAIKU))
    w["bot"] = {"botId": "bot-1", "runsIn": "chat", "resultsTo": "chat"}
    if chat_feld is not None:
        w["bot"]["chat"] = chat_feld
    return lauf(wau.zeigen, plan, BOT, orca=ChatOrca(wecker=[w]), routing=routing)


# Fehler: Soll ist der Home-Chat, der Wecker haengt an einem anderen Chat und gilt als stimmig (cr-…-d03bc8b-1).
def test_home_chat_wecker_an_anderem_chat_ist_abweichung(tmp_path):
    rc, text = home_chat_zeigen(tmp_path, {"sessionId": "s-fremd", "title": "Neuerungen-Probe"})
    assert rc == 1 and "Abweichungen: 1" in text
    assert "newsfeed · ABWEICHUNG · Chat: Orca 'Neuerungen-Probe' (ID 's-fremd') · soll Home-Chat" in text
    assert "newsfeed · stimmt überein" not in text


# Absicherung: am Home-Chat liefert Orca kein Feld `chat` (gemessen 2026-12-28); das bleibt stimmig.
def test_home_chat_wecker_ohne_chat_feld_stimmt(tmp_path):
    rc, text = home_chat_zeigen(tmp_path, None)
    assert rc == 0 and "newsfeed · stimmt überein" in text and "Abweichungen: 0" in text


def test_eigener_bot_wecker_ist_info(tmp_path):
    ohne_fest = fest_routine(runs_in="new")
    del ohne_fest["chat_name"]
    plan = fest_plan(tmp_path, [ohne_fest])

    def eigen(name):
        return {"name": name, "enabled": True, "bot": {"botId": "bot-1"}}

    orca = ChatOrca(wecker=[eigen(f"Bot · {BOT} · Chat {FEST_NEWS}")])
    rc, text = lauf(wau.zeigen, plan, BOT, orca=orca, routing=routing)
    assert rc == 0 and f"Bot · {BOT} · Chat {FEST_NEWS} · Info · eigener Bot-Wecker · eingeschaltet" in text
    assert orca.chat_aufrufe() == []
    for name in ("Bot · ks-spaeher · x", f"Bot · {BOT}-2 · x", f"Bot · {BOT}"):
        rc, text = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(wecker=[eigen(name)]), routing=routing)
        assert rc == 1 and "steht nicht im Zeitplan" in text


# Fehler: ein noch nicht angelegter Bot zaehlt wegen des festen Chats als Abweichung (cr-…-bcb1d92-1).
def test_fest_ohne_bot_ist_keine_abweichung(tmp_path):
    plan = fest_plan(tmp_path, [fest_routine()], [fest_wache()])
    orca = ChatOrca(bots=())
    rc, text = lauf(wau.zeigen, plan, BOT, orca=orca, routing=routing)
    assert rc == 0 and "Abweichungen: 0" in text and "ABWEICHUNG ·" not in text
    assert "newsfeed · fehlt (geplant)" in text and "preise · fehlt (geplant)" in text
    assert orca.chat_aufrufe() == []


# Fehler: ein Chat-Fehler ueberspringt alle uebrigen Pruefungen der Routine (cr-…-bcb1d92-2).
@pytest.mark.parametrize("chats", [[], [chat("n-1", FEST_NEWS), chat("n-2", FEST_NEWS)]], ids=["fehlt", "doppelt"])
def test_fest_chatfehler_verdeckt_andere_pruefungen_nicht(tmp_path, chats):
    plan = fest_plan(tmp_path, [fest_routine()])
    eintrag = plan["routinen"][0]
    richtig = fest_wecker(plan, eintrag, "n-1")
    falsch = fest_wecker(plan, eintrag, "n-1")
    falsch.update(rrule="0 7 * * *", prompt="anders", precheck={"command": "anders"})
    falsch["bot"]["botId"] = "fremd"
    rc, text = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(chats, wecker=[richtig, falsch]), routing=routing)
    # 1 Chat + 1 doppelter Wecker + Cron, Bot, Prompt, Precheck
    assert rc == 1 and "Abweichungen: 6" in text
    for teil in ("fester Chat", "2 Wecker mit dem Namen", "Cron:", "Bot:", "Prompt:", "Precheck:"):
        assert teil in text
    assert "Chat: " not in text
    rc, text = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(chats), routing=routing)
    assert rc == 1 and "⚠ WECKER FEHLT · newsfeed" in text and "Abweichungen: 1" in text


# Fehler: zwei eigene Bot-Wecker gleichen Namens gelten als harmlose Info (cr-…-bcb1d92-3).
def test_eigener_bot_wecker_doppelt_ist_abweichung(tmp_path):
    ohne_fest = fest_routine(runs_in="new")
    del ohne_fest["chat_name"]
    plan = fest_plan(tmp_path, [ohne_fest])
    name = f"Bot · {BOT} · Erinnerung"
    eigen = {"name": name, "enabled": True, "bot": {"botId": "bot-1"}}
    rc, text = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(wecker=[eigen, dict(eigen)]), routing=routing)
    assert rc == 1 and f"{name} · ABWEICHUNG · 2 Wecker mit dem Namen {name}" in text and "Abweichungen: 1" in text


# Fehler: `zeigen` nennt fuer Chat-Wecker ein Modell, das der Lauf nicht nimmt und niemand prueft (cr-…-7bdab70-1).
def test_chat_wecker_nennt_modell_als_nicht_geprueft(tmp_path):
    im_chat = fest_wache(wache="heim", runs_in="chat")
    neu = fest_wache(wache="neu", runs_in="new")
    del im_chat["chat_name"], neu["chat_name"]
    plan = fest_plan(tmp_path, [fest_routine()], [fest_wache(), im_chat, neu])
    zeilen = lauf(wau.zeigen, plan, BOT, orca=ChatOrca(), routing=routing)[1].splitlines()
    ungeprueft = "Modell nicht geprüft: es gilt das Modell des Bots"
    assert f"newsfeed · {ungeprueft}" in zeilen
    for name in ("preise", "heim"):
        assert f"{name} · {ungeprueft}" in zeilen
        assert f"{name} · Modell laut Zeitplan: {HAIKU[1]}" not in zeilen
    assert f"neu · Modell laut Zeitplan: {HAIKU[1]}" in zeilen
    assert not any(z.startswith(f"neu · {ungeprueft}") for z in zeilen)
    # Keine Routine laeuft in `new`: die Schlusszeile nennt kein routing-Modell, die Zaehlung bleibt.
    assert zeilen[-1].startswith("Abweichungen: ")
