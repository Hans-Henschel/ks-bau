#!/usr/bin/env python3
"""Echte Ticket-Kette nach dem Merge pruefen (#3236), ohne Tickets zu schliessen.

Keine Gesamtlaufzeit-Grenze: STILLE_MAX aus adapter_puls (900 s) beendet
nur Schritte ohne neue stdout/stderr-Bytes. Roh-Ausgaben bleiben im Laufordner.

#4204 Auftraggeber und Aufraeumen:
- Der Lauf merkt sich beim Start seinen Auftraggeber (naechster Vorfahr, dessen
  Bildname nicht in SHELL_NAMEN steht; im Terminal von Hand gestartet kann das
  WindowsTerminal/explorer sein: der Lauf lebt dann mit dem Terminal, der Name
  steht im Startprotokoll) und beendet sich, sobald dieser Prozess weg ist
  (Exit 3, ABGEBROCHEN, weder Kommentar noch Befund: kein Werkzeug versagte).
- Die Arbeitskopie (`haupt`, `haupt.worktrees`) wird bei jedem Ende geraeumt;
  `ausgabe.log`, `protokoll.txt`, `befund.md`, `pong.txt`, `besitzer.json`
  bleiben. Nach einem nicht abfangbaren Absturz erkennt `--reste` die Reste an
  `besitzer.json`; `--reste --raeumen` raeumt nur im EIGENEN Ticket-Ordner.
Exit: 0 gruen, 1 rot, 2 Aufruf/Auftraggeber ungueltig, 3 abgebrochen.
"""
from __future__ import annotations

import argparse
import codecs
import fnmatch
import functools
import json
import os
import queue
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.adapter_puls import STILLE_MAX, kill_baum, prozessgruppe_kwargs
else:
    from .adapter_puls import STILLE_MAX, kill_baum, prozessgruppe_kwargs

from scripts import prozess_kennung as pk
from scripts import pruef_zeilen, wurzeln
from scripts.job_messung import Job, MessFehler
from scripts.start_hilfe import flags_verborgen
from utils import atomic_write_text, validate_code_write

MARKE = "PRAXIS-LAUF"
# 500 Zeichen inklusive sichtbarem …: eigene Darstellungswahl fuer den
# Runde-5-Auftrag (#3236); nur grund wird gekuerzt, Volltext bleibt in ausgabe.log.
GRUND_MAX_ZEICHEN = 500
# Reiner Verweis in der Ausgabe (relativ zur Papier-Wurzel), wird nie gelesen.
ADAPTER_SMOKE_BELEG = wurzeln.REL_BELEGE + "/sys-test-reno-01/praxislauf_adapter_smoke_d6_2026-12-02.md"
# Kein eigenes Urteils-Format: das gibt gegencheck.py selbst vor; eine zweite
# Vorgabe ergab am 2026-12-29 "URTEIL: GO" und damit UNPARSBAR (#5871).
GEGENCHECK_PROMPT = "Pruefe diese triviale Funktion: def add(a,b): return a+b. Ist sie korrekt?"
PONG_PROMPT = "Antworte nur mit dem Wort PONG."
PRAXIS_PI_PRUEFER = "pi:opencode-go/glm-5.3-flash"
# Echo: (cli, model), zuerst der regulaere Weg, danach die Ersatz-Konten (#5871).
# Tabelle C der Modellkarte haelt jede Zeile gleich (#5536).
PONG_WAHL = (("claude", "claude-haiku-5-5"),
             ("pi", "openai/gpt-6.1-terra"),
             ("pi", "commandcode/z-ai/glm-5.3-flash"))

# --- #4204 Auftraggeber -----------------------------------------------------
# Namen, die NICHT als Auftraggeber gelten (Bildname klein, ohne .exe, fnmatch).
# Quelle: fenster_messen.KONSOLEN_NAMEN (conhost, openconsole, cmd, powershell,
# pwsh) plus die in Ticket #4204 gemessene Kette python<-bash<-bash<-bash<-claude
# <-orca<-orca<-explorer: dort ist der Auftraggeber `claude`. Folge: ein neuer
# Wrapper (z. B. node) kann faelschlich gewaehlt werden; Gegenmittel ist
# `--auftraggeber-pid` und der Name in der Startzeile.
SHELL_NAMEN = ("bash", "sh", "zsh", "cmd", "powershell", "pwsh", "conhost",
               "openconsole", "python*", "py", "pythonw", "env", "git")
# Wert 2 s · Quelle: Messung #4204 (messung_identitaet.py): _pid_alive +
# _pid_start_time_iso 0,009 ms je Pruefung · Folge: Tod des Auftraggebers wird
# <= 2 s spaeter erkannt, solange fuehre_schritt/_git pollen (je <= 0,1 s). Das
# ist ein Lebenszeichen-Takt, keine Stoppuhr und keine Gesamtlaufzeit-Grenze.
AUFTRAGGEBER_TAKT_S = 2.0
# Wert 16 Vorfahren · Quelle: gemessene Kette hat 8 Glieder (#4204) · Folge: ein
# Auftraggeber tiefer als 16 Ebenen wird nicht gefunden; dann Rueckfall auf den
# direkten Elternprozess, laut im Startprotokoll.
AUFTRAGGEBER_TIEFE = 16
# Testnaht: das Programm hinter `_git` (nur Tests ersetzen es durch ein Kind).
GIT_PROGRAMM = ["git"]
_AG_LEER = {"pid": None, "start": None, "name": None, "weg": "", "tot": False,
            "geprueft": float("-inf"), "zusatz": None, "tot_name": None}
_AG = dict(_AG_LEER)


class AuftraggeberTot(Exception):
    """Der Auftraggeber des Laufs ist beendet; der Lauf endet mit ihm."""


def _ag_setzen(auftraggeber):
    """Zustand des ueberwachten Auftraggebers setzen (None = keiner)."""
    _AG.clear()
    _AG.update(_AG_LEER)
    if auftraggeber:
        _AG.update(pid=auftraggeber["pid"], start=auftraggeber["start"],
                   name=auftraggeber.get("name"), weg=auftraggeber.get("weg", ""),
                   zusatz=auftraggeber.get("zusatz"))


def _ist_shell(name):
    return any(fnmatch.fnmatch(name.lower(), muster) for muster in SHELL_NAMEN)


def auftraggeber_finden(pid, vorgabe=None):
    """-> {pid, start, name, weg} oder None. Nur EIN Prozess wird ueberwacht: der
    naechste Vorfahr von `pid`, dessen Bildname nicht in SHELL_NAMEN steht;
    Zwischen-Shells duerfen regulaer enden. `vorgabe` (--auftraggeber-pid)
    ueberschreibt und muss leben (sonst ValueError). Ohne Treffer: direkter
    Elternprozess mit Weg "Rueckfall auf Elternprozess" (laut); ohne Eltern None.
    Die Kette wird einmal gelesen (tote Eltern sind spaeter nicht mehr aufloesbar);
    ein Vorfahr muss VOR seinem Kind gestartet sein (PID-Wiederverwendung)."""
    if vorgabe is not None:
        start = pk._pid_start_time_iso(vorgabe)
        if pk._pid_alive(vorgabe) is not True or start is None:
            raise ValueError(f"--auftraggeber-pid {vorgabe}: Prozess lebt nicht "
                             "oder Startzeit nicht lesbar")
        return {"pid": vorgabe, "start": start,
                "name": pk._bildname(vorgabe) or "?", "weg": "--auftraggeber-pid"}
    kette = []
    aktuell = pid
    for _ in range(AUFTRAGGEBER_TIEFE):
        eltern = pk._eltern_pid(aktuell)
        if not eltern:
            break
        eltern_start, kind_start = pk._pid_start_time_iso(eltern), pk._pid_start_time_iso(aktuell)
        if eltern_start is None or kind_start is None:
            break
        if datetime.fromisoformat(eltern_start) > datetime.fromisoformat(kind_start):
            break
        kette.append({"pid": eltern, "start": eltern_start, "name": pk._bildname(eltern)})
        aktuell = eltern
    for glied in kette:
        if glied["name"] and not _ist_shell(glied["name"]):
            return {**glied, "weg": "Nicht-Shell-Vorfahr"}
    if kette:
        return {**kette[0], "name": kette[0]["name"] or "?",
                "weg": "Rueckfall auf Elternprozess (kein Nicht-Shell-Vorfahr gefunden)"}
    return None


def eltern_python(pid):
    """Direkter Elternprozess als {pid, start, name}, aber nur wenn sein Bildname
    python* ist (Router-Entscheid #4204 Audit R2): ein Python-Aufrufer (z. B.
    `ticket_sitzung landen`) wartet synchron auf den Lauf, ist aber als python*
    kein Auftraggeber. Shells bleiben ausgenommen. Sonst None."""
    eltern = pk._eltern_pid(pid)
    if not eltern:
        return None
    name, start = pk._bildname(eltern), pk._pid_start_time_iso(eltern)
    kind_start = pk._pid_start_time_iso(pid)
    if not name or start is None or kind_start is None or not fnmatch.fnmatch(name, "python*"):
        return None
    if datetime.fromisoformat(start) > datetime.fromisoformat(kind_start):
        return None   # PID-Wiederverwendung: Eltern kann nicht juenger sein
    return {"pid": eltern, "start": start, "name": name}


def auftraggeber_lebt(*, uhr=time.monotonic, erzwingen=False) -> bool:
    """False nur bei Tod des Auftraggebers (dead/reused); `unknown` heisst lebt,
    nie Abbruch aus Unsicherheit. Gedrosselt: hoechstens eine Pruefung je
    AUFTRAGGEBER_TAKT_S. Ohne Auftraggeber immer True; ein einmal erkannter Tod
    bleibt erkannt. Beobachtet werden Auftraggeber und (falls gesetzt) der direkte
    Python-Elternprozess; der Tod eines der beiden zaehlt. `erzwingen` umgeht die
    Drosselung (vor Versand-Kanaelen). Bekannte Grenze: stirbt der Auftraggeber
    waehrend eines schon laufenden blockierenden Aufrufs (gh im Kommentar), wird
    das erst danach bemerkt."""
    if _AG["pid"] is None:
        return True
    if _AG["tot"]:
        return False
    jetzt = uhr()
    if not erzwingen and jetzt - _AG["geprueft"] < AUFTRAGGEBER_TAKT_S:
        return True
    _AG["geprueft"] = jetzt
    for glied in (_AG, _AG["zusatz"]):
        if glied and pk._pid_identitaet(glied["pid"], glied["start"]) in ("dead", "reused"):
            _AG["tot"] = True
            _AG["tot_name"] = f"{glied['name']} (pid {glied['pid']})"
            return False
    return True


