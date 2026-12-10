"""Effektivitaets-Test — W-NEU-POPUP-BLOCK-1 (Harness-Popup-Waechter).

Beweist die Sperr-LOGIK (nicht die Harness-Verdrahtung, die kann nur Claude Code
selbst ausloesen): der Waechter weist jeden Popup-/Chip-Tool-Namen mit exit 2 ab,
laesst alles andere durch (exit 0) und faellt bei kaputtem Input fail-open (exit 0).
Zusaetzlich: die settings.json-Matcher-Liste deckt das BLOCKSET wirklich ab — sonst
feuert der Hook fuer ein Tool gar nicht erst (stille Luecke = auch falsch-gruen).
"""
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_HOOKS = os.path.join(os.path.dirname(_HERE), "scripts", "hooks")
if _HOOKS not in sys.path:
    sys.path.insert(0, _HOOKS)

import pytest  # noqa: E402
import popup_block as pb  # noqa: E402
from _ort_hilfe import PROBE_HAUPT  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Junction (mklink /J) ist unter Windows ohne Sonderrechte der einzige echte Weg, eine Verknuepfung anzulegen (test_wecker_verknuepfung_auf_fremden_ticket_ordner_gesperrt); der Monkeypatch-Ersatz greift nur, wenn das scheitert",
    zustaendig="Ticket #2124 (W11 E5)",
)


def _run(payload, monkeypatch):
    """Waechter mit einem stdin-JSON laufen lassen; Rueckgabe = exit-Code."""
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload.encode("utf-8")), encoding="utf-8"))
    return pb.main()


def test_jedes_popup_tool_blockt(monkeypatch):
    for tool in sorted(pb.BLOCKSET):
        code = _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)
        assert code == 2, f"Popup-Tool {tool} wurde NICHT blockiert (exit {code})"


def test_askuserquestion_blockt_konkret(monkeypatch):
    # Die von Hans benannte Kern-Nervquelle explizit eingefroren.
    assert "AskUserQuestion" in pb.BLOCKSET
    assert _run(json.dumps({"tool_name": "AskUserQuestion"}), monkeypatch) == 2


def test_spawn_task_durchgelassen(monkeypatch):
    """Verbot lebt im Regeltext, nicht im Wächter (E7.11j)."""
    assert "mcp__ccd_session__spawn_task" not in pb.BLOCKSET
    assert _run(json.dumps({"tool_name": "mcp__ccd_session__spawn_task", "tool_input": {}}),
                monkeypatch) == 0


def test_erlaubte_tools_durchgelassen(monkeypatch):
    # Alltags-Tools duerfen NIE blockiert werden (auch Geschwister der ccd_session-Familie).
    for tool in ("Read", "Bash", "Edit", "Write", "Grep",
                 "mcp__ccd_session__mark_chapter", "mcp__ccd_session__dismiss_task"):
        assert _run(json.dumps({"tool_name": tool}), monkeypatch) == 0, \
            f"{tool} faelschlich blockiert"


def test_fail_open_bei_kaputtem_input(monkeypatch):
    # FAIL-OPEN-Doktrin: kaputtes/leeres JSON, fehlendes Feld -> durchlassen (exit 0).
    assert _run("das ist kein json {{{", monkeypatch) == 0
    assert _run("", monkeypatch) == 0
    assert _run(json.dumps({}), monkeypatch) == 0
    assert _run(json.dumps({"tool_name": None}), monkeypatch) == 0


def test_settings_matcher_deckt_blockset():
    """Kein Drift: der Matcher in .claude/settings.json muss JEDEN BLOCKSET-Namen
    treffen — sonst erreicht der Tool-Call den Waechter gar nicht (stille Luecke)."""
    settings_path = os.path.join(os.path.dirname(_HERE), ".claude", "settings.json")
    with open(settings_path, encoding="utf-8") as fh:
        settings = json.load(fh)
    matcher = None
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        cmds = " ".join(h.get("command", "") for h in entry.get("hooks", []))
        if "popup_block.sh" in cmds:
            matcher = entry.get("matcher")
            break
    assert matcher, "Popup-Block-Hook nicht in .claude/settings.json registriert"
    pattern = re.compile(matcher)
    for tool in pb.BLOCKSET:
        assert pattern.fullmatch(tool), \
            f"settings-Matcher deckt {tool} nicht ab (Hook feuert nicht) -> Drift"


# ---------------------------------------------------------------- W-SPERRABRISS-E4 Teil a: Popup-Freigabe (umgezogen aus test_sperrabriss_e4.py)

def _popup(tool, monkeypatch):
    return _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)


@pytest.mark.parametrize("tool", ["TaskStop", "TaskOutput", "TaskList", "TaskGet"])
def test_eigene_laeufe_aufraeumen_ist_frei(tool, monkeypatch):
    assert _popup(tool, monkeypatch) == 0


@pytest.mark.parametrize("tool", ["TaskCreate", "TaskUpdate", "AskUserQuestion",
                                  "CronCreate", "ScheduleWakeup", "RemoteTrigger"])
def test_popup_und_fremd_task_bleiben_gesperrt(tool, monkeypatch):
    assert _popup(tool, monkeypatch) == 2


