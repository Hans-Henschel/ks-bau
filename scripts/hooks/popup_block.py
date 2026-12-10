#!/usr/bin/env python3
"""W-NEU-POPUP-BLOCK-1 - Harness-Popup-Waechter (Claude Code PreToolUse).

Macht die bisher NUR textliche Regel mechanisch: Kern-Adapter 'Keine Harness-Pop-ups'
(AGENTS.md, Abschnitt Claude Code: Task*/Cron*/ScheduleWakeup/RemoteTrigger verboten) + Disziplin-
Punkt 2 'kein Popup' (AskUserQuestion). E7.11j (Hans-Triage 2026-11-26): der Orca-fremde
ccd_session-Chip-Name ist aus dem Block-Set entfernt; sein Verbot lebt nur im Regeltext
(Verbots-Regel zu den Harness-Pop-up-Mechaniken). Die Regel stand schon geschrieben, hatte aber
als EINZIGE No-go-Regel kein hartes Schloss - die Geschwister-Hooks (mainfolder/stash)
blocken technisch, diese nicht. Folge (Befund 2026-07-24): driftet
ein Modell in langem Kontext ab, ignoriert es den Merktext und feuert doch ein Popup.
Dieser Hook blockiert es technisch -> Klaerung MUSS als Hauptchat-Text mit Empfehlung
laufen, out-of-scope-Funde als Text (nicht als Chip).

Block-Set (unbedingt - kein Kommando-Parsing noetig, der Tool-NAME genuegt):
  AskUserQuestion · Task{Create,Update} ·
  Cron{Create,Delete,List} · ScheduleWakeup · RemoteTrigger.
SYS-SPERRABRISS-01 E4 (Hans-Entscheid 2026-10-23): TaskGet/TaskList/TaskOutput/TaskStop sind
FREI - ein eigener Hintergrund-Lauf muss aufgeraeumt und ausgelesen werden koennen; das war
Fehlalarm, keine Popup-Nervquelle. taskCreate/TaskUpdate bleiben gesperrt.
Die settings.json-Matcher-Liste deckt das BLOCKSET ab; sie nennt die vier freigegebenen Namen
weiter (Matcher ist ein Oberbegriff, der Hook laesst sie durch) - die Datei ist derzeit von einem
anderen Set gesperrt und wird nachgezogen, sobald sie frei ist (Test wacht ueber die Deckung).

AUSNAHME Bericht-Chat-Wecker (SYS-WORKER-01-W11 E5, Hans-Entscheid 2026-11-15, Halt 4): CronCreate/
CronDelete/CronList werden NUR durchgelassen, wenn (1) das Hook-Feld `cwd` (oberste Ebene der Eingabe,
nicht `tool_input`) nach Aufloesung (`os.path.realpath`: Symlink/Junction und `..` aufgeloest; Fehler dabei = Sperre)
der Ordner `<Hauptordner>.worktrees/<nr>` oder ein Unterordner davon ist und `<nr>` als Zahl in
`chats.<gruppe>.ticket` von `docs/worker/zeitplan.json` steht (`null` = Chat-Ticket noch nicht
angelegt = kein Chat-Ordner), (2) der Zeitplan vollstaendig ist: der Hook prueft Pflichtfelder und Form
wie `worker_tafel.zeitplan_lesen` (Cron: fuenf Felder; `chats.system`/`chats.newsfeed` mit `ticket`, `toleranz_min`,
`erneuern`, `routinen` als Array; je Routine `routine`, `gruppe`, `befehl`, `cron`, `lang`, `seit`,
`aktiv` nur als Bool); fehlt oder verformt sich eines davon, sperrt er alle drei Cron-Werkzeuge (Kopplungs-
Test). Cron-Inhalt und Zeitzone prueft nur `zeitplan_lesen`; fuer CronCreate unschaedlich, weil das
Paar wortgleich aus dem Zeitplan stammen muss, und (3) bei CronCreate das Paar (`tool_input.cron`, `tool_input.prompt`) WORTGLEICH einem Paar
(Takt, Text) entspricht, das `scripts/worker_tafel.py anleitung --gruppe <g>` fuer diese Gruppe ausgibt:
(`<routine>.cron`, `KS-Worker:<routine> · <befehl>`) je AKTIVER Routine, dazu (`erneuern`,
`KS-Worker:tafel · <tafel> lage --gruppe <g>`) und (`erneuern`,
`KS-Worker:erneuern · <tafel> anleitung --gruppe <g> --erneuern`). Fehlt `cron` oder `cwd` -> Sperre.
`recurring` und `durable` bleiben frei (Werkzeug-Standard `recurring` = true; `durable` ist laut
Werkzeug-Schema ohne Wirkung). Der Hauptordner kommt aus
derselben Ort-Regel wie dort (`REPO_ROOT` > `wurzeln.systemorte()`, `as_posix()`); Routinen-Namen stehen nirgends
fest im Hook. Ein bloesses Praefix reicht nicht. CronDelete/CronList tragen weder Text noch Takt: dort
zaehlen Ordner und Zeitplan-Beleg. Kopplungs-Test: tests/test_popup_block.py (Paare aus `anleitung`
laufen durch den Hook; ein Zeitplan, dem Pflichtfeld oder Form fehlt, sperrt ihn).

FAIL-OPEN - identische Doktrin wie stash_block: dieser Hook laeuft
vor betroffenen Tool-Calls in allen Sets. Ein eigener Fehler (kaputtes JSON / fehlendes
Feld / Exception) darf NIE blockieren -> exit 0 - ausser im Cron-Ausnahme-Zweig: dort ist jeder
Fehler (fehlende oder zerbrochene Zeitplan-Datei, fehlendes Feld, Fehler einer Hilfsfunktion) = Sperre
(exit 2), weil Cron vorher immer gesperrt war und ein Fehler die Sperre nicht oeffnen darf. NUR ein
positiv erkannter Popup-Tool-Name -> exit 2 (block). Ein Popup ist bloss laestig, kein Datenverlust; Verfuegbarkeit
> Haerte. Effektivitaets-Nachweis der Logik: tests/test_popup_block.py.
"""
import json
import os
import posixpath
import re
import sys
from datetime import date
from pathlib import Path

