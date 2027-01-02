#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SYS-WORKER-01 Bot-Team T2-A (#3028) — Orca-Bot-Wecker aus `docs/worker/zeitplan.json`.

Aufrufe (der Bot-Name ist immer ein Parameter, kein Name steht im Code):
  erzeugen      --bot <name> [--routine <r>]                 druckt nur die Aufrufe
  anlegen       --bot <name> [--routine <r>] [--ausfuehren]  Standard: Trockenlauf
  zeigen        --bot <name>                                 Orca gegen Zeitplan (nur lesend)
  soul-angleichen --bot <name> [--schreiben]                 Repo-Rolle -> Bot-Ordner
  precheck                       Orca ruft ihn vor jedem Termin (E2): `git fetch origin`, HEAD == origin/main
  umstellen     [--ausfuehren] [--nur <name>] [--zurueck]   Skript-Pfad der Wecker auf die Werkzeug-Kopie

Exit: 0 ok · 1 Abweichung (`zeigen`, `soul-angleichen` ohne `--schreiben`, `precheck`) · 2 Fehler.
Das Skript legt nie einen Bot an und loescht nie einen Wecker (`angleichen`: geparkt, T2-H). Aendern kann nur
`umstellen --ausfuehren`: Auftragstext und Vorpruefung; mit `--zurueck` zusaetzlich Zeitgrenze und Ein/Aus.

Abschnitt `wachen` im Zeitplan: je Eintrag ein Wecker `KS-Worker-<wache>` mit eigenem Auftrag als Prompt
und in `new` optional dem freigegebenen Modell aus dem Eintrag, sonst der dauerhaften Wahl.