def _ag_text():
    return _AG["tot_name"] or f"{_AG['name']} (pid {_AG['pid']})"


# Echter CLI-Entry-Point, kein Mock. Tee erhaelt Lebenszeichen und prueft danach
# den JSON-Vertrag (adapter_smoke._step_cli_run), statt Exit 0 blind zu glauben.
_PONG_PRUEFER = '''import io, json, runpy, sys
from contextlib import redirect_stdout
class Tee(io.StringIO):
    def write(self, text):
        sys.__stdout__.write(text)
        sys.__stdout__.flush()
        return super().write(text)
    def flush(self):
        sys.__stdout__.flush()
sys.argv = sys.argv[1:]
sys.path.insert(0, str(__import__('pathlib').Path(sys.argv[0]).parent))
out = Tee()
with redirect_stdout(out):
    try:
        runpy.run_path(sys.argv[0], run_name='__main__')
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise
data = json.loads(out.getvalue())
if not isinstance(data, dict) or not isinstance(data.get('raw_output'), str) or data['raw_output'].strip().upper() != 'PONG':
    raise ValueError('cli_pong: raw_output muss nach strip() genau PONG sein (Gross/klein egal)')
if not isinstance(data.get('meta'), dict) or data['meta'].get('returncode') != 0:
    raise ValueError('cli_pong: innerer CLI-Lauf nicht erfolgreich')
'''


@dataclass
class Schritt:
    name: str
    argv: list[str]
    erwartete_exits: frozenset[int] = frozenset({0})
    cwd: str | None = None
    wegwerf_landen: bool = False
    abwahl: str = ""
    # #5871: weitere Befehle, falls dieser belegt am leeren Konto ausfaellt.
    ersatz: list[list[str]] = field(default_factory=list)


@dataclass
class SchrittErgebnis:
    name: str
    exit_code: int
    dauer_s: float
    gruen: bool
    grund: str
    # #3839 E10b / #5871: Kontingent-Mangel oder Stoerung statt Fehler (alle Wege
    # belegt ausgefallen); zaehlt NICHT als gruen und NICHT als rot.
    nicht_pruefbar: bool = False
    auszug: tuple[str, ...] = ()

    def __post_init__(self):
        # Ein Ergebnis ist eine Protokollzeile, auch bei Start-/Abbruchfehlern.
        self.grund = " ".join(self.grund.splitlines())
        if len(self.grund) > GRUND_MAX_ZEICHEN:
            self.grund = self.grund[:GRUND_MAX_ZEICHEN - 1] + "…"


@dataclass
class Ergebnis:
    gruen: bool
    protokoll: str
    schritte: list[SchrittErgebnis]
    nicht_pruefbar: bool = False


def _gegencheck_bericht(stdout: str) -> dict | None:
    """Letztes JSON-Berichtsobjekt in Spalte 0; innere Objekte sind eingerueckt."""
    decoder = json.JSONDecoder()
    anfaenge = [m.start() for m in re.finditer(r"^\{", stdout, re.MULTILINE)]
    for start in reversed(anfaenge):
        try:
            bericht, _ende = decoder.raw_decode(stdout[start:])
        except ValueError:
            continue
        if isinstance(bericht, dict) and "exit_verdict" in bericht:
            return bericht
    return None


_NICHT_PRUEFBAR_GRUND = {
    "kontingent": "nicht pruefbar: Kontingent",
    "anbieter_stoerung": "nicht pruefbar: Anbieter-Stoerung",
}

# --- #5871 Belegter Ausfall und Meldung -------------------------------------
# Belegt in den Befund-Akten; kommt als `pi_assistant_error`, den die strenge
# Sperr-Erkennung nicht nimmt. Die Probe sperrt nichts, der getypte
# Anbieter-Wortlaut reicht hier. Weitere Wortlaute erst nach eigenem Beleg.
_ABO_WORTLAUT = "reached their Subscription Sharing usage limit"
_CLAUDE_LIMIT = re.compile(r"You['\u2019]ve hit your (?:[\w-]+ ){0,2}limit\b")
# Feste eigene Formen der Meldung; `praxis_freigabe()` liest nur sie (kein
# Zitat, kein Link). `_PRAXIS_SCHRITT` in schliessen_gegenprobe.py spiegelt sie.
_KONTO = r"[a-z][a-z0-9_-]{0,30}"
_UHR = (r"(?:[A-Z][a-z]{2} \d{1,2}(?:, \d{4})?, )?\d{1,2}(?::\d{2})?(?:am|pm)")
_ZONE = r"[A-Za-z_]{1,20}/[A-Za-z_]{1,20}"
_ZEIT = rf"(?:\d{{4}}-\d{{2}}-\d{{2}} \d{{2}}:\d{{2}}(?: (?:UTC|CET|CEST))?|{_UHR}(?: {_ZONE})?)"
_RESETS = re.compile(rf"\bresets ({_UHR})(?: \(({_ZONE})\))?")
_LEER = rf"{_KONTO} \(frei (?:unbekannt|{_ZEIT})\)"
_AUSFAELLE = (rf"(?: · Konto leer: {_LEER}(?:, {_LEER})*)?"
              rf"(?: · Anbieter gestoert: {_KONTO}(?:, {_KONTO})*)?")
# Gruppe 1 = alles hinter der Art: Konten und Rat.
MELDUNG_NICHT_PRUEFBAR = re.compile(
    r"- (?:gegencheck|cli_pong) · exit -?\d+ · \d+\.\d{3} s · "
    r"nicht pruefbar: (?:Kontingent|Anbieter-Stoerung)"
    rf"({_AUSFAELLE} · neuer Versuch: (?:ab {_ZEIT}|Freigabezeit unbekannt)"
    rf"(?:, Guthaben aufladen|(?:, (?:automatische Wiederwahl "
    rf"ab {_ZEIT}|Wiederwahl nach Anbieterzeit))?"
    r" oder anderen freigegebenen Weg nutzen)?)")


# Anmelde- oder Rechte-Fehler ist nie ein leeres Konto. Nur gegen getypten
# Fehlertext und Belegzeile halten, nie gegen den ganzen `stderr_tail`: die
# Claude-CLI meldet dort bei jedem Lauf "permissions.allow".
_ANMELDE_FEHLER = re.compile(
    r"\b40[13]\b|unauthorized|forbidden|authentication|permission|not logged in"
    # Schluessel nur als Fehler-Form, in beiden Wortstellungen; die blosse Erwaehnung
    # ("use an API key instead" im OpenAI-Abo-Wortlaut) zaehlt nicht.
    r"|(?:invalid|incorrect|wrong|missing|expired|revoked|bad|no)(?: [\w-]+)?[ _-]api[ _-]?key"
    r"|api[ _-]?key(?:[ _:-]+(?:is|was|has|been|provided))*[ _:-]+"
    r"(?:not[ _-](?:valid|found|set|provided)|invalid|incorrect|wrong|missing|expired|revoked)",
    re.IGNORECASE)


def _ist_nein(befund: dict) -> bool:
    """Geliefertes NO-GO, auch wenn der Lauf danach scheiterte und `verdict`
    leer blieb. Der Rohtext macht nur rot, er belegt nie einen Ausfall."""
    from scripts import gegencheck

    if befund.get("verdict"):
        return befund["verdict"] == "NO-GO"
    roh = befund.get("raw_output_voll") or befund.get("raw_output") or ""
    return gegencheck.extract_verdict(str(roh))[0] == "NO-GO"


# 402 nur als Status-Angabe, nie als beliebige Zahl im Text.
_STATUS_402 = re.compile(r'(?:^|error\.error="|status(?:code)?"?\s*[:=]\s*)402\b',
                         re.IGNORECASE)
# Nur dieser belegte Teil von `eskalation._MUSTER_LIMIT_ABSAGE` (W7 E1); das ganze
# Muster traefe auch Rechte- und Tarif-Fehler.
_WOCHEN_LIMIT = re.compile(
    r"(?:weekly|monthly)(?:/(?:weekly|monthly))?\s+limit\s+exhausted", re.IGNORECASE)


def _limit_belegt(befund: dict, texte) -> bool:
    """Positivliste: nur ein belegtes Limit macht aus einer Absage ein leeres
    Konto. Rechte- und Tarif-Fehler tragen auch Limit-Woerter."""
    from scripts import gegencheck
    import eskalation  # noqa: PLC0415 -- gegencheck legt den Suchpfad

    if befund.get("abbruch_grund") == "kontingent_erschoepft":
        return True
    agy = befund.get("cli") == "agy"
    return any(
        _STATUS_402.search(t)
        or ((eskalation._MUSTER_ABSAGE_BELEGT.search(t) or _WOCHEN_LIMIT.search(t))
            and not eskalation._MUSTER_ABSAGE_GLEICHZEITIG.search(t))
        or (agy and gegencheck.adapter_puls.agy_ist_kontingent(t))
        for t in texte)


def _belegter_ausfall(befund: dict) -> bool:
    """Ist dieser gescheiterte Lauf ein belegtes leeres Konto oder eine belegte
    Stoerung? `raw_output` und `note` belegen nie; im Zweifel nein."""
    from scripts import ausfall_beleg, gegencheck

    if (type(befund.get("adapter_exit")) is not int
            or befund["adapter_exit"] == 0 and befund.get("returncode") == 0):
        return False
    if (_ist_nein(befund)
            or befund.get("strukturierter_fehler_art") == "local"
            or befund["adapter_exit"] == gegencheck._ADAPTER_EXIT_SECRET):
        return False
    f = dict(befund, note="")
    getypt = str(f.get("strukturierter_fehler_text") or "")
    zeilen = list(gegencheck._anbieter_zeilen(f))
    # Messfelder (`http.span=403`) sind kein Status (#5345).
    if any(_ANMELDE_FEHLER.search(ausfall_beleg._MESSFELD.sub("", t))
           for t in [getypt, *zeilen]):
        return False
    provider = f.get("strukturierter_fehler_art") == "provider"
    if (gegencheck.ist_anbieter_absage(f)[0]
            and _limit_belegt(f, [getypt, *zeilen] if provider else zeilen)):
        return True
    if gegencheck.ist_anbieter_stoerung(f)[0]:
        return True
    if not provider:
        return False
    # Beide belegten Wortlaute kommen auch ohne Status und Kanal-Zeile.
    if ((_ABO_WORTLAUT in getypt or _WOCHEN_LIMIT.search(getypt))
            and gegencheck.ist_wechsel_fall(f)[0]):
        return True
    return (f.get("cli") == "claude"
            and f.get("abbruch_grund") == "claude_result_is_error"
            and _CLAUDE_LIMIT.match(getypt) is not None)