# Kanonische Sperr-Liste. Aenderung hier -> Matcher in .claude/settings.json nachziehen
# (test_popup_block.py::test_settings_matcher_deckt_blockset friert die Deckung ein).
BLOCKSET = frozenset({
    "AskUserQuestion",
    "TaskCreate", "TaskUpdate",
    "CronCreate", "CronDelete", "CronList",
    "ScheduleWakeup",
    "RemoteTrigger",
})

# Wecker-Ausnahme (W11 E5): Werkzeuge, die die Ausnahme kennt; Text-Praefix und Zeitplan-Pfad.
_CRON_TOOLS = frozenset({"CronCreate", "CronDelete", "CronList"})
_ZEITPLAN = "docs/worker/zeitplan.json"
_PRAEFIX = "KS-Worker:"
_TRENNER = " · "  # Mittelpunkt, wie in worker_tafel.anleitung: KS-Worker:<routine> · <befehl>
_GRUPPEN = ("system", "newsfeed")  # wie worker_tafel.zeitplan_lesen


def _wurzeln():
    """`wurzeln` importieren (stellt `scripts` auf den Importpfad)."""
    scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import wurzeln
    return wurzeln


def _orte():
    """`wurzeln.systemorte()`; Meldungen der Ort-Bestimmung (Widerspruch, Leerwert) auf stderr, dort wo der
    Waechter seine Hinweise ausgibt. Die Sperr-Entscheidung aendert das nicht."""
    orte = _wurzeln().systemorte()
    for meldung in orte.meldungen:
        sys.stderr.write("WARNUNG · Ort: %s\n" % meldung)
    return orte


def _hauptordner():
    """EINE Ort-Quelle des Hooks (Weckertext-Platzhalter `<Hauptordner>`, Tafel-Pfad, Zeitplan-Lesung): wie
    `worker_tafel.wecker_hauptordner` ausdruecklich `REPO_ROOT` > Hauptordner aus `wurzeln.systemorte()`
    (Einstellung `KS_SYSTEM_ORT`, sonst Lage des Hauptordners), `/`-Schreibweise."""
    ausdruecklich = (os.environ.get("REPO_ROOT") or "").strip()
    if ausdruecklich:
        return Path(ausdruecklich).as_posix()
    return Path(_orte().hauptordner).as_posix()