# ---------------------------------------------------------------- SYS-WORKER-01-W11 E5: Wecker-Ausnahme (Beispiel 15)

_CHAT_SYSTEM = 9001
_CHAT_NEWS = 9002
_BEFEHL = "python " + PROBE_HAUPT + "/scripts/worker_start.py aufraeumen"


def _routinen():
    return [
        {"routine": "aufraeumen", "gruppe": "system", "cron": "0 4 * * *",
         "befehl": _BEFEHL, "lang": False, "seit": "2026-11-16", "aktiv": True},
        {"routine": "pr-tag", "gruppe": "system", "cron": "0 5 * * *",
         "befehl": "python x/worker_start.py pr-tag", "lang": True, "seit": "2026-11-16", "aktiv": False},
        {"routine": "newsfeed", "gruppe": "newsfeed", "cron": "0 6 * * *",
         "befehl": "python x/worker_start.py newsfeed", "lang": False, "seit": "2026-11-16", "aktiv": True},
    ]


def _plan(system=_CHAT_SYSTEM, newsfeed=_CHAT_NEWS, routinen=None):
    return {"chats": {"system": {"ticket": system}, "newsfeed": {"ticket": newsfeed}},
            "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
            "routinen": _routinen() if routinen is None else routinen}


def _zeitplan(tmp_path, monkeypatch, plan=None, schreiben=True):
    """Baut `<tmp>/Bau_System/docs/worker/zeitplan.json`, setzt den Hauptordner des Hooks (und von
    `worker_tafel.anleitung`, gleiche Quelle `wurzeln.DEFAULT_MAIN_ROOT`) darauf; liefert (haupt, worktrees)."""
    import wurzeln
    haupt = tmp_path / "Bau_System"
    (haupt / "docs" / "worker").mkdir(parents=True)
    if schreiben:
        (haupt / "docs" / "worker" / "zeitplan.json").write_text(
            json.dumps(plan if plan is not None else _plan()), encoding="utf-8")
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", haupt.as_posix())
    # Runde 5: der Wecker-Ort (Platzhalter, Tafel-Zeile) folgt `REPO_ROOT` > `systemorte()`; hier derselbe Ordner.
    monkeypatch.delenv("REPO_ROOT", raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", tmp_path.as_posix())
    return haupt, tmp_path / "Bau_System.worktrees"


_ERNEUERN = "0 8 * * 1,3,5"
_TAKT_AUFRAEUMEN = "0 4 * * *"


def _cron(monkeypatch, tool, cwd, prompt=None, cron=_TAKT_AUFRAEUMEN):
    """`cron` = Takt-Feld des Werkzeugs (Standard: Takt der Routine `aufraeumen`); `None` laesst es weg."""
    ti = {} if prompt is None else {"prompt": prompt}
    if prompt is not None and cron is not None:
        ti["cron"] = cron
    return _run(json.dumps({"tool_name": tool, "tool_input": ti, "cwd": str(cwd)}), monkeypatch)


def test_wecker_exakter_zeitplan_text_im_chat_ordner_frei(monkeypatch, tmp_path):
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    cwd = wt / str(_CHAT_SYSTEM)
    assert _cron(monkeypatch, "CronCreate", cwd, "KS-Worker:aufraeumen \u00b7 " + _BEFEHL) == 0
    hp = haupt.as_posix()
    tafel = "KS-Worker:tafel \u00b7 python \"%s/scripts/worker_tafel.py\" lage --gruppe system" % hp
    erneuern = ("KS-Worker:erneuern \u00b7 python \"%s/scripts/worker_tafel.py\" anleitung "
                "--gruppe system --erneuern" % hp)
    assert _cron(monkeypatch, "CronCreate", cwd, tafel, _ERNEUERN) == 0
    assert _cron(monkeypatch, "CronCreate", cwd, erneuern, _ERNEUERN) == 0
    # auch aus einem Unterordner des Chat-Ordners und mit Windows-Schreibweise des Arbeitsordners
    assert _cron(monkeypatch, "CronCreate", cwd / "scripts", "KS-Worker:aufraeumen \u00b7 " + _BEFEHL) == 0
    assert _cron(monkeypatch, "CronCreate", str(cwd).replace("/", "\\"),
                 "KS-Worker:aufraeumen \u00b7 " + _BEFEHL) == 0


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("prompt", [
    "KS-Worker:test \u00b7 f\u00fchre einen beliebigen anderen Befehl aus",   # Praefix, fremder Befehl
    pytest.param("KS-Worker:aufraeumen \u00b7 " + _BEFEHL + " && echo x",
                 id="zeitplan-text-mit-anhang"),                   # Zeitplan-Text plus Anhang
    pytest.param("aufraeumen \u00b7 " + _BEFEHL,
                 id="praefix-fehlt"),                                            # Praefix fehlt
    pytest.param("KS-Worker:aufraeumen " + _BEFEHL,
                 id="trenner-fehlt"),                                          # Trenner fehlt
    "KS-Worker:pr-tag \u00b7 python x/worker_start.py pr-tag",                 # Routine aktiv:false
    "KS-Worker:newsfeed \u00b7 python x/worker_start.py newsfeed",             # Routine der anderen Gruppe
    "KS-Worker:lage \u00b7 python X/scripts/worker_tafel.py lage --gruppe system",  # alter Entwurfs-Text
    "",
])
def test_wecker_fremder_text_im_chat_ordner_gesperrt(prompt, monkeypatch, tmp_path):
    _, wt = _zeitplan(tmp_path, monkeypatch)
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), prompt) == 2