def _konto_name(cli, model) -> str:
    from scripts import gegencheck

    name = (gegencheck.konto(model, cli=cli) or cli).split(":")[0]
    return name if re.fullmatch(_KONTO, name) else "unbekannt"


def _freigabe_zeit(befund) -> str:
    """Nur eine Zeit des Anbieters; unsere Zurueckstellzeit ist keine."""
    zeit = str(befund.get("fenster_ende") or "")
    if re.fullmatch(_ZEIT, zeit):
        return zeit
    if (befund.get("cli") == "claude"
            and befund.get("abbruch_grund") == "claude_result_is_error"
            and befund.get("strukturierter_fehler_art") == "provider"):
        treffer = _RESETS.search(str(befund.get("strukturierter_fehler_text") or ""))
        if treffer:
            return " ".join(t for t in treffer.groups() if t)
    return ""


def _konten(befunde) -> tuple[dict, list]:
    """-> ({leeres Konto: Freigabezeit oder ""}, [gestoerte Konten])."""
    from scripts import gegencheck

    leer, gestoert = {}, []
    for f in befunde:
        name = _konto_name(f["cli"], f["model"])
        if gegencheck.ist_anbieter_stoerung(dict(f, note=""))[0]:
            if name not in gestoert:
                gestoert.append(name)
        else:
            leer[name] = leer.get(name) or _freigabe_zeit(f)
    return leer, gestoert


def _ausfall_text(leer, gestoert) -> str:
    text = ""
    if leer:
        text += " · Konto leer: " + ", ".join(
            f"{konto} (frei {zeit or 'unbekannt'})" for konto, zeit in leer.items())
    if gestoert:
        text += " · Anbieter gestoert: " + ", ".join(gestoert)
    return text


def _guthaben_leer(befund) -> bool:
    text = str(befund.get("strukturierter_fehler_text") or "").lower()
    return (befund.get("strukturierter_fehler_art") == "provider"
            and ("insufficient credits" in text or "balance is empty" in text)
            and "while your other requests are still running" not in text)


def _nicht_pruefbar_text(art, leer, gestoert, befunde=()) -> str:
    zeiten = [zeit for zeit in leer.values() if zeit]
    datiert = [zeit for zeit in zeiten if zeit[:4].isdigit()]
    zeit = min(datiert) if datiert else (zeiten[0] if zeiten else "")
    rat = f"ab {zeit}" if zeit else "Freigabezeit unbekannt"
    if any(_guthaben_leer(f) for f in befunde):
        guthaben = [f for f in befunde if _guthaben_leer(f)
                    and "insufficient credits" in str(
                        f.get("strukturierter_fehler_text") or "").lower()]
        if guthaben:
            wiederwahl = [str(f["guthaben_wiederwahl"]) for f in guthaben
                          if f.get("guthaben_wiederwahl")]
            if wiederwahl:
                rat += ", automatische Wiederwahl ab " + min(wiederwahl)
        else:
            rat += ", Wiederwahl nach Anbieterzeit"
        rat += " oder anderen freigegebenen Weg nutzen"
    return f"{art}{_ausfall_text(leer, gestoert)} · neuer Versuch: {rat}"


def _alle_belegt_text(ausfaelle) -> str:
    """Zeile, wenn kein Weg durchkam und jeder Ausfall belegt ist."""
    leer, gestoert = _konten(ausfaelle)
    art = _NICHT_PRUEFBAR_GRUND["anbieter_stoerung" if gestoert else "kontingent"]
    return _nicht_pruefbar_text(art, leer, gestoert, ausfaelle)


def _ersetztes_nein(stdout: str) -> str:
    """Grund-Text, wenn ein geliefertes NO-GO durch Ersatz-Pruefer ersetzt wurde."""
    from scripts import ausfall_beleg, secret_scan

    bericht = _gegencheck_bericht(stdout)
    verworfen = None if bericht is None else bericht.get("verworfene_befunde")
    for f in verworfen if isinstance(verworfen, list) else []:
        if isinstance(f, dict) and _ist_nein(f):
            wer, _ = ausfall_beleg.akten_text(f"{f.get('cli')}/{f.get('model')}")
            if secret_scan.scan_text(wer):
                wer = "[entfaellt: Geheimnis-Muster]"
            return f"NO-GO ersetzt: {wer}"
    return ""


def _befund_lesbar(f) -> bool:
    """Pflichtfelder nach gegencheck._judge/findings."""
    return (isinstance(f, dict)
            and all(k in f for k in ("adapter_exit", "returncode", "verdict"))
            and all(isinstance(f.get(k), str) for k in ("cli", "model", "note", "raw_output"))
            and isinstance(f.get("blockers"), list)
            and all(isinstance(b, str) for b in f["blockers"]))


def _gegencheck_urteil(stdout: str) -> tuple[bool, str] | None:
    """Urteil an den Befunden bei Exit 1: (True, gruen-Zeile), (False,
    nicht-pruefbar-Zeile) oder None = rot."""
    from scripts import gegencheck

    bericht = _gegencheck_bericht(stdout)
    # Ein Bericht, der seinem Exit 1 widerspricht, wird nicht ausgewertet.
    if (bericht is None or bericht.get("exit_verdict")
            != gegencheck.EXIT_VERDICT_LABEL[gegencheck.EX_RUN_ERROR]):
        return None
    findings, verworfen = bericht.get("findings"), bericht.get("verworfene_befunde", [])
    if not isinstance(findings, list) or not isinstance(verworfen, list):
        return None
    if not all(isinstance(f, dict) for f in [*findings, *verworfen]):
        return None
    if any(_ist_nein(f) for f in [*findings, *verworfen]):
        return None
    # Auch ein ersetzter Pruefer muss belegt ausgefallen sein.
    if not all(isinstance(f.get("cli"), str) and isinstance(f.get("model"), str)
               and _belegter_ausfall(f) for f in verworfen):
        return None
    if not findings:
        # Kein Pruefer gefragt: nur hier entscheidet das Feld des Berichts.
        wert = bericht.get("nicht_pruefbar")
        art = _NICHT_PRUEFBAR_GRUND.get(wert) if isinstance(wert, str) else None
        if art is None:
            return None
        leer, gestoert = _konten(verworfen)
        eintraege = bericht.get("keine_zweite_familie")
        for e in eintraege if isinstance(eintraege, list) else []:
            if isinstance(e, dict) and str(e.get("grund")).startswith("Kontingent bis "):
                cli, _, model = str(e.get("modell")).partition("/")
                leer.setdefault(_konto_name(cli, model), "")
        return False, _nicht_pruefbar_text(art, leer, gestoert, verworfen)
    if not all(_befund_lesbar(f) for f in findings):
        return None
    ausfaelle, gute = [], 0
    for f in findings:
        if f["adapter_exit"] == 0 and f["returncode"] == 0 and f["verdict"] == "GO":
            gute += 1
        elif _belegter_ausfall(f):
            ausfaelle.append(f)
        else:
            return None
    if not ausfaelle:
        return None     # Exit 1 ohne Ausfall ist unerklaert
    if gute:
        return True, "gruen" + _ausfall_text(*_konten([*verworfen, *ausfaelle]))
    return False, _alle_belegt_text([*verworfen, *ausfaelle])


def _echo_befund(stdout: str, code: int) -> dict | None:
    """Flacher Befund aus der JSON-Huelle des Adapters (ohne `raw_output`)."""
    for zeile in reversed(stdout.split("\n")):
        if not zeile.startswith("{"):
            continue
        try:
            huelle = json.loads(zeile)
        except ValueError:
            continue
        if (isinstance(huelle, dict) and isinstance(huelle.get("meta"), dict)
                and isinstance(huelle.get("cli"), str)
                and isinstance(huelle.get("model"), str)):
            return {**huelle["meta"], "cli": huelle["cli"], "model": huelle["model"],
                    "adapter_exit": code}
    return None


# Wert 160; Quelle: Plan B3-E1 (eigener, ungemessener Wert).
# Folge: erste Fehlzeile passt neben Pruefer-Liste in GRUND_MAX_ZEICHEN;
# laengere Zeilen enden sichtbar auf Ellipse, der Auszug behaelt das Ende.
FEHLZEILE_MAX = 160


