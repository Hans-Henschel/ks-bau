"""#3028 T2-A: Bot-Wecker aus dem Zeitplan. Orca ist immer eine Attrappe (kein echter Aufruf)."""
import datetime
import io
import json
import re
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import worker_automationen as wau
from worker_ablage import WorkerFehler

HAIKU = ("claude", "claude-haiku-5-5")
BOT = "ks-waechter"
# Werkstatt-Ort der versionierten Wecker-Befehle: der eigene Baum (Wurzel-Vertrag 7.2).
ARBEITSORDNER = REPO.as_posix()  # Werkstatt-Wurzel der Tests: der eigene Baum (conftest setzt REPO_ROOT)


def routing():
    return [("opencode", "x/y"), HAIKU]


@pytest.fixture
def plan():
    # Zeitplan des eigenen Baums (nicht der Werkstatt am Ort-Einstellungs-Ziel): der Test prueft den Baum-Stand.
    return wau.plan_lesen(REPO / "docs/worker/zeitplan.json")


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


def test_karte_unlesbar_ist_laut():
    def kaputt():
        raise RuntimeError("weg")
    with pytest.raises(WorkerFehler, match="Modellkarte unlesbar"):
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


def test_soul_angleichen(tmp_path):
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


def test_soul_angleichen_setzt_hauptordner_platzhalter_ein(tmp_path, monkeypatch):
    """Faengt: Platzhalter bleibt in der Bot-Kopie stehen oder der Vergleich laeuft gegen den Rohtext."""
    system_ort = tmp_path / "ort"
    system_ort.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(system_ort))
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT"):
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

    assert wau.precheck("X", git=git, ausgabe=lambda z: None) == erwartet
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
    monkeypatch.setattr(wau, "precheck", lambda: original("X", git=git))
    assert wau.main(["precheck"]) == erwartet
    assert aufrufe == [("X", ("fetch", "origin"))] + ([] if fall == "fetch-fehler" else [
        ("X", ("rev-parse", "HEAD")), ("X", ("rev-parse", "origin/main"))])
    assert capsys.readouterr().out.splitlines()[-1] == {
        "gleich": "precheck · ok abcdef123",
        "abweichend": "precheck · Hauptordner abcdef123 steht nicht auf origin/main defabc456",
        "fetch-fehler": "FEHLER · fetch kaputt",
    }[fall]


@pytest.fixture
def wache():
    return {"wache": "test-wache", "bot": "test-bot", "cron": "45 9 * * *",
            "modell": "claude-sonnet-5-5", "auftrag": '  Lage lesen; danach "Ausfälle" melden.\n'}


def wache_plan_lesen(tmp_path, wachen):
    daten = json.loads((REPO / "docs/worker/zeitplan.json").read_text(encoding="utf-8"))
    daten["wachen"] = wachen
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