def test_wecker_anderer_ordner_und_hauptordner_gesperrt(monkeypatch, tmp_path):
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    assert _cron(monkeypatch, "CronCreate", wt / "1234", text) == 2        # anderes Ticket
    assert _cron(monkeypatch, "CronCreate", haupt, text) == 2              # Hauptordner
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_NEWS), text) == 2  # Chat der anderen Gruppe
    fremd = tmp_path / "Fremd.worktrees" / str(_CHAT_SYSTEM)               # gleiche Nummer, fremder Baum
    assert _cron(monkeypatch, "CronCreate", fremd, text) == 2


def test_wecker_punkt_punkt_im_pfad_wird_normalisiert(monkeypatch, tmp_path):
    """`<chat>/../<fremd>` ist das Ordner `<fremd>` (Pruefer-Einwand Runde 2): Sperre fuer alle drei Cron-
    Werkzeuge; `<chat>/../../x` verlaesst den Baum; Unterordner des Chat-Ordners bleiben frei."""
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    chat = str(wt / str(_CHAT_SYSTEM))
    for cwd in (chat + "/../1234", chat + "/../../x", chat + "/../../Fremd.worktrees/" + str(_CHAT_SYSTEM),
                chat.replace("/", "\\") + "\\..\\1234", chat + "/scripts/../../1234", chat + "/../"):
        assert _cron(monkeypatch, "CronCreate", cwd, text) == 2, cwd
        assert _cron(monkeypatch, "CronList", cwd) == 2, cwd
        assert _cron(monkeypatch, "CronDelete", cwd) == 2, cwd
    # `..` das im Chat-Ordner bleibt (oder ein `.`) aendert nichts
    for cwd in (chat + "/scripts/..", chat + "/./scripts", chat + "/a/b/../.."):
        assert _cron(monkeypatch, "CronCreate", cwd, text) == 0, cwd
        assert _cron(monkeypatch, "CronList", cwd) == 0, cwd


def test_wecker_verknuepfung_auf_fremden_ticket_ordner_gesperrt(monkeypatch, tmp_path):
    """Audit E5 (bindend): ein Symlink/eine Junction im Chat-Ordner, die auf einen fremden Ticket-Ordner
    zeigt, zaehlt als der fremde Ordner -> Exit 2 fuer alle drei Cron-Werkzeuge. Der echte Chat-Ordner
    (und sein Unterordner) bleibt Exit 0. Kann das System keinen Link anlegen, simuliert `realpath`."""
    import subprocess
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    text = "KS-Worker:aufraeumen · " + _BEFEHL
    chat = wt / str(_CHAT_SYSTEM)
    fremd = wt / "1234"
    (chat / "scripts").mkdir(parents=True)
    fremd.mkdir(parents=True)
    link = chat / "verweis"
    angelegt = False
    try:
        os.symlink(fremd, link, target_is_directory=True)
        angelegt = True
    except (OSError, NotImplementedError):
        if os.name == "nt":                               # Junction braucht keine Sonderrechte
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(fremd)], capture_output=True)
            angelegt = r.returncode == 0 and link.exists()
    if angelegt:
        assert os.path.realpath(link) == os.path.realpath(fremd)
    else:                                                 # Ersatz: Aufloesung simulieren, kein Skip
        echt = os.path.realpath

        def _fake(p, *a, **k):
            return echt(str(fremd) if str(p) == str(link) else p, *a, **k)
        monkeypatch.setattr(os.path, "realpath", _fake)
    for cwd in (link, link / "scripts" if angelegt else link):
        assert _cron(monkeypatch, "CronCreate", cwd, text) == 2, cwd
        assert _cron(monkeypatch, "CronList", cwd) == 2, cwd
        assert _cron(monkeypatch, "CronDelete", cwd) == 2, cwd
    for cwd in (chat, chat / "scripts"):                  # echter Chat-Ordner bleibt frei
        assert _cron(monkeypatch, "CronCreate", cwd, text) == 0, cwd
        assert _cron(monkeypatch, "CronList", cwd) == 0, cwd
        assert _cron(monkeypatch, "CronDelete", cwd) == 0, cwd


def test_wecker_fehler_bei_aufloesung_ist_sperre(monkeypatch, tmp_path):
    """Wirft `os.path.realpath`, bleibt der Cron-Zweig gesperrt (fail-closed)."""
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    chat = wt / str(_CHAT_SYSTEM)
    chat.mkdir(parents=True)

    def _kaputt(*a, **k):
        raise OSError("boom")
    monkeypatch.setattr(os.path, "realpath", _kaputt)
    for tool in ("CronCreate", "CronList", "CronDelete"):
        assert _cron(monkeypatch, tool, chat, "KS-Worker:aufraeumen · " + _BEFEHL) == 2, tool