def gegencheck_rotgrund(code, stdout, stderr) -> tuple[str, tuple[str, ...]]:
    """Rot-Grund und geschwaerzte Auszuege; keine Prozesse oder Seiteneffekte."""
    from scripts import ausfall_beleg, gegencheck, secret_scan

    if code == 3:
        return "exit 3 (SECRET)", ()
    bericht = _gegencheck_bericht(stdout)
    name = gegencheck.EXIT_VERDICT_LABEL.get(code, "unbekannt")
    # Pflichtfelder nach gegencheck._judge/findings; unvollstaendige Berichte
    # laut als unlesbar melden, niemals ein Urteil mit Defaults erfinden.
    lesbar = (
        bericht is not None
        and isinstance(bericht.get("exit_verdict"), str)
        and isinstance(bericht.get("findings"), list)
        and bool(bericht["findings"])
        and all(_befund_lesbar(f) for f in bericht["findings"])
    )
    entfallen = "[Auszug entfällt: Geheimnis-Muster erkannt]"
    # Wert 500; Quelle: ausfall_beleg.STDERR_GRUND_MAX (#3297).
    # Folge: je Pruefer nur das Text-Ende; note hat Vorrang, Kuerzung wird benannt.
    maximum = ausfall_beleg.STDERR_GRUND_MAX
    auszug = []
    urteile = []
    fehlzeile = None
    if lesbar:
        name = bericht["exit_verdict"]
        for finding in bericht["findings"]:
            label = gegencheck.EXIT_VERDICT_LABEL[gegencheck.exit_verdict([finding])]
            identitaet, _ = ausfall_beleg.akten_text(f"{finding['cli']}/{finding['model']}")
            if secret_scan.scan_text(identitaet):
                identitaet = entfallen
            urteile.append(f"{identitaet} {label}")
            if label == "GO":
                continue
            note_teil = label == "LAUF-FEHLER" or not finding["verdict"]
            teil1 = (finding["note"] if note_teil else
                     "\n".join(finding["blockers"]) if label == "NO-GO" and finding["blockers"]
                     else finding["raw_output"])
            volltext = "\n".join((teil1, finding["note"], finding["raw_output"]))
            if label == "SECRET" or secret_scan.scan_text(volltext):
                text, erste = entfallen, entfallen
            else:
                text, kuerzung = ausfall_beleg.akten_text(teil1)
                erste = next((z.strip() for z in ausfall_beleg.schwaerze(teil1).splitlines()
                              if z.strip()), "")
                if not finding["verdict"] and finding["raw_output"]:
                    trenner = " · Rohtext-Ende: "
                    rest = maximum - len(text) - len(trenner)
                    if rest > 0:
                        roh, roh_kuerzung = ausfall_beleg.akten_text(finding["raw_output"])
                        if roh:
                            if len(roh) > rest:
                                roh = roh[-rest:]
                                laenge = len(ausfall_beleg.ohne_hinweise(finding["raw_output"]))
                                roh_kuerzung = f"gekürzt, {laenge} Zeichen"
                            text += trenner + roh
                            kuerzung = roh_kuerzung
                if kuerzung:
                    text += f" ({kuerzung})"
            if fehlzeile is None:
                fehlzeile = erste
            auszug.append(f"  | {identitaet} {label}: {text}")
    else:
        urteile.append("kein lesbarer Bericht")
        if secret_scan.scan_text(stderr):
            text = fehlzeile = entfallen
        else:
            text, kuerzung = ausfall_beleg.akten_text(stderr)
            if kuerzung:
                text += f" ({kuerzung})"
            fehlzeile = next((z.strip() for z in ausfall_beleg.schwaerze(stderr).splitlines()
                              if z.strip()), "")
        auszug.append(f"  | stderr: {text}")
    grund = f"exit {code} ({name}) · {'; '.join(urteile)}"
    if fehlzeile is not None:
        if len(fehlzeile) > FEHLZEILE_MAX:
            fehlzeile = fehlzeile[:FEHLZEILE_MAX - 1] + "…"
        grund += f" · erste Fehlzeile: {fehlzeile}"
    return grund, tuple(auszug)


def fuehre_schritt(schritt, *, stille_max: float = STILLE_MAX) -> SchrittErgebnis:
    """Byteweise Lebenszeichen; Windows-Job ohne Limits bis zu jedem Schritt-Ende.

    #5871: Faellt ein Befehl belegt am leeren Konto oder an einer Stoerung aus,
    laeuft der naechste aus `schritt.ersatz`, jeder hoechstens einmal. Jeder
    andere Fehler bleibt rot."""
    def einmal(teil):
        befund = []
        with ExitStack() as ressourcen:
            ergebnis = _fuehre_schritt(teil, stille_max=stille_max,
                                       ressourcen=ressourcen, befund=befund)
        return ergebnis, befund[0] if befund else None

    ergebnis, befund = einmal(schritt)
    if not schritt.ersatz:
        return ergebnis
    reste, ausfaelle, dauer = list(schritt.ersatz), [], ergebnis.dauer_s
    while (befund is not None and _belegter_ausfall(befund)
           # Die Claude-CLI meldet ein Limit nie mit innerem Exit 0.
           and not (befund["cli"] == "claude" and befund.get("returncode") == 0)):
        ausfaelle.append(befund)
        if not reste:
            return replace(ergebnis, dauer_s=dauer, nicht_pruefbar=True,
                           grund=_alle_belegt_text(ausfaelle))
        ergebnis, befund = einmal(Schritt(schritt.name, reste.pop(0), cwd=schritt.cwd))
        dauer += ergebnis.dauer_s
    grund = ergebnis.grund
    if ergebnis.gruen and ausfaelle:
        grund = "gruen" + _ausfall_text(*_konten(ausfaelle))
    return replace(ergebnis, dauer_s=dauer, grund=grund)