Fester Chat (#5508 E2): `runs_in` `fest` + `chat_name`, nie eine Chat-ID im Zeitplan; die ID kommt je Befehl aus
`orca bot chats --bot <bot> --all --json` (nur offene Chats, genau gleicher Titel).

Schema der `orca ... --json`-Ausgaben: gelesen aus dem oeffentlichen Quelltext stablyai/orca, Zweig main,
Abruf 2026-11-29 (`automation-definition.ts`, `automation-bot-target.ts`, `bot-roster.ts`); am echten
Bestand UNGEMESSEN (M1, heute keine Automation). Ein fehlendes Feld ist in `zeigen` eine Abweichung
("nicht messbar"), nie ein stiller Treffer.
"""
import argparse
import datetime
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import modellkarte
import worker_tafel
import worker_werte
import wurzeln
from start_hilfe import flags_verborgen, verborgen_kwargs
from worker_ablage import WorkerFehler

# Eigene Prozessgruppe (Windows) bzw. Session (POSIX) fuer den Nachzug-Kindprozess;
# er soll das Precheck-Ende ueberleben (SYS-FIXDIENST-01 W1, S1).
PROZESS_GRUPPE = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
# Wert · Quelle · Folge: BAUPLAN_5072 Abschnitt Werte: Gesamtbudget 45 s gegen Orcas 60-s-Limit,
# Mindestrest 10 s fuer einen Kindstart, Erwerbs-Wartezeit G im Kind 20 s.
PRECHECK_BUDGET_S = 45
PRECHECK_REST_MIN_S = 10
PRECHECK_SPERRE_S = 20
# Zeitgrenze je lesendem git-Aufruf im Neuvergleich NACH dem Kindstart: Reserve 60 s Orca minus
# Gesamtbudget B 45 s = 15 s (BAUPLAN_5072.md Rechnerlast/Zeit; gemessen rev-parse ~0,1 s). Folge:
# haengt der Neuvergleich, endet der Elternprozess selbst (Exit 1 mit Grundzeile) vor Orcas 60 s,
# statt dass Orcas taskkill /t /f das nachziehende Kind mitten im ff trifft (S1).
PRECHECK_VERGLEICH_TIMEOUT_S = 5

def werkstatt_wurzel():
    """Werkstatt-Wurzel der Worker (docs/worker/*): `REPO_ROOT` > Hauptordner aus `wurzeln.systemorte()`;
    kein stilles Umschalten (Regel in `worker_tafel.werkstatt_wurzel`), fehlende Werkstatt bricht laut ab."""
    return worker_tafel.werkstatt_wurzel()


_REPO = werkstatt_wurzel()  # Werkstatt: docs/worker/* (Bot-Lauf ohne Git-Baum: Hauptordner)

EXIT_OK = 0
EXIT_ABWEICHUNG = 1
EXIT_FEHLER = 2

NAMENS_VORSATZ = "KS-Worker-"  # Quelle: Elternplan Beispiel 4; Folge: `zeigen` ordnet Wecker nur ueber den Namen zu.
# Wecker ausserhalb des Zeitplans: Wecker-Name -> (Routine, deren Bot ihn laut Zeitplan traegt (kein Bot-Name
# im Skript), Ticket-Nummer der Ausnahme). Quelle: Regel `regel_ticket_start_auftrag_mini`, Absaetze
# "Ausnahme Morgen-Briefing" (#5206) und "Ausnahme Neuerungen-Bericht" (#5434).
# Geprueft wird nur die Anzahl (hoechstens einer). Takt und runsIn nicht: ihr Soll steht allein im Regeltext,
# nicht im Zeitplan; eine Kopie hier waere eine zweite Quelle, die davon abdriften kann.
WECKER_AUSSER_ZEITPLAN = {"KS-Morgen-Briefing": ("newsfeed", 5206),
                          "KS-Neuerungen-Bericht": ("neuerungen", 5434)}
# Gemessene Orca-Agent-IDs mit ihrer Groessen-Grenze "hoechstens Sonnet" (E1). Quelle: einziger gemessener
# Bot-Agent ist `claude` (`orca bot list --json`, T0). Folge: jede andere ID bricht laut ab, bis M1b sie misst;
# ein Modell ausserhalb haiku/sonnet (Opus, darueber, unbekannt) bricht laut ab, ohne Ersatz.
GEMESSENE_AGENTEN = {"claude": re.compile(r"claude-(?:haiku|sonnet)-[0-9]+(?:-[0-9]+)*")}
# 525600 min (ein Jahr). Quelle: Hans' Wort 2026-11-28, Elternplan §7; Orca nahm den Wert an (P-DAEMON P2/(a)).
# Folge: ein verpasster Termin wird beim Oeffnen von Orca einmal nachgeholt; ueber Tage ungemessen (T7).
NACHHOL_MINUTEN = 525600
# "new". Quelle: Orca-Hilfe 2026-11-29. Folge: jeder Lauf ist ein neuer Chat des Bots.
RUNS_IN = "new"
# Routinen behalten Orcas Precheck-Standard (60 s); Wachen können ihr Zeitlimit
# ausdrücklich setzen (#4085: Chef-Tor 180 s, Quelle B4/Orca-Hilfe).
PROMPT_VORLAGE = ("Führe genau diesen einen Befehl unverändert in der Shell aus und tue sonst nichts: "
                  "kein GitHub-Schreiben, keine Nachricht, keine Datei außer dem, was der Befehl selbst "
                  "schreibt. Melde danach den Exit-Code und gib den letzten Block der Ausgabe, der mit "
                  "`ERGEBNIS ·` beginnt, wörtlich weiter. Wartet der Befehl im Hintergrund, melde erst nach "
                  "seinem Ende. Befehl: `%s`")
PROMPT_ABGEKOPPELT = (
    "Starte den Befehl unverändert genau einmal: `%s`. Führe danach `%s` so oft im Vordergrund aus "
    "(nie im Hintergrund), bis ein ERGEBNIS-Block erscheint; gib ihn wörtlich und vollständig "
    "mit dem Exit-Code im selben Lauf-Chat weiter. Der Start-Block 'abgekoppelt gestartet' ist "
    "noch kein Ergebnis. Bei `WARTEN ·` (Exit 3) weiter warten, nicht erneut starten. "
    "Bei Startfehler oder Ablehnung melde den Block wörtlich und starte nichts Zweites. "
    "Bei einem Fehler der Abholung melde ihn, statt endlos zu wiederholen. "
    "Kein GitHub-Schreiben, keine Nachricht nach außen, keine Datei außer dem, was der Befehl selbst schreibt.")
BOT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
RUNS_IN_WERTE = ("new", "chat", "fest")
# Zeichen, die cmd.exe beim Durchreichen an eine .cmd/.bat-Huelle veraendert.
ORCA_BIN_ENV = "KS_ORCA_BIN"  # wie herzschlag.ORCA_BIN_ENV
CMD_SONDERZEICHEN = '"%&|<>^\r\n'


def werkzeug_ort_text(main_root=None):
    """Werkzeug-Ort fuer Wecker-Befehl und Vorpruefung in `/`-Schreibweise; `main_root` ist die Vorgabe/Naht."""
    if main_root:
        return Path(main_root).as_posix()
    # Liegt die Werkzeug-Kopie am zentralen Ort, ist sie das Ziel - gleich, aus welchem Ordner der Befehl laeuft.
    hier = _HERE.parent
    try:
        kopie = None if wurzeln.ist_werkzeug_klon(hier) else _klon_ort()
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler(str(exc)) from exc
    return (kopie or worker_tafel.werkzeug_ort(hier, wecker_hauptordner())).as_posix()


def precheck_befehl(main_root=None):
    """Pflicht-Precheck des Weckers: am selben Ort wie der Wecker-Text (`werkzeug_ort_text`), zitiert."""
    wurzel = werkzeug_ort_text(main_root)
    return "python %s precheck" % shlex.quote("%s/scripts/worker_automationen.py" % wurzel)


# --------------------------------------------------------------------------- #
# Systemgrenze Orca
# --------------------------------------------------------------------------- #
def orca_lauf(argv):
    """Ein `orca <argv>`-Aufruf; Rueckgabe (returncode, stdout, stderr). Tests ersetzen diese Funktion.

    Programm: ist `KS_ORCA_BIN` gesetzt (einfacher Pfad, wie ihn `cockpit_takt_start.orca_fuer_kind`
    setzt; Systemgrenze: Windows-Aufgaben ohne Orca im PATH), wird genau dieses genommen; fehlt die
    Datei, ist das ein lauter Fehler, kein Rueckfall auf den PATH. Ohne Variable gilt `which orca`.
    Keine Stoppuhr: kein belegter Schaden durch einen haengenden Aufruf.
    """
    vorgabe = (os.environ.get(ORCA_BIN_ENV) or "").strip()
    if vorgabe:
        programm = vorgabe if Path(vorgabe).is_file() else None
        if programm is None:
            raise WorkerFehler("%s zeigt auf keine vorhandene Datei: %r" % (ORCA_BIN_ENV, vorgabe))
    else:
        programm = shutil.which("orca")
        if programm is None:
            raise WorkerFehler("`orca` nicht im PATH gefunden")
    if programm.lower().endswith((".cmd", ".bat")):
        heikel = [a for a in argv if any(z in a for z in CMD_SONDERZEICHEN)]
        if heikel:
            raise WorkerFehler("orca ist eine Batch-Huelle (%s); dieses Argument kaeme veraendert an: %r"
                               % (programm, heikel[0]))
    try:
        p = subprocess.run([programm, *argv], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, **verborgen_kwargs())
    except OSError as exc:
        raise WorkerFehler("orca nicht startbar: %s" % exc) from exc
    return p.returncode, p.stdout, p.stderr


def _orca_ok(argv, orca):
    rc, aus, fehler = orca(argv)
    if rc != 0:
        raise WorkerFehler("orca %s endete mit Exit %d: %s"
                           % (" ".join(argv[:2]), rc, (fehler or aus or "").strip()[-400:]))
    return aus


def _orca_liste(argv, schluessel, orca):
    """`result.<schluessel>` aus der RPC-Huelle; alles andere ist ein lauter Fehler."""
    aus = _orca_ok(argv, orca)
    try:
        daten = json.loads(aus)
        if daten.get("ok") is False:
            raise ValueError("ok=false: %s" % daten.get("error"))
        liste = daten["result"][schluessel]
        if not isinstance(liste, list) or not all(isinstance(e, dict) for e in liste):
            raise ValueError("result.%s ist keine Liste von Objekten" % schluessel)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise WorkerFehler("orca %s: Ausgabe nicht lesbar: %r" % (" ".join(argv[:2]), exc)) from exc
    return liste


def bots_lesen(orca):
    return _orca_liste(["bot", "list", "--json"], "bots", orca)


def wecker_lesen(orca):
    return _orca_liste(["automations", "list", "--json"], "automations", orca)


def chats_lesen(orca, bot):
    """Alle Chats des Bots; `--all` liefert auch geschlossene (`offene_chats` filtert)."""
    return _orca_liste(["bot", "chats", "--bot", bot, "--all", "--json"], "chats", orca)


class ChatFehler(WorkerFehler):
    """Der feste Chat fehlt oder ist nicht eindeutig; `zeigen` meldet das je Routine und laeuft weiter."""


def offene_chats(chats):
    return [c for c in chats if c.get("closed") is False]


def chat_aufloesen(chats, bot, name):
    """ID des einen offenen Chats mit genau diesem Titel; nie raten, nie auf `new` ausweichen."""
    treffer = [c for c in offene_chats(chats) if c.get("title") == name]
    if not treffer:
        raise ChatFehler("fester Chat fehlt: %r (Bot %s)" % (name, bot))
    if not all(c.get("id") for c in treffer):
        raise ChatFehler("fester Chat ohne id: %r (Bot %s)" % (name, bot))
    if len(treffer) > 1:
        raise ChatFehler("fester Chat doppelt: %r (Bot %s) · IDs %s"
                         % (name, bot, ", ".join(c["id"] for c in treffer)))
    return treffer[0]["id"]


def _braucht_chats(eintraege):
    return any(r.get("runs_in") == "fest" for r in eintraege)


def bot_id(bots, name):
    """ID des Bots mit genau diesem Namen; None, wenn Orca ihn nicht kennt."""
    treffer = [b for b in bots if b.get("name") == name]
    if not treffer:
        return None
    if len(treffer) > 1 or not treffer[0].get("id"):
        raise WorkerFehler("Bot %r ist in `orca bot list` nicht eindeutig oder ohne id" % name)
    return treffer[0]["id"]


# --------------------------------------------------------------------------- #
# Soll: Modell, Routinen, Aufruf
# --------------------------------------------------------------------------- #
def modell_pruefen(agent, modell):
    """Gemeinsame Groessen-Grenze fuer routing und explizite Wache-Modelle."""
    if not isinstance(modell, str) or not GEMESSENE_AGENTEN[agent].fullmatch(modell):
        raise WorkerFehler("Modell %s/%s liegt nicht in der Grenze 'hoechstens Sonnet' "
                           "(Opus, groesser oder unbekannt); kein Ersatzmodell" % (agent, modell))


def modell_waehlen(routing=None, *, wahl_info=None):
    """Eine dauerhafte Worker-Wahl; `routing` ist die Kandidaten-Naht fuer Tests."""
    from eskalation import waehle
    from model_registry import startname
    try:
        karte = modellkarte.kategorie_quelle()
        ausgeschlossen = [(cli, model) for cli, model in karte
                           if cli in GEMESSENE_AGENTEN
                           and not GEMESSENE_AGENTEN[cli].fullmatch(startname(
                               modellkarte.agent_alias(model) if cli == "claude" else model))]
        kw = {}
        if routing is not None:
            paare = list(routing())
            kw["kandidaten_fn"] = lambda: [dict(cli=c, model=m) for c, m in paare]
        wahl = waehle("worker", dauerhaft=True, erlaubte_programme=tuple(GEMESSENE_AGENTEN),
                      ausgeschlossene_modelle=ausgeschlossen, **kw)
    except Exception as exc:  # Karten-/Registry-Systemgrenze: laut, kein Ersatz
        raise WorkerFehler("Bot-Wecker-Wahl fehlgeschlagen: %s" % exc) from exc
    if wahl.model is None:
        raise WorkerFehler("Kein Bot-Wecker-Modell: %s" % wahl.grund)
    if wahl.cli not in GEMESSENE_AGENTEN:
        raise WorkerFehler("Nicht gemessene Orca-Agent-ID: %s" % wahl.cli)
    modell_pruefen(wahl.cli, wahl.startname)
    if wahl_info is not None:
        wahl_info["wahl_grund"] = wahl.grund
    return wahl.cli, wahl.startname


def _fester_grund(agent, modell, zweck):
    from gegencheck import konto
    return modellkarte.wahl_grund("worker", agent, modell,
                                  "Vorgabe" if agent == "bot" else konto(modell, cli=agent), None,
                                  freigabe=zweck, platz=1, gesamt=1, ausgeschlossen=())


def plan_lesen(pfad=None):
    plan = worker_tafel.zeitplan_lesen(pfad or worker_tafel.zeitplan_pfad())  # prueft Schema und Cron (cronsim)
    if not isinstance(plan.get("zeitzone"), str) or not plan["zeitzone"]:
        raise WorkerFehler("Zeitplan · zeitzone fehlt (Wecker brauchen --timezone)")
    for r in plan["routinen"]:
        if "bot" in r and (not isinstance(r["bot"], str) or not BOT_NAME.fullmatch(r["bot"])):
            raise WorkerFehler("Zeitplan · %s · bot ungueltig: %r" % (r["routine"], r["bot"]))
    wachen = plan.get("wachen", [])
    if not isinstance(wachen, list):
        raise WorkerFehler("Zeitplan · wachen muss eine Liste sein")
    namen = {r["routine"] for r in plan["routinen"]}
    pflicht = {"wache", "bot", "cron", "auftrag"}
    jetzt = worker_tafel.lokale_zeit(None, plan["zeitzone"])
    for w in wachen:
        if not isinstance(w, dict) or not pflicht <= w.keys() or w.keys() - (
                pflicht | {"modell", "aktiv", "runs_in", "chat_name", "precheck", "precheck_timeout_s"}):
            raise WorkerFehler("Zeitplan · wachen: Objekt mit wache, bot, cron, auftrag "
                               "und optional aktiv erwartet")
        if not isinstance(w["wache"], str) or not re.fullmatch(r"[a-z0-9_-]+", w["wache"]):
            raise WorkerFehler("Zeitplan · wache ungueltig: %r" % w["wache"])
        if w["wache"] in namen:
            raise WorkerFehler("Zeitplan · Wache-/Routine-Name doppelt: %s" % w["wache"])
        namen.add(w["wache"])
        if not isinstance(w["bot"], str) or not BOT_NAME.fullmatch(w["bot"]):
            raise WorkerFehler("Zeitplan · %s · bot ungueltig: %r" % (w["wache"], w["bot"]))
        if not isinstance(w["cron"], str):
            raise WorkerFehler("Zeitplan · %s · Cron muss Text sein" % w["wache"])
        worker_tafel.soll_zeit(w["cron"], jetzt, w["wache"])
        if (w.get("runs_in", RUNS_IN) == "new" and "modell" in w and (
                not isinstance(w["modell"], str) or not any(
                    muster.fullmatch(w["modell"]) for muster in GEMESSENE_AGENTEN.values()))):
            raise WorkerFehler("Zeitplan · %s · modell liegt nicht in der Grenze 'hoechstens Sonnet'"
                               % w["wache"])
        if not isinstance(w["auftrag"], str) or not w["auftrag"].strip():
            raise WorkerFehler("Zeitplan · %s · auftrag fehlt" % w["wache"])
        if "precheck" in w and w["precheck"] != "chef-tor":
            raise WorkerFehler("Zeitplan · precheck muss chef-tor sein")
        if "precheck_timeout_s" in w and (type(w["precheck_timeout_s"]) is not int or w["precheck_timeout_s"] <= 0):
            raise WorkerFehler("Zeitplan · precheck_timeout_s muss eine positive ganze Zahl sein")
        if type(w.get("aktiv", True)) is not bool:
            raise WorkerFehler("Zeitplan · %s · aktiv muss bool sein" % w["wache"])
    _feste_chats_pruefen([*plan["routinen"], *wachen])
    return plan


def _feste_chats_pruefen(eintraege):
    """`runs_in` bei Routinen und Wachen; `fest` braucht `chat_name`, je Bot nur einmal."""
    vergeben = set()
    for r in eintraege:
        name = wecker_name(r)
        if "runs_in" in r and r["runs_in"] not in RUNS_IN_WERTE:
            raise WorkerFehler("Zeitplan · %s · runs_in muss %s sein" % (name, ", ".join(RUNS_IN_WERTE)))
        if r.get("runs_in") != "fest":
            if "chat_name" in r:
                raise WorkerFehler("Zeitplan · %s · chat_name gilt nur mit runs_in fest" % name)
            continue
        chat_name = r.get("chat_name")
        if not isinstance(chat_name, str) or not chat_name.strip():
            raise WorkerFehler("Zeitplan · %s · runs_in fest braucht chat_name" % name)
        if "bot" in r:
            if (r["bot"], chat_name) in vergeben:
                raise WorkerFehler("Zeitplan · %s · chat_name %r beim Bot %s doppelt"
                                   % (name, chat_name, r["bot"]))
            vergeben.add((r["bot"], chat_name))


def routinen_des_bots(plan, bot):
    """Routinen und Wachen des Bots; Wachen bleiben ausserhalb der Tafel-Routinen."""
    eigene = [r for r in [*plan["routinen"], *plan.get("wachen", [])] if r.get("bot") == bot]
    if not eigene:
        raise WorkerFehler("Zeitplan: keine Routine traegt bot=%r (ohne Feld `bot`: %s)"
                           % (bot, ", ".join(ohne_bot(plan)) or "keine"))
    return eigene


def ohne_bot(plan):
    return [r["routine"] for r in plan["routinen"] if "bot" not in r]


def wecker_name(eintrag):
    return eintrag["wache"] if "wache" in eintrag else eintrag["routine"]


def auswahl(plan, bot, routine=None):
    """(gewaehlte, inaktiv uebersprungene). Eine inaktive Routine nur mit ausdruecklichem --routine (E3)."""
    eigene = routinen_des_bots(plan, bot)
    if routine is not None:
        gewaehlt = [r for r in eigene if wecker_name(r) == routine]
        if not gewaehlt:
            raise WorkerFehler("Routine %r gehoert laut Zeitplan nicht zum Bot %r" % (routine, bot))
        return gewaehlt, []
    return ([r for r in eigene if r.get("aktiv", True)],
            [wecker_name(r) for r in eigene if not r.get("aktiv", True)])


def wecker_hauptordner():
    """Hauptordner fuer den Wecker-Text, gleiche Regel wie `werkstatt_wurzel`: ausdruecklich `REPO_ROOT` >
    Hauptordner aus `wurzeln.systemorte()`; ohne bestimmbaren Ort laut abbrechen (kein stiller Rueckfall)."""
    ausdruecklich = (os.environ.get("REPO_ROOT") or "").strip()
    return Path(ausdruecklich).as_posix() if ausdruecklich else hauptordner_text(
        lambda z: print(z, file=sys.stderr))  # Meldungen der Ort-Bestimmung auf stderr, nie in die Befehlsausgabe


def soll_wecker(plan, r, agent, modell, main_root=None, *, chats=None, chat_fehler=None,
                wahl_grund=None):
    """`chats` (Liste aus `chats_lesen`) ist bei `runs_in` `fest` Pflicht.
    Ein Chat-Fehler bricht ab; nur mit Liste `chat_fehler` (`zeigen`) wird er dort gesammelt und
    das Soll ohne `chat_id` gebaut, damit die uebrigen Pruefungen laufen."""
    from absender_marke import mit_absender_marke
    bestand = ()
    runs_in = r.get("runs_in", RUNS_IN)
    if runs_in in ("chat", "fest"):
        wahl_grund = _fester_grund("bot", "Vorgabe", "Modell des Bots")
    elif "wache" in r and "modell" in r:
        modell = r["modell"]
        # Die Wache nennt nur das Modell; seine gemessene Namensform benennt
        # den Agenten eindeutig, ohne allgemeine Wahl oder Registry-Aufruf.
        agenten = [a for a, muster in GEMESSENE_AGENTEN.items() if muster.fullmatch(modell)]
        if len(agenten) != 1:
            raise WorkerFehler("Wache %s: keine eindeutige gemessene Agent-ID fuer %s" % (wecker_name(r), modell))
        agent = agenten[0]
        modell_pruefen(agent, modell)
        try:
            urteil = modellkarte.darf_starten("worker", agent, modell)
        except (modellkarte.ModellkarteError, OSError, UnicodeError) as exc:
            raise WorkerFehler(f"Modellkarte unlesbar: {exc}") from exc
        if not urteil.erlaubt:
            raise WorkerFehler(urteil.meldung)
        wahl_grund = _fester_grund(agent, modell, "fester Wunsch, Freigabe routing")
    elif wahl_grund is None:
        wahl_grund = _fester_grund(agent, modell, "Freigabe routing")
    if "wache" in r:
        # Derselbe Pfadtausch wie `umstellen`; der unveraenderte Auftrag bleibt fuer `vergleichen` gueltig.
        prompt = _pfad_tauschen(r["auftrag"], wecker_hauptordner(), werkzeug_ort_text(main_root))
        bestand = (r["auftrag"], mit_absender_marke(r["auftrag"]))
    else:
        # Zeitplan traegt den Platzhalter; in Wecker-Befehlen steht er fuer den Werkzeug-Ort.
        befehl = r["befehl"].replace(HAUPTORDNER_PLATZHALTER, werkzeug_ort_text())
        prompt = PROMPT_VORLAGE % befehl
        if "--abgekoppelt" in befehl.split():
            # Gleicher Starter-Pfad wie im Zeitplan, ohne Start-Schalter; keine neue Shell/kein Fenster.
            ende = befehl.rindex("worker_start.py") + len("worker_start.py")
            ende += 1 if befehl[ende:ende + 1] == '"' else 0  # schliessendes Anfuehrungszeichen gehoert zum Starter
            prompt = PROMPT_ABGEKOPPELT % (befehl, befehl[:ende] + " warten " + r["routine"])
    precheck = precheck_befehl(main_root)
    if "wache" in r and r.get("precheck") == "chef-tor":
        wurzel = werkzeug_ort_text(main_root)
        precheck ="python %s precheck" % shlex.quote("%s/scripts/chef_lage.py" % wurzel)
    chat_name = chat_id = None
    if runs_in == "fest":
        chat_name = r["chat_name"]
        try:
            chat_id = chat_aufloesen(chats, r["bot"], chat_name)
        except ChatFehler as exc:
            if chat_fehler is None:
                raise
            chat_fehler.append(exc)
    if runs_in in ("chat", "fest"):
        # Orca-Vertrag E5a: der feste Chat traegt Agent und Modell des Bots.
        agent = modell = None
    return {"chat_name": chat_name, "chat_id": chat_id, "name": NAMENS_VORSATZ + wecker_name(r), "cron": r["cron"], "zeitzone": plan["zeitzone"],
            "bot": r["bot"], "agent": agent, "modell": modell, "prompt": mit_absender_marke(prompt),
            "prompt_bestand": bestand, "wahl_grund": wahl_grund,
            "runs_in": runs_in, "precheck_timeout_s": r.get("precheck_timeout_s"),
            "precheck": precheck, "nachhol": NACHHOL_MINUTEN}


def create_argv(soll):
    """Argumente nach `orca`; immer ausgeschaltet (E11: kein Doppellauf bis T6)."""
    argv = ["automations", "create", "--name", soll["name"], "--bot", soll["bot"],
            "--trigger", soll["cron"], "--timezone", soll["zeitzone"],
            "--runs-in", "chat:%s" % soll["chat_id"] if soll["runs_in"] == "fest" else soll["runs_in"],
            "--missed-run-grace-minutes", str(soll["nachhol"]), "--precheck", soll["precheck"],
            "--disabled", "--prompt", soll["prompt"], "--json"]
    if soll["runs_in"] == "new":
        argv.extend(["--agent", soll["agent"], "--model", soll["modell"]])
    if soll["precheck_timeout_s"] is not None:
        argv.extend(["--precheck-timeout", str(soll["precheck_timeout_s"])])
    return argv


def befehlstext(argv):
    return shlex.join(["orca", *argv])  # Anfuehrung fuer Git Bash


# --------------------------------------------------------------------------- #
# Befehle
# --------------------------------------------------------------------------- #
def _braucht_modellwahl(eintraege):
    """Nur eine Wache mit eigenem Modell umgeht die allgemeine Wahl."""
    return any(r.get("runs_in", RUNS_IN) == "new"
               and not ("wache" in r and "modell" in r) for r in eintraege)


def erzeugen(plan, bot, routine=None, *, orca=orca_lauf, routing=None, ausgabe=print):
    """Orca wird nur gelesen (Chat-Liste), wenn eine gewaehlte Routine einen festen Chat nutzt."""
    gewaehlt, inaktiv = auswahl(plan, bot, routine)
    wahl_info = {"wahl_grund": None}
    agent = modell = None
    if _braucht_modellwahl(gewaehlt):
        agent, modell = modell_waehlen(routing, wahl_info=wahl_info)
    chats = chats_lesen(orca, bot) if _braucht_chats(gewaehlt) else None
    soll_liste = [soll_wecker(plan, r, agent, modell, chats=chats,
                              wahl_grund=wahl_info["wahl_grund"]) for r in gewaehlt]
    for soll in soll_liste:
        ausgabe("# " + soll["wahl_grund"])
        ausgabe(befehlstext(create_argv(soll)))
    for name in inaktiv:
        ausgabe("# übersprungen (aktiv: false): %s — nur mit --routine %s" % (name, name))
    return EXIT_OK


def anlegen(plan, bot, routine=None, *, ausfuehren=False, orca=orca_lauf, routing=None, ausgabe=print):
    """Alle Vorbedingungen fuer alle gewaehlten Routinen VOR dem ersten Anlegen (auch im Trockenlauf)."""
    gewaehlt, inaktiv = auswahl(plan, bot, routine)
    wahl_info = {"wahl_grund": None}
    agent = modell = None
    if _braucht_modellwahl(gewaehlt):
        agent, modell = modell_waehlen(routing, wahl_info=wahl_info)
    if bot_id(bots_lesen(orca), bot) is None:
        raise WorkerFehler("Bot %r kennt `orca bot list` nicht; dieses Skript legt keinen Bot an" % bot)
    chats = chats_lesen(orca, bot) if _braucht_chats(gewaehlt) else None
    soll_liste = [soll_wecker(plan, r, agent, modell, chats=chats,
                              wahl_grund=wahl_info["wahl_grund"]) for r in gewaehlt]
    vorhanden = {w.get("name") for w in wecker_lesen(orca)}
    doppelt = [s["name"] for s in soll_liste if s["name"] in vorhanden]
    if doppelt:
        raise WorkerFehler("Wecker existiert schon: %s (nichts angelegt)" % ", ".join(doppelt))
    angelegt = []
    for soll in soll_liste:
        ausgabe(soll["wahl_grund"])
        argv = create_argv(soll)
        if not ausfuehren:
            ausgabe("[trocken] " + befehlstext(argv))
            continue
        try:
            _orca_ok(argv, orca)
        except WorkerFehler as exc:
            raise WorkerFehler("%s · %s (in diesem Lauf vorher angelegt: %s)"
                               % (soll["name"], exc, ", ".join(angelegt) or "keiner")) from exc
        angelegt.append(soll["name"])
        ausgabe("angelegt (ausgeschaltet) · %s" % soll["name"])
    for name in inaktiv:
        ausgabe("übersprungen (aktiv: false): %s — nur mit --routine %s" % (name, name))
    if not ausfuehren:
        ausgabe("Trockenlauf: nichts angelegt; ausführen mit --ausfuehren.")
    return EXIT_OK


def _feld(wecker, *pfad):
    wert = wecker
    for teil in pfad:
        if not isinstance(wert, dict) or teil not in wert:
            return False, None
        wert = wert[teil]
    return True, wert


def _alte_absender_marke(soll, wecker):
    """Nur fehlende neue Marke ist Bestand, nicht Drift; sonst bytegenau vergleichen."""
    from absender_marke import hat_absender_marke, ohne_absender_marke
    da, ist = _feld(wecker, "prompt")
    return (da and isinstance(ist, str) and hat_absender_marke(soll["prompt"])
            and not hat_absender_marke(ist) and ist == ohne_absender_marke(soll["prompt"]))


NICHT_UMGESTELLT = "noch nicht umgestellt"


def _zeigt_auf_hauptordner(ist, soll):
    """Unterscheidet sich `ist` vom Soll nur darin, dass der Skript-Pfad noch im Hauptordner liegt?"""
    if not isinstance(ist, str) or not isinstance(soll, str):
        return False
    return _pfad_tauschen(ist, wecker_hauptordner(), werkzeug_ort_text()) == soll


def vergleichen(soll, wecker, soll_bot_id, chats=None):
    """Liste der Unterschiede eines vorhandenen Weckers gegen sein Soll.
    Bei `fest` wird der Chat ueber seinen Namen verglichen (`chats` ist dann Pflicht).
    Bei `chat` (Home-Chat) ist jede `bot.chat.sessionId` ein Unterschied."""
    pruefungen = (
        ("Name", soll["name"], ("name",)),
        ("Cron", soll["cron"], ("rrule",)),
        ("Zeitzone", soll["zeitzone"], ("timezone",)),
        ("Bot", soll_bot_id, ("bot", "botId")),
        ("Läuft in", "chat" if soll["runs_in"] == "fest" else soll["runs_in"], ("bot", "runsIn")),
        ("Prompt", soll["prompt"], ("prompt",)),
        ("Precheck", soll["precheck"], ("precheck", "command")),
        ("Nachholfrist", soll["nachhol"], ("missedRunGraceMinutes",)),
    )
    if soll["runs_in"] == "new":
        pruefungen += (
            ("Agent", soll["agent"], ("bot", "agentSetup", "agent")),
            ("Modell (Drift gegen Soll)", soll["modell"], ("bot", "agentSetup", "launch", "model")),
        )
    if soll["precheck_timeout_s"] is not None:
        pruefungen += (("Precheck-Zeitlimit", soll["precheck_timeout_s"], ("precheck", "timeoutSeconds")),)
    unterschiede = []
    for titel, erwartet, pfad in pruefungen:
        da, ist = _feld(wecker, *pfad)
        if not da:
            unterschiede.append("%s: nicht messbar, Feld `%s` fehlt in der Orca-Ausgabe" % (titel, ".".join(pfad)))
        elif ist != erwartet:
            if titel == "Prompt" and (_alte_absender_marke(soll, wecker) or ist in soll["prompt_bestand"]):
                continue     # Wache vor dem Umstellen: der Auftrag wie im Zeitplan ist kein Unterschied
            if titel in ("Prompt", "Precheck") and _zeigt_auf_hauptordner(ist, erwartet):
                unterschiede.append("%s: %s (zeigt noch auf den Hauptordner)" % (titel, NICHT_UMGESTELLT))
                continue
            unterschiede.append("%s: Orca %r · soll %r" % (titel, ist, erwartet))
    # Ohne aufgeloeste `chat_id` ist der Chat-Fehler schon gemeldet; kein zweiter Befund dazu.
    if soll["runs_in"] == "fest" and soll["chat_id"] and _feld(wecker, "bot", "runsIn") == (True, "chat"):
        da, sitzung = _feld(wecker, "bot", "chat", "sessionId")
        namen = [c.get("title") for c in offene_chats(chats) if c.get("id") == sitzung] if da else []
        if not da:
            unterschiede.append("Chat: nicht messbar, Feld `bot.chat.sessionId` fehlt in der Orca-Ausgabe")
        elif not namen:
            unterschiede.append("Chat: Orca %r ist kein offener Chat · soll %r" % (sitzung, soll["chat_name"]))
        elif namen[0] != soll["chat_name"]:
            unterschiede.append("Chat: Orca %r · soll %r" % (namen[0], soll["chat_name"]))
    # Home-Chat: Orca liefert dann kein Feld `bot.chat` (gemessen 2026-12-28); eine Sitzung dort ist ein anderer Chat.
    if soll["runs_in"] == "chat" and _feld(wecker, "bot", "runsIn") == (True, "chat"):
        da, sitzung = _feld(wecker, "bot", "chat", "sessionId")
        if da:
            titel = _feld(wecker, "bot", "chat", "title")[1]
            unterschiede.append("Chat: Orca %r (ID %r) · soll Home-Chat" % (titel, sitzung))
    return unterschiede


def _zustand(wecker):
    return {True: "eingeschaltet", False: "ausgeschaltet"}.get(wecker.get("enabled"), "Ein/Aus unbekannt")


def zeigen(plan, bot, *, orca=orca_lauf, routing=None, ausgabe=print):
    """Soll-Ist je Routine des Bots. Nicht angelegt und `aktiv: false` sind keine Abweichung;
    Ein/Aus ist bis T6 nur Info."""
    eigene = routinen_des_bots(plan, bot)
    wahl_info = {"wahl_grund": None}
    agent = modell = None
    if _braucht_modellwahl(eigene):
        agent, modell = modell_waehlen(routing, wahl_info=wahl_info)
    kennung = bot_id(bots_lesen(orca), bot)
    wecker = wecker_lesen(orca)
    abweichungen = 0
    if kennung is None:
        ausgabe("Info · Bot %r ist in `orca bot list` noch nicht angelegt" % bot)
    chats = None
    if _braucht_chats(eigene):
        chats = chats_lesen(orca, bot) if kennung is not None else []  # ohne Bot gibt es keinen Chat
    for r in eigene:
        name = wecker_name(r)
        treffer = [w for w in wecker if w.get("name") == NAMENS_VORSATZ + name]
        chat_fehler = []
        try:
            soll = soll_wecker(plan, r, agent, modell, chats=chats, chat_fehler=chat_fehler,
                               wahl_grund=wahl_info["wahl_grund"])
        except WorkerFehler as exc:
            # Ein unzulaessiges Modell verdeckt keine anderen Eintraege.
            aktiv = r.get("aktiv", True)
            abweichungen += 1 if aktiv else 0
            ausgabe("%s · %s · %s" % (name, "ABWEICHUNG" if aktiv else "Info", exc))
            if not aktiv:
                ausgabe("%s · nicht geplant (aktiv: false)" % name)
                for w in treffer:
                    ausgabe("%s · Info · Wecker vorhanden, %s" % (name, _zustand(w)))
            continue
        ausgabe("%s · %s" % (name, soll["wahl_grund"]))
        if kennung is None:
            chat_fehler = []  # ohne Bot gibt es noch keinen Chat: nur "geplant"
        for exc in chat_fehler:
            aktiv = r.get("aktiv", True)
            abweichungen += 1 if aktiv else 0
            ausgabe("%s · %s · %s" % (name, "ABWEICHUNG" if aktiv else "Info", exc))
        if not r.get("aktiv", True):
            ausgabe("%s · nicht geplant (aktiv: false)" % name)
            for w in treffer:
                ausgabe("%s · Info · Wecker vorhanden, %s" % (name, _zustand(w)))
                if _alte_absender_marke(soll, w):
                    ausgabe("%s · Info · bestehender Wecker ohne Absender-Marke (bleibt unverändert)" % name)
                for u in vergleichen(soll, w, kennung, chats):
                    ausgabe("%s · Info · %s" % (name, u))
            continue
        if not treffer:
            ausgabe("%s · fehlt (geplant)" % name)
            if chat_fehler:  # `anlegen` braeche ab, darum kein Aufruf zum Kopieren
                ausgabe(f"⚠ WECKER FEHLT · {name} · anlegen erst, wenn der feste Chat stimmt")
            else:
                ausgabe(f"⚠ WECKER FEHLT · {name} · anlegen: python scripts/worker_automationen.py "
                        f"anlegen --bot {bot} --routine {name} --ausfuehren")
            continue
        if len(treffer) > 1:
            abweichungen += 1
            ausgabe("%s · ABWEICHUNG · %d Wecker mit dem Namen %s" % (name, len(treffer), soll["name"]))
        for w in treffer:
            if _alte_absender_marke(soll, w):
                ausgabe("%s · Info · bestehender Wecker ohne Absender-Marke (bleibt unverändert)" % name)
            unterschiede = vergleichen(soll, w, kennung, chats)
            abweichungen += len(unterschiede)
            for u in unterschiede:
                art = "NICHT UMGESTELLT" if NICHT_UMGESTELLT in u else "ABWEICHUNG"
                ausgabe("%s · %s · %s" % (name, art, u))
            if not unterschiede:
                ausgabe("%s · %s" % (name, "übrige Prüfungen stimmen überein" if chat_fehler
                                     else "stimmt überein"))
            ausgabe("%s · Info · %s" % (name, _zustand(w)))
    erwartet = {NAMENS_VORSATZ + wecker_name(r) for r in eigene}
    erlaubte = {}  # Name -> Anzahl: Ausnahme- und eigene Bot-Wecker, je Name hoechstens einer
    for w in wecker:
        da, ziel = _feld(w, "bot", "botId")
        if kennung is not None and da and ziel == kennung and w.get("name") not in erwartet:
            routine, ticket = WECKER_AUSSER_ZEITPLAN.get(w.get("name"), (None, None))
            if routine in {wecker_name(r) for r in eigene}:
                erlaubte[w["name"]] = erlaubte.get(w["name"], 0) + 1
                ausgabe(f"{w['name']} · Info · außerhalb des Zeitplans laut Regel (#{ticket}) · {_zustand(w)}")
                continue
            # Eigener Wecker des Bots (#5508 E2): Name "Bot · <Botname> · <Zweck>" erlaubt, einmal nur Info.
            if str(w.get("name")).startswith("Bot · %s · " % bot):
                erlaubte[w["name"]] = erlaubte.get(w["name"], 0) + 1
                ausgabe(f"{w['name']} · Info · eigener Bot-Wecker · {_zustand(w)}")
                continue
            abweichungen += 1
            ausgabe("ABWEICHUNG · Wecker %r am Bot %s steht nicht im Zeitplan" % (w.get("name"), bot))
    for name, anzahl in erlaubte.items():
        if anzahl > 1:
            abweichungen += 1
            ausgabe(f"{name} · ABWEICHUNG · {anzahl} Wecker mit dem Namen {name}")
    aktive_ohne_bot = [r["routine"] for r in plan["routinen"]
                       if r.get("aktiv", True) and not r.get("bot")]
    if aktive_ohne_bot:
        ausgabe("⚠ aktiv ohne bot (kein Bot-Wecker erzeugbar): %s" % ", ".join(aktive_ohne_bot))
    routine_in_new = False
    for r in eigene:
        if r.get("runs_in", RUNS_IN) == "new":
            if "wache" in r:
                if "modell" in r:
                    ausgabe("%s · Modell laut Zeitplan: %s" % (r["wache"], r["modell"]))
            else:
                routine_in_new = True
            continue
        # Chat-Wecker: Orca liefert kein Modell-Feld (gemessen 2026-12-28), darum weder Pruefung noch Abweichung.
        ausgabe("%s · Modell nicht geprüft: es gilt das Modell des Bots" % wecker_name(r))
    routing_text = "Modell der Routinen laut routing: %s/%s · " % (agent, modell) if routine_in_new else ""
    ausgabe("%sAbweichungen: %d" % (routing_text, abweichungen))
    return EXIT_ABWEICHUNG if abweichungen else EXIT_OK


# Platzhalter fuer den Hauptordner in den Rollen-Dateien (Etappe 2.5, W-KSBAU-2). Die Kopie im Bot-Ordner traegt
# den aufgeloesten absoluten Pfad (Hans-Entscheid #2678: Bots lesen aus dem Hauptordner, nie aus dem Orca-Projektpfad).
HAUPTORDNER_PLATZHALTER = "<Hauptordner>"


def hauptordner_text(ausgabe=print):
    """Hauptordner aus `wurzeln.systemorte()` (Vorwaerts-Schraegstriche); ohne bestimmbaren Ort laut abbrechen.
    Meldungen der Ort-Bestimmung (Widerspruch, Leerwert) gehen als Warnung an `ausgabe`."""
    try:
        orte = wurzeln.systemorte()
        haupt = orte.hauptordner
        for meldung in orte.meldungen:
            ausgabe("WARNUNG · Hauptordner: %s" % meldung)
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler("Hauptordner nicht bestimmbar: %s" % exc) from exc
    if not haupt or not str(haupt).strip():
        raise WorkerFehler("Hauptordner nicht bestimmbar (leer)")
    return Path(haupt).as_posix()


def soul_angleichen(bot, *, schreiben=False, repo=None, bots_dir=None, jetzt=None, ausgabe=print):
    """Rollen-Kopie NUR Repo -> Bot-Ordner (Regel "Rollen-Quelle"); vorher Sicherung unter `_runtime/`."""
    if not BOT_NAME.fullmatch(bot):
        raise WorkerFehler("Bot-Name ungültig: %r" % bot)
    repo = Path(repo) if repo else worker_tafel.werkstatt_pruefen(_REPO)
    text_root = Path(worker_werte.text_wurzel(repo))
    if schreiben and worker_werte.text_ort() == 'werkzeug':
        from worker_start import _ist_ticket_ordner
        if _ist_ticket_ordner(text_root):
            raise WorkerFehler("Text-Ort ist ein Ticket-Ordner (%s); nichts geschrieben" % text_root)
    quelle = text_root / "docs" / "worker" / "bots" / ("%s.SOUL.md" % bot)
    ordner = Path(bots_dir or Path.home() / ".orca" / "bots") / bot
    ziel = ordner / "SOUL.md"
    if not quelle.is_file():
        raise WorkerFehler("Rollen-Quelle fehlt: %s" % quelle)
    if not ordner.is_dir():
        raise WorkerFehler("Bot-Ordner fehlt: %s (Bot-Karte noch nicht angenommen?)" % ordner)
    roh = worker_werte.einsetzen(quelle.read_bytes().decode('utf-8'), quelle).encode('utf-8')
    # Nur wenn die Rolle den Platzhalter traegt, wird der Hauptordner bestimmt (sonst bricht ein unbestimmbarer Ort grundlos ab).
    haupt = hauptordner_text(ausgabe) if HAUPTORDNER_PLATZHALTER.encode("utf-8") in roh else ""
    # Wie read_text zuvor: Vergleich mit universellen Zeilenenden, Schreiben bytegetreu.
    neu = roh.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n').replace(HAUPTORDNER_PLATZHALTER, haupt)
    alt = ziel.read_text(encoding="utf-8") if ziel.is_file() else None
    if alt == neu:
        ausgabe("gleich · %s" % ziel)
        return EXIT_OK
    for zeile in difflib.unified_diff((alt or "").splitlines(), neu.splitlines(),
                                      str(ziel) if alt is not None else "(fehlt)", str(quelle), lineterm=""):
        ausgabe(zeile)
    if not schreiben:
        ausgabe("verschieden · nichts geschrieben; kopieren mit --schreiben")
        return EXIT_ABWEICHUNG
    if alt is not None:
        stempel = (jetzt or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S-%f")
        sicherung = repo / "_runtime" / "soul_sicherung" / ("%s.SOUL.%s.md" % (bot, stempel))
        sicherung.parent.mkdir(parents=True, exist_ok=True)
        with open(sicherung, "xb") as fh:  # nie eine fruehere Sicherung ueberschreiben
            fh.write(ziel.read_bytes())
        ausgabe("Sicherung · %s" % sicherung)
    ziel.write_bytes(roh.replace(HAUPTORDNER_PLATZHALTER.encode("utf-8"), haupt.encode("utf-8")))
    ausgabe("geschrieben · %s" % ziel)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Wecker umstellen: Skript-Pfad des Hauptordners -> Werkzeug-Kopie (#5849 E3)
# --------------------------------------------------------------------------- #
# Quelle: Plan #5849 E3 Reihenfolge und Abschnitt SCOPE-AENDERUNG. Folge: diese Wecker wechseln nur mit --nur.
NUR_EINZELN = {NAMENS_VORSATZ + "orte-raeumen": "der loeschende Wecker wechselt einzeln",
               NAMENS_VORSATZ + "newsfeed": "vom Bauherrn ausgeschaltet, Umstellen verworfen"}
# Unterordner der lokalen Ablage (`ablage_zustand`, Test-Naht KS_ABLAGE_ORDNER). Folge: je Wecker-ID eine Datei
# mit dem Stand vor der ersten Aenderung; sie wird nie ueberschrieben und nie vom Skript geloescht. Nach einem
# erfolgreichen `--zurueck` ist sie verbraucht und wird zu `<id>.verbraucht-<Zeitstempel>.json` umbenannt.
SICHERUNG_ORDNER = "wecker-umstellen"
# Muessen nach dem Aendern gleich sein (Plan #5849 E3: Zeit, Modell, Ein/Aus, Zeitgrenze).
GLEICH_FELDER = (("name",), ("rrule",), ("timezone",), ("enabled",), ("missedRunGraceMinutes",), ("agentId",),
                 ("bot", "botId"), ("bot", "runsIn"), ("bot", "agentSetup"), ("precheck", "timeoutSeconds"))


def _klon_ziel():
    """(Werkzeug-Kopie, laeuft dieses Skript aus ihr). Von anderswo liegt sie im Fremd-Ordner (`KLON_PAAR`)
    oder nach dem Umbenennen am neuen Ort (`wurzeln.code_grundkopie`)."""
    hier = _HERE.parent
    if wurzeln.ist_werkzeug_klon(hier):
        wurzeln.loesch_schutz(hier)     # ohne KS_SYSTEM_ORT gaelte die Kopie als Hauptordner: nichts gefunden
        return hier, True
    ziel = _klon_ort()
    if ziel is None:
        raise WorkerFehler("Werkzeug-Kopie nicht gefunden: %s" % _klon_pfad().as_posix())
    return ziel, False


def _klon_pfad():
    return Path(wurzeln.code_grundkopie(str(worker_tafel.systemorte_gemeldet().fremd_ordner)))


def _klon_ort():
    """Die Werkzeug-Kopie am zentral bestimmten Ort oder None."""
    ziel = _klon_pfad()
    if (ziel / "scripts" / "worker_automationen.py").is_file() and wurzeln.ist_werkzeug_klon(ziel):
        return ziel
    return None


def _pfad_muster(ordner):
    """Regex fuer `ordner` mit beiden Trennern; davor darf kein Pfadzeichen stehen."""
    teile = [re.escape(t) for t in re.split(r"[/\\]+", ordner.rstrip("/\\"))]
    return r"(?<![\w.\-/\\])" + r"[/\\]+".join(teile)


_PFAD_FLAGS = re.IGNORECASE if os.name == "nt" else 0


def _pfad_tauschen(text, haupt, ziel):
    """`<Hauptordner>/scripts/` -> `<Ziel>/scripts/`, in der Trenner-Schreibweise der Fundstelle."""
    def neu(treffer):
        trenner = treffer[1][0]
        return ziel.replace("/", trenner) + trenner + "scripts" + trenner

    return re.sub(_pfad_muster(haupt) + r"([/\\]+)scripts[/\\]+", neu, text, flags=_PFAD_FLAGS)


def _fehlende_skripte(texte, ziel):
    """Fundstellen `<Ziel>/scripts/…`, die nicht aufloesbar sind: (fehlende Skripte, unzitierte Fundstellen).

    Gelesen wird wie in einer Shell, ohne Ersatztreffer: steht vor dem Pfad ein Anfuehrungszeichen, reicht der
    Name bis zum naechsten gleichen; sonst bis Leerraum, Anfuehrungszeichen, Backtick oder Textende, ohne
    Satzzeichen am Ende (ausser eine Datei heisst so). Fehlendes Endzeichen oder leerer Name: nicht aufloesbar.

    Ohne Anfuehrungszeichen ist eine Fundstelle auch dann nicht aufloesbar, wenn `ziel` ein Zeichen ausserhalb
    von Buchstaben, Ziffern und `_ . - / \\ : ~ + @` enthaelt (die Shell liest es nicht als Teil des Worts)."""
    muster = _pfad_muster(ziel) + r"[/\\]+scripts[/\\]+"

    def datei(name):    # Windows findet `x.py.` und `x.py ` als `x.py`: solche Namen zaehlen nicht.
        return bool(name) and not name.endswith((".", " ")) and Path(ziel, "scripts", name).is_file()

    wortfest = re.fullmatch(r"[\w./\\:~+@-]+", ziel)
    fehlt, unzitiert = set(), set()
    for text in filter(None, texte.values()):
        for t in re.finditer(muster, text, _PFAD_FLAGS):
            rest = text[t.end():].split("\n", 1)[0].rstrip("\r")
            davor = text[max(t.start() - 1, 0):t.start()]
            zitiert = davor in ('"', "'")
            zu = rest.find(davor) if zitiert else -1
            if zu >= 0:
                name = rest[:zu].rstrip("\\")           # `\"…\"`
            else:
                name = re.split(r"""[\s"'`]""", rest, maxsplit=1)[0].rstrip("\\")
                if not datei(name):
                    name = name.rstrip(".,;:!?)")
            stelle = "scripts/" + re.sub(r"[/\\]+", "/", name)
            if (zitiert and zu < 0) or not datei(name):
                fehlt.add(stelle)
            if not zitiert and not wortfest:
                unzitiert.add(stelle)
    return sorted(fehlt), sorted(unzitiert)


def _andere_fundstellen(texte, haupt):
    muster = _pfad_muster(haupt) + r"(?![\w\-]|\.\w)[^\s\"'`]*"
    return [t[0] for text in texte.values() if text for t in re.finditer(muster, text, _PFAD_FLAGS)]


def _grundkopie_quellen(orte, ziel):
    """Alle Orte, an denen ein Wecker Hauptordner oder Werkzeug-Kopie suchen kann (alt und neu), ohne das Ziel."""
    def form(ort):
        return os.path.normcase(os.path.normpath(ort))

    return list({form(o): o for o in orte if form(o) != form(ziel)}.values())


def _wecker_texte(wecker):
    """Auftragstext und Vorpruefung (None = der Wecker hat keine)."""
    da, prompt = _feld(wecker, "prompt")
    if not da or not isinstance(prompt, str):
        raise WorkerFehler("Wecker %r: nicht messbar, Feld `prompt` fehlt in der Orca-Ausgabe" % wecker.get("name"))
    da, precheck = _feld(wecker, "precheck", "command")
    return {"prompt": prompt, "precheck": precheck if da else None}


def _kennung_pruefen(wecker):
    kennung = wecker.get("id")
    if not isinstance(kennung, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", kennung):
        raise WorkerFehler("Wecker %r ohne brauchbare id: %r" % (wecker.get("name"), kennung))
    return kennung


def _stand(wecker):
    """Alles, was gesichert und verglichen wird: Texte plus GLEICH_FELDER als [vorhanden, Wert]."""
    return dict(_wecker_texte(wecker), felder={".".join(p): list(_feld(wecker, *p)) for p in GLEICH_FELDER})


def _abweichungen(ist, soll):
    """[(Feld, Ist, Soll)] zweier Staende aus `_stand`."""
    aus = [(k, ist[k], soll[k]) for k in ("prompt", "precheck") if ist[k] != soll[k]]
    return aus + [(k, ist["felder"][k][1], w[1]) for k, w in soll["felder"].items() if ist["felder"][k] != w]


def _rueck_ziel(ist, gesichert):
    """(erreichbarer Zielstand, [nicht zuruecksetzbare Felder]). Zuruecksetzen kann das Skript Auftragstext,
    Vorpruefung, Zeitgrenze und Ein/Aus; einen frueher fehlenden Wert kann es nicht wieder entfernen."""
    ziel = {"prompt": gesichert["prompt"], "precheck": gesichert["precheck"], "felder": dict(ist["felder"]),
            "zurueck": True}
    if ziel["precheck"] is None:
        ziel["precheck"] = ist["precheck"]
    for feld, typ in (("precheck.timeoutSeconds", int), ("enabled", bool)):
        da, wert = gesichert["felder"][feld]
        if da and type(wert) is typ:
            ziel["felder"][feld] = [da, wert]
    return ziel, _abweichungen(ziel, gesichert)


def _sicherung_pfad(kennung, zusatz=""):
    import ablage_zustand
    return Path(ablage_zustand.pfad(SICHERUNG_ORDNER)) / ("%s%s.json" % (kennung, zusatz))


def _sicherung_lesen(kennung):
    """Gesicherter Stand des Ursprungs (Form wie `_stand`) oder None; unlesbar ist ein lauter Fehler."""
    pfad = _sicherung_pfad(kennung)
    if not pfad.is_file():
        return None
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        stand = {k: daten[k] for k in ("prompt", "precheck", "felder")}
        if not isinstance(stand["prompt"], str):
            raise ValueError("prompt ist kein Text")
        if set(stand["felder"]) != {".".join(p) for p in GLEICH_FELDER}:
            raise ValueError("felder unvollstaendig")
    except (ValueError, KeyError, TypeError) as exc:
        raise WorkerFehler("Sicherung unlesbar: %s · %r" % (pfad, exc)) from exc
    return stand


def _sichern(wecker, zusatz="", ausgabe=print):
    """Stand des Weckers (`_stand`) exklusiv ablegen. False = die Datei gab es schon; sie bleibt unberuehrt."""
    pfad = _sicherung_pfad(wecker["id"], zusatz)
    daten = dict(_stand(wecker), id=wecker["id"], name=wecker.get("name"))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    # Erst vollstaendig in eine eigene Datei schreiben, dann unter dem gueltigen Namen verlinken: `os.link`
    # scheitert, wenn es den Namen gibt - das Betriebssystem ueberschreibt nie, und nie steht dort eine halbe Datei.
    griff, halb = tempfile.mkstemp(prefix=pfad.name + ".", suffix=".halb", dir=pfad.parent)
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False, indent=1)
            datei.flush()
            os.fsync(datei.fileno())
        try:
            os.link(halb, pfad)
        except FileExistsError:
            return False
    finally:
        os.unlink(halb)     # eigene Zwischendatei, nie die Sicherung
    ausgabe("Sicherung · %s" % pfad)
    return True


def _verbrauchen(kennung, stempel, ausgabe):
    """Ursprungs-Sicherung nach erfolgreichem Zuruecksetzen beiseitelegen (umbenennen ohne Ueberschreiben)."""
    alt, neu = _sicherung_pfad(kennung), _sicherung_pfad(kennung, ".verbraucht-%s" % stempel)
    try:
        os.link(alt, neu)
        os.unlink(alt)
    except OSError as exc:
        raise WorkerFehler("Wecker steht auf der Sicherung, sie ließ sich nicht beiseitelegen: %s · %s"
                           % (alt, exc)) from exc
    ausgabe("Sicherung verbraucht, beiseitegelegt · %s" % neu)


def _unterschied_ausgeben(name, alt, neu, ausgabe):
    for feld, titel in (("prompt", "Auftragstext"), ("precheck", "Vorprüfung")):
        if alt[feld] == neu[feld]:
            continue
        a, n = (alt[feld] or "").split("\n"), (neu[feld] or "").split("\n")
        paare = [(x, y) for x, y in zip(a, n) if x != y] if len(a) == len(n) else [(alt[feld], neu[feld])]
        for x, y in paare:
            ausgabe("%s · %s · alt · %s" % (name, titel, x))
            ausgabe("%s · %s · neu · %s" % (name, titel, y))


def _edit_argv(kennung, alt, neu):
    """`orca automations edit`-Argumente fuer den Weg von `alt` nach `neu` (Staende aus `_stand`)."""
    argv = ["automations", "edit", kennung]
    for feld, flag in (("prompt", "--prompt"), ("precheck", "--precheck")):
        if alt[feld] != neu[feld]:
            argv += [flag, neu[feld]]
    zeit, an = neu["felder"]["precheck.timeoutSeconds"], neu["felder"]["enabled"]
    # Die Zeitgrenze geht in beiden Richtungen mit jeder Vorpruefung mit: Orca koennte sie dabei neu setzen.
    mitgeben = "--precheck" in argv and type(zeit[1]) is int
    if mitgeben or alt["felder"]["precheck.timeoutSeconds"] != zeit:
        argv += ["--precheck-timeout", str(zeit[1])]
    if alt["felder"]["enabled"] != an:
        argv.append("--enabled" if an[1] else "--disabled")
    return argv


def _aendern_und_pruefen(wecker, neu, orca):
    """Ein `edit`, ein Ruecklesen; jede Abweichung vom Zielstand ist ein Fehler. Rueckgabe: gelesener Stand."""
    _orca_ok(_edit_argv(wecker["id"], _stand(wecker), neu), orca)
    treffer = [w for w in wecker_lesen(orca) if w.get("id") == wecker["id"]]
    if len(treffer) != 1:
        raise WorkerFehler("Rücklesen: %d Wecker mit der id %s" % (len(treffer), wecker["id"]))
    ist = _stand(treffer[0])
    abweichend = ["%s: Orca %r · soll %r" % a for a in _abweichungen(ist, neu)]
    if abweichend:
        raise WorkerFehler("Rücklesen weicht ab · %s" % " · ".join(abweichend))
    return ist


def umstellen(*, ausfuehren=False, nur=None, zurueck=False, orca=orca_lauf, ausgabe=print):
    """Bestehende Wecker vom Skript-Pfad des Hauptordners auf die Werkzeug-Kopie umstellen bzw. aus der
    Sicherung zuruecksetzen. Ohne `ausfuehren` nur Anzeige. Umstellen aendert nur Auftragstext und
    Vorpruefung; `zurueck` stellt zusaetzlich Zeitgrenze und Ein/Aus her. Ein nach der Umstellung geaenderter
    Wecker wird nur mit `nur` zurueckgesetzt; Ausgelassenes oder nicht Zuruecksetzbares ergibt Exit 1.
    Ein erfolgreich zurueckgesetzter Wecker verbraucht seine Sicherung; die naechste Umstellung legt eine neue an."""
    try:
        ziel_ordner, aus_kopie = _klon_ziel()
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler(str(exc)) from exc
    if ausfuehren and not aus_kopie:
        raise WorkerFehler("--ausfuehren läuft nur aus der Werkzeug-Kopie: python %s/scripts/worker_automationen.py "
                           "umstellen (nichts geändert)" % ziel_ordner.as_posix())
    try:
        orte = wurzeln.grundkopien()
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler(str(exc)) from exc
    haupt, ziel = Path(orte.hauptordner).as_posix(), ziel_ordner.as_posix()
    # Die Bot-Rechte gelten nur der Kopie aus der Regel: ein Wecker anderswo wuerde bei jedem Lauf abgelehnt.
    kopie = Path(orte.werkzeug_kopie).as_posix()
    if not zurueck and os.path.normcase(os.path.realpath(ziel)) != os.path.normcase(os.path.realpath(kopie)):
        raise WorkerFehler("Ziel %s ist nicht die Werkzeug-Kopie der Bot-Rechte %s (nichts geändert)" % (ziel, kopie))
    if os.path.normcase(os.path.realpath(haupt)) == os.path.normcase(os.path.realpath(ziel)):
        raise WorkerFehler("Hauptordner und Werkzeug-Kopie sind derselbe Ort: %s" % ziel)
    ausgabe("Hauptordner %s · Ziel %s%s" % (haupt, ziel, " · zurück" if zurueck else ""))
    wecker = wecker_lesen(orca)
    if nur is not None:
        namen = {w.get("name") for w in wecker}
        name = nur if nur in namen else NAMENS_VORSATZ + nur
        wecker = [w for w in wecker if w.get("name") == name]
        if not wecker:
            raise WorkerFehler("kein Wecker namens %r" % nur)

    quellen = _grundkopie_quellen((haupt, *orte.haupt_orte, *orte.kopie_orte), ziel)

    def umgestellt(stand):
        """Derselbe Stand mit getauschtem Skript-Pfad in Auftragstext und Vorpruefung."""
        neu = dict(stand)
        for f in ("prompt", "precheck"):
            for quelle in quellen:
                if neu[f] is not None:
                    neu[f] = _pfad_tauschen(neu[f], quelle, ziel)
        return neu

    def tote_orte(name, stand):
        """Nennt der Wecker einen Ort, den es nicht (mehr) gibt? Melden; True, wenn ja."""
        texte = {f: stand[f] for f in ("prompt", "precheck")}
        stellen = [s for q in quellen if not os.path.isdir(q) for s in _andere_fundstellen(texte, q)]
        # Skript-Pfade dort nennt `_andere_fundstellen` mit; je Fundstelle eine Zeile.
        for stelle in dict.fromkeys(stellen):
            ausgabe("%s · nennt einen Ort, den es nicht gibt · %s" % (name, stelle))
        return bool(stellen)

    plan, am_ziel, ausgelassen, offen = [], [], [], False
    nicht_ruecksetzbar = {}     # id -> Felder, die schon als `fest` gemeldet sind
    for w in wecker:
        name, alt = w.get("name"), _stand(w)
        if zurueck:
            gesichert = _sicherung_lesen(_kennung_pruefen(w))
            if gesichert is None:
                if nur is not None:
                    ausgabe("%s · keine Sicherung, nichts zurückzusetzen" % name)
                continue
            # Ein Rueckweg auf Skripte, die es nicht (mehr) gibt, liefe bei jedem Wecken ins Leere.
            texte = {f: gesichert[f] for f in ("prompt", "precheck")}
            weg = ["%s/%s" % (q.replace("\\", "/"), s)
                   for q in (*quellen, ziel) for s in _fehlende_skripte(texte, q)[0]]
            if weg:
                ausgabe("%s · ausgelassen · die Sicherung nennt Skripte, die es nicht gibt: %s"
                        % (name, ", ".join(dict.fromkeys(weg))))
                offen = True
                continue
            if not _abweichungen(alt, gesichert):
                am_ziel.append(w)
                continue
            neu, fest = _rueck_ziel(alt, gesichert)
        else:
            neu = umgestellt(alt)
            for stelle in [s for q in quellen if os.path.isdir(q)
                           for s in _andere_fundstellen({f: neu[f] for f in ("prompt", "precheck")}, q)]:
                ausgabe("%s · nur genannt, bleibt · %s" % (name, stelle))
            offen = tote_orte(name, neu) or offen
            if neu == alt:
                continue
            fehlt, unzitiert = _fehlende_skripte({f: neu[f] for f in ("prompt", "precheck")}, ziel)
            if fehlt:
                ausgabe("%s · ausgelassen · Skript fehlt in der Werkzeug-Kopie: %s" % (name, ", ".join(fehlt)))
            if unzitiert:
                ausgabe(f"{name} · ausgelassen · Zielpfad {ziel} braucht Anführungszeichen, "
                        f"ohne stehen: {', '.join(unzitiert)}")
            if fehlt or unzitiert:
                offen = True
                continue
        ausgabe("%s · %s" % (name, _zustand(w)))
        _unterschied_ausgeben(name, alt, neu, ausgabe)
        if nur is None and name in NUR_EINZELN:
            ausgelassen.append(name)
            if not zurueck:
                offen = tote_orte(name, alt) or offen      # er bleibt auf dem alten Stand stehen
            continue
        if zurueck:
            # Stand direkt nach der Umstellung: der Ursprung mit getauschtem Pfad, alles andere gleich.
            spaeter = _abweichungen(alt, umgestellt(gesichert))
            for feld, ist, soll in spaeter:
                ausgabe("%s · WARNUNG · seit der Umstellung geändert · %s: Orca %r · nach der Umstellung %r"
                        % (name, feld, ist, soll))
            if spaeter and nur is None:
                ausgabe("%s · nicht zurückgesetzt; bewusst zurücksetzen mit --nur %s" % (name, name))
                offen = True
                continue
            for feld, ist, soll in fest:
                ausgabe("%s · WARNUNG · lässt sich nicht zurücksetzen · %s: Orca %r · gesichert %r"
                        % (name, feld, ist, soll))
            offen = offen or bool(fest)
            nicht_ruecksetzbar[w.get("id")] = {a[0] for a in fest}
            if not _abweichungen(alt, neu):
                am_ziel.append(w)     # alles Ruecksetzbare stimmt: Sicherung ist verbraucht
                continue
        plan.append((w, neu))

    for name in ausgelassen:
        ausgabe("ausgelassen: %s · nur einzeln mit --nur %s · %s" % (name, name, NUR_EINZELN[name]))
    ende = EXIT_ABWEICHUNG if offen else EXIT_OK
    if not ausfuehren:
        ausgabe("Trockenlauf: nichts geändert; %d Wecker zu ändern; ausführen mit --ausfuehren." % len(plan))
        return ende
    for w, _ in plan:      # alles sichern und pruefen VOR der ersten Aenderung
        _kennung_pruefen(w)
        fehlt = [f for f in ("enabled", "rrule") if f not in w]
        if fehlt:
            raise WorkerFehler("Wecker %r: nicht messbar, Feld %s fehlt (nichts geändert)"
                               % (w.get("name"), ", ".join(fehlt)))
    stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for w in am_ziel:
        _verbrauchen(w["id"], stempel, ausgabe)
    aelter = {}     # id -> Hinweis: die Ursprungs-Sicherung weicht vom Stand vor diesem Lauf ab
    for w, _ in plan:
        if _sichern(w, ausgabe=ausgabe):
            continue
        abstand = _abweichungen(_stand(w), _sicherung_lesen(w["id"]))
        if abstand:
            _sichern(w, ".%s" % stempel, ausgabe)
            aelter[w["id"]] = (" · Sicherung ist älter als der Stand vor diesem Lauf, abweichend: %s · dieser Stand: %s"
                               % (", ".join(a[0] for a in abstand), _sicherung_pfad(w["id"], ".%s" % stempel)))
    geaendert = []
    for w, neu in plan:
        try:
            gelesen = _aendern_und_pruefen(w, neu, orca)
            rest = [a for a in _abweichungen(gelesen, _sicherung_lesen(w["id"]))
                    if a[0] not in nicht_ruecksetzbar[w["id"]]] if zurueck else []
            if rest:
                raise WorkerFehler("weicht weiter von der Sicherung ab · %s"
                                   % " · ".join("%s: Orca %r · gesichert %r" % a for a in rest))
        except WorkerFehler as exc:
            raise WorkerFehler(
                "ANGEHALTEN bei %s · %s · Rückweg: python %s/scripts/worker_automationen.py umstellen --zurueck "
                "--nur %s --ausfuehren (Achtung: --nur übergeht den Schutz und setzt auch seit der Umstellung "
                "geänderte Felder auf die Sicherung zurück)%s · Sicherung: %s · vorher geändert: %s"
                % (w.get("name"), exc, ziel, w.get("name"), aelter.get(w["id"], ""), _sicherung_pfad(w["id"]),
                   ", ".join(geaendert) or "keiner")) from exc
        geaendert.append(w.get("name"))
        ausgabe("geändert und zurückgelesen · %s" % w.get("name"))
        if zurueck:
            _verbrauchen(w["id"], stempel, ausgabe)
    ausgabe("%d Wecker geändert." % len(geaendert))
    return ende


def _git(wurzel, *args, timeout=None):
    """Fragt git ab; `timeout` (Sekunden) bricht einen haengenden Aufruf laut ab (WorkerFehler mit Grund).

    Die Ausgabe geht in Dateien, nicht in Rohre: nach der Zeitgrenze endet unter Windows nur `git` selbst,
    ein Helfer (`git-remote-https`) hielte ein Rohr offen und damit auch diesen Aufruf."""
    try:
        with tempfile.TemporaryFile() as aus, tempfile.TemporaryFile() as fehler:
            p = subprocess.run(["git", "-C", str(wurzel), *args], stdout=aus, stderr=fehler,
                               stdin=subprocess.DEVNULL, timeout=timeout, check=False, **verborgen_kwargs())
            aus.seek(0)
            fehler.seek(0)
            stdout, stderr = (d.read().decode("utf-8", "replace") for d in (aus, fehler))
    except subprocess.TimeoutExpired as exc:
        raise WorkerFehler("git %s ueberschritt Zeitgrenze %g s" % (args[0], timeout if timeout is not None else 0.0)) from exc
    except OSError as exc:
        raise WorkerFehler("git nicht startbar: %s" % exc) from exc
    if p.returncode != 0:
        raise WorkerFehler("git %s fehlgeschlagen: %s" % (args[0], (stderr or stdout).strip()))
    return stdout.strip()


_ECHTES_GIT = _git  # Bindung an die echte Funktion; Monkeypatching von wau._git aendert daran nichts


def _letzte_zeile(pfad):
    """Letzte nichtleere Zeile der Kind-Logdatei (Grund); leer, wenn keine da ist."""
    try:
        text = Path(pfad).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    return zeilen[-1] if zeilen else ""


def _mit_zeitgrenze(git, grenze):
    """Huelle fuer fetch und Neuvergleich: nur der echte `_git` erhaelt die Zeitgrenze (Subprocess-Level);
    eine eingespeiste git-Attrappe bleibt unveraendert (keine neue Aufruf-Form)."""
    if git is _ECHTES_GIT:
        return lambda *args: _git(*args, timeout=grenze)
    return git


def _kind_lauf(wurzel, rest):
    """Startet `nachziehen-kind` als Kindprozess in eigener Gruppe/Session, Ausgabe in Logdatei
    (kein Rohr, kein BrokenPipeError); wartet hoechstens `rest`. Bei TimeoutExpired wird nur das
    Warten beendet, kein Kill (S1). Rueckgabe (exitcode, letzte_logzeile)."""
    log_ordner = Path(wurzel) / "_runtime" / "wecker_nachzug"
    log_ordner.mkdir(parents=True, exist_ok=True)
    stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    log_pfad = log_ordner / ("%s_%d.log" % (stempel, os.getpid()))
    argv = [sys.executable, str(Path(__file__).resolve()), "nachziehen-kind", "--wurzel", str(wurzel)]
    with open(log_pfad, "wb") as log:
        proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            cwd=str(wurzel), creationflags=flags_verborgen(PROZESS_GRUPPE),
            start_new_session=os.name != "nt")
        proc.wait(timeout=rest)
    return proc.returncode, _letzte_zeile(log_pfad)


def _precheck_orte():
    """Orte in Nachzieh-Reihenfolge: Werkzeug-Ort, dann Auftrags-Ort; sind beide derselbe, nur einer."""
    haupt = wecker_hauptordner()
    werkzeug = worker_tafel.werkzeug_ort(_HERE.parent, haupt).as_posix()

    def gleich(a, b):
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))

    if worker_tafel.ENV_AUFTRAG_ORT not in os.environ and gleich(werkzeug, haupt):
        return [werkzeug]
    auftrag = werkstatt_wurzel().as_posix()
    return [werkzeug] if gleich(werkzeug, auftrag) else [werkzeug, auftrag]


def precheck(main_root=None, *, git=_git, ausgabe=print, kind=None, uhr=None):
    """E2: der Wecker laeuft nur, wenn Werkzeug- und Auftrags-Ort nach `fetch` auf `origin/main` stehen.
    Bei Abweichung zieht ein Kindprozess unter Sperre G per ff nach; der Precheck wartet hoechstens
    bis zum Gesamtbudget (fuer beide Orte zusammen) und vergleicht immer erneut (SYS-FIXDIENST-01 W1).
    Beim ersten Ort, der sich nicht nachziehen laesst, ist Schluss; der naechste bleibt unberuehrt."""
    uhr = uhr or time.monotonic
    start = uhr()

    @contextmanager
    def messen(schritt):
        def melden(text):
            if ausgabe is print:
                print(text, flush=True)  # Orca muss den Beginn auch bei hartem Abbruch schon haben.
            else:
                ausgabe(text)

        beginn = time.perf_counter()
        melden(f"precheck · {schritt} · Beginn {datetime.datetime.now(datetime.UTC).isoformat()}")
        try:
            yield
        finally:
            melden(f"precheck · {schritt} · Dauer {(time.perf_counter() - beginn) * 1000:.3f} ms")

    with messen("Wurzel aufloesen"):
        orte = [main_root] if main_root else _precheck_orte()  # nie der feste Vorgabe-Ort
    for nr, wurzel in enumerate(orte):
        if len(orte) > 1:
            ausgabe("precheck · Ort %s" % wurzel)
        if nr:
            rest = PRECHECK_BUDGET_S - (uhr() - start)
            if rest < PRECHECK_REST_MIN_S:
                ausgabe("precheck · Abbruch: Ort %s nicht geprueft · Restbudget %g s" % (wurzel, rest))
                return EXIT_ABWEICHUNG
        try:
            rc = _precheck_ort(wurzel, git=git, ausgabe=ausgabe, kind=kind, uhr=uhr, start=start, messen=messen)
        except WorkerFehler as exc:
            if len(orte) == 1:
                raise
            raise WorkerFehler("Ort %s: %s" % (wurzel, exc)) from exc
        if rc != EXIT_OK:
            if len(orte) > 1:
                ausgabe("precheck · Abbruch: Ort %s nicht nachgezogen (Grund in der Zeile davor)" % wurzel)
            return rc
    return EXIT_OK


def _precheck_ort(wurzel, *, git, ausgabe, kind, uhr, start, messen):
    """Ein Ort: fetch, vergleichen, bei Abweichung nachziehen. `start` ist der Beginn des Gesamtbudgets."""
    with messen("git fetch"):
        grenze = max(0.0, PRECHECK_BUDGET_S - (uhr() - start)) if git is _ECHTES_GIT else None
        try:
            _mit_zeitgrenze(git, grenze)(wurzel, "fetch", "origin")
        except WorkerFehler as exc:
            if not isinstance(exc.__cause__, subprocess.TimeoutExpired):
                raise
            ausgabe("precheck · git fetch am Ort %s ueberschritt das Restbudget %g s" % (wurzel, grenze))
            return EXIT_ABWEICHUNG
    with messen("Vergleich"):
        head = git(wurzel, "rev-parse", "HEAD")
        ursprung = git(wurzel, "rev-parse", "origin/main")
    if head == ursprung:
        ausgabe("precheck · ok %s" % head[:9])
        return EXIT_OK

    rest = PRECHECK_BUDGET_S - (uhr() - start)
    if rest < PRECHECK_REST_MIN_S:
        ausgabe("precheck · Hauptordner %s steht nicht auf origin/main %s · Restbudget %g s, Nachzug nicht gestartet"
                % (head[:9], ursprung[:9], rest))
        return EXIT_ABWEICHUNG

    kind = kind or _kind_lauf
    kind_grund = ""
    with messen("Nachzug"):
        try:
            kind_rc, kind_grund = kind(wurzel, rest)
        except subprocess.TimeoutExpired:
            kind_grund = ""
            ausgabe("precheck · Nachzug laeuft noch, nicht mehr abgewartet")
        except OSError as exc:
            kind_grund = "Nachzug nicht startbar: %s" % exc
            ausgabe("precheck · %s" % kind_grund)
        else:
            if kind_rc != 0 and not kind_grund:
                kind_grund = "Kind endete mit Exit %s" % kind_rc
            if not isinstance(kind_grund, str):
                kind_grund = str(kind_grund)

    neu_grund = ""
    with messen("Vergleich"):
        neu_git = _mit_zeitgrenze(git, PRECHECK_VERGLEICH_TIMEOUT_S)
        try:
            head = neu_git(wurzel, "rev-parse", "HEAD")
            ursprung = neu_git(wurzel, "rev-parse", "origin/main")
        except WorkerFehler as exc:
            neu_grund = "Neuvergleich scheitert an der Zeitgrenze %g s · %s" % (
                PRECHECK_VERGLEICH_TIMEOUT_S, exc)
    if neu_grund:
        ausgabe("precheck · %s" % neu_grund)
        return EXIT_ABWEICHUNG
    if head == ursprung:
        ausgabe("precheck · ok %s (nachgezogen)" % head[:9])
        return EXIT_OK
    zusatz = " · %s" % kind_grund if kind_grund else ""
    ausgabe("precheck · Hauptordner %s steht nicht auf origin/main %s%s"
            % (head[:9], ursprung[:9], zusatz))
    return EXIT_ABWEICHUNG


def nachziehen_kind(wurzel):
    """Kind-Unterbefehl: unter Sperre G erneut vergleichen, bei Abweichung ff-only nachziehen.
    Exit 0 = nachgezogen oder schon aktuell, 1 = abgelehnt (letzte Zeile = Grund), 2 = Sperre G nicht frei."""
    os.environ["GIT_HTTP_LOW_SPEED_LIMIT"] = "1000"
    os.environ["GIT_HTTP_LOW_SPEED_TIME"] = "20"
    from welle_merge import MainTxnLock, _hauptordner_nachziehen
    schloss = None
    try:
        try:
            schloss = MainTxnLock(wurzel, timeout=PRECHECK_SPERRE_S).__enter__()
        except TimeoutError:
            print("Sperre G nach %d s nicht frei" % PRECHECK_SPERRE_S)
            return EXIT_FEHLER
        try:
            head = _git(wurzel, "rev-parse", "HEAD")
            ursprung = _git(wurzel, "rev-parse", "refs/remotes/origin/main")
            if head == ursprung:
                print("schon aktuell")
                return EXIT_OK
            erfolg, grund = _hauptordner_nachziehen(wurzel)
            print(grund)
            return EXIT_OK if erfolg else EXIT_ABWEICHUNG
        except Exception as exc:  # noqa: BLE001 — Kind endet mit Grundzeile statt Traceback
            print("Nachzug abgelehnt: %s" % exc)
            return EXIT_ABWEICHUNG
    finally:
        if schloss is not None:
            schloss.__exit__(None, None, None)


def main(argv=None, *, zeitplan=None, orca=orca_lauf):
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Orca-Bot-Wecker aus dem Zeitplan (SYS-WORKER-01).")
    unter = parser.add_subparsers(dest="befehl", required=True)
    for name in ("erzeugen", "anlegen", "zeigen", "soul-angleichen"):
        p = unter.add_parser(name)
        p.add_argument("--bot", required=True)
        if name in ("erzeugen", "anlegen"):
            p.add_argument("--routine")
        if name == "anlegen":
            p.add_argument("--ausfuehren", action="store_true", help="ohne diesen Schalter nur Trockenlauf")
        if name == "soul-angleichen":
            p.add_argument("--schreiben", action="store_true")
    unter.add_parser("precheck")
    um = unter.add_parser("umstellen")
    um.add_argument("--ausfuehren", action="store_true", help="ohne diesen Schalter nur Trockenlauf")
    um.add_argument("--nur", help="nur dieser Wecker (Name oder Routine)")
    um.add_argument("--zurueck", action="store_true", help="Stand aus der Sicherung wiederherstellen")
    nachziehen_parser = unter.add_parser("nachziehen-kind")
    nachziehen_parser.add_argument("--wurzel", required=True)
    args = parser.parse_args(argv)
    try:
        if args.befehl == "precheck":
            return precheck()
        if args.befehl == "nachziehen-kind":
            return nachziehen_kind(args.wurzel)
        if args.befehl == "umstellen":
            return umstellen(ausfuehren=args.ausfuehren, nur=args.nur, zurueck=args.zurueck, orca=orca)
        if args.befehl == "soul-angleichen":
            return soul_angleichen(args.bot, schreiben=args.schreiben)
        plan = plan_lesen(zeitplan)
        if args.befehl == "erzeugen":
            return erzeugen(plan, args.bot, args.routine, orca=orca)
        if args.befehl == "anlegen":
            return anlegen(plan, args.bot, args.routine, ausfuehren=args.ausfuehren, orca=orca)
        return zeigen(plan, args.bot, orca=orca)
    except (WorkerFehler, OSError, UnicodeError) as exc:
        print("FEHLER · %s" % exc)
        return EXIT_FEHLER


if __name__ == "__main__":
    sys.exit(main())