def test_wecker_chat_ticket_null_ist_kein_chat_ordner(monkeypatch, tmp_path):
    """Zeitplan heute: chats.<g>.ticket ist null (Chat-Tickets noch nicht angelegt) -> Sperre."""
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    _, wt = _zeitplan(tmp_path, monkeypatch, plan=_plan(system=None, newsfeed=None))
    for nr in (_CHAT_SYSTEM, _CHAT_NEWS, "None", "null", 0):
        assert _cron(monkeypatch, "CronCreate", wt / str(nr), text) == 2
        assert _cron(monkeypatch, "CronList", wt / str(nr)) == 2
        assert _cron(monkeypatch, "CronDelete", wt / str(nr)) == 2
    # null bei einer Gruppe sperrt nur diese: newsfeed hat sein Ticket, system nicht
    _, wt = _zeitplan(tmp_path / "zwei", monkeypatch, plan=_plan(system=None))
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_NEWS), "KS-Worker:newsfeed \u00b7 python x/worker_start.py newsfeed",
                 "0 6 * * *") == 0


def test_wecker_ohne_beleg_gesperrt(monkeypatch, tmp_path):
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    _, wt = _zeitplan(tmp_path, monkeypatch, schreiben=False)               # Zeitplan fehlt
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2
    haupt, wt = _zeitplan(tmp_path / "zwei", monkeypatch, schreiben=False)
    (haupt / "docs" / "worker" / "zeitplan.json").write_text("{kaputt", encoding="utf-8")
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2   # Zeitplan zerbrochen
    _, wt = _zeitplan(tmp_path / "drei", monkeypatch)
    nutzlast = {"tool_name": "CronCreate", "tool_input": {"prompt": text}}      # `cwd` fehlt
    assert _run(json.dumps(nutzlast), monkeypatch) == 2
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM)) == 2         # `prompt` fehlt
    _, wt = _zeitplan(tmp_path / "vier", monkeypatch, plan={"routinen": _routinen()})  # `chats` fehlt
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text, None) == 2  # `cron` fehlt (auch ohne Beleg-Fehler)


def test_wecker_cron_feld_fehlt_gesperrt(monkeypatch, tmp_path):
    _, wt = _zeitplan(tmp_path, monkeypatch)
    cwd = wt / str(_CHAT_SYSTEM)
    assert _cron(monkeypatch, "CronCreate", cwd, "KS-Worker:aufraeumen \u00b7 " + _BEFEHL, None) == 2
    assert _cron(monkeypatch, "CronCreate", cwd, "KS-Worker:aufraeumen \u00b7 " + _BEFEHL, 5) == 2   # kein Text


@pytest.mark.parametrize("routinen", ["fehlt", None, {"aufraeumen": 1}, "text", 7])
def test_wecker_routinen_fehlt_oder_kein_array_gesperrt(routinen, monkeypatch, tmp_path):
    plan = _plan()
    if routinen == "fehlt":
        del plan["routinen"]
    else:
        plan["routinen"] = routinen
    _, wt = _zeitplan(tmp_path, monkeypatch, plan=plan)
    cwd = wt / str(_CHAT_SYSTEM)
    tafel = 'python "%s/scripts/worker_tafel.py"' % pb._hauptordner()
    for text in ("KS-Worker:aufraeumen \u00b7 " + _BEFEHL,
                 "KS-Worker:tafel \u00b7 %s lage --gruppe system" % tafel,
                 "KS-Worker:erneuern \u00b7 %s anleitung --gruppe system --erneuern" % tafel):
        assert _cron(monkeypatch, "CronCreate", cwd, text, _ERNEUERN) == 2, text
    assert _cron(monkeypatch, "CronList", cwd) == 2
    assert _cron(monkeypatch, "CronDelete", cwd) == 2


def test_wecker_takt_muss_zum_text_passen(monkeypatch, tmp_path):
    """Takt wird wortgleich geprueft: Routine -> ihr `cron`; Tafel/Erneuerung -> `erneuern`."""
    _, wt = _zeitplan(tmp_path, monkeypatch)
    cwd = wt / str(_CHAT_SYSTEM)
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    assert _cron(monkeypatch, "CronCreate", cwd, text, _TAKT_AUFRAEUMEN) == 0
    for falsch in ("* * * * *", "0 4 * * * ", "0 4 * * 1", "*/1 * * * *", _ERNEUERN, ""):
        assert _cron(monkeypatch, "CronCreate", cwd, text, falsch) == 2, falsch
    tafel_text = "KS-Worker:tafel \u00b7 python \"%s/scripts/worker_tafel.py\" lage --gruppe system" % pb._hauptordner()
    assert _cron(monkeypatch, "CronCreate", cwd, tafel_text, _ERNEUERN) == 0
    assert _cron(monkeypatch, "CronCreate", cwd, tafel_text, _TAKT_AUFRAEUMEN) == 2     # Takt einer Routine
    assert _cron(monkeypatch, "CronCreate", cwd, tafel_text, "* * * * *") == 2
    # `recurring` und `durable` bleiben frei
    nutzlast = {"tool_name": "CronCreate", "cwd": str(cwd),
                "tool_input": {"cron": _TAKT_AUFRAEUMEN, "prompt": text, "recurring": False, "durable": True}}
    assert _run(json.dumps(nutzlast), monkeypatch) == 0