def _fuehre_schritt(schritt, *, stille_max, ressourcen, befund) -> SchrittErgebnis:
    """Job vor dem Fortsetzen zuweisen; Schliessen beendet keine Nachkommen."""
    if stille_max <= 0:
        raise ValueError("stille_max muss positiv sein")
    start = time.monotonic()
    if schritt.abwahl:
        return SchrittErgebnis(schritt.name, 0, 0, True, schritt.abwahl)
    gruppe = prozessgruppe_kwargs()
    gruppenflags = gruppe.pop("creationflags", 0)
    job = None
    if os.name == "nt":
        from scripts.fenster_messen import CREATE_SUSPENDED
        import psutil
        try:
            job = Job.anlegen()
        except (MessFehler, OSError) as exc:
            # OS-Grenze wie build.py: laut, Schritt ohne Job weiter ausfuehren.
            print(f"[praxis-lauf] INFRA: Job-Anlegen fehlgeschlagen; ohne Job: {exc}",
                  file=sys.stderr, flush=True)
        else:
            ressourcen.callback(job.schliessen)
            gruppenflags |= CREATE_SUSPENDED
    import verteiler  # Ein Adapter-Schritt kann verteilt laufen.
    # Alles Vorbereitende VOR dem Start: zwischen Popen und Aufraeumschutz darf
    # kein Aufruf liegen, in dem ein Abbruch das Kind liegen liesse.
    ordner = functools.partial(verteiler.akten_ordner, schritt.cwd, argv=schritt.argv)  # erst beim Abbruch
    kennung = None
    ereignisse = queue.Queue()
    letzte = [start]
    sperre = threading.Lock()

    def lesen(rohr, nummer):
        try:
            while block := os.read(rohr.fileno(), 4096):
                with sperre:
                    letzte[0] = time.monotonic()
                ereignisse.put((nummer, block))
        finally:
            rohr.close()
            ereignisse.put((nummer, None))

    threads = []
    ende = set()
    reste = ["", ""]
    traceback = False
    still = False
    kill_grund = ""
    ausgabe = [[], []]
    weiterleitung = queue.Queue()
    weiter_fertig = threading.Event()
    weiter_aktiv = threading.Event()
    weiter_fehler = []
    # Die Systemgrenze stdout darf die Lebenszeichen-Pruefung nicht blockieren.
    ziel = sys.stdout

    def weiterleiten():
        try:
            while (text := weiterleitung.get()) is not None:
                weiter_aktiv.set()
                ziel.write(text)
                ziel.flush()
                weiter_aktiv.clear()
        except Exception as exc:  # noqa: BLE001 -- stdout-Systemgrenze; Fehler wird ROT
            weiter_fehler.append(f"Ausgabe: {type(exc).__name__}: {exc}")
        finally:
            weiter_fertig.set()

    try:
        proc = subprocess.Popen(
            schritt.argv, cwd=schritt.cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            **gruppe, creationflags=flags_verborgen(gruppenflags),
        )
    except OSError as exc:
        return SchrittErgebnis(schritt.name, -1, time.monotonic() - start, False,
                               f"Startfehler: {exc}")
    try:
        if job is not None:
            try:
                job.prozess_zuweisen(proc._handle)
            except (MessFehler, OSError) as exc:
                print(f"[praxis-lauf] INFRA: Job-Zuweisen fehlgeschlagen; ohne Job: {exc}",
                      file=sys.stderr, flush=True)
                job.schliessen()
                job = None
            try:
                # Auch nach gescheiterter Zuweisung ist das Kind noch angehalten.
                psutil.Process(proc.pid).resume()
            except (OSError, psutil.Error) as exc:
                try:
                    proc.kill()
                    proc.wait()
                finally:
                    proc.stdout.close()
                    proc.stderr.close()
                return SchrittErgebnis(schritt.name, -1, time.monotonic() - start, False,
                                       f"Startfehler: Fortsetzen fehlgeschlagen: {exc}")
    except BaseException:
        # Auch KeyboardInterrupt/SystemExit duerfen kein angehaltenes Kind hinterlassen.
        try:
            proc.kill()  # eigener Popen-Griff, keine erneut geoeffnete PID
            proc.wait()
        except BaseException as exc:  # melden, die Ursache reist weiter
            print(f"[praxis-lauf] Angehaltenes Kind nicht beendet: {type(exc).__name__}: {exc}",
                  file=sys.stderr, flush=True)
        finally:
            proc.stdout.close()
            proc.stderr.close()
        raise
    # Aufraeumschutz ab dem Start: auch ein Abbruch beim Thread-Start beendet
    # den Baum und den Fern-Auftrag.
    try:
        kennung = verteiler.kennung_falls_aktiv(proc)
        threads = [threading.Thread(target=lesen, args=(rohr, i), daemon=True)
                   for i, rohr in enumerate((proc.stdout, proc.stderr))]
        for thread in threads:
            thread.start()
        decoder = [codecs.getincrementaldecoder("utf-8")("replace") for _ in threads]
        threading.Thread(target=weiterleiten, daemon=True).start()
        while len(ende) < 2 or proc.poll() is None or not weiter_fertig.is_set():
            if not auftraggeber_lebt():
                raise AuftraggeberTot(f"Auftraggeber {_ag_text()} beendet")
            with sperre:
                rest = stille_max - (time.monotonic() - letzte[0])
            try:
                nummer, block = ereignisse.get(timeout=max(0, min(rest, 0.1)))
            except queue.Empty:
                nummer = None
            # Ausserhalb des `except`: die Abmeldung unten reicht keine Ausnahme
            # weiter, ein Strg-C dort muss den Lauf beenden.
            if nummer is None:
                with sperre:
                    still = time.monotonic() - letzte[0] >= stille_max
                if still:
                    if proc.poll() is None or len(ende) < 2:
                        quittung = kill_baum(proc, job=job)
                        if not quittung.voll_bestaetigt:
                            kill_grund = f"; Prozessbaum-Ende unbestaetigt: {quittung.grund}"
                        if kennung:
                            verteiler.vertreter_abbrechen_und_melden([kennung], ordner)
                    if weiter_aktiv.is_set():
                        kill_grund += "; Ausgabe-Weiterleitung nicht abgeschlossen"
                    break
                continue
            text = decoder[nummer].decode(b"" if block is None else block,
                                          final=block is None)
            prueftext = reste[nummer] + text
            traceback |= "Traceback (most recent call last)" in prueftext
            # Nur der Such-Ueberhang wird begrenzt, nie die protokollierte Ausgabe.
            reste[nummer] = prueftext[-len("Traceback (most recent call last)"):]
            ausgabe[nummer].append(text)
            weiterleitung.put(text)
            if block is None:
                ende.add(nummer)
                if len(ende) == 2:
                    weiterleitung.put(None)
        if not still:
            proc.wait()
    except BaseException as exc:
        quittungen = []
        verteiler.oertlich_dann_fern(
            lambda: quittungen.append(kill_baum(proc, job=job)), [kennung], ordner)
        if not quittungen:  # Abschuss scheiterte, schon gemeldet: die Ursache bleibt.
            raise
        quittung = quittungen[0]
        if not quittung.voll_bestaetigt:
            if not isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise RuntimeError(f"{exc}; Prozessbaum-Ende unbestaetigt: {quittung.grund}") from exc
            # Ein Abbruch bleibt ein Abbruch; das offene Ende wird nur genannt.
            print(f"[praxis-lauf] Prozessbaum-Ende unbestaetigt: {quittung.grund}",
                  file=sys.stderr, flush=True)
        raise
    finally:
        weiterleitung.put(None)
        # Bei gescheitertem Baum-Kill keine blockierenden join/close auf fremden
        # Rohr-Haltern. Ergebnis nennt die fehlende Quittung ausdruecklich.
        if len(ende) == 2:
            for thread in threads:
                thread.join()
            proc.stdout.close()
            proc.stderr.close()
    code = proc.poll()
    if code is None:
        code = -1  # Start/Abbruch ohne Exit-Quittung, immer rot.
    grund = ""
    auszug = ()
    if still:
        grund = f"still seit {stille_max:g} s{kill_grund}"
    elif traceback:
        grund = "Traceback"
    elif weiter_fehler:
        grund = "; ".join(weiter_fehler)
    elif schritt.name == "gegencheck" and code == 0:
        grund = _ersetztes_nein("".join(ausgabe[0]).replace("\r\n", "\n"))
    elif schritt.wegwerf_landen and code == 2:
        stdout, stderr = ("".join(strom).replace("\r\n", "\n") for strom in ausgabe)
        # Vertrag ticket_sitzung._uebergabe_lesen / landen --nur-pruefen:
        # fehlende Uebergabe plus offene Fuellstaende nur in Pruef-Kommentaren.
        erwartet = (f"Uebergabe fehlt: {Path(schritt.cwd) / 'Uebergabe.md'}"
                    " - `landen <nr>` legt sie an")
        meldungen = stdout.splitlines()
        summen = re.findall(r"^Mangel gefunden: (\d+) - nichts geaendert, keine Landung\.$",
                            stderr, re.MULTILINE)
        praefix = (f"ABBRUCH: offene Marke `Füllstand: {pruef_zeilen.FUELLSTAND_OFFEN}` "
                   "im Prüf-Kommentar ")
        abbrueche = [z for z in stderr.splitlines() if z.startswith("ABBRUCH")]
        fuellstand = [(z, m.group(1)) for z in abbrueche if z.startswith(praefix)
                      if (m := re.search(r"--kommentar ([0-9]+)(?=\s|`|$)", z))]
        nicht_leer = [z for z in meldungen if z.strip()]
        rest = max(0, int(summen[0]) - len(abbrueche)) if len(summen) == 1 else 0
        maengel = (abbrueche + [z for z in meldungen if z.startswith("ABBRUCH")]
                   + (nicht_leer[-rest:] if rest else []))
        unerwartet = list(dict.fromkeys(z for z in maengel
            if not z.lower().startswith("hinweis:") and z != erwartet
            and z not in [zeile for zeile, _nr in fuellstand]))
        if (summen != [str(1 + len(fuellstand))]
                or meldungen.count(erwartet) != 1 or unerwartet):
            grund = f"landen exit 2, unerwartete Maengel: {stdout.strip()} | {stderr.strip()}"
            if unerwartet:
                vorn = " | ".join(z if len(z) <= FEHLZEILE_MAX else
                                   z[:FEHLZEILE_MAX - 1] + "…" for z in unerwartet)
                grund = f"landen exit 2, unerwartete Maengel: {vorn} | {stdout.strip()} | {stderr.strip()}"
        elif fuellstand:
            hinweis = "Füllstand offen im Prüf-Kommentar " + ", ".join(nr for _z, nr in fuellstand)
            return SchrittErgebnis(schritt.name, code, time.monotonic() - start,
                                   True, "gruen · Hinweis: " + hinweis)
    elif code not in schritt.erwartete_exits:
        grund = f"exit {code}"
        stdout = "".join(ausgabe[0]).replace("\r\n", "\n")
        huelle = _echo_befund(stdout, code)
        if huelle is not None:
            befund.append(huelle)
        if schritt.name == "gegencheck":
            # #3839 E10b / #5871: Ausfaelle am leeren Konto sind kein Fehler; ein
            # echtes Ja daneben macht die Probe gruen. Der Exit-Code bleibt.
            urteil = _gegencheck_urteil(stdout) if code == 1 else None
            if urteil is not None:
                gruen, zeile = urteil
                return SchrittErgebnis(schritt.name, code, time.monotonic() - start,
                                       gruen, zeile, nicht_pruefbar=not gruen)
            grund, auszug = gegencheck_rotgrund(code, stdout, "".join(ausgabe[1]))
    return SchrittErgebnis(schritt.name, code, time.monotonic() - start,
                           not grund, grund, auszug=auszug)


def marke_lesen(text) -> dict | None:
    """Nur eine vollstaendige, erste Protokollzeile ist ein Abschluss-Beleg."""
    if not isinstance(text, str) or not text.strip():
        return None
    treffer = re.fullmatch(
        rf"{MARKE} (GRUEN|ROT|NICHT-PRUEFBAR) commit=([0-9a-f]{{40}}|[0-9a-f]{{64}}) "
        r"datum=(\d{4}-\d{2}-\d{2}) art=(code|papier)", text.splitlines()[0])
    if treffer is None:
        return None
    status, commit, datum, art = treffer.groups()
    try:
        date.fromisoformat(datum)
    except ValueError:
        return None
    marke = {"gruen": status == "GRUEN", "commit": commit, "datum": datum, "art": art}
    if status == "NICHT-PRUEFBAR":
        marke["nicht_pruefbar"] = True     # nur dieser Zustand traegt den Schluessel
    return marke


def praxis_lauf(nr: int, schritte: list[Schritt], *, commit: str, art: str,
                kommentar_fn, befund_fn, heute: str | None = None) -> Ergebnis:
    datum = date.today().isoformat() if heute is None else heute
    if marke_lesen(f"{MARKE} ROT commit={commit} datum={datum} art={art}") is None:
        raise ValueError("Ungueltiger Commit, Datum oder Art fuer die Protokoll-Marke")
    if not schritte:
        raise ValueError("Praxis-Lauf ohne Schritte ist kein Beleg")
    ergebnisse = []
    for schritt in schritte:
        print(f"\n=== {schritt.name} ===", flush=True)
        start = time.monotonic()
        try:
            if not auftraggeber_lebt():
                raise AuftraggeberTot(f"Auftraggeber {_ag_text()} beendet")
            ergebnisse.append(fuehre_schritt(schritt))
        except BaseException as exc:  # noqa: BLE001 -- Lauf-Abbruch muss ein rotes Protokoll ergeben
            # Lauf-Grenze: auch SystemExit/KeyboardInterrupt liefern eine Marke.
            ergebnisse.append(SchrittErgebnis(schritt.name, -1,
                time.monotonic() - start, False, f"{type(exc).__name__}: {exc}"))
            break
    gruen = all(e.gruen for e in ergebnisse)
    # Ein ROT-Schritt gewinnt immer; NICHT-PRUEFBAR nur, wenn sonst nichts rot ist.
    rot = any(not e.gruen and not e.nicht_pruefbar for e in ergebnisse)
    nicht_pruefbar = not rot and not gruen
    status = "GRUEN" if gruen else ("NICHT-PRUEFBAR" if nicht_pruefbar else "ROT")
    zeilen = [f"{MARKE} {status} commit={commit} datum={datum} art={art}"]
    for e in ergebnisse:
        if e.nicht_pruefbar:
            urteil = e.grund
        else:
            urteil = (e.grund or "gruen") if e.gruen else f"ROT: {e.grund}"
        zeilen.append(f"- {e.name} · exit {e.exit_code} · {e.dauer_s:.3f} s · {urteil}")
        if not e.gruen and e.auszug:
            zeilen.append("  Auszug gegencheck (geschwärzt, je Prüfer das Ende, "
                          "höchstens 500 Zeichen):")
            zeilen.extend(e.auszug)
    zeilen.append(f"Gesamtdauer: {sum(e.dauer_s for e in ergebnisse):.3f} s")
    text = "\n".join(zeilen)
    # Beide Systemgrenzen genau einmal versuchen, auch wenn eine ausfaellt.
    try:
        if rot:     # NICHT-PRUEFBAR ist kein Fehler: kein Befund, nur der Kommentar
            befund_fn(nr, text)
    finally:
        kommentar_fn(nr, text)
    return Ergebnis(gruen, text, ergebnisse, nicht_pruefbar=nicht_pruefbar)