def _arbeitsdach():
    """Arbeitsordner-Dach (Ticket-Ordner liegen darunter) aus `wurzeln.systemorte()`, `/`-Schreibweise."""
    return Path(_orte().arbeitsordner_dach).as_posix()


def _aufgeloest(pfad):
    """Pfad ueber `os.path.realpath` aufloesen (Symlink/Junction/`..`), dann als Zeichenkette mit `/`
    normalisieren. Ein Fehler hier wirft weiter -> der Cron-Zweig faengt ihn als Sperre (fail-closed)."""
    return posixpath.normpath(os.path.realpath(str(pfad)).replace("\\", "/"))


def _ordner_ticket(cwd, dach):
    """Ticket-Nummer (Text) aus `cwd` = `<dach>/<nr>[/...]` (Arbeitsordner-Dach), sonst None. `cwd` und Dach
    werden erst ueber `os.path.realpath` aufgeloest (eine Verknuepfung im Chat-Ordner auf einen fremden
    Ticket-Ordner zaehlt als der fremde Ordner) und normalisiert (`..`/`.`), damit `<chat>/../<fremd>`
    als `<fremd>` zaehlt."""
    pfad = _aufgeloest(cwd)
    wurzel = _aufgeloest(dach).rstrip("/").lower() + "/"
    if not pfad.lower().startswith(wurzel):
        return None
    nr = pfad[len(wurzel):].split("/")[0]
    return nr if nr.isascii() and nr.isdigit() else None


def _zeitplan_vollstaendig(plan):
    """Spiegel der Pflichtfelder von `worker_tafel.zeitplan_lesen` (Kopplungs-Test in
    tests/test_popup_block.py): was dort abgelehnt wird, sperrt hier. Nur Formpruefung, kein Cron-Parser."""
    if not isinstance(plan, dict) or not isinstance(plan.get("chats"), dict):
        return False
    for g in _GRUPPEN:
        eintrag = plan["chats"].get(g)
        if not isinstance(eintrag, dict) or "ticket" not in eintrag:
            return False
        ticket = eintrag["ticket"]
        if ticket is not None and (type(ticket) is not int or ticket <= 0):
            return False
    if type(plan.get("toleranz_min")) is not int or plan["toleranz_min"] < 0:
        return False
    if not isinstance(plan.get("erneuern"), str) or len(plan["erneuern"].split()) != 5:
        return False
    if not isinstance(plan.get("routinen"), list):
        return False
    namen = set()
    for r in plan["routinen"]:
        if not isinstance(r, dict):
            return False
        name = r.get("routine")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_-]+", name) or name in namen:
            return False
        namen.add(name)
        if r.get("gruppe") not in _GRUPPEN:
            return False
        if not isinstance(r.get("befehl"), str) or not r["befehl"].strip():
            return False
        if type(r.get("lang")) is not bool or type(r.get("aktiv", True)) is not bool:
            return False
        if not isinstance(r.get("seit"), str):
            return False
        try:
            date.fromisoformat(r["seit"])
        except ValueError:
            return False
        if not isinstance(r.get("cron"), str) or len(r["cron"].split()) != 5:
            return False
    return True


def _gruppe_zu_ticket(plan, nr):
    """Gruppe des Chats, dessen `ticket` die Zahl `nr` ist, sonst None (`null` = noch kein Chat-Ticket)."""
    chats = plan.get("chats")
    if not isinstance(chats, dict):
        return None
    for gruppe, eintrag in chats.items():
        ticket = eintrag.get("ticket") if isinstance(eintrag, dict) else None
        if type(ticket) is int and ticket > 0 and str(ticket) == nr:
            return gruppe
    return None