def test_cronlist_und_crondelete_nur_im_chat_ordner(monkeypatch, tmp_path):
    haupt, wt = _zeitplan(tmp_path, monkeypatch)
    for tool in ("CronList", "CronDelete"):
        assert _cron(monkeypatch, tool, wt / str(_CHAT_SYSTEM)) == 0
        assert _cron(monkeypatch, tool, wt / "1234") == 2
        assert _cron(monkeypatch, tool, haupt) == 2


def test_wecker_ausnahme_gilt_nur_fuer_cron_werkzeuge(monkeypatch, tmp_path):
    _, wt = _zeitplan(tmp_path, monkeypatch)
    cwd = wt / str(_CHAT_SYSTEM)
    for tool in ("ScheduleWakeup", "RemoteTrigger", "TaskCreate", "AskUserQuestion"):
        assert _cron(monkeypatch, tool, cwd, "KS-Worker:aufraeumen \u00b7 " + _BEFEHL) == 2


def test_hook_hauptordner_ist_quelle_von_anleitung(monkeypatch):
    """Runde 6: Schreibweise und Ort im Hook == die in `worker_tafel.anleitung` (eine Ort-Quelle)."""
    import worker_tafel
    assert pb._hauptordner() == worker_tafel.wecker_hauptordner()


def test_zeitplan_mit_platzhalter_anleitung_passiert_waechter_platzhalter_nicht(monkeypatch, tmp_path):
    """Runde 5: Zeitplan mit `<Hauptordner>`; der CronCreate-Text aus `anleitung` (Platzhalter eingesetzt)
    passiert den Waechter, derselbe Text mit woertlichem Platzhalter wird abgewiesen."""
    routinen = _routinen()
    routinen[0]["befehl"] = 'python "<Hauptordner>/scripts/worker_start.py" aufraeumen'
    plan = _plan(routinen=routinen)
    haupt, wt = _zeitplan(tmp_path, monkeypatch, plan)
    paare = [(t, x) for t, x in _anleitung_wecker_paare(plan, "system") if x.startswith("KS-Worker:aufraeumen")]
    assert len(paare) == 1
    takt, text = paare[0]
    assert "<Hauptordner>" not in text and '"%s/scripts/worker_start.py"' % haupt.as_posix() in text
    cwd = wt / str(_CHAT_SYSTEM)
    assert _cron(monkeypatch, "CronCreate", cwd, text, takt) == 0
    assert _cron(monkeypatch, "CronCreate", cwd, text.replace(haupt.as_posix(), "<Hauptordner>"), takt) == 2


def test_hook_wecker_ort_gleich_soll_wecker_und_anleitung(monkeypatch, tmp_path):
    """Runde 5: bei gleicher Einstellung (`REPO_ROOT`, sonst `KS_SYSTEM_ORT`) liefern Hook, `anleitung` und
    `soll_wecker` denselben Ort; sonst passte der Vergleich nicht."""
    import worker_automationen
    import worker_tafel
    for env, wert in (("REPO_ROOT", (tmp_path / "A").as_posix()), ("KS_SYSTEM_ORT", tmp_path.as_posix())):
        monkeypatch.delenv("REPO_ROOT", raising=False)
        monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
        monkeypatch.setenv(env, wert)
        assert pb._hauptordner() == worker_tafel.wecker_hauptordner() == worker_automationen.wecker_hauptordner()


def _anleitung_wecker_paare(plan, gruppe, erneuern=False):
    """(Takt, Text)-Paare aller CronCreate-Zeilen aus `worker_tafel.anleitung`."""
    import worker_tafel
    paare = []
    for zeile in worker_tafel.anleitung(plan, gruppe, erneuern=erneuern).splitlines():
        if zeile.startswith("CronCreate:"):
            treffer = re.search(r"Zeitplan `([^`]+)`, Text `([^`]+)`", zeile)
            assert treffer, zeile
            paare.append((treffer.group(1), treffer.group(2)))
    return paare


@pytest.mark.parametrize("gruppe,chat", [("system", _CHAT_SYSTEM), ("newsfeed", _CHAT_NEWS)])
def test_kopplung_jeder_anleitung_wecker_text_passiert_den_hook(gruppe, chat, monkeypatch, tmp_path):
    """Kopplung E4/E5: jedes (Takt, Text)-Paar von `worker_tafel.anleitung` (Tickets gesetzt) -> Exit 0;
    ein veraenderter Text oder Takt -> Exit 2. Faengt Drift zwischen Anleitung und Hook."""
    _, wt = _zeitplan(tmp_path, monkeypatch)
    plan = _plan()
    for erneuern in (False, True):
        paare = _anleitung_wecker_paare(plan, gruppe, erneuern=erneuern)
        aktive = [r for r in plan["routinen"] if r["gruppe"] == gruppe and r["aktiv"]]
        assert len(paare) == len(aktive) + 2          # aktive Routinen + tafel + erneuern
        assert any(t.startswith("KS-Worker:tafel \u00b7 ") for _, t in paare)
        assert any(t.startswith("KS-Worker:erneuern \u00b7 ") for _, t in paare)
        assert all(takt == plan["erneuern"] for takt, t in paare
                   if t.startswith(("KS-Worker:tafel", "KS-Worker:erneuern")))
        for takt, text in paare:
            assert _cron(monkeypatch, "CronCreate", wt / str(chat), text, takt) == 0, (takt, text)
            for kaputt in (text + " ", text + " && echo x", text.replace("\u00b7", "-", 1),
                           text.replace("KS-Worker:", "KS-Worker: ", 1), text[:-1]):
                assert _cron(monkeypatch, "CronCreate", wt / str(chat), kaputt, takt) == 2, kaputt
            for abgewandelt in (takt + " ", "*/5 " + takt[2:], takt.replace("0", "1", 1), "* * * * *", takt[:-1]):
                assert abgewandelt != takt
                assert _cron(monkeypatch, "CronCreate", wt / str(chat), text, abgewandelt) == 2, (abgewandelt, text)