def schritte_fuer(art: str, nr: int, klon: Path, basis: Path, *,
                  mit_adapter_smoke: bool = True) -> list[Schritt]:
    """Reine Befehlsauswahl; Prompt-Dateien legt ausschliesslich die CLI an."""
    if art not in {"papier", "code"}:
        raise ValueError(f"Unbekannte art: {art}")
    python = [sys.executable, "-X", "utf8", "-u"]
    ticket = str(klon / "scripts" / "ticket_sitzung.py")
    landen = [*python, ticket, "landen", str(nr), "--nur-pruefen", "--ohne-projekt",
              "--worktrees-dir", str(klon.parent)]
    if art == "papier":
        landen.append("--papier")

    def echo(cli, model):
        return [*python, "-c", _PONG_PRUEFER, str(klon / "scripts/cli_adapter.py"), "run",
                "--cli", cli, "--model", model, "--prompt-file", str(basis / "pong.txt"),
                "--anlass", "smoke", "--timeout", "0"]

    schritte = [
        Schritt("wieder", [*python, ticket, "wieder"], cwd=str(klon)),
        Schritt("lage", [*python, ticket, "lage", str(nr)], cwd=str(klon)),
        # Exit 2 braucht den exakten Nachweis des einzigen Wegwerf-Mangels.
        Schritt("landen", landen, cwd=str(klon), wegwerf_landen=True),
    ]
    if art == "code":
        schritte.extend([
            # Pannenhilfe #1839: Pruefer-Slot 0 fest ueber pi, nicht ueber das
            # gesperrte OpenCode (#575; vorher `--native opencode:glm-5.2` ->
            # Praxis-Lauf rot, `orca_ticket.py ende` blockierte (bis #5826), #2807/#2974).
            # Wert: pi:opencode-go/glm-5.3-flash · Quelle: Hans 2026-12-10
            # ("Pruefläufe können einfach mit pi gemacht werden"); Modell in
            # model_registry.KONTO_ALLOWLIST["opencode-go"] und `pi --list-models`
            # belegt; Schreibweise wie adapter_smoke.py S9 (`--native claude
            # --pruefer-override 0=pi:<modell>`). Folge: Slot 1 zieht die Registry
            # aus einer anderen Familie; gesperrte CLIs bleiben ausgeschlossen.
            Schritt("gegencheck", [*python, str(klon / "scripts/gegencheck.py"),
                                   "--native", "claude",
                                   "--pruefer-override", "0=" + PRAXIS_PI_PRUEFER,
                                   "--prompt-file",
                                    str(wurzeln.runtime_pfad(klon, "gegencheck.txt")), "--pruef-art", "smoke",
                                   "--timeout", "0"], cwd=str(klon)),
            # #5871: Ist Claude leer, antwortet der Reihe nach ein anderes Konto
            # (beide Modelle am 2026-12-29 mit PONG gemessen; verschwindet eines,
            # wird die Stufe rot).
            Schritt("cli_pong", echo(*PONG_WAHL[0]), cwd=str(klon),
                    ersatz=[echo(*wahl) for wahl in PONG_WAHL[1:]]),
        ])
        if mit_adapter_smoke:
            schritte.append(Schritt("adapter_smoke", [*python,
                str(klon / "scripts/adapter_smoke.py"), "--dry"], cwd=str(klon)))
        else:
            schritte.append(Schritt("adapter_smoke", [],
                abwahl="ABGEWAEHLT: --ohne-adapter-smoke"))
    return schritte


def _schreiben(pfad, text):
    atomic_write_text(pfad, text, caller_hint="praxis-lauf")
    pruefung = validate_code_write(pfad)
    if not pruefung["ok"]:
        raise OSError(f"Schreibvalidierung fehlgeschlagen: {pruefung}")


def _git(repo, *args):
    # Kurze technische Aufrufe. Statt des blockierenden ticket_sitzung.git ein
    # Popen mit 0,1-s-Poll (gleiche Umgebung/stdin/Fensterflags), damit auch der
    # Aufbau (clone/fetch/worktree) mit dem Auftraggeber endet (#4204). Keine neue Frist.
    import git_lesen
    gruppe = prozessgruppe_kwargs()
    gruppenflags = gruppe.pop("creationflags", 0)
    proc = subprocess.Popen(
        [*GIT_PROGRAMM, *args], cwd=str(repo), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        env=git_lesen.lese_umgebung(), **gruppe,
        creationflags=flags_verborgen(gruppenflags))
    try:
        while True:
            if not auftraggeber_lebt():
                raise AuftraggeberTot(f"Auftraggeber {_ag_text()} beendet (git {args[0]})")
            try:
                stdout, stderr = proc.communicate(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        kill_baum(proc)
        raise
    if proc.returncode != 0:
        raise ValueError(f"git {args[0]} fehlgeschlagen: {stderr}")
    return stdout.strip()


class AufruferVeraltet(ValueError):
    """Nur der Ticket-Zweig ist alt: kein Werkzeug-Fehler, also weder Marke noch Akte."""


def _aufrufer_veraltet_pruefen(ticket: Path, haupt: Path, commit: str) -> None:
    """#5128: Die Schritt-Befehle baut DIESES Skript aus dem Ticket-Ordner, ausgefuehrt wird der Klon auf
    origin/main. Hat main `scripts/praxis_lauf.py` seit dem Abzweig des Tickets geaendert und das Ticket
    nicht, laeuft ein veralteter Aufrufer gegen neuen Klon-Code (#4191: Befehl ohne `--ohne-projekt`, dadurch
    Fremd-Weg und zweiter Mangel). Das endet laut, vor dem ersten Klon-Schritt; ein eigener Umbau des Tickets
    an diesem Skript gilt nicht als veraltet."""
    rel = "scripts/praxis_lauf.py"
    if not (ticket / rel).is_file():
        return

    def blob(rev):
        try:
            return _git(haupt, "rev-parse", f"{rev}:{rel}")
        except ValueError:
            return None    # Datei fehlt in dieser Revision: kein Vergleichswert

    eigen = _git(ticket, "hash-object", rel)
    neu = blob(commit)
    if neu is None or eigen == neu:
        return
    abzweig = _git(haupt, "merge-base", _git(ticket, "rev-parse", "HEAD"), commit)
    if eigen == blob(abzweig):
        raise AufruferVeraltet(
            f"Ticket-Zweig ist veraltet: {rel} auf origin/main hat sich seit dem Abzweig geaendert, der "
            "Aufrufer baute sonst Befehle fuer alten Code. Erst `git rebase origin/main`, dann neu starten.")


def _klon_anlegen(ticket: Path, nr: int, *, stand=None):
    if re.fullmatch(rf"{nr}(?:-\d+)?", ticket.name) is None or not _git(ticket, "branch", "--show-current").startswith(f"ticket/{nr}-"):
        raise ValueError("CWD muss der eigene Ticket-Ordner auf ticket/-Zweig sein")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    basis = wurzeln.runtime_pfad(ticket, wurzeln.PRAXIS_LAUF_ORDNER, stamp).resolve()
    haupt = basis / "haupt"
    dach = basis / "haupt.worktrees"
    klon = dach / str(nr)
    echter_haupt = Path(_git(ticket, "rev-parse", "--path-format=absolute",
                              "--git-common-dir")).resolve().parent
    if not basis.is_relative_to(ticket.resolve()) or basis.is_relative_to(echter_haupt):
        raise ValueError("Wegwerf-Standort muss im eigenen Ticket, ausserhalb des Hauptordners liegen")
    basis.mkdir(parents=True, exist_ok=False)
    # Nur ein gepruefter, angelegter Ort darf nach einem Aufbaufehler versenden.
    if stand is not None:
        stand["basis"] = basis
        # Nur diese zwei Pfade raeumt `raeumen`; Logs bleiben.
        stand["arbeit"] = [haupt, dach]
    # Besitzer-Marke fuer die Reste-Erkennung nach nicht abfangbaren Abstiegen.
    atomic_write_text(basis / "besitzer.json", json.dumps({
        "pid": os.getpid(), "start": pk._pid_start_time_iso(os.getpid()),
        "auftraggeber": {k: _AG[k] for k in ("pid", "start", "name")},
        "stamp": stamp}, indent=2), caller_hint="praxis-lauf")
    remote = _git(ticket, "remote", "get-url", "origin")
    if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)[\w.-]+/[\w.-]+/?", remote):
        raise ValueError("origin ist keine GitHub-Repo-URL (URL wird nicht ausgegeben)")
    _git(ticket, "clone", "-c", "core.longpaths=true", "--local", "--no-checkout",
         str(ticket), str(haupt))
    _git(haupt, "remote", "set-url", "origin", remote)
    # Auch FETCH_HEAD und Remote-Refs duerfen nur den Wegwerf-Standort beruehren.
    _git(haupt, "fetch", "origin", "main")
    commit = _git(haupt, "rev-parse", "refs/remotes/origin/main")
    if stand is not None:
        stand["commit"] = commit
    _aufrufer_veraltet_pruefen(ticket, haupt, commit)
    _git(haupt, "worktree", "add", str(klon), "-b", f"ticket/{nr}-praxis", commit)
    if _git(klon, "rev-parse", "HEAD") != commit:
        raise ValueError("Klon steht nicht auf dem frisch geholten origin/main")
    status = _git(klon, "status", "--porcelain")
    if status:
        raise ValueError(f"Frischer Worktree ist nicht sauber:\n{status}")
    return klon, basis, commit


def _kommentar(nr, text):
    import absender_vormerkung

    from scripts.ticket_sitzung import _gh_mit_datei
    _gh_mit_datei(absender_vormerkung.mit_sitzungsmarke(text), "--body-file", "issue", "comment", str(nr))


def _befund(nr, text, *, ticket, basis):
    koerper = basis / "befund.md"
    _schreiben(koerper, "**Befund (Technik):** Praxis-Lauf rot; kein PR genannt. "
               f"Roh-Ausgabe: {basis / 'ausgabe.log'}.\n"
               "**Befund (Laie):** Mindestens ein echtes Werkzeug der Ticket-Kette "
               "lief nach dem Merge nicht fehlerfrei. Das Ticket wird hier nicht geschlossen.\n\n" + text + "\n")
    schritt = Schritt("befund", [sys.executable, "-X", "utf8", "-u",
        str(ticket / "scripts/befunde.py"), "add-befund", "--akte", "ticketweg",
        "--datum", date.today().isoformat(), "--set", f"ticket-{nr}",
        # Register-Typ P: echter Nach-Merge-Lauf rot; B waere ein CI-Durchrutscher.
        "--welle", f"#{nr}", "--typ", "P", "--titel", "Praxis-Lauf nach Merge rot",
        "--koerper-datei", str(koerper)], cwd=str(ticket))
    ergebnis = fuehre_schritt(schritt)
    if not ergebnis.gruen:
        raise OSError(f"Befund nicht angelegt: {ergebnis.grund}")