def _erlaubte_paare(plan, gruppe):
    """Erlaubte Paare (Takt, Text) der Gruppe, wie `worker_tafel.anleitung` sie ausgibt: Routine ->
    ihr `cron`; Tafel- und Erneuerungs-Wecker -> `erneuern`."""
    paare = set()
    haupt = _hauptordner()
    for r in plan["routinen"]:
        if not isinstance(r, dict) or r.get("gruppe") != gruppe or not r.get("aktiv", True):
            continue
        name, befehl, takt = r.get("routine"), r.get("befehl"), r.get("cron")
        if all(isinstance(x, str) and x for x in (name, befehl, takt)):
            paare.add((takt, _PRAEFIX + name + _TRENNER + befehl.replace("<Hauptordner>", haupt)))
    takt = plan.get("erneuern")
    if isinstance(takt, str) and takt:
        tafel = 'python "%s/scripts/worker_tafel.py"' % haupt
        paare.add((takt, "%stafel%s%s lage --gruppe %s" % (_PRAEFIX, _TRENNER, tafel, gruppe)))
        paare.add((takt, "%serneuern%s%s anleitung --gruppe %s --erneuern" % (_PRAEFIX, _TRENNER, tafel, gruppe)))
    return paare


def _cron_erlaubt(tool, data):
    """True NUR bei positivem Beleg (Ordner eines Chat-Tickets, vollstaendiger Zeitplan + bei CronCreate
    exaktes Paar aus Takt und Text). Jeder Fehler hier = False = Sperre (Cron war vorher immer gesperrt)."""
    try:
        cwd = data.get("cwd")
        if not isinstance(cwd, str) or not cwd.strip():
            return False
        haupt = _hauptordner()
        nr = _ordner_ticket(cwd, _arbeitsdach())
        if nr is None:
            return False
        with open(os.path.join(haupt, *_ZEITPLAN.split("/")), encoding="utf-8") as fh:
            plan = json.load(fh)
        gruppe = _gruppe_zu_ticket(plan, nr)
        if gruppe is None or not _zeitplan_vollstaendig(plan):
            return False
        if tool != "CronCreate":
            return True
        eingabe = data.get("tool_input")
        if not isinstance(eingabe, dict):
            return False
        takt, text = eingabe.get("cron"), eingabe.get("prompt")
        return isinstance(takt, str) and isinstance(text, str) and (takt, text) in _erlaubte_paare(plan, gruppe)
    except Exception:
        return False  # kein Beleg -> keine Ausnahme


_MSG = (
    "W-NEU-POPUP-BLOCK-1: Harness-Popup/-Chip `%s` -> BLOCKIERT.\n"
    "KS-Regel (AGENTS.md, Abschnitt Claude Code: 'Keine Harness-Pop-ups' + Disziplin-Punkt 2 'kein Popup'):\n"
    "  * Klaerung/Frage -> am Stopp als HAUPTCHAT-TEXT (Ja/Nein-Vorschlag fuer den naechsten Schritt; bei Entscheidung Optionen 2-4, Empfehlung markiert und immer auf Platz 1); ausserhalb des Stopps als Text-Zeile ohne Options-Block.\n"
    "  * Out-of-scope-Fund -> als TEXT melden (kein Chip).\n"
    "  * Hintergrund-Task anlegen/steuern, Wakeup und RemoteTrigger sind im KS-Kern\n"
    "    verboten. Eigene Laeufe darfst Du lesen und beenden (TaskGet/TaskList/TaskOutput/TaskStop).\n"
    "  * Cron (CronCreate/CronDelete/CronList) ist nur als Wecker eines Bericht-Chats erlaubt: Arbeitsordner = Ticket-Ordner\n"
    "    des Chats, Takt und Text wortgleich aus docs/worker/zeitplan.json (regel_ticket_start_auftrag_mini, Absatz\n"
    "    'Wecker der Bericht-Chats'); sonst gesperrt.\n"
)


def main():
    try:
        # Claude Code liefert UTF-8; `sys.stdin.read()` nutzt unter Windows die Konsolen-Kodierung (cp1252)
        # und macht aus dem Trenner "·" ein "Â·" -> kein Wecker-Paar passt (#2124). Bytes lesen, selbst
        # dekodieren. errors="replace": ein Dekodier-Fehler wirft nicht; ein Cron-Text mit Ersatzzeichen passt
        # zu keinem Paar (= Sperre), alle uebrigen Werkzeuge bleiben fail-open.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
        tool = data.get("tool_name") or ""
        if tool in BLOCKSET:
            if tool in _CRON_TOOLS and _cron_erlaubt(tool, data):
                return 0
            sys.stderr.write(_MSG % tool)
            return 2
        return 0
    except Exception:
        return 0  # FAIL-OPEN: niemals wegen eigenem Fehler blockieren


if __name__ == "__main__":
    sys.exit(main())