def _ort_ohne_default(tmp_path, monkeypatch, name="Ort"):
    """Runde 6: Ort NUR ueber `KS_SYSTEM_ORT` (kein Patch auf `DEFAULT_MAIN_ROOT`); liefert (haupt, dach)."""
    ort = tmp_path / name
    haupt = ort / "Bau_System"
    (haupt / "docs" / "worker").mkdir(parents=True)
    (haupt / "docs" / "worker" / "zeitplan.json").write_text(json.dumps(_plan()), encoding="utf-8")
    monkeypatch.delenv("REPO_ROOT", raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", ort.as_posix())
    return haupt, ort / "Bau_System.worktrees"


def test_runde6_ort_einstellung_gilt_fuer_chat_ordner_und_zeitplan(monkeypatch, tmp_path):
    """Mit `KS_SYSTEM_ORT` auf einen Ordner erkennt der Waechter `<Dach>/<nr>` dort als Chat-Ordner, liest den
    Zeitplan dort und laesst CronList sowie die Anleitungs-Wecker durch; der echte Hauptordner zaehlt nicht."""
    haupt, dach = _ort_ohne_default(tmp_path, monkeypatch)
    cwd = dach / str(_CHAT_SYSTEM)
    assert _cron(monkeypatch, "CronList", cwd) == 0
    assert _cron(monkeypatch, "CronDelete", cwd) == 0
    paare = _anleitung_wecker_paare(_plan(), "system")
    assert paare
    for takt, text in paare:
        assert _cron(monkeypatch, "CronCreate", cwd, text, takt) == 0, text
    assert _cron(monkeypatch, "CronList", dach / "9999") == 2          # kein Chat-Ticket
    assert _cron(monkeypatch, "CronList", tmp_path / "anderswo" / str(_CHAT_SYSTEM)) == 2


def test_runde6_tafel_pfad_ist_zitiert_auch_mit_leerzeichen_im_ort(monkeypatch, tmp_path):
    """Der Tafel-Pfad steht in Anleitung und Waechter gleich in Anfuehrungszeichen (wie die Routine-Wecker);
    ein Ort mit Leerzeichen bleibt ein Befehl. Unzitierter Text wird abgewiesen."""
    haupt, dach = _ort_ohne_default(tmp_path, monkeypatch, name="Ort mit Leerzeichen")
    cwd = dach / str(_CHAT_SYSTEM)
    hp = haupt.as_posix()
    assert " " in hp
    tafel = 'python "%s/scripts/worker_tafel.py"' % hp
    paare = _anleitung_wecker_paare(_plan(), "system")
    texte = [t for _, t in paare]
    assert "KS-Worker:tafel · %s lage --gruppe system" % tafel in texte
    assert "KS-Worker:erneuern · %s anleitung --gruppe system --erneuern" % tafel in texte
    for takt, text in paare:
        assert _cron(monkeypatch, "CronCreate", cwd, text, takt) == 0, text
    ungezitiert = "KS-Worker:tafel · python %s/scripts/worker_tafel.py lage --gruppe system" % hp
    assert _cron(monkeypatch, "CronCreate", cwd, ungezitiert, _ERNEUERN) == 2


# ---------------------------------------------------------------- Runde 3: Pflichtfelder, aktiv, Fehlerpfad, Meldung

def _entferne(plan, pfad):
    """Tiefe Kopie von `plan` ohne das Feld am `pfad` (Tupel aus Schluesseln/Listenindex)."""
    import copy
    kopie = copy.deepcopy(plan)
    ziel = kopie
    for schluessel in pfad[:-1]:
        ziel = ziel[schluessel]
    del ziel[pfad[-1]]
    return kopie


_PFLICHTFELDER = [
    ("chats",), ("chats", "system"), ("chats", "newsfeed"),
    ("chats", "system", "ticket"), ("chats", "newsfeed", "ticket"),
    ("toleranz_min",), ("erneuern",), ("routinen",),
    ("routinen", 0, "routine"), ("routinen", 0, "gruppe"), ("routinen", 0, "befehl"),
    ("routinen", 0, "cron"), ("routinen", 0, "lang"), ("routinen", 0, "seit"),
]

_VERFORMT = [
    ("erneuern", ""), ("erneuern", 7), ("erneuern", None), ("erneuern", "0 8 * *"),
    ("toleranz_min", -1), ("toleranz_min", "120"), ("toleranz_min", None),
    ("chats", []), ("chats", "x"), ("routinen", {}), ("routinen", None),
    ("chats.system", {"ticket": "9001"}), ("chats.system", {"ticket": 0}), ("chats.system", 5),
    ("routinen.0.cron", "0 4 * *"), ("routinen.0.cron", ""), ("routinen.0.cron", 4),
    ("routinen.0.gruppe", "fremd"), ("routinen.0.befehl", "  "), ("routinen.0.befehl", 5),
    ("routinen.0.routine", "Gross Name"), ("routinen.0.routine", 3), ("routinen.0.lang", "ja"),
    ("routinen.0.seit", "gestern"), ("routinen.0.seit", 20261116), ("routinen.0.aktiv", 0),
    ("routinen.0.aktiv", None), ("routinen.0", "text"),
]


def _setze(plan, pfad, wert):
    import copy
    kopie = copy.deepcopy(plan)
    ziel = kopie
    teile = [int(t) if t.isdigit() else t for t in pfad.split(".")]
    for t in teile[:-1]:
        ziel = ziel[t]
    ziel[teile[-1]] = wert
    return kopie


def _zeitplan_lesen_lehnt_ab(plan, tmp_path):
    import worker_tafel
    datei = tmp_path / "zp.json"
    datei.write_text(json.dumps(plan), encoding="utf-8")
    try:
        worker_tafel.zeitplan_lesen(datei)
    except worker_tafel.WorkerFehler:
        return True
    return False


def _alle_drei_gesperrt(monkeypatch, wt):
    cwd = wt / str(_CHAT_SYSTEM)
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    return (_cron(monkeypatch, "CronCreate", cwd, text) == 2
            and _cron(monkeypatch, "CronList", cwd) == 2
            and _cron(monkeypatch, "CronDelete", cwd) == 2)


def test_kopplung_gueltiger_zeitplan_wird_von_beiden_angenommen(monkeypatch, tmp_path):
    assert not _zeitplan_lesen_lehnt_ab(_plan(), tmp_path)
    _, wt = _zeitplan(tmp_path, monkeypatch)
    assert _cron(monkeypatch, "CronList", wt / str(_CHAT_SYSTEM)) == 0


@pytest.mark.parametrize("pfad", _PFLICHTFELDER, ids=lambda p: ".".join(str(x) for x in p))
def test_kopplung_fehlendes_pflichtfeld_sperrt_alle_drei(pfad, monkeypatch, tmp_path):
    """Router-Entscheid 1: was `zeitplan_lesen` ablehnt (je Pflichtfeld einzeln entfernt), sperrt den Hook."""
    plan = _entferne(_plan(), pfad)
    assert _zeitplan_lesen_lehnt_ab(plan, tmp_path), pfad
    _, wt = _zeitplan(tmp_path / "hook", monkeypatch, plan=plan)
    assert _alle_drei_gesperrt(monkeypatch, wt), pfad


@pytest.mark.parametrize("pfad,wert", _VERFORMT, ids=lambda x: str(x)[:30])
def test_kopplung_verformtes_feld_sperrt_alle_drei(pfad, wert, monkeypatch, tmp_path):
    if "." in pfad:
        plan = _setze(_plan(), pfad, wert)
    else:
        plan = _plan()
        plan[pfad] = wert
    assert _zeitplan_lesen_lehnt_ab(plan, tmp_path), (pfad, wert)
    _, wt = _zeitplan(tmp_path / "hook", monkeypatch, plan=plan)
    assert _alle_drei_gesperrt(monkeypatch, wt), (pfad, wert)


def test_aktiv_nicht_bool_ist_sperre_und_falsch_ist_inaktiv(monkeypatch, tmp_path):
    """Router-Entscheid 5: `aktiv` wie in `anleitung` (`not r.get("aktiv", True)`): inaktiv; 0/null -> Sperre."""
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    for wert in (0, None, "false", ""):
        plan = _setze(_plan(), "routinen.0.aktiv", wert)
        _, wt = _zeitplan(tmp_path / ("a%r" % (wert,)).replace("'", "").replace(" ", "_"), monkeypatch, plan=plan)
        assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2, wert
    plan = _setze(_plan(), "routinen.0.aktiv", False)
    _, wt = _zeitplan(tmp_path / "aus", monkeypatch, plan=plan)
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 2     # inaktive Routine
    del plan["routinen"][0]["aktiv"]
    plan["routinen"][0]["aktiv"] = True
    _, wt = _zeitplan(tmp_path / "an", monkeypatch, plan=plan)
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 0
    ohne = _entferne(_plan(), ("routinen", 0, "aktiv"))                              # fehlt = aktiv
    _, wt = _zeitplan(tmp_path / "ohne", monkeypatch, plan=ohne)
    assert _cron(monkeypatch, "CronCreate", wt / str(_CHAT_SYSTEM), text) == 0


def test_fehler_im_cron_zweig_bleibt_sperre(monkeypatch, tmp_path):
    """Router-Entscheid 2 (Gegenposition): ein Fehler im Cron-Zweig oeffnet die Sperre nicht."""
    import wurzeln
    _, wt = _zeitplan(tmp_path, monkeypatch)
    text = "KS-Worker:aufraeumen \u00b7 " + _BEFEHL
    cwd = wt / str(_CHAT_SYSTEM)
    assert _cron(monkeypatch, "CronCreate", cwd, text) == 0                           # Vergleich: ohne Fehler frei
    def _orte_kaputt(*a, **k):
        raise RuntimeError("wurzeln kaputt")
    monkeypatch.setattr(wurzeln, "systemorte", _orte_kaputt)                          # `wurzeln` kaputt
    for tool in ("CronCreate", "CronList", "CronDelete"):
        assert _cron(monkeypatch, tool, cwd, text) == 2, tool

    def _kaputt(*a, **k):
        raise RuntimeError("Hilfsfunktion kaputt")
    _zeitplan(tmp_path / "zwei", monkeypatch)
    monkeypatch.setattr(pb, "_zeitplan_vollstaendig", _kaputt)
    assert _cron(monkeypatch, "CronCreate", cwd, text) == 2


def test_fehler_ausserhalb_des_cron_zweigs_bleibt_fail_open(monkeypatch):
    """Unveraendert: eigener Fehler bei allen anderen Eingaben -> Exit 0."""
    assert _run(json.dumps({"tool_name": ["unhashbar"], "tool_input": {}}), monkeypatch) == 0
    assert _run("{kaputt", monkeypatch) == 0
    assert _run(json.dumps([1, 2]), monkeypatch) == 0
    assert _run(json.dumps({"tool_name": "Read", "tool_input": None}), monkeypatch) == 0


def test_sperrmeldung_nennt_die_cron_ausnahme(monkeypatch, tmp_path, capsys):
    """Router-Entscheid 4: die Meldung nennt die Bericht-Chat-Ausnahme und die Regel statt „Cron verboten"."""
    _, wt = _zeitplan(tmp_path, monkeypatch)
    assert _cron(monkeypatch, "CronCreate", wt / "1234", "KS-Worker:x \u00b7 y") == 2
    err = capsys.readouterr().err
    assert "Bericht-Chat" in err and "regel_ticket_start_auftrag_mini" in err and "zeitplan.json" in err
    assert "Cron, Wakeup" not in err


def test_kindprozess_utf8_eingabe_ohne_pythonutf8(monkeypatch):
    """#2124: der Hook als echter Kindprozess, UTF-8-Bytes auf stdin, OHNE `PYTHONUTF8`. Ohne den Fix liest
    er in cp1252 ("·" -> "Â·") und sperrt jeden echten Wecker. Erlaubtes Paar aus `worker_tafel.anleitung`
    -> Exit 0, abgewandelt -> Exit 2."""
    import json as _json
    import subprocess
    import worker_tafel  # noqa: F401  Import-Probe vor dem echten Kindprozess der Worker-/Hook-Kopplung.
    haupt = pb._hauptordner()
    zeitplan = os.path.join(haupt, *pb._ZEITPLAN.split("/"))
    if not os.path.isfile(zeitplan):
        pytest.skip("Zeitplan im Hauptordner nicht lesbar")
    with open(zeitplan, encoding="utf-8") as fh:
        plan = _json.load(fh)
    gruppe = "system"
    ticket = plan["chats"][gruppe]["ticket"]
    cwd = pb._arbeitsdach() + "/" + str(ticket)  # Arbeitsordner-Dach (Ort-Quelle), nicht aus REPO_ROOT abgeleitet
    paare = _anleitung_wecker_paare(plan, gruppe)
    assert paare, "keine Wecker-Paare aus anleitung"
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    hook = os.path.join(_HOOKS, "popup_block.py")

    def lauf(text, takt):
        eingabe = _json.dumps({"tool_name": "CronCreate", "cwd": cwd,
                               "tool_input": {"prompt": text, "cron": takt}}, ensure_ascii=False)
        return subprocess.run([sys.executable, hook], input=eingabe.encode("utf-8"),
                              env=env, capture_output=True).returncode

    takt, text = paare[0]
    assert "·" in text
    assert lauf(text, takt) == 0
    assert lauf(text + " x", takt) == 2


def test_runde7_hook_gibt_widerspruchsmeldung_auf_stderr_aus(monkeypatch, tmp_path, capsys):
    """Runde 7. Faengt: verschluckte Widerspruchs-Meldung der Ort-Bestimmung im Waechter (`_hauptordner`,
    `_arbeitsdach`); der Rueckgabewert (Sperr-Entscheidung) bleibt. Faengt nicht: den Meldungs-Inhalt."""
    ort, anderer = tmp_path / "ort", tmp_path / "anderer"
    ort.mkdir()
    anderer.mkdir()
    monkeypatch.delenv("REPO_ROOT", raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_MAIN_ROOT", str(anderer))
    monkeypatch.delenv("MAIN_ROOT", raising=False)
    assert pb._hauptordner() == anderer.as_posix()
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "KS_MAIN_ROOT" in err
    pb._arbeitsdach()
    assert "WARNUNG" in capsys.readouterr().err