ARBEIT_NAMEN = ("haupt", "haupt.worktrees")


def _ist_link(pfad):
    """Symlink oder Junction (Windows): rmtree/Zugehoerigkeit duerfen ihr nie folgen."""
    pfad = Path(pfad)
    return pfad.is_symlink() or bool(getattr(pfad, "is_junction", lambda: False)())


def _innerhalb(pfad, wurzel):
    try:
        return Path(pfad).resolve().is_relative_to(Path(wurzel).resolve())
    except OSError:
        return False


def raeumen(stand):
    """Arbeitskopie des Laufs loeschen: nur `stand["arbeit"]`, und nur Pfade namens
    haupt/haupt.worktrees direkt unter `stand["basis"]`. Logs, Protokoll, Befund,
    pong.txt und besitzer.json bleiben. Schreibgeschuetzte .git-Dateien: chmod und
    einmal wiederholen (Probe vergleich_e_raeumen.py #4204). Kein Timeout; ein
    Fehlschlag wird gemeldet, nie verschluckt. Vor jedem Loeschen: basis und Pfad
    duerfen kein Link/Junction sein, und (mit `stand["wurzel"]` = eigener
    Ticket-Ordner) muessen aufgeloest innerhalb davon liegen; sonst Fehlerzeile,
    nichts geloescht (#4204 Audit R1). -> (geraeumt, dauer_s, fehler)."""
    basis = stand.get("basis")
    wurzel = stand.get("wurzel")
    start = time.monotonic()
    geraeumt, fehler = [], []
    for pfad in stand.get("arbeit") or []:
        pfad = Path(pfad)
        if basis is None or pfad.parent != Path(basis) or pfad.name not in ARBEIT_NAMEN:
            fehler.append(f"{pfad}: kein Arbeitskopie-Pfad dieses Laufs, nicht geloescht")
            continue
        if not pfad.exists() and not _ist_link(pfad):
            continue
        if _ist_link(pfad) or _ist_link(basis) or (
                wurzel is not None and not (_innerhalb(pfad, wurzel) and _innerhalb(basis, wurzel))):
            fehler.append(f"{pfad}: Link/Junction oder ausserhalb des eigenen Ticket-Ordners, "
                          "nicht geloescht")
            continue
        einzel = []

        def onexc(funktion, name, exc, einzel=einzel):
            if isinstance(exc, FileNotFoundError):
                return
            try:
                os.chmod(name, stat.S_IWRITE)
                funktion(name)
            except FileNotFoundError:
                pass
            except OSError as zweit:
                einzel.append(f"{name}: {type(zweit).__name__}: {zweit}")

        try:
            shutil.rmtree(pfad, onexc=onexc)
        except OSError as exc:
            einzel.append(f"{pfad}: {type(exc).__name__}: {exc}")
        if pfad.exists():
            fehler.append(f"{pfad} bleibt liegen ({len(einzel)} Fehler, erster: "
                          f"{einzel[0] if einzel else 'unbekannt'})")
        else:
            geraeumt.append(pfad.name)
    return geraeumt, time.monotonic() - start, fehler


def _besitzer_status(basis):
    """verwaist (Besitzer dead/reused) | lebt | unbekannt (keine lesbare Marke)."""
    try:
        daten = json.loads((Path(basis) / "besitzer.json").read_text(encoding="utf-8"))
        pid, start = daten["pid"], daten["start"]
    except (OSError, ValueError, KeyError, TypeError):
        return "unbekannt"
    if not isinstance(pid, int) or not isinstance(start, str):
        return "unbekannt"
    return "verwaist" if pk._pid_identitaet(pid, start) in ("dead", "reused") else "lebt"


def reste_suchen(worktrees_dir, ticket):
    """Reste liegengebliebener Arbeitskopien unter <worktrees_dir>/*/_runtime/
    praxis_lauf/*/ (nur lesen). -> Liste {basis, arbeit, ordner, eigen, status};
    `eigen` heisst: der Ordner IST der Ticket-Ordner dieses Laufs."""
    ergebnis = []
    eigener = Path(ticket).resolve()
    for ordner in sorted(Path(worktrees_dir).iterdir()):
        wurzel = wurzeln.runtime_pfad(ordner, wurzeln.PRAXIS_LAUF_ORDNER)
        if not ordner.is_dir() or not wurzel.is_dir():
            continue
        for basis in sorted(p for p in wurzel.iterdir() if p.is_dir()):
            arbeit = [basis / n for n in ARBEIT_NAMEN if (basis / n).exists()]
            if arbeit:
                # eigen nur ueber aufgeloeste Pfade, ohne Link auf basis/Arbeitspfaden.
                eigen = (ordner.resolve() == eigener and _innerhalb(basis, eigener)
                         and not any(_ist_link(p) for p in (basis, *arbeit))
                         and all(_innerhalb(p, eigener) for p in arbeit))
                ergebnis.append({"basis": basis, "arbeit": arbeit, "ordner": ordner.name,
                                 "eigen": eigen, "status": _besitzer_status(basis)})
    return ergebnis


def _reste_raeumen(reste, *, auch_unbekannt=False, wurzel=None):
    """Raeumt NUR eigene Reste: verwaist, mit `auch_unbekannt` zusaetzlich ohne
    Marke. `lebt` und fremde Ticket-Ordner nie (Loeschung fremder Dateien = Halt
    fuer Hans). -> (geraeumt_basen, fehler)."""
    geraeumt, fehler = [], []
    for rest in reste:
        if not rest["eigen"] or rest["status"] == "lebt":
            continue
        if rest["status"] == "unbekannt" and not auch_unbekannt:
            continue
        ok, _dauer, f = raeumen({"basis": rest["basis"], "arbeit": rest["arbeit"],
                                 "wurzel": wurzel})
        fehler.extend(f)
        if ok:
            geraeumt.append(str(rest["basis"]))
    return geraeumt, fehler


def _reste_zeilen(reste):
    return [f"Rest ({'eigen' if r['eigen'] else 'fremd'}, {r['status']}): {r['basis']}"
            for r in reste]


def _reste_befehl(ticket, *, raeumen_wunsch):
    """`--reste` (nur Bericht) bzw. `--reste --raeumen` (eigene verwaist + unbekannt)."""
    try:
        reste = reste_suchen(ticket.parent, ticket)
    except OSError as exc:
        print(f"ROT: Reste-Suche: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1
    for zeile in _reste_zeilen(reste) or ["Keine Reste gefunden."]:
        print(zeile, flush=True)
    if not raeumen_wunsch:
        return 0
    geraeumt, fehler = _reste_raeumen(reste, auch_unbekannt=True, wurzel=ticket)
    print(f"Geraeumt (nur eigener Ticket-Ordner): {len(geraeumt)}; fremde und "
          "lebende Reste bleiben.", flush=True)
    for f in fehler:
        print(f"ROT: Aufraeumen: {f}", file=sys.stderr, flush=True)
    return 1 if fehler else 0


def _reste_beim_start(ticket):
    """Startmeldung; raeumt automatisch nur eigene verwaiste Reste. Ein Fehler hier
    ist laut, stoppt den Lauf aber nicht (Nebenpflicht)."""
    try:
        reste = reste_suchen(ticket.parent, ticket)
        for zeile in _reste_zeilen(reste):
            print(zeile, flush=True)
        geraeumt, fehler = _reste_raeumen(reste, wurzel=ticket)
        if geraeumt:
            print(f"Eigene verwaiste Reste geraeumt: {len(geraeumt)}", flush=True)
        for f in fehler:
            print(f"ROT: Aufraeumen (Reste): {f}", file=sys.stderr, flush=True)
    except OSError as exc:
        print(f"ROT: Reste-Suche: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)


class _Tee:
    def __init__(self, ausgabe, log):
        self.ausgabe, self.log = ausgabe, log

    def write(self, text):
        self.log.write(text)
        return self.ausgabe.write(text)

    def flush(self):
        self.log.flush()
        self.ausgabe.flush()


def _abgebrochen_melden(basis, aufraeumzeile, raeum_fehler, befund_gestartet=False):
    """Exit 3: Protokoll nur lokal, ohne gueltige Marke (marke_lesen -> None), kein
    Kommentar, kein Befund: kein Werkzeug versagte; eine ROT-Marke wuerde
    beim Schliessen nur noch gemeldet."""
    text = (f"{MARKE} ABGEBROCHEN: Auftraggeber {_ag_text()} beendet; "
            + (f"Befund-Kanal war schon gestartet: Befund-Akte evtl. angelegt "
               f"({basis / 'befund.md' if basis else 'kein Laufordner'}); kein Kommentar."
               if befund_gestartet else "kein Kommentar, kein Befund.") + (f"\n{aufraeumzeile}" if aufraeumzeile else ""))
    if basis is not None:
        try:
            _schreiben(basis / "protokoll.txt", text + "\n")
        except BaseException as exc:  # noqa: BLE001 -- Systemgrenze Datei, laut statt still
            print(f"ROT: Protokoll: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    print("\n" + text, flush=True)
    for fehler in raeum_fehler:
        print(f"ROT: Aufraeumen: {fehler}", file=sys.stderr, flush=True)
    return 3


def main(argv=None):
    try:
        return _main(argv)
    finally:
        _ag_setzen(None)


def _main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nr", type=int)
    parser.add_argument("--art", choices=("code", "papier"), default="code")
    smoke = parser.add_mutually_exclusive_group()
    smoke.add_argument("--mit-adapter-smoke", dest="adapter_smoke", action="store_true")
    smoke.add_argument("--ohne-adapter-smoke", dest="adapter_smoke", action="store_false")
    parser.set_defaults(adapter_smoke=True)
    parser.add_argument("--kein-kommentar", action="store_true")
    parser.add_argument("--kein-befund", action="store_true")
    parser.add_argument("--auftraggeber-pid", type=int, default=None,
                        help="Auftraggeber von Hand setzen (muss leben, sonst Exit 2)")
    parser.add_argument("--reste", action="store_true",
                        help="liegengebliebene Arbeitskopien nur auflisten")
    parser.add_argument("--raeumen", action="store_true",
                        help="mit --reste: eigene verwaiste/unbekannte Reste loeschen")
    args = parser.parse_args(argv)
    if args.raeumen and not args.reste:
        parser.error("--raeumen gilt nur zusammen mit --reste")
    ticket = Path.cwd().resolve()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if Path(_git(ticket, "rev-parse", "--show-toplevel")).resolve() != ticket:
            raise ValueError("CWD ist nicht die Ticket-Wurzel")
        if re.fullmatch(rf"{args.nr}(?:-\d+)?", ticket.name) is None or not _git(ticket, "branch", "--show-current").startswith(f"ticket/{args.nr}-"):
            raise ValueError("CWD muss der eigene Ticket-Ordner auf ticket/-Zweig sein")
        commit = _git(ticket, "rev-parse", "refs/remotes/origin/main")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 2
    if args.reste:
        return _reste_befehl(ticket, raeumen_wunsch=args.raeumen)
    try:
        auftraggeber = auftraggeber_finden(os.getpid(), args.auftraggeber_pid)
    except ValueError as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 2
    zusatz = eltern_python(os.getpid())
    if auftraggeber is not None and zusatz and zusatz["pid"] != auftraggeber["pid"]:
        auftraggeber = {**auftraggeber, "zusatz": zusatz}
    _ag_setzen(auftraggeber)
    if auftraggeber is None:
        print("Auftraggeber: nicht bestimmbar; der Lauf endet NICHT mit seinem Auftraggeber.",
              flush=True)
    else:
        print(f"Auftraggeber: {_ag_text()}, Start {auftraggeber['start']}, "
              f"Weg: {auftraggeber['weg']}; der Lauf endet mit ihm.", flush=True)
        if auftraggeber.get("zusatz"):
            z = auftraggeber["zusatz"]
            print(f"Zusaetzlich beobachtet: Python-Elternprozess {z['name']} (pid {z['pid']}); "
                  "der Lauf endet auch mit ihm.", flush=True)
    _reste_beim_start(ticket)
    stand = {"commit": commit, "basis": None, "arbeit": [], "wurzel": ticket}
    ergebnis = None
    veraltet = None
    phase = "aufbau"
    start = time.monotonic()
    # SIGBREAK gibt es nur unter Windows (CTRL_BREAK_EVENT, Probe c: einziges
    # Signal, das Handler/Cleanup durchlaeuft); TerminateProcess ist nicht abfangbar.
    signale = [signal.SIGTERM] + ([signal.SIGBREAK] if hasattr(signal, "SIGBREAK") else [])
    alte_signale = {nummer: signal.getsignal(nummer) for nummer in signale}

    def terminieren(nummer, frame):
        raise SystemExit(f"Signal {nummer}")

    for nummer in signale:
        signal.signal(nummer, terminieren)
    try:
        klon, basis, commit = _klon_anlegen(ticket, args.nr, stand=stand)
        stand.update(basis=basis, commit=commit)
        _schreiben(wurzeln.runtime_pfad(klon, "gegencheck.txt"), GEGENCHECK_PROMPT)
        _schreiben(basis / "pong.txt", PONG_PROMPT)
        if args.art == "papier":
            adapter_wahl = "nicht im Papier-Grundlauf"
        elif args.adapter_smoke:
            adapter_wahl = "Standard"
        else:
            adapter_wahl = "ABGEWAEHLT: --ohne-adapter-smoke"
        print(f"CWD: {ticket}\nArbeitskopie wird nach dem Lauf geraeumt: {klon}; "
              f"Logs bleiben: {basis}\n"
              f"Stille-Grenze: {STILLE_MAX:g} s (adapter_puls.STILLE_MAX); danach rot.\n"
              f"adapter_smoke --dry: {adapter_wahl}; Beleg: {ADAPTER_SMOKE_BELEG}", flush=True)
        schritte = schritte_fuer(args.art, args.nr, klon, basis,
                                mit_adapter_smoke=args.adapter_smoke)
        from contextlib import redirect_stderr, redirect_stdout
        with (
            (basis / "ausgabe.log").open("w", encoding="utf-8") as log,
            redirect_stdout(_Tee(sys.stdout, log)), redirect_stderr(_Tee(sys.stderr, log)),
        ):
            phase = "lauf"
            ergebnis = praxis_lauf(args.nr, schritte, commit=commit, art=args.art,
                kommentar_fn=lambda *a: None, befund_fn=lambda *a: None)
    except BaseException as exc:  # noqa: BLE001 -- aeusseres Lauf-Tor inklusive Signal/Abbruch
        # Anwendungstor, nicht Fehler-Verdeckung: jeder Fehler bleibt ROT mit Typ/Grund
        # (Ausnahme AufruferVeraltet, unten nach dem Raeumen).
        veraltet = exc if isinstance(exc, AufruferVeraltet) else None
        dauer = time.monotonic() - start
        e = SchrittErgebnis(phase, -1, dauer, False,
                            f"{type(exc).__name__}: {exc}")
        text = (f"{MARKE} ROT commit={stand['commit']} datum={date.today().isoformat()} art={args.art}\n"
                f"- {e.name} · exit -1 · {dauer:.3f} s · ROT: {e.grund}\nGesamtdauer: {dauer:.3f} s")
        ergebnis = Ergebnis(False, text, [e])
    # Direkt nach dem Lauf-Block, vor Protokoll/Befund/Kommentar: bei jedem Ende
    # (gruen, rot, Ausnahme, Abbruch) faellt die Arbeitskopie weg. Waehrend des
    # Raeumens werden Signale nur vermerkt (nicht geworfen), die alten Handler
    # kommen erst danach zurueck (#4204 Audit R2).
    vermerkt = []
    for nummer in signale:
        signal.signal(nummer, lambda n, frame: vermerkt.append(n))
    try:
        geraeumt, raeum_dauer, raeum_fehler = raeumen(stand)
    finally:
        for nummer, handler in alte_signale.items():
            signal.signal(nummer, handler)
    if vermerkt:
        print(f"Signal {vermerkt} waehrend des Raeumens vermerkt; Raeumen lief durch.",
              flush=True)
    aufraeumzeile = (f"Aufgeraeumt: {', '.join(geraeumt)} in {raeum_dauer:.1f} s; "
                     f"Logs bleiben: {stand['basis']}") if geraeumt else ""
    basis = stand["basis"]
    if _AG["tot"]:
        return _abgebrochen_melden(basis, aufraeumzeile, raeum_fehler)
    if veraltet is not None:
        print(f"ABBRUCH: {veraltet}", file=sys.stderr, flush=True)
        for fehler in raeum_fehler:
            print(f"ROT: Aufraeumen: {fehler}", file=sys.stderr, flush=True)
        return 1
    text = ergebnis.protokoll
    if aufraeumzeile:
        kopf, dauerzeile = text.rsplit("\n", 1)
        text = f"{kopf}\n{aufraeumzeile}\n{dauerzeile}"
    if basis is None:
        # Kein Not-Schreiben durch eine abgewiesene Verknuepfung, auch nicht
        # fuer den Befund-Koerper. Der Aufbaufehler bleibt auf beiden Kanaelen laut.
        print("\n" + text, flush=True)
        print("ROT: Kein sicherer Laufordner; Protokoll-Datei und Befund nicht angelegt.",
              file=sys.stderr, flush=True)
        return 1
    # Werkzeug-Urteil vor den Versand-Systemgrenzen festhalten; NICHT-PRUEFBAR
    # (Kontingent) ist kein Fehler und sendet keinen Befund (#3839 E10b).
    lauf_rot = not ergebnis.gruen and not ergebnis.nicht_pruefbar
    versand_fehler = []

    def rot_machen(name, fehlertext):
        nonlocal text
        versand_fehler.append(f"{name}: {fehlertext}")
        ergebnis.gruen = False
        ergebnis.nicht_pruefbar = False    # echter Versandfehler ist ROT
        kopf, dauerzeile = text.rsplit("\n", 1)
        text = (kopf.replace(f"{MARKE} GRUEN", f"{MARKE} ROT", 1)
                .replace(f"{MARKE} NICHT-PRUEFBAR", f"{MARKE} ROT", 1) +
                f"\n- versand_{name.lower()} · exit -1 · ROT: {versand_fehler[-1]}\n" + dauerzeile)

    for fehler in raeum_fehler:
        rot_machen("Aufraeumen", fehler)
    abgebrochen = False
    befund_gestartet = False
    # Unabhaengige Systemgrenzen: kein fehlgeschlagener Kanal verhindert die anderen.
    for name, aktion in (
        ("Protokoll", lambda payload: _schreiben(basis / "protokoll.txt", payload + "\n")),
        ("Befund", lambda payload: _befund(args.nr, payload, ticket=ticket, basis=basis)
         if lauf_rot and not args.kein_befund else None),
        ("Kommentar", lambda payload: _kommentar(args.nr, payload) if not args.kein_kommentar else None),
    ):
        # Stirbt der Auftraggeber erst im Versand, ist das kein Werkzeug-Fehler:
        # kein ROT, kein Kommentar, Exit 3.
        # Vor Befund und Kommentar ungedrosselt: nach Tod startet kein Kanal mehr.
        if not auftraggeber_lebt(erzwingen=name != "Protokoll"):
            abgebrochen = True
            break
        befund_gestartet |= name == "Befund" and lauf_rot and not args.kein_befund
        try:
            aktion(text)
        except BaseException as exc:  # noqa: BLE001 -- unabhaengige Versand-Systemgrenzen
            if _AG["tot"]:
                abgebrochen = True
                break
            rot_machen(name, f"{type(exc).__name__}: {exc}")
    if abgebrochen:
        return _abgebrochen_melden(basis, aufraeumzeile, raeum_fehler, befund_gestartet)
    if versand_fehler:
        try:
            _schreiben(basis / "protokoll.txt", text + "\n")
        except BaseException as exc:  # noqa: BLE001 -- Fehler-Protokoll ist ebenfalls Systemgrenze
            text += f"\nROT: Protokoll-Nachtrag: {type(exc).__name__}: {exc}"
    print("\n" + text, flush=True)
    for fehler in versand_fehler:
        print(f"ROT: {fehler}", file=sys.stderr, flush=True)
    return 0 if ergebnis.gruen and not versand_fehler else 1


if __name__ == "__main__":
    raise SystemExit(main())
